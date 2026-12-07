# WS-010 — contrast measurement tool, fixed and independently validated

Line: 3 (workspace parity) · Branch `feat/line3-help-parity-2026-12-07` · HEAD at capture `2c041cfaa`
Owner brief: اصلاح ابزار اندازه‌گیری کنتراست + ثبت شاهد واقعی Light/Dark (هر دو تم).

## What the gap was

The audit row said the workspace palette had contrast problems that the existing checks
did not catch. Measuring the shipped stylesheet showed the statement was understated, and
that the tool used to look at it was itself unreliable: `styles.css` builds its bands with
`color-mix()`, nests `var()` inside `var()`, and paints some papers with gradients. A
measurement that cannot read those constructs reports a painted band as unpainted.

## The tool

| File | Role |
| --- | --- |
| `apps/web/src/workspace-contrast.ts` | the model: palette merge, token resolution, compositing, WCAG 2.1 arithmetic, cascade helpers |
| `apps/web/src/workspace-contrast.test.ts` | 21 assertions over the shipped `styles.css`, including the live-engine gate |
| `apps/web/scripts/contrast-probe.mts` | prints the whole matrix (text pairs, layers, signals, literal papers, collisions) for any stylesheet path |
| `apps/web/scripts/contrast-engine-scan.js` | the in-page body run in Chromium through `evaluateScript` |
| `apps/web/scripts/contrast-engine-check.mts` | re-computes the engine fixture with the model and reports every disagreement |

Corrections made to the tool while validating it — each one changed a measured number:

- **Gradients are paper.** `background-image` with opaque stops *is* the surface; reading
  only `backgroundColor` returned transparent and produced false failures such as 1.11:1 on
  a header that was perfectly readable.
- **Nested `var()` and `color-mix()` resolve.** `var(--cp-p6-bg-color, var(--skin-surface,
  #fff))` and `color-mix(in srgb, A 93%, B 7%)` now flatten to a colour, so the stripe,
  hover and selection rules are measured rather than skipped.
- **Alpha composites against the layer that is really behind it.** Inside the activity
  grid that is the table's own paper (`.cp-p6 #cp-activity-grid table`), not the skin
  surface; the live ancestor chain proved it (see *Engine agreement*).
- **Specificity is counted, not guessed.** `effectiveDeclaration` used to be
  last-rule-in-file. The functional pseudo-classes needed real handling:
  `:nth-child(even)` was leaving `even` behind to be counted as an element name, and
  `::before` was being counted twice because the second colon started a fresh match.
  Both are fixed, and `:not()/:is()/:has()` now take the weight of their *most specific*
  argument while `:where()` takes none.
- **The in-page scan had the same class of bug.** It dropped the alpha of a translucent
  paper instead of compositing it, and its `failing` counter compared a field the
  measurement object no longer had, so it reported `0 failing` unconditionally. Both fixed;
  the fixture below was captured after the fix.

## Independent validation

The point of this section is that the tool's output is not its own evidence.

1. **Published WCAG vectors.** `#000/#fff` 21.00, `#767676/#fff` 4.54, `#949494/#fff` 3.03,
   `#fff/#00f` 8.59, `#ff0/#00f` 8.00, `#777/#bbb` 2.33. Asserted inside
   `workspace-contrast.test.ts` (±0.02) and reproduced by a second, independent
   implementation of the spec in Python — `ws-010-tool-validation-python.txt`, every delta
   0.00. That script also reproduces the two pre-fix defects (1.11:1 both).
2. **Published cascade vectors.** Selector weights are checked against the specification's
   own worked examples (`ul.top-list` → 0,1,1 · `#main-navigation ul.menu > li` → 1,1,2 ·
   `tr:nth-child(even)` → 0,1,1 · `:where(.a, #b)` → 0,0,0 · `a::before` → 0,0,2), so the
   shadowing test measures the cascade instead of agreeing with itself.
3. **A real engine.** `ws-010-live-engine-scan.json` holds the raw `evaluateScript()` return
   of the scan for all six skins on the official loopback preview. For every measured pair
   the model's ratio matches Chromium's to ≤ 0.004, and for every grid row state the model's
   *predicted* ink and paper hex equals the one the engine painted. `ws-010-engine-tool-agreement.txt`
   is the full run; the same comparison is a test (`the live engine scan and the stylesheet
   model agree on every measured pair`), so it cannot rot silently.

