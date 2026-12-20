# RES-007 — Manual planning of future-period assignments across buckets

Matrix row **123** (`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`), clause
*"Editing a future bucket stores the planned units/cost, respects the limits and settings Help names, and
re-reads after reload"* in the *Resource Assignment window, buckets, limits*.

Started 2026-12-13 on a branch cut from `origin/main` at **`5db4b2478`**. Every code pointer below was
run on that head; every Help sentence is quoted from the committed corpus
`docs/reference/help/engineering-v26/pages.txt`, with the corpus line, the footer page it carries and the
PDF page computed from the form-feed count. The register's own two citations map correctly — corpus
12316 carries "Page 31 of 68" and is PDF 225, corpus 13633 carries "Page 54 of 68" and is PDF 248 — and
each quote below is now labelled with the page its own sentence sits on, which for §1.1 is the following
page: PDF 226, printed "Page 32 of 68". The section heading the register points at ("Manually Planning
Future Period Assignments", corpus 12310) closes printed 31; its sentences run on printed 32.

**Status stays MISSING.** Nothing in this file is a witness; it is a Help reading plus source inspection,
and the row only moves when the write path, the window and the two witnesses exist.

## 1. What Help says

### 1.1 The clause the row is named for (PDF 226, footer "Page 32 of 68", corpus 12321–12358)

> When you specify an activity's total budgeted or planned units, the budgeted or planned units for an
> assignment to that activity are spread evenly across the duration of the activity, in the timescale
> increment you choose.

> To achieve the most precise resource/role distribution plan, you can manually enter the budgeted or
> planned resource/role allocation per assignment in the timescale unit you choose (days, weeks, months,
> quarters, years, or financial periods).

> By manually entering the planned resource/role distribution in future period assignment buckets, you can
> create an accurate baseline plan to measure against current project progress.

> If work on an activity is not proceeding according to plan, you can manually update the remaining units
> for an assignment's future periods, enabling you to measure the remaining work for an assignment without
> changing the original plan.

### 1.2 The privilege (PDF 227, footer "Page 33 of 68", corpus 12383–12384)

> You must have the 'Edit Future Periods' project privilege to manually enter future period data.

The same requirement is repeated twice more in the chapter — at corpus 12439 (PDF 228, printed "Page 34 of
68": "No. You must have the 'Edit Future Periods' project privilege to manually enter or edit data in
future period buckets.") and, in the procedure itself, at corpus 13528–13529 (PDF 247, printed "Page 53 of
68") — and the privilege guide closes the loop (PDF 492, footer "Page 38 of 49", corpus 26561–26565):

> **Edit Future Periods option** — Determines whether the profile will enable users to enter, modify, and
> delete future period assignment values in the Planned Units and Remaining (Early) Units fields of the
> Resource Usage Spreadsheet using P6 Professional. The 'Add/Edit Activities Except Relationships' project
> privilege is also required for this functionality.

That sentence fixes three things this unit must not invent: the operation set is **enter, modify, delete**;
the two editable fields are **Planned Units** and **Remaining (Early) Units**; and the window is the
**Resource Usage Spreadsheet**.

### 1.3 The spreadsheet and the *Manual* curve (PDF 245–247, footers "Page 51/52/53 of 68")

> You can enter future period budgeted or planned and remaining values in the Budgeted or Planned Units and
> Remaining (Early) Units fields in the Resource Usage Spreadsheet. (corpus 13416–13417, PDF 245, printed 51)

> When you manually enter a value in a future period bucket for an assignment, the module automatically
> enters a value of Manual in the assignment's associated Curve column. (corpus 13437–13438, PDF 245,
> printed 51)

> You can enter or edit future period assignment values manually per bucket for labor, non-labor, and
> material resource assignments, as well as for role assignments. (corpus 13495–13496, PDF 246, printed 52)

> If the project option 'Link Budgeted or Planned and At Completion for not started activities' is selected
> (Project Details, Calculations tab) and you enter a value in the Planned or Budgeted Units field for a not
> started activity, the module automatically populates the Remaining Units field with the same value; the
> reverse is also true. If this setting is not marked, you can enter different values for the same future
> period in the Planned or Budgeted Units and Remaining Units fields. (corpus 13519–13525, PDF 247, printed 53)

### 1.4 Total-spread, curve removal, editability colour (PDF 247, footer "Page 53 of 68")

> When you enter the total budgeted or planned or remaining units for an assignment, the values are spread
> evenly over the budgeted or planned duration of the activity. Then, you can modify the values manually to
> define the planned resource distribution. (corpus 13537–13539)

> Once you modify a resource curve's distribution, the curve is removed from the assignment. (corpus
> 13549–13550)

