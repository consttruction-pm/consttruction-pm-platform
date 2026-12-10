"""Tests for AI action form tools (FORM-01..10, REPORT-01..10)."""
from __future__ import annotations

import sqlite3
from unittest.mock import MagicMock
from typing import Any

import pytest

from construction_pm.ai_action_form_tools import (
    FormToolDependencies,
    build_form_compare_tool,
    build_form_export_tool,
    build_form_publish_tool,
    build_form_report_tool,
    build_form_submission_read_tool,
    build_form_submission_write_tool,
    build_form_template_read_tool,
    build_form_template_write_tool,
    build_form_validate_tool,
    build_form_workflow_tool,
)
from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_runtime import AIActionRuntimeContext, AIActionRuntimeError
from construction_pm.application.authorization import AuthorizationPolicy
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.form_builder_api import FormBuilderAPI, FormApiResponse


def _make_context(**overrides: Any) -> AIActionRuntimeContext:
    defaults = {
        "subject_id": "test-user",
        "tenant_id": "test-tenant",
        "project_id": "test-project",
        "project_revision_id": "0",
        "roles": frozenset({"project_manager"}),
    }
    defaults.update(overrides)
    return AIActionRuntimeContext(**defaults)


def _make_proposal(**overrides: Any) -> AIActionProposal:
    defaults = {
        "tenant_id": "test-tenant",
        "project_id": "test-project",
        "proposal_id": "p1",
        "tool_name": "form.template_read",
        "action": "read",
        "requires_human_approval": False,
        "requested_by": "test-user",
        "project_revision_id": "0",
        "resource_domain": "form",
    }
    defaults.update(overrides)
    return AIActionProposal(**defaults)


