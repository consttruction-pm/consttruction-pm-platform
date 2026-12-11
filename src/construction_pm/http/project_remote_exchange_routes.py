"""HTTP boundary for the remote-project exchange wizard (Help v26 ch.13, UTIL-002c).

Namespace: ``/api/projects/<id>/p6/remote-exchange[…]``.

| Method | Path | Meaning | Help |
| --- | --- | --- | --- |
| GET | ``/p6/remote-exchange/catalogue`` | the four procedures, their windows, their rules | pp.1-4 |
| POST | ``/p6/remote-exchange/sessions`` | open a wizard document | p.2 |
| GET | ``/p6/remote-exchange/sessions/<sid>`` | read the document back | p.2 |
| PUT | ``/p6/remote-exchange/sessions/<sid>`` | change the selection, target or options | pp.2-4 |
| POST | ``/p6/remote-exchange/sessions/<sid>/advance`` | the Prev / Next buttons | pp.2, 4 |
| POST | ``/p6/remote-exchange/sessions/<sid>/preview`` | what Finish would do, without doing it | pp.1, 3 |
| POST | ``/p6/remote-exchange/sessions/<sid>/apply`` | Finish: the exchange itself | pp.2-4 |
| DELETE | ``/p6/remote-exchange/sessions/<sid>`` | abandon the wizard | — |

Contract: ``p6-remote-exchange.v1`` (:mod:`construction_pm.p6_remote_exchange`). As in every other
family here, this module is transport, session resolution and authorization, and it decides nothing
of its own: the window order and the selection rules belong to that contract, the project rows are
serialised by the existing interchange API (:class:`construction_pm.p6_interchange_api.P6InterchangeAPI`)
rather than a second codec, and the exclusive lease is taken through the existing
``ProjectLifecycleAPI.set_project_checkout``, which is what
:func:`construction_pm.project_checkout.require_project_write_ownership` already reads at every
write site. Check-out and Import/Export therefore cannot disagree about the payload, and the wizard
cannot mint a lease the rest of the product ignores.

Three decisions belong in the commit message rather than only in code:

* **"To check out a project, it must be open" is checked here, not in the body.** The client's
  ``project_ids`` are re-resolved against the session with ``get_project``, so a wizard cannot
  export a project nobody opened, and the refusal names the ids that failed (p.2 tells the user to
  open the project and restart the wizard — the contract refuses instead of quietly queuing).
* **Finish is the only write in this family.** p.3 is explicit that changing the General-tab status
  "does not export project information or import updated project information", so every read surface
  carries ``status_field_exchanges_data: false`` and the lease moves only under ``apply``.
* **A document dies with the session.** Help describes no draft that survives a wizard, so the
  state is in-process with an expiry and needs no migration.
* **``connected_to_eppm`` is navigation state, not a privilege.** p.3 makes the Currency Type window
  appear "If you are connected to a P6 EPPM database", which is a fact about the client's connection
  that no server-side authority here can observe; the flag therefore only decides whether the wizard
  may step onto that window, and nothing in ``apply`` reads it as permission.

Permission basis: Administration Guide G57530-01 has no "check out a project" box — the catalogue in
:mod:`construction_pm.privilege_gates` carries its privileges and none of them is that — so the
exchange is gated by the box that owns the data Finish moves. That is the body-decides pattern the
activity-operations and global-change-definitions families already use, spelled out in
:func:`construction_pm.privilege_gates.route_privilege`.
"""

from __future__ import annotations

import base64
import json
import uuid
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import unquote, urlsplit

