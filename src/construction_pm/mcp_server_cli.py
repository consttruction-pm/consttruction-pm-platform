"""CLI entry point for the CUBI MCP Server.

Usage:
    python -m construction_pm.mcp_server_cli

Reads JSON-RPC requests from stdin, writes responses to stdout.
All operations go through the Universal AI Gateway.
"""
from __future__ import annotations

import sqlite3
import sys
from typing import Any, Mapping

# Only the loop is imported eagerly. The platform modules the composition needs are imported inside
# ``_compose`` below instead: this file is the process Qoder spawns, and importing them here measured
# 21.6 s warm and 28.5 s cold before the connector could answer ``initialize``, against the host's
# 30 s budget for finishing the handshake.
from .mcp_server import build_server_config, run_mcp_server


def _compose_identity() -> dict[str, Any]:
    """The identity surface alone — what an anonymous request is refused against.

    ``tools/list`` and ``tools/call`` answer an unauthenticated caller with
    ``MCP_AUTHENTICATION_REQUIRED``, and that refusal has to be real: it resolves the
    presented token against the live account, so it needs the connection, the identity
    store, the CSRF secret, the §9 grant service and the deployment pin. It does not need
    the gateway, the 63 capabilities, or any of the platform modules behind them.

    That difference is the whole unit. Measured on the launch the plugin declares, the
    full bundle took 18.46 s warm (11.93 s of imports plus 6.53 s of construction) and the
    anonymous refusal therefore landed at 30.89 s cold / 18.55 s warm / 9.36 s hot against
    the host's 30 s connect budget, while this bundle measured **0.956 s** in a cold
    process. Refusing cheaply is not a weakening of the rule — nothing is read, nothing is
    invoked, and the same store is consulted.

    The connection is handed back because ``_compose`` composes the platform over the *same*
    SQLite file: two stores on one file would mean two PRAGMA paths and two schema owners.
    """

    import os
    import secrets

    from .identity_session import IdentityService, SQLiteIdentityStore
    from .mcp_authentication import MCPAuthenticator
    from .oauth_authorization import OAuthAuthorizationService
    from .oauth_store import SQLiteOAuthStore

    db_path = (os.environ.get("CUBI_MCP_DB") or "").strip() or ":memory:"
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")

    # Real CUBI identity — no hardcoded principal, no AllowAll on the MCP path.
    identity_store = SQLiteIdentityStore(conn)
    identity_store.initialize()
    csrf_secret = os.environ.get("CUBI_MCP_CSRF_SECRET") or secrets.token_hex(32)
    identity_service = IdentityService(identity_store, csrf_secret=csrf_secret)

    # §9 step 7: a connector may present an OAuth access token instead of a
    # password. The grant rows live in this same store, so a bearer is resolved
    # against the live account here rather than trusted. A deployment that names no
    # public origin has no authorization server to check against, so this server
    # refuses every bearer (MCP_AUTHENTICATION_BEARER_UNCONFIGURED) instead of
    # guessing which grants are real.
    issuer = (os.environ.get("CUBI_PUBLIC_ORIGIN") or "").strip()
    oauth_service: OAuthAuthorizationService | None = None
    if issuer:
        grants = SQLiteOAuthStore(conn)
        grants.initialize()
        oauth_service = OAuthAuthorizationService(grants, identity_service, issuer=issuer)
    authenticator = MCPAuthenticator(identity_service, oauth_service=oauth_service)

    # An operator may pin the deployment to one project. With nothing pinned the session is not
    # simply blank: the same resolution the hosted transport uses reads the account's own membership
    # rows (``_compose`` hands over the preview store for that), and a session with none or several
    # is refused by name rather than shown an empty catalog. ``cubi/project_select`` stays the way to
    # choose among several.
    # A connector that finished the §9 browser flow can also be given its bearer in
    # the environment, so no password ever passes through Qoder or this process.
    #
    # ``CUBI_MCP_STDIO_FRAMING`` exists for one reason: a host written against the old
    # Content-Length output can be kept working while it is updated. Left unset the loop answers
    # newline-delimited, which is what Qoder parses (see ``mcp_server.STDIO_FRAMING_NDJSON``), and
    # an unknown value is refused by ``MCPServerConfig`` rather than quietly defaulting.
    config = build_server_config(
        project_id=os.environ.get("CUBI_MCP_PROJECT"),
        revision_id=os.environ.get("CUBI_MCP_REVISION"),
        credential=os.environ.get("CUBI_MCP_CREDENTIAL"),
        stdio_framing=_stdio_framing_from_env(),
    )

    return {
        "connection": conn,
        "database_path": db_path,
        "authenticator": authenticator,
        "config": config,
    }


