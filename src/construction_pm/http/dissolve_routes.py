"""HTTP boundary for Edit > Dissolve (Help v26 K023, chord Alt-E then O).

Namespace: ``/api/projects/<id>/p6/activities/<activity>/dissolve`` — the path shape the
WSGI dispatcher actually hands a mounted family (:meth:`construction_pm.http.wsgi.
ProjectLifecycleWsgiApp._dispatch` passes the full request path) and the one the shell's
client half builds in ``apps/web/src/activity-dissolve.ts``.

| Method | Path | Meaning |
| --- | --- | --- |
| POST | ``/p6/activities/<activity>/dissolve`` | delete the activity, rejoin every predecessor to every successor |

What the surface answers, in Help terms: Dissolve "Deletes the selected activity … and joins
its predecessor … and successor activities with a finish to start … relationship"
(``docs/reference/help/engineering-v26/pages.txt:2920-2926``, chord at ``:2077`` and
``4779-4783``). The rejoin rule with its worked example is ``pages.txt:11283-11306``, the
enablement rule — "You cannot dissolve an activity unless it has a predecessor and
successor" — is ``pages.txt:11287-11288``, and "By default, any lag applied to relationships
with the dissolved activity is removed" (``pages.txt:11328-11331``) unless Help's own
``pages.txt:29500-29503`` line "Regain lag: When you dissolve an activity" sums the halves.
Those rules live
in :class:`construction_pm.activity_dissolve_api.ActivityDissolveAPI`; this file translates
one of them into a response and never re-implements one.

Permission basis: Dissolve *deletes* an activity, so the profile box that decides it is
"Delete Activities option" (G57530-01 p.72) — the same box that already decides
``DELETE /api/projects/<id>/p6/activities/<activity>``. :func:`construction_pm.
privilege_gates.route_privilege` carries that rule so an assigned profile answers before
the coarse role does, and the Engineering Module Access box is checked first, as every
other gated family in this composition does. Nothing here decides a scope on its own: the
tenant, project and actor are read out of the session behind ``cp_session``, and a request
with no session is refused before any activity row is looked at.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Mapping, Protocol
from urllib.parse import unquote, urlsplit

from ..activity_dissolve_api import (
    ActivityDissolveAPI,
    ActivityDissolveError,
    ActivityDissolveRequiresLinksError,
)
from ..application.authorization import (
    AuthorizationError,
    Permission,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from ..application.project_lifecycle import ProjectLifecycleError, SessionError
from ..backend_p0.models import BackendScope
from ..p6_activity_operations import ActivityOperationError
from ..privilege_gates import (
    ENGINEERING_MODULE,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    denial_detail,
    is_engineering_path,
    module_denial_detail,
    route_privilege,
)
from ..relationship_master_repository import RelationshipPersistenceError

SESSION_COOKIE = "cp_session"
DISSOLVE_CONTRACT_VERSION = "p6-activity-dissolve.v1"
DISSOLVE_SUFFIX = "dissolve"

# The refusal a caller can act on is never a 500: refresh, retry and pick-another-row are
# all client decisions, and the shell's contract names these codes by hand.
_NOT_FOUND = frozenset({"P6_ACTIVITY_NOT_FOUND"})
_FORBIDDEN = frozenset({"P6_WRITE_FORBIDDEN", "CROSS_SCOPE_ACCESS"})
_BAD_REQUEST = frozenset(
    {
        "REQUEST_BODY_INVALID",
        "P6_DISSOLVE_EXPECTED_REVISION_INVALID",
        "P6_DISSOLVE_RETAIN_LAG_INVALID",
        "IDEMPOTENCY_KEY_REQUIRED",
    }
)
# Everything else the engine raises is a state conflict on this project's data — the
# revision moved, the idempotency key was already spent, the delete is blocked by links the
# rejoin did not cover — so 409 with the engine's own code in the envelope.
_CONFLICT = 409
# Help's enablement rule is a conflict with the row's own state, not a malformed body: the
# activity exists and the request is well-formed, the links simply are not there.
# The engine's spelling of a lost compare-and-set against the name the shell's contract
# uses for it: one refusal, one code in the envelope.
_CODE_ALIASES = {"REVISION_CONFLICT": "P6_REVISION_CONFLICT"}
_MESSAGE_KEYS = {
    "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS": "error.dissolve.requires_links",
    "P6_ACTIVITY_NOT_FOUND": "error.activity.not_found",
    "P6_REVISION_CONFLICT": "error.revision.conflict",
    "P6_WRITE_FORBIDDEN": "error.authorization.denied",
    "P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES": "error.activity.delete_blocked_dependencies",
    "IDEMPOTENCY_KEY_REQUIRED": "error.idempotency_key.required",
    "IDEMPOTENCY_KEY_REUSED": "error.idempotency_key.reused",
    "IDEMPOTENCY_KEY_IN_PROGRESS": "error.idempotency_key.in_progress",
    "DUPLICATE_RELATIONSHIP": "error.relationship.duplicate",
    "RELATIONSHIP_CYCLE": "error.relationship.cycle",
    "ACTIVITY_NOT_FOUND_OR_SCOPE_MISMATCH": "error.activity.not_found",
}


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
    """The Dissolve command's door: one POST per activity, session-scoped, engine-backed."""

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
        return _parse_dissolve_path(path) is not None

    def handle(
        self,
        method: str,
        path: str,
        *,
        cookies: Mapping[str, str] | None = None,
        body: bytes = b"",
        headers: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes] | None:
        addressed = _parse_dissolve_path(path)
        if addressed is None:
            return None
        if (method or "").upper() != "POST":
            return self._method_not_allowed()
        project_id, activity_id = addressed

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
        expected_revision, error = _expected_revision(payload)
        if error is not None:
            return error
        retain_lag, error = _retain_lag(payload)
        if error is not None:
            return error
        idempotency_key = payload.get("idempotency_key")
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            self._record_audit(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                actor_user_id=session.user_id,
                action="activity.dissolve.refused",
                entity_kind="activity_dissolve",
                entity_id="IDEMPOTENCY_KEY_REQUIRED",
                detail={"activity_id": activity_id},
            )
            return self._error(
                400, "IDEMPOTENCY_KEY_REQUIRED", "error.idempotency_key.required"
            )

        try:
            result = self._dissolve_api.dissolve(
                scope,
                activity_id,
                auth_context=auth,
                idempotency_key=idempotency_key.strip(),
                expected_revision=expected_revision,
                retain_lag=retain_lag,
            )
        except (
            ActivityDissolveError,
            ActivityOperationError,
            RelationshipPersistenceError,
        ) as exc:
            code = _code_of(exc)
            self._record_refusal_audit(
                code=code, scope=scope, session=session, activity_id=activity_id
            )
            return self._service_error(code, str(exc))
        except AuthorizationError:
            self._record_audit(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                actor_user_id=session.user_id,
                action="activity.dissolve.denied",
                entity_kind="security",
                entity_id="P6_WRITE_FORBIDDEN",
                detail={"activity_id": activity_id},
            )
            return self._error(
                403, "P6_WRITE_FORBIDDEN", "error.authorization.denied"
            )
        except Exception:  # noqa: BLE001 - a crash is never a dissolved activity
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
                "retain_lag": retain_lag,
                "project_revision": result.project_revision,
            },
        )
        return self._json(
            200,
            {
                "kind": "activity_dissolve",
                "activity_id": result.activity_id,
                "created_relationships": list(result.created_relationships),
                "removed_relationships": list(result.removed_relationships),
                "project_revision": result.project_revision,
                "contract_version": DISSOLVE_CONTRACT_VERSION,
            },
        )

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
        body: bytes = b"",
    ) -> tuple[int, dict[str, str], bytes] | None:
        """The refusal this write deserves, or ``None`` when the profile permits it.

        Same precedence as every other gated family: the assigned profile decides before the
        coarse role, so a viewer whose profile carries "Delete Activities" can dissolve while
        a planner whose profile denies it is answered by ``PRIVILEGE_DENIED`` before any
        relationship row is touched.
        """

        route = route_privilege("POST", path, body, project_id=auth.project_id)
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
                action="privilege.denied" if profile_denied else "activity.dissolve.denied",
                entity_kind="security" if profile_denied else "activity_dissolve",
                entity_id=(
                    route.key
                    if profile_denied
                    else "P6_WRITE_FORBIDDEN"
                ),
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403,
                    PRIVILEGE_DENIED,
                    "error.privilege.denied",
                    dict(denial_detail(decision)),
                )
            return self._error(403, "P6_WRITE_FORBIDDEN", "error.authorization.denied")
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="activity.dissolve.denied",
            entity_kind="activity_dissolve",
            entity_id="P6_WRITE_FORBIDDEN",
        )
        return self._error(403, "P6_WRITE_FORBIDDEN", "error.authorization.denied")

    # -- helpers ----------------------------------------------------------
    def _service_error(
        self, code: str, detail_text: str
    ) -> tuple[int, dict[str, str], bytes]:
        status = _status_for(code)
        details: dict[str, object] = {}
        if status != 500 and detail_text:
            # The engine's sentence names the activity and the missing half; it is about
            # this request, so it travels as detail rather than being flattened away.
            details["reason"] = detail_text
        return self._error(status, code, _message_key(code), details or None)

    def _record_refusal_audit(
        self, *, code: str, scope: BackendScope, session: Any, activity_id: str
    ) -> None:
        """Every refusal that could look like an attempt gets a security trail."""

        if _status_for(code) < 409:
            return
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="activity.dissolve.refused",
            entity_kind="activity_dissolve",
            entity_id=code,
            detail={"activity_id": activity_id},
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
        entity_kind: str = "activity_dissolve",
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
            "contract_version": DISSOLVE_CONTRACT_VERSION,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return DissolveHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


