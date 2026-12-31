"""HTTP boundary for Edit > Dissolve (Help v26 K023).

Namespace: ``/api/projects/<id>/p6/activities/<activity>/dissolve``.

| Method | Path | Meaning |
| --- | --- | --- |
| POST | ``/p6/activities/<activity>/dissolve`` | rejoin the row's predecessors to its successors and delete the row, in one transaction |

Help's sentence is the contract, quoted with an ellipsis over the two column headings the command
table prints inside it (``Activities`` and ``Edit Toolbar``, which split the sentence in the
extracted text): "Deletes the selected activity … and joins its predecessor and successor
activities with a finish to start relationship"
(`docs/reference/help/engineering-v26/pages.txt:2920-2926`), reachable through ``Edit, Dissolve``
with the chord ``Alt-E, O`` (pages.txt:2077, 4779-4783); the rewriting rule and its worked example
are pages.txt:11283-11321, and the lag rule with the ``Retain lag`` preference is
pages.txt:11328-11333 and 29500-29503. :mod:`construction_pm.activity_dissolve_api` performs all of
that inside one transaction and refuses a row that lacks either side, as pages.txt:11287-11288
requires.

What this file supplies is the door, which is the half that did not exist. The previous version of
:func:`DissolveHttpRoutes.owns` matched only paths beginning ``/p6/activities/``, while the WSGI
dispatcher hands every additively mounted family the full request path
(:meth:`construction_pm.http.wsgi.ProjectLifecycleWsgiApp._dispatch`), so a served request to the
canonical ``/api/projects/<id>/p6/activities/<id>/dissolve`` never matched this family at all; the
path that did reach ``handle`` was asked for three segments, and every POST was answered
``501 NOT_IMPLEMENTED`` from a hardcoded return. The scope was also invented rather than read:
``BackendScope("default", "default", 1)`` with a ``planner`` role for an ``anonymous`` user, so even
had the dispatch worked, the write would have run against a tenant nobody signs into and against no
project the caller was entitled to.

The properties this door now holds, stated because the tests below hold them:

* **The scope is the session, never the body.** ``tenant_id``, ``project_id`` and the revision come
  from the ``cp_session`` cookie resolved through the lifecycle service and the opened project, the
  same chain :class:`construction_pm.http.apply_actuals_routes.ApplyActualsHttpRoutes` uses. A body
  naming another project is not read; a session whose own scope disagrees with the opened project is
  answered ``CROSS_SCOPE_ACCESS``.
* **Two matrix boxes decide the command, and both are asked.** Dissolve writes a relationship and
  deletes an activity row in one command, and the reference product's Admin > Project matrix has a
  box for each - "Add/Edit/Delete Activity Relationships" and "Delete Activities" (G57530-01 Ch.8,
  both recorded in ``PRIVILEGE_BY_KEY`` and both carried at v26 p.492). ``GATE_RULES`` carries one
  key per route, so the route asks for the box the table names and then for the companion box
  through :func:`construction_pm.privilege_gates.companion_privilege`. A profile that holds one and
  not the other is refused before any row is touched: the rejoin alone would leave the activity in
  place with duplicate links, and the delete alone would orphan the very links Help says must be
  rejoined.
* **The refusal keeps its code and loses its text.** Every code the engine can raise is transported
  with the status ``DISSOLVE_ERROR_STATUS`` records for it, so a stale revision is 409 and a
  mixed-unit ``Retain lag`` pair is 422 rather than a blanket 422 for everything. An unexpected
  failure answers ``INTERNAL_ERROR`` with ``error.internal`` - the exception text never reaches the
  transport, because a dissolve runs over repositories whose errors quote row ids.
* **Nothing is answered without the atomicity the engine needs.** The builder refuses to mount the
  family when the relationship API, the operation API, the relationship repository or the
  transaction boundary are missing, and refuses it outright when the repository and the boundary
  provably sit on two different connections: a dissolve that commits its links and loses its delete
  is worse than a command that is not offered.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import unquote, urlsplit

from ..activity_dissolve_api import (
    DISSOLVE_ERROR_STATUS,
    ActivityDissolveAPI,
    ActivityDissolveError,
)
from ..application.authorization import (
    AuthorizationError,
    Permission,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from ..application.project_lifecycle import ProjectLifecycleError, SessionError
from ..backend_p0.models import BackendScope
from ..backend_p0.transactions import TransactionManager
from ..p6_activity_operations import P6ActivityOperationAPI
from ..p6_relationship_api import P6RelationshipAPI
from ..privilege_gates import (
    ENGINEERING_MODULE,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    RoutePrivilege,
    companion_privilege,
    denial_detail,
    is_engineering_path,
    module_denial_detail,
    route_privilege,
)
from ..project_checkout import ProjectCheckoutConflict
from ..relationship_master_repository import RelationshipMasterRepository

SESSION_COOKIE = "cp_session"
DISSOLVE_NAMESPACE = "activities"
DISSOLVE_SUFFIX = "dissolve"
CONTRACT_VERSION = "p6-activity-dissolve.v1"
#: The route pattern the audit detail and the gate's own refusal carry. It is the shape the client
#: builds (``activityDissolvePath`` in apps/web/src/activity-dissolve.ts), not a description of it.
DISSOLVE_ROUTE_SHAPE = "POST /api/projects/<id>/p6/activities/<activity>/dissolve"
#: The box ``GATE_RULES`` does not name for this suffix, asked for beside it - see the docstring.
DISSOLVE_DELETE_BOX = "project.delete_activities"
#: Written refusals that are this family's own, so the audit row says which command was refused.
_AUDIT_ENTITY = "activity_dissolve"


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


class DissolveHttpRoutes:
    """One command, one path: the row menu's Dissolve, answered by the shipped engine."""

    def __init__(
        self,
        *,
        dissolve_api: ActivityDissolveAPI,
        sessions: SessionGateway,
        administration_api: MutationGate | None = None,
        authorization_policy: RoleBasedAuthorizationPolicy | None = None,
        audit_recorder: AuditRecorder | None = None,
        clock: Any | None = None,
    ) -> None:
        self._dissolve_api = dissolve_api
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
        return _parse_dissolve(path) is not None

    def handle(
        self,
        method: str,
        path: str,
        *,
        cookies: Mapping[str, str] | None = None,
        body: bytes = b"",
        headers: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes] | None:
        parsed = _parse_dissolve(path)
        if parsed is None:
            return None
        project_id, activity_id = parsed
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
        if verb != "POST":
            # Dissolve is a command, not a resource: there is no shape, plan or register to read at
            # this path, so anything but the write has nothing to answer with.
            return self._method_not_allowed()
        try:
            context = self._sessions.open_project(session_id, project_id, now=now).context
        except (ProjectLifecycleError, SessionError):
            # An unknown project or no membership: nothing is said about it.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        auth = context.authorization_context(session.roles)
        if auth.tenant_id != context.tenant_id or auth.project_id != context.project_id:
            return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")
        scope = BackendScope(context.tenant_id, context.project_id, context.revision)

        denial = self._write_denial(path=path, auth=auth, session=session, body=body)
        if denial is not None:
            return denial

        payload, error = _json_body(body)
        if error is not None:
            return error
        assert payload is not None
        error = self._validate(payload)
        if error is not None:
            return error

        try:
            result = self._dissolve_api.dissolve(
                scope,
                activity_id,
                auth_context=auth,
                idempotency_key=str(payload["idempotency_key"]),
                expected_revision=int(payload["expected_revision"]),
                retain_lag=payload.get("retain_lag", False),
            )
        except ActivityDissolveError as exc:
            self._record_refusal_audit(exc, scope=scope, session=session)
            return self._service_error(exc)
        except ProjectCheckoutConflict as exc:
            # The row is somebody else's checkout. 409 with the platform's own code, and the holder
            # is not named: the lifecycle router's checkout answers do not either.
            self._record_audit(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                actor_user_id=session.user_id,
                action="activity.dissolve.refused",
                entity_id=exc.code,
            )
            return self._error(409, exc.code, "error.project.checkout_conflict")
        except AuthorizationError:
            self._record_audit(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                actor_user_id=session.user_id,
                action="activity.dissolve.denied",
                entity_id="AUTHORIZATION_DENIED",
            )
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        except Exception:  # noqa: BLE001 - the transport never carries the exception's text
            return self._error(500, "INTERNAL_ERROR", "error.internal")

        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="activity.dissolve",
            entity_id=activity_id,
            detail={
                "created_relationships": len(result.created_relationships),
                "removed_relationships": len(result.removed_relationships),
                "retain_lag": bool(result.retain_lag),
                "project_revision": result.project_revision,
            },
        )
        return self._respond(result)

    # -- request shape ----------------------------------------------------
    def _validate(self, payload: Mapping[str, Any]) -> tuple[int, dict[str, str], bytes] | None:
        """Refuse a body the engine cannot act on, with a code the engine already owns.

        ``expected_revision`` and ``idempotency_key`` are checked here rather than left to the
        operation call because the alternative is to open the dissolve transaction, read both sides
        of the row, and then be refused: the same code reaches the client either way, and this order
        writes nothing.
        """

        contract = payload.get("contract_version")
        if contract is not None and contract != CONTRACT_VERSION:
            return self._error(
                400,
                "P6_ACTIVITY_OPERATION_INVALID",
                "error.p6.activity_operation_invalid",
                {"detail": {"field": "contract_version"}},
            )
        revision = payload.get("expected_revision")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
            return self._error(
                400,
                "P6_ACTIVITY_OPERATION_INVALID",
                "error.p6.activity_operation_invalid",
                {"detail": {"field": "expected_revision"}},
            )
        key = payload.get("idempotency_key")
        if not isinstance(key, str) or not key.strip():
            return self._error(
                400,
                "P6_IDEMPOTENCY_KEY_REQUIRED",
                "error.p6.idempotency_key_required",
            )
        return None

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
        path: str,
        auth: Any,
        session: Any,
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """The refusal this write deserves, or ``None`` when both boxes permit it.

        Same precedence as every other gated family: an assigned profile decides before the coarse
        role. The first box is the one ``GATE_RULES`` carries for this suffix, the second is the
        delete the command also performs; each refusal names the box that spoke, because an operator
        who is denied needs to know which checkbox the administrator left off.
        """

        route = route_privilege("POST", path, body, project_id=auth.project_id)
        if self._administration_api is None or route is None:
            if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
                return None
            return self._coarse_denial(auth=auth, session=session)
        for asked in (route, self._delete_box()):
            decision = self._administration_api.mutation_gate(auth, route=asked)
            if decision.allowed:
                continue
            profile_denied = decision.reason == "profile-denied"
            detail = dict(denial_detail(decision))
            self._record_audit(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                action="privilege.denied" if profile_denied else "activity.dissolve.denied",
                entity_kind="security" if profile_denied else _AUDIT_ENTITY,
                entity_id=asked.key if profile_denied else "DISSOLVE_NOT_AUTHORIZED",
                detail=detail if profile_denied else None,
            )
            if profile_denied:
                return self._error(403, PRIVILEGE_DENIED, "error.privilege.denied", detail)
            return self._error(403, "DISSOLVE_NOT_AUTHORIZED", "error.dissolve.not_authorized")
        return None

    @staticmethod
    def _delete_box() -> RoutePrivilege:
        return companion_privilege(DISSOLVE_DELETE_BOX, DISSOLVE_ROUTE_SHAPE)

    def _coarse_denial(
        self, *, auth: Any, session: Any
    ) -> tuple[int, dict[str, str], bytes]:
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="activity.dissolve.denied",
            entity_id="DISSOLVE_NOT_AUTHORIZED",
        )
        return self._error(403, "DISSOLVE_NOT_AUTHORIZED", "error.dissolve.not_authorized")

    # -- helpers ----------------------------------------------------------
    def _respond(self, result: Any) -> tuple[int, dict[str, str], bytes]:
        return self._json(
            200,
            {
                "kind": "activity_dissolve",
                "activity_id": result.activity_id,
                "created_relationships": list(result.created_relationships),
                "removed_relationships": list(result.removed_relationships),
                # Help's acceptance is the joined links themselves, so the receipt carries what the
                # store took rather than only how many rows it wrote: each link's endpoints, the
                # combined type and the lag with its unit (pages.txt:11289-11303, 11328-11331).
                "created_links": [link.as_dict() for link in result.created_links],
                "retain_lag": bool(result.retain_lag),
                "project_revision": result.project_revision,
                "contract_version": CONTRACT_VERSION,
            },
        )

    def _service_error(self, exc: ActivityDissolveError) -> tuple[int, dict[str, str], bytes]:
        return self._error(
            _status_for(exc.code),
            exc.code,
            _message_key(exc.code),
            {"detail": _jsonable(exc.detail)} if exc.detail else None,
        )

    def _record_refusal_audit(
        self, exc: ActivityDissolveError, *, scope: BackendScope, session: Any
    ) -> None:
        """Every refusal that could look like an attempt gets a security trail."""

        status = _status_for(exc.code)
        # 422 is the odd one out: numerically above a conflict, but it says the *request* paired two
        # lag units, not that a row refused a write. Request-shape refusals (400, 422) get no trail
        # here, exactly as they get none in the apply-actuals and activity-operation families; the
        # ones that do are the writes the data stopped - stale revision, blocked dependencies, a
        # checkout held by someone else.
        if status < 409 or status == 422:
            return
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="activity.dissolve.refused",
            entity_id=exc.code,
            detail={"detail": _jsonable(exc.detail)},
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
        entity_kind: str = _AUDIT_ENTITY,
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
            "contract_version": CONTRACT_VERSION,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return DissolveHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _status_for(code: str) -> int:
    """The transport status for an engine code.

    A code the map does not carry is answered 409 rather than 500: it is a refusal the engine
    decided to raise, and calling it our own failure would tell the operator to retry a command the
    data will refuse again.
    """

    return DISSOLVE_ERROR_STATUS.get(code, 409)


