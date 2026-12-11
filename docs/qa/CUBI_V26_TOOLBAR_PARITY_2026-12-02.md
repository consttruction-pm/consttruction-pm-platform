# CUBI Engineering - P6 Professional v26 toolbar parity (chapter 2, 2026-12-02)

Authority: **P6 Professional Help v26**, chapter 2 (Using Toolbars), extracted from
`docs/reference/help/engineering-v26/pages.txt` with printed page numbers. P6 EPPM v26 governs the Enterprise
environment and is deliberately not used here (AGENTS.md). Generated tables:

| file | role |
| --- | --- |
| `docs/qa/tools/v26-help-parity-audit/help-toolbar-register.tsv` | the 139 Help toolbar rows (toolbar, menu path, printed page, shortcut) |
| `docs/qa/tools/v26-help-parity-audit/cubi-command-register.tsv` | the canonical CUBI catalogue: 125 rail commands / 23 families, parsed from `apps/web/src/workspace-toolbar-registry.ts` |
| `docs/qa/tools/v26-help-parity-audit/toolbar-verdicts.tsv` | this audit's determination per Help row (status, CUBI target, evidence) |
| `docs/qa/tools/v26-help-parity-audit/help-toolbar-parity.tsv` | the joined output, rebuilt by `build-toolbar-parity.mjs`; `--check` fails on any drift |

A row is only counted as working when a live browser proved it. Keyboard and menu-bar parity lives in
`CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`, right-click surfaces in `CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.md`.

## Status vocabulary

- **MATCH** - a CUBI command implements the Help button and is reachable from the rail or the menu.
- **PARTIAL** - the behaviour ships, with one named part missing.
- **MENU_ONLY** - the command exists on the menu bar but not on the rail (rail placement is cosmetic, §5). No row
  needed this status: every MENU-only candidate is reached through the same command id from the rail.
- **ENTERPRISE_SCOPE** - drives P6 EPPM / Unifier data, outside the Engineering catalogue.
- **P6_DESKTOP_ONLY** - a desktop/OS capability with no web contract.
- **DOCUMENTED_DIVERGENCE** - CUBI answers the Help intent through a different shipped mechanism; the row names both.
- **GAP** - CUBI lacks it. Each GAP row states the missing server contract or the file that must change.

## Totals

Rows: **139** Help toolbar commands across **17** Help toolbars.

| status | rows |
| --- | --- |
| MATCH | 78 |
| GAP | 27 |
| PARTIAL | 18 |
| ENTERPRISE_SCOPE | 7 |
| DOCUMENTED_DIVERGENCE | 5 |
| P6_DESKTOP_ONLY | 4 |

Per toolbar (MATCH / PARTIAL / GAP / ENTERPRISE_SCOPE / P6_DESKTOP_ONLY / DIVERGENCE):

| toolbar | rows | MATCH | PARTIAL | GAP | ENTERPRISE | DESKTOP | DIVERGENCE |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Action | 13 | 9 | 1 | 0 | 3 | 0 | 0 |
| Assign | 6 | 5 | 1 | 0 | 0 | 0 | 0 |
| Bottom Layout | 7 | 5 | 2 | 0 | 0 | 0 | 0 |
| Dictionaries | 10 | 1 | 4 | 5 | 0 | 0 | 0 |
| Display | 15 | 8 | 3 | 0 | 0 | 3 | 1 |
| Edit | 14 | 9 | 0 | 3 | 0 | 1 | 1 |
| Enterprise | 8 | 5 | 0 | 2 | 1 | 0 | 0 |
| Find | 3 | 2 | 0 | 1 | 0 | 0 | 0 |
| Layout | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| Move | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| Print | 4 | 1 | 0 | 2 | 0 | 0 | 1 |
| Project | 12 | 8 | 2 | 1 | 0 | 0 | 1 |
| Publish | 3 | 0 | 0 | 0 | 3 | 0 | 0 |
| Reports | 3 | 0 | 3 | 0 | 0 | 0 | 0 |
| Standard | 5 | 4 | 1 | 0 | 0 | 0 | 0 |
| Tools | 19 | 8 | 1 | 10 | 0 | 0 | 0 |
| Top Layout | 4 | 1 | 0 | 3 | 0 | 0 | 0 |

## Ledger correction - 2026-12-03

