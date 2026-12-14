# WS-009 — RTL/LTR and locale coverage witness (2026-12-14)

Unit: WS-009 "RTL/LTR: all windows, menus, dialogs, context menus and empty/error states".
Branch `ws/ws-009-rtl`, base = main `14f229382`. Commits:
`5e924f50c` (witness routes) → `85203bebf` (claim scoping + `contentWidth`) → `693bed828` (CSS fix + pin
test + citation re-point) → `9b1c60cdc` (Gantt axis scenario L12) → `197a22b0b` (per-surface screenshot
clips) → merge of main `7bf8920ac` → `4548df403` (grow a thin-strip shot to its real surface) → merge of
main `94f8e5e9d` (second merge, CB-31) → `57948727d` (three-tier screenshot clip + `decision` in the
record) → merge of main `bda833501` (third merge, SC-27) → `1818dfeba` (the docstring's clip figures
replaced by the measured ones) → merge of main `cd93c49fb` (fourth merge, `#2457`) → `8520b75a0` (the pin
test's run attributions corrected, comment lines only) → merge of main `bddab9c65` (fifth merge, CB-33
`#2458` + `#2460`) → this docs commit.
Witness: `apps/web/e2e/localization-rtl-v26.mjs`. Harness: `node apps/web/preview-full.mjs --port 4309
--database <fresh sqlite>` on its own port and its own database; probes ran on their own ports 4314 /
4315 with their own fresh databases. This witness is not part of CI; it is run by hand and its reports
live in this directory (`run<N>/` keeps each run's own image set, because the witness also writes PNGs
flat into the evidence directory named only by the scenario — the flat copies of the last run were
deleted here after `cmp` proved all 16 byte-identical to their `run36/` twins, and the same for the
unsuffixed `witness-report.json`, which equalled `witness-report-run36.json`).

## 1. What Help v26 actually says

The matrix row is a **CUBI owner requirement, not a Help claim**. Searching the six v26 corpora:

* `right-to-left` / `RTL`: **0 hits** in all six corpora. Nothing in Help v26 requires a mirrored
  layout, a mirrored time axis, or a mirrored dialog. The direction behaviour tested here is CUBI's own
  product decision, so where CUBI's choice is visible it is recorded, not asserted against Help.
* Language preference (engineering-v26, Ch.14 "Login to Primavera P6 Professional dialog box",
  Advanced section, **corpus page index 618**, printed **page 97 of 187** — re-proven for this commit:
  the quote sits at `pages.txt:33029`, 617 form feeds precede it, and the surrounding footers read
  "Page 96 of 187" (`:33012`) and "Page 97 of 187" (`:33062`), so the offset 618 − 97 = 521 is the one
  proven over the 186 Chapter-14 pages):
  > "Language: Select the language in which to display data in menus, dialog boxes, and messages."
* The number **five** comes from engineering-v26 corpus page index 465, and it is the list of languages
  *Help* ships in, not the Login dialog's own list: *"P6 Professional Help is available in English,
  French, German, Japanese, and simplified Chinese. Selecting any other language installs Help in
  English."* Help never enumerates what the Language field offers. CUBI's
  `apps/web/src/workspace-localization.ts:16-25` declares **ten** locales (en, fa, de, zh, ar, fr, ja,
  ko, ru, tr) and the served control renders those ten. So the three numbers in circulation — Help's
  five (Help-in-English terms), the code's ten, the matrix label's "eight-language" — are not three
  measurements of one thing; that is an owner decision, recorded in §8.

What the witness therefore proves, per locale and per surface: `direction`, `mirrored`, `fits`,
`translated`, `reachable`.

## 2. Run history — every red and what it turned out to be

Runs 25-28 executed contract `localization-rtl.v1`. The claim set was bumped to `v2` in commit
`85203bebf` and to `v3` in `9b1c60cdc`; **no run ever reported `v2`** — the bump landed between
executions, so the measured sequence is v1 (runs 25-28) then v3 (runs 29-36).

| Run | Head | Contract | CSS state | Scenarios | Pass | Fail | What the failures were |
|---|---|---|---|---|---|---|---|
| 25 | `4866aa297` | v1 | pre-fix | 3 (L01-L03) | 2 | 1 | L03 `ASSERTION_FAILED: the menu popup was not present on both sides` — the harness clicked a menu that needs a real pointer sequence. |
| 26 | `4866aa297` | v1 | pre-fix | 10 | 7 | 3 | L04/L07/L09 all `WAIT_TIMEOUT: activity details dialog` — no `[data-details-form]` was ever rendered. |
| 27 | `4866aa297` | v1 | pre-fix | 11 | 8 | 3 | L04/L09 `WAIT_TIMEOUT: activity details form`; L11 `dialog overflows horizontally in rtl by 326px` — the first time the overflow was measured. |
| 28 | `5e924f50c` | v1 | **parked (pre-fix)** | 11 | 9 | 2 | L09: one Persian `span.fa` inside the preview server's own banner; L11 `dialog overflows horizontally in ltr by 337px`. |
| 29 | `9b1c60cdc` | v3 | fixed | 12 (adds L12) | 12 | 0 | clean; L11 0px both sides, L12 green on both sides. |
| 30 | `7bf8920ac` (merged) | v3 | fixed | 12 | 12 | 0 | final-head witness with per-surface screenshot clips; L06/L07 still fell back to full-viewport and collided. |
| 31 | `94f8e5e9d` (second merge) | v3 | fixed | 12 | 12 | 0 | AFTER witness on the CB-31 merged head — new served bundle, same claims, all clips distinct. |
| 32 | `94f8e5e9d` work-tree | v3 | **parked (pre-fix)** | 12 | 11 | 1 | L11 `dialog overflows horizontally in ltr by 337px` — the BEFORE pair on that same merged bundle, with `contentWidth` recorded live. |
| 33 | `57948727d` | v3 | fixed | 12 | 12 | 0 | the tiered screenshot clip on the final code head. Executed twice (`run33/` and the archived `run33.first/`): 12/12 both times, identical L11 numbers, identical served bundle `1796bf04…`. |
| 34 | `57948727d` work-tree | v3 | **parked (pre-fix)** | 12 | 11 | 1 | L11 `dialog overflows horizontally in ltr by 337px` — the matched BEFORE for run 33: same head, same witness file, same served bundle, only `styles.css` differs. |
| 35 | `cd93c49fb` (fourth merge) | v3 | fixed | 12 | 12 | 0 | the landing witness: 12/12 on the head that ships, served bundle `1796bf04…`, 0 exceptions / 0 console errors / 0 failed API calls, foreign-script scan `hits 0, skipped 7`. |
| 36 | `cd93c49fb` work-tree | v3 | **parked (pre-fix)** | 12 | 11 | 1 | L11 `dialog overflows horizontally in ltr by 337px` with the same per-table widths as runs 28/32/34 — the BEFORE half of the pair that sits on the landing head. |

