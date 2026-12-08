# WIRED rows -- executable scenarios and required evidence

- Matrix: `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`
- Generated from HEAD `ef508b649d890be2090b762d22fb633875c68d91` on `feat/line3-help-parity-2026-12-07` by `build-wired-scenario-plan.py`
- Rows: 61 of 76 requirement rows (49 WIRED_WRITE, 12 WIRED_READ)

These rows are not re-audited. Each block below is the scenario to run and the
evidence a future run has to attach. Candidate test paths are name-overlap guesses
against the git index; they are leads to confirm, never proof of coverage.

Evidence rules that apply to every row:

1. Record `git rev-parse HEAD` before and after the run; a status change is only
   valid for the SHA that produced the observation.
2. Paste the exact command and its real output (test counts, response codes).
3. A row may not become VERIFIED without an observed result: a passing test, or a
   Preview capture at the stated viewport/locale. File existence is not evidence.
4. A defect found while running a scenario is fixed in code on this branch, tested,
   and reported -- the matrix itself is edited only by its single author.

## WS-002 -- Menu bar with nested, active-window-aware commands

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Working with Toolbars and Menus -- Global menu/command registry
- Required proof (matrix): Each command maps to stable ID, window, permission and action

**Scenario**

1. Each command maps to stable ID
2. window
3. permission
4. action

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/client-sync/src/voice-command.test.ts`
- `apps/web/src/ai-action-client.test.ts`
- `apps/web/src/ai-action-wbs.test.ts`
- `apps/web/src/global-admin.test.ts`

## WS-003 -- Toolbar families, icons, tooltips and shortcut mappings

- Matrix status: `WIRED_READ`
- Source / surface: Help: Toolbar and Icon Reference -- Main toolbar groups
- Required proof (matrix): Icon-to-command audit, tooltip, keyboard and disabled states

**Scenario**

1. Icon-to-command audit
2. tooltip
3. keyboard
4. disabled states

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-icons.test.ts`
- `apps/client-sync/src/voice-command.test.ts`
- `apps/web/src/workspace-command-help.test.ts`
- `apps/web/src/workspace-shortcut-preferences.test.ts`

## WS-004 -- Window tabs, close, reorder, dirty state and lifecycle

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Using Main Windows -- Window-tab manager
- Required proof (matrix): Duplicate-open, switch, close and unsaved-change tests

**Scenario**

1. Duplicate-open
2. switch
3. close
4. unsaved-change tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/client-sync/src/language-pack-lifecycle.test.ts`
- `apps/web/src/language-manager-route.test.ts`
- `apps/web/src/p6-interchange-api.test.ts`
- `apps/web/src/p6-interchange-panel.test.ts`

## WS-005 -- Context/shortcut menus on selected records and blank surfaces

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Use Shortcut Menus -- Context-menu engine
- Required proof (matrix): Context matrix across all windows and hit targets

**Scenario**

1. Context matrix across all windows
2. hit targets

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-register-context-menu.test.ts`
- `apps/web/src/enterprise-records.test.ts`
- `apps/web/src/project-context.test.ts`
- `apps/web/src/workspace-context-add.test.ts`

## WS-006 -- Multi-selection and keyboard selection behavior

- Matrix status: `WIRED_READ`
- Source / surface: Help: Select Multiple Items / Hot Keys -- Selection manager
- Required proof (matrix): Mouse/keyboard selection, range, modifier and focus tests

**Scenario**

1. Mouse/keyboard selection
2. range
3. modifier
4. focus tests

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/language-manager-route.test.ts`
- `apps/web/src/p6-report-print-field-selection.test.ts`
- `tests/scheduling/test_multi_project_float.py`

## WS-007 -- Layout save/open, top/bottom view and restore

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Customizing Activity Layouts / Tracking Layouts -- Layout manager
- Required proof (matrix): Save, reopen, refresh, revision conflict and reset tests

**Scenario**

1. Save
2. reopen
3. refresh
4. revision conflict
5. reset tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)
- pytest against the WSGI app / service layer
- node --test via apps/web tsx (src/*.test.ts)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/client-sync/src/conflict-presentation.test.ts`
- `apps/client-sync/src/revision-transport.test.ts`
- `apps/web/src/language-manager-route.test.ts`
- `apps/web/src/p6-field-layout-foundation.test.ts`

