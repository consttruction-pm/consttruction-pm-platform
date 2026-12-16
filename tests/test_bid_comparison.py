"""Tests for the bid-comparison engine — roadmap Stage 4 (``compare_contractor_bids``).

The engine is deliberately not a pricing engine. ``docs/roadmap/STAGE_34_2_8_PROCUREMENT_COMMERCIAL_CORE.md``
keeps supplier compliance recording inside the procurement boundary *"without embedding ranking
formulas"*, and ``docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:45`` requires the ranking to
run under the buyer's *approved* criteria, weights and eligibility rules. So the only arithmetic here
is arithmetic over stored facts: a line extension from the quote's own quantity and unit price, a total
converted through the project's own Administration Currencies row, and a weighted score from the
policy's own numbers.

Everything the tests below check follows from that division. A figure that is not stored is reported as
missing and the bid leaves the ranking -- never estimated, never scored zero. A quote that prices a
different scope has no "bid total" at all, because a partial sum would read like a price for the works
package. And a relative criterion needs a population to be relative to, so one lone bid cannot be
normalised against itself.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.administration_persistence import AdminCurrency
from construction_pm.backend_p0.models import (
    AuditMetadata,
    BackendScope,
    EvidenceRef,
    ProcurementBidComparison,
    ProcurementBidComparisonEntry,
    ProcurementQuote,
    ProcurementQuoteItem,
    ProcurementRFQ,
    ProcurementRFQItem,
)
from construction_pm.bid_comparison import (
    BidComparisonError,
    compare_contractor_bids,
    source_digest,
)
from construction_pm.bid_comparison_policy import parse_policy

TENANT = "tenant-1"
PROJECT = "project-1"
REVISION = 30
NOW = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)
AS_OF = date(2026, 12, 16)

POLICY_BODY = {
    "contract_version": "cubi-bid-comparison-policy.v1",
    "policy_id": "bid-policy-structural-01",
    "name_key": "procurement.policy.structural",
    "status": "approved",
    "criteria": [
        {"criterion_id": "c-price", "label_key": "crit.price", "kind": "price",
         "weight": "60", "direction": "lower"},
        {"criterion_id": "c-lead", "label_key": "crit.lead", "kind": "lead_time",
         "weight": "20", "direction": "lower"},
        {"criterion_id": "c-comp", "label_key": "crit.comp", "kind": "compliance",
         "weight": "15", "direction": "higher",
         "compliance_scores": {"compliant": "100", "partial": "50", "non_compliant": "0"}},
        {"criterion_id": "c-terms", "label_key": "crit.terms", "kind": "terms",
         "weight": "5", "direction": "higher", "required_terms_keys": ["terms-standard"]},
    ],
    "eligibility": {
        "accepted_quote_statuses": ["submitted", "under_review"],
        "require_evidence_reference": True,
        "exclude_expired": True,
        "max_lead_time_days": 120,
    },
    "expected_tax_basis": "exclusive",
    "unit_equivalences": [
        {"item_id": "item-2", "quoted_unit": "ton", "rfq_unit": "kg", "factor": "1000"}
    ],
    "approved_by": "procurement-lead",
    "approved_at": "2026-12-01T08:00:00+00:00",
    "source_reference": "doc-policy-1",
}


def scope(revision: int = REVISION) -> BackendScope:
    return BackendScope(TENANT, PROJECT, revision)


def audit() -> AuditMetadata:
    return AuditMetadata("user-1", NOW, NOW)


def evidence(name: str = "quote/1") -> tuple[EvidenceRef, ...]:
    return (EvidenceRef("doc-proc-1", "quotation", name, REVISION),)


def policy(**changes):
    body = dict(POLICY_BODY)
    for key, value in changes.items():
        body[key] = value
    return parse_policy(body)


def rfq(**overrides):
    body = dict(
        rfq_id="rfq-1",
        scope=scope(),
        status="issued",
        title_key="rfq.structural",
        requested_by="user-1",
        items=(
            ProcurementRFQItem("item-1", "desc.exc", Decimal("120"), "m3", ("A1",), {}),
            ProcurementRFQItem("item-2", "desc.conc", Decimal("40000"), "kg", ("A2",), {}),
        ),
        supplier_ids=("sup-a", "sup-b", "sup-c"),
        audit=audit(),
        due_at=datetime(2026, 12, 20, tzinfo=timezone.utc),
    )
    body.update(overrides)
    return ProcurementRFQ(**body)


def item_of(quote_id: str) -> tuple[ProcurementQuoteItem, ...]:
    if quote_id == "q-b":
        return (
            ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1200"), 90,
                                 ("A1",), {"tax_basis": "exclusive"}),
            # 40 ton against an RFQ line of 40000 kg: comparable only through the declared equivalence.
            ProcurementQuoteItem("item-2", "desc.conc", Decimal("40"), "ton", Decimal("2500"), 90,
                                 ("A2",), {"tax_basis": "exclusive"}),
        )
    if quote_id == "q-c":
        return (
            ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1400"), 45,
                                 ("A1",), {"tax_basis": "inclusive"}),
        )
    # Any other quote answers the whole package in the RFQ's own units. A test that introduces a new
    # supplier then differs only in the figure it is about, not in an unrelated scope defect.
    return (
        ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1500"), 30,
                             ("A1",), {"tax_basis": "exclusive"}),
        ProcurementQuoteItem("item-2", "desc.conc", Decimal("40000"), "kg", Decimal("3"), 30,
                             ("A2",), {"tax_basis": "exclusive"}),
    )


def quote(quote_id: str, supplier: str, currency: str = "USD", **overrides) -> ProcurementQuote:
    body = dict(
        quote_id=quote_id,
        scope=scope(),
        rfq_id="rfq-1",
        supplier_id=supplier,
        status="submitted",
        currency=currency,
        valid_until=date(2027, 1, 15),
        items=item_of(quote_id),
        audit=audit(),
        delivery_terms_key="terms-standard",
        payment_terms_key="pay-30",
        evidence_refs=evidence(f"{quote_id}/1"),
    )
    body.update(overrides)
    return ProcurementQuote(**body)


def comparison(entries, *, comparison_id: str = "cmp-1", audit_metadata: AuditMetadata | None = None):
    return ProcurementBidComparison(
        comparison_id=comparison_id,
        scope=scope(),
        rfq_id="rfq-1",
        status="draft",
        entries=tuple(
            ProcurementBidComparisonEntry(quote_id, supplier, status)
            for quote_id, supplier, status in entries
        ),
        audit=audit_metadata or audit(),
        evidence_refs=(EvidenceRef("doc-cmp-1", "comparison", "cmp/1", REVISION),),
    )


def evaluated(*, updated_at=NOW) -> tuple:
    return (
        comparison(
            (("q-a", "sup-a", "compliant"), ("q-b", "sup-b", "partial"),
             ("q-c", "sup-c", "not_evaluated")),
            audit_metadata=AuditMetadata("user-1", NOW, updated_at),
        ),
    )


def currencies() -> dict[str, AdminCurrency]:
    return {
        "USD": AdminCurrency(TENANT, PROJECT, "USD", "US Dollar", "$", Decimal("1.000000"), True,
                             revision=1),
        "IRR": AdminCurrency(TENANT, PROJECT, "IRR", "Iranian Rial", "R", Decimal("42.000000"), False,
                             revision=1),
    }


def run(quotes=None, **overrides):
    kwargs = dict(
        policy=policy(),
        currencies=currencies(),
        base_currency="USD",
        as_of=AS_OF,
        comparisons=evaluated(),
    )
    kwargs.update(overrides)
    if quotes is None:
        quotes = (quote("q-a", "sup-a"), quote("q-b", "sup-b", "IRR"), quote("q-c", "sup-c"))
    return compare_contractor_bids(rfq(), quotes, **kwargs)


def bid(report, quote_id: str):
    return next(row for row in report.bids if row.quote_id == quote_id)


def gaps_for(report, quote_id: str) -> set[str]:
    return {gap.code for gap in report.gaps if gap.quote_id == quote_id}


def rankable(report) -> list[str]:
    return [row.quote_id for row in report.bids if row.rankable]


# ---------------------------------------------------------------- the three-stage answer


def test_a_full_comparison_ranks_the_comparable_bids_and_excludes_the_rest() -> None:
    report = run()

    assert report.verdict == "RANKED_WITH_EXCLUSIONS"
    assert rankable(report) == ["q-a", "q-b"]
    assert [row["quote_id"] for row in report.ranking] == ["q-b", "q-a"]
    assert report.ranking[0]["weighted_score"] == "72.5000"
    assert report.ranking[1]["weighted_score"] == "40.0000"
    assert report.ranking_withheld_reason is None
    assert report.as_dict()["summary"] == {
        "quotes_read": 3,
        "eligible": 3,
        "comparable": 2,
        "rankable": 2,
        "verdict": "RANKED_WITH_EXCLUSIONS",
    }


def test_its_projection_carries_the_policy_the_ranking_was_computed_under() -> None:
    report = run()
    projected = report.as_dict()

    assert projected["verdict"] == "RANKED_WITH_EXCLUSIONS"
    assert projected["comparison_policy"]["digest"] == report.policy.digest()
    assert projected["comparison_policy"]["weight_total"] == "100"
    assert projected["as_of"] == "2026-12-16"
    assert projected["base_currency"] == "USD"
    assert [row["quote_id"] for row in projected["bids"]] == ["q-a", "q-b", "q-c"]
    assert projected["normalization"]["weights"][0]["criterion_id"] == "c-price"


# ---------------------------------------------------------------- money, rates and units


def test_a_foreign_quote_is_stated_in_the_project_base_currency_from_its_own_row() -> None:
    irr = currencies()["IRR"]
    report = run()
    foreign = bid(report, "q-b")

    assert foreign.quoted_total == "244000.00"
    assert Decimal(foreign.base_total) == irr.to_base(Decimal("244000"))
    assert foreign.base_total == "5809.5238"
    assert foreign.conversion == {
        "from_currency": "IRR",
        "to_currency": "USD",
        "applied": True,
        "rate": "42.0000",
        "rate_is_base": False,
        "currency_revision": 1,
        "currency_updated_at": foreign.conversion["currency_updated_at"],
        "method": foreign.conversion["method"],
    }


def test_the_base_currency_quote_states_its_total_untouched() -> None:
    local = bid(run(), "q-a")

    assert local.quoted_total == "300000.00"
    assert local.base_total == "300000.0000"
    assert local.conversion["applied"] is False
    assert local.as_dict()["totals"]["quoted_currency"] == "USD"


def test_a_declared_equivalence_makes_scope_comparable_without_touching_the_money() -> None:
    # 40 ton at 2500 per ton is 100000 of the quoted currency. Converting the quantity to 40000 kg and
    # multiplying by the per-ton price would have priced the line at 100,000,000.
    line = next(row for row in bid(run(), "q-b").lines if row.item_id == "item-2")

    assert line.quoted_quantity == "40"
    assert line.converted_quantity == "40000"
    assert line.rfq_quantity == "40000"
    assert line.equivalence_applied == "1000 kg per ton"
    assert line.line_total == "100000.00"
    assert bid(run(), "q-b").quoted_total == "244000.00"


def test_a_different_unit_without_a_declared_equivalence_is_incomparable() -> None:
    report = run(policy=policy(unit_equivalences=()))

    assert bid(report, "q-b").comparable is False
    assert "BID_LINE_UNIT_MISMATCH" in gaps_for(report, "q-b")
    # q-b leaves the ranking population, q-c was already out of scope, so one bid is left and a
    # relative criterion cannot be normalised against itself: the answer is withheld, not invented.
    assert [row.quote_id for row in report.bids if row.eligible and row.comparable] == ["q-a"]
    assert bid(report, "q-a").rankable is False
    assert report.verdict == "INCOMPARABLE"
    assert report.ranking == ()
    assert report.ranking_withheld_reason == "BID_RANKING_WITHHELD_NOTHING"


def test_a_quantity_that_does_not_match_the_rfq_line_is_a_conflict() -> None:
    short = quote(
        "q-d",
        "sup-d",
        items=(
            ProcurementQuoteItem("item-1", "desc.exc", Decimal("100"), "m3", Decimal("1500"), 30,
                                 (), {"tax_basis": "exclusive"}),
            ProcurementQuoteItem("item-2", "desc.conc", Decimal("40000"), "kg", Decimal("3"), 30,
                                 (), {"tax_basis": "exclusive"}),
        ),
    )
    report = run(quotes=(quote("q-a", "sup-a"), short))

    assert bid(report, "q-d").comparable is False
    assert "BID_LINE_QUANTITY_MISMATCH" in gaps_for(report, "q-d")


def test_a_line_the_rfq_never_asked_for_makes_the_totals_cover_different_scopes() -> None:
    padded = quote(
        "q-e",
        "sup-e",
        items=item_of("q-a")
        + (
            ProcurementQuoteItem("item-9", "desc.extra", Decimal("5"), "m3", Decimal("900"), 10,
                                 (), {"tax_basis": "exclusive"}),
        ),
    )
    report = run(quotes=(quote("q-a", "sup-a"), padded))
    extra = bid(report, "q-e")

    assert extra.comparable is False
    assert extra.quoted_total is None
    assert extra.base_total is None
    assert extra.coverage["extra"] == ["item-9"]
    assert "BID_LINE_EXTRA" in gaps_for(report, "q-e")


def test_an_unpriced_line_leaves_the_bid_without_a_total() -> None:
    unpriced = quote(
        "q-f",
        "sup-f",
        items=(
            ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1500"), 30,
                                 (), {"tax_basis": "exclusive"}),
            ProcurementQuoteItem("item-2", "desc.conc", Decimal("40000"), "kg", Decimal("0"), 30,
                                 (), {"tax_basis": "exclusive", "not_priced": True}),
        ),
    )
    report = run(quotes=(quote("q-a", "sup-a"), unpriced))
    row = bid(report, "q-f")

    assert row.coverage["unpriced_lines"] == 1
    assert row.quoted_total is None
    assert row.comparable is False
    assert "BID_LINE_UNPRICED" in gaps_for(report, "q-f")


# ---------------------------------------------------------------- a partial scope has no price


def test_a_bid_that_skips_a_line_reports_no_total_for_the_package() -> None:
    row = bid(run(), "q-c")

    assert row.coverage["missing"] == ["item-2"]
    assert row.quoted_total is None
    assert row.base_total is None
    assert row.rankable is False
    assert "BID_LINE_MISSING" in gaps_for(run(), "q-c")


def test_the_tax_basis_of_a_line_is_read_from_the_line_itself() -> None:
    report = run()
    row = bid(report, "q-c")

    assert "BID_TAX_BASIS_MISMATCH" in gaps_for(report, "q-c")
    assert row.comparable is False


def test_a_line_that_declares_no_tax_basis_is_missing_data_not_a_mismatch() -> None:
    silent = quote(
        "q-g",
        "sup-g",
        items=(
            ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1500"), 30, (), {}),
            ProcurementQuoteItem("item-2", "desc.conc", Decimal("40000"), "kg", Decimal("3"), 30, (), {}),
        ),
    )
    report = run(quotes=(quote("q-a", "sup-a"), silent), policy=policy(expected_tax_basis=None))

    assert bid(report, "q-a").comparable is True
    assert "BID_TAX_BASIS_MISMATCH" not in gaps_for(report, "q-a")

    with_basis = run(quotes=(quote("q-a", "sup-a"), silent))
    assert "BID_TAX_BASIS_UNDECLARED" in gaps_for(with_basis, "q-g")


# ---------------------------------------------------------------- eligibility gates


def test_a_status_the_policy_does_not_accept_keeps_the_bid_out_of_the_comparison() -> None:
    withdrawn = quote("q-h", "sup-h", status="withdrawn")
    report = run(quotes=(quote("q-a", "sup-a"), withdrawn))

    assert bid(report, "q-h").eligible is False
    assert bid(report, "q-h").rankable is False
    assert "BID_INELIGIBLE_STATUS" in gaps_for(report, "q-h")


def test_expiry_compares_the_calendar_day_the_buyer_holds_the_quote_on() -> None:
    # The record's declared type is a plain date, and a datetime that slips past the model's
    # isinstance check must not turn an hour of the day into an eligibility verdict.
    expiring_today = quote("q-i", "sup-i", valid_until=date(2026, 12, 16))
    expired_yesterday = quote("q-j", "sup-j", valid_until=date(2026, 12, 15))
    morning = quote("q-i2", "sup-i2", valid_until=datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc))
    last_minute = quote("q-j2", "sup-j2", valid_until=datetime(2026, 12, 15, 23, 59, tzinfo=timezone.utc))
    report = run(
        quotes=(quote("q-a", "sup-a"), expiring_today, expired_yesterday, morning, last_minute)
    )

    assert bid(report, "q-i").eligible is True
    assert bid(report, "q-j").eligible is False
    assert bid(report, "q-i2").eligible is True
    assert bid(report, "q-j2").eligible is False
    assert "BID_INELIGIBLE_EXPIRED" in gaps_for(report, "q-j")
    assert "BID_INELIGIBLE_EXPIRED" not in gaps_for(report, "q-i")
    expired_gap = next(
        gap for gap in report.gaps
        if gap.quote_id == "q-j2" and gap.code == "BID_INELIGIBLE_EXPIRED"
    )
    assert "quote valid_until 2026-12-15 precedes" in expired_gap.detail


def test_a_quote_without_an_evidence_reference_cannot_be_compared() -> None:
    # ``eligibility.require_evidence_reference`` is a policy statement the buyer approves, and the
    # engine honours it through the ``BID_INELIGIBLE_NO_EVIDENCE`` gap. Through the real register it is
    # defense-in-depth: ``SQLiteBackendP0Repository.save`` validates every record, and a quote with no
    # evidence reference fails that validation -- so the comparison's own digest refuses the row
    # before it can be ranked.
    undocumented = quote("q-k", "sup-k", evidence_refs=())

    with pytest.raises(ValueError) as refused:
        run(quotes=(quote("q-a", "sup-a"), undocumented))
    assert "at least one evidence reference" in str(refused.value)

    with pytest.raises(ValueError):
        source_digest(rfq(), (undocumented,), ())

    documented = quote("q-k", "sup-k")
    report = run(quotes=(quote("q-a", "sup-a"), documented))

    assert bid(report, "q-k").eligible is True
    assert "BID_INELIGIBLE_NO_EVIDENCE" not in gaps_for(report, "q-k")


def test_a_lead_time_ceiling_is_a_gate_and_never_a_weight() -> None:
    late = quote(
        "q-l",
        "sup-l",
        items=(
            ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1500"), 90,
                                 ("A1",), {"tax_basis": "exclusive"}),
            ProcurementQuoteItem("item-2", "desc.conc", Decimal("40000"), "kg", Decimal("3"), 75,
                                 ("A2",), {"tax_basis": "exclusive"}),
        ),
    )
    report = run(quotes=(quote("q-a", "sup-a"), late),
                 policy=parse_policy({**POLICY_BODY, "eligibility": {
                     **POLICY_BODY["eligibility"], "max_lead_time_days": 60}}))

    # The worst line is what the ceiling is measured against, and it is still reported: the bid is
    # excluded for a figure the buyer can read, not for an unexplained reason.
    assert bid(report, "q-l").lead_time_days_max == 90
    assert bid(report, "q-l").eligible is False
    assert "BID_INELIGIBLE_LEAD_TIME_CEILING" in gaps_for(report, "q-l")
    # The ceiling is not a criterion: the weights the answer publishes are still the approved four.
    assert [row["criterion_id"] for row in report.normalization["weights"]] == [
        "c-price", "c-lead", "c-comp", "c-terms",
    ]


def test_the_lead_time_measure_needs_every_line_to_declare_one() -> None:
    half = quote(
        "q-m",
        "sup-m",
        items=(
            ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1500"), 30,
                                 (), {"tax_basis": "exclusive"}),
            ProcurementQuoteItem("item-2", "desc.conc", Decimal("40000"), "kg", Decimal("3"), None,
                                 (), {"tax_basis": "exclusive"}),
        ),
    )
    report = run(quotes=(quote("q-a", "sup-a"), half))

    assert bid(report, "q-m").lead_time_days_max is None
    assert "BID_LEAD_TIME_UNDECLARED" in gaps_for(report, "q-m")
    assert bid(report, "q-m").rankable is False


# ---------------------------------------------------------------- scoring rules


def test_an_unmeasured_criterion_is_never_scored_zero() -> None:
    # The buyer has not evaluated q-b's compliance. Scoring it 0 would rank a bid on a figure the
    # deployment never stored; leaving it unmeasured takes it out of the ranking instead.
    unjudged = (
        comparison((("q-a", "sup-a", "compliant"), ("q-b", "sup-b", "not_evaluated"))),
    )
    report = run(comparisons=unjudged)

    row = bid(report, "q-b")
    criterion = next(c for c in row.measurements if c.criterion_id == "c-comp")
    assert criterion.measured is False
    assert criterion.score is None
    assert criterion.reason == "BID_COMPLIANCE_NOT_EVALUATED"
    assert row.rankable is False
    assert row.excluded_for[0].code == "BID_RANKING_WITHHELD_UNMEASURED"
    assert report.ranking_withheld_reason == "BID_RANKING_WITHHELD_INSUFFICIENT"
    assert report.ranking == ()


def test_a_criterion_with_no_stored_comparisons_at_all_measures_nothing() -> None:
    report = run(comparisons=())

    assert all(row.compliance_status is None for row in report.bids)
    assert rankable(report) == []
    assert "BID_COMPLIANCE_NOT_EVALUATED" in gaps_for(report, "q-a")
    assert report.verdict == "INCOMPARABLE"


def test_direction_decides_which_way_a_spread_scores() -> None:
    report = run()
    cheap = bid(report, "q-b")
    dear = bid(report, "q-a")

    assert next(c for c in cheap.measurements if c.kind == "price").value == "5809.5238"
    assert next(c for c in cheap.measurements if c.kind == "price").score == Decimal("100.0000")
    assert next(c for c in dear.measurements if c.kind == "price").score == Decimal("0.0000")
    # Lead time runs the other way: the 90-day bid is last on it even though it is cheapest.
    assert next(c for c in cheap.measurements if c.kind == "lead_time").score == Decimal("0.0000")
    assert next(c for c in dear.measurements if c.kind == "lead_time").score == Decimal("100.0000")


def test_a_criterion_every_bid_is_identical_on_is_reported_as_a_tie() -> None:
    both = (quote("q-a", "sup-a"), quote("q-n", "sup-n"))
    report = run(
        quotes=both,
        comparisons=(comparison((("q-a", "sup-a", "compliant"), ("q-n", "sup-n", "compliant"))),),
    )

    for row in report.bids:
        terms = next(c for c in row.measurements if c.kind == "terms")
        assert terms.score == Decimal("100")
        assert terms.reason == "BID_CRITERION_TIED"
    assert {row["weighted_score"] for row in report.ranking} == {"100.0000"}
    assert all(row["tied"] is True for row in report.ranking)
    assert [row["position"] for row in report.ranking] == [1, 1]


def test_a_relative_criterion_needs_a_population_to_be_relative_to() -> None:
    report = run(quotes=(quote("q-a", "sup-a"),))

    lone = bid(report, "q-a")
    assert lone.rankable is False
    assert {c.reason for c in lone.measurements if not c.measured} == {
        "BID_CRITERION_POPULATION_TOO_SMALL"
    }
    # Compliance is absolute, so it is measured even alone; the three relative criteria are not.
    assert next(c for c in lone.measurements if c.kind == "compliance").measured is True
    assert report.ranking_withheld_reason == "BID_RANKING_WITHHELD_NOTHING"
    assert report.verdict == "INCOMPARABLE"


def test_an_excluded_bid_cannot_abstain_the_bids_that_are_comparable() -> None:
    # q-c prices one line of two. Normalising across all three quotes would put the valid pair in a
    # population that contains a bid the scope already excluded; the ranking runs over the two that
    # are actually comparable and reports q-c beside them.
    report = run()

    assert [c.measured for c in bid(report, "q-a").measurements] == [True, True, True, True]
    assert bid(report, "q-c").rankable is False
    assert len(report.ranking) == 2


def test_terms_are_read_as_the_keys_the_quote_declares_not_the_fields_it_uses() -> None:
    row = bid(run(), "q-a")

    assert row.terms["declared"] == {"payment_terms_key": "pay-30", "delivery_terms_key": "terms-standard"}
    assert row.terms["declared_term_keys"] == ["pay-30", "terms-standard"]
    assert row.terms["required_by_policy"] == ["terms-standard"]
    assert row.terms["undeclared"] == []

    missing = quote("q-o", "sup-o", delivery_terms_key=None)
    report = run(quotes=(quote("q-a", "sup-a"), missing))
    assert bid(report, "q-o").terms["undeclared"] == ["terms-standard"]
    assert next(c for c in bid(report, "q-o").measurements if c.kind == "terms").score == Decimal("0")


def test_the_compliance_verdict_comes_from_the_newest_stored_comparison() -> None:
    earlier = comparison(
        (("q-a", "sup-a", "non_compliant"), ("q-b", "sup-b", "non_compliant")),
        comparison_id="cmp-0",
        audit_metadata=AuditMetadata(
            "user-1",
            datetime(2026, 12, 1, tzinfo=timezone.utc),
            datetime(2026, 12, 1, tzinfo=timezone.utc),
        ),
    )
    later = comparison(
        (("q-a", "sup-a", "compliant"), ("q-b", "sup-b", "partial")),
        comparison_id="cmp-1",
        audit_metadata=AuditMetadata(
            "user-1",
            datetime(2026, 12, 1, tzinfo=timezone.utc),
            datetime(2026, 12, 15, tzinfo=timezone.utc),
        ),
    )
    report = run(comparisons=(earlier, later))

    # The evaluator re-judged the same quotes; the ranking reads the re-judgement, and both records
    # are still counted as sources the answer is traceable to.
    assert bid(report, "q-a").compliance_status == "compliant"
    assert bid(report, "q-b").compliance_status == "partial"
    assert report.checked["stored_comparisons_read"] == 2

    reversed_order = run(comparisons=(later, earlier))
    assert bid(reversed_order, "q-a").compliance_status == "compliant"


# ---------------------------------------------------------------- records that are not this RFQ's


def test_a_quote_belonging_to_another_rfq_is_never_compared_here() -> None:
    other = quote("q-x", "sup-x", rfq_id="rfq-2")
    report = run(quotes=(quote("q-a", "sup-a"), other))

    assert [row.quote_id for row in report.bids] == ["q-a"]
    assert "BID_QUOTE_RFQ_MISMATCH" in gaps_for(report, "q-x")
    assert report.checked == {
        "rfq_items": 2,
        "quotes_read": 2,
        "quotes_in_scope": 1,
        "criteria": 4,
        "stored_comparisons_read": 1,
    }


def test_two_quotes_from_one_supplier_are_a_conflict_the_buyer_has_to_resolve() -> None:
    twin = quote("q-a2", "sup-a")
    report = run(quotes=(quote("q-a", "sup-a"), twin, quote("q-b", "sup-b", "IRR")))

    assert "BID_DUPLICATE_SUPPLIER_QUOTE" in gaps_for(report, "q-a2")
    assert report.checked["quotes_in_scope"] == 3


def test_no_quotes_at_all_says_so_instead_of_ranking_an_empty_set() -> None:
    report = run(quotes=())

    assert report.verdict == "NO_QUOTES"
    assert report.ranking_withheld_reason == "BID_QUOTES_NOT_FOUND"
    assert report.bids == ()


def test_quotes_outside_every_rfq_leave_a_reason_that_names_the_scope() -> None:
    report = run(quotes=(quote("q-x", "sup-x", rfq_id="rfq-2"),))

    assert report.verdict == "NO_QUOTES"
    assert report.ranking_withheld_reason == "BID_QUOTES_ALL_OUT_OF_SCOPE"


def test_no_bid_may_be_eligible_and_the_verdict_says_that_too() -> None:
    report = run(
        quotes=(quote("q-a", "sup-a", status="accepted"), quote("q-b", "sup-b", "IRR", status="rejected")),
    )

    assert report.verdict == "NO_ELIGIBLE_BIDS"
    assert rankable(report) == []
    assert report.ranking_withheld_reason == "BID_RANKING_WITHHELD_NOTHING"


# ---------------------------------------------------------------- currencies


def test_a_currency_with_no_administration_row_makes_the_bid_incomparable() -> None:
    only_base = currencies()
    del only_base["IRR"]
    report = run(currencies=only_base)

    row = bid(report, "q-b")
    assert row.comparable is False
    assert row.quoted_total == "244000.00"
    assert row.base_total is None
    assert row.conversion["applied"] is False
    assert "BID_CURRENCY_NOT_CONFIGURED" in gaps_for(report, "q-b")
    # The quoted figures are still the supplier's own words; only the base-currency statement, and
    # therefore the ranking that needs it, is withheld.
    assert rankable(report) == []
    assert report.verdict == "INCOMPARABLE"


def test_a_rate_that_cannot_be_applied_is_refused_rather_than_inverted() -> None:
    broken = currencies()
    broken["IRR"] = AdminCurrency(TENANT, PROJECT, "IRR", "Iranian Rial", "R", Decimal("0"), False,
                                  revision=2)
    report = run(currencies=broken)

    assert bid(report, "q-b").comparable is False
    assert "BID_CURRENCY_RATE_UNUSABLE" in gaps_for(report, "q-b")


# ---------------------------------------------------------------- inputs and immutability


def test_a_comparison_date_is_a_day_the_engine_owns_not_text_it_parses() -> None:
    # The tool layer turns the payload's ISO text into a date (ai_action_bid_tools._as_of); the engine
    # takes the day itself, and an instant is reduced to its calendar day because expiry is compared
    # per day. Nothing here guesses at a format.
    assert run(as_of=AS_OF).as_of == "2026-12-16"
    assert run(as_of=datetime(2026, 12, 16, 23, 30, tzinfo=timezone.utc)).as_of == "2026-12-16"

    for bad in ("2026-12-16", "16/12/2026", "", None, 20261216):
        with pytest.raises(BidComparisonError) as excinfo:
            run(as_of=bad)
        assert excinfo.value.code == "BID_AS_OF_DATE_INVALID", bad


def test_records_that_are_not_the_expected_type_are_refused() -> None:
    with pytest.raises(BidComparisonError) as rfq_row:
        compare_contractor_bids(
            {"rfq_id": "rfq-1"}, (), policy=policy(), currencies=currencies(),
            base_currency="USD", as_of=AS_OF,
        )
    assert rfq_row.value.code == "BID_RFQ_RECORD_INVALID"

    with pytest.raises(BidComparisonError) as quote_row:
        compare_contractor_bids(
            rfq(), ({"quote_id": "q-a"},), policy=policy(), currencies=currencies(),
            base_currency="USD", as_of=AS_OF,
        )
    assert quote_row.value.code == "BID_QUOTE_RECORD_INVALID"

    # A stored comparison is a source too: it is digested and it answers the compliance criterion, so
    # the same refusal has to cover it rather than an AttributeError from inside the digest.
    with pytest.raises(BidComparisonError) as comparison_row:
        compare_contractor_bids(
            rfq(), (quote("q-a", "sup-a"),), policy=policy(), currencies=currencies(),
            base_currency="USD", as_of=AS_OF, comparisons=({"comparison_id": "cmp-1"},),
        )
    assert comparison_row.value.code == "BID_COMPARISON_RECORD_INVALID"


def test_an_unapproved_policy_never_reaches_a_comparison() -> None:
    with pytest.raises(Exception) as excinfo:
        policy(status="draft")
    assert getattr(excinfo.value, "code", None) == "BID_POLICY_NOT_APPROVED"


def test_the_comparison_changes_nothing_it_read() -> None:
    quotes = (quote("q-a", "sup-a"), quote("q-b", "sup-b", "IRR"), quote("q-c", "sup-c"))
    comparisons = evaluated()
    before = source_digest(rfq(), quotes, comparisons)

    report = run(quotes=quotes, comparisons=comparisons)

    assert report.source_immutability["source_digest_before"] == before
    assert report.source_immutability["unchanged"] is True
    assert report.rankable_count == 2


def test_the_digest_moves_when_a_quoted_figure_moves() -> None:
    original = (quote("q-a", "sup-a"),)
    repriced = (
        quote(
            "q-a",
            "sup-a",
            items=(
                ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("999"), 30,
                                     (), {"tax_basis": "exclusive"}),
                ProcurementQuoteItem("item-2", "desc.conc", Decimal("40000"), "kg", Decimal("3"), 30,
                                     (), {"tax_basis": "exclusive"}),
            ),
        ),
    )

    assert source_digest(rfq(), original, ()) != source_digest(rfq(), repriced, ())
