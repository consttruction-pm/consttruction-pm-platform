r"""HTTP boundary for Tools ▸ Job Services (TOOLS-004).

Namespace: ``/api/projects/<id>/p6/job-services[…]``.

| Method | Path | Meaning |
| --- | --- | --- |
| GET | ``/p6/job-services`` | the dialog's own rows with its vocabulary (Job #, Job Name, Status, Service Type, Last Run, Next Run) |
| GET | ``/p6/job-services/catalogue`` | the five service types, the two statuses, the four Run Job settings, the name limit, the owning box |
| GET | ``/p6/job-services/<job num>`` | one row, both tabs' fields |
| GET | ``/p6/job-services/<job num>/history`` | Last Run, its status and detail, and Next Run — the dates the dialog reports |
| POST | ``/p6/job-services`` | Add, then the Job Details tab: ``{"job_name", "service_type", "status", …}`` |
| PATCH | ``/p6/job-services/<job num>`` | the edited cells, ``{"changes": {…}, "revision": n}`` |
| PUT | ``/p6/job-services/<job num>`` | the same edit, for a client that replaces the row |
| POST | ``/p6/job-services/<job num>/assign`` | the Job Options tab: ``{"add": […], "remove": […], "revision": n}`` |
| DELETE | ``/p6/job-services/<job num>`` | Delete ("Removes the selected job service", line 32858) |
| POST | ``/p6/job-services/run-due`` | the deployment's own server tick: run every enabled job whose Next Run arrived |

What the surface answers, in Help terms: the dialog exists "to automatically run any number of
jobs on multiple projects/EPS nodes at a specified time" (G57535-02 Ch.14, printed "Page 93 of
187"); the Job Details tab sets "Application User Login Name", "Log to File" and the "Run Job"
choice of "every week, every 2 weeks, every month at a specific time, or immediately after a
previous job has completed"; the Job Options tab assigns and removes projects/EPS nodes, marks a
"Default Project", picks a "New Data Date", a "Batch Report", "Send Report To" and "Export To".
Rows carry "Last Run" and "Next Run", which is why the register is a table and not a screen state.

There is deliberately no Run Now route: the phrase appears nowhere in the corpus. Help makes the
run the server's business — "The Job Service Server component must be installed to use the Job
Services feature", and "If a job does not run as scheduled, check with your system administrator" —
so ``run-due`` is the deployment's stand-in for that component (the same shape as the report
schedule runner) and the dialog offers no button the reference product does not have.

Permission basis: Ch.12 names the box for this window outright — "Administer Job Services option
… Determines whether the profile will enable users to set up the Apply Actuals, Batch Reports,
Export, Schedule, and Summarize services to run at specific time intervals using the Job Service"
(PDF p.485, footer "Page 31 of 49") — and Ch.14 adds "using the Job Services feature requires the
appropriate level of security". The dictionary is the tenant's, so the global box governs every
write through ``privilege_gates``; reads need only the ordinary project read, as in every other
Tools window. The tenant is taken from the opened project, which is also how TOOLS-003 anchors its
tenant-wide dictionary.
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
from ..job_services import (
    P6_JOB_SERVICE_CONTRACT,
    JobServiceError,
    JobServiceRunContext,
    JobServiceService,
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
JOB_SERVICES_NAMESPACE = "job-services"

#: The tails that name an action or the vocabulary rather than a job number. A job number is an
#: integer (Help's "Job #" column), so no row can ever be addressed by one of these words.
_RESERVED_TAILS = frozenset({"catalogue", "history", "assign", "run-due"})

#: 400 — the request itself is malformed, whatever the register holds. Every ``INVALID_`` field
#: refusal the model raises is a prefix rule, so only the boundary's own codes are named here.
_BAD_REQUEST = frozenset(
    {
        "JOB_SERVICE_BODY_INVALID",
        "JOB_SERVICE_CHANGES_REQUIRED",
        "JOB_SERVICE_FIELD_UNKNOWN",
        "JOB_SERVICE_NO_CHANGES",
    }
)
#: 404 — a job number this tenant's dictionary does not hold.
_NOT_FOUND = frozenset({"JOB_SERVICE_NOT_FOUND"})
#: 409 — a well-formed request the register cannot honour in its present state. Each of these is
#: one of Ch.14's own sentences: the Service Type cell that locks once a node is assigned, the
#: default project that has to be on the list, the log location a checked Log to File needs, and
#: the revision the row has moved past. Missing *options* are absent here on purpose: Ch.11 assigns
#: the projects before the options are typed, so a service without a batch report or an export path
#: is a saveable row whose run is what Help refuses — see :meth:`JobServiceService._run_blocker`.
_CONFLICT = frozenset(
    {
        "JOB_SERVICE_STALE_REVISION",
        "JOB_SERVICE_TYPE_LOCKED",
        "JOB_SERVICE_DEFAULT_PROJECT_UNLISTED",
        "JOB_SERVICE_DEFAULT_PROJECT_NOT_APPLICABLE",
        "JOB_SERVICE_BATCH_REPORT_NOT_APPLICABLE",
        "JOB_SERVICE_DATA_DATE_NOT_APPLICABLE",
        "JOB_SERVICE_EXPORT_TO_NOT_APPLICABLE",
        "JOB_SERVICE_SEND_REPORT_NOT_APPLICABLE",
        "JOB_SERVICE_LOG_PATH_REQUIRED",
        "JOB_SERVICE_AFTER_JOB_REQUIRED",
        "JOB_SERVICE_AFTER_JOB_SELF",
        "JOB_SERVICE_WRITE_REFUSED",
    }
)
#: 500 — the request is fine and the register is fine; the executor this deployment injected is not.
#: ``retryable`` follows from the status, so a client can safely repeat the tick.
_SERVER = frozenset({"JOB_SERVICE_DISPATCHER_SHAPE"})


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


class JobServicesHttpRoutes:
    """The window's surface: the dialog's rows, its two tabs, and the server's own run."""

    def __init__(
        self,
        *,
        service: JobServiceService,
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
            # An unknown project or no membership: the dialog has no dictionary to show.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        auth = context.authorization_context(session.roles)
        if auth.tenant_id != context.tenant_id or auth.project_id != context.project_id:
            return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")
        tenant_id = context.tenant_id

        if verb in {"POST", "PUT", "PATCH", "DELETE"}:
            denial = self._write_denial(
                verb=verb, path=path, auth=auth, session=session, body=body
            )
            if denial is not None:
                return denial
            return self._write(
                verb=verb,
                tail=tail,
                body=body,
                tenant_id=tenant_id,
                session=session,
                query=split.query,
                session_id=session_id,
            )
        if verb != "GET":
            return self._method_not_allowed()
        if not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        try:
            return self._read(tail=tail, tenant_id=tenant_id, query=split.query)
        except JobServiceError as exc:
            return self._service_error(exc)

    # -- reads ------------------------------------------------------------
    def _read(
        self, *, tail: list[str], tenant_id: str, query: str
    ) -> tuple[int, dict[str, str], bytes]:
        if not tail:
            return self._respond(self._service.rows(tenant_id))
        if tail == ["catalogue"]:
            return self._respond(self._service.catalogue())
        if tail and tail[0] in _RESERVED_TAILS:
            # ``/run-due``, ``/assign`` and a leading ``/history`` name an action, not a row. They
            # answer 405 rather than 400 because the number the client is missing is not the
            # problem: no verb reads this tail at all.
            return self._method_not_allowed()
        job_num = _job_num(tail[0])
        if job_num is None:
            raise JobServiceError("INVALID_JOB_SERVICE_NUM", tail[0])
        if len(tail) == 1:
            return self._respond(self._service.job(tenant_id, job_num).as_dict())
        if tail[1] == "history":
            return self._respond(self._service.history(tenant_id, job_num))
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
        query: str,
        session_id: str = "",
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
                tenant_id=tenant_id,
                tail=tail,
                query=query,
                session=session,
                session_id=session_id,
            )
        except JobServiceError as exc:
            self._record_refusal(exc, action=action, tenant_id=tenant_id, session=session)
            return self._service_error(exc)
        self._record_audit(
            tenant_id=tenant_id,
            project_id=None,
            actor_user_id=session.user_id,
            action="job_services." + action,
            entity_id=_result_identification(action=action, result=result),
            detail=_audit_detail(action=action, result=result),
        )
        status = 201 if action == "add" else 200
        if action == "delete":
            status = 200
        return self._respond(result, status=status)

    def _dispatch(
        self,
        *,
        action: str,
        payload: Mapping[str, Any],
        tenant_id: str,
        tail: list[str],
        query: str,
        session: Any = None,
        session_id: str = "",
    ) -> dict[str, Any]:
        if action == "add":
            return self._service.add(
                tenant_id,
                job_name=_text(payload, "job_name"),
                service_type=_text(payload, "service_type"),
                status=_text(payload, "status") or "enabled",
                application_user_login=_text(payload, "application_user_login"),
                run_job=_text(payload, "run_job") or "every_week",
                run_time=_text(payload, "run_time") or "12:00",
                # The row reads back as "timezone", so a client that re-sends what it listed may name
                # either field on Add; the value is the same cell either way.
                timezone_name=(
                    _text(payload, "timezone_name") or _text(payload, "timezone") or "UTC"
                ),
                weekday=_optional_int(payload.get("weekday")),
                day_of_month=_optional_int(payload.get("day_of_month")),
                after_job_num=_optional_int(payload.get("after_job_num")),
                log_to_file=_bool(payload.get("log_to_file")),
                log_path=_text(payload, "log_path"),
                log_as_html=_bool(payload.get("log_as_html")),
            ).as_dict()
        if action == "run_due":
            # The tick addresses the dictionary rather than a row, so it is answered before any job
            # number is parsed: reading "run-due" as a number is what made this route unreachable.
            #
            # The caller of the tick is who the engines act as. Ch.14 prints "Application User Login
            # Name: Lists the login name for the user running the job" (line 32793), but CUBI holds no
            # credential for a stored login and no Job Service Server to run under it, so the
            # authenticated caller is the only principal this deployment can honestly use; the
            # divergence is recorded in the parity register rather than papered over by minting one.
            return self._service.run_due(
                tenant_id,
                context=JobServiceRunContext(
                    session_id=session_id or str(getattr(session, "session_id", "") or ""),
                    tenant_id=tenant_id,
                    actor_user_id=str(getattr(session, "user_id", "") or ""),
                ),
            )
        if not tail:
            raise JobServiceError("JOB_SERVICE_BODY_INVALID", {"action": action})
        job_num = _job_num(tail[0])
        if job_num is None:
            raise JobServiceError("INVALID_JOB_SERVICE_NUM", tail[0])
        if action == "edit":
            changes = payload.get("changes")
            if not isinstance(changes, Mapping):
                raise JobServiceError("JOB_SERVICE_CHANGES_REQUIRED", "changes")
            return self._service.edit(
                tenant_id, job_num, dict(changes), _revision(payload, query)
            ).as_dict()
        if action == "assign":
            return self._service.assign(
                tenant_id,
                job_num,
                add=_rows(payload.get("add")),
                remove=_rows(payload.get("remove")),
                revision=_revision(payload, query),
            ).as_dict()
        if action == "delete":
            self._service.delete(tenant_id, job_num, _optional_revision(payload, query))
            return {
                "contract_version": P6_JOB_SERVICE_CONTRACT,
                "deleted": job_num,
            }
        raise JobServiceError("JOB_SERVICE_BODY_INVALID", {"action": action})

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
        coarse role, so a profile with "Administer Job Services" reaches the register and one
        without it is answered by ``PRIVILEGE_DENIED`` with the box named in the detail.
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
                action="privilege.denied" if profile_denied else "job_services.denied",
                entity_kind="security" if profile_denied else "job_services",
                entity_id=route.key if profile_denied else "JOB_SERVICE_WRITE_REFUSED",
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            return self._error(
                403, "JOB_SERVICE_WRITE_REFUSED", "error.job_services.write_not_authorized"
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="job_services.denied",
            entity_id="JOB_SERVICE_WRITE_REFUSED",
        )
        return self._error(
            403, "JOB_SERVICE_WRITE_REFUSED", "error.job_services.write_not_authorized"
        )

    # -- helpers ----------------------------------------------------------
    def _service_error(self, exc: JobServiceError) -> tuple[int, dict[str, str], bytes]:
        return self._error(
            _status_for(exc.code), exc.code, _message_key(exc.code), _error_detail(exc)
        )

    def _record_refusal(
        self, exc: JobServiceError, *, action: str, tenant_id: str, session: Any
    ) -> None:
        """An assignment the register refused after the box allowed it is a security trail."""

        if _status_for(exc.code) < 409:
            return
        self._record_audit(
            tenant_id=tenant_id,
            project_id=None,
            actor_user_id=session.user_id,
            action="job_services.refused",
            entity_id=exc.code,
            detail={"action": action, "reason": exc.detail},
        )

    def _now(self) -> datetime:
        if self._clock is not None:
            return self._clock.now()
        # Aware UTC, the rule every register family carries: this value goes to
        # ``get_session(now=...)``, whose boundaries are stored aware.
        return datetime.now(timezone.utc)

    def _record_audit(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_id: str | None,
        entity_kind: str = "job_services",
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
        return JobServicesHttpRoutes._json(status, payload)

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
            "contract_version": P6_JOB_SERVICE_CONTRACT,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return JobServicesHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/job-services[…]`` → ``(project id, tail)``."""

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != JOB_SERVICES_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


def _action_for(*, verb: str, tail: list[str]) -> str | None:
    """Which service call this request path asks for, or ``None`` for no such route."""

    if verb == "POST" and not tail:
        return "add"
    if verb == "POST" and tail == ["run-due"]:
        return "run_due"
    if verb in {"PATCH", "PUT"} and len(tail) == 1 and tail[0] not in _RESERVED_TAILS:
        return "edit"
    if verb == "POST" and len(tail) == 2 and tail[1] == "assign":
        return "assign"
    if verb == "DELETE" and len(tail) == 1 and tail[0] not in _RESERVED_TAILS:
        return "delete"
    return None


def _job_num(raw: str) -> int | None:
    """The row the tail names, or ``None``.

    One answer for both paths that address a row: a bad number is the same refusal whether it
    arrives on a GET or a PATCH, so it is raised as the service's own error rather than returned as
    a pre-built response the read path would otherwise have to carry alone.
    """

    value = unquote(raw).strip()
    if not value.isdigit() or int(value) < 1:
        return None
    return int(value)


def _revision(payload: Mapping[str, Any], query: str) -> int:
    raw = payload.get("revision", _query_value(query, "revision"))
    try:
        return int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise JobServiceError("INVALID_JOB_SERVICE_REVISION", str(raw)) from None


def _optional_revision(payload: Mapping[str, Any], query: str) -> int | None:
    if payload.get("revision") is None and _query_value(query, "revision") is None:
        return None
    return _revision(payload, query)


def _optional_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise JobServiceError("INVALID_JOB_SERVICE_NUM", str(value)) from None


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value in (None, ""):
        return False
    return str(value).strip().lower() in {"1", "true", "yes"}


def _rows(value: Any) -> list[dict[str, str]]:
    """The Assign/Remove lists as the Job Options tab sends them.

    An absent key is an empty list — the tab can add without removing — but a value that is not a
    list of objects is refused at the edge rather than read as nothing, so a client that sends
    ``"remove": "p-a"`` cannot silently leave the node assigned.
    """

    if value is None:
        return []
    if isinstance(value, (str, bytes, Mapping)) or not isinstance(value, (list, tuple)):
        raise JobServiceError("INVALID_JOB_SERVICE_TARGETS", str(value)[:80])
    rows: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, Mapping):
            raise JobServiceError("INVALID_JOB_SERVICE_TARGETS", str(item)[:80])
        rows.append({str(key): _text(item, key) for key in ("kind", "node_id")})
    return rows


def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    try:
        text = body.decode("utf-8") if body else "{}"
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, JobServicesHttpRoutes._error(
            400, "JOB_SERVICE_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, JobServicesHttpRoutes._error(
            400, "JOB_SERVICE_BODY_INVALID", "error.request.invalid"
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


def _status_for(code: str) -> int:
    if code in _NOT_FOUND:
        return 404
    if code in _CONFLICT:
        return 409
    if code in _SERVER:
        return 500
    if code.startswith("INVALID_"):
        return 400
    if code in _BAD_REQUEST:
        return 400
    if code.endswith("_UNREADABLE"):
        return 500
    return 400


def _message_key(code: str) -> str:
    """One key per refusal, so the client can label it without holding this table."""

    if code.startswith("JOB_SERVICE_"):
        return "error.job_services." + code[len("JOB_SERVICE_"):].lower()
    if code.startswith("INVALID_"):
        return "error.job_services." + code[len("INVALID_"):].lower()
    return "error.request.invalid"


def _error_detail(exc: JobServiceError) -> dict[str, object] | None:
    if not exc.detail:
        return None
    return {"reason": exc.detail}


def _result_identification(*, action: str, result: Any) -> str | None:
    if not isinstance(result, Mapping):
        return None
    for key in ("job_num", "deleted"):
        value = result.get(key)
        if value is not None:
            return str(value)
    return None


def _audit_detail(*, action: str, result: Any) -> dict[str, object] | None:
    if not isinstance(result, Mapping):
        return None
    detail: dict[str, object] = {"action": action}
    for key in ("service_type", "status", "state", "checked", "ran", "refused"):
        if key in result:
            value = result[key]
            detail[key] = value if isinstance(value, (str, int, float, bool)) or value is None else str(value)
    return detail


__all__ = [
    "JOB_SERVICES_NAMESPACE",
    "JobServicesHttpRoutes",
    "P6_JOB_SERVICE_CONTRACT",
    "SESSION_COOKIE",
    "AuditRecorder",
    "MutationGate",
    "SessionGateway",
    "_parse_scope",
]
