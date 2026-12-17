"""SC-30 step 6 — print the full citing window for every candidate row, so the pairing can be judged by reading.

Step 5 truncated each line to 150 characters, which cuts off exactly the half of the sentence that says what the row
claims about the page. This pass prints the whole window (the two lines above, the citing line, and the two below) at
full width, keyed by `rel:line`, for the rows step 5 matched plus the rows whose claim names a sentence I verified by
hand in the corpus. Nothing is edited; the output is the input to the authoring pass.

Usage: py -3 sc30-dump-windows.py <worktree-root> <picks.json> <out.txt> [rel:line ...]
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
PICKS = json.load(open(sys.argv[2], encoding="utf-8"))
OUT = sys.argv[3]
extra = set(sys.argv[4:])
want = {}
for p in PICKS:
    want.setdefault(p["rel"], set()).add(p["line"])
for e in extra:
    rel, ln = e.rsplit(":", 1)
    want.setdefault(rel, set()).add(int(ln))

o = []
w = o.append
for rel in sorted(want):
    path = os.path.join(ROOT, rel)
    if not os.path.isfile(path):
        w("MISSING %s" % rel)
        continue
    lines = open(path, "rb").read().replace(b"\r\n", b"\n").decode("utf-8", "replace").split("\n")
    w("### %s" % rel)
    for ln in sorted(want[rel]):
        w("--- %s:%d" % (rel, ln))
        for i in range(max(0, ln - 3), min(len(lines), ln + 3)):
            w("%5d| %s" % (i + 1, lines[i][:400]))
        w("")
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print("written", OUT, "chars", len(txt))
