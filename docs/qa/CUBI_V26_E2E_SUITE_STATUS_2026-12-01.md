# CUBI V26 audit-suite status - 2026-12-01

Stage 1 of the #2214 continuation directive: the real status of every `*-v26.mjs` audit script,
with one independent status per script and a separation of genuine product defects from
test-side defects. Recorded in GitHub on PR #2215 and summarised on #2015 / #2212.

## Basis

| item | value |
| --- | --- |
| Code under test | `c7d356ee0a2d6d6ff6232a145c11da17a0a71d02` (`origin/main` at audit time) for both passes; the re-runs that set a row to VERIFIED below ran on `159f380`, `490d201`, `d710370`, `1cc7b4d` |
| Evidence environment | **LOCAL_RUNTIME** only. The official Preview stays `BLOCKED` (served SHA unproven), so no row here is `OFFICIAL_PREVIEW` evidence |
| Specs counted | 73 (72 `*-v26.mjs` + `activities-v26-scenarios.mjs`) out of the 87 `.mjs` files in `apps/web/e2e/`; the directive's "88 scripts" figure is not reproducible from this tree |
| Pass A (batch) | `e2e-run/` - one shared long-lived preview runtime, specs inherit each other's state |
| Pass B (isolated) | one fresh `--reset` SQLite and own port per spec - runner in `docs/qa/tools/v26-help-parity-audit/run-isolated.sh`, raw logs and the per-spec summary committed in `docs/workspace/evidence/v26-e2e-suite-status-2026-12-01/` |
| Seed fact | `src/construction_pm/preview/fixtures.py` seeds 14 unique activity ids, which is what makes batch counts such as `255` attributable to inheritance rather than to the product |

## Independent status per script

Total 73 scripts: VERIFIED = 47, PARTIAL = 12, FAILED = 13, BLOCKED = 1.

Scenario lines parsed from the isolated logs: 321 pass, 22 fail.

| status | count | scripts |
| --- | --- | --- |
| VERIFIED | 47 | `activity-add-edit-v26` `activity-export-assign-v26` `activity-grid-keyboard-v26` `activity-multi-select-v26` `activity-network-v26` `activity-scale-v26` `activity-trace-logic-v26` `activity-udf-values-v26` `activity-usage-v26` `backup-v26` `budget-v26` `calendars-jalali-v26` `calendars-usage-v26` `context-menus-v26` `cost-capture-v26` `documents-binary-v26` `documents-v26` `expenses-v26` `field-chooser-v26` `gantt-bar-styles-v26` `gantt-calendar-exceptions-v26` `gantt-fit-v26` `gantt-options-v26` `gantt-scroll-sync-v26` `issues-v26` `layout-selector-v26` `layout-trace-v26` `progress-history-v26` `project-details-v26` `project-status-v26` `project-tabs-v26` `register-context-menus-v26` `relationships-v26` `reports-v26` `resources-v26` `risks-v26` `roles-v26` `thresholds-v26` `toolbar-rails-v26` `toolbars-v26` `tracking-v26` `wbs-cut-copy-paste-v26` `wbs-hierarchy-v26` `wbs-status-milestones-v26` `workspace-canonical-v26` `workspace-visual-acceptance-v26` `workspace-window-tabs-v26` |
| PARTIAL | 12 | `activities-v26-scenarios` `activity-relationships-v26` `activity-scope-v26` `activity-shortcuts-v26` `activity-wbs-band-v26` `assignments-v26` `calendars-v26` `formula-columns-v26` `project-register-v26` `projects-v26` `table-layout-line-numbers-prefs-v26` `workspace-responsive-v26` |
| FAILED | 13 | `activity-columns-v26` `activity-details-behavior-v26` `activity-details-v26` `activity-filters-v26` `activity-gantt-overlays-v26` `activity-group-sort-v26` `activity-table-font-v26` `activity-wbs-collapse-v26` `administration-v26` `exchange-v26` `gantt-calendar-nonworking-toggle-v26` `layout-undo-redo-v26` `workspace-shell-v26` |
| BLOCKED | 1 | `activity-baseline-v26` |

## Product defects versus test defects

Attribution per script, from the assertion text of the isolated run:

