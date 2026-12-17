"""HTTP boundary for the leveling log (SCH-005).

Namespace: ``/api/projects/<id>/p6/leveling-log[…]``.

| Method | Path | Meaning |
| --- | --- | --- |
| GET | ``/p6/leveling-log`` | the runs recorded for this project, newest first |
| GET | ``/p6/leveling-log/catalogue`` | the contract's vocabularies and its immutability statement |
| GET | ``/p6/leveling-log/by-run/<calculation run identity>`` | the log of the calculation on screen |
| GET | ``/p6/leveling-log/<id>`` | one full log document |
| GET | ``/p6/leveling-log/<id>/export`` | the log-file form, with its content hash |
| POST/PUT/PATCH/DELETE | ``/p6/leveling-log[…]`` | refused: ``LEVELING_LOG_IMMUTABLE`` |

There is deliberately no "create a log" endpoint. A log is what a leveling run
produced, and the only writer is the evaluation seam in
:mod:`construction_pm.schedule_evaluator`, reached through the authoritative
calculation route (``POST /api/v1/schedule/query``). A form that could type a verdict
into the register would turn the leveling log into a claim about a schedule rather than
evidence of one -- which is exactly what the reference product's log file is not.

What the surface answers, in Help terms: Tools > Level Resources writes the leveling
result out ("Mark the **Log to File** checkbox to record your leveling results in a log
file", G57535-02 Ch.6 index 301, printed "Page 39 of 61"), and the same procedure notes
assignments that failed leveling even when others succeeded (index 302, printed "Page 40
of 61"). Those two sentences are the list row (verdict + counts) and the document
(conflicts, moves, deferrals, residuals).

Permission basis: Admin > Project > "Level Resources option … determines whether the
profile will enable users to level resources" (G57530-01 p.69, committed inside
G57535-02 Ch.12 at p.489). Reads need the ordinary project read; any write attempt is
answered by that box first and by the register's immutability second.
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
from ..leveling_log import (
    DEFERRED_REASONS,
    FEASIBILITY_VERDICTS,
    LEVELING_LOG_CONTRACT,
    MOVE_DIRECTIONS,
    LevelingLogError,
)
from ..leveling_log_api import DEFAULT_LIST_LIMIT, LevelingLogService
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
LEVELING_LOG_NAMESPACE = "leveling-log"
_LIST_LIMIT_MAX = 200
# ``by-run`` is a reserved tail, not a log id: a run identity is a sha256 hex string,
# so no recorded document can collide with the word.
_BY_RUN_TAIL = "by-run"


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


class LevelingLogHttpRoutes:
    """The read surface of one project's leveling history."""

    def __init__(
        self,
        *,
        service: LevelingLogService,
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
        try:
            context = self._sessions.open_project(session_id, project_id, now=now).context
        except (ProjectLifecycleError, SessionError):
            # An unknown project or no membership: the register says nothing about it.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        auth = context.authorization_context(session.roles)
        if auth.tenant_id != context.tenant_id or auth.project_id != context.project_id:
            return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")

        if verb in {"POST", "PUT", "PATCH", "DELETE"}:
            denial = self._write_denial(verb=verb, path=path, auth=auth, session=session, body=body)
            if denial is not None:
                return denial
            # Passed the box; the register itself is the second refusal.
            target = tail[0] if tail and tail[0] != _BY_RUN_TAIL else None
            self._record_audit(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                action="leveling_log.immutable",
                entity_id=target,
            )
            try:
                self._service.refuse_mutation(action=verb, target=target)
            except LevelingLogError as exc:
                return self._service_error(exc)
            return self._error(409, "LEVELING_LOG_IMMUTABLE", "error.leveling_log.immutable")
        if not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")

        return self._route(verb=verb, tail=tail, query=split.query, auth=auth, session=session)

    def _route(
        self,
        *,
        verb: str,
        tail: list[str],
        query: str,
        auth: Any,
        session: Any,
    ) -> tuple[int, dict[str, str], bytes]:
        if verb != "GET":
            return self._method_not_allowed()
        if not tail:
            return self._list(auth=auth, session=session, query=query)
        if tail == ["catalogue"]:
            return self._json(200, self._service.catalogue())
        if tail[:1] == [_BY_RUN_TAIL]:
            if len(tail) != 2 or not tail[1]:
                return self._error(400, "LEVELING_LOG_RUN_ID", "error.leveling_log.run_id")
            return self._by_run(
                auth=auth, session=session, calculation_run_identity=unquote(tail[1])
            )
        if len(tail) == 1:
            return self._open(auth=auth, session=session, log_id=unquote(tail[0]))
        if len(tail) == 2 and tail[1] == "export":
            return self._export(auth=auth, session=session, log_id=unquote(tail[0]))
        return self._method_not_allowed()

    # -- handlers ---------------------------------------------------------
    def _list(self, *, auth: Any, session: Any, query: str) -> tuple[int, dict[str, str], bytes]:
        limit_response, limit = self._limit(query)
        if limit_response is not None:
            return limit_response
        verdict = _query_value(query, "verdict")
        try:
            result = self._service.list_logs(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                verdict=verdict,
                limit=limit,
            )
        except LevelingLogError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _open(self, *, auth: Any, session: Any, log_id: str) -> tuple[int, dict[str, str], bytes]:
        try:
            result = self._service.open_log(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                log_id=log_id,
            )
        except LevelingLogError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _by_run(
        self, *, auth: Any, session: Any, calculation_run_identity: str
    ) -> tuple[int, dict[str, str], bytes]:
        try:
            result = self._service.open_run_log(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                calculation_run_identity=calculation_run_identity,
            )
        except LevelingLogError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _export(self, *, auth: Any, session: Any, log_id: str) -> tuple[int, dict[str, str], bytes]:
        try:
            result = self._service.export_log(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                log_id=log_id,
            )
        except LevelingLogError as exc:
            return self._service_error(exc)
        return self._json(200, result)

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
        """The refusal this write deserves, or ``None`` when the box permits it.

        Same precedence as every other gated family: an assigned profile decides
        before the coarse role, so a viewer whose profile grants "Level Resources"
        is answered by the register (immutability) rather than by the role bridge,
        and a planner whose profile denies it gets ``PRIVILEGE_DENIED``.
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
                action="privilege.denied" if profile_denied else "leveling_log.denied",
                entity_kind="security" if profile_denied else "leveling_log",
                entity_id=route.key if profile_denied else "LEVELING_LOG_WRITE_NOT_AUTHORIZED",
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            return self._error(
                403, "LEVELING_LOG_WRITE_NOT_AUTHORIZED", "error.leveling_log.write_not_authorized"
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="leveling_log.denied",
            entity_id="LEVELING_LOG_WRITE_NOT_AUTHORIZED",
        )
        return self._error(
            403, "LEVELING_LOG_WRITE_NOT_AUTHORIZED", "error.leveling_log.write_not_authorized"
        )

    # -- helpers ----------------------------------------------------------
    def _limit(self, query: str) -> tuple[Any | None, int]:
        raw = _query_value(query, "limit")
        if raw is None:
            return None, DEFAULT_LIST_LIMIT
        try:
            limit = int(raw)
        except ValueError:
            return self._error(400, "LEVELING_LOG_LIMIT", "error.leveling_log.limit"), DEFAULT_LIST_LIMIT
        if limit < 1 or limit > _LIST_LIMIT_MAX:
            return self._error(400, "LEVELING_LOG_LIMIT", "error.leveling_log.limit"), DEFAULT_LIST_LIMIT
        return None, limit

    def _service_error(self, exc: LevelingLogError) -> tuple[int, dict[str, str], bytes]:
        return self._error(
            exc.status,
            exc.code,
            _message_key(exc.code),
            {"detail": exc.detail} if exc.detail else None,
        )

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
        entity_kind: str = "leveling_log",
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
            "contract_version": LEVELING_LOG_CONTRACT,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return LevelingLogHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _query_value(query: str, key: str) -> str | None:
    for pair in query.split("&"):
        name, _, value = pair.partition("=")
        if name == key and value:
            return unquote(value)
    return None


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/leveling-log[…]`` → ``(project id, tail)``."""

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != LEVELING_LOG_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


def _message_key(code: str) -> str:
    if code.startswith("LEVELING_LOG_"):
        return "error.leveling_log." + code[len("LEVELING_LOG_"):].lower()
    return "error.request.invalid"


__all__ = [
    "DEFERRED_REASONS",
    "FEASIBILITY_VERDICTS",
    "LEVELING_LOG_CONTRACT",
    "LEVELING_LOG_NAMESPACE",
    "MOVE_DIRECTIONS",
    "SESSION_COOKIE",
    "AuditRecorder",
    "LevelingLogHttpRoutes",
    "MutationGate",
    "SessionGateway",
    "_parse_scope",
]
