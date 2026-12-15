"""Body-change detection and fail-isolated execution for the migration registry.

This pins the redesigned contract after the 2026-12-14 incident, where re-running a
recorded step's body took readiness down (step 12 ``ai-action-runtime`` named
``idempotency_key`` in an index on a table that predates the column - see
``bootstrap-failure-record-2439.json``):

1. Only pending steps ever execute. A recorded step whose body hash changed - or
   which predates body tracking - is reported, never re-run: re-running this
   registry always applies zero recorded steps.
2. Every step runs fail-isolated in its own savepoint. A step whose body raises is
   rolled back, logged and reported in ``failed``; the bootstrap continues and
   readiness survives.
3. A row recorded before body tracking gets the current body as its detection
   baseline (``body_baseline``), without executing the step.

The scenario names come from the owner's incident brief: "only change detection
(body checksum) without re-running non-idempotent steps; every step must be
fail-isolated".

5. Isolation works on both connection shapes the registry really sees. The
   production pool connects with ``autocommit=False`` and takes a savepoint; the
   live integration suites connect with ``autocommit=True``, where Postgres
   refuses a bare savepoint with SQLSTATE 25P01 (``NoActiveSqlTransaction``) -
   the mechanism that made the first fail-isolated version apply zero of the 51
   steps and fail 12 tests on the ``postgres`` and ``test`` gate rows.
"""

from __future__ import annotations

from contextlib import contextmanager

import pytest

from construction_pm.deployment.migrations import (
    MigrationError,
    MigrationStep,
    apply_migrations,
)


# Two bodies for the *same* step identity (same version, name, revision and the
# same module.qualname) - what editing a step's function in place looks like to
# the registry. Built at runtime so inspect.getsource finds no file and the
# bytecode fallback of ``_body_hash_of`` carries the comparison.
_NS: dict = {"__name__": "tests.test_migrations_body_change_detection"}
exec("def _step(connection):\n    connection.execute('ALTER TABLE t ADD COLUMN c1')\n", _NS)
BODY_V1 = _NS["_step"]
exec(
    "def _step(connection):\n"
    "    connection.execute('ALTER TABLE t ADD COLUMN c1')\n"
    "    connection.execute('ALTER TABLE t ADD COLUMN c2')\n",
    _NS,
)
BODY_V2 = _NS["_step"]


def _flaky_factory():
    """A step that fails its first run and succeeds afterwards (retry proof)."""

    state = {"calls": 0}

    def _step(connection) -> None:
        state["calls"] += 1
        if state["calls"] == 1:
            raise ValueError("boom")
        connection.execute("CREATE TABLE IF NOT EXISTS beta_ok")

    return _step


class _Rows:
    rowcount = 0

    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Db:
    """A ledger that keeps its rows across calls, so detection is observable."""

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
        if statement.startswith("UPDATE cubi_schema_migration SET body_hash"):
            body, version = params
            self.rows[version]["body_hash"] = body
            return _Rows()
        return _Rows()

    def statements(self) -> str:
        return "\n".join(statement for statement, _ in self.calls)


def test_a_body_change_is_reported_as_drift_and_never_executed() -> None:
    db = _Db()
    first = apply_migrations(db, steps=_registry(BODY_V1), drift_policy="report")  # type: ignore[arg-type]
    assert [item["version"] for item in first.applied] == [1]
    assert first.failed == ()

    # The body is edited in place: same identity, one more ALTER.
    marker = len(db.calls)
    second = apply_migrations(db, steps=_registry(BODY_V2), drift_policy="report")  # type: ignore[arg-type]
    assert second.applied == ()
    assert second.failed == ()
    assert second.body_baseline == ()
    assert [item["version"] for item in second.drift["body"]] == [1]
    assert second.drift["body"][0]["recorded_hash"] != second.drift["body"][0]["registry_hash"]
    # Detection only: the step's own DDL never executes again.
    assert "ALTER TABLE t ADD COLUMN" not in "\n".join(s for s, _ in db.calls[marker:])


def test_a_row_recorded_before_body_tracking_gets_a_baseline_not_a_run() -> None:
    step = MigrationStep(1, "alpha", 1, BODY_V1)
    db = _Db([(1, "alpha", step.checksum, None, 1, None)])
    report = apply_migrations(db, steps=_registry(BODY_V1), drift_policy="report")  # type: ignore[arg-type]
    assert report.applied == ()
    assert report.failed == ()
    assert report.body_baseline == (1,)
    assert db.rows[1]["body_hash"] == step.body_hash
    assert "ALTER TABLE t ADD COLUMN" not in db.statements()


def test_a_failing_step_is_isolated_and_the_bootstrap_completes() -> None:
    registry = (
        MigrationStep(1, "alpha", 1, BODY_V1),
        MigrationStep(2, "beta", 1, _flaky_factory()),
        MigrationStep(3, "gamma", 1, BODY_V1),
    )
    db = _Db()
    report = apply_migrations(db, steps=registry, drift_policy="report")  # type: ignore[arg-type]
    assert [item["version"] for item in report.applied] == [1, 3]
    assert [(item["version"], item["signature"]) for item in report.failed] == [(2, "ValueError:-")]
    # The failed step is not recorded, so the next boot retries exactly it.
    assert sorted(db.rows) == [1, 3]
    again = apply_migrations(db, steps=registry, drift_policy="report")  # type: ignore[arg-type]
    assert [item["version"] for item in again.applied] == [2]
    assert again.failed == ()


