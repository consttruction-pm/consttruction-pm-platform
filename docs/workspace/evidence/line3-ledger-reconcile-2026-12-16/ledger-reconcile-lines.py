"""Line-reconcile: which units landed on origin/main since 2026-12-09, and
whether each one's merge commit touched the acceptance matrix at all.

Read-only. Prints a compact per-commit table, the evidence bundles added in the
window, and the matrix rows that are internally contradictory (leading status
token disagrees with a status word later in the same cell).
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line3-tools003")
MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
CELL = re.compile(r"(?<!\\)\|")
SINCE = "2026-12-09"


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=str(REPO), capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    ).stdout


print("=== commits on origin/main since " + SINCE + " ===")
log = git("log", f"--since={SINCE}", "--date=short", "--format=%h|%ad|%s", "origin/main")
lines = [l for l in log.split("\n") if l.strip()]
print(f"commit_count={len(lines)}")
for l in lines:
    sha, date, subj = l.split("|", 2)
    files = git("show", "--pretty=", "--name-only", sha).split("\n")
    files = [f for f in files if f.strip()]
    touches_matrix = any(f == MATRIX for f in files)
    bundles = sorted({f.split("/")[3] for f in files if f.startswith("docs/workspace/evidence/") and len(f.split("/")) > 4})
    code = sorted({f for f in files if f.startswith(("src/", "apps/"))})
    pr = re.search(r"#(\d{3,4})", subj)
    print(
        f"{sha} {date} matrix={'Y' if touches_matrix else 'n'} "
        f"pr={pr.group(1) if pr else '-'} code={len(code)} "
        f"bundles={','.join(bundles) if bundles else '-'} :: {subj[:74]}"
    )

print("\n=== matrix rows whose leading token disagrees with the cell body ===")
text = git("show", f"origin/main:{MATRIX}")
mlines = text.split("\n")
header_at = next(i for i, l in enumerate(mlines) if l.startswith("| ID | Requirement |"))
for i in range(header_at + 2, len(mlines)):
    l = mlines[i]
    if not l.startswith("|"):
        break
    cells = [c.strip() for c in CELL.split(l.strip().strip("|"))]
    if len(cells) != 6:
        print(f"SHAPE L{i+1} id={cells[0]} cells={len(cells)}")
        continue
    tok = cells[5].split()[0].strip("`(").upper()
    body = cells[5]
    later = {m.group(1).upper() for m in re.finditer(r"\b(WIRED_WRITE|WIRED_READ|VERIFIED|MISSING|BLOCKED|SHELL_ONLY|NOT_AUDITED)\b", body)}
    later.discard(tok)
    neg = re.findall(r"(?:not|never|unchanged|no longer)\s+\**\s*([A-Z_]{4,})", body)
    later -= {n.upper() for n in neg}
    if later:
        print(f"L{i+1} {cells[0]:9s} token={tok:12s} body_names={sorted(later)}")
