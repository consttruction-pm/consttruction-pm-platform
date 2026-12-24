"""ADM-004n: repair the "eight General controls of ch. 12 printed p. 5" attribution this unit wrote.

Measured against the corpus in the tree, `docs/reference/help/engineering-v26/pages.txt`: the chunk whose footer
prints "Page 5 of 49" (PDF page 459, file lines 24791-24823) carries three General-tab procedures - the code
separator, the starting day of week, and the default activity duration with its note that a change reaches only
activities added afterwards - while the dialog's other five settings (currency, time unit, date display,
decimals, fiscal-month start) print nowhere on that page. The count of eight was never the problem: the harness's
`GENERAL_CONTROLS` holds seven pairs and the activity duration is the eighth, compared apart because it paints a
number and a unit, so one renderer paints nine inputs for eight settings, which is what the booked walk counted
(9 on the organization's tab, 10 on the project's, the extra one being `admin-password-policy`). What was wrong is
that nine places this unit introduced said the page lists all eight.

Prose only: no assertion, no selector, no behaviour changes. Every replacement is an exact string counted once,
in each file's own CRLF, and the script re-reads each file afterwards to prove the stale sentence is gone.
"""

from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
PROD = REPO / "apps/web/src/workspace-administration.ts"
TEST = REPO / "apps/web/src/workspace-administration.test.ts"
HARNESS = REPO / "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs"
DECISIONS = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
MATRIX = REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"

EDITS: list[tuple[Path, str, str, str]] = [
    (
        PROD,
        "   * The eight General controls of ch. 12 printed p. 5, painted for whichever row is being edited.\n"
        "   *\n"
        "   * Both the project tab and the application-wide tab of the same dialog show exactly these fields, and\n"
        "   * both rows are the same twenty-four columns of `project_administration_preferences`, so the markup\n"
        "   * exists once and takes the draft it edits plus a name prefix. The prefix is not decoration: the field\n",
        "   * The dialog's eight General settings, painted for whichever row is being edited.\n"
        "   *\n"
        "   * Both the project tab and the application-wide tab of the same dialog show exactly these fields - nine\n"
        "   * inputs, because the default activity duration paints a number and its unit beside each other - and\n"
        "   * both rows are the same twenty-four columns of `project_administration_preferences`, so the markup\n"
        "   * exists once and takes the draft it edits plus a name prefix. Ch. 12 printed p. 5 of 49 names three of\n"
        "   * the eight on this tab: the code separator, the starting day of week, and the default activity duration\n"
        "   * with its note that a change reaches only activities added afterwards. The other five are settings the\n"
        "   * dialog has carried since before the organization's tab existed, and no page of that chapter is claimed\n"
        "   * for them here. The prefix is not decoration: the field\n",
        "generalFieldsHtml doc block",
    ),
    (
        PROD,
        "   * The same eight General controls as the Preferences tab, pointed at the reserved row, and written\n",
        "   * The same eight General settings as the project's tab, without that tab's password-policy input, pointed\n"
        "   * at the reserved row, and written\n",
        "renderApplicationPreferences doc block",
    ),
    (
        PROD,
        "    // Both preferences forms carry the same eight General controls, so a keystroke says which row it drafts\n",
        "    // Both preferences forms carry the same eight General settings, so a keystroke says which row drafts\n",
        "input listener comment",
    ),
    (
        PROD,
        "    // Both preferences forms carry the same eight General controls, so a change says which row it drafts by\n",
        "    // Both preferences forms carry the same eight General settings, so a change says which row drafts by\n",
        "change listener comment",
    ),
    (
        TEST,
        "  // The eight General controls of ch. 12 printed p. 5, wearing the organization's numbers.\n",
        "  // The dialog's eight General settings - nine inputs - wearing the organization's numbers.\n",
        "organization tab paint leg comment",
    ),
    (
        HARNESS,
        " * The eight General controls ch. 12 printed p. 5 lists, as the dialog names them and as the DTO answers them.\n",
        " * Seven of the dialog's eight General settings, as the dialog names them and as the DTO answers them. The\n"
        " * eighth is the default activity duration, compared apart from this list because it paints a number and a\n"
        " * unit; ch. 12 printed p. 5 of 49 names that one here beside the code separator and the starting day of week,\n"
        " * and the four above it are settings the dialog carried before this tab existed.\n",
        "GENERAL_CONTROLS doc block",
    ),
    (
        HARNESS,
        " * The eight General controls as painted, compared to the row that answered.\n"
        " *\n"
        " * One function for both tabs, because the printed dialog shows the same eight fields on each and CUBI renders\n",
        " * The eight General settings as painted - nine inputs - compared to the row that answered.\n"
        " *\n"
        " * One function for both tabs, because the dialog shows the same eight settings on each and CUBI renders\n",
        "paintProblems doc block",
    ),
    (
        DECISIONS,
        "defaults that have been defined.\" Printed p. 5 of 49 lists the eight General controls the tab\ncarries. ",
        "defaults that have been defined.\" Printed p. 5 of 49 carries three of the tab's settings by name — the\ncode separator, the starting day of week, and the default activity duration with its note that a change\nreaches only activities added afterwards — and the organization's tab reaches the row with eight settings\npainted as nine inputs, the duration painting a number and its unit. ",
        "D-721 Help basis",
    ),
    (
        DECISIONS,
        "`generalFieldsHtml(draft, disabled, prefix)` paints the eight controls for both tabs — `\"\"` on",
        "`generalFieldsHtml(draft, disabled, prefix)` paints the eight settings — nine inputs — for both tabs, `\"\"` on",
        "D-721 renderer sentence",
    ),
    (
        DECISIONS,
        "selector the leg hands it instead of from the markup. Two plants measure the claim: the\n"
        "application form borrowing the project marker reddens five legs, and dropping the `app-` prefix\n"
        "reddens the three that compare the two paints and the two drafts.",
        "selector the leg hands it instead of from the markup. Two plants measure the claim on the tree this row\n"
        "is booked (`plants_run26.log`): the application form borrowing the project marker reddens two of the\n"
        "five legs that compare the two forms — the paint leg and the viewer leg — and dropping the `app-` prefix\n"
        "reddens the one of two that drafts by name.",
        "D-721 plant counts",
    ),
    (
        MATRIX,
        "joined that witnessed set with ADM-004n (`e844fd95a`, 6/6 scenarios",
        "joined that witnessed set with ADM-004n (`9fd11a16c`, 6/6 scenarios",
        "section 2 line ADM-004 walk head",
    ),
]


def main() -> int:
    for path, old, new, label in EDITS:
        text = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
        hits = text.count(old)
        assert hits == 1, f"{path.name} [{label}]: {hits} matches"
        assert "eight General controls" not in new or "eight General controls" in old, label
        text = text.replace(old, new)
        assert "controls of ch. 12 printed p. 5" not in text, f"{path.name}: attribution survived"
        path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        print(f"{path.name}: {label} re-attributed")
    for path in {e[0] for e in EDITS}:
        raw = path.read_bytes().decode("utf-8", "replace")
        assert raw.count("\n") == raw.count("\r\n"), path.name
        if path != MATRIX:  # the matrix cell is rewritten by rebook_docs.py, which runs after this script
            assert "eight General controls" not in raw, f"{path.name}: the attribution survives"
        print(f"{path.name}: still CRLF-only, {len(raw.splitlines())} lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
