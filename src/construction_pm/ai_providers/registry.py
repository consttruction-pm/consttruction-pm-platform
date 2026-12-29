"""Provider registry: profiles + environment composition, fail-closed.

Composition mirrors the existing pattern in the repo (see
``qoder_cloud_agents.client_from_environment``): when the credential
environment variable is absent, the provider is simply NOT built — there is
no degraded or half-configured mode. Credential VALUES are read only here,
only from the server process environment, and are handed straight to the
adapter constructor; nothing downstream may re-read the environment.
"""

from __future__ import annotations

import hashlib
from typing import Dict, Mapping, Optional, Sequence, Tuple

from .contracts import AuthStyle, ProviderProfile
from .minimax import MiniMaxAdapter, build_minimax_profile
from .mimo import MiMoAdapter, build_mimo_profile
from .qwen import QwenAdapter, build_qwen_profile
from .ops import key_type as ops_key_type
from .ops import mimo_pairing_error

# Mission 83419 WP-C: qwen is SHIPPED but ships NOT_CONFIGURED like the others —
# no credential exists in any target and the ids/limits are documentation
# evidence (2026-12 docs), not live-verified yet. Composition stays fail-closed.
PROFILES: Tuple[ProviderProfile, ...] = (build_minimax_profile(), build_mimo_profile(), build_qwen_profile())

# Where a provider documents more than one official auth form, the operator
# selects one by environment NAME-mapped value ("api-key" | "bearer").
_AUTH_STYLE_ENV = {"xiaomi-mimo": "CUBI_MIMO_AUTH_STYLE"}
_STYLE_VALUES = {"api-key": AuthStyle.API_KEY_HEADER, "bearer": AuthStyle.BEARER}

# §6 operator enable/disable: an explicit falsy value on the declared switch
# environment name disables a provider even when its key is present; unset or
# truthy keeps it active, so deployments predating the switch are unchanged.
_DISABLED_TOKENS = {"0", "false", "no", "off", "disabled"}


def operator_enabled(profile: ProviderProfile, environ: Mapping[str, str]) -> bool:
    name = profile.enabled_env
    if not name:
        return True
    return (environ.get(name) or "").strip().lower() not in _DISABLED_TOKENS