Two of the three route problems were **harness problems, not product problems**, and each was fixed by
changing the witness to use the route a real operator uses:

* persona: the draft signed in as `admin`, which is not a project write role; `canWrite =
  canWriteProject(activeWorkspaceRoles)` (`apps/web/src/main.ts:5784`) with `PROJECT_WRITE_ROLES =
  [planner, projectAdmin]` (`apps/web/src/workspace-permissions.ts:25-28`). Probe runs on the served
  build: "admin" renders **zero** `[data-details-form]`, "planner" renders **four**. The witness now
  signs in as `planner`.
* row selection: synthetic `element.click()` does not select a grid row; the witness now sends real
  CDP `mousePressed`/`mouseReleased` on the visible cell and waits for `[data-detail-tab]`.
* the details pane renders **only the active tab**, and the planner tabs that carry a form are
  resources, codes (`code-definition`), expenses, issues — so `openDetailsForm()` clicks
  `[data-detail-tab="codes"]` and waits for `[data-details-form="code-definition"]`.
* L03's popup needed the menu opened through the real menubar item, not a query-and-click.

L09's remaining red in run 28 is **preview-harness chrome, not product code**:
`src/construction_pm/preview/server.py:922-958` appends a safety banner that prints
`LOCAL PREVIEW . DEMO DATA . NOT PRODUCTION` and, in the same bar,
`پیش‌نمایش محلی — دادهٔ نمایشی — محیط تولید نیست` inside
`<span class="fa" style="direction: rtl; unicode-bidi: isolate">`. Help documents no such banner and
the string exists nowhere in `apps/web`. The claim is therefore measured on the product shell with
that subtree *skipped*, and the skip is itself proven: the scan records `skipped` and asserts
`shell.skipped > 0` so the exclusion cannot be inert, plus a positive check that the harness line is
direction-isolated (`banner.direction === "rtl"`, `unicodeBidi === "isolate"`). Run 29 and run 30 both
record `shell: {hits: 0, skipped: 7}`; run 28, before the exclusion existed, records `shell: {hits: 1}`
with that single node being the banner span quoted above. No product file was edited to make L09 pass.

## 3. The defect, measured four times — runs 28, 32, 34 and 36 (CSS block parked)

Measured on the served build, both directions. `contentWidth` is the dialog's `clientWidth` (558px) and
the tables live inside its padding, so the width available to a table is 558 − 40 = **518px**;
`scrollDelta` is the frame's own `scrollWidth − clientWidth`.

| run | head / CSS | bundle | locale | dir | Workspace table | Editing table | View and schedule table | dialog `scrollDelta` | content box |
|---|---|---|---|---|---|---|---|---|---|
| 28 | `5e924f50c`, pre-fix | `be66a2b4…` | en | ltr | 518px | 698px | **855px** | **337px** | not recorded |
| 28 | `5e924f50c`, pre-fix | `be66a2b4…` | fa | rtl | 518px | 663px | **844px** | **326px** | not recorded |
| 32 | `94f8e5e9d` work-tree, pre-fix | `1796bf04…` | en | ltr | 518px | 698px | **855px** | **337px** | 558px |
| 32 | `94f8e5e9d` work-tree, pre-fix | `1796bf04…` | fa | rtl | 518px | 663px | **844px** | **326px** | 558px |
| 34 | `57948727d` work-tree, pre-fix | `1796bf04…` | en | ltr | 518px | 698px | **855px** | **337px** | 558px |
| 34 | `57948727d` work-tree, pre-fix | `1796bf04…` | fa | rtl | 518px | 663px | **844px** | **326px** | 558px |
| 36 | `cd93c49fb` work-tree, pre-fix | `1796bf04…` | en | ltr | 518px | 698px | **855px** | **337px** | 558px |
| 36 | `cd93c49fb` work-tree, pre-fix | `1796bf04…` | fa | rtl | 518px | 663px | **844px** | **326px** | 558px |

Run 32 reproduces run 28 to the pixel on a different bundle, which is the point of repeating it: the
defect belongs to the CSS, not to the build. Run 34 repeats it a third time on the *code* head
`57948727d`, which is what makes 33↔34 a matched pair rather than a comparison across commits: one head,
one witness file, one served bundle, and the parked block as the only difference (parking is
`git checkout origin/main -- apps/web/styles.css apps/web/public/styles.css`, no stash; the pair script
restores and `md5sum -c`-verifies both files afterwards, and `git status --porcelain` is empty again).
Run 36 repeats it a fourth time on the **landing head** `cd93c49fb` after the fourth merge of main, and
its numbers are the same eight figures again — 518/698/855 with 337 in ltr, 518/663/844 with 326 in rtl,
`contentWidth` 558 both sides — while run 35 on that same head with the block in place reads
518/518/518 with 0. So 35↔36 is the pair that ships, and the two merges that came between 34 and 36
changed nothing in it (each of them moves zero files under `apps/web`, §Merge ledger).
The arithmetic identity holds on both sides —
`scrollDelta = widest table − table area` (855 − 518 = 337, 844 − 518 = 326) — which is what proves the
table widths are the cause rather than a padding accident. The visible consequence for an operator is
that the Change/Help columns sit outside the frame and the dialog scrolls sideways in **both**
languages — run 27 asserted only the rtl side, its record carrying the single
`dialog overflows horizontally in rtl by 326px` error and no English scroll figure at all, so an English
frame that overflowed could pass there; run 28 asserts both sides and measures 337 in en.

