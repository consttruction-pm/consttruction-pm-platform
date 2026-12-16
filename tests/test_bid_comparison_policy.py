"""Tests for the bid-comparison policy document — roadmap Stage 4 (``compare_contractor_bids``).

``docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:45`` makes the comparison run under
*"approved criteria, eligibility rules and weights"* that the buyer owns. Two consequences drive
this suite.

The first is that nothing here may be invented. The deployment has no policy table, so the document
lives as tenant data on the RFQ's opaque ``attributes``; this module's job is to refuse a body that
cannot be ranked with, naming the reason, rather than to fill a gap with a default. A missing weight
sum, a draft status, a float that silently rounds, or a compliance map that scores the unknown state
all become refusals.

The second is that the projection used for the digest is the same projection a reader stores. A
policy written by ``as_dict()`` must parse back to an identical document; otherwise the "policy
digest" a bid answer cites would describe a document nobody could load. ``test_as_dict_output_*``
pins that, and it is the reason ``weight_total`` and ``measured_from`` are accepted when they agree
and refused when they do not.
"""

from __future__ import annotations

import copy
from decimal import Decimal

import pytest

from construction_pm.bid_comparison_policy import (
    COMPLIANCE_STATUSES,
    CRITERION_KINDS,
    CRITERION_MEASUREMENT_SOURCE,
    MAX_CRITERIA,
    POLICY_ATTRIBUTE_KEY,
    POLICY_CONTRACT_VERSION,
    QUOTE_STATUSES,
    BidComparisonPolicy,
    BidCriterion,
    BidEligibility,
    BidPolicyError,
    UnitEquivalence,
    parse_policy,
    policy_differences,
    policy_from_attributes,
)


