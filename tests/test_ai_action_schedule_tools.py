"""Tests for the schedule comparison read — Line 2, SCHED-CMP-01.

The unit's claim has two halves and both have to be falsifiable. The assistant answers a
comparison question from the *same* :class:`ComparisonsService` the browser's
``/api/projects/<id>/p6/comparisons`` routes are mounted on, and it answers it without
recording, editing or applying anything. So half of this file drives the composed preview
runtime and compares the tool's rows, summary and run identities to the served window's for the
same reflection, and the other half records every call the family's four reads make against
fakes that raise on anything write-shaped, with a whole-database fingerprint around the live
calls.

The Help basis is G57535-02 corpus index 738 (the Activities Window's comparison column) and
corpus indices 633-634 (the *Preview Changes to Project* field list). The window already
implements them; this file proves the assistant reads that implementation instead of a second
one. The shapes below are the engine's own, measured on a live preview reflection rather than
invented here.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import pytest

from construction_pm.ai_action_boundary import AIActionProposal
from construction_pm.ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from construction_pm.ai_action_schedule_tools import (
    COMPARE_MODES,
    MAX_DIFFERENCE_ROWS,
    MAX_RUN_ROWS,
    SCHEDULE_COMPARE_CONTRACT_VERSION,
    SCHEDULE_COMPARE_TOOL_NAMES,
    ScheduleCompareDependencies,
    build_schedule_compare_tool,
)
from construction_pm.comparisons_api import ComparisonsError, ComparisonsService
from construction_pm.intelligence.language import ASSISTANT_LANGUAGES, resolve_request
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import PREVIEW_TENANT_ID, DemoUser
from construction_pm.qoder_capability_registration import canonical_permission_for
from construction_pm.scenario_diff import (
    COMPARED_DOMAINS,
    GROUP_BY_ACTIVITY,
    GROUP_BY_SUBJECT_AREA,
    HELP_STATUS_LABEL,
    NOT_COMPARED_DOMAINS,
)

TOOL_NAME = "schedule.compare"
SOURCE = "preview-rps-01"
OTHER = "preview-nse-02"

# The preview has no global_admin persona of its own, so the owner is composed the way the
# scenario and comparisons tests compose theirs: the comparison is over rows only an owner may
# read, and a read tool tested on a planner would hide that.
OWNER = DemoUser(
    "schedule-owner",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)


# --------------------------------------------------------------- the recorded fakes


def _summary(rows: tuple[dict[str, Any], ...]) -> dict[str, Any]:
    """The engine's own summary block: counts by status and by domain, not a fixed dict."""

    by_status: dict[str, int] = {}
    by_domain: dict[str, int] = {}
    for row in rows:
        by_status[row["status"]] = by_status.get(row["status"], 0) + 1
        by_domain[row["domain"]] = by_domain.get(row["domain"], 0) + 1
    return {
        "rows": len(rows),
        "by_status": by_status,
        "by_domain": by_domain,
        "changed_activities": len(
            {row["activity_id"] for row in rows if row.get("activity_id")}
        ),
        "hidden_scheduling_fields": 0,
        "incomparable": 0,
    }


def _result(
    *,
    reference_id: str = SOURCE,
    compared_id: str = "P-R1",
    rows: tuple[dict[str, Any], ...] = (),
    reference_tenant: str = PREVIEW_TENANT_ID,
) -> dict[str, Any]:
    """The engine's answer shape, with only the columns this read is judged on."""

    return {
        "contract_version": "cubi-scenario-diff.v1",
        "kind": "scenario_difference",
        "sources": {
            "reference": {
                "role": "source",
                "tenant_id": reference_tenant,
                "project_id": reference_id,
                "revision": 7,
            },
            "compared": {
                "role": "reflection",
                "tenant_id": PREVIEW_TENANT_ID,
                "project_id": compared_id,
                "revision": 0,
            },
        },
        "provenance": {
            "captured_at": "2026-12-21T09:00:00+00:00",
            "source_moved_after_reflection": False,
        },
        "coverage": {
            "compared_domains": list(COMPARED_DOMAINS),
            "not_compared": dict(NOT_COMPARED_DOMAINS),
            "incomparable": [],
        },
        "summary": _summary(rows),
        "differences": list(rows),
    }


def _row(entity_id: str, status: str = "updated") -> dict[str, Any]:
    return {
        "domain": "activities",
        "subject_area": "Structure",
        "entity_id": entity_id,
        "title": f"Activity {entity_id}",
        "status": status,
        "help_status": HELP_STATUS_LABEL.get(status, status),
        "classification": "content",
        "activity_id": entity_id,
        "wbs_id": "WBS-STRUCT",
        "wbs_code": "1.1",
        "merge_selectable": True,
        "note": "",
        "fields": (),
    }


def _run(run_id: str) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "kind": "difference",
        "scenario_project_id": "P-R1",
        "result_hash": f"sha-{run_id}",
        "created_at": "2026-12-21T09:00:00+00:00",
    }


