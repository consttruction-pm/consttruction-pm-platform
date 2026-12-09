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

Like ``leveling_log_persistence.py``, the store borrows the deployment's SQLite connection and
``initialize()`` is ``IF NOT EXISTS``: a deployment without a SQLite connection simply has no
summarize store, and then the route refuses the run with ``SUMMARIZE_STORE_UNAVAILABLE``
instead of pretending the values were saved.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Protocol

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
    ) -> dict[str, Any]: ...  # pragma: no cover - protocol

    def list_rows(self, *, tenant_id: str, project_id: str) -> tuple[dict[str, Any], ...]: ...  # pragma: no cover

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
        """
        _require_scope(tenant_id=tenant_id, project_id=project_id)
        moment = _stamp(summarized_at)
        ceiling = _int_or_none(summarize_to_wbs_level)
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
        return {
            "rows_written": len(materialized),
            "summarized_at": moment,
            "record_revision": revision,
            "summarize_to_wbs_level": ceiling,
        }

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
    "CREATE_PROJECT_SUMMARIZE_STATE",
    "CREATE_PROJECT_SUMMARY_ROLLUP",
    "PROJECT_SUMMARY_SCHEMA_VERSION",
    "ProjectSummaryError",
    "ProjectSummaryStore",
    "SQLiteProjectSummaryStore",
    "SUMMARY_COLUMNS",
    "build_project_summary_store",
]
