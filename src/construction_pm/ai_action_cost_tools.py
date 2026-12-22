"""What a project's expenses and cost accounts say, over the canonical Cost API it already has.

Unlike the eleven capabilities of ``AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md`` §5, ``cost.read`` is not
a roadmap stage item: the eleven are delivered, and this family is the same kind of extension the
document, audit, knowledge, progress, activity, workspace and schedule families were - a surface the
platform already answers in the browser that the assistant could not reach. Its authority is Help
v26 rather than a stage row, and the record says so.

Help gives this family its shape. G57529-01 page 32: "Each expense has a budgeted or planned cost,
actual cost, and estimated remaining cost", and the same page states the abstention this module
inherits ("P6 Professional does not include expenses when leveling resources"). G57535-02 page 23
gives the formula - "Remaining Cost = Budgeted or Planned Cost - Actual Cost" - which the canonical
layer already applies at its write boundary (:meth:`construction_pm.cost_persistence.Expense.with_costs_resolved`,
``cost_persistence.py:215``), so no arithmetic appears below. G57535-02 page 58 names the three
accrual values the store validates against ``ACCRUAL_TYPES`` (``cost_persistence.py:20``).

The one service is ``construction_pm.cost_api.CostAPI`` - the object ``production_runtime.py``
composes and the ``/api/.../cost`` routes answer from, passed in whole by each surface rather than
rebuilt here. Four modes, each a distinct question the Cost API already has a method for:

* ``expenses`` - :meth:`CostAPI.list_expenses`, with its own four filters;
* ``expense`` - :meth:`CostAPI.read_expense` for one ``expense_id``;
* ``summary`` - :meth:`CostAPI.summary`, the per-currency triple plus ``expense_count``;
* ``accounts`` - :meth:`CostAPI.list_accounts`, the Enterprise cost-account tree.

Three honesty rules the payload carries rather than hides.

Amounts are the API's own ``money_text`` strings, copied through, and ``None`` stays ``None``: a
blank Planned Cost is an unanswered field in P6, not zero, and turning it into ``"0.00"`` here would
invent a number the project never carried.

A Cost API refusal does not raise - it *returns* an error dict (``_error``, ``cost_api.py:459``) that
is shaped like a result. So every call below is inspected for that shape, and an error is surfaced as
a refusal carrying the API's own ``code``/``category``/``retryable`` rather than being mistaken for an
empty answer. ``expenses: []`` means "this project has no expenses"; a refusal means the read was
denied, malformed or unauthorised, and only the second one is an abstention.

What is not covered is named in ``omitted_surfaces`` rather than left to inference: the two history
reads (:meth:`CostAPI.expense_history`, :meth:`CostAPI.account_history`), the budget side
(:class:`construction_pm.budget_api.BudgetAPI`'s spending plan) and the activity-level cost columns.
History belongs to ``audit.read``, which is mounted and answers it.

``action="read"`` and no approval, like the schedule and progress reads: this module cannot write, and
a caller that asks it to is refused by name instead of having the field ignored.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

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
)
from .cost_api import COST_API_VERSION, CostAPI
from .cost_persistence import ACCRUAL_TYPES, EXPENSE_CATEGORIES

COST_TOOL_NAMES = ("cost.read",)

COST_READ_CONTRACT_VERSION = "ai-cost-read.v1"

# One mode per Cost API read method; nothing here composes two of them into a new number.
COST_READ_MODES = ("expenses", "expense", "summary", "accounts")

_ALLOWED_FIELDS = frozenset(
    {"mode", "expense_id", "category", "cost_account_id", "activity_id", "search", "limit"}
)

# The bounded page is this module's doing, not the store's: list_expenses takes no limit, so an
# unbounded copy would paste a project's whole expense ledger into a chat answer.
DEFAULT_EXPENSE_ROWS = 25
MAX_EXPENSE_ROWS = 100
MAX_ACCOUNT_ROWS = 200

# Fields a write-shaped request tends to carry. create_expense/update_expense/delete_expense exist on
# the same service, which is precisely why a read tool refuses them by name rather than dropping them.
_WRITE_SHAPED_WORDS = (
    "add",
    "apply",
    "create",
    "delete",
    "edit",
    "post",
    "record",
    "remove",
    "save",
    "set",
    "update",
    "write",
)

_SESSION_CODE = "AI_ACTION_COST_READ_SESSION_REQUIRED"
_SCOPE_CODE = "AI_ACTION_COST_READ_SCOPE_MISMATCH"

_HELP_CONTRACT = (
    "G57529-01 page 32 (expense triple; expenses excluded from leveling) + G57535-02 page 23 "
    "(Remaining Cost = Budgeted or Planned Cost - Actual Cost) + G57535-02 page 58 "
    "(accrual type: Start of Activity / End of Activity / Uniform Over Activity)"
)

_OMITTED_SURFACES = {
    "expense_history": "audit.read",
    "account_history": "audit.read",
    "spending_plan": "not mounted (BudgetAPI.spending_plan)",
    "activity_cost_columns": "not mounted (activity.read carries schedule fields only)",
}


@dataclass(frozen=True)
class CostReadDependencies:
    """The deployment's own Cost API, the policy that gates it, and the grant source.

    ``cost_api`` is required rather than optional because every mode reads it: a surface without the
    composed Cost API gets no ``cost.read`` at all, which is the rule the schedule and progress
    families already follow - an id that can only refuse is worse than an absent id.
    """

    cost_api: CostAPI
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None


def _auth_context(
    context: AIActionRuntimeContext, deps: CostReadDependencies
) -> AuthorizationContext:
    context.validate()
    auth = AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
        account_type=context.account_type,
    )
    resolver = deps.project_access
    if resolver is not None:
        auth = auth.with_grant(
            resolver.grant_for(context.tenant_id, context.project_id, context.subject_id)
        )
    return auth


def _checked_scope(
    context: AIActionRuntimeContext, deps: CostReadDependencies
) -> AuthorizationContext:
    """Server-side identity, membership and the project read grant; no scope in the payload."""

    auth = _auth_context(context, deps)
    if not deps.authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
        raise AIActionRuntimeError("AI_ACTION_COST_READ_NOT_AUTHORIZED")
    return auth


def _identifier(value: object, code: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(code)
    return value.strip()


def _session_id(context: AIActionRuntimeContext) -> str:
    session_id = getattr(context, "session_id", None)
    if not isinstance(session_id, str) or not session_id.strip():
        raise AIActionRuntimeError(_SESSION_CODE)
    return session_id.strip()


def _checked_execution(
    proposal: AIActionProposal, context: AIActionRuntimeContext
) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError(_SCOPE_CODE)


def _refuse_write_shaped_fields(extra: list[str]) -> None:
    write_shaped = [
        name for name in extra if any(word in name.lower() for word in _WRITE_SHAPED_WORDS)
    ]
    if write_shaped:
        raise AIActionRuntimeError(
            "AI_ACTION_COST_READ_WRITE_FIELD_UNSUPPORTED:" + ",".join(write_shaped)
        )
    raise AIActionRuntimeError("AI_ACTION_COST_READ_PAYLOAD_INVALID:" + ",".join(extra))


def _envelope(
    deps: CostReadDependencies, context: AIActionRuntimeContext, *, mode: str
) -> dict[str, Any]:
    """The frame every answer carries, so a cost read is attributable to one session and one scope."""

    return {
        "contract_version": COST_READ_CONTRACT_VERSION,
        "kind": "cost_read",
        "status": "read",
        "mode": mode,
        "scope": {"tenant_id": context.tenant_id, "project_id": context.project_id},
        "source_contract_version": COST_API_VERSION,
        "expenses": [],
        "expense": None,
        "currencies": [],
        "cost_accounts": [],
        "row_count_total": None,
        "truncated": False,
        "omitted_surfaces": dict(_OMITTED_SURFACES),
        "refusal": None,
        "provenance": {
            "services": {"cost_api": type(deps.cost_api).__name__},
            "actor_id": context.subject_id,
            "session_id": _session_id(context),
            "caller_project_revision_id": context.project_revision_id,
            # Stated because it is the claim a reader will otherwise make: these are the store's
            # numbers, passed through. Nothing below adds, subtracts or rounds.
            "amounts_recomputed": False,
            "writes_performed": 0,
            "help_contract": _HELP_CONTRACT,
        },
    }


def _refused(
    envelope: dict[str, Any], category: str, code: str, message: str, *, retryable: bool
) -> dict[str, Any]:
    envelope["status"] = "refused"
    envelope["refusal"] = {
        "category": category,
        "code": code,
        "message": message,
        "retryable": retryable,
    }
    return envelope


def _is_error_payload(result: Mapping[str, Any]) -> bool:
    """Cost API refusals come back as dicts, not exceptions (``cost_api.py:459``).

    The discriminator is the pair the error shape always carries together and no success shape does:
    ``code`` and ``category``. Checking for the absence of one list key instead would misfire on a
    legitimate empty answer, which is the exact confusion this function exists to prevent.
    """

    return isinstance(result, Mapping) and "code" in result and "category" in result


def _carry_error(envelope: dict[str, Any], result: Mapping[str, Any]) -> dict[str, Any]:
    return _refused(
        envelope,
        str(result.get("category") or "state"),
        str(result.get("code") or "COST_API_ERROR"),
        str(result.get("message") or ""),
        retryable=bool(result.get("retryable") or False),
    )


def _bounded_rows(result: Mapping[str, Any], key: str, cap: int) -> tuple[list[dict[str, Any]], int, bool]:
    rows = [dict(row) for row in (result.get(key) or ()) if isinstance(row, Mapping)]
    return rows[:cap], len(rows), len(rows) > cap


def build_cost_read_tool(
    *,
    deps: CostReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read a project's expenses, one expense, its per-currency totals, or its cost accounts."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("AI_ACTION_COST_READ_PAYLOAD_INVALID")
        extra = sorted(set(payload) - _ALLOWED_FIELDS)
        if extra:
            _refuse_write_shaped_fields(extra)
        validated: dict[str, object] = {}
        mode = payload.get("mode")
        if mode is None:
            mode = "expenses"
        mode = _identifier(mode, "AI_ACTION_COST_READ_MODE_INVALID")
        if mode not in COST_READ_MODES:
            raise AIActionRuntimeError("AI_ACTION_COST_READ_MODE_INVALID:" + mode)
        validated["mode"] = mode

        for field in ("expense_id", "category", "cost_account_id", "activity_id", "search"):
            value = payload.get(field)
            if value is None:
                continue
            if field == "search":
                validated[field] = str(value)
                continue
            validated[field] = _identifier(
                value, f"AI_ACTION_COST_READ_{field.upper()}_INVALID"
            )

        if mode == "expense" and "expense_id" not in validated:
            raise AIActionRuntimeError("AI_ACTION_COST_READ_EXPENSE_ID_REQUIRED")
        if mode != "expense" and "expense_id" in validated:
            raise AIActionRuntimeError("AI_ACTION_COST_READ_EXPENSE_ID_NOT_APPLICABLE:" + mode)
        if mode in ("summary", "accounts"):
            # Both are whole-project reads whose filters are part of the request they belong to;
            # accepting them here would advertise a narrowing the service does not implement.
            for field in ("category", "cost_account_id", "activity_id", "search", "limit"):
                if field in validated:
                    raise AIActionRuntimeError(
                        f"AI_ACTION_COST_READ_FILTER_NOT_APPLICABLE:{mode}:{field}"
                    )
        if payload.get("limit") is not None:
            limit = payload["limit"]
            if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
                raise AIActionRuntimeError("AI_ACTION_COST_READ_LIMIT_INVALID")
            if limit > MAX_EXPENSE_ROWS:
                raise AIActionRuntimeError(f"AI_ACTION_COST_READ_LIMIT_INVALID:{limit}")
            validated["limit"] = limit

        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        context.validate()
        _session_id(context)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        context.validate()
        _checked_execution(proposal, context)
        auth = _checked_scope(context, deps)
        mode = str(payload["mode"])
        envelope = _envelope(deps, context, mode=mode)
        cost = deps.cost_api
        tenant_id = context.tenant_id
        project_id = context.project_id

        def call(name: str, **kwargs: Any) -> Mapping[str, Any]:
            method = getattr(cost, name)
            return method(tenant_id=tenant_id, project_id=project_id, context=auth, **kwargs)

        if mode == "expense":
            result = call("read_expense", expense_id=str(payload["expense_id"]))
            if _is_error_payload(result):
                return _carry_error(envelope, result)
            if not isinstance(result, Mapping) or "expense_id" not in result:
                raise AIActionRuntimeError("AI_ACTION_COST_READ_SHAPE_UNKNOWN")
            envelope["expense"] = dict(result)
            envelope["row_count_total"] = 1
            return envelope

        if mode == "summary":
            result = call("summary")
            if _is_error_payload(result):
                return _carry_error(envelope, result)
            rows, total, truncated = _bounded_rows(result, "currencies", MAX_ACCOUNT_ROWS)
            envelope["currencies"] = rows
            envelope["row_count_total"] = total
            envelope["truncated"] = truncated
            return envelope

        if mode == "accounts":
            result = call("list_accounts")
            if _is_error_payload(result):
                return _carry_error(envelope, result)
            rows, total, truncated = _bounded_rows(result, "cost_accounts", MAX_ACCOUNT_ROWS)
            envelope["cost_accounts"] = rows
            envelope["row_count_total"] = total
            envelope["truncated"] = truncated
            # The tree is flat here on purpose: _account carries parent_account_id, and re-parenting
            # it into a hierarchy would be this module's structure rather than the store's.
            envelope["account_shape"] = "flat_with_parent_ids"
            return envelope

        filters = {
            key: payload[key]
            for key in ("category", "cost_account_id", "activity_id", "search")
            if payload.get(key) is not None
        }
        result = call("list_expenses", **filters)
        if _is_error_payload(result):
            return _carry_error(envelope, result)
        cap = int(payload.get("limit") or DEFAULT_EXPENSE_ROWS)
        rows, total, truncated = _bounded_rows(result, "expenses", cap)
        envelope["expenses"] = rows
        envelope["row_count_total"] = total
        envelope["truncated"] = total > cap
        envelope["filters_applied"] = filters
        envelope["accrual_vocabulary"] = list(ACCRUAL_TYPES)
        # Named so a caller can see that its typo'd category matched nothing rather than that the
        # project holds no such cost: the filter is the store's own, validated against this tuple.
        envelope["category_vocabulary"] = list(EXPENSE_CATEGORIES)
        return envelope

    return AIActionToolDefinition(
        tool_name="cost.read",
        action="read",
        resource_domain="cost",
        requires_human_approval=False,
        validate_payload=validate_payload,
        execute=execute,
        validate_scope=validate_scope,
        description=(
            "Read a project's expenses (budgeted/planned, actual and remaining cost), one expense "
            "by id, the per-currency summary, or the cost accounts - through the deployment's own "
            "Cost API. Read-only: it never computes, posts or edits a cost."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "mode": {"type": "string", "enum": list(COST_READ_MODES)},
                "expense_id": {"type": "string"},
                "category": {"type": "string"},
                "cost_account_id": {"type": "string"},
                "activity_id": {"type": "string"},
                "search": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_EXPENSE_ROWS},
            },
            "required": [],
        },
    )


def build_cost_tools(
    *,
    dependencies: CostReadDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Register ``cost.read`` only over the Cost API this composition actually has."""

    if dependencies.cost_api is None:
        return ()
    return (
        build_cost_read_tool(
            deps=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
    )


__all__ = [
    "COST_READ_CONTRACT_VERSION",
    "COST_READ_MODES",
    "COST_TOOL_NAMES",
    "CostReadDependencies",
    "build_cost_read_tool",
    "build_cost_tools",
]
