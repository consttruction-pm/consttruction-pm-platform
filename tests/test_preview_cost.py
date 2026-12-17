from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_activity_period_actual_repository import (
    P6ActivityPeriodActual,
    SQLiteP6ActivityPeriodActualRepository,
)
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_repository import (
    P6Baseline,
    SQLiteP6BaselineRepository,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE, PREVIEW_TENANT_ID

RPS_PROJECT = "preview-rps-01"
PERIOD_PATH = f"/api/projects/{RPS_PROJECT}/p6/financial-periods"
BATCH_PATH = f"{PERIOD_PATH}/batch"
EVM_PATH = f"/api/projects/{RPS_PROJECT}/p6/earned-value"


def _request(app, method: str, path: str, *, body: bytes = b"", cookie: str | None = None):
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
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


def _period(**overrides):
    payload = {
        "period_id": "FY-2026-Q4",
        "name": "Q4 2026",
        "start_date": "2026-10-01",
        "end_date": "2026-12-31",
        "status": "OPEN",
    }
    payload.update(overrides)
    return payload


def _batch(**overrides) -> dict[str, object]:
    """The Batch Create Financial Periods section, as Help prints it on p.23."""

    payload = {
        "start_date": "2026-01-05",
        "end_date": "2026-03-01",
        "unit": "WEEK",
        "interval": 1,
        "period_ends_on": "Friday",
    }
    payload.update(overrides)
    return payload


def _revision(runtime) -> int:
    summaries = runtime.store.project_rows()
    return next(
        int(item["revision"])
        for item in summaries
        if item["project_id"] == RPS_PROJECT
    )


def _seed_baseline(runtime) -> None:
    """Store one baseline so the earned-value read model has measured facts.

    The product has no baseline-capture route yet (GAP-BAS-03); this test seeds
    the authoritative repository directly to exercise the EVM read boundary.
    """
    scope = BackendScope(PREVIEW_TENANT_ID, RPS_PROJECT, _revision(runtime))
    baselines = SQLiteP6BaselineRepository(runtime.connection)
    baselines.upsert(
        P6Baseline(
            scope=scope,
            baseline_id="BL-PREVIEW-1",
            name="Preview baseline",
            baseline_type="PRIMARY",
            source_revision=scope.project_revision,
            created_at="2026-10-01T00:00:00+00:00",
        )
    )
    SQLiteP6BaselineActivityRepository(runtime.connection).save_many(
        (
            P6BaselineActivity(
                scope=scope,
                baseline_id="BL-PREVIEW-1",
                activity_id="A100",
                planned_start=date(2026, 9, 21),
                planned_finish=date(2026, 10, 2),
                budgeted_cost=Decimal("1000.00"),
                currency="USD",
                wbs_id=None,
            ),
            P6BaselineActivity(
                scope=scope,
                baseline_id="BL-PREVIEW-1",
                activity_id="A130",
                planned_start=date(2026, 9, 28),
                planned_finish=date(2026, 10, 9),
                budgeted_cost=Decimal("2500.00"),
                currency="USD",
                wbs_id=None,
            ),
        )
    )


def _seed_period_actual(runtime) -> None:
    """Store one past period actual so the p.24 delete guard has real data.

    Seeded straight into the authoritative repository because the period-actual
    write route needs an activity master row that this preview project does not
    carry; the guard only asks whether the period holds any actuals.
    """
    scope = BackendScope(PREVIEW_TENANT_ID, RPS_PROJECT, _revision(runtime))
    SQLiteP6ActivityPeriodActualRepository(runtime.connection).upsert(
        P6ActivityPeriodActual(
            scope=scope,
            actual_id="PA-PREVIEW-1",
            activity_id="A100",
            period_id="FY-2026-Q4",
            actual_cost=Decimal("150.00"),
            currency="USD",
        )
    )
    runtime.connection.commit()


def test_preview_financial_periods_are_composed_and_persisted(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, body = _request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)
        assert status == 200, body[:300]
        assert json.loads(body) == {
            "contract_version": "p6-financial-period-api.v1",
            "financial_periods": [],
        }

        status, body = _request(
            runtime.app,
            "POST",
            PERIOD_PATH,
            cookie=planner.session_id,
            body=json.dumps(_period()).encode(),
        )
        assert status == 200, body[:300]
        created = json.loads(body)
        assert created["kind"] == "p6_financial_period"
        assert created["financial_period"]["period_id"] == "FY-2026-Q4"
        assert created["financial_period"]["status"] == "OPEN"

        status, body = _request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)
        assert status == 200, body[:300]
        listed = json.loads(body)["financial_periods"]
        assert [item["financial_period"]["name"] for item in listed] == ["Q4 2026"]

        status, body = _request(
            runtime.app,
            "GET",
            f"{PERIOD_PATH}/FY-2026-Q4",
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]
        assert json.loads(body)["financial_period"]["end_date"] == "2026-12-31"

        reopened = open_preview_runtime(tmp_path / "preview.sqlite3")
        try:
            reader = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
            status, body = _request(reopened.app, "GET", PERIOD_PATH, cookie=reader.session_id)
            assert status == 200, body[:300]
            stored = json.loads(body)["financial_periods"]
            assert stored[0]["financial_period"]["period_id"] == "FY-2026-Q4"
        finally:
            reopened.close()
    finally:
        runtime.close()


