"""Comparing contractor bids over the canonical procurement records, read-only.

The Roadmap row this implements (docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:45) asks to
"Compare bid submissions using approved criteria, eligibility rules and weights" and names the three
things this module is built around: "Normalize comparable scope/currency/tax/units/terms; expose
missing data and conflicts; never invent weights or silently rank incomparable bids."

So the report is not a winner. It is, in order:

1. **Eligibility** -- which quotes the approved policy permits to be compared at all, each exclusion
   carrying the rule that excluded it.
2. **Comparability** -- per RFQ line: quoted or missing, priced or not, same unit or a
   buyer-declared equivalence, same quantity, a currency the project can convert, a declared tax
   basis. A line that fails is reported as a conflict; nothing is quietly dropped.
3. **Measurement** -- each approved criterion's value per bid, with ``measured: False`` and the
   reason when the stored record does not carry what the criterion needs. An unmeasured criterion is
   never scored zero: zero would be an invented result.
4. **Ranking** -- computed only over bids that are eligible, comparable and fully measured, and only
   when at least two such bids exist. Otherwise the answer says which condition was missing, and ties
   are reported as ties.

Money stays exact: totals are ``sum(quantity * unit_price)`` in ``Decimal`` (the records keep both as
exact values, per docs/roadmap/STAGE_34_2_8_PROCUREMENT_COMMERCIAL_CORE.md: "preserve exact
quantity/unit-price values"), and the only conversion applied is the project's own Administration
Currencies row for that currency -- the same ``to_base()`` the cost fields use. There is no tax
engine, no commitment accounting and no cost roll-up here, because the procurement boundary forbids
implementing one; a missing tax basis is reported, not assumed.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Mapping, Sequence

from .administration_persistence import AdminCurrency
from .backend_p0.models import (
    ProcurementBidComparison,
    ProcurementQuote,
    ProcurementRFQ,
)
from .bid_comparison_policy import (
    BidComparisonPolicy,
    BidCriterion,
    UnitEquivalence,
)

COMPARISON_CONTRACT_VERSION = "cubi-bid-comparison.v1"

#: Published in every answer so a caller can see that running a comparison changes nothing.
COMPARISON_WRITES = (
    "none; the RFQ, its quotes, the stored comparisons and the currency rows are read, never written"
)

RANKING_QUANTUM = Decimal("0.0001")
MONEY_QUANTUM = Decimal("0.01")
_RATE_QUANTUM = Decimal("0.0001")
_SCORE_CEILING = Decimal("100")
_SCORE_FLOOR = Decimal("0")

#: What the comparison concluded about producing a ranking, in descending order of completeness.
VERDICTS = (
    "RANKED",
    "RANKED_WITH_EXCLUSIONS",
    "INCOMPARABLE",
    "NO_ELIGIBLE_BIDS",
    "NO_QUOTES",
)


class BidComparisonError(ValueError):
    """The comparison could not be run at all, as opposed to running and abstaining."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code if not detail else f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class BidGap:
    """One named reason a figure is missing, or two bids cannot be put side by side."""

    code: str
    detail: str
    quote_id: str | None = None
    item_id: str | None = None
    #: ``missing`` = the record does not say; ``conflict`` = the records disagree with each other.
    #: Keeping them apart is what lets an engineer answer "ask for the tax basis" instead of
    #: "the data is broken".
    kind: str = "missing"

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "kind": self.kind,
            "detail": self.detail,
            "quote_id": self.quote_id,
            "item_id": self.item_id,
        }


@dataclass(frozen=True)
class CriterionMeasurement:
    criterion_id: str
    kind: str
    weight: Decimal
    measured: bool
    #: The stored value the score came from, as exact text; ``None`` when unmeasured.
    value: str | None
    unit: str | None
    score: Decimal | None
    reason: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "criterion_id": self.criterion_id,
            "kind": self.kind,
            "weight": str(self.weight),
            "measured": self.measured,
            "value": self.value,
            "unit": self.unit,
            "score": str(self.score) if self.score is not None else None,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class BidLine:
    """One RFQ line as one supplier priced it."""

    item_id: str
    rfq_unit: str
    rfq_quantity: str
    quoted: bool
    quoted_unit: str | None
    quoted_quantity: str | None
    unit_price: str | None
    line_total: str | None
    lead_time_days: int | None
    tax_basis: str | None
    equivalence_applied: str | None
    gaps: tuple[BidGap, ...]
    #: The quoted quantity restated in the RFQ unit, only when the policy declared an equivalence. The
    #: line total is never computed from it: a unit price belongs to the unit it was offered in.
    converted_quantity: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "rfq_unit": self.rfq_unit,
            "rfq_quantity": self.rfq_quantity,
            "quoted": self.quoted,
            "quoted_unit": self.quoted_unit,
            "quoted_quantity": self.quoted_quantity,
            "converted_quantity": self.converted_quantity,
            "unit_price": self.unit_price,
            "line_total": self.line_total,
            "lead_time_days": self.lead_time_days,
            "tax_basis": self.tax_basis,
            "equivalence_applied": self.equivalence_applied,
            "gaps": [gap.as_dict() for gap in self.gaps],
        }


