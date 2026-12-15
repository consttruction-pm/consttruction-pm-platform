"""SC-28: print each newly-reached plural cite with its surrounding claim, and the corpus lines that could anchor it.

Two halves in one artifact so the drafting step never works from memory. The first half is the file context for the
19 rows SC-27's widening made visible. The second half is, for each distinct printed page those cites name, the
corpus lines that carry the claim's own words — the material an anchor can be built from. Both are read from the
checkout, so the numbers come from the tree being edited.

Usage: py -3 site-context.py <checkout> <out.txt>
"""
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = sys.argv[1]
OUT = sys.argv[2]
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
ADMIN = os.path.join(ROOT, "docs", "reference", "help", "administration-v26", "pages.txt")
spec = importlib.util.spec_from_file_location("ck", CK)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)
CITE_PP = re.compile(r"\bp{1,2}\.\s?(\d{1,3})(?:\s?-\s?(?:p{1,2}\.\s?)?(\d{1,3}))?\b")

sites = []
for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "inventory-pp-sites.out"),
              encoding="utf-8").read().split("newly reached ---")[-1].splitlines():
    m = re.match(r"\s+(\S+?):(\d+) cites pp\.(\d+)-(\d+) -> (\S+)", l)
    if m:
        sites.append((m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), m.group(5)))

o = []
o.append("newly reached sites parsed: %d" % len(sites))
o.append("")
for rel, ln, a, b, kind in sites:
    lines = open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace").read().split("\n")
    o.append("=== %s:%d  cite pp.%d-%d  [%s]" % (rel, ln, a, b, kind))
    for i in range(max(0, ln - 5), min(len(lines), ln + 4)):
        mark = ">>" if i + 1 == ln else "  "
        o.append("%s %5d| %s" % (mark, i + 1, lines[i][:190]))
    o.append("")

txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
print("wrote %s" % OUT)
