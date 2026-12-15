"""Read a page of a committed corpus under each of the two readings, so a cross-document cite can be judged on text.

`pages.txt` is the `pdftotext -layout` output of one PDF, `\f` between pages, so "PDF position N" is chunk N. A printed
footer page is a different address: the sheet restarts `Page N of M` per embedded booklet. The two readings are what the
judge has to distinguish, so this tool prints both for the pages the unit's citations name.

Usage: py -3 read-page.py <slug> <page> [more pages...]      (positions, 1-based)
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc29"
HELP = os.path.join(ROOT, "docs", "reference", "help")
FOOT = re.compile(r"\bPage\s+(\d+)\s+of\s+(\d+)\b")

slug = sys.argv[1]
pages = [int(x) for x in sys.argv[2:]]
text = open(os.path.join(HELP, slug, "pages.txt"), "rb").read().replace(b"\r\n", b"\n").decode("utf-8", "replace")
chunks = text.split("\f")
print("slug %s | chunks %d | last chunk empty: %s" % (slug, len(chunks), chunks[-1] == ""))
for p in pages:
    if not (1 <= p <= len(chunks)):
        print("--- PDF position %d: OUTSIDE the sheet" % p)
        continue
    c = chunks[p - 1]
    m = FOOT.search(c)
    head = [l.strip() for l in c.split("\n") if l.strip()][:4]
    print("--- PDF position %d | footer in this chunk: %s | %d non-blank lines" %
          (p, ("%s of %s" % (m.group(1), m.group(2))) if m else "none",
           len([l for l in c.split("\n") if l.strip()])))
    for h in head:
        print("      | " + h[:120])
