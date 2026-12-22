"""Project risk identification as an assistant capability, over the canonical risk register.

The roadmap capability ``identify_project_risks`` asks for "evidence-based risk candidates
across schedule, cost, resources and quality", and its acceptance boundary is what shapes
this module: observed facts must stay separate from inferred candidates, probability and
impact may only be quoted with the method that produced them, and Monte Carlo is available
only with approved distributions, correlations and a seed. So this module contains no
scoring model. It reads two authoritative registers that already exist -- the project risk
register behind :class:`construction_pm.risk_api.RiskAPI` and, when composed, the Project
Checker run register -- and derives candidates from declared rules over exactly those rows.

Two tools:

``risk.register_read``
    The register as stored: rows, totals by category/status/exposure, the derivation the
    register itself uses for exposure, the lifecycle vocabulary and transitions, and
    observations about the register's own completeness (no response owner, overdue response,
    stale open rows, domains with no entry at all). Every number is read back from
    ``read_risk`` before it is cited.

``risk.identify``
    Observed facts and inferred candidates, in two separate blocks. A candidate names the
    rule that produced it, the stored values it consumed and the evidence it points at, and
    carries ``probability: None`` / ``impact: None`` with the refusal code that explains why:
    ratings are human-recorded inputs to the register, never output of this tool. The tool
    writes nothing and proves it by re-reading the register after the answer is built.

``method="monte-carlo"`` is refused in ``validate_payload`` -- before the executor starts --
with the specific gap named, because an unapproved simulation is a fabricated input, not a
weaker answer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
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
)
from .backend_p0.models import BackendScope
from .project_checker import CHECKS, CONTRACT_VERSION as CHECKER_CONTRACT_VERSION
from .project_checker_api import ProjectCheckerApiError, ProjectCheckerService
from .project_checker_persistence import ProjectCheckerPersistenceError
from .risk_api import RISK_API_VERSION, RiskAPI
from .risk_application import RiskApplicationService
from .risk_persistence import (
    RISK_CATEGORIES,
    RISK_STATUSES,
    RISK_STRATEGIES,
    RISK_STATUS_TRANSITIONS,
    Risk,
    RiskPersistenceError,
    RiskStore,
    risk_exposure_level,
    validate_risk_transition,
)

RISK_TOOL_NAMES = ("risk.register_read", "risk.identify", "risk.create", "risk.update", "risk.delete")

#: Bumping this is the only way a candidate's meaning may change; each candidate carries it
#: beside its rule id so an answer stays attributable to the rules that were live when it
#: was produced.
IDENTIFY_RULES_VERSION = "identify-project-risks-rules-v1"

#: The four domains the roadmap names. The register accepts nine categories; the other five
#: are reported as register-only so a caller is never told "unsupported category".
CANDIDATE_DOMAINS = ("schedule", "cost", "resource", "quality")
REGISTER_ONLY_CATEGORIES = tuple(
    category for category in RISK_CATEGORIES if category not in CANDIDATE_DOMAINS
)
EXPOSURE_LEVELS = ("low", "medium", "high", "critical")

#: Which candidate domain each Project Checker rule speaks to, and why. The checker reports
#: stored-data integrity, so a baseline rule is cost evidence because the baseline is the
#: measurement basis, not because a baseline name is a cost. Anything the checker cannot
#: speak to -- commitments, invoices, actual cost -- is declared absent below instead of
#: quietly mapping to the nearest domain.
CHECK_DOMAIN_MAP: dict[str, str] = {
    "BR-01": "cost",
    "BR-02": "schedule",
    "BR-03": "schedule",
    "BR-04": "schedule",
    "BR-05": "schedule",
    "BR-06": "schedule",
    "BR-07": "resource",
    "FK-01": "quality",
    "FK-02": "resource",
    "FK-03": "resource",
    "FK-04": "schedule",
    "FK-05": "quality",
    "FK-06": "cost",
    "FK-07": "schedule",
    "FK-08": "quality",
    "UK-01": "schedule",
    "UK-02": "quality",
    "UK-03": "quality",
    "UK-04": "resource",
    "UK-05": "quality",
    "UK-06": "cost",
    "UK-07": "schedule",
}

DOMAIN_EVIDENCE_BASIS: dict[str, str] = {
    "schedule": "activity, relationship and progress rows the Project Checker examines",
    "cost": "stored budget and cost summaries, plus the baseline-integrity rows behind them",
    "resource": "assignment and resource-code rows the Project Checker examines",
    "quality": "identity, structure and foreign-key rows the Project Checker examines",
}

#: Declared gaps per domain. What the tools do read (stored register, newest stored checker
#: run, stored budget/cost summaries) is named in the evidence basis; what they do not read
#: (commitments, forecasts, capacity, CPM, physical inspection) is named here, so an empty
#: candidate list never reads as "no risk here".
DOMAIN_LIMITATIONS: dict[str, str] = {
    "cost": (
        "Cost evidence is the stored budget and cost summaries (current budget, funding "
        "balance, actual spend). Commitment, forecast and cash-flow services are not read "
        "here, and no currency conversion is performed: figures stay in their stored currency."
    ),
    "resource": (
        "No capacity or overallocation service is composed into this tool. Resource candidates "
        "come only from assignment and resource-code integrity evidence."
    ),
    "schedule": (
        "No float, critical-path or CPM engine is called here: schedule candidates come from "
        "stored risks and from checker findings on schedule rows, not from a re-run of "
        "scheduling."
    ),
    "quality": (
        "Quality evidence is stored-data integrity. Physical quality, NCR and inspection "
        "outcomes are Field Operations records and are not read by this tool."
    ),
}

#: What Monte Carlo would need before it is an answer rather than a number. The registry is
#: empty in this build, so a fully-specified request still refuses: the gate is approval, not
#: syntax.
MONTE_CARLO_REQUIREMENTS: tuple[dict[str, str], ...] = (
    {
        "input": "distributions",
        "requirement": "an approved distribution per driven activity or cost account, with its source",
    },
    {
        "input": "correlations",
        "requirement": "an approved correlation matrix, or an explicit statement of independence",
    },
    {"input": "seed", "requirement": "the seed and iteration count that make the run reproducible"},
    {
        "input": "approval",
        "requirement": "a distribution set registered as approved for this deployment",
    },
)
APPROVED_DISTRIBUTION_SETS: tuple[str, ...] = ()

DEFAULT_STALE_AFTER_DAYS = 90
_TRUE_FLAGS = ("1", "true", "yes", "on")
_FALSE_FLAGS = ("0", "false", "no", "off")
_MAX_REGISTER_ROWS = 60
_MAX_FACTS_PER_DOMAIN = 12
_MAX_CANDIDATES = 40
_MAX_HISTORY_SAMPLE = 5

#: The register's own derivation, quoted from the values ``risk_exposure_level`` actually
#: uses. A test recomputes all 25 cells so this declaration cannot drift from the function.
EXPOSURE_METHOD: dict[str, Any] = {
    "name": "probability_times_impact",
    "authority": "construction_pm.risk_persistence.risk_exposure_level",
    "inputs": ("probability (1..5, human-recorded)", "impact (1..5, human-recorded)"),
    "formula": "score = probability * impact",
    "bands": [
        {"level": "low", "score_range": "1..4"},
        {"level": "medium", "score_range": "5..9"},
        {"level": "high", "score_range": "10..16"},
        {"level": "critical", "score_range": "17..25"},
    ],
    "stored_separately": False,
}

IDENTIFY_RULES: tuple[dict[str, Any], ...] = (
    {
        "rule_id": "RISK-R1",
        "kind": "exposure",
        "statement": "A stored risk is at high or critical exposure and is not closed.",
        "threshold": "exposure_level in {high, critical} and status != closed",
        "inputs": ("probability", "impact", "status"),
        "observed_or_inferred": "inferred_candidate",
    },
    {
        "rule_id": "RISK-R2",
        "kind": "response_overdue",
        "statement": "A stored risk's response due date has passed and the risk is still open.",
        "threshold": "response_due_date < as_of and status != closed",
        "inputs": ("response_due_date", "status", "as_of"),
        "observed_or_inferred": "inferred_candidate",
    },
    {
        "rule_id": "RISK-R3",
        "kind": "response_gap",
        "statement": "A stored risk is active with no response owner or no response due date.",
        "threshold": "status != closed and (response_owner is null or response_due_date is null)",
        "inputs": ("status", "response_owner", "response_due_date"),
        "observed_or_inferred": "inferred_candidate",
    },
    {
        "rule_id": "RISK-R4",
        "kind": "stale_review",
        "statement": "A stored risk has been open past the review window without a status change.",
        "threshold": "status in {open, monitoring} and as_of - date_identified > stale_after_days",
        "inputs": ("date_identified", "status", "stale_after_days", "as_of"),
        "observed_or_inferred": "inferred_candidate",
    },
    {
        "rule_id": "RISK-R5",
        "kind": "unmanaged_exposure",
        "statement": (
            "The latest stored checker run reports violations in this domain while the register "
            "holds no open risk for it."
        ),
        "threshold": "violations > 0 for a check mapped to the domain and open risks in domain == 0",
        "inputs": ("checker violations per check", "register rows by category"),
        "observed_or_inferred": "inferred_candidate",
    },
    {
        "rule_id": "RISK-R6",
        "kind": "coverage_check",
        "statement": (
            "The latest stored checker run reports violations in this domain that the open risks "
            "in the domain do not mention, so the register may understate it."
        ),
        "threshold": "violations > 0 for a check mapped to the domain and open risks in domain > 0",
        "inputs": ("checker violations per check", "register rows by category"),
        "observed_or_inferred": "inferred_candidate",
    },
    {
        "rule_id": "RISK-R7",
        "kind": "cost_overrun",
        "statement": "Recorded actual cost exceeds the current approved budget in a currency.",
        "threshold": "cost actual_amount > budget current_budget, same currency, no conversion",
        "inputs": ("cost summary actual_amount", "budget summary current_budget"),
        "observed_or_inferred": "inferred_candidate",
    },
    {
        "rule_id": "RISK-R8",
        "kind": "funding_gap",
        "statement": "A currency's funding balance is negative against its current budget.",
        "threshold": "budget summary funding_balance < 0",
        "inputs": ("budget summary funding_balance",),
        "observed_or_inferred": "inferred_candidate",
    },
    {
        "rule_id": "RISK-R9",
        "kind": "unapproved_change",
        "statement": (
            "A currency carries budget changes that are not yet approved, so the current budget "
            "may move from the figure every other answer quotes."
        ),
        "threshold": "budget summary pending_changes > 0",
        "inputs": ("budget summary pending_changes",),
        "observed_or_inferred": "inferred_candidate",
    },
)

_SCORING_REFUSAL = (
    "RISK_RATING_METHOD_REQUIRED: probability and impact are human-recorded inputs to the "
    "register. This tool may cite the exposure the register derives from stored ratings, but it "
    "never proposes a rating for a candidate."
)

_RULE_INDEX = {rule["rule_id"]: rule for rule in IDENTIFY_RULES}


@dataclass(frozen=True)
class RiskToolDependencies:
    """The canonical register plus the optional evidence sources this deployment supplies.

    ``checker`` is optional because the risk tools must answer from the register alone where
    the Project Checker is not mounted; when it is, the candidate rules read the newest
    *stored* run rather than starting one, so a risk question never writes a report.
    """

    risk_api: RiskAPI
    risk_store: object
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None
    checker: ProjectCheckerService | None = None
    cost_api: Any | None = None
    budget_api: Any | None = None
    clock: Callable[[], datetime] | None = None


def _auth_context(
    context: AIActionRuntimeContext, dependencies: RiskToolDependencies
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


def _checked_scope(
    context: AIActionRuntimeContext, dependencies: RiskToolDependencies
) -> BackendScope:
    """Server-side identity and grant, never taken from the payload."""

    if not context.project_id.strip():
        raise AIActionRuntimeError("RISK_PROJECT_SCOPE_REQUIRED")
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("RISK_PROJECT_REVISION_INVALID") from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError("RISK_PROJECT_REVISION_INVALID")
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
        raise AIActionRuntimeError("RISK_NOT_AUTHORIZED")
    return BackendScope(context.tenant_id, context.project_id, revision)


def _as_of(dependencies: RiskToolDependencies) -> date:
    now = dependencies.clock() if dependencies.clock is not None else datetime.now()
    return now.date() if isinstance(now, datetime) else now


def _iso_day(value: object) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


def _register_rows(answer: Mapping[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(answer, Mapping):
        raise AIActionRuntimeError("RISK_REGISTER_UNAVAILABLE")
    code = answer.get("code")
    if code:
        raise AIActionRuntimeError(str(code))
    if "risks" not in answer:
        raise AIActionRuntimeError("RISK_REGISTER_UNAVAILABLE")
    return [dict(item) for item in answer["risks"] or ()]


def _listed_rows(
    dependencies: RiskToolDependencies,
    scope: BackendScope,
    auth: AuthorizationContext,
    **filters: str | None,
) -> list[dict[str, Any]]:
    kwargs = {key: value for key, value in filters.items() if value is not None}
    return _register_rows(
        dependencies.risk_api.list_risks(
            tenant_id=scope.tenant_id, project_id=scope.project_id, context=auth, **kwargs
        )
    )


def _counts(rows: list[dict[str, Any]], key: str, vocabulary: tuple[str, ...]) -> dict[str, int]:
    counts = {value: 0 for value in vocabulary}
    for row in rows:
        value = str(row.get(key) or "")
        counts[value] = counts.get(value, 0) + 1
    return counts


def _observations(
    rows: list[dict[str, Any]], as_of: date, stale_after_days: int
) -> list[dict[str, Any]]:
    """Facts about the register itself, computed from stored columns only."""

    active = [row for row in rows if str(row.get("status")) != "closed"]
    no_owner = [
        str(row["risk_id"])
        for row in active
        if not str(row.get("response_owner") or "").strip()
    ]
    no_due = [
        str(row["risk_id"])
        for row in active
        if not str(row.get("response_due_date") or "").strip()
    ]
    overdue = [
        str(row["risk_id"])
        for row in active
        if (due := _iso_day(row.get("response_due_date"))) is not None and due < as_of
    ]
    high_exposure = [
        str(row["risk_id"])
        for row in active
        if str(row.get("exposure_level")) in {"high", "critical"}
    ]
    stale = [
        str(row["risk_id"])
        for row in active
        if str(row.get("status")) in {"open", "monitoring"}
        and (found := _iso_day(row.get("date_identified"))) is not None
        and (as_of - found).days > stale_after_days
    ]
    return [
        {
            "observation_id": "RISK-OBS-NO-RESPONSE-OWNER",
            "count": len(no_owner),
            "risk_ids": no_owner,
            "basis": "status is not closed and response_owner is empty",
        },
        {
            "observation_id": "RISK-OBS-NO-RESPONSE-DUE-DATE",
            "count": len(no_due),
            "risk_ids": no_due,
            "basis": "status is not closed and response_due_date is empty",
        },
        {
            "observation_id": "RISK-OBS-RESPONSE-OVERDUE",
            "count": len(overdue),
            "risk_ids": overdue,
            "basis": f"response_due_date is before {as_of.isoformat()} and status is not closed",
        },
        {
            "observation_id": "RISK-OBS-HIGH-OR-CRITICAL-EXPOSURE",
            "count": len(high_exposure),
            "risk_ids": high_exposure,
            "basis": "the register's derived exposure_level is high or critical and status is not closed",
        },
        {
            "observation_id": "RISK-OBS-STALE-WITHOUT-REVIEW",
            "count": len(stale),
            "risk_ids": stale,
            "basis": (
                f"status is open or monitoring and date_identified is more than "
                f"{stale_after_days} days before {as_of.isoformat()}"
            ),
        },
    ]


def _category_coverage(rows: list[dict[str, Any]]) -> dict[str, Any]:
    by_category = _counts(rows, "category", RISK_CATEGORIES)
    return {
        "by_category": by_category,
        "categories_with_no_entry": [
            category for category in RISK_CATEGORIES if by_category.get(category, 0) == 0
        ],
        "note": (
            "An empty category is an observed absence in the register, not a statement that the "
            "project has no such risk."
        ),
    }


def _absent_checker_evidence(status: str, reason: str, **extra: Any) -> dict[str, Any]:
    """One shape for every status where there is no citable run.

    A consumer should not have to infer whether an absent ``run_id`` key means the checker was
    never wired or that its newest run could not be opened, so both spell the absence out.
    """

    return {
        "status": status,
        "reason": reason,
        "run_id": None,
        "digest": None,
        "domains_covered": [],
        **extra,
    }


def _checker_evidence(
    dependencies: RiskToolDependencies, scope: BackendScope
) -> dict[str, Any]:
    """The newest *stored* checker run, without starting one.

    A checker run appends an immutable report row, so a read tool that quietly triggered one
    would leave the engineer with a report they never asked for. Where no run exists the
    answer says so and names the tool that produces one.
    """

    checker = dependencies.checker
    if checker is None:
        return _absent_checker_evidence(
            "not_composed", "RISK_CHECKER_SERVICE_NOT_COMPOSED"
        )
    try:
        runs = list(checker.list_runs(scope, limit=1)["runs"])
    except (ProjectCheckerApiError, ProjectCheckerPersistenceError) as exc:
        return _absent_checker_evidence(
            "unreadable", str(getattr(exc, "code", "RISK_CHECKER_RUNS_UNREADABLE"))
        )
    if not runs:
        return _absent_checker_evidence(
            "not_run",
            "RISK_CHECKER_EVIDENCE_NOT_RUN",
            hint="compliance.run_checks produces the stored run this tool reads.",
        )
    newest = dict(runs[0])
    run_id = str(newest.get("run_id") or "")
    try:
        document = checker.open_run(scope, run_id)
    except (ProjectCheckerApiError, ProjectCheckerPersistenceError) as exc:
        return _absent_checker_evidence(
            "unreadable", str(getattr(exc, "code", "RISK_CHECKER_RUN_UNREADABLE"))
        )
    if not isinstance(document, Mapping) or str(document.get("digest") or "") != str(
        newest.get("digest") or ""
    ):
        # The cited violations have to be the ones the register holds under this run id.
        return _absent_checker_evidence(
            "unreadable", "RISK_CHECKER_RUN_READ_BACK_FAILED"
        )
    per_domain: dict[str, list[dict[str, Any]]] = {domain: [] for domain in CANDIDATE_DOMAINS}
    unmapped: list[str] = []
    for check in document.get("flat") or ():
        check_id = str(check.get("check_id") or "")
        domain = CHECK_DOMAIN_MAP.get(check_id)
        if domain is None:
            if check_id:
                unmapped.append(check_id)
            continue
        per_domain[domain].append(
            {
                "check_id": check["check_id"],
                "title": check["title"],
                "group": check["group"],
                "severity": check["severity"],
                "severity_label": check["severity_label"],
                "status": check["status"],
                "violation_count": int(check.get("violation_count") or 0),
            }
        )
    return {
        "status": "available",
        "run_id": run_id,
        "digest": str(newest.get("digest") or ""),
        "requested_at": newest.get("requested_at"),
        "generated_at": document.get("generated_at"),
        "totals": document.get("totals"),
        "report_html_path": document.get("report_html_path")
        or f"/api/projects/{scope.project_id}/p6/project-checker/runs/{run_id}/report.html",
        "service_contract": CHECKER_CONTRACT_VERSION,
        "domains_covered": [
            domain for domain in CANDIDATE_DOMAINS if per_domain[domain]
        ],
        "checks_by_domain": per_domain,
        # A checker rule this module has no domain for would otherwise vanish from the answer
        # as though it had passed, so it is named instead.
        "unmapped_checker_rules": sorted(set(unmapped)),
        "mapped_checker_rules": len(CHECK_DOMAIN_MAP),
        "published_checker_rules": len(CHECKS),
    }


def _money(value: object) -> Decimal | None:
    if isinstance(value, Decimal):
        return value
    if value is None or isinstance(value, bool) or isinstance(value, (int, float)):
        return None if value is None else Decimal(str(value))
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _summary_currencies(answer: Mapping[str, Any], key: str) -> tuple[str, list[dict[str, Any]]]:
    if not isinstance(answer, Mapping):
        raise AIActionRuntimeError("RISK_COST_SERVICE_UNAVAILABLE")
    if answer.get("code"):
        raise AIActionRuntimeError(str(answer["code"]))
    if key not in answer:
        raise AIActionRuntimeError("RISK_COST_SERVICE_UNAVAILABLE")
    return (
        str(answer.get("contract_version") or ""),
        [dict(item) for item in answer[key] or ()],
    )


def _cost_evidence(
    dependencies: RiskToolDependencies,
    scope: BackendScope,
    auth: AuthorizationContext,
) -> dict[str, Any]:
    """Budget and cost summaries per currency, with no conversion between them.

    Both APIs answer with stored money text. Pairing them by currency is arithmetic on those
    stored values, not a cost engine: the tool never forecasts, never apportions overhead and
    never converts a currency it was not given a rate for.
    """

    if dependencies.budget_api is None or dependencies.cost_api is None:
        return {
            "status": "not_composed",
            "reason": "RISK_COST_SERVICE_NOT_COMPOSED",
            "currencies": [],
        }
    try:
        budget_contract, budget_rows = _summary_currencies(
            dependencies.budget_api.summary(
                tenant_id=scope.tenant_id, project_id=scope.project_id, context=auth
            ),
            "currencies",
        )
        cost_contract, cost_rows = _summary_currencies(
            dependencies.cost_api.summary(
                tenant_id=scope.tenant_id, project_id=scope.project_id, context=auth
            ),
            "currencies",
        )
    except AIActionRuntimeError as exc:
        return {"status": "unreadable", "reason": str(exc), "currencies": []}
    budget_by_currency = {str(row.get("currency")): row for row in budget_rows}
    cost_by_currency = {str(row.get("currency")): row for row in cost_rows}
    rows: list[dict[str, Any]] = []
    for currency in sorted(set(budget_by_currency) | set(cost_by_currency)):
        budget_row = budget_by_currency.get(currency, {})
        cost_row = cost_by_currency.get(currency, {})
        actual = _money(cost_row.get("actual_amount"))
        current_budget = _money(budget_row.get("current_budget"))
        funding_balance = _money(budget_row.get("funding_balance"))
        rows.append(
            {
                "currency": currency,
                "budget": {
                    key: budget_row.get(key)
                    for key in (
                        "original_budget",
                        "approved_changes",
                        "current_budget",
                        "pending_changes",
                        "funding",
                        "funding_balance",
                    )
                },
                "cost": {
                    key: cost_row.get(key)
                    for key in (
                        "planned_amount",
                        "actual_amount",
                        "remaining_amount",
                        "expense_count",
                    )
                },
                "overrun_amount": (
                    None
                    if actual is None or current_budget is None
                    else str(actual - current_budget)
                ),
                "under_funded": None if funding_balance is None else funding_balance < 0,
            }
        )
    return {
        "status": "available",
        "budget_contract": budget_contract,
        "cost_contract": cost_contract,
        "currencies": rows,
        "conversion": "none: every figure stays in the currency it is stored in",
    }


def _requested_domains(value: object) -> tuple[str, ...]:
    if value is None:
        return CANDIDATE_DOMAINS
    raw = [part.strip() for part in value.split(",")] if isinstance(value, str) else value
    if not isinstance(raw, (list, tuple)) or not raw:
        raise AIActionRuntimeError("RISK_DOMAIN_LIST_INVALID")
    domains = tuple(str(item).strip() for item in raw)
    unknown = [domain for domain in domains if domain not in CANDIDATE_DOMAINS]
    if unknown:
        raise AIActionRuntimeError("RISK_DOMAIN_UNSUPPORTED")
    return tuple(dict.fromkeys(domains))


def _monte_carlo_key(value: object) -> str:
    parts: list[str] = []
    current: list[str] = []
    for char in str(value or "").strip().lower():
        if char.isalnum():
            current.append(char)
        elif current:
            parts.append("".join(current))
            current = []
    if current:
        parts.append("".join(current))
    return "-".join(parts)


def _requested_method(payload: Mapping[str, object]) -> str:
    """Resolve the requested method, refusing Monte Carlo before anything is computed.

    The refusal is split so the caller learns which gate it met: an incomplete request is a
    missing input, a complete one is an unapproved distribution set. Both are refusals;
    neither is a Monte Carlo answer with a disclaimer.
    """

    key = _monte_carlo_key(payload.get("method"))
    if not key or key in {"declared-rules", "declared-rules-v1", "rules", "declared"}:
        return "declared-rules"
    if key.startswith("monte-carlo"):
        missing = [
            name
            for name, present in (
                ("distributions", bool(payload.get("distributions"))),
                ("correlations", bool(payload.get("correlations"))),
                ("seed", payload.get("seed") not in (None, "")),
            )
            if not present
        ]
        if missing:
            raise AIActionRuntimeError("RISK_MONTE_CARLO_INPUTS_REQUIRED")
        if not APPROVED_DISTRIBUTION_SETS:
            raise AIActionRuntimeError("RISK_MONTE_CARLO_DISTRIBUTION_SET_UNAPPROVED")
        raise AIActionRuntimeError("RISK_MONTE_CARLO_ENGINE_NOT_COMPOSED")
    raise AIActionRuntimeError("RISK_METHOD_UNSUPPORTED")


def build_risk_register_read_tool(
    *,
    dependencies: RiskToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read the canonical risk register with its own derivation and vocabulary attached."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {
            "category", "status", "exposure", "response_strategy", "search", "detail", "limit",
        }:
            raise AIActionRuntimeError("RISK_REGISTER_PAYLOAD_INVALID")
        validated: dict[str, object] = {}
        for key, vocabulary, code in (
            ("category", RISK_CATEGORIES, "RISK_FILTER_CATEGORY_INVALID"),
            ("status", RISK_STATUSES, "RISK_FILTER_STATUS_INVALID"),
            ("exposure", EXPOSURE_LEVELS, "RISK_FILTER_EXPOSURE_INVALID"),
            ("response_strategy", RISK_STRATEGIES, "RISK_FILTER_STRATEGY_INVALID"),
        ):
            value = payload.get(key)
            if value is None or (isinstance(value, str) and not value.strip()):
                continue
            text = str(value).strip()
            if text not in vocabulary:
                raise AIActionRuntimeError(code)
            validated[key] = text
        search = payload.get("search")
        if search is not None:
            if not isinstance(search, str) or not search.strip():
                raise AIActionRuntimeError("RISK_FILTER_SEARCH_INVALID")
            validated["search"] = search.strip()
        detail = payload.get("detail")
        if detail is None:
            detail = "summary"
        if not isinstance(detail, str) or detail.strip() not in {"summary", "full"}:
            raise AIActionRuntimeError("RISK_REGISTER_DETAIL_INVALID")
        validated["detail"] = detail.strip()
        limit = payload.get("limit")
        if limit is None:
            limit = _MAX_REGISTER_ROWS
        if isinstance(limit, str):
            limit = int(limit) if limit.strip().isdigit() else -1
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= _MAX_REGISTER_ROWS:
            raise AIActionRuntimeError("RISK_REGISTER_LIMIT_INVALID")
        validated["limit"] = limit
        return validated

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        _checked_scope(context, dependencies)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        scope = _checked_scope(context, dependencies)
        auth = _auth_context(context, dependencies)
        rows = _listed_rows(
            dependencies,
            scope,
            auth,
            category=payload.get("category"),
            status=payload.get("status"),
            exposure=payload.get("exposure"),
            response_strategy=payload.get("response_strategy"),
            search=payload.get("search"),
        )
        limit = int(payload["limit"])
        page = rows[:limit]
        as_of = _as_of(dependencies)
        read_back: list[dict[str, Any]] = []
        for row in page[:3]:
            stored = dependencies.risk_api.read_risk(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                risk_id=str(row["risk_id"]),
                context=auth,
            )
            if not isinstance(stored, Mapping) or stored.get("code"):
                raise AIActionRuntimeError(
                    str(stored.get("code"))
                    if isinstance(stored, Mapping) and stored.get("code")
                    else "RISK_REGISTER_READ_BACK_FAILED"
                )
            cited = {
                "risk_id": row["risk_id"],
                "probability": row["probability"],
                "impact": row["impact"],
                "score": row["score"],
                "exposure_level": row["exposure_level"],
                "status": row["status"],
                "revision": row["revision"],
            }
            reopened = {key: stored.get(key) for key in cited}
            if reopened != cited:
                raise AIActionRuntimeError("RISK_REGISTER_READ_BACK_FAILED")
            read_back.append({"risk_id": row["risk_id"], "verified": True})
        histories: list[dict[str, Any]] = []
        if payload["detail"] == "full":
            for row in page[:_MAX_HISTORY_SAMPLE]:
                events = dependencies.risk_api.risk_history(
                    tenant_id=scope.tenant_id,
                    project_id=scope.project_id,
                    risk_id=str(row["risk_id"]),
                    context=auth,
                )
                if events.get("code"):
                    raise AIActionRuntimeError(str(events["code"]))
                listed = [dict(item) for item in events.get("events") or ()]
                histories.append(
                    {
                        "risk_id": str(row["risk_id"]),
                        "event_count": len(listed),
                        "latest_event": listed[-1] if listed else None,
                    }
                )
        return {
            "contract_version": "ai-risk-register-read.v1",
            "kind": "risk_register",
            "register_contract": RISK_API_VERSION,
            "scope": {"tenant_id": scope.tenant_id, "project_id": scope.project_id},
            "filters": {
                key: payload.get(key)
                for key in ("category", "status", "exposure", "response_strategy", "search")
                if payload.get(key) is not None
            },
            "risks": page,
            "risk_count": len(rows),
            "returned_count": len(page),
            "truncated": len(page) < len(rows),
            "totals": {
                "by_category": _counts(rows, "category", RISK_CATEGORIES),
                "by_status": _counts(rows, "status", RISK_STATUSES),
                "by_exposure": _counts(rows, "exposure_level", EXPOSURE_LEVELS),
            },
            "observations": _observations(rows, as_of, DEFAULT_STALE_AFTER_DAYS),
            "category_coverage": _category_coverage(rows),
            "exposure_method": EXPOSURE_METHOD,
            "vocabularies": {
                "categories": list(RISK_CATEGORIES),
                "statuses": list(RISK_STATUSES),
                "response_strategies": list(RISK_STRATEGIES),
                "exposure_levels": list(EXPOSURE_LEVELS),
            },
            "status_transitions": {
                status: sorted(targets) for status, targets in RISK_STATUS_TRANSITIONS.items()
            },
            "as_of": as_of.isoformat(),
            "audit_histories": histories,
            "read_back": {"verified": True, "risks": read_back},
            "scoring_note": (
                "probability and impact are stored human-recorded ratings; exposure_level and "
                "score are derived by the register from them and are not separate facts."
            ),
            "provenance": {
                "service": "risk-api",
                "service_contract": RISK_API_VERSION,
                "actor_id": context.subject_id,
                "idempotency_key": idempotency_key,
            },
        }

    return AIActionToolDefinition(
        tool_name="risk.register_read",
        action="read",
        resource_domain="risk",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the project's canonical risk register: stored risks with their recorded "
            "probability, impact and the exposure the register derives, totals by category, "
            "status and exposure, the lifecycle vocabulary and legal status transitions, and "
            "observations about missing response owners, overdue or stale entries. Cites the "
            "derivation it used and reads rows back before reporting them."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "category": {"type": "string", "enum": list(RISK_CATEGORIES)},
                "status": {"type": "string", "enum": list(RISK_STATUSES)},
                "exposure": {"type": "string", "enum": list(EXPOSURE_LEVELS)},
                "response_strategy": {"type": "string", "enum": list(RISK_STRATEGIES)},
                "search": {"type": "string", "minLength": 1},
                "detail": {"type": "string", "enum": ["summary", "full"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": _MAX_REGISTER_ROWS},
            },
        },
    )


def build_identify_project_risks_tool(
    *,
    dependencies: RiskToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Surface observed facts and rule-derived candidates, with ratings left to the register."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {
            "domains", "method", "stale_after_days", "include_checker_evidence",
            "include_cost_evidence", "distributions", "correlations", "seed",
        }:
            raise AIActionRuntimeError("RISK_IDENTIFY_PAYLOAD_INVALID")
        method = _requested_method(payload)
        stale = payload.get("stale_after_days")
        if stale is None:
            stale = DEFAULT_STALE_AFTER_DAYS
        if isinstance(stale, str):
            stale = int(stale) if stale.strip().isdigit() else -1
        if not isinstance(stale, int) or isinstance(stale, bool) or not 1 <= stale <= 3650:
            raise AIActionRuntimeError("RISK_STALE_WINDOW_INVALID")

        def flag(key: str) -> bool:
            value = payload.get(key)
            if value is None:
                return True
            if isinstance(value, bool):
                return value
            # A connector can hand over a string where the schema says boolean. The known
            # spellings are honoured; anything else is refused instead of being guessed at,
            # because "maybe" read as false silently drops the checker evidence a caller asked for.
            if isinstance(value, str):
                text = value.strip().lower()
                if text in _TRUE_FLAGS:
                    return True
                if text in _FALSE_FLAGS:
                    return False
            raise AIActionRuntimeError(f"RISK_{key.upper()}_INVALID")

        return {
            "domains": _requested_domains(payload.get("domains")),
            "method": method,
            "stale_after_days": stale,
            "include_checker_evidence": flag("include_checker_evidence"),
            "include_cost_evidence": flag("include_cost_evidence"),
        }

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        scope = _checked_scope(context, dependencies)
        checker = dependencies.checker
        if checker is not None and payload["include_checker_evidence"]:
            known = {str(row["project_id"]) for row in checker.available_projects(scope)}
            if scope.project_id not in known:
                raise AIActionRuntimeError("RISK_PROJECT_UNKNOWN")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        scope = _checked_scope(context, dependencies)
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("RISK_TOOL_SCOPE_MISMATCH")
        auth = _auth_context(context, dependencies)
        rows = _listed_rows(dependencies, scope, auth)
        as_of = _as_of(dependencies)
        stale_after_days = int(payload["stale_after_days"])
        domains = tuple(payload["domains"])
        checker_evidence = (
            _checker_evidence(dependencies, scope)
            if payload["include_checker_evidence"]
            else {"status": "excluded", "reason": "RISK_CHECKER_EVIDENCE_EXCLUDED", "domains_covered": []}
        )
        open_by_domain: dict[str, list[dict[str, Any]]] = {domain: [] for domain in CANDIDATE_DOMAINS}
        for row in rows:
            if str(row.get("status")) == "closed":
                continue
            category = str(row.get("category"))
            if category in open_by_domain:
                open_by_domain[category].append(row)

        observed_facts: list[dict[str, Any]] = []
        candidates: list[dict[str, Any]] = []

        def add_fact(domain: str, fact: dict[str, Any]) -> None:
            for existing in observed_facts:
                if existing["domain"] == domain and existing["fact_id"] == fact["fact_id"]:
                    return
            observed_facts.append({"domain": domain, **fact})

        def add_candidate(domain: str, rule_id: str, candidate: dict[str, Any]) -> None:
            rule = _RULE_INDEX[rule_id]
            candidates.append(
                {
                    "candidate_id": f"{rule_id}:{domain}:{candidate['local_id']}",
                    "rule_id": rule_id,
                    "rule_version": IDENTIFY_RULES_VERSION,
                    "rule_statement": rule["statement"],
                    "rule_threshold": rule["threshold"],
                    "domain": domain,
                    "kind": candidate["kind"],
                    "statement": candidate["statement"],
                    "inputs": candidate["inputs"],
                    "evidence_refs": candidate["evidence_refs"],
                    "register_coverage": candidate.get("register_coverage", {}),
                    "observed_or_inferred": "inferred_candidate",
                    **({"recommended_register_entry": candidate["recommended_register_entry"]}
                       if "recommended_register_entry" in candidate else {}),
                }
            )

        def unscored() -> dict[str, Any]:
            return {
                "probability": None,
                "impact": None,
                "score": None,
                "exposure_level": None,
                "reason": _SCORING_REFUSAL,
            }

        for domain in domains:
            for row in open_by_domain[domain]:
                risk_id = str(row["risk_id"])
                observed_facts.append(
                    {
                        "domain": domain,
                        "fact_id": f"FACT:register:{risk_id}",
                        "source": "risk-register",
                        "source_contract": RISK_API_VERSION,
                        "kind": "stored_risk",
                        "observed": {
                            "risk_id": risk_id,
                            "title": row.get("title"),
                            "category": row.get("category"),
                            "status": row.get("status"),
                            "probability": row.get("probability"),
                            "impact": row.get("impact"),
                            "score": row.get("score"),
                            "exposure_level": row.get("exposure_level"),
                            "response_strategy": row.get("response_strategy"),
                            "response_owner": row.get("response_owner"),
                            "response_due_date": row.get("response_due_date"),
                            "date_identified": row.get("date_identified"),
                            "revision": row.get("revision"),
                        },
                    }
                )
                if str(row.get("exposure_level")) in {"high", "critical"}:
                    add_candidate(
                        domain,
                        "RISK-R1",
                        {
                            "local_id": risk_id,
                            "kind": "exposure",
                            "statement": (
                                f"Stored risk {risk_id} ({row.get('title')}) sits at "
                                f"{row.get('exposure_level')} exposure while its status is "
                                f"{row.get('status')}; confirm the response is being executed."
                            ),
                            "inputs": {
                                "probability": row.get("probability"),
                                "impact": row.get("impact"),
                                "score": row.get("score"),
                                "exposure_level": row.get("exposure_level"),
                                "status": row.get("status"),
                            },
                            "evidence_refs": [
                                {
                                    "source": "risk-register",
                                    "contract": RISK_API_VERSION,
                                    "risk_id": risk_id,
                                    "revision": row.get("revision"),
                                }
                            ],
                            "register_coverage": {"risk_ids": [risk_id], "recorded": True},
                        },
                    )
                due = _iso_day(row.get("response_due_date"))
                if due is not None and due < as_of:
                    add_candidate(
                        domain,
                        "RISK-R2",
                        {
                            "local_id": risk_id,
                            "kind": "response_overdue",
                            "statement": (
                                f"Stored risk {risk_id} had a response due on {due.isoformat()}, "
                                f"which is { (as_of - due).days } days before {as_of.isoformat()},"
                                f" and is still {row.get('status')}."
                            ),
                            "inputs": {
                                "response_due_date": row.get("response_due_date"),
                                "status": row.get("status"),
                                "as_of": as_of.isoformat(),
                            },
                            "evidence_refs": [
                                {
                                    "source": "risk-register",
                                    "contract": RISK_API_VERSION,
                                    "risk_id": risk_id,
                                    "revision": row.get("revision"),
                                }
                            ],
                            "register_coverage": {"risk_ids": [risk_id], "recorded": True},
                        },
                    )
                if not str(row.get("response_owner") or "").strip() or due is None:
                    missing = [
                        field
                        for field, present in (
                            ("response_owner", bool(str(row.get("response_owner") or "").strip())),
                            ("response_due_date", due is not None),
                        )
                        if not present
                    ]
                    add_candidate(
                        domain,
                        "RISK-R3",
                        {
                            "local_id": risk_id,
                            "kind": "response_gap",
                            "statement": (
                                f"Stored risk {risk_id} is {row.get('status')} with no "
                                f"{' and no '.join(missing)} recorded."
                            ),
                            "inputs": {
                                "missing_fields": missing,
                                "status": row.get("status"),
                                "response_owner": row.get("response_owner"),
                                "response_due_date": row.get("response_due_date"),
                            },
                            "evidence_refs": [
                                {
                                    "source": "risk-register",
                                    "contract": RISK_API_VERSION,
                                    "risk_id": risk_id,
                                    "revision": row.get("revision"),
                                }
                            ],
                            "register_coverage": {"risk_ids": [risk_id], "recorded": True},
                        },
                    )
                found = _iso_day(row.get("date_identified"))
                if str(row.get("status")) in {"open", "monitoring"} and found is not None:
                    age = (as_of - found).days
                    if age > stale_after_days:
                        add_candidate(
                            domain,
                            "RISK-R4",
                            {
                                "local_id": risk_id,
                                "kind": "stale_review",
                                "statement": (
                                    f"Stored risk {risk_id} has been {row.get('status')} for "
                                    f"{age} days (identified {found.isoformat()}), past the "
                                    f"{stale_after_days}-day review window."
                                ),
                                "inputs": {
                                    "date_identified": row.get("date_identified"),
                                    "age_days": age,
                                    "stale_after_days": stale_after_days,
                                    "status": row.get("status"),
                                },
                                "evidence_refs": [
                                    {
                                        "source": "risk-register",
                                        "contract": RISK_API_VERSION,
                                        "risk_id": risk_id,
                                        "revision": row.get("revision"),
                                    }
                                ],
                                "register_coverage": {"risk_ids": [risk_id], "recorded": True},
                            },
                        )

        checks_by_domain = checker_evidence.get("checks_by_domain") or {}
        for domain in domains:
            for check in checks_by_domain.get(domain) or ():
                if int(check["violation_count"]) <= 0:
                    continue
                fact_id = f"FACT:checker:{check['check_id']}"
                add_fact(
                    domain,
                    {
                        "fact_id": fact_id,
                        "source": "project-checker",
                        "source_contract": CHECKER_CONTRACT_VERSION,
                        "kind": "stored_checker_violations",
                        "observed": {
                            "run_id": checker_evidence["run_id"],
                            "digest": checker_evidence["digest"],
                            "requested_at": checker_evidence.get("requested_at"),
                            **check,
                        },
                    },
                )
                covered = open_by_domain[domain]
                needle = str(check["check_id"]).lower()
                mentioned = [
                    row
                    for row in covered
                    if needle in str(row.get("title") or "").lower()
                    or needle in str(row.get("description") or "").lower()
                ]
                rule_id = "RISK-R5" if not covered else "RISK-R6"
                add_candidate(
                    domain,
                    rule_id,
                    {
                        "local_id": check["check_id"],
                        "kind": "unmanaged_exposure" if rule_id == "RISK-R5" else "coverage_check",
                        "statement": (
                            f"{check['check_id']} ({check['title']}) found "
                            f"{check['violation_count']} {check['severity_label']}-severity "
                            f"violation(s) in stored data, and the register holds "
                            f"{len(covered)} open risk(s) for the {domain} domain"
                            + (
                                "."
                                if not covered
                                else f" that do not name this rule ({', '.join(str(row['risk_id']) for row in mentioned) or 'none mention it by id'})."
                            )
                        ),
                        "inputs": {
                            "check_id": check["check_id"],
                            "violations": check["violation_count"],
                            "severity": check["severity"],
                            "open_risks_in_domain": len(covered),
                            "declared_domain_basis": DOMAIN_EVIDENCE_BASIS[domain],
                        },
                        "evidence_refs": [
                            {
                                "source": "project-checker",
                                "contract": CHECKER_CONTRACT_VERSION,
                                "run_id": checker_evidence["run_id"],
                                "digest": checker_evidence["digest"],
                                "check_id": check["check_id"],
                            }
                        ],
                        "register_coverage": {
                            "risk_ids": [str(row["risk_id"]) for row in covered],
                            "recorded": bool(covered),
                            "mentioning_this_rule": [str(row["risk_id"]) for row in mentioned],
                        },
                        "recommended_register_entry": {
                            "category": domain,
                            "status": "open",
                            "title": f"{check['check_id']}: {check['title']}",
                            **unscored(),
                        },
                    },
                )

        cost_evidence = (
            _cost_evidence(dependencies, scope, auth)
            if payload["include_cost_evidence"]
            else {"status": "excluded", "reason": "RISK_COST_EVIDENCE_EXCLUDED", "currencies": []}
        )
        if "cost" in domains:
            for entry in cost_evidence.get("currencies") or ():
                currency = str(entry["currency"])
                add_fact(
                    "cost",
                    {
                        "fact_id": f"FACT:cost:{currency}",
                        "source": "budget-and-cost-summary",
                        "source_contract": cost_evidence.get("budget_contract") or "",
                        "kind": "stored_cost_and_budget",
                        "observed": {"budget": entry["budget"], "cost": entry["cost"]},
                    },
                )
                overrun = _money(entry.get("overrun_amount"))
                if overrun is not None and overrun > 0:
                    add_candidate(
                        "cost",
                        "RISK-R7",
                        {
                            "local_id": currency,
                            "kind": "cost_overrun",
                            "statement": (
                                f"Recorded actual cost of {entry['cost'].get('actual_amount')} "
                                f"{currency} exceeds the current approved budget of "
                                f"{entry['budget'].get('current_budget')} {currency} by "
                                f"{overrun} {currency}."
                            ),
                            "inputs": {
                                "currency": currency,
                                "actual_amount": entry["cost"].get("actual_amount"),
                                "current_budget": entry["budget"].get("current_budget"),
                                "difference": str(overrun),
                            },
                            "evidence_refs": [
                                {
                                    "source": "cost-summary",
                                    "contract": cost_evidence.get("cost_contract"),
                                    "currency": currency,
                                },
                                {
                                    "source": "budget-summary",
                                    "contract": cost_evidence.get("budget_contract"),
                                    "currency": currency,
                                },
                            ],
                            "register_coverage": {
                                "risk_ids": [
                                    str(row["risk_id"]) for row in open_by_domain["cost"]
                                ],
                                "recorded": bool(open_by_domain["cost"]),
                            },
                        },
                    )
                if entry.get("under_funded") is True:
                    add_candidate(
                        "cost",
                        "RISK-R8",
                        {
                            "local_id": currency,
                            "kind": "funding_gap",
                            "statement": (
                                f"Funding for {currency} is {entry['budget'].get('funding_balance')} "
                                f"against a current budget of "
                                f"{entry['budget'].get('current_budget')} {currency}."
                            ),
                            "inputs": {
                                "currency": currency,
                                "funding_balance": entry["budget"].get("funding_balance"),
                                "current_budget": entry["budget"].get("current_budget"),
                            },
                            "evidence_refs": [
                                {
                                    "source": "budget-summary",
                                    "contract": cost_evidence.get("budget_contract"),
                                    "currency": currency,
                                }
                            ],
                            "register_coverage": {
                                "risk_ids": [
                                    str(row["risk_id"]) for row in open_by_domain["cost"]
                                ],
                                "recorded": bool(open_by_domain["cost"]),
                            },
                        },
                    )
                pending = _money(entry["budget"].get("pending_changes"))
                if pending is not None and pending > 0:
                    add_candidate(
                        "cost",
                        "RISK-R9",
                        {
                            "local_id": currency,
                            "kind": "unapproved_change",
                            "statement": (
                                f"{pending} {currency} of budget change is pending approval, so "
                                f"the current budget other answers quote may still move."
                            ),
                            "inputs": {
                                "currency": currency,
                                "pending_changes": entry["budget"].get("pending_changes"),
                            },
                            "evidence_refs": [
                                {
                                    "source": "budget-summary",
                                    "contract": cost_evidence.get("budget_contract"),
                                    "currency": currency,
                                }
                            ],
                            "register_coverage": {
                                "risk_ids": [
                                    str(row["risk_id"]) for row in open_by_domain["cost"]
                                ],
                                "recorded": bool(open_by_domain["cost"]),
                            },
                        },
                    )

        for row in rows:
            category = str(row.get("category"))
            if category in REGISTER_ONLY_CATEGORIES:
                observed_facts.append(
                    {
                        "domain": None,
                        "fact_id": f"FACT:register:{row['risk_id']}",
                        "source": "risk-register",
                        "source_contract": RISK_API_VERSION,
                        "kind": "stored_risk_outside_candidate_domains",
                        "observed": {
                            "risk_id": row["risk_id"],
                            "title": row.get("title"),
                            "category": category,
                            "status": row.get("status"),
                            "exposure_level": row.get("exposure_level"),
                        },
                        "note": (
                            f"{category} is a register category but not one of the four candidate "
                            "domains this capability is scoped to."
                        ),
                    }
                )

        after = _listed_rows(dependencies, scope, auth)
        if [str(row["risk_id"]) for row in after] != [str(row["risk_id"]) for row in rows]:
            # This tool answers from the register and writes nothing; a changed row set means
            # the answer would not be reproducible from the same read.
            raise AIActionRuntimeError("RISK_REGISTER_CHANGED_DURING_READ")

        truncated = len(candidates) > _MAX_CANDIDATES or len(observed_facts) > (
            _MAX_FACTS_PER_DOMAIN * len(domains)
        )
        fact_limit = _MAX_FACTS_PER_DOMAIN * len(domains)
        return {
            "contract_version": "ai-risk-identification.v1",
            "kind": "risk_candidates",
            "register_contract": RISK_API_VERSION,
            "scope": {"tenant_id": scope.tenant_id, "project_id": scope.project_id},
            "method": payload["method"],
            "rules_version": IDENTIFY_RULES_VERSION,
            "rules": [dict(rule) for rule in IDENTIFY_RULES],
            "domains": list(domains),
            "candidate_domains": list(CANDIDATE_DOMAINS),
            "register_only_categories": list(REGISTER_ONLY_CATEGORIES),
            "as_of": as_of.isoformat(),
            "stale_after_days": stale_after_days,
            "observed_facts": observed_facts[:fact_limit],
            "observed_fact_count": len(observed_facts),
            "inferred_candidates": candidates[:_MAX_CANDIDATES],
            "candidate_count": len(candidates),
            "truncated": truncated,
            "sources": {
                "risk_register": {
                    "status": "available",
                    "service_contract": RISK_API_VERSION,
                    "risk_count": len(rows),
                    "totals": {
                        "by_status": _counts(rows, "status", RISK_STATUSES),
                        "by_exposure": _counts(rows, "exposure_level", EXPOSURE_LEVELS),
                    },
                },
                "project_checker": checker_evidence,
                "budget_and_cost": cost_evidence,
            },
            "domain_status": {
                domain: {
                    "evidence_basis": DOMAIN_EVIDENCE_BASIS[domain],
                    "open_risks": len(open_by_domain[domain]),
                    "checker_run": checker_evidence["status"],
                    "cost_service": cost_evidence["status"] if domain == "cost" else None,
                    "limitation": DOMAIN_LIMITATIONS[domain],
                }
                for domain in domains
            },
            "separation": {
                "observed_facts": (
                    "Values read verbatim from the risk register and from the newest stored "
                    "Project Checker run."
                ),
                "inferred_candidates": (
                    "Statements produced by the declared rules above from those values. A "
                    "candidate is not a finding, not an approval, and not in the register until "
                    "a person records it."
                ),
            },
            "scoring_note": _SCORING_REFUSAL,
            "exposure_method": EXPOSURE_METHOD,
            "simulation": {
                "monte_carlo": "unavailable",
                "requirements": [dict(item) for item in MONTE_CARLO_REQUIREMENTS],
                "approved_distribution_sets": list(APPROVED_DISTRIBUTION_SETS),
            },
            "writes": "none",
            "read_back": {"register_unchanged": True, "risk_count": len(after)},
            "provenance": {
                "service": "risk-api",
                "service_contract": RISK_API_VERSION,
                "actor_id": context.subject_id,
                "idempotency_key": idempotency_key,
                "checker_run_id": checker_evidence.get("run_id"),
                "checker_digest": checker_evidence.get("digest"),
                "observed_fact_count": len(observed_facts),
                "candidate_count": len(candidates),
            },
        }

    return AIActionToolDefinition(
        tool_name="risk.identify",
        action="read",
        resource_domain="risk",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Identify project risk candidates across schedule, cost, resource and quality from "
            "the canonical risk register and the newest stored Project Checker run. Returns "
            "observed facts and inferred candidates separately; every candidate names its rule, "
            "version, inputs and evidence, and carries no probability or impact. It writes "
            "nothing, and refuses Monte Carlo without approved distributions, correlations and a "
            "seed."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "domains": {
                    "type": "array",
                    "minItems": 1,
                    "items": {"type": "string", "enum": list(CANDIDATE_DOMAINS)},
                },
                "method": {"type": "string", "minLength": 1},
                "stale_after_days": {"type": "integer", "minimum": 1, "maximum": 3650},
                "include_checker_evidence": {"type": "boolean"},
                "include_cost_evidence": {"type": "boolean"},
                "distributions": {"type": "array", "items": {"type": "object"}},
                "correlations": {"type": "object"},
                "seed": {"type": "integer"},
            },
        },
    )


# --------------------------------------------------------------------------- write surface
#
# ``risk.create`` and ``risk.update`` prepare proposals; neither writes during validation. The rule
# the slice follows is that the register decides every substantive question and the tool forwards its
# code instead of inventing a parallel one: the 1..5 rating range, the nine categories, the four
# statuses and their legal transitions, the closure note, the date order and the idempotency key all
# belong to ``risk_persistence.py``, and the assistant reads them back through the same ``RiskAPI``
# the Risks window answers from.
#
# Where the tool does decide, it decides only about itself:
#   * ``RISK_WRITE_NOT_AUTHORIZED`` - the session's grant, asked of the same policy the service asks
#     (``risk_application.py:168-172``), so a caller who cannot write is refused before a proposal
#     exists rather than after a doomed one has been approved.
#   * ``RISK_REGISTER_READ_BACK_FAILED`` - reused from the read path: a write whose re-read disagrees
#     with the answer is not reportable.
#   * ``RISK_REVISION_DID_NOT_ADVANCE`` - the row must move by exactly one, which is the register's
#     own promise (``risk_persistence.py:421-437``) and the only way an approved proposal can be
#     told apart from a stale one.
#   * ``RISK_UPDATE_NOTHING_TO_CHANGE`` and the payload-shape codes - a proposal that would write
#     nothing is not worth a human decision.

RISK_WRITE_CONTRACT_VERSION = "ai-risk-write.v1"

#: The fields a create may name. ``score`` and ``exposure_level`` are deliberately absent: the
#: register derives them from the stored ratings, so accepting them here would let a proposal assert a
#: risk level the row's own numbers do not produce.
RISK_CREATE_FIELDS = (
    "risk_id", "title", "description", "category", "status", "probability", "impact",
    "response_strategy", "owner", "date_identified", "response_owner", "response_due_date",
    "responsible_manager", "closure_note",
)

#: ``risk_id`` is the row's identity, not a patchable field, so the update vocabulary starts after it.
RISK_PATCH_FIELDS = RISK_CREATE_FIELDS[1:]

RISK_CREATE_REQUIRED = ("risk_id", "title", "category", "probability", "impact",
                        "response_strategy", "owner", "date_identified")
RISK_TEXT_FIELDS = ("risk_id", "title", "category", "status", "response_strategy", "owner",
                    "date_identified")
RISK_RATINGS = ("probability", "impact")
RISK_OPTIONAL_STRINGS = ("description", "response_owner", "response_due_date",
                         "responsible_manager", "closure_note")
#: Which Version 26 Help topic backs each risk page, re-read from the committed corpus with
#: ``tools/help_pdf_lookup.py`` rather than recalled. ``page_index`` is that tool's page number (the
#: position in ``docs/reference/help/<slug>/pages.txt``, which is also the outline entry's page for a
#: topic title); ``printed`` is the footer the cited page carries, and the document code appears on
#: that same page. The four keys match ``comparisons_api.HELP_BASIS`` and ``leveling_log_api`` so an
#: assistant answer can name the document instead of gesturing at "v26". ``creating_risks_procedure``
#: has no outline entry of its own: the topic heading sits at the foot of printed p.50 and its field
#: list continues on p.51, which is where the input names below are actually written.
RISK_HELP_TOPICS: dict[str, dict[str, object]] = {
    "risks_overview": {
        "document": "G57535-02", "chapter": "Adding and Assigning Risks (P6 Professional Only)",
        "title": "Risks (P6 Professional Only)", "page_index": 311, "printed": "Page 49 of 61",
        "help_wording": "plotting the overall impact value with the value entered for Probability",
    },
    "creating_risks": {
        "document": "G57535-02", "chapter": "Adding and Assigning Risks (P6 Professional Only)",
        "title": "Creating Risks (P6 Professional Only)", "page_index": 312, "printed": "Page 50 of 61",
        "help_wording": "Add risks to capture potential threats or opportunities",
    },
    "creating_risks_procedure": {
        "document": "G57535-02", "chapter": "Adding and Assigning Risks (P6 Professional Only)",
        "title": "Creating Risks (P6 Professional Only)", "page_index": 313, "printed": "Page 51 of 61",
        "help_wording": "To add a risk:",
    },
    "responding_to_a_risk": {
        "document": "G57535-02", "chapter": "Adding and Assigning Risks (P6 Professional Only)",
        "title": "Responding to a risk (P6 Professional Only)", "page_index": 315, "printed": "Page 53 of 61",
        "help_wording": "If you decide to respond to a risk, you can choose to select a response",
    },
    "modifying_a_risk": {
        "document": "G57535-02", "chapter": "Adding and Assigning Risks (P6 Professional Only)",
        "title": "Modifying a risk (P6 Professional Only)", "page_index": 315, "printed": "Page 53 of 61",
        "help_wording": "Click the applicable Details tab and make the changes.",
    },
    "deleting_a_risk": {
        "document": "G57535-02", "chapter": "Adding and Assigning Risks (P6 Professional Only)",
        "title": "Deleting a risk (P6 Professional Only)", "page_index": 315, "printed": "Page 53 of 61",
        "help_wording": "Select the risk you want to delete, then choose Edit, Delete.",
    },
    "user_guide_creating_risks": {
        "document": "G57529-01", "chapter": "Adding and Assigning Risks (P6 Professional Only)",
        "title": "Creating Risks (P6 Professional Only)", "page_index": 189, "printed": "Page 48 of 54",
        "help_wording": "Creating Risks (P6 Professional Only)",
    },
    "user_guide_responding_to_a_risk": {
        "document": "G57529-01", "chapter": "Adding and Assigning Risks (P6 Professional Only)",
        "title": "Responding to a risk (P6 Professional Only)", "page_index": 191, "printed": "Page 50 of 54",
        "help_wording": "Responding to a risk (P6 Professional Only)",
    },
}

#: The four fields the old note classified, each with the verdict the pages above support. Two change:
#: the Creating Risks procedure asks for Category and for the Probability list by name, so calling
#: them CUBI Extension contradicted the corpus's own sentences. ``title`` and ``impact`` hold their
#: place -- P6 calls the field Name, and it derives the overall impact value from the Schedule and
#: Cost selections rather than presenting an impact input. Only these four are claimed; the rest of
#: ``RISK_CREATE_FIELDS`` are neither documented nor extended by this record.
RISK_HELP_FIELD_AUDIT: dict[str, dict[str, object]] = {
    "category": {
        "verdict": "documented", "topic": "creating_risks_procedure",
        "help_wording": (("creating_risks_procedure", "In the Category field, click"),
                         ("creating_risks_procedure", "Select the Risk Category then click the Select button.")),
    },
    "probability": {
        "verdict": "documented", "topic": "creating_risks_procedure",
        "help_wording": (("creating_risks_procedure",
                          "In the Probability list, select the likelihood range of the risk occurring."),),
    },
    "title": {
        "verdict": "extension", "topic": "creating_risks_procedure",
        "help_wording": (("creating_risks_procedure", "In the Name field, type the risk"),),
        "reason": "the register's field is title, the Help's is Name",
    },
    "impact": {
        "verdict": "extension", "topic": "creating_risks_procedure",
        "help_wording": (("creating_risks_procedure",
                          "In the Schedule list, select the impact range on the schedule if the risk occurs."),
                         ("risks_overview",
                          "by plotting the overall impact value with the value entered for Probability")),
        "reason": "P6 plots an overall impact value from Schedule and Cost; it asks for no impact rating",
    },
}

#: Derived from the audit, so the two views cannot drift apart. ``risk.delete`` reuses it.
RISK_HELP_UNDOCUMENTED = tuple(
    name for name, entry in RISK_HELP_FIELD_AUDIT.items() if entry["verdict"] == "extension"
)

#: What a delete may name. The row's identity plus the revision it was read at, and the note the
#: register journals with the deletion - nothing else, because deleting needs no field vocabulary.
RISK_DELETE_FIELDS = ("risk_id", "expected_revision", "reason")

#: The two inputs the delete path demands that the printed procedure does not. Same biconditional
#: discipline as ``RISK_HELP_FIELD_AUDIT``: the verdict is read off what the cited steps name, and a
#: step that ends in a mouse confirmation cannot back a revision or a reason.
RISK_DELETE_FIELD_AUDIT: dict[str, dict[str, object]] = {
    "expected_revision": {
        "verdict": "extension", "topic": "deleting_a_risk",
        "help_wording": (
            ("deleting_a_risk", "Select the risk you want to delete, then choose Edit, Delete."),
        ),
        "reason": (
            "the printed procedure deletes whichever row is selected, with no revision input; the "
            "register refuses a stale one instead (RISK_REVISION_CONFLICT, risk_persistence.py:454-455)"
        ),
    },
    "reason": {
        "verdict": "extension", "topic": "deleting_a_risk",
        "help_wording": (("deleting_a_risk", "Click Yes."),),
        "reason": (
            "Help asks for a Yes confirmation and records nothing; the register journals the "
            "deletion as an audit event that carries the reason (risk_persistence.py:458-460)"
        ),
    },
}

RISK_DELETE_UNDOCUMENTED = tuple(
    name for name, entry in RISK_DELETE_FIELD_AUDIT.items() if entry["verdict"] == "extension"
)


def _checked_write_scope(
    context: AIActionRuntimeContext, dependencies: RiskToolDependencies
) -> tuple[BackendScope, AuthorizationContext]:
    """The read scope's rules, with the write grant: tenant, project and revision come from the
    session, never from the payload."""

    if not context.project_id.strip():
        raise AIActionRuntimeError("RISK_PROJECT_SCOPE_REQUIRED")
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("RISK_PROJECT_REVISION_INVALID") from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError("RISK_PROJECT_REVISION_INVALID")
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
        raise AIActionRuntimeError("RISK_WRITE_NOT_AUTHORIZED")
    return BackendScope(context.tenant_id, context.project_id, revision), auth


def _write_clock(dependencies: RiskToolDependencies) -> datetime:
    return dependencies.clock() if dependencies.clock is not None else datetime.now()


def _risk_answer(answer: object) -> Mapping[str, Any]:
    """A refusal dict from the register is an answer, not a success.

    Same idiom as ``_register_rows``: ``RiskAPI`` never raises, it returns ``_error(...)`` with a
    ``code`` (``risk_api.py:208-216``), and the code is the service's own - a missing row answers
    RISK_NOT_FOUND, a stale revision RISK_REVISION_CONFLICT (retryable), a reused key
    RISK_IDEMPOTENCY_KEY_REUSE, a denied grant RISK_PERMISSION_DENIED.
    """

    if not isinstance(answer, Mapping):
        raise AIActionRuntimeError("RISK_WRITE_ANSWER_INVALID")
    code = answer.get("code")
    if code:
        raise AIActionRuntimeError(str(code))
    return answer


def _proposal_matches(proposal: AIActionProposal, context: AIActionRuntimeContext) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("RISK_TOOL_SCOPE_MISMATCH")


def _write_envelope(
    kind: str,
    scope: BackendScope,
    context: AIActionRuntimeContext,
    idempotency_key: str,
    risk: Mapping[str, Any],
    read_back: Mapping[str, Any],
    extra: Mapping[str, object],
    field_audit: Mapping[str, Mapping[str, object]] = RISK_HELP_FIELD_AUDIT,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "contract_version": RISK_WRITE_CONTRACT_VERSION,
        "kind": kind,
        "register_contract": RISK_API_VERSION,
        "scope": {"tenant_id": scope.tenant_id, "project_id": scope.project_id},
        "risk": dict(risk),
        "derived_by_register": ["score", "exposure_level"],
        "read_back": {"verified": True, "revision": read_back["revision"]},
        "writes_performed": 1,
        "status_transitions": {
            status: sorted(targets) for status, targets in RISK_STATUS_TRANSITIONS.items()
        },
        "help_basis": {
            "topics": {name: dict(entry) for name, entry in RISK_HELP_TOPICS.items()},
            "fields": {name: dict(entry) for name, entry in field_audit.items()},
            "cubi_extension": [
                name
                for name, entry in field_audit.items()
                if entry["verdict"] == "extension"
            ],
        },
        "provenance": {
            "service": "risk-api",
            "service_contract": RISK_API_VERSION,
            "actor_id": context.subject_id,
            "idempotency_key": idempotency_key,
        },
    }
    body.update(extra)
    return body


def build_risk_create_tool(
    *,
    dependencies: RiskToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """One new row in the project's canonical risk register, as a proposal."""

    def validate_payload(payload: Mapping[str, object]) -> dict[str, object]:
        if not isinstance(payload, Mapping):
            raise ValueError("RISK_CREATE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - set(RISK_CREATE_FIELDS))
        if extra:
            raise ValueError("RISK_CREATE_FIELD_NOT_ALLOWED")
        missing = [key for key in RISK_CREATE_REQUIRED if payload.get(key) in (None, "")]
        if missing:
            raise ValueError("RISK_CREATE_FIELD_REQUIRED")
        out: dict[str, object] = {}
        for key in RISK_TEXT_FIELDS:
            value = payload.get(key)
            if value is not None:
                if not isinstance(value, str):
                    raise ValueError("RISK_CREATE_TEXT_FIELD_INVALID")
                out[key] = value.strip()
        out.setdefault("status", "open")  # the window's own default (routes :6799)
        for key in RISK_RATINGS:
            value = payload[key]
            if isinstance(value, bool) or not isinstance(value, int):
                # Shape only. 1..5 is ``_rating``'s rule (risk_persistence.py:82-85) and its code
                # names the refusal, so the range is never restated here.
                raise ValueError("RISK_CREATE_RATING_INVALID")
            out[key] = value
        for key in RISK_OPTIONAL_STRINGS:
            value = payload.get(key)
            if value is not None:
                out[key] = str(value).strip() or None
        return out

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        scope, auth = _checked_write_scope(context, dependencies)
        stored = dependencies.risk_api.read_risk(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            risk_id=str(payload["risk_id"]),
            context=auth,
        )
        if isinstance(stored, Mapping) and not stored.get("code"):
            # A plain RiskPersistenceError reaches error_dto as category "validation" (measured:
            # {'code': 'RISK_ALREADY_EXISTS', 'category': 'validation', 'retryable': False}), which
            # _risk_reply answers 400 (project_lifecycle_routes.py:6809-6820), and so does the
            # assistant. The id belongs to the register, not to the proposal.
            raise AIActionRuntimeError("RISK_ALREADY_EXISTS")
        code = str(stored.get("code")) if isinstance(stored, Mapping) else ""
        if code and code != "RISK_NOT_FOUND":
            raise AIActionRuntimeError(code)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _proposal_matches(proposal, context)
        scope, auth = _checked_write_scope(context, dependencies)
        created = _risk_answer(dependencies.risk_api.create_risk(
            Risk(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                description=str(payload.get("description") or ""),
                response_owner=payload.get("response_owner"),
                response_due_date=payload.get("response_due_date"),
                responsible_manager=payload.get("responsible_manager"),
                closure_note=payload.get("closure_note"),
                **{key: payload[key] for key in RISK_TEXT_FIELDS + RISK_RATINGS},
            ),
            # The proposal's key, never a fresh one: a blank key is refused by the register
            # (INVALID_RISK_IDEMPOTENCY_KEY, risk_persistence.py:518) and a replayed key re-reads the
            # stored row instead of adding a second one (:373-378).
            idempotency_key=idempotency_key,
            context=auth,
            actor_id=context.subject_id,
            occurred_at=_write_clock(dependencies),
        ))
        reopened = _risk_answer(dependencies.risk_api.read_risk(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            risk_id=str(created["risk_id"]),
            context=auth,
        ))
        cited = [key for key in RISK_CREATE_FIELDS if payload.get(key) is not None]
        if {key: reopened.get(key) for key in cited + ["score", "exposure_level"]} != {
            key: created.get(key) for key in cited + ["score", "exposure_level"]
        }:
            raise AIActionRuntimeError("RISK_REGISTER_READ_BACK_FAILED")
        return _write_envelope(
            "risk_created", scope, context, idempotency_key, created, reopened,
            {
                "fields_written": sorted(cited),
                "idempotency_key_source": "proposal",
                "revision_after": int(reopened["revision"]),
            },
        )

    return AIActionToolDefinition(
        tool_name="risk.create",
        action="create",
        resource_domain="risk",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to add one row to the project's canonical risk register. Score and "
            "exposure are derived by the register from the stored probability and impact (both 1..5), "
            "so neither is accepted here. The named risk_id must not already be registered, and a "
            "status of closed requires a closure note. Nothing is written until a human approves the "
            "proposal."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": list(RISK_CREATE_REQUIRED),
            "properties": {
                "risk_id": {"type": "string", "minLength": 1},
                "title": {"type": "string", "minLength": 1},
                "description": {"type": "string"},
                "category": {"type": "string", "enum": list(RISK_CATEGORIES)},
                "status": {"type": "string", "enum": list(RISK_STATUSES)},
                "probability": {"type": "integer", "minimum": 1, "maximum": 5},
                "impact": {"type": "integer", "minimum": 1, "maximum": 5},
                "response_strategy": {"type": "string", "enum": list(RISK_STRATEGIES)},
                "owner": {"type": "string", "minLength": 1},
                "date_identified": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
                "response_owner": {"type": "string", "minLength": 1},
                "response_due_date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
                "responsible_manager": {"type": "string", "minLength": 1},
                "closure_note": {"type": "string", "minLength": 1},
            },
        },
    )