**One claim in the earlier draft is retracted.** It said the content box "grew 518 → 558 because the
sideways scrollbar disappeared". Run 32 measures `clientWidth = 558` in the *parked* state too, so
nothing grew: 558 is the dialog's client width in both states and 518 is the table area inside its
40px padding. The draft took 518 from run 28, which never recorded `clientWidth` at all. The numbers in
the table above are the measured ones.

One disclosure about run 28 stays: `readDialogTables` only learned to report `contentWidth` in commit
`85203bebf`, which is *after* run 28's head `5e924f50c` (proven with `git log -S contentWidth --
apps/web/e2e/localization-rtl-v26.mjs`), so in run 28 the per-table comparison `width > contentWidth`
ran against `undefined` and was inert; its pre-fix proof there rested on the frame's own `scrollDelta`
alone. Run 32 closes that gap: same parked CSS, `contentWidth` recorded, per-table claim live.

## 4. The fix

`apps/web/styles.css` and `apps/web/public/styles.css` (byte-identical copies, work-tree md5
`78fac6880370098f88f22b3e93c220c6` on the merged head — the blob md5, with CRLF stripped, is
`0422906051bbf4abb6d298528d0afd59` — 11253 lines each, 19 insertions each) starting at
line 3754, immediately after the existing `.cp-desktop-dialog table` rule:

* `table-layout: fixed` scoped to `.cp-desktop-dialog[data-desktop-dialog="shortcuts"]` only,
* `white-space: normal; overflow-wrap: anywhere` on its `th`/`td` and on `.cp-shortcut-actions`,
* proportional column widths 42% / 30% / 17% / 11% (sum 100),
* **no physical edge is named anywhere in the block** — no `margin-left`, `padding-right`,
  `left:`/`right:`, `inset-inline`, `border-start/end`. The fix must work by symmetry, not by
  compensating one direction.

`apps/web/src/workspace-presentation-css.test.ts` pins the block ("the Keyboard Shortcuts dialog fits
its own frame in both directions"): it extracts the block by its WS-009 marker, strips comments, and
asserts the fixed layout, the wrap rules, exactly four width rules for children 1..4 summing to 100,
and the four `doesNotMatch` families above, including that no selector outside the
`[data-desktop-dialog="shortcuts"]` scope is widened.

**Negative control** (`ws009-negative-control.py`, scratch): three single-property mutants (remove
`table-layout: fixed`; change child 4 width to 21%; add `padding-right: 4px`) each turn the test red,
and the file is restored byte-exactly (md5 matched after restore). The test is not vacuous.

**Two citations this unit wrote were wrong on the landing head and are corrected here rather than left
in the history.** First, the pin test's own comment attributed the 698/855 and 663/844 measurements to
run 27 and the zero-scroll reading to run 28; the reports say run 27 recorded only the rtl assertion
(no per-table record exists in it) and run 28 is the parked BEFORE with `337px`, while run 29 is the first
AFTER with `518/518/518` and `scrollDelta 0`. The comment now names 28 and 29 and the landing pair
35/36. Second, `workspace-view.ts:6160` was the `cp-gantt-board` template on this unit's base main
`14f229382`; CB-31 rewrote that line as `const board =` and it sits at `:6286` on `cd93c49fb`, so every
reference here points at 6286 with the base line noted. Both edits are comments and prose: `md5sum`
on the two `styles.css` copies still prints `78fac6880370098f88f22b3e93c220c6` (11,253 lines each), the
19-line block is untouched, and `gates/ws009-client-m15` re-runs the client stages on the corrected head
with the same served bundle digest as runs 31-36.

## 5. The AFTER witness — runs 29, 30, 31, 33 and 35

| run | head | locale | dir | dialog width | content box | Workspace | Editing | View and schedule | dialog scroll |
|---|---|---|---|---|---|---|---|---|---|
| 29 | `9b1c60cdc` | en | ltr | 560 | 558 | 518 | 518 | 518 | **0** |
| 29 | `9b1c60cdc` | fa | rtl | 560 | 558 | 518 | 518 | 518 | **0** |
| 30 | `7bf8920ac` | en | ltr | 560 | 558 | 518 | 518 | 518 | **0** |
| 30 | `7bf8920ac` | fa | rtl | 560 | 558 | 518 | 518 | 518 | **0** |
| 31 | `94f8e5e9d` | en | ltr | 560 | 558 | 518 | 518 | 518 | **0** |
| 31 | `94f8e5e9d` | fa | rtl | 560 | 558 | 518 | 518 | 518 | **0** |
| 33 | `57948727d` | en | ltr | 560 | 558 | 518 | 518 | 518 | **0** |
| 33 | `57948727d` | fa | rtl | 560 | 558 | 518 | 518 | 518 | **0** |
| 35 | `cd93c49fb` | en | ltr | 560 | 558 | 518 | 518 | 518 | **0** |
| 35 | `cd93c49fb` | fa | rtl | 560 | 558 | 518 | 518 | 518 | **0** |

Both `scrollDelta` claims (frame) and all per-table width claims are asserted. Against run 32's parked
numbers the whole change is in one place: the three tables stop asking for more than the 518px the
dialog gives them (855 → 518 in ltr, 844 → 518 in rtl), so the frame's `scrollWidth` collapses onto its
`clientWidth` and `scrollDelta` goes 337 → 0 and 326 → 0.

**The control that isolates the CSS block.** `styles.css` is served as a sibling file, not inside the
bundle, so runs 25-30 all served the same bundle bytes: `5,432,251`, sha256
`be66a2b4933eaa21ad6a608af1fe0d46bce66259377de815b0e14e9e3d3eabfb`. Run 28 (parked) and run 29 (fixed)
therefore differ by exactly the 19-line block. The second merge brought main's CB-31 client work
(`main.ts`, `workspace-view.ts`, `workspace-dialogs.ts`, `workspace-desktop-shell.ts`, 120 new
`styles.css` lines), which **does** change the bundle: runs 31 through 36 all serve `5,457,670` bytes,
sha256 `1796bf045eb7fddd7a3de4161c425170580d2994a3b3ed1fe967d74093402e0b`. So 31↔32 is the same control
replayed on the CB-31 merged head — the merge could in principle have moved the dialog's geometry, and it did
not: run 32's parked numbers are identical to run 28's and run 31's are identical to run 29's. Run 33
changes only the screenshot helper, so its bundle is the same bytes again, which is itself the proof
that the helper touches nothing the product serves. Run 34 then parks the block on that same head and the
bundle is *still* `1796bf04…`, so 33↔34 is the pair in which nothing but the 19 CSS lines varies. The
third merge (SC-27) and the fourth (`#2457`, whose whole delta is `docs/deploy/PRODUCTION_VERCEL.md`) move
no file under `apps/web`; the client gate on `cd93c49fb` rebuilt to `5,457,670` / `1796bf04…`, and runs 35
and 36 each report that same digest in their own `servedBundle` field, so 35↔36 is the pair on the head
that lands with the same single variable. See §9.

