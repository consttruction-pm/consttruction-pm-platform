"""Tests for the risk capability — roadmap Stage 3 item 5 (``identify_project_risks``).

The roadmap boundary for this line is a sentence, not a suggestion: separate observed facts from
inferred candidates, score only with a declared method, and run Monte Carlo only with approved
distributions, correlations and a seed. Every one of those is a refusal this suite has to see
happen, so the negative cases carry as much weight as the journeys.
"""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    AIActionProposal,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_compliance_tools import COMPLIANCE_TOOL_NAMES
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_action_risk_tools import (
    CANDIDATE_DOMAINS,
    CHECK_DOMAIN_MAP,
    DEFAULT_STALE_AFTER_DAYS,
    EXPOSURE_LEVELS,
    EXPOSURE_METHOD,
    IDENTIFY_RULES,
    IDENTIFY_RULES_VERSION,
    REGISTER_ONLY_CATEGORIES,
    RISK_TOOL_NAMES,
    RISK_WRITE_CONTRACT_VERSION,
    build_risk_dependencies,
    build_risk_tools,
)
from construction_pm.ai_gateway import CapabilityRegistry
from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.project_checker import CHECKS, CONTRACT_VERSION
from construction_pm.qoder_capability_registration import (
    canonical_permission_for,
    register_tools_as_capabilities,
)
from construction_pm.risk_api import RISK_API_VERSION, RiskAPI
from construction_pm.risk_application import RiskApplicationService
from construction_pm.risk_persistence import (
    RISK_CATEGORIES,
    RISK_STATUS_TRANSITIONS,
    RISK_STRATEGIES,
    SQLiteRiskStore,
    Risk,
    risk_exposure_level,
)

TENANT_ID = "T-1"
PROJECT_ID = "P-1"
AS_OF = date(2026, 12, 15)
NOW = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)
PREVIEW_TENANT_ID = "cubi-preview-tenant"
PREVIEW_PROJECT_ID = "CUBI-REF-001"


def _clock():
    return NOW


def _admin_context(project_id=PROJECT_ID):
    return AuthorizationContext(
        TENANT_ID, project_id, "u-owner", frozenset({"project_admin"})
    )


def _dependencies(conn, **changes):
    store = SQLiteRiskStore(conn)
    store.initialize()
    values = {
        "risk_store": store,
        "transaction_manager": SQLiteTransactionManager(conn),
        "authorization_policy": default_project_policy(),
        "clock": _clock,
    }
    values.update(changes)
    return build_risk_dependencies(**values)


def _tools(conn, **changes):
    dependencies = _dependencies(conn, **changes)
    tools = build_risk_tools(
        dependencies=dependencies,
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
    )
    return {tool.tool_name: tool for tool in tools}, dependencies


def _context(
    roles=frozenset({"project_admin"}),
    project_id=PROJECT_ID,
    project_revision_id="0",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=TENANT_ID,
        project_id=project_id,
        subject_id="u-owner",
        project_revision_id=project_revision_id,
        roles=roles,
    )