> Assignment buckets that are available for editing display with a white background; buckets you can not
> edit display with a gray background. (corpus 13551–13552)

### 1.5 The preference clause the row names (PDF 248, footer "Page 54 of 68", corpus 13618–13640)

> The values you enter in the Budgeted or Planned Units and Remaining (Early) Units fields are converted to
> the Unit/Time specified in the User Preferences, Time Units tab. For example, if the Unit/Time user
> preference is set to Hour and you enter 1d, the value is converted to 8h. (corpus 13619–13624, PDF 248)

> Additionally, your user preference setting for 'Interval for time-distributed resource calculations'
> (User Preferences, Resource Analysis tab) determines the minimum timescale interval in which you can enter
> or edit data. For example, if this option is set to Week, you can only enter or edit data in weekly,
> monthly, quarterly, or financial period timescale buckets. When you … display timescale intervals smaller
> than the interval specified as your user preference, the buckets are not editable. Using this case as an
> example, if you display daily timescale intervals, the buckets are not editable. (corpus 13625–13628 on
> PDF 248, resumed after the page break at corpus 13638–13640 on PDF 249, printed "Page 55 of 68"; the
> "How do user preference settings affect manual future period planning?" FAQ is duplicated at PDF 235,
> corpus 12837–12856, where the same sentence is unbroken)

### 1.6 Attribution corrections made on 2026-12-14

Every quote above was re-located in the corpus by normalised sentence match, and the page it sits on
recomputed from the form-feed count and the nearest closing footer. Four attributions written earlier were
wrong and are corrected here and in the source comments that repeat them:

| sentence | was cited as | measured as |
| --- | --- | --- |
| "you can manually enter the budgeted or planned resource/role allocation …" (§1.1) | PDF 225 / printed 31 | PDF 226 / printed 32, corpus 12338–12340 |
| the §1.2 privilege sentence | footer "Page 32 of 68" | footer "Page 33 of 68" (corpus 12428) |
| the Planned/Remaining link sentence (§1.3) | PDF 246 / printed 52 | PDF 247 / printed 53, corpus 13519–13525 |
| "When you display timescale intervals smaller …" (§1.5) | a single unbroken sentence on PDF 248 | runs across the PDF 248 → 249 page break; the unbroken form is the PDF 235 duplicate |

