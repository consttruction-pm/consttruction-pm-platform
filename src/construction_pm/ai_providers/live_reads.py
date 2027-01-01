"""Mission 63842 §8 — the live CUBI-reads protocol over the canonical gateway.

The rule this module exists to enforce: a live read is only ever *live* when it
travels Provider → Adapter → ProviderTurnService → AIActionRuntime (the same
canonical projection the production composition registers). No step may call a
repository, an HTTP route or a bespoke tool directly, and a scripted/mock
adapter run can NEVER be recorded as live evidence — the runner refuses it.

Because no qualifying model exists until a real credential is configured, the
protocol also carries the honest GAP machinery: what exactly must exist before
a model runs, stated by environment NAME and required ladder rung, never by
value and never inferred from a mock pass.

The ten steps mirror the shapes of the offline suite in
tests/test_ai_providers_quality.py but each targets a DISTINCT canonical read
tool id; every id is greppable as ``action="read"`` in
``src/construction_pm/ai_action_*tools.py`` (pinned by
tests/test_ai_providers_live_reads.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

PREPARATION_LABEL = "آماده‌سازی فنی"  # technical preparation — not a live connection


class LiveReadGap(Exception):
    """Raised when the live protocol cannot honestly proceed. The message names
    the exact missing setting; values are never part of any GAP string."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class LiveReadStep:
    step_id: str
    canonical_tool: str          # must exist in AIActionRuntime.tools as a read
    user_prompt: str             # operator can rephrase; identity may not change
    evidence: str                # what "passed" means for this step


LIVE_READ_STEPS: Tuple[LiveReadStep, ...] = (
    LiveReadStep("lr-01-structure", "wbs.tree",
                 "List the WBS structure of this project, top branches first.",
                 "a read_executed trace for wbs.tree and an answer that names real branches"),
    LiveReadStep("lr-02-activity", "activity.read",
                 "Read the activity identified by the operator's reference and report its float and remaining duration.",
                 "read_executed for activity.read; numbers come from the tool result, not invented"),
    LiveReadStep("lr-03-health", "schedule.health_summary",
                 "Summarise the current schedule health and the driving causes.",
                 "read_executed for schedule.health_summary"),
    LiveReadStep("lr-04-critical-path", "schedule.critical_path",
                 "List the activities currently on the critical path.",
                 "read_executed for schedule.critical_path"),
    LiveReadStep("lr-05-progress", "progress.read",
                 "Report the progress recorded for the current reporting period.",
                 "read_executed for progress.read"),
    LiveReadStep("lr-06-tracking", "tracking.read",
                 "Compare plan against tracking for the latest data date.",
                 "read_executed for tracking.read"),
    LiveReadStep("lr-07-evm", "evm.summary",
                 "Summarise earned-value cost performance for the current period.",
                 "read_executed for evm.summary"),
    LiveReadStep("lr-08-baseline", "baseline.variance",
                 "Show where the current plan deviates from the last approved baseline.",
                 "read_executed for baseline.variance"),
    LiveReadStep("lr-09-capacity", "resource.capacity",
                 "Report resource capacity versus demand for the coming period.",
                 "read_executed for resource.capacity"),
    LiveReadStep("lr-10-leveling", "resource.leveling",
                 "Report the current resource leveling result and any remaining conflicts.",
                 "read_executed for resource.leveling"),
)

# Environment NAMEs each shipped provider needs before ANY live step may run
# (names only — a value never crosses this module boundary).
PROVIDER_REQUIREMENTS: Dict[str, Tuple[str, ...]] = {
    "minimax": ("CUBI_AI_PROVIDERS_ENABLED", "CUBI_MINIMAX_API_KEY"),
    "xiaomi-mimo": ("CUBI_AI_PROVIDERS_ENABLED", "CUBI_MIMO_API_KEY"),
    # Mission 83419 WP-C: shipped profile, zero credentials anywhere — the GAP
    # row names the settings so activation is a checklist, not archaeology.
    "qwen": ("CUBI_AI_PROVIDERS_ENABLED", "CUBI_QWEN_API_KEY"),
}


