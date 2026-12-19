"""Carry current main into SC-37's branch and prove the carry is a carry, not an edit.

Why an instrument for a merge: a squash merge of this PR replays the branch diff onto a main that has already
moved, so the tree that ships is main plus this unit. That combined tree has to be provably *nothing else* - the
merge must introduce exactly main's own paths, rewrite no path this unit owns, and invent no third text anywhere.
A merge commit that quietly resolved a conflict by hand would pass `git log` and fail that claim.

The proof is four questions, all answered from git rather than from the merge's own output:

  1. `origin/main` is an ancestor of the merge, and the merge has the two expected parents.
  2. The paths the merge introduced (merge vs its first parent) equal main's paths (base vs its second parent)
     exactly - nothing of main's lost, nothing invented.
  3. No path was changed on both sides, so there was no conflict to resolve and no hand-work in the tree.
  4. The merge's tree equals the `git merge-tree` prediction for its own parents, and every path in the union of
     both diffs is byte-identical in the merge to the side that changed it.

`--verify` re-derives all of it from an existing merge commit, which is what the record quotes; a plain run does
the merge and then the same verification, so the statements come after the bytes.

  py -3 -X utf8 -B mk-sc37-carry.py --root <sc37 worktree> [--verify <merge-sha>] [--push]
"""
import argparse
import pathlib
import subprocess
import sys

REF = "origin/main"


def sh(*args, cwd):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=str(cwd))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def lines(*args, cwd):
    return [l for l in sh(*args, cwd=cwd)[1].splitlines() if l.strip()]


def paths(a, b, cwd):
    return set(lines("git", "diff", "--name-only", "%s..%s" % (a, b), cwd=cwd))


def blob(rev, path, cwd):
    return sh("git", "rev-parse", "%s:%s" % (rev, path), cwd=cwd)[1].strip()


def verify(root, merge):
    """Return (ok, report lines). Every statement here is measured from the merge commit itself."""
    rep = []
    bad = []
    rc, parents = sh("git", "rev-list", "--parents", "-n", "1", merge, cwd=root)
    parents = parents.split()[1:]
    rep.append("merge commit ..................... %s" % merge)
    rep.append("parents .......................... %s" % " ".join(p[:9] for p in parents))
    if len(parents) != 2:
        return False, rep + ["FAIL the commit is not a merge (parents=%d)" % len(parents)]
    p1, p2 = parents
    # The ancestry question is answered by the exit code; `--is-ancestor` prints nothing either way, so a test on
    # the output text reads every merge as an ancestor. The first selftest run convicted that: a stale merge
    # released with the message "CARRY PROVEN".
    if sh("git", "merge-base", "--is-ancestor", REF, merge, cwd=root)[0] != 0:
        bad.append("%s is not an ancestor of the merge" % REF)
    base = sh("git", "merge-base", p1, p2, cwd=root)[1].strip()
    rep.append("merge-base of the two parents .... %s" % base[:9])
    rep.append("commits of %s above that base .... %s" % (REF, sh("git", "rev-list", "--count",
                                                                  "%s..%s" % (base, p2), cwd=root)[1].strip()))
    introduced = paths(base, p1, root)          # what the branch did since the base
    main_paths = paths(base, p2, root)          # what main did since the base
    came_in = paths(p1, merge, root)            # what the merge actually brought
    went_back = paths(p2, merge, root)          # main paths the merge rewrote
    rep.append("branch paths since the base ...... %d" % len(introduced))
    rep.append("main paths since the base ........ %d" % len(main_paths))
    rep.append("paths the merge introduced ....... %d" % len(came_in))
    overlap = sorted(introduced & main_paths)
    rep.append("paths changed on BOTH sides ...... %d%s" % (len(overlap), "" if not overlap else " -> " + ", ".join(overlap[:6])))
    if overlap:
        bad.append("%d path(s) changed on both sides, so something was resolved by hand" % len(overlap))
    missing = sorted(main_paths - came_in)
    extra = sorted(came_in - main_paths)
    if missing:
        bad.append("main paths lost by the merge: %s" % ", ".join(missing[:6]))
    if extra:
        bad.append("paths the merge invented: %s" % ", ".join(extra[:6]))
    rep.append("main paths lost .................. %d" % len(missing))
    rep.append("paths invented ................... %d" % len(extra))
    # The prediction is merge-tree over the same parents. With no overlap it must match byte for byte.
    rc, pred = sh("git", "merge-tree", "--write-tree", p1, p2, cwd=root)
    pred = pred.splitlines()[0].strip() if rc in (0, 1) else ""
    tree = sh("git", "rev-parse", "%s^{tree}" % merge, cwd=root)[1].strip()
    rep.append("git merge-tree prediction ........ %s (rc=%d)" % (pred[:9], rc))
    rep.append("the merge's tree ................. %s" % tree[:9])
    if not pred:
        bad.append("merge-tree printed no tree oid")
    elif pred != tree:
        bad.append("the merge's tree differs from the merge-tree prediction")
    if rc != 0:
        bad.append("merge-tree reports unmerged paths (rc=%d)" % rc)
    # Per-path blob identity: every path either side touched is exactly that side's blob in the merge.
    wrong = []
    for pth in sorted(came_in):
        if blob(merge, pth, root) != blob(p2, pth, root):
            wrong.append("merge != main for %s" % pth)
    for pth in sorted(introduced - main_paths):
        if blob(merge, pth, root) != blob(p1, pth, root):
            wrong.append("merge != branch for %s" % pth)
    rep.append("paths whose blob differs from the side that changed it ... %d" % len(wrong))
    for w in wrong[:6]:
        rep.append("   %s" % w)
        bad.append(w)
    # Product paths inside the branch's own scope, so the record can state what the carry did not touch.
    unit = sorted(pth for pth in introduced if not pth.startswith("docs/"))
    rep.append("this unit's non-docs paths ....... %d" % len(unit))
    rep.append("  of which the carry changed ..... %d" % len([p for p in unit if p in came_in]))
    if bad:
        return False, rep + [""] + ["FAIL %s" % b for b in bad] + ["VERDICT: SC37 CARRY RED (%d)" % len(bad)]
    return True, rep + ["VERDICT: SC37 CARRY PROVEN"]


