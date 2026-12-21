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
  ``summarize_persistence``. The time-phased half of the same read is
  ``P6ResourceReadAPI.list_assignment_periods``, and the Financial Periods dictionary comes from
  ``P6FinancialPeriodAPI.list``; neither is queried here directly.
* A value that is not there stays not there. Money and units are summed as ``Decimal`` from the
  stored strings (``p6_resource_assignment_repository.py:231-232``), and a node with no costed
  assignment reports ``None`` rather than a fabricated ``0`` — the same discipline that makes
  ``scheduling/forward_pass.py:430 _wbs_summary_progress`` refuse an invented percentage.

Three Help behaviours this slice cannot honour (custom user fields, an EPS node as the start
of a cross-enterprise rollup, summary-only projects) are published in ``SUMMARIZE_FIELDS`` with
``engine_applied: false`` so the dialog states the gap, exactly as ``level_resources.py`` greys
the five leveling priorities the persisted slice cannot apply. The two the slice used to publish
as gaps are now carried: the Admin, Preferences 'Select summarization periods' section is stored
(``p6_summarize_periods.py``, migration step 56) and ``rollup_periods`` below buckets the run's
time-phased assignment rows through it, writing the spreads into
``summarize_persistence.project_summary_periods``.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Callable, Iterable, Mapping, Sequence

from construction_pm.p6_baseline_assignment import (
    BASELINE_SOURCE_BASELINE,
    BASELINE_SOURCE_CURRENT_PROJECT,
)
from construction_pm.p6_summarize_periods import (
    SUMMARIZE_PERIOD_INCREMENTS,
    SUMMARIZE_PERIOD_LABELS,
    SUMMARIZE_PERIOD_MODE_CALENDAR,
    SUMMARIZE_PERIOD_MODE_FINANCIAL,
    SUMMARIZE_PERIOD_MODES,
    SummarizePeriods,
)
from construction_pm.summarize_persistence import ProjectSummaryError

SUMMARIZE_CONTRACT = "p6-summarize.v1"
SUMMARIZE_CATALOGUE_KIND = "summarize_catalogue"
SUMMARIZE_RESULT_KIND = "summarize_run_result"
# The receipt ch. 11 printed p. 10's manual removal answers with. It is a separate kind from the run
# result because it reports a deletion, not a roll: no scope, no per-project outcome, and a count of
# rows that went rather than rows that were written.
SUMMARIZE_REMOVAL_RESULT_KIND = "summarize_spread_removal"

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
        # Applied from this build on: the section is stored (migration step 56) and a run buckets
        # its time-phased rows through it (``rollup_periods``). Ch. 11 printed p. 10 still allows
        # the mode to be marked with no dictionary defined — "you can select the 'By financial
        # period' option but data will not be summarized by financial period" — which a run
        # reports as ``SUMMARIZE_NOTE_FINANCIAL_PERIODS_EMPTY`` rather than as a refusal.
        "engine_applied": True,
    },
)

# Stable notes a run reports beside its counts, so the dialog can state what the stored section
# did rather than leaving the reader to infer it from a zero.
SUMMARIZE_NOTE_BOTH_MODES_CLEARED = "both-summarization-period-options-cleared"
SUMMARIZE_NOTE_FINANCIAL_PERIODS_EMPTY = "financial-periods-not-defined"
SUMMARIZE_NOTE_FINANCIAL_PERIODS_UNCOVERED = "financial-periods-out-of-range"
SUMMARIZE_NOTE_NO_TIMEPHASED_ROWS = "no-timephased-assignment-rows"
# The baseline half of the same procedure (ch. 11 printed p. 11 of 31, register p. 434). A run whose
# project has no Project Baseline assigned has no baseline side to report, and a run whose assigned
# baseline holds no activity rows would otherwise read as a zero budget rather than an empty register.
SUMMARIZE_NOTE_PROJECT_BASELINE_UNASSIGNED = "project-baseline-not-assigned"
SUMMARIZE_NOTE_BASELINE_HAS_NO_ACTIVITY_ROWS = "assigned-baseline-has-no-activity-rows"

# ``summarize_project`` distinguishes a caller that read the Project Baseline field and found it
# empty from a caller that never read it, so the register the second kind writes cannot silently
# drop the baseline rows the first kind stored. Defaults to this sentinel rather than ``None``.
_BASELINE_SOURCE_UNREAD: Any = object()

# The metrics a spread row can hold, in the order the Resource Usage Spreadsheet prints them.
SPREAD_METRICS = ("units", "cost", "remaining_units", "remaining_cost")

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


