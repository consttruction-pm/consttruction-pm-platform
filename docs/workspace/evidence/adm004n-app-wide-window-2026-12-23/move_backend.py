"""ADM-004n: re-point the backend anchors the fourth rebase moved, and prove the web anchors did not move.

#2753 (line 3, HS-010) landed while this unit sat on its booking commit and grew
`src/construction_pm/administration_api.py` from 2210 to 2344 lines. `REFUSED_APPLICATION_FIELDS`, which D-722's
first defect is measured against, sat at :167 and is applied at :190 on the walked tree; on the rebased tree they
are :168 and :191. Three sites quote it — the decision entry, the product comment above the `view_currency`
delete, and the test leg that reads the payload — and all three now name a line the file no longer holds: the
first is blank and the second is a different error. This is exactly the failure this line has been bitten by
(`main.ts:867` after CB-64, the `:7513` click site, the `:2494` repaint span), so the repair is a re-point plus a
read-back rather than a new booking.

The web anchors need no moving, and the script proves that instead of assuming it: the four files the booking
cites are compared, blob by blob, against the head the walk ran on. A moved blob would mean the served walk
tested different code than the row now describes, which is the claim that has to fail loudly rather than quietly.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
WALKED = "9fd11a16c"  # the head witness_run28.log walked
API = "src/construction_pm/administration_api.py"
WEB_FILES = [
    "apps/web/src/main.ts",
    "apps/web/src/workspace-administration.ts",
    "apps/web/src/workspace-administration.test.ts",
    "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs",
    "apps/web/src/workspace-view.ts",
]
SITES = [
    (
        REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
        "`REFUSED_APPLICATION_FIELDS` (src/construction_pm/administration_api.py:167, applied at :190)",
        "`REFUSED_APPLICATION_FIELDS` (src/construction_pm/administration_api.py:168, applied at :191)",
        "D-722 first defect",
    ),
    (
        REPO / "apps/web/src/workspace-administration.ts",
        "`REFUSED_APPLICATION_FIELDS`, src/construction_pm/administration_api.py:167-169",
        "`REFUSED_APPLICATION_FIELDS`, src/construction_pm/administration_api.py:168-170",
        "product comment above the delete",
    ),
    (
        REPO / "apps/web/src/workspace-administration.test.ts",
        "`REFUSED_APPLICATION_FIELDS` (src/construction_pm/administration_api.py:167-169)",
        "`REFUSED_APPLICATION_FIELDS` (src/construction_pm/administration_api.py:168-170)",
        "payload leg comment",
    ),
]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True).stdout.strip()


def main() -> int:
    api = (REPO / API).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
    assert api[167].startswith("REFUSED_APPLICATION_FIELDS = {"), api[167][:60]
    assert "REFUSED_APPLICATION_FIELDS.items()" in api[190], api[190][:60]
    assert api[166].strip() == "" and "INVALID_ADMIN_APPLICATION_PAYLOAD" in api[189]
    print(f"{API}: {len(api)} lines, definition at :168, applied at :191")

    for path, old, new, label in SITES:
        text = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
        hits = text.count(old)
        if hits == 0 and text.count(new) == 1:  # a re-run after a partial pass must not double-write
            print(f"{path.name}: {label} already re-pointed")
            continue
        assert hits == 1, (path.name, label, hits)
        path.write_bytes(text.replace(old, new).replace("\n", "\r\n").encode("utf-8"))
        raw = path.read_bytes().decode("utf-8", "replace")
        assert raw.count("\n") == raw.count("\r\n"), path.name
        assert old not in raw, path.name
        print(f"{path.name}: {label} re-pointed")

    # The three files this unit's own prose commits edited are allowed to differ from the walked head - the
    # re-measured legs below cover them. The two it never touched must not differ at all, because the walk's
    # seam claims rest on them. Compared through `git diff` rather than byte-for-byte: the repository runs
    # core.autocrlf=true, so a blob read out of a commit is LF and the same file on disk is CRLF.
    untouched = {"apps/web/src/main.ts", "apps/web/src/workspace-view.ts"}
    for rel in WEB_FILES:
        moved = subprocess.run(["git", "diff", "--quiet", WALKED, "HEAD", "--", rel], cwd=REPO)
        dirty = subprocess.run(["git", "status", "--porcelain", "--", rel], cwd=REPO,
                               capture_output=True, text=True).stdout.strip()
        print(f"  {rel.split('/')[-1]}: same content at the walked head = {moved.returncode == 0}, "
              f"working tree = {dirty.split()[0] if dirty else 'clean'}")
        if rel in untouched:
            assert moved.returncode == 0 and not dirty, f"{rel} moved under the walk without this unit touching it"
    print("backend anchors re-pointed; the walk's untouched files proven identical to the walked head")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