def _answer(tool, payload, context=None):
    """Run a tool the way the Gateway executor does: validate, then execute."""

    context = context or _context()
    validated = dict(tool.validate_payload(payload))
    if tool.validate_scope is not None:
        tool.validate_scope(validated, context)
    proposal = AIActionProposal(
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
    proposal.validate()
    return dict(tool.execute(validated, proposal, "idem-1", context))


def _seed_risk(dependencies, risk_id, **changes) -> None:
    values = {
        "tenant_id": TENANT_ID,
        "project_id": PROJECT_ID,
        "risk_id": risk_id,
        "title": f"Risk {risk_id}",
        "description": "Seeded for the risk capability tests.",
        "category": "schedule",
        "status": "open",
        "probability": 3,
        "impact": 4,
        "response_strategy": "mitigate",
        "owner": "u-owner",
        "date_identified": (AS_OF - timedelta(days=10)).isoformat(),
        "response_owner": "u-response",
        "response_due_date": (AS_OF + timedelta(days=20)).isoformat(),
        "responsible_manager": "u-manager",
    }
    values.update(changes)
    answer = dependencies.risk_api.create_risk(
        Risk(**values),
        idempotency_key=f"seed-{risk_id}",
        context=_admin_context(),
        actor_id="u-owner",
        occurred_at=NOW,
    )
    assert not answer.get("code"), answer


def _seed_register(conn):
    """A register that exercises the register-side rules and one observed absence.

    RK-HIGH is critical and overdue, RK-GAP is a medium cost risk with no response owner or
    due date and an identification 400 days old, RK-CLOSED is out of the active set, and
    RK-SAFETY sits in a category the capability is not allowed to invent candidates for.
    """

    dependencies = _dependencies(conn)
    _seed_risk(
        dependencies,
        "RK-HIGH",
        category="schedule",
        probability=5,
        impact=5,
        response_due_date=(AS_OF - timedelta(days=4)).isoformat(),
    )
    _seed_risk(
        dependencies,
        "RK-GAP",
        category="cost",
        status="monitoring",
        probability=2,
        impact=3,
        response_owner=None,
        response_due_date=None,
        date_identified=(AS_OF - timedelta(days=400)).isoformat(),
    )
    _seed_risk(
        dependencies,
        "RK-CLOSED",
        category="quality",
        status="closed",
        probability=2,
        impact=2,
        closure_note="Verified on site.",
    )
    _seed_risk(dependencies, "RK-SAFETY", category="safety", probability=2, impact=3)
    return dependencies


# --------------------------------------------------------------------------- contracts


def test_the_read_tools_stay_reads_over_the_risk_domain() -> None:
    """The two reads were the family until this slice; the whole-family assertion below is what makes
    the split honest, because it names the writes instead of letting them slide in unnamed."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    assert set(by_name) == set(RISK_TOOL_NAMES) == {
        "risk.register_read", "risk.identify", "risk.create", "risk.update", "risk.delete"
    }
    for name in ("risk.register_read", "risk.identify"):
        tool = by_name[name]
        assert tool.action == "read"
        assert tool.resource_domain == "risk"
        assert tool.requires_human_approval is False
        assert canonical_permission_for(tool.tool_name) == "project.read"
        tool.validate()


def test_the_gateway_registers_the_reads_as_host_discoverable_reads() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    for name in ("risk.register_read", "risk.identify"):
        tool = by_name[name]
        contract = register_tools_as_capabilities(CapabilityRegistry(), (tool,))[0]
        assert contract.capability_id == tool.tool_name
        assert contract.side_effect == "none"
        assert contract.revision_required is False
        assert contract.permission == "project.read"
        assert contract.service_binding == f"ai_action_runtime.read:{tool.tool_name}"


def test_the_composition_refuses_a_register_on_another_connection() -> None:
    """Negative control for the single-connection rule.

    A register bound to a second database would read back rows the executed write never
    touched, so the read-back proof would be decorative.
    """

    conn = sqlite3.connect(":memory:")
    dependencies = _dependencies(sqlite3.connect(":memory:"))
    with pytest.raises(AIActionRuntimeError) as refused:
        build_risk_tools(
            dependencies=dependencies,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
            transaction_manager=SQLiteTransactionManager(conn),
        )
    assert str(refused.value) == "AI_ACTION_RISK_TOOL_TRANSACTION_CONNECTION_MISMATCH"


def test_only_the_checkers_own_rules_are_claimed_as_coverage() -> None:
    """The domain map cannot drift away from the rule set it cites.

    A checker rule added without a domain mapping, or mapped to a domain the tool does not
    surface, would silently drop violations from the candidate list.
    """

    assert set(CHECK_DOMAIN_MAP) == {check.check_id for check in CHECKS}
    assert set(CHECK_DOMAIN_MAP.values()) <= set(CANDIDATE_DOMAINS)
    assert list(CANDIDATE_DOMAINS) == ["schedule", "cost", "resource", "quality"]
    # Register categories that are not candidate domains are still reported, only never
    # invented as candidates.
    assert set(REGISTER_ONLY_CATEGORIES) == set(RISK_CATEGORIES) - set(CANDIDATE_DOMAINS)
    assert "safety" in REGISTER_ONLY_CATEGORIES


def test_the_exposure_bands_restate_the_registers_own_derivation() -> None:
    """All 25 probability/impact cells, against the function the register uses."""

    bands = {band["level"]: band["score_range"] for band in EXPOSURE_METHOD["bands"]}
    assert set(bands) == set(EXPOSURE_LEVELS)
    assert EXPOSURE_METHOD["authority"] == (
        "construction_pm.risk_persistence.risk_exposure_level"
    )
    for probability in range(1, 6):
        for impact in range(1, 6):
            level = risk_exposure_level(probability, impact)
            low, high = bands[level].split("..")
            assert int(low) <= probability * impact <= int(high), (probability, impact, level)


def test_the_rule_table_is_published_with_the_version_it_was_derived_under() -> None:
    assert [rule["rule_id"] for rule in IDENTIFY_RULES] == [
        f"RISK-R{index}" for index in range(1, 10)
    ]
    for rule in IDENTIFY_RULES:
        assert rule["observed_or_inferred"] == "inferred_candidate"
        assert rule["statement"].strip()
        assert rule["threshold"].strip()
        assert rule["inputs"]


# --------------------------------------------------------------------------- refusals


def test_register_filters_are_checked_against_the_registers_own_vocabularies() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    read = by_name["risk.register_read"]
    assert read.validate_payload({})["detail"] == "summary"
    for payload, code in (
        ({"category": "reputation"}, "RISK_FILTER_CATEGORY_INVALID"),
        ({"status": "cancelled"}, "RISK_FILTER_STATUS_INVALID"),
        ({"exposure": "extreme"}, "RISK_FILTER_EXPOSURE_INVALID"),
        ({"response_strategy": "ignore"}, "RISK_FILTER_STRATEGY_INVALID"),
        ({"search": "   "}, "RISK_FILTER_SEARCH_INVALID"),
        ({"detail": "everything"}, "RISK_REGISTER_DETAIL_INVALID"),
        ({"limit": 0}, "RISK_REGISTER_LIMIT_INVALID"),
        ({"limit": 61}, "RISK_REGISTER_LIMIT_INVALID"),
        ({"project_id": "somewhere-else"}, "RISK_REGISTER_PAYLOAD_INVALID"),
    ):
        with pytest.raises(AIActionRuntimeError) as refused:
            read.validate_payload(payload)
        assert str(refused.value) == code, payload
    # A filter spelled the register's way survives validation untouched.
    assert read.validate_payload({"category": "quality"})["category"] == "quality"


def test_identify_refuses_an_unknown_domain_and_an_out_of_range_window() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    identify = by_name["risk.identify"]
    assert tuple(identify.validate_payload({})["domains"]) == CANDIDATE_DOMAINS
    assert tuple(identify.validate_payload({"domains": "cost,schedule"})["domains"]) == (
        "cost",
        "schedule",
    )
    for payload, code in (
        ({"domains": ["weather"]}, "RISK_DOMAIN_UNSUPPORTED"),
        ({"domains": []}, "RISK_DOMAIN_LIST_INVALID"),
        ({"stale_after_days": 0}, "RISK_STALE_WINDOW_INVALID"),
        ({"stale_after_days": 4000}, "RISK_STALE_WINDOW_INVALID"),
        ({"include_cost_evidence": "maybe"}, "RISK_INCLUDE_COST_EVIDENCE_INVALID"),
        ({"include_checker_evidence": 1}, "RISK_INCLUDE_CHECKER_EVIDENCE_INVALID"),
        ({"risk_appetite": "high"}, "RISK_IDENTIFY_PAYLOAD_INVALID"),
    ):
        with pytest.raises(AIActionRuntimeError) as refused:
            identify.validate_payload(payload)
        assert str(refused.value) == code, payload
    # The documented string spellings of a boolean are honoured in both directions.
    assert identify.validate_payload({"include_cost_evidence": "off"})[
        "include_cost_evidence"
    ] is False
    assert identify.validate_payload({"include_cost_evidence": "yes"})[
        "include_cost_evidence"
    ] is True


def test_monte_carlo_is_refused_at_the_gate_it_meets() -> None:
    """Three different refusals, none of them a Monte Carlo answer wearing a disclaimer."""

    from construction_pm import ai_action_risk_tools as risk_module

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    identify = by_name["risk.identify"]

    with pytest.raises(AIActionRuntimeError) as incomplete:
        identify.validate_payload({"method": "monte-carlo", "seed": 7})
    assert str(incomplete.value) == "RISK_MONTE_CARLO_INPUTS_REQUIRED"

    complete = {
        "method": "Monte Carlo",
        "distributions": [{"activity": "A-100", "kind": "triangular"}],
        "correlations": {"A-100": {"A-200": 0.4}},
        "seed": 7,
    }
    with pytest.raises(AIActionRuntimeError) as unapproved:
        identify.validate_payload(complete)
    assert str(unapproved.value) == "RISK_MONTE_CARLO_DISTRIBUTION_SET_UNAPPROVED"

    # The engine an approved distribution set would need does not exist in this build, and the
    # tool says so instead of computing a distribution by hand.
    risk_module.APPROVED_DISTRIBUTION_SETS = ("approved-triangular-v1",)
    try:
        with pytest.raises(AIActionRuntimeError) as no_engine:
            identify.validate_payload(complete)
        assert str(no_engine.value) == "RISK_MONTE_CARLO_ENGINE_NOT_COMPOSED"
    finally:
        risk_module.APPROVED_DISTRIBUTION_SETS = ()

    with pytest.raises(AIActionRuntimeError) as unsupported:
        identify.validate_payload({"method": "sin-calculated-1977"})
    assert str(unsupported.value) == "RISK_METHOD_UNSUPPORTED"

    # The declared-rules spelling — including the sloppy one — is the supported method.
    assert identify.validate_payload({"method": "declared rules"})["method"] == "declared-rules"


def test_scope_comes_from_the_session_and_never_from_the_payload() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    read = by_name["risk.register_read"]
    payload = dict(read.validate_payload({}))

    with pytest.raises(AIActionRuntimeError) as refused:
        read.validate_scope(payload, _context(roles=frozenset()))
    assert str(refused.value) == "RISK_NOT_AUTHORIZED"

    with pytest.raises(AIActionRuntimeError) as refused:
        read.validate_scope(payload, _context(project_id=""))
    assert str(refused.value) == "RISK_PROJECT_SCOPE_REQUIRED"

    with pytest.raises(AIActionRuntimeError) as refused:
        read.validate_scope(payload, _context(project_revision_id="x"))
    assert str(refused.value) == "RISK_PROJECT_REVISION_INVALID"


# --------------------------------------------------------------------------- register read


def test_the_register_read_reports_stored_rows_and_the_derivation_used() -> None:
    conn = sqlite3.connect(":memory:")
    dependencies = _seed_register(conn)
    by_name, _ = _tools(conn, risk_store=dependencies.risk_store)
    result = _answer(by_name["risk.register_read"], {"detail": "full"})

    assert result["contract_version"] == "ai-risk-register-read.v1"
    assert result["register_contract"] == RISK_API_VERSION
    assert result["risk_count"] == 4
    assert result["truncated"] is False
    assert {row["risk_id"] for row in result["risks"]} == {
        "RK-HIGH",
        "RK-GAP",
        "RK-CLOSED",
        "RK-SAFETY",
    }
    assert result["totals"]["by_category"] == {
        **{category: 0 for category in RISK_CATEGORIES},
        "schedule": 1,
        "cost": 1,
        "quality": 1,
        "safety": 1,
    }
    assert result["totals"]["by_exposure"]["critical"] == 1
    assert result["totals"]["by_exposure"]["medium"] == 2
    assert result["totals"]["by_exposure"]["low"] == 1
    assert sum(result["totals"]["by_exposure"].values()) == 4
    assert result["totals"]["by_status"]["closed"] == 1

    # The derivation is cited, and every row's exposure is the register's own.
    for row in result["risks"]:
        assert row["score"] == row["probability"] * row["impact"]
        assert row["exposure_level"] == risk_exposure_level(
            row["probability"], row["impact"]
        )

    # An observed absence is stated as one.
    assert set(result["category_coverage"]["categories_with_no_entry"]) == (
        set(RISK_CATEGORIES) - {"schedule", "cost", "quality", "safety"}
    )

    observations = {item["observation_id"]: item for item in result["observations"]}
    assert observations["RISK-OBS-NO-RESPONSE-OWNER"]["risk_ids"] == ["RK-GAP"]
    assert observations["RISK-OBS-NO-RESPONSE-DUE-DATE"]["risk_ids"] == ["RK-GAP"]
    assert observations["RISK-OBS-RESPONSE-OVERDUE"]["risk_ids"] == ["RK-HIGH"]
    assert observations["RISK-OBS-HIGH-OR-CRITICAL-EXPOSURE"]["risk_ids"] == ["RK-HIGH"]
    assert observations["RISK-OBS-STALE-WITHOUT-REVIEW"]["risk_ids"] == ["RK-GAP"]
    assert result["as_of"] == AS_OF.isoformat()

    # Closed rows are excluded from the active observations but stay in the register.
    for item in result["observations"]:
        assert "RK-CLOSED" not in item["risk_ids"], item["observation_id"]

    histories = {row["risk_id"]: row for row in result["audit_histories"]}
    assert histories["RK-HIGH"]["event_count"] >= 1
    assert histories["RK-HIGH"]["latest_event"]["event_type"] == "created"

    assert result["read_back"]["verified"] is True
    assert {row["risk_id"] for row in result["read_back"]["risks"]} <= {
        row["risk_id"] for row in result["risks"]
    }
    assert result["vocabularies"]["response_strategies"] == list(RISK_STRATEGIES)
    assert result["status_transitions"] == {
        status: sorted(targets) for status, targets in RISK_STATUS_TRANSITIONS.items()
    }
    assert "not separate facts" in result["scoring_note"]


def test_the_register_read_filters_before_it_counts() -> None:
    conn = sqlite3.connect(":memory:")
    dependencies = _seed_register(conn)
    by_name, _ = _tools(conn, risk_store=dependencies.risk_store)
    result = _answer(
        by_name["risk.register_read"], {"status": "open", "exposure": "critical"}
    )
    assert [row["risk_id"] for row in result["risks"]] == ["RK-HIGH"]
    assert result["filters"] == {"status": "open", "exposure": "critical"}
    # Totals describe the filtered set, so the answer cannot add up to a different population
    # than the rows it lists.
    assert sum(result["totals"]["by_status"].values()) == 1


def test_an_empty_register_answers_with_an_empty_table_not_an_invention() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    result = _answer(by_name["risk.register_read"], {})
    assert result["risks"] == []
    assert result["risk_count"] == 0
    assert all(count == 0 for count in result["totals"]["by_category"].values())
    assert set(result["category_coverage"]["categories_with_no_entry"]) == set(
        RISK_CATEGORIES
    )
    assert all(item["count"] == 0 for item in result["observations"])


# --------------------------------------------------------------------------- identify


def test_candidates_are_derived_by_named_rules_and_carry_no_ratings() -> None:
    conn = sqlite3.connect(":memory:")
    dependencies = _seed_register(conn)
    by_name, _ = _tools(conn, risk_store=dependencies.risk_store)
    result = _answer(
        by_name["risk.identify"],
        {"include_checker_evidence": False, "include_cost_evidence": False},
    )

    assert result["contract_version"] == "ai-risk-identification.v1"
    assert result["rules_version"] == IDENTIFY_RULES_VERSION
    assert result["method"] == "declared-rules"
    assert result["writes"] == "none"
    assert result["read_back"] == {"register_unchanged": True, "risk_count": 4}
    assert result["domains"] == list(CANDIDATE_DOMAINS)

    rule_ids = {candidate["rule_id"] for candidate in result["inferred_candidates"]}
    assert rule_ids == {"RISK-R1", "RISK-R2", "RISK-R3", "RISK-R4"}

    by_rule = {
        candidate["rule_id"]: candidate for candidate in result["inferred_candidates"]
    }
    assert by_rule["RISK-R1"]["inputs"]["exposure_level"] == "critical"
    assert by_rule["RISK-R2"]["inputs"]["as_of"] == AS_OF.isoformat()
    assert by_rule["RISK-R3"]["inputs"]["missing_fields"] == [
        "response_owner",
        "response_due_date",
    ]
    assert by_rule["RISK-R3"]["inputs"]["response_owner"] is None
    assert by_rule["RISK-R4"]["inputs"]["stale_after_days"] == DEFAULT_STALE_AFTER_DAYS
    assert by_rule["RISK-R4"]["inputs"]["age_days"] > DEFAULT_STALE_AFTER_DAYS

    for candidate in result["inferred_candidates"]:
        assert candidate["rule_version"] == IDENTIFY_RULES_VERSION
        assert candidate["rule_statement"]
        assert candidate["rule_threshold"]
        assert candidate["observed_or_inferred"] == "inferred_candidate"
        assert candidate["evidence_refs"], candidate["candidate_id"]
        assert candidate["rule_id"] in {rule["rule_id"] for rule in result["rules"]}
        # A candidate that is not yet in the register comes with a draft entry whose ratings are
        # deliberately empty: the tool may cite stored ratings, never propose new ones.
        entry = candidate.get("recommended_register_entry")
        if entry is not None:
            assert entry["probability"] is None
            assert entry["impact"] is None
            assert entry["reason"].startswith("RISK_RATING_METHOD_REQUIRED")

    # Observed facts are the stored row itself; a candidate is never mixed into them.
    for fact in result["observed_facts"]:
        assert fact["fact_id"].startswith("FACT:")
        assert fact["source"] in {
            "risk-register",
            "project-checker",
            "budget-and-cost-summary",
        }
    assert result["separation"]["inferred_candidates"].startswith("Statements produced by")

    # A domain with no stored risk says so, and does not manufacture one.
    assert result["domain_status"]["resource"]["open_risks"] == 0
    assert result["domain_status"]["resource"]["checker_run"] == "excluded"
    assert result["domain_status"]["resource"]["cost_service"] is None
    assert result["domain_status"]["resource"]["limitation"]
    assert result["observed_fact_count"] == len(result["observed_facts"])
    assert result["candidate_count"] == len(result["inferred_candidates"])
    assert result["truncated"] is False

    # A register category outside the four candidate domains is reported as a stored fact,
    # never promoted into a candidate.
    safety = [
        fact
        for fact in result["observed_facts"]
        if fact.get("observed", {}).get("risk_id") == "RK-SAFETY"
    ]
    assert [fact["kind"] for fact in safety] == ["stored_risk_outside_candidate_domains"]
    assert all(
        candidate["domain"] in CANDIDATE_DOMAINS
        for candidate in result["inferred_candidates"]
    )

    # Monte Carlo is published as unavailable, with what it would need, in every answer.
    assert result["simulation"]["monte_carlo"] == "unavailable"
    assert [item["input"] for item in result["simulation"]["requirements"]] == [
        "distributions",
        "correlations",
        "seed",
        "approval",
    ]
    assert all(item["requirement"].strip() for item in result["simulation"]["requirements"])
    assert result["simulation"]["approved_distribution_sets"] == []


def test_identify_writes_nothing_and_reads_the_same_register_back() -> None:
    conn = sqlite3.connect(":memory:")
    dependencies = _seed_register(conn)
    before = dependencies.risk_api.list_risks(
        tenant_id=TENANT_ID, project_id=PROJECT_ID, context=_admin_context()
    )
    by_name, _ = _tools(conn, risk_store=dependencies.risk_store)
    result = _answer(
        by_name["risk.identify"],
        {"include_checker_evidence": False, "include_cost_evidence": False},
    )
    after = dependencies.risk_api.list_risks(
        tenant_id=TENANT_ID, project_id=PROJECT_ID, context=_admin_context()
    )
    assert [row["risk_id"] for row in before["risks"]] == [
        row["risk_id"] for row in after["risks"]
    ]
    assert result["read_back"]["register_unchanged"] is True
    assert result["sources"]["risk_register"]["status"] == "available"
    assert result["sources"]["risk_register"]["risk_count"] == 4
    assert result["provenance"]["candidate_count"] == result["candidate_count"]


def test_checker_evidence_without_a_stored_run_names_the_tool_that_would_make_one() -> None:
    """A clean-looking answer must not be readable as a passed inspection.

    The tool never starts a checker run of its own, so before one exists it has to say the
    evidence is absent and point at the capability that would create it.
    """

    conn = sqlite3.connect(":memory:")
    dependencies = _seed_register(conn)

    class _CheckerWithoutRuns:
        def available_projects(self, scope):
            return [{"project_id": scope.project_id}]

        def list_runs(self, scope, limit=1):
            return {"runs": [], "contract_version": CONTRACT_VERSION}

        def open_run(self, scope, run_id):
            raise AssertionError("open_run called without a stored run")

    by_name, _ = _tools(conn, risk_store=dependencies.risk_store, checker=_CheckerWithoutRuns())
    result = _answer(by_name["risk.identify"], {"include_cost_evidence": False})
    evidence = result["sources"]["project_checker"]
    assert evidence["status"] == "not_run"
    assert evidence["reason"] == "RISK_CHECKER_EVIDENCE_NOT_RUN"
    assert "compliance.run_checks" in evidence["hint"]
    assert evidence["run_id"] is None
    assert evidence["domains_covered"] == []
    assert result["domain_status"]["quality"]["checker_run"] == "not_run"
    # No checker run means no R5/R6 candidates, not zero findings dressed up as coverage.
    assert all(
        candidate["rule_id"] not in {"RISK-R5", "RISK-R6"}
        for candidate in result["inferred_candidates"]
    )


def test_a_checker_that_does_not_know_the_session_project_is_refused_before_the_read() -> None:
    conn = sqlite3.connect(":memory:")
    dependencies = _seed_register(conn)

    class _OtherProjectsChecker:
        def available_projects(self, scope):
            return [{"project_id": "someone-elses-project"}]

        def list_runs(self, scope, limit=1):
            raise AssertionError("the session may not read another project's runs")

    by_name, _ = _tools(conn, risk_store=dependencies.risk_store, checker=_OtherProjectsChecker())
    with pytest.raises(AIActionRuntimeError) as refused:
        _answer(by_name["risk.identify"], {"include_cost_evidence": False})
    assert str(refused.value) == "RISK_PROJECT_UNKNOWN"


class _StubBudgetAPI:
    def __init__(self, rows):
        self._rows = rows

    def summary(self, **kwargs):
        return {"contract_version": "p6-budget-api.v1", "currencies": self._rows}


class _StubCostAPI:
    def __init__(self, rows):
        self._rows = rows

    def summary(self, **kwargs):
        return {"contract_version": "p6-cost-api.v1", "currencies": self._rows}


def test_cost_candidates_cite_stored_amounts_in_their_own_currency() -> None:
    conn = sqlite3.connect(":memory:")
    dependencies = _seed_register(conn)
    budget = _StubBudgetAPI(
        [
            {
                "currency": "USD",
                "original_budget": "1000.00",
                "approved_changes": "100.00",
                "current_budget": "1100.00",
                "pending_changes": "250.00",
                "funding": "400.00",
                "funding_balance": "-700.00",
            },
            {
                "currency": "IRR",
                "original_budget": "5000.00",
                "approved_changes": "0.00",
                "current_budget": "5000.00",
                "pending_changes": "0.00",
                "funding": "5000.00",
                "funding_balance": "0.00",
            },
        ]
    )
    cost = _StubCostAPI(
        [
            {
                "currency": "USD",
                "planned_amount": "900.00",
                "actual_amount": "1500.00",
                "remaining_amount": "-600.00",
                "expense_count": 4,
            },
            {
                "currency": "IRR",
                "planned_amount": "4000.00",
                "actual_amount": "1000.00",
                "remaining_amount": "4000.00",
                "expense_count": 2,
            },
        ]
    )
    by_name, _ = _tools(
        conn,
        risk_store=dependencies.risk_store,
        budget_api=budget,
        cost_api=cost,
    )
    result = _answer(
        by_name["risk.identify"],
        {
            "domains": ["cost"],
            "include_checker_evidence": False,
            "include_cost_evidence": True,
        },
    )
    evidence = result["sources"]["budget_and_cost"]
    assert evidence["status"] == "available"
    assert evidence["conversion"].startswith("none:")
    usd = next(row for row in evidence["currencies"] if row["currency"] == "USD")
    irr = next(row for row in evidence["currencies"] if row["currency"] == "IRR")
    assert usd["overrun_amount"] == "400.00"
    assert usd["under_funded"] is True
    assert irr["overrun_amount"] == "-4000.00"
    assert irr["under_funded"] is False
    assert usd["budget"]["current_budget"] == "1100.00"
    assert usd["cost"]["actual_amount"] == "1500.00"

    rule_ids = {candidate["rule_id"] for candidate in result["inferred_candidates"]}
    # R3/R4 come from the seeded cost-category row and stay in the answer; R7-R9 come from
    # the summaries above.
    assert {"RISK-R7", "RISK-R8", "RISK-R9"} <= rule_ids, sorted(rule_ids)
    overrun = next(
        candidate
        for candidate in result["inferred_candidates"]
        if candidate["rule_id"] == "RISK-R7"
    )
    assert overrun["inputs"]["difference"] == "400.00"
    assert overrun["inputs"]["currency"] == "USD"
    assert overrun["inputs"]["actual_amount"] == "1500.00"
    assert overrun["inputs"]["current_budget"] == "1100.00"
    assert {ref["source"] for ref in overrun["evidence_refs"]} == {
        "cost-summary",
        "budget-summary",
    }
    # The IRR row is under budget and fully funded, so it produces no money candidate.
    assert all(
        candidate["inputs"].get("currency") == "USD"
        for candidate in result["inferred_candidates"]
        if candidate["rule_id"] in {"RISK-R7", "RISK-R8"}
    )


def test_cost_evidence_is_excluded_only_when_the_caller_asks_for_it() -> None:
    conn = sqlite3.connect(":memory:")
    dependencies = _seed_register(conn)
    by_name, _ = _tools(
        conn,
        risk_store=dependencies.risk_store,
        budget_api=_StubBudgetAPI([]),
        cost_api=_StubCostAPI([]),
    )
    result = _answer(
        by_name["risk.identify"],
        {"include_checker_evidence": False, "include_cost_evidence": False},
    )
    assert result["sources"]["budget_and_cost"]["status"] == "excluded"
    assert result["sources"]["budget_and_cost"]["reason"] == "RISK_COST_EVIDENCE_EXCLUDED"


def test_identify_reports_a_domain_without_a_composed_service(tmp_path) -> None:
    conn = sqlite3.connect(":memory:")
    dependencies = _seed_register(conn)
    by_name, _ = _tools(conn, risk_store=dependencies.risk_store)
    result = _answer(
        by_name["risk.identify"],
        {
            "domains": ["cost"],
            "include_checker_evidence": False,
            "include_cost_evidence": True,
        },
    )
    # Nothing was composed, and the answer says which, rather than reporting a domain with no
    # findings as if it had been inspected.
    evidence = result["sources"]["budget_and_cost"]
    assert evidence["status"] == "not_composed"
    assert evidence["reason"] == "RISK_COST_SERVICE_NOT_COMPOSED"
    assert evidence["currencies"] == []
    assert result["domain_status"]["cost"]["cost_service"] == "not_composed"


def test_an_unreadable_budget_service_degrades_the_domain_instead_of_failing_the_answer() -> None:
    conn = sqlite3.connect(":memory:")
    dependencies = _seed_register(conn)

    class Refusing:
        def summary(self, **kwargs):
            return {"contract_version": "p6-budget-api.v1", "code": "BUDGET_FORBIDDEN"}

    by_name, _ = _tools(
        conn,
        risk_store=dependencies.risk_store,
        budget_api=Refusing(),
        cost_api=Refusing(),
    )
    result = _answer(
        by_name["risk.identify"],
        {
            "domains": ["cost"],
            "include_checker_evidence": False,
            "include_cost_evidence": True,
        },
    )
    assert result["sources"]["budget_and_cost"]["status"] == "unreadable"
    assert result["sources"]["budget_and_cost"]["reason"] == "BUDGET_FORBIDDEN"
    assert result["domain_status"]["cost"]["cost_service"] == "unreadable"
    assert result["sources"]["budget_and_cost"]["currencies"] == []
    # The register-derived rules still answer; only the money rules lose their evidence, and
    # the tool never guesses a figure to replace it.
    assert all(
        candidate["rule_id"] not in {"RISK-R7", "RISK-R8", "RISK-R9"}
        for candidate in result["inferred_candidates"]
    )


# --------------------------------------------------------------------------- composition


def _assistant(tmp_path, tool_names):
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp_path / "preview.sqlite3"), reset=True)
    admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
    revision = str(
        runtime.store.get_for_tenant(PREVIEW_TENANT_ID, PREVIEW_PROJECT_ID).revision
    )
    composed = {
        tool.tool_name: tool for tool in runtime.ai_action_tools if hasattr(tool, "tool_name")
    }
    grants = tuple(
        AIActionPermissionGrant(
            subject_id="admin-1",
            tenant_id=PREVIEW_TENANT_ID,
            project_id=PREVIEW_PROJECT_ID,
            project_revision_id=revision,
            resource_domain=name.split(".")[0],
            # The grant names the operation the tool actually declares. Hard-coding ``read`` here
            # was only true while every id in this journey was classified as a read; §2.D moved the
            # checker run to ``create``, and a grant that does not match the declared verb is a
            # silent denial rather than a permission.
            operation=getattr(composed.get(name), "action", "read"),
            tool_name=name,
        )
        for name in tool_names
    )
    action_store = SQLiteAIActionRuntimeStore(runtime.connection)
    action_runtime = AIActionRuntime(
        store=action_store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
        audit_sink=action_store,
        tools=list(runtime.ai_action_tools),
        transaction_manager=SQLiteTransactionManager(runtime.connection),
    )
    context = AIActionRuntimeContext(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=PREVIEW_PROJECT_ID,
        subject_id="admin-1",
        project_revision_id=revision,
        roles=frozenset({"project_admin"}),
        session_id=admin.session_id,
    )
    from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator

    return runtime, AIAssistantTurnOrchestrator(action_runtime=action_runtime), context, action_runtime


def _ask(orchestrator, context, tool_name: str, payload: dict | None = None):
    message = f"/{tool_name} " + json.dumps(payload or {})
    turn = orchestrator.turn(context, user_message=message, language="en")
    assert turn.kind == "answer", turn
    assert turn.proposal is not None, turn
    return dict(turn.proposal.result or {})


def _close(runtime) -> None:
    os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
    runtime.close()


def test_the_risk_surface_reaches_the_native_assistant_composition(tmp_path) -> None:
    runtime, _, _, _ = _assistant(tmp_path, (*RISK_TOOL_NAMES, *COMPLIANCE_TOOL_NAMES))
    try:
        names = {tool.tool_name for tool in runtime.ai_action_tools}
        assert set(RISK_TOOL_NAMES) <= names, sorted(names)
    finally:
        _close(runtime)


def test_the_assistant_reads_the_real_register_and_identifies_from_it(tmp_path) -> None:
    runtime, orchestrator, context, action_runtime = _assistant(
        tmp_path, (*RISK_TOOL_NAMES, *COMPLIANCE_TOOL_NAMES)
    )
    try:
        api = RiskAPI(
            RiskApplicationService(
                SQLiteRiskStore(runtime.connection),
                default_project_policy(),
                SQLiteTransactionManager(runtime.connection),
            )
        )
        created = api.create_risk(
            Risk(
                tenant_id=PREVIEW_TENANT_ID,
                project_id=PREVIEW_PROJECT_ID,
                risk_id="RK-AI-1",
                title="Monsoon deliveries slip",
                description="Concrete delivery window moves with the weather.",
                category="schedule",
                status="open",
                probability=4,
                impact=5,
                response_strategy="mitigate",
                owner="admin-1",
                date_identified=(AS_OF - timedelta(days=200)).isoformat(),
                response_owner=None,
                response_due_date=None,
            ),
            idempotency_key="seed-ai-1",
            context=AuthorizationContext(
                PREVIEW_TENANT_ID,
                PREVIEW_PROJECT_ID,
                "admin-1",
                frozenset({"project_admin"}),
            ),
            actor_id="admin-1",
            occurred_at=NOW,
        )
        assert not created.get("code"), created

        register = _ask(orchestrator, context, "risk.register_read", {"detail": "full"})
        assert register["contract_version"] == "ai-risk-register-read.v1"
        assert register["register_contract"] == RISK_API_VERSION
        mine = [row for row in register["risks"] if row["risk_id"] == "RK-AI-1"]
        assert mine, sorted(row["risk_id"] for row in register["risks"])
        assert mine[0]["exposure_level"] == "critical"
        assert mine[0]["score"] == 20
        assert register["read_back"]["verified"] is True

        findings = _ask(
            orchestrator,
            context,
            "risk.identify",
            {"domains": ["schedule"], "include_checker_evidence": True},
        )
        assert findings["writes"] == "none"
        assert findings["domain_status"]["schedule"]["open_risks"] >= 1
        candidates = {
            candidate["rule_id"]: candidate
            for candidate in findings["inferred_candidates"]
            if candidate.get("register_coverage", {}).get("risk_ids") == ["RK-AI-1"]
        }
        assert {"RISK-R1", "RISK-R3", "RISK-R4"} <= set(candidates), sorted(candidates)
        assert candidates["RISK-R1"]["inputs"]["exposure_level"] == "critical"
        assert candidates["RISK-R4"]["inputs"]["stale_after_days"] == (
            DEFAULT_STALE_AFTER_DAYS
        )

        # The checker block is real composition: either a stored run is cited, or the answer
        # says none exists yet. An empty block would read as a clean project.
        evidence = findings["sources"]["project_checker"]
        assert evidence["status"] in {"not_run", "available", "not_composed", "unreadable"}
        if evidence["status"] == "not_run":
            # §2.D: a checker run appends a row to the register, so it is proposed, approved and
            # executed - not answered inline as a read used to be. The citation asserted below only
            # exists because an *approved* run wrote it.
            turn = orchestrator.turn(
                context, user_message="/compliance.run_checks {}", language="en"
            )
            assert turn.kind == "action_proposal", turn
            checker_id = turn.proposal.proposal.proposal_id
            assert action_runtime.decide(context, checker_id, approved=True).status == "approved"
            assert action_runtime.execute(context, checker_id).status == "executed"
            again = _ask(
                orchestrator,
                context,
                "risk.identify",
                {"domains": ["schedule"], "include_checker_evidence": True},
            )
            cited = again["sources"]["project_checker"]
            assert cited["status"] == "available", cited
            assert cited["run_id"]
            assert cited["digest"]
            assert again["provenance"]["checker_run_id"] == cited["run_id"]
            assert set(cited["checks_by_domain"]) <= set(CANDIDATE_DOMAINS)
            assert cited["published_checker_rules"] == len(CHECKS) == 22
            assert cited["unmapped_checker_rules"] == []
            # Identifying after a compliance run still writes nothing to the register.
            assert again["read_back"]["register_unchanged"] is True
            assert again["writes"] == "none"

        # Cost evidence over the composed platform: the runtime wires the same budget and
        # cost services the Finance windows use, so the domain is inspected, not absent.
        budget_cost = _ask(orchestrator, context, "risk.identify", {"domains": ["cost"]})[
            "sources"
        ]["budget_and_cost"]
        assert budget_cost["status"] == "available", budget_cost
        assert budget_cost["conversion"].startswith("none:")
    finally:
        _close(runtime)


def test_the_connector_qoder_launches_discovers_the_risk_family(tmp_path, monkeypatch) -> None:
    """The stdio entry point, not a test-built server.

    A risk capability the plugin cannot list is one the engineer never sees, so discovery is
    proved on the composition ``python -m construction_pm.mcp_server_cli`` actually runs.
    """

    from construction_pm import mcp_server_cli

    captured: dict[str, object] = {}

    def _capture(connector, config=None, **kwargs) -> None:
        # ``main`` hands the loop a factory now, so the bundle is resolved here the way
        # ``MCPServer._resolve_connector`` resolves it: no registry exists until it is called.
        bundle = connector() if callable(connector) else {"gateway": connector}
        captured["gateway"] = bundle["gateway"]

    monkeypatch.setenv("CUBI_MCP_DB", str(tmp_path / "cubi-mcp.db"))
    monkeypatch.delenv("CUBI_PUBLIC_ORIGIN", raising=False)
    monkeypatch.setattr(mcp_server_cli, "run_mcp_server", _capture)
    mcp_server_cli.main()
    ids = {contract.capability_id for contract in captured["gateway"].registry.snapshot()}
    assert set(RISK_TOOL_NAMES) <= ids, sorted(ids)
    assert set(COMPLIANCE_TOOL_NAMES) <= ids, sorted(ids)


def test_composing_the_dependencies_runs_no_statement() -> None:
    """The deployed runtime builds these tools while no request connection is bound.

    ``ProductionRuntime._build`` runs inside ``get_runtime()``, outside a request, where the
    request proxy refuses every statement with ``REQUEST_CONNECTION_MISSING``; a builder that
    initializes its own table therefore takes down every route of the deployment instead of
    one capability -- the CB-15 shape that ``test_production_runtime_construction.py`` guards.
    The register still gets created, by the caller that owns the connection, so the counter is
    both the assertion and its control: two calls means the builder went back to running DDL.
    """

    class _CountingStore(SQLiteRiskStore):
        def __init__(self, connection: sqlite3.Connection) -> None:
            super().__init__(connection)
            self.initialize_calls = 0

        def initialize(self) -> None:
            self.initialize_calls += 1
            super().initialize()

    conn = sqlite3.connect(":memory:")
    store = _CountingStore(conn)
    store.initialize()

    build_risk_dependencies(
        risk_store=store,
        transaction_manager=SQLiteTransactionManager(conn),
        authorization_policy=default_project_policy(),
        clock=_clock,
    )

    assert store.initialize_calls == 1, store.initialize_calls
    by_name, _ = _tools(conn, risk_store=store, checker=None)
    answer = _answer(by_name["risk.identify"], {})
    assert answer["writes"] == "none", sorted(answer)
    # The deployed runtime composes the register without a checker service, so the absence has
    # to stay a published shape instead of a missing key or an invented run.
    checker = answer["sources"]["project_checker"]
    assert checker["status"] == "not_composed", checker
    assert checker["reason"] == "RISK_CHECKER_SERVICE_NOT_COMPOSED", checker
    assert answer["domain_status"]["schedule"]["checker_run"] == "not_composed"
# --------------------------------------------------------------------------- the write slice
# risk.create / risk.update, added because the Version 26 Help documents "Creating Risks" (G57535-02
# printed p.50-51) and "Responding to a risk" / "Modifying a risk" (same document, printed p.53) as
# window operations the assistant could only describe. Both tools prepare proposals and go through the
# canonical RiskAPI, so every code named below is the register's own -- measured live on this module
# rather than restated from its source. tests/test_risk_help_basis_v26.py is what keeps those page
# numbers tied to the archived corpus.


CREATE_PAYLOAD = {
    "risk_id": "RK-CRANE",
    "title": "Tower crane available only in April",
    "category": "resource",
    "probability": 4,
    "impact": 3,
    "response_strategy": "mitigate",
    "owner": "u-owner",
    "date_identified": AS_OF.isoformat(),
}


def _row_to_risk(row):
    """Rebuild the service's own argument from a row the read path returned, so a journey that wants
    the window to edit underneath the assistant never re-states a seed fixture by hand."""

    return Risk(
        tenant_id=TENANT_ID, project_id=PROJECT_ID, risk_id=row["risk_id"], title=row["title"],
        description=row["description"], category=row["category"], status=row["status"],
        probability=row["probability"], impact=row["impact"],
        response_strategy=row["response_strategy"], owner=row["owner"],
        date_identified=row["date_identified"], response_owner=row["response_owner"],
        response_due_date=row["response_due_date"], responsible_manager=row["responsible_manager"],
        closure_note=row["closure_note"],
    )


class _RegisterDrift:
    """The register answers one named field differently from the Nth read onwards.

    The write tools re-read the row they just wrote and refuse an answer they cannot confirm, so a
    mutant that changes the re-read is the only way to see that comparison working. Writes go through
    untouched: the drift is in the read-back, which is what the guard watches.
    """

    def __init__(self, real, field, value, at):
        self.real, self.field, self.value, self.at = real, field, value, at
        self.calls = 0

    def read_risk(self, **kwargs):
        answer = dict(self.real.read_risk(**kwargs))
        self.calls += 1
        if answer.get("code") is None and self.calls >= self.at:
            answer[self.field] = self.value
        return answer

    def __getattr__(self, name):
        return getattr(self.real, name)


class _RowSurvives:
    """Answers the after-delete read with the row the register just removed.

    The delete path reads the row a second time expecting RISK_NOT_FOUND, which is the only
    confirmation a hard delete can offer. A read that returns the row instead has to be refused --
    this proxy is what makes that comparison run.
    """

    def __init__(self, real, stored):
        self.real, self.stored = real, dict(stored)

    def read_risk(self, **kwargs):
        answer = self.real.read_risk(**kwargs)
        return dict(self.stored) if answer.get("code") == "RISK_NOT_FOUND" else answer

    def __getattr__(self, name):
        return getattr(self.real, name)


class _AuditRenamed:
    """Renames every audit event on the store, so the deleted event the read-back wants is absent.

    The delete proof reads ``RiskStore.risk_history`` rather than the API route, because the route
    reads the row first (risk_application.py:84) and cannot speak for a row it has already dropped.
    Mutating the store is therefore the only way to see that comparison run.
    """

    def __init__(self, real, event_type):
        self.real, self.event_type = real, event_type

    def risk_history(self, *args, **kwargs):
        return tuple(
            replace(event, event_type=self.event_type)
            for event in self.real.risk_history(*args, **kwargs)
        )

    def __getattr__(self, name):
        return getattr(self.real, name)


def _proxy_tools(conn, dependencies, wrap, **extra):
    """Re-mount the family over a proxied register, the same way ``_drifted_tools`` does."""

    tools = build_risk_tools(
        dependencies=replace(dependencies, risk_api=wrap(dependencies.risk_api)),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
        **extra,
    )
    return {tool.tool_name: tool for tool in tools}


def _store_tools(conn, dependencies, wrap, **extra):
    """The same re-mount, over a proxied store instead of a proxied route."""

    tools = build_risk_tools(
        dependencies=replace(dependencies, risk_store=wrap(dependencies.risk_store)),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
        **extra,
    )
    return {tool.tool_name: tool for tool in tools}


def _drifted_tools(conn, dependencies, field, value, at, **extra):
    """Re-mount the family on a register whose reads drift, so the mutant tests the shipped path."""

    tools = build_risk_tools(
        dependencies=replace(dependencies, risk_api=_RegisterDrift(dependencies.risk_api, field, value, at)),
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
        transaction_manager=SQLiteTransactionManager(conn),
        **extra,
    )
    return {tool.tool_name: tool for tool in tools}


# -- contracts --------------------------------------------------------------------------------


def test_the_write_tools_are_mounted_beside_the_reads() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    for name in ("risk.create", "risk.update", "risk.delete"):
        tool = by_name[name]
        assert tool.action == name.split(".", 1)[1], tool.action
        assert tool.resource_domain == "risk"
        # The Gateway's proposal path, not an immediate call: a write the engineer has not approved is
        # a refusal the family cannot negotiate around by mounting.
        assert tool.requires_human_approval is True
        assert canonical_permission_for(tool.tool_name) == "project.write"
        tool.validate()
        assert len(tool.description) <= 500, len(tool.description)
        assert tool.input_schema["additionalProperties"] is False
    for name in ("risk.register_read", "risk.identify"):
        assert by_name[name].requires_human_approval is False


def test_the_gateway_registers_the_writes_as_gated_proposals() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    for name in ("risk.create", "risk.update"):
        contract = register_tools_as_capabilities(CapabilityRegistry(), (by_name[name],))[0]
        assert contract.capability_id == name
        # Derived, not declared: "write" is what the tool's own verb means to the Gateway
        # (_SIDE_EFFECT_MAP at qoder_capability_registration.py:32-40), and it is the same class that
        # makes the contract revision-ordered and binds it to the proposal path.
        assert contract.side_effect == "write", contract.side_effect
        assert contract.revision_required is True
        assert contract.permission == "project.write"
        assert contract.service_binding == f"ai_action_runtime.propose:{name}"
        assert contract.approval_mode == "human"


def test_a_reader_cannot_prepare_a_risk_write_and_still_reads_the_register() -> None:
    """The write grant is the one the canonical service checks (risk_application.py:172), asked here
    before a row exists -- so a viewer loses the proposal, not just its execution."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _seed_register(conn)
    reader = _context(roles=frozenset({"viewer"}))
    for name, payload in (
        ("risk.create", dict(CREATE_PAYLOAD, risk_id="RK-NEW")),
        ("risk.update", {"risk_id": "RK-HIGH", "expected_revision": 1, "impact": 2}),
        ("risk.delete", {"risk_id": "RK-HIGH", "expected_revision": 1}),
    ):
        with pytest.raises(AIActionRuntimeError) as raised:
            _answer(by_name[name], payload, context=reader)
        assert str(raised.value) == "RISK_WRITE_NOT_AUTHORIZED", raised.value
    listed = _answer(by_name["risk.register_read"], {}, context=reader)
    assert "risks" in listed, sorted(listed)
    assert "RK-NEW" not in [row["risk_id"] for row in listed["risks"]]


def test_the_write_never_takes_scope_or_derivation_from_the_payload() -> None:
    """tenant, project, revision, score and exposure_level are the register's or the session's. A
    payload that tries to carry one is refused by name, and the schema says the same thing."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    for payload in (
        dict(CREATE_PAYLOAD, tenant_id="T-2"),
        dict(CREATE_PAYLOAD, project_id="P-2"),
        dict(CREATE_PAYLOAD, score=12),
        dict(CREATE_PAYLOAD, exposure_level="high"),
        dict(CREATE_PAYLOAD, revision=9),
        dict(CREATE_PAYLOAD, idempotency_key="mine"),
    ):
        with pytest.raises(ValueError) as raised:
            by_name["risk.create"].validate_payload(payload)
        assert str(raised.value) == "RISK_CREATE_FIELD_NOT_ALLOWED", raised.value
    for name in ("risk.create", "risk.update"):
        schema = by_name[name].input_schema["properties"]
        assert "score" not in schema and "exposure_level" not in schema, sorted(schema)
        assert schema["probability"] == {"type": "integer", "minimum": 1, "maximum": 5}
        assert schema["category"]["enum"] == list(RISK_CATEGORIES)


# -- create -----------------------------------------------------------------------------------


def test_the_write_answer_cites_the_corpus_it_was_measured_on() -> None:
    """The envelope names the document, the chapter and the printed footer instead of "v26 p.189".

    This is the leg that fails if a future edit puts a bare page number back: the answer must carry a
    document code, and no string in it may look like an unaddressed ``p.<n>``.
    """

    import json

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    answer = _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    basis = answer["help_basis"]
    assert set(basis) == {"topics", "fields", "cubi_extension"}, sorted(basis)
    assert basis["cubi_extension"] == ["title", "impact"], basis["cubi_extension"]
    creating = basis["topics"]["creating_risks"]
    assert creating["document"] == "G57535-02", creating
    assert creating["printed"] == "Page 50 of 61", creating
    assert basis["topics"]["modifying_a_risk"]["printed"] == "Page 53 of 61"
    assert basis["fields"]["category"]["verdict"] == "documented", basis["fields"]["category"]
    assert basis["fields"]["probability"]["verdict"] == "documented", basis["fields"]["probability"]
    dumped = json.dumps(basis, ensure_ascii=False)
    assert "p.189" not in dumped and "p.191" not in dumped, "a bare page number came back"
    assert "G57529-01" in dumped, "the companion guide the old numbers came from is no longer named"


def test_a_create_proposal_writes_one_row_and_reads_it_back() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    answer = _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    assert answer["kind"] == "risk_created"
    assert answer["writes_performed"] == 1
    assert answer["read_back"] == {"verified": True, "revision": 1}, answer["read_back"]
    assert answer["risk"]["risk_id"] == "RK-CRANE"
    assert answer["risk"]["status"] == "open"  # the window's own default (routes :6799)
    assert answer["risk"]["score"] == 12 and answer["risk"]["exposure_level"] == "high"
    assert answer["register_contract"] == RISK_API_VERSION
    assert answer["derived_by_register"] == ["score", "exposure_level"]
    assert answer["provenance"]["actor_id"] == "u-owner"
    assert answer["provenance"]["idempotency_key"] == "idem-1"
    # The fields the request named, plus the status the tool filled with the window's own default. A
    # field nobody sent (response_owner) and a value the register derived (score) are both absent,
    # which is what keeps the answer the proposal's rather than a dump of the row.
    assert answer["fields_written"] == sorted({*CREATE_PAYLOAD, "status"})
    assert "response_owner" not in answer["fields_written"] and "score" not in answer["fields_written"]
    assert answer["contract_version"] == RISK_WRITE_CONTRACT_VERSION
    # The row belongs to the register, so the read tool finds it without being told it exists.
    listed = _answer(by_name["risk.register_read"], {})
    assert [row["risk_id"] for row in listed["risks"]] == ["RK-CRANE"]


def test_an_id_the_register_already_holds_is_refused_before_the_proposal() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _seed_register(conn)
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["risk.create"], dict(CREATE_PAYLOAD, risk_id="RK-HIGH"))
    assert str(raised.value) == "RISK_ALREADY_EXISTS", raised.value
    listed = _answer(by_name["risk.register_read"], {})
    assert len([r for r in listed["risks"] if r["risk_id"] == "RK-HIGH"]) == 1


def test_the_register_owns_the_rating_range_and_names_its_own_refusal() -> None:
    """1..5 is ``_rating``'s rule (risk_persistence.py:82-85). The tool checks only that a rating
    arrived as an integer, so an out-of-range value reaches the service and comes back under the
    service's code instead of a paraphrase of it."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    for key, code in (("probability", "INVALID_RISK_PROBABILITY"), ("impact", "INVALID_RISK_IMPACT")):
        with pytest.raises(AIActionRuntimeError) as raised:
            _answer(by_name["risk.create"], dict(CREATE_PAYLOAD, **{key: 7}))
        assert str(raised.value) == code, raised.value
    for shape in ("4", 4.0, True):
        with pytest.raises(ValueError) as raised:
            by_name["risk.create"].validate_payload(dict(CREATE_PAYLOAD, probability=shape))
        assert str(raised.value) == "RISK_CREATE_RATING_INVALID", raised.value
    for field, value, code in (
        ("category", "weather", "INVALID_RISK_CATEGORY"),
        ("response_strategy", "ignore", "INVALID_RISK_STRATEGY"),
    ):
        with pytest.raises(AIActionRuntimeError) as raised:
            _answer(by_name["risk.create"], dict(CREATE_PAYLOAD, risk_id=f"RK-{field}", **{field: value}))
        assert str(raised.value) == code, raised.value
    assert [row["risk_id"] for row in _answer(by_name["risk.register_read"], {})["risks"]] == []


def test_a_closure_without_a_note_and_a_backwards_date_are_the_stores_refusals() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["risk.create"], dict(CREATE_PAYLOAD, status="closed"))
    assert str(raised.value) == "RISK_CLOSURE_NOTE_REQUIRED", raised.value
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["risk.create"], dict(
            CREATE_PAYLOAD, response_due_date=(AS_OF - timedelta(days=30)).isoformat()))
    assert str(raised.value) == "RISK_DATE_ORDER_INVALID", raised.value
    assert _answer(by_name["risk.register_read"], {})["risks"] == []


