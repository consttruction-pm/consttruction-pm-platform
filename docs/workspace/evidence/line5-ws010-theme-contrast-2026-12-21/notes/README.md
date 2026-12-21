# WS-010 — workspace theme and status-colour semantics (line 5, 2026-12-21)

Help basis: `engineering-v26`, Workspace themes — the six skins the View menu offers, and the
rule that a theme changes colour without changing meaning. Nothing in Help asks for a specific
ratio; the floor used here is WCAG 2.1 AA (4.5:1 body text, 3:1 large text and UI boundaries),
which is the standard the rest of the V26 audit measures chrome against.

## What the unit claims

Switching skin repaints tokens only, and every piece of text the served page paints stays
readable on the surface it actually sits on. Six scenarios in
`apps/web/e2e/workspace-theme-contrast-v26.mjs`:

| id | claim |
|---|---|
| 00 | the page boots on Classic and the picker offers exactly the six registry skins |
| 01 | the View menu carries the six skins and marks the active one three ways |
| 02 | each skin is reachable from the View menu and leaves the documented token triple |
| 03 | switching skins changes tokens only: planted DOM identity survives the walk |
| 04 | the served stylesheet carries a palette block for exactly the five layered skins |
| 05 | every skin keeps its served text at WCAG AA against the surface it paints on |
| 06 | every status signal keeps its boundary and its ink on light and dark chrome alike |

## Why the register row needed re-measuring

The previous row modelled the six palettes from the stylesheet. Modelling cannot see a cascade
miss: the sheet declares a dark titlebar bar for every layered skin and the P6 workbench block
paints `#111` ink for a white bar, and the two met in the browser, not in the file. The harness
now walks the served DOM (`getComputedStyle`) and grades each sampled element against the worst
surface in its own paint chain, so a repaint that forgets its ink goes red.

Three CI runs were needed to get there, and each one is a real verdict rather than a step:

`verdicts.txt` carries them. The short version: run 50775368243 failed on the instrument (the
sweep sampled fewer pairs than its own floor assumed, so the floor was taken from the measured
page instead of an assumed one); run 50777725978 failed on the product but named only `CUBI<1.26`,
which is not an actionable diagnosis, so the harness was made to report element, container, CSS
colour, painted ink and painted paper for every graded pair; run 50782596960 then named it —
`CUBI .cp-titlebar css=rgb(17, 17, 17) painted=#111111@#0f2747=1.26/2surfaces min 3`.

## The product repair

`html[data-cubi-theme-surface="layered"] .cp-titlebar` replaced the workbench background with
`--skin-titlebar` and left the inherited `#111` in place. The rule now also paints
`color: var(--skin-titlebar-text, #fff)`, and each of the five layered skins declares
`--skin-titlebar-text: #ffffff`. White was chosen because it clears 4.5:1 against both stops of
every bar in the sheet: weakest pair is the teal top stop at 6.07:1, classic 8.19, modern 9.90,
graphite 9.03, sepia 7.93, midnight 7.98. The same pairing is what the non-P6 chrome already did
at `apps/web/styles.css:3869`, which paints a navy bar with `color: #fff`, so the repair restores
the sheet's own convention rather than inventing one.

The ink token is declared per skin instead of hard-coded in the rule, so a future light titlebar
states its own ink and the stylesheet contract below fails loudly if a skin paints a bar it has no
ink for.

## Gates that ran before the witness was re-dispatched

- `npx tsx --test apps/web/src/workspace-contrast.test.ts` — 22 tests, 22 pass, including the new
  contract "the layered titlebar paints its ink with its paper".
- Three planted mutants, each red for its own reason, sheet restored byte-identically
  (`sha256 f43c99a0b73d5e59197b9b09fe8712cab3df4537816a0f74e10459347f67a0ea`):
  dropping the `color` line fails the ink/paper pairing assert; forcing `#111` fails the same
  assert on the value; darkening one skin's `--skin-titlebar-text` fails the arithmetic with
  `modern: titlebar ink #3a4a5f on bar #1b4473 is 1.10:1, needs 4.5:1`.
- `scripts/ws010-colour-check.mjs` — 36/36 reference cases, including six derived from the shipped
  stylesheet, the `1.26` the browser measured before the repair, and a planted disagreement that
  the sheet's hex notation is not what `getComputedStyle` returns (the gate normalises it first).
- `scripts/ws010-run-eval-bodies.mjs` — 18 `page.evaluate` bodies parsed and executed against stub
  DOMs, 0 runtime errors, 5/5 planted defects caught.

## Scripts here

- `ws010-colour-check.mjs` — arithmetic gate for the helpers the live walk uses; reads the harness
  out of `apps/web/e2e/`, so it needs no browser and no server.
- `ws010-run-eval-bodies.mjs` — static+executive check of every in-page callback in the harness.
