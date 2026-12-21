# WS-010 — workspace theme and status-colour semantics (line 5, 2026-12-21)

Help basis: `engineering-v26`, Workspace themes — the six skins the View menu offers, and the
rule that a theme changes colour without changing meaning. Nothing in Help asks for a specific
ratio; the floor used here is WCAG 2.1 AA (4.5:1 body text, 3:1 large text and UI boundaries),
which is the standard the rest of the V26 audit measures chrome against.

## What the unit claims

Switching skin repaints tokens only, and every piece of text the served page paints stays
readable on the surface it actually sits on. Twelve scenarios in
`apps/web/e2e/workspace-theme-contrast-v26.mjs`:

| id | claim |
|---|---|
| 00 | the served page boots on Classic and the picker offers exactly the six registry skins |
| 01 | the View menu carries the six skins and marks the active one three ways |
| 02 | each skin is reachable from the View menu and leaves the documented token triple |
| 03 | switching skins changes tokens only: planted DOM identity survives the walk |
| 04 | the served stylesheet carries a palette block for exactly the five layered skins |
| 05 | every skin keeps its served text at WCAG AA against the surface it paints on |
| 06 | boundaries, icons and the active tab clear 3:1 on every skin |
| 07 | status signals stay visible and distinct on light and dark skins |
| 08 | bar state survives without colour: kind, shape and title text carry it |
| 09 | the picker and the menu share one state, and the menu-wins staleness is bounded |
| 10 | every skin label is localized under fa and tr falls back to English |
| 11 | the chosen skin survives a reload and Classic leaves no surface attribute |

The scenario wrapper stops the run at the first failed scenario, so a witness reports the scenarios
it reached: the first five CI runs in `verdicts.txt` below executed 00-05 and record `scenarios=6`, and
the sixth reached 06 and records `scenarios=7 pass=6 fail=1`. Inside a scenario the same rule holds per
skin, which is why graphite was the only skin measured in scenario 06.

## Why the register row needed re-measuring

The previous row modelled the six palettes from the stylesheet. Modelling cannot see a cascade
miss: the sheet declares a dark titlebar bar for every layered skin and the P6 workbench block
paints `#111` ink for a white bar, and the two met in the browser, not in the file. The harness
now walks the served DOM (`getComputedStyle`) and grades each sampled element against the worst
surface in its own paint chain, so a repaint that forgets its ink goes red.

Six CI runs have been dispatched so far, and each one is a real verdict rather than a step:

`verdicts.txt` carries them, six in all. The short version: run 50775368243 failed on the instrument (the
sweep sampled fewer pairs than its own floor assumed, so the floor was taken from the measured
page instead of an assumed one); run 50777725978 failed on the product but named only `CUBI<1.26`,
which is not an actionable diagnosis, so the harness was made to report element, container, CSS
colour, painted ink and painted paper for every graded pair; run 50782596960 then named it —
`CUBI .cp-titlebar css=rgb(17, 17, 17) painted=#111111@#0f2747=1.26/2surfaces min 3`; run
50786253354, with that repaired, proved the repair (modern cleared) and surfaced two more rules of
the same class on graphite — `Activities .cp-window-tabs … =1.25` and
`Activity Details #cp-details … =1.03`; and run 50797296728, with those paired too, proved that
repair and surfaced the mirror image of the miss — the label ink now correct, still sitting on the
chip's own light paper, `Projects .cp-window-tabs css=rgb(237, 244, 251) painted=#edf4fb@#edf1f6=1.02`.
Run 50808445839 proved that third repair too, executed scenario 06 for the first time, and named the next
member of the same family: `graphite UI: selected-row-boundary css=rgb(0, 0, 0) painted=#4cc8d8@#d8f3f6=1.71`
against a 3:1 floor. The scenario asserts per skin and threw on graphite, so midnight was never graded live;
the same arithmetic over its own declared tokens puts its ring at 1.67:1.

## The product repair

