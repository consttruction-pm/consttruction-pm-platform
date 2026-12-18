"""Prove what the squash of #2487 actually landed, and refuse to call a tree that differs by one blob a landing.

Why this instrument exists: the merge was a squash, so the branch's commits are not ancestors of main and ancestry
checks read false for a landing that did happen. The only honest proof is tree equality, measured three ways:

1. Prediction. `git merge-tree --write-tree <parent> <branch>` says what an ordinary merge of these two trees would
   produce. If the squash tree equals that oid, the merge carried no hand-edits and no conflict was resolved wrongly.
2. Per-file blob identity. For every path the branch changed since the merge base, main's blob must equal the branch's
   blob. A set-equal path list with a rewritten file is not a landing.
3. The landed path set. `diff --name-only <parent> <squash>` must be the branch's own delta, so nothing outside the unit
   rode in with it and no unit path was silently dropped.

A proof that has only ever printed PASS is unproven, so the record also carries a positive control: the same three
checks run against `2de121c44`, an earlier tip of this branch that main cannot possibly match. It must refuse, and it
must name why. A control that cannot fail proves nothing.

Usage: python prove-2487-landing.py --root <checkout> --squash <sha> --parent <sha> --branch <sha> [--unit <path prefix>]
Exit 0 only when all three checks hold for the real pair; the control run is expected to exit 1.
"""
import argparse
import os
import subprocess
import sys

PY = sys.executable


def git(root, *args):
    p = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise SystemExit("ABORT git %s failed: %s" % (" ".join(args), (p.stderr or p.stdout).strip()[:200]))
    return (p.stdout or "").strip()


def blob_of(root, rev, path):
    p = subprocess.run(["git", "-C", root, "rev-parse", "--revs-only", "%s:%s" % (rev, path)],
                       capture_output=True, text=True)
    return (p.stdout or "").strip() or "<absent>"


def delta(root, base, tip):
    """Paths whose blob differs between two trees, mapped base-blob -> tip-blob (and '<absent>' for adds/deletes)."""
    out = git(root, "diff", "--name-only", base, tip)
    rows = {}
    for path in [x for x in out.splitlines() if x.strip()]:
        rows[path] = (blob_of(root, base, path), blob_of(root, tip, path))
    return rows


def prove(root, squash, parent, branch, unit):
    base = git(root, "merge-base", parent, branch)
    print("== inputs")
    print("  squash %s | its parent %s | branch tip %s | their merge base %s"
          % (squash[:9], parent[:9], branch[:9], base[:9]))
    predicted = git(root, "merge-tree", "--write-tree", parent, branch).splitlines()[0]
    actual = git(root, "rev-parse", "%s^{tree}" % squash)
    print("== 1. the squash tree against what an ordinary merge would have produced")
    print("  merge-tree prediction %s | squash tree %s | equal %s" % (predicted[:12], actual[:12], predicted == actual))
    branch_delta = delta(root, base, branch)
    landed = delta(root, parent, squash)
    outside_unit = sorted(p for p in branch_delta if not p.startswith(unit))
    product = [p for p in outside_unit if not p.startswith((".github/", "tests/", "scripts/"))]
    print("== 2. the branch delta")
    print("  paths the branch changed: %d | inside the unit folder %d | outside %d | of those, product (non-test, non-tool) %d"
          % (len(branch_delta), len(branch_delta) - len(outside_unit), len(outside_unit), len(product)))
    for p in sorted(product):
        print("    product %s" % p)
    problems = []
    if predicted != actual:
        problems.append("the squash tree is not what merging these two trees predicts")
    missing = sorted(set(branch_delta) - set(landed))
    extra = sorted(set(landed) - set(branch_delta))
    print("== 3. path sets")
    print("  landed %d | branch delta %d | landed but not in the branch delta %d | in the branch delta but not landed %d"
          % (len(landed), len(branch_delta), len(extra), len(missing)))
    for p in extra[:10]:
        print("    EXTRA %s" % p)
    for p in missing[:10]:
        print("    MISSING %s" % p)
    if missing:
        problems.append("%d branch path(s) never arrived on main" % len(missing))
    if extra:
        problems.append("%d path(s) arrived on main that this branch never touched" % len(extra))
    rewritten = []
    for p, (_, tip_blob) in sorted(branch_delta.items()):
        if p in landed and landed[p][1] != tip_blob:
            rewritten.append(p)
    print("  paths whose blob on main differs from the branch's blob: %d%s"
          % (len(rewritten), "" if not rewritten else " -> " + ", ".join(rewritten[:8])))
    if rewritten:
        problems.append("%d path(s) landed with different bytes than the gated branch carried" % len(rewritten))
    print("VERDICT: %s" % ("2487 LANDING PROOF PASS" if not problems else "2487 LANDING PROOF REFUSES"))
    for w in problems:
        print("  because %s" % w)
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--squash", required=True)
    ap.add_argument("--parent", required=True)
    ap.add_argument("--branch", required=True)
    ap.add_argument("--unit", default="docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16")
    ap.add_argument("--control", help="a known-wrong branch tip that must refuse, printed as a control section")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    print("SC-33 squash-landing proof, read from the repository at %s" % root)
    print("Ran: %s -X utf8 %s --root %s --squash %s --parent %s --branch %s --control %s"
          % (PY, os.path.abspath(__file__), root, a.squash, a.parent, a.branch, a.control or "-"))
    rc = prove(root, a.squash, a.parent, a.branch, a.unit)
    if a.control:
        print("")
        print("== control: the same three checks against %s, which main cannot match" % a.control[:9])
        crc = prove(root, a.squash, a.parent, a.control, a.unit)
        if crc == 0:
            print("CONTROL FAILED: the instrument accepted a tip that is not what landed, so its PASS means nothing")
            return 1
        print("control convicted, as it must be")
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
