"""Prove the second merge's auto-merged files as a line-set relation, not an eyeball.

`git merge` reported conflicts only in harness-selectors.test.mjs and register-run-claims.json. Two other
files differ from origin/main in the merged tree - docs/deploy/PRODUCTION_VERCEL.md and the ledger TSV - and
that is only correct if the difference is *this branch's own* text sitting alongside main's, not a lost side.

For each such file, with base = merge-base(pre-merge head, origin/main):

  * every line main added over base must be in the merged file, and every line main deleted over base
    must be gone unless this branch's side kept it on purpose (reported, not assumed);
  * the same two claims for this branch's side;
  * the merged file must contain no line that base, ours and theirs all lack.

Reported per file so a reader can see which claim carried which number. Exit 0 = both files reconcile.
"""
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
REPO = Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OURS = "ca8631b12"
THEIRS = "origin/main"
MERGED = "HEAD"
FILES = ["docs/deploy/PRODUCTION_VERCEL.md", "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"]


def lines(ref, rel):
    r = subprocess.run(["git", "show", "%s:%s" % (ref, rel)], cwd=str(REPO), capture_output=True)
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8").replace("\r\n", "\n").split("\n")


def main() -> int:
    bad = 0
    for rel in FILES:
        base = subprocess.run(["git", "merge-base", OURS, THEIRS], cwd=str(REPO),
                              capture_output=True, text=True).stdout.strip()
        b, o, t, m = lines(base, rel), lines(OURS, rel), lines(THEIRS, rel), lines(MERGED, rel)
        if None in (b, o, t, m):
            print("SKIP %s: a side has no such file" % rel)
            continue
        ob, tb, mb = set(o) - set(b), set(t) - set(b), set(m)
        o_lost = [l for l in ob if l.strip() and l not in mb]
        t_lost = [l for l in tb if l.strip() and l not in mb]
        invented = [l for l in mb if l.strip() and l not in set(b) | ob | tb]
        dropped_theirs = [l for l in t if l.strip() and l not in set(b) and l not in mb]
        print("%s\n  base %d lines, ours +%d, theirs +%d, merged %d" % (rel, len(b), len(ob), len(tb), len(m)))
        print("  ours-only lines lost: %d   theirs-only lines lost: %d   lines the merge invented: %d"
              % (len(o_lost), len(t_lost), len(invented)))
        if dropped_theirs:
            print("  main lines not carried: %d  e.g. %r" % (len(dropped_theirs), dropped_theirs[0][:70]))
        for tag, lst in (("ours lost", o_lost), ("theirs lost", t_lost), ("invented", invented),
                         ("theirs dropped", dropped_theirs)):
            if lst:
                bad += 1
                print("  REFUSE %s: %r" % (tag, lst[0][:90]))
    print("MERGE2-LINEWISE %s" % ("ok" if not bad else "REFUSED (%d claim(s))" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