def _message_key(code: str) -> str:
    if code.startswith("P6_ACTIVITY_DISSOLVE_"):
        return "error.dissolve." + code[len("P6_ACTIVITY_DISSOLVE_"):].lower()
    if code.startswith("P6_"):
        return "error.p6." + code[len("P6_"):].lower()
    return "error.request.invalid"


def _jsonable(value: Any) -> Any:
    try:
        return json.loads(json.dumps(value, default=str))
    except (TypeError, ValueError):
        return repr(value)


def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    try:
        text = body.decode("utf-8") if body else "{}"
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, DissolveHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, DissolveHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    return payload, None


def _parse_dissolve(path: str) -> tuple[str, str] | None:
    """``/api/projects/<id>/p6/activities/<activity>/dissolve`` → ``(project id, activity id)``.

    The exact shape and nothing beside it: the activity id is url-decoded because a real P6 id
    carries spaces and slashes (``A 130/1``), while the trailing segment must be the command
    itself. A project-scoped read of the same row stays with the activities family.
    """

    segments = [segment for segment in urlsplit(path).path.split("/") if segment]
    if len(segments) != 7:
        return None
    if segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != DISSOLVE_NAMESPACE:
        return None
    if segments[6] != DISSOLVE_SUFFIX:
        return None
    project_id = segments[2]
    activity_id = unquote(segments[5])
    if not project_id or not activity_id:
        return None
    return project_id, activity_id


