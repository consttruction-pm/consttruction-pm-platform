"""Contractor-bid comparison as assistant capabilities, over the canonical procurement records.

The Roadmap's Stage 4 item 2 asks for "`compare_contractor_bids` with approved comparison policy"
(docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:119), and its P2 row sets the boundary this
module keeps: "Normalize comparable scope/currency/tax/units/terms; expose missing data and
conflicts; never invent weights or silently rank incomparable bids"
(docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:45).

Three tools:

``procurement.bid_compare``
    Compares the quotes against one RFQ under the policy that RFQ carries. The approved criteria and
    weights come from the RFQ's own attributes (:mod:`construction_pm.bid_comparison_policy`), the
    currency conversion comes from the project's Administration Currencies rows
    (:meth:`construction_pm.administration_application.AdministrationApplicationService.currencies`),
    and the compliance input comes from the evaluator's stored
    ``ProcurementBidComparison`` entries. Where a figure is absent the answer says so and withholds
    the ranking rather than estimating it.

``procurement.bid_read``
    What is actually stored for one RFQ: its lines, the invited suppliers, each quote's status,
    currency, validity and line coverage, and the stored comparisons -- plus the list of conditions
    that would make a ranking impossible. This is the tool that answers "why can't we compare these
    bids yet" before anybody runs a comparison.

``procurement.bid_policy_read``
    The comparison policy the RFQ carries, as validated: its approval state, criteria with weights
    and the canonical source each one is measured from, the eligibility rules, any declared unit
    equivalences, and the content digest a later answer can be checked against.

All three are ``action="read"`` on ``project.read``. They classify as reads because they change
nothing: the RFQ, the quotes and the currency rows belong to other surfaces, and the record a bid
comparison would produce is written by the procurement form that already owns it, not by the
assistant. The comparison engine's own ``writes`` field says the same thing, and every answer re-reads
the sources and publishes the digest equality so the claim is checked rather than asserted.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Callable, Mapping, Sequence

from .administration_application import (
    AdministrationApplicationService,
    AdministrationAuthorizationError,
)
from .administration_persistence import AdministrationPersistenceError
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
from .backend_p0.errors import BackendApplicationError
from .backend_p0.models import (
    ProcurementBidComparison,
    ProcurementQuote,
    ProcurementRFQ,
)
from .backend_p0.repository import BackendP0Repository
from .bid_comparison import (
    BidComparisonError,
    BidComparisonReport,
    compare_contractor_bids,
    source_digest,
)
from .bid_comparison_policy import (
    CRITERION_MEASUREMENT_SOURCE,
    POLICY_ATTRIBUTE_KEY,
    BidPolicyError,
    policy_from_attributes,
)

BID_TOOL_NAMES = (
    "procurement.bid_compare",
    "procurement.bid_read",
    "procurement.bid_policy_read",
)

BID_CONTRACT_VERSION = "ai-procurement-bid-tools.v1"

RFQ_RECORD_TYPE = "procurement_rfq"
QUOTE_RECORD_TYPE = "procurement_quote"
COMPARISON_RECORD_TYPE = "procurement_bid_comparison"

MAX_RTF_ID_CHARS = 64
MAX_SUPPLIER_FILTER = 20
MAX_QUOTES_LISTED = 25

_ID_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")


@dataclass(frozen=True)
class BidToolDependencies:
    """The procurement record store and the administration surface, both owned by the deployment.

    ``repository`` is the same ``BackendP0Repository`` the P0 HTTP boundary serves, so the assistant
    and the client's procurement projections read one register; ``administration`` is the canonical
    currency surface, which is where a rate comes from instead of from this module.
    """

    repository: BackendP0Repository
    administration: AdministrationApplicationService
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None
    clock: Callable[[], datetime] | None = None


def _now(dependencies: BidToolDependencies) -> datetime:
    value = dependencies.clock() if dependencies.clock is not None else datetime.now(timezone.utc)
    if not isinstance(value, datetime):
        raise AIActionRuntimeError("BID_CLOCK_INVALID")
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _auth_context(
    context: AIActionRuntimeContext, dependencies: BidToolDependencies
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
    context: AIActionRuntimeContext, dependencies: BidToolDependencies
) -> tuple[AuthorizationContext, int]:
    """Server-side identity and grant, never taken from the payload.

    ``project.read`` is both the grant the procurement read paths answer on and the one the
    administration currency surface requires, so the Gateway grant and the service decision cannot
    drift. The revision is the context's own string parsed strictly, the same way the risk tools read
    it: a revision the caller was not granted is refused rather than quietly re-resolved.
    """

    if not context.tenant_id.strip() or not context.project_id.strip() or not context.subject_id.strip():
        raise AIActionRuntimeError("BID_PROJECT_SCOPE_REQUIRED")
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("BID_PROJECT_REVISION_INVALID") from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError("BID_PROJECT_REVISION_INVALID")
    auth = _auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_READ):
        raise AIActionRuntimeError("BID_NOT_AUTHORIZED")
    return auth, revision


def _checked_execution(
    proposal: AIActionProposal, context: AIActionRuntimeContext
) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("BID_TOOL_SCOPE_MISMATCH")


def _text(value: object, code: str, *, limit: int = MAX_RTF_ID_CHARS) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError(code)
    text = value.strip()
    if len(text) > limit:
        raise AIActionRuntimeError(code)
    if any(char not in _ID_CHARS for char in text):
        raise AIActionRuntimeError(code)
    return text


def _rfq_id(value: object) -> str:
    return _text(value, "BID_RFQ_ID_INVALID")


def _supplier_filter(value: object) -> tuple[str, ...] | None:
    if value is None:
        return None
    raw = value.split(",") if isinstance(value, str) else value
    if not isinstance(raw, (list, tuple)) or not raw:
        raise AIActionRuntimeError("BID_SUPPLIER_FILTER_INVALID")
    ids = tuple(dict.fromkeys(_text(item, "BID_SUPPLIER_FILTER_INVALID") for item in raw))
    if len(ids) > MAX_SUPPLIER_FILTER:
        raise AIActionRuntimeError("BID_SUPPLIER_FILTER_TOO_LARGE")
    return ids


def _as_of(value: object, fallback: date) -> date:
    if value is None:
        return fallback
    if not isinstance(value, str) or not value.strip():
        raise AIActionRuntimeError("BID_AS_OF_DATE_INVALID")
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise AIActionRuntimeError("BID_AS_OF_DATE_INVALID") from None


def _load(
    dependencies: BidToolDependencies,
    context: AIActionRuntimeContext,
    record_type: str,
    record_id: str,
):
    try:
        stored = dependencies.repository.get(
            context.tenant_id, context.project_id, record_type, record_id
        )
    except BackendApplicationError as exc:
        raise AIActionRuntimeError(f"BID_RECORD_READ_FAILED:{exc.code}") from exc
    except (TypeError, ValueError) as exc:  # a store that cannot answer is a refusal, not a crash
        raise AIActionRuntimeError("BID_RECORD_READ_FAILED") from exc
    return stored


def _list(
    dependencies: BidToolDependencies,
    context: AIActionRuntimeContext,
    record_type: str,
):
    try:
        rows = tuple(dependencies.repository.list_records(context.tenant_id, context.project_id, (record_type,)))
    except BackendApplicationError as exc:
        raise AIActionRuntimeError(f"BID_RECORD_READ_FAILED:{exc.code}") from exc
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("BID_RECORD_READ_FAILED") from exc
    return rows


@dataclass(frozen=True)
class _ProcurementSnapshot:
    """One RFQ with the quotes and stored comparisons that belong to it at the caller's revision."""

    rfq: ProcurementRFQ
    quotes: tuple[ProcurementQuote, ...]
    comparisons: tuple[ProcurementBidComparison, ...]
    other_revision_quotes: int
    other_revision_comparisons: int


