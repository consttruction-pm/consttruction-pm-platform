"""HTTP boundary for Tools > Top Down Estimation (TOOLS-006).

Namespace: ``/api/projects/<id>/p6/top-down-estimation[…]``.

| Method | Path | Meaning |
| --- | --- | --- |
| GET | ``/p6/top-down-estimation`` | the dialog row: WBS browse list, resources, current units, recorded weights (``?wbs_id=`` ``?resource_id=``) |
| GET | ``/p6/top-down-estimation/catalogue`` | the contract's vocabularies, method names, and where its published numbers come from |
| GET | ``/p6/top-down-estimation/weights`` | every estimation weight the project carries, named |
| PUT | ``/p6/top-down-estimation/weights`` | store weights ``{"weights": [{"scope_kind","scope_id","weight"}]}`` |
| DELETE | ``/p6/top-down-estimation/weights`` | forget one (``?scope_kind=`` ``?scope_id=``) |
| POST | ``/p6/top-down-estimation/function-points`` | the two Calculate buttons: Data and Transactions, and the fourteen characteristics |
| POST | ``/p6/top-down-estimation/plan`` | the distribution this estimate would write — stores nothing |
| POST | ``/p6/top-down-estimation/save`` | Save As: the estimate on the history register, no activity touched |
| POST | ``/p6/top-down-estimation/apply`` | Apply: write the remaining units, ``{"confirm": "yes"}`` required |
| GET | ``/p6/top-down-estimation/history`` | the Estimation History list (``?wbs_id=`` ``?method=`` ``?limit=``) |
| GET | ``/p6/top-down-estimation/<estimation id>`` | one saved estimate, with its stored plan |
| POST | ``/p6/top-down-estimation/history/<estimation id>/apply`` | History ▸ Apply: replay the estimate against live data |

What the surface answers, in Help terms: Ch.11's procedure builds an estimate over a WBS
element ("In the WBS field, click the Browse button to select the WBS element whose activities
you want to estimate", printed "Page 176 of 187"), lets it be kept without being used
("Click Save As to save the estimate without applying it", printed "Page 28 of 31"), and only
then writes it ("Click Apply, then click Yes when prompted to confirm", printed "Page 28 of
31"). The list behind the History button is "P6 Professional also maintains a history of saved
top-down estimations" (printed "Page 29 of 31").

Permission basis: the reference product states one box for this whole window — "To apply
top-down estimations to a project, you must have the "Add/Edit Activities Except
Relationships" privilege, which is set in the Security Profiles dialog box." (printed "Page 29
of 31"). Reads need the ordinary project read; every write answers to that box first through
``privilege_gates``, and only then to ``PROJECT_WRITE``.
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
from ..top_down_estimation import P6_TOP_DOWN_ESTIMATION_CONTRACT
from ..top_down_estimation_application import (
    DEFAULT_LIST_LIMIT,
    MAX_LIST_LIMIT,
    TopDownEstimationService,
    TopDownEstimationServiceError,
)

SESSION_COOKIE = "cp_session"
TOP_DOWN_ESTIMATION_NAMESPACE = "top-down-estimation"

# The tails that name an action rather than a saved estimate. An estimation id is derived
# ("td-" plus a digest), so no record can ever be addressed by one of these words.
_RESERVED_TAILS = frozenset(
    {"catalogue", "weights", "function-points", "plan", "save", "apply", "history"}
)

# 400: the request itself is malformed, whatever the project holds. The engine's field
# validators raise ``INVALID_<FIELD>`` for the field they were handed, so that family is a
# prefix rule rather than a list; the codes named here are the ones with a decision behind them.
_BAD_REQUEST = frozenset(
    {
        "ALLOCATION_TOTAL_MISMATCH",
        "ESTIMATE_NAME_REQUIRED",
        "ESTIMATE_NAME_TOO_LONG",
        "FUNCTION_POINT_NOT_USED_BY_METHOD",
        "FUNCTION_POINT_VALUES_REQUIRED",
        "MATERIAL_RESOURCE_REQUIRED",
        "SYSTEM_CHARACTERISTICS_INCOMPLETE",
        "TOP_DOWN_BODY_INVALID",
        "TOP_DOWN_FIELD_UNKNOWN",
        "TOP_DOWN_LIMIT_INVALID",
        "TOP_DOWN_WEIGHT_ROW_INVALID",
        "TOP_DOWN_WEIGHT_SCOPE_KIND_INVALID",
        "TOP_DOWN_WEIGHTS_EMPTY",
        "TOP_DOWN_UFP_MISSING",
        "TOP_DOWN_TDI_MISSING",
    }
)
# 404: named something this project does not have.
_NOT_FOUND = frozenset(
    {
        "TOP_DOWN_ESTIMATE_NOT_FOUND",
        "TOP_DOWN_RESOURCE_NOT_FOUND",
        "TOP_DOWN_WBS_NOT_FOUND",
        "TOP_DOWN_WEIGHT_TARGET_UNKNOWN",
    }
)
# 409: a well-formed request this project cannot honour right now. A missing weight is the
# reference product's own "you must first assign estimation weights" refusal, and the
# confirmation is the Yes click that has not happened yet.
_CONFLICT = frozenset(
    {
        "ESTIMATION_WEIGHT_MISSING",
        "NO_ACTIVITIES_IN_SCOPE",
        "WEIGHT_TOTAL_ZERO",
        "TOP_DOWN_APPLY_WRITE_FAILED",
        "TOP_DOWN_CONFIRMATION_REQUIRED",
        "TOP_DOWN_COST_COLUMN_MOVED",
        "TOP_DOWN_NO_ELIGIBLE_ACTIVITIES",
    }
)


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


class TopDownEstimationHttpRoutes:
    """The window's surface: its reads, its two dialogs, and its two writes."""

    def __init__(
        self,
        *,
        service: TopDownEstimationService,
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
            # An unknown project or no membership: the window shows nothing about it.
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
            return self._write(
                verb=verb, tail=tail, body=body, scope=scope, session=session, query=split.query
            )
        if verb != "GET":
            return self._method_not_allowed()
        if not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        try:
            return self._read(tail=tail, query=split.query, scope=scope)
        except TopDownEstimationServiceError as exc:
            return self._service_error(exc)

    # -- reads ------------------------------------------------------------
    def _read(
        self, *, tail: list[str], query: str, scope: BackendScope
    ) -> tuple[int, dict[str, str], bytes]:
        if not tail:
            return self._respond(
                self._service.row(
                    scope,
                    wbs_id=_query_value(query, "wbs_id"),
                    resource_id=_query_value(query, "resource_id"),
                )
            )
        if tail == ["catalogue"]:
            return self._respond(self._service.catalogue())
        if tail == ["weights"]:
            return self._respond(self._service.weights(scope))
        if tail == ["history"]:
            limit_response, limit = self._limit(query)
            if limit_response is not None:
                return limit_response
            return self._respond(
                self._service.history(
                    scope,
                    wbs_id=_query_value(query, "wbs_id"),
                    method=_query_value(query, "method"),
                    limit=limit,
                )
            )
        if len(tail) == 1 and tail[0] not in _RESERVED_TAILS:
            return self._respond(self._service.open_record(scope, unquote(tail[0])))
        return self._method_not_allowed()

    # -- writes -----------------------------------------------------------
    def _write(
        self,
        *,
        verb: str,
        tail: list[str],
        body: bytes,
        scope: BackendScope,
        session: Any,
        query: str,
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = _json_body(body)
        if error is not None:
            return error
        assert payload is not None
        action = _action_for(verb=verb, tail=tail)
        if action is None:
            return self._method_not_allowed()
        try:
            result = self._dispatch(
                action=action,
                payload=payload,
                scope=scope,
                query=query,
                tail=tail,
            )
        except TopDownEstimationServiceError as exc:
            self._record_refusal(exc, action=action, scope=scope, session=session)
            return self._service_error(exc)
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="top_down_estimation." + action,
            entity_id=_result_identification(action=action, result=result),
            detail=_audit_detail(action=action, result=result),
        )
        status = 201 if action in {"save", "apply", "apply_saved"} else 200
        return self._respond(result, status=status)

    def _dispatch(
        self,
        *,
        action: str,
        payload: Mapping[str, Any],
        scope: BackendScope,
        query: str,
        tail: list[str],
    ) -> dict[str, Any]:
        if action == "weights":
            rows = payload.get("weights")
            if isinstance(rows, Mapping):
                rows = list(rows.values())
            return self._service.put_weights(scope, _sequence(rows))
        if action == "weight":
            scope_kind = _query_value(query, "scope_kind") or _text(payload, "scope_kind")
            scope_id = _query_value(query, "scope_id") or _text(payload, "scope_id")
            return self._service.delete_weight(scope, scope_kind=scope_kind, scope_id=scope_id)
        if action == "function_points":
            return self._service.function_points(payload)
        if action == "plan":
            return self._service.plan(scope, _estimate_payload(payload))
        if action == "save":
            return self._service.save(
                scope,
                _estimate_payload(payload),
                name=payload.get("name"),
                assumptions=payload.get("assumptions", ""),
                notes=payload.get("notes", ""),
            )
        if action == "apply":
            return self._service.apply(
                scope,
                _estimate_payload(payload),
                name=payload.get("name"),
                assumptions=payload.get("assumptions", ""),
                notes=payload.get("notes", ""),
                confirm=payload.get("confirm"),
            )
        if action == "apply_saved":
            # The id comes from the path, which is what the History row selected; a body that
            # also names one cannot point the apply at a different estimate.
            estimation_id = _estimation_id_from_tail(tail)
            if not estimation_id.strip():
                raise TopDownEstimationServiceError(
                    "TOP_DOWN_BODY_INVALID", {"field": "estimation_id"}
                )
            return self._service.apply_saved(
                scope, estimation_id, confirm=payload.get("confirm")
            )
        raise TopDownEstimationServiceError("TOP_DOWN_BODY_INVALID", {"action": action})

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
        self, *, verb: str, path: str, auth: Any, session: Any, body: bytes = b""
    ) -> tuple[int, dict[str, str], bytes] | None:
        """The refusal this write deserves, or ``None`` when the box permits it.

        Same precedence as every other gated family: an assigned profile decides before the
        coarse role, so a profile that has "Add/Edit Activities Except Relationships" reaches
        the service and a profile without it is answered by ``PRIVILEGE_DENIED``.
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
                action="privilege.denied" if profile_denied else "top_down_estimation.denied",
                entity_kind="security" if profile_denied else "top_down_estimation",
                entity_id=route.key if profile_denied else "TOP_DOWN_WRITE_NOT_AUTHORIZED",
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            return self._error(
                403, "TOP_DOWN_WRITE_NOT_AUTHORIZED", "error.top_down_estimation.write_not_authorized"
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="top_down_estimation.denied",
            entity_id="TOP_DOWN_WRITE_NOT_AUTHORIZED",
        )
        return self._error(
            403, "TOP_DOWN_WRITE_NOT_AUTHORIZED", "error.top_down_estimation.write_not_authorized"
        )

    # -- helpers ----------------------------------------------------------
    def _limit(self, query: str) -> tuple[Any | None, int]:
        raw = _query_value(query, "limit")
        if raw is None:
            return None, DEFAULT_LIST_LIMIT
        try:
            limit = int(raw)
        except ValueError:
            return self._error(400, "TOP_DOWN_LIMIT_INVALID", "error.top_down_estimation.limit"), DEFAULT_LIST_LIMIT
        if limit < 1 or limit > MAX_LIST_LIMIT:
            return self._error(400, "TOP_DOWN_LIMIT_INVALID", "error.top_down_estimation.limit"), DEFAULT_LIST_LIMIT
        return None, limit

    def _service_error(self, exc: TopDownEstimationServiceError) -> tuple[int, dict[str, str], bytes]:
        return self._error(
            _status_for(exc.code), exc.code, _message_key(exc.code), exc.detail or None
        )

    def _record_refusal(
        self, exc: TopDownEstimationServiceError, *, action: str, scope: BackendScope, session: Any
    ) -> None:
        """An Apply that was refused after the box allowed it is worth a security trail."""

        if _status_for(exc.code) < 409:
            return
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="top_down_estimation.refused",
            entity_id=exc.code,
            detail={"action": action, "detail": _jsonable(exc.detail)},
        )

    def _now(self) -> datetime:
        if self._clock is not None:
            return self._clock.now()
        # Aware UTC, the rule every register family carries: this value goes to
        # ``get_session(now=...)`` and ``open_project(now=...)``, whose boundaries are stored
        # aware, so a naive factory is the defect ``test_enterprise_register_clock.py`` guards.
        return datetime.now(timezone.utc)

    def _record_audit(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_id: str | None,
        entity_kind: str = "top_down_estimation",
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
    def _respond(payload: object, *, status: int = 200) -> tuple[int, dict[str, str], bytes]:
        return TopDownEstimationHttpRoutes._json(status, payload)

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
            "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return TopDownEstimationHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/top-down-estimation[…]`` → ``(project id, tail)``."""

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != TOP_DOWN_ESTIMATION_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


