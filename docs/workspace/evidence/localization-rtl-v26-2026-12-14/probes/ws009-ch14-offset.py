# -*- coding: utf-8 -*-
"""WS-009: prove the printed-page offset for engineering-v26 Chapter 14 by checking every
page footer in the chapter: printed_page == corpus_index - offset, constant.
usage: py -3 ws009-ch14-offset.py
"""
import io, re

R = r"C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
F = R + "/docs/reference/help/engineering-v26/pages.txt"
raw = io.open(F, encoding="utf-8", errors="replace").read().splitlines(True)

# split into corpus pages by form feed
pages, cur = [], []
for l in raw:
    cur.append(l)
    if "\f" in l:
        pages.append(cur)
        cur = []
if cur:
    pages.append(cur)
print("corpus pages:", len(pages))

rows = []
for i, pg in enumerate(pages, 1):
    txt = "".join(pg)
    head = " ".join(x.strip() for x in txt.splitlines()[:4] if x.strip())
    if "Chapter 14" not in head:
        continue
    m = re.search(r"Page\s+(\d+)\s+of\s+(\d+)", txt)
    rows.append((i, int(m.group(1)) if m else None, m.group(2) if m else None, head[:60]))

print("pages headed Chapter 14:", len(rows))
offs = set(i - p for i, p, _t, _h in rows if p)
print("distinct (corpus_index - printed) values:", sorted(offs))
for i, p, t, h in rows[:3] + rows[-3:]:
    print("  index %d -> printed %s of %s | %s" % (i, p, t, h))