class _Comparisons:
    """The window service, recording what the read asked for.

    The write and refusal methods raise rather than return: a comparison read that reached
    ``record`` would be a different unit, and that difference has to be caught here rather than
    in a review note.
    """

    def __init__(
        self,
        *,
        result: dict[str, Any] | None = None,
        rows: tuple[dict[str, Any], ...] = (),
        runs: tuple[dict[str, Any], ...] = (),
        run_total: int | None = None,
        raises: BaseException | None = None,
        raises_on: str | None = None,
    ) -> None:
        self.calls: list[str] = []
        self.result = result if result is not None else _result(rows=rows)
        self.runs = list(runs)
        self.run_total = len(runs) if run_total is None else run_total
        self.raises = raises
        self.raises_on = raises_on
        self.last_view_kwargs: dict[str, Any] = {}
        self.last_run_id: str | None = None

    def _guard(self, name: str) -> None:
        self.calls.append(name)
        if self.raises is not None and self.raises_on in (None, name):
            raise self.raises

    def catalogue(self) -> dict[str, Any]:
        self.calls.append("catalogue")
        return {
            "contract_version": "p6-comparisons.v1",
            "kind": "comparisons_catalogue",
            "group_by_modes": [GROUP_BY_ACTIVITY, GROUP_BY_SUBJECT_AREA],
            "group_by_default": GROUP_BY_ACTIVITY,
            "statuses": [
                {"value": value, "label": label}
                for value, label in HELP_STATUS_LABEL.items()
            ],
            "compared_domains": list(COMPARED_DOMAINS),
            "not_compared_domains": dict(NOT_COMPARED_DOMAINS),
            "history_limit_default": 50,
            "history_limit_max": 200,
            "record_writable": True,
            "run_mutable": False,
            "apply_available_here": False,
            "apply_surface": "POST /api/projects/<source id>/scenario/merge (scenario line)",
        }

    def view(self, **kwargs: Any) -> dict[str, Any]:
        self._guard("view")
        self.last_view_kwargs = kwargs
        return {
            "contract_version": "p6-comparisons.v1",
            "kind": "comparisons_view",
            "persisted": False,
            "project_id": kwargs["project_id"],
            "run": _run("diff-view"),
            "result": self.result,
        }

    def latest(self, **kwargs: Any) -> dict[str, Any]:
        self._guard("latest")
        return {
            "contract_version": "p6-comparisons.v1",
            "kind": "comparisons_latest",
            "persisted": True,
            "project_id": kwargs["project_id"],
            "run": _run("diff-latest"),
            "result": self.result,
        }

    def history(self, **kwargs: Any) -> dict[str, Any]:
        self._guard("history")
        return {
            "contract_version": "p6-comparisons.v1",
            "kind": "comparisons_history",
            "project_id": kwargs["project_id"],
            "count": len(self.runs),
            "total_recorded": self.run_total,
            "limit": 50,
            "runs": list(self.runs),
        }

    def open_run(self, **kwargs: Any) -> dict[str, Any]:
        self._guard("open_run")
        self.last_run_id = kwargs["run_id"]
        return {
            "contract_version": "p6-comparisons.v1",
            "kind": "comparisons_run",
            "persisted": True,
            "project_id": kwargs["project_id"],
            "run": _run(kwargs["run_id"]),
            "result": self.result,
        }

    def record(self, **kwargs: Any):  # pragma: no cover - the guard is the point
        raise AssertionError("the comparison read must never record a run")

    def refuse_mutation(self, **kwargs: Any):  # pragma: no cover
        raise AssertionError("the comparison read must never reach a mutation refusal")

    def refuse_apply(self, **kwargs: Any):  # pragma: no cover
        raise AssertionError("the comparison read must never reach an apply refusal")


def _tool(service: _Comparisons) -> AIActionToolDefinition:
    return build_schedule_compare_tool(
        deps=ScheduleCompareDependencies(comparisons=service),
        idempotency_store=None,  # type: ignore[arg-type]
        transaction_manager=None,  # type: ignore[arg-type]
    )


def _context(
    *,
    project_id: str = SOURCE,
    revision: str = "7",
    session_id: str | None = "session-1",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=project_id,
        subject_id="schedule-owner",
        project_revision_id=revision,
        roles=frozenset({"global_admin", "project_admin"}),
        session_id=session_id,
    )


def _proposal(tool: AIActionToolDefinition, context: AIActionRuntimeContext) -> AIActionProposal:
    proposal = AIActionProposal(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-1",
        tool_name=tool.tool_name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=context.subject_id,
        project_revision_id=context.project_revision_id,
        resource_domain=tool.resource_domain,
    )
    proposal.validate()
    return proposal


def _answer(
    service: _Comparisons, payload: dict[str, Any], context: AIActionRuntimeContext
) -> dict[str, Any]:
    tool = _tool(service)
    validated = tool.validate_payload(payload)
    tool.validate_scope(validated, context)
    return dict(tool.execute(validated, _proposal(tool, context), "key-1", context))


def _row_key(rows) -> list[tuple[str, str, str]]:
    """The columns that decide the answer: what domain, what entity, what status."""

    return [(row["domain"], row["entity_id"], row["status"]) for row in rows]


# ---------------------------------------------------------------------- the contract


def test_the_read_tool_is_a_read_on_the_project_read_grant() -> None:
    tool = _tool(_Comparisons())
    tool.validate()
    assert tool.tool_name == TOOL_NAME
    assert TOOL_NAME in SCHEDULE_COMPARE_TOOL_NAMES
    assert tool.action == "read"
    assert tool.resource_domain == "schedule"
    assert tool.requires_human_approval is False
    assert canonical_permission_for(TOOL_NAME) == "project.read"
    assert len(tool.description) <= 500
    assert tool.input_schema["additionalProperties"] is False
    assert set(tool.input_schema["properties"]) == {
        "mode",
        "reflection_project_id",
        "group_by",
        "run_id",
    }
    assert tool.input_schema["properties"]["mode"]["enum"] == list(COMPARE_MODES)
    # Every mode is keyed by the reflection, and the schema says so.
    assert tool.input_schema["required"] == ["reflection_project_id"]


