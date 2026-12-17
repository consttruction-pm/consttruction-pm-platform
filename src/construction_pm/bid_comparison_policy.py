"""The approved comparison policy a bid comparison is allowed to rest on.

The Roadmap's P2 row asks for a comparison "using approved criteria, eligibility rules and weights"
and sets the guardrail that shapes this module: "never invent weights or silently rank incomparable
bids" (docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:45). Weights are a procurement
decision, not an engineering one, so nothing here supplies a default: the policy is read from the
RFQ that the comparison is being run for, where the P0 boundary already keeps such values as opaque
payload attributes (docs/roadmap/P0_PROCUREMENT_COMMERCIAL_BOUNDARY.md: "Payload values are opaque;
no procurement pricing, financial, cost or commitment calculations are implemented here").

That division is the whole point of the module. The RFQ carries *what the buyer approved*; this code
only checks that what it carries is complete, internally consistent, and marked approved -- and
refuses, with a named code, whenever it is not. A policy that never mentions an approval cannot be
used to rank, a policy whose weights do not total 100 cannot be used to rank, and a policy naming a
criterion this deployment cannot measure cannot be used to rank either.

Amounts, weights and scores are :class:`~decimal.Decimal` parsed from strings or integers. A float
is refused rather than coerced: ``0.1 + 0.2 != 0.3`` is exactly the kind of drift that turns two
equally-priced bids into a ranked pair.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

POLICY_CONTRACT_VERSION = "cubi-bid-comparison-policy.v1"

#: The RFQ attribute the approved policy is carried under. One key, named here once, so the tool
#: answer, the RFQ writer and the tests cannot disagree about where the buyer put it.
POLICY_ATTRIBUTE_KEY = "bid_comparison_policy"

POLICY_STATUSES = ("draft", "approved", "superseded")

#: Each kind names the canonical measurement the comparison is allowed to use for it. A kind with no
#: source in the stored records is a refusal at parse time, not a criterion scored zero -- scoring an
#: unmeasured criterion zero is how a policy silently invents a result.
CRITERION_KINDS = ("price", "lead_time", "compliance", "terms")

CRITERION_MEASUREMENT_SOURCE = {
    "price": "procurement_quote.items[].quantity x unit_price, converted to the project base currency",
    "lead_time": "procurement_quote.items[].lead_time_days",
    "compliance": "procurement_bid_comparison.entries[].compliance_status",
    "terms": "procurement_quote.payment_terms_key / delivery_terms_key",
}

#: ``ProcurementQuote.status`` values (backend_p0/models.py:1081). Kept here so an eligibility block
#: that accepts a status the record contract cannot hold is a parse error, not a silent no-match.
QUOTE_STATUSES = (
    "draft",
    "submitted",
    "under_review",
    "withdrawn",
    "accepted",
    "rejected",
    "expired",
)

#: ``ProcurementBidComparisonEntry.compliance_status`` values (backend_p0/models.py:1142).
COMPLIANCE_STATUSES = ("compliant", "partial", "non_compliant", "not_evaluated")

TAX_BASES = ("inclusive", "exclusive", "not_applicable")

MAX_POLICY_ID_CHARS = 64
MAX_CRITERIA = 12
MAX_LABEL_KEY_CHARS = 120
MAX_ID_CHARS = 64

_WEIGHT_TOTAL = Decimal("100")
_SCORE_MAX = Decimal("100")


class BidPolicyError(ValueError):
    """A policy that cannot be used for a ranking, named by the reason it cannot."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code if not detail else f"{code}: {detail}")
        self.code = code
        self.detail = detail


def _text(value: Any, code: str, *, limit: int = MAX_ID_CHARS) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BidPolicyError(code)
    if len(value) > limit:
        raise BidPolicyError(code)
    return value.strip()


def _exact_decimal(value: Any, code: str) -> Decimal:
    """Accept a string, an integer or a Decimal; refuse a float and refuse a guess."""

    if isinstance(value, bool) or value is None:
        raise BidPolicyError(code)
    if isinstance(value, float):
        raise BidPolicyError(code)
    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, int):
        parsed = Decimal(value)
    elif isinstance(value, str):
        if not value.strip():
            raise BidPolicyError(code)
        try:
            parsed = Decimal(value.strip())
        except InvalidOperation:
            raise BidPolicyError(code) from None
    else:
        raise BidPolicyError(code)
    if not parsed.is_finite():
        raise BidPolicyError(code)
    return parsed


