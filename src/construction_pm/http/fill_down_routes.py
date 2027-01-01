"""HTTP boundary for Edit > Fill Down (Help v26 K033).

Namespace: ``/api/projects/<id>/p6/fill-down``.

| Method | Path | Meaning |
| --- | --- | --- |
| POST | ``/p6/fill-down`` | copy one column's value from the first selected row to the rows listed after it, in one transaction |

Help's sentence is the contract: "To copy text from one row to successive rows within a column,
select the row containing the text you want to copy and the rows you want to copy the text to, then
choose Edit, Fill Down" (``docs/reference/help/engineering-v26/pages.txt:1849-1851``). The book then
states which row wins: "The text will always be copied from the first row you select to the
subsequent rows you select" (pages.txt:1875-1876), under the ``Ctrl``-click rule of the same
sentence. The worked example names the rows: "Using the Fill Down function, you can quickly copy the
activity name Design external interfaces from activity A1350 to activities A1840, A1850, and A1860"
(pages.txt:1863-1864). The command table gives the same write on the Edit toolbar: "this command
copies text from one row to successive rows in a column" (pages.txt:3000-3004), where the button's
own row carries ``Ctrl+E`` beside ``Edit > Fill Down``, and reads "this icon copies text from one row
to successive rows in a column" (pages.txt:4837-4844). The Edit menu's key table binds the chord
("Alt-E, W Fill Down", pages.txt:2087), which is the pair the client's disabled command carries.
:mod:`construction_pm.activity_fill_down_api` performs the copy inside one transaction.

What this file supplies is the door. The version it replaces had three defects, each measured on
main rather than assumed, and they are the same three that #2920 removed from its sibling
:mod:`construction_pm.http.dissolve_routes` - the docstring at ``dissolve_routes.py:20-29`` records
that family's half of the repair; this commit is the other half:

* **The path could not be served.** :meth:`FillDownHttpRoutes.owns` required the request path to
  begin ``/p6/activities/``, while the WSGI dispatcher hands every additively mounted family the
  full request path (:meth:`construction_pm.http.wsgi.ProjectLifecycleWsgiApp._dispatch`), so no
  served request ever matched: the canonical shape fell through to the lifecycle router and was
  answered ``404`` (line 4 records this as F-14). The command now stands on
  ``/api/projects/<id>/p6/fill-down``, which is where every other table-wide command of this kind
  already stands - ``/p6/update-progress`` (:data:`update_progress_routes.UPDATE_PROGRESS_NAMESPACE`),
  ``/p6/apply-actuals``, ``/p6/top-down-estimation``. Staying out of the ``activities/<id>``
  namespace is deliberate: ``/p6/activities/fill-down`` is also the shape of a read of one activity
  whose id is literally ``fill-down``, and a family consulted before the lifecycle router must not
  shadow a row.
* **The identity was invented.** ``BackendScope("default", "default", 1)`` with
  ``AuthorizationContext(user_id="anonymous", roles={"planner"})`` was handed to the engine (old
  ``fill_down_routes.py:64-70``), so a request that did reach the write would have run against a
  tenant nobody signs into, under a role the caller does not hold. The scope is now the session.
* **The answer was a hardcoded 501 with the wrong envelope.** ``handle`` returned
  ``501 NOT_IMPLEMENTED`` from a ``return`` placed inside a ``try`` whose five ``except`` clauses
  could therefore never fire, and its body was ``{"error", "message"}`` rather than the contract
  envelope every other family in this directory carries.

The properties this door now holds, stated because the tests hold them:

* **The scope is the session, never the body.** ``tenant_id``, ``project_id`` and the revision come
  from the ``cp_session`` cookie resolved through the lifecycle service and the opened project -
  the chain :class:`construction_pm.http.dissolve_routes.DissolveHttpRoutes` uses. A body naming
  another project is not read; a session whose own scope disagrees with the opened project is
  answered ``CROSS_SCOPE_ACCESS``.
* **Both matrix doors are asked, and the module door answers first.** An account whose Engineering
  module is off is refused before the project is opened. A profile that lacks
  "Add/Edit Activities Except Relationships" (G57530-01 Ch.8, v26 p.492, catalogued as
  ``project.add_edit_activities_except_relationships``) is refused before any row is read for
  writing, because that box is what the reference product charges for editing activity table cells.
  Where the route table cannot name a box for a new command, :func:`companion_privilege` asks the
  catalogue for it, exactly as dissolve asks for its delete half.
* **Every row keeps its own revision.** A fill writes several rows in one command, so the request
  carries one ``expected_revision`` per row; the engine refuses the whole command before writing if
  any single row has moved (``activity_fill_down_api.py``, ``ActivityFillDownRevisionError``). That
  per-row compare is also the replay guard: a retried request states revisions the first request
  superseded. No idempotency key is accepted, because nothing in the store would consult one.
* **Nothing is answered without the atomicity the engine needs.** The builder returns ``None`` - the
  family is not mounted at all - unless the activity master API, the activity repository, a
  transaction boundary and the lifecycle session service are all present. A fill that wrote three of
  five rows and then collided is worse than a command that is not offered.
* **The refusal keeps its code and loses its text.** Engine codes travel with the status
  ``FILL_DOWN_ERROR_STATUS`` records for them, and an unexpected failure answers ``INTERNAL_ERROR``
  with ``error.internal``: the repositories' exception text quotes row ids and never reaches the
  transport.

The client half is not in this file and is not faked here: ``edit.fill-down`` ships permanently
disabled with a stated reason (``apps/web/src/workspace-toolbar-registry.ts:347`` and the reason text
at 170, ``apps/web/src/workspace-view.ts:3394`` and the label/reason at 7176 and 7206), because the
grid has no current cell until
``workspace-view.ts`` gains one - line 3's file, booked by contract request §4 to land in one PR
with line 3. So this route is the served write family and its tests, and K033's keyboard-parity
verdict stays with the register owner rather than being flipped on a route that nothing in the UI
yet clicks.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import urlsplit

from ..activity_fill_down_api import (
    FILLABLE_FIELDS,
    ActivityFillDownAPI,
    ActivityFillDownError,
    fill_down_targets,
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
from ..p6_activity_master_api import P6ActivityMasterAPI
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
from ..activity_master_repository import ActivityMasterRepository

SESSION_COOKIE = "cp_session"
FILL_DOWN_NAMESPACE = "fill-down"
CONTRACT_VERSION = "p6-activity-fill-down.v1"
#: The box :func:`construction_pm.privilege_gates.route_privilege` cannot name for this command,
#: asked beside it so a profile without it is refused - see the module docstring.
FILL_DOWN_EDIT_BOX = "project.add_edit_activities_except_relationships"
#: The route pattern the audit detail and the gate's own refusal carry: the shape a client builds,
#: not a description of it.
FILL_DOWN_ROUTE_SHAPE = "POST /api/projects/<id>/p6/fill-down"
_AUDIT_ENTITY = "activity_fill_down"

#: Transport status per engine code. A code this map does not carry is answered 409, not 500: it is a
#: refusal the data raised, and calling it our own failure would tell the operator to retry a
#: command the rows will refuse again. Same rule as ``dissolve_routes._status_for``.
FILL_DOWN_ERROR_STATUS = {
    "P6_ACTIVITY_FILL_DOWN_INVALID": 400,
    "P6_ACTIVITY_FILL_DOWN_FIELD_NOT_WRITABLE": 422,
    "P6_ACTIVITY_FILL_DOWN_TARGETS_REQUIRED": 400,
    "P6_ACTIVITY_FILL_DOWN_TARGETS_INVALID": 400,
    "P6_ACTIVITY_FILL_DOWN_DUPLICATE_TARGET": 400,
    "P6_ACTIVITY_FILL_DOWN_SOURCE_IS_TARGET": 400,
    "P6_ACTIVITY_FILL_DOWN_REVISION_CONFLICT": 409,
    "P6_ACTIVITY_NOT_FOUND": 404,
    "INVALID_EXPECTED_REVISION": 400,
    "REVISION_CONFLICT": 409,
}


class SessionGateway(Protocol):
    """The part of the lifecycle application service this router needs (dissolve's shape)."""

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
    ) -> None: ...  # pragma: no cover