def test_the_payload_defaults_to_looking_and_names_the_four_modes() -> None:
    tool = _tool(_Comparisons())
    assert tool.validate_payload({"reflection_project_id": " P-R1 "}) == {
        "mode": "current",
        "reflection_project_id": "P-R1",
    }
    assert tool.validate_payload(
        {"mode": "history", "reflection_project_id": "P-R1"}
    ) == {"mode": "history", "reflection_project_id": "P-R1"}
    # The id is required by every mode, because ``history`` and ``open_run`` are keyed by it
    # in the store: an answer for "all reflections of this source" does not exist in the engine.
    with pytest.raises(AIActionRuntimeError) as history_without_target:
        tool.validate_payload({"mode": "history"})
    assert str(history_without_target.value) == (
        "AI_ACTION_SCHEDULE_COMPARE_TARGET_REQUIRED"
    )


def test_an_unknown_mode_is_refused_by_name() -> None:
    tool = _tool(_Comparisons())
    with pytest.raises(AIActionRuntimeError) as mode:
        tool.validate_payload({"mode": "diff", "reflection_project_id": "P-R1"})
    assert str(mode.value) == "AI_ACTION_SCHEDULE_COMPARE_MODE_INVALID:diff"
    with pytest.raises(AIActionRuntimeError) as blank:
        tool.validate_payload({"reflection_project_id": "   "})
    assert str(blank.value) == "AI_ACTION_SCHEDULE_COMPARE_TARGET_INVALID"


def test_the_run_id_is_required_by_one_mode_and_refused_by_the_other_three() -> None:
    tool = _tool(_Comparisons())
    with pytest.raises(AIActionRuntimeError) as missing:
        tool.validate_payload({"mode": "run", "reflection_project_id": "P-R1"})
    assert str(missing.value) == "AI_ACTION_SCHEDULE_COMPARE_RUN_ID_REQUIRED"
    for mode in ("current", "latest", "history"):
        with pytest.raises(AIActionRuntimeError) as extra:
            tool.validate_payload({"mode": mode, "reflection_project_id": "P-R1", "run_id": "diff-1"})
        assert str(extra.value) == "AI_ACTION_SCHEDULE_COMPARE_RUN_ID_NOT_APPLICABLE", mode


def test_group_by_follows_the_engine_catalogue_and_only_the_recomputing_modes() -> None:
    tool = _tool(_Comparisons())
    assert tool.validate_payload(
        {"reflection_project_id": "P-R1", "group_by": GROUP_BY_SUBJECT_AREA}
    )["group_by"] == GROUP_BY_SUBJECT_AREA
    with pytest.raises(AIActionRuntimeError) as unknown:
        tool.validate_payload({"reflection_project_id": "P-R1", "group_by": "subject"})
    assert str(unknown.value) == "AI_ACTION_SCHEDULE_COMPARE_GROUP_BY_INVALID:subject"
    # A stored run's grouping is part of its identity: re-grouping one would answer a
    # different run than the id names.
    for mode in ("history", "run"):
        payload = {"mode": mode, "reflection_project_id": "P-R1", "group_by": GROUP_BY_ACTIVITY}
        if mode == "run":
            payload["run_id"] = "diff-1"
        with pytest.raises(AIActionRuntimeError) as not_applicable:
            tool.validate_payload(payload)
        assert str(not_applicable.value) == (
            f"AI_ACTION_SCHEDULE_COMPARE_GROUP_BY_NOT_APPLICABLE:{mode}"
        ), mode


def test_a_write_shaped_field_is_refused_by_name_and_not_silently_dropped() -> None:
    tool = _tool(_Comparisons())
    for field, code in (
        ("record", "AI_ACTION_SCHEDULE_COMPARE_WRITE_FIELD_UNSUPPORTED:record"),
        ("apply_changes", "AI_ACTION_SCHEDULE_COMPARE_WRITE_FIELD_UNSUPPORTED:apply_changes"),
        ("merge_now", "AI_ACTION_SCHEDULE_COMPARE_WRITE_FIELD_UNSUPPORTED:merge_now"),
        ("update_percent", "AI_ACTION_SCHEDULE_COMPARE_WRITE_FIELD_UNSUPPORTED:update_percent"),
        ("query", "AI_ACTION_SCHEDULE_COMPARE_PAYLOAD_INVALID:query"),
    ):
        with pytest.raises(AIActionRuntimeError) as refused:
            tool.validate_payload({"reflection_project_id": "P-R1", field: 1})
        assert str(refused.value) == code, field
    with pytest.raises(AIActionRuntimeError) as not_a_mapping:
        tool.validate_payload(["reflection_project_id"])  # type: ignore[arg-type]
    assert str(not_a_mapping.value) == "AI_ACTION_SCHEDULE_COMPARE_PAYLOAD_INVALID"


def test_a_session_is_required_before_a_proposal_exists() -> None:
    tool = _tool(_Comparisons())
    payload = tool.validate_payload({"reflection_project_id": "P-R1"})
    with pytest.raises(AIActionRuntimeError) as refused:
        tool.validate_scope(payload, _context(session_id=None))
    assert str(refused.value) == "AI_ACTION_SCHEDULE_COMPARE_SESSION_REQUIRED"


def test_a_proposal_from_another_scope_never_touches_the_service() -> None:
    service = _Comparisons()
    tool = _tool(service)
    context = _context()
    foreign = replace(_proposal(tool, context), project_id=OTHER)
    with pytest.raises(AIActionRuntimeError) as refused:
        tool.execute({"mode": "current", "reflection_project_id": "P-R1"}, foreign, "k", context)
    assert str(refused.value) == "AI_ACTION_SCHEDULE_COMPARE_SCOPE_MISMATCH"
    assert service.calls == []


# ------------------------------------------------------------- the four reads, isolated