def _collect(
    dependencies: BidToolDependencies,
    context: AIActionRuntimeContext,
    rfq_id: str,
    revision: int,
) -> _ProcurementSnapshot:
    stored_rfq = _load(dependencies, context, RFQ_RECORD_TYPE, rfq_id)
    if stored_rfq is None:
        raise AIActionRuntimeError("BID_RFQ_NOT_FOUND")
    if not isinstance(stored_rfq.record, ProcurementRFQ):
        raise AIActionRuntimeError("BID_RFQ_RECORD_INVALID")
    rfq = stored_rfq.record
    quotes: list[ProcurementQuote] = []
    comparisons: list[ProcurementBidComparison] = []
    other_quotes = 0
    other_comparisons = 0
    for stored in _list(dependencies, context, QUOTE_RECORD_TYPE):
        record = stored.record
        if not isinstance(record, ProcurementQuote) or record.rfq_id != rfq_id:
            continue
        if record.scope.project_revision != revision:
            other_quotes += 1
            continue
        quotes.append(record)
    for stored in _list(dependencies, context, COMPARISON_RECORD_TYPE):
        record = stored.record
        if not isinstance(record, ProcurementBidComparison) or record.rfq_id != rfq_id:
            continue
        if record.scope.project_revision != revision:
            other_comparisons += 1
            continue
        comparisons.append(record)
    if rfq.scope.project_revision != revision and not quotes:
        # The RFQ itself lives at another revision and nothing was found at this one: say which
        # revision holds the data instead of reporting an empty project.
        raise AIActionRuntimeError("BID_RFQ_REVISION_MISMATCH")
    quotes.sort(key=lambda item: item.quote_id)
    comparisons.sort(key=lambda item: item.comparison_id)
    return _ProcurementSnapshot(
        rfq=rfq,
        quotes=tuple(quotes),
        comparisons=tuple(comparisons),
        other_revision_quotes=other_quotes,
        other_revision_comparisons=other_comparisons,
    )


