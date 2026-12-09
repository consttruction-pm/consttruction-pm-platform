"""Tools > Summarize (Help G57535-02, "Rolling up data with the summary service").

The command behind Alt-T, Z and its two fly-out choices Alt-T, Z, O (Open Projects) and
Alt-T, Z, A (All Projects) — ``docs/reference/help/engineering-v26/pages.txt:2179-2181``, the
toolbar table at ``:5855-5882`` and the service semantics at ``:23396-23420``. Help says the
command "roll[s] up and save[s] resource quantity, cost, and/or custom user field information
starting at an EPS node or from a specific WBS level" and that it "saves the new summary values
to the project database, overwriting any previously calculated summary values", with Project
Details > Settings carrying "Summarize to WBS Level" and "Last Summarized On".

Two rules shape this module, and both are the reason the register rows K089/K090/K091 could not
simply be re-labelled:

* It computes; it opens no connection and invents no privilege. The route hands it rows read
  through the boundaries that already exist — ``P6WBSMasterAPI.list`` (PROJECT_READ plus the
  WBS branch visibility ``p6_wbs_master_api.py:311-325`` applies), ``P6ActivityMasterAPI.list``
  (whose DTO carries ``wbs_id`` from ``activity_wbs_assignment``,
  ``activity_master_repository.py:158-162``), the assignment service behind
  ``p6_resource_write_api.assignment_service`` — and it writes only through
  ``summarize_persistence``.
* A value that is not there stays not there. Money and units are summed as ``Decimal`` from the
  stored strings (``p6_resource_assignment_repository.py:231-232``), and a node with no costed
  assignment reports ``None`` rather than a fabricated ``0`` — the same discipline that makes
  ``scheduling/forward_pass.py:430 _wbs_summary_progress`` refuse an invented percentage.

The five Help behaviours this slice cannot honour (custom user fields, an EPS node as the start
of a cross-enterprise rollup, summary-only projects, financial-period storage, the Admin >
Preferences intervals) are published in ``SUMMARIZE_FIELDS`` with ``engine_applied: false`` so
the dialog states the gap, exactly as ``level_resources.py`` greys the five leveling priorities
the persisted slice cannot apply.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Iterable, Mapping, Sequence

from construction_pm.summarize_persistence import ProjectSummaryError

SUMMARIZE_CONTRACT = "p6-summarize.v1"
SUMMARIZE_CATALOGUE_KIND = "summarize_catalogue"
SUMMARIZE_RESULT_KIND = "summarize_run_result"

# Help's two fly-out choices (pages.txt:2180-2181). The P6 Professional database's third choice,
# "summary-only projects", is published as unavailable instead of being folded into all_projects.
SUMMARIZE_SCOPES = ("open_projects", "all_projects")

SUMMARIZE_FIELDS: tuple[dict[str, Any], ...] = (
    {"help_name": "Resource Units", "field": "units", "engine_applied": True},
    {"help_name": "Planned Cost", "field": "planned_cost", "engine_applied": True},
    {"help_name": "Actual Cost", "field": "actual_cost", "engine_applied": True},
    {"help_name": "Remaining Cost", "field": "remaining_cost", "engine_applied": True},
    {
        "help_name": "Custom User Field",
        "field": "user_data",
        "engine_applied": False,
        "reason": "no summary store for user-defined fields in this build",
    },
    {
        "help_name": "Summary-only projects",
        "field": "scope_summary_only",
        "engine_applied": False,
        "reason": "the P6 Professional database's third scope; CUBI's deployment model has no summary-only project class",
    },
    {
        "help_name": "Summarize by financial period",
        "field": "financial_periods",
        "engine_applied": False,
        "reason": "Admin > Preferences summarization periods are not stored by this build",
    },
)

_MONEY_FIELDS = ("planned_cost", "actual_cost", "remaining_cost")
_UNIT_FIELDS = ("units", "actual_units", "remaining_units")
_SUM_FIELDS = _UNIT_FIELDS + _MONEY_FIELDS

# A WBS tree deeper than this is malformed; the walk refuses instead of looping forever.
MAX_WBS_DEPTH = 200


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _decimal(value: Any) -> Decimal | None:
    """A stored numeric as Decimal, or ``None`` when the row exposes no value.

    ``P6ResourceAssignment`` writes these columns as strings, so the rollup reads the shape the
    repository stores. Unparseable is treated as absent: a summary must not inherit a guess.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).strip())
    except Exception:
        return None