The 0.05 tolerance is not slack: the engine computes on the float composite and prints the
8-bit hex, so a 16:1 pair can differ by ~0.04 between two correct implementations.

## Engine agreement, and the one thing it changed

For graphite the model predicted the selected row as `rgba(76,200,216,.22)` over the skin
surface → `#254a5a`, which would have been a 2.22:1 failure. The live ancestor chain shows
why that is wrong:

```
td   bg=rgba(76, 200, 216, 0.22)
tr   bg=rgba(76, 200, 216, 0.22)
tbody bg=rgba(0, 0, 0, 0)
table bg=rgb(255, 255, 255)      <- .cp-p6 #cp-activity-grid table { background: var(--cp-p6-bg-color, #ffffff) }
div.cp-table-wrap bg=rgb(26, 39, 54)
```

The tint lands on the table's own paper, and it lands twice — once from
`.cp-p6 tr.is-selected`, once from the grid cell rule — so 22% arrives as 39% and the painted
band is `#b9e9f0`, with black table ink at 16.02:1. The Python reference reproduces that hex
from the same stacking. No product change was needed; the model was wrong, and the doubled
tint is filed under follow-ups as a styling wart.

## Live measurements after the fix

Preview `http://127.0.0.1:4187/app?project=preview-rps-01&view=live`, 210 activity-grid
cells per skin, Table Style pair as the app writes it (`#ffffff` paper / `#000000` ink):

| Skin | Light/Dark | surface attr | computed `color-scheme` | cells under 4.5:1 | filter band | filter + selected | selected | header | chrome (nav) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| classic | light (P6 fidelity) | none | normal | 0 / 210 | 13.12 | 11.72 | 8.59 | 16.57 | 14.05 |
| modern | light | layered | light | 0 / 210 | 14.75 | 7.63 | 17.49 | 11.08 | 14.19 |
| arctic | light | layered | light | 0 / 210 | 11.79 | 6.43 | 17.29 | 10.30 | 11.22 |
| copper | light | layered | light | 0 / 210 | 12.23 | 5.00 | 15.50 | 9.37 | 10.71 |
| graphite | **dark** | layered | dark | 0 / 210 | 8.50 | 4.92 | 16.02 | 10.06 | 12.17 |
| midnight | **dark** | layered | dark | 0 / 210 | 8.55 | 4.73 | 13.94 | 10.01 | 12.30 |

`translucentCells` is 10 per dark skin — the selected-row tint — and those are the cells
whose paper is composited above.

## What changed in the product

Static matrix before (`ws-010-contrast-before.txt`) versus after
(`ws-010-contrast-after.txt`):

| Check | HEAD `2c041cfaa` | working tree |
| --- | --- | --- |
| text pairs under 4.5:1 | modern 1 · arctic 5 · copper 5 (worst `--skin-muted` on `--skin-header` 3.83, `--skin-accent` on `--skin-bg` 3.69) | none on any skin |
| status signals under their floor | graphite 7 · midnight 7 (worst `--cp-ui-milestone` 1.03, `--cp-ui-status` 1.20, `--cp-ui-primary` 1.85) · classic/modern/arctic 3 · copper 3 (`--cp-warning` 2.45) | none on any skin |
| filter ladder steps colliding | modern 1.13 · arctic 1.14 · copper 1.20 · graphite 1.41 · midnight 1.42 (same hue, so the two steps were one band) | clean on all six skins and both alternate bar tones |

Fixes in `apps/web/styles.css` (82 insertions, 26 deletions; `public/styles.css` mirrored
byte-for-byte):

1. **Grid ink follows the Table Style paper.** The app writes `--cp-p6-bg-color` and
   `--cp-p6-text-color` as a pair; the layered cell rules kept using skin ink, which put
   near-white text on the user's white table — the defect that started this row. The
   layered cell and selection rules now read `var(--cp-p6-text-color, var(--skin-text))`
   and `var(--cp-p6-text-color, var(--skin-selected-text))`. Proven to fail on HEAD by
   `ws-010-ink-pairing-regression-check.txt`.