def _scoped_snapshot(
    dependencies: BidToolDependencies,
    context: AIActionRuntimeContext,
    rfq_id: str,
    revision: int,
    suppliers: Sequence[str] | None,
) -> _ProcurementSnapshot:
    """One RFQ's register, narrowed to the suppliers the caller asked about.

    Every read of the same question goes through here so a re-read is the same question asked twice,
    not a different scope the second time.
    """

    snapshot = _collect(dependencies, context, rfq_id, revision)
    if not suppliers:
        return snapshot
    scoped = tuple(quote for quote in snapshot.quotes if quote.supplier_id in set(suppliers))
    if not scoped:
        raise AIActionRuntimeError("BID_SUPPLIER_FILTER_MATCHES_NOTHING")
    return _ProcurementSnapshot(
        rfq=snapshot.rfq,
        quotes=scoped,
        comparisons=snapshot.comparisons,
        other_revision_quotes=snapshot.other_revision_quotes,
        other_revision_comparisons=snapshot.other_revision_comparisons,
    )


def _currency_state(
    dependencies: BidToolDependencies,
    auth: AuthorizationContext,
    context: AIActionRuntimeContext,
) -> tuple[Mapping[str, Any], str]:
    """The project's own currency rows and base currency, read through the canonical surface.

    ``currencies()`` performs its own ``project.read`` check and projects the base row when a project
    has never saved one, so the assistant cannot see a currency set the administrator did not save.
    """

    try:
        rows = dependencies.administration.currencies(
            tenant_id=context.tenant_id, project_id=context.project_id, context=auth
        )
        preferences = dependencies.administration.preferences(
            tenant_id=context.tenant_id, project_id=context.project_id, context=auth
        )
    except (AdministrationAuthorizationError, AdministrationPersistenceError) as exc:
        code = getattr(exc, "code", None) or str(exc)
        raise AIActionRuntimeError(f"BID_CURRENCY_READ_FAILED:{code}") from exc
    by_currency = {row.currency_id: row for row in rows}
    return by_currency, preferences.currency


