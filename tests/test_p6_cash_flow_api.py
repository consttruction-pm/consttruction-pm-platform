from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.cost_persistence import Expense, StoredExpense
from construction_pm.p6_cash_flow_api import P6CashFlowAPI
from construction_pm.p6_cash_flow_read_model import (
    P6_CASH_FLOW_READ_MODEL_VERSION,
    P6CashFlowReadModelError,
    P6CashFlowService,
)

SCOPE = BackendScope("t1", "p1", 4)


class Source:
    def __init__(self, expenses: tuple[Expense, ...]) -> None:
        self.expenses = expenses

    def list_expenses(self, tenant_id: str, project_id: str):
        return tuple(StoredExpense(expense, 1) for expense in self.expenses)


def _expense(**overrides) -> Expense:
    base = dict(
        tenant_id="t1",
        project_id="p1",
        expense_id="E-1",
        name="Concrete",
        category="material",
        currency="USD",
        wbs_id="W-1",
        expense_date="2026-11-02",
        planned_amount=Decimal("100.00"),
        actual_amount=Decimal("40.00"),
    )
    base.update(overrides)
    return Expense(**base)


def _api(expenses: tuple[Expense, ...]) -> P6CashFlowAPI:
    return P6CashFlowAPI(P6CashFlowService(Source(expenses)), default_project_policy())


def _auth(roles=frozenset({"viewer"})) -> AuthorizationContext:
    return AuthorizationContext("t1", "p1", "u1", roles)


def test_read_returns_the_shared_core_cash_flow_projection():
    api = _api((_expense(),))
    payload = api.read(
        SCOPE,
        from_date="2026-11-01",
        to_date="2026-11-30",
        currency="USD",
        auth_context=_auth(),
    )
    assert payload["contract_version"] == P6_CASH_FLOW_READ_MODEL_VERSION
    assert payload["kind"] == "p6_cash_flow_read_model"
    assert payload["scope"] == {
        "tenant_id": "t1",
        "project_id": "p1",
        "project_revision": 4,
    }
    assert payload["query"] == {
        "from_date": "2026-11-01",
        "to_date": "2026-11-30",
        "currency": "USD",
        "granularity": "MONTH",
        "group_by": "NONE",
    }
    assert payload["planned_total"] == "100.00"
    assert payload["actual_total"] == "40.00"
    assert payload["rows"][0]["buckets"][0]["period_start"] == "2026-11-01"


def test_read_forwards_group_by_and_accepts_date_objects():
    api = _api(
        (
            _expense(wbs_id="W-1"),
            _expense(expense_id="E-2", wbs_id=None),
        )
    )
    payload = api.read(
        SCOPE,
        from_date=date(2026, 11, 1),
        to_date=date(2026, 11, 30),
        currency="USD",
        group_by="WBS",
        auth_context=_auth(),
    )
    assert [row["group_key"] for row in payload["rows"]] == ["W-1", "__UNATTRIBUTED__"]


def test_read_rejects_cross_scope_context():
    api = _api((_expense(),))
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        api.read(
            SCOPE,
            from_date="2026-11-01",
            to_date="2026-11-30",
            currency="USD",
            auth_context=AuthorizationContext("t2", "p1", "u1"),
        )


def test_read_requires_project_read_permission():
    api = _api((_expense(),))
    with pytest.raises(AuthorizationError, match="project.read"):
        api.read(
            SCOPE,
            from_date="2026-11-01",
            to_date="2026-11-30",
            currency="USD",
            auth_context=_auth(roles=frozenset()),
        )


def test_read_rejects_unsupported_contract_version():
    api = _api((_expense(),))
    with pytest.raises(
        P6CashFlowReadModelError, match="CASH_FLOW_CONTRACT_VERSION_UNSUPPORTED"
    ):
        api.read(
            SCOPE,
            from_date="2026-11-01",
            to_date="2026-11-30",
            currency="USD",
            auth_context=_auth(),
            contract_version="p6-cash-flow-read-model.v2",
        )


@pytest.mark.parametrize(
    "kwargs,code",
    [
        ({"from_date": None}, "CASH_FLOW_FROM_DATE_INVALID"),
        ({"to_date": "not-a-date"}, "CASH_FLOW_TO_DATE_INVALID"),
        ({"currency": "usd"}, "CASH_FLOW_CURRENCY_INVALID"),
        ({"granularity": "WEEK"}, "CASH_FLOW_GRANULARITY_UNSUPPORTED"),
        ({"group_by": "COST_ACCOUNT"}, "CASH_FLOW_GROUP_BY_UNSUPPORTED"),
    ],
)
def test_read_fails_closed_on_invalid_query(kwargs, code):
    api = _api((_expense(),))
    request = {
        "from_date": "2026-11-01",
        "to_date": "2026-11-30",
        "currency": "USD",
    }
    request.update(kwargs)
    with pytest.raises(P6CashFlowReadModelError, match=code):
        api.read(SCOPE, auth_context=_auth(), **request)

def test_payload_matches_the_versioned_contract_schema():
    import json

    schema = json.loads(
        (
            Path(__file__).parents[1]
            / "shared/contracts/p6-cash-flow-read-model.v1.schema.json"
        ).read_text(encoding="utf-8")
    )
    assert schema["properties"]["contract_version"]["const"] == (
        P6_CASH_FLOW_READ_MODEL_VERSION
    )
    assert schema["properties"]["kind"]["const"] == "p6_cash_flow_read_model"
    payload = _api((_expense(),)).read(
        SCOPE,
        from_date="2026-11-01",
        to_date="2026-11-30",
        currency="USD",
        auth_context=_auth(),
    )
    assert set(payload) == set(schema["required"])
    row_schema = schema["$defs"]["row"]
    bucket_schema = schema["$defs"]["bucket"]
    assert set(payload["rows"][0]) == set(row_schema["required"])
    assert set(payload["rows"][0]["buckets"][0]) == set(
        bucket_schema["required"]
    )
    assert set(payload["query"]) == set(
        schema["properties"]["query"]["required"]
    )