class FillDownHttpRoutes:
    """One command, one path: the table's Fill Down, answered by the shipped engine."""

    def __init__(
        self,
        *,
        fill_down_api: ActivityFillDownAPI,
        sessions: SessionGateway,
        administration_api: MutationGate | None = None,
        authorization_policy: RoleBasedAuthorizationPolicy | None = None,
        audit_recorder: AuditRecorder | None = None,
        clock: Any | None = None,
    ) -> None:
        self._fill_down_api = fill_down_api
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
        return _parse_fill_down(path) is not None

    def handle(
        self,
        method: str,
        path: str,
        *,
        cookies: Mapping[str, str] | None = None,
        body: bytes = b"",
        headers: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes] | None:
        if _parse_fill_down(path) is None:
            return None
        project_id = str(_parse_fill_down(path))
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
            # Fill Down is a command, not a resource: there is no plan, shape or register to read at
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
        request, error = self._validate(payload)
        if error is not None:
            return error
        assert request is not None

        try:
            result = self._fill_down_api.fill_down(
                scope,
                request["source_activity_id"],
                request["field"],
                request["targets"],
                auth_context=auth,
            )
        except ActivityFillDownError as exc:
            # Covers the source missing, a target missing (``ActivityFillDownTargetNotFoundError``),
            # a moved row and a column the product does not fill: one clause for the family, so a new
            # engine code cannot arrive as a 500.
            self._record_refusal_audit(exc, scope=scope, session=session)
            return self._service_error(exc)
        except ProjectCheckoutConflict as exc:
            # The project is somebody else's checkout. 409 with the platform's own code, and the
            # holder is not named, exactly as the dissolve family answers it.
            self._record_audit(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                actor_user_id=session.user_id,
                action="activity.fill_down.refused",
                entity_id=exc.code,
            )
            return self._error(409, exc.code, "error.project.checkout_conflict")
        except AuthorizationError:
            self._record_audit(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                actor_user_id=session.user_id,
                action="activity.fill_down.denied",
                entity_id="AUTHORIZATION_DENIED",
            )
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        except Exception:  # noqa: BLE001 - the transport never carries the exception's text
            return self._error(500, "INTERNAL_ERROR", "error.internal")

        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="activity.fill_down",
            entity_id=request["source_activity_id"],
            detail={
                "field": result.field_name,
                "targets": len(result.target_activity_ids),
                "project_revision": result.project_revision,
            },
        )
        return self._respond(result)

    # -- request shape ----------------------------------------------------
    def _validate(
        self, payload: Mapping[str, Any]
    ) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
        """Refuse a body the engine cannot act on, with a code the engine already owns.

        The checks run before the transaction opens so a request that names a column outside the
        documented set, or a row list with no revisions, writes nothing on its way to being refused.
        """

        contract = payload.get("contract_version")
        if contract is not None and contract != CONTRACT_VERSION:
            return None, self._refusal(400, "P6_ACTIVITY_FILL_DOWN_INVALID", {"field": "contract_version"})
        field = payload.get("field")
        if not isinstance(field, str) or not field:
            return None, self._refusal(400, "P6_ACTIVITY_FILL_DOWN_INVALID", {"field": "field"})
        if field not in FILLABLE_FIELDS:
            return None, self._refusal(
                422,
                "P6_ACTIVITY_FILL_DOWN_FIELD_NOT_WRITABLE",
                {"field": field, "fillable": sorted(FILLABLE_FIELDS)},
            )
        source = payload.get("source_activity_id")
        if not isinstance(source, str) or not source.strip():
            return None, self._refusal(
                400, "P6_ACTIVITY_FILL_DOWN_INVALID", {"field": "source_activity_id"}
            )
        rows = payload.get("targets")
        if not isinstance(rows, list) or not rows:
            return None, self._refusal(
                400, "P6_ACTIVITY_FILL_DOWN_TARGETS_REQUIRED", {"field": "targets"}
            )
        try:
            targets = fill_down_targets(rows)
        except ActivityFillDownError as exc:
            return None, self._service_error(exc)
        for activity_id, revision in targets.items():
            if (
                isinstance(revision, bool)
                or not isinstance(revision, int)
                or revision < 1
            ):
                # ``P6ActivityMasterAPI.update`` refuses an expected revision below 1 for the same
                # reason (p6_activity_master_api.py:156-161); saying it here means the row is never
                # read and no write is attempted.
                return None, self._refusal(
                    400,
                    "P6_ACTIVITY_FILL_DOWN_INVALID",
                    {"field": "expected_revision", "activity_id": activity_id},
                )
        return {"source_activity_id": source.strip(), "field": field, "targets": targets}, None

    def _refusal(
        self, status: int, code: str, detail: Mapping[str, Any]
    ) -> tuple[int, dict[str, str], bytes]:
        """One place pairs a code with its message key, so the two cannot drift apart."""

        return self._error(status, code, _message_key(code), {"detail": dict(detail)})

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
        """The refusal this write deserves, or ``None`` when the box permits it.

        Every box this command spends is asked, in order: the one ``GATE_RULES`` carries for the
        suffix it recognises, then the one it cannot name. Today the path is not in the table at all
        (:func:`construction_pm.privilege_gates.route_privilege` matches a namespace, and no rule
        carries ``fill-down``), so the edit box is what decides - which is why this family asks
        :func:`construction_pm.privilege_gates.companion_privilege` rather than leaving the command
        gated by nothing but the coarse role. Each refusal names the box that spoke, because an
        operator who is denied needs to know which checkbox the administrator left off.
        """

        if self._administration_api is None:
            if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
                return None
            return self._coarse_denial(auth=auth, session=session)
        table_route = route_privilege("POST", path, body, project_id=auth.project_id)
        asked = [self._edit_box()] if table_route is None else [table_route, self._edit_box()]
        for route in asked:
            decision = self._administration_api.mutation_gate(auth, route=route)
            if decision.allowed:
                continue
            profile_denied = decision.reason == "profile-denied"
            detail = dict(denial_detail(decision))
            self._record_audit(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                action="privilege.denied" if profile_denied else "activity.fill_down.denied",
                entity_kind="security" if profile_denied else _AUDIT_ENTITY,
                entity_id=route.key if profile_denied else "FILL_DOWN_NOT_AUTHORIZED",
                detail=detail if profile_denied else None,
            )
            if profile_denied:
                return self._error(403, PRIVILEGE_DENIED, "error.privilege.denied", detail)
            return self._error(403, "FILL_DOWN_NOT_AUTHORIZED", "error.fill_down.not_authorized")
        return None

    @staticmethod
    def _edit_box() -> RoutePrivilege:
        return companion_privilege(FILL_DOWN_EDIT_BOX, FILL_DOWN_ROUTE_SHAPE)

    def _coarse_denial(
        self, *, auth: Any, session: Any
    ) -> tuple[int, dict[str, str], bytes]:
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="activity.fill_down.denied",
            entity_id="FILL_DOWN_NOT_AUTHORIZED",
        )
        return self._error(403, "FILL_DOWN_NOT_AUTHORIZED", "error.fill_down.not_authorized")

    # -- helpers ----------------------------------------------------------
    def _respond(self, result: Any) -> tuple[int, dict[str, str], bytes]:
        return self._json(
            200,
            {
                "kind": "activity_fill_down",
                "source_activity_id": result.source_activity_id,
                "field": result.field_name,
                # The receipt names each row the store took and the revision it moved to, in the
                # client's own order, so the grid can repaint the cells it filled without a second
                # read and cannot mistake the source row for a written one.
                "cells": [
                    {"activity_id": cell.activity_id, "record_revision": cell.record_revision}
                    for cell in result.cells
                ],
                "target_activity_ids": list(result.target_activity_ids),
                "project_revision": result.project_revision,
                "contract_version": CONTRACT_VERSION,
            },
        )

    def _service_error(self, exc: ActivityFillDownError) -> tuple[int, dict[str, str], bytes]:
        return self._error(
            _status_for(exc.code),
            exc.code,
            _message_key(exc.code),
            {"detail": _jsonable(exc.detail)} if exc.detail else None,
        )

    def _record_refusal_audit(
        self, exc: ActivityFillDownError, *, scope: BackendScope, session: Any
    ) -> None:
        """Every refusal that could look like an attempt gets a security trail.

        Request-shape refusals (400) and the column refusal (422) get none, exactly as the dissolve
        family gives none: they say the request was wrong, not that the data stopped a write. What
        does get a trail is a row that moved since it was read, a checkout somebody else holds, and -
        the one place this family and ``dissolve_routes.py:419-426`` part ways - a row that is not in
        the table at all. A fill names N rows the client says it just read, so an id that does not
        exist means either a stale grid or somebody enumerating ids, and only the latter is worth a
        record.
        """

        status = _status_for(exc.code)
        if status in (400, 422):
            return
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="activity.fill_down.refused",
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
        return FillDownHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


