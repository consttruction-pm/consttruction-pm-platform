"""A boot has to say what it did, in a body that can be polled.

``apply_migrations`` already knows which steps it applied, which ones failed and with which
signature, and the registry's fail-isolation rule says a single failing step must not abort the
bootstrap. That rule is right for keeping an instance alive, but it left the outcome log-only:
when PR #2439's re-run took production's ``idempotency_key`` column with it, a step failed during
the boot while ``/api/health/ready`` kept answering ``ready``, and the only trace was a
``cubi: migration step failed`` line that Vercel's hobby retention drops within ~40 minutes.

These tests pin the summary that closes that gap - counts, versions, names, ``Type:SQLSTATE``
signatures and nothing else - and pin the two properties that make it safe to expose on an
unauthenticated route: it is whitelist-built, so no exception text can ride out of it, and its
lists are capped while its counts are not, so a cold boot that records every step in the registry
still produces a body a witness can read.
"""

from __future__ import annotations

import json
from typing import Any

from construction_pm.deployment.migrations import (
    MigrationReport,
    MigrationStep,
    OUTCOME_STEP_CAP,
    apply_migrations,
)


class _StepError(RuntimeError):
    """A step failure shaped like psycopg's: a message plus a SQLSTATE attribute."""

    def __init__(self, message: str, sqlstate: str = "42703") -> None:
        super().__init__(message)
        self.sqlstate = sqlstate


def _alpha(connection: Any) -> None:  # pragma: no cover - trivial body
    ...


def _beta(connection: Any) -> None:  # pragma: no cover
    ...


def _gamma(connection: Any) -> None:  # pragma: no cover
    ...


_BODIES = (_alpha, _beta, _gamma)
_LEAKY_MESSAGE = (
    'column "idempotency_key" of relation "cubi_task_queue" does not exist '
    "while connecting to postgres://cubi:sekret@db.internal.supabase.co:5432/construction_pm"
)


def _registry(*, count: int = 3, failing: int | None = None) -> tuple[MigrationStep, ...]:
    """A contiguous registry whose ``failing`` version raises the moment it is executed."""

    steps = []
    for version in range(1, count + 1):
        run = (
            _boom
            if version == failing
            else _BODIES[(version - 1) % len(_BODIES)]  # type: ignore[assignment]
        )
        steps.append(MigrationStep(version, f"step{version}", 1, run))
    return tuple(steps)


def _boom(connection: Any) -> None:
    raise _StepError(_LEAKY_MESSAGE)


class _Rows:
    rowcount = 1

    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Database:
    """Answers the registry's reads and keeps the ledger its own writes produce."""

    def __init__(self, rows=(), *, bodies=None, columns=()) -> None:
        self.rows = list(rows)
        self.bodies = dict(bodies or {})
        self.columns = list(columns)
        self.manifest: str | None = None
        self.statements: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params=()):
        statement = " ".join(sql.split())
        self.statements.append((statement, tuple(params)))
        if statement.startswith(
            "SELECT version, name, checksum, structure_hash, step_revision FROM cubi_schema_migration"
        ):
            return _Rows(self.rows)
        if statement.startswith("SELECT version, body_hash FROM cubi_schema_migration"):
            return _Rows(sorted(self.bodies.items()))
        if statement.startswith("SELECT structure_manifest FROM cubi_schema_migration"):
            return _Rows([(self.manifest,)] if self.manifest is not None else [])
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Rows(self.columns)
        if statement.startswith("INSERT INTO cubi_schema_migration"):
            version, name, checksum, revision, body_hash = params[:5]
            self.rows.append((version, name, checksum, None, revision))
            self.bodies[version] = body_hash
        elif statement.startswith("UPDATE cubi_schema_migration SET body_hash"):
            self.bodies[params[1]] = params[0]
        return _Rows()


def _recorded(registry: tuple[MigrationStep, ...]) -> tuple[_Database, tuple]:
    """A database that already holds every step, with today's body hashes."""

    connection = _Database()
    rows = tuple(
        (step.version, step.name, step.checksum, None, step.revision) for step in registry
    )
    connection.rows = list(rows)
    connection.bodies = {step.version: step.body_hash for step in registry}
    return connection, rows


def test_an_idle_boot_reports_zero_outcomes_and_a_ledger_up_to_date() -> None:
    registry = _registry()
    connection, _rows = _recorded(registry)

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    summary = report.outcomes()
    assert summary == {
        "applied": 0,
        "applied_versions": [],
        "applied_more": False,
        "failed": 0,
        "failed_steps": [],
        "failed_more": False,
        "baseline": 0,
        "ledger_version": 3,
        "runtime_version": 3,
        "head_reached": True,
    }
    assert report.drift is None


def test_a_cold_boot_names_the_steps_it_applied_lowest_first() -> None:
    registry = _registry()
    connection = _Database()

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    summary = report.outcomes()
    assert summary["applied"] == 3
    assert summary["applied_versions"] == [1, 2, 3]
    assert summary["failed"] == 0
    # Baselining only ever concerns a step the ledger ALREADY holds without a body hash, so a
    # cold boot - which records every step with its hash - has nothing to baseline.
    assert summary["baseline"] == 0
    assert summary["head_reached"] is True
    assert report.drift is None


