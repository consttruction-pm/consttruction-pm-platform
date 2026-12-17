"""The §5 report capabilities driven against the real report register.

No case here stubs ``ReportAPI``: the tools are built over a live ``SQLiteReportStore``
and an ``AuthoritativeReportDataset`` reading the same ``activity_master`` rows the
schedule surface writes. A report whose figures came from a mock is exactly what the
brief forbids ("all report calculations must use actual authorized project data"), so
every expected number in this file is a value that was written to a table first.
"""
from __future__ import annotations

import base64
import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_report_intelligence_tools import (
    REPORT_TOOL_NAMES,
    ReportToolDependencies,
    build_report_intelligence_tools,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.application.authorization import (
    ACCOUNT_PRO_USER,
    ACCESS_LEVEL_READ,
    ACCESS_LEVEL_WRITE,
    AuthorizationContext,
    Permission,
    RoleBasedAuthorizationPolicy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.qoder_capability_registration import (
    CANONICAL_CAPABILITY_PERMISSIONS,
    register_tools_as_capabilities,
)
from construction_pm.ai_gateway import CapabilityRegistry
from construction_pm.report_api import ReportAPI
from construction_pm.report_application import (
    AuthoritativeReportDataset,
    ReportApplicationService,
)
from construction_pm.report_export import REPORT_EXPORT_FORMATS
from construction_pm.report_persistence import ReportDefinition, SQLiteReportStore
from construction_pm.report_parameters import ReportParameterBinding
from construction_pm.scheduling.activity import ActivityStatus
from construction_pm.scheduling.time_duration import DurationUnit


TENANT = "tenant-report-tools"
PROJECT = "project-report-tools"
OTHER_PROJECT = "project-report-other"
REVISION = 1

PLANNER = frozenset({Permission.PROJECT_READ, Permission.PROJECT_WRITE})
NOBODY: frozenset[Permission] = frozenset()

POLICY = RoleBasedAuthorizationPolicy({"planner": PLANNER, "stranger": NOBODY})


def _scope(project: str = PROJECT, revision: int = REVISION) -> BackendScope:
    return BackendScope(TENANT, project, revision)


def _activity(activity_id: str, *, status: ActivityStatus, days: int, start: date) -> ActivityMaster:
    return ActivityMaster(
        scope=_scope(),
        activity_id=activity_id,
        duration_value=Decimal(days),
        duration_unit=DurationUnit.WORKING_DAY,
        actual_start=start,
        name=f"{activity_id} pour",
        status=status,
        percent_complete=50.0 if status is not ActivityStatus.COMPLETED else 100.0,
    )


@dataclass
class _Grant:
    """The duck-typed membership row :meth:`AuthorizationContext.with_grant` reads."""

    level: str = ACCESS_LEVEL_READ
    is_owner: bool = False
    can_manage_members: bool = False
    can_manage_settings: bool = False


class _FakeAccess:
    """A membership store whose answer can be changed between two invokes.

    Keyed by ``(project_id, user_id)`` like the real one: a row on one project says
    nothing about another, and a test that ignored the project would hide a leak.
    """

    def __init__(self, grants: dict[tuple[str, str], object | None]) -> None:
        self.grants = grants
        self.calls: list[tuple[str, str, str]] = []

    def grant_for(self, tenant_id: str, project_id: str, user_id: str) -> object | None:
        self.calls.append((tenant_id, project_id, user_id))
        return self.grants.get((project_id, user_id))


def _definition(report_id: str = "RPT-DAILY", *, bind_status: bool = False) -> ReportDefinition:
    return ReportDefinition(
        tenant_id=TENANT,
        project_id=PROJECT,
        report_id=report_id,
        name="Activity register",
        subject="activities",
        columns=("activity_id", "name", "status", "duration", "percent_complete"),
        description="Stored activities with duration.",
        parameters=(
            (ReportParameterBinding(key="status"),) if bind_status else ()
        ),
    )


def _seeded_auth(user_id: str = "planner-1"):
    """The compatibility shape: a pre-decision session carrying its role token.

    The register authorizes it from ``POLICY``; the tool-driven cases below carry a
    membership row instead, which is what an authenticated CUBI account has.
    """

    return AuthorizationContext(
        tenant_id=TENANT,
        project_id=PROJECT,
        user_id=user_id,
        roles=frozenset({"planner"}),
    )


@pytest.fixture()
def env():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    transaction_manager = SQLiteTransactionManager(connection)
    activities = SQLiteActivityMasterRepository(connection)
    activities.save(_activity("A-1", status=ActivityStatus.IN_PROGRESS, days=5, start=date(2026, 11, 2)))
    activities.save(_activity("A-2", status=ActivityStatus.COMPLETED, days=3, start=date(2026, 10, 20)))
    activities.save(_activity("A-3", status=ActivityStatus.NOT_STARTED, days=8, start=date(2026, 11, 9)))
    store = SQLiteReportStore(connection)
    store.initialize()
    api = ReportAPI(
        ReportApplicationService(
            store,
            AuthoritativeReportDataset(activities, object(), object()),
            POLICY,
            transaction_manager,
        )
    )
    access = _FakeAccess(
        {
            (PROJECT, "planner-1"): _Grant(level=ACCESS_LEVEL_WRITE),
            (PROJECT, "reader-1"): _Grant(level=ACCESS_LEVEL_READ),
            (PROJECT, "stranger-1"): None,
        }
    )
    tools = {
        tool.tool_name: tool
        for tool in build_report_intelligence_tools(
            dependencies=ReportToolDependencies(
                report_api=api, authorization_policy=POLICY, project_access=access
            ),
            idempotency_store=None,
            transaction_manager=None,
        )
    }
    created = api.create_definition(
        _definition(),
        idempotency_key="seed-report",
        context=_seeded_auth(),
        actor_id="planner-1",
        occurred_at=datetime(2026, 11, 10, 8, 0, tzinfo=timezone.utc),
    )
    assert created["report_id"] == "RPT-DAILY", created
    yield {
        "api": api,
        "tools": tools,
        "access": access,
        "activities": activities,
        "connection": connection,
        "transaction_manager": transaction_manager,
    }
    connection.close()


def _context(
    user_id: str = "planner-1",
    role: str = "planner",
    project: str = PROJECT,
    revision: str = str(REVISION),
):
    return AIActionRuntimeContext(
        subject_id=user_id,
        tenant_id=TENANT,
        project_id=project,
        project_revision_id=revision,
        roles=frozenset({role}),
        # An authenticated CUBI account is a Pro User, so its permissions come from
        # the membership row of this project rather than from a role token.
        account_type=ACCOUNT_PRO_USER,
    )


def invoke(env, name: str, payload: dict, ctx=None):
    """Validate then execute one tool, in the order the runtime would."""

    tool = env["tools"][name]
    ctx = ctx or _context()
    validated = tool.validate_payload(payload)
    proposal = AIActionProposal(
        tenant_id=ctx.tenant_id,
        project_id=ctx.project_id,
        proposal_id=f"prop-{name}",
        tool_name=name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=ctx.subject_id,
        project_revision_id=ctx.project_revision_id,
        resource_domain=tool.resource_domain,
    )
    proposal.validate()
    return tool.execute(validated, proposal, f"idem-{name}", ctx)


def _run(env, payload: dict | None = None, **ctx_kwargs):
    return invoke(env, "report.run", {"report_id": "RPT-DAILY", **(payload or {})}, _context(**ctx_kwargs))


# ---------------------------------------------------------------------------
# the surface itself
# ---------------------------------------------------------------------------


def test_the_seven_report_capabilities_are_registered_as_gateway_contracts() -> None:
    connection = sqlite3.connect(":memory:")
    store = SQLiteReportStore(connection)
    store.initialize()
    api = ReportAPI(
        ReportApplicationService(
            store,
            AuthoritativeReportDataset(object(), object(), object()),
            POLICY,
            SQLiteTransactionManager(connection),
        )
    )
    tools = build_ai_action_tools(
        idempotency_store=None,
        transaction_manager=None,
        report_intelligence=ReportToolDependencies(report_api=api, authorization_policy=POLICY),
    )
    assert [tool.tool_name for tool in tools] == list(REPORT_TOOL_NAMES)
    registry = CapabilityRegistry()
    contracts = {
        contract.capability_id: contract
        for contract in register_tools_as_capabilities(registry, tools)
    }

    for name in REPORT_TOOL_NAMES:
        contract = contracts[name]
        # The assistant must see the id the registry documents, verbatim, and the
        # permission Engineering actually decides on.
        assert contract.capability_id == name
        assert contract.permission == CANONICAL_CAPABILITY_PERMISSIONS[name] == "project.read"
        assert "qoder" in contract.supported_hosts
        assert contract.input_schema["additionalProperties"] is False

    # A run stores an immutable snapshot, so it is a mutation even though the
    # permission is a read one: it needs a pinned revision and a human approver.
    run = contracts["report.run"]
    assert (run.side_effect, run.approval_mode, run.revision_required) == (
        "write",
        "human",
        True,
    )
    assert run.service_binding == "ai_action_runtime.propose:report.run"
    for name in set(REPORT_TOOL_NAMES) - {"report.run"}:
        read = contracts[name]
        assert read.side_effect == "none"
        assert read.revision_required is False
        assert read.service_binding == f"ai_action_runtime.read:{name}"


def test_the_catalogue_names_the_parameters_a_run_may_receive(env) -> None:
    catalogue = invoke(env, "report.catalogue", {})
    assert catalogue["contract_version"] == "p6-report-api.v1"
    subjects = {item["subject"] for item in catalogue["subjects"]}
    assert subjects == {"activities", "resources", "risks"}
    activity_subject = next(item for item in catalogue["subjects"] if item["subject"] == "activities")
    assert {field["key"] for field in activity_subject["fields"]} >= {"activity_id", "status"}
    parameterised = next(
        item for item in catalogue["parameters"] if item["subject"] == "activities"
    )
    assert {item["key"] for item in parameterised["parameters"]} == {
        "status",
        "activity_type",
        "actual_start_from",
        "actual_start_to",
    }
    # The formats are the renderer's own list, so the tool cannot advertise one it
    # would refuse.
    assert set(catalogue["export_formats"]) == set(REPORT_EXPORT_FORMATS)


def test_definitions_are_discovered_and_read_per_project(env) -> None:
    listed = invoke(env, "report.list_definitions", {})
    assert [item["report_id"] for item in listed["reports"]] == ["RPT-DAILY"]
    assert listed["reports"][0]["subject"] == "activities"

    narrowed = invoke(env, "report.list_definitions", {"subject": "resources"})
    assert narrowed["reports"] == []

    one = invoke(env, "report.read_definition", {"report_id": "RPT-DAILY"})
    assert one["columns"] == [
        "activity_id",
        "name",
        "status",
        "duration",
        "percent_complete",
    ]

    missing = invoke(env, "report.read_definition", {"report_id": "RPT-NOPE"})
    assert missing["category"] == "validation"
    assert missing["code"] == "REPORT_NOT_FOUND"


# ---------------------------------------------------------------------------
# real data, not invented data
# ---------------------------------------------------------------------------


def test_a_run_answers_with_the_rows_stored_in_the_activity_master(env) -> None:
    run = _run(env)
    assert run["contract_version"] == "p6-report-api.v1"
    assert run["report_revision"] == 1
    assert run["row_count"] == 3
    assert run["generated_by"] == "planner-1"
    assert run["project_revision"] == REVISION
    rows = {row["activity_id"]: row for row in run["rows"]}
    assert set(rows) == {"A-1", "A-2", "A-3"}
    # Values come from the repository: the duration string is what the stored
    # DurationUnit renders, and the percentage is the stored number, not a model's
    # estimate.
    assert rows["A-1"]["duration"] == "5 working-day"
    assert rows["A-1"]["status"] == "In Progress"
    assert rows["A-2"]["percent_complete"] == 100.0
    assert rows["A-1"]["name"] == "A-1 pour"


def test_a_bound_parameter_narrows_the_run_to_the_matching_rows(env) -> None:
    env["api"].create_definition(
        _definition("RPT-FILTERED", bind_status=True),
        idempotency_key="seed-filtered",
        context=_seeded_auth(),
        actor_id="planner-1",
        occurred_at=datetime(2026, 11, 10, 8, 1, tzinfo=timezone.utc),
    )
    run = invoke(
        env,
        "report.run",
        {"report_id": "RPT-FILTERED", "parameters": {"status": "Completed"}},
    )
    assert run["row_count"] == 1
    assert run["rows"][0]["activity_id"] == "A-2"
    assert run["parameters"] == {"status": "Completed"}
    assert run["parameter_sources"] == {"status": "explicit"}


def test_an_unbound_parameter_refuses_the_run_and_stores_nothing(env) -> None:
    refused = _run(env, {"parameters": {"status": "Completed"}})
    assert refused["code"] == "REPORT_PARAMETER_UNKNOWN"
    runs = invoke(env, "report.list_runs", {"report_id": "RPT-DAILY"})
    assert runs["runs"] == []


def test_a_default_binding_fills_the_filter_the_engineer_left_out(env) -> None:
    env["api"].create_definition(
        ReportDefinition(
            tenant_id=TENANT,
            project_id=PROJECT,
            report_id="RPT-DEFAULT",
            name="Completed work only",
            subject="activities",
            columns=("activity_id", "status"),
            parameters=(
                ReportParameterBinding(key="status", default="Completed"),
            ),
        ),
        idempotency_key="seed-default",
        context=_seeded_auth(),
        actor_id="planner-1",
        occurred_at=datetime(2026, 11, 10, 8, 2, tzinfo=timezone.utc),
    )
    run = invoke(env, "report.run", {"report_id": "RPT-DEFAULT"})
    # The value came from the stored binding, and the snapshot says so, so a later
    # reader can tell a filter the engineer chose from one the definition carried.
    assert run["parameters"] == {"status": "Completed"}
    assert run["parameter_sources"] == {"status": "default"}
    assert [row["activity_id"] for row in run["rows"]] == ["A-2"]


def test_a_nested_filter_value_never_reaches_the_register(env) -> None:
    with pytest.raises(AIActionRuntimeError, match="REPORT_TOOL_PARAMETERS_INVALID"):
        invoke(
            env,
            "report.run",
            {"report_id": "RPT-DAILY", "parameters": {"status": ["Completed"]}},
        )


def test_a_run_is_immutable_after_the_definition_changes(env) -> None:
    first = _run(env)
    run_id = first["run_id"]
    env["api"].update_definition(
        ReportDefinition(
            tenant_id=TENANT,
            project_id=PROJECT,
            report_id="RPT-DAILY",
            name="Activity register v2",
            subject="activities",
            columns=("activity_id", "name"),
        ),
        expected_revision=1,
        context=_seeded_auth(),
        actor_id="planner-1",
        occurred_at=datetime(2026, 11, 11, 8, 0, tzinfo=timezone.utc),
    )
    read_back = invoke(env, "report.read_run", {"report_id": "RPT-DAILY", "run_id": run_id})
    # The snapshot keeps the columns and rows of the revision it was generated
    # against, so an engineer comparing two runs compares the data, not the definition.
    assert read_back["report_revision"] == 1
    assert read_back["columns"] == [
        "activity_id",
        "name",
        "status",
        "duration",
        "percent_complete",
    ]
    assert read_back["rows"] == first["rows"]

    listed = invoke(env, "report.list_runs", {"report_id": "RPT-DAILY"})
    assert [item["run_id"] for item in listed["runs"]] == [run_id]
    assert "rows" not in listed["runs"][0]


@pytest.mark.parametrize("export_format", list(REPORT_EXPORT_FORMATS))
def test_each_export_format_returns_the_rendered_document(env, export_format: str) -> None:
    run = _run(env)
    exported = invoke(
        env,
        "report.export_run",
        {"report_id": "RPT-DAILY", "run_id": run["run_id"], "format": export_format},
    )
    assert exported["kind"] == "report_export_document"
    assert exported["format"] == export_format
    assert exported["row_count"] == 3
    assert exported["filename"].endswith(f".{export_format}")
    raw = base64.b64decode(exported["body_base64"])
    assert len(raw) == exported["byte_length"] > 0
    assert exported["content_sha256"] == hashlib.sha256(raw).hexdigest()
    # The plugin must not describe a table as a chart: the pipeline renders none.
    assert exported["charts"] == "UNSUPPORTED_IN_REPORT_PIPELINE"
    if export_format == "csv":
        text = raw.decode("utf-8-sig")
        assert text.splitlines()[0].startswith("Activity ID")
        assert "A-2 pour" in text


def test_generate_custom_report_runs_through_the_assistant_journey(env) -> None:
    """The roadmap capability generate_custom_report, end to end.

    Configure parameters, generate the persisted report through the real
    assistant journey (message -> proposal -> human approval -> execution) and
    export the stored run through the supported path. Charts are refused by the
    pipeline and the export says so instead of describing a table as a chart.
    """
    from construction_pm.ai_action_activity_tools import (
        SQLiteAIActionExecutionIdempotencyStore,
    )
    from construction_pm.ai_action_boundary import (
        AIActionPermissionGrant,
        UserConfiguredAIActionPermissionAdapter,
    )
    from construction_pm.ai_action_runtime import (
        AIActionRuntime,
        SQLiteAIActionRuntimeStore,
    )
    from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator

    connection = env["connection"]
    grants = (
        AIActionPermissionGrant(
            subject_id="planner-1",
            tenant_id=TENANT,
            project_id=PROJECT,
            project_revision_id=str(REVISION),
            resource_domain="report",
            operation="execute",
            tool_name="report.run",
        ),
        AIActionPermissionGrant(
            subject_id="planner-1",
            tenant_id=TENANT,
            project_id=PROJECT,
            project_revision_id=str(REVISION),
            resource_domain="report",
            operation="read",
            tool_name="report.read_run",
        ),
        AIActionPermissionGrant(
            subject_id="planner-1",
            tenant_id=TENANT,
            project_id=PROJECT,
            project_revision_id=str(REVISION),
            resource_domain="report",
            operation="read",
            tool_name="report.export_run",
        ),
    )
    action_store = SQLiteAIActionRuntimeStore(connection)
    runtime = AIActionRuntime(
        store=action_store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(lambda: grants),
        audit_sink=action_store,
        tools=list(env["tools"].values()),
        transaction_manager=env["transaction_manager"],
    )
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=runtime)
    ctx = _context()

    turn = orchestrator.turn(
        ctx,
        user_message='/report.run {"report_id": "RPT-DAILY", "parameters": {}}',
        language="en",
    )
    assert turn.kind == "action_proposal", turn
    assert turn.proposal is not None, turn
    approved = runtime.decide(ctx, turn.proposal.proposal.proposal_id, approved=True)
    assert approved.status == "approved"
    executed = runtime.execute(ctx, turn.proposal.proposal.proposal_id)
    assert executed.status == "executed"
    run = dict(executed.result or {})
    assert run["contract_version"] == "p6-report-api.v1"
    assert run["row_count"] == 3
    assert run["generated_by"] == "planner-1"
    run_id = run["run_id"]

    export_turn = orchestrator.turn(
        ctx,
        user_message=(
            '/report.export_run {"report_id": "RPT-DAILY", "run_id": "'
            + run_id
            + '", "format": "csv", "locale": "en"}'
        ),
        language="en",
    )
    assert export_turn.kind == "answer", export_turn
    exported = dict(export_turn.proposal.result or {})
    assert exported["kind"] == "report_export_document"
    assert exported["format"] == "csv"
    assert exported["row_count"] == 3
    assert exported["charts"] == "UNSUPPORTED_IN_REPORT_PIPELINE"
    raw = base64.b64decode(exported["body_base64"])
    assert len(raw) == exported["byte_length"] > 0
    assert exported["content_sha256"] == hashlib.sha256(raw).hexdigest()


# ---------------------------------------------------------------------------
# authorization and scope
# ---------------------------------------------------------------------------


def test_an_account_without_a_membership_row_is_refused(env) -> None:
    # The session still carries the planner role token, and the policy would honour
    # it for a pre-decision account; a Pro User with no row in this project holds
    # nothing in it, so neither the run nor the discovery reaches the register.
    refused = _run(env, user_id="stranger-1")
    assert refused["category"] == "authorization"
    assert refused["code"] == "REPORT_PERMISSION_DENIED"

    listed = invoke(env, "report.list_definitions", {}, _context(user_id="stranger-1"))
    assert listed["code"] == "REPORT_PERMISSION_DENIED"


def test_revoking_the_membership_stops_the_next_invoke(env) -> None:
    first = _run(env)
    assert first["row_count"] == 3
    assert env["access"].calls[0] == (TENANT, PROJECT, "planner-1")
    # The grant is re-read on every invoke, so removal bites on the next call
    # rather than at the next restart.
    env["access"].grants[(PROJECT, "planner-1")] = None
    refused = _run(env)
    assert refused["code"] == "REPORT_PERMISSION_DENIED"


def test_a_read_only_member_can_generate_a_run(env) -> None:
    # The service gates a run on PROJECT_READ, and the contract binds the same
    # permission, so a read-only collaborator gets the report the window shows.
    run = _run(env, user_id="reader-1")
    assert run["row_count"] == 3
    assert run["generated_by"] == "reader-1"


def test_a_membership_row_never_authorizes_another_project(env) -> None:
    # planner-1 holds a row in PROJECT only. The same session asking about another
    # project is decided by that project's (absent) row, not by what it holds
    # elsewhere - so "Being on one project never leaks into another" holds here too.
    foreign = invoke(env, "report.list_definitions", {}, _context(project=OTHER_PROJECT))
    assert foreign["code"] == "REPORT_PERMISSION_DENIED"
    assert env["access"].calls[-1] == (TENANT, OTHER_PROJECT, "planner-1")


def test_the_scope_never_arrives_with_the_payload(env) -> None:
    with pytest.raises(AIActionRuntimeError, match="REPORT_TOOL_PAYLOAD_UNDECLARED"):
        invoke(env, "report.list_definitions", {"project_id": OTHER_PROJECT})
    with pytest.raises(AIActionRuntimeError, match="REPORT_TOOL_PAYLOAD_UNDECLARED:tenant_id"):
        invoke(env, "report.run", {"report_id": "RPT-DAILY", "tenant_id": "tenant-other"})


def test_a_proposal_that_no_longer_matches_the_session_is_refused(env) -> None:
    tool = env["tools"]["report.list_definitions"]
    validated = tool.validate_payload({})
    ctx = _context()
    stale = AIActionProposal(
        tenant_id=ctx.tenant_id,
        project_id=OTHER_PROJECT,
        proposal_id="prop-stale",
        tool_name=tool.tool_name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=ctx.subject_id,
        project_revision_id=ctx.project_revision_id,
        resource_domain=tool.resource_domain,
    )
    with pytest.raises(AIActionRuntimeError, match="REPORT_TOOL_SCOPE_MISMATCH"):
        tool.execute(validated, stale, "idem-stale", ctx)


def test_a_run_cannot_be_pinned_to_a_revision_the_session_does_not_hold(env) -> None:
    with pytest.raises(AIActionRuntimeError, match="REPORT_TOOL_PROJECT_REVISION_INVALID"):
        invoke(env, "report.run", {"report_id": "RPT-DAILY"}, _context(revision="07"))


def test_the_server_stamps_the_run_not_the_request(env) -> None:
    before = datetime.now(timezone.utc)
    run = _run(env)
    stamped = datetime.fromisoformat(run["generated_at"])
    assert stamped.tzinfo is not None and stamped.utcoffset() == timedelta(0)
    # A run generated now is filed with the server clock, not a timestamp the model
    # supplied, so it cannot be back-dated into last week's reporting period.
    assert before <= stamped <= datetime.now(timezone.utc) + timedelta(seconds=5)
    tool = env["tools"]["report.run"]
    assert "generated_at" not in tool.input_schema["properties"]
    assert "occurred_at" not in tool.input_schema["properties"]


def test_the_read_surface_reports_what_it_actually_holds(env) -> None:
    assert sorted(env["tools"]) == sorted(REPORT_TOOL_NAMES)
    for tool in env["tools"].values():
        assert tool.resource_domain == "report"
        assert tool.input_schema["type"] == "object"
        assert tool.description
        if tool.action == "execute":
            # The only mutating capability is the one that stores a run.
            assert tool.requires_human_approval is True
            assert tool.tool_name == "report.run"
