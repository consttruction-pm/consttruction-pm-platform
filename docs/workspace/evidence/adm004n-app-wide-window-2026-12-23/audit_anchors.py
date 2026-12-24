"""ADM-004n: read every source anchor the unit's two decision entries cite, and print the line it points at.

A citation that names a line the code no longer holds is the failure this line has been bitten by three times
(`main.ts:867` after CB-64, the `:7513` click site, the `:2494` repaint span), and the only check that catches it
is opening the anchor. Anchors are taken with the file they belong to: a bare `(:1234)` inherits the last file
named before it, which is how the prose writes them.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
DECISIONS = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
FILES = {
    "main.ts": REPO / "apps/web/src/main.ts",
    "workspace-administration.ts": REPO / "apps/web/src/workspace-administration.ts",
    "workspace-administration.test.ts": REPO / "apps/web/src/workspace-administration.test.ts",
    "workspace-view.ts": REPO / "apps/web/src/workspace-view.ts",
    "adm004n-application-wide-prefs-v26.mjs": REPO / "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs",
}
CACHE = {
    k: v.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n") for k, v in FILES.items()
}

text = DECISIONS.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
lines = text.split("\n")
start = next(n for n, l in enumerate(lines) if l.startswith("### D-721"))
sec = "\n".join(lines[start:])

current = "main.ts"
bad = 0
seen = []
for m in re.finditer(r"(?:apps/web/(?:src|e2e)/)?([a-z0-9.-]+\.(?:ts|mjs))|:(\d{3,4})\b", sec):
    if m.group(1):
        if m.group(1) in CACHE:
            current = m.group(1)
        continue
    n = int(m.group(2))
    src = CACHE[current]
    ok = 0 < n <= len(src)
    seen.append((current, n, ok, src[n - 1].strip()[:95] if ok else f"file has {len(src)} lines"))
    bad += 0 if ok else 1
for f, n, ok, txt in seen:
    print(("  ok " if ok else "MISS") + f" {f}:{n}  {txt}")
print(f"anchors: {len(seen)} files: {sorted({f for f, _, _, _ in seen})} missing: {bad}")
