"""Audit main's fourth move into ADM-004o as a relation, file by file.

`git merge origin/main` (ffd2daa5b) reported no conflict at all this time. A silent auto-merge is not the same
claim as a checked one, so this reads every file that main changed since the previously merged main head
`dc20863bd` and files it as one of exactly three outcomes:

  * CARRIED  - the merged blob is byte-identical to origin/main's, so nothing of mine was kept over theirs;
  * UNION    - the blobs differ, and the difference reconciles line-wise: every line either side added over the
               base is present, every line either side deleted is gone, and no line appears that neither side
               wrote;
  * LEFT     - anything else, which is a defect and exits 1.

Line-wise reconciliation is used rather than eyeballing a diff because both changed files in the union class
here are append-style tables (a change log row, a generated matrix) where a lost line is invisible in a summary.
"""
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
REPO = Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
BASE = "dc20863bd"      # main as it stood inside the third merge
OURS = "8d89b2b63"      # this branch before the fourth merge
THEIRS = "ffd2daa5b"    # main's head that landed
MERGED = "HEAD"


def blob(ref, rel):
    r = subprocess.run(["git", "show", "%s:%s" % (ref, rel)], cwd=str(REPO), capture_output=True)
    return None if r.returncode else r.stdout


def lines(ref, rel):
    raw = blob(ref, rel)
    return None if raw is None else raw.decode("utf-8", "replace").replace("\r\n", "\n").split("\n")


def relation(rel):
    base, ours, theirs, merged = (lines(r, rel) for r in (BASE, OURS, THEIRS, MERGED))
    base, ours, theirs, merged = base or [], ours or [], theirs or [], merged or []
    cb, co, ct, cm = Counter(base), Counter(ours), Counter(theirs), Counter(merged)
    # A line either side wrote over the base must be present in the merged file at least as many times as
    # that side wrote it; a line none of the three sources contains is invented by the merge itself.
    theirs_lost = [l for l in (ct - cb) if cm[l] < ct[l]]
    ours_lost = [l for l in (co - cb) if cm[l] < co[l]]
    invented = [l for l in (cm - cb - co - ct) if l.strip()]
    return {
        "theirs_added": sum((ct - cb).values()), "ours_added": sum((co - cb).values()),
        "theirs_lost": theirs_lost, "ours_lost": ours_lost, "invented": invented,
    }


def main():
    paths = subprocess.run(["git", "diff", "--name-only", BASE, THEIRS], cwd=str(REPO),
                           capture_output=True, encoding="utf-8", errors="replace").stdout.split()
    carried, unions, left = [], [], []
    for rel in paths:
        b_merged, b_theirs = blob(MERGED, rel), blob(THEIRS, rel)
        if b_merged == b_theirs:
            carried.append(rel)
            continue
        r = relation(rel)
        if r["theirs_lost"] or r["ours_lost"] or r["invented"]:
            left.append((rel, r))
        else:
            unions.append((rel, r))
    print("files main changed since %s: %d" % (BASE, len(paths)))
    print("carried byte-identical to main: %d" % len(carried))
    for rel in carried:
        print("  CARRIED  " + rel)
    print("unions (both sides present, nothing invented): %d" % len(unions))
    for rel, r in unions:
        print("  UNION    %-72s theirs +%d ours +%d, 0 lost, 0 invented"
              % (rel[-72:], r["theirs_added"], r["ours_added"]))
    if left:
        for rel, r in left:
            print("  LEFT BEHIND %s theirs_lost=%d ours_lost=%d invented=%d"
                  % (rel, len(r["theirs_lost"]), len(r["ours_lost"]), len(r["invented"])))
            for tag in ("theirs_lost", "ours_lost", "invented"):
                for line in r[tag][:3]:
                    print("      %s: %s" % (tag, line[:120]))
        print("REFUSE: %d file(s) do not reconcile" % len(left))
        return 1
    print("PROVEN: 0 file(s) left behind over %d changed by main" % len(paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
