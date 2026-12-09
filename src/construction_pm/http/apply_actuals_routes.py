"""HTTP boundary for Apply Actuals (PRO-002).

Namespace: ``/api/projects/<id>/p6/apply-actuals[…]``.

| Method | Path | Meaning |
| --- | --- | --- |
| GET | ``/p6/apply-actuals`` | this project's dialog row: current data date, planned start, the dates the arrows can step over, the last run |
| GET | ``/p6/apply-actuals/catalogue`` | the contract's vocabularies, duration-type branches, limitations |
| GET | ``/p6/apply-actuals/runs`` | the runs recorded for this project, newest first (``?limit=``) |
| GET | ``/p6/apply-actuals/runs/<run id>`` | one full receipt, with its content hash |
| POST | ``/p6/apply-actuals/plan`` | the preview: window, per-activity before/after, totals — writes nothing |
| POST | ``/p6/apply-actuals/run`` | apply the window, move the data date, record the receipt |

What the surface answers, in Help terms: Tools > Apply Actuals updates progress "for all
activities and resource assignments for the periods between the current data date and the
new data date" (G57535-02 Ch.6, printed "Page 16 of 61"), the dialog lists each project
with its own data date and planned start (printed "Page 16 of 61"), and the one switch
decides whether remaining duration is recomputed only for Fixed Units and Fixed Units/Time
activities or for every duration type (printed "Page 17 of 61"). The register of receipts
answers the question the reference product leaves implicit: which periods were already
applied, so a repeated run cannot count the same actuals twice.

Permission basis: Admin > Project > "Apply Actuals option … Determines whether the
profile will enable users to apply actuals to activities in a project" (G57530-01, read out
of the committed G57535-02 text at chunk 489, footer "Page 35 of 49", next to the "Level
Resources option" box this line already gates).
Reads need the ordinary project read; both POSTs are answered by that box first, so a
profile without it cannot even preview a plan it is not allowed to apply.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import unquote, urlsplit

from ..apply_actuals import (
    DATA_DATE_PER_PROJECT,
    P6_APPLY_ACTUALS_CONTRACT,
    RECALCULATE_BY_DURATION_TYPE,
    ApplyActualsError,
)
from ..apply_actuals_api import ApplyActualsService
from ..apply_actuals_persistence import DEFAULT_LIST_LIMIT
from ..application.authorization import (
    Permission,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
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
APPLY_ACTUALS_NAMESPACE = "apply-actuals"
_LIST_LIMIT_MAX = 200

# Which refusal is a bad request, which is a state conflict, which is our own failure.
_BAD_REQUEST = frozenset(
    {
        "APPLY_ACTUALS_MODE_INVALID",
        "APPLY_ACTUALS_DATA_DATE_MODE_INVALID",
        "APPLY_ACTUALS_NEW_DATA_DATE_REQUIRED",
        "APPLY_ACTUALS_NEW_DATA_DATE_INVALID",
        "APPLY_ACTUALS_DATA_DATE_NOT_FORWARD",
        "APPLY_ACTUALS_DATE_REQUIRED",
        "APPLY_ACTUALS_LIMIT_INVALID",
        "APPLY_ACTUALS_ACTOR_REQUIRED",
        "APPLY_ACTUALS_RUN_ID_REQUIRED",
        "APPLY_ACTUALS_RUN_ID_INVALID",
        "APPLY_ACTUALS_SETTINGS_REVISION_INVALID",
    }
)
_NOT_FOUND = frozenset({"APPLY_ACTUALS_RUN_NOT_FOUND"})
_SERVER_ERROR = frozenset({"APPLY_ACTUALS_RUN_TAMPERED", "APPLY_ACTUALS_RUN_UNREADABLE"})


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


class ApplyActualsHttpRoutes:
    """The dialog's two halves: what the project looks like, then what applying did."""

    def __init__(
        self,
        *,
        service: ApplyActualsService,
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
            # An unknown project or no membership: nothing is said about it.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        auth = context.authorization_context(session.roles)
        if auth.tenant_id != context.tenant_id or auth.project_id != context.project_id:
            return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")
        scope = BackendScope(context.tenant_id, context.project_id, context.revision)

        if verb in {"POST", "PUT", "PATCH", "DELETE"}:
            denial = self._write_denial(
                verb=verb, path=path, auth=auth, session=session, body=body
            )
            if denial is not None:
                return denial
            return self._apply(
                verb=verb, tail=tail, body=body, scope=scope, session=session
            )
        if not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        try:
            return self._read(tail=tail, query=split.query, scope=scope)
        except ApplyActualsError as exc:
            # A read can fail too: an unknown receipt is a 404 and a register document that
            # no longer matches its own hash is a 500, both phrased by the table the writes
            # already use. Left to propagate, either one ends the request with no response.
            self._record_denial_audit(exc, scope=scope, session=session, tail=tail)
            return self._service_error(exc)

    # -- reads ------------------------------------------------------------
    def _read(
        self, *, tail: list[str], query: str, scope: BackendScope
    ) -> tuple[int, dict[str, str], bytes]:
        if not tail:
            name = _query_value(query, "project_name")
            return self._respond(self._service.row(scope, project_name=name))
        if tail == ["catalogue"]:
            return self._respond(self._service.catalogue())
        if tail == ["runs"]:
            limit_response, limit = self._limit(query)
            if limit_response is not None:
                return limit_response
            return self._respond(self._service.list_runs(scope, limit=limit))
        if tail[:1] == ["runs"]:
            if len(tail) != 2 or not tail[1]:
                return self._error(
                    400, "APPLY_ACTUALS_RUN_ID_REQUIRED", "error.apply_actuals.run_id_required"
                )
            return self._respond(self._service.open_run(scope, unquote(tail[1])))
        return self._method_not_allowed()

    # -- writes -----------------------------------------------------------
    def _apply(
        self,
        *,
        verb: str,
        tail: list[str],
        body: bytes,
        scope: BackendScope,
        session: Any,
    ) -> tuple[int, dict[str, str], bytes]:
        if verb != "POST":
            return self._method_not_allowed()
        if tail != ["plan"] and tail != ["run"]:
            return self._method_not_allowed()
        payload, error = _json_body(body)
        if error is not None:
            return error
        assert payload is not None
        try:
            if tail == ["plan"]:
                request = {
                    "mode": _text(payload, "recalculate_mode", RECALCULATE_BY_DURATION_TYPE),
                    "data_date_mode": _text(payload, "data_date_mode", DATA_DATE_PER_PROJECT),
                    "new_data_date": payload.get("new_data_date"),
                    "project_name": _optional_text(payload, "project_name"),
                }
                # An envelope that does not name a revision asks for the arithmetic only;
                # one that does gets the same compare-and-set answer the run would give.
                revision = _revision(payload)
                if revision is not None:
                    request["expected_settings_revision"] = revision
                plan = self._service.plan(scope, **request)
                receipt = plan.to_payload()
                receipt["writes"] = False
            else:
                revision = _revision(payload)
                receipt = self._service.run(
                    scope,
                    mode=_text(payload, "recalculate_mode", RECALCULATE_BY_DURATION_TYPE),
                    data_date_mode=_text(
                        payload, "data_date_mode", DATA_DATE_PER_PROJECT
                    ),
                    new_data_date=payload.get("new_data_date"),
                    expected_settings_revision=revision,
                    actor_user_id=session.user_id,
                    project_name=_optional_text(payload, "project_name"),
                )
        except ApplyActualsError as exc:
            self._record_denial_audit(exc, scope=scope, session=session, tail=tail)
            return self._service_error(exc)
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="apply_actuals.run" if tail == ["run"] else "apply_actuals.plan",
            entity_id=receipt.get("run_id") if tail == ["run"] else None,
            detail=_audit_detail(receipt),
        )
        return self._respond(receipt)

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

    def _write_denial(
        self,
        *,
        verb: str,
        path: str,
        auth: Any,
        session: Any,
        body: bytes = b"",
    ) -> tuple[int, dict[str, str], bytes] | None:
        """The refusal this write deserves, or ``None`` when the box permits it.

        Same precedence as every other gated family: an assigned profile decides before
        the coarse role, so a viewer whose profile grants the "Apply Actuals" option can
        still preview a plan, while a planner whose profile denies it is answered by
        ``PRIVILEGE_DENIED`` before any arithmetic runs.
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
                action="privilege.denied" if profile_denied else "apply_actuals.denied",
                entity_kind="security" if profile_denied else "apply_actuals",
                entity_id=route.key if profile_denied else "APPLY_ACTUALS_WRITE_NOT_AUTHORIZED",
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403,
                    PRIVILEGE_DENIED,
                    "error.privilege.denied",
                    dict(denial_detail(decision)),
                )
            return self._error(
                403,
                "APPLY_ACTUALS_WRITE_NOT_AUTHORIZED",
                "error.apply_actuals.write_not_authorized",
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="apply_actuals.denied",
            entity_id="APPLY_ACTUALS_WRITE_NOT_AUTHORIZED",
        )
        return self._error(
            403,
            "APPLY_ACTUALS_WRITE_NOT_AUTHORIZED",
            "error.apply_actuals.write_not_authorized",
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
                    "APPLY_ACTUALS_LIMIT_INVALID",
                    "error.apply_actuals.limit_invalid",
                    {"detail": {"limit": raw}},
                ),
                DEFAULT_LIST_LIMIT,
            )
        if limit < 1 or limit > _LIST_LIMIT_MAX:
            return (
                self._error(
                    400,
                    "APPLY_ACTUALS_LIMIT_INVALID",
                    "error.apply_actuals.limit_invalid",
                    {"detail": {"limit": raw}},
                ),
                DEFAULT_LIST_LIMIT,
            )
        return None, limit

    def _respond(
        self, payload: dict[str, Any]
    ) -> tuple[int, dict[str, str], bytes]:
        return self._json(200, payload)

    def _service_error(self, exc: ApplyActualsError) -> tuple[int, dict[str, str], bytes]:
        return self._error(
            _status_for(exc.code),
            exc.code,
            _message_key(exc.code),
            {"detail": _jsonable(exc.detail)} if exc.detail else None,
        )

    def _record_denial_audit(
        self, exc: ApplyActualsError, *, scope: BackendScope, session: Any, tail: list[str]
    ) -> None:
        """Every refusal that could look like an attempt gets a security trail."""

        if _status_for(exc.code) < 409:
            return
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="apply_actuals.refused",
            entity_kind="apply_actuals",
            entity_id=exc.code,
            detail={"request": tail[0], "detail": _jsonable(exc.detail)},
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
        entity_kind: str = "apply_actuals",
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
            "contract_version": P6_APPLY_ACTUALS_CONTRACT,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return ApplyActualsHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    try:
        text = body.decode("utf-8") if body else "{}"
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, ApplyActualsHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, ApplyActualsHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    return payload, None


def _text(payload: Mapping[str, Any], key: str, default: str) -> str:
    value = payload.get(key)
    if value is None:
        return default
    return value if isinstance(value, str) else str(value)


def _optional_text(payload: Mapping[str, Any], key: str) -> str | None:
    value = payload.get(key)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _revision(payload: Mapping[str, Any]) -> Any:
    """The settings revision as the envelope carries it.

    The dialog sends a JSON number; a hand-written body may send the digits as text. Anything
    else is passed through untouched so the service answers with
    ``APPLY_ACTUALS_SETTINGS_REVISION_INVALID`` rather than the router inventing a status.
    """
    value = payload.get("expected_settings_revision")
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return value


def _status_for(code: str) -> int:
    if code in _SERVER_ERROR:
        return 500
    if code in _NOT_FOUND:
        return 404
    if code in _BAD_REQUEST:
        return 400
    return 409


def _message_key(code: str) -> str:
    if code.startswith("APPLY_ACTUALS_"):
        return "error.apply_actuals." + code[len("APPLY_ACTUALS_"):].lower()
    return "error.request.invalid"


def _jsonable(value: Any) -> Any:
    try:
        return json.loads(json.dumps(value, default=str))
    except (TypeError, ValueError):
        return repr(value)


def _audit_detail(receipt: Mapping[str, Any]) -> dict[str, object]:
    """The few numbers an auditor asks for, not the whole receipt."""

    applied = receipt.get("applied")
    totals = receipt.get("totals")
    detail: dict[str, object] = {}
    if isinstance(applied, Mapping):
        detail.update(
            {
                key: _jsonable(applied[key])
                for key in ("activities_updated", "data_date_moved_to", "settings_revision")
                if key in applied
            }
        )
    if isinstance(totals, Mapping):
        detail["totals"] = _jsonable(dict(totals))
    for key in ("content_sha256", "new_data_date", "recalculate_mode", "data_date_mode"):
        if key in receipt:
            detail[key] = _jsonable(receipt[key])
    return detail


def _query_value(query: str, key: str) -> str | None:
    for pair in query.split("&"):
        name, _, value = pair.partition("=")
        if name == key and value:
            return unquote(value)
    return None


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/apply-actuals[…]`` → ``(project id, tail)``."""

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != APPLY_ACTUALS_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


__all__ = [
    "APPLY_ACTUALS_NAMESPACE",
    "SESSION_COOKIE",
    "ApplyActualsHttpRoutes",
    "AuditRecorder",
    "MutationGate",
    "SessionGateway",
    "_parse_scope",
]
