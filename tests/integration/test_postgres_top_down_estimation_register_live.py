"""Migration step 65's top-down register on a live PostgreSQL server (TOOLS-006).

``tests/test_top_down_estimation_persistence.py`` pins the register's decisions offline (which step
emits which relation, that the columns match the writer, that a weight refuses a non-positive share)
and ``tests/test_top_down_estimation_production_composition.py`` pins the mount, including the rule
that composition creates nothing on this engine. Neither can judge what this file does: that on a
real deployment the estimation weights an Apply depends on, and the estimate "Save As" keeps, become
*server state* -- committed on one connection, readable on another, replaced rather than duplicated
when the same WBS element is typed twice, invisible to a second tenant, and left alone by an idle
boot.

That matters here more than in a read-only window: Ch.11's procedure ("you must first assign
estimation weights to WBS elements and activities", printed "Page 27 of 31") stores numbers that a
later Apply reads back. If step 65 had created no relation on the deployment, the window would still
list the WBS -- ``row()`` reads the master repositories -- and then answer every Apply with an
empty weight set, which is a wrong estimate rather than a refusal.

The file lives under ``tests/integration/test_postgres_*.py`` because that is the pattern the
``PostgreSQL Integration`` job selects. Requires ``CONSTRUCTION_PM_POSTGRES_DSN``; skipped otherwise.
Everything happens inside a schema created for this run and dropped at the end, so no relation
belonging to another line or tenant is touched.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.deployment.migrations import apply_migrations
from construction_pm.top_down_estimation import EstimateRecord, TopDownEstimate
from construction_pm.top_down_estimation_persistence import (
    RECORD_COLUMNS,
    TOP_DOWN_ESTIMATION_TABLES,
    WEIGHT_COLUMNS,
    EstimationWeight,
    PostgresTopDownEstimationRegister,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

_STEP_VERSION = 65
_TENANT = "tenant-live-65"
_OTHER_TENANT = "tenant-live-65-other"
_PROJECT = "project-live-65"
_SCOPE = BackendScope(_TENANT, _PROJECT, 9)


def _estimate(**overrides) -> TopDownEstimate:
    values = {
        "resource_class": "labor",
        "method": "prior_experience",
        "wbs_id": "W-1",
        "units": Decimal("400"),
        "adjustment_percent": Decimal("50"),
    }
    values.update(overrides)
    return TopDownEstimate(**values)


def _record(estimation_id: str = "td-live-1", *, name: str = "Foundation estimate",
            estimate: TopDownEstimate | None = None,
            created_at: str = "2026-12-18T09:00:00+00:00") -> EstimateRecord:
    use = estimate or _estimate()
    return EstimateRecord(
        estimation_id=estimation_id,
        scope=_SCOPE,
        name=name,
        estimate=use,
        adjusted_units=use.adjusted_units,
        total_activities=4,
        created_at=created_at,
        assumptions="groundwater at level B1",
        notes="reviewed with the site engineer",
        plan={"rows": [], "total_units": "600.00"},
    )


def _weight(kind: str, ident: str, value: str, *, tenant: str = _TENANT) -> EstimationWeight:
    return EstimationWeight(
        tenant_id=tenant, project_id=_PROJECT, scope_kind=kind, scope_id=ident,
        weight=Decimal(value),
    )


@pytest.fixture()
def deployed():
    """One fresh schema, migrated from scratch, dropped whatever the test concludes."""

    import psycopg

    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    schema = f"cubi_step65_{uuid.uuid4().hex[:12]}"
    admin = psycopg.connect(dsn, autocommit=True)
    admin.execute(f'CREATE SCHEMA "{schema}"')
    connection = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
    other = psycopg.connect(dsn, autocommit=True, options=f"-c search_path={schema}")
    try:
        yield connection, other
    finally:
        other.close()
        connection.close()
        admin.execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.close()


def _columns(connection, table: str) -> list[str]:
    return [
        row[0]
        for row in connection.execute(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_schema = current_schema() AND table_name = %s"
            " ORDER BY ordinal_position",
            (table,),
        ).fetchall()
    ]


def test_a_deployed_database_creates_the_two_register_relations(deployed) -> None:
    """The step runs with the rest of the registry, and the names match what the code declares."""

    connection, _other = deployed
    boot = apply_migrations(connection)
    assert not boot.failed, [entry["signature"] for entry in boot.failed]
    assert _STEP_VERSION in [step["version"] for step in boot.applied]
    for relation in TOP_DOWN_ESTIMATION_TABLES:
        assert connection.execute(
            "SELECT to_regclass(%s)::text", (relation,)
        ).fetchone()[0] == relation
    assert _columns(connection, "top_down_estimation_weight") == list(WEIGHT_COLUMNS)
    assert _columns(connection, "top_down_estimation_record") == list(RECORD_COLUMNS)


def test_weights_and_a_saved_estimate_survive_a_second_connection(deployed) -> None:
    """Committed state, not session state: the Apply in a later request reads what this request
    stored, and the estimate "Save As" kept comes back with its arithmetic intact."""

    connection, other = deployed
    apply_migrations(connection)
    register = PostgresTopDownEstimationRegister(connection)
    register.put_weights([
        _weight("wbs", "W-1", "30"),
        _weight("activity", "A-1", "60"),
        _weight("activity", "A-2", "40"),
    ])
    register.save_record(_record())

    reader = PostgresTopDownEstimationRegister(other)
    assert [(w.scope_kind, w.scope_id, str(w.weight)) for w in reader.weights(_TENANT, _PROJECT)] == [
        ("activity", "A-1", "60"), ("activity", "A-2", "40"), ("wbs", "W-1", "30")
    ]
    record = reader.record(_TENANT, _PROJECT, "td-live-1")
    assert record is not None
    assert record.name == "Foundation estimate"
    assert str(record.estimate.units) == "400"
    assert str(record.adjusted_units) == "600.00"
    assert record.assumptions == "groundwater at level B1"
    assert record.apply_count == 0 and record.applied_at is None
    # History's Date column is a stored value, not the request clock (printed "Page 73 of 187").
    assert record.created_at == "2026-12-18T09:00:00+00:00"


def test_the_same_scope_twice_replaces_the_weight_it_ownes(deployed) -> None:
    """Ch.14's Estimated Weight column is one number per row, so retyping it must not leave two
    shares that a later Apply silently splits between."""

    connection, other = deployed
    apply_migrations(connection)
    register = PostgresTopDownEstimationRegister(connection)
    register.put_weight(_weight("activity", "A-1", "60"))
    register.put_weight(_weight("activity", "A-1", "75"))

    rows = PostgresTopDownEstimationRegister(other).weights(_TENANT, _PROJECT)
    assert [(str(r.weight), r.scope_id) for r in rows] == [("75", "A-1")]


def test_the_register_never_answers_another_tenant(deployed) -> None:
    """The weights are read through (tenant, project) in every statement; an empty answer for a
    neighbour is what keeps one planner's shares out of another project's Apply."""

    connection, other = deployed
    apply_migrations(connection)
    PostgresTopDownEstimationRegister(connection).put_weights([
        _weight("wbs", "W-1", "30"),
        _weight("activity", "A-1", "60"),
    ])
    PostgresTopDownEstimationRegister(connection).save_record(_record())

    reader = PostgresTopDownEstimationRegister(other)
    assert reader.weights(_OTHER_TENANT, _PROJECT) == []
    assert reader.records(_OTHER_TENANT, _PROJECT) == []
    assert reader.record(_OTHER_TENANT, _PROJECT, "td-live-1") is None
    assert reader.get_weight(_OTHER_TENANT, _PROJECT, "wbs", "W-1") is None
    # ... and the owner still sees its own rows afterwards.
    assert len(reader.weights(_TENANT, _PROJECT)) == 2


def test_marking_an_estimate_applied_moves_only_the_apply_counters(deployed) -> None:
    """History's replay is the same estimate counted again: Ch.11's step 13 keeps the number, so a
    second Apply must not change units, name or plan."""

    connection, other = deployed
    apply_migrations(connection)
    register = PostgresTopDownEstimationRegister(connection)
    register.save_record(_record())
    stamp = datetime.now(timezone.utc).isoformat()
    marked = register.mark_applied(_TENANT, _PROJECT, "td-live-1", applied_at=stamp)
    again = register.mark_applied(_TENANT, _PROJECT, "td-live-1", applied_at=stamp)
    assert (marked.apply_count, again.apply_count) == (1, 2)

    read = PostgresTopDownEstimationRegister(other).record(_TENANT, _PROJECT, "td-live-1")
    assert read.apply_count == 2 and read.applied_at == stamp
    assert str(read.estimate.units) == "400" and read.name == "Foundation estimate"
    assert read.plan == {"rows": [], "total_units": "600.00"}


def test_an_idle_boot_leaves_the_stored_estimates_alone(deployed) -> None:
    """A redeploy runs the registry again; nothing here is rebuilt, rewritten or lost."""

    connection, other = deployed
    apply_migrations(connection)
    PostgresTopDownEstimationRegister(connection).put_weight(_weight("activity", "A-1", "60"))
    PostgresTopDownEstimationRegister(connection).save_record(_record())

    second = apply_migrations(other)
    assert second.applied == (), [step["version"] for step in second.applied]
    assert not second.failed, [entry["signature"] for entry in second.failed]
    reader = PostgresTopDownEstimationRegister(other)
    assert [(w.scope_id, str(w.weight)) for w in reader.weights(_TENANT, _PROJECT)] == [("A-1", "60")]
    assert reader.records(_TENANT, _PROJECT)[0].estimation_id == "td-live-1"


def test_a_deleting_weight_leaves_the_saved_estimate_intact(deployed) -> None:
    """Clearing an Estimated Weight row is a dialog edit; the estimate already saved through
    "Save As" keeps its own copy of the numbers it was computed from."""

    connection, other = deployed
    apply_migrations(connection)
    register = PostgresTopDownEstimationRegister(connection)
    register.put_weight(_weight("activity", "A-1", "60"))
    register.save_record(_record())

    assert register.delete_weight(_TENANT, _PROJECT, "activity", "A-1") is True
    assert register.delete_weight(_TENANT, _PROJECT, "activity", "A-1") is False
    reader = PostgresTopDownEstimationRegister(other)
    assert reader.weights(_TENANT, _PROJECT) == []
    assert reader.record(_TENANT, _PROJECT, "td-live-1") is not None
