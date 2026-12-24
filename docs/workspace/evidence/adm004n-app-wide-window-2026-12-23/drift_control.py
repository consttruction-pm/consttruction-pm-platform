"""ADM-004n: measure the coverage-matrix drift this unit had to carry before its --check gate could pass.

`build-help-coverage-matrix.mjs --check` failed on this branch, and the honest answer is not to regenerate quietly
but to say whose drift it is. So the script reads the matrix as committed at HEAD against the regenerated working
copy, regenerates nothing itself, and counts: how many rows differ, which columns differ, how many
chapter/section groups they spread over and which is largest, which merge requests the changed spans quote and how
often, and whether any of them names this unit. The booking states these numbers, and the last is the negative
control: none of them mentions ADM-004n, so the repair belongs to main and this branch only carries it.

Everything here is measured rather than asserted, because the shape moved twice under the unit: the first reading saw
a handful of rows in one chapter quoting one request, and each main landing since has widened it. So the counts live
only in the transcript this script writes, never in a docstring or a booked sentence typed from memory - a hardcoded
expectation would turn a measurement into a claim about a tree that no longer exists. What is asserted is the
invariant the booking depends on: one column (`audit_evidence`), no row of this unit's, and a green `--check` on the
regenerated tree.
"""

from __future__ import annotations

import collections
import re
import subprocess
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
REL = "docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv"

committed = subprocess.run(["git", "show", f"HEAD:{REL}"], cwd=REPO, capture_output=True)
assert committed.returncode == 0, committed.stderr.decode("utf-8", "replace")
head = committed.stdout.decode("utf-8", "replace").replace("\r\n", "\n").splitlines()
work = (REPO / REL).read_text(encoding="utf-8", newline="").replace("\r\n", "\n").splitlines()
assert len(head) == len(work), (len(head), len(work))
hdr = head[0].split("\t")
assert hdr[7] == "audit_evidence", hdr
rows = [(a.split("\t"), b.split("\t")) for a, b in zip(head, work) if a != b]
# A closed drift is a result, not a missing measurement. The first version of this instrument asserted rows were
# non-empty because the state it was written for had 81 rows to census; rebase #15 landed main's own repairs under
# them, so the generator now agrees with the committed file exactly and the honest print is a census of nothing.
assert all(len(a) == len(b) == len(hdr) for a, b in rows)

cols = sorted({i for a, b in rows for i in range(len(hdr)) if a[i] != b[i]})
groups = collections.Counter((a[0], a[1]) for a, b in rows)
pr_count = collections.Counter(m for a, b in rows for m in re.findall(r"#\d+", b[7]))
named = pr_count.most_common(1)[0][0] if pr_count else "nothing"
rails = sum("toolbar-rails-v26.mjs" in b[7] for a, b in rows)
this_unit = sum("ADM-004n" in a[7] + b[7] for a, b in rows)
topics = sum("adm004n" in b[7] for a, b in rows)
# the negative control has to hold over the whole row, not over the column that used to be the only mover
anycol = sum(1 for a, b in rows if "adm004n" in ("\t".join(a + b)).lower())
ev_rows = sum(1 for a, b in rows if a[7] != b[7])
moved = [(a, b) for a, b in rows if a[8] != b[8] or a[9] != b[9]]
(top_group, top_rows) = (groups.most_common(1)[0] if groups else (("no group", "no group"), 0))

print(f"lines: {len(head)} committed, {len(work)} generated: header + {len(head) - 1} topic rows of {len(hdr)} columns")
print(f"rows that differ: {len(rows)}")
print(f"columns that differ: {cols} {[hdr[i] for i in cols]}"
      + ("" if cols else " - the generated file is byte-identical to the committed one"))
print(f"rows differing in the evidence column: {ev_rows} of {len(rows)}")
print(f"rows also moving row_status or next_action: {len(moved)}")
for a, b in moved:
    print(f"  status row: {a[0]} / {a[1]} / {a[2]}: row_status \"{a[8]}\" -> \"{b[8]}\"")
    print(f"    its next_action: \"{a[9]}\" -> \"{b[9]}\"")
print(f"differing rows belong to: {len(groups)} chapter/section groups")
for (ch, sec), n in groups.most_common():
    print(f"  group: {ch} / {sec}: {n} of {len(rows)}")
print(f"largest group label: {top_group[0]} / {top_group[1]} ({top_rows} of {len(rows)})")
print(f"merge requests the changed spans quote: {len(pr_count)} "
      f"({', '.join(f'{p} {n}' for p, n in pr_count.most_common()) if pr_count else 'none'})")
print(f"changed spans quoting {named} by name: {pr_count[named]} of {len(rows)}")
print(f"changed spans citing apps/web/e2e/toolbar-rails-v26.mjs: {rails} of {len(rows)}")
print(f"changed rows naming ADM-004n: {this_unit}; rows whose new span mentions adm004n: {topics}")
print(f"differing rows mentioning adm004n in any column: {anycol} of {len(rows)}")
print(f"buckets on this tree: " + ", ".join(
    f"{k} {sum(1 for l in work[1:] if l and l.split(chr(9))[6] == k)}"
    for k in ("AREA_REVIEWED", "AUDITED_ROW", "OUT_OF_SCOPE")))
assert set(cols) <= {7, 8, 9} and (7 in cols or not rows), cols
assert this_unit == 0 and topics == 0 and anycol == 0, (this_unit, topics, anycol)
# the whole drift is bookkeeping: every differing row moves its evidence span, and a status may close on at
# most one row, because a rollup that flips on several would mean the register and the matrix disagree
assert ev_rows == len(rows) and len(moved) <= 1, (ev_rows, len(moved), len(rows))
assert all(a[0] != "ADM-004n" for a, b in moved), moved
assert all(p.startswith("#") for p in pr_count) and (
    sum(pr_count.values()) >= pr_count[named] > 0 if pr_count else not rows), pr_count
tip = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
if rows:
    verdict = ("the drift is "
               + ", ".join(pr_count) + " restamping spans under bookings written before they landed"
               + (f", and {len(moved)} rollup row closing its status as those spans stopped being partial"
                  if moved else "")
               + "; this unit's row and topics are untouched by it")
else:
    # the closed case is stated as what was measured, on the tree it was measured on, so a later reader can re-take
    # the census rather than trust this line
    verdict = (f"no drift to census on this tree: the generator prints the committed matrix byte for byte over "
               f"{len(head) - 1} topic rows, so whatever main's bookings owed the matrix was settled by the rebase "
               f"that put this branch on {tip}; this unit's row and topics are untouched by it")
print("verdict: " + verdict)
check = subprocess.run(["node", "docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs", "--check"],
                       cwd=REPO, capture_output=True, text=True, encoding="utf-8")
print(f"--check after the regeneration: exit {check.returncode}")
print((check.stdout + check.stderr).strip()[-400:])
raise SystemExit(0 if check.returncode == 0 else 1)