def test_mode_current_looks_and_banks_nothing() -> None:
    service = _Comparisons(rows=(_row("A-100"), _row("A-101")))
    answer = _answer(service, {"reflection_project_id": "P-R1"}, _context())
    assert answer["status"] == "read", answer
    assert answer["mode"] == "current"
    assert service.calls == ["catalogue", "view"]
    assert answer["persisted"] is False
    assert [row["entity_id"] for row in answer["differences"]] == ["A-100", "A-101"]
    assert answer["row_count_total"] == 2
    assert answer["truncated"] is False
    assert answer["summary"] == _summary(answer["differences"])
    assert answer["run"]["run_id"] == "diff-view"
    assert answer["kind"] == "schedule_compare"
    assert answer["contract_version"] == "p6-comparisons.v1"
    assert answer["scope"] == {"tenant_id": PREVIEW_TENANT_ID, "project_id": SOURCE}
    assert answer["provenance"]["comparison_recomputed"] is True
    assert answer["provenance"]["run_recorded"] is False
    assert answer["provenance"]["writes_performed"] == 0
    assert answer["provenance"]["merge_attempted"] is False
    assert answer["provenance"]["captured_at"] == "2026-12-21T09:00:00+00:00"
    assert answer["provenance"]["services"] == {"comparisons": "_Comparisons"}


def test_the_engine_vocabulary_is_carried_rather_than_paraphrased() -> None:
    answer = _answer(_Comparisons(), {"reflection_project_id": "P-R1"}, _context())
    assert answer["vocabularies"]["statuses"] == list(HELP_STATUS_LABEL)
    assert answer["vocabularies"]["group_by_modes"] == [
        GROUP_BY_ACTIVITY,
        GROUP_BY_SUBJECT_AREA,
    ]
    assert answer["vocabularies"]["compared_domains"] == list(COMPARED_DOMAINS)
    assert answer["vocabularies"]["run_mutable"] is False
    assert answer["vocabularies"]["apply_available_here"] is False
    # What the engine does not compare is stated, so an empty cost column is not read as
    # "no cost changed".
    assert answer["coverage"]["not_compared"] == dict(NOT_COMPARED_DOMAINS)
    assert answer["coverage"]["compared_domains"] == list(COMPARED_DOMAINS)


def test_mode_latest_reopens_the_recorded_run_and_mode_run_reopens_one_row() -> None:
    service = _Comparisons()
    latest = _answer(service, {"mode": "latest", "reflection_project_id": "P-R1"}, _context())
    assert latest["mode"] == "latest"
    assert latest["persisted"] is True
    assert latest["provenance"]["run_recorded"] is True
    assert latest["provenance"]["comparison_recomputed"] is False
    assert service.calls == ["catalogue", "latest"]
    opened = _answer(
        service,
        {"mode": "run", "reflection_project_id": "P-R1", "run_id": "diff-7"},
        _context(),
    )
    assert opened["mode"] == "run"
    assert opened["run_id"] == "diff-7"
    assert service.last_run_id == "diff-7"
    assert service.calls[-2:] == ["catalogue", "open_run"]


def test_mode_history_lists_the_recorded_runs_without_payload_bodies() -> None:
    service = _Comparisons(
        runs=tuple(_run(f"diff-{index}") for index in range(6)), run_total=6
    )
    answer = _answer(service, {"mode": "history", "reflection_project_id": "P-R1"}, _context())
    assert answer["status"] == "read"
    assert answer["mode"] == "history"
    assert answer["persisted"] is True
    assert [row["run_id"] for row in answer["runs"]] == [f"diff-{i}" for i in range(6)]
    assert answer["summary"] == {"returned": 6, "total_recorded": 6, "limit": 50}
    assert answer["differences"] == []
    assert answer["run"] is None
    assert answer["provenance"]["payload_bodies_included"] is False


def test_both_row_caps_are_measured_and_stated() -> None:
    service = _Comparisons(
        rows=tuple(_row(f"A-{index}") for index in range(MAX_DIFFERENCE_ROWS + 5))
    )
    answer = _answer(service, {"reflection_project_id": "P-R1"}, _context())
    assert len(answer["differences"]) == MAX_DIFFERENCE_ROWS
    assert answer["row_count_total"] == MAX_DIFFERENCE_ROWS + 5
    assert answer["truncated"] is True
    listed = _answer(
        _Comparisons(runs=tuple(_run(f"diff-{i}") for i in range(MAX_RUN_ROWS + 3))),
        {"mode": "history", "reflection_project_id": "P-R1"},
        _context(),
    )
    assert len(listed["runs"]) == MAX_RUN_ROWS
    assert listed["truncated"] is True
    assert listed["summary"]["returned"] == MAX_RUN_ROWS


def test_a_group_by_reaches_the_engine_only_for_the_mode_that_recomputes() -> None:
    service = _Comparisons()
    _answer(
        service,
        {"reflection_project_id": "P-R1", "group_by": GROUP_BY_SUBJECT_AREA},
        _context(),
    )
    assert service.last_view_kwargs["group_by"] == GROUP_BY_SUBJECT_AREA
    plain = _Comparisons()
    _answer(plain, {"reflection_project_id": "P-R1"}, _context())
    assert "group_by" not in plain.last_view_kwargs


def test_a_source_outside_the_turn_is_refused_and_named() -> None:
    # The engine answers for whichever reflection id it is handed; the turn is bound to one
    # project, so a reflection of somebody else's project is refused with the id that proves it.
    service = _Comparisons(result=_result(reference_id="P-SOMETHING-ELSE"))
    answer = _answer(service, {"reflection_project_id": "P-R1"}, _context())
    assert answer["status"] == "refused"
    assert answer["refusal"]["category"] == "scope"
    assert answer["refusal"]["code"] == "AI_ACTION_SCHEDULE_COMPARE_SOURCE_OUTSIDE_SCOPE"
    assert answer["refusal"]["message"] == "P-SOMETHING-ELSE"
    assert answer["refusal"]["retryable"] is False


