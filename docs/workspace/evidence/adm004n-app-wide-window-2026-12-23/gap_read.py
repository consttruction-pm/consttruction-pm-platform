"""ADM-004n: make the harness's post-write reads tolerate the remount gap run 25 fell into.

Run 25 (D:/Temp/adm004n/witness_run25.log) aborted in scenario 02 at the read taken right after
`saveAdminForm` returned: `after the rebuild the tab painted the wrong form: app=false project=false`. The
settle loop that precedes that read ends only on five samples where the form is present, so the read is not
looking at a lost tab, it is looking at the *second* of the two background reads a preferences write queues
resolving after that quiet, i.e. at the loading branch (workspace-administration.ts:7466) where the window
paints a panel with no `[data-admin-body]` at all.

The repair is a settled read, not a longer sleep: wait for either form to exist, then evaluate the same
`paintedState`. Waiting for "either" rather than "the expected one" is deliberate - a tab that paints the
wrong row still answers, and the scenario's own assertion is what fails. A read that had to wait is counted
into the report (`paintGapReads`) so the gap stays a measurement instead of becoming something the instrument
hides. Applied with exact-string replacements and count checks, in the file's CRLF.
"""

from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
HARNESS = REPO / "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs"

AFTER_PAINTED_STATE = """  };
})()`;

/** A row read over the page's own session, in the DTO's own names. */"""

HELPER = """  };
})()`;

/** True once the window is showing a preferences form rather than a repaint's loading panel. */
const FORM_PAINTED = `Boolean(document.querySelector("[data-administration-page] [data-admin-application-preferences-form]"))`
  + ` || Boolean(document.querySelector("[data-administration-page] [data-admin-preferences-form]"))`;

/** Reads that found the window mid-repaint and had to wait for it to land. Reported, not swallowed. */
let gapReads = 0;

/**
 * `paintedState` taken once the window has a form on screen, with the waits counted.
 *
 * Found on run 25, not on run 24: the read immediately after `saveAdminForm` answered `app=false
 * project=false`, because a preferences write queues two background reads (main.ts:8231, :8245), each one
 * repaints through `renderAppPreservingDrafts` (:2533), and the second can resolve after the five quiet
 * samples the settle loop measures. In that instant the window is in its loading branch
 * (workspace-administration.ts:7466) and no `[data-admin-body]` exists to hold a form. The observer's marks
 * for the same save still show the tab on every paint, so the gap is the sampler's problem and not the
 * product's. A read that finds nothing therefore waits for either form and reads again; a read that finds
 * the window never painting one hands the empty state back so the scenario's own assertion still says what
 * is missing, with its own dump.
 */
async function readSettledPaint(page, label) {
  const state = await page.evaluate(paintedState);
  if (state.appForm || state.projectForm) return state;
  gapReads += 1;
  const landed = await page
    .waitFor(FORM_PAINTED, `${label} painting one of its forms after its repaint`, 20000)
    .then(() => true, () => false);
  return landed ? page.evaluate(paintedState) : state;
}

/** A row read over the page's own session, in the DTO's own names. */"""

