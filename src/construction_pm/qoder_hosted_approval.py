"""§10/§11 - the hosted connector cannot execute a write that no human approved.

Every write contract this platform advertises declares ``approval_mode="human"`` and
``service_binding="ai_action_runtime.propose:<id>"``, and ``CapabilityContract.validate``
(``ai_gateway.py:262-269``) refuses to register one that does not. Until this module, the binding
was a string nothing read: ``qoder_capability_registration._make_executor`` built an
``AIActionProposal`` in a local variable and called ``tool.execute`` with it in the same breath, so
a ``tools/call`` over MCP mutated the project with no proposal row, no decision, no distinct
approver and no ``decided_by`` in the audit trail. The gateway checked approval only at
registration (``contract.validate()`` is called from ``CapabilityRegistry.register``, never on the
invoke path), so the promise held in ``tools/list`` and nowhere else.

The fix is composition, not a second engine. ``AIActionRuntime`` already owns the whole approval
lifecycle - ``propose`` records a durable ``ai_action_proposals`` row scoped to tenant/project and
runs the grant check, ``decide`` is the only way a record reaches ``approved`` and is policy-gated
(``AIActionApprovalPolicy.requires_distinct_approver``, ``AI_ACTION_HUMAN_APPROVAL_REQUIRED``),
``execute`` moves ``approved -> executing -> executed`` through a compare-and-set and re-checks the
grant, the revision and the scope immediately before the first mutation, and an interrupted
execution is left ``uncertain`` rather than replayable. This gate *calls* that machinery and adds
the four things a connector specifically needs and the runtime has no opinion about:

* **Binding.** An approval authorizes exactly one ``(tenant, project, subject, tool, action,
  validated payload, revision)`` tuple. ``intent_digest`` is that tuple hashed, and it is both the
  proposal's ``idempotency_key`` and what a redemption is checked against, so an approval cannot be
  carried to another argument set, another project, another user or a newer revision.
* **Expiry.** The durable record carries ``updated_at`` but no lifetime; ``approval_ttl_seconds``
  is a connector policy that a decision left sitting in the register cannot be redeemed forever.
* **Single use.** A consumed proposal answers from its stored result instead of running the
  mutation a second time, and an explicitly referenced proposal that is no longer ``approved`` is
  refused by code rather than silently re-proposed.
* **Where the decision may come from.** This module exposes no ``decide``. An MCP caller can
  propose, and can redeem a proposal a human approved on the human-facing surface
  (``POST /api/projects/<id>/ai/actions/proposals/<proposal_id>/decision`` in
  ``http/project_lifecycle_routes.py:11502``, which is the same store in preview and in the
  deployment). A host cannot approve its own write by sending a flag, because there is no flag to
  send: ``params._meta["io.cubi/approval"]`` only *names* a record whose ``status`` and
  ``decided_by`` columns decide.

Reads are untouched. ``side_effect == "none"`` keeps the direct executor, so the 68 ids a host can
already call answer exactly as they did - this is a gate on writes, not a new round-trip.

Fail-closed by construction: an approval-requiring tool registered without a gate raises
``AI_ACTION_APPROVAL_SURFACE_UNAVAILABLE`` when invoked, so a composition that forgets the gate
loses its writes instead of quietly keeping the bypass.
"""

from __future__ import annotations

import contextlib
import contextvars
import hashlib
import json
from collections.abc import Iterator, Mapping
from datetime import datetime, timedelta, timezone
from typing import Any

from .ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionStoredProposal,
    AIActionToolDefinition,
    gateway_refusal_code,
)
from .ai_gateway import (
    AIGatewayError,
    CapabilityContract,
    CapabilityExecutor,
    GatewayPrincipal,
)

#: How long an ``approved`` proposal stays redeemable on the connector surface. Chosen to outlast a
#: human reading the review panel in one sitting and to be far shorter than the lifetime of the
#: arguments, which a model may otherwise hold in context for a whole session.
DEFAULT_APPROVAL_TTL_SECONDS = 900

#: MCP ``tools/call`` params key that names a proposal to redeem. It is transport metadata, not a
#: tool argument, so no ``input_schema`` in the registry grows a field the model could set.
APPROVAL_META_KEY = "io.cubi/approval"

#: ``kind`` of the answer a write gives while it waits for a human. Mirrors
#: ``AIAssistantTurnResult(kind="action_proposal")`` in ``ai_assistant_orchestration.py:320`` so the
#: native assistant and the connector describe the same state with the same word.
PENDING_KIND = "approval_required"