`html[data-cubi-theme-surface="layered"] .cp-titlebar` replaced the workbench background with
`--skin-titlebar` and left the inherited `#111` in place. The rule now also paints
`color: var(--skin-titlebar-text, #fff)`, and each of the five layered skins declares
`--skin-titlebar-text: #ffffff`. White was chosen because it clears 4.5:1 against both stops of
every bar in the sheet, measured with the same helpers the walk uses: arctic's top stop is the
weakest at 6.07:1, then midnight 7.98, copper 7.93, classic 8.19, graphite 9.03, modern 9.90. The
same pairing is what the non-P6 chrome already did
at `apps/web/styles.css:3869`, which paints a navy bar with `color: #fff`, so the repair restores
the sheet's own convention rather than inventing one.

The ink token is declared per skin instead of hard-coded in the rule, so a future light titlebar
states its own ink and the stylesheet contract below fails loudly if a skin paints a bar it has no
ink for.

The second repair is the same miss found twice more, by the same mechanism. The block titled
"Classic engineering workbench theme" (`apps/web/styles.css:8407`) is unscoped, so its white-chrome
inks reach every layered skin; the layered section re-papers the surfaces under them and re-inks
most of them (`--skin-text` on the menu trigger, the toolbar button, the statusbar, `--skin-grid-text`
on the table head). Five text selectors were left unpaired, and CI measured two of them:

- `.cp-p6 .cp-window-tab-label` (`:8468`, `#111`) and `.cp-window-tab-close` (`:3751`, `#5b6878`) on
  the layered `--skin-chrome` strip — the tab a user reads and the × that closes it.
- `.cp-p6 .cp-details-head h2` (`:6501`, `#1f2d3d`) and `.cp-p6 .cp-activity-details-heading h2` /
  `span` / `small` (`:8113-8114`, `#173d68` / `#68798d`) on the layered `--skin-chrome` head that
  `:9388-9394` paints.

Each now carries the section's own ink token (`--skin-text` for headings and labels, `--skin-muted`
for secondary text), and the tab-close hover moved from the block's `#e8edf4` to `--skin-hover` so a
re-inked glyph cannot become white-on-white on hover. No threshold, floor, sample list or scenario
was changed in this step: 43 of the 45 pairs that run already passed, and the two that failed were
repaired where they were written.

## The third repair: a re-inked label on a paper nobody re-papered

Run 50797296728 proved the second repair — both of its graphite offenders cleared — and then reported
`Projects .cp-window-tabs … painted=#edf4fb@#edf1f6=1.02`. `#edf4fb` is graphite's `--skin-text`, the
ink that repair put on `.cp-p6 .cp-window-tab-label`; `#edf1f6` is not a layered surface at all. It is
the chip's own background, which the same unscoped workbench block writes at `apps/web/styles.css:7746`
and repeats on the close glyph at `:8105`. `html[data-cubi-theme-surface="layered"] .cp-window-tabs`
(`:9210`) re-papers the rail, and `… .cp-window-tab.is-active` (`:9251`) re-papers the selected tab, so
the strip had been re-papered everywhere except under the text this unit had just re-inked — which is
why one tab in the strip measured readable and another measured 1.02:1.

The section now carries the missing half: the layered chip paints `border-color: var(--skin-border)`,
`background: var(--skin-sunken)` and `color: var(--skin-muted)`, its hover takes `--skin-surface` with
`--skin-text`, and `.cp-p6 .cp-window-tab-item .cp-window-tab-close` becomes `background: transparent`
so the glyph reads on the chip it sits in rather than on a second patch of classic chrome. Graphite's
`--skin-sunken` is `#121e2c`: the chip's own ink `--skin-muted` `#a9bbcd` measures 8.56:1 on it and the
label's `--skin-text` `#edf4fb` measures 15.17:1, where the same muted ink on the classic
`#edf1f6` chip measured 1.73:1. The arithmetic gate below checks every layered skin's `--skin-sunken`
against every paired ink rather than trusting the one the browser happened to sample. No threshold
moved: the fix is again in the rule that wrote the miss.

## The fourth repair: a ring drawn across somebody else's table

