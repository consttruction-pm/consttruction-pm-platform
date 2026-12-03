from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from construction_pm.p6_activity_period_actual_repository import (
    P6ActivityPeriodActual,
)
from construction_pm.p6_baseline_activity_repository import P6BaselineActivity
from construction_pm.p6_baseline_repository import P6Baseline
from construction_pm.p6_earned_value_period_series import (
    LIMITATION_EARNED_VALUE_CURRENT_SNAPSHOT,
    LIMITATION_PERIOD_ACTUALS_EXCLUDE_EXPENSES,
    LIMITATION_PERIOD_ACTUALS_EXCLUDE_UNASSIGNED,
    LIMITATION_PLANNED_VALUE_AT_PERIOD_END,
    P6_EARNED_VALUE_PERIOD_SERIES_VERSION,
    P6EarnedValuePeriodSeriesError,
)
from construction_pm.p6_earned_value_read_model import P6EarnedValueReadModelError
from p6_evm_test_support import PROJECT, REVISION, SCOPE, Harness


def _payload(**overrides) -> dict:
    payload = {"baseline_id": "B-1", "currency": "USD"}
    payload.update(overrides)
    return payload


def _seeded() -> Harness:
    harness = Harness()
    harness.seed()
    harness.seed_periods()
    harness.seed_period_actuals()
    return harness


def test_period_series_time_phases_planned_value_and_sums_stored_actuals():
    harness = _seeded()
    harness.actuals.upsert(
        P6ActivityPeriodActual(
            SCOPE, "PB-UNK", "B", "PX", actual_cost=Decimal("25"), currency="USD"
        )
    )
    series = harness.period_series_service.read(
        SCOPE, "B-1", currency="USD", data_date=date(2026, 11, 30)
    )
    payload = series.to_payload()

    assert payload["contract_version"] == P6_EARNED_VALUE_PERIOD_SERIES_VERSION
    assert payload["kind"] == "p6_earned_value_period_series"
    assert payload["period_earned_value_available"] is False
    assert payload["scope"] == {
        "tenant_id": "t1",
        "project_id": PROJECT,
        "project_revision": REVISION,
    }
    assert payload["currency"] == "USD"

    periods = payload["periods"]
    assert [row["period_id"] for row in periods] == ["P1", "P2", "P3"]
    assert [Decimal(row["planned_value"]) for row in periods] == [
        Decimal("600"),
        Decimal("1500"),
        Decimal("1500"),
    ]
    assert [Decimal(row["period_planned_value"]) for row in periods] == [
        Decimal("600"),
        Decimal("900"),
        Decimal("0"),
    ]
    assert [Decimal(row["period_actual_cost"]) for row in periods] == [
        Decimal("300"),
        Decimal("500"),
        Decimal("100"),
    ]
    assert [Decimal(row["cumulative_actual_cost"]) for row in periods] == [
        Decimal("300"),
        Decimal("800"),
        Decimal("900"),
    ]
    assert [row["actual_activity_count"] for row in periods] == [1, 1, 1]

    assert payload["unassigned_period_actuals"] == [
        {"period_id": "PX", "period_actual_cost": "25", "activity_count": 1}
    ]
    earned = payload["current_earned_value"]
    assert Decimal(earned["planned_value"]) == Decimal("1500")
    assert Decimal(earned["earned_value"]) == Decimal("1000")
    assert Decimal(earned["actual_cost"]) == Decimal("975")
    assert Decimal(payload["totals"]["stored_period_actual_cost"]) == Decimal("900")
    assert Decimal(payload["totals"]["unassigned_period_actual_cost"]) == Decimal("25")
    assert payload["limitations"] == [
        LIMITATION_EARNED_VALUE_CURRENT_SNAPSHOT,
        LIMITATION_PERIOD_ACTUALS_EXCLUDE_EXPENSES,
        LIMITATION_PLANNED_VALUE_AT_PERIOD_END,
        LIMITATION_PERIOD_ACTUALS_EXCLUDE_UNASSIGNED,
    ]


def test_period_series_orders_periods_chronologically_not_by_id():
    harness = Harness()
    harness.seed()
    harness.add_period("ZZ", "2026-11-01", "2026-11-04", name="First")
    harness.add_period("AA", "2026-11-05", "2026-11-13", name="Second")
    harness.actuals.upsert(
        P6ActivityPeriodActual(
            SCOPE, "P-ZZ", "A", "ZZ", actual_cost=Decimal("100"), currency="USD"
        )
    )
    harness.actuals.upsert(
        P6ActivityPeriodActual(
            SCOPE, "P-AA", "B", "AA", actual_cost=Decimal("200"), currency="USD"
        )
    )
    series = harness.period_series_service.read(SCOPE, "B-1", currency="USD")
    payload = series.to_payload()
    assert [row["period_id"] for row in payload["periods"]] == ["ZZ", "AA"]
    assert [Decimal(row["cumulative_actual_cost"]) for row in payload["periods"]] == [
        Decimal("100"),
        Decimal("300"),
    ]


def test_period_series_derives_one_baseline_currency_or_fails_closed():
    harness = _seeded()
    series = harness.period_series_service.read(SCOPE, "B-1")
    assert series.to_payload()["currency"] == "USD"

    mixed = Harness()
    mixed.baselines.upsert(
        P6Baseline(
            SCOPE, "B-MIX", "Mixed", "SECONDARY", REVISION,
            "2026-11-01T10:00:00Z", None,
        )
    )
    mixed.baseline_activities.save_many(
        (
            P6BaselineActivity(
                SCOPE, "B-MIX", "A", date(2026, 11, 2), date(2026, 11, 6),
                Decimal("1000"), "USD", None, "ACTIVITY_PERCENT_COMPLETE",
            ),
            P6BaselineActivity(
                SCOPE, "B-MIX", "C", date(2026, 11, 2), date(2026, 11, 6),
                Decimal("1000"), "EUR", None, "ACTIVITY_PERCENT_COMPLETE",
            ),
        )
    )
    mixed.add_period("P1", "2026-11-01", "2026-11-04", name="First")
    with pytest.raises(P6EarnedValuePeriodSeriesError) as exc:
        mixed.period_series_service.read(SCOPE, "B-MIX")
    assert str(exc.value) == "EVM_BASELINE_CURRENCY_MIXED"