## ACT-001 -- Full Activity Table with configurable field columns

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Activity Table / Define Activity Table columns -- Activities / table / Columns dialog
- Required proof (matrix): Complete field chooser, edit/read-only and persistence tests

**Scenario**

1. Complete field chooser
2. edit/read-only
3. persistence tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/p6-columns-dialog.test.ts`
- `apps/web/src/p6-field-chooser.test.ts`
- `apps/web/src/p6-field-editor.test.ts`
- `tests/integration/test_field_resource_persistence.py`

## ACT-002 -- Multi-level group and sort including WBS hierarchy/path

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Grouping and Sorting -- Activities / grouping engine
- Required proof (matrix): Multiple group and sort levels, stable order and saved layout

**Scenario**

1. Multiple group
2. sort levels
3. stable order
4. saved layout

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-grouping.test.ts`
- `apps/web/src/p6-field-layout-foundation.test.ts`
- `apps/web/src/p6-layout-persistence-adapter.test.ts`
- `apps/web/src/ui-layout.test.ts`

## ACT-003 -- Filters, compound conditions and saved filters

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Filtering -- Activities / filter engine
- Required proof (matrix): Apply/combine/save/remove and full-project result count

**Scenario**

1. Apply/combine/save/remove
2. full-project result count

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-activity-filters.test.ts`
- `apps/mobile/src/project-shell.test.ts`
- `apps/web/src/enterprise-projects.test.ts`
- `apps/web/src/project-bootstrap.test.ts`

## ACT-004 -- Group band fonts, colors and row styling

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Change Group Row Fonts and Colors; Format grouping bands -- Activities / WBS group rows
- Required proof (matrix): Per-level styling, readability and semantic color separation

**Scenario**

1. Per-level styling
2. readability
3. semantic color separation

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-grouping.test.ts`
- `tests/p6/test_activity_final_29_semantic_certification.py`
- `tests/p6/test_activity_release26_scope_percent_complete_semantics.py`
- `tests/p6/test_activity_semantic_consolidation.py`

## ACT-005 -- Table font, color and row-height controls

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Change Activity Table Font, Color and Row Height -- Activities / table preferences
- Required proof (matrix): Change, save, reload and reset

**Scenario**

1. Change
2. save
3. reload
4. reset

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/p6-interchange-api.test.ts`
- `apps/web/src/p6-interchange-panel.test.ts`
- `apps/web/src/workspace-change-claim.test.ts`
- `apps/web/src/workspace-exchange.test.ts`

## ACT-006 -- WBS hierarchy plus/minus expand/collapse

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Grouping by Hierarchy; CUBI owner requirement -- Activities / WBS tree rows
- Required proof (matrix): Collapse only selected branch, all depths and persisted state

**Scenario**

1. Collapse only selected branch
2. all depths
3. persisted state

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-wbs-hierarchy.test.ts`
- `tests/backend_p0/test_persisted_wbs_workspace_read.py`
- `tests/integration/test_durable_sync_state.py`
- `tests/integration/test_postgres_sync_state.py`

## ACT-007 -- Collapsed WBS hides/restores matching Gantt rows/bars

- Matrix status: `WIRED_WRITE`
- Source / surface: CUBI owner requirement -- Activities / synchronized table/Gantt view model
- Required proof (matrix): Row/bar identity and vertical alignment assertions

**Scenario**

1. Row/bar identity
2. vertical alignment assertions

**Harness**

- Preview browser (dev server + Playwright/manual capture)
- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/p6-formula-editor-view.test.ts`
- `apps/web/src/workbench-model.test.ts`
- `apps/web/src/workspace-gantt.test.ts`
- `apps/web/src/workspace-model.test.ts`

## ACT-008 -- Gantt timescale, pan, zoom and visible range

- Matrix status: `WIRED_READ`
- Source / surface: Help: Gantt Chart / Timescale -- Activities / Gantt timeline
- Required proof (matrix): Unit/interval/range, scroll-sync and refresh persistence tests

**Scenario**

1. Unit/interval/range
2. scroll-sync
3. refresh persistence tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/client-sync/src/api-sync-transport.test.ts`
- `apps/client-sync/src/sync-runner.test.ts`
- `apps/web/src/p6-layout-persistence-adapter.test.ts`
- `apps/web/src/sync-runtime.language-pack.test.ts`

