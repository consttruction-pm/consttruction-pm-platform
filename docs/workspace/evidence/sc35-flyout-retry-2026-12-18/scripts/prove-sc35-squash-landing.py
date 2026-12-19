"""Prove what the squash of #2551 actually landed, and refuse to certify a tree that differs by one blob.

The merge is a squash, so this branch's commits are not ancestors of main and every ancestry check reads false for a
landing that did happen. Three measurements are honest here, and this instrument runs all three:

1. Prediction. `git merge-tree --write-tree <parent> <branch>` states what an ordinary merge of these two trees
   produces. Equality with the squash's own tree means the landing carried no hand-edit and resolved nothing by hand.
2. The landed path set. `diff --name-only <parent> <squash>` must equal the branch's delta over its merge base with
   <parent>, so nothing outside this unit rode in and no unit path was dropped on the way — and for every shared name,
   main's presence must match the branch tip's, because a file main kept while the branch deleted it shares its name
   across both deltas and a name-only comparison would call that a match.
3. Per-path blob identity. For each path in that delta, main's blob must equal the branch's blob at the gated tip.
   A path-list match with rewritten bytes is not a landing; it is a different deliverable with the same filename.

A proof that has only ever printed PASS is unproven, so three negative controls ship with it. Controls are built as
unreachable synthetic commits through a temporary index (`read-tree` + `update-index` + `write-tree` + `commit-tree`),
so this process never checks anything out, never moves HEAD, and never writes a ref: a lane queueing in the same
checkout cannot be disturbed by the act of proving.

  A mismatch  - an earlier first-parent tip of the branch: check 1 must refuse.
  B rewritten - the gated tip with one unit file's bytes changed: check 3 must refuse.
  C dropped   - the gated tip with one landed unit path removed: check 2 must refuse.

Usage:
  py -3 -X utf8 -B prove-sc35-squash-landing.py --root <checkout> --squash <sha> --parent <sha> --branch <sha>
                                               [--unit <evidence folder>] [--control-mismatch] [--control-rewritten]
                                               [--control-dropped]

Exit 0 only when the real triple passes (and, if requested, every control was convicted by its own named reason).
The unit folder is the only path prefix this instrument assumes, and --unit now names it: SC-36 certifies its own
landing through this same instrument rather than by a copy of it, which would be a second file free to drift.
Every count it prints comes from git.
"""
import argparse
import os
import subprocess
import sys
import tempfile

UNIT = "docs/workspace/evidence/sc35-flyout-retry-2026-12-18"
PY = sys.executable


def unit_tag():
    """`sc36-copy-baselines-dialog-2026-12-19` -> `SC36`, so the verdict line names the unit being certified
    rather than the unit that first wrote the instrument. With the default --unit this prints SC35, which is the
    string SC-35's own landing record quotes."""
    return UNIT.rsplit("/", 1)[-1].split("-")[0].upper()


def git(root, *args, **kw):
    env = dict(os.environ)
    env.update(kw.pop("env", {}))
    p = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    if p.returncode != 0:
        raise SystemExit("ABORT git %s failed: %s" % (" ".join(args), (p.stderr or p.stdout).strip()[:240]))
    return (p.stdout or "").strip()


def blob_of(root, rev, path):
    p = subprocess.run(["git", "-C", root, "rev-parse", "--revs-only", "%s:%s" % (rev, path)],
                       capture_output=True, text=True)
    return (p.stdout or "").strip() or "<absent>"


def delta(root, base, tip):
    """Paths whose blob differs between two trees, mapped to (base blob, tip blob)."""
    rows = {}
    for path in [x for x in git(root, "diff", "--name-only", base, tip).splitlines() if x.strip()]:
        rows[path] = (blob_of(root, base, path), blob_of(root, tip, path))
    return rows


def synthetic_commit(root, base_rev, path, mode="100644", blob=None, delete=False):
    """A commit whose tree equals base_rev's tree with one path swapped or removed. No checkout, no ref, no HEAD move."""
    fd, idx = None, None
    try:
        import tempfile
        fd, idx = tempfile.mkstemp(prefix="sc35-idx-")
        os.close(fd)
        fd = None
        env = {"GIT_INDEX_FILE": idx}
        git(root, "read-tree", base_rev, env=env)
        if delete:
            git(root, "update-index", "--force-remove", "--", path, env=env)
        else:
            git(root, "update-index", "--add", "--cacheinfo", "%s,%s,%s" % (mode, blob, path), env=env)
        tree = git(root, "write-tree", env=env)
        commit = git(root, "-c", "user.name=sc35-landing-control", "-c", "user.email=control@invalid.local",
                     "commit-tree", tree, "-p", base_rev, "-m", "control: synthetic state, never reachable", env=env)
        return commit, tree
    finally:
        if fd is not None:
            os.close(fd)
        if idx and os.path.exists(idx):
            os.remove(idx)


