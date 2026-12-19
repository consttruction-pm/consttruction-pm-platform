r"""HTTP boundary for Tools ▸ Approvals ▸ Status Updates (PCT-001).

Namespace: ``/api/projects/<id>/p6/status-update[…]``.

| Method | Path | Meaning |
| --- | --- | --- |
| GET | ``/p6/status-update`` | the dialog's own vocabulary, filters, button rules and whether review is possible now |
| GET | ``/p6/status-update/catalogue`` | field, state, action and group labels for both locales |
| GET | ``/p6/status-update/cards`` | the Status Cards (``?state=`` ``?group_by=`` ``?search=`` ``?resource_id=`` ``?newest=``) |
| GET | ``/p6/status-update/projects`` | the Project List with its pending/held/rejected counts (``?search=``) |
| GET | ``/p6/status-update/<update id>`` | More…: submitted/held/rejected dates, activity codes, UDFs |
| GET | ``/p6/status-update/<update id>/reviewers`` | the Reviewers card: rule, assigned, required, already approved |
| GET | ``/p6/status-update/<update id>/discussion`` | the Discussion thread (``?show=all\|sent\|received`` ``?order=newest\|oldest``) |
| POST | ``/p6/status-update/submit`` | record a submitted update against one activity, touching nothing |
| POST | ``/p6/status-update/approve`` | Approve: "Applies the data from the selected status updates to the associated activities." |
| POST | ``/p6/status-update/reject`` | the Reject dialog: per-field reasons, comments, notify box |
| POST | ``/p6/status-update/hold`` | Hold (Pending view only) |
| POST | ``/p6/status-update/remove-hold`` | Remove Hold (Held view only) |
| POST | ``/p6/status-update/override`` | the Override dialog: retype the New column, stay awaiting approval |
| POST | ``/p6/status-update/<update id>/discussion`` | Discussion ▸ Post ``{"body": "…"}`` |
| POST | ``/p6/status-update/<update id>/email`` | Send Email on a card ``{"note": "…", "recipients": […]}`` |

Every write is batch-shaped because Ch.14's buttons act on "one or more status update cards":
the body carries ``update_ids`` and the answer carries one receipt per card, in the order the
dialog selected them. A refusal that belongs to one card (a state the action cannot take, a
reviewer who is not on the card) is that receipt's own error, so a partially-processable batch
never answers a single flat failure. ``auth_context`` is threaded into the service so Approve can
write through :class:`~construction_pm.p6_activity_progress_api.P6ActivityProgressAPI` with the
same permission check the Update Progress window uses.

Permission basis: Ch.11 says "If they have the appropriate OBS privileges, reviewers can process
those updates in P6 Professional" without naming one, so writes answer to
``project.add_edit_activities_except_relationships`` — the box Ch.11 prints for the activity write
Approve performs (printed "Page 29 of 31") — and reads need only the ordinary project read. The
choice is recorded in :mod:`construction_pm.status_update` rather than presented as a citation.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Protocol, Sequence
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
    module_denial_detail,
    route_privilege,
)
from ..status_update import (
    STATUS_UPDATE_CONTRACT_VERSION,
    StatusUpdateError,
    StatusUpdateService,
)

SESSION_COOKIE = "cp_session"
STATUS_UPDATE_NAMESPACE = "status-update"

#: The tails that name an action or a read rather than an update. A status-update id is
#: derived (``TDSU-`` plus the activity id), so no card can ever be addressed by one of these.
_RESERVED_TAILS = frozenset(
    {
        "catalogue",
        "cards",
        "projects",
        "submit",
        "approve",
        "reject",
        "hold",
        "remove-hold",
        "override",
    }
)

#: 400 — the request itself is malformed, whatever the register holds. The ``INVALID_`` family
#: is a prefix rule because each field validator names the field it was handed, and a body that is
#: not a JSON object answers with the platform-wide ``REQUEST_BODY_INVALID`` rather than a name of
#: this window's own.
_BAD_REQUEST = frozenset(
    {
        "EMPTY_DISCUSSION_ENTRY",
        "EMPTY_PROGRESS_CHANGE",
        "NO_CHANGES_SUBMITTED",
        "NO_REVIEWERS_ASSIGNED",
        "OVERRIDE_FIELD_NOT_IN_UPDATE",
        "UNKNOWN_ACTION",
        "UNKNOWN_PROGRESS_FIELD",
        "STATUS_UPDATE_FIELD_UNKNOWN",
        "STATUS_UPDATE_IDS_REQUIRED",
    }
)
#: 404 — something this project does not have.
_NOT_FOUND = frozenset(
    {
        "ACTIVITY_NOT_FOUND",
        "UNKNOWN_UPDATE",
    }
)
#: 403 — the caller is known but may not act as the card's reviewer.
_FORBIDDEN = frozenset(
    {
        "NOT_A_ASSIGNED_REVIEWER",
        # The progress write boundary refused the permission it re-asks.
        "PROGRESS_WRITE_FORBIDDEN",
    }
)
#: 409 — a well-formed request the project cannot honour in its present state. Every code here
#: is printed by Ch.11: the three Note conditions, the selected-cards rule, and the state the
#: card is actually in. ``ACTIVITY_WRITE_REFUSED`` is the platform's own answer to a store that
#: rejected the row (the activity moved since the card was submitted), which is likewise a
#: refusal of the project's present state rather than a malformed request.
_CONFLICT = frozenset(
    {
        "ALREADY_APPROVED_BY_REVIEWER",
        "OFFLINE_MODE",
        "PROJECT_CHECKED_OUT",
        "PROJECT_OPENED_EXCLUSIVELY",
        "STATE_NOT_ALLOWED",
        "NO_CARDS_SELECTED",
        "ACTIVITY_REVISION_STALE",
        "ACTIVITY_WRITE_REFUSED",
    }
)
#: 503 — the write the action promises has nowhere to go. An Approve that cannot reach the
#: activity master is a deployment gap, not a reviewer's mistake.
_UNAVAILABLE = frozenset({"PROGRESS_WRITE_UNAVAILABLE"})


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


class StatusUpdateHttpRoutes:
    """The window's surface: its five reads, its five actions, its thread and its email."""

    def __init__(
        self,
        *,
        service: StatusUpdateService,
        sessions: SessionGateway,
        administration_api: MutationGate | None = None,
        authorization_policy: RoleBasedAuthorizationPolicy | None = None,
        audit_recorder: AuditRecorder | None = None,
        clock: Any | None = None,
        project_name: Callable[[Any], str] | None = None,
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
        self._project_name = project_name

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
                verb=verb,
                tail=tail,
                body=body,
                scope=scope,
                session=session,
                auth=auth,
                query=split.query,
            )
        if verb != "GET":
            return self._method_not_allowed()
        if not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        try:
            return self._read(
                tail=tail, query=split.query, scope=scope, auth=auth, session=session
            )
        except StatusUpdateError as exc:
            return self._service_error(exc)

    # -- reads ------------------------------------------------------------
    def _read(
        self,
        *,
        tail: Sequence[str],
        query: str,
        scope: BackendScope,
        auth: Any,
        session: Any,
    ) -> tuple[int, dict[str, str], bytes]:
        try:
            if not tail:
                return self._respond(self._service.window(scope))
            if tail == ["catalogue"]:
                locale = _query_value(query, "locale") or "en"
                return self._respond(_catalogue_response(locale))
            if tail == ["cards"]:
                return self._respond(self._cards(query, scope))
            if tail == ["projects"]:
                return self._respond(
                    {
                        "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
                        "projects": self._service.project_list(
                            scope,
                            search=_query_value(query, "search") or "",
                            project_name=self._named(scope),
                        ),
                    }
                )
            if len(tail) == 1 and tail[0] not in _RESERVED_TAILS:
                return self._respond(
                    self._service.details(scope, unquote(tail[0]), auth_context=auth)
                )
            if len(tail) == 2 and tail[1] in {"reviewers", "discussion"}:
                update_id = unquote(tail[0])
                if tail[1] == "reviewers":
                    return self._respond(self._service.reviewers(scope, update_id))
                return self._respond(
                    self._service.discussions(
                        scope,
                        update_id,
                        # Ch.11's thread splits into "only those you sent" and "only those received",
                        # and the "you" is the signed-in reviewer: the browser is never told a user id,
                        # so the session is the only honest source for it. An explicit ?viewer= still
                        # wins, because the choice only relabels which half of the same authorized
                        # thread is printed — it cannot read a card the caller may not already read.
                        viewer=_query_value(query, "viewer") or str(session.user_id or ""),
                        show=_query_value(query, "show") or "all",
                        order=_query_value(query, "order") or "oldest",
                    )
                )
        except StatusUpdateError as exc:
            return self._service_error(exc)
        return self._method_not_allowed()

    def _cards(self, query: str, scope: BackendScope) -> dict[str, Any]:
        raw_state = _query_value(query, "state")
        group_by = _query_value(query, "group_by") or "project"
        newest = (_query_value(query, "newest") or "yes").strip().lower()
        return self._service.list_updates(
            scope,
            state=None if raw_state in (None, "") else raw_state,
            group_by=group_by,
            search=_query_value(query, "search") or "",
            resource_id=_query_value(query, "resource_id"),
            newest_first=newest not in {"0", "false", "no"},
        )

    # -- writes -----------------------------------------------------------
    def _write(
        self,
        *,
        verb: str,
        tail: Sequence[str],
        body: bytes,
        scope: BackendScope,
        session: Any,
        auth: Any,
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
            status, result = self._dispatch(
                action=action,
                payload=payload,
                scope=scope,
                session=session,
                auth=auth,
                tail=tail,
            )
        except StatusUpdateError as exc:
            self._record_refusal(exc, action=action, scope=scope, session=session)
            return self._service_error(exc)
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action=f"status_update.{action}",
            entity_id=_result_identification(action=action, result=result),
            detail=_audit_detail(action=action, result=result),
        )
        return self._respond(result, status=status)

    def _dispatch(
        self,
        *,
        action: str,
        payload: Mapping[str, Any],
        scope: BackendScope,
        session: Any,
        auth: Any,
        tail: Sequence[str],
    ) -> tuple[int, dict[str, Any]]:
        # The reviewer is whoever the session belongs to. Nothing in the body can name another
        # reviewer: Ch.11's card lists the assigned reviewers, so acting as somebody else would
        # be a different capability, not this one.
        reviewer = str(session.user_id or "")
        if action == "submit":
            return 201, self._service.submit(
                scope,
                activity_id=_text(payload, "activity_id"),
                expected_revision=_revision(payload),
                changes=_changes(payload),
                proposed=_payload_or_none(payload, "proposed"),
                update_id=_text(payload, "update_id"),
                reviewer_ids=_strings(payload.get("reviewer_ids")),
                required_reviewer_ids=_strings(payload.get("required_reviewer_ids")),
                approval_rule=_text(payload, "approval_rule") or "any",
                submitted_user=_text(payload, "submitted_user") or reviewer,
            )
        if action in {"approve", "hold", "remove_hold"}:
            ids = _update_ids(payload)
            if action == "approve":
                return 200, self._service.approve(
                    scope, ids, auth_context=auth, reviewer=reviewer
                )
            if action == "hold":
                return 200, self._service.hold(
                    scope, ids, auth_context=auth, reviewer=reviewer,
                    reason=_text(payload, "reason"),
                )
            return 200, self._service.remove_hold(
                scope, ids, auth_context=auth, reviewer=reviewer
            )
        if action == "reject":
            return 200, self._service.reject(
                scope,
                _update_ids(payload),
                auth_context=auth,
                reviewer=reviewer,
                comments=_text(payload, "comments"),
                reasons=_reasons(payload),
                notify=_flag(payload, "notify"),
            )
        if action == "override":
            return 200, self._service.override(
                scope,
                _update_ids(payload),
                auth_context=auth,
                reviewer=reviewer,
                values=_override_values(payload),
                notify=_flag(payload, "notify"),
            )
        if action == "post_discussion":
            return 201, self._service.post_discussion(
                scope,
                unquote(str(tail[0])),
                author=reviewer,
                body=_text(payload, "body"),
                entry_id=_text(payload, "entry_id"),
            )
        # send_email: the request is recorded against the card; no transport is claimed.
        return 200, self._service.send_email(
            scope,
            unquote(str(tail[0])),
            sender=reviewer,
            note=_text(payload, "note"),
            recipients=_strings(payload.get("recipients")),
        )

    # -- gates ------------------------------------------------------------
    def _check_module_gate(
        self, *, session: Any, path: str
    ) -> tuple[int, dict[str, str], bytes] | None:
        if self._administration_api is None:
            return None
        decision = self._administration_api.module_gate(
            user_id=session.user_id, tenant_id=session.tenant_id, roles=session.roles
        )
        if decision is None or decision.allowed:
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
        """The refusal this write deserves, or ``None`` when the profile permits it.

        Same precedence as every other gated family: an assigned profile decides before the
        coarse role, so a profile holding "Add/Edit Activities Except Relationships" reaches the
        service and a profile without it is answered by ``PRIVILEGE_DENIED``.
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
                action="privilege.denied" if profile_denied else "status_update.denied",
                entity_kind="security" if profile_denied else "status_update",
                entity_id=route.key if profile_denied else "STATUS_UPDATE_WRITE_NOT_AUTHORIZED",
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            return self._error(
                403,
                "STATUS_UPDATE_WRITE_NOT_AUTHORIZED",
                "error.status_update.write_not_authorized",
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="status_update.denied",
            entity_id="STATUS_UPDATE_WRITE_NOT_AUTHORIZED",
        )
        return self._error(
            403,
            "STATUS_UPDATE_WRITE_NOT_AUTHORIZED",
            "error.status_update.write_not_authorized",
        )

    # -- helpers ----------------------------------------------------------
    def _named(self, scope: BackendScope) -> str:
        if self._project_name is None:
            return ""
        try:
            return str(self._project_name(scope) or "")
        except Exception:  # noqa: BLE001 - a name is decoration on the Project List row
            return ""

    def _service_error(self, exc: StatusUpdateError) -> tuple[int, dict[str, str], bytes]:
        return self._error(
            _status_for(exc.code), exc.code, _message_key(exc.code), exc.detail or None
        )

    def _record_refusal(
        self, exc: StatusUpdateError, *, action: str, scope: BackendScope, session: Any
    ) -> None:
        """A refused action after the profile allowed it is worth a security trail."""

        if _status_for(exc.code) < 409:
            return
        self._record_audit(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=session.user_id,
            action="status_update.refused",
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
        entity_kind: str = "status_update",
        detail: dict[str, object] | None = None,
        **kwargs: Any,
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
        return StatusUpdateHttpRoutes._json(status, payload)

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
            "contract_version": STATUS_UPDATE_CONTRACT_VERSION,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return StatusUpdateHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


# --------------------------------------------------------------------------- request shape


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/status-update[…]`` → ``(project id, tail)``."""

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != STATUS_UPDATE_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


