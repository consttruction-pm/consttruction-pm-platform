"""Workstream A tools driven against the real Form Builder, never a mock.

The previous suite stubbed ``FormBuilderAPI`` with ``MagicMock``, which let ten
tools pass while every one of them raised ``TypeError`` or ``AttributeError``
against the real signatures. These cases build the tools through
``build_form_tools`` and run them into a ``FormBuilderAPI`` on a live SQLite
repository, so a wrong keyword, a wrong return envelope, or an invented
parameter fails here instead of in front of Qoder.
"""
from __future__ import annotations

import base64
import sqlite3
from datetime import datetime, timezone
from itertools import count

import pytest

from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_form_tools import (
    FORM_TOOL_NAMES,
    FORM_TOOL_SPECS,
    FormToolDependencies,
    build_form_tools,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
)
from construction_pm.application.authorization import (
    AuthorizationContext,
    Permission,
    RoleBasedAuthorizationPolicy,
)
from construction_pm.form_builder_api import ORGANIZATION_LIBRARY_PROJECT, FormBuilderAPI
from construction_pm.form_builder_repository import SQLiteFormBuilderRepository
from construction_pm.form_builder_templates import seed_organization_library, starter_templates


TENANT = "tenant-form-tools"
PROJECT = "project-form-tools"
ORG = ORGANIZATION_LIBRARY_PROJECT
SOURCE = "contractor-daily-site-report"

MANAGER = frozenset(
    {
        Permission.PROJECT_READ,
        Permission.PROJECT_WRITE,
        Permission.FORM_READ,
        Permission.FORM_CREATE,
        Permission.FORM_DESIGN,
        Permission.FORM_FILL,
        Permission.FORM_SUBMIT,
        Permission.FORM_REVIEW,
        Permission.FORM_APPROVE,
        Permission.FORM_PUBLISH,
        Permission.FORM_EXPORT,
        Permission.FORM_LIBRARY_ADMIN,
    }
)
READER = frozenset({Permission.PROJECT_READ, Permission.FORM_READ})

POLICY = RoleBasedAuthorizationPolicy({"form_manager": MANAGER, "form_reader": READER})

MISSION_TOOL_IDS = (
    "form_create", "form_read", "form_update", "form_validate", "form_preview",
    "form_clone", "form_compare_versions", "form_publish", "form_list",
    "form_library_search", "form_submission_list", "form_submission_read",
    "form_submission_search", "form_submission_validate", "form_report_summarize",
    "form_report_analyze", "form_report_compare", "form_approval_status",
    "form_report_export", "form_report_provenance",
)


def auth(user_id: str = "manager-1", role: str = "form_manager", project: str = PROJECT):
    return AuthorizationContext(
        tenant_id=TENANT,
        project_id=project,
        user_id=user_id,
        roles=frozenset({role}),
    )


@pytest.fixture()
def env():
    connection = sqlite3.connect(":memory:")
    repository = SQLiteFormBuilderRepository(connection)
    seed_organization_library(repository, TENANT, "seed-admin")
    ticks = count()

    def clock() -> datetime:
        return datetime(2026, 10, 30, 8, 0, tzinfo=timezone.utc).replace(
            second=next(ticks) % 60
        )

    api = FormBuilderAPI(repository, POLICY, clock=clock)
    dependencies = FormToolDependencies(form_api=api, authorization_policy=POLICY)
    tools = {
        tool.tool_name: tool
        for tool in build_form_tools(
            dependencies=dependencies, idempotency_store=None, transaction_manager=None
        )
    }
    yield {"api": api, "tools": tools, "connection": connection}
    connection.close()


def context(user_id: str = "manager-1", role: str = "form_manager", project: str = PROJECT):
    return AIActionRuntimeContext(
        subject_id=user_id,
        tenant_id=TENANT,
        project_id=project,
        project_revision_id="1",
        roles=frozenset({role}),
    )


def invoke(tools, name: str, payload: dict, ctx=None):
    """Validate then execute one tool, in the order the runtime would."""

    tool = tools[name]
    ctx = ctx or context()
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
    return tool.execute(validated, proposal, f"idem-{name}", ctx)


# The starter library routes review to ``planner`` and approval to
# ``project_admin``. This suite authorizes one Engineering role for both, so the
# workflow assertions exercise the tool rather than the fixture's role wiring.
WORKFLOW = {
    "reviewers": ["form_manager"],
    "approvers": ["form_manager"],
    "allow_self_approval": True,
}