## 6. The Gantt time axis (probes 5 and 6, scenario L12)

Probe 5 (`ws009-probe5.mjs`, port 4314) measured `.cp-gantt-board` and reported `overflowX: 0` with
ticks at x=1459 outside the board's 635px frame — which would look like unreachable content. That
reading was **wrong about the mechanism**: `apps/web/src/workspace-view.ts:6286` (`:6160` on this unit's
base main `14f229382`; CB-31 moved and rewrote the line to `const board =`) emits
`.cp-gantt-chart` **inside** `.cp-gantt-board`, `styles.css:6257` gives the board `overflow: hidden`
and `styles.css:6278` gives the chart `overflow: auto`. The board is never the scroller.

Probe 6 (`ws009-probe6.mjs`, port 4315, same served bundle) measured the chart itself:

| locale | chart dir | clientWidth | scrollWidth | overflow-x | at load | after `scrollLeft=99999` | after `scrollLeft=-99999` |
|---|---|---|---|---|---|---|---|
| en | ltr | 635 | 803 | auto | scrollLeft 0, 1/4 ticks + 3/17 bars outside | scrollLeft 168, oldest tick outside | — |
| fa | rtl | 635 | 808 | auto | scrollLeft 0, 2/4 ticks + 6/17 bars outside | scrollLeft clamps to 0 | scrollLeft −173, newest tick outside |

`--cp-gantt-content-width` is `800px` on the board, so the axis content is ~800px inside a 635px
viewport and **the overflow is scrollable, not clipped**. The measured facts:

* Every tick and bar is reachable in both directions (each end is inside the frame at one of the two
  scroll positions). No defect. Run 30 proves this on pixels as well as geometry: L12 computes which
  end is out of frame at load, scrolls to it, and asserts that the hidden end's own label is in the
  list of labels inside the frame afterwards — en reveals `Nov, Dec`, fa reveals `شهریور, مهر, آبان`.
  The scenario then captures that revealed frame (`L12-gantt-<locale>-revealed.png`).
* The board *opens* on different ends: oldest in ltr (scrollLeft 0 = inline start = left), newest in
  rtl (scrollLeft 0 in an rtl scroll box = inline start = right, Chrome's documented behaviour, and
  reaching the other extreme needs a negative scrollLeft). That is the browser's rtl scroll origin,
  not CUBI code.
* The chronology is **not** mirrored: at load in rtl the oldest tick (شهریور) is still left of the
  newest (آذر) (`firstLeft −125 < lastLeft 647`). So CUBI reads a Persian Gantt timeline left-to-right
  while everything around it is mirrored. Help v26 is silent (0 hits), so this is an owner decision. It
  is recorded as **DOCUMENTED DIVERGENCE** and asserted in L12 so that a future mirroring shows up as a
  red scenario rather than shipping unnoticed.
* The axis labels themselves are translated: en gives `Sep Oct Nov Dec` (all U+0020-U+007E) and fa
  gives `شهریور مهر آبان آذر` (each containing a Persian codepoint). L12 asserts both.

Scenario L12 asserts: the board is visible on the default Activities layout, its computed direction
flips ltr→rtl, the chart scroll box exists whenever the content is wider than the frame, some scroll
position shows the oldest tick and some shows the newest, both label sets are the expected script, the
chronology stays un-mirrored on both sides, and the reveal shot actually brought the hidden end into
the frame.

Runs 31 and 32 repeat every one of those numbers on the CB-31 merged bundle and get the same values
(chart clientWidth 635, scrollWidth 803 en / 808 fa, delta 168 / 173; at load 1/4 ticks and 3/17 bars
outside in en, 2/4 and 6/17 in fa; en reveal at `scrollLeft=99999` shows `Nov, Dec`, fa reveal at
`scrollLeft=-99999` shows `شهریور, مهر, آبان`; fa load keeps شهریور at left −125 and آذر at 647), and
runs 33 and 34 repeat them again on the code head, and runs 35 and 36 repeat them on the landing head —
the parked runs included, because the CSS block
is scoped to the shortcuts dialog and the numbers coming out identical in both states is the check that
the scope does what the pin test says it does. Run 35's own record is the one quoted above
(`observations[8].en/fa.positions[0]`: en load firstLeft 691 / lastLeft 1459, fa load −125 / 647). That is the expected result for a scenario that measures
the Gantt and nothing in the merged delta touches it — CB-31's print layer for the board is a separate
DOM subtree, and the L12 numbers being unchanged is how that is known rather than assumed.

## 7. Screenshot honesty — what changed between runs 29, 30, 31, 33, 34, 35 and 36

Run 29's image set had collisions that made frames decorative rather than evidential:
`L12-gantt-en.png` was byte-identical to `L08-grid-en.png` and the fa pair likewise (the sweep recorded
at the time counts 14 frames, 12 distinct, 2 duplicate groups — both groups are that grid-vs-gantt
identity). Both were full-viewport captures of the same window. `captureBox()` (commit `197a22b0b`,
run 30) fixed the Gantt and dialog frames, but the empty state (348×36) and the error line (348×20) were
under its 40px floor, so those two still fell back to the viewport and still collided —
md5 `33a329045cfed6990bac5542f05028dd` on both `run30/L06-empty-fa.png` and `run30/L07-error-fa.png`,
re-read from the archived set while writing this section. Commit `4548df403` grew a thin target to its
nearest ancestor of at least 260×110 and began recording every chosen region in `report.shots`. Run 31
shows that working — 8 clip records: `L06-empty-fa` → `div.cp-p6-tool-scroll` 378×543 (grew 3),
`L07-error-fa` → an unclassed `div` 348×605 (grew 1), `L11-dialog-{en,fa}` →
`dialog.cp-desktop-dialog` 560×614 (grew 0), `L12-gantt-{en,fa}` and their `-revealed` twins →
`div.cp-gantt-board` 635×339 (grew 0) — and all 16 registered frames of runs 31-36 are pairwise distinct
(`run<N>-png-md5.txt` beside each set). It also exposed the flaw in that single rule:
`L05-context-*` is a 244px-wide menu, so the ≥260×110 gate rejected it, its ancestors were all too
small, `captureBox` returned `null`, and the shot silently became a full-viewport capture of the wrong
subject — while registering nothing, so the absence was the only clue. Commit `57948727d` makes the rule
three tiers (own box when it is at least 120×40, nearest real-surface ancestor when the target is a
fragment, viewport otherwise) and writes the tier it took into `report.shots` as `decision`, so a
fallback is visible in the record rather than inferred from a missing row.