def test_a_replayed_create_is_refused_by_the_id_and_protected_by_the_key() -> None:
    """Two layers, both measured: the tool's scope check sees the id it was asked to add, and under it
    the register keys the row by the proposal's idempotency key, so a matching fingerprint re-reads the
    stored row (risk_persistence.py:371-379) and a different one refuses."""

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    first = _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    assert first["risk"]["revision"] == 1
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    assert str(raised.value) == "RISK_ALREADY_EXISTS", raised.value
    mirror = Risk(
        tenant_id=TENANT_ID, project_id=PROJECT_ID, risk_id="RK-CRANE",
        title=CREATE_PAYLOAD["title"], description="", category="resource", status="open",
        probability=4, impact=3, response_strategy="mitigate", owner="u-owner",
        date_identified=AS_OF.isoformat(),
    )
    replay = dependencies.risk_api.create_risk(
        mirror, idempotency_key="idem-1", context=_admin_context(), actor_id="u-owner", occurred_at=NOW)
    assert (replay["revision"], replay["risk_id"]) == (1, "RK-CRANE"), replay
    reuse = dependencies.risk_api.create_risk(
        replace(mirror, title="A different risk under the same key"),
        idempotency_key="idem-1", context=_admin_context(), actor_id="u-owner", occurred_at=NOW)
    assert reuse["code"] == "RISK_IDEMPOTENCY_KEY_REUSE", reuse
    assert reuse["category"] == "conflict", reuse
    tool = by_name["risk.create"]
    validated = dict(tool.validate_payload(dict(CREATE_PAYLOAD, risk_id="RK-BLANK")))
    proposal = AIActionProposal(
        tenant_id=TENANT_ID, project_id=PROJECT_ID, proposal_id="prop-1", tool_name=tool.tool_name,
        action=tool.action, requires_human_approval=tool.requires_human_approval,
        requested_by="u-owner", project_revision_id="0", resource_domain="risk")
    proposal.validate()
    # The key is the proposal's, never a fresh one, and the register refuses a blank one by name.
    with pytest.raises(AIActionRuntimeError) as raised:
        tool.execute(validated, proposal, "", _context())
    assert str(raised.value) == "INVALID_RISK_IDEMPOTENCY_KEY", raised.value
    assert [row["risk_id"] for row in _answer(by_name["risk.register_read"], {})["risks"]] == ["RK-CRANE"]


