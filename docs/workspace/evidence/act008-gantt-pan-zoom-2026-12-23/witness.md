# ACT-008 — the two Gantt timescale drags, witnessed in CI

Help v26 User Guide, "Move around a Gantt Chart", printed page 9 of 37
(`docs/reference/help/user-guide-v26/pages.txt`, the passage at lines 10908-10922):

> Drag the timescale to move through time. When you position the pointer over a major
> time unit, the pointer changes to a hand. Drag the timescale right to move backward in
> time, or left to move forward. When you position the pointer over a minor time unit,
> drag right to expand the visible area, or left to contract it.
> Tip: You can also use the horizontal scroll bar to change the displayed time period.

The harness that measures it is `apps/web/e2e/gantt-pan-zoom-v26.mjs` (15 scenarios,
`contract: cubi-gantt-pan-zoom-v26.v1`). Both CI runs are kept here as the report JSON the
verdict step read, plus what those reports recorded.

## Runs

| run | head | result |
|---|---|---|
| 51230784685 | `44741e68e68d79e18211a05832c865a83c743eef` | RED — 13 pass / 2 fail (scenarios 10 and 13) |
| 51232078813 | `4d3a6ec87c0df12f870905e06a05c1aa4d7ed799` | GREEN — `verdict=GREEN status=passed scenarios=15 pass=15 fail=0`, capturedAt 2026-12-23T02:53:25.069Z, last scenario stamp 02:54:56.592Z |

Both judged with the repository's own instrument, not a rule written for this unit:

    node docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs \
      <artifact>/apps/web/e2e/artifacts/gantt-pan-zoom-v26 --expect=<full sha>

The green run's noise counters are all zero: `exceptions=0 consoleErrors=0 apiFailures=0`,
12 screenshots, and `gitHead = testedCodeSha = 4d3a6ec87`.

## What the red run found

`10 - a wild drag of the major unit keeps following the pointer and leaves a valid window`
timed out on `WAIT_TIMEOUT: the wild gesture finished`. The drag listeners were bound to the
workspace `container`, so a `pointerup` whose target is the app's top chrome never reached
them: the board kept `data-gantt-axis-drag`, the listeners stayed attached, and the chart went
on panning under an unpressed pointer. Fixed by binding the move/up/cancel trio on `window`.
`setPointerCapture`, which the other drags in `workspace-view.ts` use, is not available to this
gesture because every accepted step rerenders the section and removing the captured node
releases the capture.

`13 - in the Persian RTL cell the hand still means the same gesture` failed with
`the window moved -9 days, the drag measures 9`. That one was this harness's own arithmetic:
the expected pan was built without the negation the backward direction needs, so the assertion
demanded a value that was simultaneously negative (the line above it) and positive. Fixed by
building it the way scenarios 03 and 05 do, from the signed travelled pixels.

## What the green run measured

From `measured-facts.txt` (gesture log and per-scenario stamps read out of the artifact):

- The seeded project's day scale draws a 73-day window over a 1600 px major row: 200 px of
  right drag = -9 days (scenario 03), and the same drag again reaches -18 (04); a left drag
  reaches +12 (05).
- Bars ride the window rather than being re-derived: A110's task bar goes 13.7% -> 26.03% for a
  12.33% shift, the progress layer shifts the same, and unclipped bars keep their width (04).
- A plain press with no travel advertises `data-gantt-axis-drag="pan"` and writes nothing (06).
- The minor-unit drag is a stretch, not a sixth level: zoom 1 -> 1.15 widens the content from
  1600 px to 1840 px while the printed tick dates stay byte-identical (07), and the same +120 px
  drag on each of the five scales lands off the documented ladder (day 1600->1760,
  week 1100->1210, month 800->920, quarter 640->768, year 520->624) (08).
- Contraction saturates at the bound: 1600 -> 1280 px at zoom 0.8, a wild drag lands exactly on
  zoom 0.5 / 800 px, and a second wild drag changes nothing (09).
- The wild pan now finishes: 0 -> -28 -> +30 days across ten pointer steps released outside the
  timescale row, window length and scale untouched, no page overflow (10).
- No schedule cell moved and no layout write was issued by any gesture: the offenders in the
  request log are the session's project-open handshake, named rather than folded in (11).
- Reload returns pan 0 / zoom 1 / the data-anchored window, and the reload leg writes nothing
  either (12).
- The fa/RTL cell keeps the same hand cursor and the same -9-day arithmetic for the same 200 px
  drag, and the minor drag still expands there (13).

## The boundary, stated rather than claimed

