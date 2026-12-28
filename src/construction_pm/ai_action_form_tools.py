"""Operational AI action tools for CUBI Form Builder and Report Intelligence.

Every tool here is a thin, schema-checked bridge to a real ``FormBuilderAPI``
method: the assistant never composes a form, a submission, or a number on its
own. The API is the single authority for validation, formulas, tenant isolation,
approval workflow, and its own per-method permission gate; the Gateway contract
adds the matching Engineering permission in front of it.

Tool identifiers are the mission IDs of Workstream A:

FORM-01 ``form_create`` · FORM-02 ``form_read`` · FORM-03 ``form_update`` ·
FORM-04 ``form_validate`` · FORM-05 ``form_preview`` · FORM-06 ``form_clone`` ·
FORM-07 ``form_compare_versions`` · FORM-08 ``form_publish`` · FORM-09
``form_list`` · FORM-10 ``form_library_search`` · REPORT-01
``form_submission_list`` · REPORT-02 ``form_submission_read`` · REPORT-03
``form_submission_search`` · REPORT-04 ``form_submission_validate`` · REPORT-05
``form_report_summarize`` · REPORT-06 ``form_report_analyze`` · REPORT-07
``form_report_compare`` · REPORT-08 ``form_approval_status`` · REPORT-09
``form_report_export`` · REPORT-10 ``form_report_provenance``.

``form_submission_write`` and ``form_workflow`` predate that table and stay: they
are the only submission-capture and approval-action surfaces, so removing them
would narrow the assistant rather than extend it.

Two rules hold for all of them. ``project_id`` is taken from the authenticated
runtime context and never from the payload, so the model cannot point a call at
another project. And the authorization context is rebuilt on every invocation
from the session's stored account type plus the membership row read back from the
collaboration store, so a revoked or downgraded grant bites on the next call.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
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
from .form_builder import (
    FORM_TEMPLATE_CONTRACT,
    LIBRARY_ORGANIZATION,
    LIBRARY_PROJECT,
    LIBRARY_SCOPES,
)
from .form_builder_api import FORM_API_VERSION, FormBuilderAPI, FormApiResponse


@dataclass(frozen=True)
class FormToolDependencies:
    """Everything the form tools need.

    ``project_access`` is what makes a Pro User's authority project-scoped. When
    it is absent the context carries no membership row, and the Engineering
    policy denies every project permission to an account whose whole authority is
    the stored ``pro_user`` column. No resolver is therefore never "allow
    everything"; it is "only what the account type alone carries".
    """

    form_api: FormBuilderAPI
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None


def _build_auth_context(
    context: AIActionRuntimeContext,
    dependencies: FormToolDependencies | None = None,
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
    resolver = None if dependencies is None else dependencies.project_access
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

def _payload_of(payload: object, code: str) -> Mapping[str, object]:
    if not isinstance(payload, Mapping):
        raise AIActionRuntimeError(code)
    return payload


def _text(
    payload: Mapping[str, object], key: str, *, required: bool, max_len: int = 200
) -> str:
    value = payload.get(key)
    if value is None:
        if required:
            raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_REQUIRED")
        return ""
    if not isinstance(value, str) or (required and not value.strip()):
        raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_INVALID")
    if len(value) > max_len:
        raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_TOO_LONG")
    return value.strip()


def _choice(
    payload: Mapping[str, object], key: str, allowed: tuple[str, ...], default: str
) -> str:
    value = payload.get(key)
    if value is None:
        return default
    if not isinstance(value, str) or value not in allowed:
        raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_INVALID")
    return value


def _mapping(payload: Mapping[str, object], key: str, *, required: bool) -> dict[str, Any]:
    value = payload.get(key)
    if value is None:
        if required:
            raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_REQUIRED")
        return {}
    if not isinstance(value, Mapping):
        raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_INVALID")
    return dict(value)


def _integer(payload: Mapping[str, object], key: str, *, required: bool) -> int | None:
    value = payload.get(key)
    if value is None:
        if required:
            raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_REQUIRED")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_INVALID")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_INVALID") from exc
    if number < 1:
        raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_INVALID")
    return number


def _boolean(payload: Mapping[str, object], key: str, default: bool) -> bool:
    value = payload.get(key)
    if value is None:
        return default
    if not isinstance(value, bool):
        raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_INVALID")
    return value


def _iso_date(payload: Mapping[str, object], key: str, *, required: bool) -> str:
    raw = _text(payload, key, required=required)
    if not raw:
        return ""
    try:
        date.fromisoformat(raw)
    except ValueError as exc:
        raise AIActionRuntimeError(f"FORM_TOOL_{key.upper()}_INVALID") from exc
    return raw


def _library(payload: Mapping[str, object]) -> str:
    return _choice(payload, "library", LIBRARY_SCOPES, LIBRARY_PROJECT)


# ---------------------------------------------------------------------------
# response conversion
# ---------------------------------------------------------------------------

def _plain_value(item: object) -> tuple[object, Mapping[str, object] | None]:
    """Split a stored ``{type, value}`` cell into its value and its metadata.

    The Form Builder persists every answered field as a typed cell so the export
    pipeline can render units. Presented raw, an aggregation reads to a model as
    ``{"approved_submission_count": {"type": "number", "value": "1"}}``, so a
    comparison has to be re-implemented by every consumer. The value is returned
    as the scalar and the type/unit stay in ``value_types``.
    """

    if isinstance(item, Mapping) and "value" in item and (
        "type" in item or "unit" in item or set(item) == {"value", "exact"}
    ):
        meta = {str(k): v for k, v in item.items() if k != "value"}
        return item.get("value"), (meta or None)
    return item, None


def _unwrap_exact(value: object, meta: Mapping[str, object] | None):
    """Collapse a precision marker into the cell metadata it describes."""

    if isinstance(value, Mapping) and set(value) == {"value", "exact"}:
        merged = dict(meta or {})
        merged["exact"] = str(value["exact"])
        return value["value"], (merged or None)
    return value, meta


_NUMERIC_FORM_TYPES = frozenset(
    {"number", "integer", "quantity", "percent", "currency"}
)


def _as_metric_number(value: object) -> object:
    """Return a numeric answer as a JSON number, or unchanged if it is not one.

    Aggregate metrics come back as decimal text from the calculation core. Left as
    a string, ``"9" > "10"`` is true and an assistant would report a growth that
    never happened; a value that does not parse stays a string rather than 0.
    """

    if isinstance(value, bool) or not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return value
    try:
        number = float(text)
    except ValueError:
        return value
    if number.is_integer() and "." not in text and "e" not in text.lower():
        return int(number)
    return number


def _flatten_values(dto: Mapping[str, Any], cells: Mapping[str, Any]) -> dict[str, Any]:
    values: dict[str, Any] = {}
    types: dict[str, Any] = {}
    for key, raw in cells.items():
        value, meta = _unwrap_exact(*_plain_value(raw))
        if str((meta or {}).get("type") or "") in _NUMERIC_FORM_TYPES:
            value = _as_metric_number(value)
        values[str(key)] = value
        if meta is not None:
            types[str(key)] = meta
    result: dict[str, Any] = dict(dto)
    result["values"] = values
    if types:
        result["value_types"] = types
    return result


def _convert_result(value: object) -> object:
    """Convert non-JSON-serializable values.

    ``Decimal`` becomes a JSON number rather than a string: a quantity the model
    must cast before it can compare it is a quantity the model will compare
    wrongly. The exact stored text is kept in ``value_types`` whenever the number
    does not round-trip, so no reported amount is silently rounded.
    """
    from decimal import Decimal
    from datetime import datetime

    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        number = float(value)
        if Decimal(str(number)) != value:
            return {"value": number, "exact": format(value, "f")}
        return number
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Mapping):
        converted = {str(k): _convert_result(v) for k, v in value.items()}
        inner = converted.get("values")
        if isinstance(inner, Mapping):
            return _flatten_values(converted, inner)
        return converted
    if isinstance(value, (list, tuple)):
        return [_convert_result(item) for item in value]
    return value


def _result(response: object) -> dict[str, Any]:
    """Normalise an API return into the tool's JSON result.

    Only the two render methods answer with ``FormApiResponse``; every other
    method returns a plain contract dict, so assuming the wrapper was present is
    what used to raise ``AttributeError`` on an otherwise successful call.
    """

    if isinstance(response, FormApiResponse):
        result: dict[str, Any] = {
            # An HTTP code under the name ``status`` reads to a model as a form
            # or approval state; the render runners set a semantic status.
            "http_status": response.status,
            "content_type": response.content_type,
        }
        if response.payload is not None:
            result["data"] = _convert_result(response.payload)
        if response.body is not None:
            import base64

            result["body_base64"] = base64.b64encode(response.body).decode("ascii")
            result["byte_length"] = len(response.body)
            # ``FormApiResponse`` headers are sent in canonical Capitalized form
            # by the API, so a case-sensitive lookup silently loses the filename.
            disposition = next(
                (
                    str(value)
                    for key, value in dict(response.headers or {}).items()
                    if str(key).lower() == "content-disposition"
                ),
                "",
            )
            if "filename=" in disposition:
                result["filename"] = disposition.split("filename=", 1)[1].strip('"; ')
        return result
    if isinstance(response, Mapping):
        converted = _convert_result(dict(response))
        if not isinstance(converted, dict):  # pragma: no cover - Mapping above
            raise AIActionRuntimeError("FORM_TOOL_RESPONSE_UNEXPECTED")
        return converted
    raise AIActionRuntimeError("FORM_TOOL_RESPONSE_UNEXPECTED")


Runner = Callable[
    [FormBuilderAPI, AuthorizationContext, str, Mapping[str, object]], object
]


@dataclass(frozen=True)
class _ToolSpec:
    tool_name: str
    action: str
    description: str
    input_schema: Mapping[str, object]
    validate: Callable[[Mapping[str, object]], Mapping[str, object]]
    run: Runner
    requires_human_approval: bool = False


def _build(spec: _ToolSpec) -> Callable[..., AIActionToolDefinition]:
    """Turn one spec into the builder the shared AI action registry calls.

    The registry contract is ``(dependencies, idempotency_store,
    transaction_manager)``; the stores are unused here because every write these
    tools perform goes through ``FormBuilderAPI``, which owns its own
    transaction, optimistic lock, and audit append.
    """

    declared = frozenset(spec.input_schema.get("properties") or {})

    def builder(
        *,
        dependencies: FormToolDependencies,
        idempotency_store: AIActionExecutionIdempotencyStore,
        transaction_manager: object,
    ) -> AIActionToolDefinition:
        def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
            raw = _payload_of(payload, "FORM_TOOL_PAYLOAD_INVALID")
            # The runtime never checks a payload against ``input_schema``, so this
            # is the only thing standing between the model and a scope claim. An
            # undeclared key is refused rather than quietly ignored: tolerating
            # ``project_id`` here would teach every later tool that scope may
            # arrive with the payload.
            unexpected = sorted(set(raw) - declared)
            if unexpected:
                raise AIActionRuntimeError(
                    "FORM_TOOL_PAYLOAD_UNDECLARED:" + ",".join(unexpected)
                )
            return spec.validate(raw)

        def execute(
            payload: Mapping[str, object],
            proposal: AIActionProposal,
            idempotency_key: str,
            context: AIActionRuntimeContext,
        ) -> Mapping[str, object]:
            # ``payload`` is the record ``validate_payload`` produced during
            # proposal approval (ai_action_runtime stores it there), so it is
            # already schema-checked. Re-validating would reject the keys
            # ``spec.validate`` itself derives.
            if (
                proposal.tenant_id != context.tenant_id
                or proposal.project_id != context.project_id
                or proposal.project_revision_id != context.project_revision_id
                or proposal.requested_by != context.subject_id
            ):
                raise AIActionRuntimeError("FORM_TOOL_SCOPE_MISMATCH")
            auth = _build_auth_context(context, dependencies)
            return _result(
                spec.run(dependencies.form_api, auth, context.project_id, payload)
            )

        return AIActionToolDefinition(
            tool_name=spec.tool_name,
            action=spec.action,
            resource_domain="form",
            requires_human_approval=spec.requires_human_approval,
            validate_payload=validate_payload,
            execute=execute,
            description=spec.description,
            input_schema=spec.input_schema,
        )

    builder.__name__ = f"build_{spec.tool_name}_tool"
    return builder


_LIBRARY_PROP = {"type": "string", "enum": list(LIBRARY_SCOPES)}
_TEMPLATE_ID = {"type": "string", "minLength": 1, "maxLength": 200}
_SUBMISSION_ID = {"type": "string", "minLength": 1, "maxLength": 200}
_VERSION = {"type": "integer", "minimum": 1}
_REVISION = {"type": "integer", "minimum": 1}
_STATUS_ENUM = {
    "type": "string",
    "enum": [
        "draft",
        "submitted",
        "under_review",
        "returned",
        "approved",
        "rejected",
        "issued",
        "archived",
    ],
}
_TEMPLATE_STATUSES = ("draft", "published", "deprecated")
_PERIOD = {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}


# ---------------------------------------------------------------------------
# Workstream A - Form Management (FORM-01 .. FORM-10)
# ---------------------------------------------------------------------------

_DRAFT_ENVELOPE_KEYS = frozenset(
    {
        "contract",
        "status",
        "family",
        "template",
        "issues",
        "publishable",
        "notes",
        "external_provider",
        "publishes_or_approves",
    }
)


def _unwrap_draft(draft: object) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split the assistant envelope into the payload to store and its metadata.

    ``assistant_draft`` answers with ``{family, issues, publishable, template}``;
    only ``template`` is a form payload. Storing the envelope would persist
    transport fields as form definition, and dropping ``issues`` would hide from
    the user that the draft still needs review.
    """

    if not isinstance(draft, Mapping):
        raise AIActionRuntimeError("FORM_TOOL_DRAFT_UNEXPECTED")
    payload = draft.get("template")
    if not isinstance(payload, Mapping):
        raise AIActionRuntimeError("FORM_TOOL_DRAFT_UNEXPECTED")
    stored = dict(payload)
    stored = {k: v for k, v in stored.items() if k not in _DRAFT_ENVELOPE_KEYS}
    if str(stored.get("contract_version") or "") != FORM_TEMPLATE_CONTRACT:
        # ``assistant_draft`` answers with the *API* contract on the envelope and
        # the *template* contract inside the payload. Storing anything else makes
        # the draft unpublishable before a user has changed a single field.
        stored["contract_version"] = FORM_TEMPLATE_CONTRACT
    if not str(stored.get("template_id") or "").strip():
        raise AIActionRuntimeError("FORM_TOOL_DRAFT_ID_MISSING")
    meta = {
        "family": draft.get("family"),
        "publishable": bool(draft.get("publishable")),
        "issues": [dict(item) for item in list(draft.get("issues") or []) if isinstance(item, Mapping)],
        "external_provider": bool(draft.get("external_provider")),
        "publishes_or_approves": bool(draft.get("publishes_or_approves")),
        "notes": [str(note) for note in list(draft.get("notes") or [])],
    }
    return stored, meta