def _children_map(index: Mapping[str, Mapping[str, Any]]) -> dict[str, list[str]]:
    """Every node mapped to itself plus its children, sorted and de-duplicated.

    The roll walk and the spread walk both need it, and they must agree on what "everything below
    this node" means, so it is built in one place.
    """

    children: dict[str, list[str]] = {}
    for node, record in index.items():
        children.setdefault(node, []).append(node)
        parent = record["parent_wbs_id"]
        if parent is not None:
            children.setdefault(parent, []).append(node)
    for siblings in children.values():
        siblings[:] = sorted(set(siblings))
    return children


def _rollup_roots(
    index: Mapping[str, Mapping[str, Any]], starting_wbs_id: str | None
) -> list[str]:
    """The nodes a run starts from, shared so both halves of a run walk the same tree.

    A node is a root when nothing above it is in this tree: the project itself, or a node whose
    parent is an EPS element the read did not return. A tree with neither has no top, which only a
    malformed parent chain explains.
    """
    if starting_wbs_id is not None:
        if starting_wbs_id not in index:
            raise ValueError("SUMMARIZE_STARTING_WBS_NOT_FOUND")
        return [starting_wbs_id]
    roots = [
        node
        for node, record in index.items()
        if record["parent_wbs_id"] is None or record["parent_wbs_id"] not in index
    ]
    if not roots:
        raise ValueError("SUMMARIZE_WBS_CYCLE")
    return roots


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
    children = _children_map(index)
    roots = _rollup_roots(index, starting_wbs_id)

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


def _date(value: Any) -> date | None:
    """A stored calendar date as ``date``, or ``None`` when the row states none.

    ``P6BaselineActivity.planned_start`` is a ``date`` on the way out of either repository, while a
    read that came through JSON carries ISO text. A row whose dates cannot be parsed is rolled with
    an absent date rather than a guessed one; the min/max walk below skips absent values, so a mixed
    register reports the range it can prove.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _record_of(row: Any, wrapper: str | None = None) -> Mapping[str, Any]:
    """The field bag inside a row, whether the caller passed the record or a service wrapper.

    The activity and assignment reads nest their payload (``{"activity": {...}}``), and a baseline
    read hands over a ``P6BaselineActivity`` dataclass. A dataclass is flattened to its fields so one
    reader below works for a snapshot row and for the live project's ``as_baseline_row()`` output.
    """
    if isinstance(row, Mapping):
        nested = row.get(wrapper) if wrapper else None
        return nested if isinstance(nested, Mapping) else row
    fields = getattr(row, "__dataclass_fields__", None)
    if fields:
        return {name: getattr(row, name) for name in fields}
    raise TypeError("SUMMARIZE_ROW_SHAPE_UNSUPPORTED")


def rollup_baseline(
    *,
    wbs_rows: Sequence[Mapping[str, Any]],
    baseline_rows: Sequence[Mapping[str, Any]],
    summarize_to_wbs_level: int | None = None,
    starting_wbs_id: str | None = None,
) -> list[dict[str, Any]]:
    """One baseline row per WBS node, rolled from the same subtree ``rollup_project`` uses.

    Ch. 11 printed p. 11 of 31 (register p. 434) makes the Project Baseline field an input to this
    command: "In the Project Baseline field, select the baseline you want to use to summarize
    baseline project data. If you want to use the current project to summarize baseline project
    data, select the current project." So the baseline half is rolled by the same tree walk as the
    current half — same ceiling, same starting node — which is what lets the two be read side by
    side. The field names follow the baseline activity register (``p6_baseline_activity``): planned
    start and finish, budgeted cost and currency.

    The source of ``baseline_rows`` is the caller's business, not this function's: a snapshot read
    and the live project's ``as_baseline_row()`` output are the same shape by construction, which is
    why a current-project source needs no second rollup and cannot quietly disagree with the
    snapshot one about what a node's budget is.
    """
    index = _node_index(wbs_rows)
    if not index:
        return []
    children = _children_map(index)
    roots = _rollup_roots(index, starting_wbs_id)

    activities_by_wbs: dict[str, list[Mapping[str, Any]]] = {}
    for raw in baseline_rows:
        record = _record_of(raw, "baseline_activity")
        wbs_id = _text(record.get("wbs_id"))
        activity_id = _text(record.get("activity_id"))
        if wbs_id is None or activity_id is None:
            continue
        activities_by_wbs.setdefault(wbs_id, []).append(record)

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
            planned_start: date | None = None
            planned_finish: date | None = None
            budgeted_cost: Decimal | None = None
            currencies: set[str] = set()
            activity_count = 0
            for member in sorted(_subtree(node, children)):
                for record in activities_by_wbs.get(member, ()):
                    activity_count += 1
                    start = _date(record.get("planned_start"))
                    if start is not None and (planned_start is None or start < planned_start):
                        planned_start = start
                    finish = _date(record.get("planned_finish"))
                    if finish is not None and (planned_finish is None or finish > planned_finish):
                        planned_finish = finish
                    cost = _decimal(record.get("budgeted_cost"))
                    if cost is not None:
                        budgeted_cost = cost if budgeted_cost is None else budgeted_cost + cost
                    currency = _text(record.get("currency"))
                    if currency:
                        currencies.add(currency)
            rows.append(
                {
                    "wbs_id": node,
                    "code": index[node]["code"],
                    "name": index[node]["name"],
                    "level": level,
                    "baseline_activity_count": activity_count,
                    "baseline_planned_start": planned_start,
                    "baseline_planned_finish": planned_finish,
                    "baseline_budgeted_cost": budgeted_cost,
                    "currency": sorted(currencies)[0] if len(currencies) == 1 else None,
                    "currency_mixed": len(currencies) > 1,
                }
            )
    return rows


def _bucket_day(value: Any) -> date | None:
    """The day a time-phased bucket belongs to, or ``None`` when the row states none.

    ``P6ResourceAssignmentPeriodValue.period_start`` is ISO text; a reference import can carry a
    timestamp, and either form resolves to the day whose bucket the section defines. A value that
    is not a date at all is treated as absent: a spread must not inherit a guessed bucket, the same
    discipline ``_decimal`` applies to an unparseable amount.
    """

    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def _calendar_bucket(
    periods: SummarizePeriods,
    day: date,
    *,
    level: str,
    week_bucket_start: Callable[[date], date] | None,
) -> tuple[str, str, str, str] | None:
    """``(interval, period_key, period_start, period_end)`` for the section's calendar field."""

    interval = periods.interval_for(SUMMARIZE_PERIOD_MODE_CALENDAR, level)
    if interval is None:
        return None
    start = periods.calendar_bucket_start(
        day, interval=interval, week_bucket_start=week_bucket_start
    )
    end = periods.calendar_bucket_end(
        day, interval=interval, week_bucket_start=week_bucket_start
    )
    return (interval, start.isoformat(), start.isoformat(), end.isoformat())