def _report_provenance(
    context: AIActionRuntimeContext,
    auth: AuthorizationContext,
    idempotency_key: str,
    report: BidComparisonReport,
    reread: _ProcurementSnapshot,
    dependencies: BidToolDependencies,
) -> dict[str, Any]:
    """Provenance tied to a second read of the register, not to a second hashing of the first one.

    ``reread`` must come from the store again: a guard that re-digests the objects already in hand can
    only ever report ``True``, and an answer that cannot disagree with itself proves nothing.
    """

    after = source_digest(reread.rfq, reread.quotes, reread.comparisons)
    return {
        "service": "bid-comparison",
        "comparison_contract": report.contract_version,
        "tools_contract": BID_CONTRACT_VERSION,
        "policy_digest": report.policy.digest(),
        "base_currency": report.base_currency,
        "tenant_id": auth.tenant_id,
        "project_id": auth.project_id,
        "project_revision_id": context.project_revision_id,
        "actor_id": auth.user_id,
        "idempotency_key": idempotency_key,
        "computed_at": _now(dependencies).isoformat(),
        "source_digest_after_read": after,
        "sources_unchanged_during_read": (
            after == report.source_immutability["source_digest_before"]
        ),
    }


def _error_projection(exc: Exception) -> AIActionRuntimeError:
    if isinstance(exc, BidPolicyError):
        return AIActionRuntimeError(exc.code)
    if isinstance(exc, BidComparisonError):
        return AIActionRuntimeError(exc.code)
    return AIActionRuntimeError("BID_COMPARISON_FAILED")


def _quote_inventory(
    snapshot: _ProcurementSnapshot, suppliers: Sequence[str] | None, limit: int
) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    for quote in snapshot.quotes:
        if suppliers and quote.supplier_id not in suppliers:
            continue
        rows.append(
            {
                "quote_id": quote.quote_id,
                "supplier_id": quote.supplier_id,
                "status": quote.status,
                "currency": quote.currency,
                "valid_until": quote.valid_until.isoformat(),
                "item_count": len(quote.items),
                "items": [
                    {
                        "item_id": item.item_id,
                        "quantity": str(item.quantity),
                        "unit": item.unit,
                        "unit_price": str(item.unit_price),
                        "lead_time_days": item.lead_time_days,
                        "tax_basis": (
                            item.attributes.get("tax_basis")
                            if isinstance(item.attributes, Mapping)
                            else None
                        ),
                        "not_priced": bool(
                            isinstance(item.attributes, Mapping)
                            and item.attributes.get("not_priced") is True
                        ),
                    }
                    for item in quote.items
                ],
                "payment_terms_key": quote.payment_terms_key,
                "delivery_terms_key": quote.delivery_terms_key,
                "evidence_reference_count": len(quote.evidence_refs),
                "audit_updated_at": quote.audit.updated_at.isoformat(),
            }
        )
    listed = rows[:limit]
    return listed, len(rows)


def _rfq_projection(rfq: ProcurementRFQ) -> dict[str, Any]:
    return {
        "rfq_id": rfq.rfq_id,
        "status": rfq.status,
        "title_key": rfq.title_key,
        "requested_by": rfq.requested_by,
        "due_at": rfq.due_at.isoformat() if rfq.due_at else None,
        "invited_supplier_ids": list(rfq.supplier_ids),
        "project_revision": rfq.scope.project_revision,
        "lines": [
            {
                "item_id": item.item_id,
                "description_key": item.description_key,
                "quantity": str(item.quantity),
                "unit": item.unit,
                "activity_ids": list(item.activity_ids),
            }
            for item in rfq.items
        ],
        "carries_comparison_policy": POLICY_ATTRIBUTE_KEY in (rfq.attributes or {}),
    }