The files that carried the wrong numbers are `src/construction_pm/resources/future_periods.py` (four
comments), `src/construction_pm/privilege_gates.py` (the gate rule's comment),
`src/construction_pm/p6_resource_assignment_repository.py:573`, `apps/web/src/future-buckets.ts`,
`apps/web/src/future-buckets.test.ts`, `apps/web/src/workspace-assignments.ts` (five comments),
`apps/web/e2e/assignments-v26.mjs`, `tests/test_p6_future_bucket_planning.py` and this audit's served
companion. Two of the witness's Help paraphrases were also replaced with the corpus's own words. None of
it changes behaviour — the gate rule, the arithmetic and the routes are the same code — so the §4 figures
belong to the code head, and this correction is recorded as documentation work on top of them.

## 2. Decomposition of the row's expected result

| # | Help obligation | where it must live |
| --- | --- | --- |
| R1 | a bucket for one assignment can be **entered** | assignment-period write path |
| R2 | a stored bucket can be **modified** and **deleted** | same path, currently insert-only |
| R3 | the two fields **Planned Units** and **Remaining (Early) Units** are separate | assignment-period store has one series today |
| R4 | the **Edit Future Periods** privilege gates enter/modify/delete | `privilege_gates.py` rule + catalogue key |
| R5 | entered value is **converted to the Unit/Time preference** (1d → 8h) | write path, over the existing rate fields |
| R6 | a bucket finer than **'Interval for time-distributed resource calculations'** is not editable | server refusal + client gray cell |
| R7 | typing a bucket stamps the assignment's **Curve = Manual** | assignment record + read model |
| R8 | the project option **'Link Budgeted or Planned and At Completion for not started activities'** mirrors the two fields | write path |
| R9 | entering the **total** spreads it evenly over the planned duration | existing spread helper, wired to the write path |
| R10 | the window shows buckets per timescale with white/gray editability | Resource Usage Spreadsheet surface |
| R11 | the value **re-reads after reload** | GET leg (exists) + the new fields |

## 3. The measured gap on `5db4b2478`

**Storage exists, and it is the schedule's own input.** `P6ResourceAssignmentPeriodValue`
(`src/construction_pm/p6_resource_assignment_repository.py:549-575`) is keyed
(tenant, project, assignment, period_start) and carries `units` + `cost`. The importer fills it from
`resource_assignment_spreads` rows using their `budgeted_units`
(`src/construction_pm/importing/reference_persistence.py:1015-1026`), and the authoritative schedule
composer reads it back (`src/construction_pm/authoritative_schedule_input_composer.py:84`, `:96`, `:337`).
So this table, not the resource-spread bucket table, is what Help's *Planned Units* bucket means.

**R2 is refused by design today.** `SQLiteP6ResourceAssignmentPeriodRepository.upsert`
(`:653-690`) compares the stored row and raises `IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE` on any change
to `activity_id`, `resource_id`, `units` or `cost` (`:664-672`); the Postgres class at `:737+` mirrors it.
A test pins that behaviour (`tests/integration/test_p6_resource_assignment_postgres_live.py:120`). Editing
a bucket — the word Help uses three times — is therefore impossible.

**R3 has no store.** The model has one `units` series; there is no planned/remaining discriminator, and the
assignment-level remaining total (`P6ResourceAssignment.remaining_units`) is a single number, not per bucket.

**R4 is a dead catalogue entry.** `grep -rn "edit_future_periods" src/construction_pm --include=*.py`
returns exactly one line — the catalogue definition at `src/construction_pm/security_privileges.py:886`
(which does carry Help's own description and the `also_requires` pairing). `privilege_gates.py` has 33
`_rule(...)` entries and none names an assignment-period or spreadsheet route;
`grep -n spread src/construction_pm/privilege_gates.py` prints nothing. The write boundary itself only asks
for the generic `Permission.PROJECT_WRITE`
(`src/construction_pm/p6_resource_write_api.py:85-94`, and the same at
`src/construction_pm/p6_resource_spread_api.py:81`).

**R5 and R6 do not exist on the write path.** The route
(`src/construction_pm/http/project_lifecycle_routes.py:8718-8861`) converts the JSON body straight into
`Decimal(str(payload["units"]))` (`:8858`) with no unit-of-time normalisation, and nothing in the tree
models 'Interval for time-distributed resource calculations' (`grep -rn "time_distributed"
src/construction_pm` reaches only prose in `tracking_layout.py:10,26`). The pieces R5 needs are already
carried per assignment — `units_per_time`, `units_per_time_period`, `hours_per_units_time_period` in
`p6_resource_write_api.py:119-121` — and `authoritative_schedule_input_composer.py:170-237` already resolves
calendar `hours_per_day`, so the conversion has a host rather than needing a new constant.

**R7 has no field.** There is no per-assignment curve column anywhere: `grep -rn "resource_curve|curve_type"
src/construction_pm` finds only the tenant-wide privilege names `global.add_edit_delete_resource_curves`
(`security_privileges.py:516`, `security_profiles.py:313`) and the pure helper
`src/construction_pm/resources/curves.py:7`, which nothing outside its own test calls.

**R10/R11 — the window is a form, not a spreadsheet.** The client's assignment module knows the endpoint
(`apps/web/src/workspace-assignments.ts:241-243`), lists periods (`:366`), builds a payload
(`:461-479`) and posts it (`:481-504`, submitted from the handler at `:1423-1452`). That handler is a
one-bucket form — a single `periodStart`, `units`, `cost` drafted empty after each save — so there is no
per-timescale bucket grid, no planned-vs-remaining column pair, and no white/gray editability state
(Help's p.53 note). `apps/web/src/resource-usage.ts:291` (`groupResourceUsageBuckets`) is a read-only
bar chart over stored period values whose own hint says "a stored amount is never spread across days and no
bucket width is inferred".

**Correction to the pre-audit note.** The scratch survey written earlier today said `grep -rn
"resource-spreads" apps/web/src` matched test files. Re-run on both this head and the ISSUE-002 branch, the
string matches **no file under `apps/` or `docs/qa` at all** (`grep -rln "resource-spread" apps/web
--include=*.ts` prints nothing). The resource-spread register is server-side only, and per
`src/construction_pm/p6_resource_capacity_contract.py:20-23` its buckets are explicitly *not* capacity, so
the row's word "limits" is satisfied by R6's editability rule rather than by a capacity ceiling — Help
never states a capacity rejection for entering a future bucket.

## 4. Gates and witnesses

Every figure below names the head it was measured on and its own transcript; no two counts are added
together.

### 4.1 The witness iteration on the first code heads

The witnesses were not written green: five heads, each with its own kept transcript pair
(`res007-<sha>-served-witness.txt`, `res007-<sha>-browser-witness.txt`), each red until the code or the
expectation was actually right.

| head | served HTTP witness | page witness | what the red was |
| --- | --- | --- | --- |
| `06b4aec25` | `checks=24 passed=20 failed=4` | red at scenario 18 | "live mirror": the Remaining cell stayed empty where the link option must fill it (PDF p. 247) |
| `0fd0ba1be` | aborted at `assignment-available :: {"count": 0}` | red at scenario 11 | the modify leg could not find the bucket it had just written |
| `abc84c7ce` | `checks=24 passed=20 failed=4` | red at the reset preview | "the reset preview should start with no assignment, got 1" — fixture teardown left a row |
| `c07ddb256` | `checks=24 passed=23 failed=1` | red at scenario 18 | served: `spread-writes-each-bucket-and-adds-to-the-total` compared the summed text ("3.000000") to the entered total ("3") — the exact textual-comparison trap decision D7 records; page: "draft after write" asserted the link option resets, but `bucketFormVocabulary()` deliberately carries it across a write (PDF p. 247 calls it a project option, not per-cell data) |
| `9a2829a88` | `checks=24 passed=24 failed=0`, `wrote res-007-served.json`, `23:12:06Z` | 18 passed, red at scenario 19, run stopped before 20 | `delete notice null` — root-caused below (§4.3) |

The `c07ddb256` fixes were witness-side and product-intent-true: the spread comparison became numeric
(Decimal equality and a per-bucket numeric check), and scenario 18 now asserts what the code means to do
(the option survives one write; only the entered values reset). `9a2829a88` carries those fixes.

### 4.2 The gates measured on `9a2829a88`

| leg | printed result | transcript |
| --- | --- | --- |
| `compile()` sweep over the branch delta | `COMPILE_SCANNED=8 COMPILE_FAILED=0 COMPILE_DELETED=0`, `COMPILE_EXIT=0`, merge-base `68d744da5` compared to `origin/main` | `res007-combined-9a2829a88-compile-sweep.txt` |
| module origin (in-checkout lines) | **5 of 5** point into `cubi-line3-res007/src/construction_pm`, run `2026-12-13T22:49:14Z` | `res007-combined-9a2829a88-module-origin.txt` |
| targeted suites together | **141 passed in 11.70 s** | `res007-combined-9a2829a88-targeted-suites.txt` |
| targeted suites per file | **2 of 2 exit=0** — 20 + 121 = 141, the same population as the together run, never summed | `res007-combined-9a2829a88-targeted-per-file.txt` |
| neighbour suites | **129 passed, 4 skipped in 153.05 s**, `NEIGHBOURS_EXIT=0`, ended `2026-12-13T22:53:14Z` | `res007-combined-9a2829a88-neighbour-suites.txt` |
| `npm run typecheck` | `TYPECHECK_EXIT=0` | `res007-combined-9a2829a88-typecheck.txt` |
| `npm run build` | `BUILD_EXIT=0`, bundle **5,299,948 bytes**, sha256 `dc70af4f453cf5504421097c8a0b747a58c932386cdaf3e335b65cf11a6e9266` (`main.bundle.js`) | `res007-combined-9a2829a88-build.txt` |
| `npm test` | **2,152 tests / 2,152 pass / 0 fail** (11 suites), then a separate block **16 / 16 / 0**; `CLIENT_EXIT=0 DURATION_MS=613178`. Two suites, never summed. The wall-clock is inflated because the run shared four threads with ISSUE-002's chain on `f643a3fd7` | `res007-combined-9a2829a88-client-tests.txt` |
| served HTTP witness (24 checks, committed script unmodified) | **24 passed / 0 failed**, `res-007-served.json` written, `23:12:06Z` | `res007-9a2829a88-served-witness.txt` |
| page witness (20 scenarios) | **18 passed, 1 failed, 1 not run** (`browser_exit=1`) — scenario 19's red is §4.3 | `res007-9a2829a88-browser-witness.txt` |

### 4.3 Scenario 19's red, its root cause, and the fix

Scenario 19 (Edit overwrites the same manual bucket, Delete removes it) failed with `delete notice null`
after its "bucket removed" wait had passed. The root cause is in the product, not in the timing alone:
the delete path sets the success notice (`Bucket deleted.`) and then reloads the grid, but
`renderSpreadsheet`'s loading and error templates rendered **no** notice element — so the feedback
vanished behind `Reading stored assignment periods…` for the whole reload and stayed gone if the reload
failed. The page witness's row-removal wait resolves at that loading render (the template drops the table
there too), and its fixed 300 ms sleep then read a DOM with no notice element at all.

The fix (`0ad738898`) is real behaviour in existing code: one `periodNoticeHtml()` helper now carries the
notice in all three templates, so the answer to Help's delete verb (PDF p. 492) is visible from the click
until the user acts again. Scenario 19 synchronizes on the notice text itself instead of a sleep — the
assertions are unchanged (`kind` ok, `/Bucket deleted/`, two remaining rows, the totals row, and two
periods left in the API), and the text is only ever set after the route answered `deleted: true`, so the
wait also proves the write.

The next run (`cdaf8a3cb`) then moved the red one line down: the notice assertions passed, and
`rows after delete 0` failed instead — because the notice fix makes the answer visible *during* the
reload window, so the scenario's next read still landed inside it and the loading template has no rows at
all. That is the same race seen from the other side, not a delete that removed too much: the served
witness on the same head is 24 of 24, including its own delete-keeps-the-other-buckets checks. The
witness now waits for the grid to settle (rows or the empty marker) before counting, and the count
assertion still prints the real number if it is wrong (`a30134e7a`). Both fixes are recorded here rather
than in a footnote because the row's evidence is the *witness that ran*, and the two reds are part of how
it was earned.

Scenario 19's third cycle (`a30134e7a`'s browser run) is a **probe-expectation correction, not a product
defect**. The scenario failed at the totals row with `ASSERTION_FAILED: totals after delete
Total,12,—,$ 961.00,,` — the page printed `$ 961.00` where the probe expected `961.00`. The page is
right: scenario 16 applies Edit > User Preferences with `formats.currency=USD` and
`formats.showCurrencySymbol=true`, pins the product's exact `$ 1,900.75`, and never switches the symbol
off again, so from that apply on the formatter (`workspace-formats.ts:509-512`, symbol + space + number)
prints every cost with `$ ` and the probe's default no-symbol form goes stale. The delete arithmetic is
correct (12 units / $961.00 is the two remaining periods). The fix (`f846fefff`) pins more, not less:
`displayCost()` now mirrors the currency-symbol preference at scenario 16's apply and the totals
assertion is unchanged — it computes `$ 961.00` because that is what the page prints under the
preference the run leaves on. The expectation follows the documented product rule instead of a default
form.

### 4.4 The final head `f846fefff` — transferred gates, re-stamped client legs, both witnesses green

The probe fix touches exactly one file (`apps/web/e2e/assignments-v26.mjs`), so the gate figures were
not all re-measured: `res007-fixhead-f846fefff-input-set-proof.txt` prints the full diff
`a30134e7a..f846fefff` (that single file) and **three empty intersections** — npm-test gate inputs
(`apps/web/package.json`, `tsconfig*.json`, `src/*.test.ts`, `preview-server.test.mjs`), the Python
scope (`src`, `tests`), and the typecheck/build inputs (`apps/web/src`, `apps/web/tsconfig*.json`) —
which licenses transferring the Python and `npm test` figures from `a30134e7a`'s own transcripts.
Typecheck and build re-stamped on the fix head anyway, and both witnesses re-ran because a witness
must stamp the head it claims.

| leg | printed result | transcript |
| --- | --- | --- |
| `compile()` sweep over the branch delta | `COMPILE_SCANNED=8 COMPILE_FAILED=0`, population unchanged (the fix adds no Python file) — `a30134e7a` | `res007-combined-a30134e7a-compile-sweep.txt` |
| module origin (in-checkout lines) | **5 of 5** — `a30134e7a`, transferred | `res007-combined-a30134e7a-module-origin.txt` |
| targeted suites together | **141 passed in 15.50 s**, `TOGETHER_EXIT=0` — `a30134e7a`, transferred | `res007-combined-a30134e7a-targeted-suites.txt` |
| targeted suites per file | **2 of 2 exit=0** — 20 passed (25.89 s) + 121 passed (25.78 s) = 141, the same population, never summed — `a30134e7a`, transferred | `res007-combined-a30134e7a-targeted-per-file.txt` |
| neighbour suites | **129 passed, 4 skipped in 240.19 s**, `NEIGHBOURS_EXIT=0`, ended `2026-12-14T00:04:34Z` — `a30134e7a`, transferred | `res007-combined-a30134e7a-neighbour-suites.txt` |
| `npm test` | **2,152 tests / 2,152 pass / 0 fail** (11 suites) + a separate block **16 / 16 / 0**; `CLIENT_EXIT=0 DURATION_MS=420563`, ended `2026-12-14T00:16:41Z` — two suites, never summed — `a30134e7a`, transferred | `res007-combined-a30134e7a-client-tests.txt` |
| input-set transfer proof | full diff = 1 file (`apps/web/e2e/assignments-v26.mjs`); all three intersections empty, ended `00:32:51Z` | `res007-fixhead-f846fefff-input-set-proof.txt` |
| `npm run typecheck` (re-stamped) | `TYPECHECK_EXIT=0 DURATION_MS=86911`, ended `00:34:19Z` | `res007-combined-f846fefff-typecheck.txt` |
| `npm run build` (re-stamped) | `BUILD_EXIT=0`, bundle **5,300,057 bytes**, sha256 `ed99f945ac7af7e155ff1db97dcb98c4ec01782acd46f60fd27d157f776bf0b3` (`main.bundle.js`), ended `00:36:20Z` | `res007-combined-f846fefff-build.txt` |
| served HTTP witness (24 checks, committed script unmodified) | **24 passed / 0 failed**, `RES007_SERVED_SUMMARY checks=24 passed=24 failed=0`, `res-007-served.json` carries `tested_code_sha f846fefff`, `ran_at 2026-12-14T00:37:27Z` | `res007-f846fefff-served-witness.txt` |
| page witness (20 scenarios) | **20 passed / 0 failed**, `BROWSER_EXIT=0`; `apps/web/e2e/artifacts/assignments-v26/assignments-v26.json` carries `testedCodeSha f846fefff`, `gitHead f846fefffdc6e68df58954053b9ef107fb46bd26`, 20 scenarios `status: pass`, `capturedAt 2026-12-14T00:38:05.457Z` → `finishedAt 2026-12-14T00:39:11.368Z`; the chain closed `2026-12-14T00:39:23Z` (`DONE RES007 WITNESSES SHA=f846fefff served_exit=0 browser_exit=0`) | `res007-f846fefff-browser-witness.txt` |

Scenario 19 (the totals row) and scenario 20 (the unreadable cell) both pass on this head; scenario
19's totals row reads `$ 961.00` — the page's own form under the preference scenario 16 leaves on.

### 4.5 The combined-tree rounds: `575a36fe5` against `f453c98cf`, then `e6ff9a057` against `13dd9d032`

The merge gate runs against **current** main, and main moved twice while this PR was in CI. The
measurement files are `res007-mergegate-91eba2be0-hunk-attribution.txt`, superseded by
`res007-mergegate-f453c98cf-hunk-attribution.txt` (9 main commits over merge-base `f6f71a908`,
`merge-tree --write-tree` MERGE_CLEAN, three shared files — matrix, `project_lifecycle_routes.py`,
`privilege_gates.py` — with every main-side shared hunk attributable to the single pre-merge tip
`d691164c7`), and then `res007-mergegate-e6ff9a057-hunk-attribution.txt` for the final round.

| round | merged head | gates on the combined tree | witnesses |
|---|---|---|---|
| against `f453c98cf` | `575a36fe5` (tree `740a8224fbf5…`) | compile() 19 scanned / 0 failed / 0 deleted; targeted 141 together and 20 + 121 per file; neighbours 155 passed / 4 skipped (2m37s); typecheck exit 0; build 5,351,950 bytes sha256 `ff416296…c47ad`; npm test 2,195 / 2,195 (180,564 ms) + 16 / 16 (675 ms), 283,056 ms wall, blocks never summed | served **24 / 24** (`tested_code_sha 575a36fe5`, `ran_at 2026-12-14T04:33:51Z`), page **20 / 20** (`capturedAt 2026-12-14T04:34:18.984Z` → `finishedAt 2026-12-14T04:35:41.083Z`, `gitHead 575a36fe5c6418d69476281f2a1e805a2cd7ebcc`) — `res007-575a36fe5-{served,browser}-witness.txt` |
| against `13dd9d032` | `e6ff9a057` (tree `42fa808c8edcf7af978e5fa67ab26871368755d6`) | compile() **17 scanned / 0 failed / 0 deleted** (RES-007's `.py` plus THR-002's seven, swept from the new merge-base `f453c98cf` so both sides are covered); targeted **141 passed** together (14.58 s) and per file (20 in 38.39 s + 121 in 10.97 s); neighbours **167 passed / 4 skipped** (178.84 s) — 155 + THR-002's 12 threshold tests, the family the merge combines into `preview/runtime.py` / `production_runtime.py`; typecheck exit 0 (`ran_utc 2026-12-14T05:00:12Z`); build exit 0, bundle **5,356,252 bytes** sha256 `a479ef73d3be1bb01371c96dc3a89ee15e5a9c25470f6aac66385d78d29e84dd` (+4,302 bytes over the previous round, which is THR-002's editor code inside the served bundle); `npm test` **2,197 / 2,197** (471,083 ms) + **16 / 16** (7,371.9 ms), 588,245 ms wall, blocks never summed — `res007-combined-e6ff9a057-*.txt` | served **24 / 24** (`RES007_SERVED_SUMMARY checks=24 passed=24 failed=0`, `res-007-served.json` `tested_code_sha e6ff9a057`, `ran_at 2026-12-14T05:18:41.929232+00:00`), page **20 / 20** (`capturedAt 2026-12-14T05:20:21.475Z` → `finishedAt 2026-12-14T05:22:36.855Z`, `gitHead e6ff9a05764c5699a424653cd080919686e07b07`, exceptions/console errors/API failures all empty), chain closed by `DONE RES007 WITNESSES SHA=e6ff9a057 served_exit=0 browser_exit=0` — `res007-e6ff9a057-{served,browser}-witness.txt` |