def credential_fingerprint(api_key: str) -> str:
    """Change-audit marker that is NOT the credential: a 12-hex SHA-256
    prefix of the key. Provider keys are long high-entropy random strings, so
    the prefix is not dictionary-invertible; it lets an operator see
    "the key changed" across reads while the value itself is never returned,
    stored or logged anywhere (mission 63842 §6)."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12]


def default_provider_id_for(environ: Mapping[str, str], adapters: Mapping[str, object]) -> Optional[str]:
    """Validated operator default (tie-break preference in the router only —
    it never outranks measured quality). An unknown id is a loud composition
    error, not a silent ignore."""
    raw = (environ.get("CUBI_AI_DEFAULT_PROVIDER") or "").strip()
    if not raw:
        return None
    if raw not in adapters:
        raise ValueError("AI_PROVIDERS_DEFAULT_PROVIDER_UNKNOWN")
    return raw


def rate_windows_for(adapters: Mapping[str, object]) -> Dict[str, object]:
    """§7 quota protection from DOCUMENTED account caps only. MiMo publishes
    RPM 100 (model page, re-checked 2026-12-29); MiniMax publishes no flat
    per-tier RPM on the pages we validated, so it is deliberately left
    unmanaged rather than given an invented number — the 1002 rate-error path
    handles that provider at runtime instead. Qwen likewise publishes per-model
    rate quotas behind the console, not a flat account RPM on the validated
    doc pages, so its 429 path handles it instead of an invented window."""
    from .mimo import MIMO_RPM_LIMIT
    from .router import RateWindow

    windows: Dict[str, object] = {}
    if "xiaomi-mimo" in adapters:
        windows["xiaomi-mimo"] = RateWindow(max_per_minute=MIMO_RPM_LIMIT)
    return windows


def _auth_style_for(profile: ProviderProfile, environ: Mapping[str, str]) -> AuthStyle:
    name = _AUTH_STYLE_ENV.get(profile.provider_id, "")
    raw = (environ.get(name) or "").strip().lower()
    if not raw:
        return profile.default_auth_style
    style = _STYLE_VALUES.get(raw)
    if style is None or style not in profile.auth_styles:
        raise ValueError(f"unsupported auth style for provider {profile.provider_id!r}")
    return style


def base_url_for(profile: ProviderProfile, environ: Mapping[str, str]) -> str:
    override = (environ.get(profile.base_url_env) or "").strip()
    if not override:
        return profile.base_url
    if not override.startswith("https://"):
        raise ValueError(f"{profile.base_url_env} must be an https URL")
    return override.rstrip("/")


def configured_profiles(environ: Mapping[str, str]) -> Tuple[ProviderProfile, ...]:
    """Providers whose API key exists and is non-empty AND that the operator
    has not disabled by switch (env presence only — the key itself is never
    returned or logged)."""
    out = []
    for profile in PROFILES:
        if not operator_enabled(profile, environ):
            continue
        api_key = (environ.get(profile.api_key_env) or "").strip()
        if not api_key:
            continue
        resolved_base = base_url_for(profile, environ)
        if profile.provider_id == "xiaomi-mimo":
            # Mission 63844 stage 1/6: the official docs prove sk- and tp-
            # credentials are independent and host-scoped; a mixed pair fails
            # later as an opaque 401, so composition refuses it loudly.
            mismatch = mimo_pairing_error(api_key, resolved_base)
            if mismatch:
                raise ValueError(mismatch)
        if api_key:
            resolved = ProviderProfile(
                provider_id=profile.provider_id,
                display_name=profile.display_name,
                base_url=resolved_base,
                auth_styles=profile.auth_styles,
                default_auth_style=_auth_style_for(profile, environ),
                api_key_env=profile.api_key_env,
                base_url_env=profile.base_url_env,
                models=profile.models,
                timeout_seconds=profile.timeout_seconds,
                enabled_env=profile.enabled_env,
            )
            out.append(resolved)
    return tuple(out)


def provider_environment_status(environ: Mapping[str, str]) -> Tuple[Dict[str, object], ...]:
    """Honest surface status for every SHIPPED profile: configured means the
    credential environment variable exists and is non-empty; enabled is the
    §6 operator-switch state. The key VALUE is read here only to compute the
    non-reversible fingerprint below — it is never returned or logged."""
    out: list = []
    for profile in PROFILES:
        api_key = (environ.get(profile.api_key_env) or "").strip()
        configured = bool(api_key)
        effective_base = (environ.get(profile.base_url_env) or "").strip() or profile.base_url
        pairing_error = mimo_pairing_error(api_key, effective_base) if (configured and profile.provider_id == "xiaomi-mimo") else None
        out.append(
            {
                "provider_id": profile.provider_id,
                "display_name": profile.display_name,
                "base_url": profile.base_url,
                "api_key_env": profile.api_key_env,
                "configured": configured,
                "key_type": ops_key_type(api_key) if configured else None,
                "config_error": pairing_error,
                "enabled": operator_enabled(profile, environ),
                "credential_fingerprint": credential_fingerprint(api_key) if configured else None,
                "auth_styles": tuple(style.value for style in profile.auth_styles),
                "default_auth_style": profile.default_auth_style.value,
                "models": tuple(
                    {
                        "model_id": model.model_id,
                        "display_name": model.display_name,
                        "context_limit": model.context_limit,
                        "output_limit": model.output_limit,
                        "tool_calling": model.capabilities.tool_calling,
                        "reasoning": model.capabilities.reasoning,
                        "reasoning_toggleable": model.capabilities.reasoning_toggleable,
                        "structured_output": model.capabilities.structured_output,
                        "streaming": model.capabilities.streaming,
                        "multimodal_input": model.capabilities.multimodal_input,
                    }
                    for model in profile.models
                ),
            }
        )
    return tuple(out)


_ADAPTER_BY_ID = {"minimax": MiniMaxAdapter, "xiaomi-mimo": MiMoAdapter, "qwen": QwenAdapter}


def build_adapters(
    environ: Mapping[str, str],
    *,
    transport=None,
    profiles: Optional[Sequence[ProviderProfile]] = None,
) -> Dict[str, object]:
    """provider_id -> adapter. Empty mapping when nothing is configured; the
    CUBI AI surface then reports the honest state instead of pretending."""
    selected = profiles if profiles is not None else configured_profiles(environ)
    adapters: Dict[str, object] = {}
    for profile in selected:
        api_key = (environ.get(profile.api_key_env) or "").strip()
        if not api_key:
            continue
        cls = _ADAPTER_BY_ID.get(profile.provider_id)
        if cls is None:  # pragma: no cover - guarded by PROFILES content
            continue
        adapters[profile.provider_id] = cls(profile, api_key=api_key, transport=transport)
    return adapters