def test_a_proposal_made_for_another_session_is_refused_at_execution() -> None:
    """validate_scope and execute both take a context, and a proposal that was prepared under one
    project cannot be executed under another -- the check is the family's own, before any read."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    tool = by_name["risk.create"]
    context = _context()
    payload = dict(tool.validate_payload(dict(CREATE_PAYLOAD)))
    proposal = AIActionProposal(
        tenant_id=TENANT_ID, project_id=PROJECT_ID, proposal_id="prop-1", tool_name=tool.tool_name,
        action=tool.action, requires_human_approval=tool.requires_human_approval,
        requested_by="u-owner", project_revision_id="0", resource_domain="risk")
    proposal.validate()
    with pytest.raises(AIActionRuntimeError) as raised:
        tool.execute(payload, proposal, "idem-9", _context(project_id="P-2"))
    assert str(raised.value) == "RISK_TOOL_SCOPE_MISMATCH", raised.value
    assert _answer(by_name["risk.register_read"], {})["risks"] == []


# -- update -----------------------------------------------------------------------------------


def test_an_update_advances_the_revision_and_leaves_unnamed_fields_alone() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _seed_register(conn)
    before = next(r for r in _answer(by_name["risk.register_read"], {})["risks"]
                  if r["risk_id"] == "RK-GAP")
    answer = _answer(by_name["risk.update"], {
        "risk_id": "RK-GAP", "expected_revision": before["revision"],
        "response_owner": "u-response-new", "reason": "Owner named at the weekly review."})
    assert answer["kind"] == "risk_updated"
    assert answer["fields_written"] == ["response_owner"]
    assert answer["revision_before"] == 1 and answer["revision_after"] == 2
    assert answer["read_back"] == {"verified": True, "revision": 2}
    assert answer["reason"] == "Owner named at the weekly review."
    assert "response_due_date" in answer["unchanged_fields"]
    assert len(answer["unchanged_fields"]) == 12, answer["unchanged_fields"]
    after = next(r for r in _answer(by_name["risk.register_read"], {})["risks"]
                 if r["risk_id"] == "RK-GAP")
    assert after["response_owner"] == "u-response-new"
    for key in ("title", "category", "probability", "impact", "owner", "date_identified",
                "response_due_date", "response_strategy", "status", "closure_note"):
        assert after[key] == before[key], key
    # RK-GAP sits at 2x3; a response owner changes nothing about the derivation.
    assert after["score"] == before["score"] == 6


def test_a_rating_patch_reaches_the_row_it_was_read_for() -> None:
    """The regression this slice found in its own probe: a rating is an int, and the field loop that
    trims text must not trim it. Score follows because the register derives it, not because the
    assistant recomputed anything."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    before = next(r for r in _answer(by_name["risk.register_read"], {})["risks"]
                  if r["risk_id"] == "RK-CRANE")
    assert (before["probability"], before["impact"], before["score"]) == (4, 3, 12)
    answer = _answer(by_name["risk.update"], {
        "risk_id": "RK-CRANE", "expected_revision": 1, "probability": 5, "impact": 2})
    assert answer["fields_written"] == ["impact", "probability"]
    assert answer["revision_after"] == 2
    assert answer["risk"]["score"] == 10 and answer["risk"]["exposure_level"] == "high"
    after = next(r for r in _answer(by_name["risk.register_read"], {})["risks"]
                 if r["risk_id"] == "RK-CRANE")
    assert (after["probability"], after["impact"], after["score"]) == (5, 2, 10)
    assert after["title"] == before["title"]
    for shape in ("4", 4.0, True):
        with pytest.raises(ValueError) as raised:
            by_name["risk.update"].validate_payload(
                {"risk_id": "RK-CRANE", "expected_revision": 2, "impact": shape})
        assert str(raised.value) == "RISK_UPDATE_RATING_INVALID", raised.value
    # A blanked text field is the register's refusal, named by the field it owns.
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["risk.update"], {"risk_id": "RK-CRANE", "expected_revision": 2,
                                         "responsible_manager": "   "})
    assert str(raised.value) == "INVALID_RISK_MANAGER", raised.value