Why the second round was not transferred: THR-002's squash (`13dd9d032`, 53 files) shares exactly
one file with this branch — this matrix, row 120 against row 123, separate hunks, MERGE_CLEAN — and
its code files are disjoint from RES-007's. Disjointness is not evidence of harmlessness: the
merged tree is a combination no line had gated, and the served bundle above is physically different
from the `575a36fe5` bundle, so the gate set and both witnesses re-ran on `e6ff9a057`. The
`575a36fe5` round stays as the iteration record.

## 5. Decisions this unit does not make alone

1. **Schema — taken in code, the owner has not been asked to ratify it.** Serving Planned and Remaining
   per bucket did *not* need a discriminator or a primary-key change: one row is one bucket, so the pair
   lives as `remaining_units` / `remaining_cost` columns and the key stays
   `(tenant_id, project_id, assignment_id, period_start)`
   (`p6_resource_assignment_repository.py:736-750`). SQLite reaches that shape through
   `PRAGMA table_info` + `ALTER TABLE ADD COLUMN` at `:752-773`; the Postgres DDL at `:913` carries the
   columns directly, so there is no separate rebuild migration. The rejected alternative — a second table
   or a second row per field — would have left the schedule composer reading one series and the UI
   writing the other, which fails R11's intent.
2. **Immutability — implemented as keyed on origin, still the owner's to overturn.** R2 no longer
   applies to a bucket the user typed: `origin` decides (`MANUAL` re-types and deletes, `IMPORTED` answers
   409 `IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE` and survives), and a PUT can adopt an imported bucket
   into `MANUAL`, which makes it editable and deletable. Whether adoption through PUT is the right verb for
   that transition, rather than a dedicated action, is the part that stays owner-owned.