def test_a_tenant_on_the_reference_side_outside_the_turn_is_refused_too() -> None:
    service = _Comparisons(result=_result(reference_tenant="other-tenant"))
    answer = _answer(service, {"reflection_project_id": "P-R1"}, _context())
    assert answer["refusal"]["code"] == "AI_ACTION_SCHEDULE_COMPARE_SOURCE_OUTSIDE_SCOPE"


def test_a_missing_reference_side_is_a_shape_refusal_not_a_crash() -> None:
    broken = _result()
    broken["sources"].pop("reference")
    answer = _answer(_Comparisons(result=broken), {"reflection_project_id": "P-R1"}, _context())
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "AI_ACTION_SCHEDULE_COMPARE_SHAPE_UNKNOWN"


def test_an_answer_without_a_result_block_is_a_shape_refusal() -> None:
    class _NoResult(_Comparisons):
        def view(self, **kwargs: Any) -> dict[str, Any]:
            self.calls.append("view")
            return {"contract_version": "p6-comparisons.v1", "persisted": False}

    answer = _answer(_NoResult(), {"reflection_project_id": "P-R1"}, _context())
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "AI_ACTION_SCHEDULE_COMPARE_SHAPE_UNKNOWN"


@pytest.mark.parametrize(
    ("code", "category", "expected_retryable"),
    [
        ("COMPARISONS_RUN_NOT_FOUND", "state", True),
        ("COMPARISONS_IMMUTABLE", "state", False),
        ("COMPARISONS_APPLY_ELSEWHERE", "capability", False),
        ("COMPARISONS_LIMIT", "payload", False),
        ("COMPARISONS_CROSS_SCOPE", "scope", False),
        ("COMPARISONS_NOT_A_REFLECTION", "state", False),
    ],
)
def test_an_engine_refusal_becomes_a_refused_envelope_not_an_unmapped_error(
    code: str, category: str, expected_retryable: bool
) -> None:
    service = _Comparisons(raises=ComparisonsError(code, "the window said no", status=409))
    answer = _answer(
        service, {"mode": "latest", "reflection_project_id": "P-R1"}, _context()
    )
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == code
    assert answer["refusal"]["category"] == category
    # Only "nothing recorded yet" in mode=latest has a real retry: a recorded run is what
    # changes that answer. Every other refusal here stands until something else changes.
    assert answer["refusal"]["retryable"] is expected_retryable


def test_a_history_refusal_keeps_the_envelope_the_reader_already_parsed() -> None:
    service = _Comparisons(
        raises=ComparisonsError("COMPARISONS_LIMIT", "300", status=400), raises_on="history"
    )
    answer = _answer(service, {"mode": "history", "reflection_project_id": "P-R1"}, _context())
    assert answer["status"] == "refused"
    assert answer["mode"] == "history"
    assert answer["runs"] == []
    # The frame was built before the call, so a refusal is still a parseable answer.
    assert answer["contract_version"] == SCHEDULE_COMPARE_CONTRACT_VERSION
    assert "vocabularies" in answer


def test_the_gateway_contract_binds_the_read_to_the_service_read_binding() -> None:
    from construction_pm.ai_gateway import CapabilityRegistry
    from construction_pm.qoder_capability_registration import register_tools_as_capabilities

    contract = register_tools_as_capabilities(
        CapabilityRegistry(), (_tool(_Comparisons()),)
    )[0]
    assert contract.capability_id == TOOL_NAME
    assert contract.permission == "project.read"
    assert contract.side_effect == "none"
    assert contract.revision_required is False
    assert contract.approval_mode == "none"
    assert contract.service_binding == f"ai_action_runtime.read:{TOOL_NAME}"
    assert "qoder" in contract.supported_hosts


# ------------------------------------------------------- the composition the product runs


@pytest.fixture(scope="module")
def runtime(tmp_path_factory: pytest.TempPathFactory):
    os.environ["CUBI_AI_ACTIONS_ENABLED"] = "1"
    stack = open_preview_runtime(
        tmp_path_factory.mktemp("schedule-compare") / "preview.sqlite3", reset=True
    )
    try:
        yield stack
    finally:
        stack.connection.close()
        os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)


def _request(app, method: str, path: str, *, cookie: str, body: dict | None = None):
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(raw)),
        "CONTENT_TYPE": "application/json",
        "HTTP_COOKIE": f"cp_session={cookie}",
        "wsgi.input": io.BytesIO(raw),
        "wsgi.errors": io.StringIO(),
        "wsgi.url_scheme": "http",
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
    }
    captured: dict[str, object] = {}

    def start_response(status, headers, exc_info=None) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), json.loads(chunks or b"{}")


def _reflection_of(stack, session_id: str, source: str = SOURCE) -> str:
    """Create a reflection through the served route, so the read answers a real link."""

    status, created = _request(
        stack.app, "POST", f"/api/projects/{source}/scenario/reflections",
        cookie=session_id, body={},
    )
    assert status == 201, created
    return str(created["scenario"]["project_id"])


def _edit_one_reflection_activity(stack, reflection_id: str, *, duration: str) -> str:
    """One real edit on the reflection side, through the canonical repository."""

    from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
    from construction_pm.backend_p0.models import BackendScope

    activities = SQLiteActivityMasterRepository(stack.connection)
    scope = BackendScope(PREVIEW_TENANT_ID, reflection_id, 0)
    current = activities.list(scope)[0]
    activities.save(
        replace(current, duration_value=Decimal(duration)),
        expected_revision=current.record_revision,
    )
    return str(current.activity_id)


