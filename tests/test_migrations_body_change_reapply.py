"""DDL added to a step's body after the ledger recorded its version now reaches the database.

This pins the production story: ledger step 6 ``engineering-masters`` was recorded
2026-11-22T10:49:39Z, then PRs #2415 and #2406 added ``ALTER TABLE activity_master
ADD COLUMN ...`` to the body that step runs, and the columns never arrived -
``apply_migrations`` skipped the recorded version, and the step checksum hashes
identity (``version|name|revision|module.qualname``), so the edited body was
invisible to drift as well. The body hash in the ledger closes both holes: a
recorded step whose body hash no longer matches the deployed body - or whose row
predates body tracking - re-runs idempotently and its ledger row is healed, so an
additive change rides onto an already-migrated database. The scenario under test
is exactly "an ALTER added after the version was recorded".
"""

from __future__ import annotations

from construction_pm.deployment.migrations import (
    MigrationStep,
    apply_migrations,
)


# Two bodies for the *same* step identity: same version, name, revision and the same
# module.qualname - what editing a step's function in place looks like to the
# registry. They are built at runtime so inspect.getsource finds no file and the
# bytecode fallback of ``_body_hash_of`` carries the comparison.
_NS: dict = {"__name__": "tests.test_migrations_body_change_reapply"}
exec("def _step(connection):\n    connection.execute('ALTER TABLE t ADD COLUMN c1')\n", _NS)
BODY_V1 = _NS["_step"]
exec(
    "def _step(connection):\n"
    "    connection.execute('ALTER TABLE t ADD COLUMN c1')\n"
    "    connection.execute('ALTER TABLE t ADD COLUMN c2')\n",
    _NS,
)
BODY_V2 = _NS["_step"]


class _Rows:
    rowcount = 0

    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Db:
    """A ledger that keeps its rows across calls, so healing is observable."""

    def __init__(self, rows=()) -> None:
        self.rows = {
            row[0]: {
                "version": row[0],
                "name": row[1],
                "checksum": row[2],
                "structure_hash": row[3],
                "step_revision": row[4],
                "body_hash": row[5] if len(row) > 5 else None,
            }
            for row in rows
        }
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params=()):
        statement = " ".join(sql.split())
        self.calls.append((statement, tuple(params)))
        ordered = [self.rows[v] for v in sorted(self.rows)]
        if statement.startswith(
            "SELECT version, name, checksum, structure_hash, step_revision FROM cubi_schema_migration"
        ):
            return _Rows(
                [
                    (r["version"], r["name"], r["checksum"], r["structure_hash"], r["step_revision"])
                    for r in ordered
                ]
            )
        if statement.startswith("SELECT version, body_hash FROM cubi_schema_migration"):
            return _Rows([(r["version"], r["body_hash"]) for r in ordered])
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Rows([])
        if statement.startswith("INSERT INTO cubi_schema_migration"):
            version, name, checksum, revision, body, _duration, _runtime = params
            self.rows[version] = {
                "version": version,
                "name": name,
                "checksum": checksum,
                "structure_hash": None,
                "step_revision": revision,
                "body_hash": body,
            }
            return _Rows()
        if statement.startswith("UPDATE cubi_schema_migration SET checksum"):
            checksum, revision, body, _duration, _runtime, version = params
            self.rows[version].update(
                checksum=checksum, step_revision=revision, body_hash=body
            )
            return _Rows()
        if statement.startswith("UPDATE cubi_schema_migration SET structure_hash"):
            structure_hash, version = params
            self.rows[version]["structure_hash"] = structure_hash
            return _Rows()
        return _Rows()

    def statements(self) -> str:
        return "\n".join(statement for statement, _ in self.calls)


def _registry(run) -> tuple[MigrationStep, ...]:
    return (MigrationStep(1, "alpha", 1, run),)


def test_the_identity_hash_ignores_the_body_but_the_body_hash_does_not() -> None:
    first = MigrationStep(1, "alpha", 1, BODY_V1)
    second = MigrationStep(1, "alpha", 1, BODY_V2)
    assert first.checksum == second.checksum
    assert first.body_hash != second.body_hash


def test_an_alter_added_after_the_version_was_recorded_lands_on_the_next_apply() -> None:
    db = _Db()
    first = apply_migrations(db, steps=_registry(BODY_V1), drift_policy="report")  # type: ignore[arg-type]
    assert [item["version"] for item in first.applied] == [1]
    assert first.reapplied == ()
    assert db.rows[1]["body_hash"] == MigrationStep(1, "alpha", 1, BODY_V1).body_hash

    # The body is edited in place: the same identity, with one more ALTER.
    second = apply_migrations(db, steps=_registry(BODY_V2), drift_policy="report")  # type: ignore[arg-type]
    assert second.applied == ()
    assert [(item["version"], item["reason"]) for item in second.reapplied] == [
        (1, "body-changed")
    ]
    assert "ALTER TABLE t ADD COLUMN c2" in db.statements()
    assert db.rows[1]["body_hash"] == MigrationStep(1, "alpha", 1, BODY_V2).body_hash
    # The identity did not move, so there is nothing for drift to explain.
    assert second.drift is None


def test_a_healed_row_is_skipped_again() -> None:
    db = _Db()
    apply_migrations(db, steps=_registry(BODY_V1), drift_policy="report")  # type: ignore[arg-type]
    apply_migrations(db, steps=_registry(BODY_V2), drift_policy="report")  # type: ignore[arg-type]
    third = apply_migrations(db, steps=_registry(BODY_V2), drift_policy="report")  # type: ignore[arg-type]
    assert third.applied == ()
    assert third.reapplied == ()
    assert third.already_applied == (1,)


def test_a_row_recorded_before_body_tracking_runs_once_and_is_healed() -> None:
    step = MigrationStep(1, "alpha", 1, BODY_V1)
    db = _Db([(1, "alpha", step.checksum, None, 1, None)])
    report = apply_migrations(db, steps=_registry(BODY_V1), drift_policy="report")  # type: ignore[arg-type]
    assert report.applied == ()
    assert [(item["version"], item["reason"]) for item in report.reapplied] == [
        (1, "body-unknown")
    ]
    assert db.rows[1]["body_hash"] == step.body_hash
    again = apply_migrations(db, steps=_registry(BODY_V1), drift_policy="report")  # type: ignore[arg-type]
    assert again.reapplied == ()