def publish_daily(env, template_id: str = "daily-a") -> dict:
    source = next(item for item in starter_templates() if item["template_id"] == SOURCE)
    payload = {**source, "template_id": template_id, "workflow": dict(WORKFLOW)}
    created = env["api"].create_template(
        auth(), library="project", project_id=PROJECT, payload=payload, publish=False
    )
    return env["api"].publish_template(
        auth(),
        library="project",
        project_id=PROJECT,
        template_id=template_id,
        expected_revision=int(created["record_revision"]),
        change_reason="test publish",
    )


def _sample_value(field: dict) -> object:
    kind = field.get("type")
    if kind in {"number", "integer", "quantity", "currency"}:
        return 10
    if kind == "percent":
        return 0.5
    if kind == "date":
        return "2026-10-28"
    if kind == "select":
        options = field.get("options") or []
        return options[0]["option_id"] if options else "n/a"
    if kind == "boolean":
        return True
    if kind in {"file", "formula", "engine"}:
        return None
    return "tool-suite value"


def submission_values(payload: dict, day: str, qty: int) -> dict:
    """A complete value set for a published form, built from its own fields."""

    values: dict = {}
    for field in payload.get("fields") or []:
        if not isinstance(field, dict) or not field.get("field_id"):
            continue
        value = _sample_value(field)
        if value is not None:
            values[str(field["field_id"])] = value
    values["report_date"] = day
    values["completed_qty"] = qty
    values["weather"] = "clear"
    return values


def seed_submission(
    env, template_id: str, *, status: str = "approved", day: str = "2026-10-28"
):
    api = env["api"]
    head = api.get_template(
        auth(), library="project", project_id=PROJECT, template_id=template_id
    )
    created = api.create_submission(
        auth(),
        project_id=PROJECT,
        body={
            "template_id": template_id,
            "report_date": day,
            "values": submission_values(head["payload"], day, 10 if day.endswith("28") else 25),
        },
    )
    submission_id = created["submission_id"]
    revision = int(created["record_revision"])
    if status == "draft":
        return submission_id, revision
    moved = api.transition(
        auth(), project_id=PROJECT, submission_id=submission_id,
        action="submit", expected_revision=revision,
    )
    if status == "submitted":
        return submission_id, int(moved["record_revision"])
    for action in ("start_review", "approve"):
        moved = api.transition(
            auth(), project_id=PROJECT, submission_id=submission_id,
            action=action, expected_revision=int(moved["record_revision"]),
        )
    return submission_id, int(moved["record_revision"])


# ---------------------------------------------------------------------------
# Registry shape
# ---------------------------------------------------------------------------

def test_workstream_a_exposes_every_mission_tool_id(env):
    assert set(MISSION_TOOL_IDS).issubset(set(FORM_TOOL_NAMES))
    assert set(MISSION_TOOL_IDS).issubset(set(env["tools"]))
    assert len(FORM_TOOL_NAMES) == len(set(FORM_TOOL_NAMES))


def test_write_tools_require_approval_and_read_tools_do_not(env):
    write_tools = {"form_create", "form_update", "form_clone", "form_publish",
                   "form_submission_write", "form_workflow"}
    for name, tool in env["tools"].items():
        if name in write_tools:
            assert tool.action == "write", name
            assert tool.requires_human_approval is True, name
        else:
            assert tool.action == "read", name
            assert tool.requires_human_approval is False, name


def test_payload_cannot_smuggle_scope_claims(env):
    publish_daily(env)
    for key in ("project_id", "tenant_id", "roles", "account_type"):
        with pytest.raises(AIActionRuntimeError, match="FORM_TOOL_PAYLOAD_UNDECLARED"):
            invoke(env["tools"], "form_list", {"library": "project", key: "other"})


# ---------------------------------------------------------------------------
# FORM-01 .. FORM-10
# ---------------------------------------------------------------------------

def test_form_create_drafts_from_natural_language_and_persists(env):
    result = invoke(
        env["tools"], "form_create",
        {"prompt": "a contractor daily report of activities, labour, plant and issues"},
    )
    assert result["kind"] == "form_template"
    assert result["status"] == "draft"
    assert result["published_version"] is None
    assert result["draft_origin"]["external_provider"] is False
    stored = env["api"].get_template(
        auth(), library="project", project_id=PROJECT, template_id=result["template_id"]
    )
    assert stored["payload"]["template_id"] == result["template_id"]


