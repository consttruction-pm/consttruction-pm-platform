"""Assistant tools over the served approval-decision plane.

The plane is the one the workbench actually serves: ``EnterpriseWorkbenchStore.record_decision``
writes a row into ``enterprise_approval_decisions`` and moves the approval's own status, and the
same class reads the trail back with ``decisions``. Neither tool here reimplements a guard the
store already owns -- the point of the family is that an assistant answer and a window click
cannot disagree about whether an approval was decided.

Two things make this surface different from the risk register, and both are visible below rather
than asserted in prose:

* The plane is keyed by tenant and approval, never by project. The approval row carries a
  ``project_id`` in its payload and that value is nullable, so the scoping leg has two refusals
  instead of one: an approval that belongs to no project, and an approval that belongs to
  another project. A write authorized against P1 must not land on P2's approval.
* The plane is gated by *roles*, while the assistant family is gated by the per-project
  collaboration permission. ``EnterpriseWorkbenchHttpMiddleware._require_write`` asks the session
  roles and nothing else; ``_checked_write_scope`` in the risk tools asks ``PROJECT_WRITE`` and
  nothing else. This module applies both, because a direct store call bypasses the route.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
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
    ProjectAccessResolver,
    unified_roles,
)
from .backend_p0.models import BackendScope
from .enterprise_workbench_http import (
    ENTERPRISE_READ_ROLES,
    ENTERPRISE_WRITE_ROLES,
    EnterpriseApiError,
    EnterpriseWorkbenchStore,
)

# The contract the served route prints for this collection
# (``enterprise_workbench_http.py:909``). The tools answer with the same string so a client that
# already reads the approvals page sees one contract rather than an assistant-shaped dialect.
DECISIONS_CONTRACT_VERSION = "cubi-enterprise-approval-decisions.v1"
DECISION_WRITE_CONTRACT_VERSION = "cubi-ai-action-decision-write.v1"

# ``record_decision`` accepts exactly these three verbs (``enterprise_workbench_http.py:584``).
# ``request_changes`` is the one the archived Help corpora do not print: the timesheet and
# status-update procedures end in "Click Approve ... or Reject" (engineering-v26 pages.txt:23198,
# :23308), so the third verb is a declared CUBI extension carried by the served store, not a Help
# procedure.
DECISION_VERBS = ("approve", "reject", "request_changes")

# The status each verb writes onto the approval row (``enterprise_workbench_http.py:617``), which is
# also the read-back proof.
DECISION_STATUS_AFTER = {
    "approve": "approved",
    "reject": "rejected",
    "request_changes": "changes_requested",
}

DECISION_RECORD_FIELDS = ("approval_id", "decision", "expected_revision", "reason")
DECISION_READ_FIELDS = ("approval_id",)

# Help basis for the record envelope, same shape as ``RISK_DELETE_FIELD_AUDIT``
# (``ai_action_risk_tools.py:1700-1719``): every field is either printed by an archived procedure
# or declared an extension over the served store, with the store's own line as the reason.
DECISION_RECORD_FIELD_AUDIT: dict[str, dict[str, object]] = {
    "decision": {
        "verdict": "documented",
        "topic": "approving_or_rejecting_timesheets",
        "help_wording": (
            ("approving_or_rejecting_timesheets", "Click Approve to approve the timesheet or Reject to reject it."),
        ),
        "reason": (
            "the printed procedure decides by clicking one of two buttons; the register carries the "
            "chosen verb as a stored value and admits a third, request_changes, that no archived "
            "corpus prints (enterprise_workbench_http.py:584)"
        ),
    },
    "expected_revision": {
        "verdict": "extension",
        "topic": "approving_or_rejecting_timesheets",
        "help_wording": (
            ("approving_or_rejecting_timesheets", "Click Approve to approve the timesheet or Reject to reject it."),
        ),
        "reason": (
            "Help decides whatever is on screen, with no revision input; the store refuses an "
            "absent one (EXPECTED_REVISION_REQUIRED, :582) and a stale one (STALE_REVISION, :603)"
        ),
    },
    "reason": {
        "verdict": "extension",
        "topic": "approving_or_rejecting_status_updates",
        "help_wording": (
            ("approving_or_rejecting_status_updates", "Select one or more status update cards, then click Approve to approve the updates or click"),
        ),
        "reason": (
            "the printed procedure records no note; the store's column is an optional comment "
            "(:610), so a register that journals the reason as part of the decision owns that as a "
            "CUBI-side requirement"
        ),
    },
}

DECISION_UNDOCUMENTED = tuple(
    name for name, entry in DECISION_RECORD_FIELD_AUDIT.items() if entry["verdict"] == "extension"
)


@dataclass
class DecisionToolDependencies:
    """The one store the approvals window writes through, plus this deployment's policy.

    No API service sits between the tools and the store: ``record_decision`` and ``decisions``
    have no other callers under ``src/`` besides the middleware route, so the assistant is the
    plane's second caller and carries its own authority rather than borrowing a service's.
    """

    store: EnterpriseWorkbenchStore
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None
    clock: Callable[[], datetime] | None = None


def _auth_context(
    context: AIActionRuntimeContext, dependencies: DecisionToolDependencies
) -> AuthorizationContext:
    context.validate()
    auth = AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
        account_type=context.account_type,
    )
    resolver = dependencies.project_access
    if resolver is not None:
        auth = auth.with_grant(
            resolver.grant_for(context.tenant_id, context.project_id, context.subject_id)
        )
    return auth


def _session(context: AIActionRuntimeContext) -> BackendScope:
    """Tenant, project and revision from the authenticated session, never the payload."""

    if not context.project_id.strip():
        raise AIActionRuntimeError("DECISION_PROJECT_SCOPE_REQUIRED")
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("DECISION_PROJECT_REVISION_INVALID") from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError("DECISION_PROJECT_REVISION_INVALID")
    return BackendScope(context.tenant_id, context.project_id, revision)


def _checked_roles(context: AIActionRuntimeContext, *, write: bool) -> None:
    """The plane's own gate, applied here because the tools bypass the route that runs it.

    ``_require_read``/``_require_write`` (``enterprise_workbench_http.py:991``/``:997``) test
    ``unified_roles(roles)`` against ``ENTERPRISE_READ_ROLES``/``ENTERPRISE_WRITE_ROLES``
    (``:45``/``:46``). ``unified_roles`` is what makes a session that still carries a legacy
    ``enterprise_*`` token pass, so the tools call the same function rather than comparing the
    raw set, which would refuse a user the served page admits.
    """

    allowed = ENTERPRISE_WRITE_ROLES if write else ENTERPRISE_READ_ROLES
    if not unified_roles(context.roles) & allowed:
        raise AIActionRuntimeError(
            "DECISION_WRITE_DENIED" if write else "DECISION_READ_DENIED"
        )


def _checked_write_scope(
    context: AIActionRuntimeContext, dependencies: DecisionToolDependencies
) -> tuple[BackendScope, AuthorizationContext]:
    scope = _session(context)
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
        raise AIActionRuntimeError("DECISION_WRITE_NOT_AUTHORIZED")
    _checked_roles(context, write=True)
    return scope, auth


def _checked_scope(
    context: AIActionRuntimeContext, dependencies: DecisionToolDependencies
) -> tuple[BackendScope, AuthorizationContext]:
    scope = _session(context)
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
        raise AIActionRuntimeError("DECISION_NOT_AUTHORIZED")
    _checked_roles(context, write=False)
    return scope, auth


def _approval(
    dependencies: DecisionToolDependencies, scope: BackendScope, approval_id: str
) -> dict[str, Any]:
    """The approval row, with the store's own error codes surfaced rather than re-named.

    ``get`` raises 404 ``ENTERPRISE_RECORD_NOT_FOUND`` both for a row that never existed and for
    a soft-deleted one (``:350``/``:352``); the assistant passes that code through so the answer
    is the plane's verdict, not a paraphrase of it.
    """

    try:
        return dependencies.store.get(scope.tenant_id, "approvals", approval_id)
    except EnterpriseApiError as exc:
        raise AIActionRuntimeError(exc.code) from exc


def _scoped_to_project(approval: Mapping[str, object], scope: BackendScope) -> None:
    project_id = approval.get("project_id")
    if project_id in (None, ""):
        # ``approvals.ts:54`` writes ``newProject.value || null``: an approval can belong to no
        # project. That is a distinct refusal from a mismatch, because a mismatch is somebody
        # else's row while this one is nobody's, and only the first is a scoping attack.
        raise AIActionRuntimeError("DECISION_APPROVAL_UNSCOPED")
    if str(project_id) != scope.project_id:
        raise AIActionRuntimeError("DECISION_APPROVAL_SCOPE_MISMATCH")


def _decision_envelope(
    kind: str,
    scope: BackendScope,
    context: AIActionRuntimeContext,
    idempotency_key: str,
    approval: Mapping[str, object],
    extra: Mapping[str, object],
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "contract_version": DECISION_WRITE_CONTRACT_VERSION,
        "kind": kind,
        "decisions_contract": DECISIONS_CONTRACT_VERSION,
        "scope": {"tenant_id": scope.tenant_id, "project_id": scope.project_id},
        "approval": {
            "approval_id": approval.get("record_id"),
            "status": approval.get("status"),
            "revision": approval.get("revision"),
            "title": approval.get("title"),
        },
        "writes_performed": 1,
        "status_transitions": {
            verb: DECISION_STATUS_AFTER[verb] for verb in sorted(DECISION_STATUS_AFTER)
        },
        "help_basis": {
            "fields": {
                name: dict(entry) for name, entry in DECISION_RECORD_FIELD_AUDIT.items()
            },
            "cubi_extension": list(DECISION_UNDOCUMENTED),
        },
        "provenance": {
            "service": "enterprise-workbench-store",
            "service_contract": DECISIONS_CONTRACT_VERSION,
            "actor_id": context.subject_id,
            "idempotency_key": idempotency_key,
        },
    }
    body.update(extra)
    return body


def build_decision_read_tool(
    *,
    dependencies: DecisionToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """The decision trail of one approval in the assistant's scoped project."""

    def validate_payload(payload: Mapping[str, object]) -> dict[str, object]:
        if not isinstance(payload, Mapping):
            raise ValueError("DECISION_READ_PAYLOAD_INVALID")
        extra = sorted(set(payload) - set(DECISION_READ_FIELDS))
        if extra:
            raise ValueError("DECISION_READ_FIELD_NOT_ALLOWED")
        if payload.get("approval_id") in (None, ""):
            raise ValueError("DECISION_READ_FIELD_REQUIRED")
        return {"approval_id": str(payload["approval_id"]).strip()}

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        scope, _auth = _checked_scope(context, dependencies)
        _scoped_to_project(_approval(dependencies, scope, str(payload["approval_id"])), scope)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        scope, _auth = _checked_scope(context, dependencies)
        approval_id = str(payload["approval_id"])
        approval = _approval(dependencies, scope, approval_id)
        _scoped_to_project(approval, scope)
        # ``decisions`` keys on tenant and approval only, so the narrowing above is the tool's,
        # not the store's; the newest-first order and the seven published keys are the store's.
        items = list(dependencies.store.decisions(scope.tenant_id, approval_id))
        return {
            "contract_version": DECISIONS_CONTRACT_VERSION,
            "scope": {"tenant_id": scope.tenant_id, "project_id": scope.project_id},
            "approval_id": approval_id,
            "approval_status": approval.get("status"),
            "approval_revision": approval.get("revision"),
            "items": items,
            "count": len(items),
            "provenance": {
                "service": "enterprise-workbench-store",
                "actor_id": context.subject_id,
                "idempotency_key": idempotency_key,
            },
        }

    return AIActionToolDefinition(
        tool_name="decision.read",
        action="read",
        resource_domain="decision",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "List the recorded approve/reject decisions for one approval in the project the "
            "assistant is scoped to, newest first, with the revision each decision pinned and the "
            "comment it carried. An approval belonging to another project, or to none, is refused "
            "rather than listed, and the rows are the workbench's own."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["approval_id"],
            "properties": {"approval_id": {"type": "string", "minLength": 1}},
        },
    )