Two rows were stale against `main @ 9a1e2f6`. The activity-code contract and command
landed with the audit code waves (#2222), but the verdict table still described the
pre-implementation state.

| row | before | after | evidence |
| --- | --- | --- | --- |
| Assign Toolbar > Activity Codes | GAP | **MATCH** | `dict.activity-codes` runs `tools.activity-codes` (`apps/web/src/main.ts:2366`), which selects the Codes tab; the tab reads `GET /p6/codes` and writes `POST`/`DELETE /p6/code-assignments`. E2E scene 08 at `9a1e2f6`: assign `ACTIVITY_STATUS::IP`, remove the same pair, table rendered by value and by description (`docs/workspace/evidence/table-layout-line-numbers-prefs-v26-audit-2026-12-03-qoder-mainv7/`) |
| Dictionaries Toolbar > Activity Codes | GAP | **PARTIAL** | Same command opens the Codes tab, but no workspace editor calls `POST /api/projects/<id>/p6/codes` (`project_lifecycle_routes.py:6847`), so the dictionary itself cannot be maintained from the UI |

The rebuild is mechanical: `node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs`
and `--check` both pass at 139 rows / 139 verdicts. The coverage ledger was regenerated
from the same inputs (974 topics; `AUDITED_ROW` 59, `NOT_AUDITED` 151 unchanged - the
credit for the new MATCH is visible in the Activity Codes topic's audit evidence).

The administrative rows that wait on the missing Administration Guide (G57530-01) are
listed with their closure criteria in
[`CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md`](CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md).

## Ledger correction - 2026-12-11 (CB-26 reports witness)

Three Reports Toolbar rows, one Enterprise reason and the §3 disabled-command list were stale
against the tree the CB-26 cascade ran on (`6d7f1d91a`). The chapter-2 cut described a CUBI with no
report store at all; the cascade pressed `Alt-T, P, P/G/B` and `Alt-T, W` in a real Chrome against
the served build and read the registers back from the server, so the surfaces exist, state their own
emptiness, and write.

| row | before | after | evidence |
| --- | --- | --- | --- |
| Reports Toolbar > Report Wizard | GAP ("No report renderer or template store exists"; rail row disabled with `REASONS.reports`) | **PARTIAL** | `docs/workspace/evidence/line5-reports-flyout-v26-2026-12-11/reports-cascade-v26.json` S1 + S5: the shell row `tools.generate-report` is enabled and runs `dialog.report-wizard`; the wizard offers 3 catalogue subjects agreeing across the wizard wait (activities, resources, risks), the list route (3) and the catalogue route (3), 8 columns for subject "activities", and Finish moved the stored register 0 -> 1 with the definition read back in the Reports window (1 row) |
| Reports Toolbar > Report Groups | GAP ("Report groups organise saved reports, which the missing report store depends on") | **PARTIAL** | same artifact S4: `dialog.report-groups` opens over the stored outline, states its emptiness at open ("No groups stored yet. Add names the outline below the Reports window r"), and one POST takes the register 0 -> 1 with ["GRP-CB26-6D7F1D952841"] listed in the dialog afterwards |
| Reports Toolbar > Batch Reports | GAP ("a job queue that does not exist") | **PARTIAL** | same artifact S5 + S6: the member-add control accepts the definition the wizard stored in the same run ("RPT-CB26-6D7F1D952841"), create is gated until it is in the draft, and the read-back batch holds `members: ["RPT-CB26-6D7F1D952841"]` after 0 -> 1 |
| Enterprise Toolbar > Reports | MATCH with an unevidenced reason | MATCH (witnessed) | same artifact S3 + S5: the Reports window tab opens over `serverRows 0` with the empty-register note ("No report definitions are stored for this project."), and lists 1 row after the wizard write |

What the flip does not claim: no stored definition was previewed or exported, and no batch was run
- the `Run` control's presence is proved (`runControl true`), its outcome is not. So the renderer and
the run queue stay in the GAP register below, and `workspace-dialog-inventory.md` line 64
"Reports runner" stays Missing.

`node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs` and `--check` both pass at 139
rows / 139 verdicts. The two tally tables in this file were rebuilt from that generated TSV, and the
drift measured before the rebuild was four status labels (MATCH 71 -> 78, GAP 32 -> 27, PARTIAL 19 ->
18, DOCUMENTED_DIVERGENCE 6 -> 5) and four toolbar rows (Action, Reports, Standard, Tools): earlier
units flipped verdicts without recounting this file. `cubi-command-register.tsv` was regenerated by
`extract-cubi-commands.mjs` and now reads 125 commands / 23 families with 54 carrying a disabled
reason, of which 9 carry `disabledReason: always(...)`.

The GAP register carried two more rows that other units had already closed. "currency dictionary in
`administration_persistence.py`" is shipped - `toolbar-verdicts.tsv` line 13 is MATCH on PR #2280 - and
what is actually dead is the `enterprise.currencies` rail command, which still carries
`disabledReason: always(R.currencies)`; the row is restated as that. "Level Resources dialog bound to the
existing leveling resolver (RES-002 MAPPED_NOT_PROVEN, Issue #1468)" is CB-16's closed work - line 120 is
MATCH, the dialog reads and writes the resolver, and `ENG-KEY-K133` is VERIFIED on Help's `Shift+F9` chord -
so the row now names only the five Help leveling rows the engine does not apply.

## Fixes shipped in this wave

Each entry follows the audit chain: expected from Help, BEFORE, root cause, fix, AFTER, evidence.

### 1. Rail buttons that name a window were decorative (product defect)

- **Expected**: chapter 2 presents rail icons as executable commands; the Navigation family icons and Baselines
  name windows.
- **BEFORE**: the rail rendered `data-desktop-window` on the button, the button looked enabled, and clicking it did
  nothing.
- **Root cause**: the tool rails render into `#workspace`, which is a sibling of `.cp-desktop-host`, so the shell's
  click router (`apps/web/src/workspace-desktop-shell.ts:2327`) never sees them. `apps/web/src/workspace-view.ts`
  delegated `[data-desktop-command]` but not `[data-desktop-window]`, and no other listener read that attribute.
  This was found by executing the click in a real browser, not by reading code.
- **Fix**: `[data-desktop-window]` added to the workspace-view delegation selector and routed through a new
  `onDesktopWindow` option, wired in `apps/web/src/main.ts` to the same `activateWindow` the menu bar, the workspace
  menu and the tabs use. No second navigation path was introduced.
- **AFTER**: `nav.resources` activates the Resources window and mounts its register page
  (`data-resources-mounted="true"`, 2 register controls; this project's resource list returned 0 rows, recorded in
  the evidence). `project.baselines` activates Cost.
- **Regression lock**: `apps/web/src/workspace-toolbar-rails.test.ts` "a rail button that names a window reaches the
  canonical activation" plus the runtime check "a rail icon that names a window activates that window".

### 2. Baselines claimed to be unavailable while the feature ships

- **Expected**: Help lists Baselines on the Project toolbar and in the Project menu.
- **BEFORE**: `project.baselines` (rail), `toolbar.baseline` (icon strip) and `project.baseline` (Project menu) were
  all disabled with "Baseline management is not available in this workspace yet".
- **Root cause**: the disabled reasons were written before the baseline surface existed and never re-checked. The
  Cost page lists stored baselines and captures a new one through `POST /p6/baselines/capture`
  (`apps/web/src/workspace-cost.ts:730`), `main.ts` reads them through `loadBaselines` and paints the baseline bars,
  and `capability-inheritance.ts` already records Baselines as PARTIAL.
- **Fix**: all three now target the canonical Cost window (`win("cost")`), with tooltips naming what the page does.
  `REASONS.baseline` was removed, not reworded, because no surface still needs it.
- **AFTER**: clicking the rail icon opens Cost; `[data-cost-capture-action="new"]` ("Capture baseline") and
  `[data-cost-section="earned-value"]` with its baseline read model are present.
- **What is still missing** (PARTIAL, recorded in the table): Help's *Assign Baselines* dialog that chooses which
  stored baseline is primary/target has no contract, and *Compare baselines* stays disabled (`REASONS.compare`,
  dialog inventory CMP-01 / Issue #1669).

### 3. Update Progress reported as missing

- Same class. `project.progress` in the Project menu said "not available" while the Progress window stores real
  progress facts. It now targets `window: "progress"`, matching the rail command `tools.update-progress`.
  `REASONS.progress` was deleted.

### 4. Security Profiles pointed at nothing while the matrix ships

- **Expected**: Help's Admin/Action Security Profiles row answers "what may this role do".
- **BEFORE**: `enterprise.security` was disabled with "Security profiles are not available in this workspace yet".
- **Root cause**: CUBI's answer to that question is the Administration page's Permission Matrix, generated from the
  same authorization policy every API call is enforced against
  (`apps/web/src/workspace-administration.ts`, `/permission-matrix`). The row was never pointed at it.
- **Fix**: `enterprise.security` now runs `admin.permissions`, still role-gated by `canAdministerProject`, so a
  planner cannot see the button as executable.
- **AFTER**: as a project administrator the rail click opens Administration on the Permission Matrix tab with the
  generated table rendered.
- **Residual**: *editing* a profile is still missing (dialog inventory row 71), and that is what the Admin menu row
  `admin.security` states. The menu row keeps its translated disabled string so the five locale overlays
  (`workspace-arabic-ui.ts` and siblings) and ENG-KEY-K107 stay consistent; the divergence between the rail (read
  matrix) and the menu row (profile definition) is deliberate and recorded here.

### 5. Dissolve reason corrected

Help defines Edit > Dissolve as deleting the activity and joining its predecessor to its successor with a
finish-to-start relationship (`pages.txt:4784`). CUBI's Dissolve rows model the WBS-band operation instead, so the
rail button said "no server contract" for a capability that has nothing to do with the Help row. The registry reason
(`apps/web/src/workspace-toolbar-registry.ts:133`) now states both facts; the row is reclassified GAP because no
command performs delete-and-join.

## Inactive commands, all determined (§3)

The catalogue holds 125 rail commands across 23 families; `node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs` regenerates
`cubi-command-register.tsv` from `apps/web/src/workspace-toolbar-registry.ts`, and it records 54 of them as carrying a disabled reason.
Those split into:

| class | count | how it was settled |
| --- | --- | --- |
| unconditional (`disabledReason: always(...)`) | 9 | each one is listed below with the surface that owns the behaviour or the contract that is missing |
| conditional (`whenWindow(...)`, capability callbacks, `adminOnly` role gate) | the remaining 45 | correct by design; a test asserts a window-scoped command states its reason outside its windows ("a command shown outside the window it can act on explains why") and another asserts an administrator command is refused for a non-administrator |

The 9 commands that still carry `disabledReason: always(...)` - read out of the registry rather than recalled - and their disposition:
`project.additional-activities` (DIVERGENCE: one canonical Activities window, window tabs), `edit.fill-down`
(DIVERGENCE: per-record editing in Activity Details), `edit.dissolve` (GAP, see fix 5), `enterprise.currencies`
(GAP: no `currency` code in `DICTIONARY_CODES`, `src/construction_pm/administration_persistence.py:230-241`),
`dict.resource-codes`, `dict.project-codes` (GAP: no code dictionaries),
`publish.pdf`, `publish.excel`, `publish.web` (ENTERPRISE_SCOPE).

Six rows this list carried as permanently disabled no longer carry `disabledReason: always(...)`:
`enterprise.users` (command:admin.users), `enterprise.audit` (command:admin.audit), `enterprise.udfs` (command:admin.udfs), `dict.activity-codes` (command:tools.activity-codes), `print.page-setup` (command:dialog.page-setup), `reports.wizard` (command:dialog.report-wizard). Each is dispositioned by its own verdict row
in `toolbar-verdicts.tsv` instead. The registry's own wording for `enterprise.currencies` ("a currency
dictionary has no server contract") is not settled here: `src/construction_pm/administration_api.py:462-582`
stores currencies with the G57530-01 §6 fields, so that reason string needs its own unit before it is
repeated as a gap.

## GAP register: what has to be built (§10 remaining items)

| missing contract | Help rows blocked by it |
| --- | --- |
| code dictionaries (activity / resource / project) with value rows | Dictionaries x3, Assign Activity Codes |
| UDF deletion, Indicator data type and the Activity Steps / Expenses / Issues / Work Products subject areas; the definition editor over `POST /p6/udfs/{version}` now ships on the Administration UDF tab | Dictionaries User Defined Fields (row stays PARTIAL) |
| the `enterprise.currencies` rail command still carries `disabledReason: always(R.currencies)`, though the currency dictionary itself ships (`toolbar-verdicts.tsv` line 13 is MATCH on PR #2280: `src/construction_pm/administration_persistence.py` AdminCurrency, `administration_api.py:462-582`) - the rail path is dead, not the capability | Action Currencies (Enterprise rail) |
| resource shifts, step-template browser, resource curves | Dictionaries x3 |
| report renderer and the batch run queue (the definition store, the group outline and the batch registry exist and were written on `6d7f1d91a`: `docs/workspace/evidence/line5-reports-flyout-v26-2026-12-11/reports-cascade-v26.json` S4-S6) | Reports x3 (all three PARTIAL), Edit Spell Check target |
| the five of Help's thirteen Level Resources rows that the leveling engine does not apply (the dialog and the eight applied controls shipped with CB-16, which left the verdict row MATCH: `toolbar-verdicts.tsv` line 120, `docs/workspace/architecture/workspace-dialog-inventory.md` "Level Resources - Implemented (CB-16)", `ENG-KEY-K133` VERIFIED on the `Shift+F9` chord) | Tools Level Resources (residual behaviour only) |
| Global Change rule store | Tools Global Change, Find Replace |
| job queue (services and status) | Tools Job Services, Job Status |
| visualizer, check-schedule validator, progress spotlight/line, apply actuals, period-cost recalculation, auto-reorganization | Tools x7 |
| EPS hierarchy model | Enterprise EPS |
| document privacy field | Edit Private/Public Document |
| default-project marker for a session | Project Set Default Project |
| chart-box templates and free-form child arrangement in the layout document | Top Layout x3 |
| baseline compare dialog (CMP-01, Issue #1669) | Project Compare baselines |

Schema, security and production-data changes are required for most of these and are blocked by §9 until approved.

## Verification status

| scope | status | evidence |
| --- | --- | --- |
| Local runtime, working tree at `c6a2098` | **VERIFIED** for fixes 1-4 | `apps/web/e2e/toolbar-rails-v26.mjs` via `docs/qa/tools/v26-help-parity-audit/run-one-spec.sh toolbar-rails-v26 4746 ch2fix6` - SPEC_EXIT=0, 27 checks, 20 screenshots, `docs/workspace/evidence/toolbar-rails-v26-audit-2026-12-02-qoder-ch2fix6/evidence.json` |
| Local runtime, committed state `41c74b3` | **VERIFIED** - reproduced | same spec, `run-one-spec.sh toolbar-rails-v26 4747 ch2confirm1` - SPEC_EXIT=0, 27 checks, 20 screenshots, `docs/workspace/evidence/toolbar-rails-v26-audit-2026-12-02-qoder-ch2confirm1/evidence.json`. The three window checks record `{window: resources, mounted: true, actions: 2}`, `{hasSection: true, captureLabel: "Capture baseline", baselineReadModel: true}` and `{selected: true, table: true}`, so the rail behaviour is proven against the commit and not only against a dirty working tree. The resource register reports 0 rows for `cubi-hq`: mounting and controls are what the check asserts, the row count follows the project's own assignments |
| Web unit suite | 1423 passed, 0 failed | `cd apps/web && npx tsx --test src/*.test.ts` after `npm run build` |
| Official Preview | **BLOCKED** | the fixes live on `audit/v26-keyboard-parity-2026-12-01` (PR #2215, open). `origin/main` is `c7d356e`, so `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app/app?project=cubi-hq&view=live` cannot show them until the branch is merged; merge is handled by the owner |

Disclosed iterations, kept visible because the earlier failures were harness, not product: `ch2fix1` failed on the
window wait (routing defect, fixed above), `ch2fix2`/`ch2fix3` failed on a wait selector that read the first
`[data-workspace-menu]` element, which is always the Activities pane, and on asserting `[data-resource-tab]`, a
detail-pane control that only exists for a selected resource. `ch2fix4` failed on the same class of selector, and
`ch2fix5` isolated the third product issue (Administration wait). No expectation was relaxed to make a check pass:
every selector change is documented against the markup that renders it, and the final run exercises the real clicks.
`ch2confirm1` then re-ran the spec on the committed head to show the result does not depend on uncommitted files.

## Reproduce

```bash
cd apps/web && npm run build && npx tsx --test src/workspace-toolbar-rails.test.ts
node docs/qa/tools/v26-help-parity-audit/extract-cubi-commands.mjs
node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check
bash docs/qa/tools/v26-help-parity-audit/run-one-spec.sh toolbar-rails-v26 4746 ch2fix6
bash docs/qa/tools/v26-help-parity-audit/run-one-spec.sh toolbar-rails-v26 4747 ch2confirm1
node docs/qa/tools/v26-help-parity-audit/build-stage1-doc.mjs --check
```

`build-toolbar-parity.mjs --skeleton` regenerates the verdict table's key column only; the determinations in
`toolbar-verdicts.tsv` are the audit's output and are reviewed by hand.