def _tool_by_name(stack) -> AIActionToolDefinition:
    by_name = {tool.tool_name: tool for tool in stack.ai_action_tools}
    assert TOOL_NAME in by_name, sorted(by_name)
    return by_name[TOOL_NAME]


def _live_context(stack, *, project_id: str = SOURCE, session_id: str) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=project_id,
        subject_id=OWNER.user_id,
        project_revision_id=str(
            stack.lifecycle_api.get_project(
                session_id, project_id, now=datetime.now(timezone.utc)
            ).revision
        ),
        roles=frozenset({"global_admin", "project_admin"}),
        session_id=session_id,
    )


def _live_answer(
    stack, payload: dict[str, Any], context: AIActionRuntimeContext
) -> dict[str, Any]:
    tool = _tool_by_name(stack)
    validated = tool.validate_payload(payload)
    tool.validate_scope(validated, context)
    return dict(tool.execute(validated, _proposal(tool, context), "key-live", context))


def _fingerprint(connection: sqlite3.Connection) -> dict[str, tuple[int, str]]:
    """Every row of the preview database, hashed. A write anywhere moves this."""

    tables = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name"
        ).fetchall()
    ]
    out: dict[str, tuple[int, str]] = {}
    for name in tables:
        rows = connection.execute(f'SELECT * FROM "{name}" ORDER BY rowid').fetchall()
        out[name] = (len(rows), hashlib.sha256(repr(rows).encode("utf-8", "replace")).hexdigest())
    return out


def test_the_preview_composition_registers_the_comparison_read(runtime) -> None:
    names = set(runtime.ai_tool_names)
    assert TOOL_NAME in names
    assert TOOL_NAME in {tool.tool_name for tool in runtime.ai_action_tools}
    assert canonical_permission_for(TOOL_NAME) == "project.read"
    # ``schedule.compare`` is the one id this slice added to preview, so the total is stated to
    # keep a silently missing family from passing as "the composition changed". The number is a
    # snapshot of the whole catalog rather than of this family, which is why it moves: ``cost.read``
    # took it to 63 and the risk register's two writes take it to 65, because one call composes the
    # whole family and ``build_risk_tools`` returned four tools where it returned two. The family's
    # destructive member took it to 66 on the same single call, and the approval-decision plane takes
    # it to 68 with exactly two ids. The three expense writes take it to 71 on that same call, because
    # ``preview/runtime.py`` mounts ``build_expense_tools`` over the preview composition's own CostAPI.
    # The figure is named rather than left to arithmetic, so it cannot move again without saying which
    # family moved it: the seven ``issue.*`` ids took it from 71 to 78, because
    # ``preview/runtime.py`` hands that family an ``IssueApiHolder`` before the register exists and
    # adopts the object its own ``/api/projects/<id>/p6/issues*`` routes serve once it is composed --
    # so the assistant and the Issues window answer from one register either way.
    # The family's own claim stays the presence assertion above, which no later family can satisfy by
    # accident.
    assert len(names) == 78, sorted(names)
    assert {"decision.read", "decision.record"} <= names, sorted(names)


def test_the_window_mount_and_the_read_are_one_object(runtime) -> None:
    """The single construction site is the unit's claim, so it is read back, not asserted in prose.

    The composition hands the runtime the one service both surfaces use; the tool answers over
    it, and the proof below is what the family's own name in ``provenance`` means.
    """

    assert isinstance(runtime.comparisons_service, ComparisonsService)
    # The difference engine and the run register the service was built on are the preview
    # runtime's own scenario objects, not a second pair over the same file.
    assert runtime.comparisons_service._differences is runtime.scenario_differences
    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    answer = _live_answer(
        runtime, {"reflection_project_id": reflection_id}, _live_context(
            runtime, session_id=session_id
        )
    )
    assert answer["provenance"]["services"] == {"comparisons": "ComparisonsService"}


def test_the_flag_off_leaves_the_comparison_read_unadvertised(tmp_path) -> None:
    os.environ.pop("CUBI_AI_ACTIONS_ENABLED", None)
    stack = open_preview_runtime(tmp_path / "off.sqlite3", reset=True)
    try:
        assert stack.ai_tool_names == ()
        assert TOOL_NAME not in {tool.tool_name for tool in stack.ai_action_tools}
        # The window itself is still mounted with the flag off: the assistant gate bounds the
        # tools, not the browser surface, and one service backs both when the tools are on.
        assert isinstance(stack.comparisons_service, ComparisonsService)
    finally:
        stack.connection.close()


def test_the_read_answers_the_rows_the_served_window_answers_for_the_same_reflection(
    runtime,
) -> None:
    """One authority, not a second derivation.

    The window and the assistant are wrapped over the same ``ComparisonsService``, so the
    columns that decide the answer -- domain, entity, status -- and the summary block are
    compared rather than paraphrased.
    """

    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    activity_id = _edit_one_reflection_activity(runtime, reflection_id, duration="4")

    status, served = _request(
        runtime.app, "GET", f"/api/projects/{reflection_id}/p6/comparisons", cookie=session_id
    )
    assert status == 200, served
    answer = _live_answer(
        runtime,
        {"reflection_project_id": reflection_id},
        _live_context(runtime, session_id=session_id),
    )
    assert answer["status"] == "read", answer
    served_rows = served["result"]["differences"]
    assert served_rows, "the served window found no difference to compare against"
    assert _row_key(answer["differences"]) == _row_key(served_rows)
    assert activity_id in [row["entity_id"] for row in answer["differences"]]
    assert answer["summary"] == served["result"]["summary"]
    assert answer["coverage"]["compared_domains"] == served["result"]["coverage"][
        "compared_domains"
    ]
    assert answer["coverage"]["not_compared"] == served["result"]["coverage"]["not_compared"]
    assert answer["reflection_project_id"] == reflection_id


