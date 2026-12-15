"""SC-30 — attribute every row the merged head adds over the SC-29 landing.

The PR body's "after" column (510 rows / 301 blind) was snapshotted mid-work, before this unit's own fix-log prose and
evidence scripts were committed. The census re-run on the trees reads 516 / 307. This pass measures the parent
`a58908a58` and the merged head `1920170cf` with the committed checker, prints the per-file row counts for both, and
names the ranges that exist only on the head, so each extra row is attributed to a file and can be explained rather
than absorbed into a stale total.

Usage: py -3 sc30-attribution.py <worktree-root>
"""
import collections
import importlib.util
import os
import subprocess
import sys
import tarfile
import tempfile

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1])
CHECKER = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
PAGES_REL = os.path.join("docs", "reference", "help", "engineering-v26", "pages.txt")
SIDES = ("a58908a58", "1920170cf")
QUOTED = ["src/construction_pm/http/scenario_routes.py", "src/construction_pm/scenario_merge.py",
          "src/construction_pm/scenario_diff.py", "apps/web/src/scenario-api.ts",
          "apps/web/src/scenario-merge-dialog.ts", "apps/web/src/scenario-api.test.ts",
          "apps/web/src/scenario-difference-report.test.ts", "apps/web/e2e/projects-scenario-e2e.mjs",
          "apps/web/e2e/projects-scenario-menu-state-e2e.mjs", "tests/test_scenario_merge.py",
          "tests/test_scenario_diff.py", "tests/test_scenario_http_routes.py", "tests/test_scenario_service.py"]
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")


def git(*args):
    p = subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True)
    if p.returncode != 0:
        raise SystemExit("git %s -> %s" % (" ".join(args), p.stderr.decode("utf-8", "replace")[:300]))
    return p.stdout


def census(root):
    name = "cks30a"
    spec = importlib.util.spec_from_file_location(name, CHECKER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    corpus = mod.Corpus(os.path.join(root, PAGES_REL))
    files, rows, skipped = mod.scan(corpus, root, "v3")
    out = collections.defaultdict(collections.Counter)
    for r in rows:
        out[r["rel"]][r["kind"]] += 1
    return dict(out), rows


tmp = tempfile.mkdtemp(prefix="sc30-attr-")
tree = {}
for sha in SIDES:
    d = os.path.join(tmp, sha)
    os.makedirs(d, exist_ok=True)
    tar = os.path.join(tmp, sha + ".tar")
    git("archive", "--format=tar", "-o", tar, sha)
    with tarfile.open(tar) as tf:
        tf.extractall(d, filter="data")
    tree[sha] = census(d)

for sha in SIDES:
    per, rows = tree[sha]
    c = collections.Counter(r["kind"] for r in rows)
    print("%s rows %d files %d %s blind %d" % (sha, len(rows), len(per), dict(sorted(c.items())),
          sum(c[k] for k in BLIND)))

base_per, head_per = tree[SIDES[0]][0], tree[SIDES[1]][0]
print("\nfile                                   parent rows  head rows  parent blind  head blind")
for rel in sorted(set(base_per) | set(head_per)):
    b, h = base_per.get(rel, collections.Counter()), head_per.get(rel, collections.Counter())
    bt = sum(b[k] for k in BLIND)
    ht = sum(h[k] for k in BLIND)
    if sum(b.values()) != sum(h.values()) or bt != ht:
        star = "  <- quoted by this unit" if rel in QUOTED else ""
        print("%-38s %5d %9d %10d %9d%s" % (rel, sum(b.values()), sum(h.values()), bt, ht, star))

# Every head range that has no counterpart on the parent, by file.
def keys(per_file_map, root_sha):
    out = set()
    for rel, c in per_file_map.items():
        out.add(rel)
    return out


for rel in sorted(set(head_per) - set(base_per)):
    print("NEW FILE on head:", rel, dict(head_per[rel]))
print("\nquoted files: head blind %d | parent blind %d" % (
    sum(sum(head_per[r][k] for k in BLIND) for r in QUOTED if r in head_per),
    sum(sum(base_per[r][k] for k in BLIND) for r in QUOTED if r in base_per)))
print("unquoted files: head blind %d | parent blind %d" % (
    sum(sum(c[k] for k in BLIND) for r, c in head_per.items() if r not in QUOTED),
    sum(sum(c[k] for k in BLIND) for r, c in base_per.items() if r not in QUOTED)))
