"""Tests for the project comparison AI action tool (CMP-01)."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_comparison_tools import (
    ProjectComparisonDependencies,
    build_project_comparison_tool,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.project_comparison import ProjectComparisonService


TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
REVISION = 1
SCOPE = BackendScope(TENANT_ID, PROJECT_ID, REVISION)


def _make_context(
    *,
    tenant_id: str = TENANT_ID,
    project_id: str = PROJECT_ID,
    revision: str = str(REVISION),
    subject_id: str = "user-1",
    roles: frozenset[str] = frozenset({"project_manager"}),
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=tenant_id,
        project_id=project_id,
        project_revision_id=revision,
        subject_id=subject_id,
        roles=roles,
    )


def _make_proposal(
    *,
    tenant_id: str = TENANT_ID,
    project_id: str = PROJECT_ID,
    revision: str = str(REVISION),
    subject_id: str = "user-1",
) -> MagicMock:
    proposal = MagicMock()
    proposal.tenant_id = tenant_id
    proposal.project_id = project_id
    proposal.project_revision_id = revision
    proposal.requested_by = subject_id
    return proposal


@pytest.fixture()
def connection():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    yield conn
    conn.close()


@pytest.fixture()
def transaction_manager(connection):
    return SQLiteTransactionManager(connection)


@pytest.fixture()
def idempotency_store(connection):
    return SQLiteAIActionExecutionIdempotencyStore(connection)


@pytest.fixture()
def mock_comparison_service():
    service = MagicMock(spec=ProjectComparisonService)
    return service


class TestProjectComparisonToolBuild:
    """Test tool construction and validation."""

    def test_build_tool_succeeds(
        self, transaction_manager, idempotency_store, mock_comparison_service
    ):
        """Tool builds successfully with valid dependencies."""
        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        tool = build_project_comparison_tool(
            dependencies=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        assert tool.tool_name == "project.comparison"
        assert tool.action == "read"
        assert tool.resource_domain == "project"
        assert tool.requires_human_approval is False

    def test_build_tool_rejects_connection_mismatch(
        self, idempotency_store, mock_comparison_service
    ):
        """Tool rejects mismatched transaction connections."""
        other_conn = sqlite3.connect(":memory:")
        other_tm = SQLiteTransactionManager(other_conn)
        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        with pytest.raises(
            AIActionRuntimeError,
            match="AI_ACTION_COMPARISON_TOOL_TRANSACTION_CONNECTION_MISMATCH",
        ):
            build_project_comparison_tool(
                dependencies=deps,
                idempotency_store=idempotency_store,
                transaction_manager=other_tm,
            )
        other_conn.close()


class TestProjectComparisonToolValidation:
    """Test payload validation."""

    def test_validate_payload_rejects_invalid_mode(
        self, transaction_manager, idempotency_store, mock_comparison_service
    ):
        """Invalid mode is rejected."""
        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        tool = build_project_comparison_tool(
            dependencies=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        with pytest.raises(AIActionRuntimeError, match="AI_ACTION_COMPARISON_MODE_INVALID"):
            tool.validate_payload({"mode": "invalid_mode"})

    def test_validate_payload_project_vs_baseline_requires_baseline_id(
        self, transaction_manager, idempotency_store, mock_comparison_service
    ):
        """Project vs baseline mode requires baseline_id."""
        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        tool = build_project_comparison_tool(
            dependencies=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        with pytest.raises(
            AIActionRuntimeError, match="AI_ACTION_COMPARISON_BASELINE_ID_INVALID"
        ):
            tool.validate_payload({"mode": "project_vs_baseline"})

    def test_validate_payload_revision_vs_revision_validates_revisions(
        self, transaction_manager, idempotency_store, mock_comparison_service
    ):
        """Revision vs revision mode validates revision numbers."""
        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        tool = build_project_comparison_tool(
            dependencies=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        with pytest.raises(
            AIActionRuntimeError, match="AI_ACTION_COMPARISON_REVISIONS_IDENTICAL"
        ):
            tool.validate_payload(
                {"mode": "revision_vs_revision", "source_revision": 1, "target_revision": 1}
            )

    def test_validate_payload_project_vs_project_requires_target(
        self, transaction_manager, idempotency_store, mock_comparison_service
    ):
        """Project vs project mode requires target_project_id."""
        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        tool = build_project_comparison_tool(
            dependencies=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        with pytest.raises(
            AIActionRuntimeError, match="AI_ACTION_COMPARISON_TARGET_PROJECT_ID_INVALID"
        ):
            tool.validate_payload({"mode": "project_vs_project"})

    def test_validate_payload_accepts_valid_baseline_mode(
        self, transaction_manager, idempotency_store, mock_comparison_service
    ):
        """Valid project_vs_baseline payload is accepted."""
        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        tool = build_project_comparison_tool(
            dependencies=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        result = tool.validate_payload(
            {"mode": "project_vs_baseline", "baseline_id": "BL-001"}
        )
        assert result["mode"] == "project_vs_baseline"
        assert result["baseline_id"] == "BL-001"

    def test_validate_payload_accepts_valid_revision_mode(
        self, transaction_manager, idempotency_store, mock_comparison_service
    ):
        """Valid revision_vs_revision payload is accepted."""
        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        tool = build_project_comparison_tool(
            dependencies=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        result = tool.validate_payload(
            {"mode": "revision_vs_revision", "source_revision": 0, "target_revision": 1}
        )
        assert result["mode"] == "revision_vs_revision"
        assert result["source_revision"] == 0
        assert result["target_revision"] == 1


class TestProjectComparisonToolExecution:
    """Test tool execution."""

    def test_execute_project_vs_baseline(
        self, transaction_manager, idempotency_store, mock_comparison_service
    ):
        """Execute project_vs_baseline comparison."""
        from construction_pm.project_comparison import (
            ProjectComparisonResult,
            ProjectComparisonRow,
        )

        mock_result = ProjectComparisonResult(
            mode="project_vs_baseline",
            source_project_id=PROJECT_ID,
            target_project_id=PROJECT_ID,
            baseline_id="BL-001",
            rows=(
                ProjectComparisonRow(
                    activity_id="A001",
                    status="updated",
                    start_variance_days=2,
                    cost_variance=Decimal("100"),
                ),
            ),
            added_count=0,
            removed_count=0,
            updated_count=1,
            unchanged_count=0,
            total_start_variance_days=2,
            total_cost_variance=Decimal("100"),
        )
        mock_comparison_service.compare_project_vs_baseline.return_value = mock_result

        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        tool = build_project_comparison_tool(
            dependencies=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )

        context = _make_context()
        proposal = _make_proposal()
        payload = tool.validate_payload(
            {"mode": "project_vs_baseline", "baseline_id": "BL-001"}
        )

        result = tool.execute(payload, proposal, "idempotency-key-1", context)

        assert result["mode"] == "project_vs_baseline"
        assert result["summary"]["counts"]["updated"] == 1
        assert len(result["rows"]) == 1
        mock_comparison_service.compare_project_vs_baseline.assert_called_once()

    def test_execute_scope_mismatch_raises(
        self, transaction_manager, idempotency_store, mock_comparison_service
    ):
        """Scope mismatch between proposal and context raises error."""
        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        tool = build_project_comparison_tool(
            dependencies=deps,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )

        context = _make_context()
        proposal = _make_proposal(tenant_id="different-tenant")
        payload = tool.validate_payload(
            {"mode": "project_vs_baseline", "baseline_id": "BL-001"}
        )

        with pytest.raises(
            AIActionRuntimeError, match="AI_ACTION_COMPARISON_TOOL_SCOPE_MISMATCH"
        ):
            tool.execute(payload, proposal, "idempotency-key-1", context)


class TestProjectComparisonToolRegistration:
    """Test tool registration in the registry."""

    def test_tool_registered_when_dependencies_provided(
        self, transaction_manager, idempotency_store, mock_comparison_service
    ):
        """Tool is registered when project_comparison dependencies are provided."""
        from construction_pm.ai_action_tool_registry import build_ai_action_tools

        deps = ProjectComparisonDependencies(
            comparison_service=mock_comparison_service,
        )
        tools = build_ai_action_tools(
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
            project_comparison=deps,
        )
        tool_names = [t.tool_name for t in tools]
        assert "project.comparison" in tool_names

    def test_tool_not_registered_when_dependencies_absent(
        self, transaction_manager, idempotency_store
    ):
        """Tool is not registered when project_comparison dependencies are None."""
        # This is verified by the fact that build_ai_action_tools requires at
        # least one tool dependency; passing project_comparison=None simply
        # omits it from the registry. We verify the parameter is accepted.
        from construction_pm.ai_action_tool_registry import build_ai_action_tools

        # Providing only project_comparison=None should raise empty registry error
        with pytest.raises(AIActionRuntimeError, match="AI_ACTION_TOOL_REGISTRY_EMPTY"):
            build_ai_action_tools(
                idempotency_store=idempotency_store,
                transaction_manager=transaction_manager,
                project_comparison=None,
            )
