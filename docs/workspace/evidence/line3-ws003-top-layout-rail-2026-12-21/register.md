# Line 3 / WS-003 — Top Layout tool-rail family (2026-12-21)

Branch `feat/line3-ws003-top-layout-rail`. Help authority: P6 Professional V26 HTML Help G57535-02,
Ch.2 "Top Layout Toolbar", `docs/reference/help/engineering-v26/pages.txt:6005-6080`; the page footers
that close the table sit at `:6034` ("Page 78 of 93") and `:6096` ("Page 79 of 93"), so the printed pages
are 78-79. The family was placed after `bottom-layout` because the corpus prints "Bottom Layout Toolbar"
(`:4240`, printed p.49 of 93) first.

## Shipped rows

| Help rows | Button | Registry id | Default per Help | Target |
|---|---|---|---|---|
| `:6012-6014` | Table | `top.table` | Yes | `view.top-table` |
| `:6015-6016` | Gantt Chart | `top.gantt` | Yes | `view.top-table-gantt` |
| `:6018-6026` | Activity Network | `top.network` | Yes | `view.top-network` |
| `:6040-6042` | Relationship Lines | `top.relationships` | Yes | `view.toggle-relationship-lines` |
| `:6045-6048` | Activity Usage Spreadsheet | `top.usage-spreadsheet` | No | `view.top-usage-spreadsheet` |

`defaultVisible` is Help's "Displays by default?" column verbatim; the Bottom Layout table
(`:4240-4290`) prints no such column, so those rows keep the audit's own choice. The four pane rows route to
the commands the View ▸ Show on Top menu already runs, and the rail context reads
`readWorkspaceTopLayout` / `isWorkspaceTopLayoutAvailable` (`workspace-view.ts:433-443`, `:470-483`) instead
of a second rule, so the icon, the menu row and the painted split cannot disagree. `top.relationships` is
rail-only: Help prints "None" for its menu command, so `view.toggle-relationship-lines` is a new
`DesktopCommand` that flips `showGanttRelationships` (`workspace-model.ts:269`, default `true` at `:359`) —
the same field the Gantt header control writes (`main.ts:7364`).

## Not shipped, with Help's own range

- `:6043-6044` chart view (Projects, Resources, WBS): CUBI's WBS chart/table switch is a window-local toggle
  (`workspace-view.ts` `data-wbs-view`), and a second owner would let the rail and the WBS header disagree.
- `:6049-6051`, `:6052-6054` Project Profile / Gantt Profile columns and top window: Help prints "None" for
  the menu command and the Tracking window has no profile-split surface.
- `:6055-6058` Resource Usage Spreadsheet in the top layout: contradicts Ch.7 `:19835-19836`, which says the
  resource usage view "is available only in the bottom layout". Help gives no decision, so the conservative
  path is taken: the row stays bottom-only and the contradiction is recorded here rather than resolved by
  inventing a surface. DIVERGENCE is a proposal only; the owner decides fix-forward or claim rewrite.
- `:6059-6067` Arrange Children / Align Children: already GAP verdicts (`toolbar-verdicts.tsv:137-138`); no
  layout document stores free-form child offsets.
- `:6068-6074` Chart Box Template: already MATCH via `dialog.chart-box-template`; the shell ships
  `view.chart-box` and `toolbar.chart-box`, so no duplicate button was added.

## Audit findings this unit produced

1. `build-toolbar-parity.mjs` resolved a Help leaf by registry label alone, so the moment two families
   printed the same name, a Bottom Layout row proposed the other family's command: with `top.usage-spreadsheet`
   registered, the row `Bottom Layout Toolbar | Activity Usage Spreadsheet` (`:4264`, printed p.49) began
   proposing `top.usage-spreadsheet`. Help's toolbar column now chooses between same-label candidates
   (`resolveRail`). The repair also returns two rows main had mis-proposed: `Display Toolbar | Expand All`
   and `| Collapse All` move from `critical.*` to `display.*`, which is what their curated verdicts name.