3. **Delete — closed.** Help says delete, so the route family has one:
   `DELETE /api/projects/<id>/p6/resource-assignment-periods/<assignment>/<period_start>`, which answers
   `deleted: true` and removes the row, `deleted: false` at 200 when the bucket is not there
   (idempotent, not an error), and 409 `IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE` when the bucket came
   from a reference file.
4. **Where the interval preference lives.** 'Interval for time-distributed resource calculations' is a
   *user* preference in the reference product; CUBI has no per-user preference store on this path
   (`p6_general_settings.py` and `project_schedule_settings_repository.py` are the nearest hosts). Server-side
   refusal needs one of them, or a documented default.
5. **The *Manual* stamp.** Store a curve field on the assignment record, or derive it from "this assignment
   has manual-origin buckets"? Derivation is cheaper but cannot express Help's curve-removal rule (p.53)
   once a real resource curve is introduced.
6. **Where the link option is stored.** PDF p. 247 states the mirroring as conditional on a project
   option on the Calculations tab. `linked_bucket_pair` takes the flag from the caller, and the write
   path passes it per request (`link_planned_and_at_completion`), so the served behaviour is correct for
   whatever the caller believes; persisting the option on
   `construction_pm.scheduling.schedule_options.ScheduleOptions` is the wider change — that record is
   read by ten modules — and is left to the owner.