@dataclass(frozen=True)
class BidAssessment:
    quote_id: str
    supplier_id: str
    status: str
    currency: str
    valid_until: str
    eligible: bool
    comparable: bool
    fully_measured: bool
    rankable: bool
    quoted_total: str | None
    base_total: str | None
    base_currency: str
    conversion: dict[str, Any] | None
    lead_time_days_max: int | None
    coverage: dict[str, Any]
    compliance_status: str | None
    terms: dict[str, Any]
    lines: tuple[BidLine, ...]
    measurements: tuple[CriterionMeasurement, ...]
    weighted_score: Decimal | None
    excluded_for: tuple[BidGap, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "quote_id": self.quote_id,
            "supplier_id": self.supplier_id,
            "status": self.status,
            "currency": self.currency,
            "valid_until": self.valid_until,
            "eligible": self.eligible,
            "comparable": self.comparable,
            "fully_measured": self.fully_measured,
            "rankable": self.rankable,
            "totals": {
                "quoted_total": self.quoted_total,
                "quoted_currency": self.currency,
                "base_total": self.base_total,
                "base_currency": self.base_currency,
                "conversion": self.conversion,
            },
            "lead_time_days_max": self.lead_time_days_max,
            "scope_coverage": self.coverage,
            "compliance_status": self.compliance_status,
            "terms": self.terms,
            "criteria": [item.as_dict() for item in self.measurements],
            "weighted_score": (
                str(self.weighted_score) if self.weighted_score is not None else None
            ),
            "excluded_for": [gap.as_dict() for gap in self.excluded_for],
            "lines": [line.as_dict() for line in self.lines],
        }


@dataclass(frozen=True)
class BidComparisonReport:
    """The whole answer: what was compared, what was refused, and what it rested on."""

    rfq_id: str
    contract_version: str
    verdict: str
    policy: BidComparisonPolicy
    base_currency: str
    as_of: str
    bids: tuple[BidAssessment, ...]
    ranking: tuple[dict[str, Any], ...]
    ranking_withheld_reason: str | None
    gaps: tuple[BidGap, ...]
    normalization: dict[str, Any]
    source_immutability: dict[str, Any]
    checked: dict[str, int]

    @property
    def rankable_count(self) -> int:
        return sum(1 for bid in self.bids if bid.rankable)

    def as_dict(self) -> dict[str, Any]:
        return {
            "contract_version": self.contract_version,
            "rfq_id": self.rfq_id,
            "verdict": self.verdict,
            "comparison_policy": {
                "policy_id": self.policy.policy_id,
                "status": self.policy.status,
                "digest": self.policy.digest(),
                "weight_total": str(self.policy.weight_total),
                "approved_by": self.policy.approved_by,
                "approved_at": self.policy.approved_at,
                "expected_tax_basis": self.policy.expected_tax_basis,
            },
            "as_of": self.as_of,
            "base_currency": self.base_currency,
            "summary": {
                "quotes_read": len(self.bids),
                "eligible": sum(1 for bid in self.bids if bid.eligible),
                "comparable": sum(1 for bid in self.bids if bid.comparable),
                "rankable": self.rankable_count,
                "verdict": self.verdict,
            },
            "bids": [bid.as_dict() for bid in self.bids],
            "ranking": [dict(row) for row in self.ranking],
            "ranking_withheld_reason": self.ranking_withheld_reason,
            "missing_data_and_conflicts": [gap.as_dict() for gap in self.gaps],
            "normalization": dict(self.normalization),
            "source_immutability": dict(self.source_immutability),
            "checks_performed": dict(self.checked),
            "writes": COMPARISON_WRITES,
        }


def _digest_of(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


def source_digest(
    rfq: ProcurementRFQ,
    quotes: Sequence[ProcurementQuote],
    comparisons: Sequence[ProcurementBidComparison],
) -> str:
    """Digest over every record the comparison read, so immutability is measurable both ways.

    A digest that ignored the rows it names would report ``unchanged: True`` for any measurement, so
    the projection is built from the records' own ``as_dict()`` -- the canonical form the P0 store
    persists.
    """

    return _digest_of(
        {
            "rfq": rfq.as_dict(),
            "quotes": [quote.as_dict() for quote in quotes],
            "comparisons": [comparison.as_dict() for comparison in comparisons],
        }
    )


def _decimal(value: Any) -> Decimal:
    return value if isinstance(value, Decimal) else Decimal(str(value))


def _money(value: Decimal) -> str:
    return str(value.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP))


def _rate(value: Decimal) -> str:
    return str(value.quantize(_RATE_QUANTUM, rounding=ROUND_HALF_UP))