def validate_steps_against_runtime(runtime) -> List[str]:
    """Every step must address a REGISTERED, non-approval tool as a read.
    Returns human-readable gap strings; empty list means the gateway really
    offers all ten canonical ids."""
    gaps: List[str] = []
    tools = getattr(runtime, "tools", {}) or {}
    for step in LIVE_READ_STEPS:
        definition = tools.get(step.canonical_tool)
        if definition is None:
            gaps.append(f"{step.step_id}: canonical tool {step.canonical_tool!r} is not registered on this runtime")
            continue
        if getattr(definition, "action", "") != "read":
            gaps.append(f"{step.step_id}: {step.canonical_tool!r} is not action=read on the registry")
        if getattr(definition, "requires_human_approval", False):
            gaps.append(f"{step.step_id}: {step.canonical_tool!r} carries an approval gate; the read protocol must not touch it")
    return gaps


def gap_report(environ, adapters) -> List[Dict[str, object]]:
    """Honest per-provider GAP rows for §8: what exact settings must exist
    before the ten live steps may run. Presence-only; never a value."""
    rows: List[Dict[str, object]] = []
    for provider_id, required in PROVIDER_REQUIREMENTS.items():
        present = {name: bool((environ.get(name) or "").strip()) for name in required}
        adapter_live = provider_id in adapters
        rows.append(
            {
                "provider_id": provider_id,
                "required_env": list(required),
                "env_present": present,
                "adapter_composed": adapter_live,
                "blocker": (
                    "" if adapter_live
                    else f"missing: {', '.join(n for n, ok in present.items() if not ok) or 'adapter not composed'}"
                ),
                "next_rung": "CONNECTION_TESTED" if not adapter_live else "CUBI_READ_VERIFIED (10 live steps)",
                "state_label": PREPARATION_LABEL if not adapter_live else "prepared for live protocol",
            }
        )
    return rows


def run_live_read_suite(service, context, *, provider_id: str, model_id: str,
                        prompts: Optional[Sequence[str]] = None) -> List[Dict[str, object]]:
    """Execute the ten steps over an ALREADY-COMPOSED live service, one model,
    Manual mode pinned to that model (the protocol measures the model, not the
    router). Records nothing about credentials; returns one row per step.

    Refusals (LiveReadGap), each of which protects «never Mock as Live»:
      * unknown provider id on this service;
      * an adapter that carries a ``script`` attribute — scripted test doubles
        are LOCAL_RUNTIME evidence and must never enter the live ledger;
      * a runtime whose registered tools do not cover all ten steps.
    """
    adapter = service.adapters.get(provider_id)
    if adapter is None:
        raise LiveReadGap("LIVE_PROVIDER_NOT_COMPOSED",
                          f"{provider_id}: no adapter on this service — run gap_report first")
    if hasattr(adapter, "script"):
        raise LiveReadGap("MOCK_NOT_LIVE",
                          "scripted test adapter cannot produce live evidence; compose from real credentials")
    gaps = validate_steps_against_runtime(service.runtime)
    if gaps:
        raise LiveReadGap("CANONICAL_GATEWAY_INCOMPLETE", "; ".join(gaps))

    rows: List[Dict[str, object]] = []
    for index, step in enumerate(LIVE_READ_STEPS):
        user_text = prompts[index] if prompts is not None else step.user_prompt
        # allow_mutations=False is the §8 safety net: a hallucinated write is
        # rejected in-turn ("read-only session") instead of leaving a proposal
        # record behind — the reads protocol must never touch project state.
        result = service.run(context, user_text=user_text, mode="manual",
                             requested_model=model_id, allow_mutations=False)
        executed = [t for t in result.tool_trace if t.tool_name == step.canonical_tool and t.outcome == "read_executed"]
        rows.append(
            {
                "step_id": step.step_id,
                "canonical_tool": step.canonical_tool,
                "kind": result.kind,
                "grounded_read": bool(executed),
                "provider_id": result.provider_id,
                "model_id": result.model_id,
                "silent": result.kind == "answer" and not executed,
            }
        )
    return rows


def record_suite_to_ledger(ledger, model_id: str, task_class: str, rows) -> int:
    """Only a step whose answer was grounded in an executed canonical read
    counts as passed. Returns the number recorded; the caller persists."""
    passed = 0
    for row in rows:
        ok = bool(row["grounded_read"]) and row["kind"] == "answer" and not row["silent"]
        ledger.record(model_id, task_class, passed=ok)
        passed += 1 if ok else 0
    return passed


__all__ = [
    "LIVE_READ_STEPS",
    "LiveReadGap",
    "LiveReadStep",
    "PROVIDER_REQUIREMENTS",
    "gap_report",
    "record_suite_to_ledger",
    "run_live_read_suite",
    "validate_steps_against_runtime",
]
