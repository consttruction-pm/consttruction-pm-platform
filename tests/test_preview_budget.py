from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

PROJECT = "preview-rps-01"
BUDGET = f"/api/projects/{PROJECT}/budget"


def _request(app, method: str, path: str, *, body: dict | None = None, cookie: str | None = None):
    raw = b"" if body is None else json.dumps(body).encode()
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path.split("?", 1)[0],
        "QUERY_STRING": path.split("?", 1)[1] if "?" in path else "",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _line(**overrides):
    payload = {
        "budget_line_id": "BL-PREVIEW-1",
        "description": "Concrete works",
        "currency": "USD",
        "original_amount": "1000.00",
        "cost_account_id": "CA-1",
        "period_id": "2026",
        "idempotency_key": "idem-line-1",
    }
    payload.update(overrides)
    return payload


def test_preview_budget_persists_lines_changes_funding_and_summary(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])

        status, body = _request(runtime.app, "GET", f"{BUDGET}/lines", cookie=planner.session_id)
        assert status == 200, body[:300]
        assert json.loads(body) == {"contract_version": "p6-budget-api.v1", "budget_lines": []}

        status, body = _request(
            runtime.app, "POST", f"{BUDGET}/lines", body=_line(), cookie=planner.session_id
        )
        assert status == 200, body[:300]
        created = json.loads(body)
        assert created["revision"] == 1 and created["original_amount"] == "1000.00"

        status, body = _request(
            runtime.app,
            "POST",
            f"{BUDGET}/lines/BL-PREVIEW-1/changes",
            body={"change_id": "BC-PREVIEW-1", "amount": "-100.00", "reason": "Reduced scope"},
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]

        status, body = _request(
            runtime.app,
            "POST",
            f"{BUDGET}/changes/BC-PREVIEW-1/status",
            body={"status": "approved", "expected_revision": 1},
            cookie=planner.session_id,
        )
        assert status == 403, body[:300]
        assert json.loads(body)["code"] == "BUDGET_APPROVAL_REQUIRES_ADMIN"

        status, body = _request(
            runtime.app,
            "POST",
            f"{BUDGET}/changes/BC-PREVIEW-1/status",
            body={"status": "approved", "expected_revision": 1, "reason": "change board"},
            cookie=admin.session_id,
        )
        assert status == 200, body[:300]
        assert json.loads(body)["status"] == "approved"

        status, body = _request(
            runtime.app,
            "POST",
            f"{BUDGET}/funding",
            body={
                "funding_id": "FS-PREVIEW-1",
                "name": "Owner equity",
                "source_type": "internal",
                "currency": "USD",
                "amount": "400.00",
                "idempotency_key": "idem-funding-1",
            },
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]

        status, body = _request(runtime.app, "GET", f"{BUDGET}/summary", cookie=viewer.session_id)
        assert status == 200, body[:300]
        assert json.loads(body)["currencies"] == [
            {
                # The preview summary carries Help's Budget Summary equations now
                # (pages.txt:39668-39682). No spending plan is typed in this scenario, so the
                # spending plan sums to 0.00 and Current Variance equals the whole current
                # budget; the tally family stays null, which is the shape of unit 14's residual.
                "currency": "USD",
                "original_budget": "1000.00",
                "approved_changes": "-100.00",
                "current_budget": "900.00",
                "pending_changes": "0.00",
                "funding": "400.00",
                "funding_balance": "500.00",
                "total_spending_plan": "0.00",
                "total_benefit_plan": "0.00",
                "current_variance": "900.00",
                "distributed_current_budget": None,
                "unallocated_budget": None,
                "total_spending_plan_tally": None,
                "undistributed_current_variance": None,
                "total_benefit_plan_tally": None,
                "benefit_variance": None,
            }
        ]

        status, body = _request(
            runtime.app,
            "POST",
            f"{BUDGET}/lines",
            body=_line(budget_line_id="BL-PREVIEW-2", description="Steel", idempotency_key="idem-line-2"),
            cookie=viewer.session_id,
        )
        assert status == 403, body[:300]

        # The WSGI layer must carry the filter query, not silently return all lines.
        status, body = _request(
            runtime.app, "GET", f"{BUDGET}/lines?search=concrete", cookie=viewer.session_id
        )
        assert status == 200, body[:300]
        assert [item["budget_line_id"] for item in json.loads(body)["budget_lines"]] == [
            "BL-PREVIEW-1"
        ]

        reopened = open_preview_runtime(tmp_path / "preview.sqlite3")
        try:
            reader = reopened.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
            status, body = _request(reopened.app, "GET", f"{BUDGET}/lines", cookie=reader.session_id)
            assert status == 200, body[:300]
            stored = json.loads(body)["budget_lines"]
            assert [item["budget_line_id"] for item in stored] == ["BL-PREVIEW-1"]
            assert stored[0]["revision"] == 1
            status, body = _request(
                reopened.app,
                "GET",
                f"{BUDGET}/lines/BL-PREVIEW-1/history",
                cookie=reader.session_id,
            )
            assert status == 200, body[:300]
            assert [event["event_type"] for event in json.loads(body)["events"]] == ["created"]
            status, body = _request(
                reopened.app, "GET", f"{BUDGET}/summary", cookie=reader.session_id
            )
            assert json.loads(body)["currencies"][0]["current_budget"] == "900.00"
        finally:
            reopened.close()
    finally:
        runtime.close()