def base_body() -> dict:
    """A policy a real buyer would approve: four weighted criteria totalling 100."""

    return {
        "contract_version": POLICY_CONTRACT_VERSION,
        "policy_id": "bid-policy-structural-01",
        "name_key": "procurement.policy.structural",
        "status": "approved",
        "criteria": [
            {
                "criterion_id": "c-price",
                "label_key": "crit.price",
                "kind": "price",
                "weight": "60",
                "direction": "lower",
            },
            {
                "criterion_id": "c-lead",
                "label_key": "crit.lead",
                "kind": "lead_time",
                "weight": "20",
                "direction": "lower",
            },
            {
                "criterion_id": "c-comp",
                "label_key": "crit.comp",
                "kind": "compliance",
                "weight": "15",
                "direction": "higher",
                "compliance_scores": {
                    "compliant": "100",
                    "partial": "50",
                    "non_compliant": "0",
                },
            },
            {
                "criterion_id": "c-terms",
                "label_key": "crit.terms",
                "kind": "terms",
                "weight": "5",
                "direction": "higher",
                "required_terms_keys": ["terms-standard"],
            },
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


def parse(**changes):
    body = base_body()
    for path, value in changes.items():
        cursor = body
        keys = path.split("__")
        for key in keys[:-1]:
            cursor = cursor[int(key)] if key.isdigit() else cursor[key]
        cursor[keys[-1]] = value
    return parse_policy(body)


def code_for(body, **kwargs):
    with pytest.raises(BidPolicyError) as excinfo:
        parse_policy(body, **kwargs)
    return excinfo.value.code


# ---------------------------------------------------------------- happy path and its shape


def test_a_weighted_document_parses_into_rankable_criteria() -> None:
    policy = parse_policy(base_body())

    assert policy.is_approved
    assert policy.weight_total == Decimal("100")
    assert [criterion.kind for criterion in policy.criteria] == list(CRITERION_KINDS)
    assert policy.criteria_of_kind("compliance")[0].compliance_scores == {
        "compliant": Decimal("100"),
        "partial": Decimal("50"),
        "non_compliant": Decimal("0"),
    }
    assert policy.eligibility.accepted_quote_statuses == ("submitted", "under_review")
    assert policy.unit_equivalences[0].factor == Decimal("1000")


def test_as_dict_output_reparses_to_the_same_document() -> None:
    # The digest the answer cites is taken over as_dict(); a stored document that will not load back
    # would make that digest describe something no reader can reproduce.
    policy = parse_policy(base_body())
    stored = policy.as_dict()

    assert parse_policy(stored) == policy
    assert parse_policy(stored).digest() == policy.digest()


def test_digest_is_stable_and_changes_only_with_the_field_that_changed() -> None:
    policy = parse_policy(base_body())
    same_weight = parse_policy(base_body())
    heavier = base_body()
    heavier["criteria"][0]["weight"] = "55"
    heavier["criteria"][1]["weight"] = "25"

    assert policy.digest() == same_weight.digest()
    assert policy.digest() != parse_policy(heavier).digest()


def test_differences_names_a_reweighted_document() -> None:
    first = parse_policy(base_body())
    heavier = base_body()
    heavier["criteria"][0]["weight"] = "55"
    heavier["criteria"][1]["weight"] = "25"
    second = parse_policy(heavier)

    assert policy_differences(first, first)["same_digest"] is True
    assert policy_differences(first, first)["changed_fields"] == []
    apart = policy_differences(first, second)
    assert apart["same_digest"] is False
    assert apart["changed_fields"] == ["criteria"]


def test_declared_derived_fields_are_accepted_when_they_agree() -> None:
    body = base_body()
    projected = parse_policy(body).as_dict()
    assert body["criteria"][0]["weight"] == projected["criteria"][0]["weight"]

    assert parse_policy(projected).weight_total == Decimal("100")


# ---------------------------------------------------------------- the weight contract


def test_weights_must_total_exactly_one_hundred() -> None:
    short = base_body()
    short["criteria"][0]["weight"] = "59"
    assert code_for(short) == "BID_POLICY_WEIGHTS_INVALID"

    over = base_body()
    over["criteria"][0]["weight"] = "61"
    assert code_for(over) == "BID_POLICY_WEIGHTS_INVALID"


def test_a_float_weight_is_refused_rather_than_rounded() -> None:
    # 33.3 as a float cannot be represented exactly; a ranking built on a quietly-rounded
    # weight would disagree with the document the buyer approved.
    body = base_body()
    body["criteria"][0]["weight"] = 60.0
    assert code_for(body) == "BID_POLICY_WEIGHT_INVALID"

    assert parse_policy(base_body()).criteria[0].weight == Decimal("60")


def test_a_weight_must_be_positive_and_within_the_total() -> None:
    zero = base_body()
    zero["criteria"][0]["weight"] = "0"
    zero["criteria"][1]["weight"] = "60"
    assert code_for(zero) == "BID_POLICY_WEIGHT_NON_POSITIVE"

    over = base_body()
    over["criteria"][0]["weight"] = "101"
    over["criteria"][1]["weight"] = "-1"
    assert code_for(over) in {"BID_POLICY_WEIGHT_NON_POSITIVE", "BID_POLICY_WEIGHTS_INVALID"}


def test_a_declared_weight_total_that_disagrees_is_a_conflict_not_a_default() -> None:
    body = base_body()
    body["weight_total"] = "90"
    assert code_for(body) == "BID_POLICY_WEIGHT_TOTAL_CONFLICT"

    agreed = base_body()
    agreed["weight_total"] = "100"
    assert parse_policy(agreed).weight_total == Decimal("100")


# ---------------------------------------------------------------- criteria identity


def test_a_criterion_id_may_not_appear_twice() -> None:
    body = base_body()
    body["criteria"][1]["criterion_id"] = "c-price"
    assert code_for(body) == "BID_POLICY_CRITERION_DUPLICATE"


def test_an_unknown_criterion_field_is_refused_instead_of_ignored() -> None:
    body = base_body()
    body["criteria"][0]["tie_break"] = "lowest"
    assert code_for(body) == "BID_POLICY_CRITERION_FIELD_UNKNOWN"


def test_a_criterion_kind_outside_the_measurable_four_is_refused() -> None:
    body = base_body()
    body["criteria"][0]["kind"] = "relationship"
    assert code_for(body) == "BID_POLICY_CRITERION_KIND_INVALID"

    other = base_body()
    other["criteria"][0]["kind"] = "price"
    other["criteria"][0]["measured_from"] = CRITERION_MEASUREMENT_SOURCE["terms"]
    assert code_for(other) == "BID_POLICY_MEASURED_FROM_CONFLICT"


def test_a_direction_is_mandatory_because_it_decides_what_wins() -> None:
    body = base_body()
    body["criteria"][1]["direction"] = "faster"
    assert code_for(body) == "BID_POLICY_CRITERION_DIRECTION_INVALID"


def test_criteria_are_bounded_by_the_document_the_answer_prints() -> None:
    body = base_body()
    body["criteria"] = [
        {
            "criterion_id": f"c-{index}",
            "label_key": f"crit.{index}",
            "kind": "price",
            "weight": str(Decimal(100) / MAX_CRITERIA).rstrip("0").rstrip("."),
            "direction": "lower",
        }
        for index in range(MAX_CRITERIA + 1)
    ]
    assert code_for(body) == "BID_POLICY_CRITERIA_TOO_MANY"

    empty = base_body()
    empty["criteria"] = []
    assert code_for(empty) == "BID_POLICY_CRITERIA_EMPTY"


# ---------------------------------------------------------------- the compliance map


def test_a_compliance_criterion_without_a_map_cannot_be_scored() -> None:
    body = base_body()
    del body["criteria"][2]["compliance_scores"]
    assert code_for(body) == "BID_POLICY_COMPLIANCE_MAP_MISSING"


def test_the_map_may_not_score_the_unknown_state() -> None:
    # Giving "not_evaluated" a number is the guardrail read backwards: an unmeasured criterion has
    # to stay unmeasured, whatever the buyer's habit with status lists.
    body = base_body()
    body["criteria"][2]["compliance_scores"]["not_evaluated"] = "50"
    assert code_for(body) == "BID_POLICY_COMPLIANCE_MAP_SCORES_UNKNOWN"

    assert "not_evaluated" in COMPLIANCE_STATUSES


def test_the_map_only_accepts_statuses_the_record_contract_can_hold() -> None:
    body = base_body()
    body["criteria"][2]["compliance_scores"]["mostly_fine"] = "80"
    assert code_for(body) == "BID_POLICY_COMPLIANCE_MAP_INVALID"


def test_a_map_on_a_criterion_that_does_not_measure_compliance_is_refused() -> None:
    body = base_body()
    body["criteria"][0]["compliance_scores"] = {"compliant": "100"}
    assert code_for(body) == "BID_POLICY_COMPLIANCE_MAP_UNEXPECTED"


def test_a_map_score_outside_zero_to_one_hundred_is_refused() -> None:
    body = base_body()
    body["criteria"][2]["compliance_scores"]["partial"] = "140"
    assert code_for(body) == "BID_POLICY_COMPLIANCE_MAP_INVALID"


# ---------------------------------------------------------------- eligibility


def test_accepted_statuses_are_checked_against_the_quote_record_contract() -> None:
    body = base_body()
    body["eligibility"]["accepted_quote_statuses"] = ["submitted", "negotiating"]
    assert code_for(body) == "BID_POLICY_ELIGIBILITY_STATUS_INVALID"

    assert {"submitted", "under_review"} <= set(QUOTE_STATUSES)


def test_an_empty_accepted_status_list_would_compare_nothing() -> None:
    body = base_body()
    body["eligibility"]["accepted_quote_statuses"] = []
    assert code_for(body) == "BID_POLICY_ELIGIBILITY_STATUS_INVALID"

    with pytest.raises(BidPolicyError) as excinfo:
        BidEligibility(
            accepted_quote_statuses=(),
            require_evidence_reference=True,
            exclude_expired=True,
            max_lead_time_days=None,
        ).validate()
    assert excinfo.value.code == "BID_POLICY_ELIGIBILITY_STATUSES_EMPTY"


def test_a_lead_time_ceiling_is_an_integer_days_or_nothing() -> None:
    for value in ("120", 0, -5, True, 1.5):
        body = base_body()
        body["eligibility"]["max_lead_time_days"] = value
        assert code_for(body) == "BID_POLICY_ELIGIBILITY_LEAD_TIME_INVALID", value

    assert parse_policy(base_body()).eligibility.max_lead_time_days == 120


def test_eligibility_flags_are_flags() -> None:
    body = base_body()
    body["eligibility"]["exclude_expired"] = "yes"
    assert code_for(body) == "BID_POLICY_ELIGIBILITY_FLAG_INVALID"


def test_an_unknown_eligibility_field_is_refused() -> None:
    body = base_body()
    body["eligibility"]["allow_late"] = True
    assert code_for(body) == "BID_POLICY_ELIGIBILITY_FIELD_UNKNOWN"


# ---------------------------------------------------------------- approval and status


def test_only_an_approved_policy_may_rank_and_a_draft_says_so() -> None:
    body = base_body()
    body["status"] = "draft"
    body["approved_by"] = None
    body["approved_at"] = None
    assert code_for(body) == "BID_POLICY_NOT_APPROVED"

    # The policy-read tool still needs to show *why* a draft cannot rank, so it parses without
    # the approval requirement and reports the status itself.
    draft = parse_policy(body, require_approved=False)
    assert draft.is_approved is False
    assert draft.status == "draft"


def test_an_approved_document_without_an_approver_is_not_approved() -> None:
    body = base_body()
    body["approved_by"] = None
    body["approved_at"] = None
    assert code_for(body) == "BID_POLICY_APPROVAL_INCOMPLETE"


def test_approval_needs_both_halves_together() -> None:
    only_actor = base_body()
    only_actor["status"] = "superseded"
    only_actor["approved_at"] = None
    assert code_for(only_actor, require_approved=False) == "BID_POLICY_APPROVAL_INCOMPLETE"

    only_when = copy.deepcopy(only_actor)
    only_when["approved_by"] = "procurement-lead"
    only_when["approved_at"] = "2026-12-01T08:00:00+00:00"
    assert parse_policy(only_when, require_approved=False).status == "superseded"


def test_an_unparsable_approval_timestamp_is_refused() -> None:
    body = base_body()
    body["approved_at"] = "last tuesday"
    assert code_for(body) == "BID_POLICY_APPROVAL_AT_INVALID"


def test_an_unknown_status_is_refused_rather_than_treated_as_draft() -> None:
    body = base_body()
    body["status"] = "in_review"
    assert code_for(body) == "BID_POLICY_STATUS_INVALID"


# ---------------------------------------------------------------- the document envelope


def test_an_unknown_contract_version_is_a_refusal_not_a_default() -> None:
    body = base_body()
    body["contract_version"] = "cubi-bid-comparison-policy.v2"
    assert code_for(body) == "BID_POLICY_VERSION_UNSUPPORTED"

    missing = base_body()
    del missing["contract_version"]
    assert code_for(missing) == "BID_POLICY_VERSION_MISSING"


def test_an_unknown_top_level_field_is_refused() -> None:
    body = base_body()
    body["tie_break"] = "price"
    assert code_for(body) == "BID_POLICY_FIELD_UNKNOWN"


def test_a_payload_that_is_not_a_document_is_refused() -> None:
    assert code_for(["criteria"]) == "BID_POLICY_PAYLOAD_INVALID"
    assert code_for(None) == "BID_POLICY_PAYLOAD_INVALID"


def test_a_tax_basis_outside_the_record_vocabulary_is_refused() -> None:
    body = base_body()
    body["expected_tax_basis"] = "vat_included"
    assert code_for(body) == "BID_POLICY_TAX_BASIS_INVALID"

    absent = base_body()
    absent["expected_tax_basis"] = None
    assert parse_policy(absent).expected_tax_basis is None


def test_a_policy_id_that_is_blank_or_overlong_is_refused() -> None:
    for value in ("", "   ", "p" * 65):
        body = base_body()
        body["policy_id"] = value
        assert code_for(body) == "BID_POLICY_ID_INVALID", value


# ---------------------------------------------------------------- unit equivalences


def test_an_equivalence_must_actually_convert_something() -> None:
    body = base_body()
    body["unit_equivalences"][0]["rfq_unit"] = "ton"
    assert code_for(body) == "BID_POLICY_UNIT_EQUIVALENCE_IS_IDENTITY"


def test_a_factor_must_be_positive_and_exact() -> None:
    for value in ("0", "-1000", 1000.5):
        body = base_body()
        body["unit_equivalences"][0]["factor"] = value
        assert code_for(body) in {
            "BID_POLICY_UNIT_FACTOR_INVALID",
            "BID_POLICY_UNIT_EQUIVALENCE_IS_IDENTITY",
        }, value


def test_the_same_line_and_quoted_unit_may_not_be_declared_twice() -> None:
    body = base_body()
    body["unit_equivalences"].append(
        {"item_id": "item-2", "quoted_unit": "ton", "rfq_unit": "kg", "factor": "1000"}
    )
    assert code_for(body) == "BID_POLICY_UNIT_EQUIVALENCE_DUPLICATE"


def test_an_equivalence_naming_no_line_is_refused() -> None:
    body = base_body()
    body["unit_equivalences"][0]["item_id"] = ""
    assert code_for(body) == "BID_POLICY_UNIT_ITEM_ID_INVALID"


def test_an_equivalence_list_that_is_not_a_list_is_refused() -> None:
    body = base_body()
    body["unit_equivalences"] = {"item-2": "ton"}
    assert code_for(body) == "BID_POLICY_UNIT_EQUIVALENCE_INVALID"


def test_equivalences_keep_the_order_the_document_declares_them_in() -> None:
    # Lookup is by line and quoted unit, so the order carries no meaning for a ranking; it does
    # carry meaning for the digest, which is taken over the stored document as approved.
    body = base_body()
    body["unit_equivalences"] = [
        {"item_id": "item-9", "quoted_unit": "bag", "rfq_unit": "kg", "factor": "25"},
        {"item_id": "item-2", "quoted_unit": "ton", "rfq_unit": "kg", "factor": "1000"},
    ]
    policy = parse_policy(body)

    assert [equivalence.item_id for equivalence in policy.unit_equivalences] == [
        "item-9",
        "item-2",
    ]
    assert policy.digest() == parse_policy(policy.as_dict()).digest()


# ---------------------------------------------------------------- reading it off the RFQ


def test_the_policy_is_read_from_the_attribute_the_procurement_boundary_carries() -> None:
    attributes = {POLICY_ATTRIBUTE_KEY: parse_policy(base_body()).as_dict(), "other": "kept"}

    policy = policy_from_attributes(attributes)

    assert policy.policy_id == "bid-policy-structural-01"
    assert policy == parse_policy(base_body())


def test_an_rfq_without_a_policy_names_the_gap_instead_of_ranking_anyway() -> None:
    with pytest.raises(BidPolicyError) as excinfo:
        policy_from_attributes({"note": "no policy attached"})
    assert excinfo.value.code == "BID_POLICY_ABSENT"

    with pytest.raises(BidPolicyError) as not_a_mapping:
        policy_from_attributes(["bid_comparison_policy"])
    assert not_a_mapping.value.code == "BID_POLICY_RFQ_ATTRIBUTES_INVALID"

    with pytest.raises(BidPolicyError) as broken:
        policy_from_attributes({POLICY_ATTRIBUTE_KEY: {"policy_id": "x"}})
    assert broken.value.code == "BID_POLICY_VERSION_MISSING"


# ---------------------------------------------------------------- constructed documents


def test_constructing_a_document_directly_cannot_bypass_the_contract() -> None:
    criterion = BidCriterion(
        criterion_id="c-price",
        label_key="crit.price",
        kind="price",
        weight=Decimal("60"),
        direction="lower",
    )
    incomplete = BidComparisonPolicy(
        policy_id="p",
        contract_version=POLICY_CONTRACT_VERSION,
        name_key="k",
        status="approved",
        criteria=(criterion,),
        eligibility=BidEligibility(
            accepted_quote_statuses=("submitted",),
            require_evidence_reference=True,
            exclude_expired=True,
            max_lead_time_days=None,
        ),
        expected_tax_basis=None,
        unit_equivalences=(),
        approved_by="buyer",
        approved_at="2026-12-01T08:00:00+00:00",
        source_reference=None,
    )

    with pytest.raises(BidPolicyError) as weights:
        incomplete.validate()
    assert weights.value.code == "BID_POLICY_WEIGHTS_INVALID"

    with pytest.raises(BidPolicyError) as projection:
        incomplete.as_dict()
    assert projection.value.code == "BID_POLICY_WEIGHTS_INVALID"

    with pytest.raises(BidPolicyError) as kind:
        BidCriterion(
            criterion_id="c",
            label_key="k",
            kind="quality",
            weight=Decimal("100"),
            direction="higher",
        ).validate()
    assert kind.value.code == "BID_POLICY_CRITERION_KIND_INVALID"

    with pytest.raises(BidPolicyError) as identity:
        UnitEquivalence(
            item_id="i", quoted_unit="kg", rfq_unit="kg", factor=Decimal("1")
        ).validate()
    assert identity.value.code == "BID_POLICY_UNIT_EQUIVALENCE_IS_IDENTITY"


def test_a_mutated_body_leaves_the_parsed_document_untouched() -> None:
    # The answer reports the policy from the parsed document; a caller editing its own dict
    # afterwards must not be able to change what the ranking was computed under.
    body = base_body()
    policy = parse_policy(body)
    body["criteria"][0]["weight"] = "1"

    assert policy.criteria[0].weight == Decimal("60")
    assert policy.weight_total == Decimal("100")