def _parse_fill_down(path: str) -> str | None:
    """``/api/projects/<id>/p6/fill-down`` → the project id, and nothing beside it.

    The exact shape and nothing else: five segments, the command is the last one, and the project
    id is taken from the position the lifecycle router takes it from. A tail beyond the command
    belongs to no route this family owns, so it falls through rather than being answered here.
    """

    segments = [segment for segment in urlsplit(path).path.split("/") if segment]
    if len(segments) != 5:
        return None
    if segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != FILL_DOWN_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id


def _status_for(code: str) -> int:
    return FILL_DOWN_ERROR_STATUS.get(code, 409)


def _message_key(code: str) -> str:
    # Same convention as ``dissolve_routes._message_key``: a family code carries the family's own
    # prefix, so the client can route on ``error.fill_down.*`` the way it routes on
    # ``error.dissolve.*`` (measured in docs/workspace/evidence/dissolve-v26-2026-12-31, scenario 04).
    if code.startswith("P6_ACTIVITY_FILL_DOWN_"):
        return "error.fill_down." + code[len("P6_ACTIVITY_FILL_DOWN_"):].lower()
    if code.startswith("P6_"):
        return "error.p6." + code[len("P6_"):].lower()
    return "error.fill_down.refused"


def _jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    if not body:
        return {}, None
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, FillDownHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, FillDownHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    return payload, None


