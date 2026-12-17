"""Tracking-layout register service: save, open, share, copy, export, delete.

This is the lifecycle TRK-001 lists as blocked on an external system
(``WIRED_READ (four tracking views); BLOCKED_EXTERNAL (layout
save/open/share/import/export/delete)``) and TRK-002 lists as untested, in the one
place CUBI can actually close it: a server-side register behind the project's own
HTTP boundary.

Help basis (G57535-02 Ch.8, ``docs/reference/help/engineering-v26/pages.txt``):

* p.373 "Open a tracking layout" -- the register answers with the named layouts a
  user may open, and nothing else.
* p.373 "Types of tracking layouts" -- the New dialog offers exactly the four
  kinds; :meth:`TrackingLayoutService.catalogue` returns them so the window never
  invents a fifth.
* p.373 "Share a layout with other users" + p.374 "Save a tracking layout" --
  Save As makes a copy under a new name and a new audience; availability of an
  existing layout is a revision of that layout, not a side table.
* p.374 "Export a tracking layout" / "Import a tracking layout" -- the exchange
  document is presentation only. An imported layout belongs to the importing user
  at revision 0 in *their* project, so a file cannot carry a tenant, a project, or
  another owner's rows.
* p.374 "Delete a tracking layout" -- delete removes the register entry; stored
  revisions are kept (see the store's note on the audit trail).

Authorization is not decided here. The caller (the HTTP router) has already
applied the Module Access gate, the ``global.edit_global_tracking_layouts`` box,
and the coarse role bridge; this service enforces only what a *register* must
know: a layout is visible to its owner, to everyone it was shared with, or to all
users -- and only its owner may change or destroy it.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any, Mapping, Protocol

from .tracking_layout import (
    KIND_TOP_PANE,
    LAYOUT_AVAILABILITY,
    LAYOUT_KINDS,
    TRACKING_LAYOUT_CONTRACT,
    TrackingLayout,
    TrackingLayoutError,
    layout_from_exchange_document,
    layout_from_payload,
    to_exchange_document,
)
from .tracking_layout_persistence import DEFAULT_LIST_LIMIT, TrackingLayoutStore

LAYOUT_ID_PREFIX = "tl-"
LAYOUT_ID_BYTES = 8

# The New dialog's four choices, with the pane each kind forces (p.373/p.382).
KIND_CATALOGUE: tuple[dict[str, object], ...] = tuple(
    {"kind": kind, "top_pane": KIND_TOP_PANE[kind], "bottom_panes": ("profile", "spreadsheet", "hidden")}
    for kind in LAYOUT_KINDS
)


class AuditRecorder(Protocol):
    def record(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_kind: str,
        entity_id: str | None = None,
        detail: dict[str, object] | None = None,
    ) -> None: ...


class TrackingLayoutService:
    """One project's tracking-layout register, validated and append-only."""

    def __init__(
        self,
        *,
        store: TrackingLayoutStore,
        clock: Any | None = None,
        audit_recorder: AuditRecorder | None = None,
    ) -> None:
        self._store = store
        self._clock = clock
        self._audit_recorder = audit_recorder

    # -- reads -----------------------------------------------------------
    def catalogue(self) -> dict[str, Any]:
        """Kinds, panes and availability values this build understands."""

        return {
            "contract_version": TRACKING_LAYOUT_CONTRACT,
            "kind": "tracking_layout_catalogue",
            "kinds": list(KIND_CATALOGUE),
            "availability": list(LAYOUT_AVAILABILITY),
        }

    def list_layouts(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        kind: str | None = None,
        limit: int = DEFAULT_LIST_LIMIT,
    ) -> dict[str, Any]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id, actor_id=actor_id)
        if kind is not None and kind not in LAYOUT_KINDS:
            raise TrackingLayoutError("TRACKING_LAYOUT_KIND", detail=kind)
        layouts = self._store.list_visible(
            tenant_id=tenant_id, project_id=project_id, actor_user_id=actor_id, kind=kind, limit=limit
        )
        return {
            "contract_version": TRACKING_LAYOUT_CONTRACT,
            "kind": "tracking_layout_list",
            "layouts": [layout.as_entry() for layout in layouts],
        }

    def open_layout(
        self, *, tenant_id: str, project_id: str, actor_id: str, layout_id: str
    ) -> dict[str, Any]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id, actor_id=actor_id)
        layout = self._store.get(
            tenant_id=tenant_id, project_id=project_id, layout_id=layout_id, actor_user_id=actor_id
        )
        return {
            "contract_version": TRACKING_LAYOUT_CONTRACT,
            "kind": "tracking_layout_document",
            "layout": layout.as_document(),
            "visibility": layout.visibility(),
        }

    def revisions(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        layout_id: str,
        limit: int = 50,
    ) -> dict[str, Any]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id, actor_id=actor_id)
        # Reading history requires the same visibility as opening the layout.
        self._store.get(
            tenant_id=tenant_id, project_id=project_id, layout_id=layout_id, actor_user_id=actor_id
        )
        stored = self._store.list_revisions(
            tenant_id=tenant_id, project_id=project_id, layout_id=layout_id, limit=limit
        )
        return {
            "contract_version": TRACKING_LAYOUT_CONTRACT,
            "kind": "tracking_layout_revisions",
            "layout_id": layout_id,
            "revisions": [layout.as_document() for layout in stored],
        }

    def export_layout(
        self, *, tenant_id: str, project_id: str, actor_id: str, layout_id: str
    ) -> dict[str, Any]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id, actor_id=actor_id)
        layout = self._store.get(
            tenant_id=tenant_id, project_id=project_id, layout_id=layout_id, actor_user_id=actor_id
        )
        return to_exchange_document(layout)

    # -- writes ----------------------------------------------------------
    def save_layout(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        payload: Mapping[str, Any],
        layout_id: str | None = None,
    ) -> dict[str, Any]:
        """Create (no ``layout_id``) or update the head of one layout."""

        self._require_scope(tenant_id=tenant_id, project_id=project_id, actor_id=actor_id)
        identifier = layout_id or self._new_id()
        revision = payload.get("revision", 0)
        if not isinstance(revision, int) or isinstance(revision, bool):
            raise TrackingLayoutError("TRACKING_LAYOUT_REVISION", detail=repr(revision))
        if layout_id is None and revision != 0:
            # A new layout has no history to be stale against.
            raise TrackingLayoutError("TRACKING_LAYOUT_REVISION", detail=str(revision))
        layout = layout_from_payload(
            payload,
            tenant_id=tenant_id,
            project_id=project_id,
            owner_user_id=actor_id,
            layout_id=identifier,
            revision=revision,
            created_by=actor_id,
        )
        stored = self._store.save(layout, now=self._now())
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="tracking_layout.saved",
            entity_id=stored.layout_id,
            detail={"kind": stored.kind, "revision": stored.revision, "available_to": stored.available_to},
        )
        return {
            "contract_version": TRACKING_LAYOUT_CONTRACT,
            "kind": "tracking_layout_document",
            "layout": stored.as_document(),
            "visibility": stored.visibility(),
        }

    def save_as(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        layout_id: str,
        name: str,
        available_to: str,
        shared_user_id: str | None = None,
    ) -> dict[str, Any]:
        """p.373: copy an existing layout under a new name and audience.

        The copy starts at revision 0 and is owned by the copying user, because
        Save As creates a layout rather than editing the one it was taken from --
        which is also how a layout reaches "Another User" without rewriting the
        original's history.
        """

        self._require_scope(tenant_id=tenant_id, project_id=project_id, actor_id=actor_id)
        source = self._store.get(
            tenant_id=tenant_id, project_id=project_id, layout_id=layout_id, actor_user_id=actor_id
        )
        copy = TrackingLayout(
            tenant_id=tenant_id,
            project_id=project_id,
            layout_id=self._new_id(),
            name=name,
            kind=source.kind,
            owner_user_id=actor_id,
            available_to=available_to,
            shared_user_id=shared_user_id,
            revision=0,
            top=source.top,
            bottom=source.bottom,
            visibility_expand=source.visibility_expand,
            group_sort=source.group_sort,
            timescale=source.timescale,
            layout_filter=source.layout_filter,
            created_by=actor_id,
            notes=source.notes,
        )
        copy.validate()
        stored = self._store.save(copy, now=self._now())
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="tracking_layout.copied",
            entity_id=stored.layout_id,
            detail={"from": source.layout_id, "available_to": stored.available_to},
        )
        return {
            "contract_version": TRACKING_LAYOUT_CONTRACT,
            "kind": "tracking_layout_document",
            "layout": stored.as_document(),
            "visibility": stored.visibility(),
        }

    def share_layout(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        layout_id: str,
        available_to: str,
        shared_user_id: str | None = None,
        expected_revision: int,
    ) -> dict[str, Any]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id, actor_id=actor_id)
        stored = self._store.set_availability(
            tenant_id=tenant_id,
            project_id=project_id,
            layout_id=layout_id,
            actor_user_id=actor_id,
            available_to=available_to,
            shared_user_id=shared_user_id,
            expected_revision=expected_revision,
            now=self._now(),
        )
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="tracking_layout.shared",
            entity_id=stored.layout_id,
            detail={"available_to": stored.available_to, "shared_user_id": stored.shared_user_id, "revision": stored.revision},
        )
        return {
            "contract_version": TRACKING_LAYOUT_CONTRACT,
            "kind": "tracking_layout_document",
            "layout": stored.as_document(),
            "visibility": stored.visibility(),
        }

    def delete_layout(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        layout_id: str,
        expected_revision: int,
    ) -> dict[str, Any]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id, actor_id=actor_id)
        self._store.delete(
            tenant_id=tenant_id,
            project_id=project_id,
            layout_id=layout_id,
            actor_user_id=actor_id,
            expected_revision=expected_revision,
        )
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="tracking_layout.deleted",
            entity_id=layout_id,
        )
        return {
            "contract_version": TRACKING_LAYOUT_CONTRACT,
            "kind": "tracking_layout_deleted",
            "layout_id": layout_id,
        }

    def import_layout(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        document: object,
    ) -> dict[str, Any]:
        self._require_scope(tenant_id=tenant_id, project_id=project_id, actor_id=actor_id)
        layout = layout_from_exchange_document(
            document,
            tenant_id=tenant_id,
            project_id=project_id,
            owner_user_id=actor_id,
            layout_id=self._new_id(),
            created_by=actor_id,
        )
        stored = self._store.save(layout, now=self._now())
        self._record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_id,
            action="tracking_layout.imported",
            entity_id=stored.layout_id,
            detail={"kind": stored.kind, "name": stored.name},
        )
        return {
            "contract_version": TRACKING_LAYOUT_CONTRACT,
            "kind": "tracking_layout_document",
            "layout": stored.as_document(),
            "visibility": stored.visibility(),
        }

    # -- helpers ---------------------------------------------------------
    @staticmethod
    def _require_scope(*, tenant_id: str, project_id: str, actor_id: str) -> None:
        if not tenant_id or not project_id or not actor_id:
            raise TrackingLayoutError("TRACKING_LAYOUT_SCOPE_REQUIRED", status=403, detail=tenant_id or project_id)

    @staticmethod
    def _new_id() -> str:
        return LAYOUT_ID_PREFIX + secrets.token_hex(LAYOUT_ID_BYTES)

    def _now(self) -> datetime:
        if self._clock is not None:
            return self._clock.now()
        return datetime.now()

    def _record(
        self,
        *,
        tenant_id: str,
        project_id: str,
        actor_user_id: str,
        action: str,
        entity_id: str,
        detail: dict[str, object] | None = None,
    ) -> None:
        """Best-effort central audit; an audit failure never fails the write."""

        recorder = self._audit_recorder
        if recorder is None:
            return
        try:
            recorder.record(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
                action=action,
                entity_kind="tracking_layout",
                entity_id=entity_id,
                detail=detail,
            )
        except Exception:  # noqa: BLE001 - same policy as the lifecycle routes
            return


__all__ = [
    "KIND_CATALOGUE",
    "LAYOUT_ID_BYTES",
    "LAYOUT_ID_PREFIX",
    "AuditRecorder",
    "TrackingLayoutService",
]