7. **What scale a spread bucket is stored at.** An entered total of `3` spread over three periods
   answers with each bucket at the assignment's own Unit/Time (`1.000000` each) and the row total `3`,
   so the served comparison has to be numeric rather than a string match. Whether the cell should
   instead echo the entered scale is presentational, but it decides what the witness asserts, so it is
   recorded rather than assumed.
8. **Whether the preview can reach the matrix at all.** The preview runtime signs its demo roles in from
   a role picker and its security directory is empty, and `POST /administration/users` mints
   `usr-<token>` ids (`user_directory.py:872`), so no directory user can carry the id of a demo session
   (`preview-viewer`). Attaching a profile to that session therefore answers 404 `USER_NOT_FOUND`, and
   the viewer's bucket write is refused one gate earlier by the coarse role policy as 403
   `RESOURCE_WRITE_NOT_AUTHORIZED` — nothing is stored either way, which is the row's clause. The
   matrix refusal itself (403 `PRIVILEGE_DENIED`, with the gate seen as the route key
   `project.edit_future_periods`, whose Help page sits at 492 in `_V26_PAGES`, and the repository still
   holding nothing) is proven at the route layer in
   `tests/test_p6_future_bucket_planning.py::test_the_matrix_refuses_the_cell_before_the_bucket_is_written`
   (`:746`, both the POST and the DELETE leg).
   Seeding a preview directory user whose id matches a demo session is a change to the preview fixture,
   so it is the owner's call, not this unit's.