Run 33 measures that version and gets 10 clip records: `L05-context-{en,fa}` →
`div.cp-context-menu.cp-context-menu-portal` **244×474, `own-box`** (the regression is gone and the menu
is shot as itself), `L06-empty-fa` → `div.` 348×549 and `L07-error-fa` → `div.` 348×605 (both
`grown-to-ancestor`, and now distinct from each other), `L11-dialog-{en,fa}` → `dialog.cp-desktop-dialog`
560×614 `own-box`, and the four Gantt frames → `div.cp-gantt-board` 635×339 `own-box`. Run 34, with the
CSS parked, produces the *same* 10 records, which is the point: the helper's choices do not depend on the
fix being present. Runs 35 and 36 on the landing head produce those same 10 records again, down to the
pixel (`L05-context-{en,fa}` 244×474 `own-box`, `L06-empty-fa` 348×549 and `L07-error-fa` 348×605
`grown-to-ancestor`, `L11-dialog-{en,fa}` 560×614, four Gantt frames 635×339), in both CSS states. The
pair script for those runs also deletes `apps/web/e2e/artifacts/localization-rtl-v26/*.png` before each
execution, which is the class-level fix for the run-25 leak described below: an archive can then only
contain frames the witness actually wrote.

One correction belongs here. The first draft of this table counted 17 PNGs per run, and 17 distinct for
runs 31-33. The extra file was `L03-nav-menu-fa.png`, md5 `2c8202f5f0e8f32868e9ca16468a9135`, byte-identical
in every archived set from run 30 to run 34 while every other frame in those sets changed — an
artefact of run 25, which was the only run to register it, left behind in
`apps/web/e2e/artifacts/localization-rtl-v26/` and copied into each `run<N>/` by the archiving step. It
has been removed from the evidence root, the artifacts directory and every archive, and preserved as
`run25/L03-nav-menu-fa.png` with a note, so each archived set now contains exactly the frames its own
report registers (16 for runs 30-36). The distinctness claims above are the post-cleanup numbers. The
flat PNGs the witness leaves in this directory are run 36's frames; they were removed after `cmp` showed
each one byte-identical to its `run36/` twin, so the directory holds one copy per run.

| run | frames registered | frames archived | distinct | duplicate groups |
|---|---|---|---|---|
| 25 | 1 | 1 (`run25/`) | 1 | none |
| 29 | 14 | lost to run 30's overwrite | 12 (swept then) | grid-vs-gantt, en and fa |
| 30 | 16 | 16 | 15 | `L06-empty-fa` == `L07-error-fa` |
| 31 | 16 | 16 | 16 | none |
| 32 | 16 | 16 | 16 | none |
| 33 | 16 | 16 | 16 | none |
| 34 | 16 | 16 | 16 | none |
| 35 | 16 | 16 | 16 | none |
| 36 | 16 | 16 | 16 | none |

Run 29's frames are the only loss in the table, and the reason `run<N>/` archiving exists: the witness
writes PNGs flat into this directory, so run 30 overwrote run 29's set before archiving was added. The
collision itself was swept and named before it disappeared, which is why it is reported as an identity
rather than as a count the reader can re-check.

**Byte identity across runs is not evidence, and the numbers here do not rest on it.** Run 33 was
executed twice on the same head with the same CSS (the second set kept as `run33.first/`); 9 of its 16
frames differ between the two executions — `L03-nav-fa`, `L04-details-{en,fa}`, `L06-empty-fa`,
`L07-error-fa`, `L08-grid-fa`, `L11-dialog-fa`, `L12-gantt-fa`, `L12-gantt-fa-revealed` — while
every English Gantt and grid frame repeats exactly. Against that noise floor, the 33↔34 pair changes 5
frames (`L04-details-fa`, `L06`, `L07`, `L11-dialog-en`, `L11-dialog-fa`) and leaves 11 byte-identical.
The landing pair is cleaner: 35↔36 changes 3 frames — the two the fix acts on (`L11-dialog-en`,
`L11-dialog-fa`) plus `L07-error-fa` — and leaves 13 identical, and the same-head pair 33↔35, where the
CSS did not move, changes exactly 1 frame (`L04-details-fa`) and never an `L11` one. So the frames follow
the geometry claims rather than the other way round: what the pair proves is read off `report` numbers —
`dialogWidth`, `contentWidth`, per-table `width` and the frame's `scrollDelta` — which repeat exactly
across the double run and move only when the CSS block moves.

## 8. Registered gaps and owner decisions (nothing here is silently dropped)

1. **Five vs eight vs ten.** Help's five is the list of languages *Help* ships in (corpus page 465),
   `workspace-localization.ts:16-25` declares ten product locales, the matrix row label says eight. The
   witness measures the served control's own list (ten) and the expectation table only compares against
   it. Owner decision: which number is the product claim, and whether the matrix label is renamed.
2. **Gantt chronology in rtl** (§6) — DOCUMENTED DIVERGENCE, owner decides; no code changed.
3. **Fly-out menus are positioned in JS** from physical coordinates, so a mirrored fly-out cannot be
   fixed in CSS; out of scope for this unit and not asserted.
4. **The JSON textarea in Activity Details keeps a forced LTR** (`direction: ltr` by design, because
   JSON is LTR). Measured, recorded, not counted as a leakage failure.
5. **Preview banner Persian line** (§2) — harness chrome; excluded with a measured, non-inert exclusion
   (`skipped: 7`) rather than by editing the Python banner, because production does not render it.
