"""HTTP boundary for Update Progress (PRO-001).

Namespace: ``/api/projects/<id>/p6/update-progress[…]``.

| Method | Path | Meaning |
| --- | --- | --- |
| GET | ``/p6/update-progress`` | this project's dialog row: current data date, settings revision, the last run |
| GET | ``/p6/update-progress/catalogue`` | the two Help switches, the scope modes, the formula names, the limitations |
| GET | ``/p6/update-progress/counts`` | how many activities each radio button would take, before either is chosen |
| GET | ``/p6/update-progress/runs`` | the applies recorded for this project, newest first (``?limit=``) |
| GET | ``/p6/update-progress/runs/<run id>`` | one full receipt, with its content hash |
| POST | ``/p6/update-progress/plan`` | the preview: candidate rows, promised values, refusals — writes nothing |
| POST | ``/p6/update-progress/run`` | write the promised rows, move the data date, record the receipt |

What the surface answers, in Help terms: Tools > Update Progress "Opens the Update Progress
dialog box. In this dialog box, you can estimate progress for spotlighted or selected
activities" (G57535-02 Ch.3 toolbar table), the spotlight covers "the activities that fall
between the last data date and the new data date" (Ch.6, printed "Page 13 of 61"), and Apply
"changes Current Data date to the New Data Date you specify" after writing actual start,
remaining and actual duration, actual units and actual finish (Ch.14, printed "Page 181 of
187" and "Page 182 of 187").

Permission basis: the reference product has no separate "Update Progress" box in Admin >
Project; the box that governs writing bulk actuals to activity rows is "Apply Actuals option
… Determines whether the profile will enable users to apply actuals to activities in a
project" (G57530-01, read out of the committed G57535-02 text at chunk 489, footer "Page 35
of 49"). Both POSTs answer to it through ``privilege_gates``; nothing is invented here.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import unquote, urlsplit

from ..privilege_gates import (
    ENGINEERING_MODULE,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    denial_detail,
    is_engineering_path,
    module_denial_detail,
    route_privilege,
)
from ..application.authorization import (
    Permission,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from ..application.project_lifecycle import ProjectLifecycleError, SessionError
from ..backend_p0.models import BackendScope
from ..update_progress import (
    P6_UPDATE_PROGRESS_CONTRACT,
    RECALCULATE_BY_DURATION_TYPE,
    SCOPE_ALL_HIGHLIGHTED,
    UpdateProgressError,
)
from ..update_progress_api import UpdateProgressService
from ..update_progress_persistence import DEFAULT_LIST_LIMIT

SESSION_COOKIE = "cp_session"
UPDATE_PROGRESS_NAMESPACE = "update-progress"
_LIST_LIMIT_MAX = 200

_BAD_REQUEST = frozenset(
    {
        "UPDATE_PROGRESS_NEW_DATA_DATE_MISSING",
        "UPDATE_PROGRESS_DATA_DATE_NOT_FORWARD",
        "UPDATE_PROGRESS_RECALCULATE_MODE_INVALID",
        "UPDATE_PROGRESS_SCOPE_MODE_INVALID",
        "UPDATE_PROGRESS_LIMIT_INVALID",
        "UPDATE_PROGRESS_SETTINGS_REVISION_INVALID",
        "UPDATE_PROGRESS_RUN_ID_INVALID",
        "UPDATE_PROGRESS_SELECTED_IDS_INVALID",
    }
)
_NOT_FOUND = frozenset(
    {"UPDATE_PROGRESS_RUN_NOT_FOUND", "UPDATE_PROGRESS_ACTIVITY_NOT_FOUND"}
)
_SERVER_ERROR = frozenset({"UPDATE_PROGRESS_RUN_TAMPERED", "UPDATE_PROGRESS_RUN_UNREADABLE"})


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


class UpdateProgressHttpRoutes:
    """The dialog's two halves: what the window would do, then what an Apply did."""

    def __init__(
        self,
        *,
        service: UpdateProgressService,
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
            opened = self._sessions.open_project(session_id, project_id, now=now)
        except (ProjectLifecycleError, SessionError):
            # An unknown project or no membership: nothing is said about it.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        context = opened.context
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
                verb=verb, tail=tail, body=body, scope=scope, session=session, auth=auth
            )
        if not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        try:
            return self._read(tail=tail, query=split.query, scope=scope, auth=auth)
        except UpdateProgressError as exc:
            # A read can fail too: an unknown receipt is a 404 and a register row that no
            # longer matches its own hash is a 500, both phrased by the table the writes use.
            self._record_denial_audit(exc, scope=scope, session=session, tail=tail)
            return self._service_error(exc)

    # -- reads ------------------------------------------------------------
    def _read(
        self, *, tail: list[str], query: str, scope: BackendScope, auth: Any
    ) -> tuple[int, dict[str, str], bytes]:
        if not tail:
            name = _query_value(query, "project_name")
            return self._respond(self._service.row(scope, project_name=name, auth_context=auth))
        if tail == ["catalogue"]:
            return self._respond(self._service.catalogue())
        if tail == ["counts"]:
            new_data_date = _query_value(query, "new_data_date")
            if not new_data_date:
                return self._error(
                    400,
                    "UPDATE_PROGRESS_NEW_DATA_DATE_MISSING",
                    "error.update_progress.new_data_date_missing",
                )
            return self._respond(
                self._service.counts(scope, new_data_date=new_data_date, auth_context=auth)
            )
        if tail == ["runs"]:
            limit_response, limit = self._limit(query)
            if limit_response is not None:
                return limit_response
            return self._respond(self._service.list_runs(scope, limit=limit))
        if tail[:1] == ["runs"]:
            if len(tail) != 2 or not tail[1]:
                return self._error(
                    400,
                    "UPDATE_PROGRESS_RUN_ID_INVALID",
                    "error.update_progress.run_id_required",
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
        auth: Any,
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
            # Building the request is itself a refusal point: a body whose
            # ``selected_activity_ids`` is not a list of ids never reaches the service, and the
            # router answers it with the same envelope the service's own refusals use.
            request = {
                "new_data_date": payload.get("new_data_date"),
                "scope_mode": _text(payload, "scope_mode", SCOPE_ALL_HIGHLIGHTED),
                "recalculate_mode": _text(
                    payload, "recalculate_mode", RECALCULATE_BY_DURATION_TYPE
                ),
                "selected_ids": _ids(payload),
                "project_name": _optional_text(payload, "project_name"),
            }
            revision = _revision(payload)
            if tail == ["plan"]:
                # An envelope that does not name a revision asks for the arithmetic only; one
                # that does gets the same compare-and-set answer the run would give.
                if revision is not None:
                    request["expected_settings_revision"] = revision
                plan = self._service.plan(scope, auth_context=auth, **request)
                receipt = plan.to_payload()
                receipt["writes"] = False
                receipt["content_sha256"] = plan.content_sha256()
            else:
                receipt = self._service.run(
                    scope,
                    expected_settings_revision=revision,
                    actor_user_id=session.user_id,
                    auth_context=auth,
                    **request,
                )
        except UpdateProgressError as exc:
            self._record_denial_audit(exc, scope=scope, session=session, tail=tail)
            return self._service_error(exc)
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="update_progress.run" if tail == ["run"] else "update_progress.plan",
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

        Same precedence as every other gated family: an assigned profile decides before the
        coarse role, so a viewer whose profile grants the box can still preview a plan, while
        a planner whose profile denies it is answered by ``PRIVILEGE_DENIED`` before any
        arithmetic runs.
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
                action="privilege.denied" if profile_denied else "update_progress.denied",
                entity_kind="security" if profile_denied else "update_progress",
                entity_id=route.key
                if profile_denied
                else "UPDATE_PROGRESS_WRITE_NOT_AUTHORIZED",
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
                "UPDATE_PROGRESS_WRITE_NOT_AUTHORIZED",
                "error.update_progress.write_not_authorized",
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="update_progress.denied",
            entity_id="UPDATE_PROGRESS_WRITE_NOT_AUTHORIZED",
        )
        return self._error(
            403,
            "UPDATE_PROGRESS_WRITE_NOT_AUTHORIZED",
            "error.update_progress.write_not_authorized",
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
                    "UPDATE_PROGRESS_LIMIT_INVALID",
                    "error.update_progress.limit_invalid",
                    {"detail": {"limit": raw}},
                ),
                DEFAULT_LIST_LIMIT,
            )
        if limit < 1 or limit > _LIST_LIMIT_MAX:
            return (
                self._error(
                    400,
                    "UPDATE_PROGRESS_LIMIT_INVALID",
                    "error.update_progress.limit_invalid",
                    {"detail": {"limit": raw}},
                ),
                DEFAULT_LIST_LIMIT,
            )
        return None, limit

    def _respond(self, payload: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
        return self._json(200, payload)

    def _service_error(self, exc: UpdateProgressError) -> tuple[int, dict[str, str], bytes]:
        return self._error(
            _status_for(exc.code),
            exc.code,
            _message_key(exc.code),
            {"detail": _jsonable(exc.detail)} if exc.detail else None,
        )

    def _record_denial_audit(
        self, exc: UpdateProgressError, *, scope: BackendScope, session: Any, tail: list[str]
    ) -> None:
        """Every refusal that could look like an attempt gets a security trail."""

        if _status_for(exc.code) < 409:
            return
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="update_progress.refused",
            entity_kind="update_progress",
            entity_id=exc.code,
            detail={"request": tail[0] if tail else "", "detail": _jsonable(exc.detail)},
        )

    def _now(self) -> datetime:
        if self._clock is not None:
            return self._clock.now()
        # Aware UTC, the same rule the register families carry: this value is handed to
        # ``get_session(now=...)`` and ``open_project(now=...)``, whose boundaries are stored
        # aware, so the bare naive factory is the defect ``test_enterprise_register_clock.py``
        # guards. Injected clocks stay authoritative; this is only the fallback.
        return datetime.now(timezone.utc)

    def _record_audit(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_id: str | None,
        entity_kind: str = "update_progress",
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
            "contract_version": P6_UPDATE_PROGRESS_CONTRACT,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return UpdateProgressHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    try:
        text = body.decode("utf-8") if body else "{}"
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, UpdateProgressHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, UpdateProgressHttpRoutes._error(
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


def _ids(payload: Mapping[str, Any]) -> tuple[str, ...] | None:
    """``selected_activity_ids`` as the dialog sends it.

    A body that carries the key with anything other than a list of strings is refused here,
    at the edge, rather than reaching the service with a shape it never agreed to.
    """

    value = payload.get("selected_activity_ids")
    if value is None:
        return None
    if not isinstance(value, (list, tuple)):
        raise UpdateProgressError(
            "UPDATE_PROGRESS_SELECTED_IDS_INVALID", {"selected_activity_ids": _jsonable(value)}
        )
    out: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            out.append(item.strip())
        elif isinstance(item, (int, float)) and not isinstance(item, bool):
            out.append(str(item))
        else:
            raise UpdateProgressError(
                "UPDATE_PROGRESS_SELECTED_IDS_INVALID", {"entry": _jsonable(item)}
            )
    return tuple(out)


def _revision(payload: Mapping[str, Any]) -> Any:
    """The settings revision as the envelope carries it.

    The dialog sends a JSON number; a hand-written body may send the digits as text. Anything
    else is passed through untouched so the service answers with
    ``UPDATE_PROGRESS_SETTINGS_REVISION_INVALID`` rather than the router inventing a status.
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
    if code.startswith("UPDATE_PROGRESS_"):
        return "error.update_progress." + code[len("UPDATE_PROGRESS_"):].lower()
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
                for key in (
                    "activities_updated",
                    "assignment_units_updated",
                    "progress_events_recorded",
                    "data_date_moved_to",
                    "settings_revision",
                )
                if key in applied
            }
        )
    if isinstance(totals, Mapping):
        detail["totals"] = _jsonable(dict(totals))
    for key in ("content_sha256", "new_data_date", "recalculate_mode", "scope_mode"):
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
    """``/api/projects/<id>/p6/update-progress[…]`` → ``(project id, tail)``."""

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != UPDATE_PROGRESS_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


__all__ = [
    "SESSION_COOKIE",
    "UPDATE_PROGRESS_NAMESPACE",
    "AuditRecorder",
    "MutationGate",
    "SessionGateway",
    "UpdateProgressHttpRoutes",
    "_parse_scope",
]
