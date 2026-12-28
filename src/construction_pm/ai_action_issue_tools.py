"""Assistant and connector tools over the served project-issue register.

The register is the one the product already operates: ``P6IssueAPI`` writes through
``P6IssueRepository`` (``PostgresP6IssueRepository`` on the deployment, the SQLite store in
preview), and the same class answers ``/api/projects/<id>/p6/issues`` (the route block starts at
``http/project_lifecycle_routes.py:9297``). Nothing here computes an issue field, decides a status
transition, or keeps a row: the transition table, the revision guard, the append-only event journal
and the reference checks all live in ``p6_issue_repository.py`` / ``p6_issue_api.py`` and are called
unchanged. A family that restated them would be a second authority over one register, which is the
failure this repository's tool contract forbids.

What the family adds is the boundary an assistant needs and a browser does not:

* Scope comes from the authenticated context only. ``_issue_scope`` builds the same
  ``BackendScope(tenant, project, revision)`` the route builds at ``:9315`` from the lifecycle
  session; a payload can name an issue, never a project or a tenant.
* Every write carries ``requires_human_approval=True`` and the record's own
  ``expected_revision``, so an approval binds to one row at one revision (mission rule: a changed
  target invalidates the approval) and a stale proposal is refused by the store's
  ``ISSUE_REVISION_CONFLICT`` rather than overwriting a newer edit.
* Refusals travel as the plane's own codes (``ISSUE_NOT_FOUND``, ``INVALID_STATUS``,
  ``ISSUE_STATUS_TRANSITION_INVALID``, ``TRACKING_LAYOUT_NOT_FOUND`` ...) so an assistant answer and
  a window click report the same failure the same way.
* Reads are filtered and paginated with the API's own filters, and the answer states whether rows
  exist beyond the returned window instead of letting a client infer it from a count.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
)
from .backend_p0.idempotency import fingerprint
from .backend_p0.models import BackendScope
from .p6_issue_api import P6_ISSUE_API_VERSION, P6IssueAPI
from .p6_issue_repository import (
    ISSUE_OPEN_STATUSES,
    ISSUE_PRIORITIES,
    ISSUE_STATUSES,
    ISSUE_STATUS_TRANSITIONS,
    ISSUE_TYPES,
    P6Issue,
    P6IssuePersistenceError,
    validate_status_transition,
)

#: The write-side contract, beside the read contract the route prints (``P6_ISSUE_API_VERSION``).
ISSUE_WRITE_CONTRACT_VERSION = "cubi-ai-action-issue-write.v1"

#: Guards on the payloads. ``P6Issue.validate`` decides what is *valid*; these decide how much of it
#: a model may send in one turn, which is what keeps a proposal inside the audit record's size.
ISSUE_TITLE_MAX = 180
ISSUE_DESCRIPTION_MAX = 4000
ISSUE_COMMENT_MAX = 2000
ISSUE_DOCUMENT_REFS_MAX = 20
ISSUE_LIST_DEFAULT_LIMIT = 50
ISSUE_LIST_MAX_LIMIT = 200
ISSUE_ID_MAX = 64

#: The filters ``P6IssueAPI.list`` accepts, verbatim (``p6_issue_api.py:245-257``).
ISSUE_LIST_FILTERS = (
    "status",
    "priority",
    "owner",
    "issue_type",
    "wbs_id",
    "activity_id",
    "search",
)

#: The fields a create or an update may carry. ``record_revision`` and the timestamps are absent on
#: purpose: the store owns them, and a payload that could set them would be a revision forgery.
ISSUE_WRITE_FIELDS = (
    "issue_id",
    "title",
    "description",
    "issue_type",
    "status",
    "priority",
    "owner",
    "responsible_manager",
    "date_identified",
    "due_date",
    "wbs_id",
    "activity_id",
    "resource_id",
    "tracking_layout_id",
    "document_refs",
    "resolution_note",
)

#: Codes the register raises for a request that is simply not decidable as written. Naming them lets
#: the family report them as an input refusal rather than an engine failure, and the guard test pins
#: that every one of them is reachable from a payload the schema admits.
_ISSUE_INPUT_REFUSALS = frozenset(
    {
        "INVALID_ISSUE_ID",
        "INVALID_DESCRIPTION",
        "INVALID_DOCUMENT_REFS",
        "INVALID_ISSUE_TYPE",
        "INVALID_STATUS",
        "INVALID_PRIORITY",
        "INVALID_RECORD_REVISION",
        "INVALID_DATE_IDENTIFIED",
        "INVALID_DUE_DATE",
        "INVALID_WBS_ID",
        "INVALID_ACTIVITY_ID",
        "INVALID_RESOURCE_ID",
        "INVALID_TRACKING_LAYOUT_ID",
        "INVALID_RESOLUTION_NOTE",
        "INVALID_OWNER",
        "INVALID_STORED_ISSUE",
        "ISSUE_ACTOR_REQUIRED",
        "ISSUE_COMMENT_REQUIRED",
        "ISSUE_DATE_ORDER_INVALID",
        "ISSUE_RESOLUTION_NOTE_REQUIRED",
        "EXPECTED_REVISION_REQUIRED",
    }
)

#: The fields ``P6Issue.validate`` refuses when they arrive blank (``p6_issue_repository.py:109-119``).
#: An update must carry all of them because ``P6IssueAPI.update`` is the register's own replace, not a
#: patch: it writes the record it is handed. Making the caller send the whole row is what keeps the
#: approved payload and the stored row identical.
ISSUE_REQUIRED_ON_UPDATE = (
    "issue_id",
    "expected_revision",
    "title",
    "issue_type",
    "status",
    "priority",
    "owner",
    "date_identified",
)


@dataclass
class IssueApiHolder:
    """The one seam between a register composed later and a catalog composed earlier.

    The deployed runtime builds the assistant's tool catalog (:meth:`build_ai_action_tools`) before
    it builds ``PostgresP6IssueRepository`` and the :class:`P6IssueAPI` over it, because the API
    needs the resource master, the tracking-layout store and the user directory that the monitoring
    block composes. Handing the catalog a *second* ``P6IssueAPI`` built over a fresh repository
    would give the assistant a different transaction owner than the operator's click has, so the
    deployment hands the very instance it mounts on ``/api/projects/<id>/p6/issues`` back through
    this holder. ``adopt`` refuses a second, different object: two adoptions would mean two writers
    over one register.
    """

    api: "P6IssueAPI | None" = None

    def adopt(self, api: "P6IssueAPI | None") -> None:
        if self.api is not None and api is not None and self.api is not api:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_SECOND_AUTHORITY")
        if api is not None:
            self.api = api

    def require(self) -> P6IssueAPI:
        api = self.api
        if api is None:
            raise AIActionRuntimeError("ISSUE_REGISTER_NOT_MOUNTED")
        return api


@dataclass(frozen=True)
class IssueToolDependencies:
    """Either the deployment's own issue API, or the holder that is waiting to receive it."""

    issue_api: "P6IssueAPI | IssueApiHolder"
    authorization_policy: AuthorizationPolicy
    clock: Callable[[], datetime] | None = None


