"""A divergence explained by a step revision is no longer reported as a rewritten step.

``MigrationStep.checksum`` hashes step *identity* (``version|name|revision|module.qualname``),
so any of those four parts changing moves the recorded value. On 2026-12-09 the production
readiness body carried exactly one ``drift.checksum`` item — ``project-lifecycle`` version 5,
``recorded=fd930754ba53`` against ``registry=31e9fec9fa71`` — while the ledger held all 47
versions and ``GET /api/projects`` answered 200. Neither side had rewritten DDL: commit
``1fbc81625`` (PR #2129) raised that step to revision 2 so ``cubi_reference_project`` could
ride onto databases that had already recorded revision 1, which is the documented way an
additive change reaches an already-migrated database (the same shape as migration step 32).
The classifier could not see the difference between that and a step whose identity was
silently edited, so a benign, intended divergence was indistinguishable from a real one.

These tests pin the attribution split. Detection is deliberately not weakened: an
explained divergence is still reported as drift, an unexplained one still lands in
the checksum bucket, a renamed or forward-recorded step can never be excused, and
``drift_policy="fail"`` still refuses to boot. Since the body hash landed in the
ledger, the explained kind also does what the revision bump promised: the additive
change rides onto the recorded database through an idempotent re-run.
"""

from __future__ import annotations

import pytest

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    MigrationError,
    MigrationStep,
    _step_checksum_at,
    apply_migrations,
)


def _alpha(connection) -> None:  # pragma: no cover - never executed by these tests
    """Module-level so its ``__qualname__`` is stable across the identity hash."""


def _beta(connection) -> None:  # pragma: no cover
    ...


def _gamma(connection) -> None:  # pragma: no cover
    ...


_RUNS = (_alpha, _beta, _gamma)
_NAMES = ("alpha", "beta", "gamma")


def _registry(*revisions: int) -> tuple[MigrationStep, ...]:
    """A contiguous three-step registry whose steps carry ``revisions`` in order."""

    return tuple(
        MigrationStep(index + 1, _NAMES[index], revision, _RUNS[index])
        for index, revision in enumerate(revisions)
    )


_UNSET = object()


def _record(
    step: MigrationStep,
    *,
    revision=_UNSET,
    name: str | None = None,
    checksum: str | None = None,
    body: str | None = _UNSET,
) -> tuple[int, str, str, None, int | None, str | None]:
    """A ledger row for ``step``.

    Omit ``revision`` for the row a matching registry would have written; pass an integer
    for a row recorded at another revision (the identity hash is derived, not guessed);
    pass ``None`` for a row written before ``step_revision`` existed, which leaves no
    computable identity and therefore requires an explicit ``checksum``. ``body``
    defaults to the step's current body hash (the row this code would have written);
    pass any other string to model a row recorded before the body changed, or ``None``
    for a row written before body tracking existed.
    """

    if revision is _UNSET:
        recorded_revision: int | None = step.revision
        recorded_checksum = step.checksum
    elif revision is None:
        recorded_revision = None
        recorded_checksum = None
    else:
        recorded_revision = revision
        recorded_checksum = (
            step.checksum
            if revision == step.revision
            else _step_checksum_at(step, revision)
        )
    assert recorded_checksum is not None or checksum is not None
    recorded_body = step.body_hash if body is _UNSET else body
    return (
        step.version,
        step.name if name is None else name,
        checksum if checksum is not None else recorded_checksum,
        None,
        recorded_revision,
        recorded_body,
    )


class _Rows:
    rowcount = 0

    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Ledger:
    """Answers only the reads ``apply_migrations`` performs, in order, and records them."""

    def __init__(self, rows=()) -> None:
        self.rows = list(rows)
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params=()):
        self.calls.append((" ".join(sql.split()), tuple(params)))
        statement = self.calls[-1][0]
        if statement.startswith(
            "SELECT version, name, checksum, structure_hash, step_revision FROM cubi_schema_migration"
        ):
            return _Rows(self.rows)
        if statement.startswith("SELECT version, body_hash FROM cubi_schema_migration"):
            return _Rows(
                [(row[0], row[5] if len(row) > 5 else None) for row in self.rows]
            )
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Rows([])
        return _Rows()

    def statements(self) -> list[str]:
        return [statement for statement, _ in self.calls]