## 6. Reproduction

```
cd "C:/Users/SAAM FF/Documents/GitHub/cubi-line3-res007"
grep -rn "edit_future_periods" src/construction_pm --include=*.py
#   privilege_gates.py:295 (the Help page), :410 (the gate rule), security_privileges.py:886 (the name)
grep -n "resource-assignment-periods" src/construction_pm/privilege_gates.py src/construction_pm/http/project_lifecycle_routes.py
grep -n "DEFAULT_TIME_DISTRIBUTED_INTERVAL\|BUCKET_INTERVAL_NOT_EDITABLE" src/construction_pm/resources/future_periods.py
grep -n "remaining_units" src/construction_pm/p6_resource_assignment_repository.py | head    # the pair + its ALTER
grep -n "data-assignment-curve-cell\|data-bucket-editable" apps/web/src/workspace-assignments.ts
sed -n '12316p;13633p' docs/reference/help/engineering-v26/pages.txt   # pages 31 and 54 of 68
```

**Path note (2026-12-20, line 3):** the `cd` target above is the historical run location and no longer
exists; the remaining commands are repository-relative. On this host the clone is
`D:\CUBI\Documents\GitHub\consttruction-pm-platform` (unit worktrees under `D:\CUBI\AppData\Local\`).

## 7. What this row still cannot claim

The row moves to **WIRED_WRITE** on the numbers §4 records, and no further. What stays open:

- **No VERIFIED claim.** Both witnesses drive the local full-stack preview on loopback with its demo role
  picker; the deployed app was never clicked. §2.1's standing note about the deployed click-through applies.
- **The privilege matrix is not reachable over served HTTP** on this preview (decision D8): the served
  refusal is the coarse role policy's `RESOURCE_WRITE_NOT_AUTHORIZED`, and the matrix label
  `PRIVILEGE_DENIED` with its Help page 492 is proven at the route layer, not through the served bytes.
- **The interval is a request-scoped value, not a persisted user preference** (decision D4). The grid grays
  and the server refuses for a bucket finer than the interval on the request; nothing stores a per-user
  interval, so a reload returns to the finest default.
- **The Planned/Remaining link option is passed per write, not stored on the project** (decision D6), so
  the option's persistence belongs to the Calculations-tab work, not to this row.
- **The even spread (PDF p. 247) is served and unit-tested, with no page control yet.** Row 123's expected
  result is about editing a bucket, so this unit implemented the route family, the arithmetic and the
  reload, and left a "spread an entered total" input as its own register row rather than half-mounting a
  button here. The served witness and `npm test` cover the route.
- **Postgres is CI's leg, not a local one.** The SQLite `ALTER TABLE` path runs locally; the Postgres DDL
  at `p6_resource_assignment_repository.py:913` runs in CI's PostgreSQL job, and no local server was used.