def build_risk_update_tool(
    *,
    dependencies: RiskToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """A field patch on one register row, bound to the revision it was read at."""

    allowed = set(RISK_PATCH_FIELDS) | {"risk_id", "expected_revision", "reason"}

    def validate_payload(payload: Mapping[str, object]) -> dict[str, object]:
        if not isinstance(payload, Mapping):
            raise ValueError("RISK_UPDATE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - allowed)
        if extra:
            raise ValueError("RISK_UPDATE_FIELD_NOT_ALLOWED")
        for key in ("risk_id", "expected_revision"):
            if payload.get(key) in (None, ""):
                raise ValueError("RISK_UPDATE_FIELD_REQUIRED")
        revision = payload["expected_revision"]
        # The window refuses a boolean or a non-integer before it calls the service
        # (project_lifecycle_routes.py:6859-6864) and does not coerce a digit string; neither does this.
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise ValueError("INVALID_EXPECTED_RISK_REVISION")
        patch = {key: payload[key] for key in RISK_PATCH_FIELDS if key in payload}
        if not patch:
            raise ValueError("RISK_UPDATE_NOTHING_TO_CHANGE")
        out: dict[str, object] = {
            "risk_id": str(payload["risk_id"]).strip(),
            "expected_revision": int(revision),
        }
        if payload.get("reason") is not None:
            out["reason"] = str(payload["reason"]).strip()
        for key, value in patch.items():
            if key in RISK_RATINGS:
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValueError("RISK_UPDATE_RATING_INVALID")
                out[key] = value
            elif not isinstance(value, str):
                raise ValueError("RISK_UPDATE_TEXT_FIELD_INVALID")
            else:
                out[key] = value.strip()
        return out

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        scope, auth = _checked_write_scope(context, dependencies)
        stored = _risk_answer(dependencies.risk_api.read_risk(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            risk_id=str(payload["risk_id"]),
            context=auth,
        ))
        if int(stored["revision"]) != int(payload["expected_revision"]):
            # AI_ACTION_STALE_REVISION, applied to the register row instead of the project: the
            # proposal was read at a revision that no longer exists, so approving it would overwrite
            # whatever the Risks window wrote in the meantime.
            raise AIActionRuntimeError("RISK_REVISION_CONFLICT")
        if "status" in payload and payload["status"] != stored["status"]:
            try:
                validate_risk_transition(str(stored["status"]), str(payload["status"]))
            except RiskPersistenceError as exc:
                raise AIActionRuntimeError(str(exc)) from exc
            if payload["status"] == "closed" and not (
                str(payload.get("closure_note") or "") or
                str(stored.get("closure_note") or "")
            ).strip():
                raise AIActionRuntimeError("RISK_CLOSURE_NOTE_REQUIRED")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _proposal_matches(proposal, context)
        scope, auth = _checked_write_scope(context, dependencies)
        stored = _risk_answer(dependencies.risk_api.read_risk(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            risk_id=str(payload["risk_id"]),
            context=auth,
        ))
        patch = {key: payload[key] for key in RISK_PATCH_FIELDS if key in payload}
        merged = {key: stored[key] for key in RISK_CREATE_FIELDS if key != "risk_id"}
        merged.update(patch)
        updated = _risk_answer(dependencies.risk_api.update_risk(
            Risk(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                risk_id=str(stored["risk_id"]),
                description=str(merged.get("description") or ""),
                response_owner=merged.get("response_owner"),
                response_due_date=merged.get("response_due_date"),
                responsible_manager=merged.get("responsible_manager"),
                closure_note=merged.get("closure_note"),
                **{key: merged[key] for key in (
                    "title", "category", "status", "probability", "impact",
                    "response_strategy", "owner", "date_identified")},
            ),
            expected_revision=int(payload["expected_revision"]),
            context=auth,
            actor_id=context.subject_id,
            occurred_at=_write_clock(dependencies),
            reason=str(payload.get("reason") or ""),
        ))
        reopened = _risk_answer(dependencies.risk_api.read_risk(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            risk_id=str(updated["risk_id"]),
            context=auth,
        ))
        if {key: reopened.get(key) for key in patch} != {key: updated.get(key) for key in patch}:
            raise AIActionRuntimeError("RISK_REGISTER_READ_BACK_FAILED")
        if int(reopened["revision"]) != int(payload["expected_revision"]) + 1:
            raise AIActionRuntimeError("RISK_REVISION_DID_NOT_ADVANCE")
        return _write_envelope(
            "risk_updated", scope, context, idempotency_key, updated, reopened,
            {
                "fields_written": sorted(patch),
                "revision_before": int(payload["expected_revision"]),
                "revision_after": int(reopened["revision"]),
                "reason": str(payload.get("reason") or ""),
                "unchanged_fields": sorted(set(RISK_PATCH_FIELDS) - set(patch)),
            },
        )

    return AIActionToolDefinition(
        tool_name="risk.update",
        action="update",
        resource_domain="risk",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to change stored fields on one risk register row. The proposal carries "
            "the revision it was read at, so a row the Risks window edited meanwhile is refused rather "
            "than overwritten; fields the request does not name keep their stored values, and score and "
            "exposure stay the register's own derivation."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["risk_id", "expected_revision"],
            "properties": {
                "risk_id": {"type": "string", "minLength": 1},
                "expected_revision": {"type": "integer", "minimum": 1},
                "reason": {"type": "string"},
                "title": {"type": "string", "minLength": 1},
                "description": {"type": "string"},
                "category": {"type": "string", "enum": list(RISK_CATEGORIES)},
                "status": {"type": "string", "enum": list(RISK_STATUSES)},
                "probability": {"type": "integer", "minimum": 1, "maximum": 5},
                "impact": {"type": "integer", "minimum": 1, "maximum": 5},
                "response_strategy": {"type": "string", "enum": list(RISK_STRATEGIES)},
                "owner": {"type": "string", "minLength": 1},
                "date_identified": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
                "response_owner": {"type": "string", "minLength": 1},
                "response_due_date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
                "responsible_manager": {"type": "string", "minLength": 1},
                "closure_note": {"type": "string", "minLength": 1},
            },
        },
    )


def build_risk_delete_tool(
    *,
    dependencies: RiskToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Take one row off the register, bound to the revision it was read at.

    ``RiskAPI.delete_risk`` answers ``{"contract_version", "deleted": True}`` and nothing else
    (risk_api.py:166), so this tool reads the row twice around the write: once to cite what is
    being removed, and once after it to prove the row really is gone. The register keeps the
    history even though the row does not - ``delete_risk`` writes the ``deleted`` audit event
    before it issues the DELETE (risk_persistence.py:458-466) - so the answer names the audit
    revision rather than pretending the row still carries one. That trail is read off the store
    rather than the API, because the API's history route asks for the row first and a deleted risk
    has none (risk_application.py:84).
    """

    def validate_payload(payload: Mapping[str, object]) -> dict[str, object]:
        if not isinstance(payload, Mapping):
            raise ValueError("RISK_DELETE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - set(RISK_DELETE_FIELDS))
        if extra:
            raise ValueError("RISK_DELETE_FIELD_NOT_ALLOWED")
        for key in ("risk_id", "expected_revision"):
            if payload.get(key) in (None, ""):
                raise ValueError("RISK_DELETE_FIELD_REQUIRED")
        revision = payload["expected_revision"]
        # The window checks the type before it calls the service and does not coerce a digit
        # string; neither does this (project_lifecycle_routes.py:6859-6864).
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise ValueError("INVALID_EXPECTED_RISK_REVISION")
        reason = payload.get("reason")
        if reason is not None and not isinstance(reason, str):
            raise ValueError("RISK_DELETE_TEXT_FIELD_INVALID")
        return {
            "risk_id": str(payload["risk_id"]).strip(),
            "expected_revision": int(revision),
            "reason": (reason or "").strip(),
        }

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        scope, auth = _checked_write_scope(context, dependencies)
        stored = _risk_answer(dependencies.risk_api.read_risk(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            risk_id=str(payload["risk_id"]),
            context=auth,
        ))
        if int(stored["revision"]) != int(payload["expected_revision"]):
            # Same rule as risk.update: a row the Risks window edited since the proposal was read
            # must not be deleted on the strength of a revision that no longer describes it.
            raise AIActionRuntimeError("RISK_REVISION_CONFLICT")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _proposal_matches(proposal, context)
        scope, auth = _checked_write_scope(context, dependencies)
        stored = _risk_answer(dependencies.risk_api.read_risk(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            risk_id=str(payload["risk_id"]),
            context=auth,
        ))
        deleted = _risk_answer(dependencies.risk_api.delete_risk(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            risk_id=str(payload["risk_id"]),
            # The proposal's revision, not the row's current one: validate_scope already refused a
            # stale proposal, and the register re-checks it here under its own transaction.
            expected_revision=int(payload["expected_revision"]),
            context=auth,
            actor_id=context.subject_id,
            occurred_at=_write_clock(dependencies),
            reason=str(payload.get("reason") or ""),
        ))
        if deleted.get("deleted") is not True:
            raise AIActionRuntimeError("RISK_DELETE_ANSWER_INVALID")
        after = dependencies.risk_api.read_risk(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            risk_id=str(payload["risk_id"]),
            context=auth,
        )
        code = str(after.get("code")) if isinstance(after, Mapping) else ""
        if code != "RISK_NOT_FOUND":
            raise AIActionRuntimeError("RISK_REGISTER_READ_BACK_FAILED")
        # The register's history route cannot speak for a row it no longer holds:
        # RiskApplicationService.risk_history reads the row before it reads the trail
        # (risk_application.py:84), so on a deleted risk it answers RISK_NOT_FOUND even though the
        # audit events survive in project_risk_audit. The proof therefore comes from the store this
        # builder was handed, and the entitlement is the write grant _checked_write_scope already
        # demanded for this scope -- a class above the PROJECT_READ that route asks (risk_application.py:83).
        try:
            trail = dependencies.risk_store.risk_history(
                scope.tenant_id, scope.project_id, str(payload["risk_id"])
            )
        except KeyError as exc:  # RISK_AUDIT_NOT_FOUND, the store's own code
            raise AIActionRuntimeError(str(exc)) from exc
        events = [
            event for event in trail
            if event.event_type == "deleted" and event.actor_id == context.subject_id
        ]
        if len(events) != 1:
            # The row is gone, so the audit trail is the only proof the register holds. One
            # deleted event for one approved proposal, and no more.
            raise AIActionRuntimeError("RISK_DELETE_AUDIT_READ_BACK_FAILED")
        event = events[0]
        if int(event.revision) != int(payload["expected_revision"]) + 1:
            raise AIActionRuntimeError("RISK_DELETE_AUDIT_READ_BACK_FAILED")
        return _write_envelope(
            "risk_deleted", scope, context, idempotency_key, stored,
            {"revision": int(event.revision)},
            {
                "read_back": {"verified": True, "row_absent": True, "revision": int(event.revision)},
                "deleted_risk_id": str(payload["risk_id"]),
                "revision_before": int(payload["expected_revision"]),
                "audit_event": event.event_type,
                "audit_revision": int(event.revision),
                "reason": str(payload.get("reason") or ""),
                "history_events": len(trail),
            },
            field_audit=RISK_DELETE_FIELD_AUDIT,
        )

    return AIActionToolDefinition(
        tool_name="risk.delete",
        action="delete",
        resource_domain="risk",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to remove one row from the project's canonical risk register. The "
            "proposal carries the revision the row was read at, so a risk the Risks window edited "
            "meanwhile is refused rather than deleted blind, and a reason is kept in the register's "
            "audit trail after the row itself is gone. Help's own procedure ends in a confirmation "
            "click, so nothing is deleted until a human approves the proposal."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["risk_id", "expected_revision"],
            "properties": {
                "risk_id": {"type": "string", "minLength": 1},
                "expected_revision": {"type": "integer", "minimum": 1},
                "reason": {"type": "string"},
            },
        },
    )


def build_risk_dependencies(
    *,
    risk_store: RiskStore,
    transaction_manager: object,
    authorization_policy: AuthorizationPolicy,
    project_access: ProjectAccessResolver | None = None,
    checker: ProjectCheckerService | None = None,
    cost_api: Any | None = None,
    budget_api: Any | None = None,
    clock: Callable[[], datetime] | None = None,
) -> RiskToolDependencies:
    """Compose the tools' read path over the register store the caller already owns.

    No statement runs here: on the deployed runtime this builder runs while the WSGI app
    is being built, outside any request, where the ``RequestConnection`` proxy refuses
    every statement (``REQUEST_CONNECTION_MISSING``) and the whole app fails to boot. The
    caller creates the table where it owns the connection -- the preview and connector
    registers call ``initialize`` themselves, and Postgres gets it from its migration step
    -- so the application service here reads the same rows the Risks window writes.
    """

    return RiskToolDependencies(
        risk_api=RiskAPI(
            RiskApplicationService(risk_store, authorization_policy, transaction_manager)
        ),
        risk_store=risk_store,
        authorization_policy=authorization_policy,
        project_access=project_access,
        checker=checker,
        cost_api=cost_api,
        budget_api=budget_api,
        clock=clock,
    )


def build_risk_tools(
    *,
    dependencies: RiskToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the risk surface over the deployment's own register service."""

    connection = getattr(transaction_manager, "connection", None)
    store_connection = getattr(dependencies.risk_store, "connection", None)
    if connection is None or store_connection is not connection:
        # The read-back proof only means something if the register the tool cites and the
        # transaction the execution journals through are the same database connection.
        raise AIActionRuntimeError("AI_ACTION_RISK_TOOL_TRANSACTION_CONNECTION_MISMATCH")
    return (
        build_risk_register_read_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_identify_project_risks_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_risk_create_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_risk_update_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_risk_delete_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
    )


__all__ = [
    "APPROVED_DISTRIBUTION_SETS",
    "CANDIDATE_DOMAINS",
    "CHECK_DOMAIN_MAP",
    "DEFAULT_STALE_AFTER_DAYS",
    "DOMAIN_EVIDENCE_BASIS",
    "DOMAIN_LIMITATIONS",
    "EXPOSURE_METHOD",
    "IDENTIFY_RULES",
    "IDENTIFY_RULES_VERSION",
    "MONTE_CARLO_REQUIREMENTS",
    "REGISTER_ONLY_CATEGORIES",
    "RISK_CREATE_FIELDS",
    "RISK_DELETE_FIELDS",
    "RISK_PATCH_FIELDS",
    "RISK_TOOL_NAMES",
    "RISK_WRITE_CONTRACT_VERSION",
    "RiskToolDependencies",
    "build_identify_project_risks_tool",
    "build_risk_create_tool",
    "build_risk_delete_tool",
    "build_risk_dependencies",
    "build_risk_register_read_tool",
    "build_risk_tools",
    "build_risk_update_tool",
]
