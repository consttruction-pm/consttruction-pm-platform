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
from .ai_gateway import CapabilityRegistry, GatewayAuthorizer, GatewayAuditSink, GatewayPrincipal, UniversalCapabilityGateway
from .ai_action_tool_registry import build_ai_action_tools
from .backend_p0.transactions import SQLiteTransactionManager
from .mcp_server import MCPServerConfig, run_mcp_server
from .qoder_capability_registration import register_tools_as_capabilities


class _AllowAllAuthorizer:
    """Development authorizer that allows all operations.

    Production deployments MUST replace this with a real authorizer
    backed by CUBI identity and entitlement services.
    """

    def allowed(self, principal: GatewayPrincipal, contract: object) -> bool:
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
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")

    transaction_manager = SQLiteTransactionManager(conn)
    idempotency_store = SQLiteAIActionExecutionIdempotencyStore(conn)

    registry = CapabilityRegistry()
    audit_sink = _InMemoryAuditSink()
    authorizer = _AllowAllAuthorizer()

    gateway = UniversalCapabilityGateway(
        registry,
        authorizer=authorizer,
        audit_sink=audit_sink,
    )

    tools = build_ai_action_tools(
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )
    register_tools_as_capabilities(registry, tools)

    config = MCPServerConfig(
        tenant_id="default",
        subject_id="mcp-user",
        roles=("project_manager",),
    )

    run_mcp_server(gateway, config)


if __name__ == "__main__":
    main()
