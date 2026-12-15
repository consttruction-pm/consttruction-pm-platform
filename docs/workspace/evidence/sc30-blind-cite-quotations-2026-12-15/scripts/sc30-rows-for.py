"""SC-30 helper — print the frozen verdicts for one file/line range out of a rows dump."""
import json
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
d = json.load(open(sys.argv[1], encoding="utf-8"))
rel, lo, hi = sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
for r in d["rows"]:
    if r["rel"] == rel and lo <= r["line"] <= hi:
        print(r["kind"], r["line"], "p.%s-%s" % (r["cited"], r["cited_to"]), "hint", r.get("hint"),
              "|", (r["phrase"] or "")[:70])