def _status_list(value: Any, allowed: Sequence[str], code: str, *, required: bool) -> tuple[str, ...]:
    if value is None:
        if required:
            raise BidPolicyError(code)
        return tuple(allowed)
    if not isinstance(value, (list, tuple)) or not value:
        raise BidPolicyError(code)
    items: list[str] = []
    for raw in value:
        if not isinstance(raw, str) or raw not in allowed:
            raise BidPolicyError(code)
        if raw in items:
            raise BidPolicyError(code)
        items.append(raw)
    return tuple(items)


@dataclass(frozen=True)
class BidCriterion:
    """One approved criterion, its weight, and the direction a better bid moves in."""

    criterion_id: str
    label_key: str
    kind: str
    weight: Decimal
    #: ``lower`` for costs and durations, ``higher`` for a score. Naming it on the criterion is what
    #: stops the engine reading a 120-day lead time as better than a 40-day one.
    direction: str
    #: Compliance criteria map a stored status onto a score; the map is the buyer's, not ours.
    compliance_scores: Mapping[str, Decimal] | None = None
    #: Terms criteria pass when the quote names one of these keys; empty means "any declared key".
    required_terms_keys: tuple[str, ...] = ()

    def validate(self) -> None:
        if self.kind not in CRITERION_MEASUREMENT_SOURCE:
            raise BidPolicyError("BID_POLICY_CRITERION_KIND_INVALID")
        if self.direction not in ("lower", "higher"):
            raise BidPolicyError("BID_POLICY_CRITERION_DIRECTION_INVALID")
        if self.weight <= 0 or self.weight > _WEIGHT_TOTAL:
            raise BidPolicyError("BID_POLICY_WEIGHT_NON_POSITIVE")
        if self.kind == "compliance":
            if not self.compliance_scores:
                raise BidPolicyError("BID_POLICY_COMPLIANCE_MAP_MISSING")
            for status, score in self.compliance_scores.items():
                if status not in COMPLIANCE_STATUSES:
                    raise BidPolicyError("BID_POLICY_COMPLIANCE_MAP_INVALID")
                if not isinstance(score, Decimal) or score < 0 or score > _SCORE_MAX:
                    raise BidPolicyError("BID_POLICY_COMPLIANCE_MAP_INVALID")
            if "not_evaluated" in self.compliance_scores:
                # Scoring an unevaluated bid is the guardrail read backwards: an unmeasured criterion
                # has to stay unmeasured, so the map may not give the unknown state a value.
                raise BidPolicyError("BID_POLICY_COMPLIANCE_MAP_SCORES_UNKNOWN")
        elif self.compliance_scores:
            raise BidPolicyError("BID_POLICY_COMPLIANCE_MAP_UNEXPECTED")
        if self.kind == "terms":
            for key in self.required_terms_keys:
                _text(key, "BID_POLICY_TERMS_KEY_INVALID", limit=MAX_LABEL_KEY_CHARS)

    def as_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "criterion_id": self.criterion_id,
            "label_key": self.label_key,
            "kind": self.kind,
            "weight": str(self.weight),
            "direction": self.direction,
            "measured_from": CRITERION_MEASUREMENT_SOURCE[self.kind],
            "compliance_scores": (
                {key: str(value) for key, value in sorted(self.compliance_scores.items())}
                if self.compliance_scores
                else None
            ),
            "required_terms_keys": list(self.required_terms_keys),
        }


@dataclass(frozen=True)
class UnitEquivalence:
    """A buyer-declared conversion between a quoted unit and the RFQ unit for one line.

    Nothing in the deployment carries a unit table (``ProcurementRFQItem.unit`` is free text,
    validated only as non-empty), so an equivalence the policy did not declare cannot be applied. A
    quote priced per "ton" against an RFQ line measured in "kg" is therefore incomparable until the
    buyer says so -- the alternative is the assistant deciding the factor, which is inventing data.
    """

    item_id: str
    quoted_unit: str
    rfq_unit: str
    factor: Decimal

    def validate(self) -> None:
        _text(self.item_id, "BID_POLICY_UNIT_ITEM_ID_INVALID")
        _text(self.quoted_unit, "BID_POLICY_UNIT_FROM_INVALID", limit=32)
        _text(self.rfq_unit, "BID_POLICY_UNIT_TO_INVALID", limit=32)
        if self.quoted_unit == self.rfq_unit:
            raise BidPolicyError("BID_POLICY_UNIT_EQUIVALENCE_IS_IDENTITY")
        if self.factor <= 0:
            raise BidPolicyError("BID_POLICY_UNIT_FACTOR_INVALID")

    def as_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "item_id": self.item_id,
            "quoted_unit": self.quoted_unit,
            "rfq_unit": self.rfq_unit,
            "factor": str(self.factor),
        }


