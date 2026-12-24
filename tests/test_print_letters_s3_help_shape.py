"""HS-017: CB-42's harness-side half - print-letters S3 asserts what Help promises, not what 2026-12-11 lacked.

`docs/workspace/evidence/cb42-print-letters-drift-2026-12-17/summary.md` measured, on 2026-12-17, that four of the
five absences the register still told the story of had been filled by product work: CB-29 brought scaling, CB-30 the
header and footer bands, CB-31 the Options tab and the tab row. The census corrected the *rows*; `print-letters-v26`
S3 went on asserting `scalingControls === 0`, `headerControls === 0`, `footerControls === 0`, `optionsControls === 0`
and `tabs.length === 0`, and CI proved the book was stale by failing there on "a scaling control exists: 1 hit(s)"
(line-5 run 51281458996, the leg HS-012 scored the row `PARTIAL` from).

So the assertions are refreshed here, and this file is the ratchet that keeps them refreshed. It reads two sources and
refuses any disagreement between them: the shipped constants in `apps/web/src/workspace-page-setup.ts`, and the
scenario text in `apps/web/e2e/print-letters-v26.mjs`. A harness that asserts a shape the product does not have is the
defect that cost this row its green leg; a product that changes shape without the harness noticing is the same defect
pointing the other way. Nothing here launches a browser - the witness for the claim is the line-5 leg booked in
`docs/workspace/evidence/line3-hs017-print-letters-s3-2026-12-24/witness.md`.
"""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[1]
HARNESS = REPO / "apps/web/e2e/print-letters-v26.mjs"
PAGE_SETUP = REPO / "apps/web/src/workspace-page-setup.ts"


def s3_body() -> str:
    source = HARNESS.read_text(encoding="utf-8")
    start = source.index('await scenario("S3"')
    end = source.index('await scenario("S4"')
    return source[start:end]


def shipped_constant(name: str) -> list[str]:
    source = PAGE_SETUP.read_text(encoding="utf-8")
    match = re.search(rf"export const {name} = \[([^\]]*)\] as const", source)
    assert match, f"{name} is no longer an `as const` array in {PAGE_SETUP.name}; this ratchet needs re-deriving"
    return re.findall(r'"([^"]+)"', match.group(1))


def test_the_stale_absences_are_gone() -> None:
    """The five readings CB-42 proved stale cannot come back, in either spelling the old scenario used."""
    body = s3_body()
    for token in (
        "audit.scalingControls === 0",
        "audit.headerControls === 0",
        "audit.footerControls === 0",
        "audit.optionsControls === 0",
        "audit.tabs.length === 0",
        "notOffered",
    ):
        assert token not in body, f"S3 still carries the pre-CB-29 reading: {token}"


def test_s3_keeps_the_one_disclosed_gap_and_names_its_owner() -> None:
    """The printer chooser is still absent (CB-42's survivor), and it stays an assertion so the row moves when it ships."""
    body = s3_body()
    zeros = re.findall(r"assert\(audit\.(\w+) === 0", body)
    assert zeros == ["printerControls"], zeros
    assert "K005" in body, "the printer absence must name the keyboard-matrix row that owns the call"
    assert "openGap" in body, "the gap belongs in the artifact the register cell quotes, not only in a comment"


def test_s3_asserts_the_shipped_control_set_by_name() -> None:
    """Presence, read as names: the scaling modes and fields, the band fields, the tab row and its panels."""
    body = s3_body()
    for token in (
        "audit.scalingModes.join",
        "pageSetupScalingPercent",
        "pageSetupFitWide",
        "pageSetupFitTall",
        "pageSetupFitTimescaleWide",
        "audit.headerFields.length",
        "audit.footerFields.length",
        "audit.optionFields.length",
        "audit.tabButtons.join",
        "audit.panels.join",
    ):
        assert token in body, f"S3 no longer asserts {token}"


def test_the_literals_s3_quotes_are_the_ones_the_product_ships() -> None:
    """The drift ratchet proper: the tab set and the scaling set the scenario demands are the exported constants.

    CB-42's census read these two arrays off the source; the scenario used to read neither. Pinning the join back to
    the export means a fifth tab, or a renamed scaling mode, refuses this test the same day it changes the dialog -
    rather than two quarters later, when a witness leg trips over an assertion nobody re-read.
    """
    body = s3_body()
    tabs = shipped_constant("PAGE_SETUP_TABS")
    scaling = shipped_constant("PAGE_SETUP_SCALING_MODES")
    assert tabs == ["page", "margins", "header", "footer", "options"], tabs
    assert scaling == ["percent", "fit-pages", "fit-timescale"], scaling
    assert f'"{"|".join(tabs)}"' in body, f"S3 does not demand the shipped tab set {tabs}"
    assert f'{"|".join(scaling)}' in body, f"S3 does not demand the shipped scaling modes {scaling}"


def test_s4_reads_ok_as_apply_and_close() -> None:
    """The second stale reading, which S3's refusal had hidden for thirteen days.

    `waitReopened` after OK was written against the product before main.ts:6367 stopped reopening the dialog on a
    non-keepOpen submit ("reopening here undid OK ... which is why OK looked ineffective"). Help p.111 gives the
    keep-open behaviour to Apply - "Click to see your selections without closing this dialog box" - so OK closing is
    the shipped, Help-shaped contract, and the read-back belongs behind the menu row that raises the dialog again.
    Default is the exception the shell still reopens (workspace-desktop-shell.ts:3954 passes keepOpen), so S7's
    `waitReopened` stays and this test refuses only the OK path.
    """
    source = HARNESS.read_text(encoding="utf-8")
    s4 = source[source.index('await scenario("S4"') : source.index('await scenario("S5"')]
    assert "waitClosed(page)" in s4, "S4 must prove OK closes the dialog rather than assume it stays open"
    assert "waitReopened" not in s4, "S4 waits for a dialog the product has already closed"
    assert 'await openByChord(page, "u")' in s4, "S4 must read the stored paper back through Help's own path"
    assert "closedAfterOk" in s4, "the artifact has to carry the close, not only the comment"
    s7 = source[source.index('await scenario("S7"') : source.index('await scenario("S8"')]
    assert "waitReopened(page)" in s7, "Default keeps its reopen (workspace-desktop-shell.ts:3954); S7 must not lose it"


def test_every_tab_is_pressed_not_only_present() -> None:
    """A tab row that switches nothing is the CB-37 class of defect, so S3 clicks each tab and reads the panel back."""
    body = s3_body()
    assert "for (const tab of audit.tabButtons)" in body, "S3 stopped walking the tabs"
    assert "openPageSetupTab(page, tab)" in body
    assert 'openPageSetupTab(page, "page")' in body, "S3 must leave the dialog on the tab the later scenarios read"
    helper = HARNESS.read_text(encoding="utf-8")
    start = helper.index("async function openPageSetupTab")
    window = helper[start : start + 2200]
    for token in ['[data-page-setup-tab="', "data-page-setup-panel", "aria-selected", "getClientRects()"]:
        assert token in window, f"openPageSetupTab no longer reads {token}"
