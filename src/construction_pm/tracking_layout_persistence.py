"""The saved tracking-layout register (TRK-002), on SQLite and on PostgreSQL.

Help basis: G57535-02 Ch.8 as committed in
``docs/reference/help/engineering-v26/pages.txt`` -- p.373 "Share a layout with
other users", p.374 "Save a tracking layout" (name plus All Users / Current User /
Another User), p.374 "Delete a tracking layout", and p.375 which makes visibility
and columns part of the saved layout.

The register is the piece the audit found missing: ``p6_layout_definition_*``
stores *one* column layout per ``(scope, view_id)``, which is what the Columns
dialog needs, while a tracking layout is a *named* document a user can keep many
of, share, and reopen (TRK-001's blocked save/open/share/import/export/delete
semantics). This module stores those documents; it does not touch
``tracking_read_model.py``, and nothing here computes a schedule, a leveling
result, or a cost.

Two durability rules, both taken from the layout foundation this sits beside:

* A write is **append-only**. The head row is the current document, and every
  accepted write also lands in ``tracking_layout_revisions``; a stored revision is
  never updated or deleted, which is what makes "open an older layout" possible
  and a deleted register recoverable from its own history.
* A write is **fail-closed on a stale revision**. Retrying the identical document
  at the identical revision is a no-op (an idempotent replay), and anything else
  that disagrees with the head is reported as
  ``TRACKING_LAYOUT_REVISION_CONFLICT`` so the window reloads instead of silently
  overwriting another user's change.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator, Mapping

from .tracking_layout import (
    GroupSort,
    Timescale,
    TrackingLayout,
    TrackingLayoutError,
    filter_from_payload,
    pane_from_payload,
)

from .register_transaction import transaction_scope

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tracking_layouts (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    layout_id TEXT NOT NULL,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    kind TEXT NOT NULL,
    owner_user_id TEXT NOT NULL,
    available_to TEXT NOT NULL,
    shared_user_id TEXT,
    revision INTEGER NOT NULL,
    document_json TEXT NOT NULL,
    canonical_sha256 TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, layout_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_tracking_layouts_name
    ON tracking_layouts (tenant_id, project_id, owner_user_id, name_key);
CREATE INDEX IF NOT EXISTS ix_tracking_layouts_visible
    ON tracking_layouts (tenant_id, project_id, available_to, shared_user_id);
CREATE TABLE IF NOT EXISTS tracking_layout_revisions (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    layout_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    document_json TEXT NOT NULL,
    canonical_sha256 TEXT NOT NULL,
    actor_user_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (tenant_id, project_id, layout_id, revision)
);
"""

DEFAULT_LIST_LIMIT = 100
LIST_LIMIT_MAX = 500


