"""Report Intelligence as AI action tools, over the existing report register.

§5 asks the assistant to discover report templates, generate project reports from
filters and date ranges, read back reports generated before, and export them.
:mod:`construction_pm.report_api` already does all of that for the Reports window: it
owns the subject catalogue, the parameter resolution, the immutable run snapshot, the
audit event, and the csv/xlsx/pdf rendering. This module only translates an
authenticated AI session into the ``AuthorizationContext`` and scope arguments
``ReportAPI`` expects. It computes nothing of its own.

That restriction is the point. A tool that filtered rows or rendered a document beside
the service would give the assistant a second reporting path whose numbers could
disagree with the window the engineer is looking at - and a report whose figures come
from the model rather than from ``AuthoritativeReportDataset`` is worse than no report.
So every result here is the service's own contract dict, including its refusals, which
arrive as ``category``/``code`` rather than as an exception.

Two things are deliberately absent:

* **Charts.** No part of ``report_export`` or ``report_pdf`` renders a chart, so no tool
  claims to. A run carries the table rows a chart would be built from, and
  ``report.export_run`` marks the omission instead of staying quiet about it.
* **Form-submission reporting.** Aggregating submitted forms belongs to
  :mod:`construction_pm.ai_action_form_tools` (``form_report_summarize`` and its
  neighbours), which reads the Form Builder store. The subjects here are the
  project-control ones the report dataset actually supports.

Two rules hold for all seven tools, same as the form surface: the tenant, project,
revision and actor come from the authenticated runtime context and never from the
payload, and the authorization context is rebuilt on every invoke - re-reading the
membership grant where the deployment has one - so a revoked member stops being able
to generate reports on the next call rather than the next restart.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    ProjectAccessResolver,
)
from .report_api import REPORT_API_VERSION, ReportAPI
from .report_export import (
    REPORT_EXPORT_FORMATS,
    REPORT_EXPORT_LOCALES,
    ReportExportDocument,
)


# The formats and locales are read from the module that implements them rather than
# restated here, so a tool cannot advertise an export the renderer would refuse.
_FORMATS = tuple(REPORT_EXPORT_FORMATS)
_LOCALES = tuple(REPORT_EXPORT_LOCALES)


def _server_now() -> datetime:
    """Server time for a run stamp.

    ``ReportRun.generated_at`` belongs to an immutable snapshot, so the model that asked
    for the report never supplies it: a payload-carried timestamp would let a report
    generated today be filed as last week's.
    """

    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class ReportToolDependencies:
    """The report register plus the grant source the deployment authorizes with.

    ``project_access`` is optional because a role-based policy answers accounts that
    carry their permissions directly; where a per-project membership store exists the
    grant is re-read on every invoke, so revocation bites immediately.
    """

    report_api: ReportAPI
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None


def _auth_context(
    context: AIActionRuntimeContext,
    dependencies: ReportToolDependencies,
) -> AuthorizationContext:
    """Rebuild the Engineering authorization context from the session scope."""

    context.validate()
    auth = AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
        account_type=context.account_type,
    )
    resolver = dependencies.project_access
    if resolver is not None:
        auth = auth.with_grant(
            resolver.grant_for(
                context.tenant_id, context.project_id, context.subject_id
            )
        )
    return auth


# ---------------------------------------------------------------------------
# payload validation helpers
# ---------------------------------------------------------------------------

_PARAMETER_KEY_MAX = 64
_ID_MAX = 120


def _text(
    payload: Mapping[str, object], key: str, *, required: bool, max_len: int = _ID_MAX
) -> str:
    value = payload.get(key)
    if value is None:
        if required:
            raise AIActionRuntimeError(f"REPORT_TOOL_{key.upper()}_REQUIRED")
        return ""
    if not isinstance(value, str) or (required and not value.strip()):
        raise AIActionRuntimeError(f"REPORT_TOOL_{key.upper()}_INVALID")
    if len(value) > max_len:
        raise AIActionRuntimeError(f"REPORT_TOOL_{key.upper()}_TOO_LONG")
    return value.strip()


def _choice(
    payload: Mapping[str, object], key: str, allowed: tuple[str, ...], default: str
) -> str:
    value = payload.get(key)
    if value is None:
        return default
    if not isinstance(value, str) or value not in allowed:
        raise AIActionRuntimeError(f"REPORT_TOOL_{key.upper()}_INVALID")
    return value


def _parameters(payload: Mapping[str, object]) -> dict[str, Any]:
    """Filter values as JSON scalars.

    ``resolve_parameters`` does the real work - it refuses a key the subject has no
    parameter for and coerces each value against the field's type - so this only keeps a
    nested object or list from reaching the register, where it would be stored as a
    snapshot parameter the Reports window cannot display.
    """

    value = payload.get("parameters")
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise AIActionRuntimeError("REPORT_TOOL_PARAMETERS_INVALID")
    resolved: dict[str, Any] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key.strip() or len(key) > _PARAMETER_KEY_MAX:
            raise AIActionRuntimeError("REPORT_TOOL_PARAMETERS_INVALID")
        if item is None or isinstance(item, (str, int, float, bool)):
            resolved[key.strip()] = item
        else:
            raise AIActionRuntimeError("REPORT_TOOL_PARAMETERS_INVALID")
    return resolved


def _revision(context: AIActionRuntimeContext) -> int:
    """The pinned project revision as the register requires an ``int``.

    Strict form, matching the schedule tools: ``"07"`` is not a revision this deployment
    would have issued, and accepting it would let a session pin ``7`` while its proposal
    claims to be ordered against something else.
    """

    raw = context.project_revision_id
    try:
        number = int(raw, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("REPORT_TOOL_PROJECT_REVISION_INVALID") from exc
    if number < 0 or str(number) != str(raw).strip():
        raise AIActionRuntimeError("REPORT_TOOL_PROJECT_REVISION_INVALID")
    return number


# ---------------------------------------------------------------------------
# tool specs
# ---------------------------------------------------------------------------

_REPORT_ID = {"type": "string", "minLength": 1, "maxLength": _ID_MAX}
_RUN_ID = {"type": "string", "minLength": 1, "maxLength": _ID_MAX}
_PARAMETERS = {
    "type": "object",
    "additionalProperties": True,
    "description": (
        "Filters and date ranges keyed by the parameter names report.catalogue lists "
        "for the subject; every value is a single scalar."
    ),
}
_NO_PROPERTIES: dict[str, Any] = {}


@dataclass(frozen=True)
class _ToolSpec:
    tool_name: str
    action: str
    description: str
    input_schema: dict[str, Any]
    validate: Callable[[Mapping[str, object]], dict[str, Any]]
    run: Callable[[ReportAPI, AuthorizationContext, AIActionRuntimeContext, dict], Any]
    requires_human_approval: bool = False


report_catalogue = _ToolSpec(
    tool_name="report.catalogue",
    action="read",
    description=(
        "List what the report register can produce: each subject with its fields, the "
        "parameter filters and date ranges each subject accepts, the export formats and "
        "locales, and the schedule cadences. Read it before asking for a definition, "
        "because it is the only place the legal filter names are written down."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": [],
        "properties": _NO_PROPERTIES,
    },
    validate=lambda p: {},
    run=lambda api, auth, context, v: api.catalogue(),
)

report_list_definitions = _ToolSpec(
    tool_name="report.list_definitions",
    action="read",
    description=(
        "Discover the saved report definitions of the session's project, narrowed by "
        "subject or name search. Each row carries the columns and parameter bindings the "
        "definition was saved with, which are the only parameters a run may receive. "
        "Needs the project read permission."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": [],
        "properties": {
            "subject": {"type": "string", "minLength": 1, "maxLength": 64},
            "search": {"type": "string", "maxLength": 200},
        },
    },
    validate=lambda p: {
        "subject": _text(p, "subject", required=False, max_len=64),
        "search": _text(p, "search", required=False, max_len=200),
    },
    run=lambda api, auth, context, v: api.list_definitions(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        context=auth,
        subject=v["subject"] or None,
        search=v["search"] or None,
    ),
)

report_read_definition = _ToolSpec(
    tool_name="report.read_definition",
    action="read",
    description=(
        "Read one saved report definition: its subject, columns, description and "
        "parameter bindings. A definition the project has not saved is refused with "
        "REPORT_NOT_FOUND rather than answered with a similar one. Needs the project "
        "read permission."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["report_id"],
        "properties": {"report_id": _REPORT_ID},
    },
    validate=lambda p: {"report_id": _text(p, "report_id", required=True)},
    run=lambda api, auth, context, v: api.read_definition(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        report_id=v["report_id"],
        context=auth,
    ),
)


def _run_report(
    api: ReportAPI,
    auth: AuthorizationContext,
    context: AIActionRuntimeContext,
    v: dict[str, Any],
) -> Any:
    return api.run_report(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        project_revision=_revision(context),
        report_id=str(v["report_id"]),
        context=auth,
        actor_id=context.subject_id,
        occurred_at=_server_now(),
        parameters=dict(v["parameters"]),
    )


report_run = _ToolSpec(
    tool_name="report.run",
    action="execute",
    requires_human_approval=True,
    description=(
        "Generate a report now from the project's authoritative data: the definition's "
        "columns, narrowed by the parameters you pass, pinned to the session's project "
        "revision. It stores an immutable run and its audit event, so it waits for "
        "approval. An empty project answers with an empty table, never with invented "
        "figures. Needs the project read permission."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["report_id"],
        "properties": {"report_id": _REPORT_ID, "parameters": _PARAMETERS},
    },
    validate=lambda p: {
        "report_id": _text(p, "report_id", required=True),
        "parameters": _parameters(p),
    },
    run=_run_report,
)

report_list_runs = _ToolSpec(
    tool_name="report.list_runs",
    action="read",
    description=(
        "List the runs previously generated for one report definition, with each run's "
        "pinned project revision, row count, parameter values and author. This is how an "
        "earlier report is found again; its rows come from report.read_run. Needs the "
        "project read permission."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["report_id"],
        "properties": {"report_id": _REPORT_ID},
    },
    validate=lambda p: {"report_id": _text(p, "report_id", required=True)},
    run=lambda api, auth, context, v: api.list_runs(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        report_id=v["report_id"],
        context=auth,
    ),
)

report_read_run = _ToolSpec(
    tool_name="report.read_run",
    action="read",
    description=(
        "Read one stored run snapshot: its columns, its rows, and each parameter value "
        "with its source (explicit or the definition's default). The snapshot is "
        "immutable, so a run read today still holds the data of the revision it was "
        "generated against. Needs the project read permission."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["report_id", "run_id"],
        "properties": {"report_id": _REPORT_ID, "run_id": _RUN_ID},
    },
    validate=lambda p: {
        "report_id": _text(p, "report_id", required=True),
        "run_id": _text(p, "run_id", required=True),
    },
    run=lambda api, auth, context, v: api.read_run(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        report_id=v["report_id"],
        run_id=v["run_id"],
        context=auth,
    ),
)


def _run_export(
    api: ReportAPI,
    auth: AuthorizationContext,
    context: AIActionRuntimeContext,
    v: dict[str, Any],
) -> Any:
    return api.export_run(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        report_id=str(v["report_id"]),
        run_id=str(v["run_id"]),
        export_format=str(v["format"]),
        context=auth,
        locale=str(v["locale"]),
    )


report_export_run = _ToolSpec(
    tool_name="report.export_run",
    action="read",
    description=(
        "Export a stored run as csv, xlsx or pdf. The document returns base64-encoded "
        "with its filename, content type, row count and sha256. Only that run's snapshot "
        "is rendered, so a filter added afterwards cannot change it, and no chart is "
        "included because the report pipeline renders none. Needs the project read "
        "permission."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["report_id", "run_id", "format"],
        "properties": {
            "report_id": _REPORT_ID,
            "run_id": _RUN_ID,
            "format": {"type": "string", "enum": list(_FORMATS)},
            "locale": {"type": "string", "enum": list(_LOCALES)},
        },
    },
    validate=lambda p: {
        "report_id": _text(p, "report_id", required=True),
        "run_id": _text(p, "run_id", required=True),
        "format": _choice(p, "format", _FORMATS, "csv"),
        "locale": _choice(p, "locale", _LOCALES, "en"),
    },
    run=_run_export,
)


_SPECS: tuple[_ToolSpec, ...] = (
    report_catalogue,
    report_list_definitions,
    report_read_definition,
    report_run,
    report_list_runs,
    report_read_run,
    report_export_run,
)

REPORT_TOOL_NAMES: tuple[str, ...] = tuple(spec.tool_name for spec in _SPECS)


def _result(response: Any) -> dict[str, Any]:
    """Normalise the register's answer into the tool's JSON result.

    ``export_run`` is the only method answering with a document object instead of a
    contract dict; everything else passes through with its ``contract_version`` intact so
    a caller can tell a report answer from a Gateway envelope.
    """

    if isinstance(response, ReportExportDocument):
        return {
            "contract_version": REPORT_API_VERSION,
            "kind": "report_export_document",
            "report_id": response.report_id,
            "run_id": response.run_id,
            "format": response.export_format,
            "filename": response.filename,
            "content_type": response.content_type,
            "row_count": response.row_count,
            "byte_length": len(response.data),
            "content_sha256": response.content_sha256,
            "body_base64": base64.b64encode(response.data).decode("ascii"),
            # Saying this out loud keeps a model from describing the table it was handed
            # as a chart the plugin could have rendered.
            "charts": "UNSUPPORTED_IN_REPORT_PIPELINE",
        }
    if not isinstance(response, Mapping):
        raise AIActionRuntimeError("REPORT_TOOL_UNEXPECTED_RESPONSE")
    return dict(response)


def _build(spec: _ToolSpec) -> Callable[..., AIActionToolDefinition]:
    """Turn one spec into the builder the shared AI action registry calls.

    ``idempotency_store`` and ``transaction_manager`` are unused: the report service owns
    its transaction, its idempotency keys and its audit append, and a second transaction
    wrapper around it would order a run against something other than the revision the
    Gateway pinned.
    """

    declared = frozenset(spec.input_schema.get("properties") or {})

    def builder(
        *,
        dependencies: ReportToolDependencies,
        idempotency_store: AIActionExecutionIdempotencyStore,
        transaction_manager: object,
    ) -> AIActionToolDefinition:
        def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
            if not isinstance(payload, Mapping):
                raise AIActionRuntimeError("REPORT_TOOL_PAYLOAD_INVALID")
            # The runtime never checks a payload against ``input_schema``, so this refusal
            # is the only thing keeping a scope claim out of a report request: tolerating
            # ``project_id`` here would teach every later tool that scope may arrive with
            # the payload.
            unexpected = sorted(set(payload) - declared)
            if unexpected:
                raise AIActionRuntimeError(
                    "REPORT_TOOL_PAYLOAD_UNDECLARED:" + ",".join(unexpected)
                )
            return spec.validate(payload)

        def execute(
            payload: Mapping[str, object],
            proposal: AIActionProposal,
            idempotency_key: str,
            context: AIActionRuntimeContext,
        ) -> Mapping[str, object]:
            # ``payload`` is the record validate_payload produced during proposal
            # approval, so it is already checked; re-validating would refuse the keys
            # spec.validate itself derives.
            if (
                proposal.tenant_id != context.tenant_id
                or proposal.project_id != context.project_id
                or proposal.project_revision_id != context.project_revision_id
                or proposal.requested_by != context.subject_id
            ):
                raise AIActionRuntimeError("REPORT_TOOL_SCOPE_MISMATCH")
            auth = _auth_context(context, dependencies)
            return _result(
                spec.run(dependencies.report_api, auth, context, dict(payload))
            )

        return AIActionToolDefinition(
            tool_name=spec.tool_name,
            action=spec.action,
            resource_domain="report",
            requires_human_approval=spec.requires_human_approval,
            validate_payload=validate_payload,
            execute=execute,
            description=spec.description,
            input_schema=spec.input_schema,
        )

    builder.__name__ = f"build_{spec.tool_name.replace('.', '_')}_tool"
    return builder


def build_report_tool(
    spec: _ToolSpec,
    *,
    dependencies: ReportToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build one tool from its spec, for callers that hold the spec itself."""

    return _build(spec)(
        dependencies=dependencies,
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )


def build_report_intelligence_tools(
    *,
    dependencies: ReportToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the §5 surface: catalogue, definitions, runs, and exports."""

    return tuple(
        build_report_tool(
            spec,
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        for spec in _SPECS
    )


__all__ = [
    "REPORT_TOOL_NAMES",
    "ReportToolDependencies",
    "build_report_intelligence_tools",
    "build_report_tool",
]