def test_form_read_returns_definition(env):
    head = publish_daily(env)
    result = invoke(env["tools"], "form_read", {"template_id": head["template_id"]})
    assert result["template_id"] == head["template_id"]
    assert result["published_version"] == head["published_version"]
    assert isinstance(result["payload"], dict)


def test_form_update_writes_under_revision_lock(env):
    head = publish_daily(env)
    template_id = head["template_id"]
    current = env["api"].get_template(
        auth(), library="project", project_id=PROJECT, template_id=template_id
    )
    payload = dict(current["payload"])
    payload["category"] = "site-hse"
    result = invoke(
        env["tools"], "form_update",
        {
            "template_id": template_id,
            "expected_revision": int(current["record_revision"]),
            "template": payload,
        },
    )
    assert result["valid"] is True
    assert int(result["record_revision"]) == int(current["record_revision"]) + 1

    with pytest.raises(Exception, match="FORM_REVISION_CONFLICT"):
        invoke(
            env["tools"], "form_update",
            {
                "template_id": template_id,
                "expected_revision": int(current["record_revision"]),
                "template": payload,
            },
        )


def test_form_validate_checks_stored_and_inline_structures(env):
    head = publish_daily(env)
    stored = invoke(env["tools"], "form_validate", {"template_id": head["template_id"]})
    assert stored["kind"] == "form_template_validation"
    assert stored["valid"] is True
    assert stored["validated_subject"] == head["template_id"]

    broken = invoke(
        env["tools"], "form_validate",
        {"template": {"template_id": "broken", "title": {"en": "Broken"},
                      "fields": [{"id": "x"}]}},
    )
    assert broken["valid"] is False
    assert broken["issues"]


def test_form_preview_computes_without_persisting(env):
    head = publish_daily(env)
    result = invoke(
        env["tools"], "form_preview",
        {
            "template_id": head["template_id"],
            "report_date": "2026-10-30",
            "values": {"weather": "clear", "completed_qty": 12},
        },
    )
    assert result["kind"] == "form_preview"
    assert result["persisted"] is False
    assert "validation" in result


def test_form_clone_produces_independent_template(env):
    head = publish_daily(env)
    result = invoke(
        env["tools"], "form_clone",
        {
            "template_id": head["template_id"],
            "target_library": "project",
            "new_template_id": "daily-clone",
        },
    )
    assert result["template_id"] == "daily-clone"
    # The engine copies a clone as a draft: a copy of an approved form must not
    # become fillable until someone approves publishing it separately.
    assert result["status"] == "draft"
    assert result["source_template_id"] == head["template_id"]
    assert result["source_template_version"] == 1

    published_clone = invoke(
        env["tools"], "form_clone",
        {
            "template_id": head["template_id"],
            "target_library": "project",
            "new_template_id": "daily-clone-live",
            "publish": True,
        },
    )
    assert published_clone["status"] == "published"

    clone = env["api"].get_template(
        auth(), library="project", project_id=PROJECT, template_id="daily-clone"
    )
    payload = dict(clone["payload"])
    payload["fields"].append(
        {"field_id": "clone_only", "type": "text", "label": {"en": "Clone", "fa": "کلون"}}
    )
    env["api"].save_template(
        auth(), library="project", project_id=PROJECT, template_id="daily-clone",
        expected_revision=int(clone["record_revision"]), payload=payload,
    )
    original = env["api"].get_template(
        auth(), library="project", project_id=PROJECT, template_id=head["template_id"]
    )
    assert len(original["payload"]["fields"]) == len(head["payload"]["fields"])
    assert "clone_only" not in {
        field["field_id"] for field in original["payload"]["fields"]
    }


