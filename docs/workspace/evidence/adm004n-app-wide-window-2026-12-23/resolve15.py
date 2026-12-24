"""ADM-004n rebase #15, stops 2+: keep the restamp, keep the row that is not mine.

Every documentary commit on this branch rewrites the same `| 2026-12-23 | ADM-004n (` line, and main's ACT-004 row now
sits beside it, so git reports a collision between two rows where only one of them is this unit's. The rule the
resolver follows is the one the branch needed fourteen times: the incoming side's ADM-004n row wins - it is the
restamp being replayed, and taking HEAD's copy would silently delete a booking - and every row on the HEAD side that
is not ADM-004n is kept, in order, beneath it. Nothing is merged by hand, so no cell can be lost to a paste.

Applied by: `py -3 resolve15.py <stop>`, mid-rebase, once per stop. Appends to `rebase15.log`.
"""

import sys
from pathlib import Path

REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
STEM = "| 2026-12-23 | ADM-004n ("
ROOT = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
LOG = Path("D:/Temp/adm004n/rebase15.log")
stop = sys.argv[1] if len(sys.argv) > 1 else "?"

conflicted = [
    p for p in [ROOT / REL,
                ROOT / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv",
                ROOT / "docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv",
                ROOT / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
                ROOT / "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs",
                ROOT / "docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs"]
    if p.is_file() and "<<<<<<<" in p.read_text(encoding="utf-8", errors="replace")
]
assert conflicted, "no conflicted file at this stop"

resolved = []
for P in conflicted:
    lines = P.read_text(encoding="utf-8", newline="").splitlines(keepends=True)
    out, i, hunks = [], 0, 0
    while i < len(lines):
        if lines[i].startswith("<<<<<<<"):
            sep = next(j for j in range(i, len(lines)) if lines[j].startswith("======="))
            end = next(j for j in range(sep, len(lines)) if lines[j].startswith(">>>>>>>"))
            head_side, inc_side = lines[i + 1:sep], lines[sep + 1:end]
            mine = [l for l in inc_side if l.startswith(STEM)] or [l for l in head_side if l.startswith(STEM)]
            theirs = [l for l in head_side if not l.startswith(STEM)]
            assert mine, (P.name, "neither side carries this unit's row")
            out.extend(mine)
            out.extend(theirs)
            i, hunks = end + 1, hunks + 1
        else:
            out.append(lines[i])
            i += 1
    text = "".join(out)
    assert "<<<<<<<" not in text and ">>>>>>>" not in text, P.name
    P.write_text(text, encoding="utf-8", newline="")
    n = sum(1 for l in text.splitlines() if l.startswith(STEM))
    assert n == 1, (P.name, "ADM-004n rows", n)
    resolved.append(f"{P.name}: {hunks} hunk(s), incoming row kept, {len([l for l in theirs if l])} foreign line(s) retained")

LOG.open("a", encoding="utf-8").write(f"stop {stop}: " + " | ".join(resolved) + "\n")
print(f"resolved stop {stop}:", *resolved, sep="\n  ")