def prove(root, squash, parent, branch, tag):
    """The three checks. Returns (rc, reasons) so a control run is judged by its reason, not only its exit code."""
    reasons = []
    base = git(root, "merge-base", parent, branch)
    predicted = git(root, "merge-tree", "--write-tree", parent, branch).splitlines()[0]
    actual = git(root, "rev-parse", "%s^{tree}" % squash)
    branch_delta = delta(root, base, branch)
    landed = delta(root, parent, squash)

    print("== %s: squash %s over parent %s, branch %s, merge base %s"
          % (tag, squash[:9], parent[:9], branch[:9], base[:9]))
    print("  1. merge-tree prediction %s vs squash tree %s -> equal %s"
          % (predicted[:12], actual[:12], predicted == actual))
    if predicted != actual:
        reasons.append("the squash tree is not what merging %s and %s predicts" % (parent[:9], branch[:9]))

    missing = sorted(set(branch_delta) - set(landed))
    extra = sorted(set(landed) - set(branch_delta))
    print("  2. landed %d paths vs branch delta %d -> landed-not-branch %d, branch-not-landed %d"
          % (len(landed), len(branch_delta), len(extra), len(missing)))
    for p in extra[:6]:
        print("     EXTRA %s" % p)
    for p in missing[:6]:
        print("     MISSING %s" % p)
    if missing:
        reasons.append("%d branch path(s) never arrived on main" % len(missing))
    if extra:
        reasons.append("%d path(s) arrived on main that this branch never touched" % len(extra))

    rewritten = sorted(p for p, (_, tb) in branch_delta.items() if p in landed and landed[p][1] != tb)
    print("  3. paths whose blob on main differs from the branch's blob: %d%s"
          % (len(rewritten), "" if not rewritten else " -> " + ", ".join(rewritten[:6])))
    if rewritten:
        reasons.append("%d path(s) landed with different bytes than the gated branch carried" % len(rewritten))

    # Names alone are not a path-set match: a file main kept and the branch deleted shares its name across both
    # deltas. Presence per path is the second half of check 2, and it is what a planted deletion tests.
    misplaced = sorted(p for p in set(landed) & set(branch_delta)
                       if (landed[p][1] == "<absent>") != (branch_delta[p][1] == "<absent>"))
    print("  2b. paths present on one side only, though the name is in both deltas: %d%s"
          % (len(misplaced), "" if not misplaced else " -> " + ", ".join(misplaced[:6])))
    if misplaced:
        reasons.append("%d path(s) differ in presence between main and the branch tip, so the landing kept or lost a "
                       "file this branch does not have" % len(misplaced))

    outside = sorted(p for p in landed if not p.startswith(UNIT))
    # The first version of this line printed "all N are the unit's own" whenever a path was outside the unit
    # folder, which is the opposite of what it had just counted. It states the partition instead.
    print("  landed %d path(s): %d under %s, %d outside it"
          % (len(landed), len(landed) - len(outside), UNIT, len(outside)))
    for p in outside[:8]:
        print("     outside %s" % p)
    if not reasons:
        print("VERDICT: %s LANDING PROOF PASS (%s)" % (unit_tag(), tag))
    else:
        print("VERDICT: %s LANDING PROOF REFUSES (%s)" % (unit_tag(), tag))
        for w in reasons:
            print("  because %s" % w)
    return (1 if reasons else 0), reasons


