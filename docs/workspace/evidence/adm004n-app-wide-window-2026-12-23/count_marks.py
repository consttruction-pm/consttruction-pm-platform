"""ADM-004n: let the observer's marks say how many paints they collapsed, not only which tabs they held.

Scenario 02's headline claim is that *every* window a preferences save mounted held the organization's tab.
The marks answer that by sequence, with consecutive identical values deduplicated - which is right for the
tab-value claim and blind for the count: run 26 recorded `["body:application-preferences"]` where run 24
recorded three marks, because a repaint that replaces the window's `innerHTML` re-adds a body carrying the
same tab and the dedupe drops it. So the walk could not distinguish "the save never remounted the window"
from "it remounted it three times and the tab held every time", and a claim that cannot be told apart from a
vacuity is not evidence.

This adds a tally of every window and body node the observer saw added, kept next to the deduplicated
sequence: `paintedBodies` still answers "which tabs did the window hold, in order", `paintedPaints` answers
"how many tab-carrying paints were collapsed into that sequence". Both are asserted and both are returned to
the scenario payload, so the register row can quote the number the run actually measured.
"""

from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
HARNESS = REPO / "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs"

EDITS = [
    (
        "    window.__awnBodies = [];\n",
        "    window.__awnBodies = [];\n"
        "    // The sequence above collapses repeats on purpose; this tally does not, because a repaint that\n"
        "    // re-adds a body under the same tab is invisible in the sequence and is exactly the paint the\n"
        "    // claim \"the tab held through every mount\" has to count.\n"
        "    window.__awnPaints = 0;\n",
    ),
    (
        "          for (const mark of marks) {\n",
        "          window.__awnPaints += marks.length;\n"
        "          for (const mark of marks) {\n",
    ),
    (
        "        bodies: window.__awnBodies ?? [],\n",
        "        bodies: window.__awnBodies ?? [],\n        paints: window.__awnPaints ?? 0,\n",
    ),
    (
        "  return {\n    notices: settled.notices,\n    activeTab: settled.tab,",
        "  return {\n    notices: settled.notices,\n    activeTab: settled.tab,\n    paintedPaints: settled.paints,",
    ),
    (
        '      assert(saved.paintedBodies.length > 0,\n        "the save remounted the window without the observer seeing a single paint");',
        '      assert(saved.paintedBodies.length > 0,\n        "the save remounted the window without the observer seeing a single paint");\n'
        "      assert(saved.paintedPaints >= saved.paintedBodies.length,\n"
        '        `the observer dropped more paints than it recorded: ${saved.paintedPaints} nodes seen, ${JSON.stringify(saved.paintedBodies)}`);',
    ),
    (
        "        bodiesAfterSave: saved.paintedBodies,\n",
        "        bodiesAfterSave: saved.paintedBodies,\n        paintsAfterSave: saved.paintedPaints,\n",
    ),
]


def main() -> int:
    text = HARNESS.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    for old, new in EDITS:
        hits = text.count(old)
        assert hits == 1, f"{hits} matches for {old[:70]!r}"
        text = text.replace(old, new)
    HARNESS.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{HARNESS.name}: {len(EDITS)} replacements - paints tallied beside the deduplicated marks")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