Help names no persistence for either gesture, and the product stores none: `ganttScale` itself is
not persisted today either. Scenario 12 therefore witnesses the *reset* — a reload returns the
window the data implies — and scenario 11 witnesses that a drag issues no layout write. This unit
does not book a persistence claim, and does not book ACT-008 as VERIFIED: the row's other clauses
(pane-aware Fit, the two scroll-sync directions, sticky headers at four viewport/locale cells)
were witnessed on 2026-12-21 heads by other harnesses, and this unit changed `renderGantt`'s
inputs, so those artifacts describe a different tree than this one.

## Carrying the certificate across the rebase

`main` advanced to `e166b8023` (#2744) while the witness ran, and the branch was rebased onto it
before landing. Every file the harness reads is byte-identical between the witnessed head
`4d3a6ec87` and the rebased head `973897bdd` — see `blob-carry.txt` — including line 5's shared
helpers `witness-boot.mjs` (`5de3d3f5`) and `preview-e2e.mjs` (`ee8aa220`), which this unit did not
edit. The delta between the two heads is #2744's five files (`users-profile-assign-v26.mjs`,
`harness-selectors.test.mjs`, `tests/test_users_profile_assign_v26.py`, `docs/deploy/PRODUCTION_VERCEL.md`)
and the register line this unit appends, none of which the harness reads.

## The second rebase: the certificate is voided, not argued

