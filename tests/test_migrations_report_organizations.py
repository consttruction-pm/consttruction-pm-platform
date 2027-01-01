"""Step 43 gives an already-deployed database the report group and batch tables.

CB-15 added ``project_report_group`` and ``project_report_batch`` (Admin report
organization: nested groups plus the batch report register) by editing the body of
migration step 21, whose version every deployed database had already recorded.
``apply_migrations`` skips a recorded version, so the two tables were never created
there: the Reports window could not save a group, while a freshly created database
worked. The registry only converges an existing database through a new version, so
the DDL now rides on step 43 and step 21 keeps its recorded shape. This is the same
correction already made for the Admin Categories columns in step 32.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_report_organizations,
    apply_migrations,
)
from tests.test_migrations_financial_periods import (
    _LedgerConnection,
    _recording_connection,
)

# The relations the report organization surface reads on its first request.
_REGISTERS = (
    "CREATE TABLE IF NOT EXISTS project_report_group",
    "CREATE TABLE IF NOT EXISTS project_report_batch",
)

_STEP_NAME = "report-groups-and-batches"


def test_the_step_creates_both_registers_and_nothing_destructive() -> None:
    connection, statements = _recording_connection()

    _initialize_report_organizations(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    for relation in _REGISTERS:
        assert relation in sql, relation
    upper = sql.upper()
    for verb in ("INSERT INTO", "UPDATE ", "DELETE FROM", "DROP", "TRUNCATE"):
        assert verb not in upper, verb
    # A batch stores the ordered report ids it expands at run time, and a group
    # stores its parent so the tree the window draws survives a restart.
    assert "report_ids_json" in sql
    assert "parent_id" in sql


def test_the_step_is_registered_once_as_the_current_version() -> None:
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == _STEP_NAME]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == 43
    # Steps 48 to 64 (the global change, tracking-layout, leveling-log, OAuth
    # authorization server, proposals-idempotency and external-application registers, the AI
    # coaching-session register, the summarize store registers, the summarization-periods cell and the
    # summary register) now close the registry, and 65 to 73 append the estimation, status-update,
    # job-service, website-publisher, earned-value, notebook-note, website-graphics, website-report
    # and hosted-MCP project-selection registers behind them.
    # Steps 74 to 78 then add the website scheme-element columns, the append-only
    # AI usage ledger, the versioned CUBI Credits pricing catalog, the credit
    # settlement lifecycle that spends from it, and the shared-wallet allocations that
    # let a member spend from the owner's balance under caps.
    assert len(PRODUCTION_STEPS) == 86
    assert step.revision == 1
    assert step.run is _initialize_report_organizations
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_through_step_42_applies_the_new_registers() -> None:
    # This is the deployed-database case: every recorded step, including step 21
    # with the report tables missing from it, followed by the one new version.
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < 43
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert [step["version"] for step in report.applied] == [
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
    assert sorted(report.already_applied) == list(range(1, 43))
    sql = connection.statements()
    for relation in _REGISTERS:
        assert relation in sql, relation


def test_a_converged_database_does_not_replay_the_organization_registers() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    assert "project_report_group" not in connection.statements()
