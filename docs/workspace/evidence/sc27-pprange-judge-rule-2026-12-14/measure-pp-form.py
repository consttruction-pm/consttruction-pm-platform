"""SC-27 step 1: how many `pp.N-M` mentions does the walked surface actually hold, on this tree?

SC-26's entry says 19 mentions across 8 files remain unread because `CITE` requires `p.` and a word boundary
between the two `p` characters of `pp.` never exists. That figure was measured on the SC-26 tree; main has since
moved, so it is re-measured here rather than carried.

Two things are printed, both from the committed checker's own code rather than a re-implementation:

1. the v3 census on this tree (files, rows, skipped mentions) - the baseline the widening gate compares against;
2. every `pp` form the current rule cannot see, found by walking the same file list the checker walks, with the
   line, the raw token, whether the mention sits inside a markdown code span (the checker's own `in_code_span`),
   and whether the range resolves to real pages of the v26 corpus (`Corpus.pages`).
"""
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else \
    os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")

spec = importlib.util.spec_from_file_location("ck", CK)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)

corpus = ck.Corpus(CORPUS)
files, rows, skipped = ck.scan(corpus, ROOT, "v3")
print("v3 census on this tree: %d files | %d rows | %d skipped mentions" % (len(files), len(rows), skipped))
print("v3 kind tally:", ck.tally(rows))

# The plural form the shipped rule is blind to. Same digit widths as CITE, same range tail, and it also has to see
# `pp.19-20`, `pp 19-20` and `pages 19-20` if those exist - which is what the split below measures, separately.
PP = re.compile(r"\b(pp|pages)\.?\s*(\d{1,3})(?:\s*[-\u2013\u2014]\s*(?:pp|pages)?\.?\s*(\d{1,3}))?", re.I)

walked = sorted(os.path.relpath(p, ROOT).replace(chr(92), "/") for p in files)
# Which printed page numbers the sheet actually carries, read off its own `Page N of M` footers.
PAGES = {f[0] for f in corpus.next_foot if f}
print("corpus printed pages: %d distinct, %d..%d" % (len(PAGES), min(PAGES), max(PAGES)))

hits = []
for rel in walked:
    text = ck.read_text(os.path.join(ROOT, rel.replace("/", os.sep)))
    for idx, line in enumerate(text.split("\n"), 1):
        for m in PP.finditer(line):
            if ck.CITE.match(line, m.start()):          # the shipped rule already sees this position
                continue
            a = int(m.group(2))
            b = int(m.group(3)) if m.group(3) else a
            res = "both-pages-exist" if a in PAGES and b in PAGES else "no-such-page"
            form = "CODE-SPAN" if (rel.endswith(".md") and ck.in_code_span(line, m.start())) \
                else ("RANGE" if m.group(3) else "SINGLE")
            hits.append((rel, idx, m.group(0), form, "%d-%d" % (a, b), res))
print("\npp-form mentions the shipped CITE cannot see:", len(hits))
per = {}
for rel, idx, tok, form, rng, res in hits:
    per.setdefault(rel, []).append((idx, tok, form, rng, res))
for rel in sorted(per):
    print("  %-58s %d" % (rel, len(per[rel])))
print("files with at least one:", len(per))
print("forms:", {f: sum(1 for h in hits if h[3] == f) for f in ("RANGE", "SINGLE", "CODE-SPAN")})
print("resolution:", {r: sum(1 for h in hits if h[5] == r) for r in ("both-pages-exist", "no-such-page")})
for rel in sorted(per):
    for idx, tok, form, rng, res in per[rel]:
        print("  %s:%d  %-14s %-10s %-8s %s" % (rel, idx, tok.strip(), form, rng, res))