def _as_date(value: Any, code: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raise BidComparisonError(code)


def _equivalence_for(
    policy: BidComparisonPolicy, item_id: str, quoted_unit: str, rfq_unit: str
) -> UnitEquivalence | None:
    for equivalence in policy.unit_equivalences:
        if (
            equivalence.item_id == item_id
            and equivalence.quoted_unit == quoted_unit
            and equivalence.rfq_unit == rfq_unit
        ):
            return equivalence
    return None


def _attribute_of(quote_item: Any, name: str) -> Any:
    attributes = getattr(quote_item, "attributes", None)
    return attributes.get(name) if isinstance(attributes, Mapping) else None


def _tax_basis_of(quote_item: Any) -> str | None:
    declared = _attribute_of(quote_item, "tax_basis")
    if not isinstance(declared, str) or not declared.strip():
        return None
    return declared.strip()


def _is_unpriced(quote_item: Any) -> bool:
    return _attribute_of(quote_item, "not_priced") is True


@dataclass
class _BidWork:
    """Scratch for one quote, frozen into a :class:`BidAssessment` once every stage has run."""

    quote: ProcurementQuote
    base_currency: str
    currency_row: AdminCurrency | None = None
    conversion: dict[str, Any] | None = None
    gaps: list[BidGap] = field(default_factory=list)
    lines: list[BidLine] = field(default_factory=list)
    quoted_total: Decimal | None = None
    base_total: Decimal | None = None
    lead_time_days_max: int | None = None
    priced_lines: int = 0
    unpriced_lines: int = 0
    covered_items: list[str] = field(default_factory=list)
    missing_items: list[str] = field(default_factory=list)
    extra_items: list[str] = field(default_factory=list)
    eligible: bool = True
    comparable: bool = True

    def gap(
        self, code: str, detail: str, *, kind: str = "missing", item_id: str | None = None
    ) -> BidGap:
        entry = BidGap(
            code=code,
            detail=detail,
            quote_id=self.quote.quote_id,
            item_id=item_id,
            kind=kind,
        )
        self.gaps.append(entry)
        return entry


def _valid_until_day(quote: ProcurementQuote) -> date:
    """The calendar day ``ProcurementQuote.valid_until`` stops being valid.

    The record declares a ``date`` and the store round-trips exactly that, but ``isinstance(value,
    date)`` also admits a ``datetime``, so a quote built in memory can carry an instant. Comparing an
    instant against ``as_of`` raises, and a time-of-day must not decide whether a buyer still holds a
    quote -- so the day is what the eligibility rule reads, whichever shape the record carries.
    """

    value = quote.valid_until
    return value.date() if isinstance(value, datetime) else value


def _check_eligibility(work: _BidWork, policy: BidComparisonPolicy, as_of: date) -> None:
    quote = work.quote
    rules = policy.eligibility
    if quote.status not in rules.accepted_quote_statuses:
        work.eligible = False
        work.gap(
            "BID_INELIGIBLE_STATUS",
            f"quote status {quote.status!r} is not among the approved statuses "
            f"{list(rules.accepted_quote_statuses)}",
            kind="conflict",
        )
    # Only the calendar day is compared: a quote that expires at 09:00 on the comparison day is still
    # the quote the buyer holds that day.
    valid_until = _valid_until_day(quote)
    if rules.exclude_expired and valid_until < as_of:
        work.eligible = False
        work.gap(
            "BID_INELIGIBLE_EXPIRED",
            f"quote valid_until {valid_until.isoformat()} precedes the comparison date "
            f"{as_of.isoformat()}",
            kind="conflict",
        )
    if rules.require_evidence_reference and not quote.evidence_refs:
        work.eligible = False
        work.gap("BID_INELIGIBLE_NO_EVIDENCE", "quote carries no evidence reference")


def _resolve_currency(work: _BidWork, currencies: Mapping[str, AdminCurrency]) -> None:
    quote = work.quote
    if quote.currency == work.base_currency:
        work.conversion = {
            "from_currency": quote.currency,
            "to_currency": work.base_currency,
            "applied": False,
            "reason": "quoted in the project base currency, so no rate is applied",
        }
        return
    row = currencies.get(quote.currency)
    if row is None:
        work.comparable = False
        work.conversion = {
            "from_currency": quote.currency,
            "to_currency": work.base_currency,
            "applied": False,
            "reason": "no Administration Currencies row for this currency",
        }
        work.gap(
            "BID_CURRENCY_NOT_CONFIGURED",
            f"currency {quote.currency!r} has no Administration Currencies row for this project, so "
            f"the quoted total cannot be stated in {work.base_currency!r} without inventing a rate",
            kind="conflict",
        )
        return
    if not row.exchange_rate.is_finite() or row.exchange_rate <= 0:
        work.comparable = False
        work.gap(
            "BID_CURRENCY_RATE_UNUSABLE",
            f"currency {quote.currency!r} carries an exchange rate that cannot be applied",
            kind="conflict",
        )
        return
    work.currency_row = row
    work.conversion = {
        "from_currency": quote.currency,
        "to_currency": work.base_currency,
        "applied": True,
        "rate": _rate(row.exchange_rate),
        "rate_is_base": row.is_base,
        "currency_revision": row.revision,
        "currency_updated_at": row.updated_at,
        "method": "AdminCurrency.to_base: amount / rate, quantized to 4 decimals (ROUND_HALF_UP)",
    }


def _compare_lines(work: _BidWork, rfq: ProcurementRFQ, policy: BidComparisonPolicy) -> None:
    """Walk the RFQ's lines and record what this quote said about each of them."""

    quoted_by_item = {item.item_id: item for item in work.quote.items}
    total = Decimal(0)
    fully_priced = True
    for rfq_item in rfq.items:
        line_gaps: list[BidGap] = []
        quoted = quoted_by_item.get(rfq_item.item_id)
        if quoted is None:
            work.missing_items.append(rfq_item.item_id)
            work.comparable = False
            line_gaps.append(
                work.gap(
                    "BID_LINE_MISSING",
                    f"RFQ line {rfq_item.item_id!r} ({rfq_item.quantity} {rfq_item.unit}) is not "
                    "priced in this quote",
                    item_id=rfq_item.item_id,
                )
            )
            work.lines.append(
                BidLine(
                    item_id=rfq_item.item_id,
                    rfq_unit=rfq_item.unit,
                    rfq_quantity=str(rfq_item.quantity),
                    quoted=False,
                    quoted_unit=None,
                    quoted_quantity=None,
                    unit_price=None,
                    line_total=None,
                    lead_time_days=None,
                    tax_basis=None,
                    equivalence_applied=None,
                    gaps=tuple(line_gaps),
                )
            )
            continue
        work.covered_items.append(rfq_item.item_id)
        quoted_quantity = _decimal(quoted.quantity)
        # The comparison quantity, not the priced one: a unit price is quoted per the supplier's own
        # unit, so converting the quantity into the RFQ unit and then multiplying by that price would
        # inflate the line by the factor. The equivalence makes the scope comparable; the money stays
        # in the unit it was offered in.
        quantity = quoted_quantity
        equivalence_applied: str | None = None
        converted_quantity: str | None = None
        if quoted.unit != rfq_item.unit:
            equivalence = _equivalence_for(policy, rfq_item.item_id, quoted.unit, rfq_item.unit)
            if equivalence is None:
                work.comparable = False
                line_gaps.append(
                    work.gap(
                        "BID_LINE_UNIT_MISMATCH",
                        f"line {rfq_item.item_id!r} was quoted in {quoted.unit!r} against an RFQ "
                        f"quantity in {rfq_item.unit!r}, and the approved policy declares no "
                        "equivalence, so the two quantities are not comparable",
                        kind="conflict",
                        item_id=rfq_item.item_id,
                    )
                )
            else:
                quantity = quoted_quantity * equivalence.factor
                converted_quantity = str(quantity)
                equivalence_applied = f"{_decimal(equivalence.factor)} {rfq_item.unit} per {quoted.unit}"
        if quantity != rfq_item.quantity:
            work.comparable = False
            line_gaps.append(
                work.gap(
                    "BID_LINE_QUANTITY_MISMATCH",
                    f"line {rfq_item.item_id!r} was priced for {quantity} against an RFQ quantity of "
                    f"{rfq_item.quantity}",
                    kind="conflict",
                    item_id=rfq_item.item_id,
                )
            )
        unit_price = _decimal(quoted.unit_price)
        declared_basis = _tax_basis_of(quoted)
        if policy.expected_tax_basis is not None and declared_basis is None:
            line_gaps.append(
                work.gap(
                    "BID_TAX_BASIS_UNDECLARED",
                    f"line {rfq_item.item_id!r} declares no tax basis while the approved policy "
                    f"expects {policy.expected_tax_basis!r}",
                    item_id=rfq_item.item_id,
                )
            )
        elif (
            policy.expected_tax_basis is not None
            and declared_basis != policy.expected_tax_basis
        ):
            work.comparable = False
            line_gaps.append(
                work.gap(
                    "BID_TAX_BASIS_MISMATCH",
                    f"line {rfq_item.item_id!r} is {declared_basis!r} while the approved policy "
                    f"expects {policy.expected_tax_basis!r}",
                    kind="conflict",
                    item_id=rfq_item.item_id,
                )
            )
        if _is_unpriced(quoted):
            work.unpriced_lines += 1
            fully_priced = False
            line_gaps.append(
                work.gap(
                    "BID_LINE_UNPRICED",
                    f"line {rfq_item.item_id!r} is marked not_priced, so this quote carries no "
                    "figure for it",
                    item_id=rfq_item.item_id,
                )
            )
            line_total = None
        else:
            work.priced_lines += 1
            priced = quoted_quantity * unit_price
            total += priced
            line_total = _money(priced)
        work.lines.append(
            BidLine(
                item_id=rfq_item.item_id,
                rfq_unit=rfq_item.unit,
                rfq_quantity=str(rfq_item.quantity),
                quoted=True,
                quoted_unit=quoted.unit,
                quoted_quantity=str(quoted_quantity),
                converted_quantity=converted_quantity,
                unit_price=str(unit_price),
                line_total=line_total,
                lead_time_days=quoted.lead_time_days,
                tax_basis=declared_basis,
                equivalence_applied=equivalence_applied,
                gaps=tuple(line_gaps),
            )
        )
    rfq_ids = {item.item_id for item in rfq.items}
    for extra in sorted(set(quoted_by_item) - rfq_ids):
        work.extra_items.append(extra)
        work.comparable = False
        work.gap(
            "BID_LINE_EXTRA",
            f"quote prices {extra!r}, which the RFQ does not ask for, so the two totals cover "
            "different scopes",
            kind="conflict",
            item_id=extra,
        )
    if not fully_priced or work.missing_items or work.extra_items:
        # A "bid total" only exists for the scope the RFQ asked for. Summing the lines a supplier did
        # price, or adding lines nobody requested, produces a figure that reads like a price for the
        # works package; the line-level figures above carry the partial truth instead.
        if not fully_priced:
            work.comparable = False
        work.quoted_total = None
        work.base_total = None
        return
    work.quoted_total = total
    if work.quote.currency == work.base_currency:
        work.base_total = total.quantize(_RATE_QUANTUM, rounding=ROUND_HALF_UP)
    elif work.currency_row is not None:
        work.base_total = work.currency_row.to_base(total)
    else:
        work.base_total = None


def _measure_lead_time(work: _BidWork, policy: BidComparisonPolicy) -> None:
    declared = [item.lead_time_days for item in work.quote.items if item.lead_time_days is not None]
    if declared and len(declared) == len(work.quote.items):
        work.lead_time_days_max = max(declared)
        ceiling = policy.eligibility.max_lead_time_days
        if ceiling is not None and work.lead_time_days_max > ceiling:
            work.eligible = False
            work.gap(
                "BID_INELIGIBLE_LEAD_TIME_CEILING",
                f"quoted lead time {work.lead_time_days_max} days exceeds the approved ceiling of "
                f"{ceiling} days",
                kind="conflict",
            )
    else:
        work.gap(
            "BID_LEAD_TIME_UNDECLARED",
            f"{len(work.quote.items) - len(declared)} of {len(work.quote.items)} quoted lines carry "
            "no lead_time_days",
        )


def _latest_compliance(
    quote_id: str, rfq_id: str, comparisons: Sequence[ProcurementBidComparison]
) -> tuple[str | None, str | None]:
    """The evaluator's stored compliance verdict for one quote, from the newest comparison naming it.

    Reading the stored entry instead of judging compliance here is what keeps this capability inside
    the procurement boundary, which records "supplier/quote compliance ... without embedding ranking
    formulas" (docs/roadmap/STAGE_34_2_8_PROCUREMENT_COMMERCIAL_CORE.md).
    """

    newest: ProcurementBidComparison | None = None
    for stored in comparisons:
        if stored.rfq_id != rfq_id:
            continue
        if not any(entry.quote_id == quote_id for entry in stored.entries):
            continue
        if newest is None or stored.audit.updated_at >= newest.audit.updated_at:
            newest = stored
    if newest is None:
        return None, "BID_COMPLIANCE_NOT_EVALUATED"
    for entry in newest.entries:
        if entry.quote_id != quote_id:
            continue
        if entry.compliance_status == "not_evaluated":
            return None, "BID_COMPLIANCE_NOT_EVALUATED"
        return entry.compliance_status, None
    return None, "BID_COMPLIANCE_NOT_EVALUATED"


def _terms_projection(quote: ProcurementQuote, criteria: Sequence[BidCriterion]) -> dict[str, Any]:
    required: set[str] = set()
    for criterion in criteria:
        if criterion.kind == "terms":
            required.update(criterion.required_terms_keys)
    declared = {
        key: value
        for key, value in (
            ("payment_terms_key", quote.payment_terms_key),
            ("delivery_terms_key", quote.delivery_terms_key),
        )
        if value is not None
    }
    # The policy names term *keys*, and those are the values of the quote's term fields, not the field
    # names: comparing required keys against the field names would report every term as undeclared.
    declared_keys = {value for value in declared.values()}
    return {
        "declared": declared,
        "declared_term_keys": sorted(declared_keys),
        "required_by_policy": sorted(required),
        "undeclared": sorted(required - declared_keys),
    }


def _terms_score(work: _BidWork, policy: BidComparisonPolicy) -> Decimal | None:
    terms_criteria = [criterion for criterion in policy.criteria if criterion.kind == "terms"]
    if not terms_criteria:
        return None
    declared = {
        value
        for value in (work.quote.payment_terms_key, work.quote.delivery_terms_key)
        if value is not None
    }
    if not declared:
        return None
    required = {key for criterion in terms_criteria for key in criterion.required_terms_keys}
    if required and not required.issubset(declared):
        return _SCORE_FLOOR
    return _SCORE_CEILING


def _score_criterion(
    criterion: BidCriterion, values: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, str | None]]:
    """Score one criterion across the bids that are in the ranking population.

    ``values`` holds only bids that can be measured at all: an ineligible or out-of-scope quote is not
    in the population and is reported as such, so one excluded bid cannot abstain the valid ones. A
    relative criterion (price, lead time, terms) needs at least two bids to normalize against; with one
    it would report a spread the stored data cannot support, and the ranking withholds anyway.
    Compliance is absolute -- the policy's own status map -- so one measured bid scores from it.
    """

    if criterion.kind == "compliance":
        status_map = criterion.compliance_scores or {}
        scores: dict[str, Decimal | None] = {}
        reasons: dict[str, str | None] = {}
        for key, status in values.items():
            if status is None or status not in status_map:
                scores[key] = None
                reasons[key] = "BID_COMPLIANCE_NOT_EVALUATED"
            else:
                scores[key] = status_map[status]
                reasons[key] = None
        return scores, reasons

    measured = [value for value in values.values() if value is not None]
    if len(measured) < 2:
        return (
            {key: None for key in values},
            {key: "BID_CRITERION_POPULATION_TOO_SMALL" for key in values},
        )
    lowest = min(measured)
    highest = max(measured)
    if highest == lowest:
        # Every bid in the population is identical on this criterion. A tie is the truth; spreading the
        # bids apart by their ids would be a ranking the stored data does not support.
        return (
            {key: _SCORE_CEILING for key in values},
            {key: "BID_CRITERION_TIED" for key in values},
        )
    scores = {}
    for key, value in values.items():
        if value is None:
            scores[key] = None
            continue
        ratio = (
            (highest - value) / (highest - lowest)
            if criterion.direction == "lower"
            else (value - lowest) / (highest - lowest)
        )
        scores[key] = (ratio * _SCORE_CEILING).quantize(RANKING_QUANTUM, rounding=ROUND_HALF_UP)
    return scores, {key: None for key in values}


