"""The Top-Down Estimation register: what a weight and a saved estimate have to survive (TOOLS-006).

``test_top_down_estimation.py`` measures the arithmetic. What is proven here is the part Help
makes durable: the weights the estimate is built on ("To perform top-down estimations, you must
first assign estimation weights to WBS elements and activities", printed "Page 27 of 31"), and
the saved estimate that "Save As" writes and "History" reads back ("Click Save As to save the
estimate without applying it. Type a name and any assumptions and notes about the estimate, then
click Save", printed "Page 28 of 31"; "History: Click to view detailed information about and/or
apply a previously saved top-down estimate.", printed "Page 177 of 187").

The register is exercised against the DDL the shipped classes declare — never a hand-copied
schema — and the deployed half is pinned to migration step 65, because a Vercel/Neon deployment
runs no boot DDL: without that step the window reads an empty register and every Apply answers
unavailable.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from decimal import Decimal

import pytest

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    _initialize_top_down_estimation_register,
)
from construction_pm.top_down_estimation import EstimateRecord, FunctionPointEstimation, TopDownEstimate
from construction_pm.top_down_estimation_persistence import (
    RECORD_COLUMNS,
    TOP_DOWN_ESTIMATION_TABLES,
    WEIGHT_COLUMNS,
    WEIGHT_SCOPES,
    EstimationWeight,
    InMemoryTopDownEstimationRegister,
    PostgresTopDownEstimationRegister,
    SQLiteTopDownEstimationRegister,
    TopDownEstimationPersistenceError,
    _RECORD_DDL,
    _RECORD_SELECT,
    _WEIGHT_DDL,
    _WEIGHT_SELECT,
    _record_from_row,
    _record_values,
)

TENANT = "T1"
PROJECT = "P1"
OTHER = ("T2", "P1")


def made(*, units: str = "400", adjustment: str | None = None, method: str = "prior_experience",
         resource_class: str = "labor", resource_id: str | None = None, wbs_id: str = "W1",
         points: FunctionPointEstimation | None = None) -> TopDownEstimate:
    return TopDownEstimate(
        resource_class=resource_class,
        method=method,
        wbs_id=wbs_id,
        units=Decimal(units),
        resource_id=resource_id,
        adjustment_percent=None if adjustment is None else Decimal(adjustment),
        function_points=points,
    )


def saved(estimation_id: str = "TDE-1", *, name: str = "Foundation estimate",
          estimate: TopDownEstimate | None = None, created_at: str = "2026-12-18T09:00:00+00:00",
          assumptions: str = "based on the last plant", notes: str = "reviewed",
          plan: dict | None = None) -> EstimateRecord:
    use = estimate or made()
    return EstimateRecord(
        estimation_id=estimation_id,
        scope=None,
        name=name,
        estimate=use,
        adjusted_units=use.adjusted_units,
        total_activities=4,
        created_at=created_at,
        assumptions=assumptions,
        notes=notes,
        plan=plan,
    )


def scoped(record: EstimateRecord, tenant: str = TENANT, project: str = PROJECT) -> EstimateRecord:
    """The register writes tenant/project columns from ``record.scope``, so tests bind it."""

    from dataclasses import replace

    return replace(record, scope=type("S", (), {"tenant_id": tenant, "project_id": project})())


def weight(kind: str, ident: str, value: object, *, tenant: str = TENANT, project: str = PROJECT,
           updated_at: str = "") -> EstimationWeight:
    try:
        number = Decimal(str(value))
    except Exception:  # noqa: BLE001 - a weight the register has to refuse is the point
        number = value
    return EstimationWeight(
        tenant_id=tenant, project_id=project, scope_kind=kind, scope_id=ident,
        weight=number, updated_at=updated_at,
    )


@pytest.fixture()
def conn() -> sqlite3.Connection:
    return sqlite3.connect(":memory:")


@pytest.fixture()
def register(conn: sqlite3.Connection) -> SQLiteTopDownEstimationRegister:
    return SQLiteTopDownEstimationRegister(conn)


# -- the relation matches the code that writes it ----------------------------


def _ddl_columns(statement: str) -> list[str]:
    body = statement[statement.index("(") + 1 :]
    names: list[str] = []
    for line in body.splitlines():
        token = line.strip().rstrip(",")
        if not token or token == ")" or token.upper().startswith("PRIMARY KEY"):
            continue
        names.append(token.split()[0])
    return names


def test_the_column_order_is_one_order_for_every_reader_and_writer() -> None:
    # The decoder reads positions, so the DDL, the SELECT and the INSERT cannot drift apart.
    assert _ddl_columns(_WEIGHT_DDL) == list(WEIGHT_COLUMNS)
    assert _ddl_columns(_RECORD_DDL.split("PRIMARY KEY")[0]) == list(RECORD_COLUMNS)
    assert _WEIGHT_SELECT.split("SELECT ")[1].split(" FROM")[0] == ", ".join(WEIGHT_COLUMNS)
    assert _RECORD_SELECT.split("SELECT ")[1].split(" FROM")[0] == ", ".join(RECORD_COLUMNS)
    values = _record_values(scoped(saved()))
    assert len(values) == len(RECORD_COLUMNS)
    assert [values[RECORD_COLUMNS.index(column)] for column in RECORD_COLUMNS] == list(values)


def test_a_row_decodes_to_the_estimate_that_was_written() -> None:
    record = scoped(
        saved(
            estimate=made(
                units="0",
                adjustment="50",
                method="function_point",
                points=FunctionPointEstimation(
                    ufp=Decimal("202"), tdi=40, average_productivity=Decimal("69")
                ),
            )
        )
    )
    row = list(_record_values(record))
    read_back = _record_from_row(row)
    assert read_back.estimation_id == record.estimation_id
    assert read_back.name == record.name
    assert read_back.method == "function_point"
    assert read_back.assumptions == record.assumptions
    assert read_back.notes == record.notes
    assert read_back.created_at == record.created_at
    assert read_back.total_activities == 4
    assert read_back.apply_count == 0
    assert read_back.applied_at is None
    assert str(read_back.adjusted_units) == str(record.adjusted_units) == "21952.35"
    assert read_back.estimate.function_points is not None
    assert read_back.details() == record.details()


def test_the_function_point_columns_are_null_for_a_prior_experience_record() -> None:
    # Ch.14: the Details section "is blank for estimates that use the Prior Experience method"
    # (printed "Page 54 of 187"). Stored as NULL, not as an empty blob.
    row = dict(zip(RECORD_COLUMNS, _record_values(scoped(saved()))))
    assert row["method"] == "prior_experience"
    for column in ("ufp", "tdi", "average_productivity", "value_adjustment_factor",
                   "final_adjusted_function_points"):
        assert row[column] is None, column
    assert row["adjustment_percent"] is None
    assert row["plan_json"] == "{}"
    assert row["contract_version"] == "p6-top-down-estimation.v1"
    # An adjustment percentage is stored exactly as entered.
    adjusted = dict(zip(RECORD_COLUMNS, _record_values(scoped(saved(estimate=made(units="400", adjustment="50"))))))
    assert adjusted["adjustment_percent"] == "50"
    assert adjusted["adjusted_units"] == "600.00"


# -- weights on SQLite -------------------------------------------------------


def test_weights_round_trip_and_keep_their_spelling(register: SQLiteTopDownEstimationRegister) -> None:
    stored = register.put_weight(weight("wbs", "ROOT", "12.50", updated_at="2026-12-18T09:00:00+00:00"))
    assert stored.updated_at == "2026-12-18T09:00:00+00:00"
    read_back = register.get_weight(TENANT, PROJECT, "wbs", "ROOT")
    assert read_back is not None
    assert str(read_back.weight) == "12.50"  # canonical Decimal text, not a float
    row = read_back.as_row()
    assert row["scope_kind_label_en"] == "WBS"
    assert row["scope_kind_label_fa"] == "عنصر WBS"
    assert row["weight"] == "12.50"


def test_a_repeated_weight_replaces_the_row_it_owns(register: SQLiteTopDownEstimationRegister) -> None:
    register.put_weights(
        [
            weight("wbs", "ROOT", "60", updated_at="2026-12-18T09:00:00+00:00"),
            weight("activity", "A1", "40", updated_at="2026-12-18T09:00:00+00:00"),
        ]
    )
    register.put_weight(weight("wbs", "ROOT", "70", updated_at="2026-12-18T10:00:00+00:00"))
    rows = register.weights(TENANT, PROJECT)
    assert [(row.scope_kind, row.scope_id, str(row.weight)) for row in rows] == [
        ("activity", "A1", "40"),
        ("wbs", "ROOT", "70"),
    ]
    assert register.get_weight(TENANT, PROJECT, "wbs", "ROOT") is not None
    assert register.delete_weight(TENANT, PROJECT, "wbs", "ROOT") is True
    assert register.delete_weight(TENANT, PROJECT, "wbs", "ROOT") is False
    assert [row.scope_id for row in register.weights(TENANT, PROJECT)] == ["A1"]


def test_weights_never_cross_a_tenant_or_project(register: SQLiteTopDownEstimationRegister) -> None:
    register.put_weight(weight("wbs", "ROOT", "60"))
    register.put_weight(weight("wbs", "ROOT", "99", tenant=OTHER[0]))
    register.put_weight(weight("wbs", "ROOT", "11", project="P2"))
    assert str(register.get_weight(TENANT, PROJECT, "wbs", "ROOT").weight) == "60"
    assert [(row.tenant_id, row.project_id) for row in register.weights(TENANT, PROJECT)] == [
        (TENANT, PROJECT)
    ]
    assert register.delete_weight(OTHER[0], "P9", "wbs", "ROOT") is False


def test_a_weight_refuses_a_share_that_cannot_be_relative(register: SQLiteTopDownEstimationRegister) -> None:
    for bad, code in [
        (weight("wbs", "ROOT", "-1"), "INVALID_WEIGHT"),
        (weight("wbs", "ROOT", "x"), "INVALID_WEIGHT"),
        (weight("project", "ROOT", "5"), "INVALID_WEIGHT_SCOPE_KIND"),
        (weight("wbs", "   ", "5"), "INVALID_SCOPE_ID"),
        (weight("wbs", "ROOT", "5", tenant=" "), "INVALID_TENANT_ID"),
        (weight("wbs", "ROOT", "5", project=None), "INVALID_PROJECT_ID"),
    ]:
        with pytest.raises(TopDownEstimationPersistenceError) as caught:
            register.put_weight(bad)
        assert caught.value.code == code, bad
    # Zero is a legitimate answer: it takes no share. Ch.11's rule is that a weight exists.
    assert WEIGHT_SCOPES == ("wbs", "activity")
    assert str(register.put_weight(weight("wbs", "ZERO", "0")).weight) == "0"


# -- saved estimates on SQLite ----------------------------------------------


def test_a_saved_estimate_comes_back_as_a_record(register: SQLiteTopDownEstimationRegister) -> None:
    register.save_record(scoped(saved(plan={"total_units": "600.00", "activities": 4})))
    read_back = register.record(TENANT, PROJECT, "TDE-1")
    assert read_back is not None
    assert read_back.name == "Foundation estimate"
    assert read_back.plan == {"total_units": "600.00", "activities": 4}
    assert json.loads(json.dumps(read_back.plan))["activities"] == 4
    assert read_back.as_row()["adjusted_units"] == "400.00"
    assert register.record(TENANT, PROJECT, "TDE-missing") is None
    assert register.record(OTHER[0], PROJECT, "TDE-1") is None


def test_saving_the_same_id_again_updates_the_record_in_place(
    register: SQLiteTopDownEstimationRegister
) -> None:
    register.save_record(scoped(saved(name="first")))
    register.save_record(scoped(saved(name="second")))
    rows = register.records(TENANT, PROJECT)
    assert len(rows) == 1
    assert rows[0].name == "second"


def test_the_history_list_is_newest_first_and_filterable(
    register: SQLiteTopDownEstimationRegister
) -> None:
    # Ch.14's History list shows one row per saved estimate; CUBI orders it newest-first by the
    # Date column the same page names.
    register.save_record(scoped(saved("TDE-a", created_at="2026-12-01T00:00:00+00:00")))
    register.save_record(scoped(saved("TDE-b", created_at="2026-12-05T00:00:00+00:00")))
    register.save_record(
        scoped(
            saved(
                "TDE-c",
                created_at="2026-12-03T00:00:00+00:00",
                estimate=made(
                    units="0",
                    method="function_point",
                    wbs_id="W2",
                    points=FunctionPointEstimation(
                        ufp=Decimal("202"), tdi=40, average_productivity=Decimal("69")
                    ),
                ),
            )
        )
    )
    assert [row.estimation_id for row in register.records(TENANT, PROJECT)] == [
        "TDE-b",
        "TDE-c",
        "TDE-a",
    ]
    assert [row.estimation_id for row in register.records(TENANT, PROJECT, wbs_id="W2")] == ["TDE-c"]
    assert [row.estimation_id for row in register.records(TENANT, PROJECT, method="function_point")] == [
        "TDE-c"
    ]
    assert [row.estimation_id for row in register.records(TENANT, PROJECT, limit=2)] == ["TDE-b", "TDE-c"]
    assert len(register.records(TENANT, PROJECT, limit=0)) == 1  # a zero page still answers


def test_applying_a_record_marks_it_without_touching_the_estimate(
    register: SQLiteTopDownEstimationRegister,
) -> None:
    register.save_record(scoped(saved()))
    marked = register.mark_applied(TENANT, PROJECT, "TDE-1", applied_at="2026-12-18T10:00:00+00:00")
    assert marked is not None
    assert marked.apply_count == 1
    assert marked.applied_at == "2026-12-18T10:00:00+00:00"
    assert marked.name == "Foundation estimate"
    assert str(marked.adjusted_units) == "400.00"
    again = register.mark_applied(TENANT, PROJECT, "TDE-1", applied_at="2026-12-18T11:00:00+00:00")
    assert again.apply_count == 2
    assert again.estimate.adjustment_percent is None
    assert register.mark_applied(TENANT, PROJECT, "TDE-nope") is None
    assert register.records(TENANT, PROJECT)[0].apply_count == 2


def test_the_register_survives_reopening_the_same_database(conn: sqlite3.Connection) -> None:
    SQLiteTopDownEstimationRegister(conn).save_record(scoped(saved()))
    SQLiteTopDownEstimationRegister(conn).put_weight(weight("wbs", "ROOT", "60"))
    reopened = SQLiteTopDownEstimationRegister(conn)
    assert reopened.record(TENANT, PROJECT, "TDE-1") is not None
    assert [row.scope_id for row in reopened.weights(TENANT, PROJECT)] == ["ROOT"]


# -- the two in-memory backends answer alike --------------------------------


@pytest.mark.parametrize("backend", ["sqlite", "memory"])
def test_every_read_the_service_needs_behaves_the_same_way(backend: str) -> None:
    store = (
        SQLiteTopDownEstimationRegister(sqlite3.connect(":memory:"))
        if backend == "sqlite"
        else InMemoryTopDownEstimationRegister()
    )
    store.put_weights([weight("wbs", "ROOT", "60"), weight("activity", "A1", "40")])
    store.put_weight(weight("activity", "A1", "45"))
    assert [(row.scope_kind, row.scope_id, str(row.weight)) for row in store.weights(TENANT, PROJECT)] == [
        ("activity", "A1", "45"),
        ("wbs", "ROOT", "60"),
    ]
    store.save_record(scoped(saved("TDE-x", created_at="2026-12-02T00:00:00+00:00")))
    store.save_record(scoped(saved("TDE-y", created_at="2026-12-04T00:00:00+00:00")))
    assert [row.estimation_id for row in store.records(TENANT, PROJECT)] == ["TDE-y", "TDE-x"]
    marked = store.mark_applied(TENANT, PROJECT, "TDE-x")
    assert marked.apply_count == 1 and marked.applied_at
    assert store.delete_weight(TENANT, PROJECT, "activity", "A1") is True
    assert store.get_weight(TENANT, PROJECT, "activity", "A1") is None
    assert store.record(TENANT, PROJECT, "TDE-y").name == "Foundation estimate"


def test_the_memory_backend_refuses_the_same_rows_the_database_does() -> None:
    store = InMemoryTopDownEstimationRegister()
    with pytest.raises(TopDownEstimationPersistenceError) as caught:
        store.put_weight(weight("wbs", "ROOT", "-3"))
    assert caught.value.code == "INVALID_WEIGHT"
    assert store.records("other", "project") == []


# -- migration step 65 ------------------------------------------------------


class _Result:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _RecordingConnection:
    def __init__(self) -> None:
        self.statements: list[str] = []
        self.events: list[str] = []

    def execute(self, sql: str, params=()):
        self.statements.append(sql)
        self.events.append("statement")
        return _Result()

    def commit(self) -> None:
        self.events.append("commit")

    @contextmanager
    def transaction(self):
        self.events.append("begin")
        yield

    def text(self) -> str:
        return "\n".join(self.statements)


def test_step_65_creates_the_register_and_nothing_else() -> None:
    connection = _RecordingConnection()

    _initialize_top_down_estimation_register(connection)  # type: ignore[arg-type]

    sql = " ".join(connection.text().split())
    for table in TOP_DOWN_ESTIMATION_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql, table
    # The cold-start is serialized, and the hardening is a comment lock, not a data rewrite.
    assert "pg_advisory_xact_lock" in sql
    for statement in connection.statements:
        head = " ".join(statement.split()).upper()
        # Schema and the row-level-security block only: a deployment step that rewrote a stored
        # weight or a saved estimate would silently re-decide somebody's estimate.
        assert head.startswith("CREATE ") or head.startswith("SELECT ") or head.startswith("DO ") \
            or "COMMENT ON" in head, statement
    assert "PRIMARY KEY (tenant_id, project_id, scope_kind, scope_id)" in sql
    assert "PRIMARY KEY (tenant_id, project_id, estimation_id)" in sql
    assert "plan_json TEXT NOT NULL" in sql


def test_step_65_leaves_the_transaction_to_the_migration() -> None:
    connection = _RecordingConnection()

    _initialize_top_down_estimation_register(connection)  # type: ignore[arg-type]

    assert "commit" not in connection.events and "begin" not in connection.events


def test_step_65_is_portable_to_psycopg() -> None:
    # No ``?`` binds and no ``executescript``: one deployed statement per ``execute`` call.
    connection = _RecordingConnection()

    _initialize_top_down_estimation_register(connection)  # type: ignore[arg-type]

    joined = " ".join(connection.text().split()).upper()
    assert "EXECUTESCRIPT" not in joined and "PRAGMA" not in joined
    for statement in connection.statements:
        assert "?" not in statement, statement


def test_step_65_holds_its_slot_behind_the_job_service_head() -> None:
    # Step 66 (the status-update register) was appended behind this one under rule 2, so the tail
    # claim moves to that step while this one keeps its own slot and its contiguity proof.
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == "top-down-estimation-register"]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == 65
    assert step.revision == 1
    assert step.run is _initialize_top_down_estimation_register
    assert PRODUCTION_STEPS[-1].version == 80
    assert PRODUCTION_STEPS[-1].name == "resource-assignment-progress-columns"
    assert PRODUCTION_STEPS[64].name == "top-down-estimation-register"
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )


def test_the_deployed_class_and_the_preview_class_share_one_relation_text() -> None:
    # Two dialects drift; one DDL text cannot. The Postgres register issues the same tables the
    # SQLite register creates in ``__init__``.
    connection = _RecordingConnection()

    PostgresTopDownEstimationRegister(connection).initialize()  # type: ignore[arg-type]

    created = [statement for statement in connection.statements if statement.startswith("CREATE TABLE")]
    assert created == [_WEIGHT_DDL, _RECORD_DDL]