def test_form_compare_versions_diffs_two_releases(env):
    head = publish_daily(env)
    template_id = head["template_id"]
    current = env["api"].get_template(
        auth(), library="project", project_id=PROJECT, template_id=template_id
    )
    payload = dict(current["payload"])
    payload["fields"].append(
        {"field_id": "extra_note", "type": "text", "label": {"en": "Extra", "fa": "اضافی"}}
    )
    saved = env["api"].save_template(
        auth(), library="project", project_id=PROJECT, template_id=template_id,
        expected_revision=int(current["record_revision"]), payload=payload,
    )
    second = env["api"].publish_template(
        auth(), library="project", project_id=PROJECT, template_id=template_id,
        expected_revision=int(saved["record_revision"]), change_reason="second release",
    )
    assert second["status"] == "published"
    assert [
        row["version"]
        for row in env["api"].list_versions(
            auth(), library="project", project_id=PROJECT, template_id=template_id
        )["versions"]
    ] == [2, 1]  # the engine lists releases newest-first
    result = invoke(
        env["tools"], "form_compare_versions",
        {"template_id": template_id, "from_version": 1, "to_version": 2},
    )
    assert result["kind"] == "form_template_diff"
    assert result["from_version"] == 1
    assert result["to_version"] == 2
    assert result["diff"]["fields"]["added"] == ["extra_note"]
    assert result["diff"]["fields"]["removed"] == []


def test_form_publish_releases_a_valid_draft(env):
    created = invoke(env["tools"], "form_create", {"prompt": "monthly progress report"})
    head = env["api"].get_template(
        auth(), library="project", project_id=PROJECT, template_id=created["template_id"]
    )
    assert head["status"] == "draft"
    result = invoke(
        env["tools"], "form_publish",
        {
            "template_id": created["template_id"],
            "expected_revision": int(head["record_revision"]),
            "change_reason": "release for test",
        },
    )
    assert result["publish_applied"] is True
    assert result["status"] == "published"
    assert result["published_version"] >= 1
    assert result["valid"] is True
    assert result["issues"] == []

    refused_draft = env["api"].get_template(
        auth(), library="project", project_id=PROJECT, template_id=created["template_id"]
    )
    broken = dict(refused_draft["payload"])
    broken["fields"].append({"field_id": "", "type": "text", "label": {"en": "Bad"}})
    saved = env["api"].save_template(
        auth(), library="project", project_id=PROJECT, template_id=created["template_id"],
        expected_revision=int(refused_draft["record_revision"]), payload=broken,
    )
    refused = invoke(
        env["tools"], "form_publish",
        {
            "template_id": created["template_id"],
            "expected_revision": int(saved["record_revision"]),
            "change_reason": "publish with an invalid field",
        },
    )
    assert refused["publish_applied"] is False
    assert refused["refusal"] == "PUBLISH_REFUSED_VALIDATION_ERRORS"
    assert refused["issues"]
    assert refused.get("status") != "published"


def test_form_list_and_library_search(env):
    publish_daily(env, "daily-listed")
    listing = invoke(env["tools"], "form_list", {})
    assert listing["kind"] == "form_template_list"
    assert "daily-listed" in {item["template_id"] for item in listing["templates"]}

    search = invoke(env["tools"], "form_library_search", {"query": "daily"})
    assert search["kind"] == "form_library_search"
    assert search["result_count"] >= 1
    assert {entry["library"] for entry in search["libraries_searched"]} == {
        "organization", "project"
    }


# ---------------------------------------------------------------------------
# REPORT-01 .. REPORT-10
# ---------------------------------------------------------------------------

def test_report_01_and_02_read_real_submissions(env):
    head = publish_daily(env, "daily-read")
    submission_id, _ = seed_submission(env, head["template_id"])

    listing = invoke(env["tools"], "form_submission_list", {"template_id": head["template_id"]})
    assert listing["kind"] == "form_submission_list"
    assert submission_id in [item["submission_id"] for item in listing["submissions"]]

    single = invoke(env["tools"], "form_submission_read", {"submission_id": submission_id})
    assert single["submission_id"] == submission_id
    assert single["status"] == "approved"
    assert single["approvals"]


def test_report_03_search_narrows_by_text_and_period(env):
    head = publish_daily(env, "daily-search")
    hit, _ = seed_submission(env, head["template_id"], day="2026-10-28")
    other, _ = seed_submission(env, head["template_id"], day="2026-10-29")

    by_text = invoke(env["tools"], "form_submission_search", {"query": "clear"})
    assert by_text["indexed"] is False
    assert hit in {row["submission_id"] for row in by_text["submissions"]}

    by_period = invoke(
        env["tools"], "form_submission_search",
        {
            "template_id": head["template_id"],
            "from_date": "2026-10-29",
            "to_date": "2026-10-29",
        },
    )
    assert {row["submission_id"] for row in by_period["submissions"]} == {other}