def build_issue_dependencies(
    *,
    issue_api: "P6IssueAPI | IssueApiHolder",
    authorization_policy: AuthorizationPolicy,
    clock: Callable[[], datetime] | None = None,
) -> IssueToolDependencies:
    """Wrap the register the caller already owns, and run no statement here.

    A builder that constructed a repository or called ``initialize()`` would create the CB-15 shape
    this repository documents: the deployed connection is request-scoped, so DDL at composition time
    breaks the boot. The register's relations arrive with the deployment's own schema step.
    """

    return IssueToolDependencies(
        issue_api=issue_api,
        authorization_policy=authorization_policy,
        clock=clock,
    )


def _api(dependencies: IssueToolDependencies) -> P6IssueAPI:
    holder = dependencies.issue_api
    if isinstance(holder, IssueApiHolder):
        return holder.require()
    if holder is None:
        raise AIActionRuntimeError("ISSUE_REGISTER_NOT_MOUNTED")
    return holder


def _issue_scope(context: AIActionRuntimeContext) -> BackendScope:
    """The scope the route would build, from the authenticated context and nothing else."""

    context.validate()
    revision_text = str(context.project_revision_id).strip()
    if not revision_text.isdigit():
        raise AIActionRuntimeError("AI_ACTION_ISSUE_PROJECT_REVISION_INVALID")
    scope = BackendScope(context.tenant_id, context.project_id, int(revision_text))
    scope.validate()
    return scope


def _auth_context(
    context: AIActionRuntimeContext, dependencies: IssueToolDependencies, *, write: bool
) -> AuthorizationContext:
    auth = AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
        account_type=context.account_type,
    )
    auth.validate()
    permission = Permission.PROJECT_WRITE if write else Permission.PROJECT_READ
    if not dependencies.authorization_policy.is_allowed(auth, permission):
        raise AIActionRuntimeError(
            "AI_ACTION_ISSUE_WRITE_NOT_AUTHORIZED"
            if write
            else "AI_ACTION_ISSUE_NOT_AUTHORIZED"
        )
    return auth


def _checked_execution(proposal: AIActionProposal, context: AIActionRuntimeContext) -> None:
    """Bind an approved proposal to the exact project, revision and actor it was decided on."""

    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("AI_ACTION_ISSUE_SCOPE_MISMATCH")


def _occurred_at(dependencies: IssueToolDependencies) -> str:
    now = dependencies.clock() if dependencies.clock is not None else datetime.now(timezone.utc)
    return now.isoformat()


def _text(payload: Mapping[str, Any], field: str, *, limit: int) -> str:
    value = payload.get(field)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise AIActionRuntimeError(f"AI_ACTION_ISSUE_FIELD_INVALID:{field}")
    return value


def _optional_text(payload: Mapping[str, Any], field: str) -> str | None:
    value = payload.get(field)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(f"AI_ACTION_ISSUE_FIELD_INVALID:{field}")
    return value.strip()


def _issue_from_payload(
    payload: Mapping[str, Any], scope: BackendScope, *, default_status: str | None
) -> P6Issue:
    """Build the record the API validates. No default here invents a value the store would accept.

    ``status`` is only defaulted on a create, where ``open`` is what the route sends when the dialog
    leaves the field alone (``http/project_lifecycle_routes.py:9366``); an update must carry the
    status it means to move to, because a blank one is what makes the transition table decide.
    """

    refs = payload.get("document_refs") or ()
    if not isinstance(refs, (list, tuple)) or len(refs) > ISSUE_DOCUMENT_REFS_MAX:
        raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_INVALID:document_refs")
    for ref in refs:
        if not isinstance(ref, str) or not ref.strip():
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_INVALID:document_refs")
    status = _text(payload, "status", limit=32).strip()
    if not status and default_status is not None:
        status = default_status
    return P6Issue(
        scope=scope,
        issue_id=_text(payload, "issue_id", limit=ISSUE_ID_MAX).strip(),
        title=_text(payload, "title", limit=ISSUE_TITLE_MAX),
        description=_text(payload, "description", limit=ISSUE_DESCRIPTION_MAX),
        issue_type=_text(payload, "issue_type", limit=32).strip(),
        status=status,
        priority=_text(payload, "priority", limit=16).strip(),
        owner=_text(payload, "owner", limit=64).strip(),
        responsible_manager=_optional_text(payload, "responsible_manager"),
        date_identified=_text(payload, "date_identified", limit=32).strip(),
        due_date=_optional_text(payload, "due_date"),
        wbs_id=_optional_text(payload, "wbs_id"),
        activity_id=_optional_text(payload, "activity_id"),
        resource_id=_optional_text(payload, "resource_id"),
        tracking_layout_id=_optional_text(payload, "tracking_layout_id"),
        document_refs=tuple(str(ref).strip() for ref in refs),
        resolution_note=_optional_text(payload, "resolution_note"),
    )