6. **WS-009 covers the surfaces reachable from the default Activities window** plus the shell dialog,
   context menu, nav popup, empty state and error state. Windows whose content is gated behind data
   that the preview database does not carry remain uncovered by *this* witness; they are listed as
   uncovered rather than passed.
7. **No deployed-app click-through.** Production is read-only for this unit and needs the owner's test
   account, so the row cannot be VERIFIED.

## 9. Gates

### Client gates

Run by `scripts/run-ws009-client.sh` on the landing code head `cd93c49fb` (fourth merge of main, `#2457`;
`gates/ws009-client-m14/status.txt`, 16:34:41-16:42:54 UTC), all rc=0:

| stage | result |
|---|---|
| TYPECHECK (src) | rc=0, 0 ts-errors |
| TESTTSC (tests) | rc=0, 0 ts-errors |
| SRC-TESTS (node --test) | rc=0 — `tests 2253 / pass 2253 / fail 0 / skipped 0` |
| PREVIEW-TESTS | rc=0 — `tests 16 / pass 16 / fail 0 / skipped 0` |
| BUILD-TSC | rc=0, 0 ts-errors |
| BUILD-ESBUILD | rc=0 — bundle `5,457,670` bytes, sha256 `1796bf045eb7fddd7a3de4161c425170580d2994a3b3ed1fe967d74093402e0b` |

The two test halves are separate runs of separate files and are never summed. The rebuilt bundle on the
fourth-merge head is the *same bytes* the witnessed runs served (`5,457,670`, `1796bf04…`), which is the
measurement that says the last two merges moved nothing the client ships:
`git diff --name-only 8dd45cd83 1cbb18702 -- apps/web` and
`git diff --name-only 1cbb18702 8e6033e6f -- apps/web src` are both empty (14 files under `docs/`, then
one file under `docs/`), and runs 35 and 36 report that digest themselves.

The same six stages ran on the third-merge head `bda833501` (`gates/ws009-client-m13/status.txt`,
16:07:05-16:13:39 UTC) with the same six rc=0, the same `2253 / 2253 / 0 / 0`, the same `16 / 16`, and the
same bundle digest. On the second-merge head `94f8e5e9d` they ran first
(`gates/ws009-client-m12/status.txt`,
15:30:11-15:36:14 UTC) with the same six rc=0, the same `2253 / 2253 / 0 / 0`, the same `16 / 16`, and the
same bundle digest. Before CB-31, on `7bf8920ac`, the same script gave TYPECHECK rc=0, TESTTSC rc=0,
SRC-TESTS `2236 / 2236 / 0 / 0`, PREVIEW-TESTS `16 / 16`, BUILD-TSC rc=0, BUILD-ESBUILD rc=0 with bundle
`5,432,251` bytes sha256 `be66a2b4…` (`gates/ws009-client-merged/status.txt`, 15:03:10-15:12:40 UTC). The count
rose 2236 → 2253 because CB-31 brought main's own client tests; the WS-009 pin test sits inside both.

A seventh invocation ran after the citation fix (§4) and gave the same six rc=0, the same
`2253 / 2253 / 0 / 0`, the same `16 / 16` and the same bundle digest
(`gates/ws009-client-m15/status.txt`, 17:31:53-17:45:22 UTC, `5,457,670` bytes / `1796bf04…`). Its
`status.txt` prints `HEAD cd93c49fb…` because the script stamps `git rev-parse HEAD` when it *starts* and
the fix was committed at 17:41, mid-run; the tree it measured is `8520b75a0`'s, which is provable rather
than asserted — `git diff --name-only 8520b75a0 -- apps/web` prints 0 files against the work tree the run
used, and `git show 8520b75a0:apps/web/src/workspace-presentation-css.test.ts` normalises to md5
`6894ba94599575382be6e45cc5453f70`, equal to the file on disk after stripping CRLF (`core.autocrlf` is
`true` here, so a raw `md5sum` of a tracked `.ts` and of its blob differ by line endings alone; the
`styles.css` md5 quoted in §4 is explicitly the *work-tree* value for that reason). The record is labelled
with both heads instead of being quietly retitled.