def test_report_04_revalidates_stored_values(env):
    head = publish_daily(env, "daily-validate")
    submission_id, _ = seed_submission(env, head["template_id"], status="draft")
    result = invoke(env["tools"], "form_submission_validate", {"submission_id": submission_id})
    assert result["kind"] == "form_evaluation"
    assert result["submission_status"] == "draft"
    assert "validation" in result


def test_report_05_summarizes_reporting_state(env):
    head = publish_daily(env, "daily-summarize")
    seed_submission(env, head["template_id"], status="submitted")
    result = invoke(env["tools"], "form_report_summarize", {})
    assert result["kind"] == "form_report_summary"
    assert result["counts"]["published_project_templates"] >= 1
    assert result["counts"]["pending_approvals"] >= 1
    assert result["interpretation_rule"]["missing_is_not_zero"] is True
    assert result["provenance"]["engine_version"]


def test_report_06_analyzes_with_provenance(env):
    head = publish_daily(env, "daily-analyze")
    seed_submission(env, head["template_id"])
    result = invoke(
        env["tools"], "form_report_analyze",
        {
            "template_id": head["template_id"],
            "period_start": "2026-10-01",
            "period_end": "2026-10-31",
        },
    )
    assert result["kind"] == "form_aggregation"
    assert result["values"]["approved_submission_count"] >= 1
    assert result["values"]["missing_policy"] == "report_missing_never_zero"
    assert result["provenance"]


def test_report_07_compares_two_periods_without_zeroing_gaps(env):
    head = publish_daily(env, "daily-compare")
    seed_submission(env, head["template_id"], day="2026-10-28")
    seed_submission(env, head["template_id"], day="2026-10-29")
    result = invoke(
        env["tools"], "form_report_compare",
        {
            "template_id": head["template_id"],
            "period_start_a": "2026-10-28", "period_end_a": "2026-10-28",
            "period_start_b": "2026-10-29", "period_end_b": "2026-10-29",
        },
    )
    assert result["kind"] == "form_report_comparison"
    assert result["period_a"]["start"] == "2026-10-28"
    assert result["interpretation_rule"]["unapproved_are_not_confirmed_progress"] is True
    metrics = result["delta"]["metrics"]
    assert metrics
    for entry in metrics.values():
        assert entry["state"] == "compared"


def test_report_08_lists_reports_awaiting_review(env):
    head = publish_daily(env, "daily-approval")
    submitted, _ = seed_submission(env, head["template_id"], status="submitted")
    result = invoke(env["tools"], "form_approval_status", {})
    assert result["kind"] == "form_approval_status"
    assert result["pending_approval_count"] >= 1
    assert submitted in {row["submission_id"] for row in result["awaiting_review"]}

    single = invoke(env["tools"], "form_approval_status", {"submission_id": submitted})
    assert single["status"] == "submitted"
    assert isinstance(single["approvals"], list)


def test_report_09_exports_xlsx_and_print_document(env):
    head = publish_daily(env, "daily-export")
    submission_id, _ = seed_submission(env, head["template_id"])

    xlsx = invoke(env["tools"], "form_report_export", {"submission_id": submission_id})
    assert xlsx["content_type"].endswith("spreadsheetml.sheet")
    assert base64.b64decode(xlsx["body_base64"])[:2] == b"PK"
    assert xlsx["filename"].endswith(".xlsx")

    printed = invoke(
        env["tools"], "form_report_export", {"submission_id": submission_id, "format": "print"}
    )
    assert printed["format"] == "print_html"

    pdf = invoke(
        env["tools"], "form_report_export", {"submission_id": submission_id, "format": "pdf"}
    )
    assert pdf["requested_pdf"] is True
    assert pdf["pdf_note"] == "PDF_FORM_RENDERED_BY_PRINT_PIPELINE"


def test_report_10_reports_data_origin_and_approval_state(env):
    head = publish_daily(env, "daily-prov")
    submission_id, _ = seed_submission(env, head["template_id"])
    result = invoke(env["tools"], "form_report_provenance", {"submission_id": submission_id})
    assert result["kind"] == "form_report_provenance"
    assert result["form_version"]["template_id"] == head["template_id"]
    assert result["form_version"]["template_version"] >= 1
    assert result["approval_state"]["is_confirmed_progress"] is True
    assert result["record_revision"] >= 1
    assert result["revisions"]


