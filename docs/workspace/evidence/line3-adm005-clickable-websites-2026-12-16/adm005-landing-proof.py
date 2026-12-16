"""Prove the ADM-005 squash landing by tree equality, with a control that can fail.

A squash makes the gated head a non-ancestor of main, so "is it merged?" reads false even when every byte
landed. What actually has to hold is four separate statements, printed here as one record:

  1. the landed tree equals the tree the gated head had, and equals the merge-tree prediction made before
     the merge (main had not moved, so all three must be one object);
  2. the landed diff names exactly the unit's files and nothing else;
  3. every one of those paths has the same blob in the landed commit as in the gated head;
  4. the same per-file test reports MISMATCH for a path the unit changed when it is compared against the
     pre-merge main - so statement 3 is a measurement, not a tautology.
"""

from __future__ import annotations

import subprocess
import sys

PRE = "2491fb788"          # pre-merge main, still the base of the branch
GATED = "88e6d1fa8"        # the head the gates measured
LANDED = "317c83c79"       # origin/main after the squash of PR #2489
PREDICTED_TREE = "33cfeb0b8d9ab3a46c4418de9c4464d5cfa92cad"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout.decode("utf-8").strip()


failures = 0

gated_tree = git("rev-parse", f"{GATED}^{{tree}}")
landed_tree = git("rev-parse", f"{LANDED}^{{tree}}")
print(f"trees gated={gated_tree} landed={landed_tree} predicted={PREDICTED_TREE}")
for label, ok in (
    ("gated_tree==predicted", gated_tree == PREDICTED_TREE),
    ("landed_tree==gated_tree", landed_tree == gated_tree),
):
    failures += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'} {label}")

landed_files = [line for line in git("diff", "--name-only", PRE, LANDED).split("\n") if line]
branch_files = [line for line in git("diff", "--name-only", PRE, GATED).split("\n") if line]
same_set = sorted(landed_files) == sorted(branch_files)
print(f"{'PASS' if same_set else 'FAIL'} landed_diff_names==branch_diff_names count={len(landed_files)}")
if not same_set:
    print(f"  only_in_landed={sorted(set(landed_files) - set(branch_files))}")
    print(f"  only_in_branch={sorted(set(branch_files) - set(landed_files))}")
failures += 0 if same_set else 1

mismatches = []
for path in sorted(landed_files):
    a = git("rev-parse", f"{GATED}:{path}")
    b = git("rev-parse", f"{LANDED}:{path}")
    if a != b:
        mismatches.append((path, a[:9], b[:9]))
print(f"per_file_blob_identity paths={len(landed_files)} mismatches={len(mismatches)}")
for path, a, b in mismatches:
    print(f"FAIL blob {path} gated={a} landed={b}")
failures += len(mismatches)

# Control: the same equality test, run against the pre-merge main for a path the unit did change.
control_target = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
before_blob = git("rev-parse", f"{PRE}:{control_target}")
after_blob = git("rev-parse", f"{LANDED}:{control_target}")
control_fired = before_blob != after_blob
print(f"{'PASS' if control_fired else 'FAIL'} control:pre_merge_blob_differs_for {control_target} "
      f"before={before_blob[:9]} after={after_blob[:9]}")
failures += 0 if control_fired else 1

# Control 2: an untouched path must compare identical, or the test is only sensitive to noise.
corpus = "docs/reference/help/engineering-v26/pages.txt"
c1 = git("rev-parse", f"{PRE}:{corpus}")
c2 = git("rev-parse", f"{LANDED}:{corpus}")
untouched = c1 == c2
print(f"{'PASS' if untouched else 'FAIL'} control:corpus_blob_untouched {corpus} {c1[:9]}")
failures += 0 if untouched else 1

ancestor = subprocess.run(
    ["git", "merge-base", "--is-ancestor", LANDED, "origin/main"], capture_output=True
).returncode == 0
print(f"{'PASS' if ancestor else 'FAIL'} landed_commit_is_ancestor_of_origin/main")
failures += 0 if ancestor else 1
print(f"main_tip={git('rev-parse', '--short', 'origin/main')} merge_subject={git('log', '-1', '--format=%s', LANDED)[:70]}")
print(f"landing_proof failures={failures}")
sys.exit(1 if failures else 0)