The paragraph above holds for the move to `e166b8023` (#2744). `main` then advanced again to `7adb541d4`
(#2748, #2751) before this unit landed, and #2748 is not a documentation merge: HS-009's ADM-006 fix
edits `apps/web/src/main.ts` on `main`, taking it from `cde52cea` to `1865d178` - which rewrites the copy this
branch boots from `bad4706d` to `1b2dbd68`. That file is in this harness's read
set - `gantt-pan-zoom-v26.mjs` boots the app through it, which is exactly why the twelve entries in
`blob-carry.txt` include it - so run 51232078813 measures a tree that is not the tree this unit lands on.

Nothing about the green run is withdrawn on that account: it still found and retired the stuck-gesture
defect, and its numbers are quoted where they were measured. But a register row is scored from a witness
of the landing tree, so the row returns to PARTIAL here and the same harness is dispatched again against
the rebased head. That dispatch, not this paragraph, is what books the VERIFIED status.

The rule cuts both ways and is stated for the next reader of this bundle: byte identity of the read set is
the only thing that carries a witness across a head change. A rebase that touches one file the harness
boots costs a re-run; a rebase that touches nine files none of them reads costs nothing.

## The re-walk, booked from the landing tree

Run `51241004036` was dispatched on `e9cefc7e3` - the rebased head that carries #2748's `main.ts` move -
with `harness=gantt-pan-zoom-v26.mjs`. The workflow's own gate step printed
`verdict=GREEN status=passed scenarios=15 pass=15 fail=0 gitHead=e9cefc7e3 testedCodeSha=e9cefc7e3`,
capturedAt 2026-12-23T03:49:33.320Z, finishedAt 2026-12-23T03:51:00.263Z, and `VERDICT ok artifacts=1 red=0
fixtures_skipped=0 expect=e9cefc7e3`; the same instrument run locally over the downloaded report
directory with the full `--expect` sha reproduced that line byte for byte. The report is kept here as
`witness-green-51241004036.json` and its readings as the last block of `measured-facts.txt`.

The numbers are the same as the voided run's, which is the point of re-walking rather than re-arguing:
-9 days for 200 px on a 1600 px major row over a 73-day window, +12 days to the left, A110's bar
13.7% -> 26.03%, a stretch to 1840 px at zoom 1.15 with byte-identical tick dates, the five scales at
1760/1210/920/768/624 px, contraction saturating at zoom 0.5 / 800 px, the wild pan finishing 0 -> -28 ->
+30 days, and -9 days again in the fa/RTL cell. `exceptions=0 consoleErrors=0 apiFailures=0`, 12 screenshots.

One operator note for the next dispatcher: the `harness` input is the file name with its extension.
Passing the stem makes the plan job say `HARNESS_NOT_ON_TARGET` and fail before the witness boots - run
51240697593 in this unit's history is exactly that, and it is not a red witness of anything.

## The third head move: carried, on measurement

`main` advanced once more before this unit landed, to `fd93e3ffd` (#2752, a line-3 toolbar-parity unit).
The branch was rebased onto it and the certificate carried, because the move does not touch what the walk
boots: `git diff --name-only 7adb541d4..fd93e3ffd -- apps/web/` returns nothing - #2752's five files are four
under `docs/qa/tools/v26-help-parity-audit/` plus `tests/test_toolbar_parity_check.py` - and after the rebase
`git diff --stat e9cefc7e3..<this PR's head> -- apps/web/` is empty, which is stronger than the read-set test this
bundle normally requires: the whole `apps/web` tree the harness boots, not just its twelve named inputs, is
byte-identical to the witnessed one. The blobs are listed in `blob-carry.txt` against the walked heads and
against the landing head. The distinction with #2748 is the same one stated above and is the only
rule: a head change carries on read-set identity and on nothing else, and this one carries.

## The fourth head move, and the third walk

`main` moved a fourth time under this unit before it landed: #2747 (CB-64, `714a139ea`) is a line-5 unit that
takes `apps/web/src/main.ts` from `1865d178` to `c6654d89`. That is the file this harness boots the app
through, so the rebase rewrote the branch copy from `1b2dbd68` to `ccb76fa0` and run 51241004036 became a
witness of a tree this unit does not land on. The row was voided for scoring on that measurement, exactly as
#2748 voided its predecessor, and the harness was dispatched a third time.

The other move in that window, #2752 (`fd93e3ffd`), cost nothing: `git diff --name-only 7adb541d4..fd93e3ffd
-- apps/web/` is empty, so the second green carried across it and only the third had to be re-walked. The
two are separated by the same line in `blob-carry.txt`, not by judgement.

Run `51251704818` on `e1fb45190` came back `verdict=GREEN status=passed scenarios=15 pass=15 fail=0
gitHead=e1fb45190 testedCodeSha=e1fb45190 capturedAt=2026-12-23T04:59:08.392Z`, `VERDICT ok artifacts=1 red=0
fixtures_skipped=0 expect=e1fb45190`, `WITNESS_ACCEPTABLE`, finishedAt 2026-12-23T05:00:14.558Z, 12 screenshots,
`exceptions=0 consoleErrors=0 apiFailures=0`. Its fifteen scenario id/status/name triples and its whole
gesture log are byte-identical to run 51241004036's, so the re-walk changed no reading: -9 days for 200 px
on a 1600 px major row over a 73-day window, +12 to the left, A110's bar 13.7% -> 26.03%, the stretch to
1840 px at zoom 1.15, the five scales 1760/1210/920/768/624 px, saturation at zoom 0.5 / 800 px, the wild
pan finishing 0 -> -28 -> +30 days, -9 days in the fa/RTL cell. The report is kept as
`witness-green-51251704818.json` and its readings as the last block of `measured-facts.txt`.

Three dispatches, two voided greens and one lost to a stem-instead-of-filename input: the register row, the
matrix cell and this bundle all cite `51251704818` as the certificate, because it is the only one of the three
whose read set equals the tree the row lands on.

## The fifth through ninth head moves: carried, on the same test

Two more `main` advances landed after run 51251704818 had printed its certificate, while this PR waited on its legs. #2754 (`7ae4ad628`) is line 4's Users-panel Edit half: it adds `apps/web/e2e/users-edit-save-v26.mjs` and edits `apps/web/e2e/harness-selectors.test.mjs`, so the `apps/web` tree hash moved on both sides of it: `main`'s `42c5aa7d` -> `9eb7c758`, and this branch's `bf7bc28f` -> `04e8a440` across the rebase that pulled #2754 in (and -> `972fec34` across the one that pulled #2753 in). Neither file is one of the twelve this harness boots or reads, and `git rev-parse e1fb45190:<path>` equals `git rev-parse HEAD:<path>` for all twelve on the rebased head, so the certificate carried and no fourth walk was dispatched - which is the same verdict #2752 got, and for the same reason: the tree under the gestures has to be the tree the gestures were read against, and it is.

#2755 (`14fc0095b`) is a documentation follow-up under `docs/qa/` and touches nothing under `apps/web/`, so the read set is untouched by construction. The branch was rebased onto it, and twice again after that for #2753 (`4fd098b8d`), which adds `apps/web/src/workspace-notebook.ts`, `workspace-activity-details.ts` and their tests - none of them in this set - and #2757 (`073fad7ce`), a `docs/deploy/` booking with nothing under `apps/web/` at all. Every one of those rebases re-ran the same twelve-blob test and returned zero moved entries, so the certificate never had to be walked a fourth time. A ninth move then landed in the window while this PR waited on its legs: #2758 (`7d2cbdadf`),
`feat(assistant): mount the expense writes the Expenses tab already serves`, fourteen files under
`src/construction_pm/`, `tests/` and `docs/`, with `git diff --name-only 073fad7ce..7d2cbdadf -- apps/web/`
empty. It arrived after the last rebase, so the merge base stayed `073fad7ce` and the squash tree is main's tip
plus this branch's diff rather than this head's tree: the landing check became a test instead of a construction.
Run against the merge commit `cb9baed71685f3ebf5533078df7ed178e8b44bd2`, that test returns the `e1fb45190`
column for twelve of the twelve, `main.ts` included at `ccb76fa0`; the squash's 22 files are 0 of 22 different
from the booked head `f7f590922`, and the 14 paths that do differ between that head and the landing tree are
#2758's fourteen, none of them in this set. So the ninth move carried without a fourth walk, and the register
row, the matrix cell and this bundle all rest on that read-back rather than on the rebase name.
