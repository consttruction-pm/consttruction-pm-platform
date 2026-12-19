"""Resolve the matrix conflict between the sweep branch and the landed TOOLS-006 unit, additively.

Both units edited the same neighbourhood of the matrix: section 1 rows TOOLS-006 (line 117) and
TOOLS-007 (line 118) are adjacent, and both units inserted dated rows at the top of the
"newest first" section 2.1 block. Neither side deleted anything, so the only correct resolution is the
union - but a union asserted by eye is exactly how a superseded row gets resurrected, so this script
proves the per-line arithmetic first:

  * section 1: main's TOOLS-006 line must differ from the merge base and my side's must not (that row is
    #2570's to land), and my TOOLS-007 line must differ from the base while main's does not (it is the
    sweep's). The resolved pair is therefore main's TOOLS-006 plus my TOOLS-007, and no other line in
    either hunk may change.
  * section 2.1: my six sweep rows plus main's one TOOLS-006 row, seven rows, each present exactly once
    and byte-identical to the side that authored it.

Usage: py -3 resolve-matrix-merge.py
"""
import io
import subprocess
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

REPO = "C:/Users/SAAM FF/Documents/GitHub/cubi-line3-tools003"
M = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
CONFLICTED = REPO + "/" + M
BASE = "1a18a26e16a6bdbf3b10b6313d837053338cea96"
OURS = "b9bdad220e0aebdee4ecd7a2d03fca22626d3d3a"
THEIRS = "febf5d6b1690146d698719c549fc1c42838fdab9"
SIX = ("REF-001", "REF-002", "TOOLS-007", "TRK-003", "WS-011", "PUB-001")
red = 0


def say(k, msg):
    global red
    print(("ok  " if k else "RED ") + msg)
    if not k:
        red += 1


def lines(ref):
    raw = subprocess.run(["git", "-C", REPO, "show", "%s:%s" % (ref, M)], capture_output=True)
    return raw.stdout.decode("utf-8").replace("\r\n", "\n").split("\n")


def row(lines_, rid, col=1):
    """The section 1 row for an id, or section 2.1 rows: first match only when unique."""
    hits = [l for l in lines_ if l.startswith("| " + rid + " |")] if col == 1 else \
           [l for l in lines_ if l.startswith("| 2026-12-19 | " + rid + " (")]
    return hits


