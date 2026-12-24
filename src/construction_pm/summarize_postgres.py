"""PostgreSQL implementation of the Tools > Summarize register.

Mirrors :class:`SQLiteProjectSummaryStore` on the deployment's PostgreSQL connection: the same
three relations, the same overwrite semantics, the same one-revision-per-click rule. The business
rules live in ``summarize.py`` and ``summarize_persistence.py``; this module supplies only the
PostgreSQL DDL and parameter binding (``%s`` where SQLite binds ``?``, no ``executescript``, one
statement per ``execute``).

Why the deployment needs a twin at all: ``_build_project_summary_store`` used to answer ``None``
for anything but a ``sqlite3.Connection``, so the production composition mounted no store and
``POST /api/projects/<id>/p6/summarize`` answered ``503 SUMMARIZE_STORE_UNAVAILABLE`` on every
click. Help's whole sentence is "saves the new summary values to the project database", so on a
PostgreSQL deployment that promise needs a PostgreSQL register; the tables themselves arrive
through migration step 57 rather than through composition, exactly as the tracking-layout and
leveling-log registers did.

The caller-owned ``psycopg`` connection is never closed by the store, and a transaction the
caller already opened is reused rather than nested.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Iterable, Iterator, Mapping

from .summarize_persistence import (
    PERIOD_METRICS,
    PERIOD_SUBJECT_KINDS,
    PERIOD_VIEW_LIMIT,
    PROJECT_SUMMARY_SCHEMA_VERSION,
    ProjectSummaryError,
    ProjectSummaryStore,
    _baseline_view,
    _int_or_none,
    _require_scope,
    _stamp,
    _text,
    bind_baseline_rows,
    bind_period_rows,
    bind_removal_modes,
    remove_period_rows,
    write_baseline_rows,
    write_period_rows,
)

def _driver_available() -> bool:  # the driver is looked up here, not imported at module scope
    import importlib.util  # psycopg measured 2.13 s; the record carries the chain and the numbers

    return importlib.util.find_spec("psycopg") is not None


# ``schema_version`` stays text and the money stays text: P6 stores an assignment's cost as a
# string (p6_resource_assignment_repository.py:231-232) and the rollup adds it as Decimal, so a
# numeric column would round the very values the register exists to keep exact.
_PG_SCHEMA: tuple[str, ...] = (
    """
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
    """,
    """
    CREATE TABLE IF NOT EXISTS project_summarize_state (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        summarize_to_wbs_level INTEGER,
        last_summarized_at TEXT,
        record_revision INTEGER NOT NULL DEFAULT 0,
        schema_version TEXT NOT NULL DEFAULT '1',
        PRIMARY KEY (tenant_id, project_id)
    )
    """,
    """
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
    """,
    "CREATE INDEX IF NOT EXISTS idx_project_summary_rollup_project"
    " ON project_summary_rollup (tenant_id, project_id, level)",
    "CREATE INDEX IF NOT EXISTS idx_project_summary_periods_project"
    " ON project_summary_periods (tenant_id, project_id, mode, subject_kind, period_key)",
)

# The register's own name, so a deployment can report which half of the summarize family failed
# to converge without reading the store's source.
SUMMARIZE_REGISTER = "project_summary_register"

# Step 59's objects, kept out of ``_PG_SCHEMA`` for the same reason the baseline role widening stayed
# out of step 46's body: a database already recorded through step 57 never re-runs it, so anything
# added to that tuple would be a statement the deployment stops emitting. The DDL is the SQLite
# store's own ``CREATE_PROJECT_BASELINE_ROLLUP`` in PostgreSQL spelling.
_PG_BASELINE_SCHEMA: tuple[str, ...] = (
    """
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
    """,
    "CREATE INDEX IF NOT EXISTS idx_project_baseline_rollup_project"
    " ON project_baseline_rollup (tenant_id, project_id, level)",
)


class PostgresProjectSummaryStore(ProjectSummaryStore):
    """The summary rollup, the project's settings, and the stored spreads on PostgreSQL."""

    def __init__(self, connection: Any) -> None:
        if not _driver_available():
            raise ProjectSummaryError("POSTGRES_DRIVER_UNAVAILABLE")
        self.connection = connection

    def initialize(self) -> None:
        """Create the register, statement by statement and idempotently.

        Called from migration step 57, which owns the surrounding transaction, so this never
        commits — the same shape the tracking-layout and leveling-log registers use. Every
        statement is ``IF NOT EXISTS``, so a boot onto a converged database is a no-op.
        """

        for statement in _PG_SCHEMA:
            self.connection.execute(statement)

    def initialize_baseline_register(self) -> None:
        """Give a converged deployment the baseline half of the same command (step 59).

        Ch. 11 printed p. 11 of 31 makes the Project Baseline field an input to Summarize, so a
        deployment that can store a rollup but not the baseline rollup it summarizes against is only
        half mounted. Separate from ``initialize()`` because that method is step 57's recorded body:
        a database already through it never re-runs it, and adding statements there would silently
        skip the new relation on every deployed database. Idempotent and schema-only, like the rest.
        """

        for statement in _PG_BASELINE_SCHEMA:
            self.connection.execute(statement)

    # -- reads ------------------------------------------------------------
    def get_state(self, *, tenant_id: str, project_id: str) -> dict[str, Any] | None:
        _require_scope(tenant_id=tenant_id, project_id=project_id)
        row = self.connection.execute(
            "SELECT summarize_to_wbs_level, last_summarized_at, record_revision"
            " FROM project_summarize_state WHERE tenant_id = %s AND project_id = %s",
            (tenant_id, project_id),
        ).fetchone()
        if row is None:
            return None
        return {
            "summarize_to_wbs_level": None if row[0] is None else int(row[0]),
            "last_summarized_on": row[1],
            "record_revision": int(row[2]),
        }

    def list_rows(self, *, tenant_id: str, project_id: str) -> tuple[dict[str, Any], ...]:
        _require_scope(tenant_id=tenant_id, project_id=project_id)
        rows = self.connection.execute(
            "SELECT wbs_id, level, units, actual_units, remaining_units, planned_cost,"
            " actual_cost, remaining_cost, currency, currency_mixed,"
            " descendant_activity_count, summarized_at FROM project_summary_rollup"
            " WHERE tenant_id = %s AND project_id = %s ORDER BY level, wbs_id",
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
        """The stored baseline half, in the SQLite store's own row shape."""

        _require_scope(tenant_id=tenant_id, project_id=project_id)
        rows = self.connection.execute(
            "SELECT wbs_id, level, baseline_activity_count, baseline_planned_start,"
            " baseline_planned_finish, baseline_budgeted_cost, currency, currency_mixed,"
            " source_kind, source_id, summarized_at FROM project_baseline_rollup"
            " WHERE tenant_id = %s AND project_id = %s ORDER BY level, wbs_id",
            (tenant_id, project_id),
        ).fetchall()
        return _baseline_view(rows)

    def clear_baseline_rows(
        self, *, tenant_id: str, project_id: str, source_id: str
    ) -> int:
        """BASE-001 — the SQLite store's narrow rollup delete, so a deployment refuses identically."""

        _require_scope(tenant_id=tenant_id, project_id=project_id)
        if not isinstance(source_id, str) or not source_id.strip():
            raise ProjectSummaryError("BASELINE_ROLLUP_SOURCE_INVALID")
        with self._transaction():
            cursor = self.connection.execute(
                "DELETE FROM project_baseline_rollup"
                " WHERE tenant_id = %s AND project_id = %s AND source_id = %s",
                (tenant_id, project_id, source_id),
            )
            return int(getattr(cursor, "rowcount", 0) or 0)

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
        _require_scope(tenant_id=tenant_id, project_id=project_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ProjectSummaryError("INVALID_PERIOD_LIMIT", repr(limit))
        sql = (
            "SELECT mode, subject_kind, subject_id, period_key, interval, period_start,"
            " period_end, metric, value, currency, summarized_at FROM project_summary_periods"
            " WHERE tenant_id = %s AND project_id = %s"
        )
        params: list[Any] = [tenant_id, project_id]
        for column, value in (
            ("mode", mode),
            ("subject_kind", subject_kind),
            ("subject_id", subject_id),
        ):
            if value is not None:
                sql += " AND " + column + " = %s"
                params.append(value)
        sql += " ORDER BY mode, subject_kind, subject_id, period_start, period_key, metric LIMIT %s"
        params.append(int(limit))
        rows = self.connection.execute(sql, params).fetchall()
        columns = (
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
        return tuple(
            {**{name: row[index] for index, name in enumerate(columns)}, "summarized_at": row[10]}
            for row in rows
        )

    # -- writes -----------------------------------------------------------
    def save_state(
        self,
        *,
        tenant_id: str,
        project_id: str,
        summarize_to_wbs_level: int | None,
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        _require_scope(tenant_id=tenant_id, project_id=project_id)
        level = _int_or_none(summarize_to_wbs_level)
        with self._transaction():
            current = self.connection.execute(
                "SELECT record_revision FROM project_summarize_state"
                " WHERE tenant_id = %s AND project_id = %s",
                (tenant_id, project_id),
            ).fetchone()
            revision = 0 if current is None else int(current[0])
            if expected_revision is not None and revision != int(expected_revision):
                raise ProjectSummaryError("SUMMARIZE_REVISION_CONFLICT")
            if current is None:
                self.connection.execute(
                    "INSERT INTO project_summarize_state (tenant_id, project_id,"
                    " summarize_to_wbs_level, last_summarized_at, record_revision)"
                    " VALUES (%s, %s, %s, NULL, 1)",
                    (tenant_id, project_id, level),
                )
                revision = 1
            else:
                self.connection.execute(
                    "UPDATE project_summarize_state SET summarize_to_wbs_level = %s,"
                    " record_revision = record_revision + 1"
                    " WHERE tenant_id = %s AND project_id = %s",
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
        """Replace one project's rollup, and its spreads when the caller names the modes.

        The baseline half follows the same one-click-one-revision rule as on SQLite, so it is written
        here rather than through a separate call, and it is bound before the transaction opens for the
        same reason the spread rows are: a malformed source must not leave the register half-replaced
        inside a transaction this store does not own.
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
        if len({row[0] for row in materialized}) != len(materialized):
            raise ProjectSummaryError("DUPLICATE_WBS_ROW")
        # Spread rows are bound before the transaction opens, so a malformed bucket cannot
        # leave the rollup half-replaced inside a transaction the caller owns.
        bound_baseline: list[tuple] | None = None
        if baseline_rows is not None:
            bound_baseline = bind_baseline_rows(
                baseline_rows,
                source_kind=baseline_source_kind,
                source_id=baseline_source_id,
            )
        prepared: tuple[list[str], list[tuple]] | None = None
        if period_modes is not None:
            prepared = bind_period_rows(
                modes=period_modes, rows=() if period_rows is None else period_rows
            )
        with self._transaction():
            state = self.connection.execute(
                "SELECT record_revision, summarize_to_wbs_level FROM project_summarize_state"
                " WHERE tenant_id = %s AND project_id = %s",
                (tenant_id, project_id),
            ).fetchone()
            revision = 0 if state is None else int(state[0])
            if expected_revision is not None and revision != int(expected_revision):
                raise ProjectSummaryError("SUMMARIZE_REVISION_CONFLICT")
            if ceiling is None and state is not None:
                ceiling = None if state[1] is None else int(state[1])
            self.connection.execute(
                "DELETE FROM project_summary_rollup WHERE tenant_id = %s AND project_id = %s",
                (tenant_id, project_id),
            )
            for row in materialized:
                self.connection.execute(
                    "INSERT INTO project_summary_rollup (tenant_id, project_id, wbs_id, level,"
                    " units, actual_units, remaining_units, planned_cost, actual_cost,"
                    " remaining_cost, currency, currency_mixed, descendant_activity_count,"
                    " summarized_at, schema_version)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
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
                    "INSERT INTO project_summarize_state (tenant_id, project_id,"
                    " summarize_to_wbs_level, last_summarized_at, record_revision)"
                    " VALUES (%s, %s, %s, %s, 1)",
                    (tenant_id, project_id, ceiling, moment),
                )
                revision = 1
            else:
                self.connection.execute(
                    "UPDATE project_summarize_state SET last_summarized_at = %s,"
                    " summarize_to_wbs_level = %s, record_revision = record_revision + 1"
                    " WHERE tenant_id = %s AND project_id = %s",
                    (moment, ceiling, tenant_id, project_id),
                )
                revision += 1
            baseline: dict[str, Any] | None = None
            if bound_baseline is not None:
                baseline = write_baseline_rows(
                    self.connection.execute,
                    placeholder="%s",
                    tenant_id=tenant_id,
                    project_id=project_id,
                    bindings=bound_baseline,
                    moment=moment,
                )
            spreads: dict[str, Any] | None = None
            if prepared is not None:
                spreads = self._apply_periods(
                    tenant_id=tenant_id,
                    project_id=project_id,
                    modes=prepared[0],
                    bindings=prepared[1],
                    moment=moment,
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
        _require_scope(tenant_id=tenant_id, project_id=project_id)
        moment = _stamp(summarized_at)
        selected, bindings = bind_period_rows(modes=modes, rows=rows)
        with self._transaction():
            return self._apply_periods(
                tenant_id=tenant_id,
                project_id=project_id,
                modes=selected,
                bindings=bindings,
                moment=moment,
            )

    def remove_periods(
        self,
        *,
        tenant_id: str,
        project_id: str,
        modes: Iterable[str],
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """The SQLite store's ``remove_periods`` on the deployment's PostgreSQL connection.

        Same rules, same statements, ``%s`` where SQLite binds ``?``: ch. 11 printed p. 10's manual
        removal cannot depend on which engine the deployment runs, or a PostgreSQL site would have the
        orphan spreads Help says stand while having no way to clear them. The state row is read for the
        compare-and-set and not written, and the deletes run inside one transaction so a reader never
        sees one mode gone and the next still standing.
        """

        _require_scope(tenant_id=tenant_id, project_id=project_id)
        selected = bind_removal_modes(modes)
        state = self.connection.execute(
            "SELECT record_revision FROM project_summarize_state"
            " WHERE tenant_id = %s AND project_id = %s",
            (tenant_id, project_id),
        ).fetchone()
        revision = 0 if state is None else int(state[0])
        if expected_revision is not None and revision != int(expected_revision):
            raise ProjectSummaryError("SUMMARIZE_REVISION_CONFLICT")
        with self._transaction():
            result = remove_period_rows(
                self.connection.execute,
                placeholder="%s",
                tenant_id=tenant_id,
                project_id=project_id,
                modes=selected,
            )
        return {**result, "record_revision": revision}

    def _apply_periods(
        self,
        *,
        tenant_id: str,
        project_id: str,
        modes: list[str],
        bindings: list[tuple],
        moment: str,
    ) -> dict[str, Any]:
        """The spread half of one run, on the SQLite engine's own row and mode rules.

        ``bind_period_rows``/``write_period_rows`` are shared with the SQLite store so the two
        deployments cannot disagree about what a legal bucket is, or about which modes a run may
        overwrite.
        """

        return write_period_rows(
            self.connection.execute,
            placeholder="%s",
            tenant_id=tenant_id,
            project_id=project_id,
            modes=modes,
            bindings=bindings,
            moment=moment,
        )

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        caller_owns = (
            self.connection.info.transaction_status != 0
            if hasattr(self.connection, "info")
            else False
        )
        if caller_owns:
            yield
            return
        with self.connection.transaction():
            yield


def summarize_register_status(connection: Any) -> dict[str, Any]:
    """Which of the three relations a deployment actually has, for a probe or a witness.

    Read-only and non-throwing: an absent register is reported as absent, which is the
    difference between a deployment that can summarize and one that answers 503.
    """

    present: dict[str, Any] = {}
    for relation in ("project_summary_rollup", "project_summarize_state", "project_summary_periods"):
        row = connection.execute(
            "SELECT to_regclass(current_schema() || '.' || %s)", (relation,)
        ).fetchone()
        present[relation] = bool(row and row[0])
    return {"register": SUMMARIZE_REGISTER, "relations": present, "complete": all(present.values())}


__all__ = [
    "PERIOD_METRICS",
    "PERIOD_SUBJECT_KINDS",
    "PostgresProjectSummaryStore",
    "SUMMARIZE_REGISTER",
    "summarize_register_status",
]