def _financial_bucket(
    periods: SummarizePeriods, day: date, dictionary: Sequence[Any]
) -> tuple[str, str, str, str] | None:
    """The dictionary period covering ``day``, keyed by its own ``period_id``.

    ``None`` means the date falls outside every defined period, which ch. 11 printed p. 9's tip
    anticipates ("financial periods defined for that calendar should begin on or before that
    date"): the run stores nothing for that bucket rather than widening a dictionary row.
    """

    hit = periods.financial_bucket(day, dictionary)
    if hit is None:
        return None
    period_id, start, end = hit
    return (None, period_id, start, end)


def _currency_map(assignment_rows: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    """assignment_id -> the currency its own row stores, for the spread buckets.

    The same field ``rollup_project`` reads at the node level (ch. 14's Currency column); a period
    row carries no currency of its own, so the bucket inherits its assignment's and a bucket fed by
    two currencies reports none rather than a guess.
    """

    out: dict[str, str] = {}
    for row in assignment_rows:
        record = (
            row.get("assignment") if isinstance(row.get("assignment"), Mapping) else row
        )
        assignment_id = _text(record.get("assignment_id"))
        currency = _text(record.get("currency"))
        if assignment_id and currency:
            out[assignment_id] = currency
    return out


def rollup_periods(
    *,
    wbs_rows: Sequence[Mapping[str, Any]],
    activity_rows: Sequence[Mapping[str, Any]],
    rolled_rows: Sequence[Mapping[str, Any]],
    period_rows: Sequence[Mapping[str, Any]],
    summarize_periods: SummarizePeriods | None = None,
    financial_periods: Sequence[Any] = (),
    week_bucket_start: Callable[[date], date] | None = None,
    assignment_rows: Sequence[Mapping[str, Any]] = (),
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Bucket the run's time-phased rows into the spreads the stored section asks for.

    Ch. 11 printed p. 9 of 31 states what is stored: "global summarization options for storing
    resource spreads at the activity and resource levels", where the WBS Level field's interval
    is "for storing summarized activity data" and the Resource/Role Assignment Level field's is
    "for storing summarized resource data". So a bucket is credited twice over in the calendar
    mode — once to each of the two fields' widths — and the activity subject is the WBS node the
    rollup wrote, since the data being stored is the summarized kind. In the financial mode both
    subject kinds land in the dictionary's own period (ch. 14 printed p. 108: "financial period
    intervals that correspond to the range of financial periods defined in the Financial Periods
    dictionary").

    Returns the rows ``summarize_persistence.replace_periods`` stores, plus the report the run
    publishes: which modes the section marked, which actually landed, and the notes a dialog needs
    to state an applied-but-empty mode instead of a silent zero.
    """

    periods = summarize_periods or SummarizePeriods.defaults()
    selected = list(periods.modes())
    dictionary = list(financial_periods or ())
    report: dict[str, Any] = {
        "modes_selected": selected,
        "modes_applied": [],
        "notes": [],
        "rows": 0,
        "skipped_rows": 0,
        "unattributed_rows": 0,
        "uncovered_days": 0,
        "financial_periods": len(dictionary),
    }
    if not selected:
        # Both checkboxes cleared. Page 10 describes arriving there by clearing a marked box, so
        # the run writes nothing and the register leaves the existing spreads alone.
        report["notes"].append(SUMMARIZE_NOTE_BOTH_MODES_CLEARED)
        return [], report
    # Page 10's third note is the rule for a marked box and an empty dictionary: the option is
    # selectable "but data will not be summarized by financial period". The mode is therefore
    # dropped from what the run overwrites, so an earlier dictionary's spreads survive untouched.
    modes_written = [
        mode
        for mode in selected
        if not (mode == SUMMARIZE_PERIOD_MODE_FINANCIAL and not dictionary)
    ]
    if SUMMARIZE_PERIOD_MODE_FINANCIAL in selected and not dictionary:
        report["notes"].append(SUMMARIZE_NOTE_FINANCIAL_PERIODS_EMPTY)

    index = _node_index(wbs_rows)
    children = _children_map(index)
    # Only the nodes this run actually wrote get a spread: a node the ceiling dropped, or the
    # branch a starting WBS narrowed away, keeps whatever it stored before.
    rolled = [_text(row.get("wbs_id")) for row in rolled_rows]
    owners: dict[str, list[str]] = {}
    for node in rolled:
        if node is None:
            continue
        for member in _subtree(node, children):
            owners.setdefault(member, []).append(node)

    activity_wbs: dict[str, str] = {}
    for activity in activity_rows:
        record = (
            activity.get("activity")
            if isinstance(activity.get("activity"), Mapping)
            else activity
        )
        activity_id = _text(record.get("activity_id"))
        wbs_id = _text(record.get("wbs_id"))
        if activity_id is not None and wbs_id is not None:
            activity_wbs[activity_id] = wbs_id

    currency_of = _currency_map(assignment_rows)

    buckets: dict[tuple, dict[str, Any]] = {}

    def add(
        mode: str,
        subject_kind: str,
        subject_id: str,
        bucket: tuple[str, str, str, str],
        metric: str,
        value: Decimal,
        currency: str | None,
    ) -> None:
        key = (mode, subject_kind, subject_id, bucket[1], metric)
        entry = buckets.get(key)
        if entry is None:
            entry = buckets[key] = {
                "interval": bucket[0],
                "start": bucket[2],
                "end": bucket[3],
                "total": None,
                "currencies": set(),
            }
        entry["total"] = value if entry["total"] is None else entry["total"] + value
        if currency:
            entry["currencies"].add(currency)

    for row in period_rows:
        record = row.get("period") if isinstance(row.get("period"), Mapping) else row
        day = _bucket_day(record.get("period_start"))
        if day is None:
            report["skipped_rows"] += 1
            continue
        activity_id = _text(record.get("activity_id"))
        wbs_id = activity_wbs.get(activity_id or "")
        node_targets = owners.get(wbs_id or "", ()) if wbs_id else ()
        resource_id = _text(record.get("resource_id"))
        if not node_targets and resource_id is None:
            # Nothing this run can name: the bucket's activity is outside the visible tree and the
            # row carries no resource to file under. Counted, never guessed onto a subject.
            report["unattributed_rows"] += 1
            continue
        currency = currency_of.get(_text(record.get("assignment_id")) or "")
        values = {metric: _decimal(record.get(metric)) for metric in SPREAD_METRICS}
        if all(value is None for value in values.values()):
            report["skipped_rows"] += 1
            continue
        if SUMMARIZE_PERIOD_MODE_CALENDAR in modes_written:
            for node in node_targets:
                bucket = _calendar_bucket(
                    periods, day, level="activity", week_bucket_start=week_bucket_start
                )
                if bucket is None:
                    continue
                for metric, value in values.items():
                    if value is not None:
                        add(
                            SUMMARIZE_PERIOD_MODE_CALENDAR,
                            "wbs",
                            node,
                            bucket,
                            metric,
                            value,
                            currency,
                        )
            if resource_id is not None:
                bucket = _calendar_bucket(
                    periods, day, level="resource", week_bucket_start=week_bucket_start
                )
                if bucket is not None:
                    for metric, value in values.items():
                        if value is not None:
                            add(
                                SUMMARIZE_PERIOD_MODE_CALENDAR,
                                "resource",
                                resource_id,
                                bucket,
                                metric,
                                value,
                                currency,
                            )
        if SUMMARIZE_PERIOD_MODE_FINANCIAL in modes_written:
            bucket = _financial_bucket(periods, day, dictionary)
            if bucket is None:
                report["uncovered_days"] += 1
            else:
                for node in node_targets:
                    for metric, value in values.items():
                        if value is not None:
                            add(
                                SUMMARIZE_PERIOD_MODE_FINANCIAL,
                                "wbs",
                                node,
                                bucket,
                                metric,
                                value,
                                currency,
                            )
                if resource_id is not None:
                    for metric, value in values.items():
                        if value is not None:
                            add(
                                SUMMARIZE_PERIOD_MODE_FINANCIAL,
                                "resource",
                                resource_id,
                                bucket,
                                metric,
                                value,
                                currency,
                            )

    rows = [
        {
            "mode": mode,
            "subject_kind": subject_kind,
            "subject_id": subject_id,
            "period_key": period_key,
            "interval": entry["interval"],
            "period_start": entry["start"],
            "period_end": entry["end"],
            "metric": metric,
            "value": None if entry["total"] is None else str(entry["total"]),
            "currency": (
                sorted(entry["currencies"])[0] if len(entry["currencies"]) == 1 else None
            ),
        }
        for (mode, subject_kind, subject_id, period_key, metric), entry in buckets.items()
    ]
    rows.sort(
        key=lambda row: (
            row["mode"],
            row["subject_kind"],
            row["subject_id"],
            row["period_start"],
            row["period_key"],
            row["metric"],
        )
    )
    report["rows"] = len(rows)
    report["modes_applied"] = sorted({row["mode"] for row in rows})
    if not period_rows:
        report["notes"].append(SUMMARIZE_NOTE_NO_TIMEPHASED_ROWS)
    elif report["uncovered_days"] and SUMMARIZE_PERIOD_MODE_FINANCIAL in selected:
        report["notes"].append(SUMMARIZE_NOTE_FINANCIAL_PERIODS_UNCOVERED)
    return rows, report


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
    period_rows: Sequence[Mapping[str, Any]] = (),
    summarize_periods: SummarizePeriods | None = None,
    financial_periods: Sequence[Any] = (),
    week_bucket_start: Callable[[date], date] | None = None,
    baseline_source: Any = _BASELINE_SOURCE_UNREAD,
    baseline_rows: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Roll one project and save it, returning the row the dialog shows.

    ``store`` is the register (``summarize_persistence``); ``summarized_at`` is injected so the
    "Last Summarized On" the dialog reports is the run's instant, not the read's. A project the
    operator cannot read, or a register this deployment does not have, answers with a stable
    ``error`` code on its own row — the run never degrades into a silent zero.

    ``summarize_periods`` is the stored 'Select summarization periods' section. When the caller
    supplies it, the same click also writes the spreads it describes, in the same store call, so
    one run bumps the register's revision once (ch. 11 printed p. 9: the command "saves the new
    summary values to the project database, overwriting any previously calculated summary
    values"). When the caller supplies nothing the rollup alone is written and the spread
    register keeps what it held, so a surface wired without the section cannot silently wipe the
    spreads another surface stored.

    The register is told to overwrite only the modes this run produced rows for, not every mode
    the section marks. Ch. 11 printed p. 10 states the rule for one such mode and CUBI applies it
    to all of them: "If you summarize projects with the 'By calendar' option selected, then clear
    the checkbox and summarize projects again, the previously existing summary activity and
    resource spreads are not removed; you must remove them manually", and "If no financial period
    calendars are defined, you can select the 'By financial period' option but data will not be
    summarized by financial period". A mode that stores nothing therefore stores nothing; it does
    not delete, because the printed page hands removal to the operator rather than to the run.

    ``baseline_source``/``baseline_rows`` are the same click's baseline half — the Project Baseline
    field of Tools > Summarize (ch. 11 printed p. 11 of 31, register p. 434). The caller reads the
    slot through ``P6BaselineAssignmentService.project_baseline_source`` and the rows from the
    repository that slot names, then hands both here, because this module opens no connection. Left
    at its default the run writes no baseline rows and leaves the stored ones standing: that is the
    shape of a caller wired before this half existed, and an unrelated rollup must not erase a
    register it never read. When the slot is read and empty the run reports
    ``project-baseline-not-assigned`` and still writes nothing baseline-side — rolling some other
    snapshot, or the current data, under a baseline label would store a value no field selected.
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
    spreads: list[dict[str, Any]] = []
    report: dict[str, Any] = {}
    write_kwargs: dict[str, Any] = {}
    if summarize_periods is not None:
        spreads, report = rollup_periods(
            wbs_rows=wbs_rows,
            activity_rows=activity_rows,
            rolled_rows=rows,
            period_rows=period_rows,
            summarize_periods=summarize_periods,
            financial_periods=financial_periods,
            week_bucket_start=week_bucket_start,
            assignment_rows=assignment_rows,
        )
        write_kwargs["period_modes"] = list(report["modes_applied"])
        write_kwargs["period_rows"] = spreads
    baseline_notes: list[str] = []
    baseline_rollup: list[dict[str, Any]] = []
    baseline_report: dict[str, Any] = {"source_kind": None, "baseline_id": None}
    if baseline_source is not _BASELINE_SOURCE_UNREAD:
        baseline_report = _baseline_source_report(baseline_source)
        source_kind = baseline_report["source_kind"]
        if source_kind is None:
            baseline_notes.append(SUMMARIZE_NOTE_PROJECT_BASELINE_UNASSIGNED)
        elif not baseline_rows:
            baseline_notes.append(SUMMARIZE_NOTE_BASELINE_HAS_NO_ACTIVITY_ROWS)
        else:
            baseline_rollup = rollup_baseline(
                wbs_rows=wbs_rows,
                baseline_rows=baseline_rows,
                summarize_to_wbs_level=summarize_to_wbs_level,
                starting_wbs_id=starting_wbs_id,
            )
            if baseline_rollup:
                # An empty rollup writes nothing rather than a tree of zeroes: the register keeps
                # the baseline rows a run with a real source stored, which is the same rule the
                # spread half follows above.
                write_kwargs["baseline_rows"] = baseline_rollup
                write_kwargs["baseline_source_kind"] = source_kind
                write_kwargs["baseline_source_id"] = baseline_report["baseline_id"]
    try:
        saved = store.replace_rows(
            tenant_id=tenant_id,
            project_id=project_id,
            rows=rows,
            summarized_at=moment,
            expected_revision=expected_revision,
            summarize_to_wbs_level=summarize_to_wbs_level,
            **write_kwargs,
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
        "spreads_written": saved.get("spreads_written", 0),
        "summarize_periods_read": summarize_periods is not None,
        "period_modes_selected": list(report.get("modes_selected", [])),
        "period_modes_applied": list(report.get("modes_applied", [])),
        "period_modes_replaced": list(saved.get("period_modes_replaced", [])),
        "period_notes": list(report.get("notes", [])),
        "rollup": _publish(rows, saved["summarized_at"]),
        "baseline_read": baseline_source is not _BASELINE_SOURCE_UNREAD,
        "baseline_source_kind": baseline_report["source_kind"],
        "baseline_source_id": baseline_report["baseline_id"],
        "baseline_rows_written": saved.get("baseline_rows_written", 0),
        "baseline_notes": list(baseline_notes),
        "baseline_rollup": _publish_baseline(baseline_rollup, saved["summarized_at"]),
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


def _baseline_source_report(baseline_source: Any) -> dict[str, Any]:
    """The Project Baseline slot in the shape a run reports, refusing a half-named source.

    ``project_baseline_source()`` answers ``None`` when nothing is assigned, so ``None`` here means
    "read and empty" rather than "not read". A BASELINE source without an id, or a current-project
    source that also names a snapshot, is refused instead of normalized: either one is a caller that
    misread the slot, and quietly picking one half would store baseline rows under a label the
    register does not hold. A slot that names a snapshot but no source kind is the same mistake on the
    other half of the pair, so it is refused as well; only a slot that names neither is empty.
    """
    if baseline_source is None:
        return {"source_kind": None, "baseline_id": None, "assigned_at": None}
    if not isinstance(baseline_source, Mapping):
        raise ValueError("SUMMARIZE_BASELINE_SOURCE_INVALID")
    kind = _text(baseline_source.get("kind")) or _text(baseline_source.get("source_kind"))
    baseline_id = _text(baseline_source.get("baseline_id"))
    if kind is None:
        if baseline_id is not None:
            # A snapshot id that names no source misreads the other half of the same slot.
            raise ValueError("SUMMARIZE_BASELINE_SOURCE_INVALID")
        return {"source_kind": None, "baseline_id": None, "assigned_at": None}
    if kind == BASELINE_SOURCE_CURRENT_PROJECT and baseline_id is None:
        # The live choice is still a dated row in the assignment register: the slot stores
        # ``assigned_at`` for both kinds, and the dialog prints it for either, so withholding it here
        # would show the operator a nameless "whenever" for the choice they just made.
        return {
            "source_kind": kind,
            "baseline_id": None,
            "assigned_at": baseline_source.get("assigned_at"),
        }
    if kind == BASELINE_SOURCE_BASELINE and baseline_id is not None:
        return {
            "source_kind": kind,
            "baseline_id": baseline_id,
            "assigned_at": baseline_source.get("assigned_at"),
        }
    raise ValueError("SUMMARIZE_BASELINE_SOURCE_INVALID")


def _publish_baseline(
    rows: Sequence[Mapping[str, Any]], summarized_at: str
) -> list[dict[str, Any]]:
    """Baseline rollup rows for the response, with dates and money as the text the register stores."""
    return [
        {
            **row,
            "baseline_planned_start": None
            if row.get("baseline_planned_start") is None
            else row["baseline_planned_start"].isoformat(),
            "baseline_planned_finish": None
            if row.get("baseline_planned_finish") is None
            else row["baseline_planned_finish"].isoformat(),
            "baseline_budgeted_cost": None
            if row.get("baseline_budgeted_cost") is None
            else str(row["baseline_budgeted_cost"]),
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


def summarize_removal_from_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the dialog's removal body into the modes it names and the revision it read.

    Ch. 11 printed p. 10 leaves the cleared box's spreads standing and says "you must remove them
    manually", without naming a control. The conservative reading this contract implements is the
    narrowest one that closes the sentence: the operator states which modes to clear, so an empty or
    absent list is refused rather than taken as "both", and ``expected_revision`` is the register
    revision the catalogue read carried — a run that moved it since means the rows on screen are not
    the rows being deleted. Unknown keys are refused exactly as the run refuses them, because this
    command deletes.
    """

    if not isinstance(payload, Mapping):
        raise ValueError("SUMMARIZE_REQUEST_INVALID")
    allowed = {"contract_version", "modes", "expected_revision"}
    if set(payload) - allowed:
        raise ValueError("SUMMARIZE_REQUEST_UNKNOWN_FIELDS")
    contract = payload.get("contract_version")
    if contract is not None and _text(contract) != SUMMARIZE_CONTRACT:
        raise ValueError("SUMMARIZE_CONTRACT_VERSION_UNSUPPORTED")
    modes = payload.get("modes")
    if not isinstance(modes, list) or any(_text(item) is None for item in modes):
        raise ValueError("SUMMARIZE_REQUEST_INVALID")
    selected: list[str] = []
    for item in modes:
        text = str(_text(item))
        if text not in SUMMARIZE_PERIOD_MODES:
            raise ValueError("SUMMARIZE_PERIOD_MODE_INVALID")
        if text not in selected:
            selected.append(text)
    if not selected:
        raise ValueError("SUMMARIZE_REMOVAL_MODES_REQUIRED")
    revision = payload.get("expected_revision")
    if revision is not None and (isinstance(revision, bool) or not isinstance(revision, int)):
        raise ValueError("SUMMARIZE_REQUEST_INVALID")
    return {"modes": selected, "expected_revision": revision}


def _baseline_field_block(
    baseline_read: bool, baseline_source: Mapping[str, Any] | None
) -> dict[str, Any]:
    """The Project Baseline field as the dialog opens it, with the same reading rule as the run.

    Ch. 11 printed p. 11 of 31 (register p. 434) gives the field two kinds of answer — a stored
    baseline, or the current project — so the block names which one the deployment holds and says
    whether it could read it at all. ``read: false`` is not "nothing is assigned": a deployment
    without the assignment register, or an account that could not read it, must not have the dialog
    show an empty choice as though the operator had selected none.
    """

    if baseline_read:
        report = _baseline_source_report(baseline_source)
    else:
        report = {"source_kind": None, "baseline_id": None, "assigned_at": None}
    return {
        "read": bool(baseline_read),
        "kind": report["source_kind"],
        "baseline_id": report["baseline_id"],
        "assigned_at": report.get("assigned_at"),
        # The two choices the printed page offers, in the vocabulary the assignment register stores.
        "sources": [BASELINE_SOURCE_BASELINE, BASELINE_SOURCE_CURRENT_PROJECT],
    }


def build_summarize_catalogue(
    *,
    scope: Mapping[str, Any],
    project_state: Mapping[str, Any] | None,
    wbs_nodes: Sequence[Mapping[str, Any]],
    stored_rows: Sequence[Mapping[str, Any]],
    projects: Sequence[Mapping[str, Any]],
    summarize_periods: SummarizePeriods | None = None,
    spreads: Sequence[Mapping[str, Any]] = (),
    spreads_truncated: bool = False,
    baseline_read: bool = False,
    baseline_source: Mapping[str, Any] | None = None,
    stored_baseline_rows: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """What the dialog opens with: the project's settings, its WBS tree, the last roll, the scope list.

    ``summarize_periods`` is the stored 'Select summarization periods' section; a catalogue built
    without one reports the shipped defaults, which is what the tab would show an administrator who
    never touched it (ch. 14 printed p. 108: "This option is selected by default" for By calendar).
    The section's printed labels and its interval vocabulary travel with it so the dialog renders
    ch. 14's words rather than a client-side copy that can drift from the page.
    ``baseline_read``/``baseline_source`` are the Project Baseline field of ch. 11 printed p. 11, and
    ``stored_baseline_rows`` is the baseline half of the last roll; a catalogue built without them says
    the field was not read rather than showing an unassigned slot.
    """
    index = _node_index(wbs_nodes)
    nodes = []
    for node in sorted(index):
        try:
            level = _level_of(node, index)
        except ValueError:
            level = None
        nodes.append({"wbs_id": node, "code": index[node]["code"], "name": index[node]["name"], "level": level})
    state = dict(project_state or {})
    periods = summarize_periods or SummarizePeriods.defaults()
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
        "summarize_periods": {
            **periods.as_dict(),
            "modes": list(periods.modes()),
            "labels": dict(SUMMARIZE_PERIOD_LABELS),
            "intervals": list(SUMMARIZE_PERIOD_INCREMENTS),
            # False means the caller could not read the row, so the values above are the printed
            # defaults rather than what this deployment stores. A dialog must not present a guess
            # as the administrator's setting, and a run must not write spreads from it.
            "read": summarize_periods is not None,
        },
        "wbs": nodes,
        "rollup": [dict(row) for row in stored_rows],
        "spreads": [dict(row) for row in spreads],
        "spreads_truncated": bool(spreads_truncated),
        "project_baseline": _baseline_field_block(baseline_read, baseline_source),
        "baseline_rollup": [dict(row) for row in stored_baseline_rows],
        "projects": [dict(project) for project in projects],
        "unsupported": [
            {"help_name": item["help_name"], "field": item["field"], "reason": item.get("reason", "")}
            for item in SUMMARIZE_FIELDS
            if not item["engine_applied"]
        ],
    }


__all__ = [
    "SPREAD_METRICS",
    "SUMMARIZE_CATALOGUE_KIND",
    "SUMMARIZE_CONTRACT",
    "SUMMARIZE_FIELDS",
    "SUMMARIZE_NOTE_BASELINE_HAS_NO_ACTIVITY_ROWS",
    "SUMMARIZE_NOTE_BOTH_MODES_CLEARED",
    "SUMMARIZE_NOTE_FINANCIAL_PERIODS_EMPTY",
    "SUMMARIZE_NOTE_FINANCIAL_PERIODS_UNCOVERED",
    "SUMMARIZE_NOTE_NO_TIMEPHASED_ROWS",
    "SUMMARIZE_NOTE_PROJECT_BASELINE_UNASSIGNED",
    "SUMMARIZE_REMOVAL_RESULT_KIND",
    "SUMMARIZE_RESULT_KIND",
    "SUMMARIZE_SCOPES",
    "build_summarize_catalogue",
    "rollup_baseline",
    "rollup_periods",
    "rollup_project",
    "summarize_project",
    "summarize_removal_from_payload",
    "summarize_request_from_payload",
]
