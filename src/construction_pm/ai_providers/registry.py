"""Provider registry: profiles + environment composition, fail-closed.

Composition mirrors the existing pattern in the repo (see
``qoder_cloud_agents.client_from_environment``): when the credential
environment variable is absent, the provider is simply NOT built — there is
no degraded or half-configured mode. Credential VALUES are read only here,
only from the server process environment, and are handed straight to the
adapter constructor; nothing downstream may re-read the environment.
"""

from __future__ import annotations

from typing import Dict, Mapping, Optional, Sequence, Tuple

from .contracts import AuthStyle, ProviderProfile
from .minimax import MiniMaxAdapter, build_minimax_profile
from .mimo import MiMoAdapter, build_mimo_profile

PROFILES: Tuple[ProviderProfile, ...] = (build_minimax_profile(), build_mimo_profile())

# Where a provider documents more than one official auth form, the operator
# selects one by environment NAME-mapped value ("api-key" | "bearer").
_AUTH_STYLE_ENV = {"xiaomi-mimo": "CUBI_MIMO_AUTH_STYLE"}
_STYLE_VALUES = {"api-key": AuthStyle.API_KEY_HEADER, "bearer": AuthStyle.BEARER}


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
    """Providers whose API key exists and is non-empty (env presence only —
    the key itself is never returned or logged)."""
    out = []
    for profile in PROFILES:
        if (environ.get(profile.api_key_env) or "").strip():
            resolved = ProviderProfile(
                provider_id=profile.provider_id,
                display_name=profile.display_name,
                base_url=base_url_for(profile, environ),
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
    credential environment variable exists and is non-empty. No value is ever
    read out of the environment here — only presence."""
    out: list = []
    for profile in PROFILES:
        configured = bool((environ.get(profile.api_key_env) or "").strip())
        out.append(
            {
                "provider_id": profile.provider_id,
                "display_name": profile.display_name,
                "base_url": profile.base_url,
                "api_key_env": profile.api_key_env,
                "configured": configured,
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
        cls = MiniMaxAdapter if profile.provider_id == "minimax" else MiMoAdapter if profile.provider_id == "xiaomi-mimo" else None
        if cls is None:  # pragma: no cover - guarded by PROFILES content
            continue
        adapters[profile.provider_id] = cls(profile, api_key=api_key, transport=transport)
    return adapters