def _make_api_mock() -> MagicMock:
    api = MagicMock(spec=FormBuilderAPI)
    api.overview.return_value = FormApiResponse(status=200, payload={"forms": []})
    api.list_templates.return_value = FormApiResponse(status=200, payload={"templates": []})
    api.get_template.return_value = FormApiResponse(status=200, payload={"id": "t1", "name": "Test"})
    api.create_template.return_value = FormApiResponse(status=201, payload={"id": "t2"})
    api.save_template.return_value = FormApiResponse(status=200, payload={"id": "t1"})
    api.publish_template.return_value = FormApiResponse(status=200, payload={"id": "t1", "status": "published"})
    api.deprecate_template.return_value = FormApiResponse(status=200, payload={"id": "t1", "status": "deprecated"})
    api.copy_template.return_value = FormApiResponse(status=201, payload={"id": "t3"})
    api.validate.return_value = FormApiResponse(status=200, payload={"valid": True, "issues": []})
    api.assistant_draft.return_value = FormApiResponse(status=200, payload={"template": {}})
    api.diff_versions.return_value = FormApiResponse(status=200, payload={"diff": {}})
    api.list_submissions.return_value = FormApiResponse(status=200, payload={"submissions": []})
    api.get_submission.return_value = FormApiResponse(status=200, payload={"id": "s1", "status": "draft"})
    api.create_submission.return_value = FormApiResponse(status=201, payload={"id": "s2"})
    api.save_submission.return_value = FormApiResponse(status=200, payload={"id": "s1"})
    api.transition.return_value = FormApiResponse(status=200, payload={"id": "s1", "status": "submitted"})
    api.aggregate.return_value = FormApiResponse(status=200, payload={"aggregates": {}})
    api.stats.return_value = FormApiResponse(status=200, payload={"total_templates": 5})
    api.print_submission.return_value = FormApiResponse(status=200, body=b"PDF", content_type="application/pdf")
    api.export_submission.return_value = FormApiResponse(status=200, body=b"XLSX", content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return api


def _make_deps(api: MagicMock | None = None) -> FormToolDependencies:
    mock_policy = MagicMock(spec=AuthorizationPolicy)
    mock_policy.is_allowed.return_value = True
    return FormToolDependencies(
        form_api=api or _make_api_mock(),
        authorization_policy=mock_policy,
    )


def _make_stores():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    idem = SQLiteAIActionExecutionIdempotencyStore(conn)
    tx = SQLiteTransactionManager(conn)
    return idem, tx


class TestFormTemplateReadTool:
    def test_build_succeeds(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_template_read_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        assert tool.tool_name == "form.template_read"
        assert tool.action == "read"
        assert tool.requires_human_approval is False

    def test_list_mode(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_template_read_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        validated = tool.validate_payload({"mode": "list"})
        assert validated["mode"] == "list"

    def test_get_requires_template_id(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_template_read_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_TEMPLATE_READ_ID_REQUIRED"):
            tool.validate_payload({"mode": "get"})

    def test_invalid_mode_rejected(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_template_read_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_TEMPLATE_READ_MODE_INVALID"):
            tool.validate_payload({"mode": "invalid"})

    def test_execute_list(self):
        api = _make_api_mock()
        deps = _make_deps(api)
        idem, tx = _make_stores()
        tool = build_form_template_read_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        result = tool.execute({"mode": "list"}, _make_proposal(), "key1", _make_context())
        assert result["status"] == 200
        api.list_templates.assert_called_once()

    def test_execute_overview(self):
        api = _make_api_mock()
        deps = _make_deps(api)
        idem, tx = _make_stores()
        tool = build_form_template_read_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        result = tool.execute({"mode": "overview"}, _make_proposal(), "key1", _make_context())
        assert result["status"] == 200
        api.overview.assert_called_once()


class TestFormTemplateWriteTool:
    def test_build_succeeds(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_template_write_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        assert tool.tool_name == "form.template_write"
        assert tool.action == "write"
        assert tool.requires_human_approval is True

    def test_create_mode(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_template_write_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        validated = tool.validate_payload({"mode": "create", "template": {"name": "Test"}})
        assert validated["mode"] == "create"
        assert "template" in validated

    def test_create_requires_template(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_template_write_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_TEMPLATE_WRITE_TEMPLATE_REQUIRED"):
            tool.validate_payload({"mode": "create"})

    def test_clone_requires_target_scope(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_template_write_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_TEMPLATE_WRITE_CLONE_SCOPE_REQUIRED"):
            tool.validate_payload({"mode": "clone", "template_id": "t1"})

    def test_assistant_draft_requires_description(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_template_write_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_TEMPLATE_WRITE_DESCRIPTION_REQUIRED"):
            tool.validate_payload({"mode": "assistant_draft"})

    def test_execute_create(self):
        api = _make_api_mock()
        deps = _make_deps(api)
        idem, tx = _make_stores()
        tool = build_form_template_write_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        result = tool.execute({"mode": "create", "template": {"name": "T"}}, _make_proposal(), "key1", _make_context())
        assert result["status"] == 201
        api.create_template.assert_called_once()


class TestFormPublishTool:
    def test_build_succeeds(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_publish_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        assert tool.tool_name == "form.publish"
        assert tool.requires_human_approval is True

    def test_publish_mode(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_publish_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        validated = tool.validate_payload({"mode": "publish", "template_id": "t1"})
        assert validated["mode"] == "publish"

    def test_requires_template_id(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_publish_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_PUBLISH_TEMPLATE_ID_REQUIRED"):
            tool.validate_payload({"mode": "publish"})

    def test_execute_publish(self):
        api = _make_api_mock()
        deps = _make_deps(api)
        idem, tx = _make_stores()
        tool = build_form_publish_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        result = tool.execute({"mode": "publish", "template_id": "t1"}, _make_proposal(), "key1", _make_context())
        assert result["status"] == 200
        api.publish_template.assert_called_once()


class TestFormValidateTool:
    def test_build_succeeds(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_validate_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        assert tool.tool_name == "form.validate"
        assert tool.requires_human_approval is False

    def test_template_mode(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_validate_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        validated = tool.validate_payload({"mode": "template", "template": {"name": "Test"}})
        assert validated["mode"] == "template"

    def test_submission_mode(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_validate_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        validated = tool.validate_payload({"mode": "submission", "submission_id": "s1"})
        assert validated["mode"] == "submission"

    def test_invalid_mode(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_validate_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_VALIDATE_MODE_INVALID"):
            tool.validate_payload({"mode": "bad"})


class TestFormCompareTool:
    def test_build_succeeds(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_compare_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        assert tool.tool_name == "form.compare"

    def test_requires_versions(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_compare_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_COMPARE_VERSIONS_REQUIRED"):
            tool.validate_payload({"template_id": "t1"})

    def test_execute_diff(self):
        api = _make_api_mock()
        deps = _make_deps(api)
        idem, tx = _make_stores()
        tool = build_form_compare_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        result = tool.execute({"template_id": "t1", "version_a": "v1", "version_b": "v2"}, _make_proposal(), "key1", _make_context())
        assert result["status"] == 200
        api.diff_versions.assert_called_once()


class TestFormSubmissionReadTool:
    def test_build_succeeds(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_submission_read_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        assert tool.tool_name == "form.submission_read"
        assert tool.requires_human_approval is False

    def test_list_mode(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_submission_read_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        validated = tool.validate_payload({"mode": "list"})
        assert validated["mode"] == "list"

    def test_get_requires_id(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_submission_read_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_SUBMISSION_READ_ID_REQUIRED"):
            tool.validate_payload({"mode": "get"})

    def test_execute_list(self):
        api = _make_api_mock()
        deps = _make_deps(api)
        idem, tx = _make_stores()
        tool = build_form_submission_read_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        result = tool.execute({"mode": "list"}, _make_proposal(), "key1", _make_context())
        assert result["status"] == 200
        api.list_submissions.assert_called_once()


class TestFormSubmissionWriteTool:
    def test_build_succeeds(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_submission_write_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        assert tool.tool_name == "form.submission_write"
        assert tool.requires_human_approval is True

    def test_create_requires_template_id(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_submission_write_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_SUBMISSION_WRITE_TEMPLATE_ID_REQUIRED"):
            tool.validate_payload({"mode": "create"})

    def test_create_mode(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_submission_write_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        validated = tool.validate_payload({"mode": "create", "template_id": "t1", "values": {}})
        assert validated["mode"] == "create"

    def test_save_requires_id(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_submission_write_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_SUBMISSION_WRITE_ID_REQUIRED"):
            tool.validate_payload({"mode": "save"})


class TestFormWorkflowTool:
    def test_build_succeeds(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_workflow_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        assert tool.tool_name == "form.workflow"
        assert tool.requires_human_approval is True

    def test_valid_actions(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_workflow_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        for action in ("submit", "review", "return", "approve", "reject", "issue", "archive"):
            validated = tool.validate_payload({"submission_id": "s1", "action": action})
            assert validated["action"] == action

    def test_invalid_action(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_workflow_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_WORKFLOW_ACTION_INVALID"):
            tool.validate_payload({"submission_id": "s1", "action": "bad"})

    def test_requires_submission_id(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_workflow_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_WORKFLOW_SUBMISSION_ID_REQUIRED"):
            tool.validate_payload({"action": "submit"})

    def test_execute_transition(self):
        api = _make_api_mock()
        deps = _make_deps(api)
        idem, tx = _make_stores()
        tool = build_form_workflow_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        result = tool.execute({"submission_id": "s1", "action": "submit"}, _make_proposal(), "key1", _make_context())
        assert result["status"] == 200
        api.transition.assert_called_once()


class TestFormReportTool:
    def test_build_succeeds(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_report_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        assert tool.tool_name == "form.report"
        assert tool.requires_human_approval is False

    def test_valid_modes(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_report_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        for mode in ("summarize", "analyze", "stats"):
            validated = tool.validate_payload({"mode": mode})
            assert validated["mode"] == mode

    def test_provenance_requires_submission_id(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_report_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_REPORT_SUBMISSION_ID_REQUIRED"):
            tool.validate_payload({"mode": "provenance"})

    def test_compare_requires_template_id(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_report_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_REPORT_TEMPLATE_ID_REQUIRED"):
            tool.validate_payload({"mode": "compare"})

    def test_execute_stats(self):
        api = _make_api_mock()
        deps = _make_deps(api)
        idem, tx = _make_stores()
        tool = build_form_report_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        result = tool.execute({"mode": "stats"}, _make_proposal(), "key1", _make_context())
        assert result["status"] == 200
        api.stats.assert_called_once()


class TestFormExportTool:
    def test_build_succeeds(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_export_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        assert tool.tool_name == "form.export"
        assert tool.requires_human_approval is False

    def test_requires_submission_id(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_export_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_EXPORT_SUBMISSION_ID_REQUIRED"):
            tool.validate_payload({"format": "pdf"})

    def test_invalid_format(self):
        deps = _make_deps()
        idem, tx = _make_stores()
        tool = build_form_export_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        with pytest.raises(AIActionRuntimeError, match="FORM_EXPORT_FORMAT_INVALID"):
            tool.validate_payload({"submission_id": "s1", "format": "docx"})

    def test_execute_pdf(self):
        api = _make_api_mock()
        deps = _make_deps(api)
        idem, tx = _make_stores()
        tool = build_form_export_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        result = tool.execute({"submission_id": "s1", "format": "pdf"}, _make_proposal(), "key1", _make_context())
        assert "body_base64" in result
        api.print_submission.assert_called_once()

    def test_execute_xlsx(self):
        api = _make_api_mock()
        deps = _make_deps(api)
        idem, tx = _make_stores()
        tool = build_form_export_tool(dependencies=deps, idempotency_store=idem, transaction_manager=tx)
        result = tool.execute({"submission_id": "s1", "format": "xlsx"}, _make_proposal(), "key1", _make_context())
        assert "body_base64" in result
        api.export_submission.assert_called_once()


class TestFormToolsRegistration:
    def test_all_tools_registered_via_registry(self):
        from construction_pm.ai_action_tool_registry import build_ai_action_tools
        deps = _make_deps()
        idem, tx = _make_stores()
        tools = build_ai_action_tools(
            idempotency_store=idem,
            transaction_manager=tx,
            form_tools=deps,
        )
        tool_names = {t.tool_name for t in tools}
        expected = {
            "form.template_read",
            "form.template_write",
            "form.publish",
            "form.validate",
            "form.compare",
            "form.submission_read",
            "form.submission_write",
            "form.workflow",
            "form.report",
            "form.export",
        }
        assert expected == tool_names
        assert len(tools) == 10

    def test_no_form_tools_when_deps_absent(self):
        from construction_pm.ai_action_tool_registry import build_ai_action_tools
        from construction_pm.ai_action_comparison_tools import ProjectComparisonDependencies
        idem, tx = _make_stores()
        tools = build_ai_action_tools(
            idempotency_store=idem,
            transaction_manager=tx,
            project_comparison=MagicMock(spec=ProjectComparisonDependencies),
        )
        tool_names = {t.tool_name for t in tools}
        assert "form.template_read" not in tool_names

    def test_write_tools_require_approval(self):
        from construction_pm.ai_action_tool_registry import build_ai_action_tools
        deps = _make_deps()
        idem, tx = _make_stores()
        tools = build_ai_action_tools(
            idempotency_store=idem,
            transaction_manager=tx,
            form_tools=deps,
        )
        write_tools = [t for t in tools if t.action == "write"]
        read_tools = [t for t in tools if t.action == "read"]
        assert all(t.requires_human_approval for t in write_tools)
        assert all(not t.requires_human_approval for t in read_tools)
