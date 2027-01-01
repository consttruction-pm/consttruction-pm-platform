"""Mission 63844 — offline tests for the read-only ops probes and key pairing.

Every request here goes through a fake transport: NO socket is opened, no
prompt is sent, nothing can spend a token. The pairing matrix is pinned from
the official docs re-read 2026-12-29 (mimo.mi.com Token Plan quick-access):
sk- pay-as-you-go lives on api.xiaomimimo.com; tp-/ttp- plan keys live on
token-plan-{cn,sgp,ams}.xiaomimimo.com; "the two are independent of each
other and cannot be used interchangeably".
"""

from __future__ import annotations

import json

import pytest

from construction_pm.ai_providers import ops
from construction_pm.ai_providers.contracts import AuthStyle, ErrorKind, ProviderError
from construction_pm.ai_providers.registry import configured_profiles, provider_environment_status
from construction_pm.ai_providers.transport import HttpResponse, classify_status

SECRET = "sk-DO-NOT-LEAK-0123456789abcdef"


class FakeTransport:
    """Records GET calls only; any POST attempt is itself a test failure."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.gets = []

    def get_json(self, url, headers, *, timeout, abort=None):
        self.gets.append({"url": url, "headers": dict(headers), "timeout": timeout})
        row = self.responses.pop(0)
        if isinstance(row, Exception):
            raise row
        return row

    def post_json(self, *a, **k):  # pragma: no cover - tripwire
        raise AssertionError("ops probes must never POST")

    def post_stream(self, *a, **k):  # pragma: no cover - tripwire
        raise AssertionError("ops probes must never stream")


def _http(status, payload):
    return HttpResponse(status, {}, json.dumps(payload).encode("utf-8"))


# -- key shape and pairing ---------------------------------------------------

def test_key_type_reads_shape_never_value():
    assert ops.key_type("sk-abc") == "pay-as-you-go"
    assert ops.key_type("tp-abc") == "token-plan"
    assert ops.key_type("ttp-abc") == "token-plan"
    assert ops.key_type("opaque-xyz") == "unknown"
    assert ops.key_type("") == "unknown"


def test_pairing_matrix_official_hosts():
    assert ops.mimo_pairing_error("sk-abc", "https://api.xiaomimimo.com/v1") is None
    assert ops.mimo_pairing_error("tp-abc", "https://token-plan-cn.xiaomimimo.com/v1") is None
    assert ops.mimo_pairing_error("ttp-abc", "https://token-plan-sgp.xiaomimimo.com/v1") is None
    assert ops.mimo_pairing_error("tp-abc", "https://token-plan-ams.xiaomimimo.com/v1") is None
    mixed_a = ops.mimo_pairing_error("sk-abc", "https://token-plan-cn.xiaomimimo.com/v1")
    mixed_b = ops.mimo_pairing_error("tp-abc", "https://api.xiaomimimo.com/v1")
    assert mixed_a and "MIMO_KEY_BASE_URL_MISMATCH" in mixed_a
    assert mixed_b and "MIMO_KEY_BASE_URL_MISMATCH" in mixed_b
    # Unknown shapes never block a working deployment.
    assert ops.mimo_pairing_error("weird-key", "https://token-plan-cn.xiaomimimo.com/v1") is None
    assert ops.mimo_pairing_error("weird-key", "https://api.xiaomimimo.com/v1") is None


def test_pairing_error_carries_no_credential():
    err = ops.mimo_pairing_error(SECRET, "https://token-plan-cn.xiaomimimo.com/v1")
    assert err and SECRET not in err


# -- composition refusal -----------------------------------------------------

def test_configured_profiles_refuses_mixed_mimo_pair():
    with pytest.raises(ValueError, match="MIMO_KEY_BASE_URL_MISMATCH"):
        configured_profiles({"CUBI_MIMO_API_KEY": "tp-abc"})  # default host is pay-as-you-go
    with pytest.raises(ValueError, match="MIMO_KEY_BASE_URL_MISMATCH"):
        configured_profiles({"CUBI_MIMO_API_KEY": "sk-abc", "CUBI_MIMO_BASE_URL": "https://token-plan-sgp.xiaomimimo.com/v1"})


def test_configured_profiles_accepts_matched_pairs_and_opaque_keys():
    env = {"CUBI_MIMO_API_KEY": "sk-abc", "CUBI_MINIMAX_API_KEY": "opaque-mini"}
    ids = {p.provider_id for p in configured_profiles(env)}
    assert ids == {"xiaomi-mimo", "minimax"}
    env_plan = {"CUBI_MIMO_API_KEY": "tp-abc", "CUBI_MIMO_BASE_URL": "https://token-plan-cn.xiaomimimo.com/v1"}
    assert [p.base_url for p in configured_profiles(env_plan)] == ["https://token-plan-cn.xiaomimimo.com/v1"]


def test_environment_status_surfaces_pairing_without_value():
    entries = {e["provider_id"]: e for e in provider_environment_status({"CUBI_MIMO_API_KEY": SECRET})}
    mimo = entries["xiaomi-mimo"]
    assert mimo["key_type"] == "pay-as-you-go"
    assert mimo["config_error"] is None
    bad = {e["provider_id"]: e for e in provider_environment_status(
        {"CUBI_MIMO_API_KEY": "tp-abc", "CUBI_MIMO_BASE_URL": "https://api.xiaomimimo.com/v1"})}
    assert "MIMO_KEY_BASE_URL_MISMATCH" in bad["xiaomi-mimo"]["config_error"]
    assert SECRET not in json.dumps(entries, default=str)
    assert json.dumps(bad, default=str).count("tp-abc") == 0


# -- GET probes --------------------------------------------------------------

def test_probe_headers_both_official_auth_forms():
    assert ops.probe_headers(SECRET, AuthStyle.API_KEY_HEADER) == {"api-key": SECRET}
    assert ops.probe_headers(SECRET, AuthStyle.BEARER) == {"Authorization": "Bearer " + SECRET}
    with pytest.raises(ProviderError) as excinfo:
        ops.probe_headers("", AuthStyle.API_KEY_HEADER)
    assert excinfo.value.kind is ErrorKind.CONFIGURATION
    assert SECRET not in str(excinfo.value)


def test_list_models_hits_get_models_with_selected_auth():
    t = FakeTransport([_http(200, {"data": [{"id": "mimo-v2.6-pro"}, {"id": "mimo-v2.6-flash"}]})])
    got = ops.list_models(t, "https://api.xiaomimimo.com/v1", SECRET, AuthStyle.BEARER)
    assert got == ("mimo-v2.6-pro", "mimo-v2.6-flash")
    assert t.gets[0]["url"] == "https://api.xiaomimimo.com/v1/models"
    assert t.gets[0]["headers"] == {"Authorization": "Bearer " + SECRET}


def test_list_models_accepts_plain_string_rows():
    t = FakeTransport([_http(200, {"models": ["mimo-v2.6-pro", "mimo-v2.6-pro-ultraspeed"]})])
    assert ops.list_models(t, "https://api.xiaomimimo.com/v1", SECRET) == ("mimo-v2.6-pro", "mimo-v2.6-pro-ultraspeed")


def test_probe_auth_failure_classifies_401_as_auth():
    t = FakeTransport([_http(401, {"error": {"message": "bad key"}})])
    with pytest.raises(ProviderError) as excinfo:
        ops.list_models(t, "https://api.xiaomimimo.com/v1", SECRET)
    err = excinfo.value
    assert err.kind is ErrorKind.AUTH and err.status_code == 401 and not err.retryable
    assert SECRET not in err.safe_summary


def test_probe_zero_balance_classifies_402_as_insufficient_funds():
    t = FakeTransport([_http(402, {"error": {"message": "insufficient balance"}})])
    with pytest.raises(ProviderError) as excinfo:
        ops.read_balance(t, "https://api.xiaomimimo.com/v1", SECRET)
    err = excinfo.value
    assert err.kind is ErrorKind.INSUFFICIENT_FUNDS and err.status_code == 402
    assert not err.retryable  # retrying can never mint balance


def test_read_balance_recognizes_amount_and_currency():
    t = FakeTransport([_http(200, {"available_balance": 0, "currency": "USD"})])
    out = ops.read_balance(t, "https://api.xiaomimimo.com/v1", SECRET)
    assert out["recognized"] is True
    assert out["fields"] == {"available_balance": 0, "currency": "USD"}
    assert t.gets[0]["url"] == "https://api.xiaomimimo.com/v1/platform/balance"


def test_read_balance_recognizes_live_balance_infos_shape():
    # Shape witnessed live 2026-12-29 via GET /v1/platform/balance (GET-only).
    t = FakeTransport([_http(200, {
        "object": "balance",
        "is_available": False,
        "balance_infos": [{
            "currency": "USD", "cash_balance": "0.00", "gift_balance": "0.00",
            "frozen_balance": "0.00", "credit_limit": "0.00",
            "credit_available": "0.00", "total_available": "0.00",
        }],
    })])
    out = ops.read_balance(t, "https://api.xiaomimimo.com/v1", SECRET)
    assert out["recognized"] is True
    row = out["fields"]["balance_infos"][0]
    assert row["currency"] == "USD" and row["total_available"] == "0.00"
    assert out["fields"]["is_available"] is False
    assert SECRET not in json.dumps(out, default=str)


def test_read_balance_empty_balance_infos_stays_unrecognized():
    t = FakeTransport([_http(200, {"object": "balance", "is_available": False, "balance_infos": []})])
    out = ops.read_balance(t, "https://api.xiaomimimo.com/v1", SECRET)
    assert out["recognized"] is False
    assert out["raw_keys"] == ["balance_infos", "is_available", "object"]


def test_read_balance_unrecognized_shape_reports_key_names_only():
    t = FakeTransport([_http(200, {"quota": {"inner": "x"}, "plan_state": "expired"})])
    out = ops.read_balance(t, "https://api.xiaomimimo.com/v1", SECRET)
    assert out["recognized"] is False
    assert out["raw_keys"] == ["plan_state", "quota"]


def test_probe_malformed_json_is_invalid_response():
    t = FakeTransport([HttpResponse(200, {}, b"<html>not json</html>")])
    with pytest.raises(ProviderError) as excinfo:
        ops.list_models(t, "https://api.xiaomimimo.com/v1", SECRET)
    assert excinfo.value.kind is ErrorKind.INVALID_RESPONSE


# -- transport classification additions ---------------------------------------

def test_classify_status_402_is_insufficient_funds_and_not_retryable():
    with pytest.raises(ProviderError) as excinfo:
        classify_status(402, b"{}")
    assert excinfo.value.kind is ErrorKind.INSUFFICIENT_FUNDS
    assert excinfo.value.retryable is False


def test_classify_status_other_codes_unchanged():
    for status, kind in ((400, ErrorKind.INVALID_RESPONSE), (403, ErrorKind.AUTH),
                         (404, ErrorKind.INVALID_RESPONSE), (429, ErrorKind.RATE_LIMIT),
                         (500, ErrorKind.SERVER), (503, ErrorKind.SERVER)):
        with pytest.raises(ProviderError) as excinfo:
            classify_status(status, b"{}")
        assert excinfo.value.kind is kind, status
