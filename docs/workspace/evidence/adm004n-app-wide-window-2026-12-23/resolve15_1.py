"""ADM-004n rebase #15, stop 1: take the matrix hunk by union, this unit's row on top.

main landed #2778 (line 2 - ACT-004) while this branch sat in review, and its row was inserted at the same place this
unit's row was: directly under the `### 2.1 Status updates (evidence-backed, newest first)` delimiter. A "take theirs"
resolution deletes a booking; a "take ours" deletes theirs, which is the mistake the rebase transcripts exist to
prevent. Both rows are date-led and 2026-12-23, and the delimiter's own rule is newest first, so the row that is
about to land sits above the row that already did.

Applied by: `py -3 resolve15_1.py`, mid-rebase. It writes its own line into `rebase15.log`.
"""

from pathlib import Path

REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
P = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001") / REL
LOG = Path("D:/Temp/adm004n/rebase15.log")

lines = P.read_text(encoding="utf-8", newline="").splitlines(keepends=True)
opens = [i for i, l in enumerate(lines) if l.startswith("<<<<<<<")]
seps = [i for i, l in enumerate(lines) if l.startswith("=======")]
closes = [i for i, l in enumerate(lines) if l.startswith(">>>>>>>")]
assert len(opens) == len(seps) == len(closes) == 1, (opens, seps, closes)
o, s, c = opens[0], seps[0], closes[0]
theirs = lines[o + 1:s]        # HEAD side: main's ACT-004 row
ours = lines[s + 1:c]          # the commit being replayed: ADM-004n's row
assert all(l.startswith("| 2026-12-23 |") for l in theirs + ours), [l[:40] for l in theirs + ours]
assert ours[0].startswith("| 2026-12-23 | ADM-004n (") and theirs[0].startswith("| 2026-12-23 | line 2 - ACT-004 ")

# newest first: the row this PR is about to land goes above the row main already took
P.write_text("".join(lines[:o] + ours + theirs + lines[c + 1:]), encoding="utf-8", newline="")
back = P.read_text(encoding="utf-8", newline="")
assert "<<<<<<<" not in back and "=======" not in back.split("\n| 2026")[0][:200]
assert "| 2026-12-23 | ADM-004n (" in back and "line 2 - ACT-004" in back
row = next(l for l in back.splitlines() if l.startswith("| 2026-12-23 | ADM-004n ("))
act = next(l for l in back.splitlines() if l.startswith("| 2026-12-23 | line 2 - ACT-004"))
assert back.index(row) < back.index(act)
LOG.write_text(
    f"stop 1 {REL}: union, both rows kept, ADM-004n above line 2 - ACT-004 (#2778), "
    f"rows {len(row)} and {len(act)} chars, markers none\n",
    encoding="utf-8",
)
print("resolved stop 1 by union: ADM-004n row first, ACT-004 row kept beneath it")