def test_a_row_the_window_edited_makes_the_proposal_stale_before_it_is_written() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    _seed_register(conn)
    row = next(r for r in _answer(by_name["risk.register_read"], {})["risks"]
               if r["risk_id"] == "RK-HIGH")
    moved = dependencies.risk_api.update_risk(
        replace(_row_to_risk(row), response_owner="u-somewhere-else"),
        expected_revision=row["revision"], context=_admin_context(), actor_id="u-owner",
        occurred_at=NOW, reason="Window edit")
    assert moved.get("code") is None, moved
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["risk.update"], {"risk_id": "RK-HIGH", "expected_revision": 1, "impact": 3})
    assert str(raised.value) == "RISK_REVISION_CONFLICT", raised.value
    stored = next(r for r in _answer(by_name["risk.register_read"], {})["risks"]
                  if r["risk_id"] == "RK-HIGH")
    assert stored["revision"] == 2 and stored["response_owner"] == "u-somewhere-else"
    assert stored["impact"] == 5, "the refused assistant edit must not have landed"


def test_the_revision_guard_refuses_a_shape_it_cannot_send() -> None:
    """Copied from the window's own guard (project_lifecycle_routes.py:6859-6864), which refuses a
    boolean or a non-integer revision before it calls the service, and does not coerce a digit string."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _seed_register(conn)
    for shape, code in (("1", "INVALID_EXPECTED_RISK_REVISION"), (1.0, "INVALID_EXPECTED_RISK_REVISION"),
                        (True, "INVALID_EXPECTED_RISK_REVISION"), (None, "RISK_UPDATE_FIELD_REQUIRED"),
                        ("", "RISK_UPDATE_FIELD_REQUIRED")):
        with pytest.raises(ValueError) as raised:
            by_name["risk.update"].validate_payload(
                {"risk_id": "RK-HIGH", "expected_revision": shape, "impact": 3})
        assert str(raised.value) == code, (shape, raised.value)
    with pytest.raises(ValueError) as raised:
        by_name["risk.update"].validate_payload({"expected_revision": 1, "impact": 3})
    assert str(raised.value) == "RISK_UPDATE_FIELD_REQUIRED", raised.value


def test_a_status_jump_the_register_forbids_is_refused_before_the_write() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _seed_register(conn)
    closed = next(r for r in _answer(by_name["risk.register_read"], {})["risks"]
                  if r["risk_id"] == "RK-CLOSED")
    assert closed["status"] == "closed"
    for target in ("monitoring", "mitigating"):
        with pytest.raises(AIActionRuntimeError) as raised:
            _answer(by_name["risk.update"], {
                "risk_id": "RK-CLOSED", "expected_revision": closed["revision"], "status": target})
        assert str(raised.value) == "RISK_STATUS_TRANSITION_INVALID", (target, raised.value)
    # The one jump the published map allows (closed -> open) writes, and the answer carries the map.
    reopened = _answer(by_name["risk.update"], {
        "risk_id": "RK-CLOSED", "expected_revision": closed["revision"], "status": "open"})
    assert reopened["kind"] == "risk_updated" and reopened["revision_after"] == 2
    assert reopened["fields_written"] == ["status"]
    assert reopened["status_transitions"] == {
        status: sorted(targets) for status, targets in RISK_STATUS_TRANSITIONS.items()}
    closing = _answer(by_name["risk.update"], {
        "risk_id": "RK-HIGH", "expected_revision": 1, "status": "closed",
        "closure_note": "Retired after the design review."})
    assert closing["kind"] == "risk_updated" and closing["revision_after"] == 2


def test_a_close_without_a_note_is_refused_and_a_note_already_on_the_row_is_enough() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _seed_risk(_dependencies(conn), "RK-TWO", status="open", probability=2, impact=2)
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["risk.update"], {"risk_id": "RK-TWO", "expected_revision": 1, "status": "closed"})
    assert str(raised.value) == "RISK_CLOSURE_NOTE_REQUIRED", raised.value
    first = _answer(by_name["risk.update"], {
        "risk_id": "RK-TWO", "expected_revision": 1, "status": "closed",
        "closure_note": "Hazard cleared and inspected."})
    assert first["revision_after"] == 2
    reopened = _answer(by_name["risk.update"], {
        "risk_id": "RK-TWO", "expected_revision": 2, "status": "open"})
    assert reopened["revision_after"] == 3
    # The rule reads the merged row: a note the register still holds closes it again unaided.
    closed_again = _answer(by_name["risk.update"], {
        "risk_id": "RK-TWO", "expected_revision": 3, "status": "closed"})
    assert closed_again["revision_after"] == 4
    assert closed_again["risk"]["closure_note"] == "Hazard cleared and inspected."


def test_an_update_that_names_nothing_the_register_stores_is_refused() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _seed_register(conn)
    for payload, code in (
        ({"risk_id": "RK-HIGH", "expected_revision": 1}, "RISK_UPDATE_NOTHING_TO_CHANGE"),
        ({"risk_id": "RK-HIGH", "expected_revision": 1, "score": 20}, "RISK_UPDATE_FIELD_NOT_ALLOWED"),
        ({"risk_id": "RK-HIGH", "expected_revision": 1, "revision": 2},
         "RISK_UPDATE_FIELD_NOT_ALLOWED"),
    ):
        with pytest.raises(ValueError) as raised:
            by_name["risk.update"].validate_payload(payload)
        assert str(raised.value) == code, (payload, raised.value)


# -- delete -----------------------------------------------------------------------------------


def test_a_delete_removes_the_row_and_leaves_the_register_able_to_prove_it() -> None:
    """``delete_risk`` answers only ``{"contract_version", "deleted": True}`` (risk_api.py:166), so the
    envelope has to say what was lost and where the proof went: the row as it stood before the write,
    and the audit revision the register journalled in its place."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    answer = _answer(by_name["risk.delete"], {
        "risk_id": "RK-CRANE", "expected_revision": 1, "reason": "Entered twice, once per discipline."})
    assert answer["kind"] == "risk_deleted"
    assert answer["writes_performed"] == 1
    assert answer["contract_version"] == RISK_WRITE_CONTRACT_VERSION
    # The revision the answer proves is the audit event's, because the row no longer has one.
    assert answer["read_back"] == {"verified": True, "row_absent": True, "revision": 2}, answer["read_back"]
    assert answer["revision_before"] == 1 and answer["audit_revision"] == 2
    assert answer["audit_event"] == "deleted"
    assert answer["deleted_risk_id"] == "RK-CRANE" and answer["reason"] == "Entered twice, once per discipline."
    assert answer["history_events"] == 2, answer["history_events"]
    # The register really dropped the row, and the family's own read says so without being told.
    assert [row["risk_id"] for row in _answer(by_name["risk.register_read"], {})["risks"]] == []
    # What the envelope cites as the deleted risk is the stored row, not a payload echo.
    assert answer["risk"]["title"] == CREATE_PAYLOAD["title"]
    assert answer["risk"]["score"] == 12 and answer["risk"]["exposure_level"] == "high"
    # The delete answer publishes the delete audit, not the create's: two different inputs, two
    # different verdicts, and the extension list is derived from whichever audit this answer used.
    basis = answer["help_basis"]
    assert set(basis["fields"]) == {"expected_revision", "reason"}, sorted(basis["fields"])
    assert basis["cubi_extension"] == ["expected_revision", "reason"], basis["cubi_extension"]
    assert basis["topics"]["deleting_a_risk"]["printed"] == "Page 53 of 61"
    assert basis["topics"]["deleting_a_risk"]["document"] == "G57535-02"
    # And the create answer keeps the create audit -- one envelope builder, two records.
    created = _answer(by_name["risk.create"], dict(CREATE_PAYLOAD, risk_id="RK-SECOND"))
    assert created["help_basis"]["cubi_extension"] == ["title", "impact"]


