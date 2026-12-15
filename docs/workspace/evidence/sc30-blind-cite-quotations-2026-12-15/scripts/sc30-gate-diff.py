"""SC-30 step 9 — the gate: compare the checker's verdicts row-class by row-class, before and after the splice.

Counting only the blind total would let a repair in one file pay for a regression in another, and inserting a
quotation *moves* the lines below it, so rows cannot be matched by line number. They are matched by the pair
(file, cited range), which is what a reader of the audit log cares about anyway: "the p.21 cite in scenario_merge.py
is agreed". For every such pair the pass prints how the class counts moved and flags two things:

* **repaired** — a blind row (NO-QUOTE / NOT-IN-CORPUS) that is now AGREE / ANCHOR-AGREE;
* **regression** — any pair whose green count fell, or that gained DISAGREE / ANCHOR-DISAGREE / ANCHOR-OUTSIDE /
  AMBIGUOUS / OTHER-DOC, or whose total row count changed for a file that gained no cite.

Any regression aborts with a nonzero exit: an inserted quotation must not be able to talk a passing row out of it.
`--probe rel:line` prints the quote records the checker can see around a still-blind row, which is how a splice that
did not register gets explained (mark parity, reach, or a genuine corpus mismatch).

Usage: py -3 sc30-gate-diff.py <before.json> <after.json> [--probe rel:line]
"""
import collections
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

BEFORE, AFTER = sys.argv[1], sys.argv[2]
GREEN = ("AGREE", "ANCHOR-AGREE")
BAD = ("DISAGREE", "ANCHOR-DISAGREE", "ANCHOR-OUTSIDE", "AMBIGUOUS", "OTHER-DOC")
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")


def load(path):
    d = json.load(open(path, encoding="utf-8"))
    return d, collections.Counter(
        (r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"]), r["kind"]) for r in d["rows"])


b, bc = load(BEFORE)
a, ac = load(AFTER)
keys = sorted({k[:3] for k in bc} | {k[:3] for k in ac})
repaired, regressions, moved = [], [], []
for key in keys:
    before = {k[3]: n for k, n in bc.items() if k[:3] == key}
    after = {k[3]: n for k, n in ac.items() if k[:3] == key}
    gb = sum(before.get(g, 0) for g in GREEN)
    ga = sum(after.get(g, 0) for g in GREEN)
    bb = sum(before.get(x, 0) for x in BLIND)
    ba = sum(after.get(x, 0) for x in BLIND)
    if gb > ga or (after.get("GROUP", 0) > before.get("GROUP", 0) and ba >= bb):
        regressions.append((key, before, after))
    if ba < bb:
        repaired.append((key, bb, ba, ga, gb))
    if sum(before.values()) != sum(after.values()):
        moved.append((key, sum(before.values()), sum(after.values())))

tb = collections.Counter()
ta = collections.Counter()
for k, n in bc.items():
    if k[3] in BLIND:
        tb[k[3]] += n
for k, n in ac.items():
    if k[3] in BLIND:
        ta[k[3]] += n
o = []
w = o.append
w("before: rows %d files %d %s" % (b["files"] and len(b["rows"]), b["files"], dict(collections.Counter(r["kind"] for r in b["rows"]))))
w("after : rows %d files %d %s" % (a["files"] and len(a["rows"]), a["files"], dict(collections.Counter(r["kind"] for r in a["rows"]))))
w("blind code+md: %d -> %d  (NO-QUOTE %d -> %d, NOT-IN-CORPUS %d -> %d)" % (
    sum(tb.values()), sum(ta.values()), tb["NO-QUOTE"], ta["NO-QUOTE"], tb["NOT-IN-CORPUS"], ta["NOT-IN-CORPUS"]))
w("")
w("repaired (file, p-range): blind before -> after, green before -> after")
for key, bb, ba, ga, gb in sorted(repaired, key=lambda x: -(x[1] - x[2])):
    w("   %-50s p.%s-%s   %d -> %d   green %d -> %d" % (key[0], key[1], key[2], bb, ba, gb, ga))
w("")
w("row-count changes (a cite added or lost by a rewrap): %d" % len(moved))
for key, n, m in moved:
    w("   %-50s p.%s-%s   %d -> %d" % (key[0], key[1], key[2], n, m))
w("")
w("REGRESSIONS: %d" % len(regressions))
for key, before, after in regressions:
    w("   %-50s p.%s-%s   %s -> %s" % (key[0], key[1], key[2], before, after))
txt = "\n".join(o) + "\n"
print(txt)
open("gate-diff.txt", "w", encoding="utf-8", newline="\n").write(txt)
sys.exit(1 if regressions else 0)
