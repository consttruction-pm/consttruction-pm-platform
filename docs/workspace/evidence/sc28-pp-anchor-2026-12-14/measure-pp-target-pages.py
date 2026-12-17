"""SC-28 measurement: what is actually printed on the pages the plural citations claim.

Seventeen of the nineteen sites SC-27 made visible cite `pp.24-25`, one cites `pp.22-23`, and one names another
booklet entirely. Before any of them is anchored, the sheet has to say what is on those pages - otherwise the anchor
is just a longer guess. This script indexes the corpus with the committed checker's own `Corpus` class (no second
implementation of the footer map) and prints, per printed page of the 61-page booklet, the lines that mention the
menu-state vocabulary the cites assert: hide/disable wording, right-click, group band node, multi-selection, EPS.

Usage: py -3 measure-pp-target-pages.py <tree> <booklet-size> <page-from> <page-to> [keyword ...]
"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

TREE = sys.argv[1]
SIZE = int(sys.argv[2])
PFROM, PTO = int(sys.argv[3]), int(sys.argv[4])
# `--full` asks for every line of the page instead of the vocabulary hits; it is stripped before the keywords
# are read so a caller can pass it in any position.
FULL = "--full" in sys.argv[5:]
KEYS = [k.lower() for k in sys.argv[5:] if k != "--full"] or ["hidden", "disable", "grey", "gray", "right-click", "right click",
                                             "group", "select", "eps", "menu", "context"]

spec = importlib.util.spec_from_file_location(
    "ck", os.path.join(TREE, "docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py"))
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)

CORPUS = os.path.join(TREE, "docs/reference/help/engineering-v26/pages.txt")
if not os.path.isfile(CORPUS):
    raise SystemExit("ABORT no corpus at %s" % CORPUS)
c = ck.Corpus(CORPUS)
print("corpus lines: %d | booklet sizes present in footers: %s" % (len(c.lines), sorted(c.sizes)))

# map every corpus line to (printed page, size) via the checker's own footer index
pages = {}
for i, line in enumerate(c.lines):
    got = c.page_of_line(i + 1)
    if not got:
        continue
    pg, sz = got[0], got[1]
    if sz == SIZE:
        pages.setdefault(pg, []).append((i + 1, line))

want = [p for p in range(PFROM, PTO + 1)]
print("pages requested: %s | pages of that booklet present: %d (range %s..%s)"
      % (want, len(pages), min(pages) if pages else "-", max(pages) if pages else "-"))
print("footer lines for this booklet: %d"
      % sum(1 for l in c.lines if (m := ck.FOOT.search(l)) and int(m.group(2)) == SIZE))
print()

for pg in want:
    rows = pages.get(pg, [])
    print("=== printed page %d of %d : %d corpus lines (%s..%s)"
          % (pg, SIZE, len(rows), rows[0][0] if rows else "-", rows[-1][0] if rows else "-"))
    hits = ([(ln, t) for ln, t in rows] if FULL
            else [(ln, t) for ln, t in rows if any(k in t.lower() for k in KEYS)])
    if not hits:
        print("   (no line on this page mentions the menu-state vocabulary)")
    for ln, t in hits:
        print("   %-6d %s" % (ln, t.strip()[:170]))
    print()