#: The keys ``_pending_answer`` puts in that answer, typed the way
#: ``ai_action_output_schemas.py`` types them. ``write_catalog`` merges these into every write-class
#: contract so the pending channel is a documented outcome and not a schema escape.
PENDING_SCHEMA: Mapping[str, Mapping[str, object]] = {
    "contract_version": {"type": "string"},
    "kind": {"type": "string"},
    "status": {"type": "string"},
    "tool_name": {"type": "string"},
    "action": {"type": "string"},
    "requires_human_approval": {"type": "boolean"},
    "project_revision_id": {"type": "string"},
    "proposal_id": {"type": "string"},
    "intent_digest": {"type": "string"},
    "requested_by": {"type": "string"},
    "decided_by": {"type": "string"},
    "expires_at": {"type": "string"},
    "next_step": {"type": "string"},
    "payload_keys": {"type": "array", "items": {"type": "string"}},
}

# ``gateway.invoke`` hands the executor exactly four arguments, so a per-call value the transport
# knows and the tool schema must not carry has to travel beside the call. A ContextVar rather than a
# module global: an async task inherits a copy and a fresh thread starts empty, so a missing or
# leaked reference can only ever read ``None`` - which means "no approval named", never someone
# else's.
_approval_reference: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "cubi_hosted_approval_reference", default=None
)
# The principal the Gateway authorized for *this* invocation, read back by
# ``GatewayAuthorizerAIActionAdapter`` so the runtime's grant check asks the platform's one
# authorization question instead of consulting a second list of who may do what.
_live_principal: contextvars.ContextVar[GatewayPrincipal | None] = contextvars.ContextVar(
    "cubi_hosted_live_principal", default=None
)


def approval_reference() -> str | None:
    """The proposal id this call offered to redeem, or ``None`` when it offered none."""

    return _approval_reference.get()


@contextlib.contextmanager
def hosted_approval_reference(reference: object) -> Iterator[None]:
    """Bind one ``tools/call``'s ``_meta`` value to the executor that runs underneath it.

    Anything that is not a non-blank, reasonably short string is *dropped* rather than forwarded:
    a malformed reference must read as "no approval named" (which refuses the write) instead of
    reaching the store as a lookup key, and a host that invents an id gets the same answer as one
    that names nothing.
    """

    value: str | None = None
    if isinstance(reference, str) and reference.strip() and len(reference) <= 200:
        value = reference.strip()
    token = _approval_reference.set(value)
    try:
        yield
    finally:
        _approval_reference.reset(token)


