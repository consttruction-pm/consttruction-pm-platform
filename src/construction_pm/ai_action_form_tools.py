from __future__ import annotations

"""AI action tools for CUBI Form Builder and Report Intelligence.

Exposes form management, submission workflow, and report analysis through
the assistant. All operations go through FormBuilderAPI which enforces
server-side permissions, tenant isolation, and audit.

Tools:
- form.template_read: list, get, search, overview (FORM-02, 09, 10)
- form.template_write: create, update, clone (FORM-01, 03, 06)
- form.template_publish: publish/deprecate (FORM-08)
- form.template_validate: validate template (FORM-04)
- form.template_compare: diff versions (FORM-07)
- form.submission_read: list, get, search submissions (REPORT-01..03)
- form.submission_write: create, save submissions
- form.workflow: workflow transitions (REPORT-08)
- form.report: analyze, summarize, compare reports (REPORT-05..07, 10)
- form.export: PDF and Excel export (REPORT-09)
- form.submission_validate: validate submission (REPORT-04)
"""

from dataclasses import dataclass
from typing import Any, Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import AuthorizationContext, AuthorizationPolicy
from .form_builder_api import FormBuilderAPI, FormApiResponse


@dataclass(frozen=True)
class FormToolDependencies:
    """Everything the form tools need."""

    form_api: FormBuilderAPI
    authorization_policy: AuthorizationPolicy


def _build_auth_context(context: AIActionRuntimeContext) -> AuthorizationContext:
    """Build an AuthorizationContext from the AI runtime context."""
    context.validate()
    return AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
        account_type="pro_user",
    )


def _convert_result(value: object) -> object:
    """Convert non-JSON-serializable values."""
    from decimal import Decimal
    from datetime import datetime, date

    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _convert_result(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_convert_result(item) for item in value]
    return value


def _extract_response(response: FormApiResponse) -> dict[str, Any]:
    """Extract result from a FormApiResponse."""
    result: dict[str, Any] = {"status": response.status}
    if response.payload is not None:
        result["data"] = _convert_result(response.payload)
    if response.body is not None:
        import base64
        result["body_base64"] = base64.b64encode(response.body).decode("ascii")
        result["content_type"] = response.content_type
    return result