def _binding(
    context: AIActionRuntimeContext, dependencies: IssueToolDependencies, *, write: bool
) -> tuple[BackendScope, AuthorizationContext, P6IssueAPI]:
    """Scope, authorization and the register, resolved in the order a refusal should be reported.

    Handlers and scope validators call the same three checks in the same order, so the answer a
    proposal gets before approval cannot differ from the one its execution gets after it.
    """

    scope = _issue_scope(context)
    auth = _auth_context(context, dependencies, write=write)
    return scope, auth, _api(dependencies)


def _refusal_code(exc: Exception) -> str:
    code = str(exc).strip() or "ISSUE_PERSISTENCE_FAILED"
    return code


def _row(envelope: object) -> dict[str, Any] | None:
    """The issue columns out of the register's own DTO frame.

    ``create``, ``get``, ``update`` and ``add_comment`` all answer
    ``{"contract_version", "kind", "scope", "issue": {...}}`` (``p6_issue_api.py:60-90``), so a tool
    that read ``record_revision`` off that frame would report ``None`` for a row the store has at
    revision one. Unwrapping at the family's one read point is what lets every answer's ``issue`` be
    the plain record while the frame's contract version stays in the envelope built below.
    """

    if envelope is None:
        return None
    issue = envelope.get("issue") if isinstance(envelope, Mapping) else None
    if not isinstance(issue, Mapping):
        raise AIActionRuntimeError("ISSUE_DTO_UNREADABLE")
    return dict(issue)


def _event_type(envelope: object) -> str:
    """The verb of one journal entry, read from the ``event`` block :func:`_event_dto` builds."""

    event = envelope.get("event") if isinstance(envelope, Mapping) else None
    if not isinstance(event, Mapping):
        return ""
    return str(event.get("event_type") or "")


def _idempotent_write(
    idempotency_store: AIActionExecutionIdempotencyStore,
    *,
    context: AIActionRuntimeContext,
    proposal: AIActionProposal,
    idempotency_key: str,
    operation: str,
    payload: Mapping[str, object],
    mutation: Callable[[], Mapping[str, object]],
) -> Mapping[str, object]:
    """Run one approved write at most once, and answer a replay from the stored envelope.

    The register's own revision guard refuses a *changed* row; it cannot refuse a *repeated* call that
    carries the same payload twice, because the second call arrives at a row the first one moved. The
    durable record is what closes that case, and it is the same table every other writing family uses,
    so a replay of an assistant turn returns the answer it already gave instead of a second issue.
    """

    return idempotency_store.execute(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        tool_name=proposal.tool_name,
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint(
            {
                "operation": operation,
                "tenant_id": context.tenant_id,
                "project_id": context.project_id,
                "project_revision_id": context.project_revision_id,
                "payload": dict(payload),
            }
        ),
        mutation=mutation,
    )


def _issue_envelope(
    kind: str,
    scope: BackendScope,
    context: AIActionRuntimeContext,
    dependencies: IssueToolDependencies,
    extra: Mapping[str, object] | None = None,
) -> dict[str, Any]:
    """The frame every answer carries, so one issue is attributable to one scope and one service."""

    body: dict[str, Any] = {
        "contract_version": P6_ISSUE_API_VERSION,
        "write_contract": ISSUE_WRITE_CONTRACT_VERSION,
        "kind": kind,
        "scope": {"tenant_id": scope.tenant_id, "project_id": scope.project_id},
        "project_revision_id": str(scope.project_revision),
        "status_transitions": {
            current: sorted(targets) for current, targets in ISSUE_STATUS_TRANSITIONS.items()
        },
        "allowed_values": {
            "status": sorted(ISSUE_STATUSES),
            "priority": sorted(ISSUE_PRIORITIES),
            "issue_type": sorted(ISSUE_TYPES),
            "open_statuses": sorted(ISSUE_OPEN_STATUSES),
        },
        "provenance": {
            "service": "p6-issue-api",
            "service_contract": P6_ISSUE_API_VERSION,
            "actor_id": context.subject_id,
            # Named without resolving the holder, because an envelope is also built on the way out of
            # a refusal: resolving here would replace the real refusal code with the holder's own.
            "register": type(dependencies.issue_api).__name__,
        },
    }
    extra = dict(extra or {})
    # Attribution belongs with attribution: the per-answer keys are folded into ``provenance`` rather
    # than printed as a second top-level bag the reader has to know to merge.
    provenance_extra = extra.pop("provenance_extra", None)
    if isinstance(provenance_extra, Mapping):
        body["provenance"].update(dict(provenance_extra))
    body.update(extra)
    return body


def _filter_schema_property() -> dict[str, Any]:
    return {
        "status": {"type": "string", "enum": sorted(ISSUE_STATUSES)},
        "priority": {"type": "string", "enum": sorted(ISSUE_PRIORITIES)},
        "owner": {"type": "string", "minLength": 1, "maxLength": 64},
        "issue_type": {"type": "string", "enum": sorted(ISSUE_TYPES)},
        "wbs_id": {"type": "string", "minLength": 1, "maxLength": 120},
        "activity_id": {"type": "string", "minLength": 1, "maxLength": 32},
        "search": {"type": "string", "minLength": 1, "maxLength": 200},
    }