def canonical_json(payload: Mapping[str, object]) -> str:
    """The one spelling of an argument set the digest is taken from.

    Sorted keys and no whitespace, because two hosts that order the same object differently must
    redeem the same approval - and because ``json.dumps`` is what proves the payload is still plain
    JSON at the point of binding.
    """

    try:
        return json.dumps(
            dict(payload), sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise AIGatewayError("AI_ACTION_APPROVAL_PAYLOAD_UNENCODABLE") from exc


def intent_digest(
    *,
    tenant_id: str,
    project_id: str,
    subject_id: str,
    tool_name: str,
    action: str,
    revision_id: str,
    payload: Mapping[str, object],
) -> str:
    """Hash of the exact tuple an approval authorizes.

    Every field is a *server-side* value: the scope comes from the authenticated principal, the
    verb and the tool name from the registered definition, the revision from the session, and the
    payload from the validator - never from a key the host may invent.
    """

    material = canonical_json(
        {
            "tenant_id": tenant_id,
            "project_id": project_id,
            "subject_id": subject_id,
            "tool_name": tool_name,
            "action": action,
            "revision_id": revision_id,
            "payload": dict(payload),
        }
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


class GatewayAuthorizerAIActionAdapter:
    """Answer the runtime's grant question with the decision the platform already owns.

    Two different subjects ask, and they are answered by two different existing authorities:

    * The **connector caller**, whose principal this process set for the duration of one
      invocation, is decided by the same ``EngineeringGatewayAuthorizer`` and the same contract the
      Gateway used to let the call through at ``ai_gateway.py:605``. Nothing new decides who may
      act, and a grant revoked between the approval and the retry is refused again here - the
      runtime re-checks immediately before the first mutation, so the connector cannot carry a write
      on a permission that has since been withdrawn.
    * Any **other subject** - in the deployment, the human whose approval this record carries,
      decided through the application's own surface - is passed to ``delegate``, which is the
      composition's real adapter (``PostgresAIPermissionAdapter`` in production). The connector
      itself never calls ``decide``, so on this surface the delegate is never consulted by a model.

    A question with neither a live principal nor a delegate answers *denied*: an authorization
    service that cannot be reached must not be read as permission.
    """

    def __init__(
        self,
        *,
        registry: Any = None,
        authorizer: Any = None,
        delegate: Any = None,
        version: str = "1.0",
    ) -> None:
        self._registry = registry
        self._authorizer = authorizer
        self._delegate = delegate
        self._version = version

    def allowed(self, proposal: Any, *, subject_id: str | None = None) -> bool:
        principal = _live_principal.get()
        if principal is not None and subject_id is not None and subject_id == principal.subject_id:
            contract = None
            if self._registry is not None:
                try:
                    contract = self._registry.get(proposal.tool_name, self._version)
                except AIGatewayError:
                    contract = None
            if contract is None or self._authorizer is None:
                return False
            try:
                return self._authorizer.allowed(principal, contract) is True
            except AIGatewayError:
                raise
            except Exception:
                return False
        if self._delegate is not None:
            return bool(self._delegate.allowed(proposal, subject_id=subject_id))
        return False


class HostedWriteApprovalGate:
    """Route a connector write through propose / (human) decide / execute - never straight to the tool."""

    def __init__(
        self,
        *,
        runtime: AIActionRuntime,
        approval_ttl_seconds: int = DEFAULT_APPROVAL_TTL_SECONDS,
        clock=None,
    ) -> None:
        if isinstance(approval_ttl_seconds, bool) or not isinstance(approval_ttl_seconds, int):
            raise AIGatewayError("AI_ACTION_APPROVAL_TTL_INVALID")
        if not 1 <= approval_ttl_seconds <= 86_400:
            raise AIGatewayError("AI_ACTION_APPROVAL_TTL_INVALID")
        self.runtime = runtime
        self.approval_ttl_seconds = approval_ttl_seconds
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    # -- executor seam ---------------------------------------------------------------

    def executor(
        self, tool: AIActionToolDefinition, contract: CapabilityContract
    ) -> CapabilityExecutor:
        """Build the Gateway executor for one *write* tool, gated on this object.

        ``contract`` is the composed contract, so the digest binds the verb and id the host was
        told about rather than a definition attribute that could have drifted since registration.
        """

        def execute(
            _contract: CapabilityContract,
            principal: GatewayPrincipal,
            payload: Mapping[str, object],
            idempotency_key: str | None,
        ) -> dict[str, object]:
            return self.invoke(tool, contract, principal, payload, idempotency_key)

        return execute

    # -- the gate --------------------------------------------------------------------

    def invoke(
        self,
        tool: AIActionToolDefinition,
        contract: CapabilityContract,
        principal: GatewayPrincipal,
        payload: Mapping[str, object],
        idempotency_key: str | None,
    ) -> dict[str, object]:
        """Return either the executed answer or the pending answer; never run a handler unapproved."""

        if not tool.requires_human_approval:
            # ``_make_executor`` keeps reads off this path. Arriving here anyway would mean a
            # composition classified a read as a write, and an un-audited shortcut is not the
            # fallback for that mistake.
            raise AIGatewayError("AI_ACTION_APPROVAL_NOT_REQUIRED")
        # The handler's own validator and scope check run before anything is recorded, exactly as
        # the ungated path did them: a proposal for a reference the caller may not touch must not
        # exist in the register a human is being asked to review.
        try:
            validated = dict(tool.validate_payload(payload))
            context = AIActionRuntimeContext(
                subject_id=principal.subject_id,
                tenant_id=principal.tenant_id,
                project_id=principal.project_id or "",
                project_revision_id=principal.revision_id or "0",
                roles=frozenset(principal.roles),
                account_type=principal.account_type,
            )
            if tool.validate_scope is not None:
                tool.validate_scope(validated, context)
        except AIActionRuntimeError as exc:
            # The same seam the read path answers with: a scope denial or a missing session is
            # the code the host acts on, so it must not reach the review register -- or the
            # host's error list -- as a generic failure.
            raise AIGatewayError(gateway_refusal_code(exc)) from exc
        digest = intent_digest(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            subject_id=context.subject_id,
            # The contract's id is what the host was told to call, and ``tool.action`` is the verb
            # the proposal records; ``contract.side_effect`` is a *class* (write/destructive) that
            # many tools share, so binding to it would let one approval stand for a different
            # operation on the same payload.
            tool_name=contract.capability_id,
            action=tool.action,
            revision_id=context.project_revision_id,
            payload=validated,
        )
        reference = approval_reference()
        token = _live_principal.set(principal)
        try:
            if reference is not None:
                return self._redeem(reference, tool, context, digest, validated)
            return self._propose_or_replay(tool, context, digest, validated)
        except AIActionRuntimeError as exc:
            # ``gateway.invoke`` turns any non-AIGatewayError into GATEWAY_EXECUTION_FAILED, which
            # would hide "your grant does not cover this" behind a generic failure. The runtime's
            # codes are stable and non-sensitive, and gateway_refusal_code is what proves a raised
            # message is one of those codes rather than free text about a record.
            raise AIGatewayError(gateway_refusal_code(exc)) from exc
        finally:
            _live_principal.reset(token)

    # -- the two ways in -------------------------------------------------------------

    def _propose_or_replay(
        self,
        tool: AIActionToolDefinition,
        context: AIActionRuntimeContext,
        digest: str,
        payload: Mapping[str, object],
    ) -> dict[str, object]:
        """No proposal named: create the intent, or answer from the one that already exists.

        ``digest`` is passed as the proposal's ``idempotency_key``, so a host that retries an
        unapproved call finds the pending record instead of adding rows to the human's review list,
        and a host that repeats a call whose write already landed gets the stored answer back
        without a second mutation. Both are properties of *one intent*, which is why the key is
        derived from the arguments rather than handed to the caller.
        """

        record = self.runtime.propose(
            context,
            tool_name=tool.tool_name,
            payload=payload,
            evidence_refs=(),
            idempotency_key=f"mcp-intent-{digest}",
        )
        return self._answer_for(record, tool, context, digest, payload)

    def _redeem(
        self,
        reference: str,
        tool: AIActionToolDefinition,
        context: AIActionRuntimeContext,
        digest: str,
        payload: Mapping[str, object],
    ) -> dict[str, object]:
        """A proposal id was named: it must be this call's own intent, approved, fresh, unconsumed.

        A reference that names nothing in this tenant/project is answered with the same
        ``AI_ACTION_PROPOSAL_NOT_FOUND`` the runtime uses for a foreign id, so an attempt to redeem
        another organization's approval is indistinguishable from a typo.
        """

        try:
            record = self.runtime.get_proposal(context, reference)
        except AIGatewayError:
            raise
        except Exception as exc:  # ``AIActionRuntimeError`` and store failures both refuse closed
            raise AIGatewayError(_approval_code(exc, "AI_ACTION_APPROVAL_NOT_FOUND")) from exc
        proposal = record.proposal
        if proposal.tool_name != tool.tool_name:
            raise AIGatewayError("AI_ACTION_APPROVAL_MISMATCHED")
        if proposal.requested_by != context.subject_id:
            # An approval belongs to the subject who asked for the change; redeeming someone
            # else's within the same project would still be a different person's intent.
            raise AIGatewayError("AI_ACTION_APPROVAL_MISMATCHED")
        if record.idempotency_key != f"mcp-intent-{digest}":
            # Covers the argument set, the verb, the scope *and* the revision in one comparison:
            # §6's rule that a changed parameter voids a previous confirmation.
            raise AIGatewayError("AI_ACTION_APPROVAL_MISMATCHED")
        if record.status in {"executed", "executing", "uncertain"}:
            raise AIGatewayError("AI_ACTION_APPROVAL_ALREADY_CONSUMED")
        if record.status in {"rejected", "denied", "blocked", "stale"}:
            raise AIGatewayError("AI_ACTION_APPROVAL_REFUSED")
        return self._answer_for(record, tool, context, digest, payload)

    # -- one place where a record becomes an answer -----------------------------------

    def _answer_for(
        self,
        record: AIActionStoredProposal,
        tool: AIActionToolDefinition,
        context: AIActionRuntimeContext,
        digest: str,
        payload: Mapping[str, object],
    ) -> dict[str, object]:
        if record.status == "proposed":
            return self._pending_answer(record, tool, context, digest, payload)
        if record.status == "executed":
            if record.result is None:
                raise AIGatewayError("AI_ACTION_APPROVAL_RESULT_UNAVAILABLE")
            # The mutation already happened and its answer is durable. Running the handler again
            # would be a second write for one approval, which is the failure §2.A exists to prevent.
            return dict(record.result)
        if record.status != "approved":
            raise AIGatewayError("AI_ACTION_APPROVAL_REQUIRED")
        self._assert_decision_holds(record)
        executed = self.runtime.execute(context, record.proposal.proposal_id)
        if executed.result is None:
            raise AIGatewayError("AI_ACTION_APPROVAL_RESULT_UNAVAILABLE")
        return dict(executed.result)

    def _assert_decision_holds(self, record: AIActionStoredProposal) -> None:
        """Re-check, at redemption, that a real distinct human approved this record.

        ``AIActionApprovalService.decide`` is what writes ``approved`` and it enforces the policy at
        decision time. This is the second look the connector specifically needs: a deployment may
        allow self-approval on its own surfaces (``allow_self_approval`` defaults to true so single
        operators keep working), and an approval carried over MCP must still name a decider who is
        not the model's subject and must not be older than the connector's own window.
        """

        decided_by = record.decided_by
        if not isinstance(decided_by, str) or not decided_by.strip():
            raise AIGatewayError("AI_ACTION_APPROVAL_ACTOR_NOT_DISTINCT")
        if decided_by == record.proposal.requested_by:
            raise AIGatewayError("AI_ACTION_APPROVAL_ACTOR_NOT_DISTINCT")
        decided_at = record.updated_at
        if decided_at.tzinfo is None:
            decided_at = decided_at.replace(tzinfo=timezone.utc)
        if self._clock() - decided_at > timedelta(seconds=self.approval_ttl_seconds):
            raise AIGatewayError("AI_ACTION_APPROVAL_EXPIRED")

    def _pending_answer(
        self,
        record: AIActionStoredProposal,
        tool: AIActionToolDefinition,
        context: AIActionRuntimeContext,
        digest: str,
        payload: Mapping[str, object],
    ) -> dict[str, object]:
        """The write is recorded and waiting. Nothing was executed, and this says what to do next.

        Only the argument *names* are echoed. A proposal payload is an engineer's data, and the
        connector's answer is copied into a chat transcript and an MCP log; the reviewing surface
        reads the values from the durable record.
        """

        created_at = record.updated_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        expires_at = created_at + timedelta(seconds=self.approval_ttl_seconds)
        return {
            "contract_version": "ai-action-runtime.v1",
            "kind": PENDING_KIND,
            "status": record.status,
            "tool_name": record.proposal.tool_name,
            "action": record.proposal.action,
            "requires_human_approval": bool(record.proposal.requires_human_approval),
            "project_revision_id": record.proposal.project_revision_id,
            "proposal_id": record.proposal.proposal_id,
            "intent_digest": digest,
            "requested_by": record.proposal.requested_by,
            "expires_at": expires_at.isoformat(),
            "next_step": (
                "approve the proposal on the CUBI assistant review surface, then repeat this "
                "call or name the proposal in params._meta['io.cubi/approval']"
            ),
            "payload_keys": sorted(str(key) for key in payload),
        }


def _approval_code(exc: BaseException, fallback: str) -> str:
    text = str(exc).split(":", 1)[0].strip()
    if text.startswith("AI_ACTION_") or text.startswith("AI_TOOL_"):
        return text
    return fallback


def unapproved_write_executor(
    tool: AIActionToolDefinition, contract: CapabilityContract
) -> CapabilityExecutor:
    """Refuse a gated write in a composition that wired no approval runtime.

    Kept as a function rather than a ``None`` check so the reason is in the code the host sees.
    """

    def execute(
        _contract: CapabilityContract,
        _principal: GatewayPrincipal,
        _payload: Mapping[str, object],
        _idempotency_key: str | None,
    ) -> dict[str, object]:
        raise AIGatewayError("AI_ACTION_APPROVAL_SURFACE_UNAVAILABLE")

    return execute


__all__ = [
    "APPROVAL_META_KEY",
    "DEFAULT_APPROVAL_TTL_SECONDS",
    "PENDING_KIND",
    "PENDING_SCHEMA",
    "GatewayAuthorizerAIActionAdapter",
    "HostedWriteApprovalGate",
    "approval_reference",
    "canonical_json",
    "hosted_approval_reference",
    "intent_digest",
    "unapproved_write_executor",
]