def _stored_comparison_projection(
    comparisons: Sequence[ProcurementBidComparison],
) -> list[dict[str, Any]]:
    return [
        {
            "comparison_id": item.comparison_id,
            "status": item.status,
            "selected_quote_id": item.selected_quote_id,
            "selected_supplier_id": item.selected_supplier_id,
            "approved_by": item.approved_by,
            "decision_reference": item.decision_reference,
            "entries": [
                {
                    "quote_id": entry.quote_id,
                    "supplier_id": entry.supplier_id,
                    "compliance_status": entry.compliance_status,
                }
                for entry in item.entries
            ],
            "audit_updated_at": item.audit.updated_at.isoformat(),
        }
        for item in comparisons
    ]


def _blocking_conditions(
    snapshot: _ProcurementSnapshot,
    currencies: Mapping[str, Any],
    base_currency: str,
    as_of: date,
) -> list[dict[str, Any]]:
    """The named reasons a ranking would be refused right now, computed without guessing weights."""

    blocks: list[dict[str, Any]] = []
    try:
        policy = policy_from_attributes(snapshot.rfq.attributes, require_approved=False)
    except BidPolicyError as exc:
        blocks.append({"code": exc.code, "detail": "the RFQ carries no usable comparison policy"})
        policy = None
    if policy is not None:
        if not policy.is_approved:
            blocks.append(
                {
                    "code": "BID_POLICY_NOT_APPROVED",
                    "detail": f"policy status is {policy.status!r}; only an approved policy may rank",
                }
            )
        if len(snapshot.quotes) < 2:
            blocks.append(
                {
                    "code": "BID_QUOTES_INSUFFICIENT",
                    "detail": f"{len(snapshot.quotes)} quote(s) stored against this RFQ",
                }
            )
        for quote in snapshot.quotes:
            if quote.currency != base_currency and quote.currency not in currencies:
                blocks.append(
                    {
                        "code": "BID_CURRENCY_NOT_CONFIGURED",
                        "detail": f"quote {quote.quote_id!r} is priced in {quote.currency!r}, which "
                        f"the project's currency list does not carry",
                    }
                )
        kinds = {criterion.kind for criterion in policy.criteria}
        if "compliance" in kinds and not snapshot.comparisons:
            blocks.append(
                {
                    "code": "BID_COMPLIANCE_NOT_EVALUATED",
                    "detail": "the policy scores compliance but no stored bid comparison evaluates "
                    "any quote",
                }
            )
        if snapshot.other_revision_quotes:
            blocks.append(
                {
                    "code": "BID_RECORDS_AT_OTHER_REVISION",
                    "detail": f"{snapshot.other_revision_quotes} quote(s) are stored against a "
                    "different project revision",
                }
            )
        price_ids = [
            criterion.criterion_id
            for criterion in policy.criteria
            if criterion.kind == "price" and criterion.direction == "lower"
        ]
        if price_ids and len(snapshot.quotes) > 1:
            totals = {
                line.supplier_id: (
                    line.base_total if line.base_total is not None else line.quoted_total
                )
                for line in _report_lines(snapshot, currencies, base_currency, as_of)
            }
            if len(totals) > 1 and len(set(totals.values())) == 1:
                blocks.append(
                    {
                        "code": "BID_PRICE_UNDIFFERENTIATED",
                        "detail": f"every in-scope quote totals the same in {base_currency!r}, so "
                        f"{', '.join(price_ids)} cannot separate them; the ranking will report a tie",
                    }
                )
    return blocks


def _report_lines(snapshot, currencies, base_currency, as_of):
    """The per-quote totals that the comparison would see, for the blocking-conditions preview only.

    A record that cannot be read at all simply yields no lines: the preview must never raise where the
    full comparison would have refused with its own code.
    """

    try:
        policy = policy_from_attributes(snapshot.rfq.attributes, require_approved=False)
        report = compare_contractor_bids(
            snapshot.rfq,
            snapshot.quotes,
            policy=policy,
            currencies=currencies,
            base_currency=base_currency,
            as_of=as_of,
            comparisons=snapshot.comparisons,
        )
    except (BidComparisonError, BidPolicyError):
        return ()
    return report.bids