def build_fill_down_routes(
    *,
    activity_api: P6ActivityMasterAPI | None,
    activity_repository: ActivityMasterRepository | None,
    transaction_manager: TransactionManager | None,
    lifecycle_api: Any,
    administration_api: MutationGate | None = None,
    authorization_policy: RoleBasedAuthorizationPolicy | None = None,
    audit_recorder: AuditRecorder | None = None,
    clock: Any | None = None,
) -> FillDownHttpRoutes | None:
    """
    Build the fill down route family, or ``None`` when it cannot run atomically.

    All four parts are required. Without the master API the write would bypass the door Activity
    Details uses; without the transaction boundary a collision on the fourth row would leave three
    rows filled and the receipt would claim a failure. Both cases are worse than no route, so the
    family is not mounted and the command is not offered.

    The connection check refuses only a *proven* mismatch, as ``build_dissolve_routes`` does at
    ``dissolve_routes.py:606-609``: the read, the N writes and the boundary must sit on one
    connection for the rollback to mean anything. Both runtimes hand the composition one request
    connection for all of them (``src/construction_pm/preview/runtime.py:675-676`` builds the boundary
    and the activity master on one connection and passes them to the composition at 3197 and 3203;
    ``src/construction_pm/deployment/production_runtime.py:2399`` and 2402 do the same), so the family
    mounts in each; a future composition that splits them is refused here instead of at the first
    half-filled column.
    """

    if (
        activity_api is None
        or activity_repository is None
        or transaction_manager is None
        or lifecycle_api is None
    ):
        return None
    held = getattr(activity_repository, "connection", None)
    boundary = getattr(transaction_manager, "connection", None)
    if held is not None and boundary is not None and held is not boundary:
        return None

    return FillDownHttpRoutes(
        fill_down_api=ActivityFillDownAPI(
            activity_api=activity_api,
            activity_repository=activity_repository,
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
    "FILL_DOWN_EDIT_BOX",
    "FILL_DOWN_ERROR_STATUS",
    "FILL_DOWN_NAMESPACE",
    "FILL_DOWN_ROUTE_SHAPE",
    "SESSION_COOKIE",
    "AuditRecorder",
    "FillDownHttpRoutes",
    "MutationGate",
    "SessionGateway",
    "build_fill_down_routes",
    "_parse_fill_down",
]
