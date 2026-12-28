"""Prove ADM-004q's squash landing the way #2850 proved ADM-004p's and #2832/#2838 proved ADM-004o's.

This is `docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/prove_landing.py` carried to this
unit's directory with the three things it pins to itself replaced - branch ref, PR number, pin path - and its
judging legs left alone. Nothing from that landing's figures is retyped here: the five pre-merge numbers come
from `--pin` run against this branch, and the run refuses rather than reusing a stale pin file.

The claim under test is not "the PR merged" but: the tree GitHub wrote on main is the tree this branch was
gated on, combined with main's tip - no third thing. Four legs, from tree scans (never per-file
`git rev-parse`, which is minutes over a tree this size):

  1. every blob this branch owns (`merge-base..branch-head`, the pinned delta) and main did not also change is
     present on landed main with the branch's own bytes;
  2. every blob main owned at the moment of landing and this branch did not also change is present with main's
     bytes, so the squash did not quietly revert another line;
  3. the landed tree equals the `merge-tree` prediction taken *before* the merge, and the landing sits on the
     main head the prediction was made against (plus the branch head, if the landing carried it as a merge);
  4. every path BOTH sides changed over the merge base lands as the prediction's blob for that path, since neither
     side's own blob is a true expectation for a merged file.

Earlier versions of this instrument carried the five pre-merge figures as constants pasted from
`D:/Temp/landing_constants.py`. That made the proof one commit stale by construction: re-pinning the file is
itself a commit, which moves the branch head the constants describe, so what landed with the unit's own
booking was a proof written for a head that had already been superseded (there, `1e14f35bd` / `ed41d42c1` -
heads that branch no longer ended on). The figures are now measured into a pin file outside the repo, so the
committed instrument cannot disagree with the landing it judges, and a stale pin refuses instead of passing:

    py -3 -u prove_landing.py --pin      (before the merge: writes D:/Temp/adm004q-landing-pin.json)
    gh pr merge 2882 --squash --match-head-commit <the pinned head sha> ...
    py -3 -u prove_landing.py            (after the merge: reads that pin, exits 0 = proven)
    py -3 -u prove_landing.py --selftest (only the two planted convictions)

Leg 2 is not assumed to be degenerate. When the branch has already carried main's tip, the main-side delta
is empty and an instrument that has nothing to compare reports success for free; that case is printed as
what it is measured to be, and when it is empty the leg falls back to judging every path in main's whole
tree, while `--selftest` plants its second falsification against a path main owns outside the branch delta.
Exit: 0 = landed tree proven (or selftest passed); 1 = a conviction, a mismatch or a stale pin fired.

Repaired on the landing it was copied from (#2850, squash `322631bf6`). The first version refused a correct landing: it
tested `merge-base --is-ancestor <pinned branch head> origin/main` before anything else, which is a premise about a
*merge* landing, while `ok_parents` beneath it is a premise about a *squash* - so the two together refuse every
landing this repository actually does. The form is now measured and printed, not assumed: a branch head that is an
ancestor is a merge and must sit on main-before and that head, a branch head that is not is a squash and must sit on
main-before alone. What is judged is unchanged and is the only thing that was ever sufficient - the landed tree equals
the pre-merge `merge-tree` prediction, every blob the branch owns survives with the branch's bytes, and every blob
main owns survives with main's bytes.

The same run then convicted the second half of the instrument. `docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md` is
changed by this branch and by main's `b2b8b11b6` over the same merge base, so the landed blob matches *neither* side
- correctly, because a three-way merge of two appended entries has to hold both - and legs 1 and 2 refused a landing
whose tree was byte-for-byte the gated prediction. A path both sides own over the merge base is now separated out:
legs 1 and 2 skip it, and a fourth leg judges it against the prediction's own blob, which is the only claim that can
be true for a merged file. The refusal was therefore an instrument bug about expectations, not about the tree; the
tree leg (`landed tree == prediction`) had already passed before any of it ran.

For #2882 the same shape is expected and is measured rather than assumed: `--pin` prints the main-side delta and the
paths both sides changed over the merge base, which is where this unit's three ledgers (the decision register, the
acceptance matrix, the suite-status TSV) collide with whatever landed on main since `998a6efe1`. The joint set is
judged by leg 4 against the prediction's blob, so a booking merge that dropped another unit's ledger rows or this
unit's would be convicted as a mismatch, and the printed census is the record of what the landing actually combined.
"""
import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = r"D:/CUBI/Documents/GitHub/cubi-line1-pub001"
BRANCH = "origin/enterprise/adm-004q-code-edit-and-colour"
PR = "2882"
PIN = pathlib.Path(r"D:/Temp/adm004q-landing-pin.json")
KEYS = ("head", "main_before", "merge_base", "prediction", "branch_paths", "main_paths", "pinned_at")