def _action_for(*, verb: str, tail: list[str]) -> str | None:
    """Which service call this request path asks for, or ``None`` for no such route."""

    if verb == "PUT" and tail == ["weights"]:
        return "weights"
    if verb == "DELETE" and tail == ["weights"]:
        return "weight"
    if verb == "POST" and tail == ["function-points"]:
        return "function_points"
    if verb == "POST" and tail == ["plan"]:
        return "plan"
    if verb == "POST" and tail == ["save"]:
        return "save"
    if verb == "POST" and tail == ["apply"]:
        return "apply"
    if verb == "POST" and len(tail) == 3 and tail[0] == "history" and tail[2] == "apply":
        return "apply_saved"
    return None


def _estimation_id_from_tail(tail: list[str]) -> str:
    return unquote(tail[1])


def _estimate_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """The dialog's envelope, without the fields that belong to the button, not the estimate.

    What is left has to be the estimate itself: ``estimate_from_payload`` refuses a name it does
    not read (``INVALID_ESTIMATE_FIELD``) instead of planning around it, so a body that carries a
    near-miss like ``adjustment`` answers a refusal rather than silently unadjusted units.
    """

    return {
        key: value
        for key, value in payload.items()
        if key not in {"name", "assumptions", "notes", "confirm", "estimation_id"}
    }


