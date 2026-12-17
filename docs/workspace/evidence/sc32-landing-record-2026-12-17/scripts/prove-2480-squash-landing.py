"""Prove that #2480 landed on main as exactly the tree the gate measured - no more, no less.

A squash merge destroys the lineage, so the usual "is the gated head an ancestor of main" question cannot be answered
after the fact: it reads false even when the landing is perfect. What can be answered, and what this instrument answers
from git rather than from prose, is tree equality:

1. the squash commit's tree equals `merge-tree`'s prediction for (main-before-merge x the PR head);
2. the path set main gained equals the path set the PR head had against that same main - compared as sets, symmetrically;
3. every blob in the landed tree is the blob the gated tip has (a full-tree comparison, not a diffstat).

Each of those is checked against a planted wrong base as well: the pre-carry main `10936dc0b`, whose delta against the
tip is 202 paths rather than 131. If a comparison cannot see THAT difference, its "zero differences" is vacuous.

Run: py -X utf8 prove-2480-squash-landing.py
"""
import pathlib
import re
import subprocess
import sys

WT = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq\wt-2480")
REPO = "consttruction-pm/consttruction-pm-platform"
PR = "2480"
PRE_MERGE_MAIN = "c4d97fd1d"
WRONG_BASE = "10936dc0b"          # the tip the branch last carried before the docs-only carry
WITNESSED = "4b20a2f0a"           # the head the seven legs actually measured
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(newline="\n")


def git(*a):
    r = subprocess.run(["git", "-C", str(WT)] + list(a), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(a), (r.stderr or "").strip()[:200]))
    return r.stdout.strip()


def gh(*a):
    r = subprocess.run(["gh"] + list(a), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout.strip() if r.returncode == 0 else ""


squash = gh("pr", "view", PR, "--repo", REPO, "--json", "mergeCommit", "--jq", ".mergeCommit.oid")
state = gh("pr", "view", PR, "--repo", REPO, "--json", "state", "--jq", ".state")
if not re.fullmatch(r"[0-9a-f]{40}", squash or ""):
    print("ABORT no squash commit id from GitHub, so there is nothing to prove")
    sys.exit(1)
git("cat-file", "-e", squash + "^{commit}")
main_now = git("rev-parse", "origin/main")
tip = git("rev-parse", "refs/remotes/origin/line2/sc32-manual-deletion-record-list-2026-12-15")

print("#2480 landing proof: the squash tree against the gated tip")
print("state %s | squash %s | origin/main %s | branch tip %s" % (state, squash[:9], main_now[:9], tip[:9]))

problems = []
if state != "MERGED":
    problems.append("the PR is %s, not merged" % state)
if main_now != squash:
    problems.append("origin/main is %s, not the squash commit %s" % (main_now[:9], squash[:9]))

tree_landed = git("rev-parse", squash + "^{tree}")
pred = git("merge-tree", "--write-tree", PRE_MERGE_MAIN, tip).split("\n")[0]
print("  landed tree %s | merge-tree prediction %s | equal: %s" % (tree_landed[:12], pred[:12], tree_landed == pred))
if tree_landed != pred:
    problems.append("the squash tree is not the merge-tree prediction")

gained = sorted(git("diff", "--name-only", "%s..%s" % (PRE_MERGE_MAIN, squash)).split("\n"))
planned = sorted(git("diff", "--name-only", "%s..%s" % (PRE_MERGE_MAIN, tip)).split("\n"))
sym = set(gained) ^ set(planned)
print("  main gained %d paths | the gated tip had %d against the same main | symmetric difference %d %s"
      % (len(gained), len(planned), len(sym), sorted(sym)[:4]))
if sym:
    problems.append("the landed path set is not the set the gate measured")

blob_diff = git("diff", "--name-only", squash, tip)
print("  blob differences between the landed tree and the gated tip: %d" % (len(blob_diff.split("\n")) if blob_diff else 0))
if blob_diff:
    problems.append("a blob changed between the gated tip and main")

outside = [p for p in gained if not p.startswith("docs/")]
print("  of the landed paths, %d lie outside `docs/`: %s" % (len(outside), outside[:4]))

# Negative control, two halves. (a) The same path-set comparison against a base the branch does not carry: it must
# differ, or "the sets match" is vacuous. (b) The same prediction against the *witnessed* head rather than the published
# tip: the evidence commit and the docs carry sit above it, so its predicted tree must not equal the landed tree.
wrong = sorted(git("diff", "--name-only", "%s..%s" % (WRONG_BASE, tip)).split("\n"))
wrong_sym = set(gained) ^ set(wrong)
wrong_pred = git("merge-tree", "--write-tree", PRE_MERGE_MAIN, WITNESSED).split("\n")[0]
print("  control a, stale base %s: paths %d, symmetric difference %d" % (WRONG_BASE, len(wrong), len(wrong_sym)))
print("  control b, prediction over the witnessed head %s: %s, equals landed tree: %s"
      % (WITNESSED, wrong_pred[:12], wrong_pred == tree_landed))
if not wrong_sym:
    problems.append("the stale-base path set did not differ, so the set comparison proves nothing")
if wrong_pred == tree_landed:
    problems.append("the prediction over the witnessed head equals the landed tree, so the tree comparison proves nothing")

print("\nfailures: %d %s" % (len(problems), problems if problems else ""))
print("VERDICT: %s" % ("2480 SQUASH LANDING PROVEN" if not problems else "2480 SQUASH LANDING NOT PROVEN"))
sys.exit(1 if problems else 0)
