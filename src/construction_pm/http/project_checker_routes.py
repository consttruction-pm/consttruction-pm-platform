"""HTTP boundary for the Project Checker (TOOLS-001).

Namespace: ``/api/projects/<id>/p6/project-checker[…]``.

| Method | Path | Meaning |
| --- | --- | --- |
| GET | ``/p6/project-checker`` | the dialog row: the projects that can be selected, the option defaults, the last run |
| GET | ``/p6/project-checker/catalogue`` | the groups, severities, every check with its SQL, the stated limitations |
| POST | ``/p6/project-checker/run`` | run the selected checks over the selected projects and record the report |
| GET | ``/p6/project-checker/runs`` | the register: runs recorded for this project, newest first (``?limit=``) |
| GET | ``/p6/project-checker/runs/<run id>`` | one stored report, verified against its digest |
| GET | ``/p6/project-checker/runs/<run id>/report.html`` | the same report as the HTML document Help index 454 describes |

The body of ``/run`` carries the Options area of the dialog: ``project_ids[]`` (index 453: "Select
at least one project from the list of available projects"), ``groups[]`` (Business Rule Checks,
Foreign Key Checks, Unique Key Constraints), ``group_by_options``, ``priority_only`` ("severity 3
and 4 checks will not be run"), ``errors_only`` ("the report will only list violations"), and
``overwrite_existing`` (which decides whether the file name carries the timestamp).

Permission basis: Help index 453 splits the tool by backend. On Oracle, MS SQL and Cloud Connect
only Admin Superuser or Project Superuser may reach it; "If P6 Professional is using SQLite, any
user can access the Project Checker." The composition passes that fact in as ``superuser_only``
together with the platform's own profile resolution, so a deployment that stores projects in
PostgreSQL refuses the tool for anyone holding neither superuser profile -- with
``PROJECT_CHECKER_SUPERUSER_REQUIRED`` and a security audit event -- and answers the Project
Superuser only for the projects its assignment row names. The preview slice, which is the SQLite
backend Help describes, keeps the run on the ordinary project read: a check that writes nothing to
the project has no business asking for write there. The "Enable Project Checker" option of the
Database Configuration dialog box (Ch.14, printed page 49 of 187, corpus index 570) remains an
open decision, recorded rather than quietly dropped.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import unquote, urlsplit

from ..project_checker import CONTRACT_VERSION, ProjectCheckerRefusal
from ..project_checker_api import ProjectCheckerApiError, ProjectCheckerService, RunRequest
from ..project_checker_persistence import (
    DEFAULT_LIST_LIMIT,
    ProjectCheckerPersistenceError,
)
from ..application.authorization import (
    Permission,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from ..status_update import SUPERUSER_PROFILES
from ..application.project_lifecycle import ProjectLifecycleError, SessionError
from ..backend_p0.models import BackendScope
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
PROJECT_CHECKER_NAMESPACE = "project-checker"
_LIST_LIMIT_MAX = 200

_BAD_REQUEST = frozenset(
    {
        "PROJECT_CHECKER_NO_PROJECT",
        "PROJECT_CHECKER_NO_GROUP",
        "PROJECT_CHECKER_UNKNOWN_GROUP",
        "PROJECT_CHECKER_DUPLICATE_PROJECT",
        "PROJECT_CHECKER_GROUP_LIST_INVALID",
        "PROJECT_CHECKER_PROJECT_LIST_INVALID",
        "PROJECT_CHECKER_PROJECT_UNKNOWN",
        "PROJECT_CHECKER_SCOPE_PROJECT_MISSING",
        "PROJECT_CHECKER_LIMIT_INVALID",
        "PROJECT_CHECKER_RUN_ID_REQUIRED",
        "PROJECT_CHECKER_TENANT_REQUIRED",
        "PROJECT_CHECKER_DIGEST_REQUIRED",
        "PROJECT_CHECKER_CONTRACT_MISMATCH",
    }
)
_NOT_FOUND = frozenset({"PROJECT_CHECKER_RUN_NOT_FOUND"})
_CONFLICT = frozenset({"PROJECT_CHECKER_RUN_ID_CONFLICT"})
_SERVER_ERROR = frozenset(
    {
        "PROJECT_CHECKER_RUN_UNREADABLE",
        "PROJECT_CHECKER_DIGEST_MISMATCH",
        "PROJECT_CHECKER_LIMIT_OUT_OF_RANGE",
    }
)


class SessionGateway(Protocol):
    """The part of the lifecycle application service this router needs."""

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


class ProjectCheckerHttpRoutes:
    """The dialog's two halves: what may be checked, then what the last runs found."""

    def __init__(
        self,
        *,
        service: ProjectCheckerService,
        sessions: SessionGateway,
        administration_api: MutationGate | None = None,
        authorization_policy: RoleBasedAuthorizationPolicy | None = None,
        audit_recorder: AuditRecorder | None = None,
        clock: Any | None = None,
        superuser_only: bool = False,
        profile_reader: Any | None = None,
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
        # Help G57535-02 Ch.11 (printed p. 29): "If P6 Professional is using Oracle, Microsoft
        # SQL, or using Cloud Connect, only users with Admin Superuser or Project Superuser rights
        # can access the Project Checker ... If P6 Professional is using SQLite, any user can
        # access the Project Checker." ``superuser_only`` is the composition's answer to which
        # backend this deployment stores projects on, and ``profile_reader`` is the platform's own
        # profile resolution -- the global scope for Admin Superuser and the per-project row for
        # Project Superuser -- so the sentence's second half ("Project Superuser rights can only
        # run the Project Checker against the projects for which they are a Project Superuser") is
        # answered by the same rows the Security Profiles window writes.
        self._superuser_only = superuser_only
        self._profile_reader = profile_reader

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
        scope_paths = _parse_scope(split.path)
        if scope_paths is None:
            return None
        project_id, tail = scope_paths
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
        scope = BackendScope(context.tenant_id, context.project_id, context.revision)

        if self._superuser_only:
            denial = self._superuser_denial(auth=auth, session=session)
            if denial is not None:
                return denial

        if verb in {"POST", "PUT", "PATCH", "DELETE"}:
            denial = self._run_denial(verb=verb, path=path, auth=auth, session=session, tail=tail)
            if denial is not None:
                return denial
            return self._apply(tail=tail, body=body, scope=scope, session=session)
        if not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        try:
            return self._read(tail=tail, query=split.query, scope=scope)
        except (ProjectCheckerApiError, ProjectCheckerPersistenceError, ProjectCheckerRefusal) as exc:
            self._record_refusal(exc, scope=scope, session=session, tail=tail)
            return self._service_error(exc)

    def _superuser_denial(self, *, auth: Any, session: Any) -> tuple[int, dict[str, str], bytes] | None:
        """Refuse the tool on a non-SQLite backend unless a superuser profile was assigned.

        The comparison accepts both spellings ``SUPERUSER_PROFILES`` holds (the display
        name the Security Profiles window stores and the builtin profile id the assignment
        rows resolve to), and a reader that is not wired is a refusal rather than a pass:
        a deployment that mounted the dialog on PostgreSQL without knowing how to resolve
        profiles must not fall open.
        """

        profiles = {
            str(item).strip().lower()
            for item in (self._profile_reader(auth) if self._profile_reader is not None else ())
        }
        if profiles & {name.lower() for name in SUPERUSER_PROFILES}:
            return None
        detail = {"backend": "non-sqlite", "reason": "superuser-profile-required"}
        self._record_audit(
            tenant_id=str(auth.tenant_id),
            project_id=str(auth.project_id),
            actor_user_id=str(getattr(session, "user_id", "") or ""),
            action="project_checker.superuser_required",
            entity_kind="security",
            entity_id="PROJECT_CHECKER_SUPERUSER_REQUIRED",
            detail=detail,
        )
        return self._error(
            403, "PROJECT_CHECKER_SUPERUSER_REQUIRED", "error.authorization.denied", detail
        )

    # -- reads ------------------------------------------------------------
    def _read(
        self, *, tail: list[str], query: str, scope: BackendScope
    ) -> tuple[int, dict[str, str], bytes]:
        if not tail:
            return self._respond(self._service.dialog_row(scope))
        if tail == ["catalogue"]:
            return self._respond(self._service.catalogue())
        if tail == ["runs"]:
            limit_response, limit = self._limit(query)
            if limit_response is not None:
                return limit_response
            return self._respond(self._service.list_runs(scope, limit=limit))
        if tail[:1] == ["runs"] and len(tail) in {2, 3}:
            run_id = unquote(tail[1])
            if len(tail) == 3 and tail[2] != "report.html":
                return self._method_not_allowed()
            document = self._service.open_run(scope, run_id)
            if len(tail) == 3:
                return self._html(200, self._service.report_html(scope, run_id), document)
            return self._respond(document)
        return self._method_not_allowed()

    # -- the run ----------------------------------------------------------
    def _apply(
        self,
        *,
        tail: list[str],
        body: bytes,
        scope: BackendScope,
        session: Any,
    ) -> tuple[int, dict[str, str], bytes]:
        if tail != ["run"]:
            return self._method_not_allowed()
        payload, error = _json_body(body)
        if error is not None:
            return error
        assert payload is not None
        try:
            request = RunRequest.from_payload(payload, default_project_id=scope.project_id)
            document = self._service.run(scope, request, actor_user_id=session.user_id)
        except (ProjectCheckerApiError, ProjectCheckerPersistenceError, ProjectCheckerRefusal) as exc:
            self._record_refusal(exc, scope=scope, session=session, tail=tail)
            return self._service_error(exc)
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="project_checker.run",
            entity_id=document["run_id"],
            detail=_audit_detail(document),
        )
        return self._respond(document)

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
            entity_kind="security",
            entity_id=ENGINEERING_MODULE,
            detail=detail,
        )
        return self._error(403, MODULE_DENIED, "error.module.denied", detail)

    def _run_denial(
        self, *, verb: str, path: str, auth: Any, session: Any, tail: list[str]
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Why a run needs only the read it is answering, and what stops everything else.

        Help index 453's SQLite sentence is the whole permission rule for this tool, and the
        tool writes nothing to the project: the checks are ``SELECT`` statements, and the only row
        the run creates is its own report in ``project_checker_runs``. So a profile that can read
        the project can assess it, and a reader who cannot is refused here rather than after the
        statements have run. Any other verb under the namespace is refused outright.
        """

        if tail != ["run"] or verb != "POST":
            return self._method_not_allowed()
        route = route_privilege(verb, path, b"", project_id=auth.project_id)
        decision = (
            self._administration_api.mutation_gate(auth, route=route)
            if self._administration_api is not None and route is not None
            else None
        )
        if decision is not None and not decision.allowed:
            profile_denied = decision.reason == "profile-denied"
            self._record_audit(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                action="privilege.denied" if profile_denied else "project_checker.denied",
                entity_kind="security" if profile_denied else "project_checker",
                entity_id=route.key if profile_denied else "PROJECT_CHECKER_NOT_AUTHORIZED",
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            return self._error(
                403, "PROJECT_CHECKER_NOT_AUTHORIZED", "error.project_checker.not_authorized"
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="project_checker.denied",
            entity_id="PROJECT_CHECKER_NOT_AUTHORIZED",
        )
        return self._error(
            403, "PROJECT_CHECKER_NOT_AUTHORIZED", "error.project_checker.not_authorized"
        )

    # -- helpers ----------------------------------------------------------
    def _limit(self, query: str) -> tuple[Any | None, int]:
        raw = _query_value(query, "limit")
        if raw is None:
            return None, DEFAULT_LIST_LIMIT
        try:
            limit = int(raw)
        except ValueError:
            return (
                self._error(
                    400,
                    "PROJECT_CHECKER_LIMIT_INVALID",
                    "error.project_checker.limit_invalid",
                    {"detail": {"limit": raw}},
                ),
                DEFAULT_LIST_LIMIT,
            )
        if limit < 1 or limit > _LIST_LIMIT_MAX:
            return (
                self._error(
                    400,
                    "PROJECT_CHECKER_LIMIT_INVALID",
                    "error.project_checker.limit_invalid",
                    {"detail": {"limit": raw}},
                ),
                DEFAULT_LIST_LIMIT,
            )
        return None, limit

    def _respond(self, payload: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
        return self._json(200, payload)

    def _html(
        self, status: int, markup: str, document: Mapping[str, Any]
    ) -> tuple[int, dict[str, str], bytes]:
        """The report as Help names it, offered as an attachment under its own file name."""

        return (
            status,
            {
                "Content-Type": "text/html; charset=utf-8",
                "Content-Disposition": 'inline; filename="' + str(document["report_file_name"]) + '"',
            },
            markup.encode("utf-8"),
        )

    def _service_error(self, exc: Any) -> tuple[int, dict[str, str], bytes]:
        code = str(getattr(exc, "code", "") or "PROJECT_CHECKER_REFUSED")
        return self._error(
            _status_for(code),
            code,
            _message_key(code),
            {"detail": _jsonable(getattr(exc, "detail", None))}
            if getattr(exc, "detail", None)
            else ({"detail": str(exc)} if isinstance(exc, ProjectCheckerRefusal) else None),
        )

    def _record_refusal(
        self, exc: Any, *, scope: BackendScope, session: Any, tail: list[str]
    ) -> None:
        if _status_for(str(getattr(exc, "code", ""))) < 409:
            return
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="project_checker.refused",
            entity_kind="project_checker",
            entity_id=str(getattr(exc, "code", "PROJECT_CHECKER_REFUSED")),
            detail={"request": "/".join(tail), "detail": _jsonable(getattr(exc, "detail", None))},
        )

    def _now(self) -> datetime:
        if self._clock is not None:
            return self._clock.now()
        # ``get_session``/``open_project`` below refuse a naive now
        # (SessionError: NOW_MUST_BE_TIMEZONE_AWARE), and this family answers that as
        # 401 SESSION_REQUIRED, so a deployment built without a clock would hide the
        # Project Checker dialog from a signed-in administrator.
        return datetime.now(timezone.utc)

    def _record_audit(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_id: str | None,
        entity_kind: str = "project_checker",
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
            "contract_version": CONTRACT_VERSION,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return ProjectCheckerHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    try:
        text = body.decode("utf-8") if body else "{}"
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, ProjectCheckerHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, ProjectCheckerHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    return payload, None


def _status_for(code: str) -> int:
    if code in _SERVER_ERROR:
        return 500
    if code in _NOT_FOUND:
        return 404
    if code in _CONFLICT:
        return 409
    if code in _BAD_REQUEST:
        return 400
    return 409


def _message_key(code: str) -> str:
    if code.startswith("PROJECT_CHECKER_"):
        return "error.project_checker." + code[len("PROJECT_CHECKER_"):].lower()
    return "error.request.invalid"


def _jsonable(value: Any) -> Any:
    try:
        return json.loads(json.dumps(value, default=str))
    except (TypeError, ValueError):
        return repr(value)


def _audit_detail(document: Mapping[str, Any]) -> dict[str, object]:
    """The numbers an auditor asks about a health run, not the whole report."""

    totals = document.get("totals")
    detail: dict[str, object] = {
        "report_file_name": document.get("report_file_name"),
        "digest": document.get("digest"),
        "groups": list(document.get("options", {}).get("groups", ())),
        "projects": list(document.get("projects", ())),
    }
    if isinstance(totals, Mapping):
        detail["totals"] = _jsonable(dict(totals))
    return detail


def _query_value(query: str, key: str) -> str | None:
    for pair in query.split("&"):
        name, _, value = pair.partition("=")
        if name == key and value:
            return unquote(value)
    return None


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/project-checker[…]`` → ``(project id, tail)``."""

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != PROJECT_CHECKER_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


__all__ = [
    "PROJECT_CHECKER_NAMESPACE",
    "SESSION_COOKIE",
    "AuditRecorder",
    "MutationGate",
    "ProjectCheckerHttpRoutes",
    "SessionGateway",
    "_parse_scope",
]