def build_bid_compare_tool(
    *,
    dependencies: BidToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Compare one RFQ's quotes under the policy that RFQ carries."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {
            "rfq_id",
            "as_of",
            "supplier_ids",
            "limit",
        }:
            raise AIActionRuntimeError("BID_COMPARE_PAYLOAD_INVALID")
        limit = payload.get("limit")
        if limit is not None:
            if isinstance(limit, str):
                limit = int(limit) if limit.strip().lstrip("-").isdigit() else -1
            if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_QUOTES_LISTED:
                raise AIActionRuntimeError("BID_LIMIT_INVALID")
        return {
            "rfq_id": _rfq_id(payload.get("rfq_id")),
            "as_of": payload.get("as_of"),
            "supplier_ids": _supplier_filter(payload.get("supplier_ids")),
            "limit": limit or MAX_QUOTES_LISTED,
        }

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
        auth, revision = _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        rfq_id = str(payload["rfq_id"])
        suppliers = payload["supplier_ids"]
        snapshot = _scoped_snapshot(dependencies, context, rfq_id, revision, suppliers)
        try:
            policy = policy_from_attributes(snapshot.rfq.attributes)
        except BidPolicyError as exc:
            raise AIActionRuntimeError(exc.code) from exc
        currencies, base_currency = _currency_state(dependencies, auth, context)
        as_of = _as_of(payload.get("as_of"), _now(dependencies).date())
        try:
            report = compare_contractor_bids(
                snapshot.rfq,
                snapshot.quotes,
                policy=policy,
                currencies=currencies,
                base_currency=base_currency,
                as_of=as_of,
                comparisons=snapshot.comparisons,
            )
        except (BidComparisonError, BidPolicyError) as exc:
            raise _error_projection(exc) from exc
        answer = report.as_dict()
        answer["rfq"] = _rfq_projection(snapshot.rfq)
        # The register is read a second time and digested from those rows, so ``read_back`` and
        # ``provenance.sources_unchanged_during_read`` report something the tool actually measured.
        reread = _scoped_snapshot(dependencies, context, rfq_id, revision, suppliers)
        re_read_digest = source_digest(reread.rfq, reread.quotes, reread.comparisons)
        answer["read_back"] = {
            "rfq_id": reread.rfq.rfq_id,
            "quotes_re_read": len(reread.quotes),
            "comparisons_re_read": len(reread.comparisons),
            "source_digest_matches": (
                re_read_digest == report.source_immutability["source_digest_before"]
            ),
        }
        answer["provenance"] = _report_provenance(
            context, auth, idempotency_key, report, reread, dependencies
        )
        return answer

    return AIActionToolDefinition(
        tool_name="procurement.bid_compare",
        action="read",
        resource_domain="procurement",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Compare the contractor bids quoted against one RFQ using only the policy the RFQ "
            "carries: criteria, weights, eligibility rules and unit equivalences. "
            "Reports each bid's quoted total, its total in the project base currency from the "
            "project's own currency rows, line-by-line scope coverage, and every missing figure or "
            "conflict. Ranks only bids that are eligible, comparable and measured on every approved "
            "criterion; otherwise names what is missing and withholds the ranking. Writes nothing."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["rfq_id"],
            "properties": {
                "rfq_id": {"type": "string", "minLength": 1, "maxLength": MAX_RTF_ID_CHARS},
                "as_of": {"type": "string", "minLength": 10, "maxLength": 10},
                "supplier_ids": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_QUOTES_LISTED},
            },
        },
    )