The fifth merge of main, `bddab9c65` over `37eee7752` (CB-33 #2458 + the register stamp #2460), needed no
eighth gate run: `git diff --name-only 8520b75a0 bddab9c65 -- apps/web src tests` prints **0 lines** — the
six files it brought are all under `docs/` — so the bundle and every client figure above carry by input-set
identity, exactly as §5 argues for merges 3 and 4. This PR's CI does re-measure that head regardless, and
its rows are in `### PR CI` below.

`57948727d` and `1818dfeba` come after the second-merge gate and touch
`apps/web/e2e/localization-rtl-v26.mjs` only (the helper, then its docstring), and this docs commit is
markdown plus the evidence directory. `apps/web/tsconfig.json` has
`include: ["src/**/*.ts"]`, and the only reference to that file's name inside `src` is a comment
(`workspace-presentation-css.test.ts:93`), so no gate input changes and the numbers carry; runs 33 and 34
re-measure the served bundle on that head and get `1796bf04…` again, which proves it from the other side.
For the landing head the question is not carried at all — `gates/ws009-client-m14` re-ran all six stages
on `cd93c49fb` and reproduced the same six rc=0 and the same bundle digest.

### Python suite — carried, with the input-set proof

Not re-run locally. The landing head `bddab9c65` differs from main's tip `37eee7752` in five files, none
of them Python: `git diff --name-only origin/main HEAD -- '*.py'` prints **0 lines**, and the five are
`apps/web/e2e/localization-rtl-v26.mjs`, `apps/web/e2e/page-setup-v26.mjs`, `apps/web/styles.css`,
`apps/web/public/styles.css`, `apps/web/src/workspace-presentation-css.test.ts`. So the Python input set
of the landing head is byte-identical to `8e6033e6f`'s, and that head's own push CI is green with the
summary line read out of its job log — `test (3.11) 9052 passed, 25 skipped, 5 warnings, 17 subtests
passed in 495.21s (0:08:15)` (ConstructionPM CI run 49332233800, job 151804277901, read with
`gh run view --repo consttruction-pm/consttruction-pm-platform --job 151804277901 --log`;
`ws009-main-ci.txt`). `test (3.12)`, `test (3.13)`,
`postgres-sync` and the four `typecheck (apps/*)` are completed/success on both `1cbb18702` and
`8e6033e6f`. That figure is the same one `8dd45cd83` produced (`9052 / 25 / 17 in 437.30s`, run
49319438917) and it is *re-derivable* rather than merely repeated, because
`git diff --name-only 8dd45cd83 8e6033e6f -- src tests` prints 0 lines — SC-27 and `#2457` added no Python
input between them — and the same holds across the fifth merge, `git diff --name-only 8e6033e6f 37eee7752
-- src tests` printing 0 lines for CB-33 and #2460 (6 files, all `docs/`, 284+/60−). One caveat is stated
rather than glossed: the documentation commit that lands this bundle adds four `.py` probe scripts under
`docs/workspace/evidence/localization-rtl-v26-2026-12-14/probes/`, so the literal `.py` count in the delta
against main is no longer zero. They are not Python *inputs*: `pyproject.toml:28-30` sets
`testpaths = ["tests"]` and `ci.yml:50` runs a bare `python -m pytest -q` with no path arguments, which is
where `testpaths` applies, and `postgres-integration.yml:252` lists its files explicitly — none under
`docs/`. Nothing reads the acceptance matrix either: the only tracked references to
`v26-window-traceability-and-acceptance-matrix.md` are two docstring citations
(`tests/test_tracking_layout_model.py:5`, `tests/test_tracking_layout_store.py:4`) and one path string in a
registry tuple (`src/construction_pm/p6_code_reference.py:795`), so adding a §2.1 row and an evidence
directory cannot move a Python assertion. `GET
/repos/consttruction-pm/consttruction-pm-platform/actions/runs?head_sha=<sha>`
returns `total_count 0` for both of
those heads while `?branch=main` lists their runs, so the head-sha filter is an ingestion miss here and
not evidence of a missing run — the same pattern already recorded for a docs-only push. The PR's own CI
re-measures the combined tree, so no carried number is the only number on the landing head.

### Screenshot md5 sweep

Each archived set is hashed beside itself: `run30-png-md5.txt` … `run36-png-md5.txt` (and
`run33.first-png-md5.txt` for the repeat execution). Recomputed after the stale run-25 frame was purged
(§7) with `probes/ws009-sweep.cjs`, which re-reads every PNG from disk, groups equal digests, and compares
the digests against its own list file as a multiset:

| set | PNGs | distinct | list vs disk | duplicate groups |
|---|---|---|---|---|
| `run25/` | 1 | 1 | no list (single frame) | none |
| `run30/` | 16 | 15 | matches | `L06-empty-fa` == `L07-error-fa` (`33a329045cfed6990bac5542f05028dd`) |
| `run31/` | 16 | 16 | matches | none |
| `run32/` | 16 | 16 | matches | none |
| `run33/` | 16 | 16 | matches | none |
| `run33.first/` | 16 | 16 | matches | none |
| `run34/` | 16 | 16 | matches | none |
| `run35/` | 16 | 16 | matches | none |
| `run36/` | 16 | 16 | matches | none |

The first version of that comparison deduped the disk digests before comparing them to the list, so it
reported run 30 as "LIST DIFFERS (16 vs 16)" — the 16 list entries against 15 distinct disk digests. The
multiset check above is the corrected one, and a per-file pass over run 30 (each list line compared to the
same-named file) prints no mismatch and no orphan entry, so the list was always right; the script that read
it was wrong, and it is archived here in its corrected form rather than quietly replaced.

### Merge ledger

`origin/main` moved five times while this unit ran. Each merge is an automatic one (`git merge --no-ff
origin/main`, no conflict, no manual edit) and each is checked the same way: run `git merge-tree
--write-tree <branch tip> <main tip>` before merging, compare the predicted tree OID with the merge
commit's real tree, and then re-count the delta against main afterwards.

| # | Merged main | Merge commit | Predicted tree = actual tree | Files the merge brought in | Client effect |
|---|---|---|---|---|---|
| 1 | `7ecb56a1d` (RES-007/SC-26 docs, calendar overlay) | `7bf8920ac` | `99b3632a5d66aaf682f4025359d821d2d0e71367` ✓ | 40 | none observed from the served side: run 29 (pre-merge head `9b1c60cdc`) and run 30 (this merged head) both served `5,432,251` bytes sha256 `be66a2b4…` |
| 2 | `8dd45cd83` (CB-31 File ▸ Page Setup Options) | `94f8e5e9d` | `625fcbe2a08a99a339e7dba6192b1318628ce76f` ✓ | 47 | bundle moved `be66a2b4…` → `1796bf04…` (5,432,251 → 5,457,670); main also edits `apps/web/styles.css` (+120 lines after base line 11114), `apps/web/public/styles.css` and `apps/web/e2e/page-setup-v26.mjs`, all hunk-disjoint from the WS-009 block at 3754 — and the two `page-setup-v26.mjs` citations this unit re-pointed were re-verified on the merged tree (`styles.css:3815`, `styles.css:11128`) |
| 3 | `1cbb18702` (SC-27 plural citation form) | `bda833501` | `570015bdb0ca5ece70308fa48b23c91f32a14254` ✓ | 14, **all under `docs/`** | none: `git diff --name-only 8dd45cd83 1cbb18702 -- apps/web` is empty, and the rebuilt bundle is `1796bf04…` again |
| 4 | `8e6033e6f` (PRODUCTION_VERCEL register stamp, #2457) | `cd93c49fb` | `c234507ee2ed032d48e88c26c9a8daf03e5107da` ✓ | 1 (`docs/deploy/PRODUCTION_VERCEL.md`) | none: `git diff --name-only 1cbb18702 8e6033e6f -- apps/web src` is empty, and `ws009-client-m14` rebuilds the same `5,457,670` / `1796bf04…` bundle |
| 5 | `37eee7752` (CB-33 parity registers #2458 + register stamp resolution #2460) | `bddab9c65` | `9c52dbddee887b42942a2c1cbe95604ed21f0161` ✓ | 6, all under `docs/` (`fix-log-commandbar.md`, `PRODUCTION_VERCEL.md`, `help-coverage-matrix.tsv`, `help-toolbar-parity.tsv`, `help-topic-verdicts.tsv`, `toolbar-verdicts.tsv`; 284 insertions, 60 deletions) | none: `git diff --name-only 8520b75a0 bddab9c65 -- apps/web src tests` prints 0 lines, so the client bundle and the Python input set are unchanged (§Client gates, §Python suite) |

After each merge the branch's own delta against main stays exactly the five files this unit owns —
re-counted on `bddab9c65` as `apps/web/e2e/localization-rtl-v26.mjs`,
`apps/web/e2e/page-setup-v26.mjs`, `apps/web/public/styles.css`,
`apps/web/src/workspace-presentation-css.test.ts`, `apps/web/styles.css`, 0 of them `.py` — so no merge
silently swallowed or dropped a WS-009 change.

### PR CI

PR [#2459](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2459) (`main` <-
`ws/ws-009-rtl`, base `8e6033e6f`). All commit-status reads are in `ws009-pr-ci.txt`; the polling records
are `gates/ws009-ci-wait.log` (the witnessed head), `gates/ws009-ci-wait-A.log` (`8520b75a0`) and
`gates/ws009-ci-wait-M5.log` (`bddab9c65`).

On the witnessed code head `cd93c49fb`, every check run attached to the commit is green — **9 of 9
completed/success**, read at 17:37:13Z (first read 17:17:15Z, still 4 in progress): `test (3.11)`,
`test (3.12)`, `test (3.13)`, `web`, `typecheck (apps/web)`, `typecheck (apps/client-sync)`,
`typecheck (apps/desktop)`, `typecheck (apps/mobile)` and `Vercel Preview Comments`, across three workflow
runs (49345107101 Client Typecheck, 49345107319 ConstructionPM CI, 49345107360 ConstructionPM Web CI, all
`completed / success`). The PR therefore re-measures the Python legs on the combined tree, which is what the
carry paragraph above promises: the carried `9052 / 25 / 17` is not the only Python number on the landing
head. `postgres-sync` is not among the rows a `pull_request` event produces here (9 rows on this head, the
same count as the previous WS-009 PRs), so the Python legs on this PR are the three `test (3.x)` jobs plus
`web`.

After the witnessed head, this unit pushed two more heads: `8520b75a0` (6 comment lines in the pin test, no
assertion, no CSS) and the fifth merge `bddab9c65` (6 `docs/` files from main, 0 under `apps/web`, `src` or
`tests`). Both are read the same way, on the commit's own check-run list:

`8520b75a0` — **9 of 9 completed/success**, polled to the final number (`gates/ws009-ci-wait-A.log`: 8 rows
incomplete at the first poll 17:44:51Z, 0 at 17:58:47Z): `Vercel Preview Comments`, `test (3.11)`,
`test (3.12)`, `test (3.13)`, `web` and the four `typecheck (apps/*)`. The Python legs are therefore green
on the comment-fix head in its own right, not only on the witnessed head.

`bddab9c65` — **8 of 8 completed/success** (`gates/ws009-ci-wait-M5.log`: 8 incomplete at the first poll
17:47:42Z, 0 at 18:00:05Z): `test (3.11)`, `test (3.12)`, `test (3.13)`, `web` and the four
`typecheck (apps/*)`. There are 8 rows here rather than 9 because `Vercel Preview Comments` is not attached
to this commit — recorded as printed, not as a missing run to explain away.

The Vercel rows, recorded as they printed and with no code changed for them. `GET
/commits/cd93c49fb/status` reports `state: failure` from three legacy contexts:
`Vercel - cubi-web-preview` = `success` / "Deployment has completed" with a deployment URL, and
`Vercel - consttruction-pm-platform-web` plus `Vercel - consttruction-pm-platform-public` = `failure` /
"Deployment failed." with **no target URL at all**. The attribution is measured, not assumed:
`vercel ls consttruction-pm-platform-web` (account `foroughichamshir-7811`, CLI 68.7.0) shows that
project's newest deployment is **35 days old**, so neither red context produced a build object for this
head — the failure happened before a build existed, which is the account-level refusal already recorded for
PR #2398 and #2427 rather than a red compile of this delta. The live preview project, `cubi-web-preview`,
has a `● Ready` deployment created 17:13Z, inside this head's check window (checks started 17:14:26Z);
`vercel inspect` on it prints id, `target preview`, `status Ready` and the URL but no commit OID on this CLI
version, so its binding to `cd93c49fb` is by time, not by OID, and the deployment id quoted in the GitHub
status URL (`hasan-28ad/…`) is not openable by this token at all — `vercel inspect` answers "Can't find the
deployment ... under the context foroughichamshir-7811" and `--scope hasan-28ad` answers "The specified
scope does not exist". Both limits are stated instead of being smoothed over.

The same read on the two later heads changes shape, and both readings are kept. `GET
/commits/8520b75a0/status` reports `state: success` from a single context, `Vercel - cubi-web-preview` =
success with deployment id `J9jjCmCUhdAFQdzsjojpzobkRPRk` — a different object from `cd93c49fb`'s
`FCPKZ1MAvRs88gpVLHzMVxNbemNN`, so each head built its own preview rather than sharing a stale one — and the
two project contexts that were red on `cd93c49fb` are simply **absent** from this head's list, not turned
green. On the landing head, `GET /commits/bddab9c65/status` reports `state: failure` from one context whose
target URL is `https://vercel.com/foroughichamshir-7811?upgradeToPro=build-rate-limit`: Vercel naming its own
build-quota refusal, with no deployment object for that head. That is the waived row (precedent PR #2398,
#2427); no code or config was changed for it, while the eight Actions rows on the same head are green.

The head that lands is one commit past `bddab9c65`: the documentation commit that carries this bundle and
the §2.1 matrix row. It moves **only markdown, PNG and JSON, all under `docs/`** — `git diff
--name-only bddab9c65 HEAD -- apps/web src tests` prints 0 lines — so every gate figure above is carried by
input-set identity rather than re-run, and the client and Python legs are the same files that produced them.
That head's own CI rows are posted on PR #2459 rather than written here, because recording them inside this
bundle would require a further commit and the same problem one step later; the landing proof
(`scripts/ws009-landing-proof.sh`, output quoted in the PR) is run against whatever commit is main's tip at
the squash.
