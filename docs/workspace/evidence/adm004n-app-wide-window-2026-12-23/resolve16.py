"""ADM-004n: resolve rebase #16's collisions by union, at every stop, without losing either line's row.

Main took two landings while this PR sat open: #2782 (docs only) and #2773, line 4's row 95, which added
`admin-categories-v26` to the e2e register *and* moved four files under `src/construction_pm` - the code the served
browser boots. The register collision is therefore the same shape as every previous rebase: two lines appending
their own row at the same place, and a paste of either side deletes the other.

The rule is the one rebase #15 used, keyed by row identity instead of by line number, because a rebase shifts the
layout and a line-number edit corrupts the table: keep every HEAD-side line that is not this unit's row, and exactly
one incoming line that is. `resolve15.py` did the same for the acceptance matrix, so the matcher covers the TSV row
key, the markdown matrix row, and - for anything unexpected - a plain union with the duplicate removed. The script
refuses to guess: it fails if a hunk carries more than one of this unit's rows on either side.

Applied by: `py -3 resolve16.py` at each stop, then `git add <paths>` and `git rebase --continue`.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
LOG = Path("D:/Temp/adm004n/rebase16.log")
STEM = "adm004n-application-wide-prefs-v26"


def mine(line: str) -> bool:
    return line.startswith(STEM + "\t") or (line.startswith("|") and "ADM-004n (" in line)


def conflicted() -> list[str]:
    out = subprocess.run(["git", "diff", "--name-only", "--diff-filter=U"], cwd=REPO,
                         capture_output=True, text=True).stdout
    return [p for p in out.split("\n") if p.strip()]


def stop_head() -> str:
    # this checkout is a worktree, so .git is a pointer file and the rebase state lives under the real gitdir
    gitdir = subprocess.run(["git", "rev-parse", "--git-path", "rebase-merge/message-end"], cwd=REPO,
                            capture_output=True, text=True).stdout.strip()
    todo = REPO / gitdir
    if not todo.is_file():
        return "unknown"
    lines = [l.strip() for l in todo.read_text(encoding="utf-8", errors="replace").splitlines()]
    return lines[0] if lines else "unknown"


def resolve(path: str) -> str:
    P = REPO / path
    raw = P.read_text(encoding="utf-8", newline="")
    lines = raw.split("\n")
    out, i, hunks, markers = [], 0, 0, 0
    while i < len(lines):
        if lines[i].startswith("<<<<<<<"):
            j = i + 1
            ours = []
            while not lines[j].startswith("======="):
                ours.append(lines[j])
                j += 1
            k = j + 1
            theirs = []
            while not lines[k].startswith(">>>>>>>"):
                theirs.append(lines[k])
                k += 1
            markers += 3 + len(ours) + len(theirs)
            mine_ours = [l for l in ours if mine(l)]
            mine_theirs = [l for l in theirs if mine(l)]
            assert len(mine_theirs) <= 1, (path, len(mine_theirs))
            kept = [l for l in ours if not mine(l)] + mine_theirs
            if not mine_theirs:
                kept = ours + theirs
                seen: set[str] = set()
                kept = [l for l in kept if not (l in seen or seen.add(l))]
            assert len([l for l in kept if mine(l)]) == 1 or not mine_theirs, (path, len(mine_theirs))
            out += kept
            hunks += 1
            i = k + 1
            continue
        out.append(lines[i])
        i += 1
    text = "\n".join(out)
    assert "<<<<<<<" not in text and ">>>>>>>" not in text and "\n=======\n" not in text, path
    P.write_text(text, encoding="utf-8", newline="")
    back = P.read_text(encoding="utf-8", newline="")
    assert len([l for l in back.split("\n") if mine(l)]) <= 1, path
    return f"{path}: {hunks} hunk(s) taken by union"


paths = conflicted()
if not paths:
    print("nothing to resolve")
    raise SystemExit(0)

notes = []
for p in paths:
    notes.append(resolve(p))

subprocess.run(["git", "add", "--", *paths], cwd=REPO, check=True)
tip = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True,
                     text=True).stdout.strip()
line = (f"[{stop_head()} @ {tip}] " + "; ".join(notes) + "\n")
with LOG.open("a", encoding="utf-8", newline="") as fh:
    fh.write(line)
print(line.strip())