def test_preview_financial_period_writes_are_authorized_and_immutable(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        status, body = _request(
            runtime.app,
            "POST",
            PERIOD_PATH,
            cookie=viewer.session_id,
            body=json.dumps(_period()).encode(),
        )
        assert status == 403
        assert "AUTHORIZATION_PERMISSION_DENIED" in json.loads(body)["code"]

        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, body = _request(
            runtime.app,
            "POST",
            PERIOD_PATH,
            cookie=planner.session_id,
            body=json.dumps(_period(status="PENDING")).encode(),
        )
        assert status == 400
        assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_REQUEST_INVALID"

        status, body = _request(
            runtime.app,
            "POST",
            PERIOD_PATH,
            cookie=planner.session_id,
            body=json.dumps(_period()).encode(),
        )
        assert status == 200, body[:300]

        # p.22: the Period Name column is the field the window may edit.
        status, body = _request(
            runtime.app,
            "POST",
            PERIOD_PATH,
            cookie=planner.session_id,
            body=json.dumps(_period(name="Changed name")).encode(),
        )
        assert status == 200, body[:300]
        assert json.loads(body)["financial_period"]["name"] == "Changed name"
        status, body = _request(
            runtime.app,
            "GET",
            f"{PERIOD_PATH}/FY-2026-Q4",
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]
        stored = json.loads(body)["financial_period"]
        assert stored["name"] == "Changed name"
        assert stored["start_date"] == "2026-10-01"

        # The same page fixes the dates, so an edit that moves them is refused.
        status, body = _request(
            runtime.app,
            "POST",
            PERIOD_PATH,
            cookie=planner.session_id,
            body=json.dumps(_period(name="Changed name", end_date="2026-11-30")).encode(),
        )
        assert status == 400
        assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_REQUEST_INVALID"
        status, body = _request(
            runtime.app,
            "POST",
            PERIOD_PATH,
            cookie=planner.session_id,
            body=json.dumps(_period(name="Changed name", status="CLOSED")).encode(),
        )
        assert status == 400
        assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_REQUEST_INVALID"

        reopened = open_preview_runtime(tmp_path / "preview.sqlite3")
        try:
            reader = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
            status, body = _request(
                reopened.app, "GET", f"{PERIOD_PATH}/FY-2026-Q4", cookie=reader.session_id
            )
            assert status == 200, body[:300]
            survived = json.loads(body)["financial_period"]
            assert survived == stored
        finally:
            reopened.close()
    finally:
        runtime.close()


def test_preview_financial_period_http_delete_removes_the_stored_period(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, body = _request(
            runtime.app,
            "POST",
            PERIOD_PATH,
            cookie=planner.session_id,
            body=json.dumps(_period()).encode(),
        )
        assert status == 200, body[:300]

        # Admin, Financial Periods -> Delete (Help printed p.24).
        status, body = _request(
            runtime.app, "DELETE", f"{PERIOD_PATH}/FY-2026-Q4", cookie=planner.session_id
        )
        assert status == 200, body[:300]
        acknowledged = json.loads(body)
        assert acknowledged["contract_version"] == "p6-financial-period-api.v1"
        assert acknowledged["kind"] == "p6_financial_period_delete"
        assert acknowledged["period_id"] == "FY-2026-Q4"
        assert acknowledged["deleted"] is True
        assert acknowledged["scope"]["project_id"] == RPS_PROJECT

        status, body = _request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)
        assert status == 200, body[:300]
        assert json.loads(body)["financial_periods"] == []

        status, body = _request(
            runtime.app, "GET", f"{PERIOD_PATH}/FY-2026-Q4", cookie=planner.session_id
        )
        assert status == 404, body[:300]
        assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_NOT_FOUND"

        reopened = open_preview_runtime(tmp_path / "preview.sqlite3")
        try:
            reader = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
            status, body = _request(reopened.app, "GET", PERIOD_PATH, cookie=reader.session_id)
            assert status == 200, body[:300]
            assert json.loads(body)["financial_periods"] == []
        finally:
            reopened.close()
    finally:
        runtime.close()


def test_preview_financial_period_http_delete_is_privileged_and_data_guarded(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        status, body = _request(
            runtime.app,
            "POST",
            PERIOD_PATH,
            cookie=planner.session_id,
            body=json.dumps(_period()).encode(),
        )
        assert status == 200, body[:300]

        status, body = _request(
            runtime.app, "DELETE", f"{PERIOD_PATH}/FY-2026-Q4", cookie=viewer.session_id
        )
        assert status == 403, body[:300]
        assert "AUTHORIZATION_PERMISSION_DENIED" in json.loads(body)["code"]
        status, body = _request(
            runtime.app, "GET", f"{PERIOD_PATH}/FY-2026-Q4", cookie=planner.session_id
        )
        assert status == 200, body[:300]

        # p.24: "You cannot delete a financial period that contains past period
        # actual data for at least one project."
        _seed_period_actual(runtime)
        status, body = _request(
            runtime.app, "DELETE", f"{PERIOD_PATH}/FY-2026-Q4", cookie=planner.session_id
        )
        assert status == 409, body[:300]
        assert json.loads(body)["code"] == "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"
        status, body = _request(
            runtime.app, "GET", f"{PERIOD_PATH}/FY-2026-Q4", cookie=planner.session_id
        )
        assert status == 200, body[:300]

        status, body = _request(
            runtime.app, "DELETE", f"{PERIOD_PATH}/NOT-A-PERIOD", cookie=planner.session_id
        )
        assert status == 404, body[:300]
        assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_NOT_FOUND"
    finally:
        runtime.close()


def test_preview_financial_period_http_rejects_invalid_dates_before_persisting(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        invalid_periods = (
            _period(start_date="2026-02-30", end_date="2026-03-31"),
            _period(start_date="2026-10-01", end_date="2026-09-30"),
        )
        for invalid in invalid_periods:
            status, body = _request(
                runtime.app,
                "POST",
                PERIOD_PATH,
                cookie=planner.session_id,
                body=json.dumps(invalid).encode(),
            )
            assert status == 400, body[:300]
            assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_REQUEST_INVALID"

        status, body = _request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)
        assert status == 200, body[:300]
        assert json.loads(body)["financial_periods"] == []
    finally:
        runtime.close()


def test_preview_earned_value_read_model_measures_stored_baseline_facts(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        _seed_baseline(runtime)
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        payload = {
            "contract_version": "p6-earned-value-read-model.v1",
            "baseline_id": "BL-PREVIEW-1",
            "data_date": "2026-10-12",
            "currency": "USD",
            "etc_method": "PF_ONE",
        }
        status, body = _request(
            runtime.app,
            "POST",
            EVM_PATH,
            cookie=planner.session_id,
            body=json.dumps(payload).encode(),
        )
        assert status == 200, body[:600]
        measured = json.loads(body)
        assert measured["contract_version"] == "p6-earned-value-read-model.v1"
        assert measured["kind"] == "p6_earned_value_read_model"
        assert measured["baseline_id"] == "BL-PREVIEW-1"
        assert measured["data_date"] == "2026-10-12"
        assert measured["currency"] == "USD"
        assert measured["earned_value"]["budget_at_completion"] == "3500.00"
        assert measured["earned_value"]["planned_value"]
        assert measured["earned_value"]["earned_value"]
        assert measured["earned_value"]["actual_cost"]
        assert measured["pv_method"]
        assert isinstance(measured["activities"], list)

        # The request never supplies computed values; extra fields fail closed.
        status, body = _request(
            runtime.app,
            "POST",
            EVM_PATH,
            cookie=planner.session_id,
            body=json.dumps({**payload, "planned_value": "999"}).encode(),
        )
        assert status == 400
        assert json.loads(body)["code"] == "EVM_REQUEST_UNKNOWN_FIELD"

        status, body = _request(
            runtime.app,
            "POST",
            EVM_PATH,
            cookie=planner.session_id,
            body=json.dumps({**payload, "baseline_id": "MISSING"}).encode(),
        )
        assert status == 404
        assert json.loads(body)["code"].startswith("EVM_BASELINE_ACTIVITIES_EMPTY")
    finally:
        runtime.close()


def test_preview_financial_period_batch_create_stores_the_planned_weeks(tmp_path: Path) -> None:
    """Admin, Financial Periods -> Batch Create (Help printed p.23), over HTTP."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, body = _request(
            runtime.app,
            "POST",
            BATCH_PATH,
            cookie=planner.session_id,
            body=json.dumps(_batch()).encode(),
        )
        assert status == 200, body[:600]
        created = json.loads(body)
        assert created["contract_version"] == "p6-financial-period-api.v1"
        assert created["kind"] == "p6_financial_period_batch"
        assert created["created"] == 7
        assert [item["financial_period"]["period_id"] for item in created["financial_periods"]] == [
            "2026-01-10",
            "2026-01-17",
            "2026-01-24",
            "2026-01-31",
            "2026-02-07",
            "2026-02-14",
            "2026-02-21",
        ]
        assert created["batch"] == {
            "start_date": "2026-01-05",
            "end_date": "2026-03-01",
            "unit": "WEEK",
            "interval": 1,
            "periods_end_on": "Friday",
        }

        status, body = _request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)
        assert status == 200, body[:300]
        listed = json.loads(body)["financial_periods"]
        assert len(listed) == 7
        # The last weekly period ends 2026-02-27, inside the 2026-03-01 batch end.
        assert listed[-1]["financial_period"]["end_date"] == "2026-02-27"
        assert all(
            item["financial_period"]["name"] == item["financial_period"]["period_id"]
            for item in listed
        )

        reopened = open_preview_runtime(tmp_path / "preview.sqlite3")
        try:
            reader = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
            status, body = _request(reopened.app, "GET", PERIOD_PATH, cookie=reader.session_id)
            assert status == 200, body[:300]
            assert len(json.loads(body)["financial_periods"]) == 7
        finally:
            reopened.close()
    finally:
        runtime.close()


def test_preview_financial_period_batch_refuses_clashes_and_short_windows(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        status, body = _request(
            runtime.app,
            "POST",
            BATCH_PATH,
            cookie=viewer.session_id,
            body=json.dumps(_batch()).encode(),
        )
        assert status == 403, body[:300]
        assert "AUTHORIZATION_PERMISSION_DENIED" in json.loads(body)["code"]
        status, body = _request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)
        assert json.loads(body)["financial_periods"] == []

        status, body = _request(
            runtime.app,
            "POST",
            BATCH_PATH,
            cookie=planner.session_id,
            body=json.dumps(_batch()).encode(),
        )
        assert status == 200, body[:600]

        # p.22/p.23: a monthly batch over the same window overlaps the stored
        # weeks, and the whole batch is refused rather than half written.
        status, body = _request(
            runtime.app,
            "POST",
            BATCH_PATH,
            cookie=planner.session_id,
            body=json.dumps(
                _batch(start_date="2026-01-01", end_date="2026-06-30", unit="MONTH", period_ends_on=None)
            ).encode(),
        )
        assert status == 409, body[:300]
        assert json.loads(body)["code"] == "OVERLAPPING_FINANCIAL_PERIOD"
        status, body = _request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)
        assert len(json.loads(body)["financial_periods"]) == 7

        # "the financial periods must be at least one week in duration" (p.23).
        status, body = _request(
            runtime.app,
            "POST",
            BATCH_PATH,
            cookie=planner.session_id,
            body=json.dumps(_batch(end_date="2026-01-09")).encode(),
        )
        assert status == 400, body[:300]
        assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_BATCH_REQUEST_INVALID"
        status, body = _request(
            runtime.app,
            "POST",
            BATCH_PATH,
            cookie=planner.session_id,
            body=json.dumps(_batch(unit="DAY")).encode(),
        )
        assert status == 400, body[:300]
        assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_BATCH_REQUEST_INVALID"
        status, body = _request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)
        assert len(json.loads(body)["financial_periods"]) == 7
    finally:
        runtime.close()


def test_preview_deletes_a_selected_group_of_periods_or_none_of_them(tmp_path: Path) -> None:
    """Admin, Financial Periods → select periods, Delete (Help printed p.24).

    The printed sentence is about a multi-period delete, and its promise is
    all-or-nothing: a period that still holds past period actuals keeps every other
    selected period in the register too.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        for payload in (_period(), _period(
            period_id="FY-2026-Q3",
            name="Q3 2026",
            start_date="2026-07-01",
            end_date="2026-09-30",
        )):
            status, body = _request(
                runtime.app, "POST", PERIOD_PATH, cookie=planner.session_id,
                body=json.dumps(payload).encode(),
            )
            assert status == 200, body[:300]

        # A selection is validated at the boundary: an empty or malformed one never
        # reaches the register.
        for bad in (b'{"period_ids": []}', b'{"period_ids": "FY-2026-Q4"}', b"{}"):
            status, body = _request(
                runtime.app, "DELETE", PERIOD_PATH, cookie=planner.session_id, body=bad
            )
            assert status == 400, (bad, body[:200])
            assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_REQUEST_INVALID"
        status, body = _request(
            runtime.app,
            "DELETE",
            PERIOD_PATH,
            cookie=viewer.session_id,
            body=json.dumps({"period_ids": ["FY-2026-Q4"]}).encode(),
        )
        assert status == 403, body[:200]
        assert len(json.loads(_request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)[1])["financial_periods"]) == 2

        # One period holding actuals refuses the whole selection.
        _seed_period_actual(runtime)
        status, body = _request(
            runtime.app,
            "DELETE",
            PERIOD_PATH,
            cookie=planner.session_id,
            body=json.dumps({"period_ids": ["FY-2026-Q3", "FY-2026-Q4"]}).encode(),
        )
        assert status == 409, body[:300]
        assert json.loads(body)["code"] == "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS"
        stored = json.loads(
            _request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)[1]
        )["financial_periods"]
        assert [item["financial_period"]["period_id"] for item in stored] == [
            "FY-2026-Q3",
            "FY-2026-Q4",
        ]

        # With the actuals gone the same selection deletes, and the answer names both.
        runtime.connection.execute("DELETE FROM p6_activity_period_actual")
        runtime.connection.commit()
        status, body = _request(
            runtime.app,
            "DELETE",
            PERIOD_PATH,
            cookie=planner.session_id,
            body=json.dumps({"period_ids": ["FY-2026-Q3", "FY-2026-Q4"]}).encode(),
        )
        assert status == 200, body[:300]
        ack = json.loads(body)
        assert ack["kind"] == "p6_financial_period_delete_batch"
        assert ack["deleted"] is True
        assert ack["period_ids"] == ["FY-2026-Q3", "FY-2026-Q4"]
        status, body = _request(runtime.app, "GET", PERIOD_PATH, cookie=planner.session_id)
        assert json.loads(body)["financial_periods"] == []

        reopened = open_preview_runtime(tmp_path / "preview.sqlite3")
        try:
            reader = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
            status, body = _request(reopened.app, "GET", PERIOD_PATH, cookie=reader.session_id)
            assert json.loads(body)["financial_periods"] == []
        finally:
            reopened.close()
    finally:
        runtime.close()


CALENDAR_PATH = f"/api/projects/{RPS_PROJECT}/p6/financial-period-calendars"
CALENDAR_IN_FORCE_PATH = f"/api/projects/{RPS_PROJECT}/p6/financial-period-calendar"


def test_preview_keeps_an_organization_calendar_register_and_assigns_one(tmp_path: Path) -> None:
    """Admin, Financial Period Calendars (Help printed p.21) and Ch.14 assignment.

    The printed procedure is four steps — choose Admin, Financial Period Calendars,
    click Add, type a Financial Period Calendar Name, and "mar the Default option" if
    this is the calendar new and imported projects should get. Chapter 14 names the
    dialog that assigns a calendar to a project, and printed p.24 gates writing the
    register behind "the Add/Edit/Delete Financial Period Calendars global privilege".
    """

    def register() -> dict:
        return json.loads(_request(runtime.app, "GET", CALENDAR_PATH, cookie=admin.session_id)[1])

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])

        # The register belongs to the organization and starts empty.
        status, body = _request(runtime.app, "GET", CALENDAR_PATH, cookie=admin.session_id)
        assert status == 200, body[:300]
        assert json.loads(body)["kind"] == "p6_financial_period_calendar_list"
        assert json.loads(body)["financial_period_calendars"] == []
        assert json.loads(body)["default_calendar_id"] is None

        # A planner may write the project's own periods but not the organization's
        # calendar register, and a viewer may read it: p.24 gates "add or edit" only.
        refused = json.dumps({"calendar_id": "NOPE", "name": "Not allowed"}).encode()
        assert (
            _request(
                runtime.app, "POST", CALENDAR_PATH, cookie=planner.session_id, body=refused
            )[0]
            == 403
        )
        assert (
            _request(
                runtime.app, "POST", CALENDAR_PATH, cookie=viewer.session_id, body=refused
            )[0]
            == 403
        )
        assert _request(runtime.app, "GET", CALENDAR_PATH, cookie=viewer.session_id)[0] == 200
        assert register()["financial_period_calendars"] == []

        # Add, name it, mark one Default (p.21 steps 2-4).
        for payload in (
            {"calendar_id": "FY-2026", "name": "Fiscal Year 2026", "is_default": True},
            {"calendar_id": "Q-2026", "name": "Quarterly 2026"},
        ):
            status, body = _request(
                runtime.app,
                "POST",
                CALENDAR_PATH,
                cookie=admin.session_id,
                body=json.dumps(payload).encode(),
            )
            assert status == 200, body[:300]
            created = json.loads(body)
            assert created["kind"] == "p6_financial_period_calendar"
            assert created["tenant_id"] == PREVIEW_TENANT_ID
            assert created["financial_period_calendar"]["name"] == payload["name"]

        assert [
            row["financial_period_calendar"]["calendar_id"]
            for row in register()["financial_period_calendars"]
        ] == ["FY-2026", "Q-2026"]
        assert register()["default_calendar_id"] == "FY-2026"

        # "the default financial period calendar" is singular, so a second mark moves it.
        status, body = _request(
            runtime.app,
            "PUT",
            f"{CALENDAR_PATH}/Q-2026",
            cookie=admin.session_id,
            body=json.dumps({"name": "Quarterly 2026", "is_default": True}).encode(),
        )
        assert status == 200, body[:200]
        assert register()["default_calendar_id"] == "Q-2026"
        assert [
            row["financial_period_calendar"]["is_default"]
            for row in register()["financial_period_calendars"]
        ] == [False, True]

        # Modify (p.22 step 2) renames the selected calendar and leaves its flag alone.
        status, body = _request(
            runtime.app,
            "PUT",
            f"{CALENDAR_PATH}/Q-2026",
            cookie=admin.session_id,
            body=json.dumps({"name": "Fiscal Quarters"}).encode(),
        )
        assert status == 200, body[:200]
        assert json.loads(body)["financial_period_calendar"] == {
            "calendar_id": "Q-2026",
            "name": "Fiscal Quarters",
            "is_default": True,
        }
        status, body = _request(
            runtime.app, "GET", f"{CALENDAR_PATH}/NO-SUCH", cookie=admin.session_id
        )
        assert status == 404, body[:200]
        assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND"

        # Ch.14, Assign Financial Period Calendars: OK points this project at one row.
        status, body = _request(
            runtime.app,
            "PUT",
            CALENDAR_IN_FORCE_PATH,
            cookie=admin.session_id,
            body=json.dumps({"calendar_id": "FY-2026"}).encode(),
        )
        assert status == 200, body[:300]
        assigned = json.loads(body)
        assert assigned["kind"] == "p6_financial_period_calendar_assignment"
        assert assigned["assigned"] is True
        assert assigned["calendar_id"] == "FY-2026"
        assert assigned["project_id"] == RPS_PROJECT
        assert (
            _request(
                runtime.app,
                "PUT",
                CALENDAR_IN_FORCE_PATH,
                cookie=admin.session_id,
                body=json.dumps({"calendar_id": "NO-SUCH"}).encode(),
            )[0]
            == 404
        )
        status, body = _request(
            runtime.app, "GET", CALENDAR_IN_FORCE_PATH, cookie=viewer.session_id
        )
        assert status == 200, body[:200]
        assert json.loads(body)["calendar_id"] == "FY-2026"
        assert json.loads(body)["assigned"] is True

        # The calendar a project uses is not disposable: p.24 has the user open the
        # calendar "containing the period you want to delete", so the link holds.
        status, body = _request(
            runtime.app, "DELETE", f"{CALENDAR_PATH}/FY-2026", cookie=admin.session_id
        )
        assert status == 409, body[:200]
        assert json.loads(body)["code"] == "FINANCIAL_PERIOD_CALENDAR_IN_USE"

        status, body = _request(
            runtime.app,
            "POST",
            PERIOD_PATH,
            cookie=admin.session_id,
            body=json.dumps(_period()).encode(),
        )
        assert status == 200, body[:300]
        status, body = _request(
            runtime.app, "DELETE", f"{CALENDAR_PATH}/Q-2026", cookie=admin.session_id
        )
        assert status == 409, body[:200]
        assert json.loads(body)["code"] == "FINANCIAL_PERIOD_CALENDAR_HAS_PERIODS"

        # Unassign, clear the periods, and only then does the row go.
        status, body = _request(
            runtime.app, "DELETE", CALENDAR_IN_FORCE_PATH, cookie=admin.session_id
        )
        assert status == 200, body[:200]
        assert json.loads(body)["assigned"] is False
        assert json.loads(body)["calendar_id"] is None
        assert (
            _request(
                runtime.app, "DELETE", f"{PERIOD_PATH}/FY-2026-Q4", cookie=admin.session_id
            )[0]
            == 200
        )
        status, body = _request(
            runtime.app, "DELETE", f"{CALENDAR_PATH}/FY-2026", cookie=admin.session_id
        )
        assert status == 200, body[:300]
        ack = json.loads(body)
        assert ack["kind"] == "p6_financial_period_calendar_delete" and ack["deleted"] is True
        assert [
            row["financial_period_calendar"]["calendar_id"]
            for row in register()["financial_period_calendars"]
        ] == ["Q-2026"]

        # A project with no calendar of its own reads through the default (p.21 step 4).
        status, body = _request(
            runtime.app, "GET", CALENDAR_IN_FORCE_PATH, cookie=admin.session_id
        )
        assert status == 200, body[:200]
        assert json.loads(body)["calendar_id"] == "Q-2026"
        assert json.loads(body)["assigned"] is False

        reopened = open_preview_runtime(tmp_path / "preview.sqlite3")
        try:
            reader = reopened.sessions.create(DEMO_USERS_BY_ROLE["admin"])
            stored = json.loads(
                _request(reopened.app, "GET", CALENDAR_PATH, cookie=reader.session_id)[1]
            )
            assert stored["default_calendar_id"] == "Q-2026"
            assert stored["financial_period_calendars"][0]["financial_period_calendar"][
                "name"
            ] == "Fiscal Quarters"
            assert json.loads(
                _request(reopened.app, "GET", CALENDAR_IN_FORCE_PATH, cookie=reader.session_id)[1]
            )["calendar_id"] == "Q-2026"
        finally:
            reopened.close()
    finally:
        runtime.close()