## ACT-009 -- Gantt bar types, shape, fill, outline, height and position

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Change Gantt Chart Bar Style/Settings -- Activities / Bar Styles dialog
- Required proof (matrix): Per-type style preview and actual rendered geometry

**Scenario**

1. Per-type style preview
2. actual rendered geometry

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/p6/test_activity_actual_cost_units_typed_evidence.py`
- `apps/web/src/p6-columns-dialog.test.ts`
- `apps/web/src/workspace-dialogs.test.ts`
- `apps/web/src/workspace-gantt.test.ts`

## ACT-010 -- Gantt labels, filters, legend and background lines

- Matrix status: `WIRED_READ`
- Source / surface: Help: Gantt Chart options -- Activities / Gantt options
- Required proof (matrix): Labels, legend, grid and per-bar filter tests

**Scenario**

1. Labels
2. legend
3. grid
4. per-bar filter tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)
- node --test via apps/web tsx (src/*.test.ts)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-activity-filters.test.ts`
- `apps/web/src/bootstrap-labels.test.ts`
- `apps/web/src/p6-activity-wbs-grid.test.ts`
- `apps/web/src/p6-formula-grid-binding.test.ts`

## ACT-011 -- Data Date, progress line, baseline and critical display

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Customize Data Date Line / Progress Line -- Activities / Gantt overlays
- Required proof (matrix): Correct source date and overlay tests

**Scenario**

1. Correct source date
2. overlay tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/scheduling/test_progress_data_date_anchor.py`
- `tests/test_p6_baseline_update.py`
- `tests/test_p6_baseline_update_api.py`
- `tests/integration/test_p6_baseline_postgres_live.py`

## ACT-012 -- Relationship arrows and editing from Gantt

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: View/Create/Edit Relationships in Gantt -- Activities / Gantt connectors
- Required proof (matrix): FS/SS/FF/SF, lag, arrow context menu and persisted readback

**Scenario**

1. FS/SS/FF/SF
2. lag
3. arrow context menu
4. persisted readback

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-register-context-menu.test.ts`
- `apps/web/src/project-context.test.ts`
- `apps/web/src/workspace-context-add.test.ts`
- `apps/web/src/workspace-gantt.test.ts`

## ACT-013 -- Activity Network view and node/edge layout

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Activity Network -- Activities / Network
- Required proof (matrix): Node layout, edge details, selection synchronization

**Scenario**

1. Node layout
2. edge details
3. selection synchronization

**Harness**