def build_decision_record_tool(
    *,
    dependencies: DecisionToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Record one decision on an approval, as a proposal, pinned to the revision it was read at."""

    def validate_payload(payload: Mapping[str, object]) -> dict[str, object]:
        if not isinstance(payload, Mapping):
            raise ValueError("DECISION_RECORD_PAYLOAD_INVALID")
        extra = sorted(set(payload) - set(DECISION_RECORD_FIELDS))
        if extra:
            raise ValueError("DECISION_RECORD_FIELD_NOT_ALLOWED")
        for key in ("approval_id", "decision", "expected_revision"):
            if payload.get(key) in (None, ""):
                raise ValueError("DECISION_RECORD_FIELD_REQUIRED")
        verb = str(payload["decision"]).strip()
        if verb not in DECISION_VERBS:
            raise ValueError("DECISION_INVALID")
        revision = payload["expected_revision"]
        # The store checks the type before it compares and does not coerce a digit string (:581).
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise ValueError("EXPECTED_REVISION_REQUIRED")
        reason = payload.get("reason")
        if reason is not None and not isinstance(reason, str):
            raise ValueError("DECISION_RECORD_TEXT_FIELD_INVALID")
        return {
            "approval_id": str(payload["approval_id"]).strip(),
            "decision": verb,
            "expected_revision": int(revision),
            "reason": (reason or "").strip(),
        }

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        scope, _auth = _checked_write_scope(context, dependencies)
        approval = _approval(dependencies, scope, str(payload["approval_id"]))
        _scoped_to_project(approval, scope)
        if int(approval["revision"]) != int(payload["expected_revision"]):
            # The proposal must describe the approval as it now stands. The store compares again
            # inside its own transaction (:602), so this is an early refusal, not the guard.
            raise AIActionRuntimeError("STALE_REVISION")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("DECISION_TOOL_SCOPE_MISMATCH")
        scope, _auth = _checked_write_scope(context, dependencies)
        approval_id = str(payload["approval_id"])
        approval = _approval(dependencies, scope, approval_id)
        _scoped_to_project(approval, scope)
        try:
            decision = dependencies.store.record_decision(
                scope.tenant_id,
                approval_id,
                {
                    "decision": str(payload["decision"]),
                    "expected_revision": int(payload["expected_revision"]),
                    "comment": str(payload.get("reason") or ""),
                },
                actor_id=context.subject_id,
                # The store rejects any replay of a key under this approval (:598-601), so the
                # key comes from the AI-action execution that was approved, never from a hash of
                # the payload: a re-approved proposal must stay writable.
                idempotency_key=f"cubi-ai-action:{idempotency_key}",
            )
        except EnterpriseApiError as exc:
            raise AIActionRuntimeError(exc.code) from exc
        after = _approval(dependencies, scope, approval_id)
        expected_status = DECISION_STATUS_AFTER[str(payload["decision"])]
        if (
            str(after.get("status")) != expected_status
            or int(after.get("revision", -1)) != int(payload["expected_revision"]) + 1
        ):
            # The store writes its UPDATE with ``AND revision=?`` and discards the cursor
            # (:624-636), so a concurrent bump leaves the decision row, the idempotency row and
            # the audit entry behind while the approval never moved. Reporting success would be a
            # claim the row does not support; the read-back is what turns it into a refusal.
            raise AIActionRuntimeError("DECISION_STATUS_READ_BACK_FAILED")
        return _decision_envelope(
            "decision_recorded",
            scope,
            context,
            idempotency_key,
            after,
            {
                "decision": dict(decision),
                "read_back": {
                    "verified": True,
                    "status": after.get("status"),
                    "revision": after.get("revision"),
                },
                "approval_id": approval_id,
                "revision_before": int(payload["expected_revision"]),
                "reason": str(payload.get("reason") or ""),
            },
        )

    return AIActionToolDefinition(
        tool_name="decision.record",
        action="create",
        resource_domain="decision",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to approve or reject one approval in the scoped project, pinned to "
            "the revision it was read at. A stale or replayed decision is refused by the "
            "workbench's own guards, the approval moves to the status that verb implies, and the "
            "comment is journalled with it."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["approval_id", "decision", "expected_revision"],
            "properties": {
                "approval_id": {"type": "string", "minLength": 1},
                "decision": {"type": "string", "enum": list(DECISION_VERBS)},
                "expected_revision": {"type": "integer", "minimum": 1},
                "reason": {"type": "string"},
            },
        },
    )


def build_decision_dependencies(
    *,
    enterprise_store: EnterpriseWorkbenchStore,
    authorization_policy: AuthorizationPolicy,
    project_access: ProjectAccessResolver | None = None,
    clock: Callable[[], datetime] | None = None,
) -> DecisionToolDependencies:
    """Compose over the store the caller already owns, and run no statement here.

    On the deployed runtime this builder runs while the WSGI app is assembled, outside any
    request, where ``RequestConnection`` refuses everything; the store's constructor only assigns
    the connection (``enterprise_workbench_http.py:173-174``) and the four relations arrive with
    ``MigrationStep(15, "reference-enterprise")`` -> ``initialize_reference_enterprise_schema``
    -> ``PostgresEnterpriseWorkbenchStore.initialize()`` (``importing/reference_postgres.py:295``).
    A builder that called ``initialize()`` here would break the boot.
    """

    return DecisionToolDependencies(
        store=enterprise_store,
        authorization_policy=authorization_policy,
        project_access=project_access,
        clock=clock,
    )


def build_decision_tools(
    *,
    dependencies: DecisionToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the decision surface over the deployment's own workbench store."""

    connection = getattr(transaction_manager, "connection", None)
    store_connection = getattr(dependencies.store, "connection", None)
    if connection is None or store_connection is not connection:
        # The Postgres store never commits (_commit_enabled = False, :712): the caller owns the
        # transaction, so the decision and the journal that describes it are only the same fact if
        # they are the same connection. Same rule the risk family states for its read-back.
        raise AIActionRuntimeError("AI_ACTION_DECISION_TOOL_TRANSACTION_CONNECTION_MISMATCH")
    return (
        build_decision_read_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_decision_record_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
    )


DECISION_TOOL_BUILDERS = (build_decision_read_tool, build_decision_record_tool)