def _published_value(
    criterion: BidCriterion,
    work: _BidWork,
    compliance_status: str | None,
) -> tuple[str | None, str | None]:
    if criterion.kind == "price":
        if work.base_total is None:
            return None, None
        return _rate(work.base_total), work.base_currency
    if criterion.kind == "lead_time":
        if work.lead_time_days_max is None:
            return None, None
        return str(work.lead_time_days_max), "calendar_days"
    if criterion.kind == "compliance":
        if compliance_status is None:
            return None, None
        return compliance_status, "policy_score"
    declared = sorted(
        value
        for value in (work.quote.payment_terms_key, work.quote.delivery_terms_key)
        if value is not None
    )
    if not declared:
        return None, None
    return ",".join(declared), "declared_terms_keys"


def _ranking(
    assessments: Sequence[BidAssessment],
) -> tuple[tuple[dict[str, Any], ...], str | None]:
    rankable = [bid for bid in assessments if bid.rankable and bid.weighted_score is not None]
    if not rankable:
        return (), "BID_RANKING_WITHHELD_NOTHING"
    if len(rankable) < 2:
        return (), "BID_RANKING_WITHHELD_INSUFFICIENT"
    ordered = sorted(rankable, key=lambda bid: (-_decimal(bid.weighted_score), bid.quote_id))
    tied_scores = {
        str(bid.weighted_score)
        for bid in ordered
        if sum(1 for other in ordered if other.weighted_score == bid.weighted_score) > 1
    }
    rows: list[dict[str, Any]] = []
    previous: Decimal | None = None
    position = 0
    for index, bid in enumerate(ordered):
        score = _decimal(bid.weighted_score)
        if previous is None or score != previous:
            position = index + 1
            previous = score
        rows.append(
            {
                "position": position,
                "quote_id": bid.quote_id,
                "supplier_id": bid.supplier_id,
                "weighted_score": str(bid.weighted_score),
                "base_total": bid.base_total,
                "tied": str(bid.weighted_score) in tied_scores,
            }
        )
    return tuple(rows), None


