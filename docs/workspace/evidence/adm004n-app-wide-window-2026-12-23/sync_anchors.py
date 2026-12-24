"""ADM-004n: re-point the four workspace-administration.ts anchors the unit's own prose repairs shifted.

`fix_cites.py` and `fix_five.py` added comment lines to `workspace-administration.ts`, which pushed everything
below them down: `applicationScopeNotice` 6443 -> 6448, the `data-admin-application-preferences-form` marker
6493 -> 6499, the window node's `host.dataset.adminTab` mirror 7465 -> 7471, and the loading branch it stays ahead
of 7466 -> 7472. `audit_anchors.py` opened each one and printed what the file actually holds, so this is measured
rather than guessed. Same failure class as the backend re-point (`administration_api.py` 167 -> 168) and the three
older bites, so the repair is again an exact-string re-point plus a read-back.

The instrument is rewritten by the same table it stamps, deliberately: `rebook_docs.py` carries these numbers in
its templates, and a re-point that lands only in the documents would make the next re-run undo it. Each pair is
applied wherever the file holds it, and every target line is opened afterwards to prove the number now names the
code it is claimed to.

One wording fix rides along. `(:8268)` follows "`workspace-view.ts:5763`" in the same sentence, so a reader
- and `audit_anchors.py`, which lets a bare `(:N)` inherit the last file named - attributes the `pendingAdminTab`
consume to the wrong file. It is main.ts:8268, so the sentence says so.
"""

from __future__ import annotations

from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
FILES = [
    REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
    REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md",
    REPO / "apps/web/src/main.ts",
    REPO / "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs",
    Path("D:/Temp/adm004n/rebook_docs.py"),
]
PAIRS = [
    ("workspace-administration.ts:7465", "workspace-administration.ts:7471"),
    ("(:7465)", "(:7471)"),
    ("workspace-administration.ts:7466", "workspace-administration.ts:7472"),
    ("(:7466)", "(:7472)"),
    ("workspace-administration.ts:6443", "workspace-administration.ts:6448"),
    ("(:6443)", "(:6448)"),
    ("marker (:6493)", "marker (:6499)"),
    ("and consumes `pendingAdminTab` (:8268)", "and main.ts consumes\n   `pendingAdminTab` (:8268)"),
    ("consumes `pendingAdminTab` (:8268)", "main.ts consumes `pendingAdminTab` (:8268)"),
]
# what each re-pointed number must be sitting on, read back out of the file after the writes
EXPECT = [
    ("workspace-administration.ts", 6448, "function applicationScopeNotice("),
    ("workspace-administration.ts", 6499, "data-admin-application-preferences-form"),
    ("workspace-administration.ts", 7471, "host.dataset.adminTab = state.tab;"),
    ("workspace-administration.ts", 7472, 'state.status === "loading"'),
    ("workspace-administration.ts", 1399, "async function saveApplicationPreferences("),
    ("main.ts", 8251, "pendingAdminTab = null;"),
    ("main.ts", 873, "ADMIN_TAB_KEYS"),
    ("main.ts", 2556, "preserveAdminTabAcrossRender"),
]


def main() -> int:
    for path in FILES:
        text = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
        moved = []
        for old, new in PAIRS:
            if old not in text:
                continue
            if new in text:  # the wrapped variant lands twice in the register's line-folded prose
                moved.append(f"{old[:28]}… already")
                continue
            text = text.replace(old, new)
            moved.append(f"{old[:22]}…->{new[-14:]}")
        if moved:
            path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
            raw = path.read_bytes().decode("utf-8", "replace")
            assert raw.count("\n") == raw.count("\r\n"), path.name
        print(f"{path.name}: {'; '.join(moved) if moved else 'nothing to move'}")

    for stale in (":7465", ":7466", ":6443", ":6493"):
        for path in FILES:
            assert stale not in path.read_text(encoding="utf-8", errors="replace"), (stale, path.name)
    print("no stale web anchor survives in any of the five files")

    for name, n, needle in EXPECT:
        src = (REPO / "apps/web/src" / name).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").split("\n")
        assert needle in src[n - 1], (name, n, src[n - 1][:80])
        print(f"  read-back ok  {name}:{n}  {src[n - 1].strip()[:70]}")
    print("ANCHORS2-DONE ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
