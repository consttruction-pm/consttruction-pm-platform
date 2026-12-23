"""ADM-004n: re-point the main.ts / workspace-view.ts anchors that #2749's merge moved.

The fifth rebase brought `cb9baed71` (line 2 / ACT-008, #2749) under this branch, and `git diff --stat` between the
pre-rebase head and the rebased one shows the single file it touched that this unit cites: `apps/web/src/main.ts`
grew seventeen lines - two in the import block, fifteen more in the Gantt axis handler - so every anchor below the
import block slid. `workspace-view.ts` grew by a hundred and nine, which is why the window-node cite reads wrong
now. This is the same failure class as the three earlier bites, so it is measured the same way: each old number is
opened at the old head to confirm it named the claimed code, each new number is opened at the rebased head to
confirm it still does, and both directions are printed.

Measured offsets, from `grep` of the symbols rather than arithmetic on the diff:

    ADMIN_TAB_KEYS                873 -> 875    (+2, above the Gantt hunk)
    renderAppPreservingDrafts    2533 -> 2535   (+2)
    preserveAdminTabAcrossRender 2556 -> 2558   (+2, the call site, not the 934 definition)
    loadActiveActivityDurationDefault (the queued read)   8231 -> 8248   (+17)
    loadActiveOnlineHelpPreference    (the queued read)   8245 -> 8262   (+17)
    pendingAdminTab = null                8251 -> 8268   (+17)
    loadActiveActivityDurationDefault     8604 -> 8621   (+17)
    loadActiveOnlineHelpPreference        8678 -> 8695   (+17)
    workspace-view.ts administration window body   5654 -> 5763

Every pair keeps the digit count, so the repair cannot move a line in the files it stamps - which is the property
that makes it safe to run after the walk rather than before it. One more number is wrong for a different reason:
`:7515` in the harness cites the body's `data-admin-active-tab`, which this unit's own comment lines pushed to 7521
while the re-point of 7465/7466 stopped at those two - the fourth time an anchor of mine was left an approximation.
The rest of the `workspace-administration.ts` anchors (1399, 1418, 6448, 6499, 7471, 7472, 7480) sit in a file
#2749 did not touch, so they are re-read rather than re-pointed.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
SRC = REPO / "apps/web/src"
OUT = Path("D:/Temp/adm004n")
OLD = "463e93c5f"
PAIRS = [
    ("workspace-view.ts:5654", "workspace-view.ts:5763"),
    (":873", ":875"),
    (":2533", ":2535"),
    (":2556", ":2558"),
    (":8231", ":8248"),
    (":8245", ":8262"),
    (":8251", ":8268"),
    (":8604", ":8621"),
    (":8678", ":8695"),
    (":7515", ":7521"),
]
FILES = [
    REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
    REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
    REPO / "apps/web/src/main.ts",
    REPO / "apps/web/src/workspace-administration.ts",
    REPO / "apps/web/src/workspace-administration.test.ts",
    REPO / "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs",
    OUT / "rebook_docs.py",
    OUT / "sync_anchors.py",
]
# (file, line, what the prose says is there) for every anchor this unit books, at the head being booked now
EXPECT = [
    ("main.ts", 875, "const ADMIN_TAB_KEYS"),
    ("main.ts", 2535, "function renderAppPreservingDrafts("),
    ("main.ts", 2558, "preserveAdminTabAcrossRender(container);"),
    ("main.ts", 8248, "void loadActiveActivityDurationDefault("),
    ("main.ts", 8262, "void loadActiveOnlineHelpPreference("),
    ("main.ts", 8268, "pendingAdminTab = null;"),
    ("main.ts", 8621, "async function loadActiveActivityDurationDefault("),
    ("main.ts", 8695, "async function loadActiveOnlineHelpPreference("),
    ("workspace-view.ts", 5763, "data-administration-page"),
    ("workspace-administration.ts", 1399, "async function saveApplicationPreferences("),
    ("workspace-administration.ts", 1418, "view_currency"),
    ("workspace-administration.ts", 6448, "applicationScopeNotice"),
    ("workspace-administration.ts", 6499, "data-admin-application-preferences-form"),
    ("workspace-administration.ts", 7471, "host.dataset.adminTab = state.tab;"),
    ("workspace-administration.ts", 7472, 'state.status === "loading"'),
    ("workspace-administration.ts", 7480, "const body ="),
    ("workspace-administration.ts", 7521, "data-admin-active-tab"),
]
STALE = [old for old, _ in PAIRS]


def read(rel: str) -> list[str]:
    return (SRC / rel).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")


def at(ref: str, rel: str, n: int) -> str:
    out = subprocess.run(["git", "show", f"{ref}:apps/web/src/{rel}"], cwd=REPO, capture_output=True,
                         text=True, encoding="utf-8", errors="replace").stdout.replace("\r\n", "\n").split("\n")
    return out[n - 1].strip() if 0 < n <= len(out) else "<past end>"


def main() -> int:
    print("old head, old number -> what it named")
    for rel, old, new in [("main.ts", 873, 875), ("main.ts", 2533, 2535), ("main.ts", 2556, 2558),
                          ("main.ts", 8231, 8248), ("main.ts", 8245, 8262), ("main.ts", 8251, 8268),
                          ("main.ts", 8604, 8621), ("main.ts", 8678, 8695),
                          ("workspace-view.ts", 5654, 5763)]:
        o, n = at(OLD, rel, old), at("HEAD", rel, new)
        assert len(str(old)) == len(str(new)), (old, new)
        print(f"  {rel}:{old}  {o[:56]}\n  {rel}:{new}  {n[:56]}")

    for path in FILES:
        text = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
        moved = []
        for old, new in PAIRS:
            hits = len(re.findall(re.escape(old) + r"(?!\d)", text))
            if not hits:
                continue
            text = re.sub(re.escape(old) + r"(?!\d)", new, text)
            moved.append(f"{old}->{new} x{hits}")
        path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        raw = path.read_bytes().decode("utf-8", "replace")
        assert raw.count("\n") == raw.count("\r\n"), path.name
        print(f"{path.name}: {'; '.join(moved) if moved else 'nothing to move'}")

    for path in FILES:
        text = path.read_text(encoding="utf-8", errors="replace")
        for old in STALE:
            assert not re.search(re.escape(old) + r"(?!\d)", text), (old, path.name)
    print("no superseded number survives in the documents, the sources, the harness or the instruments")

    for name, n, needle in EXPECT:
        src = read(name)
        assert needle in src[n - 1], (name, n, needle, src[n - 1][:80])
        print(f"  read-back ok  {name}:{n}  {src[n - 1].strip()[:64]}")
    print(f"anchors: {len(EXPECT)} files: {sorted({e[0] for e in EXPECT})} missing: 0")
    print("ANCHORS3-DONE ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
