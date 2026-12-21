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
it reached: every CI run in `verdicts.txt` below executed 00-05 and records `scenarios=6`.

## Why the register row needed re-measuring

The previous row modelled the six palettes from the stylesheet. Modelling cannot see a cascade
miss: the sheet declares a dark titlebar bar for every layered skin and the P6 workbench block
paints `#111` ink for a white bar, and the two met in the browser, not in the file. The harness
now walks the served DOM (`getComputedStyle`) and grades each sampled element against the worst
surface in its own paint chain, so a repaint that forgets its ink goes red.

Four CI runs were needed to get there, and each one is a real verdict rather than a step:

`verdicts.txt` carries them. The short version: run 50775368243 failed on the instrument (the
sweep sampled fewer pairs than its own floor assumed, so the floor was taken from the measured
page instead of an assumed one); run 50777725978 failed on the product but named only `CUBI<1.26`,
which is not an actionable diagnosis, so the harness was made to report element, container, CSS
colour, painted ink and painted paper for every graded pair; run 50782596960 then named it —
`CUBI .cp-titlebar css=rgb(17, 17, 17) painted=#111111@#0f2747=1.26/2surfaces min 3`; and run
50786253354, with that repaired, proved the repair (modern cleared) and surfaced two more rules of
the same class on graphite — `Activities .cp-window-tabs … =1.25` and
`Activity Details #cp-details … =1.03`.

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

## Gates that ran before the witness was re-dispatched

- `npx tsx --test apps/web/src/workspace-contrast.test.ts` — 23 tests, 23 pass, including the new
  contracts "the layered titlebar paints its ink with its paper" and "a layered surface re-inks the
  workbench text it covers". The second one carries its own negative control: it re-measures the
  displaced workbench ink on graphite and midnight and requires it to fail AA, so the pairing is
  pinned to the defect and not to whichever colour happens to be in the file.
- Seven planted mutants, all in `scripts/ws010-ink-mutants.mjs`, run against the sheet as it stands in
  this commit (`sha256 29e1e87ecb5e3734f1165b34fa7520223b89f13ca2b68346b5c4adfd9c4af7e8`). Each one
  turns exactly one of the two contracts red — the run prints `pass 22 | fail 1` for every mutant,
  `pass 23 | fail 0` for the control and for the restored file — and each fails for its own stated
  reason:
  `T1` dropping the titlebar `color` line gives *a titlebar that repaints its paper must repaint its
  ink, found nothing*; `T2` forcing `#111` gives the same assert on the value (`found #111`); `T3`
  darkening one skin's `--skin-titlebar-text` gives the arithmetic
  `modern: titlebar ink #3a4a5f on bar #1b4473 is 1.10:1, needs 4.5:1`. `P1`/`P2` delete the tab-label
  and details-head pairings (`found nothing`), `P3` replaces the activity-note pairing with the
  workbench hex (`found #68798d`), `P4` re-points the tab-close pairing at `#5b6878`.
  The first version of this instrument reported green for P1-P4 and was wrong: its needle was
  CRLF-normalised twice, so no mutant was ever planted and the "red" it caught was the untouched file.
  It now refuses to trust a verdict until the sheet's bytes have actually moved (`NOT_PLANTED`), which
  is why the numbers above come from the re-run and not the first one.
- `scripts/ws010-colour-check.mjs` — 84/84 reference cases, including the six titlebar cases derived
  from the shipped stylesheet, the `1.26` the browser measured before the first repair, the `1.25`
  and `1.03` it measured before the second, one presence case per paired selector, and 40 ink/paper
  cases read out of the five skin palettes for `--skin-chrome` and `--skin-surface`; plus the planted
  disagreement that the sheet's hex notation is not what `getComputedStyle` returns (the gate
  normalises it first).
- `scripts/ws010-run-eval-bodies.mjs` — 18 `page.evaluate` bodies parsed and executed against stub
  DOMs, 0 runtime errors, 5/5 planted defects caught.

## Scripts here

- `ws010-colour-check.mjs` — arithmetic gate for the helpers the live walk uses; reads the harness
  out of `apps/web/e2e/`, so it needs no browser and no server.
- `ws010-run-eval-bodies.mjs` — static+executive check of every in-page callback in the harness;
  takes the harness path as its argument.
- `ws010-ink-mutants.mjs` — the seven pairing mutants above. It resolves the repo from its own
  location, edits `apps/web/styles.css` for the length of one run, and restores it byte-identically;
  do not run it beside another job that touches the stylesheet.
