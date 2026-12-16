import io
import re
import sys

L = io.open(sys.argv[1], encoding="utf-8").read().split("\n")
rows = [l for l in L if re.match(r"^[0-9a-f]{7,9} 2026-", l)]
code = [r for r in rows if int(r.split("code=")[1].split()[0]) > 0]
matrix = [r for r in rows if " matrix=Y " in r]
both = [r for r in code if " matrix=Y " in r]
out = [
    "",
    "=== aggregates over the recorded commit list ===",
    "commits=%d" % len(rows),
    "commits_touching_code=%d" % len(code),
    "code_commits_that_also_moved_a_ledger=%d" % len(both),
    "code_commits_with_no_ledger_touch=%d" % (len(code) - len(both)),
    "ledger_touching_commits_total=%d" % len(matrix),
]
print("\n".join(out))
with io.open(sys.argv[1], "a", encoding="utf-8") as fh:
    fh.write("\n".join(out) + "\n")
