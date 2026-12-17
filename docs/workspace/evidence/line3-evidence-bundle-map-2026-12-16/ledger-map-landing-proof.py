"""Landing proof for PR #2495 (line 3, evidence-bundle traceability).

The claim being proved is not "main equals my branch tree" - main moved twice while this unit was
gated (f30c00432 -> de89f2420 -> eb71f9b38), so a squash merge necessarily lands a tree that is larger
than this branch's. The honest claim is narrower and stronger: **every byte this branch authored
arrives unchanged, and nothing else moves.** Five checks, plus a planted control that shows the
comparators can fail:

  1. landed tree == the merge-tree prediction taken immediately before the merge,
  2. the matrix blob on landed main == the blob the gate recorded (b1220a79a),
  3. all seventeen authored paths carry, on landed main, the same blob digests as at the branch head,
  4. main's own delta since the merge-base touches none of those seventeen paths, so the landing is
     independent of what the other lines merged,
  5. the diff main(before) -> landed is additive-only for the matrix: 64 insertions, 0 deletions.

control: comparing against the superseded matrix blob (44495558c, main's copy before this PR) must
report a mismatch. A proof that cannot fail is worth nothing, which is the lesson recorded in
`ledger-replay-note.txt` and applied again in `ledger-map-scope.py`.

Read-only apart from objects `merge-tree --write-tree` places in the local store; it moves no ref,
merges nothing, pushes nothing and comments nowhere. Run it with output redirected into the bundle.

  py -3 ledger-map-landing-proof.py --predict
  py -3 ledger-map-landing-proof.py --prove <sha-of-the-squash-commit-on-main>
  optional: --head <sha> to override the head the claims are made about

The head is read live from `gh pr view --json headRefOid`, never pinned in this file: recording a
transcript is itself a commit, so a pinned sha would describe a head that no longer exists.
"""
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    *[os.pardir] * 4))
NAME = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
REL = "docs/workspace/evidence/line3-evidence-bundle-map-2026-12-16"
MATRIX_BLOB = "b1220a79a56c0b56270fe391c75a35d36eb8a213"
SUPERSEDED_BLOB = "44495558c2264b5e6cabb742ae12352a7ae94d90"
EXPECT_MATRIX_DELTA = "64\t0"
EXPECT_PATHS = 17  # fifteen bundle files, this instrument, and the matrix
PR = "2495"


def sh(args, allow_fail=False, cwd=ROOT):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0 and not allow_fail:
        raise SystemExit("command failed: %s\n%s%s" % (" ".join(args), r.stdout, r.stderr))
    return (r.stdout or "").strip()


def tree_of(rev):
    return sh(["git", "rev-parse", rev + "^{tree}"], allow_fail=True)


def authored_paths(rev):
    """The paths this branch introduced or edited, taken from its own diff against the merge-base."""
    mb = sh(["git", "merge-base", "origin/main", rev])
    out = sh(["git", "diff", "--name-only", mb, rev, "--"]).splitlines()
    return mb, [p.strip() for p in out if p.strip()]


def blobs(rev, paths):
    return {p: sh(["git", "rev-parse", "%s:%s" % (rev, p)], allow_fail=True) for p in paths}


def numstat(rev_a, rev_b, path):
    """(insertions, deletions) for one path between two revs, as strings."""
    out = sh(["git", "diff", "--numstat", rev_a, rev_b, "--", path])
    if not out:
        return ("0", "0")
    f = out.split("\t")
    return (f[0], f[1].split()[0] if len(f) > 1 else "?")


