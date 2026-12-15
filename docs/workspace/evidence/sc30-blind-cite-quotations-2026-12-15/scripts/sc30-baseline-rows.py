"""SC-30 step 7 — freeze the checker's per-row verdicts on the untouched tree, and probe one row's mechanics.

Every quotation this unit inserts has to be measured against something, and the charter forbids re-running a gate and
reading only the total. So this pass dumps *every* row the committed checker produces (kind, rel, line, cited range,
hint, phrase, hits) to JSON. After the edits the same pass runs again and the two files are diffed row by row: the
quotable rows must move from NO-QUOTE/NOT-IN-CORPUS to AGREE, and no row may move the other way.

`--probe rel:line` additionally prints what the checker sees for one row: the quote records inside its pairing reach
and, for each, every corpus occurrence with its footer page. That is how a surprising verdict gets explained instead of
worked around.

Usage: py -3 sc30-baseline-rows.py <worktree-root> <out.json> [--probe rel:line]
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
PROBE = None
if "--probe" in sys.argv:
    PROBE = sys.argv[sys.argv.index("--probe") + 1]
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
ENG = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")


def load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod          # py3.13: @dataclass needs the module registered before exec
    spec.loader.exec_module(mod)
    return mod


ck = load("cks30b", CK)
corpus = ck.Corpus(ENG)
files, rows, skipped = ck.scan(corpus, ROOT, "v3")
dump = [{"kind": r["kind"], "rel": r["rel"], "line": r["line"], "cited": r["cited"], "cited_to": r["cited_to"],
         "hint": r.get("hint"), "phrase": r["phrase"], "hits": r["hits"]} for r in rows]
json.dump({"root": ROOT, "files": len(files), "skipped": skipped, "rows": dump},
          open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
import collections
print("rows", len(rows), "files", len(files), dict(collections.Counter(r["kind"] for r in rows)))
print("written", OUT)

if PROBE:
    rel, ln = PROBE.rsplit(":", 1)
    ln = int(ln)
    here = [r for r in rows if r["rel"] == rel and r["line"] == ln]
    print("PROBE rows for %s:%d -> %s" % (rel, ln, [(r["kind"], r["cited"], r["cited_to"], r.get("hint")) for r in here]))
    lines = ck.read_text(os.path.join(ROOT, rel)).split(chr(10))
    recs = ck.quote_records(lines)
    print("quote records in reach of line %d:" % ln)
    for r in recs:
        s, e = r["open"], r["close"]
        if abs(e[0] - ln) <= 2 or abs(s[0] - ln) <= 2:
            occ = corpus.occurrences(r["text"])
            print("   lines %d-%d len %d occ %s | %s" % (s[0], e[0], len(r["text"]), occ, r["text"][:90]))
    for i in range(max(0, ln - 3), min(len(lines), ln + 2)):
        print("%5d| %s" % (i + 1, lines[i]))
