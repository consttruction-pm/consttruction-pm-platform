"""SC-33 — the same census, run over any tree: the unit's own baseline and its working copy.

Run as:  python -B census-on.py <checker-root> <target-root> [label]

`sc30-tree-census.py` is pinned to one root, and this unit needs the *difference*: rows 527 / blind 307 is a pin from
`890cea69b`, but main has moved twice since, so quoting it against this tree would compare two different files. The
baseline is therefore re-measured here from an export of this branch's own HEAD, and the working copy from the worktree,
through the one committed checker and the one reader. Nothing is recomputed by hand.
"""
import collections
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
CHECKER_ROOT = os.path.abspath(sys.argv[1])
TARGET = os.path.abspath(sys.argv[2])
LABEL = sys.argv[3] if len(sys.argv) > 3 else os.path.basename(TARGET)
CHECKER = os.path.join(CHECKER_ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13",
                       "enumerate-cites3.py")
spec = importlib.util.spec_from_file_location("cks33c", CHECKER)
mod = importlib.util.module_from_spec(spec)
sys.modules["cks33c"] = mod
spec.loader.exec_module(mod)

corpus = mod.Corpus(os.path.join(TARGET, "docs", "reference", "help", "engineering-v26", "pages.txt"))
files, rows, skipped = mod.scan(corpus, TARGET, "v3")
c = collections.Counter(r["kind"] for r in rows)
blind = sum(v for k, v in c.items() if k in ("NO-QUOTE", "NOT-IN-CORPUS"))
print("%s: rows %d files %d skipped %d %s blind %d" % (LABEL, len(rows), len(files), skipped,
                                                       dict(sorted(c.items())), blind))
fl = [r for r in rows if r["rel"] == "docs/audit/fix-log-scenario.md"]
fc = collections.Counter(r["kind"] for r in fl)
print("%s fix-log: rows %d blind %d %s" % (LABEL, len(fl), sum(v for k, v in fc.items()
                                                               if k in ("NO-QUOTE", "NOT-IN-CORPUS")),
                                           dict(sorted(fc.items()))))
per = collections.Counter((r["rel"], r["kind"]) for r in rows
                          if r["kind"] in ("NO-QUOTE", "NOT-IN-CORPUS"))
top = collections.Counter()
for (rel, _k), n in per.items():
    top[rel] += n
print("%s blind by file (top 12): %s" % (LABEL, ", ".join("%s=%d" % (f, n) for f, n in top.most_common(12))))
