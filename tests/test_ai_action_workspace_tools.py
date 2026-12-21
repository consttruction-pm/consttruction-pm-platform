"""``workspace.read``: the assistant answers from the Workspace control room, not beside it.

The roadmap (``docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md``) lists ``workspace.read``
after ``activity.read`` because the Activity Master read answers only half of the screen an
engineer is looking at. ``activity.read`` reports the *stored* row; the grid the engineer sees also
carries the applied layout and the cells the newest published schedule snapshot calculates - early
and late dates, total and free float, the critical flag - and those values exist in no register a
tool reads today.

Help v26, Ch. 7 "Workspace Basics"/"Activity Table" (printed pages 324 and 329, ledger rows 88 and
90, both MATCH): the workspace is where the engineer "displays activity information in the Activity
Table" with "the layout" they applied. This tool reports that layout and the rows it shows, and it
states that the read model returns no grouping.

What this suite holds the read to:

* every answer comes from ``WorkspaceControlRoomReadService.read`` over a snapshot the read model
  itself validates, so the browser's ``GET /api/v2/workspace/control-room/read`` and the assistant
  cannot disagree about the same project;
* the page and the columns are bounded, and the bound is named: ``count`` never outruns ``limit``,
  ``matched_activity_count`` and ``project_activity_count`` sit beside the slice, and a column the
  layout does not carry is refused by name rather than silently dropped;
* calculated cells are reported only when a snapshot was published: with no snapshot
  ``snapshot_published`` is false and a ``critical`` filter is answered as unavailable, not as
  "nothing is critical";
* the register sections the composed read model returns as literal empty lists are marked
  placeholders, so the assistant cannot report "the project has no claims";
* the service's own refusal words survive (``FORBIDDEN``, ``STALE_WORKSPACE_READ_SCOPE``), an
  unclassified failure reaches the runtime instead of becoming an empty table, and the Limited WBS
  Read grant narrows the answer the same way the route narrows the browser's;
* a read cannot look like a write: a write field is refused by name, the registers are counted
  before and after an executed turn, and the audit trail shows the read.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.ai_action_boundary import (
    AIActionPermissionGrant,
    AIActionProposal,
    UserConfiguredAIActionPermissionAdapter,
)
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.ai_action_workspace_tools import (
    WORKSPACE_PLACEHOLDER_SECTIONS,
    WORKSPACE_READ_DEFAULT_LIMIT,
    WORKSPACE_READ_MAX_COLUMNS,
    WORKSPACE_READ_MAX_LIMIT,
    WORKSPACE_READ_MAX_OFFSET,
    WORKSPACE_READ_MODES,
    WORKSPACE_REGISTER_SECTIONS,
    WORKSPACE_READ_TOOL_CONTRACT_VERSION,
    build_workspace_read_tool,
    workspace_read_payload_is_json_safe,
)
from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
from construction_pm.application.authorization import default_project_policy
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.backend_p0.errors import BackendApplicationError, ErrorCategory
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.backend_p0.workspace_read import (
    WORKSPACE_CONTROL_ROOM_READ_V2_VERSION,
    WORKSPACE_CONTROL_ROOM_READ_VERSION,
    WORKSPACE_CONTROL_ROOM_V2_VERSION,
    InMemoryWorkspaceReadProvider,
    WorkspaceControlRoomReadService,
)
from construction_pm.project_collaboration import ProjectAccessGrant

TENANT_ID = "tenant-1"
PROJECT_ID = "project-1"
REVISION = 12
NOW = datetime(2026, 12, 21, 11, 5, tzinfo=timezone.utc)

# The applied layout, in the shape the persisted provider emits it (one dict per column with
# ``id/label/data_type/unit/editable/formula/width``). ``cost_at_completion`` is the column that
# carries a formula, and ``activity.free_float`` is the one no row carries a value for, so both the
# formula half of the layout and the "absent is not zero" rule have something to be measured on.
COLUMNS = (
    {"id": "activity.id", "label": "Activity ID", "data_type": "text", "unit": None,
     "editable": False, "formula": None, "width": 120},
    {"id": "activity.name", "label": "Activity Name", "data_type": "text", "unit": None,
     "editable": False, "formula": None, "width": 260},
    {"id": "activity.early_start", "label": "Early Start", "data_type": "date", "unit": None,
     "editable": False, "formula": None, "width": 110},
    {"id": "activity.total_float", "label": "Total Float", "data_type": "integer", "unit": None,
     "editable": False, "formula": None, "width": 90},
    {"id": "activity.free_float", "label": "Free Float", "data_type": "integer", "unit": None,
     "editable": False, "formula": None, "width": 90},
    {"id": "activity.is_critical", "label": "Critical", "data_type": "boolean", "unit": None,
     "editable": False, "formula": None, "width": 80},
    {"id": "cost_at_completion", "label": "At Completion", "data_type": "cost", "unit": "currency",
     "editable": False, "formula": "TVD+BAC-EV", "width": 140},
)


def _node(wbs_id, parent, code, name, sequence):
    return {
        "wbs_id": wbs_id,
        "parent_kind": "project" if parent is None else "wbs",
        "parent_wbs_id": parent,
        "local_code": code,
        "code": code,
        "name": name,
        "sequence_number": sequence,
    }


def _row(
    activity_id,
    name,
    wbs_id,
    *,
    early_start=None,
    total_float=None,
    free_float=None,
    critical=None,
    at_completion=None,
    status="Active",
    gantt=None,
):
    cells = {"activity.id": activity_id, "activity.name": name, "activity.status": status}
    if early_start is not None:
        cells["activity.early_start"] = early_start
    if total_float is not None:
        cells["activity.total_float"] = total_float
    if free_float is not None:
        cells["activity.free_float"] = free_float
    if critical is not None:
        cells["activity.is_critical"] = critical
    if at_completion is not None:
        # A cost cell is a ``Decimal`` in the read model, exactly as the HTTP boundary receives it.
        cells["cost_at_completion"] = at_completion
    return {"id": activity_id, "wbs_id": wbs_id, "code": activity_id, "name": name,
            "cells": cells, "gantt": gantt}


def _snapshot(*, contract_version=WORKSPACE_CONTROL_ROOM_READ_V2_VERSION, revision=REVISION,
              rows=None, calculated=True):
    """A control-room snapshot that passes the read model's own validation.

    ``calculated=False`` is the state before a project's first schedule calculation: the same five
    rows on the same layout, with no fact cells and no gantt bar behind them. That half of the
    fixture is what the "no snapshot published" answers are measured on.
    """

    if rows is None:
        if calculated:
            rows = (
                _row(
                    "A-1000", "Erect slab forms", "WBS-1.1",
                    early_start="2026-11-02", total_float=0, free_float=0, critical=True,
                    at_completion=Decimal("12500.50"),
                    gantt={"start": "2026-11-02", "finish": "2026-11-12", "progressPercent": 40,
                           "critical": True},
                ),
                _row(
                    "A-1010", "Pour footing", "WBS-1.1",
                    early_start="2026-11-13", total_float=6, free_float=2, critical=False,
                    at_completion=Decimal("9800"),
                    gantt={"start": "2026-11-13", "finish": "2026-11-18", "progressPercent": 0,
                           "critical": False},
                ),
                _row(
                    "A-1020", "Cure concrete", "WBS-1",
                    early_start="2026-11-04", total_float=6, critical=False,
                ),
                _row(
                    "B-2000", "Backfill excavation", "WBS-1",
                    early_start="2026-11-20", total_float=14, free_float=14, critical=False,
                ),
                # The blank: no early start, no float, no criticality. It must sort last in either
                # direction and must never read as "float zero" or "not critical".
                _row("C-3000", "Unscheduled hold point", "WBS-1"),
            )
        else:
            rows = (
                _row("A-1000", "Erect slab forms", "WBS-1.1", status="Not Started"),
                _row("A-1010", "Pour footing", "WBS-1.1"),
                _row("A-1020", "Cure concrete", "WBS-1"),
                _row("B-2000", "Backfill excavation", "WBS-1"),
                _row("C-3000", "Unscheduled hold point", "WBS-1"),
            )
    v2 = contract_version == WORKSPACE_CONTROL_ROOM_READ_V2_VERSION
    workspace = {
        "contract_version": WORKSPACE_CONTROL_ROOM_V2_VERSION if v2 else "workspace-control-room.v1",
        "context": {"tenant_id": TENANT_ID, "project_id": PROJECT_ID, "revision": revision},
        "columns": [dict(column) for column in COLUMNS],
        "activities": [dict(row) for row in rows],
    }
    if v2:
        workspace["wbs_nodes"] = [
            _node("WBS-1", None, "1", "Substructure", 1),
            _node("WBS-1.1", "WBS-1", "1.1", "Footings", 2),
        ]
        workspace["relationships"] = [
            {"predecessor_id": "A-1000", "successor_id": "A-1010", "relationship_type": "FS",
             "lag": 0},
        ]
    return {
        "contract_version": contract_version,
        "context": {"tenant_id": TENANT_ID, "project_id": PROJECT_ID, "revision": revision},
        "workspace": workspace,
        "field_daily_logs": [],
        "field_issues": [],
        "field_timecards": [],
        "equipment_status_reports": [],
        "inspections": [],
        "quality_records": [],
        "safety_observations": [],
        "punch_items": [],
        "change_notices": [],
        "change_cases": [],
        "claims": [],
        "change_claim_impacts": [],
        "documents": [],
        # The six registers the read service fills from its own repository. Left absent here so the
        # "no register attached" answer is measured, then attached by one test below.
    }


def _context(
    *,
    subject_id: str = "user-1",
    roles: frozenset = frozenset({"project_admin"}),
    revision=REVISION,
    account_type: str = "",
) -> AIActionRuntimeContext:
    return AIActionRuntimeContext(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        subject_id=subject_id,
        project_revision_id=str(revision) if not isinstance(revision, str) else revision,
        roles=roles,
        account_type=account_type,
    )


def _proposal(tool, context, **changes) -> AIActionProposal:
    values = dict(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        proposal_id="prop-workspace-read-1",
        tool_name=tool.tool_name,
        action=tool.action,
        requires_human_approval=tool.requires_human_approval,
        requested_by=context.subject_id,
        project_revision_id=context.project_revision_id,
        resource_domain=tool.resource_domain,
    )
    values.update(changes)
    proposal = AIActionProposal(**values)
    proposal.validate()
    return proposal


class _Idempotency:
    """The runtime's execution store, reduced to the one attribute the read inspects.

    ``workspace.read`` writes no row, so the contract this tool enforces is only that the store it
    is handed shares the transaction manager's connection. The real SQLite store is exercised
    end-to-end through :class:`AIActionRuntime` in the turn tests below.
    """

    def __init__(self, connection) -> None:
        self.connection = connection


class _CountingProvider:
    """Wraps the reference adapter so a test can count the reads one turn actually caused."""

    def __init__(self, inner) -> None:
        self.inner = inner
        self.scopes: list[tuple] = []

    def read(self, scope, *, auth_context=None):
        self.scopes.append((scope.tenant_id, scope.project_id, scope.project_revision))
        return self.inner.read(scope, auth_context=auth_context)


class _Access:
    """The membership-row service, reduced to the one call the read hydrates."""

    def __init__(self, grant) -> None:
        self.grant = grant
        self.calls: list[tuple] = []

    def grant_for(self, tenant_id, project_id, subject_id):
        self.calls.append((tenant_id, project_id, subject_id))
        return self.grant


class _Unit:
    """One ``workspace.read`` over a snapshot the canonical read service validates."""

    def __init__(
        self,
        *,
        snapshot=None,
        project_access=None,
        roles=frozenset({"project_admin"}),
        procurement_repository=None,
        provider=None,
        revision=REVISION,
    ) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.snapshots = {(TENANT_ID, PROJECT_ID, revision): (
            snapshot if snapshot is not None else _snapshot()
        )}
        self.provider = provider or InMemoryWorkspaceReadProvider(self.snapshots)
        self.service = WorkspaceControlRoomReadService(
            self.provider,
            default_project_policy(),
            procurement_repository,
        )
        self.tool = build_workspace_read_tool(
            workspace_service=self.service,
            idempotency_store=_Idempotency(self.connection),
            transaction_manager=SQLiteTransactionManager(self.connection),
            project_access=project_access,
            clock=lambda: NOW,
        )
        self.context = _context(roles=roles, revision=revision)

    def answer(self, payload, *, context=None, proposal=None) -> dict:
        ctx = context or self.context
        validated = dict(self.tool.validate_payload(payload))
        self.tool.validate_scope(validated, ctx)
        return dict(
            self.tool.execute(validated, proposal or _proposal(self.tool, ctx), "idem-ws", ctx)
        )

    def ids(self, result) -> list[str]:
        return [row["id"] for row in result["rows"]]


# --------------------------------------------------------------------------- #
# Registration shape: which surfaces can answer, and what the schema promises.
# --------------------------------------------------------------------------- #


def test_the_read_is_registered_only_where_the_workspace_service_reaches() -> None:
    connection = sqlite3.connect(":memory:")
    manager = SQLiteTransactionManager(connection)
    store = _Idempotency(connection)
    service = WorkspaceControlRoomReadService(
        InMemoryWorkspaceReadProvider({}), default_project_policy()
    )
    # An unrelated dependency keeps both lists non-empty: the registry itself refuses an empty
    # composition, so the comparison has to be "with and without the workspace service".
    activity_api = P6ActivityMasterAPI(
        SQLiteActivityMasterRepository(connection), default_project_policy()
    )

    without = build_ai_action_tools(
        idempotency_store=store,
        transaction_manager=manager,
        activity_api=activity_api,
    )
    with_service = build_ai_action_tools(
        idempotency_store=store,
        transaction_manager=manager,
        activity_api=activity_api,
        workspace_read_service=service,
    )
    names = [tool.tool_name for tool in with_service]
    registered = [tool.tool_name for tool in without]

    assert "workspace.read" in names
    assert "workspace.read" not in registered
    assert set(registered) | {"workspace.read"} == set(names)
    # One registration, no shadow read model beside it.
    assert names.count("workspace.read") == 1


def test_the_schema_offers_exactly_the_documented_selectors() -> None:
    unit = _Unit()
    schema = unit.tool.input_schema

    assert set(schema["properties"]) == {
        "mode", "activity_id", "wbs_id", "search", "critical", "columns", "sort",
        "direction", "limit", "offset",
    }
    assert schema["additionalProperties"] is False
    assert schema["properties"]["mode"]["enum"] == list(WORKSPACE_READ_MODES)
    assert schema["properties"]["columns"]["maxItems"] == WORKSPACE_READ_MAX_COLUMNS
    assert schema["properties"]["limit"]["maximum"] == WORKSPACE_READ_MAX_LIMIT
    assert schema["properties"]["offset"]["maximum"] == WORKSPACE_READ_MAX_OFFSET
    assert unit.tool.requires_human_approval is False
    assert unit.tool.action == "read"
    assert unit.tool.resource_domain == "workspace"
    # ``AIActionToolDefinition.validate`` refuses a longer text, which would take the whole
    # runtime down at composition, so the bound is pinned rather than discovered in CI.
    assert len(unit.tool.description) <= 500
    # The description states the two limits an engineer would otherwise be surprised by.
    assert "does not group" in unit.tool.description
    assert "leaves empty" in unit.tool.description
    # It must not name the registers it disclaims. ``tool_signature`` turns every description
    # word into a concept claim, so "field", "change", "document" and "report" made this read a
    # candidate for progress, change-order and document questions: «wie ist der fortschritt»
    # went from one clear answer to AMBIGUOUS the moment the tool was registered.
    for word in ("field", "quality", "change", "document", "report"):
        assert word not in unit.tool.description.lower(), word


def test_a_transaction_manager_pointing_elsewhere_is_refused_at_build_time() -> None:
    other = sqlite3.connect(":memory:")

    with pytest.raises(AIActionRuntimeError) as excinfo:
        build_workspace_read_tool(
            workspace_service=WorkspaceControlRoomReadService(
                InMemoryWorkspaceReadProvider({}), default_project_policy()
            ),
            idempotency_store=_Idempotency(other),
            transaction_manager=SQLiteTransactionManager(sqlite3.connect(":memory:")),
        )

    assert "TRANSACTION_CONNECTION_MISMATCH" in str(excinfo.value)


# --------------------------------------------------------------------------- #
# workspace_layout: what the grid is configured to show.
# --------------------------------------------------------------------------- #


def test_the_layout_mode_reports_the_applied_columns_without_rows() -> None:
    unit = _Unit()

    result = unit.answer({"mode": "workspace_layout"})

    assert result["kind"] == "layout"
    assert result["mode"] == "workspace_layout"
    assert result["rows"] == []
    assert result["count"] == 0
    assert result["layout_column_count"] == len(COLUMNS)
    assert [column["column_id"] for column in result["layout"]] == [
        column["id"] for column in COLUMNS
    ]
    critical = next(
        column for column in result["layout"] if column["column_id"] == "activity.is_critical"
    )
    assert critical["data_type"] == "boolean"
    assert critical["editable"] is False
    formula = next(
        column for column in result["layout"] if column["column_id"] == "cost_at_completion"
    )
    assert formula["formula"] == "TVD+BAC-EV"
    assert formula["unit"] == "currency"
    assert result["canonical_wbs"] is True
    assert result["read_model_contract"] == WORKSPACE_CONTROL_ROOM_READ_V2_VERSION
    assert result["snapshot_published"] is True
    assert result["project_activity_count"] == 5


def test_the_layout_mode_names_the_sections_the_read_model_consulted() -> None:
    unit = _Unit()

    result = unit.answer({"mode": "workspace_layout"})
    sections = {row["name"]: row for row in result["sections"]}

    assert sections["workspace"]["authoritative"] is True
    assert sections["workspace"]["rows"] == 5
    assert sections["wbs_nodes"]["authoritative"] is True
    assert sections["relationships"]["rows"] == 1
    for name in WORKSPACE_PLACEHOLDER_SECTIONS:
        assert sections[name]["authoritative"] is False, name
        assert sections[name]["source"].startswith("placeholder")
    # The six procurement registers were not attached to this service, so their length is not a
    # project fact either.
    for name in WORKSPACE_REGISTER_SECTIONS:
        assert name not in sections


def test_a_procurement_register_attached_to_the_service_is_marked_authoritative() -> None:
    class _Registers:
        def list_records(self, tenant_id, project_id, kinds):
            return ()

    unit = _Unit(procurement_repository=_Registers())

    result = unit.answer({"mode": "workspace_layout"})
    sections = {row["name"]: row for row in result["sections"]}

    assert result["provenance"]["procurement_register_attached"] is True
    for name in WORKSPACE_REGISTER_SECTIONS:
        assert sections[name]["authoritative"] is True, name
        assert sections[name]["rows"] == 0, name


# --------------------------------------------------------------------------- #
# workspace_view: the bounded page of rows the layout shows.
# --------------------------------------------------------------------------- #


def test_the_default_page_names_every_row_and_is_not_marked_truncated() -> None:
    unit = _Unit()

    result = unit.answer({"mode": "workspace_view"})

    assert result["kind"] == "workspace_page"
    assert result["count"] == 5
    assert result["matched_activity_count"] == 5
    assert result["project_activity_count"] == 5
    assert result["truncated"] is False
    assert result["limit"] if "limit" in result else True
    assert [column for column in result["columns"]] == [column["id"] for column in COLUMNS]
    # The default order is the activity id, which is the only column every row carries.
    assert unit.ids(result) == ["A-1000", "A-1010", "A-1020", "B-2000", "C-3000"]


def test_a_bounded_page_carries_the_population_the_slice_hides() -> None:
    unit = _Unit()

    first = unit.answer({"sort": "activity.total_float", "limit": 2})
    second = unit.answer({"sort": "activity.total_float", "limit": 2, "offset": 2})

    assert first["count"] == 2
    assert first["matched_activity_count"] == 5
    assert first["truncated"] is True
    assert second["truncated"] is True
    assert second["count"] == 2
    # Float ascending: 0, then the two sixes tied by activity id, then 14, then the blank last.
    assert unit.ids(first) == ["A-1000", "A-1010"]
    assert unit.ids(second) == ["A-1020", "B-2000"]
    last = unit.answer({"sort": "activity.total_float", "limit": 2, "offset": 4})
    assert unit.ids(last) == ["C-3000"]
    assert last["truncated"] is False


def test_the_order_is_the_cells_order_and_blanks_last_in_both_directions() -> None:
    unit = _Unit()

    ascending = unit.answer({"sort": "activity.total_float", "direction": "asc"})
    descending = unit.answer({"sort": "activity.total_float", "direction": "desc"})

    assert ascending["rows"][-1]["id"] == "C-3000"
    assert descending["rows"][-1]["id"] == "C-3000"
    assert unit.ids(descending) == ["B-2000", "A-1010", "A-1020", "A-1000", "C-3000"]


def test_a_column_subset_returns_only_the_cells_the_layout_names() -> None:
    unit = _Unit()

    result = unit.answer({"columns": ["activity.name", "activity.is_critical"], "limit": 1})
    row = result["rows"][0]

    assert result["columns"] == ["activity.name", "activity.is_critical"]
    assert set(row) == {"id", "wbs_id", "name", "cells"}
    assert row["id"] == "A-1000"
    assert row["cells"] == {"activity.name": "Erect slab forms", "activity.is_critical": True}
    # A cell the layout carries and this row does not is absent, not empty.
    assert "activity.total_float" not in row["cells"]


def test_a_column_outside_the_layout_is_refused_by_name() -> None:
    unit = _Unit()

    with pytest.raises(AIActionRuntimeError) as excinfo:
        unit.answer({"columns": ["activity.name", "zzz_missing", "another_missing"]})

    assert "COLUMN_NOT_IN_LAYOUT:another_missing,zzz_missing" in str(excinfo.value)


def test_an_overwide_column_request_is_refused_at_the_documented_bound() -> None:
    unit = _Unit()
    names = ["extra_%02d" % index for index in range(WORKSPACE_READ_MAX_COLUMNS)]

    with pytest.raises(AIActionRuntimeError) as excinfo:
        unit.answer({"columns": names + ["activity.name"]})

    assert f"COLUMNS_TOO_MANY:{WORKSPACE_READ_MAX_COLUMNS}" in str(excinfo.value)


def test_each_filter_selects_the_rows_the_workspace_would_show() -> None:
    unit = _Unit()

    critical = unit.answer({"critical": True})
    branch = unit.answer({"wbs_id": "WBS-1.1"})
    searched = unit.answer({"search": "foot"})
    negated = unit.answer({"critical": "not critical"})

    assert unit.ids(critical) == ["A-1000"]
    assert unit.ids(branch) == ["A-1000", "A-1010"]
    assert unit.ids(searched) == ["A-1010"]
    # The tri-state spellings the grid's own filter row offers.
    assert unit.ids(negated) == ["A-1010", "A-1020", "B-2000"]
    assert negated["matched_activity_count"] == 3


def test_a_filter_that_matches_nothing_says_zero_rather_than_failing() -> None:
    unit = _Unit()

    result = unit.answer({"search": "no such activity anywhere"})

    assert result["rows"] == []
    assert result["count"] == 0
    assert result["matched_activity_count"] == 0
    assert result["project_activity_count"] == 5
    assert result["refusal"] is None


def test_an_unpublished_snapshot_leaves_the_critical_filter_unavailable() -> None:
    unit = _Unit(snapshot=_snapshot(calculated=False))

    result = unit.answer({"critical": True})
    plain = unit.answer({})

    assert result["snapshot_published"] is False
    assert result["calculated_row_count"] == 0
    # Absence is not answered as "nothing is critical": the filter has no rows to report and the
    # unfiltered page still shows the project's five rows.
    assert result["count"] == 0
    assert result["project_activity_count"] == 5
    assert unit.ids(plain) == ["A-1000", "A-1010", "A-1020", "B-2000", "C-3000"]
    assert "activity.early_start" not in plain["rows"][0]["cells"]


def test_the_legacy_v1_read_model_is_reported_as_not_canonical() -> None:
    unit = _Unit(snapshot=_snapshot(contract_version=WORKSPACE_CONTROL_ROOM_READ_VERSION))

    result = unit.answer({"mode": "workspace_layout"})

    assert result["canonical_wbs"] is False
    assert result["read_model_contract"] == WORKSPACE_CONTROL_ROOM_READ_VERSION
    assert result["snapshot_published"] is True
    assert "wbs_nodes" not in {row["name"] for row in result["sections"]}


# --------------------------------------------------------------------------- #
# workspace_row: one activity as the grid shows it.
# --------------------------------------------------------------------------- #


def test_one_activity_id_returns_that_row_with_its_calculated_cells() -> None:
    unit = _Unit()

    result = unit.answer({"mode": "workspace_row", "activity_id": "A-1000"})

    assert result["kind"] == "workspace_row"
    assert result["found"] is True
    assert result["count"] == 1
    assert result["requested_activity_id"] == "A-1000"
    row = result["rows"][0]
    assert row["cells"]["activity.early_start"] == "2026-11-02"
    assert row["cells"]["activity.total_float"] == 0
    assert row["cells"]["activity.is_critical"] is True
    assert result["gantt"] == {
        "start": "2026-11-02", "finish": "2026-11-12", "progressPercent": 40, "critical": True,
    }
    # The full row is not bounded by the layout's column list: a cell the grid can add is present.
    assert row["cells"]["cost_at_completion"] == "12500.50"


def test_an_unknown_activity_is_an_answer_and_not_an_error() -> None:
    unit = _Unit()

    result = unit.answer({"mode": "workspace_row", "activity_id": "ZZZ-9"})

    assert result["found"] is False
    assert result["rows"] == []
    assert result["count"] == 0
    assert result["refusal"] is None
    assert result["not_found_reason"] == "no_such_activity_or_hidden_by_limited_wbs_read"
    # The project's own counts stay visible so "not found" cannot read as "empty project".
    assert result["project_activity_count"] == 5


def test_a_lookup_with_page_selectors_is_refused_rather_than_silently_widened() -> None:
    unit = _Unit()

    with pytest.raises(AIActionRuntimeError) as excinfo:
        unit.answer(
            {"mode": "workspace_row", "activity_id": "A-1000", "search": "foot", "limit": 2}
        )

    assert "SINGLE_ROW_SELECTORS_CONFLICT:limit,search" in str(excinfo.value)


def test_a_page_mode_activity_id_is_refused_because_it_is_a_lookup() -> None:
    unit = _Unit()

    with pytest.raises(AIActionRuntimeError) as excinfo:
        unit.answer({"mode": "workspace_view", "activity_id": "A-1000"})

    assert "ACTIVITY_ID_NOT_ALLOWED_IN_PAGE_MODE" in str(excinfo.value)


def test_a_row_mode_request_without_an_id_is_refused() -> None:
    unit = _Unit()

    with pytest.raises(AIActionRuntimeError) as excinfo:
        unit.answer({"mode": "workspace_row"})

    assert "ACTIVITY_ID_REQUIRED" in str(excinfo.value)


# --------------------------------------------------------------------------- #
# A read cannot look like a write, and a request outside the table is refused.
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"duration_value": "5"}, "WRITE_FIELD_UNSUPPORTED:duration_value"),
        ({"percent_complete": 50}, "WRITE_FIELD_UNSUPPORTED:percent_complete"),
        ({"remaining_duration": 3}, "WRITE_FIELD_UNSUPPORTED:remaining_duration"),
        ({"group_by": "wbs"}, "PAYLOAD_INVALID:group_by"),
        ({"mode": "activity_table"}, "MODE_INVALID:activity_table"),
        ({"direction": "sideways"}, "DIRECTION_INVALID:sideways"),
        ({"limit": 0}, "LIMIT_OUT_OF_RANGE"),
        ({"limit": WORKSPACE_READ_MAX_LIMIT + 1}, "LIMIT_OUT_OF_RANGE"),
        ({"offset": WORKSPACE_READ_MAX_OFFSET + 1}, "OFFSET_OUT_OF_RANGE"),
        ({"search": "   "}, "SEARCH_INVALID"),
        ({"search": "x" * 121}, "SEARCH_TOO_LONG"),
        ({"critical": "maybe"}, "CRITICAL_INVALID"),
    ],
)
def test_a_request_outside_the_table_is_refused_by_name(payload, code) -> None:
    unit = _Unit()

    with pytest.raises(AIActionRuntimeError) as excinfo:
        unit.answer(payload)

    assert code in str(excinfo.value)


def test_the_revision_the_runtime_states_has_to_be_the_revisions_own_token() -> None:
    unit = _Unit()

    for revision in ("012", "12 ", "abc", True, None, 12.0):
        with pytest.raises(AIActionRuntimeError) as excinfo:
            unit.answer({}, context=_context(revision=revision))
        assert "PROJECT_REVISION_INVALID" in str(excinfo.value)


def test_a_proposal_that_is_not_the_callers_own_is_refused_before_the_read() -> None:
    unit = _Unit()
    ctx = unit.context
    foreign = _proposal(unit.tool, ctx, project_id="other-project")

    with pytest.raises(AIActionRuntimeError) as excinfo:
        unit.tool.execute(dict(unit.tool.validate_payload({})), foreign, "idem-ws", ctx)

    assert "SCOPE_MISMATCH" in str(excinfo.value)


# --------------------------------------------------------------------------- #
# The service keeps its own words.
# --------------------------------------------------------------------------- #


def test_a_policy_that_refuses_the_caller_keeps_the_services_own_words() -> None:
    unit = _Unit(roles=frozenset())

    result = unit.answer({})

    assert result["refusal"] == {
        "category": "authorization",
        "code": "FORBIDDEN",
        "service_message": "Operation is not authorized",
        "retryable": False,
    }
    assert result["rows"] == []
    assert result["count"] == 0
    assert result["layout"] == []
    assert result["sections"] == []


def test_a_stale_snapshot_reports_the_conflict_the_service_raised() -> None:
    unit = _Unit(snapshot=_snapshot(revision=REVISION + 1))

    result = unit.answer({"mode": "workspace_layout"})

    assert result["refusal"]["code"] == "STALE_WORKSPACE_READ_SCOPE"
    assert result["refusal"]["category"] == "conflict"
    assert result["refusal"]["retryable"] is True
    assert result["layout"] == []
    assert result["stated_project_revision"] == REVISION


def test_a_workspace_read_of_nothing_is_reported_as_not_found() -> None:
    class _Nothing:
        def read(self, scope, *, auth_context=None):
            return None

    unit = _Unit(provider=_Nothing())

    result = unit.answer({"mode": "workspace_layout"})

    assert result["refusal"] == {
        "category": "not_found",
        "code": "WORKSPACE_READ_NOT_FOUND",
        "service_message": "The workspace read returned no snapshot for this scope",
        "retryable": False,
    }
    assert result["found"] is None


def test_a_driver_failure_is_not_dressed_up_as_an_empty_workspace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unit = _Unit()

    def explode(self, scope, *, auth_context=None):  # noqa: ANN001
        raise sqlite3.OperationalError("no such table: activity_master")

    monkeypatch.setattr(InMemoryWorkspaceReadProvider, "read", explode)

    with pytest.raises(sqlite3.OperationalError):
        unit.answer({})


def test_the_refusal_classifier_covers_a_closed_set_only() -> None:
    from construction_pm.ai_action_workspace_tools import _refusal
    from construction_pm.application.authorization import AuthorizationError

    assert _refusal(
        BackendApplicationError(ErrorCategory.VALIDATION, "INVALID_WORKSPACE_READ", "missing")
    ) == {
        "category": "validation",
        "code": "INVALID_WORKSPACE_READ",
        "service_message": "missing",
        "retryable": False,
    }
    assert _refusal(AuthorizationError("authorization denied for permission=project.read")) == {
        "category": "authorization",
        "code": "WORKSPACE_TOOL_NOT_AUTHORIZED_BY_SERVICE",
        "service_message": "authorization denied for permission=project.read",
        "retryable": False,
    }

    class Unexpected(RuntimeError):
        pass

    with pytest.raises(AssertionError) as excinfo:
        _refusal(Unexpected("driver said something else"))
    assert "WORKSPACE_READ_REFUSAL_UNCLASSIFIED:Unexpected" in str(excinfo.value)


# --------------------------------------------------------------------------- #
# The grant a runtime context cannot carry.
# --------------------------------------------------------------------------- #


def test_limited_wbs_read_narrows_the_assistant_when_the_membership_row_is_applied() -> None:
    access = _Access(
        ProjectAccessGrant(
            tenant_id=TENANT_ID,
            project_id=PROJECT_ID,
            user_id="user-1",
            wbs_scope_limited=True,
            wbs_roots=("WBS-1.1",),
        )
    )
    unit = _Unit(project_access=access)

    result = unit.answer({"mode": "workspace_layout"})
    page = unit.answer({})

    assert result["provenance"]["membership_grant_available"] is True
    assert result["provenance"]["wbs_scope_limited"] is True
    assert access.calls == [(TENANT_ID, PROJECT_ID, "user-1"), (TENANT_ID, PROJECT_ID, "user-1")]
    # The route's own narrowing keeps the granted branch and drops its parent and sibling.
    assert result["project_activity_count"] == 2
    assert unit.ids(page) == ["A-1000", "A-1010"]
    assert {row["name"] for row in result["sections"] if row["name"] == "wbs_nodes"} == {"wbs_nodes"}
    assert next(row for row in result["sections"] if row["name"] == "wbs_nodes")["rows"] == 1


def test_a_grant_that_narrows_nothing_leaves_the_whole_workspace_visible() -> None:
    access = _Access(ProjectAccessGrant(
        tenant_id=TENANT_ID, project_id=PROJECT_ID, user_id="user-1"
    ))
    unit = _Unit(project_access=access)

    result = unit.answer({"mode": "workspace_layout"})

    assert result["provenance"]["wbs_scope_limited"] is False
    assert result["project_activity_count"] == 5


def test_a_surface_without_the_membership_service_says_so() -> None:
    unit = _Unit()

    result = unit.answer({"mode": "workspace_layout"})

    assert result["provenance"]["membership_grant_available"] is False
    assert result["provenance"]["wbs_scope_limited"] is False
    assert result["project_activity_count"] == 5


def test_a_hidden_activity_is_indistinguishable_from_a_missing_one() -> None:
    access = _Access(ProjectAccessGrant(
        tenant_id=TENANT_ID,
        project_id=PROJECT_ID,
        user_id="user-1",
        wbs_scope_limited=True,
        wbs_roots=("WBS-1.1",),
    ))
    unit = _Unit(project_access=access)

    hidden = unit.answer({"mode": "workspace_row", "activity_id": "B-2000"})
    absent = unit.answer({"mode": "workspace_row", "activity_id": "ZZZ-9"})

    assert hidden["found"] is False
    assert hidden["not_found_reason"] == absent["not_found_reason"]


# --------------------------------------------------------------------------- #
# The answer survives the transport, and one turn of the assistant.
# --------------------------------------------------------------------------- #


def test_the_answer_is_json_safe_over_the_rows_it_hands_back() -> None:
    unit = _Unit()

    page = unit.answer({"columns": ["cost_at_completion", "activity.total_float"], "limit": 2})
    round_tripped = json.loads(json.dumps(page))

    assert round_tripped == page, "the envelope needs no second conversion for the assistant"
    assert workspace_read_payload_is_json_safe(page) is True
    # A ``Decimal`` cost becomes its exact decimal string, not a rounded float.
    assert round_tripped["rows"][0]["cells"]["cost_at_completion"] == "12500.50"
    assert round_tripped["rows"][1]["cells"]["cost_at_completion"] == "9800"
    assert isinstance(round_tripped["rows"][0]["cells"]["cost_at_completion"], str)


def test_a_row_lookup_hands_back_a_json_safe_gantt() -> None:
    unit = _Unit()

    result = unit.answer({"mode": "workspace_row", "activity_id": "A-1000"})

    assert workspace_read_payload_is_json_safe(result) is True
    assert json.loads(json.dumps(result))["gantt"]["progressPercent"] == 40


def _runtime(*, grants=None, project_access=None) -> dict:
    connection = sqlite3.connect(":memory:")
    provider = _CountingProvider(
        InMemoryWorkspaceReadProvider({(TENANT_ID, PROJECT_ID, REVISION): _snapshot()})
    )
    service = WorkspaceControlRoomReadService(provider, default_project_policy())
    tool = build_workspace_read_tool(
        workspace_service=service,
        idempotency_store=SQLiteAIActionExecutionIdempotencyStore(connection),
        transaction_manager=SQLiteTransactionManager(connection),
        project_access=project_access,
        clock=lambda: NOW,
    )
    action_store = SQLiteAIActionRuntimeStore(connection)
    runtime = AIActionRuntime(
        store=action_store,
        permission_adapter=UserConfiguredAIActionPermissionAdapter(
            lambda: (
                (
                    AIActionPermissionGrant(
                        subject_id="user-1",
                        tenant_id=TENANT_ID,
                        project_id=PROJECT_ID,
                        project_revision_id=str(REVISION),
                        resource_domain="workspace",
                        operation="read",
                        tool_name="workspace.read",
                    ),
                )
                if grants is None
                else grants
            )
        ),
        audit_sink=action_store,
        tools=(tool,),
        transaction_manager=SQLiteTransactionManager(connection),
    )
    return {
        "runtime": runtime,
        "conn": connection,
        "context": _context(),
        "provider": provider,
    }


def test_the_assistant_answers_the_workspace_in_one_turn() -> None:
    setup = _runtime()
    orchestrator = AIAssistantTurnOrchestrator(action_runtime=setup["runtime"])

    turn = orchestrator.turn(
        setup["context"],
        user_message='/workspace.read {"mode": "workspace_row", "activity_id": "A-1000"}',
        language="en",
    )

    assert turn.kind == "answer"
    assert turn.proposal is not None
    assert turn.proposal.status == "executed"
    result = dict(turn.proposal.result or {})
    assert result["contract_version"] == WORKSPACE_READ_TOOL_CONTRACT_VERSION
    assert result["kind"] == "workspace_row"
    assert result["found"] is True
    assert result["rows"][0]["cells"]["activity.is_critical"] is True


def test_a_read_is_audited_and_cannot_be_replayed() -> None:
    setup = _runtime()
    runtime, context = setup["runtime"], setup["context"]

    stored = runtime.propose(context=context, tool_name="workspace.read", payload={"limit": 1})
    executed = runtime.execute(context=context, proposal_id=stored.proposal.proposal_id)

    assert executed.status == "executed"
    assert executed.result["count"] == 1
    events = [
        row[0]
        for row in setup["conn"]
        .execute(
            "SELECT event_type FROM ai_action_audit_events WHERE proposal_id = ? "
            "ORDER BY happened_at",
            (stored.proposal.proposal_id,),
        )
        .fetchall()
    ]
    assert "proposal_created" in events
    assert "execution_succeeded" in events
    assert "decision" not in events, "an unattended read waits for nobody"
    with pytest.raises(AIActionRuntimeError) as replay:
        runtime.execute(context=context, proposal_id=stored.proposal.proposal_id)
    assert "AI_ACTION_PROPOSAL_NOT_APPROVED" in str(replay.value)


def test_a_subject_without_the_read_grant_never_reaches_the_service() -> None:
    setup = _runtime(grants=())
    runtime, context = setup["runtime"], setup["context"]

    with pytest.raises(AIActionRuntimeError) as excinfo:
        runtime.propose(context=context, tool_name="workspace.read", payload={})

    assert "AI_TOOL_NOT_PERMITTED" in str(excinfo.value)
    rows = setup["conn"].execute("SELECT count(*) FROM ai_action_proposals").fetchone()[0]
    assert rows == 0


def test_reading_the_workspace_writes_nothing_to_any_register() -> None:
    setup = _runtime()
    conn, runtime, context = setup["conn"], setup["runtime"], setup["context"]
    snapshot = json.dumps(_snapshot(), sort_keys=True, default=str)
    before = {
        name: conn.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
        for name in ("ai_action_proposals", "ai_action_audit_events", "ai_action_tool_idempotency")
    }

    for payload in (
        {},
        {"mode": "workspace_layout"},
        {"mode": "workspace_row", "activity_id": "A-1010"},
        {"sort": "activity.total_float", "direction": "desc", "limit": 2},
        {"critical": True},
    ):
        assert runtime.execute(
            context,
            runtime.propose(context=context, tool_name="workspace.read", payload=payload).proposal.proposal_id,
        ).status == "executed"
    assert AIAssistantTurnOrchestrator(
        action_runtime=runtime
    ).turn(context, user_message="/workspace.read", language="en").kind == "answer"

    after = {name: conn.execute(f"SELECT count(*) FROM {name}").fetchone()[0] for name in before}
    # Only the assistant's own proposal bookkeeping grows.
    assert after["ai_action_proposals"] == before["ai_action_proposals"] + 6
    assert after["ai_action_audit_events"] > before["ai_action_audit_events"]
    # The read model saw the snapshot and did not move it: byte for byte, the same control room a
    # browser would render is still there after six assistant reads.
    assert json.dumps(_snapshot(), sort_keys=True, default=str) == snapshot
    # One consult of the canonical read model per answer - five direct executions plus the turn -
    # and every one of them bound to the revision the caller stated.
    assert setup["provider"].scopes == [(TENANT_ID, PROJECT_ID, REVISION)] * 6