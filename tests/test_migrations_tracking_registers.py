"""Steps 49 and 50 give a deployed database the tracking-layout and leveling-log registers.

Help v26 makes both stored. G57535-02 ch.8 "Tracking Projects" lists "Save a tracking
layout", "Open a tracking layout", "Share a layout with other users", "Export a tracking
layout", "Import a tracking layout" and "Delete a tracking layout" as procedures (printed
pp. 2-3), and TRK-002's own clauses -- "Hide or show the top window in a tracking layout",
"Hide or show the bottom window in a tracking layout", "Filter a tracking layout", "Group
and sort a tracking layout using standard settings", "Change the display timeperiod for a
timescaled tracking layout" (printed pp. 3-8) -- are properties of that saved document.
G57535-02 ch.6 makes a leveling run something the product records ("record your leveling
results in a log file", index 301), which the window reads back after the schedule has
been re-leveled.

Both stores already carried idempotent ``initialize()`` methods and only the SQLite branch
of route composition ever called them, so a Postgres-backed deployment had neither
relation: the layout routes were absent and the leveling provider ran with no recorder.
Mounting them without these steps would have turned every save into a missing-relation
failure, which is why the DDL and the mount land together.

These tests pin that both steps converge such a database, that they are schema-only, and
that an idle boot never replays them onto a deployment whose layouts and logs are already
stored.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_leveling_log_register,
    _initialize_tracking_layout_register,
    apply_migrations,
)

# The relations the two registers touch on the first request, per each store's
# ``initialize()``.
_REGISTERS = (
    "CREATE TABLE IF NOT EXISTS tracking_layouts",
    "CREATE TABLE IF NOT EXISTS tracking_layout_revisions",
    "CREATE TABLE IF NOT EXISTS leveling_logs",
)

# The indexes correctness depends on rather than merely benefiting from: one name per
# owner (p.374's Save dialog offers a named layout, and two owners may each keep their own
# "Night"), and one row per leveling run identity (a resubmitted run must replay, not
# duplicate).
_ORDERING = (
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_tracking_layouts_name",
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_leveling_logs_run",
    "CREATE INDEX IF NOT EXISTS ix_tracking_layouts_visible",
    "CREATE INDEX IF NOT EXISTS ix_leveling_logs_recent",
    "CREATE INDEX IF NOT EXISTS ix_leveling_logs_verdict",
)


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _RecordingConnection:
    """Records only the DDL a step body emits."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        return _Result()

    def text(self) -> str:
        return "\n".join(self.statements)


class _LedgerConnection:
    """Answers the ledger and catalog reads ``apply_migrations`` performs.

    The ledger rows are projected onto whichever columns the reader asked for. Main's boot-DDL
    removal (PR #2362) added ``step_revision`` to the ledger ``SELECT``, and a fake pinned to the
    old column list answers nothing -- which ``apply_migrations`` reads as an empty history and
    silently re-runs every step, failing far from the cause. Projecting keeps the guard honest:
    the test still asserts exactly which steps apply.
    """

    _COLUMNS = {
        "version": 0,
        "name": 1,
        "checksum": 2,
        "structure_hash": 3,
        "step_revision": 4,
        "body_hash": 5,
    }

    def __init__(self, recorded: list[tuple[int, str, str, None, int, str]]) -> None:
        self.recorded = recorded
        self.calls: list[tuple[str, tuple]] = []

    def _ledger_row(self, statement: str, entry: tuple) -> tuple:
        selected = statement[len("SELECT ") :].split(" FROM")[0].split(",")
        row = []
        for column in selected:
            key = column.strip()
            assert key in self._COLUMNS, f"ledger reader asked for an unmodelled column: {key}"
            row.append(entry[self._COLUMNS[key]])
        return tuple(row)

    def execute(self, sql: str, params=()):
        self.calls.append((sql, tuple(params)))
        statement = " ".join(sql.split())
        if statement.startswith("SELECT ") and "FROM cubi_schema_migration" in statement:
            return _Result([self._ledger_row(statement, entry) for entry in self.recorded])
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Result([])
        return _Result()

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


def _step_by_name(name: str):
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == name]
    assert len(matches) == 1, [entry.name for entry in matches]
    return matches[0]


def test_the_steps_create_the_registers_and_nothing_else() -> None:
    connection = _RecordingConnection()

    _initialize_tracking_layout_register(connection)  # type: ignore[arg-type]
    _initialize_leveling_log_register(connection)  # type: ignore[arg-type]

    sql = connection.text()
    for relation in _REGISTERS + _ORDERING:
        assert relation in sql, relation
    # Schema only: converging a database must not rewrite a saved layout or a recorded
    # run. Stated as a claim about every statement's own verb, which is stronger than a
    # substring scan and cannot trip on a register's legitimate ``updated_at`` column.
    verbs = [statement.strip().upper().split()[0] for statement in connection.statements]
    assert set(verbs) == {"CREATE"}, verbs
    for statement in connection.statements:
        assert statement.strip().upper().startswith("CREATE"), statement
    joined = " ".join(sql.upper().split())
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined


def test_the_steps_are_statement_by_statement_and_portable() -> None:
    """psycopg has no ``executescript`` and binds ``%s``, never ``?``."""

    connection = _RecordingConnection()

    _initialize_tracking_layout_register(connection)  # type: ignore[arg-type]
    _initialize_leveling_log_register(connection)  # type: ignore[arg-type]

    for statement in connection.statements:
        assert "?" not in statement, statement
        assert ";" not in statement.strip(), statement
        assert "COLLATE NOCASE" not in statement.upper(), statement
    # Case- and space-insensitive names are folded by the register itself (``name_key``),
    # which is the only reason the same DDL works on both engines.
    assert "name_key" in connection.text()


def test_both_steps_are_registered_near_the_tail_of_a_contiguous_registry() -> None:
    tracking = _step_by_name("tracking-layout-register")
    leveling = _step_by_name("leveling-log-register")

    assert tracking.version == 49
    assert tracking.run is _initialize_tracking_layout_register
    assert tracking.revision == 1
    assert leveling.version == 50
    assert leveling.run is _initialize_leveling_log_register
    assert leveling.revision == 1
    # Step 51 (the OAuth authorization server) follows these two, so the registry
    # tail is not closed by the leveling step.
    assert PRODUCTION_STEPS[-1].version > leveling.version
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_through_the_global_change_step_applies_both_registers() -> None:
    recorded = [
        # The fourth slot is ``structure_hash`` (the reader tolerates None) and the fifth is the
        # recorded ``step_revision``, which the ledger reader now selects.
        (entry.version, entry.name, entry.checksum, None, entry.revision, entry.body_hash)
        for entry in PRODUCTION_STEPS
        if entry.version < 49
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # Steps 49 (the tracking-layout register), 50 (the leveling-log register),
    # 51 (the OAuth authorization server), 52 (the proposals idempotency column), 53 (the
    # external-application dictionary), 54 (the AI coaching-session register), 55 (the summarize store
    # registers), 56 (the Admin Preferences summarization-periods cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) all
    # follow the global change step, and the registry runs in version order.
    assert [step["version"] for step in report.applied] == [
        49,
        50,
        51,
        52,
        53,
        54,
        55,
        56,
        57,
        58,
        59,
        60,
        61,
        62,
        63,
        64,
        65,
        66,
        67,
        68,
        69,
        70,
        71,
        72,
        73,
        74,
        75,
        76,
        77,
        78,
        79,
        80,
        81,
        82,
        83,
        84,
        85,
        86,
        ]
    assert [step["name"] for step in report.applied] == [
        "tracking-layout-register",
        "leveling-log-register",
        "oauth-authorization-server",
        "ai-action-idempotency-column",
        # Steps 53 (the external-application dictionary), 54 (the AI coaching-session store),
        # 55 (the summarize-store registers), 56 (the Admin Preferences summarization-periods
        # cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) also follow.
        "external-application-dictionary",
        "ai-coaching-session-store",
        "summarize-store-registers",
        "project-administration-summarize-periods",
        "project-summary-register",
        "baseline-current-project-source",
        "summary-baseline-register",
        "field-operation-register",
        "change-claim-register",
        "procurement-register",
        "project-checker-register",
        "drift-settlement-register",
        "top-down-estimation-register",
        "status-update-register",
        "job-service-register",
        "project-website-publisher",
        "admin-earned-value-defaults",
        "notebook-note-store",
        "project-website-graphics-columns",
        "project-website-report-columns",
        "mcp-project-selection-register",
        "project-website-scheme-elements",
        "identity-self-registered-account",
        "ai-usage-ledger",
        "ai-credit-pricing",
        "ai-credit-settlement",
        "ai-credit-sharing",
        "portfolio-selection-session-table",
        "scenario-reflection-registers",
        "apply-actuals-registers",
        "update-progress-register",
        "constraint-register",
        "resource-assignment-progress-columns",
        "expense-register-cost-columns",
        ]
    assert report.drift is None, report.drift
    assert sorted(report.already_applied) == list(range(1, 49))
    sql = connection.statements()
    for relation in _REGISTERS + _ORDERING:
        assert relation in sql, relation


def test_a_converged_database_does_not_replay_the_registers() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision, entry.body_hash)
        for entry in PRODUCTION_STEPS
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    # Nothing is re-run, so an idle boot cannot disturb a saved layout or a log row.
    sql = connection.statements()
    assert "tracking_layouts" not in sql
    assert "leveling_logs" not in sql