#: The declared bound of every text value the family accepts. One dictionary feeds both the
#: ``maxLength`` each schema prints and the refusal in each ``validate_payload``: a bound that only the
#: schema carries lets an over-long title reach a human approval and fail afterwards inside the
#: register, which is exactly the schema-versus-server disagreement this map exists to prevent.
ISSUE_TEXT_LIMITS: dict[str, int] = {
    "issue_id": ISSUE_ID_MAX,
    "title": ISSUE_TITLE_MAX,
    "description": ISSUE_DESCRIPTION_MAX,
    "owner": 64,
    "responsible_manager": 64,
    "date_identified": 32,
    "due_date": 32,
    "wbs_id": 120,
    "activity_id": 32,
    "resource_id": 64,
    "tracking_layout_id": 64,
    "resolution_note": ISSUE_COMMENT_MAX,
    "comment": ISSUE_COMMENT_MAX,
    "reason": ISSUE_COMMENT_MAX,
    "search": 200,
}


def _check_text_limits(payload: Mapping[str, object]) -> None:
    """Refuse a value the schema already says cannot be that long, before a proposal exists."""

    for field, limit in ISSUE_TEXT_LIMITS.items():
        value = payload.get(field)
        if value is None:
            continue
        if not isinstance(value, str) or len(value) > limit:
            raise AIActionRuntimeError(f"AI_ACTION_ISSUE_FIELD_INVALID:{field}")


def _issue_fields_schema(*, required: tuple[str, ...]) -> dict[str, Any]:
    properties: dict[str, Any] = {
        "issue_id": {"type": "string", "minLength": 1, "maxLength": ISSUE_TEXT_LIMITS["issue_id"]},
        "title": {"type": "string", "minLength": 1, "maxLength": ISSUE_TEXT_LIMITS["title"]},
        "description": {"type": "string", "maxLength": ISSUE_TEXT_LIMITS["description"]},
        "issue_type": {"type": "string", "enum": sorted(ISSUE_TYPES)},
        "status": {"type": "string", "enum": sorted(ISSUE_STATUSES)},
        "priority": {"type": "string", "enum": sorted(ISSUE_PRIORITIES)},
        "owner": {"type": "string", "minLength": 1, "maxLength": ISSUE_TEXT_LIMITS["owner"]},
        "responsible_manager": {
            "type": "string",
            "minLength": 1,
            "maxLength": ISSUE_TEXT_LIMITS["responsible_manager"],
        },
        "date_identified": {
            "type": "string",
            "minLength": 1,
            "maxLength": ISSUE_TEXT_LIMITS["date_identified"],
        },
        "due_date": {
            "type": "string",
            "minLength": 1,
            "maxLength": ISSUE_TEXT_LIMITS["due_date"],
        },
        "wbs_id": {"type": "string", "minLength": 1, "maxLength": ISSUE_TEXT_LIMITS["wbs_id"]},
        "activity_id": {
            "type": "string",
            "minLength": 1,
            "maxLength": ISSUE_TEXT_LIMITS["activity_id"],
        },
        "resource_id": {
            "type": "string",
            "minLength": 1,
            "maxLength": ISSUE_TEXT_LIMITS["resource_id"],
        },
        "tracking_layout_id": {
            "type": "string",
            "minLength": 1,
            "maxLength": ISSUE_TEXT_LIMITS["tracking_layout_id"],
        },
        "document_refs": {
            "type": "array",
            "maxItems": ISSUE_DOCUMENT_REFS_MAX,
            "items": {"type": "string", "minLength": 1, "maxLength": 120},
        },
        "resolution_note": {
            "type": "string",
            "minLength": 1,
            "maxLength": ISSUE_TEXT_LIMITS["resolution_note"],
        },
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(required),
        "properties": properties,
    }


# -- reads ----------------------------------------------------------------


def build_issue_list_tool(
    *,
    dependencies: IssueToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read the register through the same list call the issue window's GET answers from."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_ISSUE_PAYLOAD_INVALID")
        allowed = set(ISSUE_LIST_FILTERS) | {"limit", "offset"}
        extra = sorted(set(payload) - allowed)
        if extra:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_UNKNOWN:" + ",".join(extra))
        _check_text_limits(payload)
        out: dict[str, Any] = {}
        for field in ISSUE_LIST_FILTERS:
            out[field] = _optional_text(payload, field)
        limit = payload.get("limit")
        if limit is None:
            limit = ISSUE_LIST_DEFAULT_LIMIT
        elif not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= ISSUE_LIST_MAX_LIMIT:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_LIMIT_INVALID")
        offset = payload.get("offset")
        if offset is None:
            offset = 0
        elif not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_OFFSET_INVALID")
        out["limit"] = int(limit)
        out["offset"] = int(offset)
        return out

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        scope = _issue_scope(context)
        auth = _auth_context(context, dependencies, write=False)
        api = _api(dependencies)
        rows = api.list(
            scope,
            status=payload.get("status"),
            priority=payload.get("priority"),
            owner=payload.get("owner"),
            issue_type=payload.get("issue_type"),
            wbs_id=payload.get("wbs_id"),
            activity_id=payload.get("activity_id"),
            search=payload.get("search"),
            auth_context=auth,
        )
        limit = int(payload["limit"])
        offset = int(payload["offset"])
        # Unwrapped for the same reason ``issue.read`` unwraps: one shape per row across the family,
        # and the frame each ``_dto`` carries is already in this envelope. The list answer is then a
        # plain array of records a caller can page through and hand straight to ``issue.update``.
        material = [row for row in map(_row, rows) if row is not None]
        window = material[offset : offset + limit]
        return _issue_envelope(
            "issue_list",
            scope,
            context,
            dependencies,
            {
                "issues": window,
                "filters": {key: payload.get(key) for key in ISSUE_LIST_FILTERS},
                "page": {"limit": limit, "offset": offset},
                "returned": len(window),
                "total": len(material),
                # Stated rather than inferred: a client that sees ``returned == limit`` cannot tell a
                # full page from the last page without this.
                "truncated": offset + len(window) < len(material),
                "provenance_extra": {"idempotency_key": idempotency_key},
            },
        )

    schema = _filter_schema_property()
    schema["limit"] = {
        "type": "integer",
        "minimum": 1,
        "maximum": ISSUE_LIST_MAX_LIMIT,
        "default": ISSUE_LIST_DEFAULT_LIMIT,
    }
    schema["offset"] = {"type": "integer", "minimum": 0, "default": 0}
    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # Resolves the register before an answer is ever attempted, so a deployment that composed the
        # catalog but never adopted its ``P6IssueAPI`` reports the holder rather than a tool error.
        _binding(context, dependencies, write=False)

    return AIActionToolDefinition(
        tool_name="issue.list",
        action="read",
        resource_domain="issues",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "List the issues of the selected project through the same register the issues window "
            "reads. Filter by status, priority, owner, issue type, WBS, activity or free text; page "
            "with limit (max 200) and offset. Answers the register's own DTO rows, the total match "
            "count, and whether rows remain beyond this window. Reads only - never writes."
        ),
        input_schema={"type": "object", "additionalProperties": False, "properties": schema},
    )


