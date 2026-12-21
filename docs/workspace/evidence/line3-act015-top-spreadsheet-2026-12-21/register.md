# ACT-015 Activity Usage Spreadsheet in the top layout — unit register

- Date: 2026-12-21
- Branch: `feat/line3-act015-top-layout`. Commits `a2e346155` (the unit), `6f83d2ee5` (the printed-page correction
  below), `af6ca63b7` (matrix row + this register), `2584612ec` (the rail-gate wording), then the merge of
  `origin/main` `11c283e80` at `f10ad9339`; cut on `origin/main` `f2064a310`.
- Matrix row: ACT-015 (line 56); status stays **WIRED_READ**; the row's "top-layout display is unwired"
  gap is closed. Remaining on the row: bucket editing, field Edit Title, Financial Period Value fields,
  and the Top Layout toolbar button.

## Help authority

Corpus: `docs/reference/help/engineering-v26/pages.txt` (P6 Professional V26, G57535-02). Printed pages
are the footer that closes each cited range.

- Ch.7 "The Activity Usage Spreadsheet", printed p.37 of 48, `:19673-19692`: "Display the Activity Usage
  Spreadsheet in the top or bottom layout of the Activities window" (`:19680`) and "The Activity Usage
  Spreadsheet is split into two panes. The left pane displays the Activity Table, including all the
  columns, grouping, sorting, and filtering options defined for the Activity Table. The right pane
  displays timescaled spreadsheet data for each activity" (`:19685-19688`).
- Ch.7 "Display the Activity Usage Spreadsheet", printed pp.37-38 of 48, `:19732-19738`: three routes —
  View ▸ Show on Top/Show on Bottom (`:19734`), the Layout Options bar (`:19735-19736`), and a Top Layout
  / Bottom Layout toolbar button (`:19738`). `:19734` still prints three Show on Top rows in v26 (Activity Table,
  Activity Table + Gantt Chart, Activity Network) while `:19736` names the spreadsheet as the bar's fourth entry,
  and `:19680` states that the top layout admits this view.
- Ch.7 "Customize Activity Usage Spreadsheet columns", printed p.38 of 48, `:19740-19742`: the left pane's
  columns are the Activity Table's own View ▸ Columns dialog (ACT-001), not a second chooser.
- Ch.7 "You cannot change the data in the Activity Usage Spreadsheet", printed p.38 of 48, `:19716`: the
  top half stays read-only like the bottom one.