_WRITE_ACTIONS = {
    "submit": "submit",
    "approve": "approve",
    "reject": "reject",
    "hold": "hold",
    "remove-hold": "remove_hold",
    "override": "override",
}


def _action_for(*, verb: str, tail: Sequence[str]) -> str | None:
    """Which service call this request path asks for, or ``None`` for no such route."""

    if verb != "POST" or not tail:
        return None
    if len(tail) == 1:
        return _WRITE_ACTIONS.get(tail[0])
    if len(tail) == 2 and tail[1] == "discussion":
        return "post_discussion"
    if len(tail) == 2 and tail[1] == "email":
        return "send_email"
    return None


def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
    if body is None or body == b"":
        return {}, None
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, StatusUpdateHttpRoutes._error(
            400, "REQUEST_BODY_INVALID", "error.request.invalid"
        )
    if not isinstance(payload, dict):
        return None, StatusUpdateHttpRoutes._error(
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
        return value.strip()
    return "" if value is None else str(value).strip()


def _flag(payload: Mapping[str, Any], key: str) -> bool:
    value = payload.get(key)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _payload_or_none(payload: Mapping[str, Any], key: str) -> Mapping[str, Any] | None:
    value = payload.get(key)
    return value if isinstance(value, Mapping) else None


def _update_ids(payload: Mapping[str, Any]) -> list[str]:
    """The selected cards, in the order the dialog holds them."""

    raw = payload.get("update_ids")
    if raw is None:
        single = payload.get("update_id")
        raw = [single] if single not in (None, "") else []
    if isinstance(raw, (str, bytes)) or not isinstance(raw, (list, tuple)):
        raise StatusUpdateError("STATUS_UPDATE_IDS_REQUIRED", {"update_ids": _jsonable(raw)})
    return [str(item).strip() for item in raw if str(item).strip()]


def _strings(value: Any) -> list[str]:
    if value in (None, ""):
        return []
    if isinstance(value, (str, bytes)):
        return [str(value).strip()]
    if not isinstance(value, (list, tuple)):
        raise StatusUpdateError("STATUS_UPDATE_IDS_REQUIRED", {"field": _jsonable(value)})
    return [str(item).strip() for item in value if str(item).strip()]


def _revision(payload: Mapping[str, Any]) -> int:
    raw = payload.get("expected_revision")
    try:
        return int(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise StatusUpdateError(
            "INVALID_EXPECTED_REVISION", {"expected_revision": _jsonable(raw)}
        ) from None


def _changes(payload: Mapping[str, Any]) -> Sequence[Mapping[str, Any]] | None:
    raw = payload.get("changes")
    if raw is None:
        return None
    if isinstance(raw, (str, bytes)) or not isinstance(raw, (list, tuple)):
        raise StatusUpdateError("STATUS_UPDATE_FIELD_UNKNOWN", {"changes": _jsonable(raw)})
    rows: list[Mapping[str, Any]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            raise StatusUpdateError("STATUS_UPDATE_FIELD_UNKNOWN", {"change": _jsonable(item)})
        rows.append(dict(item))
    return rows


def _reasons(payload: Mapping[str, Any]) -> Mapping[str, str]:
    raw = payload.get("reasons")
    if raw in (None, ""):
        return {}
    if not isinstance(raw, Mapping):
        raise StatusUpdateError("STATUS_UPDATE_FIELD_UNKNOWN", {"reasons": _jsonable(raw)})
    return {str(key): str(value) for key, value in raw.items()}


def _override_values(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    """Both shapes the dialog can send: one card's field map, or a per-card map of them."""

    raw = payload.get("values")
    if raw in (None, ""):
        return {}
    if not isinstance(raw, Mapping):
        raise StatusUpdateError("INVALID_OVERRIDE_VALUES", {"values": _jsonable(raw)})
    out: dict[str, Any] = {}
    for key, value in raw.items():
        out[str(key)] = dict(value) if isinstance(value, Mapping) else value
    return out


def _jsonable(value: Any) -> object:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return str(value)


# --------------------------------------------------------------------------- responses


def _catalogue_response(locale: str) -> dict[str, Any]:
    from ..status_update import catalogue

    payload = catalogue(locale=locale)
    payload["contract_version"] = STATUS_UPDATE_CONTRACT_VERSION
    return payload


def _status_for(code: str) -> int:
    if code in _UNAVAILABLE:
        return 503
    if code == "AUTHENTICATION_REQUIRED":
        return 401
    if code in _FORBIDDEN:
        return 403
    if code in _NOT_FOUND:
        return 404
    if code in _CONFLICT:
        return 409
    if code.startswith("INVALID_") or code in _BAD_REQUEST:
        return 400
    return 400


def _message_key(code: str) -> str:
    """One key per refusal, so the client can label it without holding this table."""

    if code.startswith("STATUS_UPDATE_"):
        return "error.status_update." + code[len("STATUS_UPDATE_"):].lower()
    if code in _KNOWN_MESSAGE_CODES or code.startswith("INVALID_"):
        return "error.status_update." + code.lower()
    return "error.request.invalid"


#: The service's own vocabulary, which reaches the boundary unchanged because the rule behind
#: each one is Ch.11's, not this module's.
_KNOWN_MESSAGE_CODES = frozenset(
    {
        "ACTIVITY_NOT_FOUND",
        "ACTIVITY_REVISION_STALE",
        "ACTIVITY_WRITE_REFUSED",
        "ALREADY_APPROVED_BY_REVIEWER",
        "AUTHENTICATION_REQUIRED",
        "EMPTY_DISCUSSION_ENTRY",
        "EMPTY_PROGRESS_CHANGE",
        "NO_CARDS_SELECTED",
        "NO_CHANGES_SUBMITTED",
        "NO_REVIEWERS_ASSIGNED",
        "NOT_A_ASSIGNED_REVIEWER",
        "OFFLINE_MODE",
        "OVERRIDE_FIELD_NOT_IN_UPDATE",
        "PROJECT_CHECKED_OUT",
        "PROJECT_OPENED_EXCLUSIVELY",
        "PROGRESS_WRITE_FORBIDDEN",
        "PROGRESS_WRITE_UNAVAILABLE",
        "STATE_NOT_ALLOWED",
        "UNKNOWN_ACTION",
        "UNKNOWN_PROGRESS_FIELD",
        "UNKNOWN_UPDATE",
    }
)


def _result_identification(*, action: str, result: Mapping[str, Any]) -> str | None:
    """The card an audit row has to name, without inventing an id the service never returned."""

    if action == "submit":
        update = result.get("update")
        if isinstance(update, Mapping):
            value = update.get("update_id")
            return value if isinstance(value, str) else None
        return None
    if action in {"post_discussion"}:
        entry = result.get("entry")
        if isinstance(entry, Mapping):
            value = entry.get("entry_id")
            return value if isinstance(value, str) else None
    if action == "send_email":
        return str(result.get("update_id") or "") or None
    return None


def _audit_detail(*, action: str, result: Mapping[str, Any]) -> dict[str, object] | None:
    detail: dict[str, object] = {"action": action}
    for key in ("result", "applied", "total"):
        if key in result:
            detail[key] = _jsonable(result[key])
    receipts = result.get("receipts")
    if isinstance(receipts, list):
        # Only the identity of each processed card, never its proposed values: those already
        # live in the register, and an audit row is not a second copy of the change set.
        detail["update_ids"] = [
            str(row.get("update_id")) for row in receipts if isinstance(row, Mapping)
        ]
    return detail


__all__ = [
    "SESSION_COOKIE",
    "STATUS_UPDATE_CONTRACT_VERSION",
    "STATUS_UPDATE_NAMESPACE",
    "AuditRecorder",
    "MutationGate",
    "SessionGateway",
    "StatusUpdateHttpRoutes",
    "_parse_scope",
]