def _months(first: str, count: int) -> list[str]:
    year, month = int(first[:4]), int(first[5:7])
    return [
        f"{year + (month - 1 + index) // 12:04d}-{(month - 1 + index) % 12 + 1:02d}"
        for index in range(count)
    ]


def _spend(month: str, revision: int) -> dict:
    return {
        "currency": "USD",
        "month": month,
        "spending_amount": "1000.00",
        "benefit_amount": "50.00",
        "expected_revision": revision,
        "reason": "preview spending plan",
    }


def test_preview_served_spending_plan_carries_the_currency_query(tmp_path: Path) -> None:
    """The tab's read is per currency, and only the WSGI layer can lose that.

    The client asks `spending-plan?currency=USD` (workspace-budget.ts:512) and refuses a body whose
    currency is empty (parseSpendingPlan -> INVALID_SPENDING_PLAN_GRID), so a route-level test that
    builds its own environ cannot see the defect: the adapter strips the query off PATH_INFO and
    re-attaches it only for the paths it knows about. This drives the served app exactly as the
    browser does, for the persona that records and the persona that only views (Help v26
    pages.txt:42221-42224, printed p. 62 of 79).
    """
    runtime = open_preview_runtime(tmp_path / "preview-spend.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])

        # Help's tab plans spending against budgeted funds (:14373-14375), so a currency the
        # project does not yet use is refused. Give the preview project a USD line first.
        status, body = _request(
            runtime.app, "POST", f"{BUDGET}/lines", body=_line(), cookie=planner.session_id
        )
        assert status == 200, body[:300]

        status, body = _request(
            runtime.app, "GET", f"{BUDGET}/spending-plan?currency=USD", cookie=planner.session_id
        )
        assert status == 200, body[:300]
        grid = json.loads(body)
        window = grid["window"]
        assert grid["contract_version"] == "p6-budget-api.v1"
        assert grid["currency"] == "USD", "the served read lost ?currency= on the way to the route"
        assert grid["project_start_date"] == "2026-09-21"
        assert window["month_count"] == 52 and len(grid["months"]) == 52
        assert window["first_month"] == "2026-06" and window["last_month"] == "2030-09"
        assert [item["month"] for item in grid["months"]] == _months("2026-06", 52)
        assert all(item["spending_amount"] is None and item["revision"] == 0
                   for item in grid["months"])

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BUDGET}/spending-plan",
            body=_spend("2026-06", 0),
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]
        assert json.loads(body) == {
            "contract_version": "p6-budget-api.v1",
            "month": "2026-06",
            "spending_amount": "1000.00",
            "benefit_amount": "50.00",
            "revision": 1,
        }

        # Help's tab is opened to "view or record spending", so the Viewer must get the same
        # 52-column grid back, with the typed cell and the currency still named.
        status, body = _request(
            runtime.app, "GET", f"{BUDGET}/spending-plan?currency=USD", cookie=viewer.session_id
        )
        assert status == 200, body[:300]
        viewed = json.loads(body)
        assert viewed["currency"] == "USD" and len(viewed["months"]) == 52
        assert viewed["months"][0] == {
            "contract_version": "p6-budget-api.v1",
            "month": "2026-06",
            "spending_amount": "1000.00",
            "benefit_amount": "50.00",
            "revision": 1,
        }
        assert sum(1 for item in viewed["months"] if item["spending_amount"] is None) == 51

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BUDGET}/spending-plan",
            body=_spend("2026-06", 0),
            cookie=viewer.session_id,
        )
        assert status == 403, body[:300]

        status, body = _request(
            runtime.app, "GET", f"{BUDGET}/summary", cookie=viewer.session_id
        )
        assert status == 200, body[:300]
        usd = json.loads(body)["currencies"][0]
        assert (usd["total_spending_plan"], usd["total_benefit_plan"]) == ("1000.00", "50.00")

        status, body = _request(
            runtime.app,
            "GET",
            f"{BUDGET}/spending-plan/USD/2026-06/history",
            cookie=viewer.session_id,
        )
        assert status == 200, body[:300]
        assert [event["event_type"] for event in json.loads(body)["events"]] == ["created"]
    finally:
        runtime.close()