def git(*a):
    p = subprocess.run(["git", *a], cwd=REPO, capture_output=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise SystemExit("REFUSE: git %s exit %d: %s" % (" ".join(a), p.returncode, (p.stderr or "")[-300:]))
    return (p.stdout or "").replace("\r\n", "\n").strip()


def tree_map(rev):
    out = git("ls-tree", "-r", rev)
    m = {}
    for line in out.split("\n"):
        if not line:
            continue
        meta, path = line.split("\t", 1)
        mode, kind, sha = meta.split()
        if kind == "blob":
            m[path] = sha
    return m


def changed_paths(base, tip):
    return [p for p in git("diff", "--name-only", "%s..%s" % (base, tip)).split("\n") if p]


def full_sha(rev):
    out = git("rev-parse", rev)
    if len(out) != 40:
        raise SystemExit("REFUSE: %s does not resolve to a full sha (%r)" % (rev, out))
    return out


def is_ancestor(older, newer):
    """`merge-base --is-ancestor` answers by exit code, so it needs a call that does not treat 1 as a crash."""
    return subprocess.run(["git", "merge-base", "--is-ancestor", older, newer],
                          cwd=REPO, capture_output=True).returncode == 0


def take_pin():
    """Measure the five pre-merge figures. Refuse anything ambiguous rather than pinning a guess."""
    head = full_sha(BRANCH)
    main = full_sha("origin/main")
    base = full_sha(git("merge-base", head, main))
    merged = git("merge-tree", "--write-tree", main, head)
    lines = [l for l in merged.split("\n") if l]
    if len(lines) != 1:
        print("REFUSE: merge-tree over origin/main and the branch head is not conflict-free: %d line(s): %s"
              % (len(lines), " | ".join(lines[1:6])))
        return 1
    pred = lines[0]
    branch_delta = changed_paths(base, head)
    main_delta = changed_paths(base, main)
    if not branch_delta:
        print("REFUSE: the branch owns no paths over the merge base, so there is nothing to prove")
        return 1
    pin = {"head": head, "main_before": main, "merge_base": base, "prediction": pred,
           "branch_paths": len(branch_delta), "main_paths": len(main_delta),
           "pinned_at": git("log", "-1", "--format=%cI", head)}
    PIN.write_text(json.dumps(pin, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print("pinned to %s: main %s | merge base %s | prediction %s | branch delta %d paths | main delta %d path(s)%s"
          % (PR, main[:9], base[:9], pred[:9], len(branch_delta), len(main_delta),
             "" if main_delta else " (the branch already carries main's tip: leg 2 will judge main's whole tree)"))
    print("local HEAD == the pinned branch head: %s" % (full_sha("HEAD") == head))
    print("pin written: %s" % PIN)
    return 0


def read_pin():
    if not PIN.is_file():
        print("REFUSE: no pin file at %s; run --pin before the merge" % PIN)
        return None
    pin = json.loads(PIN.read_text(encoding="utf-8"))
    missing = [k for k in KEYS if k not in pin]
    if missing:
        print("REFUSE: the pin file is missing %s" % missing)
        return None
    for k in ("head", "main_before", "merge_base"):
        if len(pin[k]) != 40:
            print("REFUSE: pin %s is not a full sha (%r)" % (k, pin[k]))
            return None
        git("cat-file", "-e", "%s^{commit}" % pin[k])
    if len(pin["prediction"]) != 40:
        print("REFUSE: pin prediction is not a full sha (%r)" % pin["prediction"])
        return None
    git("cat-file", "-e", "%s^{tree}" % pin["prediction"])
    return pin


def check(landed_map, main_map, branch_map, unit_paths, main_only):
    bad_branch = [p for p in unit_paths if landed_map.get(p) != branch_map.get(p)]
    bad_main = [p for p in main_only if landed_map.get(p) != main_map.get(p)]
    print("branch-owned paths checked: %d, blob mismatches vs the branch: %d" % (len(unit_paths), len(bad_branch)))
    for p in bad_branch[:10]:
        print("  BRANCH BLOB LOST %s landed=%s branch=%s" % (p, landed_map.get(p), branch_map.get(p)))
    print("main-owned paths checked: %d, blob mismatches vs main: %d" % (len(main_only), len(bad_main)))
    for p in bad_main[:10]:
        print("  MAIN BLOB LOST %s landed=%s main=%s" % (p, landed_map.get(p), main_map.get(p)))
    return not (bad_branch or bad_main)


def plant_paths(branch_map, main_map, delta):
    """One path the branch changed (for plant 1) and one main owns outside the branch delta (for plant 2)."""
    p1 = next((p for p in delta if p.startswith("src/") and p.endswith(".py")), None)
    p1 = p1 or next((p for p in delta if p.endswith(".py")), None) or (delta[0] if delta else None)
    p2 = next((p for p in main_map if p not in set(delta) and p.endswith(".py")), None)
    return p1, p2


def selftest(pin):
    """Both planted falsifications must be convicted; an instrument that agrees with everything is blind."""
    head, main_before = pin["head"], pin["main_before"]
    branch_map = tree_map(head)
    main_map = tree_map(main_before)
    p1, p2 = plant_paths(branch_map, main_map, changed_paths(pin["merge_base"], head))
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


def ok_parents(parents, expected):
    if parents[1:] != [expected]:
        print("REFUSE: the squash does not sit on the measured main head (parents %s)" % parents[1:])
        return False
    print("parent check: the squash's only parent is main %s" % expected[:9])
    return True


def main():
    if "--pin" in sys.argv:
        return take_pin()
    pin = read_pin()
    if not pin:
        return 1
    if "--selftest" in sys.argv:
        return selftest(pin)
    landed = full_sha("origin/main")
    if landed == pin["main_before"]:
        print("REFUSE: origin/main is still the head the pin was taken against, so nothing has landed yet")
        return 1
    head, main_before, base, pred = pin["head"], pin["main_before"], pin["merge_base"], pin["prediction"]
    carried = is_ancestor(head, landed)
    parents = git("rev-list", "--parents", "-n", "1", landed).split()
    print("landing form measured: %s (%d parent(s): %s)"
          % ("the landed main carries the pinned branch head, so this landed as a merge or a rebase" if carried
             else "the pinned branch head is not an ancestor of main, so this landed as a squash of its own content",
             len(parents) - 1, [p[:9] for p in parents[1:]]))
    main_map = tree_map(main_before)
    branch_map = tree_map(head)
    landed_map = tree_map(landed)
    unit_paths = changed_paths(base, head)
    if len(unit_paths) != pin["branch_paths"]:
        print("REFUSE: the branch delta reads %d paths, the pin says %d" % (len(unit_paths), pin["branch_paths"]))
        return 1
    main_delta = changed_paths(base, main_before)
    if len(main_delta) != pin["main_paths"]:
        print("REFUSE: main's delta reads %d paths, the pin says %d" % (len(main_delta), pin["main_paths"]))
        return 1
    print("pinned head      = %s (booked %s, %d paths over merge base %s)" % (head[:9], PR, len(unit_paths), base[:9]))
    print("main before      = %s" % main_before[:9])
    print("landed main      = %s" % landed)
    print("main delta at landing: %d path(s)%s" % (len(main_delta),
          " (the branch carried main's tip, so leg 2 judges main's whole tree: %d paths)" % len(main_map)
          if not main_delta else ""))
    print("parents of the landing: %s (a squash expects just %s)" % (parents[1:], main_before[:9]))
    tree = full_sha("%s^{tree}" % landed)
    print("landed tree      = %s" % tree)
    print("pre-merge prediction = %s  -> %s" % (pred[:9], "EQUAL" if tree == pred else "DIFFERENT"))
    if tree != pred:
        d = [x for x in git("diff", "--name-only", pred, tree).split("\n") if x]
        print("REFUSE: the landed tree is not the tree that was gated; %d path(s) differ: %s"
              % (len(d), ", ".join(d[:10])))
        return 1
    if carried:
        if parents[1:] != [main_before, head]:
            print("REFUSE: the landed merge does not sit on the measured main head and the pinned branch head (%s)"
                  % [p[:9] for p in parents[1:]])
            return 1
        print("parent check: the merge sits on main %s and the branch head %s" % (main_before[:9], head[:9]))
    elif not ok_parents(parents, main_before):
        return 1
    both = sorted(set(unit_paths) & set(main_delta))
    if both:
        print("paths BOTH sides changed over the merge base: %d - %s" % (len(both), ", ".join(both)))
        print("  for these the branch blob and main's blob are both wrong expectations; the pre-merge prediction is "
              "the authority, so leg 1 and leg 2 skip them and leg 4 judges them against `%s`" % pred[:9])
    pred_map = tree_map(pred)
    bad_merge = [p for p in both if landed_map.get(p) != pred_map.get(p)]
    for p in bad_merge[:10]:
        print("  MERGE LOST %s landed=%s predicted=%s" % (p, landed_map.get(p), pred_map.get(p)))
    if bad_merge:
        print("REFUSE: %d jointly-edited path(s) did not land as the prediction said" % len(bad_merge))
        return 1
    if not check(landed_map, main_map, branch_map, [p for p in unit_paths if p not in both],
                 [p for p in (main_delta or sorted(main_map)) if p not in both]):
        return 1
    print("PROVEN: landed tree == the pre-merge merge-tree prediction; all %d branch-only blobs and %d main-only "
          "blobs survive the squash, and the %d jointly-edited path(s) land exactly as predicted%s."
          % (len(unit_paths) - len(both), len(main_delta) or len(main_map), len(both),
             "" if both else " (none here)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
