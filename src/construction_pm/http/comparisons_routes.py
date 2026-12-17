"""HTTP boundary for the Comparisons window (CUBI-003).

Namespace: ``/api/projects/<id>/p6/comparisons[…]``, where ``<id>`` is always the
**reflection** — the project the user is standing in. The source side is not a path
parameter: the engine resolves it from the stored reflection link and then re-reads it at
its current revision (CMP-01 §213), so a client cannot point this window at a project the
session may not read.

| Method | Path | Meaning |
| --- | --- | --- |
| GET | ``/p6/comparisons`` | the difference as it stands now — nothing is banked |
| POST | ``/p6/comparisons`` | record that difference as an immutable run |
| GET | ``/p6/comparisons/latest`` | the stored run, reopened without recomputing |
| GET | ``/p6/comparisons/history`` | the recorded runs for this reflection, newest first |
| GET | ``/p6/comparisons/run/<run id>`` | one stored run, payload included |
| GET | ``/p6/comparisons/catalogue`` | the engine's own vocabularies |
| PUT/PATCH/DELETE | ``/p6/comparisons[…]`` | refused: ``COMPARISONS_IMMUTABLE`` |

Two deliberate absences:

* **No apply.** Moving reflection values into the source needs the checkout lease, the
  option gates and the revision check that only the scenario line's merge service holds
  (``POST /api/projects/<source id>/scenario/merge``, G57535-02 page index 633, printed
  "Page 112 of 187"). A second, weaker apply path in this namespace would be the one place
  where a comparison and a merge could disagree, so the verb is refused instead.
* **No invented privilege.** Oracle's v26 privilege list has no box for project comparison,
  so reads take the ordinary project read and recording a run takes the ordinary project
  write. The coarse role decides; :mod:`construction_pm.privilege_gates` is not extended for
  this family, which is stated here because its absence is otherwise easy to mistake for an
  oversight.

The grid itself is whatever :class:`construction_pm.scenario_diff.ScenarioDifferenceService`
produced, under ``result``: ``groups`` for the *Group Changes by* banding, ``differences[]``
with ``status``/``fields[].before/after`` for the columns of page index 634 (printed "Page
113 of 187"), and ``coverage.not_compared`` for the domains this release does not read.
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
from ..comparisons_api import (
    COMPARISONS_CONTRACT,
    COMPARISONS_NAMESPACE,
    DEFAULT_HISTORY_LIMIT,
    ComparisonsError,
    ComparisonsService,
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

# Reserved tails, so a tail is never mistaken for a run id. Recorded run ids start with
# ``diff-`` (the engine builds them from the payload digest), so these words cannot collide
# with a real id.
_LATEST_TAIL = "latest"
_HISTORY_TAIL = "history"
_RUN_TAIL = "run"
_CATALOGUE_TAIL = "catalogue"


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


class ComparisonsHttpRoutes:
    """One reflection's comparison surface, served from the scenario difference engine."""

    def __init__(
        self,
        *,
        service: ComparisonsService,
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
            # Unknown project or no membership: the window shows nothing about it, and says
            # nothing about why.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        auth = context.authorization_context(session.roles)
        if auth.tenant_id != context.tenant_id or auth.project_id != context.project_id:
            return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")

        group_by = _query_value(split.query, "group_by")
        if verb == "POST" and not tail:
            denial = self._write_denial(verb=verb, path=path, auth=auth, session=session, body=body)
            if denial is not None:
                return denial
            return self._call(
                lambda: self._service.record(
                    session_id=session_id,
                    project_id=project_id,
                    tenant_id=auth.tenant_id,
                    actor_user_id=session.user_id,
                    **({"group_by": group_by} if group_by else {}),
                )
            )
        if verb in {"PUT", "PATCH", "DELETE"} or (verb == "POST" and tail):
            denial = self._write_denial(verb=verb, path=path, auth=auth, session=session, body=body)
            if denial is not None:
                return denial
            # Past the role gate; the run itself is the second refusal.
            self._record_audit(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                action="comparisons.immutable",
                entity_id=_tail_target(tail),
            )
            try:
                self._service.refuse_mutation(action=verb, target=_tail_target(tail))
            except ComparisonsError as exc:
                return self._service_error(exc)
            return self._error(409, "COMPARISONS_IMMUTABLE", "error.comparisons.immutable")
        if verb != "GET":
            return self._method_not_allowed()
        if not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")

        return self._route(
            tail=tail,
            query=split.query,
            group_by=group_by,
            auth=auth,
            session=session,
            session_id=session_id,
            project_id=project_id,
        )

    def _route(
        self,
        *,
        tail: list[str],
        query: str,
        group_by: str | None,
        auth: Any,
        session: Any,
        session_id: str,
        project_id: str,
    ) -> tuple[int, dict[str, str], bytes]:
        if not tail:
            return self._call(
                lambda: self._service.view(
                    session_id=session_id,
                    project_id=project_id,
                    tenant_id=auth.tenant_id,
                    actor_user_id=session.user_id,
                    **({"group_by": group_by} if group_by else {}),
                )
            )
        if tail == [_CATALOGUE_TAIL]:
            return self._json(200, self._service.catalogue())
        if tail == [_LATEST_TAIL]:
            return self._call(
                lambda: self._service.latest(
                    session_id=session_id,
                    project_id=project_id,
                    tenant_id=auth.tenant_id,
                    actor_user_id=session.user_id,
                )
            )
        if tail == [_HISTORY_TAIL]:
            limit_response, limit = self._limit(query)
            if limit_response is not None:
                return limit_response
            return self._call(
                lambda: self._service.history(
                    tenant_id=auth.tenant_id,
                    project_id=project_id,
                    limit=limit,
                )
            )
        if tail[:1] == [_RUN_TAIL]:
            if len(tail) != 2 or not tail[1]:
                return self._error(400, "COMPARISONS_RUN_ID", "error.comparisons.run_id")
            return self._call(
                lambda: self._service.open_run(
                    tenant_id=auth.tenant_id,
                    project_id=project_id,
                    run_id=unquote(tail[1]),
                )
            )
        return self._method_not_allowed()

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
        """The refusal this write deserves, or ``None`` when the role allows it.

        ``route_privilege`` returns ``None`` for this namespace, because v26 has no
        comparison box to map a profile permission to. That is not a gap to fill by
        inventing one: the coarse ``PROJECT_WRITE`` decides, and if a deployment later adds
        a profile-level rule for comparison, this order already leaves room for it (profile
        before role, exactly as the other gated families do).
        """

        route = route_privilege(verb, path, body, project_id=auth.project_id)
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
                action="privilege.denied" if profile_denied else "comparisons.denied",
                entity_kind="security" if profile_denied else "comparisons",
                entity_id=route.key if profile_denied else "COMPARISONS_WRITE_NOT_AUTHORIZED",
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            return self._error(
                403,
                "COMPARISONS_WRITE_NOT_AUTHORIZED",
                "error.comparisons.write_not_authorized",
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="comparisons.denied",
            entity_id="COMPARISONS_WRITE_NOT_AUTHORIZED",
        )
        return self._error(
            403, "COMPARISONS_WRITE_NOT_AUTHORIZED", "error.comparisons.write_not_authorized"
        )

    # -- helpers ----------------------------------------------------------
    def _call(self, action: Any) -> tuple[int, dict[str, str], bytes]:
        try:
            return self._json(200, action())
        except ComparisonsError as exc:
            return self._service_error(exc)

    def _limit(self, query: str) -> tuple[Any | None, int]:
        raw = _query_value(query, "limit")
        if raw is None:
            return None, DEFAULT_HISTORY_LIMIT
        try:
            limit = int(raw)
        except ValueError:
            return self._error(400, "COMPARISONS_LIMIT", "error.comparisons.limit"), DEFAULT_HISTORY_LIMIT
        return None, limit

    def _service_error(self, exc: ComparisonsError) -> tuple[int, dict[str, str], bytes]:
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
        entity_kind: str = "comparisons",
        detail: dict[str, object] | None = None,
    ) -> None:
        """Best-effort central audit; an audit failure never fails the request.

        A successful *record* is not audited here on purpose: the difference engine already
        writes ``scenario.difference.compute`` with the run id and the summary counts, and a
        second row for the same action would only make the trail harder to read.
        """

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
            "contract_version": COMPARISONS_CONTRACT,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return ComparisonsHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _query_value(query: str, key: str) -> str | None:
    for pair in query.split("&"):
        name, _, value = pair.partition("=")
        if name == key and value:
            return unquote(value)
    return None


def _tail_target(tail: list[str]) -> str | None:
    return "/".join(tail) if tail else None


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/comparisons[…]`` → ``(project id, tail)``."""

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != COMPARISONS_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


def _message_key(code: str) -> str:
    if code.startswith("COMPARISONS_"):
        return "error.comparisons." + code[len("COMPARISONS_"):].lower()
    return "error.request.invalid"


__all__ = [
    "COMPARISONS_CONTRACT",
    "COMPARISONS_NAMESPACE",
    "DEFAULT_HISTORY_LIMIT",
    "SESSION_COOKIE",
    "AuditRecorder",
    "ComparisonsHttpRoutes",
    "MutationGate",
    "SessionGateway",
    "_parse_scope",
]