Scenario 06 measures the UI objects — the selected-row boundary, a toolbar icon, the titlebar caption, the
active tab — against the 3:1 floor of WCAG 1.4.11 rather than the 4.5:1 text floor. Run 50808445839 executed
it for the first time and reported `graphite UI: selected-row-boundary css=rgb(0, 0, 0) painted=#4cc8d8@#d8f3f6=1.71/1surfaces min 3`.
`#4cc8d8` is graphite's `--skin-selection-outline`, which `apps/web/styles.css:173` gives to every
`tr.is-selected`; `#d8f3f6` is that skin's `--skin-row-selected` (`rgba(76, 200, 216, .22)`) composited over
the paper the Table Style dialog owns, which the workbench block paints on the `<table>` element itself at
`:6221` with a literal white fallback. That paper is nearer to the row than any layered surface, and the
layered section had already re-papered the wrap around the table at `:9329` and the cells inside it at
`:8944` while leaving the table behind. So a dark skin was drawing its own accent across a user's light
table — the
same miss as the first three repairs, read from the side where the *signal* is the thing left unpaired.

The layered section takes the ring in the pairing the cells already use,
`outline-color: var(--cp-p6-text-color, var(--skin-selection-outline, var(--cp-blue)))`, so the ring becomes
the ink the dialog pairs with its own paper, and nests the skin surface under the dialog colour on the table
so the branch where nobody opened the dialog has real paper under it. Both branches are then graded for all
six skins, and scenario 06 stops measuring only the branch the served page happens to be in: it reads the
boundary a second time with `--cp-p6-bg-color` / `--cp-p6-text-color` taken off the root, puts them back,
refuses the run if the strip leaves the root recoloured, and grades that unpresented ring too. Nothing moved
in the floors, the object list or the scenario set; the repair is in the rules that wrote the miss.

## Gates that ran before the witness was re-dispatched

- `npx tsx --test apps/web/src/workspace-contrast.test.ts` — 25 tests, 25 pass, including the four
  contracts this unit added: "the layered titlebar paints its ink with its paper", "a layered surface
  re-inks the workbench text it covers", "the layered tab strip repaints the chrome the served sweep
  measured" and "the selection ring pairs with the paper the Table Style dialog paints". The second one
  carries its own negative control: it re-measures the displaced workbench ink
  on graphite and midnight and requires it to fail AA, so the pairing is pinned to the defect and not to
  whichever colour happens to be in the file. The third is the cascade half of the same claim: for both
  the chip and the close glyph it requires the layered rule to beat the classic rule it displaces — by
  specificity, or by equal weight plus later document order — and then grades the chip's own ink against
  that skin's `--skin-sunken`, so a rule that exists in the sheet but loses the cascade cannot pass. The
  fourth is the same cascade argument for the ring and the table under it, then grades both branches the
  repair can produce: the dialog open, where the ring resolves to the dialog's own ink through the root
  style, and the dialog never opened, where it falls back to the accent over the skin's paper. It carries
  the same kind of tripwire: for every skin whose own paper is dark it requires the accent alone on the
  dialog paper to stay *below* 3:1, so this row cannot pass on a skin the rule was never rescuing.
- Fourteen planted mutants, all in `scripts/ws010-ink-mutants.mjs`, run against the sheet as it stands in
  this commit (`sha256 63fe3e8773620edc1224ea1c84c1ca08817e2d91ea69076f0b13cabbf9b8c547`, with
  `apps/web/public/styles.css` copied from it byte for byte). Each one
  turns exactly one of the four contracts red and each fails for its own stated reason:
  `T1` dropping the titlebar `color` line gives *a titlebar that repaints its paper must repaint its
  ink, found nothing*; `T2` forcing `#111` gives the same assert on the value (`found #111`); `T3`
  darkening one skin's `--skin-titlebar-text` gives the arithmetic
  `modern: titlebar ink #3a4a5f on bar #1b4473 is 1.10:1, needs 4.5:1`. `P1`/`P2` delete the tab-label
  and details-head pairings (`found nothing`), `P3` replaces the activity-note pairing with the
  workbench hex (`found #68798d`), `P4` re-points the tab-close pairing at `#5b6878`. `C1` puts the
  classic hex back under the chip (`the tab chip's effective paper is #edf1f6, not a skin surface`),
  `C2` deletes the layered chip rule so the workbench paint wins the cascade
  (`window tab chip: … leaves the workbench ink (found nothing)`), and `C3` gives the close glyph its
  own light patch again (`the close glyph paints its own paper again: #edf1f6`). The four ring mutants
  are the interesting pair of the set: `R1` drops the pairing (`the ring must take the table's own ink
  and keep the accent as its fallback, found var(--skin-selection-outline, var(--cp-blue))`), `R2`
  deletes the rule so the workbench ring wins (`no layered rule for … tbody tr.is-selected`), `R4`
  un-nests the table paper, and `R3` — the one this instrument exists for — keeps **both** tokens and
  only swaps their order, so a grep for either name still finds the repair while the product is back to
  what CI measured: `graphite: the ring #4cc8d8 on the selected band #d8f3f6 is 1.71:1, needs 3:1`.
  The first version of this instrument reported green for P1-P4 and was wrong: its needle was
  CRLF-normalised twice, so no mutant was ever planted and the "red" it caught was the untouched file.
  It now refuses to trust a verdict until the sheet's bytes have actually moved (`NOT_PLANTED`), and it
  measures the sheet's own line endings instead of typing them, which is why the numbers above come from
  a re-run and not from the first one.