def test_the_deleted_row_stays_auditable_after_the_row_is_gone() -> None:
    """The answer's ``history_events`` and ``audit_revision`` are read off the register, so the audit
    table itself is the witness. Read it directly: two events, created then deleted, at revisions 1
    and 2, with the reason the proposal carried."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    answer = _answer(by_name["risk.delete"], {
        "risk_id": "RK-CRANE", "expected_revision": 1, "reason": "Duplicate row."})
    rows = conn.execute(
        "SELECT event_type, revision, reason FROM project_risk_audit "
        "WHERE entity_id='RK-CRANE' ORDER BY revision").fetchall()
    assert [str(row[0]) for row in rows] == ["created", "deleted"], rows
    assert [int(row[1]) for row in rows] == [1, 2], rows
    assert str(rows[1][2]) == "Duplicate row.", rows
    assert answer["audit_revision"] == int(rows[1][1])


def test_a_row_the_window_edited_cannot_be_deleted_on_a_stale_revision() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    _answer(by_name["risk.update"], {"risk_id": "RK-CRANE", "expected_revision": 1, "impact": 2})
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(by_name["risk.delete"], {"risk_id": "RK-CRANE", "expected_revision": 1})
    assert str(raised.value) == "RISK_REVISION_CONFLICT", raised.value
    # The refusal is not a soft no: the row the proposal wanted to delete is still on the register.
    assert [row["risk_id"] for row in _answer(by_name["risk.register_read"], {})["risks"]] == ["RK-CRANE"]
    fresh = _answer(by_name["risk.delete"], {"risk_id": "RK-CRANE", "expected_revision": 2})
    assert fresh["revision_before"] == 2 and fresh["audit_revision"] == 3


def test_a_second_delete_of_the_same_row_is_the_registers_own_not_found() -> None:
    """Nothing in the assistant restates ``RISK_NOT_FOUND``; the register's read produces it and the
    tool forwards the code it was given, at scope-check time rather than after a write."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    _answer(by_name["risk.delete"], {"risk_id": "RK-CRANE", "expected_revision": 1})
    for attempt in (
        {"risk_id": "RK-CRANE", "expected_revision": 2},
        {"risk_id": "RK-CRANE", "expected_revision": 1},
    ):
        with pytest.raises(AIActionRuntimeError) as raised:
            _answer(by_name["risk.delete"], attempt)
        assert str(raised.value) == "RISK_NOT_FOUND", (attempt, raised.value)
        assert conn.execute("SELECT COUNT(*) FROM project_risk").fetchone()[0] == 0