- Bottom-only views, printed pp.27, 29 and 40 of 48: `:19109-19110` (Activity Usage Profile, "Choose View,
  Show on Bottom, Activity Usage Profile"), `:19233-19234` (Resource Usage Profile, "The Resource Usage
  Profile is available only in the bottom layout of the Activities window") and `:19835-19836` (Resource
  Usage Spreadsheet, "In the Activities window, the Resource Usage Spreadsheet is available only in the
  bottom layout") — the reason the other three usage views of the Layout Options bar stay disabled.
- Ch.14 Page Setup, printed pp.173-174 of 187, `:33651-33652` and `:33667-33670`: the Print checkboxes
  follow "the current view displayed"; the Spreadsheet mark is stated for the bottom-paned sheet.

## What ships

- `apps/web/src/workspace-view.ts`: `WorkspaceTopLayout` gains `activity-usage-spreadsheet`, with
  `WORKSPACE_TOP_LAYOUTS`, `isWorkspaceTopLayoutAvailable(layout, state, usageSource)` and
  `readWorkspaceTopLayout(state, usageSource)` sharing one availability rule (stored periods), and
  `topLayoutForCommand(command)` as the single View-command→layout table; `renderTopUsageSurface` +
  `renderTopUsageSpreadsheet` paint the third column of the split (pane head, splitter label, print
  mark); `renderUsageSurfaces` repaints both halves from one seam after any field/option/scope change;
  the Layout Options bar's four entries are localized and carry Help's own reason.
- `apps/web/src/workspace-activity-usage.ts`: `ActivityUsageRenderOptions.pane` (unique heading id per
  pane, `data-usage-pane`) and `rowsEmptyNote`, used by both empty states so the top half can name the
  real cause (table filter) instead of claiming the project stores nothing.
- `apps/web/src/workspace-desktop-shell.ts` + `workspace-command-icons.ts`: the View ▸ Show on Top row
  `view.top-usage-spreadsheet` (checked state, `no assignment periods` / `Activities window` reasons) and
  its `table` glyph.
- `apps/web/src/main.ts`: the Show on Top command routes through `topLayoutForCommand` + the same gate.
- `apps/web/src/workspace-page-setup.ts` / `workspace-dialogs.ts`: `PageSetupTopLayout` widened and the
  Spreadsheet mark offered for the top-paned sheet; `activityTopLayout` now shares one union.
- `apps/web/styles.css` and `apps/web/public/styles.css`: the top-pane rules beside the Activity Network
  precedent; the two stylesheets stay byte-identical (`identical: true 572737 572737`).
- `docs/workspace/evidence/v26-keyboard-parity-2026-12-01/cubi-shortcut-catalogue.tsv`: regenerated twice —
  only the `line` column moves (+15 for the new View row, then +2 for the two `workspace-desktop-shell.ts`
  lines that share the Page Setup union — both sit above `DESKTOP_SHORTCUTS`), proven against the previous
  file with a planted-mismatch control.
- Corrected mid-unit: the disabled Resource Usage Profile entry's Help reason now cites `:19233-19234`
  ("The Resource Usage Profile is available only in the bottom layout of the Activities window", printed
  p.29 of 48) instead of the `:19504` how-to step (printed p.34), and the bar's note counts the three
  disabled usage views rather than four. The option title, its Persian twin, the note in both languages and
  the test regexes moved together; `topLayoutForCommand`'s doc now states that `:19734` lists three Show on
  Top rows and the spreadsheet arrives from `:19735-19736` + `:19680`.

## Divergence (documented, not silent)

- The View ▸ Show on Top submenu carries a fourth row (`view.top-usage-spreadsheet`) beyond `:19734`'s three,
  because `:19680` admits the sheet to the top layout and `:19735-19736` prints it on the Layout Options bar; both
  routes read one command table (`topLayoutForCommand`) so the menu and the bar cannot drift apart. The stricter
  reading — reaching the top sheet only through the bar — is recorded here for the owner to choose.

Help's Print-tab sentence (`:33667-33670`) gates the Spreadsheet checkbox on the bottom-paned sheet
*and* a visible Gantt, because that text predates the top layout carrying the sheet. CUBI keeps the
stated rule for the bottom half and additionally offers the mark when the spreadsheet owns the top
pane; without it the top sheet would print with no way to take it off the sheet. The alternative —
leaving the checkbox unavailable and the top sheet always printing on the shipped default — is the
other conservative path and is recorded here for the owner to choose.

## Verification

- New: `apps/web/src/workspace-usage-spreadsheet-top.test.ts` — 12 tests, 12 pass: availability matrix,
  per-tenant/project/window persistence and junk/absent-source fallback, the split markup and unique
  heading ids, both halves at once, table order/filter mirroring (periods deliberately out of order),
  both empty-state notes in English and Persian, the Layout Options bar's four entries plus the disabled
  state without periods, the shared repaint seam, the Show-on-Top command table, the Page Setup mark.
- Extended: `workspace-desktop-shell.test.ts` (87/87) with the View ▸ Show on Top row, and
  `workspace-page-setup.test.ts` (24/24) with the top-paned availability rule.
- Carried: `workspace-usage-spreadsheet-fields.test.ts` (23/23) now pins the shipped
  `data-usage-pane="bottom"` attribute; `workspace-activity-usage.test.ts` 14/14.
- Regression sweep on the pre-merge head, all green: workspace-view 144, workspace-network 7, workspace-shortcut-catalogue 4,
  workspace-shortcut-preferences 7, workspace-layout-selector 26, workspace-toolbars 4,
  workspace-toolbar-rails 17, resource-usage 9, workspace-layout-settings 7, workspace-tracking-layouts
  45, workspace-publish-layouts 10, ui-layout 10, p6-layout-persistence-adapter 5,
  p6-field-layout-foundation 5.
- `tsc -p tsconfig.build.json --noEmit`: clean. `npm run typecheck` (`tsc --noEmit` on the default
  config, which includes the test files) initially failed on this unit; see the CI clause below.
- Parity gates `--check`: shortcut catalogue "CHECK OK: 27 shortcut rows match DESKTOP_SHORTCUTS";
  toolbar parity "139 Help rows, 139 verdicts"; coverage matrix "974 Help topics".
- Re-gated on the combined tree after `origin/main` moved to `11c283e80` (#2631, which grows `resource-usage`
  to 10 and `workspace-administration` to 178 and adds `workspace-resources` 20): workspace-usage-spreadsheet-top
  12, workspace-desktop-shell 87, workspace-page-setup 24, workspace-usage-spreadsheet-fields 23,
  workspace-activity-usage 14, workspace-view 144, resource-usage 10, workspace-resources 20,
  workspace-administration 178, workspace-shortcut-catalogue 4 - every leg exit 0; `tsc
  -p tsconfig.build.json --noEmit` exit 0; the three parity `--check` gates exit 0 again. The only merge
  conflict was this matrix's §2.1 head, resolved as the union of both 2026-12-21 rows.
- CI red, then fixed: the `web` job's `npm run typecheck` (which is `tsc --noEmit` on
  `apps/web/tsconfig.json`, the config that typechecks test files) rejected
  `workspace-usage-spreadsheet-top.test.ts:26` with `TS2459: Module './workspace-view.js' declares
  'ActivityUsageSource' locally, but it is not exported` - `workspace-view.ts:136` imports that type from
  `workspace-activity-usage.ts:38` without re-exporting it. The unit's local gate had only run
  `tsc -p tsconfig.build.json --noEmit`, which excludes the tests, so the head read green locally and red
  on CI. Commit `b6699f9ee` moves the import to the owning module; no product code changed. From this unit
  on the line's typecheck gate is `node ./node_modules/typescript/bin/tsc --noEmit` in `apps/web` (CI's
  config) in addition to the build config.