# ---------------------------------------------------------------------------
# Capture, approval actions and the permission boundary
# ---------------------------------------------------------------------------

def test_submission_write_creates_then_saves_under_revision_lock(env):
    head = publish_daily(env, "daily-write")
    created = invoke(
        env["tools"], "form_submission_write",
        {
            "mode": "create",
            "template_id": head["template_id"],
            "report_date": "2026-10-30",
            "values": {"weather": "rain"},
        },
    )
    assert created["status"] == "draft"
    saved = invoke(
        env["tools"], "form_submission_write",
        {
            "mode": "save",
            "submission_id": created["submission_id"],
            "expected_revision": int(created["record_revision"]),
            "values": {"weather": "clear"},
        },
    )
    assert saved["values"]["weather"] == "clear"


def test_submission_write_refuses_what_its_conditional_schema_promises(env):
    """Every key the advertised conditional names is one the validator really refuses on.

    The runtime checks no payload against ``input_schema``, so the flat ``required`` list used to
    advertise a save call with no revision lock as legal and the tool then refused it. The schema
    now states the rule per ``mode``; these legs prove the rule is enforced, not just written down,
    and that a legal payload of each shape still goes through.
    """

    head = publish_daily(env, "daily-conditional")
    created = invoke(
        env["tools"], "form_submission_write",
        {
            "mode": "create",
            "template_id": head["template_id"],
            "report_date": "2026-10-30",
            "values": {"weather": "rain"},
        },
    )
    assert created["status"] == "draft"

    with pytest.raises(AIActionRuntimeError, match="FORM_TOOL_TEMPLATE_ID_REQUIRED"):
        invoke(env["tools"], "form_submission_write", {"mode": "create", "values": {}})
    with pytest.raises(AIActionRuntimeError, match="FORM_TOOL_SUBMISSION_ID_REQUIRED"):
        invoke(
            env["tools"], "form_submission_write",
            {"mode": "save", "expected_revision": 1, "values": {}},
        )
    with pytest.raises(AIActionRuntimeError, match="FORM_TOOL_EXPECTED_REVISION_REQUIRED"):
        invoke(
            env["tools"], "form_submission_write",
            {"mode": "save", "submission_id": created["submission_id"], "values": {}},
        )

    saved = invoke(
        env["tools"], "form_submission_write",
        {
            "mode": "save",
            "submission_id": created["submission_id"],
            "expected_revision": int(created["record_revision"]),
            "values": {"weather": "clear"},
        },
    )
    assert saved["values"]["weather"] == "clear"


def test_the_advertised_conditional_is_the_validators_rule_and_no_more():
    """Read the schema and the refusal codes out of the shipped spec, so the pair cannot drift.

    ``allOf`` is what a host sees and nothing here enforces; the enforcement lives in the
    validator, in the same module, refusing exactly these keys. A leg that only checked the schema
    would pass on a wish, so each promised key is asserted against the mode that needs it and
    against the unconditional list it must not have been moved into.
    """

    spec = next(item for item in FORM_TOOL_SPECS if item.tool_name == "form_submission_write")
    schema = spec.input_schema
    conditional = {
        clause["if"]["properties"]["mode"]["const"]: list(clause["then"]["required"])
        for clause in schema["allOf"]
    }
    assert conditional == {"create": ["template_id"], "save": ["submission_id", "expected_revision"]}
    assert schema["required"] == ["mode"], "the conditional keys were also made unconditional"
    for keys in conditional.values():
        for key in keys:
            assert key in schema["properties"], key
            assert key not in schema["required"], key
    # The rule is in the prose a model reads too, and the definition refuses a description over 500
    # characters, so the sentence has to be checked rather than assumed to fit.
    assert "mode=create needs template_id" in spec.description
    assert "mode=save needs submission_id and expected_revision" in spec.description
    assert len(spec.description) <= 500, len(spec.description)
    # ``form_workflow`` has no conditional: its revision lock is unconditional, which is the shape
    # this tool could not use because one of its two modes does not take a revision at all.
    workflow = next(item for item in FORM_TOOL_SPECS if item.tool_name == "form_workflow")
    assert "allOf" not in workflow.input_schema
    assert "expected_revision" in workflow.input_schema["required"]


