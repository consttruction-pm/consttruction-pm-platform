"""ADM-004n: stamp the harness header with the walk that is being booked.

The header is the only place a reader of the instrument learns which measurement it is pinning, and it still
named run 24 on `d7a3ea9da` - the pre-rebase tree, whose carrier this unit deleted when #2748 landed. Rewritten
for run 28 at `9fd11a16c`, the head whose bundle the walk tested, and the two instrument lessons are stated as
they were measured rather than as designed: runs 26 and 27 each needed the settled read once and run 28 not at
all, and the marks that collapsed to three in run 28 came from six painted nodes. Prose only, no assertion
changed.
"""

from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
HARNESS = REPO / "apps/web/e2e/adm004n-application-wide-prefs-v26.mjs"

OLD_RUN24 = """ *   - run 24, the green walk on the merged tree at `d7a3ea9da` (run 23 was the same six on this unit's own
 *     pre-rebase capture): 19 tabs painted, no row at revision 0, one reserved PUT 0 -> 1 by
 *     `preview-admin`, the project's own guard still 0 while its General controls answered the organization's
 *     numbers, two tabs disagreeing on screen (`admin-decimals=1`, `admin-app-decimals=0`), one 409 on the
 *     wire recovering to revision 3, `menuForViewer: {trigger: false, command: false}` with read=200 and
 *     write=403, five reserved-path writes in total - each one a leg's own - one project write, sixteen
 *     reserved reads, zero other writes, zero exceptions, zero console errors,
 *     noise `{claimed: 2, unclaimed: 0, unusedClaims: 0}`. Scenario 02's paint sequence is the interesting
 *     number: `["body:application-preferences", "host:application-preferences", "body:application-preferences"]`
 *     - the body answers on both repaints, and the `host:` mark between them is the loading gap where only the
 *     window node knows the tab, which is the measurement that keeps the mirror honest.
"""

NEW_RUN28 = """ *   - run 28, the booked green walk on `9fd11a16c`, the head whose bundle it tested (`npm run build` runs
 *     first because `witness-boot.mjs` does not build, so the report's gitHead and testedCodeSha are the same
 *     commit): 19 tabs painted, no row at revision 0 behind a reply of 32 keys, one reserved PUT 0 -> 1 by
 *     `preview-admin`, the project's own guard still 0 while its General controls answered the organization's
 *     numbers, two tabs disagreeing on screen (`admin-decimals=1`, `admin-app-decimals=0`), one 409 on the
 *     wire recovering to revision 3, `menuForViewer: {trigger: false, command: false}` with read=200 and
 *     write=403, five reserved-path writes and one project write - each one a scenario's own - sixteen reserved
 *     reads, seventy-seven project reads, zero other writes, zero exceptions, zero console errors,
 *     noise `{claimed: 2, unclaimed: 0, unusedClaims: 0}`, `paintGapReads: 0`. Scenario 02's numbers are the
 *     interesting pair: six tab-carrying nodes added, collapsing to
 *     `["body:application-preferences", "host:application-preferences", "body:application-preferences"]` - the
 *     body answers on both repaints, the `host:` mark between them is the loading gap where only the window
 *     node knows the tab, and the tally is what proves the collapse was a dedupe rather than a quiet save.
"""

OLD_GAP_TAIL = """ *     `paintGapReads` so the gap stays a measurement rather than becoming something the instrument hides.
"""

NEW_GAP_TAIL = """ *     `paintGapReads` so the gap stays a measurement rather than becoming something the instrument hides.
 *     Runs 26 and 27 each needed it once and run 28 not at all, which is the shape of an intermittent repaint
 *     rather than a fixed sequence: the walk asserts the tab the product carries, not the timing of its reads.
 *     The same reruns made a second blindness visible in the marks themselves. They collapse consecutive
 *     identical values, which is right for "which tabs did the window hold, in order" and blind for "how many
 *     paints said so": run 26 recorded a single body mark where run 28 recorded three, so the leg could not
 *     tell a save that never remounted the window from one that remounted it twice and carried the tab both
 *     times. The observer now tallies every tab-carrying node it saw added (`paintedPaints`, asserted against
 *     the length of the sequence it collapses) beside the sequence.
"""


def main() -> int:
    text = HARNESS.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    for old, new in ((OLD_RUN24, NEW_RUN28), (OLD_GAP_TAIL, NEW_GAP_TAIL)):
        hits = text.count(old)
        assert hits == 1, f"{hits} matches for {old[:70]!r}"
        text = text.replace(old, new)
    for stale in ("d7a3ea9da", "run 24, the green walk"):
        assert stale not in text, stale
    HARNESS.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print("header stamped for the booked walk: run 28 at 9fd11a16c")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