def test_a_fresh_reflection_is_an_empty_difference_not_an_error(runtime) -> None:
    """The window's own rule, carried: no edit means no rows, and the read still answers."""

    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    status, served = _request(
        runtime.app, "GET", f"/api/projects/{reflection_id}/p6/comparisons", cookie=session_id
    )
    assert status == 200, served
    answer = _live_answer(
        runtime,
        {"reflection_project_id": reflection_id},
        _live_context(runtime, session_id=session_id),
    )
    assert answer["status"] == "read"
    assert answer["differences"] == served["result"]["differences"]
    assert answer["summary"] == served["result"]["summary"]
    assert answer["truncated"] is False


def test_a_comparison_read_writes_nothing_anywhere(runtime) -> None:
    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    _edit_one_reflection_activity(runtime, reflection_id, duration="6")
    context = _live_context(runtime, session_id=session_id)
    before = _fingerprint(runtime.connection)
    current = _live_answer(runtime, {"reflection_project_id": reflection_id}, context)
    grouped = _live_answer(
        runtime,
        {"reflection_project_id": reflection_id, "group_by": GROUP_BY_SUBJECT_AREA},
        context,
    )
    listed = _live_answer(runtime, {"mode": "history", "reflection_project_id": reflection_id}, context)
    after = _fingerprint(runtime.connection)

    moved = {
        name: (before.get(name), after.get(name))
        for name in set(before) | set(after)
        if before.get(name) != after.get(name)
    }
    assert not moved, f"the comparison read wrote to: {sorted(moved)}"
    # The reads themselves answered, so the equality above is not a no-op.
    assert current["status"] == "read" and current["differences"]
    assert grouped["status"] == "read"
    assert listed["status"] == "read" and listed["runs"] == []


def test_latest_before_any_record_is_the_windows_own_refusal(runtime) -> None:
    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    answer = _live_answer(
        runtime,
        {"mode": "latest", "reflection_project_id": reflection_id},
        _live_context(runtime, session_id=session_id),
    )
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "COMPARISONS_RUN_NOT_FOUND"
    assert answer["refusal"]["retryable"] is True
    assert answer["differences"] == []


def test_a_run_the_window_recorded_is_reopened_by_the_assistant(runtime) -> None:
    """The store is shared, so a record made in the browser is evidence the tool can cite.

    This is what the single construction site exists for: the tool's ``run_id`` and
    ``result_hash`` are the row the POST banked, not a recomputation that happens to agree.
    """

    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    _edit_one_reflection_activity(runtime, reflection_id, duration="8")
    status, recorded = _request(
        runtime.app, "POST", f"/api/projects/{reflection_id}/p6/comparisons",
        cookie=session_id, body={},
    )
    assert status in (200, 201), recorded
    stored = recorded["run"]
    context = _live_context(runtime, session_id=session_id)

    latest = _live_answer(
        runtime, {"mode": "latest", "reflection_project_id": reflection_id}, context
    )
    history = _live_answer(
        runtime, {"mode": "history", "reflection_project_id": reflection_id}, context
    )
    opened = _live_answer(
        runtime,
        {"mode": "run", "reflection_project_id": reflection_id, "run_id": stored["run_id"]},
        context,
    )
    assert latest["status"] == "read" and latest["persisted"] is True
    assert latest["run"]["run_id"] == stored["run_id"]
    assert latest["run"]["result_hash"] == stored["result_hash"]
    assert [row["run_id"] for row in history["runs"]] == [stored["run_id"]]
    assert history["summary"]["total_recorded"] == 1
    assert opened["status"] == "read"
    assert opened["run_id"] == stored["run_id"]
    assert opened["run"]["result_hash"] == stored["result_hash"]
    assert _row_key(opened["differences"]) == _row_key(latest["differences"])
    # The reopened run answers with the rows the browser banked, and the engine's own
    # "nothing to apply here" rule is carried as the reason a merge is not this read's job.
    assert opened["vocabularies"]["apply_available_here"] is False


def test_a_reflection_of_another_project_is_refused_by_the_scope_rule(runtime) -> None:
    """The engine authorizes the session for both sides; the turn is bound to one project."""

    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    answer = _live_answer(
        runtime,
        {"reflection_project_id": reflection_id},
        _live_context(runtime, project_id=OTHER, session_id=session_id),
    )
    assert answer["status"] == "refused"
    assert answer["refusal"]["code"] == "AI_ACTION_SCHEDULE_COMPARE_SOURCE_OUTSIDE_SCOPE"
    assert answer["refusal"]["message"] == SOURCE


def test_the_vocabularies_the_read_carries_are_the_served_ones(runtime) -> None:
    session_id = runtime.sessions.create(OWNER).session_id
    reflection_id = _reflection_of(runtime, session_id)
    status, served = _request(
        runtime.app,
        "GET",
        f"/api/projects/{reflection_id}/p6/comparisons/catalogue",
        cookie=session_id,
    )
    assert status == 200, served
    answer = _live_answer(
        runtime,
        {"reflection_project_id": reflection_id},
        _live_context(runtime, session_id=session_id),
    )
    for key in ("group_by_modes", "compared_domains", "history_limit_max", "history_limit_default"):
        assert answer["vocabularies"][key] == served[key], key
    assert answer["vocabularies"]["statuses"] == [row["value"] for row in served["statuses"]]
    assert answer["vocabularies"]["not_compared_domains"] == served["not_compared_domains"]