def build_issue_read_tool(
    *,
    dependencies: IssueToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read one issue, with the revision an update or a comment must later quote."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_ISSUE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - {"issue_id"})
        if extra:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_UNKNOWN:" + ",".join(extra))
        _check_text_limits(payload)
        issue_id = _text(payload, "issue_id", limit=ISSUE_ID_MAX).strip()
        if not issue_id:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_INVALID:issue_id")
        return {"issue_id": issue_id}

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        scope = _issue_scope(context)
        auth = _auth_context(context, dependencies, write=False)
        api = _api(dependencies)
        issue_id = str(payload["issue_id"])
        envelope = api.get(scope, issue_id, auth_context=auth)
        row = _row(envelope)
        if row is None:
            # The register's own word, not a paraphrase of it: ``get`` returns None and the route
            # turns that into P6_ISSUE_NOT_FOUND (project_lifecycle_routes.py:9346-9349).
            raise AIActionRuntimeError("ISSUE_NOT_FOUND")
        return _issue_envelope(
            "issue_read",
            scope,
            context,
            dependencies,
            {
                "issue": row,
                "record_revision": row.get("record_revision"),
                "next_statuses": sorted(ISSUE_STATUS_TRANSITIONS.get(str(row.get("status")), ())),
                "provenance_extra": {"idempotency_key": idempotency_key, "issue_id": issue_id},
            },
        )

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # An id that names no row must not become an approvable proposal: the register is asked here,
        # with the caller's own read grant, so ``issue.read`` on a deleted issue refuses before it
        # answers rather than after a human has approved a question.
        scope, auth, api = _binding(context, dependencies, write=False)
        if _row(api.get(scope, str(payload["issue_id"]), auth_context=auth)) is None:
            raise AIActionRuntimeError("ISSUE_NOT_FOUND")

    return AIActionToolDefinition(
        tool_name="issue.read",
        action="read",
        resource_domain="issues",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read one issue of the selected project as the register stores it, including its "
            "record_revision, which issue.update, issue.comment and issue.delete must quote, and the "
            "statuses this one may legally move to. Refuses with ISSUE_NOT_FOUND. Reads only."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["issue_id"],
            "properties": {
                "issue_id": {"type": "string", "minLength": 1, "maxLength": ISSUE_ID_MAX}
            },
        },
    )


def build_issue_history_tool(
    *,
    dependencies: IssueToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read the append-only event journal the register keeps for one issue."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_ISSUE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - {"issue_id"})
        if extra:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_UNKNOWN:" + ",".join(extra))
        _check_text_limits(payload)
        issue_id = _text(payload, "issue_id", limit=ISSUE_ID_MAX).strip()
        if not issue_id:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_INVALID:issue_id")
        return {"issue_id": issue_id}

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        scope = _issue_scope(context)
        auth = _auth_context(context, dependencies, write=False)
        api = _api(dependencies)
        issue_id = str(payload["issue_id"])
        if api.get(scope, issue_id, auth_context=auth) is None:
            raise AIActionRuntimeError("ISSUE_NOT_FOUND")
        events = list(api.history(scope, issue_id, auth_context=auth))
        return _issue_envelope(
            "issue_history",
            scope,
            context,
            dependencies,
            {
                "issue_id": issue_id,
                "events": events,
                "returned": len(events),
                # Read out of each entry's own ``event`` block, because ``history`` answers
                # ``_event_dto`` frames and the verb lives inside them (p6_issue_api.py:93-99).
                "event_types": sorted(
                    {verb for verb in map(_event_type, events) if verb}
                ),
                "provenance_extra": {"idempotency_key": idempotency_key},
            },
        )

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # The journal outlives the row: ``delete`` leaves its events behind. Requiring a readable
        # issue here is the family's own choice, and it is the one the answer states -- a read of a
        # missing issue is refused with ISSUE_NOT_FOUND rather than answered as an empty journal,
        # which an assistant could otherwise report as "this issue has no history".
        scope, auth, api = _binding(context, dependencies, write=False)
        if _row(api.get(scope, str(payload["issue_id"]), auth_context=auth)) is None:
            raise AIActionRuntimeError("ISSUE_NOT_FOUND")

    return AIActionToolDefinition(
        tool_name="issue.history",
        action="read",
        resource_domain="issues",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the journal of one issue - created, updated, status_changed, commented, notified, "
            "deleted - in the order the register appended it. A missing issue is refused with "
            "ISSUE_NOT_FOUND. Reads only; the journal itself is written by the register, never here."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["issue_id"],
            "properties": {
                "issue_id": {"type": "string", "minLength": 1, "maxLength": ISSUE_ID_MAX}
            },
        },
    )


# -- writes ---------------------------------------------------------------


