"""Mission 63841 §11-E — asset pins for the identity provider gateway.

The identity page is a static ES-module app; its behavioural tests live in the
Node proof harness (provider_ui_proof). These Python pins guard the pieces CI
must never let drift: the transport stays inside the resolver, the provider
contracts are the served strings, the gateway actions are actually wired, the
honest «آماده‌سازی فنی» label exists in the Persian bundle, and every new
i18n key appears exactly once per bundle. The native assistant surfaces are
pinned provider-free.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "apps" / "web" / "identity" / "assets" / "js"

MODULE_FILES = (
    "source.js", "app.js", "data.js", "i18n.js", "charts.js", "calendars.js",
    "cpm.js", "resources.js", "eng-model.js", "screens-core.js", "screens-eng.js",
    "screens-other.js",
)


def read(name: str) -> str:
    return (JS / name).read_text(encoding="utf-8")


def test_transport_stays_inside_the_resolver():
    # §5: one gateway seam — screens and app code never fetch on their own.
    for name in MODULE_FILES:
        if name == "source.js":
            continue
        assert not re.search(r"\bfetch\s*\(", read(name)), f"{name} grew its own transport"
    assert read("source.js").count("fetch(") == 2  # workbench send + provider chat post


def test_provider_addresses_and_contracts_are_the_served_strings():
    source = read("source.js")
    for needle in (
        "/ai/provider/status",
        "/ai/provider/chat",
        "ai-provider-status.v1",
        "ai-provider-chat.v1",
        "ai-assistant-turn.v1",   # native contract still pinned beside it
        "ai-action-runtime.v1",
        "cubi-ai-workbench.v1",
    ):
        assert needle in source, needle


def test_resolver_exports_the_provider_gateway_surface():
    source = read("source.js")
    for fn in ("providerState", "loadProviderStatus", "setProviderMode", "setProviderModel"):
        assert re.search(rf"export (async )?function {fn}\b", source), fn
    assert re.search(r"export async function askProvider\b", source)


def test_app_wires_only_functional_provider_controls():
    app = read("app.js")
    assert 'case "provider-mode"' in app
    assert 'case "provider-reload"' in app
    assert 'data-action="provider-model"' in app
    assert 'data-action="provider-submit"' in app
    assert app.count("askProvider") == 2  # import + the provider composer listener only


def test_provider_card_lives_on_the_page_not_in_the_drawer():
    screens = read("screens-other.js")
    assert screens.count("providerCard") == 2  # definition + one page use
    page = screens[screens.index("function renderAssistantPage"):]
    drawer_start = page.find("function renderAssistantDrawer")
    drawer = page[drawer_start:drawer_start + page[drawer_start:].index("\nfunction ") + 1] if drawer_start != -1 else ""
    assert "providerCard" not in drawer
    # honest labelling of an unconfigured provider comes from the served flag
    assert "آماده‌سازی فنی — زنده نیست" in screens or '"ai.providerPrepared"' in screens
    assert 'data-action="provider-mode"' in screens
    assert 'data-role="provider-input"' in screens


def test_persian_bundle_carries_the_preparation_label_once():
    i18n = read("i18n.js")
    assert i18n.count("آماده‌سازی فنی — زنده نیست") == 1


def test_every_provider_key_exists_exactly_once_per_bundle():
    i18n = read("i18n.js")
    keys = (
        "ai.provider", "ai.providerTurn", "ai.providerReason", "ai.providerSwitched",
        "ai.providerToolTrace", "ai.providerPending", "ai.providerUsage", "ai.providerSteps",
        "ai.providerConsidered", "ai.providerConfigured", "ai.providerPrepared", "ai.providerModels",
        "ai.providerToolsAdvertised", "ai.providerAuto", "ai.providerManual", "ai.providerPickModel",
        "ai.providerAutoNote", "ai.providerAsk", "ai.providerRunning", "ai.providerDisclaimer",
        "ai.providerNoTurns", "ai.providerBlockedNote", "ai.providerRetryNote",
    )
    for key in keys:
        # quoted exactness: "ai.provider" must not match "ai.providerTurn"
        assert i18n.count(f'"{key}"') == 2, f"{key} not exactly once per bundle"


def test_history_replay_caps_mirror_the_server_contract():
    # routes enforce ≤12 entries / ≤4000 per entry / ≤12000 total; the client
    # must trim to the same numbers or the server will 400 honest users.
    source = read("source.js")
    assert re.search(r"MAX_TURN_HISTORY\s*=\s*12", source)
    assert "4000" in source and "12000" in source


def test_native_assistant_channel_stays_provider_free():
    # the deterministic turn composer must not have been rewired to the gateway
    app = read("app.js")
    turn_handler = app[app.index('case "turn-submit"'):] if 'case "turn-submit"' in app else app
    # askProvider appears exactly twice in the whole file (import + its own listener)
    assert app.count("askProvider") == 2
    assert "ai/provider" not in read("screens-eng.js")
    assert "ai/provider" not in read("screens-core.js")