def _normalization(policy: BidComparisonPolicy, base_currency: str) -> dict[str, Any]:
    return {
        "line_extension": "quantity x unit_price, exact Decimal, in the quoted currency",
        "currency": (
            f"totals are additionally stated in the project base currency {base_currency!r} using "
            "that currency's Administration Currencies row (AdminCurrency.to_base); a currency with "
            "no row makes the bid incomparable rather than estimated"
        ),
        "units": (
            "quoted quantities are converted only where the approved policy declares an equivalence; "
            f"{len(policy.unit_equivalences)} equivalence(s) declared"
        ),
        "tax": (
            f"the approved policy expects {policy.expected_tax_basis!r}; a line that declares "
            "nothing is reported as missing data"
            if policy.expected_tax_basis
            else "the approved policy declares no tax basis, so none is assumed"
        ),
        "weights": [
            {
                "criterion_id": criterion.criterion_id,
                "kind": criterion.kind,
                "weight": str(criterion.weight),
            }
            for criterion in policy.criteria
        ],
        "score": (
            "linear 0..100 normalization across the compared set, then weight/100; quantized to 4 "
            "decimals; an unmeasured criterion is never scored zero"
        ),
    }


def _immutability(
    before: str,
    rfq: ProcurementRFQ,
    quotes: Sequence[ProcurementQuote],
    comparisons: Sequence[ProcurementBidComparison],
) -> dict[str, Any]:
    after = source_digest(rfq, quotes, comparisons)
    return {
        "source_digest_before": before,
        "source_digest_after": after,
        "unchanged": before == after,
        "covers": "the RFQ, every quote read for it, and every stored bid comparison read",
    }


