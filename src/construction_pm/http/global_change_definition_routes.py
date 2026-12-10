"""HTTP boundary for the saved Global Change specifications (UTIL-001's missing half).

Namespace: ``/api/projects/<id>/p6/global-change-definitions[…]``.

| Method | Path | Meaning | Help |
| --- | --- | --- | --- |
| GET | ``/p6/global-change-definitions`` | the specifications this user may open | Ch.11 p.16 (chunk 439) |
| GET | ``/p6/global-change-definitions/catalogue`` | fields, operators, enum values, limits the dialog may offer | Ch.11 pp.17-22 (chunks 440-444) |
| POST | ``/p6/global-change-definitions`` | save a new specification | "Click New … Type a name" (chunk 439) |
| GET | ``/p6/global-change-definitions/<definition-id>`` | open one specification | Ch.14 (chunk 602) |
| PUT | ``/p6/global-change-definitions/<definition-id>`` | replace it, at the revision it was opened at | "Edit a statement" (chunk 441) |
| POST | ``/p6/global-change-definitions/<definition-id>/copy`` | a second name for the same statements | "Copy/paste a specification" (chunk 443) |
| POST | ``/p6/global-change-definitions/<definition-id>/availability`` | the Available To box | Ch.14 (chunks 602, 621) |
| POST | ``/p6/global-change-definitions/<definition-id>/run-plan`` | the ordered v1 preview/apply requests this specification expands to | "Rearrange … run in the order they are presented" (chunk 442) |
| POST | ``/p6/global-change-definitions/<definition-id>/run-record`` | report what a drive of that plan did, so the specification and its runs stay associated | Ch.14 (chunk 621) |
| DELETE | ``/p6/global-change-definitions/<definition-id>`` | delete it | "Delete a specification" (chunk 443) |

Contract: ``p6-global-change-definitions.v1`` (see
:mod:`construction_pm.global_change_definition`). This module is transport, session
resolution and authorization only. Validation, visibility, ownership and the revision
guard live in :mod:`construction_pm.global_change_definition_api` and the store behind
it, and *evaluation* lives in :mod:`construction_pm.global_change_api` -- reached
through the v1 ``/p6/global-changes`` routes, never from here.

What this boundary deliberately does not offer:

* **No apply.** A run-plan response tells the caller which ``/p6/global-changes/preview``
  and ``/p6/global-changes`` requests to make, in order, with which idempotency keys.
  Those two routes already own token state, revision checks, the per-record re-read
  and the run register; duplicating the sequence here would create a second apply path
  with weaker guarantees. So the specification register cannot change a single activity
  row -- by construction, not by permission.
* **No export/import.** Ch.11 does describe exporting a specification to a file and
  importing it (chunks 443-444), but the exchange format P6 uses is its own ASCII
  file, which CUBI has no evidence of parsing. Shipping a JSON exporter and calling the
  Help's feature delivered would be exactly the substitution the audit forbids; the
  route is absent and the gap register says so.
* **No statement-level endpoint.** Statements are ordered *by position in the
  document*, because chunk 442 makes run order the dialog order; so a reorder is a PUT
  with a reordered list rather than a move verb. One write, one guard, no way to send a
  half-moved list.

Permission basis: Administration Guide G57530-01 Chapter 8, committed inside
G57535-02 Ch.12. "Run Global Change option … enable users to run Global Change to
update activity detail information" (chunk 491, already ``project.run_global_change``)
owns this register's writes, because a specification does nothing but wait to be run.
"Edit Global Change Definitions option … create, modify, and remove Global Change
specifications **available to all users**" (chunk 482, ``global.edit_global_change_definitions``)
owns the one thing that makes a specification everybody's business: the ``/availability``
path. Both boxes are in the committed matrix by name, and neither is invented here.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Protocol
from urllib.parse import unquote, urlsplit

from ..application.authorization import (
    PLATFORM_OWNER_ROLE,
    Permission,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from ..application.project_lifecycle import ProjectLifecycleError, SessionError
from ..global_change_api import GlobalChangeError
from ..global_change_definition import DEFINITIONS_CONTRACT_VERSION
from ..global_change_definition_api import GlobalChangeDefinitionService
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
GLOBAL_CHANGE_DEFINITION_NAMESPACE = "global-change-definitions"
_ROUTE_ROOT = "/api/projects/"
_LIST_LIMIT_MAX = 200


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


class GlobalChangeDefinitionHttpRoutes:
    """The specification register for one tenant, reached through one project."""

    def __init__(
        self,
        *,
        service: GlobalChangeDefinitionService,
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
        write = verb in {"POST", "PUT", "PATCH", "DELETE"}
        try:
            context = self._sessions.open_project(session_id, project_id, now=now).context
        except (ProjectLifecycleError, SessionError):
            # An unknown project, an expired session or no membership: the register
            # is reached through a project, so it says nothing about one the caller
            # cannot open.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")
        auth = context.authorization_context(session.roles)
        if auth.tenant_id != context.tenant_id or auth.project_id != context.project_id:
            return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")

        if write:
            denial = self._write_denial(verb=verb, path=path, auth=auth, session=session, body=body)
            if denial is not None:
                return denial
        elif not self._authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
            # Reads are outside the privilege matrix (pp. 61-73 list commands), so
            # the role policy is the whole answer -- and the register still filters
            # every row to what this user may see.
            return self._error(403, "AUTHORIZATION_DENIED", "error.authorization.denied")

        return self._route(verb=verb, tail=tail, query=split.query, body=body, auth=auth, session=session)

    def _route(
        self,
        *,
        verb: str,
        tail: list[str],
        query: str,
        body: bytes,
        auth: Any,
        session: Any,
    ) -> tuple[int, dict[str, str], bytes]:
        if not tail:
            if verb == "GET":
                return self._list(auth=auth, session=session, query=query)
            if verb == "POST":
                return self._create(auth=auth, session=session, body=body)
            return self._method_not_allowed()
        if tail == ["catalogue"]:
            if verb != "GET":
                return self._method_not_allowed()
            return self._json(200, self._service.catalogue())

        definition_id = tail[0]
        if len(tail) == 1:
            if verb == "GET":
                return self._open(auth=auth, session=session, definition_id=definition_id)
            if verb == "PUT":
                return self._update(
                    auth=auth, session=session, definition_id=definition_id, body=body
                )
            if verb == "DELETE":
                return self._delete(
                    auth=auth,
                    session=session,
                    definition_id=definition_id,
                    body=body,
                    query=query,
                )
            # A specification is not a collection you POST onto; a new revision of it
            # is the whole document, so POST on an id has nothing to mean.
            return self._method_not_allowed()
        if len(tail) == 2:
            action = tail[1]
            if action == "copy" and verb == "POST":
                return self._copy(auth=auth, session=session, definition_id=definition_id, body=body)
            if action == "availability" and verb == "POST":
                return self._availability(
                    auth=auth, session=session, definition_id=definition_id, body=body
                )
            if action == "run-plan" and verb == "POST":
                return self._run_plan(
                    auth=auth, session=session, definition_id=definition_id, body=body
                )
            if action == "run-record" and verb == "POST":
                return self._run_record(
                    auth=auth, session=session, definition_id=definition_id, body=body
                )
            return self._method_not_allowed()
        return self._method_not_allowed()

    # -- handlers ---------------------------------------------------------
    def _list(self, *, auth: Any, session: Any, query: str) -> tuple[int, dict[str, str], bytes]:
        limit_response, limit = self._limit(query, default=50)
        if limit_response is not None:
            return limit_response
        try:
            result = self._service.list_definitions(
                tenant_id=auth.tenant_id,
                actor_id=session.user_id,
                project_id=auth.project_id,
                limit=limit,
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _create(self, *, auth: Any, session: Any, body: bytes) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._document(body, "global_change_definition_document")
        if error is not None:
            return error
        try:
            result = self._service.save_definition(
                tenant_id=auth.tenant_id,
                actor_id=session.user_id,
                project_id=auth.project_id,
                # The envelope keys belong to this boundary, not to the document:
                # ``revision`` says which row the caller was looking at and ``kind``
                # says which request this is, and neither is a field of a saved
                # specification. Handing them down would make the validator's unknown-
                # field rule refuse a request this route itself defined.
                document=_without_envelope(payload),
                all_users_allowed=self._all_users_gate(auth),
            )
        except GlobalChangeError as exc:
            self._record_audit(
                tenant_id=auth.tenant_id,
                project_id=auth.project_id,
                actor_user_id=session.user_id,
                action="global_change.definition.rejected",
                entity_id=exc.code,
                detail={"route": "create"},
            )
            return self._service_error(exc)
        return self._json(201, result)

    def _open(self, *, auth: Any, session: Any, definition_id: str) -> tuple[int, dict[str, str], bytes]:
        try:
            result = self._service.open_definition(
                tenant_id=auth.tenant_id,
                actor_id=session.user_id,
                definition_id=definition_id,
                project_id=auth.project_id,
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _update(
        self, *, auth: Any, session: Any, definition_id: str, body: bytes
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._document(body, "global_change_definition_document")
        if error is not None:
            return error
        declared = payload.get("definition_id")
        if declared is not None and str(declared) != definition_id:
            # The path is authoritative; a body that disagrees is a stale tab.
            return self._error(
                400,
                "GLOBAL_CHANGE_DEFINITION_ID_MISMATCH",
                "error.global_change_definition.id_mismatch",
            )
        revision, error = self._revision_field(payload)
        if error is not None:
            return error
        document = _without_envelope(payload)
        try:
            result = self._service.update_definition(
                tenant_id=auth.tenant_id,
                actor_id=session.user_id,
                definition_id=definition_id,
                project_id=auth.project_id,
                document=document,
                expected_revision=revision,
                all_users_allowed=self._all_users_gate(auth),
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _copy(
        self, *, auth: Any, session: Any, definition_id: str, body: bytes
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._document(body, "global_change_definition_copy")
        if error is not None:
            return error
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip():
            return self._error(
                400,
                "GLOBAL_CHANGE_DEFINITION_NAME_REQUIRED",
                "error.global_change_definition.name_required",
                {"field": "name"},
            )
        try:
            result = self._service.copy_definition(
                tenant_id=auth.tenant_id,
                actor_id=session.user_id,
                definition_id=definition_id,
                project_id=auth.project_id,
                name=name,
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        return self._json(201, result)

    def _availability(
        self, *, auth: Any, session: Any, definition_id: str, body: bytes
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._document(body, "global_change_definition_availability")
        if error is not None:
            return error
        revision, error = self._revision_field(payload)
        if error is not None:
            return error
        shared_with = payload.get("shared_with")
        try:
            result = self._service.set_availability(
                tenant_id=auth.tenant_id,
                actor_id=session.user_id,
                definition_id=definition_id,
                project_id=auth.project_id,
                available_to=payload.get("available_to"),
                shared_with=None if shared_with is None else str(shared_with),
                expected_revision=revision,
                all_users_allowed=self._all_users_gate(auth),
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        return self._json(200, result)

    def _run_plan(
        self, *, auth: Any, session: Any, definition_id: str, body: bytes
    ) -> tuple[int, dict[str, str], bytes]:
        payload, error = self._document(body, "global_change_definition_run_plan")
        if error is not None:
            return error
        revision, error = self._revision_field(payload)
        if error is not None:
            return error
        preview_limit = payload.get("preview_limit")
        if preview_limit is None:
            preview_limit = 100
        if isinstance(preview_limit, bool) or not isinstance(preview_limit, int) or preview_limit < 1:
            return self._error(
                400, "GLOBAL_CHANGE_VALUE_INVALID", "error.global_change.value_invalid", {"field": "preview_limit"}
            )
        try:
            result = self._service.run_plan(
                tenant_id=auth.tenant_id,
                actor_id=session.user_id,
                definition_id=definition_id,
                project_id=auth.project_id,
                expected_revision=revision,
                preview_limit=min(preview_limit, 100),
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="global_change.definition.plan_issued",
            entity_id=str(result.get("plan_id")),
            detail={
                "definition_id": definition_id,
                "statement_count": len(result.get("statements") or []),
                "project_revision": revision,
            },
        )
        return self._json(200, result)

    def _run_record(
        self, *, auth: Any, session: Any, definition_id: str, body: bytes
    ) -> tuple[int, dict[str, str], bytes]:
        """Report the outcome of a drive, so History can answer "runs of *this*
        specification" without a second source of record.

        Chunk 621's "Multiple instances of global change specifications are not stored"
        is why the register grows no receipt table: ``global_change_run`` and its entry
        rows already hold the per-statement truth. What this route adds is only the link
        the v1 register cannot make on its own -- the runs a *saved* specification
        produced -- and it is written to the central audit, best-effort, exactly like the
        plan issue above.

        The report is the caller's, and it is treated as a claim rather than as fact:
        an item this route cannot recognise is counted as failed, never as applied.
        """

        payload, error = self._document(body, "global_change_definition_run_record")
        if error is not None:
            return error
        plan_id = payload.get("plan_id")
        statement_count = payload.get("statement_count")
        if statement_count is not None and (
            isinstance(statement_count, bool) or not isinstance(statement_count, int)
        ):
            return self._error(
                400,
                "GLOBAL_CHANGE_VALUE_INVALID",
                "error.global_change.value_invalid",
                {"field": "statement_count"},
            )
        try:
            result = self._service.record_run(
                tenant_id=auth.tenant_id,
                actor_id=session.user_id,
                definition_id=definition_id,
                project_id=auth.project_id,
                plan_id="" if plan_id is None else str(plan_id),
                results=payload.get("results"),
                statement_count=statement_count,
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        return self._json(201, result)

    def _delete(
        self,
        *,
        auth: Any,
        session: Any,
        definition_id: str,
        body: bytes,
        query: str,
    ) -> tuple[int, dict[str, str], bytes]:
        revision: int | None = None
        if body:
            payload, error = self._json_body(body)
            if error is not None:
                return error
            assert payload is not None
            revision, error = self._revision_field(payload)
            if error is not None:
                return error
        else:
            raw = _query_value(query, "revision")
            if raw is not None:
                try:
                    revision = int(raw)
                except ValueError:
                    return self._error(
                        400,
                        "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED",
                        "error.global_change_definition.revision_required",
                    )
        if revision is None:
            # A blind delete would destroy the specification another tab just saved;
            # the revision the window read is the guard, so it is required.
            return self._error(
                400,
                "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED",
                "error.global_change_definition.revision_required",
            )
        try:
            result = self._service.delete_definition(
                tenant_id=auth.tenant_id,
                actor_id=session.user_id,
                definition_id=definition_id,
                project_id=auth.project_id,
                expected_revision=revision,
                all_users_allowed=self._all_users_gate(auth),
            )
        except GlobalChangeError as exc:
            return self._service_error(exc)
        return self._json(200, result)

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

    def _all_users_gate(self, auth: Any) -> Callable[[], bool] | None:
        """The register's own answer for the *all-users* audience, or ``None``.

        Two deployments, one rule. When an administration API is wired, the profile
        matrix has already answered for this request: :func:`route_privilege` sends a
        document that reaches everybody (and every ``/availability`` call) to
        ``global.edit_global_change_definitions``, and a denial there never reaches the
        service. Handing the service a second opinion would then be a *different*
        opinion — the coarse role instead of the profile — so the matrix is left to
        decide alone.

        When no matrix is wired, project write is not a claim about other people's
        register: a planner could otherwise publish a specification to every account in
        the tenant. There the answer is fail-closed, with the one exception the
        authorization model already makes everywhere else — the platform owner, who is
        unrestricted by construction rather than by grant.
        """

        if self._administration_api is not None:
            return None
        roles = frozenset(getattr(auth, "roles", ()) or ())
        return lambda: PLATFORM_OWNER_ROLE in roles

    def _write_denial(
        self, *, verb: str, path: str, auth: Any, session: Any, body: bytes = b""
    ) -> tuple[int, dict[str, str], bytes] | None:
        """The refusal this write deserves, or ``None`` when it may proceed.

        Chapter 8's precedence decides first, because an assigned profile outranks
        the coarse role: a viewer whose profile grants "Run Global Change" may save a
        specification, and a planner whose profile denies it may not. Only when no
        matrix is wired does the coarse grant alone answer.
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
                action="privilege.denied" if profile_denied else "global_change.definition.denied",
                entity_kind="security" if profile_denied else "global_change_definition",
                entity_id=(
                    route.key
                    if profile_denied
                    else "GLOBAL_CHANGE_DEFINITION_WRITE_NOT_AUTHORIZED"
                ),
                detail=dict(denial_detail(decision)) if profile_denied else None,
            )
            if profile_denied:
                return self._error(
                    403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
                )
            # The coarse role bridge said no, so the register's own code answers,
            # exactly as it does without a matrix wired.
            return self._error(
                403,
                "GLOBAL_CHANGE_DEFINITION_WRITE_NOT_AUTHORIZED",
                "error.global_change_definition.write",
            )
        if self._authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
            return None
        self._record_audit(
            tenant_id=auth.tenant_id,
            project_id=auth.project_id,
            actor_user_id=session.user_id,
            action="global_change.definition.denied",
            entity_id="GLOBAL_CHANGE_DEFINITION_WRITE_NOT_AUTHORIZED",
        )
        return self._error(
            403,
            "GLOBAL_CHANGE_DEFINITION_WRITE_NOT_AUTHORIZED",
            "error.global_change_definition.write",
        )

    # -- helpers ----------------------------------------------------------
    def _document(
        self, body: bytes, expected_kind: str
    ) -> tuple[dict[str, Any], tuple[int, dict[str, str], bytes] | None]:
        """A request body of this contract, or the refusal that says it is not.

        ``contract_version`` is required rather than assumed: the v1 preview route
        behaves the same way, and a register that guessed which contract a stale tab
        meant could store a document its own reader cannot rebuild.
        """

        payload, error = self._json_body(body)
        if error is not None:
            return {}, error
        assert payload is not None
        if payload.get("contract_version") != DEFINITIONS_CONTRACT_VERSION:
            return payload, self._error(
                400,
                "GLOBAL_CHANGE_DEFINITION_CONTRACT_VERSION_UNSUPPORTED",
                "error.global_change_definition.contract_version_unsupported",
            )
        kind = payload.get("kind")
        if kind != expected_kind:
            return payload, self._error(
                400, "GLOBAL_CHANGE_DEFINITION_KIND_REQUIRED", "error.request.invalid", {"field": "kind"}
            )
        return payload, None

    def _revision_field(
        self, payload: Mapping[str, Any]
    ) -> tuple[int, tuple[int, dict[str, str], bytes] | None]:
        """The revision the window says it was looking at.

        Two refusals, because they need two different fixes: a body that never names a
        revision is a client that did not read the register first, while a revision that
        is there but malformed is a bug in what it sent. Unlike the tracking-layout
        register, a specification row is created at revision 1, so 0 is not a value any
        caller can legitimately hold.

        Whose revision the number is depends on the verb, and the route keeps the one
        field name the dialog already has:

        * ``PUT``, ``DELETE`` and ``/availability`` guard *this specification* — the
          number is the row's own revision, and it is what the store's compare-and-set
          is checked against.
        * ``/run-plan`` does not touch the row. The number is the *project* revision the
          caller read from ``/p6/activities`` (``scope.project_revision``), because it is
          copied verbatim into every v1 plan body this call issues, and the v1 route
          compares it against the live register revision. Sending the specification's
          revision here would be refused by the engine, not by this router.
        """

        revision = payload.get("revision")
        if revision is None:
            return 0, self._error(
                400,
                "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED",
                "error.global_change_definition.revision_required",
            )
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
            return 0, self._error(
                400,
                "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED",
                "error.global_change_definition.revision_required",
                {"detail": str(revision)},
            )
        return revision, None

    def _limit(self, query: str, *, default: int) -> tuple[Any | None, int]:
        raw = _query_value(query, "limit")
        if raw is None:
            return None, default
        try:
            limit = int(raw)
        except ValueError:
            return self._error(400, "GLOBAL_CHANGE_VALUE_INVALID", "error.request.invalid", {"field": "limit"}), default
        if limit < 1 or limit > _LIST_LIMIT_MAX:
            return self._error(400, "GLOBAL_CHANGE_VALUE_INVALID", "error.request.invalid", {"field": "limit"}), default
        return None, limit

    def _service_error(self, exc: GlobalChangeError) -> tuple[int, dict[str, str], bytes]:
        return self._error(
            exc.status,
            exc.code,
            _message_key(exc.code),
            {"detail": exc.detail} if exc.detail else None,
        )

    @staticmethod
    def _json_body(body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, str], bytes] | None]:
        try:
            text = body.decode("utf-8") if body else "{}"
            payload = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, GlobalChangeDefinitionHttpRoutes._error(
                400, "REQUEST_BODY_INVALID", "error.request.invalid"
            )
        if not isinstance(payload, dict):
            return None, GlobalChangeDefinitionHttpRoutes._error(
                400, "REQUEST_BODY_INVALID", "error.request.invalid"
            )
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
        entity_kind: str = "global_change_definition",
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
        # The same envelope the v1 Global Change and tracking-layout routes emit, so
        # one frontend error renderer serves all three families.
        retryable = status >= 500
        payload: dict[str, object] = {
            "code": code,
            "retryable": retryable,
            "message_key": message_key,
            "available_actions": ["retry"] if retryable else [],
            "contract_version": DEFINITIONS_CONTRACT_VERSION,
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)

    @staticmethod
    def _method_not_allowed() -> tuple[int, dict[str, str], bytes]:
        return GlobalChangeDefinitionHttpRoutes._error(
            405, "METHOD_NOT_ALLOWED", "error.route.method_not_allowed"
        )