def test_workflow_transition_moves_a_report_to_approved(env):
    head = publish_daily(env, "daily-flow")
    submission_id, revision = seed_submission(
        env, "daily-flow", status="draft", day="2026-10-27"
    )
    approved = {"record_revision": revision}
    for action in ("submit", "start_review", "approve"):
        approved = invoke(
            env["tools"], "form_workflow",
            {
                "submission_id": submission_id,
                "action": action,
                "expected_revision": int(approved["record_revision"]),
            },
        )
        assert approved["transition_applied"] is True, action
    assert approved["status"] == "approved"


def test_reader_role_is_denied_every_write(env):
    head = publish_daily(env, "daily-deny")
    reader = context("reader-1", "form_reader")

    with pytest.raises(Exception, match="FORM_AUTHORIZATION_DENIED"):
        invoke(
            env["tools"], "form_publish",
            {"template_id": head["template_id"], "expected_revision": 1},
            reader,
        )
    with pytest.raises(Exception, match="FORM_AUTHORIZATION_DENIED"):
        invoke(env["tools"], "form_create", {"prompt": "safety observation report"}, reader)


def test_reader_role_can_read_but_not_export(env):
    head = publish_daily(env, "daily-export-deny")
    submission_id, _ = seed_submission(env, head["template_id"])
    reader = context("reader-1", "form_reader")

    listing = invoke(env["tools"], "form_submission_list", {}, reader)
    assert listing["kind"] == "form_submission_list"

    with pytest.raises(Exception, match="FORM_AUTHORIZATION_DENIED"):
        invoke(env["tools"], "form_report_export", {"submission_id": submission_id}, reader)


def test_tools_never_read_project_scope_from_the_payload(env):
    """A session pointed at another project sees no template from this one."""

    publish_daily(env, "daily-scope")
    elsewhere = context("manager-1", "form_manager", "project-other")
    listing = invoke(env["tools"], "form_list", {}, elsewhere)
    assert listing["kind"] == "form_template_list"
    assert "daily-scope" not in {item["template_id"] for item in listing["templates"]}


# ---------------------------------------------------------------------------
# Version history, formula testing and the assignee directory
# ---------------------------------------------------------------------------

def _release_twice(env, template_id: str) -> None:
    """A form with two immutable releases, the second one wider by a field."""

    publish_daily(env, template_id)
    current = env["api"].get_template(
        auth(), library="project", project_id=PROJECT, template_id=template_id
    )
    payload = dict(current["payload"])
    payload["fields"].append(
        {"field_id": "extra_note", "type": "text", "label": {"en": "Extra", "fa": "اضافی"}}
    )
    saved = env["api"].save_template(
        auth(), library="project", project_id=PROJECT, template_id=template_id,
        expected_revision=int(current["record_revision"]), payload=payload,
    )
    env["api"].publish_template(
        auth(), library="project", project_id=PROJECT, template_id=template_id,
        expected_revision=int(saved["record_revision"]), change_reason="second release",
    )


def test_the_version_and_formula_capabilities_reach_the_registry(env):
    extended = {"form_list_versions", "form_get_version", "form_test_formula",
                "form_list_assignees"}
    assert extended <= set(FORM_TOOL_NAMES)
    assert extended <= set(env["tools"])
    for name in extended:
        assert env["tools"][name].action == "read", name


def test_form_test_formula_evaluates_the_draft_with_sample_values(env):
    _release_twice(env, "daily-calc")
    before = env["api"].get_template(
        auth(), library="project", project_id=PROJECT, template_id="daily-calc"
    )["record_revision"]

    result = invoke(
        env["tools"], "form_test_formula",
        {
            "template_id": "daily-calc",
            "formula_id": "candidate_hours",
            "expression": "[workforce] * [hours_worked]",
            "result_type": "number",
            "sample_values": {"workforce": 12, "hours_worked": 8},
        },
    )
    assert result["kind"] == "form_formula_test"
    assert result["valid"] is True
    assert float(result["result"]["value"]) == 96.0
    assert sorted(result["result"]["dependencies"]) == ["hours_worked", "workforce"]
    # The draft's configured formula runs in the same pass, so the candidate is
    # compared against what the form already computes rather than a second engine.
    assert float(result["calculated"]["man_hours"]["value"]) == 96.0
    after = env["api"].get_template(
        auth(), library="project", project_id=PROJECT, template_id="daily-calc"
    )["record_revision"]
    assert after == before, "a formula test must not touch the stored draft"


