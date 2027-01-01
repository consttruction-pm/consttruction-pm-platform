"""Step 36 gives a deployed database the consent notice register.

G57535-02 keeps the two halves of Admin, Admin Preferences that Unit 5 implements
in one dialog box: the Consent Notice tab stores the message and the Enable
Consent Notice flag of each of the five printed types (ch.12 printed p.2, ch.14
printed p.38) and the Status of User Acceptance tab reads the answers back per
type (ch.12 printed p.3, ch.14 printed p.168). Their DDL lives in the
administration store's idempotent ``initialize()``, and no recorded step created
them, so an already-deployed database answers ``/administration/consent/notices``
with a missing relation instead of the five types the tab must list. These tests
pin that step 36 converges such a database without replaying any recorded step.
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_consent_notices,
    apply_migrations,
)
from tests.test_migrations_financial_periods import (
    _LedgerConnection,
    _recording_connection,
)

# Every relation the Consent Notice and Status of User Acceptance tabs read.
_REGISTERS = (
    "CREATE TABLE IF NOT EXISTS project_administration_consent_notice",
    "CREATE TABLE IF NOT EXISTS project_administration_consent_acceptance",
)


def test_the_step_creates_both_consent_registers_and_nothing_destructive() -> None:
    connection, statements = _recording_connection()

    _initialize_consent_notices(connection)  # type: ignore[arg-type]

    sql = "\n".join(statements)
    for relation in _REGISTERS:
        assert relation in sql, relation
    upper = sql.upper()
    for verb in ("INSERT INTO", "UPDATE ", "DELETE FROM", "DROP", "TRUNCATE"):
        assert verb not in upper, verb
    # The answer row carries the text version it was given, which is what makes
    # the re-prompt rule of ch.14 printed p.38 storable.
    assert "accepted_text_hash" in sql


def test_the_step_is_registered_once_after_the_financial_period_step() -> None:
    matches = [
        entry for entry in PRODUCTION_STEPS if entry.name == "project-administration-consent-notices"
    ]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == 36
    assert step.run is _initialize_consent_notices
    assert step.revision == 1
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_a_database_recorded_through_the_financial_period_step_applies_consent() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
        if entry.version < 36
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    # Steps 37 (the General tab columns), 38 (the Options-tab document security
    # column), 39 (the Options-tab Exception Site List), 40 (the printed Password
    # Policy default), 41 (the Options-tab Online Help pair), 42 (the Industry-tab
    # choice), 43 (the report group and batch registers), 44 (the account types
    # and the collaboration grant columns), 45 (the universal AI gateway
    # registry), 46 (the stored-baseline registers), 47 (the identity
    # account-type columns), 48 (the global change registers), 49 (the tracking-layout
    # register), 50 (the leveling-log register), 51 (the OAuth authorization server), 52
    # (the proposals idempotency column), 53 (the external-application dictionary), 54 (the AI
    # coaching-session register), 55 (the summarize store registers), 56 (the Admin Preferences
    # summarization-periods cell) then 57 (the summary register), 58 (the baseline current-project source) and 59 (the summary baseline register), 60 (the field-operation register) and 61 (the change-claim register) and 62 (the procurement register) and 63 (the Project Checker register) and 64 (the drift-settlement register) and 65 (the top-down estimation register) and 66 (the status-update register) follow the consent register, so a database
    # recorded through step 35 now applies all forty-two of them.
    assert [step["version"] for step in report.applied] == [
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
    assert sorted(report.already_applied) == list(range(1, 36))
    for relation in _REGISTERS:
        assert relation in connection.statements(), relation


def test_a_converged_database_does_not_replay_the_consent_register() -> None:
    recorded = [
        (entry.version, entry.name, entry.checksum, None, entry.revision)
        for entry in PRODUCTION_STEPS
    ]
    connection = _LedgerConnection(recorded)

    report = apply_migrations(connection)  # type: ignore[arg-type]

    assert report.applied == ()
    assert report.drift is None, report.drift
    assert report.ledger_version == len(PRODUCTION_STEPS)
    assert "project_administration_consent" not in connection.statements()
