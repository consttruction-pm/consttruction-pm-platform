"""Tests for the compliance capability — roadmap Stage 3 item 4 (``check_compliance``).

The unit's whole claim is that the assistant can run the rule set that exists and refuses
the standards that do not, so the negative cases are the point: a DCMA request must come
back as an unmapped-standard refusal rather than as an integrity report wearing that name.
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_compliance_tools import (
    COMPLIANCE_TOOL_NAMES,
    RULE_SETS,
    build_compliance_dependencies,
    build_compliance_tools,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.ai_gateway import CapabilityRegistry
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.project_checker import CHECKS, CONTRACT_VERSION
from construction_pm.qoder_capability_registration import (
    canonical_permission_for,
    register_tools_as_capabilities,
)

TENANT_ID = "cubi-preview-tenant"
PROJECT_ID = "CUBI-REF-001"


def _tools(conn: sqlite3.Connection):
    dependencies = build_compliance_dependencies(
        connection=conn, authorization_policy=default_project_policy()
    )
    tools = build_compliance_tools(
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
        subject_id="admin-1",
        project_revision_id=project_revision_id,
        roles=roles,
    )


def test_the_checker_run_is_a_write_because_it_records_a_row() -> None:
    """``compliance.rule_set`` reads; ``compliance.run_checks`` writes the run it reports.

    ``ProjectCheckerApi.run`` ends in ``self.store.insert(document, ...)`` - the stored ``run_id``
    the answer carries is that row. Introducing the tool as a read put a persisting operation behind
    a no-approval, no-revision contract, which is the mismatch §2.D exists to close.
    """

    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    assert set(by_name) == set(COMPLIANCE_TOOL_NAMES)
    for tool in by_name.values():
        assert tool.resource_domain == "compliance"
        assert canonical_permission_for(tool.tool_name) == "project.read"
        if tool.tool_name == "compliance.run_checks":
            assert tool.action == "create"
            assert tool.requires_human_approval is True
        else:
            assert tool.action == "read"
            assert tool.requires_human_approval is False
        tool.validate()


def test_the_composition_refuses_a_checker_on_another_connection() -> None:
    """Negative control for the single-connection rule.

    A checker bound to a different database would store the report where nobody can
    open it, so the builder has to fail at boot rather than at the first question.
    """
    conn = sqlite3.connect(":memory:")
    dependencies = build_compliance_dependencies(
        connection=sqlite3.connect(":memory:"),
        authorization_policy=default_project_policy(),
    )
    with pytest.raises(AIActionRuntimeError) as refused:
        build_compliance_tools(
            dependencies=dependencies,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
            transaction_manager=SQLiteTransactionManager(conn),
        )
    assert str(refused.value) == "AI_ACTION_COMPLIANCE_TOOL_TRANSACTION_CONNECTION_MISMATCH"


def test_the_deployed_connection_is_composed_without_a_single_statement() -> None:
    """The CB-15 seam, measured where the deployment actually crosses it.

    ``production_runtime`` passes this builder the request-scoped proxy, which answers any
    statement with ``REQUEST_CONNECTION_MISSING`` while the WSGI app is still being assembled. So
    the claim is not that the Postgres store exists, it is that composing the tools over it runs
    nothing: no ``PRAGMA``, no DDL, no commit -- the relation arrives from migration step 63.
    """

    from construction_pm.project_checker_persistence import (
        PostgresProjectCheckerRunStore,
        SQLiteProjectCheckerRunStore,
    )
    from construction_pm.project_checker_sql import POSTGRES, SQLITE

    class _Proxy:
        def execute(self, sql, params=()):  # noqa: ANN001
            raise AssertionError(f"composition touched the request proxy: {sql}")

        def commit(self) -> None:
            raise AssertionError("composition committed")

    dependencies = build_compliance_dependencies(
        connection=_Proxy(), authorization_policy=default_project_policy()
    )
    assert isinstance(dependencies.checker.store, PostgresProjectCheckerRunStore)
    assert dependencies.checker.dialect == POSTGRES

    # Negative control on the other engine: there the register is created during composition,
    # because the assistant can be the first thing in a process to touch the table.
    conn = sqlite3.connect(":memory:")
    preview = build_compliance_dependencies(
        connection=conn, authorization_policy=default_project_policy()
    )
    assert isinstance(preview.checker.store, SQLiteProjectCheckerRunStore)
    assert preview.checker.dialect == SQLITE
    assert (
        conn.execute("SELECT count(*) FROM sqlite_master WHERE name = 'project_checker_runs'")
        .fetchone()[0]
        == 1
    )
    conn.close()


def test_the_deployed_builder_still_refuses_a_checker_on_another_engine() -> None:
    # The single-connection rule is about the object identity, not the engine: a Postgres store
    # handed to a SQLite transaction manager must fail the same way, or a deployed run would cite a
    # report written outside the transaction that commits it.
    class _Proxy:
        def execute(self, sql, params=()):  # noqa: ANN001
            return _Silent()

    class _Silent:
        def fetchall(self):
            return []

        def fetchone(self):
            return None

    conn = sqlite3.connect(":memory:")
    dependencies = build_compliance_dependencies(
        connection=_Proxy(), authorization_policy=default_project_policy()
    )
    with pytest.raises(AIActionRuntimeError) as refused:
        build_compliance_tools(
            dependencies=dependencies,
            idempotency_store=SQLiteAIActionExecutionIdempotencyStore(conn),
            transaction_manager=SQLiteTransactionManager(conn),
        )
    assert str(refused.value) == "AI_ACTION_COMPLIANCE_TOOL_TRANSACTION_CONNECTION_MISMATCH"
    conn.close()


def test_an_unmapped_standard_is_refused_and_never_substituted() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    run = by_name["compliance.run_checks"]
    for spelling in ("DCMA 14-point", "dcma_14_point", "DCMA 14 Point"):
        with pytest.raises(AIActionRuntimeError) as refused:
            run.validate_payload({"rule_set": spelling})
        assert str(refused.value) == "COMPLIANCE_RULE_SET_DCMA_14_POINT_UNMAPPED", spelling
    with pytest.raises(AIActionRuntimeError) as refused:
        run.validate_payload({"rule_set": "iso-19650"})
    assert str(refused.value) == "COMPLIANCE_RULE_SET_ISO_19650_UNMAPPED"
    # A name that is neither a standard nor the rule set is unsupported, not a silent default.
    with pytest.raises(AIActionRuntimeError) as refused:
        run.validate_payload({"rule_set": "whatever"})
    assert str(refused.value) == "COMPLIANCE_RULE_SET_UNSUPPORTED"


def test_the_supported_rule_set_is_the_checkers_contract_id() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    run = by_name["compliance.run_checks"]
    assert run.validate_payload({})["rule_set"] == CONTRACT_VERSION
    # The same id spelled with a dash instead of the contract's dot is the same request.
    assert (
        run.validate_payload({"rule_set": "cubi-project-checker-v1"})["rule_set"]
        == CONTRACT_VERSION
    )
    assert list(RULE_SETS) == [CONTRACT_VERSION]
    assert RULE_SETS[CONTRACT_VERSION]["checks"] == len(CHECKS) == 22


def test_only_the_checkers_three_groups_can_be_selected() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    run = by_name["compliance.run_checks"]
    validated = run.validate_payload({"groups": ["foreign_key", "unique_key"]})
    assert validated["groups"] == ("foreign_key", "unique_key")
    with pytest.raises(AIActionRuntimeError) as refused:
        run.validate_payload({"groups": ["dcma"]})
    assert str(refused.value) == "COMPLIANCE_GROUP_UNSUPPORTED"
    with pytest.raises(AIActionRuntimeError) as refused:
        run.validate_payload({"groups": []})
    assert str(refused.value) == "COMPLIANCE_GROUP_LIST_INVALID"
    with pytest.raises(AIActionRuntimeError) as refused:
        run.validate_payload({"project_ids": ["elsewhere"]})
    assert str(refused.value) == "COMPLIANCE_RUN_PAYLOAD_INVALID"


def test_scope_is_taken_from_the_session_and_the_permission_from_the_policy() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, dependencies = _tools(conn)
    run = by_name["compliance.run_checks"]
    payload = dict(run.validate_payload({}))

    with pytest.raises(AIActionRuntimeError) as refused:
        run.validate_scope(payload, _context(roles=frozenset()))
    assert str(refused.value) == "COMPLIANCE_NOT_AUTHORIZED"

    # A reader is authorized, but an empty deployment holds no such project: the run is
    # refused as unknown instead of answering with a clean bill of health.
    with pytest.raises(AIActionRuntimeError) as refused:
        run.validate_scope(payload, _context())
    assert str(refused.value) == "COMPLIANCE_PROJECT_UNKNOWN"

    with pytest.raises(AIActionRuntimeError) as refused:
        run.validate_scope(payload, _context(project_id=""))
    assert str(refused.value) == "COMPLIANCE_PROJECT_SCOPE_REQUIRED"

    with pytest.raises(AIActionRuntimeError) as refused:
        run.validate_scope(payload, _context(project_id="p", project_revision_id="x"))
    assert str(refused.value) == "COMPLIANCE_PROJECT_REVISION_INVALID"


def test_the_gateway_registers_each_compliance_tool_on_its_own_class() -> None:
    conn = sqlite3.connect(":memory:")
    by_name, _ = _tools(conn)
    for tool in by_name.values():
        registered = register_tools_as_capabilities(CapabilityRegistry(), (tool,))
        contract = registered[0]
        if tool.tool_name == "compliance.run_checks":
            assert contract.side_effect == "write"
            assert contract.approval_mode == "human"
            assert contract.revision_required is True
            assert contract.idempotent is False
            assert contract.service_binding == f"ai_action_runtime.propose:{tool.tool_name}"
        else:
            assert contract.side_effect == "none"
            assert contract.approval_mode == "none"
            assert contract.revision_required is False
            assert contract.idempotent is True
            assert contract.service_binding == f"ai_action_runtime.read:{tool.tool_name}"


def test_the_connector_qoder_launches_discovers_both(tmp_path, monkeypatch) -> None:
    """The stdio entry point, not a test-built server.

    A capability the plugin cannot list is a capability the engineer never sees, so the
    registration is proved on the composition ``python -m construction_pm.mcp_server_cli``
    actually runs.
    """

    from construction_pm import mcp_server_cli

    captured: dict[str, object] = {}

    def _capture(connector, config=None, **kwargs) -> None:
        # ``main`` hands the loop a factory now, so the bundle is resolved here the way
        # ``MCPServer._resolve_connector`` resolves it: no registry exists until it is called.
        bundle = connector() if callable(connector) else {"gateway": connector}
        captured["gateway"] = bundle["gateway"]
        captured["config"] = bundle["config"]

    monkeypatch.setenv("CUBI_MCP_DB", str(tmp_path / "cubi-mcp.db"))
    monkeypatch.delenv("CUBI_PUBLIC_ORIGIN", raising=False)
    monkeypatch.setattr(mcp_server_cli, "run_mcp_server", _capture)
    mcp_server_cli.main()
    ids = {contract.capability_id for contract in captured["gateway"].registry.snapshot()}
    assert set(COMPLIANCE_TOOL_NAMES) <= ids, sorted(ids)


def _assistant(tmp_path, checker_clock=None):
    import os

    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    runtime = open_preview_runtime(str(tmp_path / "preview.sqlite3"), reset=True)
    admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
    revision = str(runtime.store.get_for_tenant(TENANT_ID, PROJECT_ID).revision)
    # The grant carries the operation the tool's own contract declares. A checker run is recorded,
    # so ``compliance.run_checks`` asks for ``create`` here; hard-coding ``read`` would have the
    # fixture approve a classification the tool no longer claims.
    actions = {tool.tool_name: tool.action for tool in runtime.ai_action_tools}
    grants = tuple(
        AIActionPermissionGrant(
            subject_id="admin-1",
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            project_revision_id=revision,
            resource_domain="compliance",
            operation=actions[name],
            tool_name=name,
        )
        for name in COMPLIANCE_TOOL_NAMES
    )
    tools = list(runtime.ai_action_tools)
    if checker_clock is not None:
        # ``run_id_for`` hashes the generation time to the second, so a reproducibility claim
        # about "a retry inside the same second" cannot be measured against the wall clock:
        # on a loaded machine the retry lands in the next second and the register gains a row.
        # Rebuilding the two compliance tools over a pinned clock states the precondition the
        # assertion actually depends on instead of hoping the machine is fast.
        tools = [t for t in tools if t.tool_name not in COMPLIANCE_TOOL_NAMES]
        tools.extend(
            build_compliance_tools(
                dependencies=build_compliance_dependencies(
                    connection=runtime.connection,
                    authorization_policy=default_project_policy(),
                    clock=checker_clock,
                ),
                idempotency_store=SQLiteAIActionExecutionIdempotencyStore(
                    runtime.connection
                ),
                transaction_manager=SQLiteTransactionManager(runtime.connection),
            )
        )
    action_store = SQLiteAIActionRuntimeStore(runtime.connection)
    action_runtime = AIActionRuntime(
        store=action_store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
        audit_sink=action_store,
        tools=tools,
        transaction_manager=SQLiteTransactionManager(runtime.connection),
    )
    context = AIActionRuntimeContext(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        subject_id="admin-1",
        project_revision_id=revision,
        roles=frozenset({"project_admin"}),
        session_id=admin.session_id,
    )
    from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator

    return (
        runtime,
        AIAssistantTurnOrchestrator(action_runtime=action_runtime),
        context,
        action_runtime,
    )


def _ask(action_runtime, orchestrator, context, tool_name: str, payload: dict | None = None):
    """Drive one turn to its answer, approving it when the tool's contract asks a human.

    A tool that records something - a coaching journal version, a checker run - comes back as
    ``action_proposal`` rather than ``answer``, so the fixture has to decide and execute it. Reading
    the kind instead of assuming it keeps the helper correct on both sides of a reclassification.
    """
    message = f"/{tool_name} " + json.dumps(payload or {})
    turn = orchestrator.turn(context, user_message=message, language="en")
    if turn.kind == "answer":
        assert turn.proposal is not None, turn
        return dict(turn.proposal.result or {})
    assert turn.kind == "action_proposal", turn
    proposal_id = turn.proposal.proposal.proposal_id
    assert action_runtime.decide(context, proposal_id, approved=True).status == "approved"
    executed = action_runtime.execute(context, proposal_id)
    assert executed.status == "executed", executed
    return dict(executed.result or {})


def test_the_compliance_surface_reaches_the_native_assistant_composition(tmp_path) -> None:
    runtime, _, _, _ = _assistant(tmp_path)
    try:
        names = {tool.tool_name for tool in runtime.ai_action_tools}
        assert set(COMPLIANCE_TOOL_NAMES) <= names, sorted(names)
    finally:
        import os

        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()


def test_the_assistant_reads_the_rule_set_and_names_the_unmapped_standards(tmp_path) -> None:
    runtime, orchestrator, context, action_runtime = _assistant(tmp_path)
    try:
        result = _ask(action_runtime, orchestrator, context, "compliance.rule_set")
        assert result["contract_version"] == "ai-compliance-rule-set.v1"
        assert result["requested_rule_set"]["id"] == CONTRACT_VERSION
        assert result["requested_rule_set"]["standard_mapping"] == "none"
        assert result["check_count"] == len(CHECKS)
        assert result["sql_included"] is False
        assert all("sql" not in check for check in result["checks"])
        assert {check["check_id"] for check in result["checks"]} == {
            check.check_id for check in CHECKS
        }
        # Business-rule checks answer to a Help citation; structural ones answer to the
        # schema. The tool carries whichever the checker has, and invents nothing: the
        # cited set here must be exactly the cited set in the source of truth.
        assert all(
            check["basis"].strip() for check in result["checks"] if check["group"] == "business_rule"
        )
        assert {check["check_id"] for check in result["checks"] if check["basis"].strip()} == {
            check.check_id for check in CHECKS if check.basis.strip()
        }
        # The refusal vocabulary is published before anyone has to be refused.
        assert "dcma-14-point" in result["unmapped_standards"]
        assert result["open_decision_topics"]
        full = _ask(action_runtime, orchestrator, context, "compliance.rule_set", {"detail": "full"})
        assert all(check["sql"].strip() for check in full["checks"])
        assert isinstance(full["open_decision_topics"][0], dict)
    finally:
        import os

        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()


def test_a_standard_question_is_refused_instead_of_answered_with_integrity_counts(tmp_path) -> None:
    """The acceptance boundary, proved from the assistant rather than from a unit call.

    The orchestrator lets a precondition refusal surface as its verbatim code, which the
    route turns into a 400; what matters here is that the run never starts, so there is no
    integrity report that could be delivered under a DCMA name.
    """

    import os

    from construction_pm.application.authorization import default_project_policy
    from construction_pm.backend_p0.models import BackendScope

    runtime, orchestrator, context, action_runtime = _assistant(tmp_path)
    try:
        with pytest.raises(AIActionRuntimeError) as refused:
            orchestrator.turn(
                context,
                user_message="/compliance.run_checks " + json.dumps({"rule_set": "DCMA 14-point"}),
                language="en",
            )
        assert str(refused.value) == "COMPLIANCE_RULE_SET_DCMA_14_POINT_UNMAPPED"
        checker = build_compliance_dependencies(
            connection=runtime.connection, authorization_policy=default_project_policy()
        ).checker
        scope = BackendScope(TENANT_ID, PROJECT_ID, int(context.project_revision_id))
        assert checker.list_runs(scope)["runs"] == []
    finally:
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()


def test_the_run_answers_from_the_register_and_is_reproducible(tmp_path) -> None:
    from datetime import datetime, timedelta, timezone

    # One pinned second for the assistant's runs, five minutes back for the seeded row.
    moment = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)
    runtime, orchestrator, context, action_runtime = _assistant(tmp_path, checker_clock=lambda: moment)
    try:
        first = _ask(action_runtime, orchestrator, context, "compliance.run_checks")
        assert first["contract_version"] == "ai-compliance-check.v1"
        assert first["rule_set"]["id"] == CONTRACT_VERSION
        assert first["project_id"] == PROJECT_ID
        assert first["options"]["groups"] == [
            "business_rule",
            "foreign_key",
            "unique_key",
        ]
        # Every rule in the contract is offered; on a store that lacks a table the run
        # says so as ``table_absent`` rather than counting the check as having run.
        assert first["totals"]["checks_selected"] == len(CHECKS)
        assert first["totals"]["checks_skipped"] == 0
        assert (
            first["totals"]["checks_run"] + first["totals"]["checks_not_run"]
            == first["totals"]["checks_selected"]
        )
        assert first["totals"]["checks_not_run"] == sum(
            1 for check in first["checks"] if check["status"] == "table_absent"
        )
        assert len(first["digest"]) == 64
        assert first["run_id"].startswith("pc-")
        assert first["report_html_path"].endswith("/report.html")
        assert PROJECT_ID in first["report_html_path"]
        assert first["read_back"]["verified"] is True
        assert first["read_back"]["digest"] == first["digest"]
        assert first["prior_run_with_same_findings"] is None
        assert first["findings_excerpt_truncated"] in (True, False)
        assert len(first["findings_excerpt"]) <= 40
        assert "DCMA" in first["standards_note"]
        assert first["provenance"]["service"] == "project-checker-api"
        assert first["provenance"]["service_contract"] == CONTRACT_VERSION
        assert first["summary"]

        # The stored run is the dialog's own artifact: opening it by id returns the same
        # digest the assistant cited, so the two surfaces cannot diverge.
        checker = build_compliance_dependencies(
            connection=runtime.connection, authorization_policy=default_project_policy()
        ).checker
        from construction_pm.backend_p0.models import BackendScope

        scope = BackendScope(TENANT_ID, PROJECT_ID, int(context.project_revision_id))
        stored = checker.open_run(scope, first["run_id"])
        assert stored["digest"] == first["digest"]
        assert checker.report_html(scope, first["run_id"]).startswith("<")

        # A retry inside the same second meets the register's idempotent insert, so the
        # assistant cites the report it already stored instead of presenting a copy of it.
        second = _ask(action_runtime, orchestrator, context, "compliance.run_checks")
        assert second["digest"] == first["digest"]
        assert second["run_id"] == first["run_id"]
        assert second["prior_run_with_same_findings"] is None
        assert len(checker.list_runs(scope)["runs"]) == 1

        # The same state checked a minute earlier is the same findings under a different id.
        # The answer points at that stored report rather than calling this a new result.
        from construction_pm.project_checker_api import RunRequest

        earlier = build_compliance_dependencies(
            connection=runtime.connection,
            authorization_policy=default_project_policy(),
            clock=lambda: moment - timedelta(minutes=5),
        ).checker
        seeded = earlier.run(scope, RunRequest(project_ids=(PROJECT_ID,)), actor_user_id="admin-1")
        assert seeded["digest"] == first["digest"]
        assert seeded["run_id"] != first["run_id"]
        third = _ask(action_runtime, orchestrator, context, "compliance.run_checks")
        assert third["digest"] == first["digest"]
        assert third["run_id"] == first["run_id"]
        assert third["prior_run_with_same_findings"] == seeded["run_id"]
        # Two rows for three assistant runs and one seeded run: the same-second retries met the
        # register's idempotent insert instead of adding copies of one report.
        assert len(checker.list_runs(scope)["runs"]) == 2, checker.list_runs(scope)["runs"]
    finally:
        import os

        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()


def test_group_selection_narrows_the_report_not_the_vocabulary(tmp_path) -> None:
    runtime, orchestrator, context, action_runtime = _assistant(tmp_path)
    try:
        only_fk = _ask(action_runtime, orchestrator, context, "compliance.run_checks", {"groups": ["foreign_key"]})
        assert only_fk["options"]["groups"] == ["foreign_key"]
        assert {check["group"] for check in only_fk["checks"]} == {"foreign_key"}
        assert only_fk["totals"]["checks_selected"] == len(
            [check for check in CHECKS if check.group == "foreign_key"]
        )
        # "Priority Checks Only" is the checker's own published threshold, and the tool
        # narrows the report while still describing the whole vocabulary.
        threshold = _ask(action_runtime, orchestrator, context, "compliance.rule_set")["priority_threshold"]
        priority = _ask(action_runtime, orchestrator, context, "compliance.run_checks", {"priority_only": True})
        assert priority["options"]["priority_only"] is True
        assert all(check["severity"] < threshold for check in priority["checks"])
        assert priority["totals"]["checks_skipped"] == len(
            [check for check in CHECKS if check.severity >= threshold]
        )
        assert priority["totals"]["checks_selected"] == len(
            [check for check in CHECKS if check.severity < threshold]
        )
        assert priority["rule_set"]["checks"] == len(CHECKS)
        assert len(priority["checks"]) < len(CHECKS)
    finally:
        import os

        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
        runtime.close()