#: Keys the *request* carries and the *document* does not own. ``contract_version``
#: and ``kind`` name the envelope, ``definition_id`` is the path speaking twice, and
#: ``revision`` is the compare-and-set guard this boundary reads and then drops; the
#: stored row's revision is the store's business, never the caller's.
_ENVELOPE_KEYS = frozenset({"contract_version", "kind", "definition_id", "revision"})


def _without_envelope(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if key not in _ENVELOPE_KEYS}


def _query_value(query: str, key: str) -> str | None:
    for pair in query.split("&"):
        name, _, value = pair.partition("=")
        if name == key and value:
            return unquote(value)
    return None


def _parse_scope(path: str) -> tuple[str, list[str]] | None:
    """``/api/projects/<id>/p6/global-change-definitions[…]`` → ``(project id, tail)``.

    The namespace is matched in full, not by prefix: ``global-changes`` is a different
    family with a different contract, and a router that answered for both would let one
    request be claimed by two mounts.
    """

    path = urlsplit(path).path
    segments = [segment for segment in path.split("/") if segment]
    if len(segments) < 5 or segments[0] != "api" or segments[1] != "projects":
        return None
    if segments[3] != "p6" or segments[4] != GLOBAL_CHANGE_DEFINITION_NAMESPACE:
        return None
    project_id = segments[2]
    if not project_id:
        return None
    return project_id, segments[5:]


def _message_key(code: str) -> str:
    if code.startswith("GLOBAL_CHANGE_DEFINITION_"):
        return "error.global_change_definition." + code[len("GLOBAL_CHANGE_DEFINITION_"):].lower()
    if code.startswith("GLOBAL_CHANGE_"):
        # Codes delegated up from the engine's validator (a bad statement inside a
        # specification) keep the engine's message key, so the UI's translation of
        # "this operator is not supported" stays in one place.
        return "error.global_change." + code[len("GLOBAL_CHANGE_"):].lower()
    return "error.request.invalid"


__all__ = [
    "GLOBAL_CHANGE_DEFINITION_NAMESPACE",
    "SESSION_COOKIE",
    "AuditRecorder",
    "GlobalChangeDefinitionHttpRoutes",
    "MutationGate",
    "SessionGateway",
    "_parse_scope",
]
