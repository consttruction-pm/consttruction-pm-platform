# ACT-013 Activity Box Template unit register

- Date: 2026-12-20
- Branch: `feat/line3-act013-box-template` (based on `origin/main` `106a81c1d`)
- Matrix row: ACT-013 (line 54); status stays **WIRED_WRITE**, gap narrowed.

## Help authority

Corpus: `docs/reference/help/engineering-v26/pages.txt` (P6 Professional V26, G57535-02).

- Ch.7 "Customize the activity box layout", printed p.23 of 48, `:18901-18924`: Activity Box
  Template tab, Box Template, Field Name/Width/Height rows, move field, Delete, Total Width, OK.
- Ch.7 "Change activity box fonts and colors", `:18926-18939`: Font, Back Color, Box Color,
  Apply preview.
- Ch.7 "Select the activity box layout", `:18941-18948`: predefined box layout list + example box.
- Ch.14 "Activity Box Template tab - Activity Network Options dialog box" `:28144-28156` and
  "Activity Network Options dialog box" `:28323-28335`: tabs and Apply button.

## What ships

- `apps/web/src/workspace-network-options.ts`: `networkBoxTemplate` inside the persisted options
  (preset default/compact/custom, ordered field rows with clamped width/height, Total Width,
  validated font family, `#rrggbb` Back/Box colors), `normalizeNetworkBoxTemplate`,
  `networkBoxSize`, `renderNetworkBoxPreview`, two-tab dialog (Activity Box Template / Activity
  Network Layout) with interactive Add/Delete/Move Up/Move Down and preset selection, Apply
  preview/OK/Cancel; old stored options without `boxTemplate` upgrade to the default template.
- `apps/web/src/workspace-network.ts`: `activityNetworkFieldValue` resolves the nine fields the
  loaded activity row carries (`id`, `code`, `name`, `progress`, `start`, `finish`, `duration`,
  `total_float`, `critical`; missing facts render `—`); `layoutActivityNetwork` and
  `renderActivityNetwork` use the template box size and render the fields, font, Back Color and
  Box Color. `Show Progress` keeps its overlay when the template has no progress field and never
  duplicates one when it does.
- `apps/web/styles.css` and `apps/web/public/styles.css`: tabs, field rows, preview and node-field
  styles (kept byte-identical).

## Conservative decisions where Help gives no list or algorithm

- Predefined box layouts: Default (ID and Name) and Compact (ID) — the corpus consulted here does
  not name a preset list; Custom is shown after an edit.
- Field choices are limited to facts the workspace row actually carries; no field is computed in
  the browser.
- At least one field stays in the template (matching the dialog's minimum-column guard).

## Tests and checks (this branch, 2026-12-20)

| Suite | Result |
|---|---|
| `workspace-network-box-template.test.ts` (new) | 7 passed |
| `workspace-network-layout.test.ts` | 12 passed |
| `workspace-network.test.ts` | 7 passed |
| `workspace-auto-reorg.test.ts` | 9 passed |
| `workspace-view.test.ts` | 144 passed |
| `tsc -p tsconfig.build.json --noEmit` | exit 0 |

## Remaining / limits

- No served-browser witness on this head (same host-memory condition as the previous ACT-013
  unit); the row stays WIRED_WRITE.
- Still open on ACT-013: Save/Open Network Positions (ANP files, `:18965-18971`) and Copy From
  another layout (`:18874-18878`).
