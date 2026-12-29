"""Read-only operator probes for the provider channel (mission 63844).

Strict GET-only: no chat completion, no Responses call, no POST body, no
prompt ever leaves through this module. It exists so an activation can be
verified WITHOUT spending tokens — listing models and reading the account
balance are metadata reads, priced zero by every provider whose docs were
checked (mimo.mi.com Token Plan quick-access + pay-as-you-go API pages,
2026-12-29).

Key-type ↔ Base-URL pairing (official docs, re-read 2026-12-29):

* pay-as-you-go keys are ``sk-…`` and belong on ``https://api.xiaomimimo.com/v1``;
* Token Plan keys are ``tp-…``/``ttp-…`` and belong on the
  ``token-plan-{cn,sgp,ams}.xiaomimimo.com`` cluster hosts;
* the docs state the two kinds are independent and cannot be used
  interchangeably — a mixed pair is a configuration defect, and guessing it
  away at runtime would only surface as a confusing 401.

Nothing here prints, returns or logs a credential value; ``key_type`` reads
only the public shape prefix.
"""

from __future__ import annotations

from typing import Dict, List, Mapping, Optional, Tuple
from urllib.parse import urlparse

from .contracts import AuthStyle, ErrorKind, ProviderError

PAY_AS_YOU_GO_PREFIX = "sk-"
TOKEN_PLAN_PREFIXES = ("tp-", "ttp-")

MIMO_PAYG_HOSTS = ("api.xiaomimimo.com",)
MIMO_TOKEN_PLAN_HOSTS = (
    "token-plan-cn.xiaomimimo.com",
    "token-plan-sgp.xiaomimimo.com",
    "token-plan-ams.xiaomimimo.com",
)

PROBE_TIMEOUT_SECONDS = 15.0


def key_type(api_key: str) -> str:
    """Public shape class of a MiMo credential — never the value."""
    if api_key.startswith(PAY_AS_YOU_GO_PREFIX):
        return "pay-as-you-go"
    if api_key.startswith(TOKEN_PLAN_PREFIXES):
        return "token-plan"
    return "unknown"


def mimo_pairing_error(api_key: str, base_url: str) -> Optional[str]:
    """Return a config-error sentence when a known key shape is paired with
    the wrong official host family. Unknown-shaped keys are passed through:
    Xiaomi may issue new prefixes, and refusing a working opaque key would be
    worse than trusting the operator."""
    host = (urlparse(base_url).hostname or "").lower()
    kind = key_type(api_key)
    if kind == "pay-as-you-go" and host in MIMO_TOKEN_PLAN_HOSTS:
        return "AI_PROVIDERS_MIMO_KEY_BASE_URL_MISMATCH: sk- key on a token-plan host — pair it with https://api.xiaomimimo.com/v1"
    if kind == "token-plan" and host in MIMO_PAYG_HOSTS:
        return "AI_PROVIDERS_MIMO_KEY_BASE_URL_MISMATCH: tp- key on the pay-as-you-go host — pair it with the token-plan-{cn,sgp,ams}.xiaomimimo.com cluster from the plan page"
    return None


def probe_headers(api_key: str, auth_style: AuthStyle) -> Dict[str, str]:
    """Credential placement identical to the adapters, for GET requests."""
    if not api_key:
        raise ProviderError(ErrorKind.CONFIGURATION, None, "no credential is configured for this probe", False)
    if auth_style is AuthStyle.BEARER:
        return {"Authorization": "Bearer " + api_key}
    return {"api-key": api_key}


def _classify_probe_response(response) -> Mapping[str, object]:
    if response.status >= 400:
        # Raises a classified, secret-free ProviderError (same table as chat).
        from .transport import classify_status

        classify_status(response.status, response.body)
    import json as _json

    try:
        parsed = _json.loads(response.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ProviderError(ErrorKind.INVALID_RESPONSE, response.status, "the probe returned a body that is not valid JSON", False) from exc
    if not isinstance(parsed, dict):
        raise ProviderError(ErrorKind.INVALID_RESPONSE, response.status, "the probe returned a non-object body", False)
    return parsed


def list_models(transport, base_url: str, api_key: str, auth_style: AuthStyle = AuthStyle.API_KEY_HEADER) -> Tuple[str, ...]:
    """GET {base}/models → tuple of model ids. Zero spend, zero inference."""
    response = transport.get_json(base_url.rstrip("/") + "/models", probe_headers(api_key, auth_style), timeout=PROBE_TIMEOUT_SECONDS)
    payload = _classify_probe_response(response)
    out: List[str] = []
    for row in payload.get("data") or payload.get("models") or ():
        if isinstance(row, Mapping):
            ident = row.get("id") or row.get("name") or row.get("model")
            if ident:
                out.append(str(ident))
        elif row:
            out.append(str(row))
    return tuple(out)


def read_balance(transport, base_url: str, api_key: str, auth_style: AuthStyle = AuthStyle.API_KEY_HEADER) -> Dict[str, object]:
    """GET {base}/platform/balance → balance summary. The response shape is
    only documented as far as the console UI shows amounts; we therefore echo
    recognized numeric/currency fields and otherwise report `raw_keys` (key
    NAMES only) instead of inventing a schema. Never any credential, never a
    full body."""
    response = transport.get_json(base_url.rstrip("/") + "/platform/balance", probe_headers(api_key, auth_style), timeout=PROBE_TIMEOUT_SECONDS)
    payload = _classify_probe_response(response)
    result: Dict[str, object] = {"recognized": False, "fields": {}}
    for name in ("available_balance", "balance", "total_balance", "amount"):
        if name in payload:
            result["fields"][name] = payload[name]
            result["recognized"] = True
    for name in ("currency", "unit", "type"):
        if name in payload:
            result["fields"][name] = str(payload[name])
            result["recognized"] = True
    if not result["recognized"]:
        # Live shape witnessed 2026-12-29 on api.xiaomimimo.com (GET-only):
        # {"object":"balance","is_available":bool,"balance_infos":[{currency,
        # cash_balance,gift_balance,frozen_balance,credit_limit,
        # credit_available,total_available}, …]} — amounts are decimal strings.
        infos = payload.get("balance_infos")
        if isinstance(infos, list):
            rows: List[Dict[str, object]] = []
            for row in infos:
                if not isinstance(row, Mapping):
                    continue
                entry = {"currency": str(row.get("currency", ""))}
                for name in ("cash_balance", "gift_balance", "frozen_balance", "credit_limit", "credit_available", "total_available"):
                    if name in row:
                        entry[name] = str(row[name])
                        result["recognized"] = True
                rows.append(entry)
            if result["recognized"]:
                result["fields"]["balance_infos"] = rows
                result["fields"]["is_available"] = bool(payload.get("is_available"))
            else:
                result["raw_keys"] = sorted(str(k) for k in payload.keys())[:20]
        else:
            result["raw_keys"] = sorted(str(k) for k in payload.keys())[:20]
    return result
