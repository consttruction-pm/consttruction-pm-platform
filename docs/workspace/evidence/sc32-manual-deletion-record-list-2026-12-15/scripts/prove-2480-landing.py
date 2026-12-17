"""SC-32 (#2480) — prove, before the merge, that landing this branch on *current* main changes nothing the gates ran.

main moved again after #2480 carried it: ADM-005 #2489 and its landing record #2490 landed on top of the tip the branch
last carried. Rather than re-run the heavy legs on a combined tree that differs from the gated one only by content main
has already landed and gated, this instrument proves the stronger statement: in the tree a squash merge would produce,
every path on either side keeps the blob its own side has. That is per-file identity, not a diff that happens to be
empty of conflicts.

It runs read-only against `git merge-tree --write-tree`, so it can be re-armed the moment main or the branch moves.
The comparator is validated against a planted mismatch: corrupting one expected blob must convict exactly one path,
otherwise "all identical" is the vacuous pass it can easily be.
"""
import pathlib
import subprocess
import sys

# The parked record is staged as committed evidence, and the staging tool refuses any source carrying carriage returns.
# On Windows a redirected print() emits CRLF, so LF is pinned here rather than repaired afterwards by hand.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(newline="\n")

ROOT = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
BRANCH = "origin/line2/sc32-manual-deletion-record-list-2026-12-15"
MAIN = "origin/main"


def git(*args):
    r = subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), r.stderr.strip()[:200]))
    return r.stdout.strip()


def blob_of(tree, path):
    out = git("ls-tree", tree, "--", path)
    return out.split()[2] if out else None


def side_paths(base, rev):
    return [x for x in git("diff", "--name-only", "%s..%s" % (base, rev)).split("\n") if x]


def compare(pred, base, rev, label, corrupt=None):
    """Every path `rev` changed relative to `base` must keep its blob in `pred`."""
    paths = side_paths(base, rev)
    mismatches = []
    for i, path in enumerate(paths):
        want = blob_of(rev, path)
        expect = corrupt.get(path, want) if corrupt and path in corrupt else want
        got = blob_of(pred, path)
        if got != expect:
            mismatches.append((path, (expect or "")[:10], (got or "")[:10]))
    print("  %-14s paths %3d | blob mismatches %d %s" % (label, len(paths), len(mismatches),
                                                          mismatches[:4] if mismatches else ""))
    return paths, mismatches


base = git("merge-base", BRANCH, MAIN)
print("#2480 landing proof against the main it would merge into")
print("branch %s | main %s | merge-base %s" % (git("rev-parse", "--short", BRANCH), git("rev-parse", "--short", MAIN),
                                               base[:9]))
out = git("merge-tree", "--write-tree", "--name-only", BRANCH, MAIN)
lines = [x for x in out.split("\n") if x.strip()]
pred = lines[0]
conflicts = lines[1:]
print("predicted merge tree %s | conflicted paths %d %s" % (pred[:12], len(conflicts), conflicts[:5]))

branch_paths, m_branch = compare(pred, base, BRANCH, "branch side")
main_paths, m_main = compare(pred, base, MAIN, "main side")
both = set(branch_paths) & set(main_paths)
print("  paths changed on both sides: %d %s" % (len(both), sorted(both)[:6]))

# The tree a squash produces must also be the tree merge-tree predicts, or the statement above describes nothing.
print("  main-side files touching this unit's vocabulary: %d"
      % len([p for p in main_paths if "scenario" in p.lower() or "e2e" in p.lower()]))

control = compare(pred, base, BRANCH, "planted mismatch",
                  corrupt={branch_paths[0]: "0" * 40} if branch_paths else None) if branch_paths else (None, None)
control_hit = bool(control and control[1])
print("  control convicted the planted blob: %s (over %d paths)" % (control_hit, len(control[0]) if control[0] else 0))
if not control_hit:
    print("VERDICT: LANDING PROOF INCONCLUSIVE (the comparator cannot see a planted mismatch)")
    sys.exit(1)

failures = []
if conflicts:
    failures.append("merge-tree reports conflicts: %s" % conflicts)
if m_branch:
    failures.append("the carry would rewrite a branch path: %s" % m_branch)
if m_main:
    failures.append("the carry would rewrite a main path: %s" % m_main)
if both:
    failures.append("both sides changed the same path (additive? check by hand): %s" % sorted(both))
print("\nfailures: %d %s" % (len(failures), failures if failures else ""))
print("VERDICT: %s" % ("2480 LANDING PROOF PASS" if not failures else "2480 LANDING PROOF FAIL"))
sys.exit(1 if failures else 0)
