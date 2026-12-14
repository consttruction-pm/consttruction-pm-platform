# -*- coding: utf-8 -*-
"""WS-009 step 1: locate the Help sentence about the Language field and derive its
corpus page index + the printed-page offset for its chapter.
usage: py -3 ws009-language-page.py
"""
import io, re

R = r"C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
F = R + "/docs/reference/help/engineering-v26/pages.txt"
raw = io.open(F, encoding="utf-8", errors="replace").read().splitlines(True)
print("lines:", len(raw), "form feeds:", sum(l.count("\f") for l in raw))

target = None
for n, l in enumerate(raw, 1):
    if "Language: Select the language in which to display data in" in l:
        target = n
        break
assert target, "quote not found"

# page index = 1 + count of page-break chars strictly before that line
before = "".join(raw[:target - 1])
page_index = 1 + before.count("\f")
# where does this page start / end?
starts, idx = [], 0
for n, l in enumerate(raw, 1):
    if "\f" in l:
        starts.append(n)
p_start = (starts[page_index - 2] + 1) if page_index >= 2 else 1
p_end = starts[page_index - 1] if page_index - 1 < len(starts) else len(raw)
print("quote at line %d | corpus page index %d | page lines %d..%d" % (target, page_index, p_start, p_end))
seg = [l.rstrip() for l in raw[p_start - 1:p_end]]
print("--- page head (first 6 lines) ---")
for l in seg[:6]:
    print("   |", l[:150])
print("--- quote context (lines around) ---")
for i in range(max(0, target - p_start - 4), min(len(seg), target - p_start + 4)):
    print("   >", seg[i][:170])
print("--- page tail (last 6 lines) ---")
for l in seg[-6:]:
    print("   |", l[:150])
# chapter heading search backwards
for n in range(target - 1, 0, -1):
    l = raw[n - 1].rstrip()
    m = re.match(r"^(Chapter\s+\d+[.:]?)\s*(.*)$", l.strip(), re.I)
    if m:
        print("nearest chapter marker at line %d: %r" % (n, l.strip()[:120]))
        break
# any footer "p.N of M" anywhere near
foot = [l.strip() for l in seg if re.search(r"p\.\s*\d+\s+of\s+\d+", l)]
print("footer candidates on this page:", foot[:3])
