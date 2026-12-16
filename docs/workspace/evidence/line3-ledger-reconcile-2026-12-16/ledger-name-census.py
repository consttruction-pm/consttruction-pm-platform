"""Read-only census v2 of the v26 acceptance matrix on origin/main.

Counts unescaped pipes only (this ledger escapes a literal pipe inside an inline
code span with a preceding backslash), prints every row by status, the newest
history rows, and which
2026-12-10+ evidence bundles are or are not named anywhere in the ledger.
"""
from __future__ import annotations

import collections
import re
import subprocess
from pathlib import Path

REPO = Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line3-tools003")
MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
CELL = re.compile(r"(?<!\\)\|")


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=str(REPO), capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    ).stdout


text = git("show", f"origin/main:{MATRIX}")
lines = text.split("\n")
header_at = next(i for i, l in enumerate(lines) if l.startswith("| ID | Requirement |"))

rows = []
bad = []
for i in range(header_at + 2, len(lines)):
    l = lines[i]
    if not l.startswith("|"):
        break
    cells = [c.strip() for c in CELL.split(l.strip().strip("|"))]
    (rows if len(cells) == 6 else bad).append((i + 1, cells))

print(f"data_rows={len(rows)} shape_problems={len(bad)}")
for ln, cells in bad:
    print(f"SHAPE line={ln} cells={len(cells)} id={cells[0]!r}")

hist = collections.Counter(c[5].split()[0].strip("`(").upper() for _, c in rows)
print("histogram=" + ", ".join(f"{k}:{v}" for k, v in sorted(hist.items())))

for want in ("VERIFIED", "SHELL_ONLY", "WIRED_READ", "MISSING", "NOT_AUDITED", "NOT_APPLICABLE"):
    print(f"\n=== {want} ===")
    for ln, c in rows:
        if c[5].split()[0].strip("`(").upper() == want:
            print(f"L{ln} {c[0]:10s} {c[1][:96]}")

print("\n=== newest history rows (first 26 in table order) ===")
hrows = [l for l in lines if re.match(r"^\| 2026-\d\d-\d\d \|", l)]
print(f"history_count={len(hrows)}")
for l in hrows[:26]:
    cells = [c.strip() for c in CELL.split(l.strip().strip("|"))]
    print(f"HIST {cells[0]} | {cells[1][:26]:26s} | {cells[2][:34]:34s} | evid={cells[3][:64]}")

print("\n=== evidence bundles dated 2026-12-10+, named in the ledger? ===")
dirs = git("ls-tree", "-d", "--name-only", "origin/main", "docs/workspace/evidence/").split("\n")
recent = [d.split("/")[-1] for d in dirs if re.search(r"2026-12-(1[0-9])$", d)]
for d in sorted(recent):
    print(f"{'NAMED  ' if d in text else 'ABSENT '} {d}")
