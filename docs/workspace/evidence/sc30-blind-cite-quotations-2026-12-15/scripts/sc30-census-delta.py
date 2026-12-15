"""SC-30 — where do the extra rows on the merged head come from?

The pinned table in the PR body was measured on `dd10167dc` (510 rows, 301 blind). The census re-run on the merged head
`1920170cf` reads 516 rows, 307 blind. This pass dumps both trees' `(file, cited range) -> kind` maps side by side and
prints the rows that only the merged head has, so the difference is attributed rather than hand-waved.

Usage: py -3 sc30-census-delta.py <worktree-root>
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
BASE, HEADC = "dd10167dc", "1920170cf"


def census(root):
    spec = importlib.util.spec_from_file_location("cks30d", CHECKER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cks30d"] = mod
    spec.loader.exec_module(mod)
    corpus = mod.Corpus(os.path.join(root, PAGES_REL))
    files, rows, skipped = mod.scan(corpus, root, "v3")
    c = collections.Counter(r["kind"] for r in rows)
    print("%s: rows %d files %d %s | blind %d" % (root_label[root], len(rows), len(files), dict(c),
          sum(v for k, v in c.items() if k in ("NO-QUOTE", "NOT-IN-CORPUS"))))
    out = collections.defaultdict(collections.Counter)
    for r in rows:
        out[(r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"]))][r["kind"]] += 1
    return out


def git(*args):
    p = subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True)
    if p.returncode != 0:
        raise SystemExit("git %s -> %s" % (" ".join(args), p.stderr.decode("utf-8", "replace")[:300]))
    return p.stdout


root_label = {}
tmp = tempfile.mkdtemp(prefix="sc30-delta-")
maps = {}
for sha in (BASE, HEADC):
    if sha == HEADC:
        r = ROOT
    else:
        r = os.path.join(tmp, sha)
        os.makedirs(r, exist_ok=True)
        tar = os.path.join(tmp, sha + ".tar")
        git("archive", "--format=tar", "-o", tar, sha)
        with tarfile.open(tar) as tf:
            tf.extractall(r, filter="data")
    root_label[r] = sha
    maps[r] = census(r)

a_root, b_root = [k for k in maps if root_label[k] == BASE][0], [k for k in maps if root_label[k] == HEADC][0]
a, b = maps[a_root], maps[b_root]
only_head = sorted(set(b) - set(a))
only_base = sorted(set(a) - set(b))
print("ranges only on the merged head: %d | only on %s: %d" % (len(only_head), BASE, len(only_base)))
per_file = collections.Counter(k[0] for k in only_head)
for f, n in per_file.most_common():
    print("   +%d in %s" % (n, f))
for k in only_head[:20]:
    print("  NEW", k[0], "p.%s-%s" % (k[1], k[2]), dict(b[k]))
for k in only_base[:20]:
    print("  GONE", k[0], "p.%s-%s" % (k[1], k[2]), dict(a[k]))
# Rows whose kind multiset changed for a range present in both trees.
changed = [k for k in set(a) & set(b) if a[k] != b[k]]
print("ranges present in both but with different kinds: %d" % len(changed))
for k in changed[:15]:
    print("  CHG", k[0], "p.%s-%s" % (k[1], k[2]), dict(a[k]), "->", dict(b[k]))