def build_issue_create_tool(
    *,
    dependencies: IssueToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Open an issue through the register the window posts to, after a human approves the row."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_ISSUE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - set(ISSUE_WRITE_FIELDS))
        if extra:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_NOT_AUTHORITY:" + ",".join(extra))
        _check_text_limits(payload)
        issue_id = _text(payload, "issue_id", limit=ISSUE_ID_MAX).strip()
        if not issue_id:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_INVALID:issue_id")
        for field in ("title", "issue_type", "owner", "date_identified"):
            if not _text(payload, field, limit=ISSUE_DESCRIPTION_MAX).strip():
                raise AIActionRuntimeError(f"AI_ACTION_ISSUE_FIELD_INVALID:{field}")
        status = _text(payload, "status", limit=32).strip()
        if status and status not in ISSUE_STATUSES:
            raise AIActionRuntimeError("INVALID_STATUS")
        return dict(payload, issue_id=issue_id)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        _checked_execution(proposal, context)
        scope, auth, api = _binding(context, dependencies, write=True)
        issue = _issue_from_payload(payload, scope, default_status="open")

        def mutation() -> Mapping[str, object]:
            try:
                created = api.create(
                    issue, auth_context=auth, occurred_at=_occurred_at(dependencies)
                )
            except P6IssuePersistenceError as exc:
                raise AIActionRuntimeError(_refusal_code(exc)) from exc
            stored = _row(created)
            read_back = _row(api.get(scope, issue.issue_id, auth_context=auth))
            return _issue_envelope(
                "issue_create",
                scope,
                context,
                dependencies,
                {
                    "status": "created",
                    "issue": stored,
                    "writes_performed": 1,
                    "record_revision": stored.get("record_revision"),
                    "read_back": {
                        "verified": read_back is not None
                        and read_back.get("issue_id") == issue.issue_id,
                        "issue": read_back,
                    },
                    "provenance_extra": {
                        "idempotency_key": idempotency_key,
                        "issue_id": issue.issue_id,
                    },
                },
            )

        return _idempotent_write(
            idempotency_store,
            context=context,
            proposal=proposal,
            idempotency_key=idempotency_key,
            operation="issue.create",
            payload=payload,
            mutation=mutation,
        )

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # The write grant is checked against the caller, not the proposal, and the id is tested before
        # a human is asked: approving a row the register would reject with ISSUE_ALREADY_EXISTS would
        # spend an approval on an id the project already uses.
        scope, auth, api = _binding(context, dependencies, write=True)
        if _row(api.get(scope, str(payload["issue_id"]), auth_context=auth)) is not None:
            raise AIActionRuntimeError("ISSUE_ALREADY_EXISTS")

    return AIActionToolDefinition(
        tool_name="issue.create",
        action="create",
        resource_domain="issues",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Propose opening one issue in the selected project's register. Title, issue type, owner "
            "and date identified are required; status, priority, WBS/activity/resource, due date, "
            "document refs and resolution note are optional. The row is written by the register, "
            "which owns its revision and journal, and the created issue is read back. Waits for "
            "human approval of this exact payload."
        ),
        input_schema=_issue_fields_schema(
            required=("issue_id", "title", "issue_type", "owner", "date_identified")
        ),
    )


def build_issue_update_tool(
    *,
    dependencies: IssueToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Move or edit one issue, pinned to the revision the proposal was read at."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_ISSUE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - set(ISSUE_WRITE_FIELDS) - {"expected_revision"})
        if extra:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_NOT_AUTHORITY:" + ",".join(extra))
        _check_text_limits(payload)
        issue_id = _text(payload, "issue_id", limit=ISSUE_ID_MAX).strip()
        if not issue_id:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_INVALID:issue_id")
        expected = payload.get("expected_revision")
        if not isinstance(expected, int) or isinstance(expected, bool) or expected < 1:
            raise AIActionRuntimeError("EXPECTED_REVISION_REQUIRED")
        # ``P6IssueAPI.update`` writes the record it is handed, so a payload that omitted a mandatory
        # column would blank it out under an approval that never mentioned blanking it. Requiring the
        # register's own non-empty columns here is what makes the approved row the stored row.
        for field in ("title", "issue_type", "status", "priority", "owner", "date_identified"):
            if not _text(payload, field, limit=ISSUE_DESCRIPTION_MAX).strip():
                raise AIActionRuntimeError(f"AI_ACTION_ISSUE_FIELD_INVALID:{field}")
        status = _text(payload, "status", limit=32).strip()
        if status not in ISSUE_STATUSES:
            raise AIActionRuntimeError("INVALID_STATUS")
        return dict(payload, issue_id=issue_id)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        _checked_execution(proposal, context)
        scope, auth, api = _binding(context, dependencies, write=True)
        issue_id = str(payload["issue_id"])
        issue = _issue_from_payload(payload, scope, default_status=None)

        def mutation() -> Mapping[str, object]:
            current = _row(api.get(scope, issue_id, auth_context=auth))
            if current is None:
                raise AIActionRuntimeError("ISSUE_NOT_FOUND")
            try:
                updated = api.update(
                    issue,
                    expected_revision=int(payload["expected_revision"]),
                    auth_context=auth,
                    occurred_at=_occurred_at(dependencies),
                )
            except P6IssuePersistenceError as exc:
                raise AIActionRuntimeError(_refusal_code(exc)) from exc
            stored = _row(updated)
            read_back = _row(api.get(scope, issue_id, auth_context=auth))
            return _issue_envelope(
                "issue_update",
                scope,
                context,
                dependencies,
                {
                    "status": "updated",
                    "issue": stored,
                    "writes_performed": 1,
                    "record_revision": stored.get("record_revision"),
                    "revision_before": int(payload["expected_revision"]),
                    "status_changed": str(current.get("status")) != str(stored.get("status")),
                    "read_back": {
                        "verified": (
                            isinstance(read_back, Mapping)
                            and read_back.get("record_revision")
                            == stored.get("record_revision")
                        ),
                        "issue": read_back,
                    },
                    "provenance_extra": {
                        "idempotency_key": idempotency_key,
                        "issue_id": issue_id,
                    },
                },
            )

        return _idempotent_write(
            idempotency_store,
            context=context,
            proposal=proposal,
            idempotency_key=idempotency_key,
            operation="issue.update",
            payload=payload,
            mutation=mutation,
        )

    schema = _issue_fields_schema(required=ISSUE_REQUIRED_ON_UPDATE)
    schema["properties"]["expected_revision"] = {"type": "integer", "minimum": 1}

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # Three register decisions, none restated here: the row the proposal names still exists, still
        # carries the quoted revision, and can still legally take the status the payload asks for. A
        # row the issues window edited in the meantime is exactly the case the mission's approval rule
        # is about, so the approval is refused before it can be spent.
        scope, auth, api = _binding(context, dependencies, write=True)
        issue_id = str(payload["issue_id"])
        current = _row(api.get(scope, issue_id, auth_context=auth))
        if current is None:
            raise AIActionRuntimeError("ISSUE_NOT_FOUND")
        if int(current["record_revision"]) != int(payload["expected_revision"]):
            raise AIActionRuntimeError("ISSUE_REVISION_CONFLICT")
        try:
            validate_status_transition(str(current["status"]), str(payload["status"]))
            _issue_from_payload(payload, scope, default_status=None).validate()
        except P6IssuePersistenceError as exc:
            raise AIActionRuntimeError(_refusal_code(exc)) from exc

    return AIActionToolDefinition(
        tool_name="issue.update",
        action="update",
        resource_domain="issues",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Propose replacing one issue record - title, type, status, priority, owner, dates, "
            "links and note - under the record revision the proposal was read at. Send the whole row: "
            "the register's update writes what it is handed, so a field you omit is not kept. "
            "expected_revision is mandatory and a stale one is refused with ISSUE_REVISION_CONFLICT; "
            "an illegal status move is refused by the register's transition table. Use issue.comment "
            "to add a note without rewriting the row. Waits for human approval."
        ),
        input_schema=schema,
    )