2. **The generic paper rule steps aside for the bands.** It now excludes
   `.is-filter-match`, otherwise it out-specified the filter highlight and erased it — a
   regression this task introduced and caught with the live engine.
3. **The layered filter ladder owns paper *and* ink.** Mixing the band toward the paper
   (the first attempt) washed the two ladder steps together on light skins; giving each
   step its own tone and ink keeps both readable and distinguishable.
4. **Two classic faults found by the engine, not the palette.** The classic filter band was
   being painted as the P6-fidelity stripe (equal weight, later in the file), and its ink
   was the white selection ink on amber. Both bands now declare `#fff3c4`/`#ffe58f` with
   `#0e2a46` ink; the `:not(.cp-p6-tree-band)` anchor is load-bearing and commented as such.
5. **Selection is carried by a boundary as well as a tint**: `tr.is-selected` outlines with
   `--skin-selection-outline`, declared per skin, because a 22% tint on a busy table is not
   a selection indicator on its own.

## Reproducing

```sh
cd apps/web
node ./node_modules/tsx/dist/cli.mjs --test --test-reporter=spec src/workspace-contrast.test.ts
node ./node_modules/tsx/dist/cli.mjs scripts/contrast-probe.mts ./styles.css
node ./node_modules/tsx/dist/cli.mjs scripts/contrast-probe.mts <(git show HEAD:apps/web/styles.css)
node ./node_modules/tsx/dist/cli.mjs scripts/contrast-engine-check.mts
py -3 ../../docs/workspace/evidence/line3-audit-followup-2026-12-07/ws-010-tool-validation.py
```

The live capture is reproducible through Qoder's in-app browser: load the preview, set
`localStorage['cubi:workspace-theme']`, reload with `ignoreCache`, wait for
`#cp-activity-grid tbody td`, then `evaluateScript(readFileSync('scripts/contrast-engine-scan.js'))`.

## Limits of this evidence

- **No screenshots.** Pointer actions and `take_screenshot` fail with
  `NATIVE_BROWSER_VIEWPORT_UNAVAILABLE` in this session, so the observation is the computed
  style values Chromium reported, not pixels. A human glance at the Dark skins is still
  worth having before the matrix row is upgraded to *visually* verified.
- **Band rows are measured on synthetic rows.** The scan appends a row with the state class,
  measures its cell, and removes it in the same call; it carries the class combination but
  not the per-row attributes, so those numbers document the rules, not a user's selection.
- **The session identity is the local preview's own demo picker.** The preview server was
  restarted during this work, which dropped its in-memory session; the identity was chosen
  as `enterprise` on `http://127.0.0.1:4187/login` — the page that states there is no
  password and no production identity. No credentials were entered and no production session
  was touched.
- **The literal-paper inventory is a static approximation.** The probe reports 405 graphite
  and 404 midnight candidates under 4.5:1 because it walks rules without the DOM: a rule
  that paints a hard-coded surface and leaves the ink to inherit is counted as if the skin
  ink landed there. The engine says 0 of 210 cells fail. Treat the inventory as a ranked
  to-read list, not a defect count; only the light skins' 40-44 candidates are close enough
  to the real rule set to triage directly.

## Follow-ups (not done here, deliberately)

- Hard-coded P6 papers that still leave ink to the skin: `styles.css` 4179, 4198, 6989,
  7038, 7628, 7832, 7868, 7906, 7955, 7974, 8194-8204. Several are P6 fidelity by design
  (summary yellow `#ffff00`/`#0000b8`, the blue selection `#0000ff`/`#fff` — both measured
  readable above) and need a decision per rule, not a sweep.
- `.cp-p6 tr.is-selected` and the grid cell rule paint the same tint twice (9509 over 8944).
  The result is stronger than the token reads; pick one layer if the selection is too loud.
- `--cp-ui-band` is declared nowhere and read by rules that fall back; either declare it or
  drop the reads.
- The runtime Table Style pair is user data, so the palette tests measure defaults only; a
  user who picks a dark paper with dark ink can still defeat AA. The pairing rules make the
  default safe, not the space of all choices.