def test_a_recorded_step_that_predates_body_tracking_counts_as_baselined() -> None:
    registry = _registry()
    connection, _rows = _recorded(registry)
    connection.bodies.pop(2)

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    summary = report.outcomes()
    # Nothing was applied and nothing diverged: the ledger simply had no proof either way for
    # that step, which the summary distinguishes from a failure.
    assert summary["applied"] == 0
    assert summary["failed"] == 0
    assert summary["baseline"] == 1
    assert report.drift is None


def test_a_failing_step_is_named_with_its_signature_and_the_boot_continues() -> None:
    registry = _registry(failing=2)
    connection = _Database()

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    summary = report.outcomes()
    assert summary["failed"] == 1
    assert summary["failed_steps"] == [
        {
            "version": 2,
            "name": "step2",
            "signature": "_StepError:42703",
            # The one object the message names: ``of relation`` belongs to the column entry rather
            # than becoming a second finding, and an empty catalog read says it is not there.
            "objects": [
                {
                    "kind": "column",
                    "name": "idempotency_key",
                    "relation": "cubi_task_queue",
                    "present": False,
                    "recorded_by": None,
                },
                {
                    "kind": "relation",
                    "name": "cubi_task_queue",
                    "relation": "cubi_task_queue",
                    "present": False,
                    "recorded_by": None,
                },
            ],
            "objects_more": False,
            "objects_status": "named",
            "manifest_rows": 0,
        }
    ]
    # Fail-isolation is the registry's rule and the summary must not quietly rewrite it: the
    # steps after the failure still run and the report is still "ok" under the report policy.
    assert summary["applied_versions"] == [1, 3]
    assert report.ok is True
    # A middle failure still records the registry head, so head_reached says only that the boot
    # got that far - it is the count beside it that reports the damage.
    assert summary["head_reached"] is True


def test_a_failure_of_the_last_step_leaves_the_ledger_short_of_the_registry() -> None:
    registry = _registry(failing=3)
    connection = _Database()

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    summary = report.outcomes()
    assert summary["failed"] == 1
    assert summary["ledger_version"] == 2
    assert summary["runtime_version"] == 3
    assert summary["head_reached"] is False


def test_the_summary_carries_no_exception_text_however_loud_the_failure() -> None:
    registry = _registry(failing=1)
    connection = _Database()

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    body = json.dumps(report.outcomes(), sort_keys=True)
    for secret in ("sekret", "supabase", "db.internal", "postgres://", "5432"):
        assert secret not in body
    assert "_StepError:42703" in body
    # The object names crossed from "text that must not leak" to "the finding itself" with the
    # attribution unit: they arrive through the identifier gate, and the DSN glued to the same
    # sentence still has no way out. This is the line that used to assert idempotency_key absent.
    assert "idempotency_key" in body
    assert "cubi_task_queue" in body


def test_a_hand_built_report_cannot_smuggle_an_extra_field_into_the_summary() -> None:
    report = MigrationReport(
        ledger_version=7,
        runtime_version=7,
        failed=({"version": 7, "name": "x", "signature": "E:1", "detail": _LEAKY_MESSAGE},),
    )

    steps = report.outcomes()["failed_steps"]
    assert steps == [
        {
            "version": 7,
            "name": "x",
            "signature": "E:1",
            # An entry that never passed through the boot says so: the fact keys fall back to
            # "not_recorded" instead of imitating a measurement that was made.
            "objects": [],
            "objects_more": False,
            "objects_status": "not_recorded",
            "manifest_rows": 0,
        }
    ]
    assert set(steps[0]) == {
        "version",
        "name",
        "signature",
        "objects",
        "objects_more",
        "objects_status",
        "manifest_rows",
    }


def test_long_boots_cap_the_lists_but_never_the_counts() -> None:
    registry = _registry(count=OUTCOME_STEP_CAP + 3)
    connection = _Database()

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    summary = report.outcomes()
    assert summary["applied"] == OUTCOME_STEP_CAP + 3
    assert summary["applied_versions"] == list(range(1, OUTCOME_STEP_CAP + 1))
    assert summary["applied_more"] is True
    assert summary["failed_more"] is False
    assert summary["runtime_version"] == OUTCOME_STEP_CAP + 3


def test_a_caller_supplied_cap_bounds_both_lists() -> None:
    registry = _registry(count=4)
    connection = _Database()

    summary = apply_migrations(connection, steps=registry, drift_policy="report").outcomes(
        step_cap=2
    )

    assert summary["applied_versions"] == [1, 2]
    assert summary["applied_more"] is True


def test_junk_entries_are_ignored_rather_than_raising() -> None:
    report = MigrationReport(
        applied=({"name": "no version"}, "not-a-dict", {"version": True}, {"version": 4}),
        body_baseline=(9, "x"),
        runtime_version=4,
        ledger_version=4,
    )

    summary = report.outcomes()
    assert summary["applied_versions"] == [4]
    assert summary["applied"] == 1
    assert summary["baseline"] == 2


def test_the_defaults_of_a_report_from_an_older_caller_stay_serialisable() -> None:
    summary = MigrationReport().outcomes()

    assert summary["ledger_version"] == 0
    assert summary["runtime_version"] == 0
    assert summary["head_reached"] is True
    assert json.dumps(summary, sort_keys=True)
