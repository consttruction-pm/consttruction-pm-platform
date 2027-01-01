"""Step 32 converges an already-migrated database on the Admin Categories columns.

The Admin Categories surface (G57530-01 §5) stores a category hierarchy, the
per-tab view columns and the WBS category name in three new columns. Their DDL
was written into ``PostgresAdministrationStore.initialize()``, which migration
step 27 already recorded on every deployed database, so the ALTERs never ran
there: the preview deployment answered ``GET /administration/preferences``,
``/administration/dictionaries`` and ``/administration/categories`` with
``ADMIN_REQUEST_INVALID`` while a freshly created database worked. Step 32 exists
so an existing database reaches the same shape, and these tests pin that it does
it without replaying any recorded step.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_administration_categories,
    apply_migrations,
)

# The columns the Administration reads select on every request.
_NEW_COLUMNS = (
    "project_administration_preferences ADD COLUMN IF NOT EXISTS wbs_category_name",
    "project_administration_dictionary ADD COLUMN IF NOT EXISTS parent_entry_id",
    "project_administration_dictionary ADD COLUMN IF NOT EXISTS attributes",
)


class _LedgerConnection:
    """Answers the ledger and catalog reads ``apply_migrations`` performs."""

    def __init__(self, recorded: list[tuple[int, str, str, None]]) -> None:
        self.recorded = recorded
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params=()):
        self.calls.append((sql, tuple(params)))
        statement = " ".join(sql.split())
        if statement.startswith(
            "SELECT version, name, checksum, structure_hash, step_revision FROM cubi_schema_migration"
        ):
            return _Result(list(self.recorded))
        if statement.startswith(
            "SELECT table_name, column_name, data_type, is_nullable"
        ):
            return _Result([])
        return _Result()

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


def _recording_connection() -> tuple[object, list[str]]:
    """A connection that records only the DDL a step body emits."""

    statements: list[str] = []

    class _Connection:
        def execute(self, sql: str, params=()):
            statements.append(sql)
            return _Result()

    return _Connection(), statements


def test_the_categories_step_widens_the_administration_tables_in_place() -> None:
    connection, statements = _recording_connection()

    _initialize_administration_categories(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    for column in _NEW_COLUMNS:
        assert column in sql, column
    # The step is schema only: renaming stored values is a write, not a migration.
    assert "INSERT INTO project_administration" not in sql
    assert "UPDATE project_administration" not in sql
    assert "DELETE FROM project_administration" not in sql
    for table in (
        "project_administration_preferences",
        "project_administration_dictionary",
        "project_administration_audit",
        "project_administration_idempotency",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql


def test_the_step_is_registered_once_after_the_security_profiles_step() -> None:
    # Admin > Users took version 33 and Admin > Currencies version 34 when those
    # windows shipped, so this registry test addresses the categories step by
    # version instead of assuming it is last.
    step = PRODUCTION_STEPS[31]
    assert step.version == 32
    assert step.name == "project-administration-categories"
    assert step.run is _initialize_administration_categories
    assert [entry.name for entry in PRODUCTION_STEPS].count(
        "project-administration-categories"
    ) == 1
    # Re-running a recorded step is not how this registry converges; the new
    # columns ride on their own version so step 27 keeps its recorded checksum.
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_up_to_step_31_applies_the_pending_steps() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < 32
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # Steps 33 (the Admin > Users directory), 34 (the Admin Currencies store), 35
    # (the financial period and calendar registers), 36 (the consent notice
    # register), 37 (the General tab columns), 38 (the Options-tab document
    # security column), 39 (the Options-tab Exception Site List), 40 (the printed
    # Password Policy default), 41 (the Options-tab Online Help pair), 42 (the
    # Industry-tab choice), 43 (the report group and batch registers), 44 (the
    # account types and the collaboration grant columns), 45 (the universal AI
    # gateway registry), 46 (the stored-baseline registers), 47 (the identity
    # account-type columns), 48 (the global change registers), 49 (the tracking-layout
    # register), 50 (the leveling-log register), 51 (the OAuth authorization server), 52
    # (the proposals idempotency column), 53 (the external-application dictionary), 54 (the AI
    # coaching-session register), 55 (the summarize store registers), 56 (the Admin Preferences
    # summarization-periods cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) and 67 (the Job Services register), 68 (the project website publisher register), 69 (the Admin earned-value defaults cell) then 70 (the stored notebook-note register) are pending too, and the registry runs the
    # steps in version order, so a boot past step 31 converges on all forty-six (46 pending versions, counted from the list below).
    assert [step["version"] for step in report.applied] == [
        32,
        33,
        34,
        35,
        36,
        37,
        38,
        39,
        40,
        41,
        42,
        43,
        44,
        45,
        46,
        47,
        48,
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
    assert report.drift is None, report.drift
    assert sorted(report.already_applied) == list(range(1, 32))
    sql = connection.statements()
    for column in _NEW_COLUMNS:
        assert column in sql, column
    assert "CREATE TABLE IF NOT EXISTS project_administration_currency" in sql
    # Step 40 moves only the column default of the password policy flag (ch.14 printed
    # p.72 marks the checkbox by default). It rewrites no stored row, because a stored 0
    # is exactly what an administrator who cleared the box leaves behind.
    assert "ALTER COLUMN password_policy_enabled SET DEFAULT 1" in sql
    assert "UPDATE project_administration_preferences" not in sql
    # Step 41 adds the two Online Help columns of ch. 12 printed p. 8 / ch. 14 printed
    # p. 108, and the URL column arrives holding the URL the page prints as the default so
    # a deployed project's Help menu still points at the hosted copy.
    assert "ADD COLUMN IF NOT EXISTS online_help_url" in sql
    assert "'http://docs.oracle.com/cd/E63417_01_01/client_help/'" in sql
    assert "ADD COLUMN IF NOT EXISTS online_help_f1_enabled INTEGER NOT NULL DEFAULT 0" in sql
    # Step 42 adds the Industry tab's stored choice (ch. 12 printed p. 9, ch. 14 printed
    # p. 91). Neither page prints a starting industry, so the column converges on ''.
    assert "ADD COLUMN IF NOT EXISTS industry_type TEXT NOT NULL DEFAULT ''" in sql
    # Step 43 carries the report group and batch registers. CB-15 first wrote their
    # DDL into step 21, which this database had already recorded, so the tables were
    # never created here; the new version is what converges an old database.
    assert "CREATE TABLE IF NOT EXISTS project_report_group" in sql
    assert "CREATE TABLE IF NOT EXISTS project_report_batch" in sql
    # Step 70 gives a deployed database the notebook row that ch. 14 printed p. 67 of 68
    # writes and the Activity Details tab reads. Additive only: the table and its subject
    # index arrive, no stored row is read, rewritten or dropped.
    assert (
        "CREATE TABLE IF NOT EXISTS project_administration_notebook_note" in sql
    )
    assert "CREATE INDEX IF NOT EXISTS admin_notebook_note_subject" in sql


def test_a_database_at_the_current_step_stays_converged_on_the_next_boot() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    # Nothing is re-run, so an idle boot cannot rewrite the dictionary tables.
    assert "ALTER TABLE project_administration_dictionary" not in connection.statements()
    assert "project_report_group" not in connection.statements()
