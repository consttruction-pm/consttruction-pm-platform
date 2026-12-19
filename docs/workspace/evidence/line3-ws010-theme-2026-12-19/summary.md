# WS-010 - CUBI theme and state-color semantics (matrix line 40)

Measured 2026-12-19 on branch `feat/line3-ws010-skins`, base `origin/main` `7bb239fda`,
merged tree `80a8c914f`. Row moved `NOT_AUDITED -> WIRED_WRITE`.

## What was already there

Six skins are a real registry (`apps/web/src/workspace-theme.ts`): ids, nine-locale labels,
persistence under `cubi:workspace-theme`, and `applyWorkspaceTheme` writing
`data-cubi-theme`, `data-cubi-theme-surface` and `data-cubi-color-scheme`. The colour half is a
631-line model (`apps/web/src/workspace-contrast.ts`) that reads the shipped
`apps/web/styles.css` from disk and scores WCAG 2.1 ratios, hue-gap status collisions, cascade
specificity and alpha compositing over real ancestor paper, with token channel lists for the
gantt bar fill, message text and the filter ladder. The icon registry is closed and unique.

## Executed on this head

| leg | result |
|---|---|
| `node ./node_modules/tsx/dist/cli.mjs --test` over `workspace-desktop-shell`, `workspace-theme`, `workspace-contrast`, `workspace-icons` | 110 tests, 110 pass, 0 fail (`ws010-merged-gate.txt`) |
| `node --test e2e/harness-selectors.test.mjs` | 13 pass, 0 fail |
| `node ./node_modules/typescript/bin/tsc --noEmit` | exit 0 |
| current sheet vs the 2026-12-07 live six-skin Chromium scan | 0 disagreements (`ws010-engine-check-current.txt`, `ws010-current-sheet-probe.txt`) |
| spliced page expressions executed against a fake DOM | 4/4, including the red case (`ws010-splice-proof.txt`) |

## Changes carried by the unit

Two new shell tests pin the seam nothing covered before: that the View menu offers exactly the
registry's six skins in registry order with `command === id`, marks exactly one row, and that the
rendered popup markup carries `aria-checked="true"` and the ` is-checked` class on exactly one
theme button. `ws010-mutant-control.cjs` planted `checked: true` in
`workspace-desktop-shell.ts:1547` and the TAP run (`ws010-mutant-tap.txt`) failed exactly
`not ok 80` and `not ok 81` with `# tests 81 / pass 79 / fail 2`, then restored the file
byte-identical - so the two tests are not vacuous and collect the same count either way.

`main.ts` `setTheme` still synced a `[data-workspace-theme]` select that no renderer emits
(`workspace-chrome.ts:91` renders only the language select), so the dead sync was removed, and the
four theme steps of `apps/web/e2e/workspace-master-order.mjs` were re-pointed from that select to
`data-desktop-item="view.theme-*"` with `aria-checked`, the storage key, and the catalogue label
fallback in the locale phase.

## Blocked, stated rather than papered over

No current-head browser walk of the six skins. Measured free RAM 1.83 GB against the served-app
walk's ~2.6 GB floor; the only listener on 127.0.0.1:3000 answers no HTTP. The 2026-12-07 capture
is the last live one and is stale for these files, so the row is `WIRED_WRITE`, not `VERIFIED`.
The re-capture is owed with the next unit that gets a browser window.
