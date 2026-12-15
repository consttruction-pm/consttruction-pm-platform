"""SC-30 step 10 — locate the rows that left the blind class but did not arrive green.

The gate compares class counts per (file, cited range); a row can leave NO-QUOTE for GROUP instead of AGREE when the
quotation it now shares was already spoken for by another cite (`share_quotes` demotes the loser rather than calling it
a disagreement). That is not a repair, so this pass lists exactly which ranges gained a GROUP or lost a green, with the
phrase involved, so the placement can be fixed instead of the number explained away.

Usage: py -3 sc30-new-groups.py <before.json> <after.json>
"""
import collections
import json
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

b = json.load(open(sys.argv[1], encoding="utf-8"))["rows"]
a = json.load(open(sys.argv[2], encoding="utf-8"))["rows"]
kb = collections.Counter((r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"]), r["kind"])
                         for r in b)
ka = collections.Counter((r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"]), r["kind"])
                         for r in a)
for k in sorted(set(kb) | set(ka)):
    if k[3] in ("GROUP", "DISAGREE", "AMBIGUOUS", "OTHER-DOC", "ANCHOR-DISAGREE", "ANCHOR-OUTSIDE") and ka[k] > kb[k]:
        hits = [r for r in a if (r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"]), r["kind"]) == k]
        print("NEW %-14s %-50s p.%s-%s  +%d" % (k[3], k[0], k[1], k[2], ka[k] - kb[k]))
        for r in hits[:2]:
            print("      line %d phrase %r" % (r["line"], (r["phrase"] or "")[:90]))
