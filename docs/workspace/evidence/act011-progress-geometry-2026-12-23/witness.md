# ACT-011 - the progress classification read back out of the drawing, and both overlay witnesses moved onto CI artifacts

Unit: matrix line 52 (`ACT-011`), Help v26 *Customize Data Date Line* / *Progress Line* and the
baseline/critical display it shares with the Bars dialog. Branch
`line2/act011-progress-line-geometry-2026-12-23`, booked heads `5e52a627f` (the overlays harness) and
`38d3f4400` (the baseline harness), sitting directly on `fc2b69f64` - ACT-009's squash.

## What the last row said was missing

The 2026-12-21 row for this line (`### 2.1`, line 222 of the matrix) named two residuals rather than one. The
baseline clause was the visible one: scenario 05 "proves only that baseline bars remain absent and honest when no
baseline dates exist, so the row's positive 'baseline bars draw from the stored baseline activity windows' is not
asserted by any browser scenario on this head". The second was quieter and is what this unit set out to close:
"the progress-point classification (behind/on/ahead of the line) rests on `workspace-activity-gantt.test.ts`
alone".

Measured against the renderer, that second clause was half true and the true half was worse than the row admitted.
`workspace-view.ts:7718-7733` computes one point per activity row as `bar.leftPercent + bar.widthPercent * share`,
classifies it with `progressPointRelation` (`workspace-gantt.ts:784`, tolerance
`(86_400_000 / rangeMs) * 100 * 0.5`, i.e. half a day), and emits **only three aggregate counters** on the SVG
layer - `data-gantt-progress-behind / -on / -ahead`. The points themselves are segments of a single path `d`
attribute; there is no per-point element and no per-point class. So the existing browser legs, which counted
`is-behind` / `is-on` / `is-ahead`-shaped claims by reading those attributes back, were reading the renderer's own
summary, not a drawing. A leg that asks the layer how many points it classed behind and is told a number is not
evidence that the points were drawn there.

## What leg 08 does

`apps/web/e2e/activity-gantt-overlays-v26.mjs` gained a `progressGeometry()` reader and scenario 08: it parses the
path's `M/L x y` pairs against the layer's `viewBox` (0..1000), reads the Data Date line's own `style.left`, and
derives the tolerance from painted tick spacing (`dayPercent / 2`) rather than from `rangeMs`, so the three
renderer outputs - path, line, ticks - are the inputs. It then re-classifies every point and requires the
recomputed tally to equal the declared aggregate: `points == behind + on + ahead`, and each of the three equal to
its attribute. Because `ganttRound` keeps two decimals, a point sitting within 0.05% of a band edge could be
rounded across it, so the leg first refuses any such point, then asserts the fixture straddles the date
(behind >= 3, ahead >= 5, min x < line < max x) and that nothing was written.

Run 51303228378 on `5e52a627f` returned `verdict=GREEN status=passed scenarios=8 pass=8 fail=0
gitHead=5e52a627f testedCodeSha=5e52a627f capturedAt=2026-12-23T09:58:22.031Z` with `VERDICT ok artifacts=1 red=0
fixtures_skipped=0`, and leg 08 recorded: 14 points, line at 28.77%, day 1.37%, tolerance 0.685%,
**4 behind / 0 on / 10 ahead**, leftmost 1%, rightmost 98.63%, zero exceptions, console errors or API failures,
7 screenshots. The 28.77% and the 14 points agree with the independent 2026-12-21 reading of the same fixture
("the line sits at 28.8% ... enabling the progress line draws 14 points") from a head eight weeks of merges
earlier.

**What it does not witness, said plainly.** `on` came back 0 of 14: no progress point in this fixture falls within
half a day of the line, so the leg proves the on-class is honestly empty and never proves a point classified `on`.
And the leg still takes the line's position from the painted element rather than recomputing the Data Date percent
from `schedule_options.data_date` and the visible window; legs 01-03 own that half. Both limits are recorded in
`measured-facts.txt` under "what leg 08 does NOT witness".

