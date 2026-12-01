from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

PROJECT = "preview-rps-01"
CASH_FLOW_PATH = (
    f"/api/projects/{PROJECT}/cost/cash-flow"
    "?from_date=2026-11-01&to_date=2026-12-31&currency=USD&group_by=WBS"
)


def _request(
    app, method: str, path: str, *, body: bytes = b"", cookie: str | None = None
):
    split = urlsplit(path)
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": split.path,
        "QUERY_STRING": split.query,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    if body:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status
        captured["headers"] = response_headers

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _expense(**overrides):
    payload = {
        "expense_id": "EX-PREVIEW-1",
        "name": "Concrete",
        "category": "material",
        "currency": "USD",
        "wbs_id": "WBS-RPS-CIVIL",
        "expense_date": "2026-11-15",
        "planned_amount": "1000.00",
        "actual_amount": "600.00",
        "idempotency_key": "expense-preview-1",
    }
    payload.update(overrides)
    return payload


def _seed(runtime) -> None:
    planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
    for payload in (
        _expense(),
        _expense(
            expense_id="EX-PREVIEW-2",
            name="Steel",
            wbs_id="WBS-RPS-PROC",
            expense_date="2026-12-05",
            planned_amount="400.00",
            actual_amount="100.00",
            idempotency_key="expense-preview-2",
        ),
    ):
        status, body = _request(
            runtime.app,
            "POST",
            f"/api/projects/{PROJECT}/cost/expenses",
            cookie=planner.session_id,
            body=json.dumps(payload).encode(),
        )
        assert status == 200, body[:300]


def test_preview_cash_flow_is_summed_server_side_and_survives_reload(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview.sqlite3"
    runtime = open_preview_runtime(database, reset=True)
    try:
        _seed(runtime)
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, body = _request(
            runtime.app, "GET", CASH_FLOW_PATH, cookie=planner.session_id
        )
        assert status == 200, body[:300]
        payload = json.loads(body)
        assert payload["kind"] == "p6_cash_flow_read_model"
        assert payload["planned_total"] == "1400.00"
        assert payload["actual_total"] == "700.00"
        assert [period["period_start"] for period in payload["periods"]] == [
            "2026-11-01",
            "2026-12-01",
        ]
        rows = {row["group_key"]: row for row in payload["rows"]}
        assert rows["WBS-RPS-CIVIL"]["buckets"][0]["planned"] == "1000.00"
        assert rows["WBS-RPS-PROC"]["buckets"][1]["actual"] == "100.00"
    finally:
        runtime.close()

    reopened = open_preview_runtime(database, reset=False)
    try:
        planner = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, body = _request(
            reopened.app, "GET", CASH_FLOW_PATH, cookie=planner.session_id
        )
        assert status == 200, body[:300]
        payload = json.loads(body)
        assert payload["planned_total"] == "1400.00"
        assert payload["expense_count"] == 2
    finally:
        reopened.close()


def test_preview_cash_flow_is_visible_to_a_read_only_viewer(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        _seed(runtime)
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        status, body = _request(
            runtime.app, "GET", CASH_FLOW_PATH, cookie=viewer.session_id
        )
        assert status == 200, body[:300]
        assert json.loads(body)["planned_total"] == "1400.00"
    finally:
        runtime.close()


def test_preview_cash_flow_rejects_a_project_the_user_cannot_open(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, body = _request(
            runtime.app,
            "GET",
            "/api/projects/does-not-exist/cost/cash-flow"
            "?from_date=2026-11-01&to_date=2026-11-30&currency=USD",
            cookie=planner.session_id,
        )
        assert status == 403, body[:300]
    finally:
        runtime.close()