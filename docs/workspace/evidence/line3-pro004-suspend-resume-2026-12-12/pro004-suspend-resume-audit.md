# PRO-004 — suspend and resume an activity's progress: clause-by-clause audit and build notes

Branch `feat/line3-pro004-suspend-resume`, code head `59eaf38bb` (base `origin/main` `8a9a7a7f3`,
merged in at `578883fbc`), PR head `b6b01aec1` — two commits of witness script and evidence over
the code head, no source line between them — PR
[#2415](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2415), squash-merged
into main as `03668e184` on 2026-12-12 with `git diff b6b01aec1 03668e184` empty, so the landed
tree is the tree both witnesses measured.
matrix row 118 of `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`,
2026-12-12. Work line 3. Owner of the remaining decisions: the platform owner.

## 1. The Help pages that decide this row

Corpus: `docs/reference/help/engineering-v26/pages.txt` (Oracle Primavera P6 Professional
Reference Manual G57535-02, v26), read from the `cubi-eng-admin` clone at `f6c9f38cf`. Every
sentence quoted below was grepped from the given line range on 2026-12-12; nothing in this
document paraphrases Help inside quotation marks.

Ch. 6 *Updating Projects* > *Suspend or resume an activity's progress*, printed page 16 of 61
(PDF page 278), pages.txt:15181-15211:

> At some point in the project, you may need to stop work on an activity for a period of time.
> Indicate this interruption by specifying suspend and resume dates in the Status tab of Activity
> Details.
>
> 4. In the Status tab, enter a Suspend date. When the activity resumes, enter a Resume date.
>
> Note — The activity must have an actual start date before you can record a suspend date.
> • You can only enter suspend and resume dates on Task Dependent and Resource Dependent activities.
> • When you enter a suspend or resume date, the activity is suspended or resumed at the beginning
> of the specified day.
> • The module calculates an actual duration for all activities based on the amount of time actually
> worked. The amount of time an activity's progress is suspended is considered nonworktime based on
> activity and resource calendar definitions. Units and costs are not spread during the suspend
> period.
>
> Tip — • You can use bar necking to graphically display the suspended activity's nonworktime. …
> • You can show suspend and resume dates as columns.

Ch. 5's date-field table, printed page 4 of 68, pages.txt:10820-10833, restates the rules per
field — *Suspend Date*: "The activity must have an actual start date before you can enter a
suspend date. … You can only enter a suspend date on Task Dependent and Resource Dependent
activities. When you enter a suspend date, the activity is suspended at the beginning of the
specified day." and *Resume Date*: "When you enter a resume date, the activity is resumed at the
beginning of the specified day." The second sentence is what fixes the arithmetic: the resume day
itself is already work again, so a suspension covers `[suspend, resume)` and not `[suspend, resume]`.

## 2. Clause by clause: what Help says, what the code now does

| # | Help clause | Where it is implemented | How it was proven |
|---|---|---|---|
| 1 | Enter a Suspend date and, on resumption, a Resume date in the Status tab | `ActivityMaster.suspend_date` / `.resume_date` columns and validation (`src/construction_pm/activity_master_repository.py:52-57,155-170`); PATCH read/write (`src/construction_pm/http/project_lifecycle_routes.py:3491-3498`); editor inputs (`apps/web/src/main.ts:6113-6134`) | `tests/test_activity_suspend_resume_persistence.py` round-trip and clear cases; served witness steps `dto-carries-the-pair-when-nothing-is-set`, `suspend-date-persists-under-revision-control`, `resume-date-persists-beside-the-suspend-date`; browser scenarios 01, 03 and 04 |
| 2 | An actual start must exist before a suspend date | same validator, reached from both the repository and the route | persistence parametrised refusal `SUSPEND_DATE_REQUIRES_ACTUAL_START`; route test `test_an_activity_without_an_actual_start_cannot_be_suspended`; served witness `suspend-before-actual-start-refused` + `refusal-stored-nothing`; browser scenario 02 (visible `[data-activity-error]` alert) |
| 3 | Only Task Dependent and Resource Dependent activities take the dates | route guard `project_lifecycle_routes.py:3499-3513` raising `SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT` before the aggregate is built | `tests/test_p6_activity_master_http_routes.py::test_suspend_dates_are_refused_on_activity_types_help_excludes` (:1349-1362) and served witness `suspend-on-level-of-effort-refused` |
| 4 | Each date bites at the beginning of its day | `_suspended_nonwork_days` in `src/construction_pm/apply_actuals.py:388-415`: the span is `[max(suspend, counted_from), min(measured_on, resume-1)]`, so the resume day counts as work | `tests/test_apply_actuals.py`: a closed suspension 2026-01-04→2026-01-07 turns 31 elapsed days into 28 (`progress_ratio == 28/40`), and the bound-calendar case asserts the counter calls `(01-01..01-29)` and `(01-08..01-21)` — 21 minus 6 suspended = 15 |
| 5 | Suspended time is nonworktime for the actual duration | `_progress` subtracts that span from the elapsed count before deriving `actual_duration_days` (`apply_actuals.py`, same commit) | 5 new apply-actuals tests; served witness `suspended-day-counts-as-nonworktime` (plan answer 45 → 44 working days while suspended, `writes: false`) and `schedule-answer-returns-to-baseline-after-clear` (45 again) |
| 6 | Units and costs are not spread during the suspend period | **not implemented** — `grep -rln suspend src/construction_pm --include='*.py'` returns 13 files and none of them computes a spread: `p6_resource_spread_api.py`, `p6_resource_spread_repository.py` and the cost modules do not read the pair | recorded as decision D3; nothing is claimed for it |
| 7 | Suspend and resume dates can show as columns | ids joined the curated catalogues: `preview/fixtures.CURATED_FIELD_IDS` and `p6_workspace_presentation.ACTIVITY_PRESENTATION_FIELD_IDS:52-55`; the preview backfills them for projects seeded earlier (`preview/runtime.py:897-915`, wired at :642); the read model emits them as cells (`backend_p0/workspace_read_provider.py:556-560`); the table header translates through `COLUMN_LABEL_TRANSLATIONS` (`apps/web/src/workspace-ui-translations.ts:639-640`), which is the lookup `localizeWorkspaceLabel` uses for every header | `tests/test_preview_curated_field_backfill.py` (2 tests), `tests/test_p6_workspace_presentation.py`, read-model test, `apps/web/src/workspace-localization.test.ts` (the exact header per locale), served witness `curated-catalogue-offers-both-columns` (22 ids offered) and the two cell steps; browser scenarios 05-07 |
| 8 | Bar necking shows the suspended nonworktime graphically | not implemented (Gantt bar necking has no nonwork interval source) | out of the row's criterion; recorded as a limit in §7 |
| 9 | "Suspending stores the status … resuming restores it" | the stored `ActivityStatus` is left untouched and restored by the same PATCH; `scheduling/activity.py:15` still declares Not Started, In Progress, Completed only | the row's wording is read as "the Status-tab data is stored and restored"; a distinct *Suspended* state is decision D1; browser scenario 08 clears the pair and watches both cells stop being served |

## 3. What this branch changed

Six commits, the merge of current main, then one more found by the page witness:

- `c8e0d84c7` — the pair is stored on the activity and refused to the ordering Help states
  (`activity_master_repository.py`, 12 tests in `tests/test_activity_suspend_resume_persistence.py`).
- `1a0f2c817` — the activity route writes, preserves, refuses and clears the pair
  (`project_lifecycle_routes.py`, `p6_activity_master_api.py` DTO keys, route tests).
- `c8131b918` — the read model serves the pair as cells and both curated catalogues offer them
  (`workspace_read_provider.py`, `p6_workspace_presentation.py`, presentation tests).
- `394c2488f` — the inline activity editor gains the two date inputs and sends `null` to clear
  (`apps/web/src/main.ts`, Status-tab rendering test).
- `b90f4080a` — the Apply Actuals answer treats the suspended interval as nonworktime
  (`apply_actuals.py`, 5 tests).
- `4fe52bb57` — a preview database written before these ids joined `CURATED_FIELD_IDS` gains them
  on the next registry read, without its layout being rewritten (`preview/fixtures.py`,
  `preview/runtime.py`, `tests/test_preview_curated_field_backfill.py`).
- `578883fbc` — merge of `origin/main` `8a9a7a7f3` (UTIL-002d) so every number in §4 is measured on
  the tree that would actually merge.
- `59eaf38bb` — the suspend/resume column headers translate. Writing the page witness showed
  scenario 06 could not pass: `COLUMN_LABEL_TRANSLATIONS` had no entry for the registry labels, so
  a Persian table rendered English headers for the two new columns while every other curated column
  translated. The pair joined that lookup (`apps/web/src/workspace-ui-translations.ts`), with the
  German and Chinese cells the record type requires, and
  `apps/web/src/workspace-localization.test.ts` asserts the exact header per locale rather than
  only that it changed.

Diff against main: 18 files, +1,002/−29, of which 735 added lines are tests (683 in `tests/`,
52 in the two client test files).

## 4. Gates and witnesses, each from its own transcript

Everything below is quoted from a file in this directory; no number is carried over from an earlier
commit. The measured head is `59eaf38bb` (merge-base with `origin/main`: `8a9a7a7f3`).

**4.1 Client gates** — `pro004-client-gates.done` stamps `HEAD=59eaf38bb`.

| command | result | transcript |
| --- | --- | --- |
| `npm run typecheck` (`tsc --noEmit`) | `TYPECHECK_EXIT=0`, no diagnostics | `pro004-typecheck.txt` |
| `npm run build` | `BUILD_EXIT=0`, `Done in 4533ms` | `pro004-build.txt` |
| `npm test`, workspace suites | `tests 2121 / suites 11 / pass 2121 / fail 0`, 65,864 ms | `pro004-npmtest.txt` |
| `npm test`, preview-resolver suites | `tests 16 / pass 16 / fail 0`, 473 ms | `pro004-npmtest.txt` |

The two `npm test` blocks are separate runs over separate files; they are reported apart rather than
added together. The build precedes the page witness because the preview serves `apps/web/dist`
straight off disk.

**4.2 Per-clause suites** — `pro004-targeted-suites.done` stamps `HEAD=59eaf38bb`;
`pro004-targeted-suites.txt` ends `80 passed in 27.13s`, `TARGETED_EXIT=0`. The seven files are the
ones each clause of §2 is credited to: persistence (12), the activity route, the read provider, the
workspace presentation, Apply Actuals (5), and the curated-field backfill. `pro004-module-origin.txt`
records `MODULE_ORIGIN=C:\Users\SAAM FF\Documents\GitHub\cubi-line3-sch007\src\construction_pm\scheduling\activity_suspend_resume.py`
with `PYTHONPATH` set to the same checkout, so the suite ran against this branch's own source rather
than an editable install from elsewhere.

**4.3 Served HTTP witness** — `pro004-served.json`, `tested_code_sha 59eaf38bb`, `passed 26 / total
26`, `failures []`; `pro004-served-transcript.txt` ends `26/26 steps passed`, `SERVED_EXIT=0`. It
drives a preview server (`module_origin` …`cubi-line3-sch007\src\construction_pm\preview\server.py`,
port 4191) over real HTTP with no fixture-level shortcuts. The steps that carry the row's clause:

| matrix clause | witness step | served answer |
| --- | --- | --- |
| the pair is editable in the Status tab | `dto-carries-the-pair-when-nothing-is-set` | `suspend_date: null, resume_date: null` |
| an actual start comes before any suspend date | `suspend-before-actual-start-refused` | `400 SUSPEND_DATE_REQUIRES_ACTUAL_START` |
| the same day is not "before" | `suspend_on_the_actual_start_day_refused` | `400 SUSPEND_DATE_NOT_AFTER_ACTUAL_START` |
| Task Dependent and Resource Dependent only | `suspend-on-level-of-effort-refused` | `400 SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT` |
| a resume date needs a suspend date | `resume-without-suspend-refused` | `400 RESUME_DATE_WITHOUT_SUSPEND_DATE` |
| …and it follows it | `resume_on_the_suspend_day_refused` | `400 RESUME_DATE_NOT_AFTER_SUSPEND_DATE` |
| a malformed value is refused, not coerced | `malformed-suspend-date-refused` | `400 INVALID_SUSPEND_DATE` |
| written under revision control | `suspend-date-persists-under-revision-control`, `resume-date-persists-beside-the-suspend-date`, `stale-revision-refused` | `revision 2`, then `revision 3`, then `409 REVISION_CONFLICT` |
| nothing half-writes | `refusal-stored-nothing`, `refusals-left-the-pair-and-revision-alone` | the pair and the revision are unchanged |
| resuming restores it | `absent-keys-preserve-the-pair`, `clearing-by-null-removes-both-dates` | omitted keys keep the dates, explicit null clears both |
| served as two table cells | `read-model-carries-both-date-cells`, `read-model-drops-cleared-cells` | `"2026-11-10"/"2026-11-11"`, then `null/null` |
| both curated catalogues offer them | `curated-catalogue-offers-both-columns` | `offered: 22` field ids including the pair |
| the schedule answer reflects both | `suspended-day-counts-as-nonworktime`, `schedule-answer-returns-to-baseline-after-clear` | actual duration `45 → 44 → 45` days |

**4.4 Full backend suite on the pushed head** — `pro004-pytest-final.txt`, stamped
`HEAD=59eaf38bb` by `pro004-pytest-final.done`: `8159 passed, 394 skipped, 33 warnings,
17 subtests passed in 3733.33s (1:02:13)`, `PYTEST_EXIT=0`. The same suite measured
`8159 passed, 394 skipped, 33 warnings, 17 subtests passed in 3354.45s (0:55:54)` on the merge commit
`578883fbc` (`pro004-pytest-full.txt`), which is what a final commit that touches only client
TypeScript implies; both runs are recorded rather than one being quoted as the other. The run was
`py -3 -m pytest -q -p no:cacheprovider` with `PYTHONPATH` at this checkout's `src`.

**4.5 Page witness** — `apps/web/e2e/suspend-resume-v26.mjs` in Chromium against the same preview on
port 4191 and the bundle that preview serves from disk. `pro004-browser-report.json` records
`testedCodeSha 59eaf38bb`, `initialLocale "fa"`, and the served bundle as
`/dist/main.bundle.js` → `5,218,684 bytes`, `sha256 e829f700c74845c9d9ff127426af8d1c42088c64a9ef0b5fcacaf7b55945eb05`,
so the walk is pinned to a byte-identical artifact rather than to a source path. It ends
**`All 9 suspend-resume scenarios passed`**, `BROWSER_EXIT=0` (`pro004-browser-transcript.txt`), with
seven PNGs: `01-editor-pair-fa`, `02-refusal-visible`, `03-details-status-fa`, `04-columns-fa`,
`05-headers-fa`, `06-headers-en`, `07-cleared-en`.

| scenario | what the page showed (the JSON's own fields) |
| --- | --- |
| 01 editor exposes the pair | two `type="date"` inputs, `required: false`, captions `تاریخ توقف` / `تاریخ ازسرگیری` |
| 02 Help's precondition reaches the user | visible `[data-activity-error]` alert reading `SUSPEND_DATE_REQUIRES_ACTUAL_START`, the editor still open, and reopening shows `suspend: ""`, `resume: ""` |
| 03 the save persists | reopened inputs hold `2026-10-09` and `2026-10-13` |
| 04 Activity Details > Status | tab labelled `وضعیت`, section heading `وضعیت`, fields `توقف` = `2026-10-09` and `ازسرگیری` = `2026-10-13` |
| 05 Columns dialog and the table | both ids offered, columns at header index 8 and 9 with Persian headers, cell text equal to the Details values character for character |
| 06 served Persian | headers `تاریخ توقف` / `تاریخ ازسرگیری`, tab `وضعیت`, captions `توقف` / `ازسرگیری` — no locale switch, this is what the preview served |
| 07 switched to English | headers `Suspend Date` / `Resume Date`, tab `Status`, captions `Suspend` / `Resume` |
| 08 clearing | explicit null empties the inputs and both cells fall back to `—` |
| 09 hygiene | `exceptions: 0`, `consoleErrors: 0`, the only non-2xx is the `400` for A140 that scenario 02 proves, and 3 of the 5 recorded writes carry `suspend_date` in their body |

Two things the walk found about the product's own shape, recorded here because they are what a
reviewer will otherwise trip on: Activity Details puts the pair behind the **Status tab**
(`#cp-details [data-detail-tab="status"]`, panel `[data-detail-panel="status"]`), and that panel
renders the Duration section above the Status one, so the section heading must be read from the
field's own `section`, not from the panel's first `h3`.

**4.6 CI on the pushed heads and the merge** — `pro004-ci-heads.txt`, queried per SHA rather than
read off a watcher line. `59eaf38bb` never ran on CI because it predates the PR: every gate and both
witnesses in §4.1–§4.5 are local to that SHA. The PR workflow ran on the two pushed heads, and both
returned 9 check-runs completed/success (`test (3.11/3.12/3.13)`, four typechecks, `web`,
`Vercel Preview Comments`). Commit statuses differ between the heads: `c39ae7199` carried two red
Vercel deployments for projects this unit does not touch, which is the account's build quota and the
owner's standing non-blocker, while the merged head `b6b01aec1` shows `Vercel – cubi-web-preview` =
success and combined = success. PR #2415 was then squash-merged into main as `03668e184` (single
parent `8a9a7a7f3` — the same main the branch had merged in at `578883fbc`, so no foreign commit
entered the tree between the measurement and the merge), and
`git diff b6b01aec1 03668e184` was empty after the merge, which is why no gate or witness was re-run
for a tree change: the tree that landed is the tree that was measured. The row stays WIRED_WRITE —
merging a branch does not answer D2 or D3. The docs record that followed landed on main directly and
its own CI is quoted in `pro004-ci-heads.txt` (8 check-runs completed/success, including
`postgres-sync`, which the PR heads never ran because the workflow path filters decide the check set).

## 5. Open decisions for the owner (costed; nothing below was changed silently)

**D1 — is a suspended activity a distinct state?** Help's own status list has no *Suspended*
status; the interruption lives in the two dates. CUBI could (a) keep what this branch ships —
status untouched, dates authoritative — at zero further cost, or (b) derive a display state
("Suspended" badge in the Status column and the Gantt) whenever `suspend_date` is set and
`resume_date` is absent or later than the data date, which costs a read-model flag plus the
register/Gantt rendering and its own witness. This row ships (a); (b) is not claimed anywhere.

**D2 — should the shared CPM engine move dates around a suspension?** The criterion says "the
schedule answer reflects both". This branch proves that for the Apply Actuals progress answer:
the suspended interval stops counting as worked time, and the served plan shows 45 → 44 → 45 days.
What it does *not* do is shift early/late dates: the only suspend/resume code under
`src/construction_pm/scheduling/` is the 23-line `activity_suspend_resume.py` validator, imported by
`activity_master_repository.py:28` and by nothing in the traversal, so the forward and backward
passes have no suspend/resume input and a suspended activity's finish date is computed as if work
continued. Closing that means threading the pair through the CPM traversal
and re-certifying the existing float/critical tests (`test_activity_suspend_resume_current_main.py`
certifies the shared validator only, not the pass). That is a scheduling-core change touching every
row that quotes dates; it is not attempted in this unit. Until the owner decides, the row is
WIRED_WRITE, not VERIFIED.

**D3 — resource and cost spread during the suspension.** "Units and costs are not spread during
the suspend period" is a separate mechanism (the spread engine), untouched here. Options: (a) leave
it as a recorded gap on this row, or (b) a follow-up unit that reads the pair in the spread
generator, priced like the RES-006 spread work.

**D4 — are the two columns visible by default?** Both catalogues *offer* them; `LAYOUT_COLUMNS` in
`preview/fixtures.py` still ships them hidden, matching P6's own default table. Making them visible
means re-sizing the curated 1280×720 layout; the owner may prefer they stay opt-in.

**D5 — the refusal code for the type rule.** The route raises
`SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT` rather than a persistence code, deliberately
(project_lifecycle_routes.py:3499-3501). If the owner wants one suspend/resume error family across
both layers, the rename touches the route, its test and the client's alert text; no behaviour
changes.

## 6. Reproduction

```bash
# served HTTP witness against a dedicated preview (26 steps)
py -3 -m construction_pm.preview.server --database "$LOCALAPPDATA/…/pro004-browser.sqlite3" --port 4191
CUBI_TESTED_CODE_SHA=59eaf38bb py -3 docs/workspace/evidence/line3-pro004-suspend-resume-2026-12-12/pro004-served-witness.py 4191 docs/workspace/evidence/line3-pro004-suspend-resume-2026-12-12/pro004-served.json

# page witness over the same preview and the built bundle
cd apps/web && npm run build && CUBI_PREVIEW_URL=http://127.0.0.1:4191 CUBI_TESTED_CODE_SHA=59eaf38bb node e2e/suspend-resume-v26.mjs

# gates
cd apps/web && npm run typecheck && npm run build && npm test
PYTHONPATH="$PWD/src" py -3 -m pytest -q -p no:cacheprovider
```

`PYTHONPATH` must point at this clone's `src`: the `construction_pm` namespace package is
editable-installed from a sibling clone, and a witness or gate that silently imports that copy
measures a different tree. The scripts record the imported module origin for exactly this reason.

The page witness has to run after `npm run build`: `construction_pm.preview.server` reads
`apps/web/dist` from disk on each request, so an unbuilt tree serves a bundle without the editor
inputs and the witness would be measuring a stale artifact rather than this head. The recorded 9/9
run started from a preview database that had just been created (the server booted against a fresh
SQLite file, `/preview/health` reporting 560 activities) after the full suite had finished, with no
other test process on the machine and the owner's 4188 preview left untouched,
and the witness is idempotent against a layout that already carries the two columns.

## 7. What this row still cannot claim

- **The shared CPM engine ignores the pair.** `src/construction_pm/scheduling/` has no
  suspend/resume input, so early/late dates, float and the critical path are computed as if work
  continued through the suspension. The schedule answer that does reflect the pair is the Apply
  Actuals progress answer (§2 clause 5). This is why the row is WIRED_WRITE and not VERIFIED; the
  cost of closing it is decision D2.
- **Units and costs keep spreading through the suspended interval.** Help's "Units and costs are
  not spread during the suspend period" (printed page 16 of 61) needs the spread generator to read
  the pair, and nothing in a spread path does. Decision D3.
- **No bar necking.** The Tip on the same page offers bar necking as the graphical sign of the
  nonworktime; the Gantt has no nonwork interval source for it, so the suspension shows in the
  table and Details only.
- **The stored status is untouched, by design.** "Suspending stores the status … resuming restores
  it" is satisfied as "the Status-tab data survives the round-trip"; there is no *Suspended*
  ActivityStatus, because Help's own status list has none. Decision D1.
- **The columns are offered, not shown.** Both curated catalogues list the two ids and the preview
  backfills older seeds, but `LAYOUT_COLUMNS` still ships them hidden, matching P6's default table.
  Decision D4.
- **Where the proofs run.** Both witnesses execute against a dedicated preview database on port
  4191 over this clone's `src`, in Chromium, against the built bundle — not against a deployed
  Vercel artifact, not against Postgres, and not against the owner's live 4188 preview. The page
  witness walks one seeded project (`preview-rps-01`) and two activities; it covers the editor, the
  refusal alert, Details, the Columns dialog and the column headers in the served Persian locale and
  after a switch to English, and it does not cover Gantt
  interaction, undo, print, or export of the new columns.