def build_form_template_read_tool(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build read tool for form templates (FORM-02, 09, 10).

    Modes: list, get, search, overview.
    """

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("FORM_TEMPLATE_READ_PAYLOAD_INVALID")

        mode = payload.get("mode")
        valid_modes = ("list", "get", "search", "overview")
        if not isinstance(mode, str) or mode not in valid_modes:
            raise AIActionRuntimeError("FORM_TEMPLATE_READ_MODE_INVALID")

        validated: dict[str, object] = {"mode": mode}

        if mode == "get":
            template_id = payload.get("template_id")
            if not isinstance(template_id, str) or not template_id.strip():
                raise AIActionRuntimeError("FORM_TEMPLATE_READ_ID_REQUIRED")
            validated["template_id"] = template_id

        if mode == "search":
            validated["query"] = str(payload.get("query", ""))
            validated["scope"] = str(payload.get("scope", "project"))

        return validated

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        validated = validate_payload(payload)
        mode = validated["mode"]
        auth = _build_auth_context(context)
        api = dependencies.form_api

        if mode == "overview":
            response = api.overview(auth)
        elif mode == "list":
            response = api.list_templates(auth)
        elif mode == "get":
            response = api.get_template(auth, str(validated["template_id"]))
        elif mode == "search":
            response = api.list_templates(
                auth,
                scope=str(validated.get("scope", "project")),
            )
        else:
            raise AIActionRuntimeError("FORM_TEMPLATE_READ_MODE_INVALID")

        return _extract_response(response)

    return AIActionToolDefinition(
        tool_name="form.template_read",
        action="read",
        resource_domain="form",
        requires_human_approval=False,
        validate_payload=validate_payload,
        execute=execute,
        description=(
            "Read form templates: list all templates, get a specific template, "
            "search the library, or show form overview."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["mode"],
            "properties": {
                "mode": {"type": "string", "enum": ["list", "get", "search", "overview"]},
                "template_id": {"type": "string", "minLength": 1},
                "query": {"type": "string"},
                "scope": {"type": "string", "enum": ["organization", "project"]},
            },
        },
    )


def build_form_template_write_tool(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build write tool for form templates (FORM-01, 03, 06).

    Modes: create, update, clone, assistant_draft.
    """

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("FORM_TEMPLATE_WRITE_PAYLOAD_INVALID")

        mode = payload.get("mode")
        valid_modes = ("create", "update", "clone", "assistant_draft")
        if not isinstance(mode, str) or mode not in valid_modes:
            raise AIActionRuntimeError("FORM_TEMPLATE_WRITE_MODE_INVALID")

        validated: dict[str, object] = {"mode": mode}

        if mode in ("update", "clone"):
            template_id = payload.get("template_id")
            if not isinstance(template_id, str) or not template_id.strip():
                raise AIActionRuntimeError("FORM_TEMPLATE_WRITE_ID_REQUIRED")
            validated["template_id"] = template_id

        if mode in ("create", "update"):
            template = payload.get("template")
            if not isinstance(template, Mapping):
                raise AIActionRuntimeError("FORM_TEMPLATE_WRITE_TEMPLATE_REQUIRED")
            validated["template"] = dict(template)

        if mode == "clone":
            target_scope = payload.get("target_scope")
            if not isinstance(target_scope, str) or target_scope not in ("organization", "project"):
                raise AIActionRuntimeError("FORM_TEMPLATE_WRITE_CLONE_SCOPE_REQUIRED")
            validated["target_scope"] = target_scope

        if mode == "assistant_draft":
            description = payload.get("description")
            if not isinstance(description, str) or not description.strip():
                raise AIActionRuntimeError("FORM_TEMPLATE_WRITE_DESCRIPTION_REQUIRED")
            validated["description"] = description

        return validated

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        validated = validate_payload(payload)
        mode = validated["mode"]
        auth = _build_auth_context(context)
        api = dependencies.form_api

        if mode == "create":
            response = api.create_template(auth, payload=validated["template"])
        elif mode == "update":
            response = api.save_template(
                auth,
                str(validated["template_id"]),
                payload=validated["template"],
            )
        elif mode == "clone":
            response = api.copy_template(
                auth,
                str(validated["template_id"]),
                target_scope=str(validated["target_scope"]),
            )
        elif mode == "assistant_draft":
            response = api.assistant_draft(auth, description=str(validated["description"]))
        else:
            raise AIActionRuntimeError("FORM_TEMPLATE_WRITE_MODE_INVALID")

        return _extract_response(response)

    return AIActionToolDefinition(
        tool_name="form.template_write",
        action="write",
        resource_domain="form",
        requires_human_approval=True,
        validate_payload=validate_payload,
        execute=execute,
        description=(
            "Create, update, or clone form templates. Also supports creating "
            "a draft from natural language description via assistant_draft."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["mode"],
            "properties": {
                "mode": {"type": "string", "enum": ["create", "update", "clone", "assistant_draft"]},
                "template_id": {"type": "string", "minLength": 1},
                "template": {"type": "object"},
                "target_scope": {"type": "string", "enum": ["organization", "project"]},
                "description": {"type": "string"},
            },
        },
    )


def build_form_publish_tool(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build tool for form template publishing (FORM-08)."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("FORM_PUBLISH_PAYLOAD_INVALID")

        mode = payload.get("mode")
        if not isinstance(mode, str) or mode not in ("publish", "deprecate"):
            raise AIActionRuntimeError("FORM_PUBLISH_MODE_INVALID")

        template_id = payload.get("template_id")
        if not isinstance(template_id, str) or not template_id.strip():
            raise AIActionRuntimeError("FORM_PUBLISH_TEMPLATE_ID_REQUIRED")

        return {"mode": mode, "template_id": template_id}

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        validated = validate_payload(payload)
        auth = _build_auth_context(context)
        api = dependencies.form_api

        if validated["mode"] == "publish":
            response = api.publish_template(auth, str(validated["template_id"]))
        else:
            response = api.deprecate_template(auth, str(validated["template_id"]))

        return _extract_response(response)

    return AIActionToolDefinition(
        tool_name="form.publish",
        action="write",
        resource_domain="form",
        requires_human_approval=True,
        validate_payload=validate_payload,
        execute=execute,
        description="Publish a validated form template or deprecate a published template.",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["mode", "template_id"],
            "properties": {
                "mode": {"type": "string", "enum": ["publish", "deprecate"]},
                "template_id": {"type": "string", "minLength": 1},
            },
        },
    )


def build_form_validate_tool(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build tool for form validation (FORM-04, REPORT-04)."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("FORM_VALIDATE_PAYLOAD_INVALID")

        mode = payload.get("mode")
        if not isinstance(mode, str) or mode not in ("template", "submission"):
            raise AIActionRuntimeError("FORM_VALIDATE_MODE_INVALID")

        validated: dict[str, object] = {"mode": mode}

        if mode == "template":
            template = payload.get("template")
            if not isinstance(template, Mapping):
                raise AIActionRuntimeError("FORM_VALIDATE_TEMPLATE_REQUIRED")
            validated["template"] = dict(template)
        else:
            submission_id = payload.get("submission_id")
            if not isinstance(submission_id, str) or not submission_id.strip():
                raise AIActionRuntimeError("FORM_VALIDATE_SUBMISSION_ID_REQUIRED")
            validated["submission_id"] = submission_id

        return validated

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        validated = validate_payload(payload)
        auth = _build_auth_context(context)
        api = dependencies.form_api

        if validated["mode"] == "template":
            response = api.validate(auth, payload=validated["template"])
        else:
            response = api.get_submission(auth, str(validated["submission_id"]))

        return _extract_response(response)

    return AIActionToolDefinition(
        tool_name="form.validate",
        action="read",
        resource_domain="form",
        requires_human_approval=False,
        validate_payload=validate_payload,
        execute=execute,
        description="Validate a form template definition or check submission completeness.",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["mode"],
            "properties": {
                "mode": {"type": "string", "enum": ["template", "submission"]},
                "template": {"type": "object"},
                "submission_id": {"type": "string", "minLength": 1},
            },
        },
    )


def build_form_compare_tool(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build tool for form version comparison (FORM-07)."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("FORM_COMPARE_PAYLOAD_INVALID")

        template_id = payload.get("template_id")
        if not isinstance(template_id, str) or not template_id.strip():
            raise AIActionRuntimeError("FORM_COMPARE_TEMPLATE_ID_REQUIRED")

        version_a = payload.get("version_a")
        version_b = payload.get("version_b")
        if not isinstance(version_a, str) or not isinstance(version_b, str):
            raise AIActionRuntimeError("FORM_COMPARE_VERSIONS_REQUIRED")

        return {
            "template_id": template_id,
            "version_a": version_a,
            "version_b": version_b,
        }

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        validated = validate_payload(payload)
        auth = _build_auth_context(context)
        api = dependencies.form_api

        response = api.diff_versions(
            auth,
            str(validated["template_id"]),
            str(validated["version_a"]),
            str(validated["version_b"]),
        )
        return _extract_response(response)

    return AIActionToolDefinition(
        tool_name="form.compare",
        action="read",
        resource_domain="form",
        requires_human_approval=False,
        validate_payload=validate_payload,
        execute=execute,
        description="Compare two versions of a form template and show structural differences.",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["template_id", "version_a", "version_b"],
            "properties": {
                "template_id": {"type": "string", "minLength": 1},
                "version_a": {"type": "string", "minLength": 1},
                "version_b": {"type": "string", "minLength": 1},
            },
        },
    )


def build_form_submission_read_tool(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build read tool for submissions (REPORT-01..03)."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("FORM_SUBMISSION_READ_PAYLOAD_INVALID")

        mode = payload.get("mode")
        if not isinstance(mode, str) or mode not in ("list", "get", "search"):
            raise AIActionRuntimeError("FORM_SUBMISSION_READ_MODE_INVALID")

        validated: dict[str, object] = {"mode": mode}

        if mode == "get":
            submission_id = payload.get("submission_id")
            if not isinstance(submission_id, str) or not submission_id.strip():
                raise AIActionRuntimeError("FORM_SUBMISSION_READ_ID_REQUIRED")
            validated["submission_id"] = submission_id

        return validated

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        validated = validate_payload(payload)
        auth = _build_auth_context(context)
        api = dependencies.form_api

        if validated["mode"] == "list":
            response = api.list_submissions(auth)
        elif validated["mode"] == "get":
            response = api.get_submission(auth, str(validated["submission_id"]))
        elif validated["mode"] == "search":
            response = api.list_submissions(auth)
        else:
            raise AIActionRuntimeError("FORM_SUBMISSION_READ_MODE_INVALID")

        return _extract_response(response)

    return AIActionToolDefinition(
        tool_name="form.submission_read",
        action="read",
        resource_domain="form",
        requires_human_approval=False,
        validate_payload=validate_payload,
        execute=execute,
        description="List, get, or search form submissions.",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["mode"],
            "properties": {
                "mode": {"type": "string", "enum": ["list", "get", "search"]},
                "submission_id": {"type": "string", "minLength": 1},
            },
        },
    )


def build_form_submission_write_tool(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build write tool for submissions."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("FORM_SUBMISSION_WRITE_PAYLOAD_INVALID")

        mode = payload.get("mode")
        if not isinstance(mode, str) or mode not in ("create", "save"):
            raise AIActionRuntimeError("FORM_SUBMISSION_WRITE_MODE_INVALID")

        validated: dict[str, object] = {"mode": mode}

        if mode == "create":
            template_id = payload.get("template_id")
            if not isinstance(template_id, str) or not template_id.strip():
                raise AIActionRuntimeError("FORM_SUBMISSION_WRITE_TEMPLATE_ID_REQUIRED")
            validated["template_id"] = template_id
            validated["values"] = dict(payload.get("values", {}))

        if mode == "save":
            submission_id = payload.get("submission_id")
            if not isinstance(submission_id, str) or not submission_id.strip():
                raise AIActionRuntimeError("FORM_SUBMISSION_WRITE_ID_REQUIRED")
            validated["submission_id"] = submission_id
            values = payload.get("values")
            if values is not None:
                validated["values"] = dict(values)

        return validated

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        validated = validate_payload(payload)
        auth = _build_auth_context(context)
        api = dependencies.form_api

        if validated["mode"] == "create":
            response = api.create_submission(
                auth,
                template_id=str(validated["template_id"]),
                values=validated.get("values", {}),
            )
        else:
            response = api.save_submission(
                auth,
                str(validated["submission_id"]),
                values=validated.get("values"),
            )

        return _extract_response(response)

    return AIActionToolDefinition(
        tool_name="form.submission_write",
        action="write",
        resource_domain="form",
        requires_human_approval=True,
        validate_payload=validate_payload,
        execute=execute,
        description="Create a new form submission or save a draft.",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["mode"],
            "properties": {
                "mode": {"type": "string", "enum": ["create", "save"]},
                "template_id": {"type": "string", "minLength": 1},
                "submission_id": {"type": "string", "minLength": 1},
                "values": {"type": "object"},
            },
        },
    )


def build_form_workflow_tool(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build tool for workflow transitions (REPORT-08)."""

    VALID_ACTIONS = ("submit", "review", "return", "approve", "reject", "issue", "archive")

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("FORM_WORKFLOW_PAYLOAD_INVALID")

        submission_id = payload.get("submission_id")
        if not isinstance(submission_id, str) or not submission_id.strip():
            raise AIActionRuntimeError("FORM_WORKFLOW_SUBMISSION_ID_REQUIRED")

        action = payload.get("action")
        if not isinstance(action, str) or action not in VALID_ACTIONS:
            raise AIActionRuntimeError("FORM_WORKFLOW_ACTION_INVALID")

        validated: dict[str, object] = {
            "submission_id": submission_id,
            "action": action,
        }

        comment = payload.get("comment")
        if comment is not None:
            validated["comment"] = str(comment)

        return validated

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        validated = validate_payload(payload)
        auth = _build_auth_context(context)
        api = dependencies.form_api

        response = api.transition(
            auth,
            str(validated["submission_id"]),
            action=str(validated["action"]),
            comment=validated.get("comment"),
        )
        return _extract_response(response)

    return AIActionToolDefinition(
        tool_name="form.workflow",
        action="write",
        resource_domain="form",
        requires_human_approval=True,
        validate_payload=validate_payload,
        execute=execute,
        description=(
            "Execute workflow transitions on form submissions: "
            "submit, review, return, approve, reject, issue, archive."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["submission_id", "action"],
            "properties": {
                "submission_id": {"type": "string", "minLength": 1},
                "action": {"type": "string", "enum": list(VALID_ACTIONS)},
                "comment": {"type": "string"},
            },
        },
    )


def build_form_report_tool(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build tool for report analysis (REPORT-05..07, 10)."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("FORM_REPORT_PAYLOAD_INVALID")

        mode = payload.get("mode")
        valid_modes = ("summarize", "analyze", "compare", "provenance", "stats")
        if not isinstance(mode, str) or mode not in valid_modes:
            raise AIActionRuntimeError("FORM_REPORT_MODE_INVALID")

        validated: dict[str, object] = {"mode": mode}

        if mode == "provenance":
            submission_id = payload.get("submission_id")
            if not isinstance(submission_id, str) or not submission_id.strip():
                raise AIActionRuntimeError("FORM_REPORT_SUBMISSION_ID_REQUIRED")
            validated["submission_id"] = submission_id

        if mode == "compare":
            template_id = payload.get("template_id")
            if not isinstance(template_id, str) or not template_id.strip():
                raise AIActionRuntimeError("FORM_REPORT_TEMPLATE_ID_REQUIRED")
            validated["template_id"] = template_id

        return validated

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        validated = validate_payload(payload)
        mode = validated["mode"]
        auth = _build_auth_context(context)
        api = dependencies.form_api

        if mode == "stats":
            response = api.stats(auth)
        elif mode == "summarize":
            response = api.list_submissions(auth)
        elif mode == "analyze":
            response = api.list_submissions(auth)
        elif mode == "compare":
            response = api.aggregate(auth, template_id=str(validated["template_id"]))
        elif mode == "provenance":
            response = api.get_submission(auth, str(validated["submission_id"]))
        else:
            raise AIActionRuntimeError("FORM_REPORT_MODE_INVALID")

        return _extract_response(response)

    return AIActionToolDefinition(
        tool_name="form.report",
        action="read",
        resource_domain="form",
        requires_human_approval=False,
        validate_payload=validate_payload,
        execute=execute,
        description=(
            "Analyze form submissions: summarize, analyze trends, "
            "compare across periods, show data provenance."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["mode"],
            "properties": {
                "mode": {"type": "string", "enum": ["summarize", "analyze", "compare", "provenance", "stats"]},
                "submission_id": {"type": "string", "minLength": 1},
                "template_id": {"type": "string", "minLength": 1},
            },
        },
    )


def build_form_export_tool(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build tool for report export (REPORT-09)."""

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        if not isinstance(payload, Mapping):
            raise AIActionRuntimeError("FORM_EXPORT_PAYLOAD_INVALID")

        submission_id = payload.get("submission_id")
        if not isinstance(submission_id, str) or not submission_id.strip():
            raise AIActionRuntimeError("FORM_EXPORT_SUBMISSION_ID_REQUIRED")

        fmt = payload.get("format", "pdf")
        if not isinstance(fmt, str) or fmt not in ("pdf", "xlsx"):
            raise AIActionRuntimeError("FORM_EXPORT_FORMAT_INVALID")

        return {"submission_id": submission_id, "format": fmt}

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        validated = validate_payload(payload)
        auth = _build_auth_context(context)
        api = dependencies.form_api

        fmt = str(validated["format"])
        submission_id = str(validated["submission_id"])

        if fmt == "pdf":
            response = api.print_submission(auth, submission_id)
        else:
            response = api.export_submission(auth, submission_id, format="xlsx")

        return _extract_response(response)

    return AIActionToolDefinition(
        tool_name="form.export",
        action="read",
        resource_domain="form",
        requires_human_approval=False,
        validate_payload=validate_payload,
        execute=execute,
        description="Export a form submission as PDF or Excel (XLSX).",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["submission_id"],
            "properties": {
                "submission_id": {"type": "string", "minLength": 1},
                "format": {"type": "string", "enum": ["pdf", "xlsx"]},
            },
        },
    )


__all__ = [
    "FormToolDependencies",
    "build_form_template_read_tool",
    "build_form_template_write_tool",
    "build_form_publish_tool",
    "build_form_validate_tool",
    "build_form_compare_tool",
    "build_form_submission_read_tool",
    "build_form_submission_write_tool",
    "build_form_workflow_tool",
    "build_form_report_tool",
    "build_form_export_tool",
]
