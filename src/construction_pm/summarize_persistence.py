"""The summary register: what Tools > Summarize writes and what it reads back.

Help G57535-02, "Rolling up data with the summary service"
(``docs/reference/help/engineering-v26/pages.txt:23396-23420``): the command "roll[s] up and
save[s] resource quantity, cost, and/or custom user field information starting at an EPS node
or from a specific WBS level", and "When you roll up data, P6 Professional saves the new
summary values to the project database, overwriting any previously calculated summary
values". Two registers follow from that sentence, and both live here:

``project_summary_rollup``
    one row per WBS node a run wrote — the rolled quantity and cost, the node's depth, and
    the instant the roll happened. A second run replaces the rows of the same project (Help's
    overwrite semantics), so the table is never a history; the history Help does keep is
    ``last_summarized_at`` below.

``project_summarize_state``
    the project's own summarization settings, which Help draws on Project Details > Settings:
    "Summarize to WBS Level" (the ceiling a run must respect) and "Last Summarized On". These
    two values are NOT stored in the schedule-settings contract because that contract's POST
    handler requires its exact ``expected_fields`` set (see the ``/p6/schedule/settings``
    block in ``http/project_lifecycle_routes.py``); inventing a field there would change a
    documented API that other units' tests pin, so the summarize slice keeps its own row with
    its own ``record_revision`` for compare-and-set.

``project_summary_periods``
    the spread rows Admin, Preferences, Options tab, 'Select summarization periods' decides
    (ch. 11 printed p. 9 of 31: "global summarization options for storing resource spreads at
    the activity and resource levels"; ch. 14 printed p. 108 of 187 for each field). One row
    per ``(mode, subject_kind, subject_id, period_key, metric)`` — mode is ``calendar`` or
    ``financial``, subject kind is ``wbs`` for the "summarized activity data" the WBS Level
    field buckets and ``resource`` for the "summarized resource data" the Resource/Role
    Assignment Level field buckets. Unlike the rollup table this one is NOT wholesale replaced:
    ch. 11 printed p. 10 states "If you summarize projects with the 'By calendar' option
    selected, then clear the checkbox and summarize projects again, the previously existing
    summary activity and resource spreads are not removed; you must remove them manually", so
    ``replace_periods`` deletes only the modes the section marks and leaves every other row
    standing.

``project_baseline_rollup``
    the same run's baseline half, which ch. 11 printed p. 11 of 31 makes the Project Baseline field
    decide: "select the baseline you want to use to summarize baseline project data. If you want to
    use the current project to summarize baseline project data, select the current project." One row
    per WBS node, rolled through the same tree walk as the current-data half, plus the source the run
    used — either a stored baseline id or the live project — because a budget rolled from a snapshot
    and a budget rolled from current data are different facts about the same node. Migration step 59
    gives a PostgreSQL deployment this relation; the SQLite store creates it in ``initialize()``.

Like ``leveling_log_persistence.py``, the store borrows the deployment's SQLite connection and
``initialize()`` is ``IF NOT EXISTS``: a deployment without a store for this register simply has
no summarize store, and then the route refuses the run with ``SUMMARIZE_STORE_UNAVAILABLE``
instead of pretending the values were saved. ``summarize_postgres.py`` is the same register on
the deployment's PostgreSQL connection.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from typing import Any, Callable, Iterable, Mapping, Protocol

from .p6_baseline_assignment import (
    BASELINE_SOURCE_BASELINE,
    BASELINE_SOURCE_CURRENT_PROJECT,
)
from .p6_summarize_periods import (
    SUMMARIZE_PERIOD_INCREMENTS,
    SUMMARIZE_PERIOD_MODE_CALENDAR,
    SUMMARIZE_PERIOD_MODES,
)

PROJECT_SUMMARY_SCHEMA_VERSION = "1"

SUMMARY_COLUMNS = (
    "units",
    "actual_units",
    "remaining_units",
    "planned_cost",
    "actual_cost",
    "remaining_cost",
)

CREATE_PROJECT_SUMMARY_ROLLUP = """
CREATE TABLE IF NOT EXISTS project_summary_rollup (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    wbs_id TEXT NOT NULL,
    level INTEGER NOT NULL,
    units TEXT,
    actual_units TEXT,
    remaining_units TEXT,
    planned_cost TEXT,
    actual_cost TEXT,
    remaining_cost TEXT,
    currency TEXT,
    currency_mixed INTEGER NOT NULL DEFAULT 0,
    descendant_activity_count INTEGER NOT NULL DEFAULT 0,
    summarized_at TEXT NOT NULL,
    schema_version TEXT NOT NULL DEFAULT '1',
    PRIMARY KEY (tenant_id, project_id, wbs_id)
)
"""

CREATE_PROJECT_SUMMARIZE_STATE = """
CREATE TABLE IF NOT EXISTS project_summarize_state (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    summarize_to_wbs_level INTEGER,
    last_summarized_at TEXT,
    record_revision INTEGER NOT NULL DEFAULT 0,
    schema_version TEXT NOT NULL DEFAULT '1',
    PRIMARY KEY (tenant_id, project_id)
)
"""

CREATE_PROJECT_SUMMARY_ROLLUP_PROJECT_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_project_summary_rollup_project "
    "ON project_summary_rollup(tenant_id, project_id, level)"
)

# The spread register's own shape. ``mode`` is the checkbox that wrote the row, so a later run
# can delete exactly the modes the section marks and leave the others standing (ch. 11 printed
# p. 10). ``interval`` is the calendar field's value the row was bucketed by, and is NULL for a
# financial row, whose width belongs to the Financial Periods dictionary rather than to CUBI.
CREATE_PROJECT_SUMMARY_PERIODS = """
CREATE TABLE IF NOT EXISTS project_summary_periods (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    subject_kind TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    period_key TEXT NOT NULL,
    interval TEXT,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    metric TEXT NOT NULL,
    value TEXT,
    currency TEXT,
    summarized_at TEXT NOT NULL,
    schema_version TEXT NOT NULL DEFAULT '1',
    PRIMARY KEY (tenant_id, project_id, mode, subject_kind, subject_id, period_key, metric)
)
"""

CREATE_PROJECT_SUMMARY_PERIODS_PROJECT_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_project_summary_periods_project "
    "ON project_summary_periods(tenant_id, project_id, mode, subject_kind, period_key)"
)

# The baseline half of the same command (ch. 11 printed p. 11 of 31, register p. 434). Help makes the
# Project Baseline field an input to Summarize — "select the baseline you want to use to summarize
# baseline project data. If you want to use the current project to summarize baseline project data,
# select the current project" — so the rolled baseline values need a register of their own beside the
# current-data one. ``source_kind``/``source_id`` ride on every row because the two sources a run can
# use are a snapshot and the live project, and a reader must be able to tell which one a stored number
# came from: the same WBS node rolled from the current project is not the same budget as the one rolled
# from a 2024 snapshot, and a row that could not say which it was would make the two indistinguishable.
# Overwrite semantics match ``project_summary_rollup`` for the same reason: one run replaces the
# project's rows rather than appending a history.
CREATE_PROJECT_BASELINE_ROLLUP = """
CREATE TABLE IF NOT EXISTS project_baseline_rollup (
    tenant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    wbs_id TEXT NOT NULL,
    level INTEGER NOT NULL,
    baseline_activity_count INTEGER NOT NULL DEFAULT 0,
    baseline_planned_start TEXT,
    baseline_planned_finish TEXT,
    baseline_budgeted_cost TEXT,
    currency TEXT,
    currency_mixed INTEGER NOT NULL DEFAULT 0,
    source_kind TEXT NOT NULL,
    source_id TEXT,
    summarized_at TEXT NOT NULL,
    schema_version TEXT NOT NULL DEFAULT '1',
    PRIMARY KEY (tenant_id, project_id, wbs_id)
)
"""

CREATE_PROJECT_BASELINE_ROLLUP_PROJECT_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_project_baseline_rollup_project "
    "ON project_baseline_rollup(tenant_id, project_id, level)"
)

# The source vocabulary is the assignment register's (``p6_baseline_assignment``), so a stored rollup
# cannot name a source the Project Baseline slot is unable to hold.
BASELINE_ROLLUP_SOURCES = (BASELINE_SOURCE_BASELINE, BASELINE_SOURCE_CURRENT_PROJECT)

_BASELINE_COLUMNS = (
    "level",
    "baseline_activity_count",
    "baseline_planned_start",
    "baseline_planned_finish",
    "baseline_budgeted_cost",
    "currency",
    "currency_mixed",
    "source_kind",
    "source_id",
)

# The subject kinds ch. 11 printed p. 9 names: "storing resource spreads at the activity and
# resource levels". CUBI's summarized activity data is keyed by the WBS node it rolled up to,
# which is the node the section's "WBS Level" field buckets, so the activity kind is stored
# under ``wbs`` rather than under one row per activity.
PERIOD_SUBJECT_KINDS = ("wbs", "resource")

# The time-phased series an assignment period row carries
# (``p6_resource_assignment_repository.P6ResourceAssignmentPeriodValue``): the Planned pair and
# the Remaining pair. No series the read does not answer is written here.
PERIOD_METRICS = ("units", "cost", "remaining_units", "remaining_cost")

# A dialog view bound rather than a storage bound: the route asks for one more row than it
# shows so it can report a cut as ``spreads_truncated`` instead of hiding it.
PERIOD_VIEW_LIMIT = 500

_PERIOD_COLUMNS = (
    "mode",
    "subject_kind",
    "subject_id",
    "period_key",
    "interval",
    "period_start",
    "period_end",
    "metric",
    "value",
    "currency",
)


class ProjectSummaryError(ValueError):
    """A refusal the route can answer with a stable code."""

    def __init__(self, code: str, detail: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def _require_scope(*, tenant_id: str, project_id: str) -> None:
    if not isinstance(tenant_id, str) or not tenant_id.strip():
        raise ProjectSummaryError("INVALID_TENANT_ID")
    if not isinstance(project_id, str) or not project_id.strip():
        raise ProjectSummaryError("INVALID_PROJECT_ID")


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise ProjectSummaryError("INVALID_WBS_LEVEL")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ProjectSummaryError("INVALID_WBS_LEVEL") from None
    if number < 1:
        raise ProjectSummaryError("INVALID_WBS_LEVEL")
    return number


def _stamp(value: Any) -> str:
    """An ISO-8601 instant; the caller injects the clock so tests stay deterministic."""
    if isinstance(value, datetime):
        moment = value
    else:
        text = _text(value)
        if text is None:
            raise ProjectSummaryError("INVALID_SUMMARIZED_AT")
        try:
            moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            raise ProjectSummaryError("INVALID_SUMMARIZED_AT") from None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _period_day(value: Any, code: str) -> str:
    """One bucket boundary as canonical ISO date text.

    A spread row states the whole range it covers, so a value that is not a date is refused
    rather than stored: the dialog would otherwise show a bucket whose width nobody can read.
    """

    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = _text(value)
    if text is None:
        raise ProjectSummaryError(code)
    try:
        parsed = date.fromisoformat(text[:10])
    except ValueError:
        raise ProjectSummaryError(code) from None
    return parsed.isoformat()


def _period_binding(row: Mapping[str, Any]) -> tuple:
    """One spread row as the tuple the register stores, refusing anything it cannot key on."""

    mode = _text(row.get("mode"))
    if mode not in SUMMARIZE_PERIOD_MODES:
        raise ProjectSummaryError("INVALID_PERIOD_MODE", mode)
    subject_kind = _text(row.get("subject_kind"))
    if subject_kind not in PERIOD_SUBJECT_KINDS:
        raise ProjectSummaryError("INVALID_PERIOD_SUBJECT", subject_kind)
    subject_id = _text(row.get("subject_id"))
    if subject_id is None:
        raise ProjectSummaryError("INVALID_PERIOD_SUBJECT")
    period_key = _text(row.get("period_key"))
    if period_key is None:
        raise ProjectSummaryError("INVALID_PERIOD_KEY")
    interval = _text(row.get("interval"))
    if interval is not None and interval.lower() not in SUMMARIZE_PERIOD_INCREMENTS:
        raise ProjectSummaryError("INVALID_PERIOD_INTERVAL", interval)
    start = _period_day(row.get("period_start"), "INVALID_PERIOD_RANGE")
    end = _period_day(row.get("period_end"), "INVALID_PERIOD_RANGE")
    if end < start:
        raise ProjectSummaryError("INVALID_PERIOD_RANGE", f"{start}>{end}")
    if mode == SUMMARIZE_PERIOD_MODE_CALENDAR and period_key != start:
        # A calendar row is keyed by the first day of its own bucket
        # (``SummarizePeriods.calendar_bucket_key``). Accepting a key inside the range instead
        # would let two runs file the same month under two identities and defeat the overwrite
        # Help's sentence requires. A financial row is keyed by the dictionary's period_id, so
        # the range is stated but the key is not a date.
        raise ProjectSummaryError("INVALID_PERIOD_KEY", period_key)
    metric = _text(row.get("metric"))
    if metric not in PERIOD_METRICS:
        raise ProjectSummaryError("INVALID_PERIOD_METRIC", metric)
    return (
        mode,
        subject_kind,
        subject_id,
        period_key,
        interval.lower() if interval else None,
        start,
        end,
        metric,
        _text(row.get("value")),
        _text(row.get("currency")),
    )


def bind_period_rows(
    *, modes: Iterable[str], rows: Iterable[Mapping[str, Any]]
) -> tuple[list[str], list[tuple]]:
    """The section's selected modes and the run's spread rows, both validated.

    Separate from the write so an engine whose caller owns the transaction (psycopg) can refuse a
    malformed bucket before it opens one, instead of rolling back a half-replaced register.
    """

    selected: list[str] = []
    for mode in modes:
        text = _text(mode)
        if text not in SUMMARIZE_PERIOD_MODES:
            raise ProjectSummaryError("INVALID_PERIOD_MODE", text)
        if text not in selected:
            selected.append(text)
    bindings = [_period_binding(row) for row in rows]
    keys = {binding[:8] for binding in bindings}
    if len(keys) != len(bindings):
        raise ProjectSummaryError("DUPLICATE_PERIOD_ROW")
    for binding in bindings:
        # A row may only be written for a mode the section marks; otherwise the caller would be
        # storing a spread the register has just promised to leave untouched.
        if binding[0] not in selected:
            raise ProjectSummaryError("PERIOD_MODE_NOT_SELECTED", binding[0])
    return selected, bindings


def write_period_rows(
    execute: Callable[[str, Iterable[Any]], Any],
    *,
    placeholder: str,
    tenant_id: str,
    project_id: str,
    modes: Iterable[str],
    bindings: Iterable[tuple],
    moment: str,
) -> dict[str, Any]:
    """Overwrite the selected modes' spreads and leave every other row standing.

    The delete is per mode and precedes the inserts inside the caller's transaction, so a run
    never shows a bucket twice or keeps a value from the roll it is replacing. Rows whose mode is
    outside the selected list are refused by ``bind_period_rows``, which is what makes ch. 11
    printed p. 10's "not removed" rule hold even when a caller passes both kinds of row.
    """

    selected = list(dict.fromkeys(str(mode) for mode in modes))
    bound = list(bindings)
    for mode in selected:
        execute(
            "DELETE FROM project_summary_periods"
            f" WHERE tenant_id={placeholder} AND project_id={placeholder} AND mode={placeholder}",
            (tenant_id, project_id, mode),
        )
    for binding in bound:
        execute(
            "INSERT INTO project_summary_periods (tenant_id, project_id, mode, subject_kind,"
            " subject_id, period_key, interval, period_start, period_end, metric, value,"
            " currency, summarized_at, schema_version)"
            f" VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder},"
            f" {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder},"
            f" {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})",
            (tenant_id, project_id, *binding, moment, PROJECT_SUMMARY_SCHEMA_VERSION),
        )
    return {
        "rows_written": len(bound),
        "modes_replaced": list(selected),
        "summarized_at": moment,
    }


def apply_period_rows(
    execute: Callable[[str, Iterable[Any]], Any],
    *,
    placeholder: str,
    tenant_id: str,
    project_id: str,
    modes: Iterable[str],
    rows: Iterable[Mapping[str, Any]],
    summarized_at: Any,
) -> dict[str, Any]:
    """``bind_period_rows`` and ``write_period_rows`` for a caller that owns its own rollback."""

    moment = _stamp(summarized_at)
    selected, bindings = bind_period_rows(modes=modes, rows=rows)
    return write_period_rows(
        execute,
        placeholder=placeholder,
        tenant_id=tenant_id,
        project_id=project_id,
        modes=selected,
        bindings=bindings,
        moment=moment,
    )


def bind_removal_modes(modes: Iterable[str]) -> list[str]:
    """The modes one manual removal names, validated by the write's own rule.

    Ch. 11 printed p. 10 ends "the previously existing summary activity and resource spreads are
    not removed" with "you must remove them manually", and the spreads it means are the ones the
    box the administrator just cleared used to write. An empty list is therefore refused rather
    than read as "every mode": a click aimed at the calendar rows must not be able to erase the
    financial ones, and a caller that means both has to name both.
    """

    selected: list[str] = []
    for mode in modes:
        text = _text(mode)
        if text not in SUMMARIZE_PERIOD_MODES:
            raise ProjectSummaryError("INVALID_PERIOD_MODE", text)
        if text not in selected:
            selected.append(text)
    if not selected:
        raise ProjectSummaryError("PERIOD_MODES_REQUIRED")
    return selected


def remove_period_rows(
    execute: Callable[[str, Iterable[Any]], Any],
    *,
    placeholder: str,
    tenant_id: str,
    project_id: str,
    modes: Iterable[str],
) -> dict[str, Any]:
    """Delete the named modes' stored spreads and report what stands afterwards.

    Each mode is counted before it is deleted because the receipt is the only evidence the operator
    gets: Help gives no dialog to compare against, so "removed" has to say how many rows went and
    how many of the other mode's rows stayed. A mode the register holds nothing for is a success
    with zero rows rather than an error — the manual step is idempotent, and a second click that
    arrives after the first already cleared the rows must report that plainly instead of failing.
    """

    selected = bind_removal_modes(modes)
    removed: dict[str, int] = {}
    for mode in selected:
        counted = execute(
            "SELECT COUNT(*) FROM project_summary_periods"
            f" WHERE tenant_id={placeholder} AND project_id={placeholder} AND mode={placeholder}",
            (tenant_id, project_id, mode),
        ).fetchone()
        removed[mode] = 0 if counted is None else int(counted[0])
        execute(
            "DELETE FROM project_summary_periods"
            f" WHERE tenant_id={placeholder} AND project_id={placeholder} AND mode={placeholder}",
            (tenant_id, project_id, mode),
        )
    standing = execute(
        "SELECT mode, COUNT(*) FROM project_summary_periods"
        f" WHERE tenant_id={placeholder} AND project_id={placeholder} GROUP BY mode",
        (tenant_id, project_id),
    ).fetchall()
    return {
        "rows_removed": sum(removed.values()),
        "modes_removed": list(selected),
        "rows_per_mode": removed,
        "standing_per_mode": {str(row[0]): int(row[1]) for row in standing},
    }


def _day_or_none(value: Any) -> str | None:
    """A rolled date as canonical ISO text; an absent date stays absent.

    The baseline roll reports ``None`` for a subtree whose rows state no date (``rollup_baseline``),
    and a register that turned absence into a date would show a budget bar nobody scheduled. A value
    that is present but unreadable is refused rather than dropped: ch. 11's field is a date the
    dialog draws, not a free-text note.
    """

    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = _text(value)
    if text is None:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        raise ProjectSummaryError("INVALID_BASELINE_DATE", text) from None


def bind_baseline_rows(
    rows: Iterable[Mapping[str, Any]], *, source_kind: Any, source_id: Any
) -> list[tuple]:
    """The baseline half of one run, validated and bound to the register's column order.

    ``source_kind``/``source_id`` are the Project Baseline slot's value that produced these rows, and
    they are checked here rather than trusted from the caller: the pair is the only thing that tells a
    reader whether a stored budget came from a snapshot or from the live project, so a row written
    under a source the assignment register cannot hold would be unreadable later.
    """

    kind = _text(source_kind)
    if kind not in BASELINE_ROLLUP_SOURCES:
        raise ProjectSummaryError("INVALID_BASELINE_SOURCE", kind)
    identity = _text(source_id)
    if kind == BASELINE_SOURCE_CURRENT_PROJECT and identity is not None:
        # A current-project run has no snapshot to name; inventing one would misreport the slot.
        raise ProjectSummaryError("INVALID_BASELINE_SOURCE", identity)
    if kind == BASELINE_SOURCE_BASELINE and identity is None:
        raise ProjectSummaryError("INVALID_BASELINE_SOURCE")
    bindings: list[tuple] = []
    for row in rows:
        wbs_id = _text(row.get("wbs_id"))
        if wbs_id is None:
            raise ProjectSummaryError("INVALID_WBS_ID")
        level = _int_or_none(row.get("level"))
        if level is None:
            raise ProjectSummaryError("INVALID_WBS_LEVEL")
        start = _day_or_none(row.get("baseline_planned_start"))
        end = _day_or_none(row.get("baseline_planned_finish"))
        if start is not None and end is not None and end < start:
            raise ProjectSummaryError("INVALID_BASELINE_RANGE", f"{start}>{end}")
        bindings.append(
            (
                wbs_id,
                level,
                int(row.get("baseline_activity_count") or 0),
                start,
                end,
                _text(row.get("baseline_budgeted_cost")),
                _text(row.get("currency")),
                1 if row.get("currency_mixed") else 0,
                kind,
                identity,
            )
        )
    if len({binding[0] for binding in bindings}) != len(bindings):
        raise ProjectSummaryError("DUPLICATE_BASELINE_WBS_ROW")
    return bindings


def write_baseline_rows(
    execute: Callable[[str, Iterable[Any]], Any],
    *,
    placeholder: str,
    tenant_id: str,
    project_id: str,
    bindings: Iterable[tuple],
    moment: str,
) -> dict[str, Any]:
    """Overwrite the project's baseline rows inside the caller's transaction.

    Same rule as the current-data rollup: "P6 Professional … saves the new summary values to the
    project database, overwriting any previously calculated summary values" (ch. 11 printed p. 7 of
    31), so the register holds the latest run per node and never a history. A run that stored no
    baseline rows is not routed here at all — ``summarize_project`` leaves the register standing,
    because a source that produced nothing does not get to delete what a real source stored.
    """

    bound = list(bindings)
    execute(
        "DELETE FROM project_baseline_rollup"
        f" WHERE tenant_id={placeholder} AND project_id={placeholder}",
        (tenant_id, project_id),
    )
    for binding in bound:
        execute(
            "INSERT INTO project_baseline_rollup (tenant_id, project_id, wbs_id, level,"
            " baseline_activity_count, baseline_planned_start, baseline_planned_finish,"
            " baseline_budgeted_cost, currency, currency_mixed, source_kind, source_id,"
            " summarized_at, schema_version)"
            f" VALUES ({placeholder}, {placeholder}, {placeholder}, {placeholder},"
            f" {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder},"
            f" {placeholder}, {placeholder}, {placeholder}, {placeholder}, {placeholder})",
            (
                tenant_id,
                project_id,
                *binding,
                moment,
                PROJECT_SUMMARY_SCHEMA_VERSION,
            ),
        )
    return {"rows_written": len(bound), "summarized_at": moment}


def apply_baseline_rows(
    execute: Callable[[str, Iterable[Any]], Any],
    *,
    placeholder: str,
    tenant_id: str,
    project_id: str,
    rows: Iterable[Mapping[str, Any]],
    source_kind: Any,
    source_id: Any,
    summarized_at: Any,
) -> dict[str, Any]:
    """``bind_baseline_rows`` and ``write_baseline_rows`` for a caller that owns its rollback."""

    moment = _stamp(summarized_at)
    bindings = bind_baseline_rows(rows, source_kind=source_kind, source_id=source_id)
    return write_baseline_rows(
        execute,
        placeholder=placeholder,
        tenant_id=tenant_id,
        project_id=project_id,
        bindings=bindings,
        moment=moment,
    )


def _baseline_view(rows: Iterable[tuple]) -> tuple[dict[str, Any], ...]:
    """The stored baseline rows in the shape the dialog and the run report read."""

    return tuple(
        {
            "wbs_id": row[0],
            **{name: row[index + 1] for index, name in enumerate(_BASELINE_COLUMNS)},
            "currency_mixed": bool(row[7]),
            "summarized_at": row[10],
        }
        for row in rows
    )


class ProjectSummaryStore(Protocol):
    """Storage contract for the summary register."""

    def initialize(self) -> None: ...  # pragma: no cover - protocol

    def replace_rows(
        self,
        *,
        tenant_id: str,
        project_id: str,
        rows: Iterable[Mapping[str, Any]],
        summarized_at: Any,
        expected_revision: int | None = None,
        summarize_to_wbs_level: int | None = None,
        period_modes: Iterable[str] | None = None,
        period_rows: Iterable[Mapping[str, Any]] | None = None,
        baseline_rows: Iterable[Mapping[str, Any]] | None = None,
        baseline_source_kind: str | None = None,
        baseline_source_id: str | None = None,
    ) -> dict[str, Any]: ...  # pragma: no cover - protocol

    def list_rows(self, *, tenant_id: str, project_id: str) -> tuple[dict[str, Any], ...]: ...  # pragma: no cover

    def list_baseline_rows(
        self, *, tenant_id: str, project_id: str
    ) -> tuple[dict[str, Any], ...]: ...  # pragma: no cover

    def clear_baseline_rows(
        self, *, tenant_id: str, project_id: str, source_id: str
    ) -> int: ...  # pragma: no cover

    def replace_periods(
        self,
        *,
        tenant_id: str,
        project_id: str,
        modes: Iterable[str],
        rows: Iterable[Mapping[str, Any]],
        summarized_at: Any,
    ) -> dict[str, Any]: ...  # pragma: no cover

    def remove_periods(
        self,
        *,
        tenant_id: str,
        project_id: str,
        modes: Iterable[str],
        expected_revision: int | None = None,
    ) -> dict[str, Any]: ...  # pragma: no cover

    def list_periods(
        self,
        *,
        tenant_id: str,
        project_id: str,
        mode: str | None = None,
        subject_kind: str | None = None,
        subject_id: str | None = None,
        limit: int = PERIOD_VIEW_LIMIT,
    ) -> tuple[dict[str, Any], ...]: ...  # pragma: no cover

    def get_state(self, *, tenant_id: str, project_id: str) -> dict[str, Any] | None: ...  # pragma: no cover

    def save_state(
        self,
        *,
        tenant_id: str,
        project_id: str,
        summarize_to_wbs_level: int | None,
        expected_revision: int | None = None,
    ) -> dict[str, Any]: ...  # pragma: no cover


class SQLiteProjectSummaryStore(ProjectSummaryStore):
    """The summary register over the deployment's SQLite connection."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def initialize(self) -> None:
        with self.connection:
            self.connection.execute(CREATE_PROJECT_SUMMARY_ROLLUP)
            self.connection.execute(CREATE_PROJECT_SUMMARIZE_STATE)
            self.connection.execute(CREATE_PROJECT_SUMMARY_ROLLUP_PROJECT_INDEX)
            self.connection.execute(CREATE_PROJECT_SUMMARY_PERIODS)
            self.connection.execute(CREATE_PROJECT_SUMMARY_PERIODS_PROJECT_INDEX)
            self.connection.execute(CREATE_PROJECT_BASELINE_ROLLUP)
            self.connection.execute(CREATE_PROJECT_BASELINE_ROLLUP_PROJECT_INDEX)

    def get_state(self, *, tenant_id: str, project_id: str) -> dict[str, Any] | None:
        _require_scope(tenant_id=tenant_id, project_id=project_id)
        row = self.connection.execute(
            "SELECT summarize_to_wbs_level, last_summarized_at, record_revision "
            "FROM project_summarize_state WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        if row is None:
            return None
        return {
            "summarize_to_wbs_level": row[0],
            "last_summarized_on": row[1],
            "record_revision": int(row[2]),
        }

    def save_state(
        self,
        *,
        tenant_id: str,
        project_id: str,
        summarize_to_wbs_level: int | None,
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """Write the project's Summarize to WBS Level, CAS-guarded like every other register."""
        _require_scope(tenant_id=tenant_id, project_id=project_id)
        level = _int_or_none(summarize_to_wbs_level)
        current = self.connection.execute(
            "SELECT record_revision FROM project_summarize_state "
            "WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        revision = 0 if current is None else int(current[0])
        if expected_revision is not None and revision != int(expected_revision):
            raise ProjectSummaryError("SUMMARIZE_REVISION_CONFLICT")
        with self.connection:
            if current is None:
                self.connection.execute(
                    "INSERT INTO project_summarize_state (tenant_id, project_id, "
                    "summarize_to_wbs_level, last_summarized_at, record_revision) "
                    "VALUES (?, ?, ?, NULL, 1)",
                    (tenant_id, project_id, level),
                )
                revision = 1
            else:
                self.connection.execute(
                    "UPDATE project_summarize_state SET summarize_to_wbs_level=?, "
                    "record_revision=record_revision+1 WHERE tenant_id=? AND project_id=?",
                    (level, tenant_id, project_id),
                )
                revision += 1
        return {
            "summarize_to_wbs_level": level,
            "last_summarized_on": None,
            "record_revision": revision,
        }

    def replace_rows(
        self,
        *,
        tenant_id: str,
        project_id: str,
        rows: Iterable[Mapping[str, Any]],
        summarized_at: Any,
        expected_revision: int | None = None,
        summarize_to_wbs_level: int | None = None,
        period_modes: Iterable[str] | None = None,
        period_rows: Iterable[Mapping[str, Any]] | None = None,
        baseline_rows: Iterable[Mapping[str, Any]] | None = None,
        baseline_source_kind: str | None = None,
        baseline_source_id: str | None = None,
    ) -> dict[str, Any]:
        """Store one run's rollup, overwriting the previous values (Help's semantics).

        The whole project's rows are replaced inside one transaction so a reader never sees a
        half-rolled tree, and ``last_summarized_at`` moves in the same statement pair: "Last
        Summarized On" describes the register the dialog is showing, not the wall clock of a
        later read.

        ``summarize_to_wbs_level`` is carried on the same write because the ceiling and the roll
        are one action in Help: the dialog's "Summarize to WBS Level" box is read when the run
        starts and must land with the values the run computed. Storing it through ``save_state``
        first would bump ``record_revision`` twice for one click and make the caller's
        compare-and-set value meaningless.

        ``period_modes``/``period_rows`` carry the same run's spread half. One click is one
        revision, so the two registers are written in this transaction rather than by a second
        ``replace_periods`` call, which would bump the state row again. ``period_modes=None``
        leaves the spread register alone entirely — the shape a caller that never read the
        section gets; an empty list of modes writes no spreads and deletes nothing, which is
        ch. 11 printed p. 10's "the previously existing summary activity and resource spreads
        are not removed".

        ``baseline_rows``/``baseline_source_kind``/``baseline_source_id`` carry the same click's
        baseline half into ``project_baseline_rollup``, in the same transaction and therefore the same
        single revision bump. ``baseline_rows=None`` leaves that register standing, which is what a
        caller that never read the Project Baseline field gets; an empty list means the run did have a
        baseline half and it produced no rows, so the project's stored baseline rows are cleared with
        it — ``summarize_project`` never sends one, because a source that rolled nothing is not allowed
        to delete what a real source stored.
        """
        _require_scope(tenant_id=tenant_id, project_id=project_id)
        moment = _stamp(summarized_at)
        ceiling = _int_or_none(summarize_to_wbs_level)
        bound_baseline: list[tuple] | None = None
        if baseline_rows is not None:
            # Bound before the transaction opens, exactly as the Postgres twin binds its spreads: a
            # row naming a source the assignment register cannot hold must fail without erasing the
            # baseline rows a previous run stored.
            bound_baseline = bind_baseline_rows(
                baseline_rows,
                source_kind=baseline_source_kind,
                source_id=baseline_source_id,
            )
        materialized = []
        for row in rows:
            wbs_id = _text(row.get("wbs_id"))
            if wbs_id is None:
                raise ProjectSummaryError("INVALID_WBS_ID")
            level = _int_or_none(row.get("level"))
            if level is None:
                raise ProjectSummaryError("INVALID_WBS_LEVEL")
            materialized.append(
                (
                    wbs_id,
                    level,
                    _text(row.get("units")),
                    _text(row.get("actual_units")),
                    _text(row.get("remaining_units")),
                    _text(row.get("planned_cost")),
                    _text(row.get("actual_cost")),
                    _text(row.get("remaining_cost")),
                    _text(row.get("currency")),
                    1 if row.get("currency_mixed") else 0,
                    int(row.get("descendant_activity_count") or 0),
                )
            )
        seen = {row[0] for row in materialized}
        if len(seen) != len(materialized):
            raise ProjectSummaryError("DUPLICATE_WBS_ROW")

        state = self.connection.execute(
            "SELECT record_revision, summarize_to_wbs_level FROM project_summarize_state "
            "WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        revision = 0 if state is None else int(state[0])
        if expected_revision is not None and revision != int(expected_revision):
            raise ProjectSummaryError("SUMMARIZE_REVISION_CONFLICT")
        if ceiling is None and state is not None:
            # A run that does not name a ceiling keeps the project's stored one.
            ceiling = None if state[1] is None else int(state[1])

        with self.connection:
            self.connection.execute(
                "DELETE FROM project_summary_rollup WHERE tenant_id=? AND project_id=?",
                (tenant_id, project_id),
            )
            for row in materialized:
                self.connection.execute(
                    "INSERT INTO project_summary_rollup (tenant_id, project_id, wbs_id, level, "
                    "units, actual_units, remaining_units, planned_cost, actual_cost, "
                    "remaining_cost, currency, currency_mixed, descendant_activity_count, "
                    "summarized_at, schema_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        tenant_id,
                        project_id,
                        *row,
                        moment,
                        PROJECT_SUMMARY_SCHEMA_VERSION,
                    ),
                )
            if state is None:
                self.connection.execute(
                    "INSERT INTO project_summarize_state (tenant_id, project_id, "
                    "summarize_to_wbs_level, last_summarized_at, record_revision) "
                    "VALUES (?, ?, ?, ?, 1)",
                    (tenant_id, project_id, ceiling, moment),
                )
                revision = 1
            else:
                self.connection.execute(
                    "UPDATE project_summarize_state SET last_summarized_at=?, "
                    "summarize_to_wbs_level=?, record_revision=record_revision+1 "
                    "WHERE tenant_id=? AND project_id=?",
                    (moment, ceiling, tenant_id, project_id),
                )
                revision += 1
            baseline: dict[str, Any] | None = None
            if bound_baseline is not None:
                baseline = write_baseline_rows(
                    self.connection.execute,
                    placeholder="?",
                    tenant_id=tenant_id,
                    project_id=project_id,
                    bindings=bound_baseline,
                    moment=moment,
                )
            spreads: dict[str, Any] | None = None
            if period_modes is not None:
                spreads = apply_period_rows(
                    self.connection.execute,
                    placeholder="?",
                    tenant_id=tenant_id,
                    project_id=project_id,
                    modes=period_modes,
                    rows=() if period_rows is None else period_rows,
                    summarized_at=moment,
                )
        return {
            "rows_written": len(materialized),
            "summarized_at": moment,
            "record_revision": revision,
            "summarize_to_wbs_level": ceiling,
            "spreads_written": 0 if spreads is None else spreads["rows_written"],
            "period_modes_replaced": [] if spreads is None else spreads["modes_replaced"],
            "baseline_rows_written": 0 if baseline is None else baseline["rows_written"],
        }

    def replace_periods(
        self,
        *,
        tenant_id: str,
        project_id: str,
        modes: Iterable[str],
        rows: Iterable[Mapping[str, Any]],
        summarized_at: Any,
    ) -> dict[str, Any]:
        """Overwrite the selected modes' spreads on their own.

        A run that rolls and spreads in one click goes through ``replace_rows`` so the state row
        bumps once; this entry point is for a caller that only recomputes the spread half, and it
        deliberately leaves ``last_summarized_at`` and ``record_revision`` alone, because those
        describe the register Project Details > Settings shows.
        """

        _require_scope(tenant_id=tenant_id, project_id=project_id)
        with self.connection:
            return apply_period_rows(
                self.connection.execute,
                placeholder="?",
                tenant_id=tenant_id,
                project_id=project_id,
                modes=modes,
                rows=rows,
                summarized_at=summarized_at,
            )

    def remove_periods(
        self,
        *,
        tenant_id: str,
        project_id: str,
        modes: Iterable[str],
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """Delete the named modes' stored spreads — ch. 11 printed p. 10's manual removal.

        The state row is read for a compare-and-set and then left exactly as it was, the way
        ``replace_periods`` leaves it: "Last Summarized On" and ``record_revision`` describe the roll
        that "saves the new summary values to the project database" (ch. 11 printed p. 9 of 31), and a
        removal that erased rows a roll never wrote would otherwise redate that register or, worse,
        answer a stale read with a silent success. The
        guard is still worth having: a caller who read the register at revision 3 and is told the
        revision moved has seen a run it did not see, and its checkbox may now name rows that are
        fresh rather than orphaned.

        ``modes`` is required and is validated before anything is deleted, so an empty selection
        refuses with ``PERIOD_MODES_REQUIRED`` instead of clearing the project's whole spread register.
        """

        _require_scope(tenant_id=tenant_id, project_id=project_id)
        selected = bind_removal_modes(modes)
        state = self.connection.execute(
            "SELECT record_revision FROM project_summarize_state "
            "WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        revision = 0 if state is None else int(state[0])
        if expected_revision is not None and revision != int(expected_revision):
            raise ProjectSummaryError("SUMMARIZE_REVISION_CONFLICT")
        with self.connection:
            result = remove_period_rows(
                self.connection.execute,
                placeholder="?",
                tenant_id=tenant_id,
                project_id=project_id,
                modes=selected,
            )
        return {**result, "record_revision": revision}

    def list_rows(self, *, tenant_id: str, project_id: str) -> tuple[dict[str, Any], ...]:
        _require_scope(tenant_id=tenant_id, project_id=project_id)
        rows = self.connection.execute(
            "SELECT wbs_id, level, units, actual_units, remaining_units, planned_cost, "
            "actual_cost, remaining_cost, currency, currency_mixed, "
            "descendant_activity_count, summarized_at FROM project_summary_rollup "
            "WHERE tenant_id=? AND project_id=? ORDER BY level, wbs_id",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(
            {
                "wbs_id": row[0],
                "level": int(row[1]),
                "units": row[2],
                "actual_units": row[3],
                "remaining_units": row[4],
                "planned_cost": row[5],
                "actual_cost": row[6],
                "remaining_cost": row[7],
                "currency": row[8],
                "currency_mixed": bool(row[9]),
                "descendant_activity_count": int(row[10]),
                "summarized_at": row[11],
            }
            for row in rows
        )

    def list_baseline_rows(self, *, tenant_id: str, project_id: str) -> tuple[dict[str, Any], ...]:
        """The stored baseline half, shallowest node first, each row naming the source it came from."""

        _require_scope(tenant_id=tenant_id, project_id=project_id)
        rows = self.connection.execute(
            "SELECT wbs_id, level, baseline_activity_count, baseline_planned_start, "
            "baseline_planned_finish, baseline_budgeted_cost, currency, currency_mixed, "
            "source_kind, source_id, summarized_at FROM project_baseline_rollup "
            "WHERE tenant_id=? AND project_id=? ORDER BY level, wbs_id",
            (tenant_id, project_id),
        ).fetchall()
        return _baseline_view(rows)

    def clear_baseline_rows(
        self, *, tenant_id: str, project_id: str, source_id: str
    ) -> int:
        """BASE-001 — drop the baseline half that a deleted snapshot authored.

        ``project_baseline_rollup`` stores the source it rolled from, so a row whose ``source_id`` is a
        baseline that no longer exists would make the Project Baseline register claim a snapshot the
        project cannot show. The delete is narrow (only that source), the rows are re-creatable by the
        next Summarize run, and it does not bump the project revision because a rollup is derived
        register data, not plan data — the same reason ``write_baseline_rows`` overwrites in place.
        """

        _require_scope(tenant_id=tenant_id, project_id=project_id)
        if not isinstance(source_id, str) or not source_id.strip():
            raise ProjectSummaryError("BASELINE_ROLLUP_SOURCE_INVALID")
        with self.connection:
            cursor = self.connection.execute(
                "DELETE FROM project_baseline_rollup "
                "WHERE tenant_id=? AND project_id=? AND source_id=?",
                (tenant_id, project_id, source_id),
            )
            return int(cursor.rowcount or 0)

    def list_periods(
        self,
        *,
        tenant_id: str,
        project_id: str,
        mode: str | None = None,
        subject_kind: str | None = None,
        subject_id: str | None = None,
        limit: int = PERIOD_VIEW_LIMIT,
    ) -> tuple[dict[str, Any], ...]:
        """The stored spreads, oldest bucket first, bounded by ``limit``.

        The caller passes one more than it displays when it wants to report a cut honestly; the
        register itself imposes no hidden truncation beyond the ``limit`` it was given.
        """

        _require_scope(tenant_id=tenant_id, project_id=project_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ProjectSummaryError("INVALID_PERIOD_LIMIT", repr(limit))
        sql = (
            "SELECT mode, subject_kind, subject_id, period_key, interval, period_start,"
            " period_end, metric, value, currency, summarized_at FROM project_summary_periods"
            " WHERE tenant_id=? AND project_id=?"
        )
        params: list[Any] = [tenant_id, project_id]
        for column, value in (
            ("mode", mode),
            ("subject_kind", subject_kind),
            ("subject_id", subject_id),
        ):
            if value is not None:
                sql += f" AND {column}=?"
                params.append(value)
        sql += f" ORDER BY mode, subject_kind, subject_id, period_start, period_key, metric LIMIT {int(limit)}"
        rows = self.connection.execute(sql, params).fetchall()
        return tuple(
            {
                **{column: row[index] for index, column in enumerate(_PERIOD_COLUMNS)},
                "summarized_at": row[10],
            }
            for row in rows
        )


def build_project_summary_store(
    connection: sqlite3.Connection | None,
) -> SQLiteProjectSummaryStore | None:
    """The register's store, or ``None`` when the deployment has no SQLite connection.

    ``None`` is a real answer, the same way the leveling-log builder states it: the route then
    refuses a run with ``SUMMARIZE_STORE_UNAVAILABLE`` rather than reporting values it never
    saved.
    """
    if connection is None or not isinstance(connection, sqlite3.Connection):
        return None
    store = SQLiteProjectSummaryStore(connection)
    store.initialize()
    return store


__all__ = [
    "BASELINE_ROLLUP_SOURCES",
    "CREATE_PROJECT_BASELINE_ROLLUP",
    "CREATE_PROJECT_BASELINE_ROLLUP_PROJECT_INDEX",
    "CREATE_PROJECT_SUMMARIZE_STATE",
    "CREATE_PROJECT_SUMMARY_PERIODS",
    "CREATE_PROJECT_SUMMARY_PERIODS_PROJECT_INDEX",
    "CREATE_PROJECT_SUMMARY_ROLLUP",
    "PERIOD_METRICS",
    "PERIOD_SUBJECT_KINDS",
    "PERIOD_VIEW_LIMIT",
    "PROJECT_SUMMARY_SCHEMA_VERSION",
    "ProjectSummaryError",
    "ProjectSummaryStore",
    "SQLiteProjectSummaryStore",
    "SUMMARY_COLUMNS",
    "apply_baseline_rows",
    "apply_period_rows",
    "bind_baseline_rows",
    "bind_period_rows",
    "bind_removal_modes",
    "build_project_summary_store",
    "remove_period_rows",
    "write_period_rows",
]
