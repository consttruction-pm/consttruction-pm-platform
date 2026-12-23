"""ADM-004n: plant a mutation, name the legs it reddens, restore byte-identically.

Each plant is worth running before the increment is committed, because each one is a claim this unit
makes that a green suite could hide as a tautology:

1. `main.ts` loses the `"application-preferences"` key. Nothing in the dialog changes, so only the census
   leg can notice - which is the whole point of writing it as a cross-file read rather than a string match
   inside the dialog's own HTML.
2. The application form's marker becomes the project form's marker (`data-admin-preferences-form`), i.e.
   the mistake the distinct marker exists to make impossible. The submit dispatch runs on `form.matches`,
   so the organization's Save would silently write the project row. Only the two legs that read the painted
   HTML catch this, because the fake host answers `matches` from the selector the leg passed rather than
   from the markup - which is why the dispatch itself is pinned by the source-census leg instead.
3. The application form renders its eight General controls under the project's field names, so a keystroke
   in one row drafts the other.
4. The organization's banner calls the project's `scopeNotice` instead of `applicationScopeNotice`, which is the
   third defect the served walk found: the organization's own tab opened by saying "This project has no Admin
   Preferences row of its own" - a sentence about a row the tab is not writing. The two functions differ by more
   than wording, so the plant has to be the call site rather than the text.
5. The project tab stops reading the tier the server named and asserts "project" instead, so an inherited row
   claims to be the project's own.
6. The organization Save stops re-reading the project row, so the dialog keeps numbers the write made stale.
7. The organization Save sends `view_currency` unchanged. A fake transport echoes whatever body it is handed,
   so only a leg that reads the payload can see the shape the reserved route refuses by name - which is the
   defect the served witness found (D:/Temp/adm004n/view_currency_probe.py: 400 with the key, 200 without).
8. `renderAppPreservingDrafts` stops asking the carrier, i.e. the pre-fix shape where only the write path hands
   the tab over. The served walk caught that as a second defect: a preferences write repaints twice, so the
   first repaint carried the tab and the second dropped it, and no leg in this file can see it because every
   one of them mounts the dialog once. The carrier itself is #2748's, so this plant measures the seam this unit
   is responsible for - that the repaint asks it at all - rather than line 3's implementation of the answer.
9. `render()` stops mirroring the tab onto the window node, leaving it only on the body the loaded branch
   paints. ADM-004n keeps that mirror on purpose: the served sampler reads a DOM fact and not main.ts's memory,
   so without it the walk cannot show that the tab survived the repaint it is there to measure.

Each plant is applied by exact-string replacement with a count check, the named legs are run, and the file is
restored from the bytes this script read - so a crash between plant and restore cannot leave the tree dirty.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
WEB = REPO / "apps/web"
MAIN = WEB / "src/main.ts"
PROD = WEB / "src/workspace-administration.ts"
TEST = WEB / "src/workspace-administration.test.ts"

PLANTS = [
    (
        "main.ts drops the tab-carry key",
        MAIN,
        '  "application-preferences",\n',
        "",
        "carry across a rebuild",
    ),
    (
        "the application form borrows the project marker",
        PROD,
        '<form data-admin-application-preferences-form class="cp-expense-fields">',
        '<form data-admin-preferences-form class="cp-expense-fields">',
        "Application-Wide Defaults tab paints|organization tab writes that row|drafts its own row|no control that could change it|keeps the dialog open",
    ),
    (
        "the application fields lose their name prefix",
        PROD,
        '      ${generalFieldsHtml(draft, disabled, "app-")}',
        '      ${generalFieldsHtml(draft, disabled, "")}',
        "organization tab paints|writes that row|drafts its own row",
    ),
    (
        "the organization's tab borrows the project's banner",
        PROD,
        "${escapeHtml(applicationScopeNotice(app.scope))}",
        "${escapeHtml(scopeNotice(app.scope))}",
        "organization tab paints|the organization's banner names the tier its own row answered",
    ),
    (
        "the project tab stops naming the tier that answered",
        PROD,
        "${escapeHtml(scopeNotice(prefs.scope))}",
        "${escapeHtml(scopeNotice(\"project\"))}",
        "numbers come from the organization|organization tab paints",
    ),
    (
        "the organization Save stops re-reading the project row",
        PROD,
        "        const projectRow = await loadPreferences(transport, context);",
        "        const projectRow = { ok: false } as const;",
        "writes that row and never the project row",
    ),
    (
        "the organization Save sends the key its row refuses",
        PROD,
        "  delete body.view_currency;\n",
        "",
        "drops the one key its row cannot carry",
    ),
    (
        "the repaint stops asking which administration tab is open",
        MAIN,
        "  preserveAdminTabAcrossRender(container);\n",
        "",
        "recaptures the tab",
    ),
    (
        "the window stops carrying its tab outside the loaded body",
        PROD,
        "    host.dataset.adminTab = state.tab;\n",
        "",
        "recaptures the tab",
    ),
]


def run(name: str) -> tuple[int, str]:
    # shell=True because `npx` is a .cmd shim on this host; the pattern is quoted so cmd keeps the `|`
    # alternation instead of reading it as a pipe.
    proc = subprocess.run(
        f'npx tsx --test --test-name-pattern "{name}" src/workspace-administration.test.ts',
        cwd=WEB,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=True,
    )
    return proc.returncode, proc.stdout + proc.stderr


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    # `py -3 mutate_dialog.py 2 "two distinct markers"` runs one plant with extra legs named, for a re-check
    # of a single claim without replanting the whole set.
    only = int(sys.argv[1]) if len(sys.argv) > 1 else None
    extra = sys.argv[2] if len(sys.argv) > 2 else ""
    plants = [
        (label, path, needle, replacement, pattern + ("|" + extra if extra else ""))
        for index, (label, path, needle, replacement, pattern) in enumerate(PLANTS, 1)
        if only is None or index == only
    ]
    originals = {entry[1]: entry[1].read_bytes() for entry in plants}
    try:
        for label, path, needle, replacement, pattern in plants:
            text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
            if text.count(needle) != 1:
                print(f"SKIP {label}: anchor x{text.count(needle)}")
                continue
            path.write_bytes(text.replace(needle, replacement).replace("\n", "\r\n").encode("utf-8"))
            code, out = run(pattern)
            lines = [
                l.strip()
                for l in out.splitlines()
                if l.strip().startswith("✖") or " tests " in l or " pass " in l or " fail " in l
            ]
            verdict = "RED" if code != 0 else "STILL GREEN - leg is vacuous!"
            print(f"{verdict}: {label}")
            for line in lines[:10]:
                print("   ", line.encode("ascii", "backslashreplace").decode())
    finally:
        for path, blob in originals.items():
            path.write_bytes(blob)
        print("restored byte-identically:", ", ".join(p.name for p in originals))
        for path in (*originals, TEST):
            print("  ", path.name, "sha", subprocess.run(
                ["git", "hash-object", "-w", str(path)], cwd=REPO, capture_output=True, text=True,
            ).stdout.strip()[:9])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
