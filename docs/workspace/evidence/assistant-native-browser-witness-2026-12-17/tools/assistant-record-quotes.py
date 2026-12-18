"""Prove that the roadmap record for §6 item 8 only quotes lines the archive really contains.

The document-under-test is the delivery record in docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md.
Its haystack is deliberately the bundle plus the earlier records it cross-references, never the record
section itself, so a quote cannot certify its own existence. Three guards keep the scan from being vacuous:
the section must be absent from the haystack, a near-miss tally must be rejected, and a quote known to exist
must be found. Exit 66 on any failure - a record that claims the archive says something is a defect when it
does not.
"""
import re
import subprocess
import sys
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent.parent
ROOT = BUNDLE.parents[3]
RECORD = ROOT / "docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md"
MARKER = "## Delivery record — native-browser assistant witness"
REL = BUNDLE.relative_to(ROOT).as_posix()

text = RECORD.read_text(encoding="utf-8")
if MARKER not in text:
    print(f"RECORD_QUOTE_SCAN verdict=REFUSED reason=marker_absent path={RECORD.relative_to(ROOT).as_posix()}")
    raise SystemExit(66)
start = text.index(MARKER)
section = text[start:]
spans = re.findall(r"`([^`\n]+)`", section)

bundle_files = sorted(
    p
    for p in BUNDLE.rglob("*")
    if p.is_file()
    and p.name != Path(__file__).name
    # Measurements, not drivers: a tool source may contain a fabricated line on purpose (the controls do),
    # so certifying a document quote against tools/ would let a control string vouch for itself.
    and p.relative_to(BUNDLE).parts[0] != "tools"
)
bundle_text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in bundle_files)
accept = ROOT / "docs/ai-workbench/TEST_AND_ACCEPTANCE.md"
src_test_delta = subprocess.run(
    ["git", "diff", "--name-only", "76763203f", "2acdd67dc", "--", "src", "tests"],
    cwd=ROOT, capture_output=True, text=True).stdout
hay = bundle_text + "\n" + text[:start] + "\n" + accept.read_text(encoding="utf-8") + "\n" + src_test_delta

# Paths, statuses and identifiers are references, not quoted evidence.
ALLOW = re.compile(
    r"(^"
    r"WIRED_READ$|^LIVE_VERIFIED$|^workflow$|^src/|^tests/|^merge-tree$|^GlobalMemoryStatusEx$|"
    r"assistant-ram-instrument\.yml|ram-instrument-ci-ubuntu\.log|code-digests\.txt|"
    r"assistant-ram-threshold-disclosure\.md|assistant-native-race-.*\.json|assistant-native-witness\.mjs|"
    r"AI_ASSISTANT_V1_CAPABILITY_ROADMAP\.md|^§6 item 8$|§3|^read-only$|^Postgres-DSN|^50146926507$|"
    r"logs/ci-checks-2acdd67dc\.txt|^docs/|^" + REL + r")"
)
quotes = [s for s in spans if not ALLOW.search(s) and len(s) > 8]
missing = [q for q in quotes if q not in hay]
print(f"record={RECORD.relative_to(ROOT).as_posix()} bundle_files={len(bundle_files)} bundle_bytes={len(bundle_text)}")
print(f"spans={len(spans)} checked={len(quotes)} missing={len(missing)}")
for q in missing:
    print("  MISS", q[:160])

self_match_excluded = section not in hay
near_miss_rejected = "reason_groups=14 itemized=402 counted=401" not in hay
positive_found = "TRIO_VERDICT=PASS" in hay
planted = "REASON_GROUP_NEVER_PRINTED itemized=999 counted=401"
planted_rejected = planted not in hay
print(
    f"control_self_match_excluded={self_match_excluded} control_near_miss_rejected={near_miss_rejected} "
    f"control_positive_found={positive_found} control_planted_quote_rejected={planted_rejected}"
)
guards = self_match_excluded and near_miss_rejected and positive_found and planted_rejected
verdict = "PASS" if not missing and guards else "FAIL"
print(f"RECORD_QUOTE_SCAN verdict={verdict} spans_checked={len(quotes)} src_tests_delta_lines={len(src_test_delta.splitlines())}")
if not RECORD.is_relative_to(ROOT):
    print("RECORD_QUOTE_SCAN verdict=REFUSED reason=record_outside_checkout")
    verdict = "FAIL"
raise SystemExit(0 if verdict == "PASS" else 66)
