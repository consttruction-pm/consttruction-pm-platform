import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.cost_expense_store import P6ExpenseCostStore
from construction_pm.cost_persistence import (
    CostAccount,
    CostIdempotencyReuse,
    CostRevisionConflict,
    Expense,
)
from construction_pm.cost_postgres import (
    PostgresCostAccountStore,
    initialize_cost_account_schema,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
ACTOR = "user-cost-account-live"


def connect():
    import psycopg

    return psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"])


def _account(tenant_id: str, project_id: str, account_id: str, **overrides) -> CostAccount:
    values = {
        "tenant_id": tenant_id,
        "project_id": project_id,
        "account_id": account_id,
        "name": "Civil",
        "parent_account_id": None,
        "description": "Civil works",
        "is_default": False,
    }
    values.update(overrides)
    return CostAccount(**values)


def _expense(tenant_id: str, project_id: str, **overrides) -> Expense:
    values = {
        "tenant_id": tenant_id,
        "project_id": project_id,
        "expense_id": "EXP-ACC-1",
        "name": "Concrete",
        "category": "material",
        "currency": "USD",
        "expense_date": "2026-11-15",
        "accrual_type": "START",
        "planned_amount": Decimal("400.00"),
        "actual_amount": Decimal("250.00"),
        "remaining_amount": Decimal("150.00"),
    }
    values.update(overrides)
    return Expense(**values)


def test_postgres_account_register_crud_audit_and_dependencies():
    suffix = uuid.uuid4().hex
    tenant_id = f"tenant-cost-acc-{suffix}"
    project_id = f"project-cost-acc-{suffix}"
    with connect() as conn:
        store = PostgresCostAccountStore(conn)
        store.initialize()
        created = store.create_account(
            _account(tenant_id, project_id, "CA-1"),
            idempotency_key="acct-1",
            actor_id=ACTOR,
            occurred_at=NOW,
        )
        assert created.revision == 1
        assert store.create_account(
            _account(tenant_id, project_id, "CA-1"),
            idempotency_key="acct-1",
            actor_id=ACTOR,
            occurred_at=NOW,
        ) == created
        with pytest.raises(CostIdempotencyReuse):
            store.create_account(
                _account(tenant_id, project_id, "CA-1", name="Different"),
                idempotency_key="acct-1",
                actor_id=ACTOR,
                occurred_at=NOW,
            )

        # The store commits nothing; the caller's transaction owns durability.
        conn.commit()

        updated = store.update_account(
            _account(tenant_id, project_id, "CA-1", name="Civil renamed"),
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
        )
        assert updated.revision == 2
        with pytest.raises(CostRevisionConflict):
            store.update_account(
                _account(tenant_id, project_id, "CA-1", name="Stale"),
                expected_revision=1,
                actor_id=ACTOR,
                occurred_at=NOW,
            )
        conn.commit()

        store.create_account(
            _account(tenant_id, project_id, "CA-2"),
            idempotency_key="acct-2",
            actor_id=ACTOR,
            occurred_at=NOW,
        )
        store.update_account(
            _account(tenant_id, project_id, "CA-2", parent_account_id="CA-1"),
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
        )

        names = [item.account.account_id for item in store.list_accounts(tenant_id, project_id)]
        assert names == ["CA-1", "CA-2"]

        # A child blocks the parent delete and nothing is removed.
        with pytest.raises(ValueError, match="COST_ACCOUNT_HAS_CHILDREN"):
            store.delete_account(
                tenant_id=tenant_id,
                project_id=project_id,
                account_id="CA-1",
                expected_revision=2,
                actor_id=ACTOR,
                occurred_at=NOW,
                reason="try parent",
            )
        conn.commit()
        assert store.get_account(tenant_id, project_id, "CA-1").revision == 2

        # Default switching bumps both rows in one transaction.
        store.set_default_account(
            tenant_id=tenant_id,
            project_id=project_id,
            account_id="CA-1",
            expected_revision=2,
            actor_id=ACTOR,
            occurred_at=NOW,
        )
        store.set_default_account(
            tenant_id=tenant_id,
            project_id=project_id,
            account_id="CA-2",
            expected_revision=2,
            actor_id=ACTOR,
            occurred_at=NOW,
        )
        defaults = [
            item.account.account_id
            for item in store.list_accounts(tenant_id, project_id)
            if item.account.is_default
        ]
        assert defaults == ["CA-2"]
        conn.commit()

        history = store.account_history(tenant_id, project_id, "CA-1")
        assert [(event.revision, event.event_type) for event in history] == [
            (1, "created"),
            (2, "updated"),
            (3, "default_changed"),
            (4, "default_cleared"),
        ]

        # Tenant/project isolation.
        other = f"{project_id}-other"
        assert store.list_accounts(tenant_id, other) == ()
        with pytest.raises(KeyError):
            store.get_account(f"{tenant_id}-other", project_id, "CA-1")


def test_postgres_account_delete_is_blocked_by_a_register_expense():
    suffix = uuid.uuid4().hex
    tenant_id = f"tenant-cost-acc-use-{suffix}"
    project_id = f"project-cost-acc-use-{suffix}"
    with connect() as conn:
        account_store = PostgresCostAccountStore(conn)
        account_store.initialize()
        store = P6ExpenseCostStore(
            account_store,
            conn,
            dialect="postgres",
            revision_resolver=lambda tenant, project: 11,
        )
        store.initialize()
        store.create_account(
            _account(tenant_id, project_id, "CA-USE"),
            idempotency_key="acct-use",
            actor_id=ACTOR,
            occurred_at=NOW,
        )
        store.create_expense(
            _expense(tenant_id, project_id, cost_account_id="CA-USE"),
            idempotency_key="exp-use",
            actor_id=ACTOR,
            occurred_at=NOW,
        )
        conn.commit()

        with pytest.raises(ValueError, match="COST_ACCOUNT_IN_USE"):
            store.delete_account(
                tenant_id=tenant_id,
                project_id=project_id,
                account_id="CA-USE",
                expected_revision=1,
                actor_id=ACTOR,
                occurred_at=NOW,
            )
        conn.commit()
        assert account_store.get_account(tenant_id, project_id, "CA-USE").revision == 1

        store.delete_expense(
            tenant_id=tenant_id,
            project_id=project_id,
            expense_id="EXP-ACC-1",
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
        )
        store.delete_account(
            tenant_id=tenant_id,
            project_id=project_id,
            account_id="CA-USE",
            expected_revision=1,
            actor_id=ACTOR,
            occurred_at=NOW,
            reason="unused",
        )
        conn.commit()
        with pytest.raises(KeyError):
            account_store.get_account(tenant_id, project_id, "CA-USE")
        events = account_store.account_history(tenant_id, project_id, "CA-USE")
        assert events[-1].event_type == "deleted"


def test_postgres_cost_account_schema_is_idempotent():
    with connect() as conn:
        for _ in range(2):
            initialize_cost_account_schema(conn)
        columns = {
            str(row[0])
            for row in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() "
                "AND table_name = 'project_cost_account'"
            ).fetchall()
        }
        assert {
            "tenant_id",
            "project_id",
            "account_id",
            "idempotency_key",
            "fingerprint",
            "revision",
            "is_default",
            "account_json",
        } <= columns
