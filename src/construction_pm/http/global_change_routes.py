"""HTTP boundary for ``p6-global-change-api.v1``.

Contract: docs/workspace/architecture/p6-global-change-contract-request.md
(routes table pp.48-59, preview response pp.132-168, apply payload pp.170-207,
run history pp.209-238, failure codes pp.240-260).

Help basis: P6 Professional v26 G57535-02, Ch.11 Tools, "Global Change"
(printed p.14-22 of 31, pdf p.437-445): a change is defined by explicit
selection criteria and typed change statements, its effect is previewed before
it is applied, and applying it writes to the project's activities.

Permission basis: Administration Guide G57530-01 Chapter 8, committed inside
G57535-02 Ch.12 -- "Run Global Change option … whether the profile will enable
users to run Global Change to update activity detail information" (pdf p.491)
gates the preview/apply writes, and "Edit Global Change Definitions option …
create, modify, and remove Global Change specifications available to all users"
(pdf p.482) gates the shared-definition family once it exists.

This module is transport and authorization only. Plan validation, matching,
arithmetic, token state and audit live in
:mod:`construction_pm.global_change_api`; nothing here recomputes a value the
service produced, which is the property the contract requires (the browser must
never derive a preview).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import urlsplit

from ..application.authorization import (
    Permission,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from ..application.project_lifecycle import ProjectLifecycleError, SessionError
from ..global_change_api import CONTRACT_VERSION, GlobalChangeError, GlobalChangeService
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
GLOBAL_CHANGE_NAMESPACE = "global-changes"
_ROUTE_ROOT = "/api/projects/"
_HISTORY_LIMIT_MAX = 200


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


class GlobalChangeHttpRoutes:
    """Preview/apply/history routes for one project's Global Change register."""

    def __init__(
        self,
        *,
        service: GlobalChangeService,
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
        """Whether this request belongs to the Global Change namespace."""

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
        scope = _parse_scope(urlsplit(path).path)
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
            # An unknown project, an expired session or no membership: the
            # contract's own code, because no Global Change data is reachable.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        auth = context.authorization_context(session.roles)
        if auth.tenant_id != context.tenant_id or auth.project_id != context.project_id:
            # Defence in depth: a context that does not describe itself cannot
            # be trusted to bound the scope of a bulk write.
            return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")

        if write:
            # Chapter 8's precedence decides first, because an assigned profile
            # that grants "Run Global Change" outranks the coarse role: a viewer
            # role with that profile must be able to run a change. Only when no
            # matrix is wired does the coarse grant alone answer.
            denial = self._write_denial(
                verb=verb, path=path, auth=auth, session=session, body=body
            )
            if denial is not None:
                return denial
        elif not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            # Reads are outside the privilege matrix (pp. 61-73 list commands),
            # so the role policy is the whole answer.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")

        # The table in the contract is small, but its shapes overlap: /preview is
        # a sub-resource of the collection and a run id is another one, so the
        # tail decides the handler before the verb does. A GET on /preview is not
        # a way to re-read a stored preview (the token is single-use and its rows
        # are only ever returned by the preview call itself), and nothing under a
        # run id is routable at all.
        if tail[:1] == ["preview"]:
            if verb == "POST" and len(tail) == 1:
                return self._preview(auth=auth, session=session, body=body)
            return self._error(405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed")
        if not tail:
            if verb == "POST":
                return self._apply(auth=auth, session=session, body=body)
            if verb == "GET":
                return self._history(
                    auth=auth, project_revision=context.revision, query=urlsplit(path).query
                )
            return self._error(405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed")
        if len(tail) > 1:
            return self._error(405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed")
        if verb == "GET":
            return self._run_detail(auth=auth, run_id=tail[0])
        # V26 has no undo for a bulk change, and the contract exposes no
        # mutation of a stored run: a run is immutable by construction.
        return self._error(405, "GLOBAL_CHANGE_RUN_IMMUTABLE", "error.global_change.immutable")

    # -- handlers ---------------------------------------------------------
    def _preview(self, *, auth: Any, session: Any, body: bytes) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None
        if payload.get("contract_version") != CONTRACT_VERSION:
            # validate_plan reports this too; the check happens here as well so
            # a wrong contract version never reaches the evaluator at all.
            return self._error(
                400,
                "GLOBAL_CHANGE_CONTRACT_VERSION_UNSUPPORTED",
                "error.global_change.contract_version",
            )
        kind_response = self._check_kind(payload, "global_change_plan")
        if kind_response is not None:
            return kind_response
        try:
            result = self._service.preview(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                plan=payload,
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _apply(self, *, auth: Any, session: Any, body: bytes) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._json_body(body)
        if error is not None:
            return error
        assert payload is not None
        if payload.get("contract_version") != CONTRACT_VERSION:
            return self._error(
                400,
                "GLOBAL_CHANGE_CONTRACT_VERSION_UNSUPPORTED",
                "error.global_change.contract_version",
            )
        kind_response = self._check_kind(payload, "global_change_apply")
        if kind_response is not None:
            return kind_response
        token = payload.get("preview_token")
        if not isinstance(token, str) or not token.strip():
            return self._error(
                400, "GLOBAL_CHANGE_PREVIEW_UNKNOWN", "error.global_change.preview_required"
            )
        idempotency_key = payload.get("idempotency_key")
        if idempotency_key is not None and (
            not isinstance(idempotency_key, str) or not idempotency_key.strip()
        ):
            return self._error(400, "GLOBAL_CHANGE_VALUE_INVALID", "error.request.invalid", {"field": "idempotency_key"})
        # Help Ch.11 p.19 step 5 reaches the engine as this additive field. Absent means the
        # whole preview; a present-but-malformed list is refused here rather than reaching the
        # evaluator, so a typo cannot quietly turn a row-selected commit back into a bulk one.
        selected_activity_ids = payload.get("selected_activity_ids")
        if selected_activity_ids is not None and (
            not isinstance(selected_activity_ids, list)
            or any(not isinstance(entry, str) or not entry.strip() for entry in selected_activity_ids)
        ):
            return self._error(400, "GLOBAL_CHANGE_VALUE_INVALID", "error.request.invalid", {"field": "selected_activity_ids"})
        try:
            run = self._service.apply(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_id=session.user_id,
                preview_token=token,
                idempotency_key=idempotency_key if isinstance(idempotency_key, str) else None,
                selected_activity_ids=selected_activity_ids if isinstance(selected_activity_ids, list) else None,
            )
        except GlobalChangeError as exc:
            self._record_audit(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                action="global_change.apply_failed",
                entity_id=exc.code,
            )
            return self._service_error(exc)
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="global_change.applied",
            entity_id=str(run.get("run_id")),
            detail={
                "affected_count": run.get("affected_count"),
                "matched_count": run.get("matched_count"),
                "plan_sha256": run.get("plan_sha256"),
                "replayed": bool(run.get("replayed", False)),
                # Which half of Help step 5 ran: a row-selected commit records how many rows
                # the operator ticked, so the trail distinguishes it from a whole-preview one.
                "selected_count": None if selected_activity_ids is None else len(set(selected_activity_ids)),
            },
        )
        return self._json(200, run)

    def _history(
        self, *, auth: Any, project_revision: int, query: str
    ) -> tuple[int, dict[str, str], bytes]:
        limit_response, limit = self._history_limit(query)
        if limit_response is not None:
            return limit_response
        try:
            runs = self._service.list_runs(
                tenant_id=auth.tenant_id, project_id=auth.project_id, limit=limit
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        # The contract pins the run detail and preview envelopes but not the list
        # wrapper, so the shape below is this implementation's documented choice.
        # ``project_revision`` is the register's scope token, taken from the
        # opened project context rather than invented here.
        return self._json(
            200,
            {
                "contract_version": CONTRACT_VERSION,
                "kind": "global_change_run_list",
                "project_revision": project_revision,
                "runs": runs,
            },
        )

    def _run_detail(self, *, auth: Any, run_id: str) -> tuple[int, dict[str, str], bytes]:
        if not run_id.strip():
            return self._error(404, "GLOBAL_CHANGE_RUN_NOT_FOUND", "error.global_change.run_not_found")
        try:
            run = self._service.read_run(
                tenant_id=auth.tenant_id, project_id=auth.project_id, run_id=run_id
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        return self._json(200, run)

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
        self, *, verb: str, path: str, auth: Any, session: Any, body: bytes
    ) -> tuple[int, dict[str, str], bytes] | None:
        """The refusal this write deserves, or ``None`` when it may proceed."""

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
                action="privilege.denied" if profile_denied else "global_change.denied",
                entity_kind="security" if profile_denied else "global_change",
                entity_id=route.key if profile_denied else "GLOBAL_CHANGE_WRITE_NOT_AUTHORIZED",
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            # The coarse role bridge is what said no, so the contract's own
            # code answers, exactly as it does without a matrix wired.
            return self._error(
                403, "GLOBAL_CHANGE_WRITE_NOT_AUTHORIZED", "error.global_change.write"
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="global_change.denied",
            entity_id="GLOBAL_CHANGE_WRITE_NOT_AUTHORIZED",
        )
        return self._error(
            403, "GLOBAL_CHANGE_WRITE_NOT_AUTHORIZED", "error.global_change.write"
        )

    # -- helpers ----------------------------------------------------------
    def _check_kind(self, payload: Mapping[str, Any], expected: str) -> tuple[int, dict[str, str], bytes] | None:
        """A payload that is not the expected Global Change document is refused.

        ``subject`` is what a plan applies to; a wrong ``kind`` means the caller
        is not sending this contract's document at all, which is the same class
        of refusal and reuses the contract's existing code rather than inventing
        a twentieth one.
        """

        kind = payload.get("kind")
        if kind is None or kind == expected:
            return None
        return self._error(400, "GLOBAL_CHANGE_SUBJECT_UNSUPPORTED", "error.request.invalid", {"field": "kind"})

    def _history_limit(self, query: str) -> tuple[Any | None, int]:
        limit = 50
        for pair in query.split("&"):
            key, _, value = pair.partition("=")
            if key != "limit" or not value:
                continue
            try:
                limit = int(value)
            except ValueError:
                return (
                    self._error(400, "GLOBAL_CHANGE_VALUE_INVALID", "error.request.invalid", {"field": "limit"}),
                    50,
                )
            if limit < 1 or limit > _HISTORY_LIMIT_MAX:
                return (
                    self._error(400, "GLOBAL_CHANGE_VALUE_INVALID", "error.request.invalid", {"field": "limit"}),
                    50,
                )
        return None, limit

    def _service_error(self, exc: GlobalChangeError) -> tuple[int, dict[str, str], bytes]:
        return self._error(exc.status, exc.code, _message_key(exc.code), {"detail": exc.detail} if exc.detail else None)

    @staticmethod
    def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
        try:
            text = body.decode("utf-8") if body else "{}"
            payload = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, GlobalChangeHttpRoutes._error(400, "REQUEST_BODY_INVALID", "error.request.invalid")
        if not isinstance(payload, dict):
            return None, GlobalChangeHttpRoutes._error(400, "REQUEST_BODY_INVALID", "error.request.invalid")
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
        entity_kind: str = "global_change",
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
        # The same envelope the lifecycle routes emit, so one frontend error
        # renderer serves both families.
        retryable = status >= 500 and code != "GLOBAL_CHANGE_APPLY_FAILED"
        payload: dict[str, object] = {
            "code": code,
            "retryable": retryable,
            "message_key": message_key,
            "available_actions": ["retry"] if retryable else [],
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/global-changes[…]`` → ``(project id, tail)``.

    A query string is stripped first: the WSGI adapter carries ``?limit=`` on the
    routed path for this namespace, and a filter on the register is still a
    request for the register.
    """

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != GLOBAL_CHANGE_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


def _message_key(code: str) -> str:
    if code.startswith("GLOBAL_CHANGE_"):
        return "error.global_change." + code[len("GLOBAL_CHANGE_"):].lower()
    return "error.request.invalid"


__all__ = [
    "GLOBAL_CHANGE_NAMESPACE",
    "SESSION_COOKIE",
    "GlobalChangeHttpRoutes",
    "AuditRecorder",
    "MutationGate",
    "SessionGateway",
    "_parse_scope",
]
