"""SC-36 scratch: dump the citation checker's verdicts for one file.

Runs the committed checker (docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py)
over a checkout and prints every cite row for the given paths, with the line number, the cited band, the
verdict, and the phrase the checker tried to find. Used to answer "which of the cites this unit added are
blind" without guessing from the ceiling arithmetic.

Usage: py -3 -X utf8 -B dump-cites.py <root> <checker> <corpus> <rel-path> [<rel-path> ...]
"""
import importlib.util
import os
import sys

BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")

root, checker, corpus_path = sys.argv[1], sys.argv[2], sys.argv[3]
targets = sys.argv[4:]

spec = importlib.util.spec_from_file_location("cites3", checker)
mod = importlib.util.module_from_spec(spec)
sys.modules["cites3"] = mod
spec.loader.exec_module(mod)

corpus = mod.Corpus(corpus_path)
files, rows, skipped = mod.scan(corpus, root, "v3")
print("files scanned %d | rows %d | markdown code-span mentions skipped %d" % (len(files), len(rows), skipped))
for rel in targets:
    mine = [r for r in rows if r["rel"] == rel]
    blind = [r for r in mine if r["kind"] in ("NO-QUOTE", "NOT-IN-CORPUS")]
    print("\n== %s: %d cite rows, %d blind" % (rel, len(mine), len(blind)))
    for r in sorted(mine, key=lambda e: e["line"]):
        mark = "BLIND" if r["kind"] in ("NO-QUOTE", "NOT-IN-CORPUS") else "  ok "
        band = r["cited"] if r["cited"] == r["cited_to"] else "%s-%s" % (r["cited"], r["cited_to"])
        print("  %s line %5d  cite %-12s %-14s phrase=%r" % (mark, r["line"], band, r["kind"], (r.get("phrase") or "")[:110]))