def build_dissolve_routes(
    *,
    relationship_api: P6RelationshipAPI | None,
    activity_operation_api: P6ActivityOperationAPI | None,
    relationship_master_repository: RelationshipMasterRepository | None,
    transaction_manager: TransactionManager | None,
    lifecycle_api: Any,
    administration_api: MutationGate | None = None,
    authorization_policy: Any | None = None,
    audit_recorder: AuditRecorder | None = None,
    clock: Any | None = None,
) -> DissolveHttpRoutes | None:
    """Wire the engine and its door, or mount nothing when the atomicity cannot be held.

    Fail-closed rather than degraded: a family whose engine lacks the transaction boundary would
    commit the rejoined links and then lose the delete, which leaves the project with duplicate
    relationships and the activity still in place - a schedule state no command in Help describes.
    The connection check refuses only a *proven* mismatch. Both runtimes hand the composition one
    request connection for all three parts
    (``deployment/production_runtime.py:1091,1126,1542`` and
    ``preview/runtime.py:3181,3203`` plus ``repositories.transaction_manager``), so the family
    mounts in each; a future composition that splits them is refused here instead of at the first
    dissolved row.
    """

    if (
        relationship_api is None
        or activity_operation_api is None
        or relationship_master_repository is None
        or transaction_manager is None
        or lifecycle_api is None
    ):
        return None
    held = getattr(relationship_master_repository, "connection", None)
    boundary = getattr(transaction_manager, "connection", None)
    if held is not None and boundary is not None and held is not boundary:
        return None
    return DissolveHttpRoutes(
        dissolve_api=ActivityDissolveAPI(
            relationship_api=relationship_api,
            activity_operation_api=activity_operation_api,
            relationship_repository=relationship_master_repository,
            transaction_manager=transaction_manager,
        ),
        sessions=lifecycle_api,  # type: ignore[arg-type]
        administration_api=administration_api,
        authorization_policy=authorization_policy,
        audit_recorder=audit_recorder,
        clock=clock,
    )


__all__ = [
    "CONTRACT_VERSION",
    "DISSOLVE_DELETE_BOX",
    "DISSOLVE_ROUTE_SHAPE",
    "SESSION_COOKIE",
    "DissolveHttpRoutes",
    "AuditRecorder",
    "MutationGate",
    "SessionGateway",
    "build_dissolve_routes",
    "_parse_dissolve",
]
