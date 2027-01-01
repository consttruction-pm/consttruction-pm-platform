"""Provider turn service: multi-step tool loop over ONE canonical registry.

Section 5 of mission 63841: ``Provider -> Provider Adapter -> AI Gateway ->
Tool Registry -> CUBI Core API``. This module IS the gateway step. It never
implements a tool of its own; it projects ``AIActionRuntime.tools`` (the same
frozen ``AIActionToolDefinition`` registry the native assistant and the MCP
server read), and it executes every model-requested call through the SAME
propose -> (human decide) -> execute chain the native assistant uses:

* a read-class tool (``requires_human_approval=False``) is proposed and
  executed server-side, so grant checks, scope validation and audit still run;
* a write-class tool is ONLY proposed. The model receives
  ``{"status": "pending_approval", "proposal_id": ...}`` and must tell the
  user that a human decision is required. This module cannot approve or
  execute a write — there is no code path from a provider response to a
  mutation without ``decide`` by a person.

Failure rules from section 9 live here too: failover only before any tool has
executed this turn, never on auth errors, never in manual mode; a repeated
(tool, arguments) pair returns the cached result instead of executing twice;
reads and proposals both carry a derived idempotency key so even a
cross-request replay cannot mint a duplicate proposal.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple
from uuid import uuid4

from ..ai_usage_ledger import UsageLedgerRow
from .contracts import (
    ChatMessage,
    ChatRequest,
    ErrorKind,
    ProviderError,
    ThinkingSpec,
    ToolSpec,
    Usage,
)
from .router import ModelRouter, RoutingDecision, RoutingRefusal, RoutingSignal
from .transport import AbortFlag

MAX_TOOL_RESULT_CHARS = 16_000
DEFAULT_MAX_STEPS = 6
DEFAULT_MAX_ATTEMPTS = 8  # steps + provider failover headroom

_SAFE_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")

SYSTEM_POLICY = (
    "You are CUBI AI working on one project through server-registered tools. "
    "Only call tools that appear in your tool list; never invent a tool name, id, or project datum. "
    "Every tool already runs inside the caller's authenticated scope — you cannot widen it. "
    "Tools that change data return status pending_approval with a proposal_id: the change has NOT "
    "happened and a human must approve it, so say exactly that and never claim completion. "
    "Read tools return live project data; base every number on a tool result, not memory. "
    "Answer the user in the language they wrote in."
)


def wire_tool_names(tool_names: Sequence[str]) -> Dict[str, str]:
    """Canonical tool id -> provider-safe wire name, injectively.

    Registry ids use dots (``project.status``); chat-completions name sets
    differ, so dots map to hyphens and any collision or oversized result
    falls back to a stable hash suffix. The reverse map is what resolves
    model tool calls back to the canonical registry — a wire name that is not
    in this map is a hallucinated tool and is refused, never guessed at.
    """
    taken: set = set()
    mapping: Dict[str, str] = {}
    for name in tool_names:
        wire = name if all(ch in _SAFE_CHARS for ch in name) else name.replace(".", "-")
        if len(wire) > 64 or wire in taken or any(ch not in _SAFE_CHARS for ch in wire):
            digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:10]
            head = "".join(ch if ch in _SAFE_CHARS else "-" for ch in name)[:48]
            wire = f"{head}-{digest}"
        taken.add(wire)
        mapping[wire] = name
    return mapping


@dataclass(frozen=True)
class ToolTraceEntry:
    step: int
    wire_name: str
    tool_name: str
    outcome: str            # read_executed | pending_approval | rejected
    proposal_id: str = ""
    detail: str = ""        # short safe note, never payload values

    def as_dict(self) -> Mapping[str, object]:
        return {
            "step": self.step, "tool": self.tool_name, "outcome": self.outcome,
            "proposal_id": self.proposal_id, "detail": self.detail,
        }


@dataclass
class ProviderTurnResult:
    kind: str                       # answer | truncated | failed | unavailable | cancelled
    turn_id: str = ""               # ledger anchor (not part of the v1 wire envelope)
    text: str = ""
    tool_trace: List[ToolTraceEntry] = field(default_factory=list)
    pending_proposals: List[str] = field(default_factory=list)
    usage: Usage = Usage()
    provider_id: str = ""
    model_id: str = ""
    routing: Mapping[str, object] = field(default_factory=dict)
    steps: int = 0
    switched_from: str = ""
    error: Mapping[str, object] = field(default_factory=dict)
    effect_seen: bool = False  # a read executed or a proposal record was created

    def as_dict(self) -> Dict[str, object]:
        return {
            "kind": self.kind,
            "text": self.text,
            "tools": [t.as_dict() for t in self.tool_trace],
            "pending_proposals": list(self.pending_proposals),
            "usage": {
                "prompt_tokens": self.usage.prompt_tokens,
                "completion_tokens": self.usage.completion_tokens,
                "total_tokens": self.usage.total_tokens,
                "reasoning_tokens": self.usage.reasoning_tokens,
                "cached_tokens": self.usage.cached_tokens,
            },
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "routing": dict(self.routing),
            "steps": self.steps,
            "switched_from": self.switched_from,
            "error": dict(self.error),
        }


def _canonical_args(raw: str) -> str:
    try:
        parsed = json.loads(raw or "{}")
    except ValueError:
        return "\x00invalid"
    return json.dumps(parsed, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _json_result(payload: object) -> str:
    text = json.dumps(payload, ensure_ascii=False, default=str, sort_keys=True)
    if len(text) > MAX_TOOL_RESULT_CHARS:
        # Never splice a fake closing brace into JSON; hand the model a
        # clean wrapper that states the truncation as a fact.
        return json.dumps(
            {
                "truncated": True,
                "note": "the tool result exceeded the inline budget; summarise what is visible and offer to re-query narrowly",
                "excerpt": text[:MAX_TOOL_RESULT_CHARS],
            },
            ensure_ascii=False,
        )
    return text


class ProviderTurnService:
    """One request -> (optionally several tool rounds) -> final text.

    ``runtime`` is an ``AIActionRuntime``; this service is the only bridge
    between provider output and that runtime, and it is deliberately narrow:
    propose, and for read-class tools only, execute.
    """

    def __init__(
        self,
        runtime,
        adapters: Mapping[str, object],
        router: ModelRouter,
        *,
        max_steps: int = DEFAULT_MAX_STEPS,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        audit: Optional[Callable[[str, Mapping[str, object]], None]] = None,
        environment_status: Sequence[Mapping[str, object]] = (),
        usage_ledger: Optional[object] = None,
    ) -> None:
        self.runtime = runtime
        self.adapters = dict(adapters)
        self.router = router
        self.max_steps = max(1, int(max_steps))
        self.max_attempts = max(self.max_steps, int(max_attempts))
        self._audit = audit
        self._environment_status = tuple(environment_status)
        # Mission 83419 WP-A (closes 63844 G1): insert-only server-side usage
        # accounting. None keeps the pre-ledger behaviour exactly; any sink
        # failure is audited and NEVER breaks the user's turn.
        self._usage_ledger = usage_ledger
        self._specs: Optional[Tuple[ToolSpec, ...]] = None
        self._wire: Dict[str, str] = {}
        self._selections: Dict[Tuple[str, str, str], Dict[str, str]] = {}
        self._build_specs()

    # -- registry projection (one source of truth) ---------------------------
    def _build_specs(self) -> None:
        tools = self.runtime.tools
        self._wire = wire_tool_names(tools.keys())
        specs: List[ToolSpec] = []
        for wire, canonical in self._wire.items():
            definition = tools[canonical]
            schema = definition.input_schema or {"type": "object", "properties": {}}
            specs.append(
                ToolSpec(
                    name=wire,
                    description=(definition.description or definition.tool_name)[:500],
                    input_schema=schema,
                )
            )
        self._specs = tuple(specs)

    def advertised_tools(self) -> Tuple[ToolSpec, ...]:
        return self._specs or ()

    # -- per-subject selection memory -----------------------------------------
    # Deliberately in-process: a reload defaulting back to Auto is honest,
    # while persisting it would need a migration this mission does not authorise.
    def _selection_key(self, context) -> Tuple[str, str, str]:
        return (
            str(getattr(context, "tenant_id", "")),
            str(getattr(context, "project_id", "")),
            str(getattr(context, "subject_id", "")),
        )

    def remember_selection(self, context, mode: str, model: Optional[str]) -> None:
        self._selections[self._selection_key(context)] = {"mode": mode, "model": model or ""}

    def selection_for(self, context) -> Mapping[str, str]:
        return self._selections.get(self._selection_key(context), {"mode": "auto", "model": ""})

    def status_view(self) -> Mapping[str, object]:
        health = self.router.health.snapshot()
        return {
            "providers": [
                {
                    **dict(entry),
                    "configured": bool(entry.get("configured")),
                    "health": health.get(
                        entry["provider_id"],
                        {
                            "state": (
                                "disabled"
                                if not entry.get("enabled", True)
                                else ("unconfigured" if not entry.get("configured") else "unknown")
                            )
                        },
                    ),
                }
                for entry in self._environment_status
            ],
            "advertised_tools": len(self._specs or ()),
            # §6 management surface: the operator default (tie-break only) and
            # the caller's remembered mode ship with every status read.
            "default_provider": self.router.default_provider_id,
        }

    def _emit(self, event: str, metadata: Mapping[str, object]) -> None:
        if self._audit is None:
            return
        try:
            self._audit(event, metadata)
        except Exception:  # pragma: no cover - audit must never break the turn
            pass

    # -- the loop -------------------------------------------------------------
    def run(self, context, **kwargs) -> ProviderTurnResult:
        """Public entry: run the loop, then record the consumed usage once.

        Recording happens for every turn that actually reached a provider
        (``result.provider_id`` set), including failed/cancelled ones — those
        may carry partial usage. A routing refusal never contacted a provider
        and records nothing. Ledger errors are audited, never fatal."""
        result = self._run_loop(context, **kwargs)
        self._record_usage(context, result)
        return result

    def _record_usage(self, context, result: ProviderTurnResult) -> None:
        if self._usage_ledger is None or not result.provider_id:
            return
        try:
            self._usage_ledger.record(
                UsageLedgerRow(
                    turn_id=str(result.turn_id),
                    tenant_id=str(getattr(context, "tenant_id", "") or ""),
                    subject_id=str(getattr(context, "subject_id", "") or ""),
                    project_id=str(getattr(context, "project_id", "") or ""),
                    provider_id=result.provider_id,
                    model_id=result.model_id,
                    switched_from=result.switched_from,
                    outcome=result.kind,
                    steps=int(result.steps),
                    prompt_tokens=result.usage.prompt_tokens,
                    completion_tokens=result.usage.completion_tokens,
                    total_tokens=result.usage.total_tokens,
                    reasoning_tokens=result.usage.reasoning_tokens,
                    cached_tokens=result.usage.cached_tokens,
                )
            )
        except Exception:  # pragma: no cover - accounting must never break chat
            self._emit("usage_ledger_failed", {"provider_id": result.provider_id, "outcome": result.kind})

    def _run_loop(
        self,
        context,
        *,
        user_text: str,
        history: Sequence[ChatMessage] = (),
        mode: str = "auto",
        requested_model: Optional[str] = None,
        task_class: str = "general",
        allow_mutations: bool = True,
        abort: Optional[AbortFlag] = None,
    ) -> ProviderTurnResult:
        turn_id = str(uuid4())
        estimated = (len(user_text) + sum(len(m.content or "") for m in history)) // 3
        signal = RoutingSignal(
            needs_tools=bool(self._specs),
            task_class=task_class,
            estimated_tokens=estimated,
            # §7: on token-heavy requests the declared list price joins as a
            # tie preference — it never outranks quality, health or quota.
            # 10k estimated tokens is reachable within the route's history caps.
            prefers_cost=estimated >= 10_000,
        )
        try:
            decision = self.router.select(signal, mode=mode, requested_model=requested_model)
        except RoutingRefusal as refusal:
            return ProviderTurnResult(
                kind="unavailable", error={"code": refusal.code, "message": refusal.message},
            )

        messages: List[ChatMessage] = [
            ChatMessage(role="system", content=SYSTEM_POLICY),
            *history,
            ChatMessage(role="user", content=user_text),
        ]
        result = ProviderTurnResult(
            kind="answer", provider_id=decision.provider_id, model_id=decision.model_id,
            turn_id=turn_id, routing=decision.describe(),
        )
        executed_tools = False
        tried: set = set()
        calls_seen: Dict[Tuple[str, str], str] = {}
        attempts = 0
        step = 0

        while True:
            if abort is not None and abort.cancelled:
                result.kind = "cancelled"
                result.text = result.text or ""
                return result
            attempts += 1
            adapter = self.adapters.get(decision.provider_id)
            if adapter is None:  # pragma: no cover - router only yields configured ids
                result.kind = "unavailable"
                result.error = {"code": "ADAPTER_MISSING", "message": "configured provider vanished mid-route"}
                return result
            request = ChatRequest(
                messages=tuple(messages),
                tools=self.advertised_tools(),
                thinking=ThinkingSpec(),
            )
            try:
                outcome = adapter.complete(request, decision.model_id, abort=abort)
            except ProviderError as error:
                self.router.health.record_failure(decision.provider_id, error.kind.value)
                self._emit("provider_call_failed", {
                    "turn_id": turn_id, "provider_id": decision.provider_id,
                    "model_id": decision.model_id, "error_kind": error.kind.value,
                })
                if attempts >= self.max_attempts or not self.router.failover_allowed(
                    mode=mode, error_kind=error.kind, executed_tools_this_turn=executed_tools
                ):
                    result.kind = "failed"
                    result.error = {"code": error.kind.value, "message": error.safe_summary,
                                    "retryable": error.retryable}
                    result.text = result.text or ""
                    return result
                replacement = self._next_candidate(signal, decision, tried)
                if replacement is None:
                    result.kind = "failed"
                    result.error = {"code": error.kind.value, "message": error.safe_summary,
                                    "retryable": error.retryable}
                    return result
                self._emit("provider_failover", {
                    "turn_id": turn_id, "from": decision.model_id, "to": replacement.model_id,
                    "reason": error.kind.value,
                })
                tried.add(decision.model_id)
                switched_from = decision.model_id
                decision = replacement
                result.provider_id = replacement.provider_id
                result.model_id = replacement.model_id
                result.switched_from = switched_from
                # Safe documented transformation (mission 63842 §3): both
                # shipped providers treat reasoning_content as a PRIVATE
                # per-provider field — MiniMax requires it back only on its own
                # API, Xiaomi MiMo likewise — so carrying it to another provider
                # is contract-invalid and could leak one vendor's chain of
                # thought to another. The conversion keeps every user-visible
                # part of the conversation (role, content, tool_calls,
                # tool_call_id) so the continuation stays valid, and drops only
                # the private reasoning. Pinned by scenario9 below.
                messages = [
                    ChatMessage(
                        role=m.role, content=m.content, tool_calls=m.tool_calls,
                        tool_call_id=m.tool_call_id, reasoning_content=None, name=m.name,
                    )
                    for m in messages
                ]
                continue
            self.router.health.record_success(decision.provider_id)
            result.steps = step + 1
            step += 1
            if not outcome.usage.is_empty:
                u = outcome.usage
                result.usage = Usage(
                    prompt_tokens=result.usage.prompt_tokens + u.prompt_tokens,
                    completion_tokens=result.usage.completion_tokens + u.completion_tokens,
                    total_tokens=result.usage.total_tokens + u.total_tokens,
                    reasoning_tokens=result.usage.reasoning_tokens + u.reasoning_tokens,
                    cached_tokens=result.usage.cached_tokens + u.cached_tokens,
                )
            messages.append(
                ChatMessage(
                    role="assistant",
                    content=outcome.text,
                    tool_calls=outcome.tool_calls,
                    reasoning_content=outcome.reasoning_content,
                )
            )
            if not outcome.tool_calls:
                result.text = outcome.text
                result.routing = {**dict(result.routing), "final": decision.describe()}
                self._emit("provider_turn_completed", {
                    "turn_id": turn_id, "provider_id": decision.provider_id,
                    "model_id": decision.model_id, "steps": result.steps,
                })
                return result
            if step >= self.max_steps:
                # The model asked for more rounds than the cap allows; stop
                # honestly instead of fabricating a closing answer.
                result.kind = "truncated"
                result.text = outcome.text
                self._emit("provider_turn_truncated", {"turn_id": turn_id, "steps": result.steps})
                return result
            for call in outcome.tool_calls:
                content = self._execute_tool_call(
                    context, wire_name=call.name, raw_arguments=call.arguments, step=step,
                    turn_id=turn_id, calls_seen=calls_seen, result=result,
                    allow_mutations=allow_mutations,
                )
                messages.append(
                    ChatMessage(role="tool", content=content, tool_call_id=call.call_id)
                )
                executed_tools = result.effect_seen
        # unreachable

    # -- one model-requested call ---------------------------------------------
    def _execute_tool_call(
        self,
        context,
        *,
        wire_name: str,
        raw_arguments: str,
        step: int,
        turn_id: str,
        calls_seen: Dict[Tuple[str, str], str],
        result: ProviderTurnResult,
        allow_mutations: bool,
    ) -> Optional[str]:
        """Returns the JSON tool-result string for the model. Sets
        ``result.effect_seen`` once any record (proposal or executed read)
        exists, which is what disables blind failover for the rest of the
        turn."""
        canonical = self._wire.get(wire_name)
        if canonical is None:
            result.tool_trace.append(ToolTraceEntry(step, wire_name, "", "rejected", detail="unknown tool"))
            return json.dumps({"error": "unknown_tool", "message": f"{wire_name!r} is not a registered CUBI tool"}, ensure_ascii=False)
        definition = self.runtime.tools[canonical]
        if definition.requires_human_approval and not allow_mutations:
            result.tool_trace.append(ToolTraceEntry(step, wire_name, canonical, "rejected", detail="read-only session"))
            return json.dumps({"error": "read_only_session", "message": "mutations are disabled in this context"}, ensure_ascii=False)
        try:
            parsed = json.loads(raw_arguments or "{}")
        except ValueError:
            result.tool_trace.append(ToolTraceEntry(step, wire_name, canonical, "rejected", detail="invalid json"))
            return json.dumps({"error": "invalid_arguments", "message": "the model emitted malformed JSON arguments"}, ensure_ascii=False)
        if not isinstance(parsed, Mapping):
            result.tool_trace.append(ToolTraceEntry(step, wire_name, canonical, "rejected", detail="arguments not an object"))
            return json.dumps({"error": "invalid_arguments", "message": "arguments must be a JSON object"}, ensure_ascii=False)

        cache_key = (canonical, _canonical_args(raw_arguments))
        cached = calls_seen.get(cache_key)
        if cached is not None:
            # Duplicate request in the same turn: answer from cache, do not
            # re-execute — §9 duplicate-effect guard.
            result.tool_trace.append(ToolTraceEntry(step, wire_name, canonical, "rejected", detail="duplicate call answered from cache"))
            return cached

        idempotency_key = f"ai-provider-turn:{turn_id}:{hashlib.sha1((canonical + _canonical_args(raw_arguments)).encode('utf-8')).hexdigest()[:24]}"
        try:
            stored = self.runtime.propose(
                context,
                tool_name=canonical,
                payload=dict(parsed),
                evidence_refs=(f"ai-provider:{result.provider_id}:{result.model_id}:{turn_id}",),
                idempotency_key=idempotency_key,
            )
        except Exception as exc:  # AIActionRuntimeError and payload refusals
            code = str(exc) or "AI_ACTION_TOOL_REJECTED"
            result.tool_trace.append(ToolTraceEntry(step, wire_name, canonical, "rejected", detail=code[:200]))
            return json.dumps({"error": code, "message": "the server rejected this call before it ran"}, ensure_ascii=False)

        proposal_id = stored.proposal.proposal_id
        # From this point the turn has server-visible state (a proposal record,
        # later an executed read): no provider may be asked to replay it.
        result.effect_seen = True
        if definition.requires_human_approval:
            result.pending_proposals.append(proposal_id)
            result.tool_trace.append(ToolTraceEntry(step, wire_name, canonical, "pending_approval", proposal_id=proposal_id))
            self._emit("proposal_from_provider", {"turn_id": turn_id, "tool_name": canonical, "proposal_id": proposal_id})
            # A proposal mutates nothing yet, but it did create a record:
            # treat the turn as having side effects for failover purposes.
            return json.dumps(
                {
                    "status": "pending_approval",
                    "proposal_id": proposal_id,
                    "tool": canonical,
                    "message": "A human must approve this change in the CUBI approval surface; nothing has been modified.",
                },
                ensure_ascii=False,
            )

        try:
            executed = self.runtime.execute(context, proposal_id)
        except Exception as exc:
            code = str(exc) or "AI_ACTION_EXECUTION_FAILED"
            result.tool_trace.append(ToolTraceEntry(step, wire_name, canonical, "rejected", proposal_id=proposal_id, detail=code[:200]))
            return json.dumps({"error": code, "message": "the read failed server-side; report the error code verbatim"}, ensure_ascii=False)

        payload = dict(executed.result or {})
        text = _json_result(payload)
        calls_seen[cache_key] = text
        result.tool_trace.append(ToolTraceEntry(step, wire_name, canonical, "read_executed", proposal_id=proposal_id))
        self._emit("tool_read_executed", {"turn_id": turn_id, "tool_name": canonical, "proposal_id": proposal_id})
        return text

    # -- failover candidate -----------------------------------------------------
    def _next_candidate(self, signal: RoutingSignal, current: RoutingDecision, tried: set) -> Optional[RoutingDecision]:
        pool = self.router.candidates(signal)
        eligible = [c for c in pool if not c.dropped and c.model_id not in tried and c.provider_id != current.provider_id]
        if not eligible:
            return None
        # Same rank the Auto selector uses: measured quality / declared tier
        # first. Alphabetical order would silently demote a better model.
        best = sorted(eligible, key=lambda c: self.router.rank_key(c, signal), reverse=True)[0]
        return RoutingDecision(best.provider_id, best.model_id, current.mode, f"failover from {current.model_id}", pool, switched_from=current.model_id)


__all__ = [
    "ProviderTurnService",
    "ProviderTurnResult",
    "ToolTraceEntry",
    "wire_tool_names",
    "SYSTEM_POLICY",
    "MAX_TOOL_RESULT_CHARS",
]
