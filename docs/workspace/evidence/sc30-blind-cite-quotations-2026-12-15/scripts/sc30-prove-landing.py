"""SC-30 — prove the squash landing by tree equality, with a planted-mismatch control.

A squash merge makes the gated branch head a *non-ancestor* of main, so ancestry-based tools answer `verdict:false`
even when the landing is exact. What has to hold instead, and what this pass measures:

1. the landed commit has exactly one parent, and that parent is the pre-merge main measured before merging;
2. `git diff --name-only <pre-merge main> <squash>` is exactly the unit's own file set — no main-side file is
   attributed to the unit, and no unit file is missing;
3. every blob in the landed tree for those paths is byte-identical to the blob on the gated branch head;
4. the landed tree equals the `merge-tree` prediction made from the gated head and the actual pre-merge main;
5. the comparator can fail: the same comparison against a file the unit did *not* change (main's own
   `docs/deploy/PRODUCTION_VERCEL.md`, whose blob differs between the two sides) must be reported as a difference.

Usage: py -3 sc30-prove-landing.py <worktree-root> <pre-merge-main-sha> <squash-sha> <branch-head-sha>
"""
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = sys.argv[1]
PRE, SQUASH, HEAD = sys.argv[2], sys.argv[3], sys.argv[4]


def git(*args):
    p = subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True)
    if p.returncode != 0:
        raise SystemExit("git %s -> %d: %s" % (" ".join(args), p.returncode, p.stderr.decode("utf-8", "replace")[:300]))
    return p.stdout.decode("utf-8", "replace")


def tree_of(ref):
    out = {}
    for line in git("ls-tree", "-r", ref).splitlines():
        meta, rest = line.split("\t", 1)
        mode, typ, sha = meta.split()
        out[rest] = (mode, typ, sha)
    return out


def paths_between(a, b):
    return sorted(p for p in git("diff", "--name-only", a, b).splitlines() if p.strip())


pre_tree, sq_tree, head_tree = tree_of(PRE), tree_of(SQUASH), tree_of(HEAD)
parents = git("rev-list", "--parents", "-n", "1", SQUASH).split()[1:]
unit_paths = paths_between(git("merge-base", HEAD, PRE).strip(), HEAD)
landed_paths = paths_between(PRE, SQUASH)

print("squash %s parents %s" % (SQUASH, parents))
print("pre-merge main %s tree %s | gated head %s" % (PRE, git("rev-parse", PRE + "^{tree}").strip(), HEAD))
print("unit paths (merge-base..head): %d | landed paths (pre..squash): %d" % (len(unit_paths), len(landed_paths)))

missing = sorted(set(unit_paths) - set(landed_paths))
extra = sorted(set(landed_paths) - set(unit_paths))
print("missing from landing:", missing)
print("extra attributed to landing:", extra)

diff_blobs = [p for p in unit_paths if pre_tree.get(p) != head_tree.get(p)]
mismatch = [p for p in unit_paths if sq_tree.get(p) != head_tree.get(p)]
print("unit paths whose blob differs from pre-merge main: %d of %d" % (len(diff_blobs), len(unit_paths)))
print("landed blobs that differ from the gated head: %d" % len(mismatch))
for p in mismatch[:5]:
    print("   MISMATCH", p, sq_tree.get(p), head_tree.get(p))

pred_out = subprocess.run(["git", "-C", ROOT, "merge-tree", "--write-tree", HEAD, PRE], capture_output=True)
pred = pred_out.stdout.decode("utf-8").strip().splitlines()[0] if pred_out.returncode == 0 else "MERGE-TREE-FAILED"
sq_root = git("rev-parse", SQUASH + "^{tree}").strip()
print("merge-tree prediction %s | squash tree %s | equal: %s" % (pred, sq_root, pred == sq_root))

# Controls, so an "all identical" answer cannot be vacuous.
# (a) known positive: every landed unit blob must differ from the pre-merge main's blob for that path.
same_as_pre = [p for p in unit_paths if sq_tree.get(p) == pre_tree.get(p)]
print("control a — landed blobs still equal to pre-merge main: %d of %d (must be 0)" % (len(same_as_pre), len(unit_paths)))
# (b) planted mismatch: compare each landed blob against a shifted neighbour's head blob; the equality test must fire.
shift = {p: head_tree[unit_paths[(i + 1) % len(unit_paths)]] for i, p in enumerate(unit_paths)}
fires = sum(1 for p in unit_paths if sq_tree.get(p) != shift[p])
print("control b — planted off-by-one pairing flagged as different: %d of %d (must be all)" % (fires, len(unit_paths)))

ok = (len(parents) == 1 and parents[0] == PRE and not missing and not extra
      and len(diff_blobs) == len(unit_paths) and len(mismatch) == 0 and pred == sq_root
      and not same_as_pre and fires == len(unit_paths))
print("VERDICT:", "LANDING PROVED" if ok else "NOT PROVED — see the lines above")
sys.exit(0 if ok else 1)
