"""PostgreSQL parity for immutable difference runs.

The SQLite suite runs the whole scenario stack for real; this one pins the
PostgreSQL adapter's behaviour on the two points the difference engine depends on:
a re-run over an unchanged state reopens the stored run instead of being refused as
a rewrite (``_same_run``), and a genuinely different result over the same run id is
still refused. Statements are asserted for the ``%s`` placeholder style, because the
paired repositories differ only in that and in transaction ownership.
"""

from __future__ import annotations

from datetime import datetime, timezone
from json import dumps, loads

import pytest

from construction_pm.scenario_repository import (
    RUN_DIFFERENCE,
    PostgresScenarioRepository,
    ScenarioPersistenceError,
    ScenarioRun,
)


CREATED_AT = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)


class _Result:
    def __init__(self, rows: list[tuple]) -> None:
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return tuple(self._rows)


class _ScriptedConnection:
    """Serves the SELECT/INSERT the adapter issues, from one row store."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], tuple] = {}
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params: tuple = ()) -> _Result:
        self.calls.append((sql, tuple(params)))
        if sql.startswith("SELECT scenario_project_id"):
            key = (str(params[0]), str(params[1]))
            return _Result([self.rows[key]] if key in self.rows else [])
        if sql.startswith("INSERT INTO scenario_run"):
            (
                run_id,
                tenant_id,
                scenario_project_id,
                kind,
                base_project_id,
                base_revision,
                target_revision,
                created_by,
                created_at,
                result_hash,
                payload_json,
            ) = params
            self.rows[(str(tenant_id), str(run_id))] = (
                scenario_project_id,
                kind,
                base_project_id,
                base_revision,
                target_revision,
                created_by,
                created_at,
                result_hash,
                payload_json,
            )
            return _Result([])
        if sql in self.savepoint_statements:
            return _Result([])
        raise AssertionError(f"unexpected statement: {sql[:60]}")

    # The exact three statements the adapter's insert guard may issue.
    savepoint_statements = (
        "SAVEPOINT scenario_run_insert",
        "ROLLBACK TO SAVEPOINT scenario_run_insert",
        "RELEASE SAVEPOINT scenario_run_insert",
    )

    def inserts(self) -> list[tuple[str, tuple]]:
        return [call for call in self.calls if call[0].startswith("INSERT INTO scenario_run")]


def _run(**changes: object) -> ScenarioRun:
    base = dict(
        run_id="run-pg-1",
        tenant_id="t1",
        scenario_project_id="r1",
        kind=RUN_DIFFERENCE,
        base_project_id="p1",
        base_revision=4,
        target_revision=0,
        created_by="u1",
        created_at=CREATED_AT,
        payload={"rows": [{"entity_id": "A100", "fields": ("duration_value",)}]},
    )
    return ScenarioRun(**{**base, **changes})  # type: ignore[arg-type]


def test_a_postgres_run_round_trips_its_payload() -> None:
    connection = _ScriptedConnection()
    repository = PostgresScenarioRepository(connection)

    stored = repository.insert_run(_run())

    assert stored.result_hash == _run().computed_hash()
    assert stored.payload == loads(dumps(_run().payload))
    assert stored.created_at == CREATED_AT
    assert len(connection.inserts()) == 1
    # The adapter guards the INSERT with one named savepoint; the contract
    # tests below pin exactly those three statements, so a re-run that lost
    # the guard would fail here instead of silently corrupting a caller's
    # transaction on a real unique violation.
    savepoint_names = [
        sql
        for sql, _params in connection.calls
        if sql in _ScriptedConnection.savepoint_statements
    ]
    assert savepoint_names == [
        "SAVEPOINT scenario_run_insert",
        "RELEASE SAVEPOINT scenario_run_insert",
    ], savepoint_names
    # Every statement the adapter emits is placeholder-bound, never interpolated.
    # The savepoint statements carry no parameters; only SELECT/INSERT bind values.
    for sql, _params in connection.calls:
        assert "?" not in sql
        if sql.startswith(("SELECT", "INSERT")):
            assert "%s" in sql


def test_an_identical_reinsert_reopens_the_run_without_writing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The defect: tuples in memory, lists from JSON, one immutable run.

    Without this, a second Preview Differences over an unchanged project raised
    SCENARIO_RUN_IMMUTABLE instead of returning the run the user had already made.
    """

    connection = _ScriptedConnection()
    repository = PostgresScenarioRepository(connection)
    first = repository.insert_run(_run())

    again = repository.insert_run(_run())

    assert again == first
    assert len(connection.inserts()) == 1


def test_a_different_result_over_the_same_run_id_is_refused() -> None:
    connection = _ScriptedConnection()
    repository = PostgresScenarioRepository(connection)
    repository.insert_run(_run())

    with pytest.raises(ScenarioPersistenceError) as refused:
        repository.insert_run(_run(payload={"rows": []}))

    assert refused.value.args[0] == "SCENARIO_RUN_IMMUTABLE"
    assert len(connection.inserts()) == 1


def test_a_hash_that_does_not_match_its_payload_is_refused() -> None:
    connection = _ScriptedConnection()
    repository = PostgresScenarioRepository(connection)

    with pytest.raises(ScenarioPersistenceError) as refused:
        repository.insert_run(_run(result_hash="0" * 64))

    assert refused.value.args[0] == "SCENARIO_RUN_HASH_MISMATCH"
    assert connection.calls == []