def build_issue_comment_tool(
    *,
    dependencies: IssueToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Append one comment to the issue's journal without editing any other field."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_ISSUE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - {"issue_id", "comment", "expected_revision"})
        if extra:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_NOT_AUTHORITY:" + ",".join(extra))
        _check_text_limits(payload)
        issue_id = _text(payload, "issue_id", limit=ISSUE_ID_MAX).strip()
        if not issue_id:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_INVALID:issue_id")
        comment = _text(payload, "comment", limit=ISSUE_COMMENT_MAX)
        if not comment.strip():
            raise AIActionRuntimeError("ISSUE_COMMENT_REQUIRED")
        expected = payload.get("expected_revision")
        if not isinstance(expected, int) or isinstance(expected, bool) or expected < 1:
            raise AIActionRuntimeError("EXPECTED_REVISION_REQUIRED")
        return {
            "issue_id": issue_id,
            "comment": comment,
            "expected_revision": int(expected),
        }

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        _checked_execution(proposal, context)
        scope, auth, api = _binding(context, dependencies, write=True)
        issue_id = str(payload["issue_id"])
        comment = str(payload["comment"])

        def mutation() -> Mapping[str, object]:
            try:
                commented = api.add_comment(
                    scope,
                    issue_id,
                    comment=comment,
                    expected_revision=int(payload["expected_revision"]),
                    auth_context=auth,
                    occurred_at=_occurred_at(dependencies),
                )
            except P6IssuePersistenceError as exc:
                raise AIActionRuntimeError(_refusal_code(exc)) from exc
            stored = _row(commented)
            events = [
                event
                for event in api.history(scope, issue_id, auth_context=auth)
                if _event_type(event) == "commented"
            ]
            last = events[-1] if events else None
            # Proved against the journal rather than asserted: the newest commented entry has to carry
            # this comment text at the revision the register just returned.
            detail = last.get("event", {}).get("detail", {}) if isinstance(last, Mapping) else {}
            return _issue_envelope(
                "issue_comment",
                scope,
                context,
                dependencies,
                {
                    "status": "commented",
                    "issue": stored,
                    "writes_performed": 1,
                    "record_revision": stored.get("record_revision"),
                    "comment_events": len(events),
                    "read_back": {
                        "verified": bool(
                            isinstance(detail, Mapping)
                            and str(detail.get("comment") or "") == comment.strip()
                            and detail.get("record_revision") == stored.get("record_revision")
                        ),
                        "last_comment": last,
                    },
                    "provenance_extra": {
                        "idempotency_key": idempotency_key,
                        "issue_id": issue_id,
                    },
                },
            )

        return _idempotent_write(
            idempotency_store,
            context=context,
            proposal=proposal,
            idempotency_key=idempotency_key,
            operation="issue.comment",
            payload=payload,
            mutation=mutation,
        )

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # A comment moves the row's own revision, so an approval granted at revision n is worthless
        # once the window has written n+1. The register decides that; this only asks it earlier.
        scope, auth, api = _binding(context, dependencies, write=True)
        issue_id = str(payload["issue_id"])
        current = _row(api.get(scope, issue_id, auth_context=auth))
        if current is None:
            raise AIActionRuntimeError("ISSUE_NOT_FOUND")
        if int(current["record_revision"]) != int(payload["expected_revision"]):
            raise AIActionRuntimeError("ISSUE_REVISION_CONFLICT")

    return AIActionToolDefinition(
        tool_name="issue.comment",
        action="update",
        resource_domain="issues",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Propose appending one comment to an issue's journal under its record revision, without "
            "touching any other field. An empty comment is refused with ISSUE_COMMENT_REQUIRED and a "
            "stale revision with ISSUE_REVISION_CONFLICT. The register journals the comment as its own "
            "event, which this answer counts. Waits for human approval."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["issue_id", "comment", "expected_revision"],
            "properties": {
                "issue_id": {"type": "string", "minLength": 1, "maxLength": ISSUE_ID_MAX},
                "comment": {"type": "string", "minLength": 1, "maxLength": ISSUE_COMMENT_MAX},
                "expected_revision": {"type": "integer", "minimum": 1},
            },
        },
    )