- Preview browser (dev server + Playwright/manual capture)
- node --test via apps/web tsx (src/*.test.ts)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-activity-details.test.ts`
- `tests/test_preview_activity_operations.py`
- `apps/web/src/activity-id.test.ts`
- `apps/web/src/activity-operation-idempotency.test.ts`

## ACT-014 -- Activity Details tabs and field completeness

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Customize Activity Details -- Activities / Details
- Required proof (matrix): Tab inventory, field registry and selected-record binding

**Scenario**

1. Tab inventory
2. field registry
3. selected-record binding

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-activity-details.test.ts`
- `tests/integration/test_p6_field_registry_postgres_live.py`
- `tests/integration/test_postgres_p6_field_registry.py`
- `tests/integration/test_postgres_p6_field_registry_api_live.py`

## ACT-015 -- Activity Usage Profile/Spreadsheet

- Matrix status: `WIRED_READ`
- Source / surface: Help: Activity Usage Profiles and Spreadsheets -- Activities / bottom views
- Required proof (matrix): Time-phased values, bucket controls, totals and source binding

**Scenario**

1. Time-phased values
2. bucket controls
3. totals
4. source binding

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/resource-usage.test.ts`
- `apps/web/src/workspace-activity-usage.test.ts`
- `tests/scheduling/test_activity_calendar_resource_leveling.py`
- `apps/client-sync/src/language-pack-client-runtime.test.ts`

## ACT-016 -- Trace Logic view

- Matrix status: `WIRED_READ`
- Source / surface: Help: Trace Logic -- Activities / bottom view
- Required proof (matrix): Predecessor/successor navigation and selection binding

**Scenario**

1. Predecessor/successor navigation
2. selection binding

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-trace-logic.test.ts`
- `apps/web/src/workspace-view-submenu-navigation.test.ts`
- `apps/web/src/p6-formula-editor-view.test.ts`
- `apps/web/src/p6-formula-grid-binding.test.ts`

## ACT-017 -- Right-click menu for WBS, activity, Gantt bar, arrow, blank table and blank chart

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Use Shortcut Menus; CUBI context matrix -- Activities / context-menu engine
- Required proof (matrix): Every target has correct commands and enabled reasons

**Scenario**

1. Every target has correct commands
2. enabled reasons

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-register-context-menu.test.ts`
- `tests/scheduling/test_activity_calendar_context.py`
- `apps/web/src/activity-id.test.ts`
- `apps/web/src/activity-operation-idempotency.test.ts`

## WBS-001 -- Hierarchical WBS table and chart

- Matrix status: `WIRED_READ`
- Source / surface: Help: Defining WBS / WBS Chart and Table -- WBS window
- Required proof (matrix): Same persisted nodes and ordering in both layouts

**Scenario**

1. Same persisted nodes
2. ordering in both layouts

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-windows.test.ts`
- `tests/backend_p0/test_persisted_wbs_workspace_read.py`
- `tests/scheduling/test_resource_dependent_assignment_windows.py`
- `tests/test_evm_persisted_integration.py`

## WBS-002 -- WBS details, status and weighted milestones

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: WBS Details / Status / Weighted Milestones -- WBS Details
- Required proof (matrix): Field registry and roll-up tests

**Scenario**

1. Field registry
2. roll-up tests

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/integration/test_p6_field_registry_postgres_live.py`
- `tests/integration/test_postgres_p6_field_registry.py`
- `tests/integration/test_postgres_p6_field_registry_api_live.py`
- `tests/integration/test_postgres_p6_field_registry_live.py`

## WBS-003 -- WBS copy/cut/paste/delete protections

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Copy/Cut and Paste a WBS Element; Delete a WBS Element -- WBS window toolbar
- Required proof (matrix): Child/activity reference protection and undo/audit

**Scenario**

1. Child/activity reference protection
2. undo/audit

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/client-sync/src/language-preference-store.test.ts`
- `apps/web/src/activity-id.test.ts`
- `apps/web/src/activity-operation-idempotency.test.ts`
- `apps/web/src/landing-copy.test.ts`

## PRJ-001 -- Authorized project register and hierarchy

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Projects / Add a project to the EPS hierarchy -- Projects window
- Required proof (matrix): Authorization, tree, multi-project selection and filters

**Scenario**

1. Authorization
2. tree
3. multi-project selection
4. filters

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/enterprise-projects.test.ts`
- `tests/integration/test_postgres_reference_projects_live.py`
- `tests/scheduling/test_multi_project_float.py`
- `tests/test_reference_projects_import.py`

## PRJ-002 -- Project Details and defaults

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Project Details / Working with EPS / Defaults tab -- Projects Details
- Required proof (matrix): Field-by-field persistence and defaults application

**Scenario**

1. Field-by-field persistence
2. defaults application

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/enterprise-projects.test.ts`
- `apps/web/src/workspace-project-details.test.ts`
- `tests/integration/test_field_resource_application.py`
- `tests/integration/test_field_resource_persistence.py`

## PRJ-003 -- Project open/close/switch and tab lifecycle

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Open a project / Single-project mode versus multiproject mode -- Workspace and Projects
- Required proof (matrix): Project switch, dirty state, revisions and active tabs

**Scenario**

1. Project switch
2. dirty state
3. revisions
4. active tabs

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-project-tabs.test.ts`
- `apps/web/src/enterprise-projects.test.ts`
- `apps/web/src/workspace-language-switch.test.ts`
- `apps/web/src/workspace-project-details.test.ts`

## REL-001 -- Relationship create/edit/delete and predecessor/successor views

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Linking Activities with Relationships -- Activity Details and relationship view
- Required proof (matrix): Endpoint, type, lag, calendar and revision tests

**Scenario**

1. Endpoint
2. type
3. lag
4. calendar
5. revision tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/p6-formula-editor-view.test.ts`
- `apps/web/src/workspace-activity-details.test.ts`
- `tests/client_sync/test_revision_endpoint.py`
- `tests/p6/test_activity_actual_cost_units_typed_evidence.py`

## RES-001 -- Resource hierarchy/register/details

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Defining Resources -- Resources window
- Required proof (matrix): Resource types, hierarchy, codes and persistence

**Scenario**

1. Resource types
2. hierarchy
3. codes
4. persistence

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-resources.test.ts`
- `tests/integration/test_field_resource_persistence.py`
- `tests/scheduling/test_resource_dependent_assignment_windows.py`
- `apps/web/src/p6-layout-persistence-adapter.test.ts`

## RES-002 -- Roles, proficiency, price/unit rates and limits

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Roles -- Roles window
- Required proof (matrix): Effective date/rate/limit and assignment tests

**Scenario**

1. Effective date/rate/limit
2. assignment tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/scheduling/test_resource_dependent_assignment_windows.py`
- `apps/client-sync/src/language-pack-update.test.ts`
- `apps/web/src/workspace-assignments.test.ts`
- `apps/web/src/workspace-roles.test.ts`

## RES-003 -- Resource assignments grouped by resource

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Resource Assignments -- Resource Assignments window
- Required proof (matrix): Grouping, assignment fields and drill-through

**Scenario**

1. Grouping
2. assignment fields
3. drill-through

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/scheduling/test_external_resource_assignments.py`
- `tests/scheduling/test_resource_dependent_assignment_windows.py`
- `apps/web/src/workspace-assignments.test.ts`
- `tests/integration/test_p6_resource_assignment_postgres_live.py`

## RES-004 -- Resource Usage Profile/Spreadsheet

- Matrix status: `WIRED_READ`
- Source / surface: Help: Resource Usage Profiles and Spreadsheets -- Resource window / assignments
- Required proof (matrix): Availability, limits, overallocation, overtime and bucket tests

**Scenario**

1. Availability
2. limits
3. overallocation
4. overtime
5. bucket tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/resource-usage.test.ts`
- `tests/scheduling/test_external_resource_assignments.py`
- `tests/scheduling/test_resource_dependent_assignment_windows.py`
- `apps/web/src/resource-dictionary.test.ts`

## RES-005 -- Resource curves, shifts and rates over time

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Resource Curves / Shifts / Multiple Prices -- Resources and assignments
- Required proof (matrix): Curve, shift and effective-date calculations

**Scenario**

1. Curve
2. shift
3. effective-date calculations

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-resources.test.ts`
- `tests/resources/test_curves.py`
- `tests/scheduling/test_external_resource_assignments.py`
- `apps/client-sync/src/language-pack-client-runtime.test.ts`

## CAL-001 -- Global/project/resource calendar dictionary

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Defining Calendars -- Calendars window
- Required proof (matrix): Create/edit/copy/delete and scoped assignments

**Scenario**

1. Create/edit/copy/delete
2. scoped assignments

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/resource-dictionary.test.ts`
- `apps/web/src/workspace-calendars.test.ts`
- `tests/scheduling/test_activity_calendar_resource_leveling.py`
- `tests/scheduling/test_external_resource_assignments.py`

## CAL-002 -- Workweek, daily hours, exceptions and holidays

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Edit a project calendar -- Calendar editor
- Required proof (matrix): Effective-calendar preview and scheduler parity

**Scenario**

1. Effective-calendar preview
2. scheduler parity

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/test_preview_calendar_exceptions.py`
- `apps/web/src/calendar-holidays.test.ts`
- `tests/integration/test_calendar_work_hours_postgres_live.py`
- `tests/scheduling/test_calendar_exceptions.py`

## CAL-003 -- Calendar versioning and inheritance

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Edit a project calendar -- Calendar editor / shared core adapter
- Required proof (matrix): Version-bound read, inheritance and immutable snapshot tests

**Scenario**

1. Version-bound read
2. inheritance
3. immutable snapshot tests

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/client-sync/src/workspace-read-cache-adapter.test.ts`
- `apps/desktop/src/shared-scheduling-adapter.test.ts`
- `apps/mobile/src/shared-scheduling-adapter.test.ts`
- `apps/web/src/shared-scheduling-adapter.test.ts`

## SCH-001 -- Schedule dialog, options and Data Date

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Scheduling Projects / Using the Data Date -- Schedule window/dialog
- Required proof (matrix): Typed inputs, option persistence and exact snapshot binding

**Scenario**

1. Typed inputs
2. option persistence
3. exact snapshot binding

**Harness**

- Preview browser (dev server + Playwright/manual capture)
- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/p6/test_schedule_options_metadata_persistence.py`
- `tests/integration/test_p6_schedule_options_metadata_postgres.py`
- `tests/p6/test_schedule_options_metadata_boundary.py`
- `tests/test_schedule_options_numeric_date_validation.py`

## SCH-002 -- CPM, float, critical path and multiple float paths

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Define Critical Activities / Multiple Float Paths -- Shared calculation core / Schedule results
- Required proof (matrix): Full dataset tests and external Version 26 fixture comparison

**Scenario**

1. Full dataset tests
2. external Version 26 fixture comparison

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/test_schedule_calculation_context_repository.py`
- `apps/desktop/src/shared-scheduling-adapter.test.ts`
- `apps/mobile/src/shared-scheduling-adapter.test.ts`
- `apps/web/src/schedule-cycle.test.ts`

## SCH-003 -- Constraints, open ends and relationship lag calendar

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Constraints / Relationship Lag Calendar -- Schedule Options and Activity Details
- Required proof (matrix): Every supported type, units, calendar and diagnostics

**Scenario**

1. Every supported type
2. units
3. calendar
4. diagnostics

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/p6/test_activity_actual_cost_units_typed_evidence.py`
- `tests/p6/test_activity_schedule_performance_variance_typed_evidence.py`
- `apps/web/src/workspace-activity-details.test.ts`
- `tests/integration/test_p6_schedule_options_metadata_postgres.py`

## SCH-004 -- Schedule Check and diagnostics

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Checking Schedules -- Schedule window run-results panel
- Required proof (matrix): Rules, severity, counts and drill-through

**Scenario**

1. Rules
2. severity
3. counts
4. drill-through

**Harness**

- Preview browser (dev server + Playwright/manual capture)
- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/scheduling/test_schedule_checks.py`
- `tests/scheduling/test_schedule_diagnostics.py`
- `tests/test_p6_project_schedule_settings_checkout.py`
- `apps/web/src/p6-capacity-panel.test.ts`

## BASE-001 -- Baseline capture, copy, update and delete

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Creating Baselines -- Baseline manager
- Required proof (matrix): Full activity-level snapshot and immutable identity

**Scenario**

1. Full activity-level snapshot
2. immutable identity

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/p6/test_activity_primary_baseline_typed_evidence.py`
- `tests/p6/test_activity_release26_certification_baseline1.py`
- `tests/p6/test_activity_release26_certification_baseline2.py`
- `tests/p6/test_activity_secondary_baseline_typed_evidence.py`

## BASE-002 -- Primary/secondary/tertiary assignment and comparison

- Matrix status: `WIRED_READ`
- Source / surface: Help: Assign Baselines / Compare Schedules -- Baseline dialog and Gantt
- Required proof (matrix): Assignment, selected baseline and variance field tests

**Scenario**

1. Assignment
2. selected baseline
3. variance field tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/p6/test_activity_primary_baseline_typed_evidence.py`
- `tests/p6/test_activity_secondary_baseline_typed_evidence.py`
- `tests/p6/test_activity_tertiary_baseline_typed_evidence.py`
- `tests/test_p6_baseline_assignment_and_conversion.py`

## PRO-001 -- Update progress for one/all/selected activities

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Updating Projects / Update Progress -- Progress window and Activity Details
- Required proof (matrix): Explicit scope preview, validation, revision and readback

**Scenario**

1. Explicit scope preview
2. validation
3. revision
4. readback

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-activity-details.test.ts`
- `apps/web/src/workspace-activity-scope.test.ts`
- `tests/integration/test_activity_progress_history_postgres_live.py`
- `tests/p6/test_activity_release26_scope_percent_complete_semantics.py`

## PRO-002 -- Apply actuals and store period performance

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Apply Actuals / Store Period Performance -- Progress and period tools
- Required proof (matrix): Unit/cost/date reconciliation and immutable period records

**Scenario**

1. Unit/cost/date reconciliation
2. immutable period records

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-period-actuals.test.ts`
- `tests/p6/test_activity_actual_cost_units_typed_evidence.py`
- `tests/scheduling/test_progress_data_date_anchor.py`
- `tests/test_cost_expense_store.py`

## PRO-003 -- Earned Value and cost analysis

- Matrix status: `WIRED_READ`
- Source / surface: Help: Earned Value / Analyze Costs -- Cost/EVM window
- Required proof (matrix): PV/EV/AC/EAC/ETC/indices with missing-input behavior

**Scenario**

1. PV/EV/AC/EAC/ETC/indices with missing-input behavior

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/p6/test_activity_earned_value_remaining_typed_evidence.py`
- `tests/scheduling/test_earned_value.py`
- `tests/test_p6_earned_value_http.py`
- `tests/test_p6_earned_value_period_series.py`

## TRK-001 -- Tracking layout lifecycle and sharing

- Matrix status: `WIRED_READ`
- Source / surface: Help: Tracking Layouts -- Tracking window
- Required proof (matrix): Save/open/share/import/export/delete tests

**Scenario**

1. Save/open/share/import/export/delete tests

**Harness**

- Preview browser (dev server + Playwright/manual capture)
- node --test via apps/web tsx (src/*.test.ts)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/client-sync/src/language-pack-lifecycle.test.ts`
- `apps/desktop/src/shared-scheduling-adapter.test.ts`
- `apps/mobile/src/shared-scheduling-adapter.test.ts`
- `apps/web/src/p6-field-layout-foundation.test.ts`

## DOC-001 -- Document register, categories/status and assignments

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Work Products and Documents -- Documents window
- Required proof (matrix): CRUD, linking, opening and authorization

**Scenario**

1. CRUD
2. linking
3. opening
4. authorization

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-documents.test.ts`
- `tests/architecture/test_production_runtime_documents_wiring.py`
- `tests/test_preview_documents.py`
- `apps/web/src/workspace-assignments.test.ts`

## COST-001 -- Expenses, accrual categories and activity assignment

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Expenses -- Expenses and Activity Details
- Required proof (matrix): Create/edit, accrual, category and activity linkage

**Scenario**

1. Create/edit
2. accrual
3. category
4. activity linkage

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-activity-details.test.ts`
- `apps/web/src/activity-id.test.ts`
- `apps/web/src/activity-operation-idempotency.test.ts`
- `apps/web/src/p6-activity-wbs-grid.test.ts`

## COST-002 -- Cost Account hierarchy and default

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Cost Accounts -- Cost Accounts dictionary
- Required proof (matrix): Parent/child, default, edit/copy/delete

**Scenario**

1. Parent/child
2. default
3. edit/copy/delete

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/integration/test_cost_account_register_postgres_live.py`
- `tests/integration/test_p6_cost_account_postgres_live.py`
- `tests/test_p6_cost_account_http_routes.py`
- `tests/test_p6_cost_account_repository.py`

## COST-003 -- Budget, spending and funding sources

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Budgeting -- Budget/Funding window
- Required proof (matrix): Periodized amounts, totals and variance

**Scenario**

1. Periodized amounts
2. totals
3. variance

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-budget.test.ts`
- `apps/web/src/workspace-resources.test.ts`
- `apps/web/src/workspace-windows.test.ts`
- `tests/integration/test_budget_postgres_live.py`

## ISSUE-001 -- Issues, assignment, status, notification and history

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Issues -- Issues window
- Required proof (matrix): CRUD, ownership, history and drill-through

**Scenario**

1. CRUD
2. ownership
3. history
4. drill-through

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/scheduling/test_resource_dependent_assignment_windows.py`
- `apps/web/src/workspace-assignments.test.ts`
- `apps/web/src/workspace-field-issues.test.ts`
- `apps/web/src/workspace-issues.test.ts`

## THR-001 -- Threshold definitions, monitoring and generated issues

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Thresholds -- Thresholds window
- Required proof (matrix): Threshold engine, monitor run and issue linkage

**Scenario**

1. Threshold engine
2. monitor run
3. issue linkage

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-field-issues.test.ts`
- `apps/web/src/workspace-issues.test.ts`
- `apps/web/src/workspace-thresholds.test.ts`
- `tests/test_preview_issues.py`

## RISK-001 -- Risk register, categories, assignments and response

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Risks -- Risks window
- Required proof (matrix): Exposure/response and project linkage

**Scenario**

1. Exposure/response
2. project linkage

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-risks.test.ts`
- `tests/test_preview_risks.py`
- `apps/mobile/src/project-shell.test.ts`
- `apps/web/src/enterprise-projects.test.ts`

## RPT-001 -- Report register, wizard/editor and batch runs

- Matrix status: `WIRED_WRITE`
- Source / surface: Reporting Guide / Help: Reports -- Reports window
- Required proof (matrix): Create, validate, run, preview and output readback

**Scenario**

1. Create
2. validate
3. run
4. preview
5. output readback

**Harness**

- Preview browser (dev server + Playwright/manual capture)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-reports.test.ts`
- `tests/test_preview_cost_register.py`
- `apps/web/src/p6-field-editor.test.ts`
- `apps/web/src/p6-formula-editor-view.test.ts`

## ADM-001 -- Users, security profiles and permission matrix

- Matrix status: `WIRED_READ`
- Source / surface: Administration Guide / Help: Admin -- Administration
- Required proof (matrix): Role permission matrix and cross-scope denial tests

**Scenario**

1. Role permission matrix
2. cross-scope denial tests

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/test_security_profiles_http.py`
- `tests/test_security_profiles_v26.py`
- `apps/web/src/workspace-activity-scope.test.ts`
- `apps/web/src/workspace-administration.test.ts`

## ADM-002 -- System preferences and categories/dictionaries

- Matrix status: `WIRED_WRITE`
- Source / surface: Administration Guide -- Admin Preferences and dictionaries
- Required proof (matrix): Values, defaults, scope and auditing

**Scenario**

1. Values
2. defaults
3. scope
4. auditing

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/test_admin_categories_v26.py`
- `tests/test_migrations_admin_categories.py`
- `apps/web/src/cubi-visual-system.test.ts`
- `apps/web/src/global-admin.test.ts`

## ADM-003 -- Currency, units and financial periods

- Matrix status: `WIRED_WRITE`
- Source / surface: Administration Guide -- Organization/System settings
- Required proof (matrix): Precision, currency and period boundary tests

**Scenario**

1. Precision
2. currency
3. period boundary tests

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `tests/integration/test_production_financial_periods_postgres_live.py`
- `tests/integration/test_postgres_p6_financial_period_repository.py`
- `tests/test_p6_financial_period_api.py`
- `tests/test_p6_financial_period_repository.py`

## UTIL-002 -- Search, import/export and data exchange

- Matrix status: `WIRED_WRITE`
- Source / surface: Help: Find / Import/Export / Remote Projects -- Workspace tools
- Required proof (matrix): Full-field round-trip and validation/error tests

**Scenario**

1. Full-field round-trip
2. validation/error tests

**Harness**

- pytest against the WSGI app / service layer

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-activity-export.test.ts`
- `apps/web/src/workspace-exchange.test.ts`
- `apps/web/src/workspace-field-assurance.test.ts`
- `apps/web/src/workspace-field-issues.test.ts`

## UTIL-003 -- Full project and layout backup/recovery

- Matrix status: `WIRED_WRITE`
- Source / surface: CUBI owner requirements -- Workspace Settings / Recovery
- Required proof (matrix): Backup, restore, authorization, integrity and audit

**Scenario**

1. Backup
2. restore
3. authorization
4. integrity
5. audit

**Harness**

- node --test via apps/web tsx (src/*.test.ts)

**Evidence to attach**

- SHA before/after: `ef508b649d890be2090b762d22fb633875c68d91`
- Command line + full result counts (no paraphrase).
- For browser claims: viewport, locale, and the saved capture under `docs/workspace/evidence/<row-id>-<date>/`.
- For server claims: response code, persisted record re-read, and the audit event id.

**Candidate test targets (leads, unconfirmed)**

- `apps/web/src/workspace-layout-settings.test.ts`
- `apps/web/src/workspace-backup.test.ts`
- `apps/web/src/workspace-layout-selector.test.ts`
- `apps/web/src/workspace-project-details.test.ts`

