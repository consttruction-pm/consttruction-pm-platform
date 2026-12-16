"""Prove the landing of the ADM-005 record PR #2490 by tree equality, with controls that can fail.

Same four statements as the unit's proof, against a smaller diff:

  1. the landed tree equals the tree of the measured head `a21943ead` and the pre-merge merge-tree prediction
     (main had not moved, so all three are one object);
  2. the landed diff names exactly the record's files;
  3. each named path carries the same blob on the measured head and on main;
  4. the test can see a difference: the matrix blob moves against pre-merge main, and the Help corpus blob
     does not move at all.
"""

from __future__ import annotations

import subprocess
import sys

PRE = "317c83c79"          # main before #2490
GATED = "a21943ead"        # the head whose checks and matrix record were measured
LANDED = "586d860c7"       # origin/main after the squash of PR #2490
PREDICTED_TREE = "4fa2c1ef046de6de85b2d0318dab2a25580cef0d"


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
for path in landed_files:
    print(f"  path {path}")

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

# Control: a path the record did change must compare different against the pre-merge main.
control_target = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
before_blob = git("rev-parse", f"{PRE}:{control_target}")
after_blob = git("rev-parse", f"{LANDED}:{control_target}")
control_fired = before_blob != after_blob
print(f"{'PASS' if control_fired else 'FAIL'} control:pre_merge_blob_differs_for {control_target} "
      f"before={before_blob[:9]} after={after_blob[:9]}")
failures += 0 if control_fired else 1

# Control 2: a path outside the unit must still be byte-identical, or the test only measures drift.
corpus = "docs/reference/help/engineering-v26/pages.txt"
c1 = git("rev-parse", f"{PRE}:{corpus}")
c2 = git("rev-parse", f"{LANDED}:{corpus}")
untouched = c1 == c2
print(f"{'PASS' if untouched else 'FAIL'} control:corpus_blob_untouched {corpus} {c1[:9]}")
failures += 0 if untouched else 1

# The unit's own implementation blob must survive the record PR unchanged.
impl = "apps/web/src/workspace-website-launch.ts"
i1 = git("rev-parse", f"{PRE}:{impl}")
i2 = git("rev-parse", f"{LANDED}:{impl}")
impl_ok = i1 == i2
print(f"{'PASS' if impl_ok else 'FAIL'} control:leg3_module_untouched {impl} {i1[:9]}")
failures += 0 if impl_ok else 1

in_main = subprocess.run(["git", "merge-base", "--is-ancestor", LANDED, "origin/main"], capture_output=True).returncode == 0
print(f"{'PASS' if in_main else 'FAIL'} landed_commit_is_ancestor_of_origin/main")
failures += 0 if in_main else 1
non_ancestor = subprocess.run(["git", "merge-base", "--is-ancestor", GATED, "origin/main"], capture_output=True).returncode != 0
print(f"{'PASS' if non_ancestor else 'FAIL'} control:measured_head_is_non_ancestor (why this file exists)")
failures += 0 if non_ancestor else 1

print(f"main_tip={git('rev-parse', '--short', 'origin/main')} merge_subject={git('log', '-1', '--format=%s', LANDED)[:70]}")
print(f"landing2_proof failures={failures}")
sys.exit(1 if failures else 0)
