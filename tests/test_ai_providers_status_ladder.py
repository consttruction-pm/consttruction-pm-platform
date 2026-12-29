"""Mission 63842 §11 — the status ladder cannot be skipped, inflated, or
recorded with invented rungs, and the formal record in the provider config
doc uses only real rungs. Every test here is the audit rule itself: a claim
above the evidence is clamped and the gap is named, never accepted."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from construction_pm.ai_providers.status_ladder import (
    LADDER,
    highest_supported,
    missing_for,
    validated_record,
)

FULL = {"credential", "connection", "tool_call", "multi_turn", "live_reads_10", "quality_live"}


def test_ladder_is_exactly_the_seven_rungs_the_mission_names():
    assert LADDER == (
        "NOT_CONFIGURED",
        "CONFIGURED",
        "CONNECTION_TESTED",
        "TOOL_CALL_TESTED",
        "MULTI_TURN_TESTED",
        "CUBI_READ_VERIFIED",
        "LIVE_VERIFIED",
    )


def test_no_evidence_is_honestly_not_configured():
    assert highest_supported(()) == "NOT_CONFIGURED"
    # this host today: credential census zero (§4/§5), so nothing may claim higher
    assert validated_record("LIVE_VERIFIED", [])["recorded"] == "NOT_CONFIGURED"


def test_credential_alone_earns_only_configured():
    assert highest_supported({"credential"}) == "CONFIGURED"


def test_reachability_never_becomes_connection_tested():
    # An unauthenticated probe (404/401 from the official endpoint) earns
    # nothing: the "connection" token exists ONLY for an authenticated
    # completion, so with credential alone the rung stays CONFIGURED and the
    # one missing token is named exactly.
    assert highest_supported({"credential"}) == "CONFIGURED"
    assert missing_for("CONNECTION_TESTED", {"credential"}) == ("connection",)


def test_evidence_tokens_cannot_skip_a_rung():
    assert highest_supported({"credential", "tool_call"}) == "CONFIGURED"
    assert highest_supported({"credential", "connection", "multi_turn"}) == "CONNECTION_TESTED"
    assert highest_supported(FULL - {"live_reads_10"}) == "MULTI_TURN_TESTED"


def test_full_evidence_chain_reaches_the_top():
    assert highest_supported(FULL) == "LIVE_VERIFIED"


def test_validated_record_clamps_and_names_every_missing_token():
    rec = validated_record("LIVE_VERIFIED", {"credential"})
    assert rec == {
        "claimed": "LIVE_VERIFIED",
        "recorded": "CONFIGURED",
        "clamped": True,
        "missing_evidence": ["connection", "live_reads_10", "multi_turn", "quality_live", "tool_call"],
    }


def test_validated_record_never_inflates_an_honest_claim():
    rec = validated_record("CONFIGURED", {"credential"})
    assert rec["clamped"] is False
    assert rec["recorded"] == "CONFIGURED"
    assert rec["missing_evidence"] == []


def test_unknown_rung_is_rejected_not_rounded():
    for fn in (validated_record, missing_for):
        with pytest.raises(ValueError):
            fn("KINDA_LIVE", FULL)


# -- formal record reconciliation ---------------------------------------------------

DOCUMENT = (
    Path(__file__).resolve().parents[1]
    / "docs" / "architecture" / "AI_ASSISTANT_PROVIDER_CONFIGURATION.md"
)


def test_formal_record_in_the_doc_uses_only_real_rungs():
    text = DOCUMENT.read_text(encoding="utf-8")
    rows = re.findall(
        r"^\|\s*`?(MiniMax-M4|MiniMax-M3\.1-Flash|mimo-v2\.6-pro)`?\s*\|\s*([A-Z_]+)\s*\|",
        text,
        re.M,
    )
    recorded = {model: rung for model, rung in rows}
    assert set(recorded) == {"MiniMax-M4", "MiniMax-M3.1-Flash", "mimo-v2.6-pro"}, (
        "every program model must appear exactly once in the §11 formal record table"
    )
    for model, rung in recorded.items():
        assert rung in LADDER, f"{model} recorded with an invented rung {rung!r}"
        # On today's host (zero credentials anywhere) no model may be recorded
        # above NOT_CONFIGURED; advancing the table requires the ladder tokens,
        # at which point this pin is updated WITH the evidence, never before.
        assert rung == "NOT_CONFIGURED", f"{model} recorded {rung} without evidence tokens"


def test_doc_record_section_names_the_ladder_module():
    text = DOCUMENT.read_text(encoding="utf-8")
    assert "status_ladder.py" in text
    assert "never record higher" in text or "no-skip" in text
