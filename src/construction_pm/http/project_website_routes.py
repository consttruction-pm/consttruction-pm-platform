r"""HTTP boundary for Tools ▸ Publish ▸ Project Web Site (PUB-001).

Namespace: ``/api/projects/<id>/p6/project-websites[…]``.

| Method | Path | Meaning |
| --- | --- | --- |
| GET | ``/p6/project-websites`` | the project's published sites plus the vocabulary (topics, schemes, fonts, and the Web Site Display Properties element inventory the Edit Scheme section edits) |
| GET | ``/p6/project-websites/catalogue`` | the vocabulary alone: topics, fonts, schemes, limits, element tabs/inventory/limits, owning privilege |
| GET | ``/p6/project-websites/graphics`` | the activity and tracking layouts the Graphics tab may assign (Help printed p. 3 of 5, printed p. 85 of 187) |
| GET | ``/p6/project-websites/reports`` | the reports the Reports tab may assign, each with its latest stored run (Help printed p. 3 of 5 step 10, printed p. 129 of 187) |
| GET | ``/p6/project-websites/schemes`` | the tenant's schemes (Help printed p.1 of 5: the site templates) |
| POST | ``/p6/project-websites/schemes`` | Save As: same name replaces the scheme, a new name creates one (printed p.4 of 5) |
| DELETE | ``/p6/project-websites/schemes/<scheme id>`` | Delete the selected scheme (printed p.5 of 5); the built-in Default stays |
| POST | ``/p6/project-websites`` | Publish: renders and stores the static HTML site; occupied directory needs ``overwrite: true`` |
| GET | ``/p6/project-websites/<website id>`` | one publication's record and file list |
| PATCH/PUT | ``/p6/project-websites/<website id>`` | edit the publication's settings and re-render its files under ``revision`` |
| DELETE | ``/p6/project-websites/<website id>`` | delete only that publication |
| GET | ``/p6/project-websites/<website id>/files/<path>`` | serve one rendered HTML file (``index.html`` when the path is empty) |

Authorization: reads need ``PROJECT_READ``; every write answers to ``project.publish_project_website``
— "Publish Project Web site" in the project privilege catalogue (G57530-01 p.71), matched by
:mod:`construction_pm.privilege_gates` — and falls back to the coarse ``PROJECT_WRITE`` only when no
profile matrix is composed. The module gate applies first, as on every Engineering family.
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
from ..project_website import (
    P6_PROJECT_WEBSITE_CONTRACT,
    WEBSITE_PRIVILEGE,
    ProjectWebsiteError,
    ProjectWebsiteService,
)

SESSION_COOKIE = "cp_session"
PROJECT_WEBSITE_NAMESPACE = "project-websites"

_RESERVED_TAILS = frozenset({"catalogue", "schemes", "graphics", "reports"})

_BAD_REQUEST = frozenset(
    {
        "WEBSITE_BODY_INVALID",
        "WEBSITE_CHANGES_REQUIRED",
        "WEBSITE_NO_CHANGES",
        "WEBSITE_FIELD_UNKNOWN",
    }
)
_NOT_FOUND = frozenset(
    {
        "WEBSITE_NOT_FOUND",
        "WEBSITE_FILE_NOT_FOUND",
        "WEBSITE_SCHEME_NOT_FOUND",
        "WEBSITE_LAYOUT_NOT_FOUND",
        "WEBSITE_REPORT_NOT_FOUND",
    }
)
_CONFLICT = frozenset(
    {
        "WEBSITE_DIRECTORY_NOT_EMPTY",
        "WEBSITE_STALE_REVISION",
        "WEBSITE_SCHEME_DEFAULT_REQUIRED",
    }
)


class SessionGateway(Protocol):
    def get_session(self, session_id: str, *, now: datetime) -> Any: ...

    def open_project(self, session_id: str, project_id: str, *, now: datetime) -> Any: ...


class MutationGate(Protocol):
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


class ProjectWebsiteHttpRoutes:
    """The publisher's surface: vocabulary, schemes, publish/list/delete and rendered files."""

    def __init__(
        self,
        *,
        service: ProjectWebsiteService,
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
        scope_pair = _parse_scope(split.path)
        if scope_pair is None:
            return None
        project_id, tail = scope_pair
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
        try:
            context = self._sessions.open_project(session_id, project_id, now=now).context
        except (ProjectLifecycleError, SessionError):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        auth = context.authorization_context(session.roles)
        if auth.tenant_id != context.tenant_id or auth.project_id != context.project_id:
            return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")
        tenant_id = context.tenant_id

        if verb in {"POST", "PUT", "PATCH", "DELETE"}:
            denial = self._write_denial(verb=verb, path=path, auth=auth, session=session)
            if denial is not None:
                return denial
            try:
                return self._write(
                    verb=verb,
                    tail=tail,
                    body=body,
                    tenant_id=tenant_id,
                    session=session,
                    session_id=session_id,
                    project_id=project_id,
                    context=context,
                    auth=auth,
                    query=split.query,
                    now=now,
                )
            except ProjectWebsiteError as exc:
                self._record_refusal(exc, tenant_id=tenant_id, session=session)
                return self._service_error(exc)
        if verb != "GET":
            return self._method_not_allowed()
        if not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        try:
            return self._read(
                tail=tail, tenant_id=tenant_id, project_id=project_id, context=context, auth=auth
            )
        except ProjectWebsiteError as exc:
            return self._service_error(exc)

    # -- reads ------------------------------------------------------------
    def _read(
        self,
        *,
        tail: list[str],
        tenant_id: str,
        project_id: str,
        context: Any = None,
        auth: Any = None,
    ) -> tuple[int, dict[str, str], bytes]:
        if not tail:
            listing = self._service.list_sites(tenant_id, project_id)
            catalogue = self._service.catalogue(tenant_id)
            listing.update(
                {
                    "topics": catalogue["topics"],
                    "fonts": catalogue["fonts"],
                    "schemes": catalogue["schemes"],
                    "limits": catalogue["limits"],
                    "privilege": catalogue["privilege"],
                    "graphics_families": catalogue["graphics_families"],
                    "report_subjects": catalogue["report_subjects"],
                    # The Web Site Display Properties dialog is the same window's Edit Scheme section, so the
                    # element inventory and the two tabs it is filed under ride the listing too rather than
                    # costing the browser a second round trip for a dialog the operator has already opened.
                    "scheme_tabs": catalogue["scheme_tabs"],
                    "scheme_elements": catalogue["scheme_elements"],
                    "element_limits": catalogue["element_limits"],
                }
            )
            if context is not None:
                # The Graphics tab is part of the same dialog the listing opens, so the assignable
                # layouts ride the listing rather than costing the browser a second round trip. The
                # Reports tab is the next step of that same dialog (printed p. 3 of 5, :22839-22841),
                # so it rides along for the same reason.
                listing["graphics"] = self._service.graphics_options(context, auth)
                listing["reports"] = self._service.reports_options(context, auth)
            return self._respond(listing)
        if tail == ["catalogue"]:
            return self._respond(self._service.catalogue(tenant_id))
        if tail == ["graphics"]:
            if context is None:
                return self._method_not_allowed()
            return self._respond(self._service.graphics_options(context, auth))
        if tail == ["reports"]:
            if context is None:
                return self._method_not_allowed()
            return self._respond(self._service.reports_options(context, auth))
        if tail == ["schemes"]:
            return self._respond(
                {
                    "contract_version": P6_PROJECT_WEBSITE_CONTRACT,
                    "schemes": [scheme.as_dict() for scheme in self._service.schemes(tenant_id)],
                }
            )
        if len(tail) >= 2 and tail[1] == "files":
            file_path = "/".join(unquote(part) for part in tail[2:])
            cleaned, content = self._service.read_file(tenant_id, project_id, tail[0], file_path)
            return (
                200,
                {
                    "Content-Type": "text/html; charset=utf-8",
                    "X-Content-Type-Options": "nosniff",
                    "Cache-Control": "no-store",
                },
                content.encode("utf-8"),
            )
        if len(tail) == 1 and tail[0] not in _RESERVED_TAILS:
            site = self._service.site(tenant_id, project_id, tail[0])
            payload = site.as_dict(include_files=True)
            return self._respond(payload)
        return self._method_not_allowed()

    # -- writes -----------------------------------------------------------
    def _write(
        self,
        *,
        verb: str,
        tail: list[str],
        body: bytes,
        tenant_id: str,
        session: Any,
        session_id: str,
        project_id: str,
        context: Any,
        auth: Any,
        query: str,
        now: datetime,
    ) -> tuple[int, dict[str, str], bytes]:
        # Delete verbs may arrive without a body; every other write needs a JSON object.
        if verb == "DELETE" and not body.strip():
            payload: dict[str, Any] = {}
        else:
            parsed, error = _json_body(body)
            if error is not None:
                return error
            assert parsed is not None
            payload = parsed
        action = _action_for(verb=verb, tail=tail)
        if action is None:
            return self._method_not_allowed()

        if action == "publish":
            snapshot_context = self._snapshot_context(
                context=context, project_id=project_id, session_id=session_id, now=now
            )
            result = self._service.publish(snapshot_context, auth, payload, actor_id=session.user_id)
            status = 200 if result.get("replaced") else 201
            entity_id = (result.get("website") or {}).get("website_id")
            audit_action = "project_website.publish"
            detail = {
                "website_id": entity_id,
                "directory": (result.get("website") or {}).get("directory"),
                "replaced": bool(result.get("replaced")),
            }
        elif action == "update":
            result = self._service.update(
                context, auth, tail[0], payload, actor_id=session.user_id
            )
            status = 200
            entity_id = (result.get("website") or {}).get("website_id")
            audit_action = "project_website.update"
            detail = {"website_id": entity_id}
        elif action == "delete":
            revision = _optional_revision(payload, query)
            result = self._service.delete(context, tail[0], expected_revision=revision)
            status = 200
            entity_id = result.get("deleted")
            audit_action = "project_website.delete"
            detail = {"website_id": entity_id}
        elif action == "scheme_save":
            result = self._service.save_scheme(tenant_id, payload)
            status = 201 if result.get("created") else 200
            entity_id = (result.get("scheme") or {}).get("scheme_id")
            audit_action = "project_website.scheme_save"
            detail = {
                "scheme_id": entity_id,
                "name": (result.get("scheme") or {}).get("name"),
                "replaced": not bool(result.get("created")),
            }
        elif action == "scheme_delete":
            result = self._service.delete_scheme(tenant_id, tail[1])
            status = 200
            entity_id = result.get("deleted")
            audit_action = "project_website.scheme_delete"
            detail = {"scheme_id": entity_id}
        else:  # pragma: no cover - _action_for only returns the names above
            return self._method_not_allowed()

        self._record_audit(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=session.user_id,
            action=audit_action,
            entity_id=None if entity_id is None else str(entity_id),
            detail=detail,
        )
        return self._respond(result, status=status)

    def _snapshot_context(
        self, *, context: Any, project_id: str, session_id: str, now: datetime
    ) -> Any:
        """Return the opened context, enriched with the project's display name when listable."""

        name = ""
        lister = getattr(self._sessions, "list_projects", None)
        if callable(lister):
            try:
                listed = lister(session_id, now=now)
                for summary in getattr(listed, "projects", ()) or ():
                    if getattr(summary, "project_id", None) == project_id:
                        name = str(getattr(summary, "name", "") or "")
                        break
            except (ProjectLifecycleError, SessionError):
                name = ""
        if not name:
            return context
        return _NamedContext(context=context, project_name=name)

    # -- gates ------------------------------------------------------------
    def _check_module_gate(
        self, *, session: Any, path: str
    ) -> tuple[int, dict[str, str], bytes] | None:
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
            entity_id=ENGINEERING_MODULE,
            detail=detail,
        )
        return self._error(403, MODULE_DENIED, "error.module.denied", detail)

    def _write_denial(
        self, *, verb: str, path: str, auth: Any, session: Any
    ) -> tuple[int, dict[str, str], bytes] | None:
        route = route_privilege(verb, path, project_id=auth.project_id)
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
                action="privilege.denied" if profile_denied else "project_website.denied",
                entity_kind="security" if profile_denied else "project_website",
                entity_id=route.key if profile_denied else "WEBSITE_WRITE_REFUSED",
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            return self._error(
                403, "WEBSITE_WRITE_REFUSED", "error.project_website.write_not_authorized"
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="project_website.denied",
            entity_id="WEBSITE_WRITE_REFUSED",
        )
        return self._error(
            403, "WEBSITE_WRITE_REFUSED", "error.project_website.write_not_authorized"
        )

    # -- helpers ----------------------------------------------------------
    def _service_error(self, exc: ProjectWebsiteError) -> tuple[int, dict[str, str], bytes]:
        return self._error(_status_for(exc.code), exc.code, _message_key(exc.code), _error_detail(exc))

    def _record_refusal(
        self, exc: ProjectWebsiteError, *, tenant_id: str, session: Any
    ) -> None:
        if _status_for(exc.code) < 409:
            return
        self._record_audit(
            tenant_id=tenant_id,
            project_id=None,
            actor_user_id=session.user_id,
            action="project_website.refused",
            entity_id=exc.code,
            detail={"reason": exc.detail},
        )

    def _now(self) -> datetime:
        if self._clock is not None:
            return self._clock.now()
        return datetime.now(timezone.utc)

    def _record_audit(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_id: str | None,
        entity_kind: str = "project_website",
        detail: dict[str, object] | None = None,
    ) -> None:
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
        except Exception:  # noqa: BLE001 - audit failure never fails the request
            return

    @staticmethod
    def _respond(payload: object, *, status: int = 200) -> tuple[int, dict[str, str], bytes]:
        return ProjectWebsiteHttpRoutes._json(status, payload)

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
            "contract_version": P6_PROJECT_WEBSITE_CONTRACT,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return ProjectWebsiteHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