# --------------------------------------------------------- the catalog the assistant reads

def _shipped_catalog(runtime) -> dict:
    """Every id the booted preview publishes, which is what an engineer's sentence meets."""

    return {tool.tool_name: tool for tool in runtime.ai_action_tools}


def test_the_difference_read_is_published_on_the_booted_catalog(runtime) -> None:
    catalog = _shipped_catalog(runtime)
    assert TOOL_NAME in catalog, sorted(catalog)
    assert catalog[TOOL_NAME].action == "read"
    assert catalog[TOOL_NAME].requires_human_approval is False


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_the_shipped_catalog_routes_the_difference_grid(code: str, runtime) -> None:
    # The language tests transcribe the same ten sentences against the 20-id registry fixture.
    # They are repeated here over the catalog the product actually hands the engine — sixty-two
    # ids, with the knowledge trio, the two progress surfaces and the procurement reads in it —
    # because routing is a competition between the tools that exist, and a fixture that holds
    # fewer of them can only prove the answer is reachable, not that it wins.
    from test_intelligence_language_engine import DIFFERENCE_PAYLOAD, DIFFERENCE_SENTENCES

    resolution = resolve_request(
        DIFFERENCE_SENTENCES[code], tools=_shipped_catalog(runtime), language=code,
        today="2026-12-21",
    )
    assert resolution.status == "resolved", (code, resolution.code, resolution.reply)
    assert resolution.command.command_name == TOOL_NAME, code
    assert dict(resolution.command.payload) == DIFFERENCE_PAYLOAD


def test_the_bid_family_keeps_the_question_that_names_its_own_subject(runtime) -> None:
    # The published alias pair must not swallow the other comparison read. Measured on the
    # booted catalog, a sentence that names bids keeps its answer: the assistant asks
    # procurement.bid_compare for the one slot it needs (``rfq_id``) and never invents a
    # reflection. Eight of the ten languages are that clean.
    catalog = _shipped_catalog(runtime)
    for code, sentence in (
        ("en", "compare the bids"),
        ("fa", "مقایسه پیشنهادهای خرید"),
        ("hi", "बोली की तुलना करें"),
        ("tr", "teklifleri karşılaştır"),
        ("de", "die Angebote vergleichen"),
        ("fr", "comparer les offres"),
        ("es", "comparar las ofertas"),
        ("ru", "сравнить предложения"),
    ):
        resolution = resolve_request(sentence, tools=catalog, language=code, today="2026-12-21")
        assert resolution.code == "MISSING_PARAMETERS", (code, resolution.code, resolution.reply)
        assert "procurement.bid_compare" in resolution.reply, (code, resolution.reply)
        assert TOOL_NAME not in resolution.reply, (code, resolution.reply)


@pytest.mark.parametrize(
    "code,sentence",
    [("zh", "比较报价"), ("ar", "مقارنة العروض")],
)
def test_a_bare_compare_word_asks_which_comparison_read_it_means(
    code: str, sentence: str, runtime
) -> None:
    # The measured cost of registering a second read whose id carries the word "compare". A
    # Chinese or Arabic engineer who writes only "compare the quotes" gets a clarification
    # naming both reads, in their own language, and the assistant runs nothing until they say
    # which. This is the same exposure the registry already records for "update progress"
    # (/activity.update, /relationship.update) and for the knowledge trio, so it is pinned as
    # the honest answer it is — and it is a clarification, not a wrong read, which is what a
    # re-published comparison alias would have turned it into.
    resolution = resolve_request(
        sentence, tools=_shipped_catalog(runtime), language=code, today="2026-12-21"
    )
    assert resolution.status == "clarification", (code, resolution.status, resolution.reply)
    assert resolution.code == "AMBIGUOUS", (code, resolution.code)
    assert set(resolution.options) == {"/procurement.bid_compare", f"/{TOOL_NAME}"}, (
        code,
        resolution.options,
    )
    assert resolution.language == code, (code, resolution.language)


def test_a_baseline_comparison_question_is_not_answered_with_the_grid(runtime) -> None:
    # The other direction of the same guard: the sentence that asks how a project differs from
    # its baseline belongs to the baseline family, and the grid must not appear among the
    # candidates the assistant offers for it. Measured: five candidates, none of them this read.
    # The English "comparison grid" spelling was published on the concept first and removed;
    # this is the call that shows the removal held on the shipped catalog.
    resolution = resolve_request(
        "the comparison between the project and its baseline", tools=_shipped_catalog(runtime),
        language="en", today="2026-12-21",
    )
    assert resolution.status == "clarification", (resolution.status, resolution.reply)
    assert f"/{TOOL_NAME}" not in set(resolution.options), resolution.options


def test_a_generic_comparison_word_asks_rather_than_answering(runtime) -> None:
    # Where the shared verb does reach this read, it reaches it as a question. Both sentences
    # below are clarifications — the assistant never picks a side, so no engineer is handed the
    # grid when they meant a report, or a report when they meant the grid.
    catalog = _shipped_catalog(runtime)
    for sentence in ("show the comparison grid", "compare two revisions of the project"):
        resolution = resolve_request(sentence, tools=catalog, language="en", today="2026-12-21")
        assert resolution.status == "clarification", (sentence, resolution.status, resolution.reply)
        assert resolution.code == "AMBIGUOUS", (sentence, resolution.code)
        assert not hasattr(resolution, "command") or resolution.command is None, sentence