EDITS = [
    (AFTER_PAINTED_STATE, HELPER),
    ('      const tabs = await page.evaluate(paintedState);',
     '      const tabs = await readSettledPaint(page, "the window as first opened");'),
    ('      const painted = await page.evaluate(paintedState);\n      assert(painted.appForm === true,',
     '      const painted = await readSettledPaint(page, "the organization\'s tab after its click");\n      assert(painted.appForm === true,'),
    ('      const drafted = await page.evaluate(paintedState);\n      assert(drafted.appControls.find((f) => f.name === "admin-app-decimals")?.value === writtenDecimals,',
     '      const drafted = await readSettledPaint(page, "the organization\'s form after the typing");\n      assert(drafted.appControls.find((f) => f.name === "admin-app-decimals")?.value === writtenDecimals,'),
    ('      const repainted = await page.evaluate(paintedState);',
     '      const repainted = await readSettledPaint(page, "the organization\'s form after the rebuild");'),
    ('      const reloaded = await page.evaluate(paintedState);',
     '      const reloaded = await readSettledPaint(page, "the organization\'s form in the reloaded document");'),
    ('      const painted = await page.evaluate(paintedState);\n      assert(painted.activeTab === "preferences",',
     '      const painted = await readSettledPaint(page, "the project tab in the reloaded document");\n      assert(painted.activeTab === "preferences",'),
    ('      const drafted = await page.evaluate(paintedState);\n      assert(drafted.projectControls.find((f) => f.name === "admin-decimals")?.value === mine,',
     '      const drafted = await readSettledPaint(page, "the project form after the typing");\n      assert(drafted.projectControls.find((f) => f.name === "admin-decimals")?.value === mine,'),
    ('      const painted = await page.evaluate(paintedState);\n      const orgRow = await readRow(page, APP_PATH);',
     '      const painted = await readSettledPaint(page, "the organization\'s tab beside the project\'s row");\n      const orgRow = await readRow(page, APP_PATH);'),
    ('      const back = await page.evaluate(paintedState);',
     '      const back = await readSettledPaint(page, "the project tab after the switch back");'),
    ('      const held = await page.evaluate(paintedState);',
     '      const held = await readSettledPaint(page, "the organization\'s tab before the out-of-band write");'),
    ('      const recovered = await page.evaluate(paintedState);',
     '      const recovered = await readSettledPaint(page, "the organization\'s tab after the conflict");'),
    # the anchors the second rebase moved, which point_citations.py did not reach
    ('that tab is in `ADMIN_TAB_KEYS` (:867).', 'that tab is in `ADMIN_TAB_KEYS` (:873).'),
    ('*     workspace-administration.ts:7513), and so does', '*     workspace-administration.ts:7548), and so does'),
    ('(`workspace-administration.ts:7513`), so between the click and', '(`workspace-administration.ts:7548`), so between the click and'),
    ('row (workspace-administration.ts:7513 on the tab click', 'row (workspace-administration.ts:7548 on the tab click'),
    # the gap the instrument now measures, booked as the run-25 lesson
    (' *   - arriving on the organization\'s tab reads its row',
     ' *   - run 25 reddened this harness and not the product: the read taken right after `saveAdminForm`\n'
     ' *     returned found no form at all (`app=false project=false`) on the assertion run 24 had passed, because\n'
     ' *     the second of the two background reads above can resolve after the five quiet samples the settle loop\n'
     ' *     measures - the window is then in the loading branch (:7466), where no `[data-admin-body]` exists,\n'
     ' *     while the observer\'s marks for the same save still name the organization\'s tab on every paint. Every\n'
     ' *     post-interaction read now goes through `readSettledPaint`, which waits for *either* form before\n'
     ' *     reading the same `paintedState`, and the reads that had to wait are counted in the report as\n'
     ' *     `paintGapReads` so the gap stays a measurement rather than becoming something the instrument hides.\n'
     ' *   - arriving on the organization\'s tab reads its row'),
    ('      report.scenarios = scenarios;',
     '      report.paintGapReads = gapReads;\n      report.scenarios = scenarios;'),
    ('      log(`noise: ${JSON.stringify(attribution)}`);',
     '      log(`noise: ${JSON.stringify(attribution)}`);\n      log(`post-write reads that landed in a repaint gap: ${gapReads}`);'),
]


def main() -> int:
    text = HARNESS.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    for old, new in EDITS:
        hits = text.count(old)
        assert hits == 1, f"{hits} matches for {old[:70]!r}"
        text = text.replace(old, new)
    assert "page.evaluate(paintedState)" in text, "the helper's own read disappeared"
    assert text.count("await readSettledPaint(page,") == 11, text.count("await readSettledPaint(page,")
    HARNESS.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print(f"{HARNESS.name}: {len(EDITS)} replacements, 11 settled reads, helper inserted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
