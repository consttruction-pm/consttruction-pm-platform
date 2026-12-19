# WS-011 — Tile windows horizontally or vertically (tab groups)

Help authority: `docs/reference/help/engineering-v26/pages.txt:1719-1768`, printed page 7 of 93 (PDF page 36,
outline bookmark "Tile windows horizontally or vertically"). Matrix row 127; register row
`2 Getting Started / Workspace Basics / Tile windows horizontally or vertically / 36`.

## Result

| Item | Value |
|---|---|
| Certified head | `3ac0d1923` |
| Official witness | Actions run `50523579681`, harness `apps/web/e2e/ws011-tab-groups-v26.mjs` |
| Verdict | `GREEN` — 15 scenarios, judged by `docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs --expect=3ac0d1923` |
| Report digest | `7fddc4b5eb8ec6d056a936edaa67247dc70737be058410a030605062ae8e1730` (`ws011-tab-groups-v26.json`, committed beside this README) |
| Gates on the head | CI `typecheck (apps/web)` (full client suite + the 13 harness static gates), `build-toolbar-parity` / `scan-shortcut-catalogue` / `build-help-coverage-matrix` `--check` exit 0, Python matrix legs in Actions |
| Landed as | squash of PR #2583 onto main, measured against the pre-merge main tip `922affdc1` (merge-base of this branch and main); `docs/qa/tools/v26-help-parity-audit/../..` landing proof runs in predict mode before the merge and post mode after, and its output is quoted in the PR body |

## What the witness proves

The walk runs against the served preview, not a fixture: untiled start with the shell strip (:465), a third
window (:477), `New Horizontal Tab Group` stacking two bands with a bar between them (:489), each pane hosting
its window's real body with one stage node answering the legacy lookup (:516), the single-tab title-bar rule
(:547), `New Vertical Tab Group` replacing the arrangement (:572), drag-to-bottom-edge with the rectangular
outline (:603), drag-onto-another-group (:650), the bar resizing only its pair (:693), the keyboard step on the
same bar with the size reaching the store (:826), full-reload survival of bands, sizes and active tabs (:914),
`Merge all Tab Groups` returning the strip (:950), refusal with Help's reason when one window is open (:972),
the Persian direction shape (:1003), and that tiling issues no request (:1071).

Size claims are made on painted boxes and on the inline declaration the page reports; the percentage parser
that reads the declaration proves itself at boot (`report.instrument`), so a share of zero can only mean the
page painted a zero. The keyboard leg focuses the bar once and then dispatches its second arrow on whatever the
page has focused, which is the claim a keyboard user actually makes.

## Series on the way to green

- Local runs 3 and 4 aborted before Chromium booted on this host (`apps/web was dirty when the browser started`);
  the official route is the Actions workflow, so the record moved there.
- Run `50518559550` (head `5f072a1b2`): 9 attempted, 8 pass, 1 fail — `the pair traded boxes unevenly:
  364+363 -> 450+277`. Those numbers are a correct trade; the assertion summed the two deltas instead of
  differencing them, so it measured twice the growth. Repaired in `d5e22f31f`.
- Run `50519591605` (head `aae88afb2`, main `f4ad8734f` merged in): 10 attempted, 9 pass, 1 fail — `the separator
  bar cannot take focus`. The leg asked for focus and dispatched the arrow in one reading, so it measured
  whether the node survived the app's re-render rather than whether the bar accepts focus. Split into two
  readings, and the share instrument now asks the shorthand then the longhand (`f2ae8b836`).
- Run `50521290536` (head `f2ae8b836`): 9 attempted, 8 pass, 1 fail — `the bands reported no inline size to
  divide (["band-1=50.01%@none/364px","band-2=49.99%@none/363px"])`. The new dead-instrument guard had caught a
  genuinely dead instrument: the probe's digit class travelled through an untagged template literal, where a
  backslash before `d` arrives as the letter `d`, so no percentage ever parsed and every share was the fallback.
  Repaired, with the boot selftest, in `0472d53b7`.
- Run `50522185773` (head `0472d53b7`): 14 attempted, 13 pass, 1 fail — `groups 2 -> 2 after the right-to-left
  drop`. Scenarios 09 and 10 went green on the repaired parser; the product had tiled correctly and the leg had
  pulled the tab out of the group the menu tile had just emptied, which is a reorder and not a split. Fixed by
  taking a tab from a group that holds two, and the same run's scenario 10 record (`activeAfterKey: BODY`) is
  what turned up the real defect under a passing leg: the keyboard step moved the pair and stored it, then threw
  focus to the body, so no user can step twice. `11b90c123` re-focuses the bar the render replaced and
  `3ac0d1923` repairs both legs.
- Run `50523579681` (head `3ac0d1923`): 15 attempted, 15 pass, 0 fail, 0 exceptions, 0 console errors, 0 API failures, `apps/web` clean at capture; judged GREEN by `ci-witness-verdict.mjs --expect=3ac0d1923` (artifact `gitHead` and `testedCodeSha` both `3ac0d1923`), and the two repairs it certifies are visible in its own records - scenario 10 now steps twice from one focus (`secondStep: 64 -> 66`, `stillFocused: true`, focus resting on `cp-tabgroup-splitter-row`), and scenario 14 splits a two-tab group on a right-to-left band (`groups 2 -> 3`, outline 297x505, the new group left-most at x 40).

## Residuals kept on the record

- No `@media print` rule governs `cp-tabgroup-*` (all 35 selectors sit in the screen block
  `apps/web/styles.css:6689-6831`), while the print block at `:7035` relaxes `.cp-p6` and `#workspace` to
  `height: auto`, so a tiled frame prints on the auto-height fallback.
- The unsaved marker is whole-workspace: `apps/web/src/main.ts:5740` records `state.activeMenu`, so a per-group
  dirty affordance is not modelled.
- "The choice survives reload" is this matrix's own requirement; Help states no persistence rule, so the
  `cubi:workspace-tab-groups` store answers the matrix and not the Help page.
- The keyboard route is delegated on the workspace container (`apps/web/src/workspace-view.ts:1987`), so an
  arrow that a field has taken is not the bar's; the `<Shift>+<F12>` row already records that limit.
