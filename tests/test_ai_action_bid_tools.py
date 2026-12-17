"""Tests for the three procurement capabilities behind ``compare_contractor_bids``.

The engine and the policy contract have their own suites (``test_bid_comparison.py``,
``test_bid_comparison_policy.py``). This file covers only what the tools layer is responsible for,
which is the part a unit test of the engine cannot see:

* the answer comes from the deployment's own registers -- an RFQ issued through the P0 store and a
  rate saved through the Administration surface -- and never from a copy the tools keep;
* the grant the Gateway checked is the grant the services are handed, so a surface composed from a
  second policy refuses rather than answering with a half-visible register;
* ``writes: "none"`` is measurable: the register has the same rows and the same revisions afterwards;
* ``read_back`` is a second read of the store, not a second hashing of the objects already in hand --
  so the guard is proved capable of going red before it is trusted for going green.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.administration_application import AdministrationApplicationService
from construction_pm.administration_persistence import (
    AdminCurrency,
    SQLiteAdministrationStore,
)
from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_bid_tools import (
    BID_CONTRACT_VERSION,
    BID_TOOL_NAMES,
    COMPARISON_RECORD_TYPE,
    MAX_QUOTES_LISTED,
    QUOTE_RECORD_TYPE,
    RFQ_RECORD_TYPE,
    BidToolDependencies,
    build_bid_compare_tool,
    build_bid_dependencies,
    build_bid_policy_read_tool,
    build_bid_read_tool,
    build_bid_tools,
)
from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.ai_gateway import CapabilityRegistry
from construction_pm.application.authorization import (
    AuthorizationContext,
    RoleBasedAuthorizationPolicy,
    default_project_policy,
)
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
from construction_pm.backend_p0.persistence import SQLiteBackendP0Repository
from construction_pm.backend_p0.repository import StoredRecord
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.bid_comparison import (
    COMPARISON_CONTRACT_VERSION,
    source_digest,
)
from construction_pm.bid_comparison_policy import (
    CRITERION_MEASUREMENT_SOURCE,
    POLICY_ATTRIBUTE_KEY,
    parse_policy,
)
from construction_pm.qoder_capability_registration import (
    canonical_permission_for,
    register_tools_as_capabilities,
)

TENANT = "T-BID"
PROJECT = "P-BID"
REVISION = 30
NOW = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)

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


def _scope(revision: int = REVISION) -> BackendScope:
    return BackendScope(TENANT, PROJECT, revision)


def _audit() -> AuditMetadata:
    return AuditMetadata("u-proc", NOW, NOW)


def _items(quote_id: str) -> tuple[ProcurementQuoteItem, ...]:
    if quote_id == "q-b":
        return (
            ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1200"), 90,
                                 ("A1",), {"tax_basis": "exclusive"}),
            ProcurementQuoteItem("item-2", "desc.conc", Decimal("40"), "ton", Decimal("2500"), 90,
                                 ("A2",), {"tax_basis": "exclusive"}),
        )
    if quote_id == "q-c":
        return (
            ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1400"), 45,
                                 ("A1",), {"tax_basis": "inclusive"}),
        )
    return (
        ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1500"), 30,
                             ("A1",), {"tax_basis": "exclusive"}),
        ProcurementQuoteItem("item-2", "desc.conc", Decimal("40000"), "kg", Decimal("3"), 30,
                             ("A2",), {"tax_basis": "exclusive"}),
    )


def _rfq(**overrides) -> ProcurementRFQ:
    body = dict(
        rfq_id="rfq-1",
        scope=_scope(),
        status="issued",
        title_key="rfq.structural",
        requested_by="u-proc",
        items=(
            ProcurementRFQItem("item-1", "desc.exc", Decimal("120"), "m3", ("A1",), {}),
            ProcurementRFQItem("item-2", "desc.conc", Decimal("40000"), "kg", ("A2",), {}),
        ),
        supplier_ids=("sup-a", "sup-b", "sup-c"),
        audit=_audit(),
        due_at=datetime(2026, 12, 20, tzinfo=timezone.utc),
        attributes={POLICY_ATTRIBUTE_KEY: parse_policy(POLICY_BODY).as_dict()},
    )
    body.update(overrides)
    return ProcurementRFQ(**body)


def _quote(quote_id: str, supplier: str, currency: str = "USD", **overrides) -> ProcurementQuote:
    body = dict(
        quote_id=quote_id,
        scope=_scope(),
        rfq_id="rfq-1",
        supplier_id=supplier,
        status="submitted",
        currency=currency,
        valid_until=date(2027, 1, 15),
        items=_items(quote_id),
        audit=_audit(),
        delivery_terms_key="terms-standard",
        payment_terms_key="pay-30",
        evidence_refs=(EvidenceRef("doc-proc-1", "quotation", f"{quote_id}/1", REVISION),),
    )
    body.update(overrides)
    return ProcurementQuote(**body)


def _comparisons() -> tuple[ProcurementBidComparison, ...]:
    return (
        ProcurementBidComparison(
            comparison_id="cmp-1",
            scope=_scope(),
            rfq_id="rfq-1",
            status="draft",
            entries=(
                ProcurementBidComparisonEntry("q-a", "sup-a", "compliant"),
                ProcurementBidComparisonEntry("q-b", "sup-b", "partial"),
                ProcurementBidComparisonEntry("q-c", "sup-c", "not_evaluated"),
            ),
            audit=_audit(),
            evidence_refs=(EvidenceRef("doc-cmp-1", "comparison", "cmp/1", REVISION),),
        ),
    )


def _admin_context(account_type: str = "") -> AuthorizationContext:
    return AuthorizationContext(
        TENANT, PROJECT, "u-admin", frozenset({"project_admin"}), account_type=account_type
    )


class _Fixture:
    """One deployment: one connection, one P0 register, one administration surface."""

    def __init__(self, *, with_irr: bool = True, policy_body=POLICY_BODY, revision: int = REVISION,
                 quotes=None, comparisons=None, rfq=None) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.transaction_manager = SQLiteTransactionManager(self.conn)
        self.administration_store = SQLiteAdministrationStore(self.conn)
        self.administration_store.initialize()
        self.repository = SQLiteBackendP0Repository(self.conn)
        self.administration = AdministrationApplicationService(
            store=self.administration_store,
            authorization_policy=default_project_policy(),
            transaction_manager=self.transaction_manager,
        )
        if with_irr:
            self.administration.create_currency(
                AdminCurrency(TENANT, PROJECT, "IRR", "Iranian Rial", "R", Decimal("42.000000"),
                              False, revision=1),
                idempotency_key="cur-irr",
                context=_admin_context(),
                actor_id="u-admin",
                occurred_at=NOW,
            )
        self.rfq = rfq or _rfq(
            scope=_scope(revision),
            attributes={POLICY_ATTRIBUTE_KEY: parse_policy(policy_body, require_approved=False).as_dict()}
            if policy_body is not None
            else {},
        )
        self.repository.save(self.rfq)
        for quote in quotes if quotes is not None else (
            _quote("q-a", "sup-a"),
            _quote("q-b", "sup-b", "IRR"),
            _quote("q-c", "sup-c"),
        ):
            self.repository.save(quote)
        for comparison in comparisons if comparisons is not None else _comparisons():
            self.repository.save(comparison)
        self.conn.commit()
        self.dependencies = build_bid_dependencies(
            repository=self.repository,
            administration=self.administration,
            authorization_policy=default_project_policy(),
            clock=lambda: NOW,
        )
        self.tools = {
            tool.tool_name: tool
            for tool in build_bid_tools(
                dependencies=self.dependencies,
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(self.conn),
                transaction_manager=self.transaction_manager,
            )
        }

    def retools(self, dependencies: BidToolDependencies | None = None) -> dict[str, object]:
        return {
            tool.tool_name: tool
            for tool in build_bid_tools(
                dependencies=dependencies or self.dependencies,
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(self.conn),
                transaction_manager=self.transaction_manager,
            )
        }

    def row_counts(self) -> dict[str, int]:
        return {
            table: int(self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            for table in (
                "backend_p0_records",
                "project_administration_currency",
                "project_administration_preferences",
            )
        }


def _context(
    roles=frozenset({"project_admin"}),
    *,
    tenant_id: str = TENANT,
    project_id: str = PROJECT,
    subject_id: str = "u-owner",
    revision: str = str(REVISION),
    account_type: str = "",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=tenant_id,
        project_id=project_id,
        subject_id=subject_id,
        project_revision_id=revision,
        roles=roles,
        account_type=account_type,
    )


def _proposal(tool, context: AIActionRuntimeContext, **changes) -> AIActionProposal:
    values = dict(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-1",
        tool_name=tool.tool_name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=context.subject_id,
        project_revision_id=context.project_revision_id,
        resource_domain=tool.resource_domain,
    )
    values.update(changes)
    proposal = AIActionProposal(**values)
    proposal.validate()
    return proposal


def _answer(tools, name, payload, context=None, key="idem-1"):
    tool = tools[name]
    context = context or _context()
    validated = dict(tool.validate_payload(payload))
    tool.validate_scope(validated, context)
    return dict(tool.execute(validated, _proposal(tool, context), key, context))


def _refuse(tools, name, payload, code, context=None, key="idem-1"):
    with pytest.raises(AIActionRuntimeError) as refused:
        _answer(tools, name, payload, context, key)
    assert str(refused.value) == code, str(refused.value)


class _DriftingRepository:
    """A register whose second read of the quotes differs from its first.

    The read-back guards are only worth reading if they can disagree with themselves. This is the
    planted change that proves it: nothing about the tools changes, only what the store answers.
    """

    def __init__(self, inner, *, repriced_to: str = "9999") -> None:
        self.inner = inner
        self.repriced_to = Decimal(repriced_to)
        self.quote_reads = 0

    def get(self, tenant_id, project_id, record_type, record_id):
        return self.inner.get(tenant_id, project_id, record_type, record_id)

    def save(self, record, expected_revision=None):
        return self.inner.save(record, expected_revision)

    def list_records(self, tenant_id, project_id, record_types=()):
        rows = tuple(self.inner.list_records(tenant_id, project_id, tuple(record_types)))
        if QUOTE_RECORD_TYPE not in tuple(record_types):
            return rows
        self.quote_reads += 1
        # Alternate, not "from the second call on": each tool answers one question with exactly two
        # reads, so a global counter would leave the next call reading a consistently drifted register
        # and reporting it as stable.
        if self.quote_reads % 2:
            return rows
        drifted = []
        for stored in rows:
            record = stored.record
            if isinstance(record, ProcurementQuote) and record.quote_id == "q-a":
                items = tuple(
                    dataclasses.replace(item, unit_price=self.repriced_to) for item in record.items
                )
                record = dataclasses.replace(record, items=items)
            drifted.append(dataclasses.replace(stored, record=record))
        return tuple(drifted)


# --------------------------------------------------------------------------- contracts


def test_the_three_tools_are_reads_over_the_procurement_domain() -> None:
    fixture = _Fixture()
    assert set(fixture.tools) == set(BID_TOOL_NAMES)
    for tool in fixture.tools.values():
        assert tool.action == "read"
        assert tool.resource_domain == "procurement"
        assert tool.requires_human_approval is False
        assert tool.input_schema["additionalProperties"] is False
        assert tool.input_schema["required"] == ["rfq_id"]
        assert canonical_permission_for(tool.tool_name) == "project.read"
        assert len(tool.description) <= 500
        tool.validate()


def test_the_gateway_registers_each_as_a_host_discoverable_read() -> None:
    fixture = _Fixture()
    for tool in fixture.tools.values():
        contract = register_tools_as_capabilities(CapabilityRegistry(), (tool,))[0]
        assert contract.capability_id == tool.tool_name
        assert contract.side_effect == "none"
        assert contract.approval_mode == "none"
        assert contract.revision_required is False
        assert contract.permission == "project.read"
        assert contract.service_binding == f"ai_action_runtime.read:{tool.tool_name}"


def test_the_tools_carry_no_write_surface_at_all() -> None:
    """``writes`` is a claim about the register, so it is checked against the register.

    A tool that journalled its own ranking would answer a second question with the first question's
    numbers; the contract says nothing is stored, and the store says the same afterwards.
    """

    fixture = _Fixture()
    before_rows = fixture.row_counts()
    before_revisions = {
        (row[0], row[1]): row[2]
        for row in fixture.conn.execute(
            "SELECT record_type, record_id, record_revision FROM backend_p0_records"
        )
    }

    for name in BID_TOOL_NAMES:
        _answer(fixture.tools, name, {"rfq_id": "rfq-1"})

    assert fixture.row_counts() == before_rows
    after_revisions = {
        (row[0], row[1]): row[2]
        for row in fixture.conn.execute(
            "SELECT record_type, record_id, record_revision FROM backend_p0_records"
        )
    }
    assert after_revisions == before_revisions
    for name in BID_TOOL_NAMES:
        answer = _answer(fixture.tools, name, {"rfq_id": "rfq-1"})
        assert str(answer["writes"]).startswith("none")


def test_a_committed_comparison_is_not_created_by_reading_bids() -> None:
    fixture = _Fixture(comparisons=())
    assert fixture.repository.list_records(TENANT, PROJECT, (COMPARISON_RECORD_TYPE,)) == ()

    _answer(fixture.tools, "procurement.bid_compare", {"rfq_id": "rfq-1"})

    assert fixture.repository.list_records(TENANT, PROJECT, (COMPARISON_RECORD_TYPE,)) == ()


def test_composing_without_a_register_refuses_instead_of_building_a_hollow_tool() -> None:
    """A deployment with no procurement register lacks the capability; it does not get a stub.

    The production runtime deliberately passes ``bids=None`` for this reason (see
    ``deployment/production_runtime.py``): the alternative is a tool that answers a ranking question
    with a fabricated RFQ.
    """

    fixture = _Fixture()
    for changes in (
        {"repository": None},
        {"administration": None},
    ):
        values = {
            "repository": fixture.repository,
            "administration": fixture.administration,
            "authorization_policy": default_project_policy(),
            "clock": lambda: NOW,
        }
        values.update(changes)
        hollow = BidToolDependencies(**values)
        with pytest.raises(AIActionRuntimeError) as refused:
            build_bid_tools(
                dependencies=hollow,
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(fixture.conn),
                transaction_manager=fixture.transaction_manager,
            )
        assert str(refused.value) == "BID_TOOL_DEPENDENCIES_INCOMPLETE", changes


# --------------------------------------------------------------------------- the answer


def test_compare_ranks_over_the_records_the_store_holds() -> None:
    answer = _answer(_Fixture().tools, "procurement.bid_compare", {"rfq_id": "rfq-1", "as_of": "2026-12-16"})

    assert answer["contract_version"] == COMPARISON_CONTRACT_VERSION
    assert answer["verdict"] == "RANKED_WITH_EXCLUSIONS"
    assert [row["quote_id"] for row in answer["ranking"]] == ["q-b", "q-a"]
    assert answer["ranking"][0]["weighted_score"] == "72.5000"
    assert answer["base_currency"] == "USD"
    assert answer["comparison_policy"]["status"] == "approved"
    assert answer["summary"]["quotes_read"] == 3
    assert answer["summary"]["rankable"] == 2
    assert answer["rfq"]["rfq_id"] == "rfq-1"
    assert len(answer["rfq"]["lines"]) == 2
    assert [line["item_id"] for line in answer["rfq"]["lines"]] == ["item-1", "item-2"]
    assert answer["provenance"]["tenant_id"] == TENANT
    assert answer["provenance"]["project_id"] == PROJECT
    assert answer["provenance"]["project_revision_id"] == str(REVISION)
    assert answer["provenance"]["actor_id"] == "u-owner"
    assert answer["provenance"]["idempotency_key"] == "idem-1"
    assert answer["provenance"]["tools_contract"] == BID_CONTRACT_VERSION


def test_the_rate_comes_from_the_administration_row_the_project_saved() -> None:
    """The assistant cites the administrator's currency, or it says the figure is unavailable.

    Editing the stored rate has to move the answer: a tool holding its own copy of a rate would keep
    ranking after the project changed, and the number would be stale rather than wrong-shaped.
    """

    fixture = _Fixture()
    before = _answer(fixture.tools, "procurement.bid_compare", {"rfq_id": "rfq-1"})
    assert before["bids"][1]["totals"]["base_total"] == "5809.5238"

    stored = fixture.administration_store.list_currencies(TENANT, PROJECT)
    irr = next(row for row in stored if row.currency_id == "IRR")
    fixture.administration.update_currency(
        dataclasses.replace(irr, exchange_rate=Decimal("84.000000")),
        current_currency_id="IRR",
        expected_revision=irr.revision,
        context=_admin_context(),
        actor_id="u-admin",
        occurred_at=NOW,
    )

    after = _answer(fixture.tools, "procurement.bid_compare", {"rfq_id": "rfq-1"})
    assert after["bids"][1]["totals"]["base_total"] == "2904.7619"
    assert after["bids"][1]["totals"]["conversion"]["rate"] == "84.0000"
    # The supplier's own figure is untouched by the project's rate.
    assert after["bids"][1]["totals"]["quoted_total"] == "244000.00"


def test_a_missing_rate_is_a_blocking_condition_not_an_estimate() -> None:
    fixture = _Fixture(with_irr=False)
    read = _answer(fixture.tools, "procurement.bid_read", {"rfq_id": "rfq-1"})

    assert read["base_currency"] == "USD"
    assert read["configured_currencies"] == ["USD"]
    codes = {row["code"] for row in read["blocking_conditions"]}
    assert "BID_CURRENCY_NOT_CONFIGURED" in codes
    assert any("q-b" in row["detail"] for row in read["blocking_conditions"])

    compare = _answer(fixture.tools, "procurement.bid_compare", {"rfq_id": "rfq-1"})
    assert next(row for row in compare["bids"] if row["quote_id"] == "q-b")["totals"][
        "base_total"
    ] is None


def test_bid_read_lists_the_inventory_and_the_conditions_that_block_a_ranking() -> None:
    answer = _answer(_Fixture().tools, "procurement.bid_read", {"rfq_id": "rfq-1"})

    assert answer["contract_version"] == BID_CONTRACT_VERSION
    assert answer["quote_count"] == 3
    assert answer["quotes_listed"] == 3
    assert [row["quote_id"] for row in answer["quotes"]] == ["q-a", "q-b", "q-c"]
    assert answer["quotes"][2]["item_count"] == 1
    assert answer["quotes"][0]["evidence_reference_count"] == 1
    assert answer["stored_bid_comparisons"][0]["entries"][2]["compliance_status"] == "not_evaluated"
    # ``not_evaluated`` is the evaluator's own word for "I have not looked"; it is not a verdict.
    assert answer["compliance_evaluation"]["quote_ids_evaluated"] == ["q-a", "q-b"]
    assert answer["blocking_conditions"] == []
    assert answer["read_back"]["re_read_matches"] is True
    assert answer["provenance"]["policy_attribute_key"] == POLICY_ATTRIBUTE_KEY


def test_bid_read_honours_the_supplier_filter_and_the_listing_limit() -> None:
    tools = _Fixture().tools

    filtered = _answer(tools, "procurement.bid_read", {"rfq_id": "rfq-1", "supplier_ids": ["sup-c"]})
    assert [row["quote_id"] for row in filtered["quotes"]] == ["q-c"]
    assert filtered["quote_count"] == 1

    limited = _answer(tools, "procurement.bid_read", {"rfq_id": "rfq-1", "limit": 2})
    assert limited["quotes_listed"] == 2
    assert limited["quote_count"] == 3

    everything = _answer(tools, "procurement.bid_read", {"rfq_id": "rfq-1"})
    assert everything["quotes_listed"] == min(everything["quote_count"], MAX_QUOTES_LISTED)

    # An inventory question with no matching supplier is answered, not refused: what is stored for
    # that supplier really is nothing. Ranking is the other tool's decision, and it refuses there.
    nobody = _answer(tools, "procurement.bid_read", {"rfq_id": "rfq-1", "supplier_ids": ["sup-z"]})
    assert nobody["quotes"] == []
    assert nobody["quote_count"] == 0
    assert [row["comparison_id"] for row in nobody["stored_bid_comparisons"]] == ["cmp-1"]
    # The filter narrows the listing, never the diagnosis: whether a ranking is possible is a property
    # of the RFQ's whole register, and answering it from the filtered subset would invent a blocker.
    unfiltered = _answer(tools, "procurement.bid_read", {"rfq_id": "rfq-1"})
    assert nobody["blocking_conditions"] == unfiltered["blocking_conditions"]

    without_rate = _Fixture(with_irr=False)
    narrowed = _answer(
        without_rate.tools, "procurement.bid_read", {"rfq_id": "rfq-1", "supplier_ids": ["sup-c"]}
    )
    assert narrowed["quotes"] and narrowed["blocking_conditions"]
    assert "BID_CURRENCY_NOT_CONFIGURED" in {row["code"] for row in narrowed["blocking_conditions"]}


def test_bid_policy_read_answers_with_the_validated_policy_and_its_digest() -> None:
    answer = _answer(_Fixture().tools, "procurement.bid_policy_read", {"rfq_id": "rfq-1"})

    approved = parse_policy(POLICY_BODY)
    assert answer["policy"] == approved.as_dict()
    assert answer["policy_digest"] == approved.digest()
    assert answer["usable_for_ranking"] is True
    assert answer["refusal_if_unusable"] is None
    assert answer["quotes_in_scope"] == 3
    assert answer["measurable_kinds"] == sorted(CRITERION_MEASUREMENT_SOURCE)
    assert answer["measurement_sources"] == dict(CRITERION_MEASUREMENT_SOURCE)
    assert answer["read_back"]["re_read_matches"] is True


def test_an_unapproved_policy_is_readable_but_can_never_rank() -> None:
    draft = copy.deepcopy(POLICY_BODY)
    draft["status"] = "draft"
    tools = _Fixture(policy_body=draft).tools

    read = _answer(tools, "procurement.bid_policy_read", {"rfq_id": "rfq-1"})
    assert read["usable_for_ranking"] is False
    assert read["refusal_if_unusable"] == "BID_POLICY_NOT_APPROVED"

    _refuse(tools, "procurement.bid_compare", {"rfq_id": "rfq-1"}, "BID_POLICY_NOT_APPROVED")
    blocked = _answer(tools, "procurement.bid_read", {"rfq_id": "rfq-1"})
    assert {row["code"] for row in blocked["blocking_conditions"]} >= {"BID_POLICY_NOT_APPROVED"}


def test_an_rfq_without_a_policy_says_so_instead_of_inventing_weights() -> None:
    tools = _Fixture(policy_body=None).tools

    _refuse(tools, "procurement.bid_compare", {"rfq_id": "rfq-1"}, "BID_POLICY_ABSENT")
    _refuse(tools, "procurement.bid_policy_read", {"rfq_id": "rfq-1"}, "BID_POLICY_ABSENT")
    read = _answer(tools, "procurement.bid_read", {"rfq_id": "rfq-1"})
    assert {row["code"] for row in read["blocking_conditions"]} >= {"BID_POLICY_ABSENT"}


# --------------------------------------------------------------------------- refusals


def test_an_unknown_rfq_is_refused_with_its_own_code() -> None:
    _refuse(_Fixture().tools, "procurement.bid_compare", {"rfq_id": "rfq-nope"}, "BID_RFQ_NOT_FOUND")
    _refuse(_Fixture().tools, "procurement.bid_read", {"rfq_id": "rfq-nope"}, "BID_RFQ_NOT_FOUND")


def test_a_quoted_rfq_from_another_project_is_not_readable_here() -> None:
    other = _Fixture()
    with pytest.raises(AIActionRuntimeError) as refused:
        _answer(other.tools, "procurement.bid_read", {"rfq_id": "rfq-1"}, _context(project_id="P-OTHER"))
    assert str(refused.value) == "BID_RFQ_NOT_FOUND"


@pytest.mark.parametrize(
    "payload,code",
    [
        ({"rfq_id": "rfq-1", "extra": 1}, "BID_COMPARE_PAYLOAD_INVALID"),
        ({"rfq_id": ""}, "BID_RFQ_ID_INVALID"),
        ({"rfq_id": "rfq 1"}, "BID_RFQ_ID_INVALID"),
        ({"rfq_id": "x" * 65}, "BID_RFQ_ID_INVALID"),
        ({"rfq_id": "rfq-1", "limit": 0}, "BID_LIMIT_INVALID"),
        ({"rfq_id": "rfq-1", "limit": MAX_QUOTES_LISTED + 1}, "BID_LIMIT_INVALID"),
        ({"rfq_id": "rfq-1", "limit": True}, "BID_LIMIT_INVALID"),
        ({"rfq_id": "rfq-1", "limit": "plenty"}, "BID_LIMIT_INVALID"),
        ({"rfq_id": "rfq-1", "supplier_ids": []}, "BID_SUPPLIER_FILTER_INVALID"),
        ({"rfq_id": "rfq-1", "supplier_ids": ["sup-a" * 20]}, "BID_SUPPLIER_FILTER_INVALID"),
    ],
)
def test_the_compare_payload_is_checked_before_anything_is_read(payload, code) -> None:
    fixture = _Fixture()
    tool = fixture.tools["procurement.bid_compare"]
    with pytest.raises(AIActionRuntimeError) as refused:
        tool.validate_payload(payload)
    assert str(refused.value) == code


def test_an_as_of_the_calendar_does_not_know_is_refused_before_the_ranking() -> None:
    # ``validate_payload`` passes the day through untouched because only ``execute`` knows the
    # fallback the clock would supply; the refusal therefore belongs to the call, not the shape.
    tools = _Fixture().tools
    for value in ("16/12/2026", "yesterday", "2026-13-01", "   "):
        _refuse(tools, "procurement.bid_compare", {"rfq_id": "rfq-1", "as_of": value},
                "BID_AS_OF_DATE_INVALID")

    answered = _answer(tools, "procurement.bid_compare", {"rfq_id": "rfq-1"})
    assert answered["as_of"] == NOW.date().isoformat()


def test_a_ranking_against_a_supplier_that_never_quoted_is_refused() -> None:
    # bid_compare narrows to the requested suppliers before ranking, so an unmatched filter would
    # otherwise answer "who wins?" from a register the caller never asked to see.
    _refuse(_Fixture().tools, "procurement.bid_compare", {"rfq_id": "rfq-1", "supplier_ids": ["sup-z"]},
            "BID_SUPPLIER_FILTER_MATCHES_NOTHING")


def test_a_single_supplier_cannot_be_ranked_against_itself() -> None:
    answer = _answer(
        _Fixture().tools, "procurement.bid_compare", {"rfq_id": "rfq-1", "supplier_ids": ["sup-a"]}
    )

    assert answer["summary"]["quotes_read"] == 1
    assert answer["ranking"] == []
    assert answer["ranking_withheld_reason"] == "BID_RANKING_WITHHELD_NOTHING"


def test_the_scope_comes_from_the_session_never_from_the_payload() -> None:
    tools = _Fixture().tools
    # Nothing in the payload names a tenant or a project, so there is nothing for a caller to forge.
    assert set(tools["procurement.bid_compare"].input_schema["properties"]) == {
        "rfq_id", "as_of", "supplier_ids", "limit"
    }

    _refuse(tools, "procurement.bid_read", {"rfq_id": "rfq-1"}, "BID_PROJECT_SCOPE_REQUIRED",
            context=_context(project_id="   "))
    for revision in ("abc", "-1", "030", "", "30.0"):
        _refuse(tools, "procurement.bid_read", {"rfq_id": "rfq-1"}, "BID_PROJECT_REVISION_INVALID",
                context=_context(revision=revision))
    _refuse(tools, "procurement.bid_read", {"rfq_id": "rfq-1"}, "BID_NOT_AUTHORIZED",
            context=_context(roles=frozenset()))


def test_a_proposal_from_another_project_is_refused_before_the_read() -> None:
    fixture = _Fixture()
    tool = fixture.tools["procurement.bid_compare"]
    context = _context()
    payload = dict(tool.validate_payload({"rfq_id": "rfq-1"}))
    tool.validate_scope(payload, context)

    for changes in (
        {"project_id": "P-OTHER"},
        {"tenant_id": "T-OTHER"},
        {"project_revision_id": "31"},
        {"requested_by": "u-imposter"},
    ):
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.execute(payload, _proposal(tool, context, **changes), "idem-9", context)
        assert str(refused.value) == "BID_TOOL_SCOPE_MISMATCH", changes


def test_a_membership_row_decides_a_pro_user_account_not_a_stale_role_token() -> None:
    """The tool hands the services the grant the Gateway resolved, so the resolver is consulted."""

    class _Grant:
        def __init__(self, level: str) -> None:
            self.level = level
            self.is_owner = False
            self.can_manage_members = False
            self.can_manage_settings = False
            self.wbs_scope_limited = False
            self.wbs_roots = ()
            self.legacy_unclassified = False

    class _Resolver:
        def __init__(self, grant) -> None:
            self.grant = grant
            self.asks: list[tuple[str, str, str]] = []

        def grant_for(self, tenant_id, project_id, user_id):
            self.asks.append((tenant_id, project_id, user_id))
            return self.grant

    fixture = _Fixture()
    pro = _context(account_type="pro_user")

    denied = _Resolver(None)
    tools = fixture.retools(
        build_bid_dependencies(
            repository=fixture.repository,
            administration=fixture.administration,
            authorization_policy=default_project_policy(),
            project_access=denied,
            clock=lambda: NOW,
        )
    )
    _refuse(tools, "procurement.bid_read", {"rfq_id": "rfq-1"}, "BID_NOT_AUTHORIZED", pro)
    assert denied.asks[0] == (TENANT, PROJECT, "u-owner")

    reader = _Resolver(_Grant("read"))
    tools = fixture.retools(
        build_bid_dependencies(
            repository=fixture.repository,
            administration=fixture.administration,
            authorization_policy=default_project_policy(),
            project_access=reader,
            clock=lambda: NOW,
        )
    )
    answer = _answer(tools, "procurement.bid_read", {"rfq_id": "rfq-1"}, pro)
    assert answer["quote_count"] == 3
    assert answer["provenance"]["actor_id"] == "u-owner"


def test_the_administration_service_and_the_tool_share_one_authorization_decision() -> None:
    """Negative control for the one-policy composition rule.

    The bid tools pass the grant the Gateway checked to ``AdministrationApplicationService``. If the
    deployment built that service from a policy that does not answer ``project.read``, the currency
    read must refuse loudly -- a silent empty currency map would rank bids against no rates.
    """

    fixture = _Fixture()
    tools = fixture.retools(
        build_bid_dependencies(
            repository=fixture.repository,
            administration=AdministrationApplicationService(
                store=fixture.administration_store,
                authorization_policy=RoleBasedAuthorizationPolicy({}),
                transaction_manager=fixture.transaction_manager,
            ),
            authorization_policy=default_project_policy(),
            clock=lambda: NOW,
        )
    )

    with pytest.raises(AIActionRuntimeError) as refused:
        _answer(tools, "procurement.bid_read", {"rfq_id": "rfq-1"})
    assert str(refused.value).startswith("BID_CURRENCY_READ_FAILED:")


# --------------------------------------------------------------------------- read-back guards


def test_a_stable_register_reads_back_identical_and_the_guard_is_not_vacuous() -> None:
    """Positive and negative on the same instrument.

    An always-true guard is decoration, so the drifting store is planted first: the same tools, the
    same payload, a second read that answers differently. If the answer does not notice, the proof is
    worthless and these tests would be reporting a pass the code never earned.
    """

    stable = _Fixture()
    compare = _answer(stable.tools, "procurement.bid_compare", {"rfq_id": "rfq-1"})
    read = _answer(stable.tools, "procurement.bid_read", {"rfq_id": "rfq-1"})

    assert compare["read_back"] == {
        "rfq_id": "rfq-1",
        "quotes_re_read": 3,
        "comparisons_re_read": 1,
        "source_digest_matches": True,
    }
    assert compare["source_immutability"]["unchanged"] is True
    assert compare["provenance"]["sources_unchanged_during_read"] is True
    assert read["read_back"]["re_read_matches"] is True

    fixture = _Fixture()
    drifting = _DriftingRepository(fixture.repository)
    tools = fixture.retools(
        build_bid_dependencies(
            repository=drifting,
            administration=fixture.administration,
            authorization_policy=default_project_policy(),
            clock=lambda: NOW,
        )
    )

    moved = _answer(tools, "procurement.bid_read", {"rfq_id": "rfq-1"})
    assert moved["read_back"]["re_read_matches"] is False
    assert moved["read_back"]["source_digest"] != moved["read_back"]["re_read_source_digest"]

    moved_compare = _answer(tools, "procurement.bid_compare", {"rfq_id": "rfq-1"})
    assert moved_compare["read_back"]["source_digest_matches"] is False
    assert moved_compare["provenance"]["sources_unchanged_during_read"] is False
    # The engine's own digest covers the rows it read, so it still reports them unchanged: the second
    # read is what disagrees, and the answer publishes both.
    assert moved_compare["source_immutability"]["unchanged"] is True


def test_the_policy_read_back_follows_the_rfq_attributes() -> None:
    fixture = _Fixture()
    answer = _answer(fixture.tools, "procurement.bid_policy_read", {"rfq_id": "rfq-1"})
    digest = answer["read_back"]["rfq_attribute_digest"]

    # Re-approving the policy with a different weight is a different document, and the read-back says
    # which digest it measured.
    changed = copy.deepcopy(POLICY_BODY)
    changed["criteria"][0]["weight"] = "55"
    changed["criteria"][1]["weight"] = "25"
    stored_rfq = fixture.repository.get(TENANT, PROJECT, RFQ_RECORD_TYPE, "rfq-1")
    fixture.repository.save(
        _rfq(attributes={POLICY_ATTRIBUTE_KEY: parse_policy(changed).as_dict()}),
        expected_revision=stored_rfq.record_revision,
    )
    fixture.conn.commit()

    again = _answer(fixture.tools, "procurement.bid_policy_read", {"rfq_id": "rfq-1"})
    assert again["read_back"]["rfq_attribute_digest"] != digest
    assert again["policy_digest"] != answer["policy_digest"]
    assert again["read_back"]["re_read_matches"] is True


def test_records_at_another_project_revision_are_counted_not_merged() -> None:
    stale = _quote("q-old", "sup-old", "USD", scope=_scope(REVISION - 1))
    fixture = _Fixture(quotes=(_quote("q-a", "sup-a"), _quote("q-b", "sup-b", "IRR"), stale))

    read = _answer(fixture.tools, "procurement.bid_read", {"rfq_id": "rfq-1"})
    assert read["quotes_at_other_revision"] == 1
    assert [row["quote_id"] for row in read["quotes"]] == ["q-a", "q-b"]
    codes = {row["code"] for row in read["blocking_conditions"]}
    assert "BID_RECORDS_AT_OTHER_REVISION" in codes

    compare = _answer(fixture.tools, "procurement.bid_compare", {"rfq_id": "rfq-1"})
    assert compare["summary"]["quotes_read"] == 2


def test_an_rfq_whole_register_lives_at_another_revision_says_which() -> None:
    fixture = _Fixture(revision=31, quotes=(_quote_at("q-a", "sup-a", "USD", 32),))
    _refuse(fixture.tools, "procurement.bid_read", {"rfq_id": "rfq-1"}, "BID_RFQ_REVISION_MISMATCH")


def _quote_at(quote_id: str, supplier: str, currency: str, revision: int) -> ProcurementQuote:
    return _quote(quote_id, supplier, currency, scope=_scope(revision))


def test_a_store_that_cannot_answer_is_a_refusal_not_a_crash() -> None:
    class _Broken:
        def get(self, *args, **kwargs):
            raise BackendFailure("database is gone")

        def list_records(self, *args, **kwargs):  # pragma: no cover - never reached
            raise BackendFailure("database is gone")

    class BackendFailure(ValueError):
        pass

    fixture = _Fixture()
    tools = fixture.retools(
        build_bid_dependencies(
            repository=_Broken(),
            administration=fixture.administration,
            authorization_policy=default_project_policy(),
            clock=lambda: NOW,
        )
    )
    for name in BID_TOOL_NAMES:
        _refuse(tools, name, {"rfq_id": "rfq-1"}, "BID_RECORD_READ_FAILED")


def test_an_ineligible_quote_never_becomes_a_ranking_through_the_tool() -> None:
    withdrawn = _quote("q-w", "sup-w", "USD", status="withdrawn")
    fixture = _Fixture(quotes=(_quote("q-a", "sup-a"), withdrawn))

    answer = _answer(fixture.tools, "procurement.bid_compare", {"rfq_id": "rfq-1"})
    row = next(row for row in answer["bids"] if row["quote_id"] == "q-w")

    assert row["eligible"] is False
    assert row["rankable"] is False
    assert [gap["code"] for gap in row["excluded_for"]][0] == "BID_INELIGIBLE_STATUS"
    assert "q-w" not in [item["quote_id"] for item in answer["ranking"]]


def test_a_numeric_price_tie_is_named_before_the_ranking_is_asked_for() -> None:
    identical = _quote(
        "q-twin",
        "sup-twin",
        "USD",
        items=(
            ProcurementQuoteItem("item-1", "desc.exc", Decimal("120"), "m3", Decimal("1500"), 30,
                                 ("A1",), {"tax_basis": "exclusive"}),
            ProcurementQuoteItem("item-2", "desc.conc", Decimal("40000"), "kg", Decimal("3"), 30,
                                 ("A2",), {"tax_basis": "exclusive"}),
        ),
    )
    fixture = _Fixture(
        quotes=(_quote("q-a", "sup-a"), identical),
        comparisons=(
            ProcurementBidComparison(
                comparison_id="cmp-1",
                scope=_scope(),
                rfq_id="rfq-1",
                status="draft",
                entries=(
                    ProcurementBidComparisonEntry("q-a", "sup-a", "compliant"),
                    ProcurementBidComparisonEntry("q-twin", "sup-twin", "compliant"),
                ),
                audit=_audit(),
                evidence_refs=(EvidenceRef("doc-cmp-1", "comparison", "cmp/1", REVISION),),
            ),
        ),
    )

    read = _answer(fixture.tools, "procurement.bid_read", {"rfq_id": "rfq-1"})
    tie = next(
        (row for row in read["blocking_conditions"] if row["code"] == "BID_PRICE_UNDIFFERENTIATED"),
        None,
    )
    assert tie is not None, read["blocking_conditions"]
    assert "c-price" in tie["detail"]

    compare = _answer(fixture.tools, "procurement.bid_compare", {"rfq_id": "rfq-1"})
    assert {row["weighted_score"] for row in compare["ranking"]} == {"100.0000"}
    assert all(row["tied"] is True for row in compare["ranking"])
    assert [row["position"] for row in compare["ranking"]] == [1, 1]


def test_the_register_itself_refuses_a_quote_without_an_evidence_reference() -> None:
    """The engine's evidence gate is defense-in-depth; the store is what enforces it.

    Asserted here because the comment in ``bid_comparison.py`` claims it, and a claim about the write
    path belongs in a test that writes.
    """

    fixture = _Fixture()
    with pytest.raises(ValueError) as refused:
        fixture.repository.save(_quote("q-bare", "sup-bare", "USD", evidence_refs=()))
    assert "at least one evidence reference" in str(refused.value)
    assert fixture.repository.get(TENANT, PROJECT, QUOTE_RECORD_TYPE, "q-bare") is None


def test_a_round_tripped_record_carries_the_same_digest_as_the_in_memory_one() -> None:
    """The tool reads the persisted JSON, so the projection has to survive the store.

    A field the row dropped on the way back would change the ranking while leaving the payload
    plausible, and the digest is the instrument that would notice.
    """

    fixture = _Fixture()
    stored = tuple(
        item.record
        for item in fixture.repository.list_records(TENANT, PROJECT, (QUOTE_RECORD_TYPE,))
    )
    rfq_row = fixture.repository.get(TENANT, PROJECT, RFQ_RECORD_TYPE, "rfq-1").record

    assert source_digest(rfq_row, stored, _comparisons()) == source_digest(
        _rfq(), (_quote("q-a", "sup-a"), _quote("q-b", "sup-b", "IRR"), _quote("q-c", "sup-c")),
        _comparisons(),
    )


def test_a_quote_written_with_an_instant_is_still_readable_from_the_register() -> None:
    """``valid_until`` is declared a ``date``, but the model's check also admits a ``datetime``.

    Before the day was recovered on the way back in, such a row serialized as
    ``2027-01-15T00:00:00+00:00`` and the reader raised, which made every tool refuse the whole RFQ
    with ``BID_RECORD_READ_FAILED`` -- one supplier's formatting choice silencing the register.
    """

    late_instant = _quote(
        "q-b", "sup-b", "USD", valid_until=datetime(2027, 1, 15, 9, 0, tzinfo=timezone.utc)
    )
    fixture = _Fixture(quotes=(_quote("q-a", "sup-a"), late_instant))
    row = fixture.repository.get(TENANT, PROJECT, QUOTE_RECORD_TYPE, "q-b").record

    assert row.valid_until == date(2027, 1, 15)
    answer = _answer(fixture.tools, "procurement.bid_read", {"rfq_id": "rfq-1"})
    assert [item["valid_until"] for item in answer["quotes"]] == ["2027-01-15", "2027-01-15"]


def test_an_answer_needs_no_serialization_fallback() -> None:
    """The Gateway frames the answer as JSON, so a ``Decimal`` or ``date`` left in it is a defect.

    ``default=`` is the instrument: json calls it only for a value it cannot represent, and the test
    fails naming that value rather than passing on a silent ``str()`` coercion.
    """

    def _refuse_value(value: object) -> str:
        raise AssertionError(f"answer carries a non-JSON value: {type(value).__name__} {value!r}")

    fixture = _Fixture()
    for name in BID_TOOL_NAMES:
        answer = _answer(fixture.tools, name, {"rfq_id": "rfq-1"})
        round_tripped = json.loads(json.dumps(answer, default=_refuse_value))
        assert round_tripped == json.loads(json.dumps(round_tripped))


def test_the_tools_are_built_from_one_dependency_object() -> None:
    """Three tools, one register: a deployment that wired them separately could disagree per tool."""

    fixture = _Fixture()
    assert fixture.tools["procurement.bid_compare"] is not fixture.tools["procurement.bid_read"]
    dependencies = build_bid_dependencies(
        repository=fixture.repository,
        administration=fixture.administration,
        authorization_policy=default_project_policy(),
        clock=lambda: NOW,
    )
    built = build_bid_tools(
        dependencies=dependencies,
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(fixture.conn),
        transaction_manager=fixture.transaction_manager,
    )
    assert [tool.tool_name for tool in built] == list(BID_TOOL_NAMES)
    assert [tool.resource_domain for tool in built] == ["procurement"] * 3


def test_each_builder_alone_produces_one_well_formed_read() -> None:
    """A deployment may register one capability at a time; no builder may need its siblings."""

    fixture = _Fixture()
    idempotency_store = SQLiteAIActionExecutionIdempotencyStore(fixture.conn)
    builders = (
        (build_bid_compare_tool, "procurement.bid_compare"),
        (build_bid_read_tool, "procurement.bid_read"),
        (build_bid_policy_read_tool, "procurement.bid_policy_read"),
    )
    for builder, name in builders:
        tool = builder(
            dependencies=fixture.dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=fixture.transaction_manager,
        )
        tool.validate()
        assert tool.tool_name == name
        assert tool.action == "read"
        answer = _answer({name: tool}, name, {"rfq_id": "rfq-1"})
        assert str(answer["writes"]).startswith("none")
        assert answer["provenance"]["tools_contract"] == BID_CONTRACT_VERSION
        # ``bid_compare`` publishes the engine's contract version as its top-level answer version, and
        # both read tools publish the tools contract there; the three must agree on provenance.
        assert answer["contract_version"] in {BID_CONTRACT_VERSION, COMPARISON_CONTRACT_VERSION}
        assert answer["provenance"]["tools_contract"] == BID_CONTRACT_VERSION