def predict(explicit_head):
    head = explicit_head or sh(["gh", "pr", "view", PR, "--json", "headRefOid", "--jq", ".headRefOid"])
    how = "--head argument" if explicit_head else "PR #%s headRefOid" % PR
    base = sh(["git", "rev-parse", "origin/main"])
    mb, paths = authored_paths(head)
    merged = sh(["git", "merge-tree", "--write-tree", base, head]).splitlines()[0]
    print("branch_head=%s (from %s)" % (head, how))
    print("origin_main=%s tree=%s" % (base, tree_of("origin/main")))
    print("merge_base=%s (main is %d commit(s) ahead of the point this branch was cut)" % (
        mb, int(sh(["git", "rev-list", "--count", "%s..%s" % (mb, base)] or "0"))))
    print("authored_paths=%d" % len(paths))
    print("merge_tree_prediction=%s" % merged)
    print("branch_head_tree=%s" % tree_of(head))
    print("prediction_differs_from_head_tree=%s (expected: main carries other lines' work)"
          % (merged != tree_of(head)))
    blob = sh(["git", "rev-parse", head + ":" + NAME])
    print("branch_matrix_blob=%s expected=%s matches=%s" % (blob, MATRIX_BLOB, blob == MATRIX_BLOB))
    foreign = [p for p in sh(["git", "diff", "--name-only", mb, base, "--"]).splitlines()
               if p.strip() in paths]
    print("main_delta_touches_authored_paths=%s" % (foreign or "none"))
    num = numstat(mb, head, NAME)
    print("matrix_numstat_vs_merge_base=+%s -%s (expect +%s -0)" % (
        num[0], num[1], EXPECT_MATRIX_DELTA.split("\t")[0]))
    if blob != MATRIX_BLOB or foreign or len(paths) != EXPECT_PATHS:
        print("VERDICT=RED (refusing to predict a landing whose inputs are not the gated ones)")
        return 1
    print("VERDICT=PREDICTED")
    return 0


def prove(landed_sha, explicit_head):
    head = explicit_head or sh(["gh", "pr", "view", PR, "--json", "headRefOid", "--jq", ".headRefOid"])
    how = "--head argument" if explicit_head else "PR #%s headRefOid" % PR
    mb, paths = authored_paths(head)
    parent = landed_sha + "~1"
    pred = sh(["git", "merge-tree", "--write-tree", parent, head]).splitlines()[0]
    landed = tree_of(landed_sha)
    print("landed_commit=%s parent=%s parent_tree=%s" % (landed_sha, parent, tree_of(parent)))
    print("branch_head=%s (from %s) tree=%s authored_paths=%d" % (head, how, tree_of(head), len(paths)))
    print("claim1_landed_equals_prediction=%s (predicted=%s)" % (landed == pred, pred))
    blob = sh(["git", "rev-parse", landed_sha + ":" + NAME])
    print("claim2_matrix_blob=%s expected=%s matches=%s" % (blob, MATRIX_BLOB, blob == MATRIX_BLOB))
    hb, lb = blobs(head, paths), blobs(landed_sha, paths)
    same = [p for p in paths if hb[p] == lb[p]]
    diff = [p for p in paths if hb[p] != lb[p]]
    print("claim3_per_file_blob_identity=%d of %d (mismatched=%s)" % (
        len(same), len(paths), diff or "none"))
    foreign = [p for p in sh(["git", "diff", "--name-only", mb, parent, "--"]).splitlines()
               if p.strip() in paths]
    print("claim4_main_delta_before_merge_touches_none_of_them=%s (their files: %s)" % (
        not foreign, foreign or "none"))
    num = numstat(parent, landed_sha, NAME)
    additive = num[0] == EXPECT_MATRIX_DELTA.split("\t")[0] and num[1] == "0"
    print("claim5_matrix_delta_on_landing=+%s -%s additive_only=%s" % (num[0], num[1], additive))
    print("control_superseded_blob_would_fail=%s (comparing to %s gives matches=%s)" % (
        blob != SUPERSEDED_BLOB, SUPERSEDED_BLOB, blob == SUPERSEDED_BLOB))
    print("control_parent_tree_differs=%s" % (tree_of(parent) != landed))
    ok = (landed == pred and blob == MATRIX_BLOB and len(same) == len(paths) == EXPECT_PATHS
          and not foreign and not diff and blob != SUPERSEDED_BLOB and tree_of(parent) != landed
          and additive)
    print("VERDICT=" + ("GREEN" if ok else "RED"))
    return 0 if ok else 1


def main():
    argv = sys.argv[1:]
    head = None
    if "--head" in argv:
        i = argv.index("--head")
        if i + 1 >= len(argv):
            raise SystemExit("--head needs a sha")
        head = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    mode = argv[0] if argv else "--predict"
    if mode == "--predict":
        return predict(head)
    if mode == "--prove":
        if len(argv) < 2:
            raise SystemExit("--prove needs the sha of the commit that landed on main")
        return prove(argv[1], head)
    raise SystemExit("unknown mode %r (use --predict or --prove <sha> [--head <sha>])" % mode)


if __name__ == "__main__":
    raise SystemExit(main())