@dataclass(frozen=True)
class BidEligibility:
    """Which quotes may be compared at all, before any scoring is considered."""

    accepted_quote_statuses: tuple[str, ...]
    require_evidence_reference: bool
    exclude_expired: bool
    #: A declared ceiling is a pass/fail gate; it is not a weight and never enters the score.
    max_lead_time_days: int | None

    def validate(self) -> None:
        if not self.accepted_quote_statuses:
            raise BidPolicyError("BID_POLICY_ELIGIBILITY_STATUSES_EMPTY")
        if self.max_lead_time_days is not None:
            if isinstance(self.max_lead_time_days, bool) or not isinstance(
                self.max_lead_time_days, int
            ):
                raise BidPolicyError("BID_POLICY_ELIGIBILITY_LEAD_TIME_INVALID")
            if self.max_lead_time_days <= 0:
                raise BidPolicyError("BID_POLICY_ELIGIBILITY_LEAD_TIME_INVALID")

    def as_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "accepted_quote_statuses": list(self.accepted_quote_statuses),
            "require_evidence_reference": self.require_evidence_reference,
            "exclude_expired": self.exclude_expired,
            "max_lead_time_days": self.max_lead_time_days,
        }


@dataclass(frozen=True)
class BidComparisonPolicy:
    """One approved set of criteria, weights and eligibility rules for one RFQ."""

    policy_id: str
    contract_version: str
    name_key: str
    status: str
    criteria: tuple[BidCriterion, ...]
    eligibility: BidEligibility
    expected_tax_basis: str | None
    unit_equivalences: tuple[UnitEquivalence, ...]
    approved_by: str | None
    approved_at: str | None
    source_reference: str | None

    def validate(self) -> None:
        _text(self.policy_id, "BID_POLICY_ID_INVALID", limit=MAX_POLICY_ID_CHARS)
        if self.contract_version != POLICY_CONTRACT_VERSION:
            # An unknown version is a refusal, not a default: silently reading a v2 document with v1
            # rules is how a stale weight ends up in a ranking.
            raise BidPolicyError("BID_POLICY_VERSION_UNSUPPORTED")
        _text(self.name_key, "BID_POLICY_NAME_KEY_INVALID", limit=MAX_LABEL_KEY_CHARS)
        if self.status not in POLICY_STATUSES:
            raise BidPolicyError("BID_POLICY_STATUS_INVALID")
        if not self.criteria:
            raise BidPolicyError("BID_POLICY_CRITERIA_EMPTY")
        if len(self.criteria) > MAX_CRITERIA:
            raise BidPolicyError("BID_POLICY_CRITERIA_TOO_MANY")
        seen: set[str] = set()
        total = Decimal(0)
        for criterion in self.criteria:
            criterion.validate()
            if criterion.criterion_id in seen:
                raise BidPolicyError("BID_POLICY_CRITERION_DUPLICATE")
            seen.add(criterion.criterion_id)
            total += criterion.weight
        if total != _WEIGHT_TOTAL:
            raise BidPolicyError("BID_POLICY_WEIGHTS_INVALID")
        self.eligibility.validate()
        if self.expected_tax_basis is not None and self.expected_tax_basis not in TAX_BASES:
            raise BidPolicyError("BID_POLICY_TAX_BASIS_INVALID")
        if (self.approved_by is None) != (self.approved_at is None):
            raise BidPolicyError("BID_POLICY_APPROVAL_INCOMPLETE")
        if self.approved_at is not None:
            _parsed_approval(self.approved_at)
        if self.status == "approved" and not self.approved_by:
            raise BidPolicyError("BID_POLICY_APPROVAL_INCOMPLETE")
        for equivalence in self.unit_equivalences:
            equivalence.validate()
        pairs = {(e.item_id, e.quoted_unit) for e in self.unit_equivalences}
        if len(pairs) != len(self.unit_equivalences):
            raise BidPolicyError("BID_POLICY_UNIT_EQUIVALENCE_DUPLICATE")

    @property
    def is_approved(self) -> bool:
        return self.status == "approved"

    @property
    def weight_total(self) -> Decimal:
        return sum((c.weight for c in self.criteria), Decimal(0))

    def criteria_of_kind(self, kind: str) -> tuple[BidCriterion, ...]:
        return tuple(c for c in self.criteria if c.kind == kind)

    def as_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "contract_version": self.contract_version,
            "policy_id": self.policy_id,
            "name_key": self.name_key,
            "status": self.status,
            "approved_by": self.approved_by,
            "approved_at": self.approved_at,
            "expected_tax_basis": self.expected_tax_basis,
            "weight_total": str(self.weight_total),
            "criteria": [criterion.as_dict() for criterion in self.criteria],
            "eligibility": self.eligibility.as_dict(),
            "unit_equivalences": [item.as_dict() for item in self.unit_equivalences],
            "source_reference": self.source_reference,
        }

    def digest(self) -> str:
        """Canonical-JSON digest of the policy the comparison actually used.

        The answer publishes this so a later reader can tell which approved weights a ranking rested
        on; it is derived from the validated projection, so an unvalidated document has no digest.
        """

        return hashlib.sha256(
            json.dumps(
                self.as_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
        ).hexdigest()


def _parsed_approval(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise BidPolicyError("BID_POLICY_APPROVAL_AT_INVALID") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise BidPolicyError("BID_POLICY_APPROVAL_AT_INVALID")
    return parsed


def _require_mapping(value: Any, code: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise BidPolicyError(code)
    return value


def _reject_unknown_keys(body: Mapping[str, Any], allowed: Sequence[str], code: str) -> None:
    extra = sorted(str(key) for key in set(body) - set(allowed))
    if extra:
        raise BidPolicyError(code, ",".join(extra))


def _parse_criterion(raw: Any) -> BidCriterion:
    body = _require_mapping(raw, "BID_POLICY_CRITERION_INVALID")
    _reject_unknown_keys(
        body,
        (
            "criterion_id",
            "label_key",
            "kind",
            "weight",
            "direction",
            "compliance_scores",
            "required_terms_keys",
            # ``as_dict()`` publishes this derived field, and the digest is taken over that projection,
            # so a stored document may carry it -- but only when it agrees with the kind it claims. A
            # stale ``measured_from`` is refused instead of being quietly overwritten.
            "measured_from",
        ),
        "BID_POLICY_CRITERION_FIELD_UNKNOWN",
    )
    criterion_id = _text(body.get("criterion_id"), "BID_POLICY_CRITERION_ID_INVALID")
    kind = _text(body.get("kind"), "BID_POLICY_CRITERION_KIND_INVALID", limit=32)
    if kind not in CRITERION_KINDS:
        raise BidPolicyError("BID_POLICY_CRITERION_KIND_INVALID")
    declared_source = body.get("measured_from")
    if declared_source is not None and declared_source != CRITERION_MEASUREMENT_SOURCE[kind]:
        raise BidPolicyError("BID_POLICY_MEASURED_FROM_CONFLICT")
    weight = _exact_decimal(body.get("weight"), "BID_POLICY_WEIGHT_INVALID")
    direction = _text(body.get("direction"), "BID_POLICY_CRITERION_DIRECTION_INVALID", limit=12)
    scores = None
    if body.get("compliance_scores") is not None:
        raw_scores = _require_mapping(body["compliance_scores"], "BID_POLICY_COMPLIANCE_MAP_INVALID")
        scores = {
            _text(str(key), "BID_POLICY_COMPLIANCE_MAP_INVALID", limit=32): _exact_decimal(
                value, "BID_POLICY_COMPLIANCE_MAP_INVALID"
            )
            for key, value in raw_scores.items()
        }
    terms_keys = body.get("required_terms_keys")
    if terms_keys is None:
        terms_keys = ()
    elif not isinstance(terms_keys, (list, tuple)):
        raise BidPolicyError("BID_POLICY_TERMS_KEY_INVALID")
    else:
        terms_keys = tuple(
            _text(key, "BID_POLICY_TERMS_KEY_INVALID", limit=MAX_LABEL_KEY_CHARS)
            for key in terms_keys
        )
        if len(set(terms_keys)) != len(terms_keys):
            raise BidPolicyError("BID_POLICY_TERMS_KEY_INVALID")
    criterion = BidCriterion(
        criterion_id=criterion_id,
        label_key=_text(body.get("label_key"), "BID_POLICY_LABEL_KEY_INVALID", limit=MAX_LABEL_KEY_CHARS),
        kind=kind,
        weight=weight,
        direction=direction,
        compliance_scores=scores,
        required_terms_keys=tuple(terms_keys),
    )
    criterion.validate()
    return criterion


def _parse_eligibility(raw: Any) -> BidEligibility:
    body = _require_mapping(raw, "BID_POLICY_ELIGIBILITY_INVALID")
    _reject_unknown_keys(
        body,
        (
            "accepted_quote_statuses",
            "require_evidence_reference",
            "exclude_expired",
            "max_lead_time_days",
        ),
        "BID_POLICY_ELIGIBILITY_FIELD_UNKNOWN",
    )
    require_evidence = body.get("require_evidence_reference", True)
    exclude_expired = body.get("exclude_expired", True)
    for value, code in (
        (require_evidence, "BID_POLICY_ELIGIBILITY_FLAG_INVALID"),
        (exclude_expired, "BID_POLICY_ELIGIBILITY_FLAG_INVALID"),
    ):
        if not isinstance(value, bool):
            raise BidPolicyError(code)
    max_lead = body.get("max_lead_time_days")
    if max_lead is not None and (isinstance(max_lead, bool) or not isinstance(max_lead, int)):
        raise BidPolicyError("BID_POLICY_ELIGIBILITY_LEAD_TIME_INVALID")
    eligibility = BidEligibility(
        accepted_quote_statuses=_status_list(
            body.get("accepted_quote_statuses"), QUOTE_STATUSES,
            "BID_POLICY_ELIGIBILITY_STATUS_INVALID", required=True,
        ),
        require_evidence_reference=require_evidence,
        exclude_expired=exclude_expired,
        max_lead_time_days=max_lead,
    )
    eligibility.validate()
    return eligibility


def _parse_unit_equivalences(raw: Any) -> tuple[UnitEquivalence, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, (list, tuple)):
        raise BidPolicyError("BID_POLICY_UNIT_EQUIVALENCE_INVALID")
    items: list[UnitEquivalence] = []
    for entry in raw:
        body = _require_mapping(entry, "BID_POLICY_UNIT_EQUIVALENCE_INVALID")
        _reject_unknown_keys(
            body, ("item_id", "quoted_unit", "rfq_unit", "factor"),
            "BID_POLICY_UNIT_EQUIVALENCE_FIELD_UNKNOWN",
        )
        equivalence = UnitEquivalence(
            item_id=_text(body.get("item_id"), "BID_POLICY_UNIT_ITEM_ID_INVALID"),
            quoted_unit=_text(body.get("quoted_unit"), "BID_POLICY_UNIT_FROM_INVALID", limit=32),
            rfq_unit=_text(body.get("rfq_unit"), "BID_POLICY_UNIT_TO_INVALID", limit=32),
            factor=_exact_decimal(body.get("factor"), "BID_POLICY_UNIT_FACTOR_INVALID"),
        )
        equivalence.validate()
        items.append(equivalence)
    return tuple(items)


def parse_policy(body: Any, *, require_approved: bool = True) -> BidComparisonPolicy:
    """Build the policy an RFQ carries, refusing anything that could not be ranked with.

    ``require_approved`` is set false only by the read tool that shows an engineer *why* a draft
    policy cannot be used yet; the comparison itself always demands an approved one.
    """

    raw = _require_mapping(body, "BID_POLICY_PAYLOAD_INVALID")
    _reject_unknown_keys(
        raw,
        (
            "contract_version",
            "policy_id",
            "name_key",
            "status",
            "criteria",
            "eligibility",
            "expected_tax_basis",
            "unit_equivalences",
            "approved_by",
            "approved_at",
            "source_reference",
            "weight_total",
        ),
        "BID_POLICY_FIELD_UNKNOWN",
    )
    if raw.get("contract_version") is None:
        raise BidPolicyError("BID_POLICY_VERSION_MISSING")
    criteria_raw = raw.get("criteria")
    if not isinstance(criteria_raw, (list, tuple)):
        raise BidPolicyError("BID_POLICY_CRITERIA_INVALID")
    criteria = tuple(_parse_criterion(item) for item in criteria_raw)
    declared_total = raw.get("weight_total")
    if declared_total is not None:
        if _exact_decimal(declared_total, "BID_POLICY_WEIGHT_TOTAL_CONFLICT") != sum(
            (criterion.weight for criterion in criteria), Decimal(0)
        ):
            raise BidPolicyError("BID_POLICY_WEIGHT_TOTAL_CONFLICT")
    eligibility = _parse_eligibility(raw.get("eligibility"))
    approved_by = raw.get("approved_by")
    approved_at = raw.get("approved_at")
    if (approved_by is None) != (approved_at is None):
        raise BidPolicyError("BID_POLICY_APPROVAL_INCOMPLETE")
    policy = BidComparisonPolicy(
        policy_id=_text(raw.get("policy_id"), "BID_POLICY_ID_INVALID", limit=MAX_POLICY_ID_CHARS),
        contract_version=_text(
            raw.get("contract_version"), "BID_POLICY_VERSION_MISSING", limit=64
        ),
        name_key=_text(raw.get("name_key"), "BID_POLICY_NAME_KEY_INVALID", limit=MAX_LABEL_KEY_CHARS),
        status=_text(raw.get("status"), "BID_POLICY_STATUS_INVALID", limit=24),
        criteria=criteria,
        eligibility=eligibility,
        expected_tax_basis=(
            _text(raw["expected_tax_basis"], "BID_POLICY_TAX_BASIS_INVALID", limit=24)
            if raw.get("expected_tax_basis") is not None
            else None
        ),
        unit_equivalences=_parse_unit_equivalences(raw.get("unit_equivalences")),
        approved_by=(
            _text(approved_by, "BID_POLICY_APPROVAL_INCOMPLETE", limit=MAX_LABEL_KEY_CHARS)
            if approved_by is not None
            else None
        ),
        approved_at=(_text(approved_at, "BID_POLICY_APPROVAL_AT_INVALID", limit=64) if approved_at else None),
        source_reference=(
            _text(raw["source_reference"], "BID_POLICY_SOURCE_REFERENCE_INVALID", limit=MAX_LABEL_KEY_CHARS)
            if raw.get("source_reference") is not None
            else None
        ),
    )
    policy.validate()
    if require_approved and not policy.is_approved:
        raise BidPolicyError("BID_POLICY_NOT_APPROVED")
    return policy


def policy_from_attributes(
    attributes: Any, *, require_approved: bool = True
) -> BidComparisonPolicy:
    """Read the approved policy out of an RFQ's opaque attributes, or name what is missing."""

    if not isinstance(attributes, Mapping):
        raise BidPolicyError("BID_POLICY_RFQ_ATTRIBUTES_INVALID")
    body = attributes.get(POLICY_ATTRIBUTE_KEY)
    if body is None:
        raise BidPolicyError("BID_POLICY_ABSENT")
    return parse_policy(body, require_approved=require_approved)


def policy_differences(first: "BidComparisonPolicy", second: "BidComparisonPolicy") -> dict[str, Any]:
    """Compare two policies field by field, for the answer that explains a superseded ranking."""

    first_dict = first.as_dict()
    second_dict = second.as_dict()
    return {
        "same_digest": first.digest() == second.digest(),
        "changed_fields": sorted(
            key
            for key in set(first_dict) | set(second_dict)
            if first_dict.get(key) != second_dict.get(key)
        ),
    }


__all__ = [
    "COMPLIANCE_STATUSES",
    "CRITERION_KINDS",
    "CRITERION_MEASUREMENT_SOURCE",
    "POLICY_ATTRIBUTE_KEY",
    "POLICY_CONTRACT_VERSION",
    "POLICY_STATUSES",
    "QUOTE_STATUSES",
    "TAX_BASES",
    "BidComparisonPolicy",
    "BidCriterion",
    "BidEligibility",
    "BidPolicyError",
    "UnitEquivalence",
    "parse_policy",
    "policy_differences",
    "policy_from_attributes",
]