The leg's first title - "each drawn point sits on the side of the line its own class claims" - was wrong in a way
this record should not launder. There are no per-point classes. It is renamed to "the drawn path's own coordinates
reproduce the layer's behind/on/ahead counts", and because renaming changes the harness bytes, the green run that
had just booked it (51301376724 on `38d3f4400`) was voided and re-taken as 51303228378. Its report is kept in this
bundle as `voided-by-leg-08-rename-51301376724.json`.

## Why the first pair of witnesses was voided, measured

The branch was cut from `4ad3dc99a`. While its first witnesses ran, #2763 (ACT-009) landed as `fc2b69f64` and
#2756 (line 5's identity environments) landed before it, so `workspace-view.ts`, `workspace-dialogs.ts`,
`workspace-presentation.ts`, both stylesheet copies and `preview-e2e.mjs` all moved underneath the branch: six of
the twelve read-set paths differ between `40134b3e9` and the rebased tree, table in `blob-carry.txt`.
`workspace-gantt.ts` - the file the new leg actually tests - did not move, and neither did either harness. That is
exactly the situation in which a carry is usually argued rather than measured, so it was measured instead: both
harnesses were re-dispatched on the rebased head. Runs 51301376724 / 51301384749 (8/8, 11/11, both stamping
`gitHead=testedCodeSha=38d3f4400`) are what the rows first cited; after the rename above the overlays row moved to
51303228378 on `5e52a627f`, and the baseline row stayed on 51301384749 because the eleven paths it reads are byte-identical
between `38d3f4400` and `5e52a627f` - the rename commit touches one file, which the baseline harness neither boots nor
imports.

The voided pair at `40134b3e9` (51298396484, 51298677792) is in this bundle under
`voided-at-moved-readset-*.json` rather than deleted: they are a true record of what those harnesses did on that
tree, and a reader checking whether the re-dispatch changed any reading needs both.

## The two register rows, and the stale one this unit found

Neither row was typed. Both came from downloaded artifacts through
`docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs --apply` after `activity-gantt-overlays-v26`
was added to that instrument's `HARNESS` list - an unlisted spec is skipped quietly, which is the failure mode the
list exists to refuse. `CB53_SYNC_CONTROL=1` on both inputs refused all 8 planted falsifications.

`activity-gantt-overlays-v26` was VERIFIED before this unit with `passed=1 failed=0 scenarios='0+1-1'`, while its
own note quoted "7/7 scenarios passed" from `logs/localewave3-activity-gantt-overlays-v26.log` at "head c6a2098
(205 files dirty in the worktree)" and `evidence_source = spec re-run (isolated runtime)`. The counters and the
note disagreed with each other and neither was an artifact. It now reads 8+0-8 from run 51303228378.
`activity-baseline-v26` was VERIFIED on CI run 50961327707 at `58bc5f3a6`; roughly eighty main commits and a moved
read set later it is re-sourced from 51301384749, and the 2026-12-21 baseline residual is closed on the current
tree: 13 stored windows come back as 13 aligned bars after reload, the Layout Options toggle hides and restores
all 13, the hidden state travels with the saved layout, and Summary > Display Dates paints
`['2026-09-22', '2026-09-24']` for A110 exactly as stored.

## Census and gates

Measured on this tree after this unit's row: register 133 data rows, 137 `*-v26.mjs` harnesses under
`git ls-files apps/web/e2e`, `CI_CERTIFIABLE` 29 entries, section 2.1 264 date-led rows including this one.
`node --test e2e/harness-selectors.test.mjs` 46/46; the five gate files under pytest are 48 passed. Matrix line 52
stays `WIRED_WRITE`: this unit changed no product file (`git diff --name-only fc2b69f64..5e52a627f -- apps/web/src` is
empty), and the cell's remaining clauses - per-point `on` classification in the browser, the progress-line
legend/visibility toggles beyond what legs 01-04 read - are not closed here.