base, ours, theirs = lines(BASE), lines(OURS), lines(THEIRS)
work = open(CONFLICTED, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")

# --- the two sides' inputs for the section 1 pair, each exactly one line ---
pair = {}
for rid in ("TOOLS-006", "TOOLS-007"):
    b, o, t = row(base, rid), row(ours, rid), row(theirs, rid)
    say(len(b) == len(o) == len(t) == 1, "%s appears once on each of base/ours/theirs (%d/%d/%d)"
        % (rid, len(b), len(o), len(t)))
    if not (len(b) == len(o) == len(t) == 1):
        continue
    pair[rid] = (b[0], o[0], t[0])

if len(pair) == 2:
    b6, o6, t6 = pair["TOOLS-006"]
    b7, o7, t7 = pair["TOOLS-007"]
    say(o6 == b6 and t6 != b6, "section 1 TOOLS-006 moved on main only, so #2570 owns that line")
    say(t7 == b7 and o7 != b7, "section 1 TOOLS-007 moved on this branch only, so the sweep owns that line")
    resolved = [t6, o7]
    # The conflict hunk must be replaced by exactly those two lines, nothing else.
    start = next(i for i, l in enumerate(work) if l.startswith("<<<<<<<"))
    mid = next(i for i, l in enumerate(work) if l.startswith("=======") and i > start)
    end = next(i for i, l in enumerate(work) if l.startswith(">>>>>>>") and i > mid)
    say(work[start + 1:mid] == [o6, o7] and work[mid + 1:end] == [t6, t7],
        "hunk 1 carries exactly the two rows from each side, no third line")
    work[start:end + 1] = resolved
    print("resolved section 1 hunk at line %d -> TOOLS-006 from main, TOOLS-007 from the sweep" % (start + 1))

# --- the second hunk: section 2.1 rows, union of both sides, ours first (newest first) ---
start = next(i for i, l in enumerate(work) if l.startswith("<<<<<<<"))
mid = next(i for i, l in enumerate(work) if l.startswith("=======") and i > start)
end = next(i for i, l in enumerate(work) if l.startswith(">>>>>>>") and i > mid)
ours_rows, theirs_rows = work[start + 1:mid], work[mid + 1:end]
say(len(ours_rows) == 6 and len(theirs_rows) == 1,
    "hunk 2 carries six sweep rows against main's one TOOLS-006 row (%d/%d)" % (len(ours_rows), len(theirs_rows)))
say([r.split("|")[2].strip().split(" ")[0] for r in ours_rows] == list(SIX),
    "the six rows are the six swept ids, in register order")
merged_rows = ours_rows + theirs_rows
uniq = sorted({r.split("|")[2].strip().split(" ")[0] for r in merged_rows})
say(len(uniq) == len(merged_rows) == 7, "seven dated rows after the union, seven distinct ids: %s" % ",".join(uniq))
for r in merged_rows:
    src = ours if r in ours else theirs
    say(r in src, "merged row for %s is byte-identical to the side that authored it"
        % r.split("|")[2].strip().split(" ")[0])
work[start:end + 1] = merged_rows
print("resolved section 2.1 hunk at line %d -> six sweep rows, then main's TOOLS-006 row" % (start + 1))

# --- post-conditions on the whole file ---
say(not any(l.startswith(("<<<<<<<", "=======", ">>>>>>>")) for l in work), "no conflict markers remain")
for rid in SIX + ("TOOLS-006",):
    n = len(row(work, rid))
    say(n == 1, "section 1 still carries %s exactly once (%d)" % (rid, n))
for rid in SIX + ("TOOLS-006",):
    n = len([l for l in work if l.startswith("| 2026-12-19 | " + rid + " (")])
    say(n == 1, "section 2.1 carries %s's dated row exactly once (%d)" % (rid, n))
# the union must be additive: every line a side *authored* - a line that differs from the merge base -
# survives the resolution. A side's unchanged base lines are excluded, because the sweep legitimately
# rewrites five section 1 rows that main carries in their base form, and demanding those would demand
# that the sweep's own cells be dropped.
bset, tset, oset = set(base), set(theirs), set(ours)
authored_theirs = [l for l in theirs if l not in bset and l.strip()]
authored_ours = [l for l in ours if l not in bset and l.strip()]
say(len(authored_theirs) == 2 and len(authored_ours) == 12,
    "each side's own delta against the merge base: ours=%d theirs=%d" % (len(authored_ours), len(authored_theirs)))
for tag, authored in (("ours", authored_ours), ("theirs", authored_theirs)):
    missing = [l for l in authored if l not in set(work)]
    say(not missing, "no %s-authored line was dropped by the resolution (%d: %s)"
        % (tag, len(missing), "; ".join(l[:60] for l in missing[:2])))

# Non-vacuity control: the same predicate has to be able to fail. One authored row is deleted from a copy
# of the merged file - never from the file that gets written - and the check must report exactly it.
if authored_ours and authored_theirs:
    for victim in (authored_ours[0], authored_theirs[0]):
        probe = [l for l in work if l != victim]
        lost = [l for l in authored_ours + authored_theirs if l not in set(probe)]
        say(lost == [victim], "control: dropping one authored row is reported as %r (%d)"
            % (victim[:34], len(lost)))

if red:
    print("RESOLUTION VERDICT red=%d -- file left conflicted on purpose" % red)
    sys.exit(1)
out = "\n".join(work)
open(CONFLICTED, "w", encoding="utf-8", newline="").write(out)
print("MATRIX MERGE RESOLVED red=0 lines=%d" % len(work))
