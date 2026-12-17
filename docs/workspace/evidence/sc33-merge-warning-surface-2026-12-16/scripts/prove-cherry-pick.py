"""Prove the follow-up commit on the new branch carries exactly the commit it was cherry-picked from, and nothing else.

Why this is needed after the merge: #2487 was squashed while this branch still had one unpublished commit above the
merged head, so the follow-up has to arrive as a new commit on top of the *landed* main. A cherry-pick is a claim about
bytes, not about intent, so it is checked three ways:

1. The set of paths the new commit changes against its own parent must equal the set the original commit changed against
   its parent. A different set means something was dropped or added in the transfer.
2. Every one of those blobs must be byte-identical between the two commits, so no conflict resolution, no line-ending
   rewrite and no stale file rode along. And every path must sit inside the unit folder.
3. The new commit's parent must be main's head, so the follow-up is a descendant of the landing rather than a second
   copy of the old branch. Alongside it, the unit folder's tree oid on main must equal the tree oid on the branch tip
   that was merged — that is what makes the squash itself reviewable.

Then a control: the same path-and-blob comparison pointed at the wrong origin commit (`ca5b6120f`, the tip that was
merged). It cannot match a commit that reproduces `5ceaced42`, so it must be refused. A comparison that never rejects
anything cannot certify a carry.

Usage:
  python prove-cherry-pick.py --root <checkout> --pick <new sha> --origin <old sha> --main <landed sha>
                              --merged-tip <the branch tip that was squashed>
Exit 0 only when all three checks hold and the control refuses.
"""
import argparse
import os
import subprocess
import sys


def git(root, *args, allow_fail=False):
    p = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0 and not allow_fail:
        raise SystemExit("ABORT git %s failed: %s" % (" ".join(args), (p.stderr or p.stdout).strip()[:200]))
    return (p.stdout or "").strip()


def blob(root, rev, path):
    return git(root, "rev-parse", "--revs-only", "%s:%s" % (rev, path), allow_fail=True) or "<absent>"


def changed(root, base, tip):
    return [x for x in git(root, "diff", "--name-only", base, tip).splitlines() if x.strip()]


def compare(root, pick, origin, unit):
    """The two-way check on one candidate origin commit; returns (problems, path set, pick's parent)."""
    base_p = git(root, "rev-parse", "%s^" % pick)
    base_o = git(root, "rev-parse", "%s^" % origin)
    pset = set(changed(root, base_p, pick))
    oset = set(changed(root, base_o, origin))
    print("  candidate %s changes %d path(s) over its parent %s" % (pick[:9], len(pset), base_p[:9]))
    print("  origin    %s changes %d path(s) over its parent %s" % (origin[:9], len(oset), base_o[:9]))
    only_new = sorted(pset - oset)
    only_old = sorted(oset - pset)
    for p in only_new[:8]:
        print("    ONLY IN THE NEW COMMIT %s" % p)
    for p in only_old[:8]:
        print("    NEVER ARRIVED %s" % p)
    drift = [p for p in sorted(pset & oset) if blob(root, pick, p) != blob(root, origin, p)]
    for p in drift[:8]:
        print("    REWRITTEN %s | new %s | old %s" % (p, blob(root, pick, p)[:10], blob(root, origin, p)[:10]))
    outside = sorted(p for p in pset if not p.startswith(unit))
    for p in outside:
        print("    OUTSIDE THE UNIT %s" % p)
    problems = []
    if only_new or only_old:
        problems.append("the two commits do not change the same set of paths")
    if drift:
        problems.append("%d path(s) carry different bytes than the commit being reproduced" % len(drift))
    if outside:
        problems.append("%d path(s) sit outside the unit folder" % len(outside))
    return problems, pset, base_p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--pick", required=True)
    ap.add_argument("--origin", required=True)
    ap.add_argument("--main", required=True)
    ap.add_argument("--merged-tip", required=True)
    ap.add_argument("--unit", default="docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    main_sha = git(root, "rev-parse", a.main)
    print("SC-33: proof that the follow-up commit is the unpublished commit byte for byte, on top of the landed main.")
    print("Ran: %s -X utf8 %s --root %s --pick %s --origin %s --main %s --merged-tip %s"
          % (sys.executable, os.path.abspath(__file__), root, a.pick, a.origin, a.main, a.merged_tip))
    print("")
    problems = []
    print("== 1. the new commit reproduces the original")
    cp, pset, base_p = compare(root, a.pick, a.origin, a.unit)
    problems += cp
    print("  paths carried: %d" % len(pset))
    print("== 2. the new commit sits on top of the landed main")
    same = base_p == main_sha
    print("  parent of %s is %s | main is %s | %s" % (a.pick[:9], base_p[:9], main_sha[:9],
                                                     "yes, a descendant of the landing" if same
                                                     else "NO — this branch is not built on the merge commit"))
    if not same:
        problems.append("the new commit's parent is not main's head")
    print("== 3. what the squash put in the unit folder")
    t_main = git(root, "rev-parse", "%s:%s" % (main_sha, a.unit))
    t_tip = git(root, "rev-parse", "%s:%s" % (a.merged_tip, a.unit))
    n = len([x for x in git(root, "ls-tree", "-r", "--name-only", "%s:%s" % (main_sha, a.unit)).splitlines() if x.strip()])
    print("  bundle tree on %s is %s | on the merged tip %s it is %s | identical %s | files on main %d"
          % (main_sha[:9], t_main[:10], a.merged_tip[:9], t_tip[:10], t_main == t_tip, n))
    if t_main != t_tip:
        problems.append("the merged main does not hold the bundle folder the branch tip carried")
    print("== control: the same comparison against the WRONG origin %s (must refuse)" % a.merged_tip[:9])
    cproblems, _, _ = compare(root, a.pick, a.merged_tip, a.unit)
    if not cproblems:
        print("  CONTROL FAILED: it accepted a commit that is not the one being reproduced, so the PASS above means nothing")
        problems.append("the control did not convict")
    else:
        print("  control refused: %s" % "; ".join(cproblems))
    print("")
    print("VERDICT: %s" % ("FOLLOW-UP CARRY PROVEN" if not problems else "FOLLOW-UP CARRY REFUSES"))
    for w in problems:
        print("  because %s" % w)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