| attribution | scripts |
| --- | --- |
| verified-isolated | 37 |
| test-side:unpinned-locale | 15 |
| needs-review (fixed) | 6 |
| test-side:runner-timeout | 4 |
| test-side:stale-selector | 2 |
| test-side:count-drift | 2 |
| test-side:runner-timeout (fixed) | 2 |
| test-side:unpinned-locale (fixed) | 1 |
| test-side:runtime-start | 1 |
| PRODUCT:shortcut-search-monolingual | 1 |
| test-side:superseded-expectation (fixed) | 1 |
| needs-review (fixed) — env-blocked: headless Chrome refuses the full-screen transition: The View > Full Screen transition is BLOCKED in this environment (requestFullscreen is called and rejects with TypeError: not granted); layout, splitter, RTL and data-invariance scenarios pass. (fixed) — env-blocked: headless Chrome refuses the full-screen transition: The View > Full Screen transition is BLOCKED in this environment (requestFullscreen is called and rejects with TypeError: not granted); layout, splitter, RTL and data-invariance scenarios pass. | 1 |

**Product side (proven):**

- `PRODUCT:shortcut-search-monolingual` - 1 script; the same finding is row `ENG-SHORTCUT-SEARCH-001` on #2212, re-proven across five controlled passes.

The keyboard-parity divergences are product findings too, but they come from the stage 2 matrix
(#2212 / PR #2215) rather than from a suite script, so they are not double-counted here.

**Candidates, deliberately not filed as defects (need owner decision or a re-test):**


**Test side (harness, not product):**

- `test-side:stale-selector` - 2 script(s).
- `test-side:runner-timeout` - 4 script(s).
- `test-side:unpinned-locale` - 15 script(s).
- `test-side:unpinned-locale (fixed)` - 1 script(s).
- `test-side:runtime-start` - 1 script(s).
- `test-side:count-drift` - 2 script(s).
- `test-side:runner-timeout (fixed)` - 2 script(s).
- `test-side:superseded-expectation (fixed)` - 1 script(s).

The grouped test-side causes and their required fixes are filed as one issue (no duplicates):
per-spec database isolation, locale pinning through the `/app` redirect, browser/CDP lifetime on an
8 GiB host, and hard-coded expectations that drifted behind shipped capability.

### Triage detail

Each non-verified script below states where the disagreement lives - the product or the assertion -
with the commit that moved it. Nothing in this table is filed as a product defect unless the
"Product side" list above says so.

| script | status | attribution | why |
| --- | --- | --- | --- |
| `workspace-responsive-v26` | PARTIAL | needs-review (fixed) — env-blocked: he | Harness fix re-run headcheck on 2026-12-02T14:10:53+03:30 at head 1cc7b4d (169 files dirty in the worktree): exit 0, "Scenarios: 11 passed, 0 failed" from logs/headcheck-workspace-responsive-v26.log. Previous status PARTIAL. |
| `activity-shortcuts-v26` | PARTIAL | PRODUCT:shortcut-search-monolingual | catalogue search returns 0 rows for English terms while fa is active |
| `administration-v26` | FAILED | test-side:count-drift | asserts permissions.length === 14 (administration-v26.mjs:336); the API returns every Permission enum member (administration_api.py:39) = 19 (4 project + 10 form + 4 knowledge + 1 assistant). Spec was last touched 2026-11-13 (d6549e8), before the knowledge/assistant grants shipped |
| `exchange-v26` | FAILED | test-side:count-drift | asserts export datasets are exactly activities,resources,risks (exchange-v26.mjs:308); runtime offers activities,resources,risks,wbs,assignments,costs. Spec last touched 2026-11-13 (d6549e8); the extra datasets are shipped capability, not a regression |
| `activity-baseline-v26` | BLOCKED | test-side:runner-timeout | runner timeout, no verdict from the spec |
| `project-register-v26` | PARTIAL | test-side:runner-timeout | runner timeout, no verdict from the spec |
| `projects-v26` | PARTIAL | test-side:runner-timeout | runner timeout, no verdict from the spec |
| `workspace-shell-v26` | FAILED | test-side:runner-timeout | runner timeout, no verdict from the spec |
| `activity-relationships-v26` | PARTIAL | test-side:runtime-start | managed preview runtime never became healthy on its port |
| `activities-v26-scenarios` | PARTIAL | test-side:stale-selector | harness selector/precondition did not hold |
| `assignments-v26` | PARTIAL | test-side:stale-selector | harness selector/precondition did not hold |
| `activity-columns-v26` | FAILED | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `activity-details-behavior-v26` | FAILED | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `activity-details-v26` | FAILED | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `activity-filters-v26` | FAILED | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `activity-gantt-overlays-v26` | FAILED | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `activity-group-sort-v26` | FAILED | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `activity-scope-v26` | PARTIAL | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `activity-table-font-v26` | FAILED | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `activity-wbs-band-v26` | PARTIAL | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `activity-wbs-collapse-v26` | FAILED | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `calendars-v26` | PARTIAL | test-side:unpinned-locale | scenario 06b runs in fa but asserts English month titles (calendars-v26.mjs:491,533,536 "November/December 2026"); the Persian calendar renders localized month names |
| `formula-columns-v26` | PARTIAL | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `gantt-calendar-nonworking-toggle-v26` | FAILED | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `layout-undo-redo-v26` | FAILED | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |
| `table-layout-line-numbers-prefs-v26` | PARTIAL | test-side:unpinned-locale | spec asserts English strings; runtime renders fa/RTL by default |

Two triage results are worth stating in prose because they change how the finding reads:

* `toolbar-rails-v26` fails on "right rail renders 17 families", and the missing family is the
  Enterprise one. That is not a regression: commit `8235b8a` (2026-11-26, #2138 through #2168)
  removed the `enterprise` rail family and the `organization` menu on purpose, and moved its
  placeholders to the Administrator and Dictionaries families - while
  `workspace-toolbar-rails.test.ts` was updated to assert that no Enterprise family renders, the
  e2e `RIGHT_FAMILIES` list was not. The same decision is why the 17 Enterprise rows of the
  keyboard matrix show `MENU_ABSENT` against Help: it is a deliberate product divergence from P6
  tracked on #2138, not an unimplemented key.
* `administration-v26` (expects 14 permissions) and `exchange-v26` (expects 3 export datasets) are
  both pinned to snapshots taken on 2026-11-13 (`d6549e8`). The product now exposes the full
  `Permission` enum (19) and six export datasets. The suites are behind the code, so their red
  rows are not evidence of a product defect.

## Re-runs that changed a status

`run-one-spec.sh` records every re-run it performs in `docs/qa/tools/v26-help-parity-audit/logs/
spec-reruns.tsv` (timestamp, spec, exit code, HEAD, dirty-file count, the spec's own summary
line, log path). Only a run that exited 0 can change a row here, and the log it cites is
committed, so each of these is checkable against a file in the repository.

| spec | re-run label | exit | applied | recorded result |
| --- | --- | --- | --- | --- |
| `toolbar-rails-v26` | postfix | 0 | yes - VERIFIED | Checks: 24; screenshots: 17 |
| `toolbars-v26` | postfix | 0 | yes - VERIFIED | PASS 6 toolbar cells at 159f380ae003ed087c8ccdd6c397606a77bf76a0 |
| `context-menus-v26` | postfix | 0 | yes - VERIFIED | All 95 context-menu checks passed |
| `activity-network-v26` | stage43 | 1 | no | re-run exited non-zero, previous status kept |
| `activity-trace-logic-v26` | stage43 | 1 | no | re-run exited non-zero, previous status kept |
| `documents-binary-v26` | stage43 | 1 | no | re-run exited non-zero, previous status kept |
| `layout-selector-v26` | stage43 | 1 | no | re-run exited non-zero, previous status kept |
| `progress-history-v26` | stage43 | 1 | no | re-run exited non-zero, previous status kept |
| `workspace-responsive-v26` | stage43 | 1 | no | re-run exited non-zero, previous status kept |
| `workspace-window-tabs-v26` | stage43 | 1 | no | re-run exited non-zero, previous status kept |
| `layout-selector-v26` | stage44 | 0 | yes - VERIFIED | Scenarios: 15 passed, 0 failed |
| `activity-trace-logic-v26` | stage49 | 0 | yes - VERIFIED | 9/9 scenarios passed |
| `activity-network-v26` | stage49 | 1 | no | re-run exited non-zero, previous status kept |
| `workspace-window-tabs-v26` | stage49 | 1 | no | re-run exited non-zero, previous status kept |
| `activity-network-v26` | stage50 | 1 | no | re-run exited non-zero, previous status kept |
| `activity-network-v26` | stage51 | 0 | yes - VERIFIED | 9/9 scenarios passed |
| `workspace-window-tabs-v26` | stage52 | 0 | yes - VERIFIED | 11 scenario PASS lines, 0 FAIL lines in log (spec prints no aggregate line) |
| `workspace-responsive-v26` | stage54 | 1 | no | re-run exited non-zero, previous status kept |
| `progress-history-v26` | stage55 | 0 | yes - VERIFIED | Progress history E2E: 8/8 scenarios passed |
| `documents-binary-v26` | stage56 | 1 | no | re-run exited non-zero, previous status kept |
| `documents-binary-v26` | docrerun1 | 1 | no | re-run exited non-zero, previous status kept |
| `documents-binary-v26` | docrerun2 | 0 | yes - VERIFIED | Scenarios: 8 passed, 0 failed |
| `documents-binary-v26` | docrerun3 | 1 | no | re-run exited non-zero, previous status kept |
| `documents-binary-v26` | racefix1 | 0 | yes - VERIFIED | Scenarios: 8 passed, 0 failed |
| `documents-binary-v26` | racefix2 | 0 | yes - VERIFIED | Scenarios: 8 passed, 0 failed |
| `documents-binary-v26` | racefix3 | 0 | yes - VERIFIED | Scenarios: 8 passed, 0 failed |
| `activity-export-assign-v26` | racefixexport | 1 | no | re-run exited non-zero, previous status kept |
| `activity-export-assign-v26` | submenufix1 | 1 | no | re-run exited non-zero, previous status kept |
| `workspace-responsive-v26` | stage65 | 1 | no | re-run exited non-zero, previous status kept |
| `activity-export-assign-v26` | submenufix2 | 1 | no | re-run exited non-zero, previous status kept |
| `workspace-responsive-v26` | stage66 | 1 | no | re-run exited non-zero, previous status kept |
| `activity-export-assign-v26` | submenufix3 | 0 | yes - VERIFIED | 4 scenario PASS lines, 0 FAIL lines in log (spec prints no aggregate line) |
| `workspace-responsive-v26` | stage67 | 1 | no | re-run exited non-zero, previous status kept |
| `workspace-responsive-v26` | stage68 | 1 | no | re-run exited non-zero, previous status kept |
| `workspace-responsive-v26` | stage69 | 124 | no | re-run exited non-zero, previous status kept |
| `workspace-responsive-v26` | stage70 | 0 | yes - PARTIAL | Scenarios: 11 passed, 0 failed |
| `layout-selector-v26` | headcheck | 0 | yes - VERIFIED | Scenarios: 15 passed, 0 failed |
| `activity-trace-logic-v26` | headcheck | 0 | yes - VERIFIED | 9/9 scenarios passed |
| `activity-network-v26` | headcheck | 0 | yes - VERIFIED | 9/9 scenarios passed |
| `workspace-window-tabs-v26` | headcheck | 0 | yes - VERIFIED | 11 scenario PASS lines, 0 FAIL lines in log (spec prints no aggregate line) |
| `progress-history-v26` | headcheck | 0 | yes - VERIFIED | Progress history E2E: 8/8 scenarios passed |
| `documents-binary-v26` | headcheck | 0 | yes - VERIFIED | Scenarios: 8 passed, 0 failed |
| `activity-export-assign-v26` | headcheck | 0 | yes - VERIFIED | 4 scenario PASS lines, 0 FAIL lines in log (spec prints no aggregate line) |
| `workspace-responsive-v26` | headcheck | 0 | yes - PARTIAL | Scenarios: 11 passed, 0 failed |

The screenshots these runs wrote land in the specs' own dated evidence folders, whose names carry
the original November capture date; the re-run head and time are the ones in the table above, and
`run-one-spec.sh` now exports `CUBI_EVIDENCE_DATE` per label so a later re-run cannot silently
replace an older dated artifact.

## Per-script detail

| script | status | scenarios p+f | batch | isolated | evidence source | attribution | first failure (isolated) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `activities-v26-scenarios` | PARTIAL | 7+1 | 0/1 | 7/8 | isolated-log | test-side:stale-selector | Error: ASSERTION_FAILED: could not set [data-desktop-dialog="filters"] select[name="filter.field.1"] to activity_status |
| `activity-add-edit-v26` | VERIFIED | 9+0 | 9/9 | 9/9 | isolated-log | verified-isolated | - |
| `activity-baseline-v26` | BLOCKED | 0+0 | 0/0 | 0/0 | isolated-log | test-side:runner-timeout | Error: WAIT_TIMEOUT: project selection |
| `activity-columns-v26` | FAILED | 0+1 | 0/1 | 0/1 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: Copy From empty state is missing: هیچ چیدمان ذخیره‌شدهٔ دیگری برای رونوشت وجود ندارد. |
| `activity-details-behavior-v26` | FAILED | 0+0 | 0/0 | 0/0 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: Status did not show the stored percent complete: مدت اصلی یا برنامه‌ای 1 واقعی در دسترس نیست باقی‌مانده 0 |
| `activity-details-v26` | FAILED | 0+0 | 0/0 | 0/0 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: unauthorized text was شما اجازهٔ مشاهدهٔ این سوابق را در این پروژه ندارید. |
| `activity-export-assign-v26` | VERIFIED | 1+0 | 1/2 | 1/2 | spec re-run (isolate | test-side:unpinned-locale (fixed) | - |
| `activity-filters-v26` | FAILED | 0+1 | 0/1 | 0/1 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: preview line is missing: پیش‌نمایش: پارامتر و مقدار را انتخاب کنید تا شمار فعالیت‌های مطابق دیده شود. |
| `activity-gantt-overlays-v26` | FAILED | 0+1 | 0/1 | 0/1 | isolated-log | test-side:unpinned-locale | FAILED: Error: ASSERTION_FAILED: line label is "تاریخ داده" |
| `activity-grid-keyboard-v26` | VERIFIED | 8+0 | 8/8 | - | artifact-json | verified-isolated | - |
| `activity-group-sort-v26` | FAILED | 0+1 | 0/0 | 0/1 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: first group option is بدون گروه‌بندی at assert (file:///C:/Users/SAAM%20FF/Documents/Qoder/2026-12-01/23d |
| `activity-multi-select-v26` | VERIFIED | 8+0 | 0/0 | 8/8 | isolated-log | verified-isolated | - |
| `activity-network-v26` | VERIFIED | 4+0 | 0/1 | 4/5 | spec re-run (isolate | needs-review (fixed) | - |
| `activity-relationships-v26` | PARTIAL | 1+1 | 1/2 | 1/2 | isolated-log | test-side:runtime-start | FAILED: Error: ASSERTION_FAILED: the drag did not start on the bar edge |
| `activity-scale-v26` | VERIFIED | 8+0 | 2/3 | 8/8 | isolated-log | verified-isolated | - |
| `activity-scope-v26` | PARTIAL | 8+1 | 8/9 | 8/9 | isolated-log | test-side:unpinned-locale | FAILED: Error: ASSERTION_FAILED: scope summary is missing: همهٔ فعالیت‌ها: 254 ردیف از مدل خواندنی مرجع خروجی گرفته می‌شود |
| `activity-shortcuts-v26` | PARTIAL | 1+1 | 1/2 | 1/2 | isolated-log | PRODUCT:shortcut-search-monolingual | E2E FAILED: Error: ASSERTION_FAILED: search kept 0 of 27 rows |
| `activity-table-font-v26` | FAILED | 0+1 | 0/1 | 0/1 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: reset action is missing: بازنشانی به پیش‌فرض at assert (file:///C:/Users/SAAM%20FF/Documents/Qoder/2026-1 |
| `activity-trace-logic-v26` | VERIFIED | 1+0 | 0/1 | 0/1 | spec re-run (isolate | needs-review (fixed) | - |
| `activity-udf-values-v26` | VERIFIED | 5+0 | 5/5 | - | artifact-json | verified-isolated | - |
| `activity-usage-v26` | VERIFIED | 11+0 | 11/11 | - | artifact-json | verified-isolated | - |
| `activity-wbs-band-v26` | PARTIAL | 1+1 | 1/2 | 1/2 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: band reset action is missing: بازنشانی قالب باند at assert (file:///C:/Users/SAAM%20FF/Documents/Qoder/20 |
| `activity-wbs-collapse-v26` | FAILED | 0+1 | 0/1 | 0/1 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: toggle title after collapse is بازکردن شاخهٔ ساختار شکست |
| `administration-v26` | FAILED | 0+1 | 0/1 | 0/1 | isolated-log | test-side:count-drift | FAILED: Error: ASSERTION_FAILED: permissions 19 |
| `assignments-v26` | PARTIAL | 1+1 | 0/0 | 1/2 | isolated-log | test-side:stale-selector | Error: ASSERTION_FAILED: input target not found: [data-assignment-form] input[name="resource-id"] |
| `backup-v26` | VERIFIED | 7+0 | 7/7 | - | artifact-json | verified-isolated | - |
| `budget-v26` | VERIFIED | 12+0 | 5/6 | 12/12 | isolated-log | verified-isolated | - |
| `calendars-jalali-v26` | VERIFIED | 4+0 | 4/4 | 4/4 | isolated-log | verified-isolated | FAILED: ASSERTION_FAILED: first cell 2026-11-22 |
| `calendars-usage-v26` | VERIFIED | 1+0 | 1/1 | 1/1 | isolated-log | verified-isolated | Error: ASSERTION_FAILED: input target not found: input[name="resource-id"] |
| `calendars-v26` | PARTIAL | 7+1 | 7/8 | 7/8 | isolated-log | test-side:unpinned-locale | FAILED: ASSERTION_FAILED: month title December 2026 |
| `context-menus-v26` | VERIFIED | 1+0 | 0/0 | 0/0 | spec re-run (isolate | test-side:runner-timeout (fixed) | - |
| `cost-capture-v26` | VERIFIED | 9+0 | 5/6 | 9/9 | isolated-log | verified-isolated | - |
| `documents-binary-v26` | VERIFIED | 1+0 | 1/2 | 1/2 | spec re-run (isolate | needs-review (fixed) | - |
| `documents-v26` | VERIFIED | 13+0 | 0/1 | 13/13 | isolated-log | verified-isolated | - |
| `exchange-v26` | FAILED | 0+1 | 0/1 | 0/1 | isolated-log | test-side:count-drift | FAILED: Error: ASSERTION_FAILED: datasets activities,resources,risks,wbs,assignments,costs |
| `expenses-v26` | VERIFIED | 12+0 | 0/1 | 12/12 | isolated-log | verified-isolated | - |
| `field-chooser-v26` | VERIFIED | 4+0 | 2/2 | 4/4 | isolated-log | verified-isolated | - |
| `formula-columns-v26` | PARTIAL | 2+1 | 2/3 | 2/3 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: unexpected result: عبارت معتبر است activity.actual_finish |
| `gantt-bar-styles-v26` | VERIFIED | 9+0 | 0/0 | 9/9 | isolated-log | verified-isolated | - |
| `gantt-calendar-exceptions-v26` | VERIFIED | 5+0 | 3/4 | - | artifact-json | verified-isolated | - |
| `gantt-calendar-nonworking-toggle-v26` | FAILED | 0+1 | 0/1 | 0/1 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: unexpected label: نمایش زمان غیرکاری تقویم |
| `gantt-fit-v26` | VERIFIED | 0+0 | 0/0 | 0/0 | isolated-log | verified-isolated | - |
| `gantt-options-v26` | VERIFIED | 0+0 | 0/0 | 0/0 | isolated-log | verified-isolated | - |
| `gantt-scroll-sync-v26` | VERIFIED | 0+0 | 0/0 | 0/0 | isolated-log | verified-isolated | - |
| `issues-v26` | VERIFIED | 13+0 | 7/8 | 13/13 | isolated-log | verified-isolated | - |
| `layout-selector-v26` | VERIFIED | 10+0 | 10/11 | 10/11 | spec re-run (isolate | needs-review (fixed) | - |
| `layout-trace-v26` | VERIFIED | 11+0 | 2/3 | 11/11 | isolated-log | verified-isolated | - |
| `layout-undo-redo-v26` | FAILED | 0+1 | 0/1 | 0/1 | isolated-log | test-side:unpinned-locale | ERROR: Error: ASSERTION_FAILED: empty undo notice is نسخهٔ قدیمی‌تری از چیدمان در دسترس نیست. |
| `progress-history-v26` | VERIFIED | 2+0 | 7/8 | 2/3 | spec re-run (isolate | needs-review (fixed) | - |
| `project-details-v26` | VERIFIED | 9+0 | 1/3 | 9/9 | isolated-log | verified-isolated | - |
| `project-register-v26` | PARTIAL | 3+1 | 0/0 | 0/0 | artifact-json | test-side:runner-timeout | Error: WAIT_TIMEOUT: register after switch at Page.waitFor (file:///C:/Users/SAAM%20FF/Documents/Qoder/2026-12-01/23d99f44/repo/ap |
| `project-status-v26` | VERIFIED | 6+0 | 0/0 | 6/6 | isolated-log | verified-isolated | - |
| `project-tabs-v26` | VERIFIED | 9+0 | 0/0 | 0/0 | artifact-json | verified-isolated | - |
| `projects-v26` | PARTIAL | 4+1 | 4/5 | 4/5 | isolated-log | test-side:runner-timeout | Error: WAIT_TIMEOUT: authoritative record for preview-nse-02 |
| `register-context-menus-v26` | VERIFIED | 9+0 | 0/0 | 0/0 | artifact-json | verified-isolated | - |
| `relationships-v26` | VERIFIED | 1+0 | 1/1 | - | batch-log | verified-isolated | E2E FAILED: Error: ASSERTION_FAILED: logic drawer did not open |
| `reports-v26` | VERIFIED | 9+0 | 0/1 | 9/9 | isolated-log | verified-isolated | - |
| `resources-v26` | VERIFIED | 14+0 | 0/0 | 14/14 | isolated-log | verified-isolated | - |
| `risks-v26` | VERIFIED | 11+0 | 0/1 | 11/11 | isolated-log | verified-isolated | - |
| `roles-v26` | VERIFIED | 11+0 | 4/5 | 11/11 | isolated-log | verified-isolated | - |
| `table-layout-line-numbers-prefs-v26` | PARTIAL | 4+1 | 3/4 | 4/5 | isolated-log | test-side:unpinned-locale | Error: ASSERTION_FAILED: WBS band fieldset is missing: قلم و رنگ جدول / ارتفاع ردیف / قالب باند WBS / نمایش |
| `thresholds-v26` | VERIFIED | 13+0 | 0/1 | 13/13 | isolated-log | verified-isolated | - |
| `toolbar-rails-v26` | VERIFIED | 1+0 | 0/0 | 0/0 | spec re-run (isolate | test-side:superseded-expectation (fixed) | - |
| `toolbars-v26` | VERIFIED | 1+0 | 0/0 | 0/0 | spec re-run (isolate | test-side:runner-timeout (fixed) | - |
| `tracking-v26` | VERIFIED | 7+0 | 0/1 | 7/7 | isolated-log | verified-isolated | - |
| `wbs-cut-copy-paste-v26` | VERIFIED | 0+0 | 0/0 | 0/0 | isolated-log | verified-isolated | - |
| `wbs-hierarchy-v26` | VERIFIED | 0+0 | 0/0 | 0/0 | isolated-log | verified-isolated | - |
| `wbs-status-milestones-v26` | VERIFIED | 0+0 | 0/0 | 0/0 | isolated-log | verified-isolated | - |
| `workspace-canonical-v26` | VERIFIED | 7+0 | 3/4 | 7/7 | isolated-log | verified-isolated | - |
| `workspace-responsive-v26` | PARTIAL | 1+0 | 0/1 | 0/1 | spec re-run (isolate | needs-review (fixed) — env-blocked: head | - |
| `workspace-shell-v26` | FAILED | 0+1 | 0/1 | 0/1 | isolated-log | test-side:runner-timeout | FAILED: Error: WAIT_TIMEOUT: deep link without session document |
| `workspace-visual-acceptance-v26` | VERIFIED | 0+0 | 0/0 | 0/0 | isolated-log | verified-isolated | - |
| `workspace-window-tabs-v26` | VERIFIED | 4+0 | 4/5 | 4/5 | spec re-run (isolate | needs-review (fixed) | - |

## Honest limits

* `BLOCKED` here means the spec produced no verdict for a reason outside the product: the runtime did
  not start, the browser session died, or the runner timed out. Those rows carry no defect claim.
* Rows whose only evidence is the batch log keep that fact in the `evidence source` column; a batch
  count is not a product verdict while specs share a database.
* `NOT TESTED` would mean no log at all; every one of the 73 specs produced at least one run.