def test_a_revision_bump_is_attributed_to_the_revision_not_to_a_rewritten_step() -> None:
    registry = _registry(1, 2, 1)
    moved = registry[1]
    connection = _Ledger(
        [
            _record(registry[0]),
            _record(moved, revision=1, body="the body this database recorded at revision 1"),
            _record(registry[2]),
        ]
    )

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    assert report.drift is not None
    assert report.drift["checksum"] == []
    assert [item["version"] for item in report.drift["revision"]] == [2]
    item = report.drift["revision"][0]
    assert item["recorded_revision"] == 1
    assert item["registry_revision"] == 2
    assert item["recorded_checksum"] == _step_checksum_at(moved, 1)[:12]
    assert item["registry_checksum"] == moved.checksum[:12]
    # Attribution is presentation: the divergence is still drift, still non-blocking only
    # because the policy is "report". The additive change itself now rides onto the
    # recorded database - the body hash no longer matches, so exactly that step re-runs
    # idempotently and its row is healed - while nothing else in the registry moves.
    assert report.drift["policy"] == "report"
    assert report.ok is True
    assert report.applied == ()
    assert [(item["version"], item["reason"]) for item in report.reapplied] == [
        (2, "body-changed")
    ]


def test_a_fully_matching_record_produces_no_drift_at_all() -> None:
    registry = _registry(1, 2, 1)
    connection = _Ledger([_record(step) for step in registry])

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    assert report.drift is None
    assert report.ok is True
    assert report.reapplied == ()


def test_a_divergence_the_revision_cannot_explain_stays_a_checksum_drift() -> None:
    registry = _registry(1, 2, 1)
    connection = _Ledger(
        [
            _record(registry[0]),
            _record(registry[1], revision=1, checksum="f" * 64),
            _record(registry[2]),
        ]
    )

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    assert report.drift is not None
    assert [item["version"] for item in report.drift["checksum"]] == [2]
    assert report.drift["revision"] == []
    assert "recorded_revision" not in report.drift["checksum"][0]


def test_a_renamed_step_can_never_be_excused_by_the_revision_rule() -> None:
    registry = _registry(1, 2, 1)
    # The identity a rename-plus-bump leaves behind: the old name, the old revision.
    old_identity = MigrationStep(2, "beta-legacy", 1, _beta)
    connection = _Ledger(
        [
            _record(registry[0]),
            _record(old_identity, name="beta-legacy"),
            _record(registry[2]),
        ]
    )

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    assert report.drift is not None
    assert [item["version"] for item in report.drift["checksum"]] == [2]
    assert report.drift["checksum"][0]["recorded_name"] == "beta-legacy"
    assert report.drift["checksum"][0]["registry_name"] == "beta"
    assert report.drift["revision"] == []


def test_a_ledger_recorded_at_a_later_revision_than_the_code_is_unexplained() -> None:
    # A database ahead of the deployed code means the code is stale, which is the case
    # apply_migrations refuses to paper over for versions; the revision rule keeps the
    # same direction and only explains the older-recorded side.
    registry = _registry(1, 2, 1)
    connection = _Ledger(
        [_record(registry[0]), _record(registry[1], revision=3), _record(registry[2])]
    )

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    assert report.drift is not None
    assert [item["version"] for item in report.drift["checksum"]] == [2]
    assert report.drift["revision"] == []


def test_a_row_recorded_before_the_revision_column_is_unexplained() -> None:
    registry = _registry(1, 2, 1)
    connection = _Ledger(
        [
            _record(registry[0]),
            _record(registry[1], revision=None, checksum="a" * 64, body=None),
            _record(registry[2]),
        ]
    )

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    assert report.drift is not None
    assert [item["version"] for item in report.drift["checksum"]] == [2]
    assert report.drift["revision"] == []
    # Such a row carries no body proof either, so the body runs once more and the row
    # is healed; the unexplained identity divergence is still reported as drift.
    assert [(item["version"], item["reason"]) for item in report.reapplied] == [
        (2, "body-unknown")
    ]