def compare_contractor_bids(
    rfq: ProcurementRFQ,
    quotes: Sequence[ProcurementQuote],
    *,
    policy: BidComparisonPolicy,
    currencies: Mapping[str, AdminCurrency],
    base_currency: str,
    as_of: date,
    comparisons: Sequence[ProcurementBidComparison] = (),
) -> BidComparisonReport:
    """Compare one RFQ's quotes under its approved policy, changing nothing."""

    if not isinstance(rfq, ProcurementRFQ):
        raise BidComparisonError("BID_RFQ_RECORD_INVALID")
    quote_rows = tuple(quotes)
    comparison_rows = tuple(comparisons)
    # The record types are checked before anything digests them: ``source_digest`` calls ``as_dict()``
    # on every row, so a caller that passed a mapping instead of a record would crash inside the digest
    # with an AttributeError instead of the contract code that names the offending input.
    for quote_row in quote_rows:
        if not isinstance(quote_row, ProcurementQuote):
            raise BidComparisonError("BID_QUOTE_RECORD_INVALID")
    for comparison_row in comparison_rows:
        if not isinstance(comparison_row, ProcurementBidComparison):
            raise BidComparisonError("BID_COMPARISON_RECORD_INVALID")
    policy.validate()
    as_of_value = _as_date(as_of, "BID_AS_OF_DATE_INVALID")
    source_before = source_digest(rfq, quote_rows, comparison_rows)
    scoped: list[ProcurementQuote] = []
    gaps: list[BidGap] = []
    seen_suppliers: dict[str, str] = {}
    for quote in quote_rows:
        if quote.rfq_id != rfq.rfq_id:
            gaps.append(
                BidGap(
                    code="BID_QUOTE_RFQ_MISMATCH",
                    kind="conflict",
                    detail=f"quote {quote.quote_id!r} belongs to RFQ {quote.rfq_id!r}, not "
                    f"{rfq.rfq_id!r}",
                    quote_id=quote.quote_id,
                )
            )
            continue
        prior = seen_suppliers.get(quote.supplier_id)
        if prior is not None:
            gaps.append(
                BidGap(
                    code="BID_DUPLICATE_SUPPLIER_QUOTE",
                    kind="conflict",
                    detail=f"supplier {quote.supplier_id!r} priced both {prior!r} and "
                    f"{quote.quote_id!r}; a weighted ranking treats them as one bidder unless the "
                    "buyer separates them",
                    quote_id=quote.quote_id,
                )
            )
        else:
            seen_suppliers[quote.supplier_id] = quote.quote_id
        scoped.append(quote)

    if not scoped:
        return BidComparisonReport(
            rfq_id=rfq.rfq_id,
            contract_version=COMPARISON_CONTRACT_VERSION,
            verdict="NO_QUOTES",
            policy=policy,
            base_currency=base_currency,
            as_of=as_of_value.isoformat(),
            bids=(),
            ranking=(),
            ranking_withheld_reason=(
                "BID_QUOTES_ALL_OUT_OF_SCOPE" if gaps else "BID_QUOTES_NOT_FOUND"
            ),
            gaps=tuple(gaps),
            normalization=_normalization(policy, base_currency),
            source_immutability=_immutability(source_before, rfq, quote_rows, comparison_rows),
            checked={"rfq_items": len(rfq.items), "quotes_read": len(quote_rows)},
        )

    works: list[_BidWork] = []
    for quote in scoped:
        work = _BidWork(quote=quote, base_currency=base_currency)
        _check_eligibility(work, policy, as_of_value)
        _resolve_currency(work, currencies)
        _compare_lines(work, rfq, policy)
        _measure_lead_time(work, policy)
        works.append(work)

    eligible_ids = {work.quote.quote_id for work in works if work.eligible}
    comparable_ids = {
        work.quote.quote_id for work in works if work.eligible and work.comparable
    }
    compliance_by_quote: dict[str, str | None] = {}
    for work in works:
        key = work.quote.quote_id
        status, reason = _latest_compliance(key, rfq.rfq_id, comparisons)
        compliance_by_quote[key] = status
        if reason and key in comparable_ids:
            work.gap(
                reason,
                "no stored bid-comparison entry evaluates this quote, so the compliance criterion "
                "has nothing to read",
            )

    # The ranking population is the eligible, comparable set -- not every quote read. Normalizing over
    # a set that includes a bid the RFQ scope already excluded would compare a bid against a population
    # it is not in, and one out-of-scope quote would silently abstain every valid one.
    candidate_ids = {work.quote.quote_id for work in works if work.eligible and work.comparable}
    values_by_kind: dict[str, dict[str, Decimal]] = {"price": {}, "lead_time": {}, "terms": {}}
    for work in works:
        key = work.quote.quote_id
        if key not in candidate_ids:
            continue
        figures: dict[str, Decimal | None] = {
            "price": work.base_total,
            "lead_time": (
                None if work.lead_time_days_max is None else Decimal(work.lead_time_days_max)
            ),
            "terms": _terms_score(work, policy),
        }
        for kind, value in figures.items():
            if value is not None:
                values_by_kind[kind][key] = value
    compliance_candidates = {
        key: status for key, status in compliance_by_quote.items() if key in candidate_ids
    }

    scores_by_criterion: dict[str, Mapping[str, Decimal | None]] = {}
    reasons_by_criterion: dict[str, Mapping[str, str | None]] = {}
    for criterion in policy.criteria:
        values: Mapping[str, Any] = (
            compliance_candidates if criterion.kind == "compliance" else values_by_kind[criterion.kind]
        )
        scores, reasons = _score_criterion(criterion, values)
        scores_by_criterion[criterion.criterion_id] = scores
        reasons_by_criterion[criterion.criterion_id] = reasons

    assessments: list[BidAssessment] = []
    for work in works:
        key = work.quote.quote_id
        measurements: list[CriterionMeasurement] = []
        weighted = Decimal(0)
        measured_all = True
        for criterion in policy.criteria:
            score = scores_by_criterion[criterion.criterion_id].get(key)
            reason = reasons_by_criterion[criterion.criterion_id].get(key)
            value, unit = _published_value(criterion, work, compliance_by_quote.get(key))
            if score is None:
                measured_all = False
                if reason is None:
                    reason = (
                        "BID_CRITERION_UNMEASURED"
                        if key in candidate_ids
                        else "BID_CRITERION_OUT_OF_RANKING_POPULATION"
                    )
            else:
                weighted += score * criterion.weight / Decimal(100)
            measurements.append(
                CriterionMeasurement(
                    criterion_id=criterion.criterion_id,
                    kind=criterion.kind,
                    weight=criterion.weight,
                    measured=score is not None,
                    value=value,
                    unit=unit,
                    score=score,
                    reason=reason,
                )
            )
        excluded: list[BidGap] = []
        if not work.eligible or not work.comparable:
            excluded = list(work.gaps)
        elif not measured_all:
            excluded = [
                BidGap(
                    code="BID_RANKING_WITHHELD_UNMEASURED",
                    kind="missing",
                    detail="an approved criterion has no score for this quote -- nothing stored to "
                    "measure it from, or fewer than two bids in the ranking population to normalize "
                    "against -- so ranking it against scored bids would compare unlike things",
                    quote_id=key,
                )
            ]
        rankable = bool(work.eligible and work.comparable and measured_all)
        assessments.append(
            BidAssessment(
                quote_id=key,
                supplier_id=work.quote.supplier_id,
                status=work.quote.status,
                currency=work.quote.currency,
                valid_until=_valid_until_day(work.quote).isoformat(),
                eligible=work.eligible,
                comparable=work.comparable,
                fully_measured=measured_all,
                rankable=rankable,
                quoted_total=None if work.quoted_total is None else _money(work.quoted_total),
                base_total=None if work.base_total is None else _rate(work.base_total),
                base_currency=base_currency,
                conversion=work.conversion,
                lead_time_days_max=work.lead_time_days_max,
                coverage={
                    "rfq_lines": len(rfq.items),
                    "covered": sorted(set(work.covered_items)),
                    "missing": sorted(set(work.missing_items)),
                    "extra": sorted(set(work.extra_items)),
                    "priced_lines": work.priced_lines,
                    "unpriced_lines": work.unpriced_lines,
                },
                compliance_status=compliance_by_quote.get(key),
                terms=_terms_projection(work.quote, policy.criteria),
                lines=tuple(work.lines),
                measurements=tuple(measurements),
                weighted_score=(
                    weighted.quantize(RANKING_QUANTUM, rounding=ROUND_HALF_UP) if rankable else None
                ),
                excluded_for=tuple(excluded),
            )
        )

    for work in works:
        gaps.extend(work.gaps)

    ranking, withheld = _ranking(assessments)
    eligible_count = sum(1 for bid in assessments if bid.eligible)
    rankable_count = sum(1 for bid in assessments if bid.rankable)
    if eligible_count == 0:
        verdict = "NO_ELIGIBLE_BIDS"
    elif rankable_count == 0:
        verdict = "INCOMPARABLE"
    elif rankable_count < eligible_count:
        verdict = "RANKED_WITH_EXCLUSIONS"
    else:
        verdict = "RANKED"
    return BidComparisonReport(
        rfq_id=rfq.rfq_id,
        contract_version=COMPARISON_CONTRACT_VERSION,
        verdict=verdict,
        policy=policy,
        base_currency=base_currency,
        as_of=as_of_value.isoformat(),
        bids=tuple(assessments),
        ranking=ranking,
        ranking_withheld_reason=withheld,
        gaps=tuple(gaps),
        normalization=_normalization(policy, base_currency),
        source_immutability=_immutability(source_before, rfq, quote_rows, comparison_rows),
        checked={
            "rfq_items": len(rfq.items),
            "quotes_read": len(quote_rows),
            "quotes_in_scope": len(scoped),
            "criteria": len(policy.criteria),
            "stored_comparisons_read": len(comparison_rows),
        },
    )


__all__ = [
    "COMPARISON_CONTRACT_VERSION",
    "COMPARISON_WRITES",
    "RANKING_QUANTUM",
    "VERDICTS",
    "BidAssessment",
    "BidComparisonError",
    "BidComparisonReport",
    "BidGap",
    "BidLine",
    "CriterionMeasurement",
    "compare_contractor_bids",
    "source_digest",
]