def test_period_series_fails_closed_without_periods_or_with_wrong_currency():
    harness = Harness()
    harness.seed()
    with pytest.raises(P6EarnedValuePeriodSeriesError) as exc:
        harness.period_series_service.read(SCOPE, "B-1", currency="USD")
    assert str(exc.value) == "EVM_FINANCIAL_PERIODS_EMPTY"

    harness.seed_periods()
    harness.actuals.upsert(
        P6ActivityPeriodActual(
            SCOPE, "PA-EUR", "A", "P1", actual_cost=Decimal("10"), currency="EUR"
        )
    )
    with pytest.raises(P6EarnedValueReadModelError) as exc:
        harness.period_series_service.read(SCOPE, "B-1", currency="USD")
    assert str(exc.value) == "EVM_ACTUAL_CURRENCY_MISMATCH:A"


def test_period_series_rejects_a_datetime_data_date():
    harness = _seeded()
    with pytest.raises(P6EarnedValueReadModelError) as exc:
        harness.period_series_service.read(
            SCOPE, "B-1", currency="USD", data_date=datetime(2026, 11, 30)
        )
    assert str(exc.value) == "EVM_DATA_DATE_INVALID"


def test_period_series_route_returns_the_versioned_series():
    harness = _seeded()
    status, _, raw = harness.request_periods(_payload(data_date="2026-11-30"))
    assert status == 200
    body = json.loads(raw)
    assert body["contract_version"] == P6_EARNED_VALUE_PERIOD_SERIES_VERSION
    assert body["data_date"] == "2026-11-30"
    assert [row["period_id"] for row in body["periods"]] == ["P1", "P2", "P3"]
    assert Decimal(body["current_earned_value"]["earned_value"]) == Decimal("1000")
    assert Decimal(body["totals"]["stored_period_actual_cost"]) == Decimal("900")


def test_period_series_route_derives_currency_and_defaults_data_date():
    harness = _seeded()
    status, _, raw = harness.request_periods({"baseline_id": "B-1"})
    assert status == 200
    body = json.loads(raw)
    assert body["currency"] == "USD"
    assert body["data_date"] == "2026-11-30"


def test_period_series_route_rejects_invalid_selections():
    harness = _seeded()

    status, _, raw = harness.request_periods(_payload(unknown=True))
    assert status == 400
    assert json.loads(raw)["code"] == "EVM_REQUEST_UNKNOWN_FIELD"

    status, _, raw = harness.request_periods(_payload(data_date="not-a-date"))
    assert status == 400
    assert json.loads(raw)["code"] == "EVM_DATA_DATE_INVALID"

    status, _, raw = harness.request_periods(
        _payload(contract_version="p6-earned-value-period-series.v2")
    )
    assert status == 400
    assert json.loads(raw)["code"] == (
        "EVM_PERIOD_SERIES_CONTRACT_VERSION_UNSUPPORTED"
    )

    status, _, raw = harness.request_periods(_payload(currency=""))
    assert status == 400
    assert json.loads(raw)["code"] == "EVM_CURRENCY_REQUIRED"

    status, _, raw = harness.request_periods(_payload(performance_factor=True))
    assert status == 400
    assert json.loads(raw)["code"] == "EVM_PERFORMANCE_FACTOR_INVALID"

    status, _, raw = harness.request_periods(_payload(baseline_id="missing"))
    assert status == 404
    assert json.loads(raw)["code"] == "EVM_BASELINE_ACTIVITIES_EMPTY:missing"


def test_period_series_route_maps_missing_periods_and_authorization():
    harness = Harness()
    harness.seed()
    status, _, raw = harness.request_periods(_payload())
    assert status == 404
    assert json.loads(raw)["code"] == "EVM_FINANCIAL_PERIODS_EMPTY"

    viewer = Harness(roles=frozenset({"viewer"}))
    viewer.seed()
    viewer.seed_periods()
    status, _, _ = viewer.request_periods(_payload())
    assert status == 200

    status, _, raw = harness.request_periods(_payload(), project_id="unknown")
    assert status == 403
    assert json.loads(raw)["code"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"


def test_period_series_payload_matches_the_versioned_contract_schema():
    schema = json.loads(
        (
            Path(__file__).parents[1]
            / "shared/contracts/p6-earned-value-period-series.v1.schema.json"
        ).read_text(encoding="utf-8")
    )
    assert schema["properties"]["contract_version"]["const"] == (
        P6_EARNED_VALUE_PERIOD_SERIES_VERSION
    )
    assert schema["properties"]["kind"]["const"] == "p6_earned_value_period_series"

    harness = _seeded()
    status, _, raw = harness.request_periods(_payload())
    assert status == 200
    body = json.loads(raw)
    assert set(body) == set(schema["required"])
    assert set(body) <= set(schema["properties"])

    period_schema = schema["$defs"]["period"]
    period = body["periods"][0]
    assert set(period) == set(period_schema["required"])
    assert set(period) <= set(period_schema["properties"])

    earned = schema["$defs"]["earnedValue"]
    assert set(body["current_earned_value"]) == set(earned["required"])
    assert set(body["current_earned_value"]) <= set(earned["properties"])