def build_bid_read_tool(
    *,
    dependencies: BidToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read one RFQ's bid inventory and the conditions blocking a comparison."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {"rfq_id", "supplier_ids", "limit"}:
            raise AIActionRuntimeError("BID_READ_PAYLOAD_INVALID")
        limit = payload.get("limit")
        if limit is not None:
            if isinstance(limit, str):
                limit = int(limit) if limit.strip().lstrip("-").isdigit() else -1
            if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_QUOTES_LISTED:
                raise AIActionRuntimeError("BID_LIMIT_INVALID")
        return {
            "rfq_id": _rfq_id(payload.get("rfq_id")),
            "supplier_ids": _supplier_filter(payload.get("supplier_ids")),
            "limit": limit or MAX_QUOTES_LISTED,
        }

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
        auth, revision = _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        snapshot = _collect(dependencies, context, str(payload["rfq_id"]), revision)
        currencies, base_currency = _currency_state(dependencies, auth, context)
        listed, matched = _quote_inventory(snapshot, payload["supplier_ids"], int(payload["limit"]))
        before = source_digest(snapshot.rfq, snapshot.quotes, snapshot.comparisons)
        # A second read of the register, not a second hashing of the same objects: the guard has to be
        # capable of reporting a mismatch for it to mean the read was stable.
        again = _collect(dependencies, context, str(payload["rfq_id"]), revision)
        after = source_digest(again.rfq, again.quotes, again.comparisons)
        return {
            "contract_version": BID_CONTRACT_VERSION,
            "rfq": _rfq_projection(snapshot.rfq),
            "quotes": listed,
            "quote_count": matched,
            "quotes_listed": len(listed),
            "quotes_at_other_revision": snapshot.other_revision_quotes,
            "stored_bid_comparisons": _stored_comparison_projection(snapshot.comparisons),
            "base_currency": base_currency,
            "configured_currencies": sorted(currencies),
            "blocking_conditions": _blocking_conditions(
                snapshot, currencies, base_currency, _now(dependencies).date()
            ),
            "compliance_evaluation": {
                "quote_ids_evaluated": sorted(
                    entry.quote_id
                    for comparison in snapshot.comparisons
                    for entry in comparison.entries
                    if entry.compliance_status != "not_evaluated"
                ),
                "source": "procurement_bid_comparison.entries[].compliance_status",
            },
            "read_back": {
                "source_digest": before,
                "re_read_source_digest": after,
                "re_read_matches": before == after,
                "quotes_re_read": len(again.quotes),
            },
            "writes": "none",
            "provenance": {
                "service": "procurement-bid-read",
                "tools_contract": BID_CONTRACT_VERSION,
                "policy_attribute_key": POLICY_ATTRIBUTE_KEY,
                "actor_id": auth.user_id,
                "project_revision_id": context.project_revision_id,
                "idempotency_key": idempotency_key,
                "read_at": _now(dependencies).isoformat(),
            },
        }

    return AIActionToolDefinition(
        tool_name="procurement.bid_read",
        action="read",
        resource_domain="procurement",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read what is stored for one RFQ before comparing anything: its lines and invited "
            "suppliers, each quote's status, currency, validity window and priced lines, the stored "
            "bid-comparison entries, and the named conditions that would make a weighted ranking "
            "impossible right now. Writes nothing."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["rfq_id"],
            "properties": {
                "rfq_id": {"type": "string", "minLength": 1, "maxLength": MAX_RTF_ID_CHARS},
                "supplier_ids": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_QUOTES_LISTED},
            },
        },
    )


