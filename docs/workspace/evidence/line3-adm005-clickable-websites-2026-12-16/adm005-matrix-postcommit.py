"""Post-commit check on the delivered matrix: row 130 is still one well-formed table row.

The splice scripts guarded their own inputs; this measures the committed blob instead, so it would catch an
edit that landed correctly in the working copy but broke the table for every reader of main.
"""

import subprocess
import sys
from pathlib import Path

# The repository is inferred from this file's own location, so the check runs from any clone of the branch.
REPO = str(Path(__file__).resolve().parents[4])
MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"

text = subprocess.run(
    ["git", "-C", REPO, "show", f"HEAD:{MATRIX}"], capture_output=True, check=True
).stdout.decode("utf-8")
lines = text.split("\n")

problems = []
row = next((l for l in lines if l.startswith("| ADM-005 |")), None)
if row is None:
    problems.append("ADM-005 row not found")
else:
    cells = [c for c in row.strip().strip("|").split("|")]
    if len(cells) != 6:
        problems.append(f"row splits into {len(cells)} cells, expected 6 (ID/requirement/source/surface/proof/status)")
    status = cells[-1].strip()
    print(f"row130 cells={len(cells)} status_open={status[:22]!r}")
    if status.split()[0] != "WIRED_WRITE":
        problems.append(f"status cell does not open with WIRED_WRITE: {status[:40]!r}")
    # VERIFIED may appear in the row only as a negation ("still not VERIFIED"); a bare claim would be a lie.
    for i, _ in [(m.start(), 0) for m in __import__("re").finditer("VERIFIED", row)]:
        window = row[max(0, i - 12) : i].lower()
        if "not" not in window and "without" not in window:
            problems.append(f"un-negated VERIFIED claim at offset {i}: ...{row[max(0,i-30):i+9]!r}")

hist = [l for l in lines if l.startswith("| 2026-12-16 | ADM-005")]
print(f"history_rows={len(hist)}")
if len(hist) != 1:
    problems.append(f"{len(hist)} ADM-005 history rows, expected 1")
else:
    parts = [p for p in hist[0].strip().strip("|").split("|")]
    print(f"history parts={len(parts)}")
    if len(parts) != 4:
        problems.append(f"history row splits into {len(parts)} parts, expected 4 (Date/ID/New status/Evidence)")

occ = text.count("317c83c79")
print(f"landing_sha_occurrences={occ}")
if occ != 3:
    problems.append(f"landing SHA appears {occ} times, expected 3")

# Structural check: the ADM-005 row must match the main table header, not a number remembered here.
header = next((l for l in lines if l.startswith("| ID | Requirement |")), None)
if header is None:
    problems.append("main table header not found")
elif row is not None:
    hc = len(header.strip().strip("|").split("|"))
    rc = len(row.strip().strip("|").split("|"))
    print(f"header_cells={hc} row130_cells={rc}")
    if hc != rc:
        problems.append(f"row has {rc} cells, header has {hc}")

# Negative control: the counting logic has to be able to see an extra pipe, or "6 cells" is noise.
if row is not None:
    broken = len((row + " x |").strip().strip("|").split("|"))
    fired = broken != len(row.strip().strip("|").split("|"))
    print(f"{'PASS' if fired else 'FAIL'} control:appended_pipe_detected count_after={broken}")
    if not fired:
        problems.append("control did not fire")

sep_ok = any(l.startswith("|---") or l.startswith("| ---") or l.startswith("| :") for l in lines)
print(f"table_separator_present={sep_ok}")

for p in problems:
    print(f"FAIL {p}")
print(f"matrix_postcommit problems={len(problems)}")
sys.exit(1 if problems else 0)
