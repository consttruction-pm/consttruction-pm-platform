"""Prove ADM-004p's squash landing the way ADM-004o's #2832 and #2838 proved theirs.

The claim under test is not "the PR merged" but: the tree GitHub wrote on main is the tree this branch was
gated on, combined with main's tip - no third thing. Three legs, from two tree scans (never per-file
`git rev-parse`, which is minutes over a tree this size):

  1. every blob this branch owns (`merge-base..branch-head`, BRANCH_PATHS paths) is present on landed main
     with the branch's own bytes;
  2. every blob main owned at the moment of landing is present with main's bytes, so the squash did not
     quietly revert another line;
  3. the landed tree equals the `merge-tree` prediction taken *before* the merge (PREDICTION below), and the
     squash's only parent is the main head the prediction was made against.

This unit degenerates leg 2 in a way worth stating: main's tip at the merge (ed41d42c1) is also the branch's
merge base, because the branch had already merged main and nothing else landed in between. So
`changed_paths(MERGE_BASE, MAIN_BEFORE)` is empty, and an instrument that has nothing to compare reports
success for free. Two things answer that: the prediction leg still judges every path in main's whole tree,
not just a delta, and `--selftest` plants its second falsification against a path main owns outside the
branch delta rather than against an empty delta set. Both plants must be convicted.

Usage: py -3 -u prove_landing.py            (reads origin/main and origin/<branch> as fetched)
       py -3 -u prove_landing.py --selftest (only the two planted convictions)
Exit: 0 = landed tree proven; 1 = a conviction or a mismatch fired.
"""
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = r"D:/CUBI/Documents/GitHub/cubi-line1-pub001"
BRANCH = "origin/enterprise/adm-004p-global-activity-codes"
HEAD_SHA = "1e14f35bdce8010f574ddd28b655ff8f8f9b851c"     # the head run 51889147029's booking joined
MAIN_BEFORE = "ed41d42c1adc3d0418c6b68d031fc7848b43b01f"  # origin/main when the prediction was taken
MERGE_BASE = "ed41d42c1adc3d0418c6b68d031fc7848b43b01f"   # == main's tip: the branch carried main already
PREDICTION = "3ee21c33dc202441866e2c8dca62445cd9c46be5"   # git merge-tree --write-tree origin/main HEAD
BRANCH_PATHS = 39                                          # git diff --name-only MERGE_BASE HEAD_SHA


def git(*a):
    return subprocess.run(["git", *a], cwd=REPO, capture_output=True,
                          encoding="utf-8", errors="replace").stdout


def tree_map(rev):
    out = git("ls-tree", "-r", rev)
    m = {}
    for line in out.replace("\r\n", "\n").split("\n"):
        if not line:
            continue
        meta, path = line.split("\t", 1)
        mode, kind, sha = meta.split()
        if kind == "blob":
            m[path] = sha
    return m


def changed_paths(base, tip):
    return [p for p in git("diff", "--name-only", base, tip).replace("\r\n", "\n").split("\n") if p]


def check(landed_map, main_map, branch_map, unit_paths, main_only):
    bad_branch = [p for p in unit_paths if landed_map.get(p) != branch_map.get(p)]
    bad_main = [p for p in main_only if landed_map.get(p) != main_map.get(p)]
    print("branch-owned paths checked: %d, blob mismatches vs the branch: %d" % (len(unit_paths), len(bad_branch)))
    for p in bad_branch[:10]:
        print("  BRANCH BLOB LOST %s landed=%s branch=%s" % (p, landed_map.get(p), branch_map.get(p)))
    print("main-only paths checked: %d, blob mismatches vs main: %d" % (len(main_only), len(bad_main)))
    for p in bad_main[:10]:
        print("  MAIN BLOB LOST %s landed=%s main=%s" % (p, landed_map.get(p), main_map.get(p)))
    return not (bad_branch or bad_main)


def plant_paths(branch_map):
    """One path the branch changed (for plant 1) and one main owns outside the branch delta (for plant 2)."""
    delta = changed_paths(MERGE_BASE, HEAD_SHA)
    p1 = next((p for p in delta if p.endswith(".py") and p.startswith("src/")), None)
    p2 = next((p for p in tree_map(MAIN_BEFORE) if p not in set(delta) and p.endswith(".py")), None)
    return p1, p2


def selftest():
    """Both planted falsifications must be convicted; an instrument that agrees with everything is blind."""
    branch_map = tree_map(HEAD_SHA)
    main_map = tree_map(MAIN_BEFORE)
    p1, p2 = plant_paths(branch_map)
    if not (p1 and p2):
        print("REFUSE: nothing to plant against (p1=%s p2=%s)" % (p1, p2))
        return 1
    ok_a = check({p1: "0" * 40}, main_map, branch_map, [p1], [])
    ok_b = check({}, main_map, branch_map, [], [p2])
    print("plant 1 (branch blob %s replaced by a wrong sha) convicted: %s" % (p1, not ok_a))
    print("plant 2 (main-owned path %s claimed absent from the landed tree) convicted: %s" % (p2, not ok_b))
    if ok_a or ok_b:
        print("REFUSE: the comparator is blind")
        return 1
    print("SELFTEST PASS: both plants convicted; the real blob for %s is %s" % (p1, branch_map[p1][:9]))
    return 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    landed = git("rev-parse", "origin/main").strip()
    main_map = tree_map(MAIN_BEFORE)
    branch_map = tree_map(HEAD_SHA)
    landed_map = tree_map(landed)
    print("branch head      = %s" % git("rev-parse", BRANCH).strip()[:9])
    if git("rev-parse", BRANCH).strip() != HEAD_SHA:
        print("REFUSE: the branch moved past the head this proof is written for")
        return 1
    unit_paths = changed_paths(MERGE_BASE, HEAD_SHA)
    if len(unit_paths) != BRANCH_PATHS:
        print("REFUSE: the branch delta reads %d paths, the booking says %d" % (len(unit_paths), BRANCH_PATHS))
        return 1
    main_only = changed_paths(MERGE_BASE, MAIN_BEFORE)
    print("landed main      = %s" % landed)
    print("main delta at landing: %d path(s)%s" % (len(main_only), " (main was already inside the branch)" if not main_only else ""))
    parents = git("rev-list", "--parents", "-n", "1", landed).split()
    print("parents of the squash: %s (expected just %s)" % (parents[1:], MAIN_BEFORE[:9]))
    tree = git("rev-parse", "%s^{tree}" % landed).strip()
    print("landed tree      = %s" % tree)
    print("pre-merge prediction = %s  -> %s" % (PREDICTION, "EQUAL" if tree == PREDICTION else "DIFFERENT"))
    if tree != PREDICTION:
        d = [x for x in git("diff", "--name-only", PREDICTION, tree).split() if x]
        print("REFUSE: the landed tree is not the tree that was gated; %d path(s) differ: %s"
              % (len(d), ", ".join(d[:10])))
        return 1
    if not ok_parents(parents, MAIN_BEFORE):
        return 1
    if not check(landed_map, main_map, branch_map, unit_paths, main_only or sorted(main_map)):
        return 1
    print("PROVEN: landed tree == the pre-merge merge-tree prediction; all %d branch blobs and %d main blobs "
          "survive the squash." % (len(unit_paths), len(main_only) or len(main_map)))
    return 0


def ok_parents(parents, expected):
    if parents[1:] != [expected]:
        print("REFUSE: the squash does not sit on the measured main head")
        return False
    print("parent check: the squash's only parent is main %s" % expected[:9])
    return True


if __name__ == "__main__":
    sys.exit(main())
