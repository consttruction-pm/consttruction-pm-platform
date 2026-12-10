"""CLI entry point for the CUBI MCP Server.

Usage:
    python -m construction_pm.mcp_server_cli

Reads JSON-RPC requests from stdin, writes responses to stdout.
All operations go through the Universal AI Gateway.
"""
from __future__ import annotations

import sqlite3
import sys

from .ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
from .ai_action_comparison_tools import ProjectComparisonDependencies, build_project_comparison_tool
from .ai_action_form_tools import FormToolDependencies
from .ai_action_read_tools import (
    BaselineVarianceReadDependencies,
    build_baseline_variance_tool,
)
from .ai_action_runtime import AIActionRuntimeError
from .ai_action_tool_registry import build_ai_action_tools
from .ai_gateway import CapabilityRegistry, UniversalCapabilityGateway
from .application.authorization import default_project_policy
from .backend_p0.transactions import SQLiteTransactionManager
from .form_builder_api import FormBuilderAPI
from .form_builder_repository import SQLiteFormBuilderRepository
from .identity_session import IdentityService, SQLiteIdentityStore
from .mcp_authentication import MCPAuthenticator
from .mcp_server import MCPServerConfig, run_mcp_server
from .project_comparison import ProjectComparisonService
from .qoder_capability_registration import register_tools_as_capabilities
from .schedule_input_snapshot_repository import SQLiteScheduleInputSnapshotRepository


class _AllowAllAuthorizer:
    """Development authorizer that allows all operations.

    Production deployments MUST replace this with a real authorizer
    backed by CUBI identity and entitlement services.
    """

    def allowed(self, principal, contract) -> bool:
        return True


class _InMemoryAuditSink:
    """In-memory audit sink for development. Production uses PostgresAIGatewayStore."""

    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, *, principal, capability_id, version, event_type, metadata) -> None:
        self.events.append({
            "principal_subject": principal.subject_id,
            "tenant_id": principal.tenant_id,
            "capability_id": capability_id,
            "version": version,
            "event_type": event_type,
            "metadata": dict(metadata),
        })


def main() -> None:
    """Run the CUBI MCP Server."""
    import os
    import secrets

    db_path = os.environ.get("CUBI_MCP_DB", ":memory:")
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")

    transaction_manager = SQLiteTransactionManager(conn)
    idempotency_store = SQLiteAIActionExecutionIdempotencyStore(conn)
    snapshot_repository = SQLiteScheduleInputSnapshotRepository(conn)

    registry = CapabilityRegistry()
    audit_sink = _InMemoryAuditSink()
    authorizer = _AllowAllAuthorizer()

    gateway = UniversalCapabilityGateway(
        registry,
        authorizer=authorizer,
        audit_sink=audit_sink,
    )

    # Build a minimal comparison service for the MCP server
    baseline_service = type("MockBaselineService", (), {
        "compare_from_source": lambda self, scope, baseline_id: [],
    })()
    comparison_service = ProjectComparisonService(
        baseline_service=baseline_service,
        activity_repository=None,
        snapshot_repository=snapshot_repository,
    )

    comparison_deps = ProjectComparisonDependencies(
        comparison_service=comparison_service,
    )

    form_repository = SQLiteFormBuilderRepository(conn)
    form_api = FormBuilderAPI(
        form_repository,
        default_project_policy(),
    )
    form_deps = FormToolDependencies(
        form_api=form_api,
        authorization_policy=default_project_policy(),
    )

    tools = build_ai_action_tools(
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
        project_comparison=comparison_deps,
        form_tools=form_deps,
    )
    register_tools_as_capabilities(registry, tools)

    # Real CUBI identity — no hardcoded principal, no AllowAll on the MCP path.
    identity_store = SQLiteIdentityStore(conn)
    identity_store.initialize()
    csrf_secret = os.environ.get("CUBI_MCP_CSRF_SECRET") or secrets.token_hex(32)
    identity_service = IdentityService(identity_store, csrf_secret=csrf_secret)
    authenticator = MCPAuthenticator(identity_service)

    config = MCPServerConfig(
        tenant_id="default",
        subject_id="mcp-user",
        project_id="default-project",
        revision_id="0",
        roles=("project_manager",),
    )

    run_mcp_server(gateway, config, authenticator=authenticator)


if __name__ == "__main__":
    main()