- `scripts/ws010-colour-check.mjs` — 125/125 reference cases, including the six titlebar cases derived
  from the shipped stylesheet, the `1.26` the browser measured before the first repair, the `1.25` and
  `1.03` it measured before the second, the `1.02` it measured before the third, one presence case per
  paired ink and per re-papered rule, and 60 ink/paper cases read out of the five skin palettes for
  `--skin-chrome`, `--skin-surface` and `--skin-sunken`; plus the planted
  disagreement that the sheet's hex notation is not what `getComputedStyle` returns (the gate
  normalises it first). The fourth repair adds 17 more: the `1.71` this run printed, recomputed from the
  two colours it printed with it, one case per shape the repair depends on (the ring takes
  `--cp-p6-text-color`, keeps `--skin-selection-outline` as its fallback, the grid table nests
  `--skin-surface` under the dialog colour, that nesting is the sheet's own idiom for a table
  presentation in at least three rules, and the wrap under the grid still paints a skin paper), and both
  branches per layered skin. Midnight's `1.67` is in that list too but labelled `derived, not measured`,
  because the run threw on graphite before it reached that skin — the case pins the arithmetic, it does
  not witness a browser.
- `scripts/ws010-run-eval-bodies.mjs` — 18 `page.evaluate` bodies parsed and executed against stub
  DOMs, 0 runtime errors, 5/5 planted defects caught. The fake host now answers the eight style
  properties this harness reads and its element `style` is a declaration that stores rather than a bag of
  empty strings, because scenario 06 writes the Table Style variables off the root and puts them back:
  under the old stub the body parsed but died on `root.style.getPropertyValue is not a function`, which
  is exactly the class of defect a syntax-only check cannot see.
- `apps/web/public/styles.css` — the sheet has a second copy for the published assets, and two repository
  tests (`workspace-modal-register-css.test.ts`, `workspace-presentation-css.test.ts`) pin the two to the
  same bytes. Three pushes of this unit edited only the served copy, so `web` and `typecheck (apps/web)`
  were both red on PR #2651 for one shared cause while every local gate stayed green: the unit's gates all
  read `apps/web/styles.css`, and the witness leg could not see the drift either because the preview serves
  that copy. The mirror is now a byte-for-byte copy of the served sheet (578 083 bytes, `sha256 63fe3e87…`,
  11 732 CRLF lines and no bare LF, which is what the sheet itself uses), and the arithmetic gate compares
  the two files before it grades anything. Its negative control was run against the pre-repair mirror and
  reports `FAIL the published stylesheet is the served one, byte for byte` / `ARITH 124/125 … failures=1`,
  so the case is known to be able to go red rather than only known to be green.

## Scripts here

- `ws010-colour-check.mjs` — arithmetic gate for the helpers the live walk uses; reads the harness
  out of `apps/web/e2e/`, so it needs no browser and no server.
- `ws010-run-eval-bodies.mjs` — static+executive check of every in-page callback in the harness;
  takes the harness path as its argument.
- `ws010-ink-mutants.mjs` — the fourteen pairing mutants above. It resolves the repo from its own
  location, edits `apps/web/styles.css` for the length of one run, and restores it byte-identically;
  do not run it beside another job that touches the stylesheet. The four ring needles are lifted out of
  the shipped bytes rather than retyped here, because the block carries an explanatory comment and a
  hand-copied needle would report a mutant that does not exist.