def test_a_formula_naming_a_field_the_form_lacks_refuses_with_an_error(env):
    _release_twice(env, "daily-phantom")
    result = invoke(
        env["tools"], "form_test_formula",
        {
            "template_id": "daily-phantom",
            "formula_id": "candidate_phantom",
            "expression": "[not_a_field] * 2",
            "result_type": "number",
            "sample_values": {"workforce": 12, "hours_worked": 8},
        },
    )
    # A number invented from an unknown reference would be the worse answer: the
    # model would report a computed progress figure that no field supports.
    assert result["valid"] is False
    assert result["result"] is None
    assert result["errors"][0]["code"] == "FORMULA_INVALID"
    assert "FIELD_NOT_FOUND:not_a_field" in result["errors"][0]["detail"]


def test_form_version_tools_read_releases_not_the_live_draft(env):
    _release_twice(env, "daily-history")
    listing = invoke(env["tools"], "form_list_versions", {"template_id": "daily-history"})
    assert listing["kind"] == "form_template_version_list"
    assert [row["version"] for row in listing["versions"]] == [2, 1]
    assert [row["change_reason"] for row in listing["versions"]] == [
        "second release",
        "test publish",
    ]

    first = invoke(
        env["tools"], "form_get_version",
        {"template_id": "daily-history", "version": 1},
    )
    assert first["kind"] == "form_template_version"
    assert first["version"] == 1
    assert "extra_note" not in {
        field["field_id"] for field in first["payload"]["fields"]
    }, "version 1 predates the field added for release 2"

    with pytest.raises(Exception, match="FORM_TEMPLATE_VERSION_NOT_FOUND"):
        invoke(env["tools"], "form_get_version", {"template_id": "daily-history", "version": 9})


class _ProjectScopedDirectory:
    """One implementation of the product's ``FormDirectoryProvider`` seam.

    It answers from the ``AuthorizationContext`` the API hands it and records those
    contexts, which is how a test can see whether the tool smuggled a project
    claim or inherited the session's.
    """

    def __init__(self) -> None:
        self.seen: list[AuthorizationContext] = []

    def members(self, auth_context: AuthorizationContext) -> list[dict]:
        self.seen.append(auth_context)
        if auth_context.project_id != PROJECT:
            return []
        return [
            {"user_id": "crew-1", "label": "Crew One", "label_fa": "یکم", "roles": ["author"]},
            {"user_id": "crew-2", "label": "Crew Two", "label_fa": "دوم", "roles": ["reviewer"]},
        ]


def test_form_list_assignees_uses_the_session_project_as_its_only_scope():
    connection = sqlite3.connect(":memory:")
    try:
        repository = SQLiteFormBuilderRepository(connection)
        seed_organization_library(repository, TENANT, "seed-admin")
        directory = _ProjectScopedDirectory()
        api = FormBuilderAPI(repository, POLICY, directory_provider=directory)
        tools = {
            tool.tool_name: tool
            for tool in build_form_tools(
                dependencies=FormToolDependencies(
                    form_api=api, authorization_policy=POLICY
                ),
                idempotency_store=None,
                transaction_manager=None,
            )
        }

        result = invoke(tools, "form_list_assignees", {})
        assert result["kind"] == "form_assignee_directory"
        assert result["project_id"] == PROJECT
        assert [member["user_id"] for member in result["assignees"]] == [
            "crew-1",
            "crew-2",
        ]
        assert [seen.project_id for seen in directory.seen] == [PROJECT]

        # An empty payload is the whole request, so a project or role named by the
        # model is refused rather than consulted.
        with pytest.raises(AIActionRuntimeError, match="FORM_TOOL_PAYLOAD_UNDECLARED"):
            invoke(tools, "form_list_assignees", {"project_id": "project-other"})

        elsewhere = invoke(
            tools, "form_list_assignees", {},
            context("manager-1", "form_manager", "project-other"),
        )
        assert elsewhere["project_id"] == "project-other"
        assert elsewhere["assignees"] == []
    finally:
        connection.close()