def test_reboot_never_re_executes_recorded_steps() -> None:
    db = _Db()
    registry = _registry(BODY_V1)
    apply_migrations(db, steps=registry, drift_policy="report")  # type: ignore[arg-type]
    marker = len(db.calls)
    second = apply_migrations(db, steps=registry, drift_policy="report")  # type: ignore[arg-type]
    assert second.applied == ()
    assert second.failed == ()
    assert second.already_applied == (1,)
    assert "ALTER TABLE t ADD COLUMN" not in "\n".join(s for s, _ in db.calls[marker:])


def test_body_drift_refuses_to_boot_under_the_fail_policy() -> None:
    db = _Db()
    apply_migrations(db, steps=_registry(BODY_V1), drift_policy="report")  # type: ignore[arg-type]
    with pytest.raises(MigrationError) as raised:
        apply_migrations(db, steps=_registry(BODY_V2), drift_policy="fail")  # type: ignore[arg-type]
    assert raised.value.code == "SCHEMA_DRIFT_DETECTED"
    assert raised.value.detail == "body"


def _registry(run) -> tuple[MigrationStep, ...]:
    return (MigrationStep(1, "alpha", 1, run),)


class _NoActiveSqlTransaction(RuntimeError):
    """Postgres' answer to a savepoint issued outside a transaction block."""

    sqlstate = "25P01"


class _AutoCommitDb(_Db):
    """The live-integration connection shape: ``autocommit=True``, no block open.

    A bare savepoint is refused exactly as the server refuses it, and only
    ``transaction()`` opens one - so the fake also tracks which tables survive,
    which is what proves a failed step left nothing behind.
    """

    autocommit = True

    def __init__(self, rows=()) -> None:
        super().__init__(rows)
        self.in_block = False
        self.blocks: list[str] = []
        self.staged: set[str] = set()
        self.tables: set[str] = set()

    @contextmanager
    def transaction(self):
        self.in_block = True
        self.staged = set()
        try:
            yield
        except BaseException:
            self.staged = set()
            self.in_block = False
            self.blocks.append("rollback")
            raise
        self.tables |= self.staged
        self.staged = set()
        self.in_block = False
        self.blocks.append("commit")

    def step_tables(self) -> set[str]:
        return {name for name in self.tables if name != "cubi_schema_migration"}

    def execute(self, sql: str, params=()):
        statement = " ".join(sql.split())
        verb = statement.split()[0].upper() if statement else ""
        if verb in {"SAVEPOINT", "ROLLBACK", "RELEASE"}:
            self.calls.append((statement, tuple(params)))
            raise _NoActiveSqlTransaction(
                "SAVEPOINT can only be used in transaction blocks"
            )
        if statement.startswith("CREATE TABLE"):
            name = statement.replace("IF NOT EXISTS", "").split()[2].split("(")[0]
            (self.staged if self.in_block else self.tables).add(name)
            return _Rows()
        return super().execute(sql, params)


def _creates(name: str):
    def _step(connection) -> None:
        connection.execute(
            f"CREATE TABLE IF NOT EXISTS {name} (id INTEGER PRIMARY KEY)"
        )

    return _step


def _flaky_ddl_factory():
    """Fails its first run AFTER emitting DDL, succeeds on the retry."""

    state = {"calls": 0}

    def _step(connection) -> None:
        state["calls"] += 1
        if state["calls"] == 1:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS t_fail_probe (id INTEGER PRIMARY KEY)"
            )
            raise ValueError("boom")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS beta_ok (id INTEGER PRIMARY KEY)"
        )

    return _step


def test_an_autocommit_connection_applies_every_pending_step() -> None:
    registry = (
        MigrationStep(1, "alpha", 1, _creates("alpha_ok")),
        MigrationStep(2, "beta", 1, _flaky_ddl_factory()),
        MigrationStep(3, "gamma", 1, _creates("gamma_ok")),
    )
    db = _AutoCommitDb()
    report = apply_migrations(db, steps=registry, drift_policy="report")  # type: ignore[arg-type]
    assert [item["version"] for item in report.applied] == [1, 3]
    assert [(item["version"], item["signature"]) for item in report.failed] == [
        (2, "ValueError:-")
    ]
    # The refused statement is never even attempted on this connection shape.
    assert [s for s, _ in db.calls if s.startswith("SAVEPOINT")] == []
    assert db.blocks == ["commit", "rollback", "commit"]
    assert db.step_tables() == {"alpha_ok", "gamma_ok"}
    assert "t_fail_probe" not in db.tables  # the failed step's DDL did not survive
    assert sorted(db.rows) == [1, 3]

    again = apply_migrations(db, steps=registry, drift_policy="report")  # type: ignore[arg-type]
    assert [item["version"] for item in again.applied] == [2]
    assert again.failed == ()
    assert "beta_ok" in db.step_tables()
    assert "t_fail_probe" not in db.tables

    third = apply_migrations(db, steps=registry, drift_policy="report")  # type: ignore[arg-type]
    assert third.applied == ()
    assert third.already_applied == (1, 2, 3)


def test_a_transaction_owning_connection_still_uses_savepoints() -> None:
    registry = (
        MigrationStep(1, "alpha", 1, _creates("alpha_ok")),
        MigrationStep(2, "beta", 1, _flaky_ddl_factory()),
    )
    db = _Db()
    apply_migrations(db, steps=registry, drift_policy="report")  # type: ignore[arg-type]
    statements = db.statements()
    assert "SAVEPOINT cubi_migration_step_1" in statements
    assert "ROLLBACK TO SAVEPOINT cubi_migration_step_2" in statements
    assert "RELEASE SAVEPOINT cubi_migration_step_1" in statements
