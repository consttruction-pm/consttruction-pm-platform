"""HTTP boundary for the tracking-layout register (TRK-002).

Namespace: ``/api/projects/<id>/p6/tracking-layouts[…]``.

| Method | Path | Meaning |
| --- | --- | --- |
| GET | ``/p6/tracking-layouts`` | the layouts this user may open (p.373) |
| GET | ``/p6/tracking-layouts/catalogue`` | the four kinds and the availability values (p.373) |
| POST | ``/p6/tracking-layouts`` | create a layout (p.374 Save) |
| GET | ``/p6/tracking-layouts/<id>`` | open one layout (p.373 Open) |
| PUT | ``/p6/tracking-layouts/<id>`` | save the next revision (p.374 Save) |
| POST | ``/p6/tracking-layouts/<id>/copy`` | Save As: new name and audience (p.373) |
| POST | ``/p6/tracking-layouts/<id>/share`` | change the audience (p.373 Share), at the revision it was opened at |
| GET | ``/p6/tracking-layouts/<id>/export`` | the exchange document (p.374 Export) |
| GET | ``/p6/tracking-layouts/<id>/revisions`` | the append-only history |
| POST | ``/p6/tracking-layouts/import`` | import an exchange document (p.374 Import) |
| DELETE | ``/p6/tracking-layouts/<id>`` | delete, with the revision it was opened at (p.374) |

Contract: ``p6-tracking-layout.v1`` (see :mod:`construction_pm.tracking_layout`).
This module is transport, session resolution and authorization only; every
decision about a layout -- validation, revision guard, visibility, ownership --
is made by :mod:`construction_pm.tracking_layout_api` and the store behind it.

One naming decision, because the first draft got it wrong: in a *request* body
``kind`` is the layout's type -- one of the four of p.373 -- and the contract
itself is pinned by ``schema_version``. The register's responses use their own
envelope discriminators (``tracking_layout_document``, ``tracking_layout_list``,
``tracking_layout_catalogue``, …) under ``kind``. Reusing the bare value
``tracking_layout`` for a request would have shadowed the layout type with an
envelope label, which is the collision :func:`_parse_scope`'s tests now keep out.

Permission basis: Administration Guide G57530-01 p.63, committed inside
G57535-02 Ch.12 at p.483 -- "Edit Global Tracking Layouts option … whether the
profile will enable users to create, modify, and remove global tracking layouts
in P6 Professional". The reference product keeps tracking layouts outside a
single project, so the box is the global one even though the request is
project-scoped, exactly like resources and roles.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import unquote, urlsplit

from ..application.authorization import (
    Permission,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from ..application.project_lifecycle import ProjectLifecycleError, SessionError
from ..privilege_gates import (
    ENGINEERING_MODULE,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    denial_detail,
    is_engineering_path,
    module_denial_detail,
    route_privilege,
)
from ..tracking_layout import TRACKING_LAYOUT_CONTRACT, TrackingLayoutError
from ..tracking_layout_api import TrackingLayoutService

SESSION_COOKIE = "cp_session"
TRACKING_LAYOUT_NAMESPACE = "tracking-layouts"
_ROUTE_ROOT = "/api/projects/"
_LIST_LIMIT_MAX = 500


class SessionGateway(Protocol):
    """The part of the lifecycle application service this router needs."""

    def get_session(self, session_id: str, *, now: datetime) -> Any: ...

    def open_project(self, session_id: str, project_id: str, *, now: datetime) -> Any: ...


class MutationGate(Protocol):
    """Administration API surface: the Module Access and privilege matrices."""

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


class TrackingLayoutHttpRoutes:
    """The tracking-layout register for one project."""

    def __init__(
        self,
        *,
        service: TrackingLayoutService,
        sessions: SessionGateway,
        administration_api: MutationGate | None = None,
        authorization_policy: RoleBasedAuthorizationPolicy | None = None,
        audit_recorder: AuditRecorder | None = None,
        clock: Any | None = None,
    ) -> None:
        self._service = service
        self._sessions = sessions
        self._administration_api = administration_api
        self._authorization_policy = (
            authorization_policy
            if authorization_policy is not None
            else RoleBasedAuthorizationPolicy(default_role_permissions())
        )
        self._audit_recorder = audit_recorder
        self._clock = clock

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
            # An unknown project, an expired session or no membership: no layout
            # of that project is reachable, so the register says nothing about it.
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
            query=split.query,
            body=body,
            auth=auth,
            session=session,
        )

    def _route(
        self,
        *,
        verb: str,
        tail: list[str],
        query: str,
        body: bytes,
        auth: Any,
        session: Any,
    ) -> tuple[int, dict[str, str], bytes]:
        if not tail:
            if verb == "GET":
                return self._list(auth=auth, session=session, query=query)
            if verb == "POST":
                return self._create(auth=auth, session=session, body=body)
            return self._method_not_allowed()
        if tail == ["catalogue"]:
            if verb != "GET":
                return self._method_not_allowed()
            return self._json(200, self._service.catalogue())
        if tail == ["import"]:
            if verb != "POST":
                return self._method_not_allowed()
            return self._import(auth=auth, session=session, body=body)

        layout_id = tail[0]
        if len(tail) == 1:
            if verb == "GET":
                return self._open(auth=auth, session=session, layout_id=layout_id)
            if verb == "PUT":
                return self._update(auth=auth, session=session, layout_id=layout_id, body=body)
            if verb == "DELETE":
                return self._delete(auth=auth, session=session, layout_id=layout_id, body=body, query=query)
            # A stored revision is immutable: nothing may be patched in place.
            return self._method_not_allowed()
        if len(tail) == 2:
            action = tail[1]
            if action == "revisions" and verb == "GET":
                return self._revisions(auth=auth, session=session, layout_id=layout_id, query=query)
            if action == "export" and verb == "GET":
                return self._export(auth=auth, session=session, layout_id=layout_id)
            if action == "copy" and verb == "POST":
                return self._copy(auth=auth, session=session, layout_id=layout_id, body=body)
            if action == "share" and verb == "POST":
                return self._share(auth=auth, session=session, layout_id=layout_id, body=body)
            return self._method_not_allowed()
        return self._method_not_allowed()

    # -- handlers ---------------------------------------------------------
    def _list(self, *, auth: Any, session: Any, query: str) -> tuple[int, dict[str, str], bytes]:
        limit_response, limit = self._limit(query, default=100)
        if limit_response is not None:
            return limit_response
        kind = _query_value(query, "kind")
        try:
            result = self._service.list_layouts(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                kind=kind,
                limit=limit,
            )
        except TrackingLayoutError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _create(self, *, auth: Any, session: Any, body: bytes) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None
        try:
            result = self._service.save_layout(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                payload=payload,
            )
        except TrackingLayoutError as exc:
            return self._service_error(exc)
        return self._json(201, result)

    def _open(self, *, auth: Any, session: Any, layout_id: str) -> tuple[int, dict[str, str], bytes]:
        try:
            result = self._service.open_layout(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                layout_id=layout_id,
            )
        except TrackingLayoutError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _update(
        self, *, auth: Any, session: Any, layout_id: str, body: bytes
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None
        declared = payload.get("layout_id")
        if declared is not None and str(declared) != layout_id:
            # The path is authoritative; a body that disagrees is a stale tab.
            return self._error(
                400, "TRACKING_LAYOUT_ID_MISMATCH", "error.tracking_layout.id_mismatch"
            )
        try:
            result = self._service.save_layout(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                payload=payload,
                layout_id=layout_id,
            )
        except TrackingLayoutError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _copy(
        self, *, auth: Any, session: Any, layout_id: str, body: bytes
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip():
            return self._error(
                400, "TRACKING_LAYOUT_NAME", "error.tracking_layout.name", {"field": "name"}
            )
        shared = payload.get("shared_user_id")
        try:
            result = self._service.save_as(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                layout_id=layout_id,
                name=name,
                available_to=str(payload.get("available_to", "current-user")),
                shared_user_id=None if shared is None else str(shared),
            )
        except TrackingLayoutError as exc:
            return self._service_error(exc)
        return self._json(201, result)

    def _share(
        self, *, auth: Any, session: Any, layout_id: str, body: bytes
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None
        revision, error = self._revision_field(payload)
        if error is not None:
            return error
        shared = payload.get("shared_user_id")
        try:
            result = self._service.share_layout(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                layout_id=layout_id,
                available_to=str(payload.get("available_to", "")),
                shared_user_id=None if shared is None else str(shared),
                expected_revision=revision,
            )
        except TrackingLayoutError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _delete(
        self, *, auth: Any, session: Any, layout_id: str, body: bytes, query: str
    ) -> tuple[int, dict[str, str], bytes]:
        revision: int | None = None
        if body:
            payload, error = self._json_body(body)
            if error is not None:
                return error
            assert payload is not None
            revision, error = self._revision_field(payload)
            if error is not None:
                return error
        else:
            raw = _query_value(query, "revision")
            if raw is not None:
                try:
                    revision = int(raw)
                except ValueError:
                    return self._error(
                        400, "TRACKING_LAYOUT_REVISION", "error.tracking_layout.revision"
                    )
        if revision is None:
            # A blind delete would race a concurrent save; the revision the user
            # saw is the guard, so it is required rather than assumed.
            return self._error(
                400, "TRACKING_LAYOUT_REVISION_REQUIRED", "error.tracking_layout.revision_required"
            )
        try:
            result = self._service.delete_layout(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                layout_id=layout_id,
                expected_revision=revision,
            )
        except TrackingLayoutError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _revisions(
        self, *, auth: Any, session: Any, layout_id: str, query: str
    ) -> tuple[int, dict[str, str], bytes]:
        limit_response, limit = self._limit(query, default=50)
        if limit_response is not None:
            return limit_response
        try:
            result = self._service.revisions(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                layout_id=layout_id,
                limit=limit,
            )
        except TrackingLayoutError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _export(self, *, auth: Any, session: Any, layout_id: str) -> tuple[int, dict[str, str], bytes]:
        try:
            result = self._service.export_layout(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                layout_id=layout_id,
            )
        except TrackingLayoutError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _import(self, *, auth: Any, session: Any, body: bytes) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None
        try:
            result = self._service.import_layout(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                document=payload,
            )
        except TrackingLayoutError as exc:
            return self._service_error(exc)
        return self._json(201, result)

    # -- gates ------------------------------------------------------------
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

        Chapter 8's precedence decides first, because an assigned profile that
        grants "Edit Global Tracking Layouts" outranks the coarse role: a viewer
        with that profile must be able to save a layout, and a planner whose
        profile denies it must not.
        """

        route = route_privilege(verb, path, body, project_id=auth.project_id)
        decision = (
            self._administration_api.mutation_gate(auth, route=route)
            if self._administration_api is not None and route is not None
            else None
        )
        if decision is not None:
            if decision.allowed:
                return None
            profile_denied = decision.reason == "profile-denied"
            self._record_audit(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                action="privilege.denied" if profile_denied else "tracking_layout.denied",
                entity_kind="security" if profile_denied else "tracking_layout",
                entity_id=route.key if profile_denied else "TRACKING_LAYOUT_WRITE_NOT_AUTHORIZED",
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            return self._error(
                403,
                "TRACKING_LAYOUT_WRITE_NOT_AUTHORIZED",
                "error.tracking_layout.write",
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="tracking_layout.denied",
            entity_id="TRACKING_LAYOUT_WRITE_NOT_AUTHORIZED",
        )
        return self._error(
            403, "TRACKING_LAYOUT_WRITE_NOT_AUTHORIZED", "error.tracking_layout.write"
        )

    # -- helpers ----------------------------------------------------------
    def _revision_field(
        self, payload: Mapping[str, Any]
    ) -> tuple[int, tuple[int, dict[str, str], bytes] | None]:
        """The revision the window says it was looking at.

        Two refusals, because they need two different fixes: a body that never
        names a revision is a client that did not read the register first
        (``TRACKING_LAYOUT_REVISION_REQUIRED``), while a revision that is there
        but malformed is a bug in what it sent (``TRACKING_LAYOUT_REVISION``).
        """

        revision = payload.get("revision")
        if revision is None:
            return 0, self._error(
                400, "TRACKING_LAYOUT_REVISION_REQUIRED", "error.tracking_layout.revision_required"
            )
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
            return 0, self._error(
                400, "TRACKING_LAYOUT_REVISION", "error.tracking_layout.revision"
            )
        return revision, None

    def _limit(self, query: str, *, default: int) -> tuple[Any | None, int]:
        raw = _query_value(query, "limit")
        if raw is None:
            return None, default
        try:
            limit = int(raw)
        except ValueError:
            return self._error(400, "TRACKING_LAYOUT_LIMIT", "error.tracking_layout.limit"), default
        if limit < 1 or limit > _LIST_LIMIT_MAX:
            return self._error(400, "TRACKING_LAYOUT_LIMIT", "error.tracking_layout.limit"), default
        return None, limit

    def _service_error(self, exc: TrackingLayoutError) -> tuple[int, dict[str, str], bytes]:
        return self._error(exc.status, exc.code, _message_key(exc.code), {"detail": exc.detail} if exc.detail else None)

    @staticmethod
    def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
        try:
            text = body.decode("utf-8") if body else "{}"
            payload = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, TrackingLayoutHttpRoutes._error(
                400, "REQUEST_BODY_INVALID", "error.request.invalid"
            )
        if not isinstance(payload, dict):
            return None, TrackingLayoutHttpRoutes._error(
                400, "REQUEST_BODY_INVALID", "error.request.invalid"
            )
        return payload, None

    def _now(self) -> datetime:
        if self._clock is not None:
            return self._clock.now()
        # The session boundary this family authenticates against refuses a naive now
        # (SessionError: NOW_MUST_BE_TIMEZONE_AWARE), so the deployment default has to be
        # UTC-aware, exactly like the clock the /api/session path injects.
        return datetime.now(timezone.utc)

    def _record_audit(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_id: str | None,
        entity_kind: str = "tracking_layout",
        detail: dict[str, object] | None = None,
    ) -> None:
        """Best-effort central audit; an audit failure never fails the request."""

        recorder = self._audit_recorder
        if recorder is None:
            return
        try:
            recorder.record(
                tenant_id=tenant_id,
                project_id=project_id,
                actor_user_id=actor_user_id,
                action=action,
                entity_kind=entity_kind,
                entity_id=entity_id,
                detail=detail,
            )
        except Exception:  # noqa: BLE001 - mirrors the lifecycle router's policy
            return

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
            "contract_version": TRACKING_LAYOUT_CONTRACT,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return TrackingLayoutHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _query_value(query: str, key: str) -> str | None:
    for pair in query.split("&"):
        name, _, value = pair.partition("=")
        if name == key and value:
            return unquote(value)
    return None


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/tracking-layouts[…]`` → ``(project id, tail)``."""

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != TRACKING_LAYOUT_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


def _message_key(code: str) -> str:
    if code.startswith("TRACKING_LAYOUT_"):
        return "error.tracking_layout." + code[len("TRACKING_LAYOUT_"):].lower()
    return "error.request.invalid"


__all__ = [
    "SESSION_COOKIE",
    "TRACKING_LAYOUT_NAMESPACE",
    "AuditRecorder",
    "MutationGate",
    "SessionGateway",
    "TrackingLayoutHttpRoutes",
    "_parse_scope",
]