def test_the_delete_accepts_no_field_that_could_restate_the_row() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    tool = by_name["risk.delete"]
    base = {"risk_id": "RK-CRANE", "expected_revision": 1}
    for payload, code in (
        (dict(base, title="Anything"), "RISK_DELETE_FIELD_NOT_ALLOWED"),
        (dict(base, impact=5), "RISK_DELETE_FIELD_NOT_ALLOWED"),
        (dict(base, status="closed"), "RISK_DELETE_FIELD_NOT_ALLOWED"),
        (dict(base, score=12), "RISK_DELETE_FIELD_NOT_ALLOWED"),
        (dict(base, tenant_id="T-2"), "RISK_DELETE_FIELD_NOT_ALLOWED"),
        ({"expected_revision": 1}, "RISK_DELETE_FIELD_REQUIRED"),
        ({"risk_id": "RK-CRANE"}, "RISK_DELETE_FIELD_REQUIRED"),
        ({"risk_id": "RK-CRANE", "expected_revision": True}, "INVALID_EXPECTED_RISK_REVISION"),
        ({"risk_id": "RK-CRANE", "expected_revision": "1"}, "INVALID_EXPECTED_RISK_REVISION"),
        ({"risk_id": "RK-CRANE", "expected_revision": 1, "reason": 3}, "RISK_DELETE_TEXT_FIELD_INVALID"),
    ):
        with pytest.raises(ValueError) as raised:
            tool.validate_payload(payload)
        assert str(raised.value) == code, (payload, raised.value)
    assert tool.input_schema["required"] == ["risk_id", "expected_revision"]
    assert set(tool.input_schema["properties"]) == {"risk_id", "expected_revision", "reason"}
    assert tool.input_schema["additionalProperties"] is False