def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    try:
        text = body.decode("utf-8") if body else "{}"
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, TopDownEstimationHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, TopDownEstimationHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    return payload, None


def _query_value(query: str, key: str) -> str | None:
    for pair in query.split("&"):
        name, _, value = pair.partition("=")
        if name == key and value:
            return unquote(value)
    return None


def _text(payload: Mapping[str, Any], key: str) -> str:
    value = payload.get(key)
    if isinstance(value, str):
        return value
    return "" if value is None else str(value)


def _sequence(value: Any) -> list[Any]:
    """A list field as the dialog sends it; anything else is refused at the edge."""

    if value is None:
        raise TopDownEstimationServiceError("TOP_DOWN_WEIGHTS_EMPTY")
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)):
        raise TopDownEstimationServiceError(
            "TOP_DOWN_WEIGHT_ROW_INVALID", {"weights": _jsonable(value)}
        )
    return list(value)


def _status_for(code: str) -> int:
    if code.startswith("INVALID_"):
        return 400
    if code in _BAD_REQUEST:
        return 400
    if code in _NOT_FOUND:
        return 404
    if code in _CONFLICT:
        return 409
    if code.endswith("_UNREADABLE"):
        return 500
    return 400


def _message_key(code: str) -> str:
    """One key per refusal, so the client can label it without holding this table."""

    if code.startswith("TOP_DOWN_"):
        return "error.top_down_estimation." + code[len("TOP_DOWN_"):].lower()
    if code in _ENGINE_CODES or code.startswith("INVALID_"):
        return "error.top_down_estimation." + code.lower()
    return "error.request.invalid"


