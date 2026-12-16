"""Landing proof for PR #2492 (line 3, ledger reconcile): the squash merge must land
exactly the tree this branch already carries.

Run before the merge with --predict, and after it with --prove <merge-sha>. Only
read-only git is used, plus `merge-tree --write-tree`, which writes objects into the
local object store and moves no ref. Nothing here touches GitHub.

  py -3 ledger-landing-proof.py --predict
  py -3 ledger-landing-proof.py --prove  <sha-of-the-squash-commit-on-main>

Why the claim is this simple: the branch was levelled with main first
(`git merge-base --is-ancestor origin/main HEAD` is true), so for a squash merge
merge-tree(main, head) must equal head's own tree. Three things must therefore hold
on the landed commit, and a planted control must distinguish them from a vacuous
pass:

  1. landed tree == the prediction recorded by --predict
  2. landed tree == the branch head tree (no drift between the witnessed head and main)
  3. the ledger file in main is the blob the PR gate recorded
  control: main's tree immediately before the merge must NOT equal the landed tree
"""
import subprocess
import sys

NAME = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
LEDGER_BLOB = "44495558c2264b5e6cabb742ae12352a7ae94d90"
BRANCH_HEAD = "ee921483a8824be208914e8023df8ce7efb24312"
PRED_FILE = "ledger-landing-prediction.txt"


def sh(args, allow_fail=False):
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 and not allow_fail:
        raise SystemExit("command failed: %s\n%s%s" % (" ".join(args), r.stdout, r.stderr))
    return (r.stdout or "").strip()


def head_tree_of(rev):
    return sh(["git", "rev-parse", rev + "^{tree}"])


def level_with_main(rev):
    r = subprocess.run(["git", "merge-base", "--is-ancestor", "origin/main", rev],
                       capture_output=True, text=True)
    return r.returncode == 0


def predict():
    base = sh(["git", "rev-parse", "origin/main"])
    level = level_with_main(BRANCH_HEAD)
    merged = sh(["git", "merge-tree", "--write-tree", base, BRANCH_HEAD]).splitlines()[0]
    own = head_tree_of(BRANCH_HEAD)
    blob = sh(["git", "rev-parse", BRANCH_HEAD + ":" + NAME])
    print("branch_head=%s" % BRANCH_HEAD)
    print("origin_main=%s tree=%s" % (base, head_tree_of("origin/main")))
    print("level_with_main=%s (origin/main is an ancestor of the branch head)" % level)
    print("merge_tree_prediction=%s" % merged)
    print("branch_head_tree=%s" % own)
    print("prediction_equals_head_tree=%s" % (merged == own))
    print("branch_ledger_blob=%s expected=%s matches=%s" % (blob, LEDGER_BLOB, blob == LEDGER_BLOB))
    if merged != own or blob != LEDGER_BLOB:
        print("VERDICT=RED (refusing to predict a tree this branch does not carry)")
        return 1
    print("VERDICT=PREDICTED")
    return 0


def prove(merged_sha):
    pred = sh(["git", "merge-tree", "--write-tree", merged_sha + "~1", BRANCH_HEAD]).splitlines()[0]
    landed = head_tree_of(merged_sha)
    blob = sh(["git", "rev-parse", merged_sha + ":" + NAME])
    pre = head_tree_of(merged_sha + "~1")
    print("merge_commit=%s parent=%s" % (merged_sha, merged_sha + "~1"))
    print("landed_tree=%s" % landed)
    print("predicted_tree=%s" % pred)
    print("branch_head_tree=%s" % head_tree_of(BRANCH_HEAD))
    print("claim1_landed_equals_prediction=%s" % (landed == pred))
    print("claim2_landed_equals_branch_head_tree=%s" % (landed == head_tree_of(BRANCH_HEAD)))
    print("claim3_ledger_blob=%s expected=%s matches=%s" % (blob, LEDGER_BLOB, blob == LEDGER_BLOB))
    print("control_parent_tree_differs=%s (parent=%s)" % (pre != landed, pre))
    ok = landed == pred == head_tree_of(BRANCH_HEAD) and blob == LEDGER_BLOB and pre != landed
    print("VERDICT=" + ("GREEN" if ok else "RED"))
    return 0 if ok else 1


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--predict"
    if mode == "--predict":
        return predict()
    if mode == "--prove":
        if len(sys.argv) < 3:
            raise SystemExit("--prove needs the sha of the commit that landed on main")
        return prove(sys.argv[2])
    raise SystemExit("unknown mode %r (use --predict or --prove <sha>)" % mode)


if __name__ == "__main__":
    raise SystemExit(main())