def run_selftest(root, merge):
    """Judged against real commits, because a control typed over a fixture tests the fixture.

    Two of the states are the shape this instrument exists to refuse: a commit that is not a merge at all, and a
    genuine merge whose second parent is a main that the current `origin/main` has moved past. The third is a
    stale-remote state - verifying a commit that does not carry main - and the last is the merge itself, which has
    to release in the same run that convicts the others, or the convictions prove nothing.
    """
    states = [("the carry as it stands", merge, True)]
    for rev, want, why in [
        ("%s^1" % merge, False, "the branch tip before the carry is not a merge"),
        ("%s^2" % merge, False, "main's own commit carries no branch side"),
    ]:
        states.append(("%s (%s)" % (rev, why), sh("git", "rev-parse", rev, cwd=root)[1].strip(), want))
    older = [c for c in lines("git", "rev-list", "--merges", "HEAD", cwd=root) if c != merge]
    if older:
        states.append(("the branch's earlier merge, against the main of its day", older[0], False))
    bad = 0
    for name, sha, want in states:
        if not sha:
            print("BAD %s -> no such commit" % name)
            bad += 1
            continue
        ok, rep = verify(root, sha)
        if ok != want:
            bad += 1
            print("BAD %s -> released=%s (want %s) | %s" % (name, ok, want,
                  (rep[-1] if rep else "")[:70]))
        else:
            print("OK  %-58s released=%s | %s" % (name, ok, next((l[5:70] for l in rep if l.startswith("FAIL ")),
                  (rep[-1] if rep else "")[:70])))
    print("selftest: %d states judged, %d misjudged" % (len(states), bad))
    if bad:
        print("VERDICT: SC37 CARRY SELFTEST RED (%d misjudged)" % bad)
        return 1
    print("VERDICT: SC37 CARRY SELFTEST PASS")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--verify", help="verify an existing merge commit instead of making one")
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--selftest", action="store_true", help="judge real commits instead of writing anything")
    ap.add_argument("--branch", default="line2/sc37-menu-state-ci-boot-2026-12-19")
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    rc, _ = sh("git", "fetch", "origin", "main", cwd=root)
    if rc:
        print("ABORT git fetch origin main failed")
        return 1
    if a.selftest:
        if not a.verify:
            print("ABORT --selftest judges an existing merge; pass --verify")
            return 1
        return run_selftest(root, a.verify)
    dirty = [l for l in lines("git", "status", "--porcelain", cwd=root) if not l.startswith("??")]
    if dirty:
        print("ABORT tracked edits in the worktree, so a merge would mix them into the carry: %s"
              % ", ".join(d[3:40] for d in dirty[:4]))
        return 1
    merge = a.verify
    if not merge:
        tip = sh("git", "rev-parse", "HEAD", cwd=root)[1].strip()
        if sh("git", "merge-base", "--is-ancestor", REF, "HEAD", cwd=root)[0] == 0:
            print("%s is already inside HEAD (%s); nothing to carry - verify the merge with --verify"
                  % (REF, tip[:9]))
            return 0
        base = sh("git", "merge-base", "HEAD", REF, cwd=root)[1].strip()
        n_main = len(paths(base, REF, root))
        rc, out = sh("git", "merge", "--no-ff", "-m",
                     "Merge origin/main %s into sc37: %d of main's paths arrive under this unit, measured by "
                     "mk-sc37-carry.py against the merge-base %s." % (REF, n_main, base[:9]), REF,
                     cwd=root)
        print(out.strip()[-500:])
        if rc:
            print("ABORT git merge rc=%d - conflicts are a decision for the author, not this instrument" % rc)
            return 1
        merge = sh("git", "rev-parse", "HEAD", cwd=root)[1].strip()
    ok, rep = verify(root, merge)
    print("\n".join(rep))
    if not ok:
        return 1
    if a.push:
        rc, out = sh("git", "push", "origin", "%s:refs/heads/%s" % (merge, a.branch), cwd=root)
        after = sh("git", "rev-parse", "origin/%s" % a.branch, cwd=root)[1].strip()
        print("push rc=%d, origin/%s is now %s" % (rc, a.branch, after[:9]))
        if rc or after != merge:
            print("FAIL the push did not land the verified merge (%s)" % merge[:9])
            return 1
        print("VERDICT: SC37 CARRY PROVEN, PUSHED")
    else:
        print("VERDICT: SC37 CARRY PROVEN (not pushed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