# -- module helpers -------------------------------------------------------
def _parse_dissolve_path(path: str) -> tuple[str, str] | None:
    """``/api/projects/<id>/p6/activities/<activity>/dissolve`` → ``(project, activity)``.

    Exactly this shape and nothing beside it: the family must not shadow the lifecycle
    router's own ``/p6/activities[/<activity>]`` reads and writes, so a path without the
    trailing ``dissolve`` segment — or with anything after it — answers ``None`` and falls
    through unchanged. The ids come back unquoted because the client percent-encodes them
    (``activityDissolvePath``), so an activity named ``A 130/1`` is one wire segment and one
    store id.
    """

    segments = [segment for segment in urlsplit(path).path.split("/") if segment]
    if len(segments) != 7:
        return None
    if segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != "activities":
        return None
    if segments[6] != DISSOLVE_SUFFIX:
        return None
    project_id = unquote(segments[2])
    activity_id = unquote(segments[5])
    if not project_id or not activity_id:
        return None
    return project_id, activity_id


def _json_body(
    body: bytes,
) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    try:
        payload = json.loads(body.decode("utf-8") if body else "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, DissolveHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, DissolveHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    return payload, None


def _expected_revision(
    payload: Mapping[str, Any],
) -> tuple[int, tuple[int, dict[str, str], bytes] | None]:
    """The compare-and-set revision the shell read with the row, or a 400.

    Dissolve deletes the row it was handed, so an envelope that does not say which revision
    it looked at is a request to delete a row the caller may no longer be looking at. The
    dialog sends a JSON number; a hand-written body may send the digits as text.
    """

    value = payload.get("expected_revision")
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return 0, DissolveHttpRoutes._error(
            400,
            "P6_DISSOLVE_EXPECTED_REVISION_INVALID",
            "error.dissolve.expected_revision_invalid",
        )
    return value, None


def _retain_lag(
    payload: Mapping[str, Any],
) -> tuple[bool, tuple[int, dict[str, str], bytes] | None]:
    """Help's lag rule, printed "By default, any lag applied to relationships with the dissolved
    activity is removed" (pages.txt:11328-11331, 29500-29503), so off is the default.

    A real boolean only: the lag a rejoin carries is project data, so a truthy string or a
    1 must not silently switch the rule on, the way the cascade confirmation is guarded in
    ``p6_activity_operations``.
    """

    value = payload.get("retain_lag", False)
    if isinstance(value, bool):
        return value, None
    return False, DissolveHttpRoutes._error(
        400, "P6_DISSOLVE_RETAIN_LAG_INVALID", "error.dissolve.retain_lag_invalid"
    )


def _code_of(exc: BaseException) -> str:
    """The engine's own code, in the one spelling the contract names.

    ``P6_ACTIVITY_NOT_FOUND:A 130`` and ``P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES:{...}`` are
    one code each to the caller — the payload beside them is not a new contract — and the
    activity store spells a lost compare-and-set ``REVISION_CONFLICT`` where the shell's
    contract names ``P6_REVISION_CONFLICT``; both mean the same refusal, so the envelope
    carries the name the caller is written against.
    """

    code = str(getattr(exc, "code", "") or "").strip()
    if not code:
        # The two ValueError families carry their code as the message.
        code = str(exc).strip()
    if not code:
        return "P6_ACTIVITY_OPERATION_FAILED"
    code = code.split(":", 1)[0].strip()
    return _CODE_ALIASES.get(code, code)


def _status_for(code: str) -> int:
    if code in _FORBIDDEN:
        return 403
    if code in _NOT_FOUND:
        return 404
    if code in _BAD_REQUEST:
        return 400
    return _CONFLICT


def _message_key(code: str) -> str:
    known = _MESSAGE_KEYS.get(code)
    if known is not None:
        return known
    if code.startswith("P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES"):
        return "error.activity.delete_blocked_dependencies"
    return "error.dissolve." + code.lower()


def build_dissolve_routes(
    *,
    dissolve_api: ActivityDissolveAPI | None,
    sessions: Any | None,
    administration_api: Any | None = None,
    authorization_policy: Any | None = None,
    audit_recorder: Any | None = None,
    clock: Any | None = None,
) -> DissolveHttpRoutes | None:
    """Mount Dissolve, or not at all.

    A dissolve deletes an activity row and rewrites relationship rows on the project's own
    store, so the family needs the composed engine and the session boundary. Either one
    missing returns ``None``: the namespace then answers 404 through the lifecycle router,
    which is the honest answer, rather than a control that accepts a write it cannot make.
    """

    if dissolve_api is None or sessions is None:
        return None
    return DissolveHttpRoutes(
        dissolve_api=dissolve_api,
        sessions=sessions,
        administration_api=administration_api,
        authorization_policy=authorization_policy,
        audit_recorder=audit_recorder,
        clock=clock,
    )


__all__ = [
    "DISSOLVE_CONTRACT_VERSION",
    "SESSION_COOKIE",
    "AuditRecorder",
    "DissolveHttpRoutes",
    "MutationGate",
    "SessionGateway",
    "_parse_dissolve_path",
    "build_dissolve_routes",
]