# The engine's own vocabulary, which reaches the boundary unchanged because the rule behind it
# is Help's, not this module's.
_ENGINE_CODES = frozenset(
    {
        "ALLOCATION_TOTAL_MISMATCH",
        "ESTIMATE_NAME_REQUIRED",
        "ESTIMATE_NAME_TOO_LONG",
        "ESTIMATION_WEIGHT_MISSING",
        "FUNCTION_POINT_NOT_USED_BY_METHOD",
        "FUNCTION_POINT_VALUES_REQUIRED",
        "MATERIAL_RESOURCE_REQUIRED",
        "NO_ACTIVITIES_IN_SCOPE",
        "SYSTEM_CHARACTERISTICS_INCOMPLETE",
        "WEIGHT_TOTAL_ZERO",
    }
)


def _result_identification(*, action: str, result: Any) -> str | None:
    if not isinstance(result, Mapping):
        return None
    if action in {"save", "apply", "apply_saved"}:
        value = result.get("estimation_id")
        return value if isinstance(value, str) else None
    return None


def _audit_detail(*, action: str, result: Any) -> dict[str, object] | None:
    if not isinstance(result, Mapping):
        return None
    if action in {"plan", "function_points"}:
        # A preview writes nothing, so the audit says only that one was asked for.
        return {"action": action}
    detail: dict[str, object] = {"action": action}
    for key in ("assignments_updated", "activities_updated", "apply_count", "cost_written"):
        if key in result:
            detail[key] = _jsonable(result[key])
    return detail


def _jsonable(value: Any) -> object:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return str(value)


__all__ = [
    "MAX_LIST_LIMIT",
    "P6_TOP_DOWN_ESTIMATION_CONTRACT",
    "SESSION_COOKIE",
    "TOP_DOWN_ESTIMATION_NAMESPACE",
    "AuditRecorder",
    "MutationGate",
    "SessionGateway",
    "TopDownEstimationHttpRoutes",
    "_parse_scope",
]