2. `cubi-command-register.tsv` on main was stale: regenerating it adds
   `tools.project-checker`, `tools.monitor-thresholds`, `tools.period-performance`, `tools.job-services`
   (absent rows) and corrects `dict.resource-codes`, `dict.project-codes`, `publish.web` to the targets the
   registry actually ships. The file now reports 133 commands / 24 families, of which 5 commands + 1 family
   are this unit's. Nothing reads the register except `extract-cubi-commands.mjs` and
   `register-provenance.mjs`, so the staleness was invisible to every gate.
3. Ch.2 `:6045-6048` prints the menu path "View > Show on Top > Activity Usage Spreadsheet" even though Ch.7
   `:19734` lists only three Show on Top rows. That corroborates the fourth row ACT-015 shipped as a
   documented divergence instead of leaving it a CUBI-only addition; recorded in ACT-015's register.

## Gates, measured on the tree that merges main `2733cdb36`

- `node --import tsx --test` in `apps/web`, per file: `workspace-toolbar-rails.test.ts` 23/23 (six new
  cases: Help row order, default visibility, one pressed pane, disabled reasons, dispatcher reachability, and
  a drift guard that parses the Chromium harness's `RIGHT_FAMILIES` against the registry),
  `workspace-view.test.ts` 145/145 (rail paint: `top.gantt` pressed by default, `top.usage-spreadsheet`
  absent, every `top.*` button disabled with a reason outside the Activities window),
  `workspace-command-help.test.ts` 4/4, `workspace-toolbars.test.ts` 4/4,
  `workspace-shortcut-catalogue.test.ts` 4/4, `workspace-usage-spreadsheet-top.test.ts` 12/12,
  `workspace-tracking-layouts.test.ts` 45/45.
- `node ./node_modules/typescript/bin/tsc --noEmit` (CI's default config, which typechecks the test files)
  exit 0, and `-p tsconfig.build.json` exit 0.
- Three parity gates exit 0: `scan-shortcut-catalogue.mjs --check` (27 rows),
  `build-toolbar-parity.mjs --check` (139 Help rows / 139 verdicts; MATCH 84, PARTIAL 27, GAP 16,
  ENTERPRISE_SCOPE 6, DOCUMENTED_DIVERGENCE 5, P6_DESKTOP_ONLY 1), `build-help-coverage-matrix.mjs --check`
  (974 Help topics; the coverage ledger's own bytes did not change).
- Planted-mismatch control on the shortcut catalogue: the union member in `workspace-desktop-shell.ts` sits
  above `DESKTOP_SHORTCUTS`, so every row's `line` moved by exactly 4. A script compared `HEAD` against the
  regenerated file (header identical, 27 rows, non-`line` columns byte-identical, delta `{4}`), re-read every
  `line` value against the shell source, then mutated one row, got `--check` exit 1, and restored the file
  byte-identically (sha256 `c2dc93e0fc111b3d` before and after) with `--check` green again.
- Citation sweep: `:7318` → `main.ts:7364`, `main.ts:5809` → `:5855`, `workspace-desktop-shell.ts:859` →
  `:863`, `workspace-view.ts:482` → `:481`, each asserted present exactly once after the merge. The first two
  moved with main `2733cdb36`; the third moved with this unit's own union insertion and the fourth was an
  off-by-one, not main's doing.
- After the citation sweep landed, the two suites whose sources it touched and the CI typecheck were re-run on
  that head: rails 23/23, view 145/145, `tsc --noEmit` exit 0.

## Witness note

No Chromium witness was dispatched for this unit. `apps/web/e2e/toolbar-rails-v26.mjs` changed (family list
and six 17-count pins → 18), and no workflow runs it on a PR: `.github/workflows/line5-browser-witness.yml`
is dispatch-only, so the edited harness needs `workflow_dispatch` with `harness`/`sha`/`ref_hint` on the
merge head. That dispatch is line 5's CB-58 path under the new division of labour; the unit test's drift
guard is what keeps the harness honest until then.
