"""Prove ADM-004o's squash landing, the way #2827 and #2832 proved theirs.

The claim to be tested is not "the PR merged" but: the tree GitHub wrote on main is the tree this branch was
gated on, combined with main's tip - no third thing. Three things are therefore checked from two tree scans
(never per-file `git rev-parse`, which is minutes on 190+ paths):

  1. every blob this branch owns (the 120 paths of `merge-base..branch-head`) is present on landed main with
     the branch's own bytes;
  2. every blob main owned at the moment of landing - including CB-68f's two files, which the branch never
     carried - is present with main's bytes, so the squash did not quietly revert another line;
  3. the landed tree equals the `merge-tree` prediction taken *before* the merge (`PREDICTION` below), which is
     the "git resolved nothing by hand" line, and the squash's parent is the main head it landed on.

A comparator that proves nothing when nothing moved is worthless, so the instrument plants two falsifications
against itself (`--selftest`): a path asked for at a wrong blob, and a path claimed to exist on one side but
absent from the other. Both must be convicted.

Usage: py -3 -u prove_landing.py            (reads origin/main and origin/<branch> as fetched)
       py -3 -u prove_landing.py --selftest (only the two planted convictions)
Exit: 0 = landed tree proven; 1 = a conviction or a mismatch fired.
"""
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = r"D:/CUBI/Documents/GitHub/cubi-line1-pub001"
BRANCH = "origin/enterprise/adm-004o-user-prefs-email-wizard-startup"
HEAD_SHA = "3f2b08212bf12730a9fc2e273f47b8d671cec4b5"
MAIN_BEFORE = "6ab00fa31215c8bd46d3a6fbb1a9e368d415bcdc"   # main's tip at the moment of landing (CB-68f)
MERGE_BASE = "a377b993a972a1fd2213114a4aa847e39ffdae6e"    # the main this branch carries inside it
PREDICTION = "17afb244ec6fc6d8773884a50211f5d93fd2d576"    # git merge-tree --write-tree origin/main HEAD
BRANCH_PATHS = 120                                          # measured: git diff --name-only MERGE_BASE HEAD_SHA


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


def selftest():
    """Both planted falsifications must be convicted; an instrument that agrees with everything is blind."""
    branch_map = tree_map(HEAD_SHA)
    main_map = tree_map(MAIN_BEFORE)
    planted = [p for p in changed_paths(MERGE_BASE, HEAD_SHA) if p.endswith(".py")][:1]
    if not planted:
        print("REFUSE: no .py path in the branch delta to plant against")
        return 1
    p = planted[0]
    real = branch_map[p]
    wrong = {p: "0" * 40}
    ok_a = check(wrong, main_map, branch_map, [p], [])
    absent = changed_paths(MERGE_BASE, MAIN_BEFORE)[:1]
    ok_b = check({}, main_map, branch_map, [], absent)
    print("plant 1 (branch blob replaced by a wrong sha) convicted: %s" % (not ok_a))
    print("plant 2 (main-only path claimed absent from the landed tree) convicted: %s" % (not ok_b))
    if ok_a or ok_b:
        print("REFUSE: the comparator is blind")
        return 1
    print("SELFTEST PASS: both plants convicted; the real blob for %s is %s" % (p, real[:9]))
    return 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    landed = git("rev-parse", "origin/main").strip()
    main_map = tree_map(MAIN_BEFORE)
    branch_map = tree_map(HEAD_SHA)
    landed_map = tree_map(landed)
    unit_paths = changed_paths(MERGE_BASE, HEAD_SHA)
    if len(unit_paths) != BRANCH_PATHS:
        print("REFUSE: the branch delta reads %d paths, the booking says %d" % (len(unit_paths), BRANCH_PATHS))
        return 1
    main_only = changed_paths(MERGE_BASE, MAIN_BEFORE)
    print("landed main = %s" % landed)
    parents = git("rev-list", "--parents", "-n", "1", landed).split()
    print("parents of the squash: %s (expected just %s)" % (parents[1:], MAIN_BEFORE[:9]))
    tree = git("rev-parse", "%s^{tree}" % landed).strip()
    print("landed tree   = %s" % tree)
    print("pre-merge prediction = %s  -> %s" % (PREDICTION, "EQUAL" if tree == PREDICTION else "DIFFERENT"))
    if tree != PREDICTION:
        d = [x for x in git("diff", "--name-only", PREDICTION, tree).split() if x]
        print("REFUSE: the landed tree is not the tree that was gated; %d path(s) differ: %s"
              % (len(d), ", ".join(d[:10])))
        return 1
    if not ok_parents(parents, MAIN_BEFORE):
        return 1
    if not check(landed_map, main_map, branch_map, unit_paths, main_only):
        return 1
    print("PROVEN: landed tree == the pre-merge merge-tree prediction, all %d branch blobs and all %d main blobs "
          "survive the squash." % (len(unit_paths), len(main_only)))
    return 0


def ok_parents(parents, expected):
    if parents[1:] != [expected]:
        print("REFUSE: the squash does not sit on the measured main head")
        return False
    print("parent check: the squash's only parent is main %s" % expected[:9])
    return True


if __name__ == "__main__":
    raise SystemExit(main())
