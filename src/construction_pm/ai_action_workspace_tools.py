"""Read the project's Workspace Control Room through the canonical workspace read model.

The assistant already answers "what rows does the Activity Table hold" from the Activity
Master (``activity.read``). The Workspace read is the other half of the same screen: the
layout the engineer applied, and the *calculated* cells the grid renders from the newest
published schedule snapshot - early and late dates, total and free float, the critical flag.
Those values exist in no stored row, so no other capability can answer for them.

This module adds no second read model. It calls ``WorkspaceControlRoomReadService.read``,
the same object ``GET /api/v2/workspace/control-room/read`` serves the browser from
(``http/project_lifecycle_routes.py:2067``), and it bounds and classifies that answer.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Callable, Mapping

from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import AuthorizationContext, AuthorizationError
from .backend_p0.errors import BackendApplicationError
from .backend_p0.models import BackendScope
from .backend_p0.workspace_read import (
    WORKSPACE_CONTROL_ROOM_READ_V2_VERSION,
    WorkspaceControlRoomReadService,
)

WORKSPACE_READ_TOOL_CONTRACT_VERSION = "ai-action-workspace-read.v1"

# One screen, three questions. ``workspace_layout`` asks what the grid is configured to
# show, ``workspace_view`` asks which rows it shows, ``workspace_row`` asks what the grid
# says about one activity - including the cells only the published snapshot can supply.
WORKSPACE_READ_MODES = ("workspace_layout", "workspace_view", "workspace_row")
WORKSPACE_READ_DIRECTIONS = ("asc", "desc")
WORKSPACE_READ_DEFAULT_LIMIT = 25
WORKSPACE_READ_MAX_LIMIT = 100
WORKSPACE_READ_MAX_OFFSET = 5000
WORKSPACE_READ_SEARCH_MAX_CHARS = 120
# A layout can carry dozens of columns and a row can carry more cells than the layout
# names, so an unbounded column request would answer a table no reader can hold.
WORKSPACE_READ_MAX_COLUMNS = 12
WORKSPACE_READ_DEFAULT_SORT = "activity.id"

# The register sections the composed read model returns as literal empty lists. They are
# part of the wire contract (``workspace_read.py:356`` requires the keys) but no composed
# provider reads a register behind them, so an assistant answer that reported their length
# as a project fact would be inventing "the project has no claims" from a placeholder.
WORKSPACE_PLACEHOLDER_SECTIONS = (
    "field_daily_logs",
    "field_issues",
    "field_timecards",
    "equipment_status_reports",
    "inspections",
    "quality_records",
    "safety_observations",
    "punch_items",
    "change_notices",
    "change_cases",
    "claims",
    "change_claim_impacts",
    "documents",
)

# The service fills these itself, from the register it was composed with
# (``workspace_read.py:157``), so their length is a measured fact rather than a placeholder.
WORKSPACE_REGISTER_SECTIONS = (
    "procurement_rfqs",
    "procurement_quotes",
    "procurement_bid_comparisons",
    "purchase_orders",
    "procurement_commitments",
    "procurement_deliveries",
)

WORKSPACE_SELECTORS = frozenset(
    {
        "mode",
        "activity_id",
        "wbs_id",
        "search",
        "critical",
        "columns",
        "sort",
        "direction",
        "limit",
        "offset",
    }
)

# Fields the engineer changes in this grid belong to ``activity.update``. Naming them here
# turns "set the remaining duration to 5" into a refusal that says which tool owns it,
# instead of a silent read of an unchanged row.
WORKSPACE_READ_WRITE_FIELDS = frozenset(
    {
        "duration_value",
        "planned_finish",
        "actual_start",
        "actual_finish",
        "remaining_duration",
        "remaining_start",
        "expected_finish",
        "percent_complete",
        "suspend_date",
        "resume_date",
        "cost_account_id",
        "primary_resource_id",
        "leveling_priority",
        "status",
        "status_code",
        "name",
        "wbs_id",
        "activity_type",
        "duration_type",
        "expected_milestone",
    }
)

WORKSPACE_READ_FILTERS = ("wbs_id", "search", "critical", "columns")
WORKSPACE_READ_PAGE_KNOBS = ("sort", "direction", "limit", "offset")
WORKSPACE_READ_MODE_DEFAULTS = {"mode": "workspace_view"}
WORKSPACE_READ_PAGE_DEFAULTS = {
    "sort": WORKSPACE_READ_DEFAULT_SORT,
    "direction": "asc",
    "limit": WORKSPACE_READ_DEFAULT_LIMIT,
    "offset": 0,
}


def _refuse(code: str) -> None:
    raise AIActionRuntimeError(f"AI_ACTION_WORKSPACE_READ_{code}")


def _optional_text(value: object, *, field: str, max_chars: int | None = None) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, str):
        _refuse(f"{field}_INVALID")
    text = value.strip()
    if not text:
        _refuse(f"{field}_INVALID")
    if max_chars is not None and len(text) > max_chars:
        _refuse(f"{field}_TOO_LONG")
    return text


def _read_choice(value: object, *, field: str, allowed: tuple[str, ...], default: str) -> str:
    if value is None:
        return default
    text = _optional_text(value, field=field)
    assert text is not None
    folded = text.casefold()
    matches = [option for option in allowed if option.casefold() == folded]
    if len(matches) != 1:
        _refuse(f"{field}_INVALID:{text}")
    return matches[0]


def _tri_state(value: object, *, field: str) -> bool | None:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        folded = value.strip().casefold()
        if folded in ("true", "yes", "critical"):
            return True
        if folded in ("false", "no", "not critical", "non-critical"):
            return False
    _refuse(f"{field}_INVALID")
    raise AssertionError  # unreachable: _refuse always raises


def _read_index(
    value: object,
    *,
    field: str,
    default: int,
    maximum: int,
    minimum: int = 0,
) -> int:
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        _refuse(f"{field}_INVALID")
    try:
        number = int(str(value), 10)
    except ValueError:
        _refuse(f"{field}_INVALID")
        raise AssertionError  # unreachable
    if number < minimum or number > maximum:
        _refuse(f"{field}_OUT_OF_RANGE")
    return number


def _column_tokens(value: object) -> tuple[str, ...] | None:
    if value is None:
        return None
    items: list[object]
    if isinstance(value, str):
        items = [part.strip() for part in value.split(",")]
    elif isinstance(value, (list, tuple)):
        items = list(value)
    else:
        _refuse("COLUMNS_INVALID")
        raise AssertionError  # unreachable
    names: list[str] = []
    for item in items:
        text = _optional_text(item, field="COLUMNS", max_chars=80)
        if text is None:
            _refuse("COLUMNS_INVALID")
            raise AssertionError  # unreachable
        if text not in names:
            names.append(text)
    if not names:
        _refuse("COLUMNS_INVALID")
    if len(names) > WORKSPACE_READ_MAX_COLUMNS:
        _refuse(f"COLUMNS_TOO_MANY:{WORKSPACE_READ_MAX_COLUMNS}")
    return tuple(names)


def _normalise_read_payload(payload: Mapping[str, object]) -> dict[str, object]:
    """Validate the request into the flat, JSON-safe shape ``execute`` replays.

    Runs on both halves of a turn - ``validate_payload`` before any store opens, and
    ``execute`` over fields already normalised - so the same request answers back rather
    than being re-decided, and the proposal that reaches the audit trail carries no live
    object.
    """

    if not isinstance(payload, Mapping):
        _refuse("PAYLOAD_INVALID")
        raise AssertionError  # unreachable
    unknown = sorted(set(payload) - WORKSPACE_SELECTORS)
    if unknown:
        write_shaped = sorted(set(unknown) & WORKSPACE_READ_WRITE_FIELDS)
        if write_shaped:
            _refuse("WRITE_FIELD_UNSUPPORTED:" + ",".join(write_shaped))
        _refuse("PAYLOAD_INVALID:" + ",".join(unknown))
    mode = _read_choice(
        payload.get("mode"),
        field="MODE",
        allowed=WORKSPACE_READ_MODES,
        default=WORKSPACE_READ_MODE_DEFAULTS["mode"],
    )
    activity_id = _optional_text(payload.get("activity_id"), field="ACTIVITY_ID", max_chars=128)
    # Naming one activity states the row. The language engine hands a sentence like «the
    # workspace row of A-1000» to this validator with no mode at all, and answering it with the
    # whole page would drop the one thing the request was about. An *explicit* page or layout
    # mode with an id stays a refusal: there the caller stated a selector that has no single row.
    if activity_id is not None and payload.get("mode") in (None, ""):
        mode = "workspace_row"
    if mode == "workspace_row":
        if activity_id is None:
            _refuse("ACTIVITY_ID_REQUIRED")
        mixed = [key for key in WORKSPACE_READ_FILTERS if payload.get(key) is not None]
        mixed += [
            key
            for key in WORKSPACE_READ_PAGE_KNOBS
            if payload.get(key) is not None
            and payload.get(key) != WORKSPACE_READ_PAGE_DEFAULTS[key]
        ]
        if mixed:
            _refuse("SINGLE_ROW_SELECTORS_CONFLICT:" + ",".join(sorted(mixed)))
        return {"mode": mode, "activity_id": activity_id}
    if activity_id is not None:
        # The caller wrote a page or layout selector *and* one activity id. Those are two
        # different questions, and guessing which one was meant would answer neither.
        _refuse("ACTIVITY_ID_NOT_ALLOWED_IN_PAGE_MODE")
    return {
        "mode": mode,
        "activity_id": None,
        "wbs_id": _optional_text(payload.get("wbs_id"), field="WBS_ID", max_chars=128),
        "search": _optional_text(
            payload.get("search"), field="SEARCH", max_chars=WORKSPACE_READ_SEARCH_MAX_CHARS
        ),
        "critical": _tri_state(payload.get("critical"), field="CRITICAL"),
        "columns": _column_tokens(payload.get("columns")),
        "sort": _optional_text(payload.get("sort"), field="SORT", max_chars=80)
        or WORKSPACE_READ_DEFAULT_SORT,
        "direction": _read_choice(
            payload.get("direction"),
            field="DIRECTION",
            allowed=WORKSPACE_READ_DIRECTIONS,
            default="asc",
        ),
        "limit": _read_index(
            payload.get("limit"),
            field="LIMIT",
            default=WORKSPACE_READ_DEFAULT_LIMIT,
            maximum=WORKSPACE_READ_MAX_LIMIT,
            minimum=1,
        ),
        "offset": _read_index(
            payload.get("offset"), field="OFFSET", default=0, maximum=WORKSPACE_READ_MAX_OFFSET
        ),
    }


def _json_safe(value: object) -> object:
    """Keep the answer serialisable without re-deriving any of its numbers.

    The read model's own contract is that a ``Decimal`` becomes its exact decimal string at
    the transport boundary (``backend_p0/api.py:_json_safe``). A tool envelope is handed to
    the runtime, which JSON-encodes it for the audit row, so the same rule applies here:
    without it a percentage or a float-day count raises ``TypeError`` inside the turn.
    """

    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _layout_columns(workspace: Mapping[str, object]) -> list[dict[str, object]]:
    columns = workspace.get("columns")
    if not isinstance(columns, (list, tuple)):
        raise AssertionError("WORKSPACE_READ_COLUMNS_SHAPE_INVALID")
    out: list[dict[str, object]] = []
    for column in columns:
        if not isinstance(column, Mapping):
            raise AssertionError("WORKSPACE_READ_COLUMNS_SHAPE_INVALID")
        field_id = column.get("id")
        if not isinstance(field_id, str) or not field_id:
            raise AssertionError("WORKSPACE_READ_COLUMNS_SHAPE_INVALID")
        out.append(
            {
                "column_id": field_id,
                "label": column.get("label"),
                "data_type": column.get("data_type"),
                "unit": column.get("unit"),
                "editable": bool(column.get("editable")),
                "formula": column.get("formula"),
                "width": column.get("width"),
            }
        )
    return out


def _row_cells(row: Mapping[str, object], column_ids: tuple[str, ...] | None) -> dict[str, object]:
    cells = row.get("cells")
    if not isinstance(cells, Mapping):
        raise AssertionError("WORKSPACE_READ_ROW_CELLS_SHAPE_INVALID")
    if column_ids is None:
        return {str(key): _json_safe(value) for key, value in cells.items()}
    # A column the layout names but this row does not carry is reported as absent, not as
    # empty: the grid's own rule is that an unreturned field is unavailable rather than
    # estimated (``workspace_read_provider.py:557``).
    return {name: _json_safe(cells[name]) for name in column_ids if name in cells}


def _cell_sort_pair(row: Mapping[str, object], column_id: str) -> tuple[int, float | str]:
    cells = row.get("cells")
    if not isinstance(cells, Mapping):
        return (1, "")
    value = cells.get(column_id)
    if value is None or value == "":
        return (1, "")
    if isinstance(value, bool):
        return (0, 1.0 if value else 0.0)
    if isinstance(value, (int, Decimal)):
        try:
            return (0, float(str(value)))
        except ValueError:
            return (1, "")
    if isinstance(value, float):
        return (0, value)
    return (0, str(value).casefold())


def _ordered_rows(rows: list[dict[str, object]], *, sort: str, direction: str) -> list[dict[str, object]]:
    """Deterministic order over the cell the sort column names: blanks last, ties by activity id.

    The same shape ``activity.read`` uses (``ai_action_activity_tools.py:1177``): the id order is
    laid down first so a stable sort keeps it for ties, and a descending page reverses only the
    rows that carry a value. An empty cell means "the snapshot did not say", so it must not become
    the largest value merely because the direction flipped.
    """

    ordered = sorted(rows, key=lambda row: str(row.get("id") or ""))
    if sort == "activity.id":
        return ordered if direction == "asc" else list(reversed(ordered))
    present = [row for row in ordered if _cell_sort_pair(row, sort)[0] == 0]
    missing = [row for row in ordered if _cell_sort_pair(row, sort)[0] == 1]
    # ``reverse`` belongs on the sort, not on the result: a Python reverse sort keeps tied rows in
    # the order they arrived, so the activity-id order laid down above survives the flip. Reversing
    # the finished list would mirror the ties too, which is how two float-six activities would swap
    # between the ascending and the descending page.
    present.sort(key=lambda row: _cell_sort_pair(row, sort), reverse=direction == "desc")
    return present + missing


def _row_matches(
    row: Mapping[str, object],
    *,
    wbs_id: str | None,
    search: str | None,
    critical: bool | None,
) -> bool:
    if wbs_id is not None and str(row.get("wbs_id") or "") != wbs_id:
        return False
    if critical is not None:
        cells = row.get("cells")
        flag = cells.get("activity.is_critical") if isinstance(cells, Mapping) else None
        if not isinstance(flag, bool):
            # No published snapshot means no criticality. A filter on it cannot be answered
            # by reading the absence as ``False``.
            return False
        if flag is not critical:
            return False
    if search is not None:
        needle = search.casefold()
        haystacks = [str(row.get("id") or ""), str(row.get("name") or ""), str(row.get("code") or "")]
        if not any(needle in text.casefold() for text in haystacks):
            return False
    return True


def _refusal(exc: Exception) -> dict[str, object]:
    """Classify a service refusal by its own code, never as an empty workspace."""

    if isinstance(exc, BackendApplicationError):
        return {
            "category": str(exc.category.value),
            "code": exc.code,
            "service_message": exc.message,
            "retryable": bool(exc.retryable),
        }
    if isinstance(exc, AuthorizationError):
        return {
            "category": "authorization",
            "code": "WORKSPACE_TOOL_NOT_AUTHORIZED_BY_SERVICE",
            "service_message": str(exc),
            "retryable": False,
        }
    # Anything else is an infrastructure failure and reaches the runtime, which records the
    # real cause, rather than this tool presenting a driver error as "no rows".
    raise AssertionError(f"WORKSPACE_READ_REFUSAL_UNCLASSIFIED:{type(exc).__name__}")


def _section_inventory(snapshot: Mapping[str, object], *, procurement_served: bool) -> list[dict[str, object]]:
    """State which parts of the envelope the composed read model actually consulted."""

    sections: list[dict[str, object]] = [
        {
            "name": "workspace",
            "rows": len((snapshot.get("workspace") or {}).get("activities") or [])
            if isinstance(snapshot.get("workspace"), Mapping)
            else 0,
            "authoritative": True,
            "source": "activity master plus the newest published schedule snapshot",
        }
    ]
    if isinstance(snapshot.get("workspace"), Mapping):
        workspace = snapshot["workspace"]
        if isinstance(workspace.get("wbs_nodes"), (list, tuple)):
            sections.append(
                {
                    "name": "wbs_nodes",
                    "rows": len(workspace["wbs_nodes"]),
                    "authoritative": True,
                    "source": "canonical WBS register",
                }
            )
        if isinstance(workspace.get("relationships"), (list, tuple)):
            sections.append(
                {
                    "name": "relationships",
                    "rows": len(workspace["relationships"]),
                    "authoritative": True,
                    "source": "relationship register for this revision",
                }
            )
    for name in WORKSPACE_REGISTER_SECTIONS:
        value = snapshot.get(name)
        if not isinstance(value, (list, tuple)):
            continue
        sections.append(
            {
                "name": name,
                "rows": len(value),
                "authoritative": procurement_served,
                "source": "procurement register attached to the read service"
                if procurement_served
                else "read service composed without a procurement register",
            }
        )
    for name in WORKSPACE_PLACEHOLDER_SECTIONS:
        value = snapshot.get(name)
        if not isinstance(value, (list, tuple)):
            continue
        sections.append(
            {
                "name": name,
                "rows": len(value),
                "authoritative": False,
                "source": "placeholder in the read-model contract; no register is consulted",
            }
        )
    return sections


def build_workspace_read_tool(
    *,
    workspace_service: WorkspaceControlRoomReadService,
    idempotency_store: object,
    transaction_manager: object,
    project_access: object | None = None,
    clock: Callable[[], datetime] | None = None,
) -> AIActionToolDefinition:
    """Build a read tool over the Workspace Control Room the browser renders.

    The tool delegates to ``WorkspaceControlRoomReadService.read`` and to nothing else, so
    the ``PROJECT_READ`` check at ``workspace_read.py:137`` and the Limited-WBS narrowing the
    service applies on the way out (``workspace_read.py:152``) are the boundary the answer
    comes from. The service returns every activity in the scope with every cell it projects,
    so bounding the page and the columns is this tool's own job.

    ``project_access`` is the membership-row service. The runtime context carries roles and
    an account type but never the branch the project owner selected, and the read model
    narrows only what its ``AuthorizationContext`` says; without the hydration an assistant
    answer would cover every branch while the same account's workspace shows one. The
    envelope records which of the two the answer came from.
    """

    connection = getattr(transaction_manager, "connection", None)
    idempotency_connection = getattr(idempotency_store, "connection", None)
    # Only the runtime's own store is compared: the read model may sit on a Postgres-backed
    # repository whose connection is not a ``sqlite3.Connection`` at all, and it issues no DDL.
    if connection is not None and idempotency_connection not in (None, connection):
        raise AIActionRuntimeError("AI_ACTION_WORKSPACE_TOOL_TRANSACTION_CONNECTION_MISMATCH")
    read_clock = clock or (lambda: datetime.now(timezone.utc))
    procurement_served = getattr(workspace_service, "procurement_repository", None) is not None

    def validate_payload(payload: Mapping[str, object]) -> Mapping[str, object]:
        return _normalise_read_payload(payload)

    def validate_scope(
        payload: Mapping[str, object], context: AIActionRuntimeContext
    ) -> None:
        # Nothing to pre-check: a project with no activities is an empty workspace, which is
        # an answer, and the service refuses a revision it cannot honour on its own terms.
        return None

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        if (
            proposal.tenant_id != context.tenant_id
            or proposal.project_id != context.project_id
            or proposal.project_revision_id != context.project_revision_id
            or proposal.requested_by != context.subject_id
        ):
            raise AIActionRuntimeError("AI_ACTION_WORKSPACE_TOOL_SCOPE_MISMATCH")
        request = _normalise_read_payload(payload)
        mode = str(request["mode"])
        revision = _revision_number(context)
        scope = BackendScope(context.tenant_id, context.project_id, revision)
        auth = AuthorizationContext(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            user_id=context.subject_id,
            roles=context.roles,
            account_type=context.account_type,
        )
        grant = (
            None
            if project_access is None
            else project_access.grant_for(
                context.tenant_id, context.project_id, context.subject_id
            )
        )
        if project_access is not None:
            auth = auth.with_grant(grant)
        provenance = {
            "service": "WorkspaceControlRoomReadService",
            "service_binding": "backend_p0.workspace_read",
            "tools_contract": WORKSPACE_READ_TOOL_CONTRACT_VERSION,
            "tenant_id": auth.tenant_id,
            "project_id": auth.project_id,
            "actor_id": auth.user_id,
            "caller_project_revision_id": context.project_revision_id,
            "membership_grant_available": project_access is not None,
            "wbs_scope_limited": auth.wbs_scope_limited,
            # The read model is revision-bound: a snapshot published at another revision is
            # not what the caller said they hold, and the web route answers 409 for it.
            "revision_scoped_stores": ["workspace_control_room_read"],
            "procurement_register_attached": procurement_served,
            "idempotency_key": idempotency_key,
            "read_at": read_clock().isoformat(),
        }
        envelope_base = {
            "contract_version": WORKSPACE_READ_TOOL_CONTRACT_VERSION,
            "status": "read",
            "scope": {"tenant_id": auth.tenant_id, "project_id": auth.project_id},
            "stated_project_revision": revision,
            "mode": mode,
            "provenance": provenance,
        }
        try:
            snapshot = workspace_service.read(scope, auth_context=auth)
        except (BackendApplicationError, AuthorizationError) as exc:
            return {
                **envelope_base,
                # The key set stays the shape of an answered read: a caller that reads
                # ``layout`` or ``sections`` on a refusal sees an empty list, never a missing
                # field it has to guess a meaning for. Which one it is stays in ``refusal``.
                "kind": mode,
                "layout": [],
                "layout_column_count": 0,
                "sections": [],
                "columns": [],
                "rows": [],
                "count": 0,
                "found": False if mode == "workspace_row" else None,
                "refusal": _refusal(exc),
            }
        if snapshot is None:
            # The service distinguishes "no such workspace read" from an empty one; the
            # browser route turns the same ``None`` into 404 WORKSPACE_READ_NOT_FOUND.
            return {
                **envelope_base,
                "kind": mode,
                "layout": [],
                "layout_column_count": 0,
                "sections": [],
                "columns": [],
                "rows": [],
                "count": 0,
                "found": False if mode == "workspace_row" else None,
                "refusal": {
                    "category": "not_found",
                    "code": "WORKSPACE_READ_NOT_FOUND",
                    "service_message": "The workspace read returned no snapshot for this scope",
                    "retryable": False,
                },
            }
        workspace = snapshot.get("workspace")
        if not isinstance(workspace, Mapping):
            raise AssertionError("WORKSPACE_READ_SNAPSHOT_SHAPE_INVALID")
        columns = _layout_columns(workspace)
        column_ids = tuple(column["column_id"] for column in columns)
        rows = [row for row in workspace.get("activities") or () if isinstance(row, Mapping)]
        calculated = sum(
            1 for row in rows if isinstance(row.get("cells"), Mapping)
            and "activity.early_start" in row["cells"]
        )
        summary = {
            **envelope_base,
            "read_model_contract": snapshot.get("contract_version"),
            "canonical_wbs": WORKSPACE_CONTROL_ROOM_READ_V2_VERSION
            == snapshot.get("contract_version"),
            "layout": columns,
            "layout_column_count": len(columns),
            "snapshot_published": calculated > 0,
            "calculated_row_count": calculated,
            "project_activity_count": len(rows),
            "sections": _section_inventory(snapshot, procurement_served=procurement_served),
            "refusal": None,
        }
        if mode == "workspace_layout":
            return {**summary, "kind": "layout", "rows": [], "count": 0, "found": None}
        if mode == "workspace_row":
            activity_id = str(request["activity_id"])
            row = next((item for item in rows if str(item.get("id") or "") == activity_id), None)
            if row is None:
                return {
                    **summary,
                    "kind": "workspace_row",
                    "requested_activity_id": activity_id,
                    # The read model cannot distinguish a missing id from one on a hidden
                    # branch, and neither can this answer say otherwise.
                    "found": False,
                    "not_found_reason": "no_such_activity_or_hidden_by_limited_wbs_read",
                    "rows": [],
                    "count": 0,
                }
            return {
                **summary,
                "kind": "workspace_row",
                "requested_activity_id": activity_id,
                "found": True,
                "not_found_reason": None,
                "rows": [_json_safe(dict(row))],
                "count": 1,
                "gantt": _json_safe(row.get("gantt")),
            }
        wanted = request["columns"]
        if wanted is not None:
            unknown = sorted({name for name in wanted if name not in column_ids})
            if unknown:
                # Naming a column the applied layout does not carry is a request the answer
                # cannot satisfy; a silently dropped column would read as "that field is
                # empty for every row".
                _refuse("COLUMN_NOT_IN_LAYOUT:" + ",".join(unknown))
        show = tuple(wanted) if wanted is not None else column_ids
        filtered = [
            row
            for row in rows
            if _row_matches(
                row,
                wbs_id=request["wbs_id"],  # type: ignore[arg-type]
                search=request["search"],  # type: ignore[arg-type]
                critical=request["critical"],  # type: ignore[arg-type]
            )
        ]
        ordered = _ordered_rows(
            filtered, sort=str(request["sort"]), direction=str(request["direction"])
        )
        limit = int(str(request["limit"]))
        offset = int(str(request["offset"]))
        page = ordered[offset : offset + limit]
        return {
            **summary,
            "kind": "workspace_page",
            "columns": list(show),
            "rows": [
                {
                    "id": str(row.get("id") or ""),
                    "wbs_id": _json_safe(row.get("wbs_id")),
                    "name": _json_safe(row.get("name")),
                    "cells": _row_cells(row, show),
                }
                for row in page
            ],
            "count": len(page),
            "matched_activity_count": len(ordered),
            "truncated": offset + len(page) < len(ordered),
            "found": None,
        }

    return AIActionToolDefinition(
        tool_name="workspace.read",
        action="read",
        resource_domain="workspace",
        requires_human_approval=False,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Read the project workspace as the control room renders it: the applied activity "
            "layout, one bounded page of that layout's rows, or one activity's whole workspace "
            "row with its early and late dates, float and critical flag. "
            "Criticality comes from the published schedule snapshot, so it is unavailable when "
            "none is published. Needs the project read grant; it never writes and does not "
            "group, and it answers nothing from the registers this read model leaves empty."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "mode": {"type": "string", "enum": list(WORKSPACE_READ_MODES)},
                "activity_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "wbs_id": {"type": "string", "minLength": 1, "maxLength": 128},
                "search": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": WORKSPACE_READ_SEARCH_MAX_CHARS,
                },
                "critical": {"type": "boolean"},
                "columns": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": WORKSPACE_READ_MAX_COLUMNS,
                    "items": {"type": "string", "minLength": 1, "maxLength": 80},
                },
                "sort": {"type": "string", "minLength": 1, "maxLength": 80},
                "direction": {"type": "string", "enum": list(WORKSPACE_READ_DIRECTIONS)},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": WORKSPACE_READ_MAX_LIMIT,
                },
                "offset": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": WORKSPACE_READ_MAX_OFFSET,
                },
            },
        },
    )


def _revision_number(context: AIActionRuntimeContext) -> int:
    raw = context.project_revision_id
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        _refuse("PROJECT_REVISION_INVALID")
    text = str(raw)
    try:
        number = int(text, 10)
    except ValueError:
        _refuse("PROJECT_REVISION_INVALID")
        raise AssertionError  # unreachable
    # Canonical, not merely parseable: the scope selects a revision-bound read, so a token
    # that needs padding is not the revision the runtime says the caller holds.
    if number < 0 or str(number) != text:
        _refuse("PROJECT_REVISION_INVALID")
    return number


def workspace_read_payload_is_json_safe(envelope: Mapping[str, object]) -> bool:
    """Used by the suite: an envelope the audit trail cannot encode is a broken tool."""

    try:
        json.dumps(envelope)
    except (TypeError, ValueError):
        return False
    return True


__all__ = [
    "WORKSPACE_READ_MAX_COLUMNS",
    "WORKSPACE_READ_MODES",
    "WORKSPACE_READ_TOOL_CONTRACT_VERSION",
    "build_workspace_read_tool",
    "workspace_read_payload_is_json_safe",
]