def test_the_gateway_registers_the_delete_as_destructive_not_write() -> None:
    """The family's first ``delete`` verb, and the class is the Gateway's own translation
    (_SIDE_EFFECT_MAP at qoder_capability_registration.py:32-40), not a declaration here. It is the
    reason the side_effect census gains a class rather than a write."""

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    contract = register_tools_as_capabilities(CapabilityRegistry(), (by_name["risk.delete"],))[0]
    assert contract.capability_id == "risk.delete"
    assert contract.side_effect == "destructive", contract.side_effect
    assert contract.permission == "project.write"
    assert contract.revision_required is True
    assert contract.approval_mode == "human"
    assert contract.service_binding == "ai_action_runtime.propose:risk.delete"
    assert contract.supported_hosts == ("qoder", "internal")


def test_a_delete_whose_row_comes_back_fails_closed() -> None:
    """The after-write read is the only thing standing between this answer and a row that outlived
    its own deletion, so a register that answers RISK_NOT_FOUND on a ghost is refused."""

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    stored = _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))["risk"]
    ghost = _proxy_tools(conn, dependencies, lambda real: _RowSurvives(real, stored))
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(ghost["risk.delete"], {"risk_id": "RK-CRANE", "expected_revision": 1})
    assert str(raised.value) == "RISK_REGISTER_READ_BACK_FAILED", raised.value


def test_a_delete_with_no_audited_event_fails_closed() -> None:
    """Two deleted events for one approved proposal is as wrong as none: the guard asks for exactly
    one, attributed to this actor, at the revision the proposal named plus one."""

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    renamed = _store_tools(conn, dependencies, lambda real: _AuditRenamed(real, "updated"))
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(renamed["risk.delete"], {"risk_id": "RK-CRANE", "expected_revision": 1})
    assert str(raised.value) == "RISK_DELETE_AUDIT_READ_BACK_FAILED", raised.value


# -- the guards that watch the write happen ----------------------------------------------------


def test_a_create_read_back_that_disagrees_fails_closed() -> None:
    """The row was written; the assistant cannot show a row it cannot re-read the same way. Drifting
    the title on the second read is the only way to see the comparison run, so the mutant also proves
    the row stayed a single row."""

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    drifted = _drifted_tools(conn, dependencies, "title", "drifted elsewhere", 2)
    with pytest.raises(AIActionRuntimeError) as raised:
        with SQLiteTransactionManager(conn).transaction():
            _answer(drifted["risk.create"], dict(CREATE_PAYLOAD))
    assert str(raised.value) == "RISK_REGISTER_READ_BACK_FAILED", raised.value
    # Run inside the boundary the Gateway uses for an executed proposal (AIActionRuntime._transaction
    # at ai_action_runtime.py:555-556, taken around the call at :619) and the refusal unwinds the
    # INSERT on its way out -- SQLiteTransactionManager.transaction rolls back at transactions.py:73.
    # So a write the assistant could not confirm leaves no row behind for the window to trust.
    assert _answer(by_name["risk.register_read"], {})["risks"] == []
    # Control: the same journey on an undrifted register writes, under the same proposal key.
    assert _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))["kind"] == "risk_created"


def test_an_update_read_back_that_disagrees_fails_closed() -> None:
    """Three reads touch the row on the update journey (scope, merged, re-read); only the last one
    drifting proves the guard watches the write rather than the pre-check."""

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    drifted = _drifted_tools(conn, dependencies, "status", "monitoring", 3)
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(drifted["risk.update"], {
            "risk_id": "RK-CRANE", "expected_revision": 1, "status": "mitigating"})
    assert str(raised.value) == "RISK_REGISTER_READ_BACK_FAILED", raised.value


def test_an_update_whose_re_read_revision_did_not_move_fails_closed() -> None:
    """A write that reports success and a row that still carries the old revision is the worst answer
    the family could give, so the envelope refuses it even when every patched field agrees."""

    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    _answer(by_name["risk.create"], dict(CREATE_PAYLOAD))
    frozen = _drifted_tools(conn, dependencies, "revision", 1, 3)
    with pytest.raises(AIActionRuntimeError) as raised:
        _answer(frozen["risk.update"], {
            "risk_id": "RK-CRANE", "expected_revision": 1, "status": "mitigating"})
    assert str(raised.value) == "RISK_REVISION_DID_NOT_ADVANCE", raised.value


# -- composition ------------------------------------------------------------------------------


def test_the_risk_writes_reach_the_preview_composition(tmp_path) -> None:
    """Composition only.

    ``_assistant`` used to hand every grant ``operation="read"``, which made an executed write
    journey unreachable from this fixture; the grants now carry the verb each tool declares, so a
    write can be proposed and approved here. The end-to-end approved-write journey is exercised
    where it belongs - in the coaching file's gating test and the checker-run leg below - and this
    test keeps to proving the three risk writes compose on the preview runtime.
    """

    runtime, _, _, _ = _assistant(tmp_path, RISK_TOOL_NAMES)
    try:
        names = {tool.tool_name for tool in runtime.ai_action_tools}
        assert {"risk.create", "risk.update", "risk.delete"} <= names, sorted(names)
        for tool in runtime.ai_action_tools:
            if tool.tool_name in {"risk.create", "risk.update", "risk.delete"}:
                assert tool.requires_human_approval is True
    finally:
        _close(runtime)