- Second main move while CI settled: `origin/main` went `11c283e80` -> `3ea8a896d` (#2634, CB-58 - CI-witness
  WS-002..WS-006 harnesses and re-pin the line-5 census), merged here at `e239e4cc2`. The sole conflict was the
  matrix's §2.1 head again, resolved as the union of the two 2026-12-21 rows (each re-checked at 5 pipes).
  `git diff --name-only 11c283e80 origin/main` over `apps/web/src`, `docs/qa/tools/v26-help-parity-audit` and
  `docs/workspace/evidence/v26-keyboard-parity-2026-12-01` names exactly four files - `line5-closure-census.mjs`,
  `scenario-artifact-shape-probe.mjs`, `scenario-contract-parity.mjs`, `scenario-register-row-sync.mjs` - none of
  them product source, a parity ledger, or one of the three gate scripts, so the ten combined-tree legs carry.
  Re-proved on `e239e4cc2`: default-config `tsc --noEmit` exit 0, the three parity `--check` gates exit 0, and
  `workspace-usage-spreadsheet-top.test.ts` tests 12 / pass 12 / fail 0.

## Residual

- Help `:19738`'s Top Layout toolbar button: CLOSED by WS-003 on 2026-12-21 `feat/line3-ws003-top-layout-rail` — see `docs/workspace/evidence/line3-ws003-top-layout-rail-2026-12-21/register.md`. What this unit recorded as
  the cost of a rail family is what that unit paid: the `top-layout` family now sits after `bottom-layout`, the seventeen-family pin became eighteen in the rails test and the Chromium harness, `cubi-command-register.tsv` regenerated to 133 commands / 24 families, and `Help v26 Ch.2 :6045-6048` supplies the fourth Show-on-Top row this register called a divergence — so the divergence is now corroborated by Ch.2's own table rather than resting on Ch.7 :19734's three rows alone. The other two routes are wired, so the display is reachable.
- No browser witness on this unit: the pane's geometry comes from the same `.cp-p6-split` grid the
  Activity Network half was witnessed on, and the host has one writable line; the assertions above are
  the unit's evidence.
