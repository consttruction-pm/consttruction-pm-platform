"""TOOLS-005b citation sweep: the baseline-selection topic sits on outline page 434, not 433.

docs/reference/help/engineering-v26/outline.json lists the bookmark "Select a baseline for
summarization" at page 434 (page 433 is "Summarize project data"), and the procedure itself occupies
pages.txt:23527-23532 (23527 is the topic title). Every live citation this unit wrote carried
"register page 433" and "pages.txt:23525-23532", so both numbers are corrected here, with the counts
asserted so a silent miss cannot pass as a sweep.

Archived evidence from the landed TOOLS-005 unit (docs/workspace/evidence/tools005-summary-periods-
2026-12-16/tools/patch-tools005-*.mjs) is deliberately NOT rewritten: those scripts are the record of
what that unit wrote, not a citation any reader follows.
"""

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]

RULES = [
    ("pages.txt:23525-23532", "pages.txt:23527-23532"),
    ("register page 433", "register page 434"),
    ("register p. 433", "register p. 434"),
    ("register p.433", "register p.434"),
]

SKIP = (
    "docs/workspace/evidence/tools005-summary-periods-2026-12-16/tools/",
    # Generated from help-topic-verdicts.tsv; it is rebuilt by
    # node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs, never hand-edited.
    "docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv",
)

listed = subprocess.run(
    ["git", "grep", "-l", "pages.txt:23525\\|register page 433\\|register p. 433\\|register p.433"],
    cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
).stdout.split()

if not listed:
    print("SWEEP_LISTING_EMPTY")
    sys.exit(2)

per_file = {}
total = 0
for rel in listed:
    if rel.startswith(SKIP):
        print("ARCHIVE_LEFT_ALONE", rel)
        continue
    path = ROOT / rel
    raw = path.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8")
    hits = 0
    for old, new in RULES:
        n = text.count(old)
        if n:
            text = text.replace(old, new)
            hits += n
    if not hits:
        print("NO_RULE_MATCHED", rel)
        sys.exit(2)
    # Decoding bytes preserves the checkout's CRLF, so the text goes back with only the substitutions
    # applied. An earlier attempt re-applied "\n" -> "\r\n" here and doubled every carriage return in
    # the CRLF files; gates/t005b-repair-crlf.py collapsed them back and is the check that this sweep
    # moves citation lines and nothing else, so that comparison lives here too.
    path.write_bytes(text.encode("utf-8"))
    per_file[rel] = (hits, "crlf" if crlf else "lf")
    total += hits

    head = subprocess.run(
        ["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True
    ).stdout.decode("utf-8").splitlines()
    now = text.splitlines()
    if len(head) != len(now):
        print("LINE_COUNT_CHANGED", rel, len(head), "->", len(now))
        sys.exit(2)
    stray = [
        (i, h, n)
        for i, (h, n) in enumerate(zip(head, now), 1)
        if h != n and not ("pages.txt:2352" in n or "register p" in n or "register page" in n)
    ]
    if stray:
        print("NON_CITATION_CHANGE", rel, len(stray))
        for i, h, n in stray[:3]:
            print("   STRAY", i, repr(h[:90]), "->", repr(n[:90]))
        sys.exit(2)

print("FILES_SWEPT", len(per_file), "REPLACEMENTS", total)
for rel, (hits, eol) in sorted(per_file.items()):
    print(" ", hits, eol, rel)

# A second git grep must find nothing outside the archived scripts, or the sweep is incomplete.
left = subprocess.run(
    ["git", "grep", "-n", "pages.txt:23525\\|register page 433\\|register p. 433\\|register p.433"],
    cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
).stdout.splitlines()
outside = [line for line in left if not line.startswith(SKIP)]
print("RESIDUAL_OUTSIDE_ARCHIVE", len(outside))
for line in outside[:10]:
    print("  RESIDUAL", line[:160])
if outside:
    sys.exit(2)
print("SWEEP_VERDICT=434_and_line_range_pinned")