def _node_index(wbs_rows: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for raw in wbs_rows:
        record = raw.get("wbs") if isinstance(raw.get("wbs"), Mapping) else raw
        wbs_id = _text(record.get("wbs_id"))
        if wbs_id is None:
            continue
        parent = (
            None
            if str(record.get("parent_kind") or "") == "project"
            else _text(record.get("parent_wbs_id"))
        )
        index[wbs_id] = {
            "wbs_id": wbs_id,
            "code": _text(record.get("code")),
            "name": _text(record.get("name")),
            "parent_wbs_id": parent,
        }
    return index


def _level_of(node: str, index: Mapping[str, Mapping[str, Any]]) -> int:
    level = 1
    current = index.get(node, {}).get("parent_wbs_id")
    guard = 0
    while current is not None:
        if current == node or guard > MAX_WBS_DEPTH:
            raise ValueError("SUMMARIZE_WBS_CYCLE")
        level += 1
        current = index.get(current, {}).get("parent_wbs_id")
        guard += 1
    return level


def _subtree(node: str, children: Mapping[str, Sequence[str]]) -> set[str]:
    seen: set[str] = set()
    stack = [node]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        if len(seen) > MAX_WBS_DEPTH * max(1, len(children)):
            raise ValueError("SUMMARIZE_WBS_CYCLE")
        seen.add(current)
        stack.extend(children.get(current, ()))
    return seen


def rollup_project(
    *,
    wbs_rows: Sequence[Mapping[str, Any]],
    activity_rows: Sequence[Mapping[str, Any]],
    assignment_rows: Sequence[Mapping[str, Any]],
    summarize_to_wbs_level: int | None = None,
    starting_wbs_id: str | None = None,
) -> list[dict[str, Any]]:
    """One row per WBS node the run writes, each rolled from everything below it.

    A node's totals are the union of its subtree — the roll of the activities under it, not the
    sum of its children's stored values — because Help's "starting at … a specific WBS level"
    describes the level the values are stored AT. ``summarize_to_wbs_level`` is the project's
    ceiling from Project Details > Settings: a node deeper than the ceiling gets no row, and the
    dialog says the ceiling is why. ``starting_wbs_id`` narrows the run to one branch, which is
    the WBS shape of the EPS-node start Help documents.
    """
    index = _node_index(wbs_rows)
    if not index:
        return []
    children: dict[str, list[str]] = {}
    for node, record in index.items():
        children.setdefault(node, []).append(node)
        parent = record["parent_wbs_id"]
        if parent is not None:
            children.setdefault(parent, []).append(node)
    for siblings in children.values():
        siblings[:] = sorted(set(siblings))

    roots: list[str]
    if starting_wbs_id is not None:
        if starting_wbs_id not in index:
            raise ValueError("SUMMARIZE_STARTING_WBS_NOT_FOUND")
        roots = [starting_wbs_id]
    else:
        # A node is a roll-up root when nothing above it is in this tree: the project itself
        # (``parent_kind == project``) or a node whose parent is an EPS element the read did not
        # return. A tree with neither has no top, which only a malformed parent chain explains.
        roots = [
            node
            for node, record in index.items()
            if record["parent_wbs_id"] is None or record["parent_wbs_id"] not in index
        ]
        if not roots:
            raise ValueError("SUMMARIZE_WBS_CYCLE")

    activities_by_wbs: dict[str, list[str]] = {}
    for activity in activity_rows:
        record = activity.get("activity") if isinstance(activity.get("activity"), Mapping) else activity
        wbs_id = _text(record.get("wbs_id"))
        activity_id = _text(record.get("activity_id"))
        if wbs_id is None or activity_id is None:
            continue
        activities_by_wbs.setdefault(wbs_id, []).append(activity_id)

    assignments_by_activity: dict[str, list[Mapping[str, Any]]] = {}
    for assignment in assignment_rows:
        record = (
            assignment.get("assignment")
            if isinstance(assignment.get("assignment"), Mapping)
            else assignment
        )
        activity_id = _text(record.get("activity_id"))
        if activity_id is None:
            continue
        assignments_by_activity.setdefault(activity_id, []).append(record)

    ceiling: int | None = None
    if summarize_to_wbs_level is not None:
        ceiling = int(summarize_to_wbs_level)
        if ceiling < 1:
            raise ValueError("SUMMARIZE_WBS_LEVEL_INVALID")

    rows: list[dict[str, Any]] = []
    written: set[str] = set()
    for root in roots:
        for node in sorted(_subtree(root, children)):
            if node in written:
                continue
            written.add(node)
            level = _level_of(node, index)
            if ceiling is not None and level > ceiling:
                continue
            totals: dict[str, Decimal | None] = {field: None for field in _SUM_FIELDS}
            currencies: set[str] = set()
            activity_count = 0
            for member in sorted(_subtree(node, children)):
                for activity_id in activities_by_wbs.get(member, ()):
                    activity_count += 1
                    for assignment in assignments_by_activity.get(activity_id, ()):
                        currency = _text(assignment.get("currency"))
                        if currency:
                            currencies.add(currency)
                        for field in _SUM_FIELDS:
                            value = _decimal(assignment.get(field))
                            if value is None:
                                continue
                            totals[field] = value if totals[field] is None else totals[field] + value
            rows.append(
                {
                    "wbs_id": node,
                    "code": index[node]["code"],
                    "name": index[node]["name"],
                    "level": level,
                    "descendant_activity_count": activity_count,
                    "currency": sorted(currencies)[0] if len(currencies) == 1 else None,
                    "currency_mixed": len(currencies) > 1,
                    **{field: totals[field] for field in _SUM_FIELDS},
                }
            )
    return rows


def summarize_project(
    *,
    tenant_id: str,
    project_id: str,
    project_name: str | None,
    store: Any,
    wbs_rows: Sequence[Mapping[str, Any]],
    activity_rows: Sequence[Mapping[str, Any]],
    assignment_rows: Sequence[Mapping[str, Any]],
    summarize_to_wbs_level: int | None,
    starting_wbs_id: str | None,
    expected_revision: int | None,
    summarized_at: datetime | str | None = None,
) -> dict[str, Any]:
    """Roll one project and save it, returning the row the dialog shows.

    ``store`` is the register (``summarize_persistence``); ``summarized_at`` is injected so the
    "Last Summarized On" the dialog reports is the run's instant, not the read's. A project the
    operator cannot read, or a register this deployment does not have, answers with a stable
    ``error`` code on its own row — the run never degrades into a silent zero.
    """
    if store is None:
        return {"project_id": project_id, "name": project_name, "error": "SUMMARIZE_STORE_UNAVAILABLE"}
    moment = summarized_at or datetime.now(timezone.utc)
    rows = rollup_project(
        wbs_rows=wbs_rows,
        activity_rows=activity_rows,
        assignment_rows=assignment_rows,
        summarize_to_wbs_level=summarize_to_wbs_level,
        starting_wbs_id=starting_wbs_id,
    )
    try:
        saved = store.replace_rows(
            tenant_id=tenant_id,
            project_id=project_id,
            rows=rows,
            summarized_at=moment,
            expected_revision=expected_revision,
            summarize_to_wbs_level=summarize_to_wbs_level,
        )
    except ProjectSummaryError as exc:
        return {"project_id": project_id, "name": project_name, "error": exc.code}
    return {
        "project_id": project_id,
        "name": project_name,
        "error": None,
        "rows_written": saved["rows_written"],
        "summarized_at": saved["summarized_at"],
        "record_revision": saved["record_revision"],
        "summarize_to_wbs_level": saved.get(
            "summarize_to_wbs_level", summarize_to_wbs_level
        ),
        "rollup": _publish(rows, saved["summarized_at"]),
    }


def _publish(rows: Sequence[Mapping[str, Any]], summarized_at: str) -> list[dict[str, Any]]:
    return [
        {
            **row,
            "units": None if row.get("units") is None else str(row["units"]),
            "actual_units": None if row.get("actual_units") is None else str(row["actual_units"]),
            "remaining_units": None if row.get("remaining_units") is None else str(row["remaining_units"]),
            "planned_cost": None if row.get("planned_cost") is None else str(row["planned_cost"]),
            "actual_cost": None if row.get("actual_cost") is None else str(row["actual_cost"]),
            "remaining_cost": None if row.get("remaining_cost") is None else str(row["remaining_cost"]),
            "summarized_at": summarized_at,
        }
        for row in rows
    ]


def summarize_request_from_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the dialog's POST body into run arguments.

    Unknown keys are refused rather than ignored: this command overwrites a register, so a typo
    in a body must fail instead of silently widening or narrowing the run.
    """
    if not isinstance(payload, Mapping):
        raise ValueError("SUMMARIZE_REQUEST_INVALID")
    allowed = {
        "contract_version",
        "scope",
        "starting_wbs_id",
        "summarize_to_wbs_level",
        "expected_revisions",
        "open_project_ids",
    }
    unknown = set(payload) - allowed
    if unknown:
        raise ValueError("SUMMARIZE_REQUEST_UNKNOWN_FIELDS")
    contract = payload.get("contract_version")
    if contract is not None and _text(contract) != SUMMARIZE_CONTRACT:
        raise ValueError("SUMMARIZE_CONTRACT_VERSION_UNSUPPORTED")
    scope = _text(payload.get("scope")) or "open_projects"
    if scope not in SUMMARIZE_SCOPES:
        raise ValueError("SUMMARIZE_SCOPE_INVALID")
    level = payload.get("summarize_to_wbs_level")
    if level is not None:
        if isinstance(level, bool) or not isinstance(level, int) or level < 1:
            raise ValueError("SUMMARIZE_WBS_LEVEL_INVALID")
    starting = payload.get("starting_wbs_id")
    if starting is not None and _text(starting) is None:
        raise ValueError("SUMMARIZE_STARTING_WBS_NOT_FOUND")
    expected = payload.get("expected_revisions") or {}
    if not isinstance(expected, Mapping):
        raise ValueError("SUMMARIZE_REQUEST_INVALID")
    open_ids = payload.get("open_project_ids") or []
    if not isinstance(open_ids, list) or any(_text(item) is None for item in open_ids):
        raise ValueError("SUMMARIZE_REQUEST_INVALID")
    return {
        "scope": scope,
        "starting_wbs_id": _text(starting),
        "summarize_to_wbs_level": level,
        "expected_revisions": {str(key): value for key, value in expected.items()},
        "open_project_ids": [item for item in (_text(value) for value in open_ids) if item],
    }


def build_summarize_catalogue(
    *,
    scope: Mapping[str, Any],
    project_state: Mapping[str, Any] | None,
    wbs_nodes: Sequence[Mapping[str, Any]],
    stored_rows: Sequence[Mapping[str, Any]],
    projects: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """What the dialog opens with: the project's settings, its WBS tree, the last roll, the scope list."""
    index = _node_index(wbs_nodes)
    nodes = []
    for node in sorted(index):
        try:
            level = _level_of(node, index)
        except ValueError:
            level = None
        nodes.append({"wbs_id": node, "code": index[node]["code"], "name": index[node]["name"], "level": level})
    state = dict(project_state or {})
    return {
        "contract_version": SUMMARIZE_CONTRACT,
        "kind": SUMMARIZE_CATALOGUE_KIND,
        "scope": dict(scope),
        "scopes": list(SUMMARIZE_SCOPES),
        "fields": list(SUMMARIZE_FIELDS),
        "project": {
            "project_id": scope.get("project_id"),
            "summarize_to_wbs_level": state.get("summarize_to_wbs_level"),
            "last_summarized_on": state.get("last_summarized_on"),
            "record_revision": state.get("record_revision"),
        },
        "wbs": nodes,
        "rollup": [dict(row) for row in stored_rows],
        "projects": [dict(project) for project in projects],
        "unsupported": [
            {"help_name": item["help_name"], "field": item["field"], "reason": item.get("reason", "")}
            for item in SUMMARIZE_FIELDS
            if not item["engine_applied"]
        ],
    }


__all__ = [
    "SUMMARIZE_CATALOGUE_KIND",
    "SUMMARIZE_CONTRACT",
    "SUMMARIZE_FIELDS",
    "SUMMARIZE_RESULT_KIND",
    "SUMMARIZE_SCOPES",
    "build_summarize_catalogue",
    "rollup_project",
    "summarize_project",
    "summarize_request_from_payload",
]