class TrackingLayoutStore:
    """The register's storage contract, implemented by :class:`SQLiteTrackingLayoutStore`."""

    def save(self, layout: TrackingLayout, *, now: datetime) -> TrackingLayout: ...

    def get(
        self, *, tenant_id: str, project_id: str, layout_id: str, actor_user_id: str
    ) -> TrackingLayout: ...

    def list_visible(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        kind: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[TrackingLayout, ...]: ...

    def list_revisions(
        self, *, tenant_id: str, project_id: str, layout_id: str, limit: int = 50
    ) -> tuple[TrackingLayout, ...]: ...

    def delete(
        self,
        *,
        tenant_id: str,
        project_id: str,
        layout_id: str,
        actor_user_id: str,
        expected_revision: int,
    ) -> None: ...

    def set_availability(
        self,
        *,
        tenant_id: str,
        project_id: str,
        layout_id: str,
        actor_user_id: str,
        available_to: str,
        shared_user_id: str | None,
        expected_revision: int,
        now: datetime,
    ) -> TrackingLayout: ...


class SQLiteTrackingLayoutStore(TrackingLayoutStore):
    """One SQLite register per project, sharing the deployment's connection.

    ``initialize`` is ``IF NOT EXISTS``, so a restart is a no-op; the store is
    created at composition time exactly like ``SQLiteGlobalChangeStore``.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def initialize(self) -> None:
        with self._transaction():
            self.connection.executescript(_SCHEMA)

    # -- writes -----------------------------------------------------------
    def save(self, layout: TrackingLayout, *, now: datetime) -> TrackingLayout:
        """Append ``layout`` as the register's new head, or replay the current one.

        Returns the stored layout, whose revision is the authoritative one.
        """

        layout.validate()
        stamp = now.isoformat()
        canonical = layout.canonical()
        digest = _sha(canonical)
        document = json.dumps(layout.as_document(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        with self._transaction():
            head = self.connection.execute(
                "SELECT revision, canonical_sha256, owner_user_id FROM tracking_layouts"
                " WHERE tenant_id = ? AND project_id = ? AND layout_id = ?",
                (layout.tenant_id, layout.project_id, layout.layout_id),
            ).fetchone()
            if head is None:
                self._claim_name(layout, current_owner=None, current_name_key=None)
                created = layout.with_revision(layout.revision)
                self.connection.execute(
                    "INSERT INTO tracking_layouts (tenant_id, project_id, layout_id, name, name_key,"
                    " kind, owner_user_id, available_to, shared_user_id, revision, document_json,"
                    " canonical_sha256, created_by, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    _head_row(created, digest, document, stamp, stamp, created.owner_user_id),
                )
                self._append(created, digest, document, actor=layout.created_by or layout.owner_user_id, when=stamp)
                return created
            head_revision, head_digest, head_owner = int(head[0]), str(head[1]), str(head[2])
            if head_digest == digest and head_revision == layout.revision:
                # Identical content at the identical revision: a replay, not a new
                # revision. Nothing is appended, so a retried request is free.
                return self._read_row(
                    self.connection.execute(
                        "SELECT document_json, revision, owner_user_id FROM tracking_layouts"
                        " WHERE tenant_id = ? AND project_id = ? AND layout_id = ?",
                        (layout.tenant_id, layout.project_id, layout.layout_id),
                    ).fetchone(),
                    tenant_id=layout.tenant_id,
                    project_id=layout.project_id,
                )
            if head_owner != layout.owner_user_id:
                # The caller believes it owns a layout another user owns. Same
                # answer as "not visible": ownership is not a detail to leak.
                raise TrackingLayoutError("TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout.layout_id)
            if layout.revision != head_revision + 1:
                raise TrackingLayoutError(
                    "TRACKING_LAYOUT_REVISION_CONFLICT",
                    status=409,
                    detail=f"head={head_revision} submitted={layout.revision}",
                )
            self._claim_name(layout, current_owner=head_owner, current_name_key=_name_key(layout.name))
            updated = layout.with_revision(head_revision + 1)
            self.connection.execute(
                "UPDATE tracking_layouts SET name = ?, name_key = ?, kind = ?, available_to = ?,"
                " shared_user_id = ?, revision = ?, document_json = ?, canonical_sha256 = ?,"
                " updated_at = ? WHERE tenant_id = ? AND project_id = ? AND layout_id = ?",
                (
                    updated.name,
                    _name_key(updated.name),
                    updated.kind,
                    updated.available_to,
                    updated.shared_user_id,
                    updated.revision,
                    document,
                    digest,
                    stamp,
                    updated.tenant_id,
                    updated.project_id,
                    updated.layout_id,
                ),
            )
            self._append(updated, digest, document, actor=layout.created_by or head_owner, when=stamp)
            return updated

    def delete(
        self,
        *,
        tenant_id: str,
        project_id: str,
        layout_id: str,
        actor_user_id: str,
        expected_revision: int,
    ) -> None:
        """Remove the register entry. Revision history stays.

        p.374's Delete step has no undo, so the head goes; but the audit trail of
        what the layout contained is the only record that a shared layout existed,
        so ``tracking_layout_revisions`` is deliberately not touched.
        """

        with self._transaction():
            row = self.connection.execute(
                "SELECT owner_user_id, revision FROM tracking_layouts"
                " WHERE tenant_id = ? AND project_id = ? AND layout_id = ?",
                (tenant_id, project_id, layout_id),
            ).fetchone()
            if row is None:
                raise TrackingLayoutError("TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout_id)
            if str(row[0]) != actor_user_id:
                # Sharing says who may *open* a layout, never who may destroy it.
                raise TrackingLayoutError("TRACKING_LAYOUT_NOT_OWNER", status=403, detail=layout_id)
            if int(row[1]) != expected_revision:
                raise TrackingLayoutError(
                    "TRACKING_LAYOUT_REVISION_CONFLICT",
                    status=409,
                    detail=f"head={row[1]} submitted={expected_revision}",
                )
            self.connection.execute(
                "DELETE FROM tracking_layouts WHERE tenant_id = ? AND project_id = ? AND layout_id = ?",
                (tenant_id, project_id, layout_id),
            )

    def set_availability(
        self,
        *,
        tenant_id: str,
        project_id: str,
        layout_id: str,
        actor_user_id: str,
        available_to: str,
        shared_user_id: str | None,
        expected_revision: int,
        now: datetime,
    ) -> TrackingLayout:
        """Share/unshare without rewriting the layout body.

        The reference product changes availability through Save As (p.373), which
        is why this lands as a new revision of the same layout: the document did
        change, and an old revision must stay openable with the old audience.
        """

        stored = self.get(
            tenant_id=tenant_id, project_id=project_id, layout_id=layout_id, actor_user_id=actor_user_id
        )
        if stored.owner_user_id != actor_user_id:
            raise TrackingLayoutError("TRACKING_LAYOUT_NOT_OWNER", status=403, detail=layout_id)
        if stored.revision != expected_revision:
            raise TrackingLayoutError(
                "TRACKING_LAYOUT_REVISION_CONFLICT",
                status=409,
                detail=f"head={stored.revision} submitted={expected_revision}",
            )
        candidate = TrackingLayout(
            tenant_id=stored.tenant_id,
            project_id=stored.project_id,
            layout_id=stored.layout_id,
            name=stored.name,
            kind=stored.kind,
            owner_user_id=stored.owner_user_id,
            available_to=available_to,
            shared_user_id=shared_user_id,
            revision=stored.revision + 1,
            top=stored.top,
            bottom=stored.bottom,
            visibility_expand=stored.visibility_expand,
            group_sort=stored.group_sort,
            timescale=stored.timescale,
            layout_filter=stored.layout_filter,
            created_by=stored.created_by or actor_user_id,
            notes=stored.notes,
        )
        return self.save(candidate, now=now)

    # -- reads ------------------------------------------------------------
    def get(
        self, *, tenant_id: str, project_id: str, layout_id: str, actor_user_id: str
    ) -> TrackingLayout:
        row = self.connection.execute(
            "SELECT document_json, revision, owner_user_id FROM tracking_layouts"
            " WHERE tenant_id = ? AND project_id = ? AND layout_id = ?",
            (tenant_id, project_id, layout_id),
        ).fetchone()
        if row is None:
            raise TrackingLayoutError("TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout_id)
        layout = self._read_row(row, tenant_id=tenant_id, project_id=project_id)
        if not _visible_to(layout, actor_user_id):
            # Not visible is not found: the register must not confirm that a
            # layout a user may not open exists.
            raise TrackingLayoutError("TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout_id)
        return layout

    def list_visible(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        kind: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[TrackingLayout, ...]:
        if limit < 1 or limit > LIST_LIMIT_MAX:
            raise TrackingLayoutError("TRACKING_LAYOUT_LIMIT", status=400, detail=str(limit))
        sql = (
            "SELECT document_json, revision, owner_user_id FROM tracking_layouts"
            " WHERE tenant_id = ? AND project_id = ?"
            " AND (owner_user_id = ? OR available_to = 'all-users' OR shared_user_id = ?)"
        )
        args: list[object] = [tenant_id, project_id, actor_user_id, actor_user_id]
        if kind is not None:
            sql += " AND kind = ?"
            args.append(kind)
        sql += " ORDER BY name_key ASC LIMIT ?"
        args.append(limit)
        rows = self.connection.execute(sql, tuple(args)).fetchall()
        return tuple(
            self._read_row(row, tenant_id=tenant_id, project_id=project_id) for row in rows
        )

    def list_revisions(
        self, *, tenant_id: str, project_id: str, layout_id: str, limit: int = 50
    ) -> tuple[TrackingLayout, ...]:
        if limit < 1 or limit > LIST_LIMIT_MAX:
            raise TrackingLayoutError("TRACKING_LAYOUT_LIMIT", status=400, detail=str(limit))
        rows = self.connection.execute(
            "SELECT document_json, revision, actor_user_id FROM tracking_layout_revisions"
            " WHERE tenant_id = ? AND project_id = ? AND layout_id = ?"
            " ORDER BY revision DESC LIMIT ?",
            (tenant_id, project_id, layout_id, limit),
        ).fetchall()
        return tuple(
            _layout_from_stored(
                json.loads(str(row[0])),
                tenant_id=tenant_id,
                project_id=project_id,
                revision=int(row[1]),
                owner_user_id=str(row[2]),
            )
            for row in rows
        )

    # -- helpers ----------------------------------------------------------
    def _claim_name(
        self, layout: TrackingLayout, *, current_owner: str | None, current_name_key: str | None
    ) -> None:
        row = self.connection.execute(
            "SELECT layout_id, owner_user_id FROM tracking_layouts"
            " WHERE tenant_id = ? AND project_id = ? AND owner_user_id = ? AND name_key = ?",
            (layout.tenant_id, layout.project_id, layout.owner_user_id, _name_key(layout.name)),
        ).fetchone()
        if row is None:
            return
        if current_name_key is not None and str(row[0]) == layout.layout_id and current_owner == layout.owner_user_id:
            return
        raise TrackingLayoutError("TRACKING_LAYOUT_NAME_TAKEN", status=409, detail=layout.name)

    def _append(
        self, layout: TrackingLayout, digest: str, document: str, *, actor: str, when: str
    ) -> None:
        self.connection.execute(
            "INSERT INTO tracking_layout_revisions (tenant_id, project_id, layout_id, revision,"
            " document_json, canonical_sha256, actor_user_id, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                layout.tenant_id,
                layout.project_id,
                layout.layout_id,
                layout.revision,
                document,
                digest,
                actor,
                when,
            ),
        )

    def _read_row(
        self, row: Any, *, tenant_id: str, project_id: str
    ) -> TrackingLayout:
        document = json.loads(str(row[0]))
        return _layout_from_stored(
            document,
            tenant_id=tenant_id,
            project_id=project_id,
            revision=int(row[1]),
            owner_user_id=str(row[2]),
        )

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        caller_owns: bool = self.connection.in_transaction
        if caller_owns:
            yield
            return
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            if self.connection.in_transaction:
                self.connection.rollback()
            raise
        else:
            self.connection.commit()


_PG_SCHEMA: tuple[str, ...] = (
    """CREATE TABLE IF NOT EXISTS tracking_layouts (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        layout_id TEXT NOT NULL,
        name TEXT NOT NULL,
        name_key TEXT NOT NULL,
        kind TEXT NOT NULL,
        owner_user_id TEXT NOT NULL,
        available_to TEXT NOT NULL,
        shared_user_id TEXT,
        revision BIGINT NOT NULL,
        document_json TEXT NOT NULL,
        canonical_sha256 TEXT NOT NULL,
        created_by TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (tenant_id, project_id, layout_id)
    )""",
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_tracking_layouts_name "
    "ON tracking_layouts (tenant_id, project_id, owner_user_id, name_key)",
    "CREATE INDEX IF NOT EXISTS ix_tracking_layouts_visible "
    "ON tracking_layouts (tenant_id, project_id, available_to, shared_user_id)",
    """CREATE TABLE IF NOT EXISTS tracking_layout_revisions (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        layout_id TEXT NOT NULL,
        revision BIGINT NOT NULL,
        document_json TEXT NOT NULL,
        canonical_sha256 TEXT NOT NULL,
        actor_user_id TEXT NOT NULL,
        created_at TEXT NOT NULL,
        PRIMARY KEY (tenant_id, project_id, layout_id, revision)
    )""",
)


class PostgresTrackingLayoutStore(TrackingLayoutStore):
    """The same register on the deployment's request-scoped PostgreSQL connection.

    Every rule is the SQLite twin's rule -- append-only revisions, replay on an
    identical document at an identical revision, ``TRACKING_LAYOUT_REVISION_CONFLICT``
    on a stale one, "not visible" answered as "not found", and only the owner allowed
    to destroy a layout. Only three things differ, and none of them is a decision:

    * ``%s`` placeholders instead of ``?`` (psycopg's paramstyle).
    * the transaction enters through :func:`~construction_pm.register_transaction.transaction_scope`,
      which joins the request boundary as a savepoint instead of issuing SQLite's
      ``BEGIN IMMEDIATE``; the boundary stays the only committer.
    * no ``executescript``, and no DDL from route composition: the relations arrive
      with ``deployment/migrations.py`` step 49, so a boot cannot create tables.

    Like :class:`PostgresGlobalChangeStore`, this class is keyed on the repository the
    composition was handed rather than on a connection type it cannot inspect at
    composition time.
    """

    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        """Create the register, statement by statement and idempotently.

        Called from the migration step, which owns the surrounding transaction, so this
        never commits.
        """

        for statement in _PG_SCHEMA:
            self.connection.execute(statement)

    # -- writes -----------------------------------------------------------
    def save(self, layout: TrackingLayout, *, now: datetime) -> TrackingLayout:
        layout.validate()
        stamp = now.isoformat()
        canonical = layout.canonical()
        digest = _sha(canonical)
        document = json.dumps(
            layout.as_document(), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        with self._transaction():
            head = self.connection.execute(
                "SELECT revision, canonical_sha256, owner_user_id FROM tracking_layouts"
                " WHERE tenant_id = %s AND project_id = %s AND layout_id = %s",
                (layout.tenant_id, layout.project_id, layout.layout_id),
            ).fetchone()
            if head is None:
                self._claim_name(layout, current_owner=None, current_name_key=None)
                created = layout.with_revision(layout.revision)
                self.connection.execute(
                    "INSERT INTO tracking_layouts (tenant_id, project_id, layout_id, name, name_key,"
                    " kind, owner_user_id, available_to, shared_user_id, revision, document_json,"
                    " canonical_sha256, created_by, created_at, updated_at)"
                    " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    _head_row(created, digest, document, stamp, stamp, created.owner_user_id),
                )
                self._append(
                    created, digest, document, actor=layout.created_by or layout.owner_user_id, when=stamp
                )
                return created
            head_revision, head_digest, head_owner = int(str(head[0])), str(head[1]), str(head[2])
            if head_digest == digest and head_revision == layout.revision:
                # Identical content at the identical revision: a replay, not a new
                # revision, so the retry costs the history nothing.
                return self._read_row(
                    self.connection.execute(
                        "SELECT document_json, revision, owner_user_id FROM tracking_layouts"
                        " WHERE tenant_id = %s AND project_id = %s AND layout_id = %s",
                        (layout.tenant_id, layout.project_id, layout.layout_id),
                    ).fetchone(),
                    tenant_id=layout.tenant_id,
                    project_id=layout.project_id,
                )
            if head_owner != layout.owner_user_id:
                raise TrackingLayoutError("TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout.layout_id)
            if layout.revision != head_revision + 1:
                raise TrackingLayoutError(
                    "TRACKING_LAYOUT_REVISION_CONFLICT",
                    status=409,
                    detail=f"head={head_revision} submitted={layout.revision}",
                )
            self._claim_name(layout, current_owner=head_owner, current_name_key=_name_key(layout.name))
            updated = layout.with_revision(head_revision + 1)
            self.connection.execute(
                "UPDATE tracking_layouts SET name = %s, name_key = %s, kind = %s, available_to = %s,"
                " shared_user_id = %s, revision = %s, document_json = %s, canonical_sha256 = %s,"
                " updated_at = %s WHERE tenant_id = %s AND project_id = %s AND layout_id = %s",
                (
                    updated.name,
                    _name_key(updated.name),
                    updated.kind,
                    updated.available_to,
                    updated.shared_user_id,
                    updated.revision,
                    document,
                    digest,
                    stamp,
                    updated.tenant_id,
                    updated.project_id,
                    updated.layout_id,
                ),
            )
            self._append(updated, digest, document, actor=layout.created_by or head_owner, when=stamp)
            return updated

    def delete(
        self,
        *,
        tenant_id: str,
        project_id: str,
        layout_id: str,
        actor_user_id: str,
        expected_revision: int,
    ) -> None:
        with self._transaction():
            row = self.connection.execute(
                "SELECT owner_user_id, revision FROM tracking_layouts"
                " WHERE tenant_id = %s AND project_id = %s AND layout_id = %s",
                (tenant_id, project_id, layout_id),
            ).fetchone()
            if row is None:
                raise TrackingLayoutError("TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout_id)
            if str(row[0]) != actor_user_id:
                raise TrackingLayoutError("TRACKING_LAYOUT_NOT_OWNER", status=403, detail=layout_id)
            if int(str(row[1])) != expected_revision:
                raise TrackingLayoutError(
                    "TRACKING_LAYOUT_REVISION_CONFLICT",
                    status=409,
                    detail=f"head={row[1]} submitted={expected_revision}",
                )
            self.connection.execute(
                "DELETE FROM tracking_layouts WHERE tenant_id = %s AND project_id = %s AND layout_id = %s",
                (tenant_id, project_id, layout_id),
            )

    def set_availability(
        self,
        *,
        tenant_id: str,
        project_id: str,
        layout_id: str,
        actor_user_id: str,
        available_to: str,
        shared_user_id: str | None,
        expected_revision: int,
        now: datetime,
    ) -> TrackingLayout:
        stored = self.get(
            tenant_id=tenant_id, project_id=project_id, layout_id=layout_id, actor_user_id=actor_user_id
        )
        if stored.owner_user_id != actor_user_id:
            raise TrackingLayoutError("TRACKING_LAYOUT_NOT_OWNER", status=403, detail=layout_id)
        if stored.revision != expected_revision:
            raise TrackingLayoutError(
                "TRACKING_LAYOUT_REVISION_CONFLICT",
                status=409,
                detail=f"head={stored.revision} submitted={expected_revision}",
            )
        candidate = TrackingLayout(
            tenant_id=stored.tenant_id,
            project_id=stored.project_id,
            layout_id=stored.layout_id,
            name=stored.name,
            kind=stored.kind,
            owner_user_id=stored.owner_user_id,
            available_to=available_to,
            shared_user_id=shared_user_id,
            revision=stored.revision + 1,
            top=stored.top,
            bottom=stored.bottom,
            visibility_expand=stored.visibility_expand,
            group_sort=stored.group_sort,
            timescale=stored.timescale,
            layout_filter=stored.layout_filter,
            created_by=stored.created_by or actor_user_id,
            notes=stored.notes,
        )
        return self.save(candidate, now=now)

    # -- reads ------------------------------------------------------------
    def get(
        self, *, tenant_id: str, project_id: str, layout_id: str, actor_user_id: str
    ) -> TrackingLayout:
        row = self.connection.execute(
            "SELECT document_json, revision, owner_user_id FROM tracking_layouts"
            " WHERE tenant_id = %s AND project_id = %s AND layout_id = %s",
            (tenant_id, project_id, layout_id),
        ).fetchone()
        if row is None:
            raise TrackingLayoutError("TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout_id)
        layout = self._read_row(row, tenant_id=tenant_id, project_id=project_id)
        if not _visible_to(layout, actor_user_id):
            raise TrackingLayoutError("TRACKING_LAYOUT_NOT_FOUND", status=404, detail=layout_id)
        return layout

    def list_visible(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        kind: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> tuple[TrackingLayout, ...]:
        if limit < 1 or limit > LIST_LIMIT_MAX:
            raise TrackingLayoutError("TRACKING_LAYOUT_LIMIT", status=400, detail=str(limit))
        sql = (
            "SELECT document_json, revision, owner_user_id FROM tracking_layouts"
            " WHERE tenant_id = %s AND project_id = %s"
            " AND (owner_user_id = %s OR available_to = 'all-users' OR shared_user_id = %s)"
        )
        args: list[object] = [tenant_id, project_id, actor_user_id, actor_user_id]
        if kind is not None:
            sql += " AND kind = %s"
            args.append(kind)
        sql += " ORDER BY name_key ASC LIMIT %s"
        args.append(limit)
        rows = self.connection.execute(sql, tuple(args)).fetchall()
        return tuple(
            self._read_row(row, tenant_id=tenant_id, project_id=project_id) for row in rows
        )

    def list_revisions(
        self, *, tenant_id: str, project_id: str, layout_id: str, limit: int = 50
    ) -> tuple[TrackingLayout, ...]:
        if limit < 1 or limit > LIST_LIMIT_MAX:
            raise TrackingLayoutError("TRACKING_LAYOUT_LIMIT", status=400, detail=str(limit))
        rows = self.connection.execute(
            "SELECT document_json, revision, actor_user_id FROM tracking_layout_revisions"
            " WHERE tenant_id = %s AND project_id = %s AND layout_id = %s"
            " ORDER BY revision DESC LIMIT %s",
            (tenant_id, project_id, layout_id, limit),
        ).fetchall()
        return tuple(
            _layout_from_stored(
                json.loads(str(row[0])),
                tenant_id=tenant_id,
                project_id=project_id,
                revision=int(str(row[1])),
                owner_user_id=str(row[2]),
            )
            for row in rows
        )

    # -- helpers ----------------------------------------------------------
    def _claim_name(
        self, layout: TrackingLayout, *, current_owner: str | None, current_name_key: str | None
    ) -> None:
        row = self.connection.execute(
            "SELECT layout_id, owner_user_id FROM tracking_layouts"
            " WHERE tenant_id = %s AND project_id = %s AND owner_user_id = %s AND name_key = %s",
            (layout.tenant_id, layout.project_id, layout.owner_user_id, _name_key(layout.name)),
        ).fetchone()
        if row is None:
            return
        if (
            current_name_key is not None
            and str(row[0]) == layout.layout_id
            and current_owner == layout.owner_user_id
        ):
            return
        raise TrackingLayoutError("TRACKING_LAYOUT_NAME_TAKEN", status=409, detail=layout.name)

    def _append(
        self, layout: TrackingLayout, digest: str, document: str, *, actor: str, when: str
    ) -> None:
        self.connection.execute(
            "INSERT INTO tracking_layout_revisions (tenant_id, project_id, layout_id, revision,"
            " document_json, canonical_sha256, actor_user_id, created_at)"
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                layout.tenant_id,
                layout.project_id,
                layout.layout_id,
                layout.revision,
                document,
                digest,
                actor,
                when,
            ),
        )

    def _read_row(self, row: Any, *, tenant_id: str, project_id: str) -> TrackingLayout:
        document = json.loads(str(row[0]))
        return _layout_from_stored(
            document,
            tenant_id=tenant_id,
            project_id=project_id,
            revision=int(str(row[1])),
            owner_user_id=str(row[2]),
        )

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        with transaction_scope(self.connection):
            yield


def _head_row(
    layout: TrackingLayout, digest: str, document: str, created_at: str, updated_at: str, created_by: str
) -> tuple[object, ...]:
    return (
        layout.tenant_id,
        layout.project_id,
        layout.layout_id,
        layout.name,
        _name_key(layout.name),
        layout.kind,
        layout.owner_user_id,
        layout.available_to,
        layout.shared_user_id,
        layout.revision,
        document,
        digest,
        created_by,
        created_at,
        updated_at,
    )


def _visible_to(layout: TrackingLayout, actor_user_id: str) -> bool:
    return (
        layout.owner_user_id == actor_user_id
        or layout.available_to == "all-users"
        or layout.shared_user_id == actor_user_id
    )


def _name_key(name: str) -> str:
    """Case- and space-folded name, so two owners each get their own ``Night``."""

    return " ".join(name.strip().casefold().split())


def _layout_from_stored(
    document: Mapping[str, Any],
    *,
    tenant_id: str,
    project_id: str,
    revision: int,
    owner_user_id: str,
) -> TrackingLayout:
    """Rebuild a layout from its stored document.

    The document is the single serialized form (``TrackingLayout.as_document``),
    so this is that method read backwards rather than a second schema.
    """

    kind = str(document.get("kind", ""))
    return TrackingLayout(
        tenant_id=tenant_id,
        project_id=project_id,
        layout_id=str(document.get("layout_id", "")),
        name=str(document.get("name", "")),
        kind=kind,
        owner_user_id=owner_user_id,
        available_to=str(document.get("available_to", "current-user")),
        shared_user_id=document.get("shared_user_id"),
        revision=revision,
        top=pane_from_payload(document.get("top"), side="top", default_pane="table"),
        bottom=pane_from_payload(document.get("bottom"), side="bottom", default_pane="hidden"),
        visibility_expand=str(document.get("visibility_expand", "highest")),
        group_sort=_stored_group_sort(document.get("group_sort")),
        timescale=_stored_timescale(document.get("timescale")),
        layout_filter=filter_from_payload(document.get("filter")),
        created_by=str(document.get("created_by", "")) or owner_user_id,
        notes=document.get("notes"),
    )


def _stored_group_sort(payload: object) -> GroupSort:
    if not isinstance(payload, Mapping):
        return GroupSort()
    return GroupSort(
        standard=str(payload.get("standard", "none")),
        sort=str(payload.get("sort", "start")),
        direction=str(payload.get("direction", "asc")),
    )


def _stored_timescale(payload: object) -> Timescale:
    if not isinstance(payload, Mapping):
        return Timescale()
    return Timescale(
        major=str(payload.get("major", "month")),
        minor=str(payload.get("minor", "week")),
        date_format=str(payload.get("date_format", "yyyy-MM-dd")),
    )


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


__all__ = [
    "DEFAULT_LIST_LIMIT",
    "LIST_LIMIT_MAX",
    "PostgresTrackingLayoutStore",
    "SQLiteTrackingLayoutStore",
    "TrackingLayoutStore",
    "_name_key",
]