def _compose(identity: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Build the connector surface: gateway, config, authenticator, project access, project reader.

    ``identity`` is the bundle ``_compose_identity`` already produced for the request that
    got here. It is passed rather than rebuilt so one process holds one SQLite connection,
    one identity store and one CSRF secret; with nothing passed the function composes it
    itself, which is how every caller behaved before this factory existed.

    This is what ``main`` did inline before the loop started, and it stays one function on purpose:
    every object the MCP server reads is composed here, in the order the comment blocks describe, so
    a connector that cannot open its stores fails here instead of half-serving a session.
    """
    from .ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
    from .ai_action_comparison_tools import ProjectComparisonDependencies, build_project_comparison_tool
    from .ai_action_form_tools import FormToolDependencies
    from .ai_action_read_tools import (
        BaselineVarianceReadDependencies,
        build_baseline_variance_tool,
    )
    from .ai_action_bid_tools import build_bid_dependencies
    from .ai_action_compliance_tools import build_compliance_dependencies
    from .ai_action_coaching_tools import build_coaching_dependencies
    from .ai_action_risk_tools import build_risk_dependencies
    from .ai_action_decision_tools import build_decision_dependencies
    from .ai_action_team_tools import build_team_dependencies
    from .ai_action_document_tools import DocumentToolDependencies
    from .ai_action_audit_tools import AuditToolDependencies
    from .ai_action_knowledge_tools import KnowledgeToolDependencies
    from .ai_action_cost_tools import CostReadDependencies
    from .ai_action_expense_tools import build_expense_dependencies
    from .ai_action_issue_tools import build_issue_dependencies
    from .knowledge.runtime import compose_knowledge_services
    from .knowledge.sqlite_store import SqliteKnowledgeStore
    from .ai_action_report_intelligence_tools import ReportToolDependencies
    from .ai_action_runtime import AIActionRuntimeError
    from .ai_action_tool_registry import build_ai_action_tools
    from .ai_action_boundary import AIActionApprovalPolicy
    from .ai_action_runtime import AIActionRuntime, SQLiteAIActionRuntimeStore
    from .ai_gateway import CapabilityRegistry, UniversalCapabilityGateway
    from .administration_application import AdministrationApplicationService
    from .administration_persistence import SQLiteAdministrationStore
    from .application.authorization import default_project_policy
    from .activity_master_repository import SQLiteActivityMasterRepository
    from .backend_p0.persistence import SQLiteBackendP0Repository
    from .backend_p0.transactions import SQLiteTransactionManager
    from .budget_api import BudgetAPI
    from .budget_application import BudgetApplicationService
    from .budget_persistence import SQLiteBudgetStore
    from .central_audit import CentralAuditAPI, SQLiteCentralAuditStore
    from .cost_api import CostAPI
    from .cost_application import CostApplicationService
    from .cost_persistence import SQLiteCostStore
    from .enterprise_task_sqlite_repository import SQLiteEnterpriseTaskRepository
    from .enterprise_workbench_http import EnterpriseWorkbenchStore
    from .form_builder_api import FormBuilderAPI
    from .form_builder_repository import SQLiteFormBuilderRepository
    from .gateway_audit_sqlite import SQLiteGatewayAuditSink
    from .gateway_engineering_authorization import EngineeringGatewayAuthorizer
    from .mcp_project_selection import SQLiteMCPProjectSelectionStore
    from .preview.storage import PreviewStore
    from .p6_baseline_activity_repository import SQLiteP6BaselineActivityRepository
    from .p6_baseline_repository import SQLiteP6BaselineRepository
    from .p6_baseline_update import P6BaselineUpdateService
    from .p6_current_activity_value_repository import SQLiteP6CurrentActivityRepository
    from .p6_issue_api import P6IssueAPI
    from .p6_issue_repository import SQLiteP6IssueRepository
    from .p6_resource_master_repository import SQLiteP6ResourceRepository
    from .tracking_layout_persistence import SQLiteTrackingLayoutStore
    from .user_directory import UserDirectoryStore
    from .project_collaboration import ProjectAccessService, SqlProjectAccessStore
    from .project_comparison import ProjectComparisonService
    from .qoder_capability_registration import register_tools_as_capabilities
    from .qoder_hosted_approval import (
        GatewayAuthorizerAIActionAdapter,
        HostedWriteApprovalGate,
    )
    from .report_api import ReportAPI
    from .report_application import (
        AuthoritativeReportDataset,
        ReportApplicationService,
    )
    from .report_organizations import (
        ReportOrganizationService,
        SQLiteReportOrganizationStore,
    )
    from .report_persistence import SQLiteReportStore
    from .report_schedules import ReportScheduleService, SQLiteReportScheduleStore
    from .risk_persistence import SQLiteRiskStore
    from .coaching_persistence import SQLiteCoachingSessionStore
    from .document_api import DocumentAPI
    from .document_application import DocumentApplicationService
    from .document_content_repository import SQLiteDocumentContentRepository
    from .document_persistence import (
        RolePermissionDocumentLifecycleAuthorizer,
        SQLiteDocumentStore,
    )
    from .schedule_input_snapshot_repository import SQLiteScheduleInputSnapshotRepository

    # The identity surface is shared, not rebuilt: an anonymous request was already refused
    # against it (see ``_compose_identity``), and the platform graph below runs on the one
    # connection it opened rather than a second one to the same file.
    identity = identity if identity is not None else _compose_identity()
    conn = identity["connection"]
    db_path = identity["database_path"]

    transaction_manager = SQLiteTransactionManager(conn)
    idempotency_store = SQLiteAIActionExecutionIdempotencyStore(conn)
    snapshot_repository = SQLiteScheduleInputSnapshotRepository(conn)

    registry = CapabilityRegistry()
    # Real Engineering authorization over a durable audit trail. An allow-all
    # authorizer made every registered capability reachable by any session, and an
    # in-memory sink lost the record of who ran what when the process exited.
    audit_sink = SQLiteGatewayAuditSink(conn)
    audit_sink.initialize()
    access_store = SqlProjectAccessStore.for_preview(conn)
    # ``ensure_schema`` only adds the grant columns; the membership table itself belongs
    # to the preview registers, which a store nobody has bootstrapped does not have. The
    # plugin launches with an empty environment, so without this the connector died on an
    # OperationalError traceback before it could answer a single JSON-RPC request.
    # Constructed for its schema bootstrap *and* kept: ``list_for_user`` is the same read the
    # product's project list performs - scoped by tenant and membership in SQL - so an unpinned
    # connector resolves its session from real membership rows instead of discovering nothing.
    project_reader = PreviewStore(conn)
    access_store.ensure_schema()
    project_access = ProjectAccessService(access_store)
    # ``cubi/project_select`` names a project once and the session is expected to keep it. Held in a
    # dictionary that answer dies with the access token it was keyed to (900 s, rotated on refresh);
    # held here it is a row in the same database the grant rows live in, keyed by the token family, so
    # it survives a rotation in this process and a restart when ``CUBI_MCP_DB`` names a file.
    project_selection = SQLiteMCPProjectSelectionStore(conn)
    project_selection.initialize()
    policy = default_project_policy()
    authorizer = EngineeringGatewayAuthorizer(policy=policy, grants=project_access)

    gateway = UniversalCapabilityGateway(
        registry,
        authorizer=authorizer,
        audit_sink=audit_sink,
        # The same sink journalls writes, so a write capability is not refused for
        # wanting durable replay protection the audit trail already provides.
        invocation_journal=audit_sink,
    )

    # The comparison tool reads real baseline repositories. A stub that returned
    # no rows would report an empty comparison as a finding.
    comparison_service = ProjectComparisonService(
        baseline_service=P6BaselineUpdateService(
            repository=SQLiteP6BaselineActivityRepository(conn),
            transaction_manager=transaction_manager,
            baseline_repository=SQLiteP6BaselineRepository(conn),
            current_source=SQLiteP6CurrentActivityRepository(conn),
        ),
        activity_repository=None,
        snapshot_repository=snapshot_repository,
    )

    comparison_deps = ProjectComparisonDependencies(
        comparison_service=comparison_service,
    )

    form_repository = SQLiteFormBuilderRepository(conn)
    form_api = FormBuilderAPI(form_repository, policy)
    form_deps = FormToolDependencies(
        form_api=form_api,
        authorization_policy=policy,
        project_access=project_access,
    )

    # Reports read the same registers the platform writes, so the connector composes the
    # real stores over this connection rather than a stub dataset: a project with no
    # activities answers with an empty table, and a report invented by the model would be
    # worse. When CUBI_MCP_DB names the deployed SQLite file, these are the engineer's own
    # rows. Only the report family is created here - the activity and resource tables
    # belong to the schema that already owns them, and a missing one answers
    # REPORT_DATASET_UNAVAILABLE instead of an empty report.
    report_store = SQLiteReportStore(conn)
    report_store.initialize()
    report_schedule_store = SQLiteReportScheduleStore(conn)
    report_schedule_store.initialize()
    report_organization_store = SQLiteReportOrganizationStore(conn)
    report_organization_store.initialize()
    report_activity_repository = SQLiteActivityMasterRepository(conn)
    report_resource_repository = SQLiteP6ResourceRepository(conn)
    report_risk_store = SQLiteRiskStore(conn)
    report_risk_store.initialize()
    report_api = ReportAPI(
        ReportApplicationService(
            report_store,
            AuthoritativeReportDataset(
                report_activity_repository, report_resource_repository, report_risk_store
            ),
            policy,
            transaction_manager,
        ),
        schedules=ReportScheduleService(
            report_schedule_store, report_store, policy, transaction_manager
        ),
        organizations=ReportOrganizationService(
            report_organization_store, report_store, policy, transaction_manager
        ),
    )

    # The stdio connector is what Qoder launches, so the compliance and risk capabilities have
    # to be reachable here too, over the store the connector was pointed at. One checker
    # service and the already-initialized risk store, so a tool answer and the platform's own
    # registers cannot disagree. The budget and cost summaries are the same application
    # services the Finance windows serve: a cost candidate over the deployed database cites the
    # engineer's own stored money, and an ephemeral store answers with no currencies rather
    # than an invented overrun.
    connector_budget_store = SQLiteBudgetStore(conn)
    connector_budget_store.initialize()
    connector_cost_store = SQLiteCostStore(conn)
    connector_cost_store.initialize()
    connector_budget_api = BudgetAPI(
        BudgetApplicationService(
            connector_budget_store, policy, transaction_manager
        )
    )
    connector_cost_api = CostAPI(
        CostApplicationService(connector_cost_store, policy, transaction_manager)
    )
    connector_compliance = build_compliance_dependencies(
        connection=conn,
        authorization_policy=policy,
        project_access=project_access,
    )
    connector_risks = build_risk_dependencies(
        risk_store=report_risk_store,
        transaction_manager=transaction_manager,
        authorization_policy=policy,
        project_access=project_access,
        checker=connector_compliance.checker,
        budget_api=connector_budget_api,
        cost_api=connector_cost_api,
    )
    # The approval-decision plane, on the database this connector was pointed at and the same
    # transaction manager as its risk register, so a decision the assistant records is the row the
    # workbench surface would have written. initialize() is correct here: unlike the deployed
    # builder, this function runs with a real connection it owns.
    connector_enterprise = EnterpriseWorkbenchStore(conn)
    connector_enterprise.initialize()
    connector_decisions = build_decision_dependencies(
        enterprise_store=connector_enterprise,
        authorization_policy=policy,
        project_access=project_access,
    )
    # Coaching is the one capability that does not read the engineer's project: it measures the
    # approved reference bundle and appends its own journal, so it needs the store on the
    # connection this connector was pointed at and nothing else.
    connector_coaching = build_coaching_dependencies(
        session_store=SQLiteCoachingSessionStore(conn),
        authorization_policy=policy,
        project_access=project_access,
    )
    # Bids are read-only over two registers the platform already owns: the P0 procurement
    # records and the Admin, Currencies rows. The connector composes the same stores the
    # P0 and Administration surfaces serve, over the connection it was pointed at, so an
    # RFQ the engineer issued is what the assistant compares and the exchange rates it
    # cites are the administrator's own. A project with no quotations answers with the
    # blocking condition instead of an invented ranking.
    connector_administration_store = SQLiteAdministrationStore(conn)
    connector_administration_store.initialize()
    connector_bid_repository = SQLiteBackendP0Repository(conn)
    connector_bids = build_bid_dependencies(
        repository=connector_bid_repository,
        administration=AdministrationApplicationService(
            store=connector_administration_store,
            authorization_policy=policy,
            transaction_manager=transaction_manager,
        ),
        authorization_policy=policy,
        project_access=project_access,
    )
    # The Enterprise task register is the one store whose adapter takes a connection without
    # running a statement, so unlike the procurement and compliance registers this composes on
    # the connector too: the assistant briefs the same rows the task API serves, and initialize()
    # is the explicit CREATE TABLE IF NOT EXISTS every other connector store already calls.
    connector_tasks = SQLiteEnterpriseTaskRepository(conn)
    connector_tasks.initialize()
    connector_teams = build_team_dependencies(
        tasks=connector_tasks,
        authorization_policy=policy,
        project_access=project_access,
    )
    # The Work Products and Documents tools read the same document register the Documents
    # window serves, on the connection the connector was pointed at. initialize() is the
    # explicit CREATE TABLE IF NOT EXISTS every connector store already calls; the rows are
    # the deployed database's own, so an ephemeral store still answers with empty lists
    # instead of an invented document.
    connector_documents_store = SQLiteDocumentStore(conn)
    connector_documents_store.initialize()
    connector_document_content = SQLiteDocumentContentRepository(conn)
    connector_document_content.initialize()
    connector_document_api = DocumentAPI(
        DocumentApplicationService(
            connector_documents_store,
            policy,
            RolePermissionDocumentLifecycleAuthorizer(),
            transaction_manager,
            content_repository=connector_document_content,
        )
    )
    connector_documents = DocumentToolDependencies(
        document_api=connector_document_api,
        authorization_policy=policy,
        project_access=project_access,
    )
    # The audit history reads the central audit register the /audit route serves; the
    # SQLite store creates its own table on construction, over the same connection.
    connector_audit_store = SQLiteCentralAuditStore(conn)
    connector_audit_api = CentralAuditAPI(connector_audit_store, policy)
    connector_audit = AuditToolDependencies(
        central_audit_api=connector_audit_api,
        authorization_policy=policy,
        project_access=project_access,
    )
    # The corpus reads the knowledge base that lives on the connection this connector
    # was pointed at: the same tables the deployed /api/knowledge* routes serve, migrated
    # on construction like every other connector store. An installation that has ingested
    # no documentation still answers, with an empty hit list and an explicit knowledge gap
    # instead of an invented card. No lifecycle application exists on this surface, so the
    # creation workflow the services carry refuses a project call outright; none of the
    # three corpus reads reaches it.
    connector_knowledge_services = compose_knowledge_services(
        policy=policy,
        store=SqliteKnowledgeStore(conn),
    )
    connector_knowledge = KnowledgeToolDependencies(
        knowledge_api=connector_knowledge_services.api,
        authorization_policy=policy,
        project_access=project_access,
    )
    # The project-issue register, over the connection this connector was pointed at and the same
    # transaction manager as its expense writes. ``SQLiteP6IssueRepository`` creates its own
    # relations on construction, so a store that predates the family gains them and an ephemeral one
    # answers with an empty register rather than an invented issue. The three dictionaries are the
    # same classes the preview hands :class:`P6IssueAPI`, and they are here for one reason: an issue
    # that names a resource, a tracking layout or an actor is only refused by the register when the
    # register can ask those stores whether the id exists. Handing the connector a thinner API would
    # make an accepted payload on this surface a refusal on the assistant's, which is the disagreement
    # a single capability must not produce.
    connector_issue_layouts = SQLiteTrackingLayoutStore(conn)
    connector_issue_layouts.initialize()
    connector_issue_api = P6IssueAPI(
        SQLiteP6IssueRepository(conn),
        policy,
        transaction_manager,
        resource_repository=report_resource_repository,
        tracking_layout_store=connector_issue_layouts,
        user_directory=UserDirectoryStore(conn),
    )
    connector_issues = build_issue_dependencies(
        issue_api=connector_issue_api,
        authorization_policy=policy,
    )

    tools = build_ai_action_tools(
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
        project_comparison=comparison_deps,
        form_tools=form_deps,
        report_intelligence=ReportToolDependencies(
            report_api=report_api,
            authorization_policy=policy,
            project_access=project_access,
        ),
        compliance=connector_compliance,
        risks=connector_risks,
        decisions=connector_decisions,
        coaching=connector_coaching,
        bids=connector_bids,
        teams=connector_teams,
        documents=connector_documents,
        audit=connector_audit,
        knowledge=connector_knowledge,
        # The connector already composes a Cost API for the risk tools' overrun figures, so
        # ``cost.read`` mounts over that same object. Unlike the progress family, which this
        # connector declines because it has no lifecycle app, nothing here is half-built.
        cost=CostReadDependencies(
            cost_api=connector_cost_api,
            authorization_policy=policy,
            project_access=project_access,
        ),
        # The write half of the same register, over the same ``CostAPI`` the read mounts on and the
        # connector's own transaction manager, so an approved expense proposal writes the row the
        # Expenses tab would have written. Nothing here composes a second cost service.
        expenses=build_expense_dependencies(
            cost_api=connector_cost_api,
            authorization_policy=policy,
            project_access=project_access,
        ),
        # The four mutations of the same register, on the connector Qoder launches, so an approved
        # issue write lands in the rows the Issues window reads instead of a proposal that can never
        # be executed on this surface. The transition table, the journal and the reference checks
        # stay the register's; the tools carry no issue logic of their own.
        issues=connector_issues,
    )
    # §10/§11: a write over this connector is a proposal first, not a mutation. The runtime below is
    # the platform's own ``AIActionRuntime`` - durable ``ai_action_proposals`` rows on this
    # connection, the same audit-event table the native assistant writes to, and a distinct-approver
    # policy - so the connector adds a caller that cannot reach ``decide`` at all rather than a
    # second approval path. ``registry`` is handed to the permission adapter so the grant question is
    # asked of the same ``EngineeringGatewayAuthorizer`` that admitted the call, and the contracts
    # were built from are the ones it decides about.
    hosted_action_store = SQLiteAIActionRuntimeStore(conn)
    hosted_runtime = AIActionRuntime(
        store=hosted_action_store,
        permission_adapter=GatewayAuthorizerAIActionAdapter(
            registry=registry, authorizer=authorizer
        ),
        audit_sink=hosted_action_store,
        tools=tools,
        transaction_manager=transaction_manager,
        approval_policy=AIActionApprovalPolicy(allow_self_approval=False),
    )
    register_tools_as_capabilities(
        registry,
        tools,
        approval_gate=HostedWriteApprovalGate(runtime=hosted_runtime),
    )

    # The plugin's own launch ships an empty environment, so an anonymous store is the
    # common case rather than the exception. stdout carries JSON-RPC only, so the fact
    # goes to stderr where the host's server log shows it: "no capabilities discovered"
    # otherwise reads as a broken deployment instead of a store nobody named.
    print(
        "cubi-mcp: {} capabilities registered over {}".format(
            len(tools),
            "an ephemeral in-memory store (set CUBI_MCP_DB to the engineer database)"
            if db_path == ":memory:"
            else db_path,
        ),
        file=sys.stderr,
        flush=True,
    )

    # Real CUBI identity and the deployment pin come from the shared identity bundle, so
    # the surface a caller is refused against is the same authenticator this process would
    # hand an authenticated session — one store, one set of grant rows, no second path.
    authenticator = identity["authenticator"]
    config = identity["config"]

    return {
        "gateway": gateway,
        "config": config,
        "authenticator": authenticator,
        "project_access": project_access,
        "project_reader": project_reader,
        "project_selection": project_selection,
    }


def main() -> None:
    """Run the CUBI MCP Server over stdio.

    Two factories are handed over, in order of cost: ``identity_surface`` is built for the
    first request that needs to resolve a caller — the anonymous refusal included — and
    ``connector`` only for a request that survives it and needs a capability surface. The
    identity bundle is held here, in the process that owns it, so the gateway composes over
    the connection that was already opened instead of a second one. See
    ``mcp_server.PROTECTED_METHODS``.

    The only thing handed over eagerly is the framing, and only because it is a property of the first
    byte rather than of the caller: a deployment that asked for ``content-length`` must get the handshake
    in that shape too, otherwise the switch changes the wire only after the platform is already composed.
    Nothing else about the laziness moves, and no connection is opened here.
    """
    held: dict[str, Mapping[str, Any]] = {}

    def identity_surface() -> Mapping[str, Any]:
        if "identity" not in held:
            held["identity"] = _compose_identity()
        return held["identity"]

    def connector() -> Mapping[str, Any]:
        return _compose(identity_surface())

    run_mcp_server(
        connector,
        build_server_config(stdio_framing=_stdio_framing_from_env()),
        identity_connector=identity_surface,
    )



def _stdio_framing_from_env() -> str:
    """The reply framing, read from the environment without composing anything.

    ``main`` hands this to :func:`run_mcp_server` so the *first* reply is already written the way the
    host reads it. The bundle built later carries the same value, but it does not exist until the first
    request that resolves a caller, and ``initialize`` is deliberately answered before that. An unknown
    value is refused by ``MCPServerConfig`` at spawn rather than defaulted: a typo would put the
    connector back behind a 30-second wall, and a spawn that dies loudly is diagnosable in a way a
    handshake that never finishes is not.
    """

    import os  # local by the same rule as the platform imports: this module is the spawned process

    return (os.environ.get("CUBI_MCP_STDIO_FRAMING") or "ndjson").strip().lower()

if __name__ == "__main__":
    main()