def _run_form_create(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    library = str(v["library"])
    draft = api.assistant_draft(
        auth,
        library=library,
        project_id=project_id,
        prompt=str(v["prompt"]),
        locale=str(v["locale"]),
        template_id=str(v["template_id"]) or None,
    )
    payload, meta = _unwrap_draft(draft)
    created = api.create_template(
        auth,
        library=library,
        project_id=project_id,
        payload=payload,
        publish=False,
    )
    result = dict(created)
    result["draft_origin"] = {
        "engine": "cubi_form_builder",
        "prompt": str(v["prompt"]),
        "template_id": payload.get("template_id"),
        **meta,
    }
    return result


form_create = _ToolSpec(
    tool_name="form_create",
    action="write",
    requires_human_approval=True,
    description=(
        "FORM-01. Draft a form from a natural-language requirement with the CUBI "
        "designer engine, then save that draft in the project library. Never "
        "publishes or approves anything."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["prompt"],
        "properties": {
            "prompt": {"type": "string", "minLength": 5, "maxLength": 2000},
            "template_id": _TEMPLATE_ID,
            "locale": {"type": "string", "enum": ["en", "fa"]},
            "library": _LIBRARY_PROP,
        },
    },
    validate=lambda p: {
        "prompt": _text(p, "prompt", required=True, max_len=2000),
        "template_id": _text(p, "template_id", required=False),
        "locale": _choice(p, "locale", ("en", "fa"), "en"),
        "library": _library(p),
    },
    run=_run_form_create,
)


form_read = _ToolSpec(
    tool_name="form_read",
    action="read",
    description=(
        "FORM-02. Read one form definition: draft payload, published version, "
        "schema hash, field counts, and open validation issues."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["template_id"],
        "properties": {"template_id": _TEMPLATE_ID, "library": _LIBRARY_PROP},
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "library": _library(p),
    },
    run=lambda api, auth, project_id, v: api.get_template(
        auth,
        library=str(v["library"]),
        project_id=project_id,
        template_id=str(v["template_id"]),
    ),
)

form_update = _ToolSpec(
    tool_name="form_update",
    action="write",
    requires_human_approval=True,
    description=(
        "FORM-03. Replace the draft payload of an existing form under its "
        "optimistic revision lock and return the validation issues of the result."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["template_id", "expected_revision", "template"],
        "properties": {
            "template_id": _TEMPLATE_ID,
            "expected_revision": _REVISION,
            "template": {"type": "object"},
            "library": _LIBRARY_PROP,
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "expected_revision": _integer(p, "expected_revision", required=True),
        "template": _mapping(p, "template", required=True),
        "library": _library(p),
    },
    run=lambda api, auth, project_id, v: api.save_template(
        auth,
        library=str(v["library"]),
        project_id=project_id,
        template_id=str(v["template_id"]),
        expected_revision=int(v["expected_revision"] or 0),
        payload=dict(v["template"]),
    ),
)

def _run_form_validate(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    template = v.get("template")
    template_id = str(v["template_id"])
    if template is None:
        if not template_id:
            raise AIActionRuntimeError("FORM_TOOL_TEMPLATE_ID_REQUIRED")
        head = api.get_template(
            auth,
            library=str(v["library"]),
            project_id=project_id,
            template_id=template_id,
        )
        stored = head.get("payload") if isinstance(head, Mapping) else None
        if not isinstance(stored, Mapping):
            raise AIActionRuntimeError("FORM_TOOL_TEMPLATE_PAYLOAD_MISSING")
        template = dict(stored)
        template.setdefault("template_id", template_id)
    verdict = api.validate(auth, template, for_publish=bool(v["for_publish"]))
    result = dict(verdict)
    result["validated_subject"] = template_id or "inline_payload"
    return result


form_validate = _ToolSpec(
    tool_name="form_validate",
    action="read",
    description=(
        "FORM-04. Validate a full form structure. Pass a stored template_id to "
        "check the saved draft, or a template payload to check an unsaved one."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "template_id": _TEMPLATE_ID,
            "template": {"type": "object"},
            "for_publish": {"type": "boolean"},
            "library": _LIBRARY_PROP,
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=False),
        "template": _mapping(p, "template", required=False) or None,
        "for_publish": _boolean(p, "for_publish", False),
        "library": _library(p),
    },
    run=_run_form_validate,
)

def _run_form_preview(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "template_id": str(v["template_id"]),
        "values": dict(v["values"]),
        "tables": dict(v["tables"]),
    }
    for key in ("report_date", "period_start", "period_end"):
        if v.get(key):
            body[key] = str(v[key])
    if v.get("template_version") is not None:
        body["template_version"] = int(v["template_version"] or 0)
    preview = api.inspect_submission(auth, project_id=project_id, body=body)
    result = dict(preview)
    result["persisted"] = False
    return result


form_preview = _ToolSpec(
    tool_name="form_preview",
    action="read",
    description=(
        "FORM-05. Produce a real preview: the engine computes formulas, table "
        "totals, bindings and validation for sample values without storing them."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["template_id"],
        "properties": {
            "template_id": _TEMPLATE_ID,
            "values": {"type": "object"},
            "tables": {"type": "object"},
            "report_date": _PERIOD,
            "period_start": _PERIOD,
            "period_end": _PERIOD,
            "template_version": _VERSION,
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "values": _mapping(p, "values", required=False),
        "tables": _mapping(p, "tables", required=False),
        "report_date": _iso_date(p, "report_date", required=False),
        "period_start": _iso_date(p, "period_start", required=False),
        "period_end": _iso_date(p, "period_end", required=False),
        "template_version": _integer(p, "template_version", required=False),
    },
    run=_run_form_preview,
)

form_clone = _ToolSpec(
    tool_name="form_clone",
    action="write",
    requires_human_approval=True,
    description=(
        "FORM-06. Copy an existing form into an independent template. The source "
        "is never modified; a pinned version can be cloned instead of the draft."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["template_id", "target_library"],
        "properties": {
            "template_id": _TEMPLATE_ID,
            "source_library": _LIBRARY_PROP,
            "target_library": _LIBRARY_PROP,
            "new_template_id": _TEMPLATE_ID,
            "version": _VERSION,
            "publish": {"type": "boolean"},
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "source_library": _choice(p, "source_library", LIBRARY_SCOPES, LIBRARY_PROJECT),
        "target_library": _choice(p, "target_library", LIBRARY_SCOPES, LIBRARY_PROJECT),
        "new_template_id": _text(p, "new_template_id", required=False),
        "version": _integer(p, "version", required=False),
        "publish": _boolean(p, "publish", False),
    },
    run=lambda api, auth, project_id, v: api.copy_template(
        auth,
        source_library=str(v["source_library"]),
        source_project_id=project_id,
        target_library=str(v["target_library"]),
        target_project_id=project_id,
        template_id=str(v["template_id"]),
        version=None if v["version"] is None else int(v["version"] or 0),
        new_template_id=str(v["new_template_id"]) or None,
        publish=bool(v["publish"]),
    ),
)

form_compare_versions = _ToolSpec(
    tool_name="form_compare_versions",
    action="read",
    description=(
        "FORM-07. Diff two published versions of one form and return the "
        "structural differences the engine computed."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["template_id", "from_version", "to_version"],
        "properties": {
            "template_id": _TEMPLATE_ID,
            "from_version": _VERSION,
            "to_version": _VERSION,
            "library": _LIBRARY_PROP,
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "from_version": _integer(p, "from_version", required=True),
        "to_version": _integer(p, "to_version", required=True),
        "library": _library(p),
    },
    run=lambda api, auth, project_id, v: api.diff_versions(
        auth,
        library=str(v["library"]),
        project_id=project_id,
        template_id=str(v["template_id"]),
        from_version=int(v["from_version"] or 0),
        to_version=int(v["to_version"] or 0),
    ),
)

form_test_formula = _ToolSpec(
    tool_name="form_test_formula",
    action="read",
    description=(
        "Evaluate one candidate formula against a stored form draft through the "
        "shared Formula Core, with sample values supplied. Nothing is written: the "
        "draft's own fields decide what the expression may reference, so a formula "
        "that reads a field the form does not have comes back as an error rather "
        "than a number. Needs the form read permission."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["template_id", "formula_id", "expression"],
        "properties": {
            "template_id": _TEMPLATE_ID,
            "formula_id": {"type": "string", "minLength": 1, "maxLength": 200},
            "expression": {"type": "string", "minLength": 1, "maxLength": 2000},
            "result_type": {"type": "string", "minLength": 1, "maxLength": 32},
            "sample_values": {"type": "object", "additionalProperties": True},
            "library": _LIBRARY_PROP,
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "formula_id": _text(p, "formula_id", required=True),
        "expression": _text(p, "expression", required=True, max_len=2000),
        "result_type": _text(p, "result_type", required=False, max_len=32),
        "sample_values": _mapping(p, "sample_values", required=False),
        "library": _library(p),
    },
    run=lambda api, auth, project_id, v: api.test_formula(
        auth,
        library=str(v["library"]),
        project_id=project_id,
        template_id=str(v["template_id"]),
        formula_id=str(v["formula_id"]),
        expression=str(v["expression"]),
        result_type=str(v["result_type"] or "number"),
        sample_values=dict(v["sample_values"]),
    ),
)

form_list_versions = _ToolSpec(
    tool_name="form_list_versions",
    action="read",
    description=(
        "List the published versions of one form with the schema hash, publisher "
        "and change reason recorded for each. The draft is not a version and is not "
        "listed here. Needs the form read permission."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["template_id"],
        "properties": {"template_id": _TEMPLATE_ID, "library": _LIBRARY_PROP},
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "library": _library(p),
    },
    run=lambda api, auth, project_id, v: api.list_versions(
        auth,
        library=str(v["library"]),
        project_id=project_id,
        template_id=str(v["template_id"]),
    ),
)

form_get_version = _ToolSpec(
    tool_name="form_get_version",
    action="read",
    description=(
        "Read one immutable published version of a form: its full schema payload "
        "plus the hash, publisher, timestamp and change reason stored with it. A "
        "version that was never published is refused rather than answered with the "
        "draft. Needs the form read permission."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["template_id", "version"],
        "properties": {
            "template_id": _TEMPLATE_ID,
            "version": _VERSION,
            "library": _LIBRARY_PROP,
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "version": _integer(p, "version", required=True),
        "library": _library(p),
    },
    run=lambda api, auth, project_id, v: api.get_version(
        auth,
        library=str(v["library"]),
        project_id=project_id,
        template_id=str(v["template_id"]),
        version=int(v["version"] or 0),
    ),
)

form_list_assignees = _ToolSpec(
    tool_name="form_list_assignees",
    action="read",
    description=(
        "List the project members the approval workflow may assign work to, as the "
        "directory resolves them for this project. The project comes from the "
        "authenticated session, so the payload carries nothing. Needs the form read "
        "permission."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": [],
        "properties": {},
    },
    validate=lambda p: {},
    run=lambda api, auth, project_id, v: api.list_assignees(auth, project_id),
)


def _run_form_publish(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    response = api.publish_template(
        auth,
        library=str(v["library"]),
        project_id=project_id,
        template_id=str(v["template_id"]),
        expected_revision=int(v["expected_revision"] or 0),
        change_reason=str(v["change_reason"]),
    )
    result = _result(response)
    if str(result.get("kind") or "") == "form_template_validation":
        # A draft with errors is refused with a validation body, not an
        # exception. ``publish_applied`` keeps a model from reading that body as
        # a publish that happened with warnings attached.
        result["publish_applied"] = False
        result["refusal"] = "PUBLISH_REFUSED_VALIDATION_ERRORS"
        return result
    result["publish_applied"] = True
    return result


form_publish = _ToolSpec(
    tool_name="form_publish",
    action="write",
    requires_human_approval=True,
    description=(
        "FORM-08. Publish the validated draft of a form as a new immutable "
        "version under its revision lock. Refused while validation has errors."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["template_id", "expected_revision"],
        "properties": {
            "template_id": _TEMPLATE_ID,
            "expected_revision": _REVISION,
            "change_reason": {"type": "string", "maxLength": 500},
            "library": _LIBRARY_PROP,
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "expected_revision": _integer(p, "expected_revision", required=True),
        "change_reason": _text(p, "change_reason", required=False, max_len=500),
        "library": _library(p),
    },
    run=_run_form_publish,
)

form_list = _ToolSpec(
    tool_name="form_list",
    action="read",
    description=(
        "FORM-09. List the forms this account may read in one library, narrowed "
        "by lifecycle status and category."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "library": _LIBRARY_PROP,
            "status": {"type": "string", "enum": list(_TEMPLATE_STATUSES)},
            "category": {"type": "string", "maxLength": 200},
        },
    },
    validate=lambda p: {
        "library": _library(p),
        "status": _text(p, "status", required=False),
        "category": _text(p, "category", required=False),
    },
    run=lambda api, auth, project_id, v: api.list_templates(
        auth,
        library=str(v["library"]),
        project_id=project_id,
        status=str(v["status"]) or None,
        category=str(v["category"]) or None,
    ),
)

def _run_form_library_search(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    """Search each readable library and merge the hits.

    The organization library is attempted like any other and a denial there only
    narrows the result: an account without organization access still gets its
    project hits, and the denial is reported rather than swallowed, because the
    API decides visibility and this tool must not pretend a library was empty.
    """

    query = str(v["query"])
    status = str(v["status"]) or None
    category = str(v["category"]) or None
    libraries = (
        (str(v["library"]),)
        if v.get("library_explicit")
        else (LIBRARY_ORGANIZATION, LIBRARY_PROJECT)
    )
    hits: list[dict[str, Any]] = []
    searched: list[dict[str, Any]] = []
    for library in libraries:
        try:
            listing = api.list_templates(
                auth,
                library=library,
                project_id=project_id,
                search=query,
                status=status,
                category=category,
            )
        except Exception as exc:
            searched.append(
                {"library": library, "ok": False, "reason": type(exc).__name__}
            )
            continue
        templates = [
            {**item, "library": library}
            for item in list(listing.get("templates") or [])
            if isinstance(item, Mapping)
        ]
        hits.extend(templates)
        searched.append({"library": library, "ok": True, "returned": len(templates)})
    return {
        "kind": "form_library_search",
        "contract_version": FORM_API_VERSION,
        "query": query,
        "project_id": project_id,
        "result_count": len(hits),
        "templates": hits,
        "libraries_searched": searched,
    }


form_library_search = _ToolSpec(
    tool_name="form_library_search",
    action="read",
    description=(
        "FORM-10. Search the organization and project form libraries by title, "
        "category, or tag using the repository filter."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["query"],
        "properties": {
            "query": {"type": "string", "minLength": 1, "maxLength": 200},
            "library": _LIBRARY_PROP,
            "status": {"type": "string", "enum": list(_TEMPLATE_STATUSES)},
            "category": {"type": "string", "maxLength": 200},
        },
    },
    validate=lambda p: {
        "query": _text(p, "query", required=True),
        "library": _library(p),
        "library_explicit": p.get("library") is not None,
        "status": _text(p, "status", required=False),
        "category": _text(p, "category", required=False),
    },
    run=_run_form_library_search,
)


# ---------------------------------------------------------------------------
# Workstream A - Submission and Report Intelligence (REPORT-01 .. REPORT-10)
# ---------------------------------------------------------------------------

# The repository indexes submissions by template and status only, so a text or
# period query is narrowed here from the authorized page rather than pretended
# to be an index seek. The result says so, because a caller comparing this with
# ``form_library_search`` (which the repository does filter) must see the
# difference instead of assuming both are indexed.
_SEARCH_SCAN_LIMIT = 500


def _as_rows(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, (list, tuple)):
        return []
    return [dict(item) for item in value if isinstance(item, Mapping)]


def _as_dict(value: object) -> dict[str, Any]:
    return dict(value) if isinstance(value, Mapping) else {}


def _submission_text(row: Mapping[str, object]) -> str:
    parts: list[str] = [str(row.get(key) or "") for key in (
        "submission_id", "template_id", "title", "author", "assigned_to",
        "status", "report_date", "period_start", "period_end",
    )]
    for bucket in ("values", "calculated"):
        payload = row.get(bucket)
        if isinstance(payload, Mapping):
            parts.extend(str(item) for item in payload.values())
    tables = row.get("tables")
    if isinstance(tables, Mapping):
        for rows in tables.values():
            for item in _as_rows(rows):
                parts.extend(str(value) for value in item.values())
    return "\n".join(parts).lower()


def _in_range(row: Mapping[str, object], start: str, end: str) -> bool:
    if not start and not end:
        return True
    for key in ("report_date", "period_start", "period_end"):
        raw = str(row.get(key) or "")
        if not raw:
            continue
        try:
            day = date.fromisoformat(raw)
        except ValueError:
            continue
        if start and day < date.fromisoformat(start):
            return False
        if end and day > date.fromisoformat(end):
            return False
    return True


form_submission_list = _ToolSpec(
    tool_name="form_submission_list",
    action="read",
    description=(
        "REPORT-01. List the submitted reports this account may read for one "
        "form, narrowed by workflow status."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "template_id": _TEMPLATE_ID,
            "status": _STATUS_ENUM,
            "limit": {"type": "integer", "minimum": 1, "maximum": 500},
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=False),
        "status": _text(p, "status", required=False),
        "limit": _integer(p, "limit", required=False),
    },
    run=lambda api, auth, project_id, v: api.list_submissions(
        auth,
        project_id=project_id,
        template_id=str(v["template_id"]) or None,
        status=str(v["status"]) or None,
        limit=int(v["limit"] or 200),
    ),
)

form_submission_read = _ToolSpec(
    tool_name="form_submission_read",
    action="read",
    description=(
        "REPORT-02. Read one submitted report: stored values, engine results, "
        "bound project data with provenance, approval trail and revision."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["submission_id"],
        "properties": {"submission_id": _SUBMISSION_ID},
    },
    validate=lambda p: {"submission_id": _text(p, "submission_id", required=True)},
    run=lambda api, auth, project_id, v: api.get_submission(
        auth, project_id=project_id, submission_id=str(v["submission_id"])
    ),
)


def _run_submission_search(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    listing = api.list_submissions(
        auth,
        project_id=project_id,
        template_id=str(v["template_id"]) or None,
        status=str(v["status"]) or None,
        limit=_SEARCH_SCAN_LIMIT,
    )
    rows = _as_rows(_as_dict(listing).get("submissions"))
    query = str(v["query"])
    matched = [
        row
        for row in rows
        if (not query or query in _submission_text(row))
        and _in_range(row, str(v["from_date"]), str(v["to_date"]))
    ]
    return {
        "kind": "form_submission_search",
        "contract_version": FORM_API_VERSION,
        "project_id": project_id,
        "query": query,
        "filters": {
            "template_id": str(v["template_id"]) or None,
            "status": str(v["status"]) or None,
            "from_date": str(v["from_date"]) or None,
            "to_date": str(v["to_date"]) or None,
        },
        "scanned": len(rows),
        "result_count": len(matched),
        "submissions": matched,
        "match_method": "authorized_page_scan",
        "indexed": False,
    }


form_submission_search = _ToolSpec(
    tool_name="form_submission_search",
    action="read",
    description=(
        "REPORT-03. Search submitted reports by text, form, workflow status, or "
        "reporting period within the caller's authorized scope."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "query": {"type": "string", "maxLength": 200},
            "template_id": _TEMPLATE_ID,
            "status": _STATUS_ENUM,
            "from_date": _PERIOD,
            "to_date": _PERIOD,
        },
    },
    validate=lambda p: {
        "query": _text(p, "query", required=False).lower(),
        "template_id": _text(p, "template_id", required=False),
        "status": _text(p, "status", required=False),
        "from_date": _iso_date(p, "from_date", required=False),
        "to_date": _iso_date(p, "to_date", required=False),
    },
    run=_run_submission_search,
)


def _run_submission_validate(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    submission_id = str(v["submission_id"])
    stored = api.get_submission(
        auth, project_id=project_id, submission_id=submission_id
    )
    if not isinstance(stored, Mapping):
        raise AIActionRuntimeError("FORM_TOOL_SUBMISSION_UNEXPECTED")
    # Re-run the engine over exactly what is stored: completeness and formula
    # errors are recomputed server-side instead of read back from the record.
    body = {
        "values": dict(stored.get("values") or {}),
        "tables": dict(stored.get("tables") or {}),
    }
    for key in ("report_date", "period_start", "period_end"):
        if stored.get(key):
            body[key] = stored[key]
    evaluation = api.evaluate_submission(
        auth, project_id=project_id, submission_id=submission_id, body=body
    )
    result = _as_dict(evaluation)
    result["submission_status"] = stored.get("status")
    result["blocking"] = v["for_submit"] and not _evaluation_ok(result)
    return result


def _evaluation_ok(evaluation: Mapping[str, object]) -> bool:
    validation = evaluation.get("validation")
    if isinstance(validation, Mapping):
        if validation.get("valid") is False:
            return False
        if validation.get("issues") or validation.get("binding_errors"):
            return False
    return not evaluation.get("formula_errors")


form_submission_validate = _ToolSpec(
    tool_name="form_submission_validate",
    action="read",
    description=(
        "REPORT-04. Re-run completeness and formula validation against one "
        "stored report and report the issues without changing it."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["submission_id"],
        "properties": {
            "submission_id": _SUBMISSION_ID,
            "for_submit": {"type": "boolean"},
        },
    },
    validate=lambda p: {
        "submission_id": _text(p, "submission_id", required=True),
        "for_submit": _boolean(p, "for_submit", False),
    },
    run=_run_submission_validate,
)


def _run_report_summarize(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    status = str(v["status"])
    overview = _as_dict(api.overview(auth, project_id))
    stats = _as_dict(api.stats(auth, project_id))
    pending: list[dict[str, Any]] = []
    if status:
        listing = api.list_submissions(
            auth, project_id=project_id, status=status, limit=int(v["limit"] or 100)
        )
        pending = _as_rows(_as_dict(listing).get("submissions"))
    return {
        "kind": "form_report_summary",
        "contract_version": FORM_API_VERSION,
        "project_id": project_id,
        "counts": _as_dict(overview.get("counts")),
        "engine_stats": _as_dict(stats.get("counts")),
        "status_filter": status or None,
        "status_submissions": pending,
        "interpretation_rule": {
            "unapproved_are_not_confirmed_progress": True,
            "missing_is_not_zero": True,
        },
        "provenance": {
            "source": ["form_builder_overview", "form_builder_stats", "list_submissions"],
            "engine_version": overview.get("engine_version"),
            "libraries": _as_dict(overview.get("libraries")),
        },
    }


form_report_summarize = _ToolSpec(
    tool_name="form_report_summarize",
    action="read",
    description=(
        "REPORT-05. Summarize the reporting state of a project: forms, published "
        "versions, submitted reports, and those awaiting review."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "status": _STATUS_ENUM,
            "limit": {"type": "integer", "minimum": 1, "maximum": 500},
        },
    },
    validate=lambda p: {
        "status": _text(p, "status", required=False),
        "limit": _integer(p, "limit", required=False),
    },
    run=_run_report_summarize,
)


form_report_analyze = _ToolSpec(
    tool_name="form_report_analyze",
    action="read",
    description=(
        "REPORT-06. Aggregate one form over a reporting period through the "
        "Shared Formula Core: sums, averages, missing days and data status."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["template_id", "period_start", "period_end"],
        "properties": {
            "template_id": _TEMPLATE_ID,
            "period_start": _PERIOD,
            "period_end": _PERIOD,
            "approved_only": {"type": "boolean"},
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "period_start": _iso_date(p, "period_start", required=True),
        "period_end": _iso_date(p, "period_end", required=True),
        "approved_only": _boolean(p, "approved_only", True),
    },
    run=lambda api, auth, project_id, v: api.aggregate(
        auth,
        project_id=project_id,
        source_template_id=str(v["template_id"]),
        period_start=str(v["period_start"]),
        period_end=str(v["period_end"]),
        approved_only=bool(v["approved_only"]),
    ),
)


def _aggregate_pair(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> tuple[dict[str, Any], dict[str, Any]]:
    common = {
        "project_id": project_id,
        "source_template_id": str(v["template_id"]),
        "approved_only": bool(v["approved_only"]),
    }
    left = api.aggregate(
        auth,
        period_start=str(v["period_start_a"]),
        period_end=str(v["period_end_a"]),
        **common,
    )
    right = api.aggregate(
        auth,
        period_start=str(v["period_start_b"]),
        period_end=str(v["period_end_b"]),
        **common,
    )
    return _result(left), _result(right)


def _numeric_delta(left: Mapping[str, object], right: Mapping[str, object]) -> dict[str, Any]:
    """Delta of every numeric metric the two periods share.

    A key present in one period only is reported as ``one_sided`` rather than
    treated as zero, because an absent day of reporting is not a day of no work.
    """

    shared: dict[str, Any] = {}
    keys = set(left) | set(right)
    for key in sorted(keys):
        a, b = left.get(key), right.get(key)
        both_numeric = isinstance(a, (int, float)) and not isinstance(a, bool) and (
            isinstance(b, (int, float)) and not isinstance(b, bool)
        )
        if not both_numeric:
            continue
        shared[key] = {"a": a, "b": b, "delta": b - a, "state": "compared"}
    only = sorted((set(left) | set(right)) - set(shared))
    return {"metrics": shared, "non_numeric_keys": only}


def _run_report_compare(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    left, right = _aggregate_pair(api, auth, project_id, v)
    return {
        "kind": "form_report_comparison",
        "contract_version": FORM_API_VERSION,
        "project_id": project_id,
        "source_template_id": str(v["template_id"]),
        "approved_only": bool(v["approved_only"]),
        "period_a": {"start": str(v["period_start_a"]), "end": str(v["period_end_a"])},
        "period_b": {"start": str(v["period_start_b"]), "end": str(v["period_end_b"])},
        "aggregation_a": left,
        "aggregation_b": right,
        "delta": _numeric_delta(_as_dict(left.get("values")), _as_dict(right.get("values"))),
        "provenance": {
            "period_a": _as_dict(left.get("provenance")),
            "period_b": _as_dict(right.get("provenance")),
        },
        "interpretation_rule": {
            "unapproved_are_not_confirmed_progress": bool(v["approved_only"]),
            "missing_is_not_zero": True,
        },
    }


form_report_compare = _ToolSpec(
    tool_name="form_report_compare",
    action="read",
    description=(
        "REPORT-07. Compare two reporting periods of one form, or two contractors "
        "by comparing the periods of their reports, inside the caller's scope."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": [
            "template_id", "period_start_a", "period_end_a",
            "period_start_b", "period_end_b",
        ],
        "properties": {
            "template_id": _TEMPLATE_ID,
            "period_start_a": _PERIOD,
            "period_end_a": _PERIOD,
            "period_start_b": _PERIOD,
            "period_end_b": _PERIOD,
            "approved_only": {"type": "boolean"},
        },
    },
    validate=lambda p: {
        "template_id": _text(p, "template_id", required=True),
        "period_start_a": _iso_date(p, "period_start_a", required=True),
        "period_end_a": _iso_date(p, "period_end_a", required=True),
        "period_start_b": _iso_date(p, "period_start_b", required=True),
        "period_end_b": _iso_date(p, "period_end_b", required=True),
        "approved_only": _boolean(p, "approved_only", True),
    },
    run=_run_report_compare,
)


def _run_approval_status(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    submission_id = str(v["submission_id"])
    if submission_id:
        stored = api.get_submission(
            auth, project_id=project_id, submission_id=submission_id
        )
        return {
            "kind": "form_approval_status",
            "contract_version": FORM_API_VERSION,
            "project_id": project_id,
            "submission_id": submission_id,
            "status": stored.get("status") if isinstance(stored, Mapping) else None,
            "approvals": _as_rows(stored.get("approvals") if isinstance(stored, Mapping) else None),
            "template": stored.get("template") if isinstance(stored, Mapping) else None,
            "record_revision": (
                stored.get("record_revision") if isinstance(stored, Mapping) else None
            ),
        }
    overview = _as_dict(api.overview(auth, project_id))
    awaiting: list[dict[str, Any]] = []
    for status in ("submitted", "under_review"):
        listing = api.list_submissions(
            auth, project_id=project_id, status=status, limit=int(v["limit"] or 100)
        )
        for row in _as_rows(_as_dict(listing).get("submissions")):
            awaiting.append(
                {
                    "submission_id": row.get("submission_id"),
                    "template_id": row.get("template_id"),
                    "template_version": row.get("template_version"),
                    "status": row.get("status"),
                    "assigned_to": row.get("assigned_to"),
                    "report_date": row.get("report_date"),
                    "submitted_at": row.get("submitted_at"),
                }
            )
    counts = _as_dict(overview.get("counts"))
    return {
        "kind": "form_approval_status",
        "contract_version": FORM_API_VERSION,
        "project_id": project_id,
        "pending_approval_count": counts.get("pending_approvals"),
        "awaiting_review": awaiting,
        "awaiting_review_count": len(awaiting),
    }


form_approval_status = _ToolSpec(
    tool_name="form_approval_status",
    action="read",
    description=(
        "REPORT-08. Show the approval trail of one report, or every report of the "
        "project currently waiting for review."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "submission_id": _SUBMISSION_ID,
            "limit": {"type": "integer", "minimum": 1, "maximum": 500},
        },
    },
    validate=lambda p: {
        "submission_id": _text(p, "submission_id", required=False),
        "limit": _integer(p, "limit", required=False),
    },
    run=_run_approval_status,
)


def _run_report_export(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    submission_id = str(v["submission_id"])
    fmt = str(v["format"])
    if fmt == "xlsx":
        response = api.export_submission(
            auth,
            project_id=project_id,
            submission_id=submission_id,
            locale=str(v["locale"]),
        )
    else:
        response = api.print_submission(
            auth,
            project_id=project_id,
            submission_id=submission_id,
            locale=str(v["locale"]),
        )
    result = _result(response)
    # Both non-workbook formats answer with the same self-contained print
    # document, so the result reports what was returned, not what was asked.
    result["requested_format"] = fmt
    result["format"] = "xlsx" if fmt == "xlsx" else "print_html"
    result["status"] = "document_rendered"
    result["requested_pdf"] = fmt == "pdf"
    if fmt == "pdf":
        # ``print_submission`` returns the self-contained print document; the PDF
        # is produced by the browser's print pipeline, not by this server. The
        # tool says so instead of labelling HTML bytes as a PDF.
        result["pdf_note"] = "PDF_FORM_RENDERED_BY_PRINT_PIPELINE"
    return result


form_report_export = _ToolSpec(
    tool_name="form_report_export",
    action="read",
    description=(
        "REPORT-09. Export one report as a real XLSX workbook or as the print "
        "document the PDF pipeline renders."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["submission_id"],
        "properties": {
            "submission_id": _SUBMISSION_ID,
            "format": {"type": "string", "enum": ["xlsx", "print", "pdf"]},
            "locale": {"type": "string", "enum": ["en", "fa"]},
        },
    },
    validate=lambda p: {
        "submission_id": _text(p, "submission_id", required=True),
        "format": _choice(p, "format", ("xlsx", "print", "pdf"), "xlsx"),
        "locale": _choice(p, "locale", ("en", "fa"), "en"),
    },
    run=_run_report_export,
)


def _run_report_provenance(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    stored = api.get_submission(
        auth, project_id=project_id, submission_id=str(v["submission_id"])
    )
    if not isinstance(stored, Mapping):
        raise AIActionRuntimeError("FORM_TOOL_SUBMISSION_UNEXPECTED")
    bindings = stored.get("bindings") if isinstance(stored.get("bindings"), Mapping) else {}
    template = stored.get("template") if isinstance(stored.get("template"), Mapping) else {}
    reference = bindings.get("template_reference")
    reference = dict(reference) if isinstance(reference, Mapping) else {}
    return {
        "kind": "form_report_provenance",
        "contract_version": FORM_API_VERSION,
        "project_id": project_id,
        "submission_id": stored.get("submission_id"),
        "reporting_period": {
            "report_date": stored.get("report_date"),
            "period_start": stored.get("period_start"),
            "period_end": stored.get("period_end"),
        },
        "form_version": {
            "template_id": stored.get("template_id"),
            "template_version": stored.get("template_version"),
            "library": stored.get("template_library"),
            "schema_hash": template.get("schema_hash") or reference.get("schema_hash"),
            "published_version": template.get("published_version"),
            "template_reference": reference,
        },
        "approval_state": {
            "status": stored.get("status"),
            "submitted_at": stored.get("submitted_at"),
            "decided_at": stored.get("decided_at"),
            "issued_at": stored.get("issued_at"),
            "approvals": _as_rows(stored.get("approvals")),
            "is_confirmed_progress": stored.get("status")
            in ("approved", "issued", "archived"),
        },
        "record_revision": stored.get("record_revision"),
        "revisions": _as_rows(stored.get("revisions")),
        "field_provenance": _as_dict(bindings.get("provenance")),
        "bindings": {k: v for k, v in bindings.items() if k != "provenance"},
    }


form_report_provenance = _ToolSpec(
    tool_name="form_report_provenance",
    action="read",
    description=(
        "REPORT-10. Show where a report's data came from: form version and schema "
        "hash, bound project sources, revision, and approval state."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["submission_id"],
        "properties": {"submission_id": _SUBMISSION_ID},
    },
    validate=lambda p: {"submission_id": _text(p, "submission_id", required=True)},
    run=_run_report_provenance,
)


# ---------------------------------------------------------------------------
# Pre-existing capture and approval surfaces, kept so the assistant does not
# lose the ability to record or decide a report once the table above lands.
# ---------------------------------------------------------------------------

def _run_submission_write(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "values": dict(v["values"]),
        "tables": dict(v["tables"]),
    }
    for key in ("report_date", "period_start", "period_end", "title", "assigned_to"):
        if v.get(key):
            body[key] = v[key]
    if v["mode"] == "create":
        if not v["template_id"]:
            raise AIActionRuntimeError("FORM_TOOL_TEMPLATE_ID_REQUIRED")
        body["template_id"] = str(v["template_id"])
        if v.get("template_version") is not None:
            body["template_version"] = int(v["template_version"] or 0)
        return dict(api.create_submission(auth, project_id=project_id, body=body))
    if not v["submission_id"]:
        raise AIActionRuntimeError("FORM_TOOL_SUBMISSION_ID_REQUIRED")
    if v.get("expected_revision") is None:
        raise AIActionRuntimeError("FORM_TOOL_EXPECTED_REVISION_REQUIRED")
    return dict(
        api.save_submission(
            auth,
            project_id=project_id,
            submission_id=str(v["submission_id"]),
            expected_revision=int(v["expected_revision"] or 0),
            body=body,
        )
    )


form_submission_write = _ToolSpec(
    tool_name="form_submission_write",
    action="write",
    requires_human_approval=True,
    description=(
        "Create a report against a published form version, or save the draft of "
        "one under its revision lock. Values are validated by the real engine. "
        "mode=create needs template_id; mode=save needs submission_id and expected_revision."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["mode"],
        # Which optional key is unavoidable depends on ``mode``, and a flat ``required`` list cannot
        # say so: the validator above refuses a create without a template and a save without the
        # submission and its revision lock. The runtime checks no payload against this schema, so the
        # conditional is what a host sees; ``validate`` is what stands behind it.
        "allOf": [
            {
                "if": {"properties": {"mode": {"const": "create"}}, "required": ["mode"]},
                "then": {"required": ["template_id"]},
            },
            {
                "if": {"properties": {"mode": {"const": "save"}}, "required": ["mode"]},
                "then": {"required": ["submission_id", "expected_revision"]},
            },
        ],
        "properties": {
            "mode": {"type": "string", "enum": ["create", "save"]},
            "template_id": _TEMPLATE_ID,
            "template_version": _VERSION,
            "submission_id": _SUBMISSION_ID,
            "expected_revision": _REVISION,
            "values": {"type": "object"},
            "tables": {"type": "object"},
            "report_date": _PERIOD,
            "period_start": _PERIOD,
            "period_end": _PERIOD,
            "title": {"type": "string", "maxLength": 300},
            "assigned_to": {"type": "string", "maxLength": 200},
        },
    },
    validate=lambda p: {
        "mode": _choice(p, "mode", ("create", "save"), ""),
        "template_id": _text(p, "template_id", required=False),
        "template_version": _integer(p, "template_version", required=False),
        "submission_id": _text(p, "submission_id", required=False),
        "expected_revision": _integer(p, "expected_revision", required=False),
        "values": _mapping(p, "values", required=False),
        "tables": _mapping(p, "tables", required=False),
        "report_date": _iso_date(p, "report_date", required=False),
        "period_start": _iso_date(p, "period_start", required=False),
        "period_end": _iso_date(p, "period_end", required=False),
        "title": _text(p, "title", required=False, max_len=300),
        "assigned_to": _text(p, "assigned_to", required=False),
    },
    run=_run_submission_write,
)

_WORKFLOW_ACTIONS = ("submit", "start_review", "return", "approve", "reject", "issue", "archive")


def _run_workflow(
    api: FormBuilderAPI,
    auth: AuthorizationContext,
    project_id: str,
    v: Mapping[str, object],
) -> dict[str, Any]:
    moved = api.transition(
        auth,
        project_id=project_id,
        submission_id=str(v["submission_id"]),
        action=str(v["action"]),
        expected_revision=int(v["expected_revision"] or 0),
        reason=str(v["reason"]),
        on_behalf_of=str(v["on_behalf_of"]) or None,
    )
    result = _as_dict(moved)
    # A blocked submit answers with a validation body rather than an error, so the
    # tool has to state which one happened: "the workflow refused" and "the
    # workflow moved" are different answers for the assistant to relay.
    result["transition_applied"] = result.get("kind") != "form_submission_validation"
    return result


form_workflow = _ToolSpec(
    tool_name="form_workflow",
    action="write",
    requires_human_approval=True,
    description=(
        "Move one report through the approval workflow defined by its form "
        "version. The engine decides the allowed action and the required role."
    ),
    input_schema={
        "type": "object",
        "additionalProperties": False,
        "required": ["submission_id", "action", "expected_revision"],
        "properties": {
            "submission_id": _SUBMISSION_ID,
            "action": {"type": "string", "enum": list(_WORKFLOW_ACTIONS)},
            "expected_revision": _REVISION,
            "reason": {"type": "string", "maxLength": 500},
            "on_behalf_of": {"type": "string", "maxLength": 200},
        },
    },
    validate=lambda p: {
        "submission_id": _text(p, "submission_id", required=True),
        "action": _choice(p, "action", _WORKFLOW_ACTIONS, ""),
        "expected_revision": _integer(p, "expected_revision", required=True),
        "reason": _text(p, "reason", required=False, max_len=500),
        "on_behalf_of": _text(p, "on_behalf_of", required=False),
    },
    run=_run_workflow,
)


FORM_TOOL_SPECS: tuple[_ToolSpec, ...] = (
    form_create,
    form_read,
    form_update,
    form_validate,
    form_preview,
    form_clone,
    form_compare_versions,
    form_list_versions,
    form_get_version,
    form_test_formula,
    form_list_assignees,
    form_publish,
    form_list,
    form_library_search,
    form_submission_list,
    form_submission_read,
    form_submission_search,
    form_submission_validate,
    form_report_summarize,
    form_report_analyze,
    form_report_compare,
    form_approval_status,
    form_report_export,
    form_report_provenance,
    form_submission_write,
    form_workflow,
)


FORM_TOOL_NAMES: tuple[str, ...] = tuple(spec.tool_name for spec in FORM_TOOL_SPECS)


def build_form_tool(
    spec: _ToolSpec,
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Build one tool from its spec, for callers that hold the spec itself."""

    return _build(spec)(
        dependencies=dependencies,
        idempotency_store=idempotency_store,
        transaction_manager=transaction_manager,
    )


def build_form_tools(
    *,
    dependencies: FormToolDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build every form and report tool in Workstream A's table."""

    return tuple(
        build_form_tool(
            spec,
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        )
        for spec in FORM_TOOL_SPECS
    )


# Individual builders, named as the shared registry imports them.
build_form_create_tool = _build(form_create)
build_form_read_tool = _build(form_read)
build_form_update_tool = _build(form_update)
build_form_validate_tool = _build(form_validate)
build_form_preview_tool = _build(form_preview)
build_form_clone_tool = _build(form_clone)
build_form_compare_versions_tool = _build(form_compare_versions)
build_form_list_versions_tool = _build(form_list_versions)
build_form_get_version_tool = _build(form_get_version)
build_form_test_formula_tool = _build(form_test_formula)
build_form_list_assignees_tool = _build(form_list_assignees)
build_form_publish_tool = _build(form_publish)
build_form_list_tool = _build(form_list)
build_form_library_search_tool = _build(form_library_search)
build_form_submission_list_tool = _build(form_submission_list)
build_form_submission_read_tool = _build(form_submission_read)
build_form_submission_search_tool = _build(form_submission_search)
build_form_submission_validate_tool = _build(form_submission_validate)
build_form_report_summarize_tool = _build(form_report_summarize)
build_form_report_analyze_tool = _build(form_report_analyze)
build_form_report_compare_tool = _build(form_report_compare)
build_form_approval_status_tool = _build(form_approval_status)
build_form_report_export_tool = _build(form_report_export)
build_form_report_provenance_tool = _build(form_report_provenance)
build_form_submission_write_tool = _build(form_submission_write)
build_form_workflow_tool = _build(form_workflow)


__all__ = [
    "FORM_TOOL_NAMES",
    "FORM_TOOL_SPECS",
    "FormToolDependencies",
    "build_form_tool",
    "build_form_tools",
]