def run_controls(root, a, landed):
    """Each control must be convicted by the specific check that should catch it. Returns a list of failures."""
    failures = []
    if a.control_mismatch:
        tips = git(root, "rev-list", "--first-parent", a.branch).splitlines()
        pick = None
        for c in tips[1:]:
            if git(root, "merge-tree", "--write-tree", a.parent, c).splitlines()[0] != landed:
                pick = c
                break
        print("\n== control A (check 1): an earlier first-parent tip %s cannot predict this squash tree"
              % (pick or "-"))
        if not pick:
            failures.append("no earlier tip of the branch was found to test check 1 against")
        else:
            crc, creas = prove(root, a.squash, a.parent, pick, "mismatch")
            if crc == 0:
                failures.append("check 1 accepted a branch tip that is not what landed")
            elif not any("merge-tree" in x or "predicts" in x for x in creas):
                failures.append("check 1 refused for a reason other than the tree mismatch it was planted to catch")
            else:
                print("control A convicted by check 1: %s" % "; ".join(creas))
    present = sorted(p for p in landed if "<absent>" not in landed[p])
    # Targets come from the landing's own path set. Restricting them to the unit folder would make the controls
    # vacuous on a landing that carried no unit path (verified against SC-34's squash, which carried three, none
    # under this folder): a control with no target must be reported as a failed control, never as a passed one.
    unit_paths = [p for p in present if p.startswith(UNIT)] or present
    if a.control_rewritten:
        print("\n== control B (check 3): the gated tip with one unit file's bytes changed, unreachable commit")
        if not unit_paths:
            failures.append("no landed unit path with a present blob to rewrite")
        else:
            target = unit_paths[len(unit_paths) // 2]
            payload = ("Planted mismatch: this blob exists only in the synthetic control, never in the worktree.\n"
                       .encode("utf-8"))
            p = subprocess.run(["git", "-C", root, "hash-object", "-w", "--stdin"], input=payload,
                               capture_output=True)
            if p.returncode != 0:
                failures.append("could not hash the planted blob: %s" % p.stderr.decode("utf-8", "replace")[:120])
            else:
                new_blob = p.stdout.decode().strip()
                commit, tree = synthetic_commit(root, a.branch, target, blob=new_blob)
                print("  planted in %s -> %s (commit %s, tree %s)"
                      % (target, new_blob[:9], commit[:9], tree[:9]))
                crc, creas = prove(root, a.squash, a.parent, commit, "rewritten")
                if crc == 0:
                    failures.append("check 3 accepted a branch whose bytes differ from what landed")
                elif not any("bytes" in x for x in creas):
                    failures.append("check 3 refused, but not for the byte difference it was planted to catch")
                else:
                    print("control B convicted by check 3: %s" % "; ".join(creas))
    if a.control_dropped:
        print("\n== control C (check 2): the gated tip with one landed unit path removed, unreachable commit")
        if not unit_paths:
            failures.append("no landed unit path to drop for check 2")
        else:
            target = unit_paths[0]
            commit, tree = synthetic_commit(root, a.branch, target, delete=True)
            print("  dropped %s from %s (commit %s, tree %s)"
                  % (target, a.branch[:9], commit[:9], tree[:9]))
            crc, creas = prove(root, a.squash, a.parent, commit, "dropped")
            if crc == 0:
                failures.append("check 2 accepted a branch that never carried a landed path")
            elif not any(k in x for k in ("never arrived", "never touched", "differ in presence") for x in creas):
                failures.append("check 2 refused, but not for the path-set difference it was planted to catch")
            else:
                print("control C convicted by check 2: %s" % "; ".join(creas))
    return failures


def main():
    global UNIT
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--squash", required=True)
    ap.add_argument("--parent", required=True)
    ap.add_argument("--branch", required=True)
    ap.add_argument("--unit", default=UNIT, help="the evidence folder that owns this landing; anything landed outside "
                                                "it is reported. The instrument is unit-agnostic in its measurements, "
                                                "so a second unit proves its landing here instead of copying this file.")
    ap.add_argument("--control-mismatch", action="store_true")
    ap.add_argument("--control-rewritten", action="store_true")
    ap.add_argument("--control-dropped", action="store_true")
    a = ap.parse_args()
    UNIT = a.unit.strip("/")
    root = os.path.abspath(a.root)
    flags = "".join(" --control-%s" % n for n in ("mismatch", "rewritten", "dropped") if getattr(a, "control_" + n))
    print("%s squash-landing proof, read from the repository at %s" % (UNIT.rsplit("/", 1)[-1], root))
    print("Ran: %s -X utf8 -B %s --root %s --squash %s --parent %s --branch %s --unit %s%s"
          % (PY, os.path.abspath(__file__), root, a.squash, a.parent, a.branch, UNIT, flags))
    before = git(root, "rev-parse", "HEAD")
    rc, _ = prove(root, a.squash, a.parent, a.branch, "real")
    landed_tree = git(root, "rev-parse", "%s^{tree}" % a.squash)
    landed = delta(root, a.parent, a.squash)
    if a.control_mismatch or a.control_rewritten or a.control_dropped:
        failures = run_controls(root, a, landed)
        print("\n== controls")
        if failures:
            for f in failures:
                print("CONTROL FAILED: %s" % f)
            return 1
        print("VERDICT: CONTROLS HOLD (each planted state was convicted by the check that should catch it)")
    after = git(root, "rev-parse", "HEAD")
    print("\nHEAD before %s == after %s: %s (the proof moves no refs and checks nothing out)"
          % (before[:9], after[:9], before == after))
    st = git(root, "status", "--porcelain")
    rows = [x for x in st.splitlines() if x.strip()]
    tracked = [x for x in rows if not x.startswith("??")]
    print("worktree after the run: %d tracked modification(s), %d untracked line(s)%s"
          % (len(tracked), len(rows) - len(tracked),
             "" if not tracked else " -> " + "; ".join(tracked[:4])))
    if tracked:
        print("CONTROL FAILED: the proof changed tracked files, so it is not read-only")
        return 1
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