def test_revision_drift_still_refuses_to_boot_under_the_fail_policy() -> None:
    registry = _registry(1, 2, 1)
    connection = _Ledger(
        [_record(registry[0]), _record(registry[1], revision=1), _record(registry[2])]
    )

    with pytest.raises(MigrationError) as raised:
        apply_migrations(connection, steps=registry, drift_policy="fail")

    assert raised.value.code == "SCHEMA_DRIFT_DETECTED"
    assert raised.value.detail == "revision"


def test_an_unexplained_divergence_outranks_an_explained_one_in_the_fail_detail() -> None:
    registry = _registry(1, 2, 1)
    connection = _Ledger(
        [
            _record(registry[0], checksum="b" * 64),
            _record(registry[1], revision=1),
            _record(registry[2]),
        ]
    )

    with pytest.raises(MigrationError) as raised:
        apply_migrations(connection, steps=registry, drift_policy="fail")

    assert raised.value.detail == "checksum"


def test_the_ledger_is_widened_before_the_revision_column_is_read() -> None:
    # Databases whose ledger predates the column cannot be widened by
    # CREATE TABLE IF NOT EXISTS, and the read would raise UndefinedColumn there —
    # the exact class of failure that took the identity reads down on production.
    registry = _registry(1, 1, 1)
    connection = _Ledger()

    apply_migrations(connection, steps=registry, drift_policy="report")

    statements = connection.statements()
    first_read = next(
        index
        for index, statement in enumerate(statements)
        if statement.startswith("SELECT version, name, checksum, structure_hash, step_revision")
    )
    assert any(
        "ALTER TABLE cubi_schema_migration ADD COLUMN IF NOT EXISTS step_revision" in sql
        for sql in statements[:first_read]
    )
    assert any(
        "ALTER TABLE cubi_schema_migration ADD COLUMN IF NOT EXISTS structure_hash" in sql
        for sql in statements[:first_read]
    )
    assert any(
        "ALTER TABLE cubi_schema_migration ADD COLUMN IF NOT EXISTS body_hash" in sql
        for sql in statements[:first_read]
    )
    # Widening must stay additive: no statement here rewrites or drops a recorded row.
    joined = "\n".join(statements)
    assert "DROP COLUMN" not in joined
    assert "DELETE FROM cubi_schema_migration" not in joined


def test_the_witnessed_production_divergence_is_the_revision_kind() -> None:
    lifecycle = next(
        step for step in PRODUCTION_STEPS if step.name == "project-lifecycle"
    )
    assert lifecycle.version == 5
    assert lifecycle.revision == 2
    # The two prefixes are the live readiness body of 2026-12-09 16:38Z: the ledger row
    # carries the identity of revision 1, the registry declares revision 2. If this step's
    # identity changes, the production witness has to be re-taken, not this assertion.
    assert _step_checksum_at(lifecycle, 1).startswith("fd930754ba53")
    assert lifecycle.checksum.startswith("31e9fec9fa71")

    # The registry is fed through the classifier as a contiguous five-step list so the
    # real step keeps its version: _validate_registry rejects a gap by design.
    registry = tuple(
        MigrationStep(version, f"placeholder-{version}", 1, _alpha)
        for version in range(1, 5)
    ) + (lifecycle,)
    connection = _Ledger(
        [_record(step) for step in registry[:4]] + [_record(lifecycle, revision=1)]
    )

    report = apply_migrations(connection, steps=registry, drift_policy="report")

    assert report.applied == ()
    assert report.drift is not None
    assert report.drift["checksum"] == []
    assert [item["version"] for item in report.drift["revision"]] == [5]
    assert report.drift["revision"][0]["recorded_checksum"] == "fd930754ba53"
    assert report.drift["revision"][0]["registry_checksum"] == "31e9fec9fa71"
    assert report.drift["revision"][0]["registry_revision"] == 2
