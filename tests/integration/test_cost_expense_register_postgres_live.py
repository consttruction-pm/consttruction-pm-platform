import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.cost_expense_store import P6ExpenseCostStore
from construction_pm.cost_persistence import CostIdempotencyReuse, CostRevisionConflict, Expense
from construction_pm.p6_expense_repository import PostgresP6ExpenseRepository

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
ACTOR = "user-cost-live"


def connect():
    import psycopg

    return psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"])


class _UnusedAccounts:
    """The expense half of the register does not depend on account storage."""

    def initialize(self) -> None:
        return None

    def get_account(self, tenant_id, project_id, account_id):
        raise KeyError("COST_ACCOUNT_NOT_FOUND")

    def __getattr__(self, name):  # pragma: no cover - explicit test guard
        raise AssertionError(f"unexpected account call: {name}")


def _expense(tenant_id: str, project_id: str, **overrides) -> Expense:
    values = {
        "tenant_id": tenant_id,
        "project_id": project_id,
        "expense_id": "EXP-PG-1",
        "name": "Concrete",
        "category": "material",
        "currency": "USD",
        "activity_id": "A100",
        "wbs_id": "WBS-1",
        "expense_date": "2026-11-15",
        "accrual_type": "UNIFORM",
        "planned_amount": Decimal("1000.00"),
        "actual_amount": Decimal("600.00"),
        "remaining_amount": Decimal("400.00"),
        "note": "postgres register",
    }
    values.update(overrides)
    return Expense(**values)


def test_postgres_register_round_trip_revision_and_native_visibility():
    suffix = uuid.uuid4().hex
    tenant_id = f"tenant-cost-live-{suffix}"
    project_id = f"project-cost-live-{suffix}"
    with connect() as conn:
        store = P6ExpenseCostStore(
            _UnusedAccounts(),
            conn,
            dialect="postgres",
            revision_resolver=lambda tenant, project: 11,
        )
        store.initialize()
        expense = _expense(tenant_id, project_id)
        created = store.create_expense(
            expense, idempotency_key="idem-live-1", actor_id=ACTOR, occurred_at=NOW
        )
        assert created.revision == 1
        assert store.create_expense(
            expense, idempotency_key="idem-live-1", actor_id=ACTOR, occurred_at=NOW
        ) == created
        with pytest.raises(CostIdempotencyReuse):
            store.create_expense(
                _expense(tenant_id, project_id, name="Different"),
                idempotency_key="idem-live-1",
                actor_id=ACTOR,
                occurred_at=NOW,
            )

        native = PostgresP6ExpenseRepository(conn)
        native.initialize()
        scope = BackendScope(tenant_id, project_id, 11)
        assert native.get(scope, "EXP-PG-1").planned_cost == Decimal("1000.00")

        updated = store.update_expense(
            _expense(tenant_id, project_id, actual_amount=Decimal("750.00")),
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
        )
        assert updated.revision == 2
        with pytest.raises(CostRevisionConflict):
            store.update_expense(
                _expense(tenant_id, project_id, actual_amount=Decimal("1.00")),
                expected_revision=1,
                actor_id=ACTOR,
                occurred_at=NOW,
            )
        assert native.get(scope, "EXP-PG-1").actual_cost == Decimal("750.00")

        events = store.expense_history(tenant_id, project_id, "EXP-PG-1")
        assert [(event.revision, event.event_type) for event in events] == [
            (1, "created"),
            (2, "updated"),
        ]

        store.delete_expense(
            tenant_id=tenant_id,
            project_id=project_id,
            expense_id="EXP-PG-1",
            expected_revision=2,
            actor_id=ACTOR,
            occurred_at=NOW,
            reason="live cleanup",
        )
        assert native.get(scope, "EXP-PG-1") is None
        assert store.expense_history(tenant_id, project_id, "EXP-PG-1")[-1].event_type == "deleted"

        # Project isolation: another project in the same tenant sees nothing.
        assert store.list_expenses(tenant_id, f"{project_id}-other") == ()


def test_postgres_register_schema_is_idempotent_on_existing_table():
    with connect() as conn:
        repo = PostgresP6ExpenseRepository(conn)
        repo.initialize()
        from construction_pm.cost_expense_store import initialize_cost_expense_schema

        for _ in range(2):
            initialize_cost_expense_schema(conn, dialect="postgres")
        columns = {
            str(row[0])
            for row in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = 'p6_expense'"
            ).fetchall()
        }
        assert {
            "cost_account_id",
            "accrual_type",
            "record_revision",
            "idempotency_key",
            "fingerprint",
        } <= columns


def test_step_86_converges_a_pre_cost_001_expense_register_for_the_reads():
    """F-17's exact failure and its correction, on a real engine, rolled back.

    The deployment's ``p6_expense`` predates COST-001's Help Expenses-tab pair, so
    every read that names ``vendor`` raised ``UndefinedColumn`` and
    ``GET /api/projects/<pid>/p6/expenses`` answered a bare ``500 INTERNAL_ERROR``.
    The table is rebuilt in its step-24 shape inside one transaction that is
    rolled back at the end, so the register -- rows and all -- is exactly as it was
    afterwards, which is why this leg runs the DROP at all.
    """
    psycopg = pytest.importorskip("psycopg")
    from construction_pm.deployment.migrations import (
        _initialize_expense_register_cost_columns,
    )

    suffix = uuid.uuid4().hex[:8]
    scope = BackendScope(f"tenant-f17-{suffix}", f"project-f17-{suffix}", 1)
    conn = connect()
    try:
        conn.execute("DROP TABLE IF EXISTS p6_expense")
        conn.execute(
            """CREATE TABLE p6_expense (
              tenant_id TEXT NOT NULL,
              project_id TEXT NOT NULL,
              project_revision BIGINT NOT NULL,
              expense_id TEXT NOT NULL,
              name TEXT NOT NULL,
              category TEXT NOT NULL,
              activity_id TEXT,
              wbs_id TEXT,
              expense_date TEXT,
              planned_cost TEXT,
              actual_cost TEXT,
              remaining_cost TEXT,
              currency TEXT,
              note TEXT,
              cost_account_id TEXT,
              accrual_type TEXT,
              record_revision BIGINT NOT NULL DEFAULT 1,
              idempotency_key TEXT,
              fingerprint TEXT,
              PRIMARY KEY (tenant_id, project_id, expense_id)
            )"""
        )
        repo = PostgresP6ExpenseRepository(conn)

        # The measured pre-condition, in a savepoint so the outer transaction
        # stays usable after the statement aborts.
        with pytest.raises(psycopg.errors.UndefinedColumn, match="vendor"):
            with conn.transaction():
                repo.get(scope, "EXP-F17-1")

        _initialize_expense_register_cost_columns(conn)

        # The route's own reads answer instead of raising.
        assert repo.get(scope, "EXP-F17-1") is None
        assert repo.list(scope) == ()
        columns = {
            str(row[0])
            for row in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = 'p6_expense'"
            ).fetchall()
        }
        assert {"vendor", "auto_compute_actuals"} <= columns, columns
        # Nothing already stored was rewritten: the pair arrives empty/defaulted.
        assert conn.execute("SELECT count(*) FROM p6_expense").fetchone()[0] == 0
    finally:
        conn.rollback()
        conn.close()