def build_bid_policy_read_tool(
    *,
    dependencies: BidToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Read the comparison policy an RFQ carries, with its approval state and digest."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping) or set(payload) - {"rfq_id"}:
            raise AIActionRuntimeError("BID_POLICY_PAYLOAD_INVALID")
        return {"rfq_id": _rfq_id(payload.get("rfq_id"))}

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
        auth, revision = _checked_scope(context, dependencies)
        _checked_execution(proposal, context)
        snapshot = _collect(dependencies, context, str(payload["rfq_id"]), revision)
        attributes = snapshot.rfq.attributes or {}
        raw = attributes.get(POLICY_ATTRIBUTE_KEY)
        if raw is None:
            raise AIActionRuntimeError("BID_POLICY_ABSENT")
        try:
            policy = policy_from_attributes(attributes, require_approved=False)
        except BidPolicyError as exc:
            raise AIActionRuntimeError(exc.code) from exc
        projection = policy.as_dict()
        return {
            "contract_version": BID_CONTRACT_VERSION,
            "rfq_id": snapshot.rfq.rfq_id,
            "policy": projection,
            "policy_digest": policy.digest(),
            "usable_for_ranking": policy.is_approved,
            "refusal_if_unusable": None if policy.is_approved else "BID_POLICY_NOT_APPROVED",
            "measurable_kinds": sorted(CRITERION_MEASUREMENT_SOURCE),
            "measurement_sources": dict(CRITERION_MEASUREMENT_SOURCE),
            "quotes_in_scope": len(snapshot.quotes),
            "read_back": {
                "re_read_matches": _digest_attributes(attributes)
                == _digest_attributes(
                    _collect(dependencies, context, snapshot.rfq.rfq_id, revision).rfq.attributes
                    or {}
                ),
                "rfq_attribute_digest": _digest_attributes(attributes),
            },
            "writes": "none",
            "provenance": {
                "service": "bid-comparison-policy",
                "tools_contract": BID_CONTRACT_VERSION,
                "actor_id": auth.user_id,
                "project_revision_id": context.project_revision_id,
                "idempotency_key": idempotency_key,
                "read_at": _now(dependencies).isoformat(),
            },
        }

    return AIActionToolDefinition(
        tool_name="procurement.bid_policy_read",
        action="read",
        resource_domain="procurement",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the bid-comparison policy an RFQ carries as validated data: approval state, the "
            "criteria and weights a ranking may use, the canonical record each criterion is measured "
            "from, the eligibility rules, any declared unit equivalences, and the policy digest. "
            "Says whether the policy can be used for ranking and, if not, exactly why. Writes nothing."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["rfq_id"],
            "properties": {
                "rfq_id": {"type": "string", "minLength": 1, "maxLength": MAX_RTF_ID_CHARS},
            },
        },
    )


def _digest_attributes(attributes: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(
            attributes, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()


def build_bid_dependencies(
    *,
    repository: BackendP0Repository,
    administration: AdministrationApplicationService,
    authorization_policy: AuthorizationPolicy,
    project_access: ProjectAccessResolver | None = None,
    clock: Callable[[], datetime] | None = None,
) -> BidToolDependencies:
    """Compose the bid surface over the deployment's own procurement and administration stores.

    No statement runs here: the procurement register is owned by the P0 boundary and the currency rows
    by Administration, so this builder reads whatever the deployment already has and creates nothing.
    """

    return BidToolDependencies(
        repository=repository,
        administration=administration,
        authorization_policy=authorization_policy,
        project_access=project_access,
        clock=clock,
    )


def build_bid_tools(
    *,
    dependencies: BidToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the three procurement comparison tools over one record store."""

    if dependencies.repository is None or dependencies.administration is None:
        raise AIActionRuntimeError("BID_TOOL_DEPENDENCIES_INCOMPLETE")
    return tuple(
        builder(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        for builder in (
            build_bid_compare_tool,
            build_bid_read_tool,
            build_bid_policy_read_tool,
        )
    )


__all__ = [
    "BID_CONTRACT_VERSION",
    "BID_TOOL_NAMES",
    "COMPARISON_RECORD_TYPE",
    "QUOTE_RECORD_TYPE",
    "RFQ_RECORD_TYPE",
    "BidToolDependencies",
    "build_bid_compare_tool",
    "build_bid_dependencies",
    "build_bid_policy_read_tool",
    "build_bid_read_tool",
    "build_bid_tools",
]