class _NamedContext:
    """The opened project context with the project's display name attached for the renderer."""

    def __init__(self, *, context: Any, project_name: str) -> None:
        self._context = context
        self.project_name = project_name

    def __getattr__(self, name: str) -> Any:
        return getattr(self._context, name)


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/project-websites[…]`` → ``(project id, tail)``."""

    path = urlsplit(path).path
    segments = [unquote(segment) for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != PROJECT_WEBSITE_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


def _action_for(*, verb: str, tail: list[str]) -> str | None:
    if verb == "POST" and not tail:
        return "publish"
    if verb == "POST" and tail == ["schemes"]:
        return "scheme_save"
    if verb == "DELETE" and len(tail) == 2 and tail[0] == "schemes":
        return "scheme_delete"
    if verb in {"PATCH", "PUT"} and len(tail) == 1 and tail[0] not in _RESERVED_TAILS:
        return "update"
    if verb == "DELETE" and len(tail) == 1 and tail[0] not in _RESERVED_TAILS:
        return "delete"
    return None


def _revision(payload: Mapping[str, Any], query: str) -> int:
    raw = payload.get("revision", _query_value(query, "revision"))
    try:
        value = int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise ProjectWebsiteError("INVALID_WEBSITE_REVISION", {"field": "revision"}) from None
    if isinstance(raw, bool) or value < 0:
        raise ProjectWebsiteError("INVALID_WEBSITE_REVISION", {"field": "revision"})
    return value


def _optional_revision(payload: Mapping[str, Any], query: str) -> int | None:
    if payload.get("revision") is None and _query_value(query, "revision") is None:
        return None
    return _revision(payload, query)


def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    try:
        text = body.decode("utf-8") if body else "{}"
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, ProjectWebsiteHttpRoutes._error(
            400, "WEBSITE_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, ProjectWebsiteHttpRoutes._error(
            400, "WEBSITE_BODY_INVALID", "error.request.invalid"
        )
    return payload, None


def _query_value(query: str, key: str) -> str | None:
    for pair in query.split("&"):
        name, _, value = pair.partition("=")
        if name == key and value:
            return unquote(value)
    return None


def _status_for(code: str) -> int:
    if code in _NOT_FOUND:
        return 404
    if code in _CONFLICT:
        return 409
    if code.startswith("INVALID_"):
        return 400
    if code in _BAD_REQUEST:
        return 400
    return 400


def _message_key(code: str) -> str:
    if code.startswith("WEBSITE_"):
        return "error.project_website." + code[len("WEBSITE_"):].lower()
    if code.startswith("INVALID_WEBSITE_"):
        return "error.project_website." + code[len("INVALID_WEBSITE_"):].lower()
    if code.startswith("INVALID_"):
        return "error.project_website." + code[len("INVALID_"):].lower()
    return "error.request.invalid"


def _error_detail(exc: ProjectWebsiteError) -> dict[str, object] | None:
    if exc.detail is None:
        return None
    if isinstance(exc.detail, Mapping):
        return {str(key): value for key, value in exc.detail.items()}
    return {"reason": exc.detail}


__all__ = [
    "PROJECT_WEBSITE_NAMESPACE",
    "ProjectWebsiteHttpRoutes",
    "P6_PROJECT_WEBSITE_CONTRACT",
    "SESSION_COOKIE",
    "AuditRecorder",
    "MutationGate",
    "SessionGateway",
    "_parse_scope",
]
