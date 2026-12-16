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


def test_both_risk_tools_are_reads_over_the_risk_domain() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    assert set(by_name) == set(RISK_TOOL_NAMES)
    for tool in by_name.values():
        assert tool.action == "read"
        assert tool.resource_domain == "risk"
        assert tool.requires_human_approval is False
        assert canonical_permission_for(tool.tool_name) == "project.read"
        tool.validate()


def test_the_gateway_registers_both_as_host_discoverable_reads() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    for tool in by_name.values():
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
    grants = tuple(
        AIActionPermissionGrant(
            subject_id="admin-1",
            tenant_id=PREVIEW_TENANT_ID,
            project_id=PREVIEW_PROJECT_ID,
            project_revision_id=revision,
            resource_domain=name.split(".")[0],
            operation="read",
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

    return runtime, AIAssistantTurnOrchestrator(action_runtime=action_runtime), context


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
    runtime, _, _ = _assistant(tmp_path, (*RISK_TOOL_NAMES, *COMPLIANCE_TOOL_NAMES))
    try:
        names = {tool.tool_name for tool in runtime.ai_action_tools}
        assert set(RISK_TOOL_NAMES) <= names, sorted(names)
    finally:
        _close(runtime)


def test_the_assistant_reads_the_real_register_and_identifies_from_it(tmp_path) -> None:
    runtime, orchestrator, context = _assistant(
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
            _ask(orchestrator, context, "compliance.run_checks", {})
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


def test_the_connector_qoder_launches_discovers_both(tmp_path, monkeypatch) -> None:
    """The stdio entry point, not a test-built server.

    A risk capability the plugin cannot list is one the engineer never sees, so discovery is
    proved on the composition ``python -m construction_pm.mcp_server_cli`` actually runs.
    """

    from construction_pm import mcp_server_cli

    captured: dict[str, object] = {}

    def _capture(gateway, config, **kwargs) -> None:
        captured["gateway"] = gateway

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