def build_issue_delete_tool(
    *,
    dependencies: IssueToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Remove one issue, destructively and revision-pinned, with a journal that survives it."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_ISSUE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - {"issue_id", "expected_revision", "reason"})
        if extra:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_NOT_AUTHORITY:" + ",".join(extra))
        _check_text_limits(payload)
        issue_id = _text(payload, "issue_id", limit=ISSUE_ID_MAX).strip()
        if not issue_id:
            raise AIActionRuntimeError("AI_ACTION_ISSUE_FIELD_INVALID:issue_id")
        expected = payload.get("expected_revision")
        if not isinstance(expected, int) or isinstance(expected, bool) or expected < 1:
            raise AIActionRuntimeError("EXPECTED_REVISION_REQUIRED")
        return {
            "issue_id": issue_id,
            "expected_revision": int(expected),
            "reason": _text(payload, "reason", limit=ISSUE_COMMENT_MAX),
        }

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        _checked_execution(proposal, context)
        scope, auth, api = _binding(context, dependencies, write=True)
        issue_id = str(payload["issue_id"])

        def mutation() -> Mapping[str, object]:
            try:
                stored = api.delete(
                    scope,
                    issue_id,
                    expected_revision=int(payload["expected_revision"]),
                    auth_context=auth,
                    occurred_at=_occurred_at(dependencies),
                )
            except P6IssuePersistenceError as exc:
                raise AIActionRuntimeError(_refusal_code(exc)) from exc
            read_back = _row(api.get(scope, issue_id, auth_context=auth))
            return _issue_envelope(
                "issue_delete",
                scope,
                context,
                dependencies,
                {
                    "status": "deleted",
                    "issue_id": issue_id,
                    # The register's own delete acknowledgement (``p6_issue_api.py:410-415``): it
                    # carries no issue block, so it is reported as what it is rather than unwrapped.
                    "deleted": stored,
                    "writes_performed": 1,
                    "read_back": {
                        "verified": read_back is None,
                        "still_readable": read_back is not None,
                    },
                    "provenance_extra": {
                        "idempotency_key": idempotency_key,
                        "reason": str(payload.get("reason") or ""),
                    },
                },
            )

        return _idempotent_write(
            idempotency_store,
            context=context,
            proposal=proposal,
            idempotency_key=idempotency_key,
            operation="issue.delete",
            payload=payload,
            mutation=mutation,
        )

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # A destructive approval is the one that must not outlive its target: the row has to still be
        # there and still be at the revision the approver was shown, or the grant is void.
        scope, auth, api = _binding(context, dependencies, write=True)
        issue_id = str(payload["issue_id"])
        current = _row(api.get(scope, issue_id, auth_context=auth))
        if current is None:
            raise AIActionRuntimeError("ISSUE_NOT_FOUND")
        if int(current["record_revision"]) != int(payload["expected_revision"]):
            raise AIActionRuntimeError("ISSUE_REVISION_CONFLICT")

    return AIActionToolDefinition(
        tool_name="issue.delete",
        action="delete",
        resource_domain="issues",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Propose deleting one issue by id under its record revision. expected_revision is "
            "mandatory; a stale one is refused with ISSUE_REVISION_CONFLICT and a missing issue with "
            "ISSUE_NOT_FOUND. The register journals the deletion, and this answer reads the record "
            "back to prove it is no longer readable. Destructive; waits for human approval."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["issue_id", "expected_revision"],
            "properties": {
                "issue_id": {"type": "string", "minLength": 1, "maxLength": ISSUE_ID_MAX},
                "expected_revision": {"type": "integer", "minimum": 1},
                "reason": {"type": "string", "maxLength": ISSUE_COMMENT_MAX},
            },
        },
    )


ISSUE_TOOL_NAMES = (
    "issue.list",
    "issue.read",
    "issue.history",
    "issue.create",
    "issue.update",
    "issue.comment",
    "issue.delete",
)


def build_issue_tools(
    *,
    dependencies: IssueToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the issue surface over the deployment's own register, reads first."""

    builders = (
        build_issue_list_tool,
        build_issue_read_tool,
        build_issue_history_tool,
        build_issue_create_tool,
        build_issue_update_tool,
        build_issue_comment_tool,
        build_issue_delete_tool,
    )
    tools = tuple(
        builder(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        for builder in builders
    )
    names = tuple(tool.tool_name for tool in tools)
    if names != ISSUE_TOOL_NAMES:
        raise AIActionRuntimeError("AI_ACTION_ISSUE_TOOL_FAMILY_INCOMPLETE:" + ",".join(names))
    return tools


__all__ = [
    "ISSUE_COMMENT_MAX",
    "ISSUE_DESCRIPTION_MAX",
    "ISSUE_LIST_DEFAULT_LIMIT",
    "ISSUE_LIST_MAX_LIMIT",
    "ISSUE_TOOL_NAMES",
    "ISSUE_WRITE_CONTRACT_VERSION",
    "IssueApiHolder",
    "IssueToolDependencies",
    "build_issue_comment_tool",
    "build_issue_create_tool",
    "build_issue_delete_tool",
    "build_issue_dependencies",
    "build_issue_history_tool",
    "build_issue_list_tool",
    "build_issue_read_tool",
    "build_issue_tools",
    "build_issue_update_tool",
]
