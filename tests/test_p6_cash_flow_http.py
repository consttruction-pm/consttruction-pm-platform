from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.cost_api import CostAPI
from construction_pm.cost_application import CostApplicationService
from construction_pm.cost_persistence import SQLiteCostStore
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.p6_cash_flow_api import P6CashFlowAPI
from construction_pm.p6_cash_flow_read_model import (
    P6_CASH_FLOW_READ_MODEL_VERSION,
    P6CashFlowService,
)

NOW = datetime(2026, 11, 12, 13, 0, tzinfo=timezone.utc)


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary("p1", tenant_id, "Project One", 2),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != "p1":
            return None
        return ProjectSummary("p1", tenant_id, "Project One", 2)

    def create_for_user(
        self, tenant_id: str, user_id: str, project_id: str, name: str, **_
    ):
        return ProjectSummary(project_id, tenant_id, name, 0)


def routes(
    roles: frozenset[str] = frozenset({"planner"}),
    *,
    with_cash_flow: bool = True,
) -> ProjectLifecycleHttpRoutes:
    session = AuthenticatedSession("s1", "u1", "t1", roles, NOW + timedelta(hours=1))
    service = ProjectLifecycleService(
        Sessions(session), Projects(), default_project_policy()
    )
    connection = sqlite3.connect(":memory:")
    store = SQLiteCostStore(connection)
    store.initialize()
    policy = default_project_policy()
    api = CostAPI(
        CostApplicationService(store, policy, SQLiteTransactionManager(connection))
    )
    kwargs = {}
    if with_cash_flow:
        kwargs["p6_cash_flow_api"] = P6CashFlowAPI(
            P6CashFlowService(store), policy
        )
    return ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        cost_api=api,
        **kwargs,
    )


def _call(router, method: str, path: str, payload: dict | None = None):
    body = b"" if payload is None else json.dumps(payload).encode()
    status, _, raw = router.handle(
        method, path, cookies={"cp_session": "s1"}, body=body
    )
    return status, json.loads(raw) if raw else {}


def _expense(**overrides: object) -> dict[str, object]:
    payload = {
        "expense_id": "EX-1",
        "name": "Concrete delivery",
        "category": "material",
        "currency": "USD",
        "activity_id": "A-1000",
        "wbs_id": "WBS-1",
        "expense_date": "2026-11-01",
        "planned_amount": "1000.00",
        "actual_amount": "900.00",
        "idempotency_key": "expense-key-1",
    }
    payload.update(overrides)
    return payload


def _seed_expenses(router) -> None:
    for payload in (
        _expense(),
        _expense(
            expense_id="EX-2",
            name="Steel",
            wbs_id="WBS-2",
            expense_date="2026-12-03",
            planned_amount="500.00",
            actual_amount="250.00",
            idempotency_key="expense-key-2",
        ),
        _expense(
            expense_id="EX-3",
            name="Unbudgeted fee",
            wbs_id="WBS-2",
            expense_date=None,
            planned_amount="70.00",
            actual_amount="0.00",
            idempotency_key="expense-key-3",
        ),
    ):
        status, body = _call(router, "POST", "/api/projects/p1/cost/expenses", payload)
        assert status == 200, body


def test_cash_flow_route_sums_persisted_expenses_by_month_and_wbs():
    router = routes()
    _seed_expenses(router)
    status, body = _call(
        router,
        "GET",
        "/api/projects/p1/cost/cash-flow"
        "?from_date=2026-11-01&to_date=2026-12-31&currency=USD&group_by=WBS",
    )
    assert status == 200, body
    assert body["contract_version"] == P6_CASH_FLOW_READ_MODEL_VERSION
    assert body["kind"] == "p6_cash_flow_read_model"
    assert body["scope"] == {
        "tenant_id": "t1",
        "project_id": "p1",
        "project_revision": 2,
    }
    assert body["query"]["group_by"] == "WBS"
    assert [period["period_start"] for period in body["periods"]] == [
        "2026-11-01",
        "2026-12-01",
    ]
    assert body["planned_total"] == "1500.00"
    assert body["actual_total"] == "1150.00"
    assert body["unattributed_expense_count"] == 1
    assert body["unattributed_planned"] == "70.00"
    assert body["unattributed_actual"] == "0.00"
    rows = {row["group_key"]: row for row in body["rows"]}
    assert rows["WBS-1"]["buckets"][0] == {
        "period_start": "2026-11-01",
        "period_end": "2026-11-30",
        "planned": "1000.00",
        "actual": "900.00",
    }
    assert rows["WBS-2"]["buckets"][1]["planned"] == "500.00"


def test_cash_flow_route_reports_other_currency_without_converting():
    router = routes()
    _seed_expenses(router)
    status, body = _call(
        router,
        "GET",
        "/api/projects/p1/cost/cash-flow"
        "?from_date=2026-11-01&to_date=2026-12-31&currency=EUR",
    )
    assert status == 200, body
    assert body["rows"] == []
    assert body["other_currency_expense_count"] == 3
    assert body["planned_total"] == "0.00"


def test_cash_flow_route_requires_project_read_and_returns_403():
    router = routes(roles=frozenset())
    status, body = _call(
        router,
        "GET",
        "/api/projects/p1/cost/cash-flow"
        "?from_date=2026-11-01&to_date=2026-11-30&currency=USD",
    )
    assert status == 403
    assert body["code"].startswith("AUTHORIZATION_")


def test_cash_flow_route_rejects_unknown_project():
    router = routes()
    status, body = _call(
        router,
        "GET",
        "/api/projects/p2/cost/cash-flow"
        "?from_date=2026-11-01&to_date=2026-11-30&currency=USD",
    )
    assert status == 403
    assert body["code"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"


def test_cash_flow_route_fails_closed_on_invalid_window():
    router = routes()
    status, body = _call(
        router,
        "GET",
        "/api/projects/p1/cost/cash-flow?from_date=2026-12-31&to_date=2026-11-01&currency=USD",
    )
    assert status == 400
    assert body["code"] == "CASH_FLOW_RANGE_INVALID"


def test_cash_flow_route_rejects_unsupported_contract_version():
    router = routes()
    status, body = _call(
        router,
        "GET",
        "/api/projects/p1/cost/cash-flow"
        "?from_date=2026-11-01&to_date=2026-11-30&currency=USD"
        "&contract_version=p6-cash-flow-read-model.v9",
    )
    assert status == 400
    assert body["code"] == "CASH_FLOW_CONTRACT_VERSION_UNSUPPORTED"


def test_cash_flow_route_is_absent_without_the_read_model():
    router = routes(with_cash_flow=False)
    status, body = _call(
        router,
        "GET",
        "/api/projects/p1/cost/cash-flow"
        "?from_date=2026-11-01&to_date=2026-11-30&currency=USD",
    )
    assert status == 404
    assert body["code"] == "ROUTE_NOT_FOUND"