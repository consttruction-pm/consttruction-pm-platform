"""SC-28 scope note: how many plural claims does the *shipped* rule already see, and how are they judged?

The register says this unit does not re-verify the range citations written in the singular form (`p.19-20`,
`p.112-114`) because the shipped pattern already reaches them. That is a countable claim, so it is counted here with
the committed checker's own pattern left untouched: rows whose cited range spans more than one page, split by
code/markdown and by verdict, with the booklets they name.

Usage: py -3 count-singular-ranges.py <tree> <out.txt>
"""
import importlib.util
import os
import re
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
spec = importlib.util.spec_from_file_location("cks", CK)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)

files, rows, skipped = ck.scan(ck.Corpus(CORPUS), ROOT, "v3")
ranges = [r for r in rows if r["cited_to"] and r["cited_to"] != r["cited"]]
code = [r for r in ranges if not r["rel"].endswith(".md")]
md = [r for r in ranges if r["rel"].endswith(".md")]
o = []
w = o.append
w("shipped rule on this tree: %d files | %d rows | %d skipped mentions" % (len(files), len(rows), skipped))
w("rows citing more than one page: %d  (code %d, register/markdown %d)" % (len(ranges), len(code), len(md)))
w("code rows by verdict: %s" % dict(Counter(r["kind"] for r in code)))
w("all rows by verdict:  %s" % dict(Counter(r["kind"] for r in ranges)))
w("")
w("distinct ranges named by code rows: %d" % len({(r["cited"], r["cited_to"]) for r in code}))
for (a, b), n in sorted(Counter((r["cited"], r["cited_to"]) for r in code).items(), key=lambda x: -x[1])[:14]:
    w("   p.%d-%d  %3d rows" % (a, b, n))
w("")
w("ranges that reach outside the 61-page booklet (by cited page > 61): %d"
  % len([r for r in code if r["cited"] > 61]))
for r in sorted([r for r in code if r["cited"] > 61], key=lambda x: (x["rel"], x["line"]))[:12]:
    w("   %-52s:%-5d p.%d-%d %s" % (r["rel"], r["line"], r["cited"], r["cited_to"], r["kind"]))
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