from ..application.authorization import (
    AuthorizationError,
    Permission,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from ..application.project_lifecycle import ProjectLifecycleError, SessionError
from ..backend_p0.models import BackendScope
from ..p6_mapping_registry import P6MappingFormat
from ..p6_remote_exchange import (
    DELETE_UNREFERENCED_SCOPE,
    GLOBAL_DATA_TYPES,
    LOCAL_DATABASE_SUFFIX,
    STATUS_CHANGE_EXCHANGES_DATA,
    CheckInConsequence,
    CheckOutConsequence,
    CONTRACT_ID,
    ExchangeError,
    HELP_HEADINGS,
    ImportAction,
    LocalDatabaseCredential,
    Procedure,
    ProjectSelection,
    RemoteExchangeDocument,
    Target,
    WizardSteps,
)
from ..privilege_gates import (
    ENGINEERING_MODULE,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    denial_detail,
    is_engineering_path,
    module_denial_detail,
    route_privilege,
)

SESSION_COOKIE = "cp_session"
REMOTE_EXCHANGE_NAMESPACE = "remote-exchange"

#: A draft lives as long as someone filling the wizard in reasonably needs, and no longer. Help
#: gives no draft a life outside the wizard, so expiry is the honest end of the document's life.
SESSION_TTL = timedelta(minutes=15)

#: p.1 orders the two halves of Finish differently, and the order is not cosmetic.
_APPLY_EXPORT_THEN_LEASE = "export-then-lease"
_APPLY_IMPORT_THEN_RELEASE = "import-then-release"


class SessionGateway(Protocol):
    """The lifecycle API surface this router needs — all four exist on ``ProjectLifecycleAPI``.

    ``get_project`` is the one that makes the p.2 open-project rule real: it opens the project in
    the session and returns its summary, which is where ``checkout_state`` and ``checked_out_by``
    come from. The router never takes either fact from the request body.
    """

    def get_session(self, session_id: str, *, now: datetime) -> Any: ...

    def open_project(self, session_id: str, project_id: str, *, now: datetime) -> Any: ...

    def get_project(self, session_id: str, project_id: str, *, now: datetime) -> Any: ...

    def set_project_checkout(
        self,
        session_id: str,
        project_id: str,
        *,
        checked_out: bool,
        expected_revision: int,
        now: datetime,
    ) -> Any: ...


class InterchangeGateway(Protocol):
    """``P6InterchangeAPI``, under the keyword names it already answers to."""

    def export_document(
        self,
        *,
        scope: BackendScope,
        format: P6MappingFormat,
        values: Any,
        extensions: Any,
        auth_context: Any,
    ) -> dict[str, Any]: ...

    def import_document(
        self,
        *,
        scope: BackendScope,
        format: P6MappingFormat,
        payload: Any,
        auth_context: Any,
    ) -> dict[str, Any]: ...


class MutationGate(Protocol):
    """Administration API surface: the Module Access switch and the privilege matrix."""

    def module_gate(self, *, user_id: str, tenant_id: str, roles: Any) -> Any: ...

    def mutation_gate(self, auth: Any, *, route: Any) -> Any: ...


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


class _Draft:
    """One in-flight wizard, bound to the session, scope and actor that opened it.

    ``revisions`` is the configuration revision each selected project was last read at. The lease is
    an optimistic-concurrency write, so Finish spends the token the wizard actually saw rather than
    one the client typed or a constant that silently skips the guard.
    """

    def __init__(
        self,
        document: RemoteExchangeDocument,
        *,
        session_id: str,
        tenant_id: str,
        project_id: str,
        actor_id: str,
        now: datetime,
        revisions: dict[str, int] | None = None,
    ) -> None:
        self.document = document
        self.session_id = session_id
        self.tenant_id = tenant_id
        self.project_id = project_id
        self.actor_id = actor_id
        self.revisions = dict(revisions or {})
        self.created_at = now
        self.expires_at = now + SESSION_TTL

    def expired(self, now: datetime) -> bool:
        return now >= self.expires_at


def catalogue() -> dict[str, Any]:
    """The four procedures as Help orders their windows, plus the rules the UI has to carry.

    Titles and pages come from :data:`construction_pm.p6_remote_exchange.HELP_HEADINGS`, which the
    contract's suite greps out of the corpus. A route family may not invent a window name or cite a
    page its own chapter does not carry, and this is where that would have happened.
    """

    return {
        "contract_version": CONTRACT_ID,
        "kind": "remote_exchange_catalogue",
        "procedures": [
            {
                "id": procedure.value,
                "title": HELP_HEADINGS[procedure][0],
                "help_page": HELP_HEADINGS[procedure][1],
                "windows": list(WizardSteps(procedure=procedure).names),
                "direction": "check-out" if "check-out" in procedure.value else "check-in",
                "menu_path": "File > Check Out" if "check-out" in procedure.value else "File > Check In",
            }
            for procedure in Procedure
        ],
        "import_actions": [action.value for action in ImportAction],
        "targets": [target.value for target in Target],
        "rules": {
            "project_must_be_open": True,
            "local_database_suffix": LOCAL_DATABASE_SUFFIX,
            "status_field_exchanges_data": STATUS_CHANGE_EXCHANGES_DATA,
            "delete_unreferenced_scope": list(DELETE_UNREFERENCED_SCOPE),
            "delete_never_touches": list(GLOBAL_DATA_TYPES),
            "local_database_check_in_actions": [ImportAction.UPDATE_EXISTING.value],
            "navigation": ["prev", "next"],
        },
        # pp.7-15 of the same chapter carry "(P6 EPPM Only)" in their running titles: Oracle
        # Primavera Cloud, the Primavera Cache Service and Primavera Unifier links. Those are
        # server-side connectors, and the decision to leave them out is recorded here so the gap is
        # written down rather than silent.
        "out_of_scope": {
            "pages": [7, 8, 9, 10, 11, 12, 13, 14, 15],
            "reason_key": "help.ch13.eppm_only_connectors",
        },
    }


class RemoteExchangeHttpRoutes:
    """The check-out / check-in wizard for one project."""

    def __init__(
        self,
        *,
        sessions: SessionGateway,
        interchange_api: InterchangeGateway | None = None,
        administration_api: MutationGate | None = None,
        authorization_policy: RoleBasedAuthorizationPolicy | None = None,
        audit_recorder: AuditRecorder | None = None,
        clock: Any | None = None,
    ) -> None:
        self._sessions = sessions
        self._interchange_api = interchange_api
        self._administration_api = administration_api
        self._authorization_policy = (
            authorization_policy
            if authorization_policy is not None
            else RoleBasedAuthorizationPolicy(default_role_permissions())
        )
        self._audit_recorder = audit_recorder
        self._clock = clock
        self._drafts: dict[str, _Draft] = {}

    # -- routing ----------------------------------------------------------
    def owns(self, path: str) -> bool:
        return _parse_scope(urlsplit(path).path) is not None

    def handle(
        self,
        method: str,
        path: str,
        *,
        cookies: Mapping[str, str] | None = None,
        body: bytes = b"",
        headers: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes] | None:
        split = urlsplit(path)
        scope = _parse_scope(split.path)
        if scope is None:
            return None
        project_id, tail = scope
        session_id = (cookies or {}).get(SESSION_COOKIE)
        if not session_id:
            return self._error(401, "SESSION_REQUIRED", "error.session.required")
        now = self._now()
        try:
            session = self._sessions.get_session(session_id, now=now)
        except (ProjectLifecycleError, SessionError):
            return self._error(401, "SESSION_REQUIRED", "error.session.required")

        module_response = self._check_module_gate(session=session, path=path)
        if module_response is not None:
            return module_response

        verb = (method or "").upper()
        write = verb in {"POST", "PUT", "PATCH", "DELETE"}
        try:
            context = self._sessions.open_project(session_id, project_id, now=now).context
        except (ProjectLifecycleError, SessionError):
            # An unknown project, an expired session or no membership: the wizard has nothing to
            # say about a project this account cannot even open.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        auth = context.authorization_context(session.roles)
        if auth.tenant_id != context.tenant_id or auth.project_id != context.project_id:
            return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")

        if write:
            denial = self._write_denial(verb=verb, path=path, auth=auth, session=session, body=body)
            if denial is not None:
                return denial
        elif not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")

        return self._route(
            verb=verb,
            tail=tail,
            body=body,
            auth=auth,
            session=session,
            session_id=session_id,
            project_id=project_id,
            context=context,
            now=now,
        )

    def _route(
        self,
        *,
        verb: str,
        tail: list[str],
        body: bytes,
        auth: Any,
        session: Any,
        session_id: str,
        project_id: str,
        context: Any,
        now: datetime,
    ) -> tuple[int, dict[str, str], bytes]:
        if tail == ["catalogue"]:
            if verb != "GET":
                return self._method_not_allowed()
            return self._json(200, catalogue())

        if tail == ["sessions"]:
            if verb != "POST":
                return self._method_not_allowed()
            return self._open_wizard(
                body=body, auth=auth, session=session, session_id=session_id,
                project_id=project_id, now=now,
            )

        if len(tail) >= 2 and tail[0] == "sessions":
            sid = unquote(tail[1])
            draft = self._drafts.get(sid)
            if (
                draft is None
                or draft.tenant_id != auth.tenant_id
                or draft.project_id != project_id
                or draft.session_id != session_id
            ):
                # Somebody else's draft, or another session's, is a draft that does not exist.
                return self._error(
                    404, "REMOTE_EXCHANGE_SESSION_NOT_FOUND", "error.remote_exchange.session_not_found"
                )
            if draft.expired(now):
                del self._drafts[sid]
                return self._error(
                    410, "REMOTE_EXCHANGE_SESSION_EXPIRED", "error.remote_exchange.session_expired"
                )
            action = tail[2] if len(tail) > 2 else ""
            if len(tail) == 2:
                if verb == "GET":
                    return self._json(200, self._envelope(draft, sid))
                if verb == "PUT":
                    return self._edit(
                        sid, draft, body=body, auth=auth, session=session, session_id=session_id, now=now
                    )
                if verb == "DELETE":
                    del self._drafts[sid]
                    return self._json(204, {"kind": "remote_exchange_abandoned", "session_id": sid})
                return self._method_not_allowed()
            if len(tail) == 3 and verb == "POST" and action in {"advance", "preview", "apply"}:
                if action == "advance":
                    return self._advance(
                        draft, sid=sid, body=body, session_id=session_id, now=now
                    )
                if action == "preview":
                    return self._preview(draft, auth=auth, session=session, session_id=session_id, now=now)
                return self._apply(
                    draft, auth=auth, body=body, session=session, session_id=session_id,
                    project_id=project_id, context=context, now=now,
                )
        return self._method_not_allowed()

    # -- handlers ---------------------------------------------------------
    def _open_wizard(
        self, *, body: bytes, auth: Any, session: Any, session_id: str, project_id: str, now: datetime
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None
        revisions: dict[str, int] = {}
        try:
            document = self._with_currency_dictionary(
                self._document(None, payload, session_id=session_id, now=now, revisions=revisions),
                auth=auth,
            )
            document.validate()
        except ExchangeError as exc:
            return self._contract_error(exc)
        sid = uuid.uuid4().hex
        self._drafts[sid] = _Draft(
            document,
            session_id=session_id,
            tenant_id=auth.tenant_id,
            project_id=project_id,
            actor_id=session.user_id,
            now=now,
            revisions=revisions,
        )
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=project_id,
            actor_user_id=session.user_id,
            action="remote_exchange.opened",
            entity_kind="remote_exchange",
            entity_id=sid,
            detail={"procedure": document.procedure.value},
        )
        return self._json(201, self._envelope(self._drafts[sid], sid))

    def _edit(
        self, sid: str, draft: _Draft, *, body: bytes, auth: Any, session: Any, session_id: str, now: datetime
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None
        revisions: dict[str, int] = {}
        try:
            document = self._with_currency_dictionary(
                self._document(
                    draft.document, payload, session_id=session_id, now=now, revisions=revisions
                ),
                auth=auth,
            )
            document.validate()
        except ExchangeError as exc:
            return self._contract_error(exc)
        draft.document = document
        draft.revisions = revisions
        return self._json(200, self._envelope(draft, sid))

    def _advance(
        self, draft: _Draft, *, sid: str, body: bytes, session_id: str, now: datetime
    ) -> tuple[int, dict[str, str], bytes]:
        """pp.2 and 4, verbatim: "To move between different wizard windows, click Prev or Next."

        Advancing is not a free jump: the contract's own window list is the only route, and a
        document that has become illegal — a check-out whose project was closed in another window —
        is refused before the wizard will show the next page. The selection is re-read for that
        reason: p.2's remedy for a closed project is to reopen it and restart the wizard, which is a
        refusal this window owes the user, not one Finish discovers later.

        The answer is the wizard's own envelope, sid included. Prev and Next are the only way
        between windows, so the walk is repeated; an envelope that dropped the draft's id would
        strand a client that trusts its last answer on the second window, which is what the
        witness caught on `file-check-out`.
        """

        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None
        direction = str(payload.get("direction", "next")).strip().lower()
        if direction not in {"next", "prev"}:
            return self._error(400, "REMOTE_EXCHANGE_DIRECTION_INVALID", "error.remote_exchange.direction_invalid")
        steps = draft.document.steps()
        try:
            moved = steps.prev() if direction == "prev" else steps.next()
        except ExchangeError as exc:
            return self._contract_error(exc)
        revisions = dict(draft.revisions)
        document = replace(
            draft.document,
            step_index=moved.index,
            selection=self._resolve_selection(
                list(draft.document.selection.project_ids),
                session_id=session_id,
                now=now,
                into=revisions,
            ),
        )
        try:
            document.validate()
        except ExchangeError as exc:
            return self._contract_error(exc)
        draft.document = document
        draft.revisions = revisions
        return self._json(200, self._envelope(draft, sid))

    def _preview(
        self, draft: _Draft, *, auth: Any, session: Any, session_id: str, now: datetime
    ) -> tuple[int, dict[str, str], bytes]:
        document, error = self._live_document(draft, session_id=session_id, now=now)
        if error is not None:
            return error
        assert document is not None
        steps = document.steps()
        direction = _direction_of(document)
        check_out = document.check_out_summary()
        check_in = document.check_in_summary()
        return self._json(
            200,
            {
                "kind": "remote_exchange_preview",
                "contract_version": CONTRACT_ID,
                "procedure": document.procedure.value,
                "direction": direction,
                "menu_path": "File > Check Out" if direction == "check-out" else "File > Check In",
                "window": steps.current,
                "windows_completed": list(steps.names[: steps.index + 1]),
                "at_finish": steps.at_finish,
                "would_write": True,
                "apply_order": (
                    _APPLY_EXPORT_THEN_LEASE if direction == "check-out" else _APPLY_IMPORT_THEN_RELEASE
                ),
                "projects": check_out["project_ids"],
                "closed_projects": check_out["closed_project_ids"],
                "baselines": check_out["baselines"],
                "local_database": check_out["local_databases"],
                "import_action": document.import_action.value if document.import_action else None,
                "delete_unreferenced": {
                    "requested": document.delete_unreferenced,
                    "data_types": list(document.delete_data_types),
                    "global_data_affected": False,
                },
                "global_data_effect": document.global_data_effect(),
                "check_in": check_in,
                # p.3, the sentence the client has to print next to the General-tab toggle: this
                # wizard moves data, the status field does not.
                "status_field_exchanges_data": STATUS_CHANGE_EXCHANGES_DATA,
                "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
            },
        )

    def _apply(
        self,
        draft: _Draft,
        *,
        auth: Any,
        body: bytes,
        session: Any,
        session_id: str,
        project_id: str,
        context: Any,
        now: datetime,
    ) -> tuple[int, dict[str, str], bytes]:
        """Finish, in Help's word — the only place in this family that touches anything."""

        document, error = self._live_document(draft, session_id=session_id, now=now)
        if error is not None:
            return error
        assert document is not None
        if not document.steps().at_finish:
            # p.2/p.4 put Finish at the end of the window list; the wizard has no other way out.
            return self._error(409, "REMOTE_EXCHANGE_NOT_AT_FINISH", "error.remote_exchange.not_at_finish")
        if self._interchange_api is None:
            return self._error(503, "INTERCHANGE_UNAVAILABLE", "error.interchange.unavailable")

        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None

        scope = BackendScope(context.tenant_id, context.project_id, context.revision)
        direction = _direction_of(document)
        try:
            if direction == "check-out":
                return self._apply_check_out(
                    document, draft=draft, scope=scope, auth=auth, payload=payload,
                    session=session, session_id=session_id, now=now,
                )
            return self._apply_check_in(
                document, draft=draft, scope=scope, auth=auth, payload=payload,
                session=session, session_id=session_id, now=now,
            )
        except AuthorizationError as exc:
            return self._error(403, _stable(exc, "REMOTE_EXCHANGE_INTERCHANGE_DENIED"), "error.authorization.denied")
        except ProjectLifecycleError as exc:
            code = str(exc)
            if code == "PROJECT_CHECKOUT_CONFLICT":
                # p.1: the project "can no longer be modified until it has been checked in" — by
                # somebody else, that is what a conflict here means.
                return self._error(409, "PROJECT_CHECKOUT_CONFLICT", "error.project.checkout_conflict")
            if code == "PROJECT_REVISION_CONFLICT":
                # Somebody edited the project between two wizard windows; the client re-reads and
                # walks again rather than Finish overwriting the edit blindly.
                return self._error(409, code, "error.project.revision_conflict")
            return self._error(409, _stable(code, "REMOTE_EXCHANGE_LEASE_FAILED"), "error.remote_exchange.lease_failed")
        except ValueError as exc:
            return self._error(400, _stable(exc, "REMOTE_EXCHANGE_INTERCHANGE_REJECTED"), "error.remote_exchange.rejected")

    def _apply_check_out(
        self,
        document: RemoteExchangeDocument,
        *,
        draft: _Draft,
        scope: BackendScope,
        auth: Any,
        payload: Mapping[str, Any],
        session: Any,
        session_id: str,
        now: datetime,
    ) -> tuple[int, dict[str, str], bytes]:
        """Export first, then take the lease.

        p.1 makes a checked-out project unmodifiable, so a lease taken before a failed export would
        lock the project for an exchange that never happened. The export writes nothing of its own —
        it hands the document back to the caller — so this order is the one that can fail safely.
        """

        rows = payload.get("values")
        if not isinstance(rows, list) or not rows:
            return self._error(400, "P6_INTERCHANGE_REQUEST_INVALID", "error.request.invalid")
        exported = self._interchange_api.export_document(
            scope=scope,
            format=P6MappingFormat.PRIMAVERA_XML,
            values=[item for item in rows if isinstance(item, dict)],
            extensions=payload.get("extensions"),
            auth_context=auth,
        )
        summary = self._sessions.set_project_checkout(
            session_id,
            scope.project_id,
            checked_out=True,
            expected_revision=_expected_revision(payload, draft),
            now=now,
        )
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="remote_exchange.checked_out",
            entity_kind="remote_exchange",
            entity_id=draft.document.procedure.value,
            detail={"projects": list(document.selection.project_ids)},
        )
        return self._json(
            201,
            {
                "kind": "remote_exchange_applied",
                "contract_version": CONTRACT_ID,
                "procedure": document.procedure.value,
                "direction": "check-out",
                "document": (exported or {}).get("document", {}),
                "format": (exported or {}).get("format", P6MappingFormat.PRIMAVERA_XML.value),
                "summary": document.check_out_summary(),
                "status": document.status_fields(
                    checked_out_by=str(getattr(summary, "checked_out_by", "") or draft.actor_id),
                    date_checked_out=str(getattr(summary, "checked_out_at", "") or now.isoformat()),
                ),
                # p.1, the consequences the user is accepting by clicking Finish.
                "consequence": asdict(CheckOutConsequence()),
                "status_field_exchanges_data": STATUS_CHANGE_EXCHANGES_DATA,
            },
        )

    def _apply_check_in(
        self,
        document: RemoteExchangeDocument,
        *,
        draft: _Draft,
        scope: BackendScope,
        auth: Any,
        payload: Mapping[str, Any],
        session: Any,
        session_id: str,
        now: datetime,
    ) -> tuple[int, dict[str, str], bytes]:
        """Import first, then release the lease.

        p.1: "If errors occur during the process of checking in from a local database, no data will
        be imported." The lease is therefore dropped only after the import has succeeded, which is
        also the order that leaves the project modifiable-by-others promise true.
        """

        incoming = _incoming_document(payload)
        if incoming is None:
            return self._error(400, "REMOTE_EXCHANGE_PAYLOAD_REQUIRED", "error.remote_exchange.payload_required")
        imported = self._interchange_api.import_document(
            scope=scope,
            format=P6MappingFormat.PRIMAVERA_XML,
            payload=incoming,
            auth_context=auth,
        )
        summary = self._sessions.set_project_checkout(
            session_id,
            scope.project_id,
            checked_out=False,
            expected_revision=_expected_revision(payload, draft),
            now=now,
        )
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="remote_exchange.checked_in",
            entity_kind="remote_exchange",
            entity_id=document.procedure.value,
            detail={
                "import_action": document.import_action.value if document.import_action else None,
                "currency_type": document.currency_type.strip() or None,
                "rows": len((imported or {}).get("rows", [])),
            },
        )
        return self._json(
            200,
            {
                "kind": "remote_exchange_applied",
                "contract_version": CONTRACT_ID,
                "procedure": document.procedure.value,
                "direction": "check-in",
                "import_action": document.import_action.value if document.import_action else None,
                "rows": (imported or {}).get("rows", []),
                "summary": document.check_in_summary(),
                "global_data_effect": document.global_data_effect(),
                "status": document.status_fields(),
                "consequence": asdict(CheckInConsequence()),
                "released": str(getattr(summary, "checked_out_by", "") or "") == "",
            },
        )

    # -- documents --------------------------------------------------------
    def _document(
        self,
        base: RemoteExchangeDocument | None,
        payload: Mapping[str, Any],
        *,
        session_id: str,
        now: datetime,
        revisions: dict[str, int] | None = None,
    ) -> RemoteExchangeDocument:
        """Merge a request body into a document, then let the contract refuse what it dislikes.

        The selection is the one part not taken on trust: p.2's "To check out a project, it must be
        open" and p.1's checked-out lease are read back from the session, so a body cannot claim its
        way past either rule.
        """

        procedure_raw = str(payload.get("procedure", base.procedure.value if base else ""))
        try:
            procedure = Procedure(procedure_raw)
        except ValueError:
            raise ExchangeError(f"UNSUPPORTED_PROCEDURE:{procedure_raw}") from None
        target_raw = payload.get("target", base.target.value if base and base.target else None)
        try:
            target = Target(target_raw) if target_raw else None
        except ValueError:
            raise ExchangeError(f"UNSUPPORTED_TARGET:{target_raw}") from None
        action_raw = payload.get(
            "import_action", base.import_action.value if base and base.import_action else None
        )
        if action_raw is None:
            import_action = None
        else:
            try:
                import_action = ImportAction(action_raw)
            except ValueError:
                raise ExchangeError(f"UNSUPPORTED_IMPORT_ACTION:{action_raw}") from None
        requested = payload.get("project_ids")
        if requested is None and base is not None:
            requested = list(base.selection.project_ids)
        if not isinstance(requested, (list, tuple)):
            raise ExchangeError("NO_PROJECTS_SELECTED")
        credential_raw = payload.get("local_database_credential")
        return RemoteExchangeDocument(
            procedure=procedure,
            contract=str(payload.get("contract_version", CONTRACT_ID)),
            selection=self._resolve_selection(
                [str(item) for item in requested],
                session_id=session_id,
                now=now,
                into=revisions,
            ),
            target=target,
            import_action=import_action,
            selected_baselines=tuple(
                str(item) for item in payload.get("baselines", base.selected_baselines if base else ())
            ),
            delete_unreferenced=bool(
                payload.get("delete_unreferenced", base.delete_unreferenced if base else False)
            ),
            delete_data_types=tuple(
                payload.get("delete_data_types", base.delete_data_types if base else ())
            ),
            credential=(
                LocalDatabaseCredential(
                    new_password=str(credential_raw.get("new_password", "")),
                    confirm_password=str(credential_raw.get("confirm_password", "")),
                )
                if isinstance(credential_raw, Mapping)
                else (base.credential if base else None)
            ),
            connected_to_eppm=bool(
                payload.get("connected_to_eppm", base.connected_to_eppm if base else False)
            ),
            source_database=str(
                payload.get("source_database", base.source_database if base else "") or ""
            ),
            currency_type=str(
                payload.get("currency_type", base.currency_type if base else "") or ""
            ),
            step_index=int(payload.get("step_index", base.step_index if base else 0)),
        )

    def _with_currency_dictionary(
        self, document: RemoteExchangeDocument, *, auth: Any
    ) -> RemoteExchangeDocument:
        """Attach the codes the Currency Type dialog has to offer, or nothing at all.

        Help p.3, step 7 of the XML check-in: "If you are connected to a P6 EPPM database, select
        the currency for the projects in the Currency Type dialog box." Selecting is a write of a
        value, so the window needs the list that dialog reads from Admin, Currencies; the wizard
        supplies it from the caller's own authority and keeps it for the walk rather than
        re-reading it under a window the user already passed.
        """

        if document.procedure is not Procedure.CHECK_IN_XML or not document.connected_to_eppm:
            return document
        return replace(document, available_currencies=self._offered_currencies(auth=auth))

    def _offered_currencies(self, *, auth: Any) -> tuple[str, ...]:
        """Codes in the administration currency dictionary for this project.

        An absent seam, a dictionary the caller may not read, or an empty one all answer the same
        way: no rows to select. That is deliberate — a wizard whose Finish demands a currency
        nobody was offered is a dead end, so ``validate()`` owes a selection only when the
        dictionary offered one, and the client says so on the window instead.
        """

        read = getattr(self._administration_api, "currencies", None)
        if read is None:
            return ()
        try:
            answer = read(tenant_id=auth.tenant_id, project_id=auth.project_id, context=auth)
        except Exception:
            return ()
        rows = answer.get("currencies") if isinstance(answer, Mapping) else None
        if not isinstance(rows, (list, tuple)):
            return ()
        codes: list[str] = []
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            code = str(row.get("currency_id", "")).strip().upper()
            if code and code not in codes:
                codes.append(code)
        return tuple(codes)

    def _resolve_selection(
        self,
        project_ids: list[str],
        *,
        session_id: str,
        now: datetime,
        into: dict[str, int] | None = None,
    ) -> ProjectSelection:
        """Which of these projects is open, and which is checked out — asked of the session."""

        open_ids: set[str] = set()
        checked_out_ids: set[str] = set()
        for candidate in project_ids:
            try:
                summary = self._sessions.get_project(session_id, candidate, now=now)
            except (ProjectLifecycleError, SessionError):
                continue
            open_ids.add(candidate)
            if str(getattr(summary, "checkout_state", "checked_in")) == "checked_out":
                checked_out_ids.add(candidate)
            if into is not None:
                into[candidate] = int(getattr(summary, "settings_revision", 0) or 0)
        return ProjectSelection(
            project_ids=tuple(project_ids),
            open_project_ids=frozenset(open_ids),
            checked_out_ids=frozenset(checked_out_ids),
        )

    def _live_document(
        self, draft: _Draft, *, session_id: str, now: datetime
    ) -> tuple[RemoteExchangeDocument | None, tuple[int, dict[str, str], bytes] | None]:
        """Re-resolve the selection, then validate: a wizard may not Finish on stale facts.

        p.2's own remedy for a closed project is to restart the wizard. Rather than write a project
        nobody has open, the surface refuses and names the ids.
        """

        document = replace(
            draft.document,
            selection=self._resolve_selection(
                list(draft.document.selection.project_ids), session_id=session_id, now=now
            ),
        )
        try:
            document.validate()
        except ExchangeError as exc:
            return None, self._contract_error(exc)
        # The lease token is deliberately not refreshed here. The write must match the revision the
        # user was shown, not the one read a moment before the write: refreshing it here would make
        # the guard unfalsifiable, because Finish would always agree with whatever the project now
        # says. A project edited elsewhere therefore costs Finish a 409 and a re-read.
        draft.document = document
        return document, None

    def _envelope(self, draft: _Draft, sid: str) -> dict[str, Any]:
        document = draft.document
        steps = document.steps()
        return {
            "kind": "remote_exchange_session",
            "contract_version": CONTRACT_ID,
            "session_id": sid,
            "procedure": document.procedure.value,
            "direction": _direction_of(document),
            "step_index": steps.index,
            "window": steps.current,
            "windows": list(steps.names),
            "can_go_back": steps.index > 0,
            "can_go_next": steps.can_advance,
            "at_finish": steps.at_finish,
            "projects": list(document.selection.project_ids),
            "open_projects": sorted(document.selection.open_project_ids),
            "checked_out_projects": sorted(document.selection.checked_out_ids),
            # The token Finish is guarded by, published so the client echoes what the wizard saw.
            "expected_revision": int(draft.revisions.get(draft.project_id, 0) or 0),
            "baselines": list(document.selected_baselines),
            "target": document.target.value if document.target else None,
            "import_action": document.import_action.value if document.import_action else None,
            "delete_unreferenced": document.delete_unreferenced,
            "delete_data_types": list(document.delete_data_types),
            "source_database": document.source_database,
            "connected_to_eppm": document.connected_to_eppm,
            # p.3, step 7: what the Currency Type dialog offers, and what the user picked from it.
            "currency_types": list(document.available_currencies),
            "currency_type": document.currency_type.strip() or None,
            "status_field_exchanges_data": STATUS_CHANGE_EXCHANGES_DATA,
            "expires_at": draft.expires_at.isoformat(),
        }

    # -- authorization ----------------------------------------------------
    def _check_module_gate(self, *, session: Any, path: str) -> tuple[int, dict[str, str], bytes] | None:
        if self._administration_api is None or not is_engineering_path(path):
            return None
        decision = self._administration_api.module_gate(
            user_id=session.user_id,
            tenant_id=session.tenant_id,
            roles=session.roles,
        )
        if decision.allowed:
            return None
        detail = dict(module_denial_detail(ENGINEERING_MODULE, decision))
        self._record_audit(
            tenant_id=session.tenant_id,
            project_id=None,
            actor_user_id=session.user_id,
            action="module.denied",
            entity_kind="security",
            entity_id=ENGINEERING_MODULE,
            detail=detail,
        )
        return self._error(403, MODULE_DENIED, "error.module.denied", detail)

    def _write_denial(
        self, *, verb: str, path: str, auth: Any, session: Any, body: bytes = b""
    ) -> tuple[int, dict[str, str], bytes] | None:
        """The refusal this write deserves, or ``None`` when it may proceed.

        :func:`construction_pm.privilege_gates.route_privilege` resolves the exchange's box from the
        document in this body, so the route and the privilege are read from one place, exactly as the
        tracking-layout and apply-actuals families do it.
        """

        route = route_privilege(verb, path, body, project_id=auth.project_id)
        if self._administration_api is not None and route is not None:
            decision = self._administration_api.mutation_gate(auth, route=route)
            if decision.allowed:
                return None
            if decision.reason == "profile-denied":
                # The organizational privilege said no; the denial carries its label and page.
                self._record_audit(
                    tenant_id=auth.tenant_id,
                    project_id=auth.project_id,
                    actor_user_id=session.user_id,
                    action="privilege.denied",
                    entity_kind="security",
                    entity_id=route.key,
                    detail=dict(denial_detail(decision)),
                )
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            self._record_audit(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                action="remote_exchange.denied",
                entity_kind="remote_exchange",
                entity_id="REMOTE_EXCHANGE_WRITE_NOT_AUTHORIZED",
            )
            return self._error(
                403, "REMOTE_EXCHANGE_WRITE_NOT_AUTHORIZED", "error.remote_exchange.write"
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="remote_exchange.denied",
            entity_kind="remote_exchange",
            entity_id="REMOTE_EXCHANGE_WRITE_NOT_AUTHORIZED",
        )
        return self._error(403, "REMOTE_EXCHANGE_WRITE_NOT_AUTHORIZED", "error.remote_exchange.write")

    # -- helpers ----------------------------------------------------------
    def _now(self) -> datetime:
        if self._clock is not None:
            return self._clock.now()
        # The same trap TRK-002 walked into: the session boundary this family authenticates against
        # refuses a naive now (SessionError: NOW_MUST_BE_TIMEZONE_AWARE), so the no-clock default has
        # to be timezone-aware.
        return datetime.now(timezone.utc)

    def _record_audit(self, **detail: object) -> None:
        if self._audit_recorder is None:
            return
        self._audit_recorder.record(**detail)  # type: ignore[arg-type]

    def _contract_error(self, exc: ExchangeError) -> tuple[int, dict[str, str], bytes]:
        text = str(exc)
        code, _, remainder = text.partition(":")
        status = 400
        if code == "PROJECT_NOT_CHECKED_OUT":
            status = 409
        elif code == "UNSUPPORTED_CONTRACT":
            status = 422
        details: dict[str, object] | None = None
        if remainder and code in {
            "PROJECT_NOT_OPEN",
            "PROJECT_NOT_CHECKED_OUT",
            "DELETE_MUST_NOT_TOUCH_GLOBAL_DATA",
            "DELETE_OUTSIDE_HELP_SCOPE",
        }:
            # p.2 tells the user to open the project and restart the wizard, which is only an
            # instruction if the refusal says *which* project.
            details = {"data_types" if "DELETE" in code else "project_ids": remainder.split(",")}
        return self._error(
            status, f"REMOTE_EXCHANGE_{code}", f"error.remote_exchange.{code.lower()}", details
        )

    def _json_body(self, body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
        if not body:
            return None, self._error(400, "REQUEST_BODY_REQUIRED", "error.request.body_required")
        try:
            parsed = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, self._error(400, "REQUEST_BODY_MALFORMED", "error.request.body_malformed")
        if not isinstance(parsed, dict):
            return None, self._error(400, "REQUEST_BODY_MALFORMED", "error.request.body_malformed")
        return parsed, None

    @staticmethod
    def _json(status: int, payload: object) -> tuple[int, dict[str, str], bytes]:
        return (
            status,
            {"Content-Type": "application/json; charset=utf-8"},
            json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8"),
        )

    @classmethod
    def _error(
        cls,
        status: int,
        code: str,
        message_key: str,
        details: dict[str, object] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        retryable = status >= 500
        payload: dict[str, object] = {
            "code": code,
            "retryable": retryable,
            "message_key": message_key,
            "available_actions": ["retry"] if retryable else [],
            "contract_version": CONTRACT_ID,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return RemoteExchangeHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _direction_of(document: RemoteExchangeDocument) -> str:
    return "check-out" if "check-out" in document.procedure.value else "check-in"


def _incoming_document(payload: Mapping[str, Any]) -> Any | None:
    """The file being checked in, in the encoding the export handed it out in."""

    document = payload.get("document")
    if isinstance(document, str):
        return document
    if not isinstance(document, Mapping):
        return None
    data = document.get("data")
    if data is None:
        return None
    if str(document.get("encoding", "")).lower() == "base64":
        try:
            return base64.b64decode(str(data), validate=True)
        except (ValueError, TypeError):
            return None
    return str(data)


def _expected_revision(payload: Mapping[str, Any], draft: _Draft) -> int:
    """The configuration revision this wizard read, unless the caller names a older/newer one.

    p.1's lease is exclusive, so Finish is an optimistic-concurrency write. A body that states a
    revision gets that guard; a body that does not gets the token the wizard was handed when it
    resolved the project, which is the one the user actually looked at.
    """

    raw = payload.get("expected_revision")
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
        return int(draft.revisions.get(draft.project_id, 0) or 0)
    return raw


def _stable(exc: Any, fallback: str) -> str:
    """The service's own code when it has one, so the client sees one name per cause."""

    text = str(exc).split(":", 1)[0].strip()
    if text and text.replace("_", "").isupper() and " " not in text:
        return text[:64]
    return fallback


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/remote-exchange[…]`` → ``(project id, tail)``.

    Nothing else in this namespace is this family's: ``p6/interchange`` and ``p6/mappings`` are other
    contracts and stay where they are. The bare namespace root is handed back too — every route here
    is a window of a wizard (`catalogue`, `sessions`, `sessions/<id>/…`), and a wizard that has not
    been opened has nothing to answer.
    """

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 6:
        return None
    if segments[0] != "api" or segments[1] != "projects" or not segments[2]:
        return None
    if segments[3] != "p6" or segments[4] != REMOTE_EXCHANGE_NAMESPACE:
        return None
    return segments[2], segments[5:]


__all__ = [
    "REMOTE_EXCHANGE_NAMESPACE",
    "SESSION_COOKIE",
    "SESSION_TTL",
    "AuditRecorder",
    "InterchangeGateway",
    "MutationGate",
    "RemoteExchangeHttpRoutes",
    "SessionGateway",
    "catalogue",
    "_parse_scope",
]
