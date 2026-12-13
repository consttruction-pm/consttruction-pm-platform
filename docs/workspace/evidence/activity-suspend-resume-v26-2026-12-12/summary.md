# PRO-004 — Suspend or resume an activity's progress from the Status tab, wired and witnessed (2026-12-12)

Roadmap unit after UTIL-002d (PR #2411, main `8a9a7a7f3`, which is this branch's merge-base too).
Branch `enterprise/pro-004-suspend-resume`, five commits, 19 files, +2400/−37. Authority: Oracle
Primavera P6 Professional Help v26 (G57535-02),
`docs/reference/help/engineering-v26/pages.txt` — the procedure *Suspend or resume an activity's
progress* (printed p.16 of 61, `pages.txt:15181-15211`), the activity field dictionary entries
Suspend Date / Resume Date (printed p.4 of 68, `10820-10833`), the manually-planned-future-period FAQ
(printed p.45 of 68, `13069-13080`) and the Activity Details Status tab field list (printed p.64 of 79,
`42320-42321`). Page attribution is the corpus's own `Page N of M` footer, and
`tools-verify-summary-quotes.cjs` re-reads the 21 corpus clauses this file and this unit's verdict row rest on, each against the page that names itself
(`summary-quotes-check.txt`: 21/21 quotes found, 4/4 derived rules confirmed absent from the whole
corpus, `SUMMARY-QUOTES-OK`).

## The measured gap

The acceptance matrix carried PRO-004 as MISSING, inspected on `327de401c`, and its own text described
half a surface: `src/construction_pm/scheduling/activity.py:15` declared only Not Started / In Progress
/ Completed, while `apps/web/src/workspace-activity-details.ts:859` displayed a `suspend_date` cell —
"the field is served, the operation is not". Measured on this unit's merge-base, the gap was wider than
that sentence and shaped differently:

```
grep -ic suspend  (base 8a9a7a7f3)
  src/construction_pm/p6_activity_master_api.py        0     the DTO never carried the pair
  src/construction_pm/activity_master_repository.py    0     the write path never read it
  src/construction_pm/scheduling/activity.py           0     the record had no such fields
  src/construction_pm/scheduling/forward_pass.py       0     scheduling did not know about a window
  src/construction_pm/schedule_snapshot_materializer.py 0    the snapshot published nothing
  apps/web/src/workspace-progress.ts                   0     the progress dialog had no entry
  apps/web/src/workspace-activity-details.ts           1     one read-only display cell
```

And the rules existed as an orphan. `scheduling/activity_suspend_resume.py` was 23 lines that raised
`ActivitySuspendResumeError`, and its only importer in the whole repository was its own unit test:

```
git grep -n activity_suspend_resume 8a9a7a7f3 -- src tests apps
  src/construction_pm/scheduling/activity_suspend_resume.py:10   def validate_activity_suspend_resume(...)
  tests/test_activity_suspend_resume_current_main.py:5,14,16,21,23,25,29   (7 hits, all in that test)
```

So the semantics had been "certified on current main" (`8bb47a493`) against a function nothing called:
no production path could store, serve, validate or schedule an interruption. At this head four
production modules import the same file (`activity_master_repository.py:27`,
`schedule_snapshot_materializer.py:21`, `scheduling/activity.py:7`, plus the new wiring test), and the
orphan test still passes unchanged because `validate_activity_suspend_resume` kept its signature and its
prose messages.

## What Help requires, in Help's words

The procedure page gives the surface and two of the three constraints:

> "Indicate this interruption by specifying suspend and resume dates in the Status tab of Activity
> Details." … "In the Status tab, enter a Suspend date. When the activity resumes, enter a Resume date."
> — Note: "The activity must have an actual start date before you can record a suspend date." … "You can
> only enter suspend and resume dates on Task Dependent and Resource Dependent activities." … "When you
> enter a suspend or resume date, the activity is suspended or resumed at the beginning of the specified
> day." … "Units and costs are not spread during the suspend period." — `pages.txt:15183-15201` (printed
> p.16 of 61)

The dictionary page repeats the preconditions with one wording difference and adds the resume date's
placement:

> "Suspend Date — The date on which an activity's progress was, or is planned to be, suspended. The
> activity must have an actual start date before you can enter a suspend date. … You can only enter a
> suspend date on Task Dependent and Resource Dependent activities. When you enter a suspend date, the
> activity is suspended at the beginning of the specified day." / "Resume Date — … When you enter a
> resume date, the activity is resumed at the beginning of the specified day." — `pages.txt:10820-10833`
> (printed p.4 of 68)

The two pages differ in one verb — p.16 says *record* a suspend date, p.4 says *enter* one — which is a
corpus divergence, not a second rule; it is recorded in the divergence list below rather than harmonised.

The Status tab page names the fields the pane must show:

> "Suspend: Enter the date on which the activity's progress stopped. Resume: Enter the date on which the
> suspended activity's progress resumed." — `pages.txt:42320-42321` (printed p.64 of 79)

And the FAQ states the scheduling effect this unit had to measure rather than assume:

> "If you enter future period data in a bucket that is planned to be suspended, when you schedule the
> project, any work that is planned to occur during the suspend time is pushed out to the resume date."
> — `pages.txt:13078-13080` (printed p.45 of 68)

## What was built

One rule set, written down once. `src/construction_pm/scheduling/activity_suspend_resume.py:36-113` now
carries the six stable codes the deployed API already serves, `normalise_suspend_resume_day` for Help's
"beginning of the specified day" (`:72-78`), and `suspend_resume_violation` returning the code of the
first rule broken (`:81-113`). The activity-type rule is checked first when the caller has typed the
activity (`:97-100`), against the P6 value strings `Task Dependent` / `Resource Dependent` (`:56-58`)
rather than an imported enum, because the scheduling model imports this module and must not be imported
by it. The clock is dropped where the rule is *computed*: the stored value keeps what the user typed, so
an entry made at 17:30 reads back at 17:30, while the comparisons — and the schedule placement below —
count the whole day Help names.

The pair is stored on the record (`scheduling/activity.py:122-126`, with the model-level guard at
`190-199`), served on the DTO
(`p6_activity_master_api.py:81-82`) and on the register columns (`p6_workspace_presentation.py:54-55`,
`backend_p0/workspace_read_provider.py:559-560`), and validated at the single persistence gate
`activity_master_repository.py:133-148`, which raises `ActivityPersistenceError(violation)` so the HTTP
layer answers 400 with the code, while a stale revision stays 409
(`http/project_lifecycle_routes.py:3772-3775`). Publishing is what makes
the operation observable in a schedule: the composer forwards the pair
(`authoritative_schedule_input_composer.py:805`), the materializer carries it into the snapshot
(`schedule_snapshot_materializer.py:497-531`), and the forward pass splits the remaining work around the
window (`forward_pass.py:216-251`, called at `719-721`). The same page's nonworktime sentence is applied
to the progress answer as well: `_suspended_nonwork_days` subtracts the window from elapsed working days
(`apply_actuals.py:388-420`, called at `353-360`).

On the client, the Status tab owns the entry point the Help procedure names: the pane form
`workspace-activity-details.ts:841-888` (fields at `856-857`), its read path `953-958`, the single-PATCH
submit handler `2355-2383`, and `suspendResumeFailureText` (`:836`, messages at `807-839`) which localises
each served code and refuses in-pane before any request. The activity editor carries the same pair as two
date inputs (`main.ts:6129`, written at `6158`), and the progress dialog keeps the same rule set
rather than a second one (`workspace-progress.ts:301-366`, `SUSPEND_RESUME_WRITABLE_TYPES` and
`suspendResumeBlockReason`). Persian strings ship with the feature — the field labels are «توقف» and
«ازسرگیری» (`workspace-activity-details.ts:856-857`), and the refusal copy is pinned at unit level in
`workspace-activity-details.test.ts:828` — and scenario 10 asserts them in the browser.

Tests added by this unit (`git diff --numstat 8a9a7a7f3..022bc74fe`, its own commits only):
`tests/test_activity_suspend_resume_wiring.py` (+426 lines, the DTO → route → repository → snapshot
chain), `tests/test_activity_suspend_resume_forward_pass.py` (+153 lines, the day split),
`tests/test_schedule_snapshot_materializer.py` (+80 lines, publication), plus client suites
`workspace-progress.test.ts` (+219) and `workspace-activity-details.test.ts` (+79). On the combined tree the
same files read +450/+153/+80/+219/+112: PR #2415 added its own cases into `test_activity_suspend_resume_wiring.py`
and `workspace-activity-details.test.ts` and brought a separate
`tests/test_activity_suspend_resume_persistence.py` (+167), which this branch keeps rather than folds.

## Four findings, three of them only visible on the served surface

1. **The snapshot dropped the pair.** With the write path complete, the pane saved the window and the
   route read it back, but `Tools ▸ Schedule` still finished A130 on the unbroken baseline date: the
   materializer never copied the two days into the published input, so the forward pass could not see
   them. Fixed in `8b6eb2427`; scenario 04 is the assertion that catches it (7/10 → 10/10).
2. **An absent day and a stored null are different facts.** Reading the record's `suspend_date` key
   cannot distinguish "this build does not serve the field" from "the activity is not interrupted", and a
   harness that treats them alike reports a clean baseline on a build that lost the field. The DTO always
   answers with explicit nulls (`hasSuspendKey: true, suspend: null`), so the witness now asserts the key
   and the value separately. The route carries the same distinction on the way in — an omitted field
   preserves the current value and an explicit null clears it (`project_lifecycle_routes.py:3362-3363`,
   restated for this pair at `3581-3588`) — which is what makes
   scenario 09's explicit nulls a clear rather than a no-op. Fixed in `f6a411528`.
3. **The pane repaints on a reload, not on the PATCH.** Scenario 03 read the fields once right after the
   response and saw the pre-save values: 03 was red for 96 s of the run while the pair was already
   stored. The post-save probe reads the single activity twice plus the list and shows the pair echoed at
   t+2 s (`tools-probe-pane-echo.mjs`, `probe-pane-echo.txt`); the witness now waits for that reload
   (`9b15a443c`). This was a harness defect, and it is recorded as such rather than presented as a
   product bug.
4. **An out-of-band clear strands the pane's revision.** The first probe PATCHed with a stale
   `expected_revision` after clearing the pair through the repository, and the route answered
   `REVISION_CONFLICT` (tail of `probe-pane-echo.txt`). That is the intended optimistic-locking
   behaviour, not a defect; it is kept here because it is why the witness re-reads the revision before
   each write (`beforeRevision: 2` in scenario 08) instead of carrying one from the login.

## Witness: `apps/web/e2e/activity-suspend-resume-v26.mjs`, 10 of 10 on the head that merges

Run against the served preview at `http://127.0.0.1:4395`, project `preview-rps-01`, activity **A130**,
`testedCodeSha b5c1203cf` (the head this PR merges: `origin/main`, which carries PR #2415, merged into this
branch at `2e2bd038d` plus two comment-only commits), cold database (`--reset`), `initialLocale "fa"` read from
the account. The bundle is the one the browser actually downloaded: `/dist/main.bundle.js`, 200,
**5,231,713 bytes**, `sha256 8f1b636daf1f3499bc89453b77dc66ee5dfbb93966fe8a005a3f83291d4b904a` — the same bytes
the `npm run build` of the client gate produced, the same hash run 6 recorded on the merge commit, and the same
hash on disk, which is what `git diff --name-only 2e2bd038d..HEAD` naming no file under `apps/web` predicts. The
pre-merge run (`9b15a443c`, 5,230,209 bytes, `e58de141…`) is banked beside it as
`report-run5-premerge-9b15a443c.json` and the merged-tree run as `report-run6-2e2bd038d.json`; the three agree
on every measured quantity, which is the point of re-running rather than carrying over.
**0 uncaught exceptions, 0 console errors, 0 unexpected API failures**; the 3 recorded 400s are scenario
08's deliberate refusals and are listed in `expectedApiFailures`.

| # | scenario | measured |
|---|---|---|
| 01 | the Status tab reads the interruption instead of inventing it | fields `Suspend: "Not available"`, `Resume: "Not available"` with `empty: true`; record `status 200`, `hasSuspendKey/hasResumeKey true`, `suspend/resume null`, `actualStart 2026-10-07`, `activityType "Task Dependent"`, `remainingDuration 5`, `revision 1`; hint "P6 suspends and resumes the activity at the beginning of the specified day. A resume date needs a suspend date, so clear…" (captured truncated) |
| 02 | the unbroken schedule places the remaining work from the status date | status date 2026-10-12, start 2026-10-07, **finish 2026-10-16**, snapshot `68bfcf01-e717-45e6-86b9-f70b233065e3`, hash `5f6a115138eed2bb09bf2ee3a4d977f9e48c011b1f7a0c97480d9e871b6d165e`, 3 writes |
| 03 | the pair saves with one PATCH and comes back from the route | `PATCH /api/projects/preview-rps-01/p6/activities/A130` with `{"contract_version":"p6-activity-master-api.v1","expected_revision":1,"suspend_date":"2026-10-14","resume_date":"2026-10-19"}` → **200**; fields `["2026-10-14","2026-10-19"]`; revision 1 → 2 |
| 04 | the served forward pass pushes the interrupted work out to the resume date | start 2026-10-07, **finish 2026-10-21** (from 2026-10-16), `suspendedWorkingDays 3`, `workDaysBeforeStop 2`, grid `["2026-10-07","2026-10-21"]`, snapshot `3356ffc6-300f-498b-83cb-8a9248745d83`, hash `14b2a054e7d8a575bafd29aaa461dd5d558ed6f011635bbf0cb08b9a007c6f5f` |
| 05 | resume without suspend is refused in the pane | "Enter a suspend date before a resume date.", **0 PATCH calls**, stored pair untouched `["2026-10-14","2026-10-19"]` |
| 06 | a stop that does not interrupt recorded progress | "The suspend date must be later than the actual start date." against `actualStart 2026-10-07`, **0 PATCH calls** |
| 07 | an activity with no actual start | A140 → "The activity must have an actual start date before you can enter a suspend date." — Help's sentence, **0 PATCH calls** |
| 08 | the served route answers the same rules with codes | `beforeRevision 2`; 400 `SUSPEND_DATE_NOT_AFTER_ACTUAL_START`, 400 `RESUME_DATE_WITHOUT_SUSPEND_DATE`, 400 `RESUME_DATE_NOT_AFTER_SUSPEND_DATE`; the activity-type rule reports `skipped: "no non Task/Resource Dependent activity in the preview fixture"`; pair still stored after the refusals |
| 09 | clearing both dates restores the baseline | `{"expected_revision":2,"suspend_date":null,"resume_date":null}` → 200, finish back to **2026-10-16**, both fields "Not available" |
| 10 | Persian, no English remnant | `dir="rtl"`, refusal «پیش از تاریخ ازسرگیری باید تاریخ توقف را وارد کنید.», hint «پی‌سیکس فعالیت را از آغاز همان روزِ مشخص‌شده متوقف و ازسرگیری می‌کند. تاریخ ازسرگیری به تاریخ توقف نیاز دارد، پس با پاک …» |

The write ledger for the run is `open 200, snapshots 201, query 200, PATCH 200, snapshots 201, query 200,
PATCH 400 ×3, PATCH 200, snapshots 201, query 200` — three schedule publications and one clear, all
inside the preview project; nothing was written outside it.

Run history, kept because the first two are what produced the fixes: run 3 = 10/10 on a warm database at
head `8b6eb2427`; run 4 = **7/10** on a cold seed with 03, 04, 09 red and 4 API failures
(`witness-run4-cold-red.log`) — the three scenarios that the snapshot publication and the reload wait
then fixed; run 5 = 10/10 on a cold `--reset` seed at `9b15a443c` (`witness-run5-final.log`, banked as
`report-run5-premerge-9b15a443c.json`); run 6 = **10/10 on the combined tree** at `2e2bd038d`, the merge
of `origin/main` (which carries PR #2415) into this branch — `witness-run6-merged.log`, `preview-4394.log`,
and the artifact `report-run6-2e2bd038d.json`; run 7 = **10/10 on the exact head this PR merges** at
`b5c1203cf`, after the two comment-only commits — `witness-run7-final.log`, `preview-4395.log`, and the
artifact the table above is read from, which is now `report.json` in this folder. Run 7 differs from run 6 in
its two snapshot ids and hashes (a snapshot is minted per run) and in nothing measured: same
`baselineFinish 2026-10-16`, `suspendedFinish 2026-10-21`, `suspendedWorkingDays 3`, `workDaysBeforeStop 2`,
same served-bundle sha256, same 12-write ledger.

## The collision: two PRO-004 units on one tree

This unit was written against `origin/main` `8a9a7a7f3`, where PRO-004 measured as absent: `grep -ic
suspend` was 0 in `p6_activity_master_api.py`, `activity_master_repository.py`, `scheduling/activity.py`,
`forward_pass.py` and `schedule_snapshot_materializer.py`, and the only client hit was a display cell
nothing could write. While this branch was open, PR #2415 squash-merged a second suspend/resume unit into
main as `03668e184`. Merging `origin/main` in therefore did not produce a textual conflict everywhere and a
clean one nowhere: it produced **both implementations side by side on the same lines**, and the first
combined tree was not even valid Python. `project_lifecycle_routes.py` ended up passing `suspend_date=` and
`resume_date=` twice in one constructor call, which `ast.parse` accepts and `compile()` rejects as
`SyntaxError: keyword argument repeated` — the reason every merged Python file in this diff is now checked
with `py_compile` (18 files, 0 bad) rather than with an AST walk, and the reason a green-looking parser
check is not evidence.

The reconciliation took a side per question rather than per file. **Released wire vocabulary wins:** the
six code strings PR #2415 already serves (`RESUME_DATE_WITHOUT_SUSPEND_DATE`,
`SUSPEND_DATE_REQUIRES_ACTUAL_START`, `SUSPEND_DATE_NOT_AFTER_ACTUAL_START`,
`RESUME_DATE_NOT_AFTER_SUSPEND_DATE`, `RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH`,
`SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT`) are what `activity_suspend_resume.py` exports now;
this branch's invented `SUSPEND_RESUME_*` names are gone, because renaming a code a deployed client already
localises would trade a real contract for a cosmetic one. **Storage semantics came from the merged side
too:** the pair round-trips verbatim, so an entry made at 17:30 reads back at 17:30, and Help's
"beginning of the specified day" is applied where the rule is computed (`normalise_suspend_resume_day`
inside `suspend_resume_violation`) instead of rewriting what the user typed — this branch's
`__post_init__` day-forcing was dropped and the test that asserted it was rewritten to assert both halves
(verbatim storage, day-level refusal). **Validation is one gate:** `activity_master_repository.py:133-148`
calls the shared function and raises its code, so the route path, the backup restore, the composer and the
dataclass refuse the same broken rule with the same string; the duplicate route-level checks that the merge
left behind were removed. **Both units' additive halves were kept:** this branch's snapshot publication
(`schedule_snapshot_materializer.py:497-531`) and forward-pass day split
(`forward_pass.py:216-251`, called at `719-721`), and PR #2415's inline Status editor (`main.ts:6129`,
`:6158`), register columns (`p6_workspace_presentation.py:54-55`,
`backend_p0/workspace_read_provider.py:559-560`), Persian/German/Chinese header strings
(`workspace-ui-translations.ts:639-640`) and Apply-Actuals suspended-day subtraction
(`apply_actuals.py:388-420`, called at `353-360`). Where the merge offered a choice between two versions of
the same prose or comment, the superset was taken.

Every figure in this bundle is then re-measured on the combined tree rather than carried over: the client
gates, the full Python suite, and a fresh browser witness (run 6) whose served bundle hash differs from run
5's precisely because the merge moved the client.

## Gates

**Gates on the pre-merge head `9b15a443c` (left as measured, superseded by the combined-head block
below):** the branch is `origin/main` `8a9a7a7f3` plus five commits with nothing behind (`git rev-list --count` = 5 ahead / 0 behind), so no merge of main preceded these figures. Full suite: 840 test files partitioned into disjoint file lists and run in three batches, because this host SIGKILLed three whole-suite attempts (twice at 36%, then at 54% of chunk 5) - 120-file chunks 1-4 = 3895 passed / 333 skipped, 60-file parts 1-3 = 2063 / 40, 20-file pieces 1-9 = 2192 / 21, summing to **8150 passed / 394 skipped / 0 failed over 840 files** in 3362 s of pytest. The sum is valid because no file appears in two batches (480 + 180 + 180 = 840 files, no file in two batches), and it closes against UTIL-002c's single-process 8133: `git diff 8a9a7a7f3..HEAD -- tests` adds exactly 17 `def test_` and removes none, so 8133 + 17 = 8150 with skipped unchanged at 394. Every batch ran with `PYTHONPATH=src` and printed the module provenance as this clone's `src/construction_pm` first. Targeted: `tests/test_activity_suspend_resume_forward_pass.py`, `tests/test_activity_suspend_resume_wiring.py`, the orphan `tests/test_activity_suspend_resume_current_main.py`, `tests/test_schedule_snapshot_materializer.py`, `tests/test_help_reference.py` = 92 passed, 0 failed in 4.65 s. Client: `npm test` - `tsc -p tsconfig.test.json` clean, `tsx --test src/*.test.ts` 2130 tests / 2130 passed / 0 failed, `node --test preview-server.test.mjs` 16 / 16, `NPM_EXIT=0` - measured on `7f1edf08f`, the only commit of this unit that touches `apps/web/src`; the three later commits change `apps/web/e2e/activity-suspend-resume-v26.mjs` and two Python files, and `git diff --name-only 7f1edf08f..HEAD -- apps/web/src apps/web/package.json apps/web/tsconfig.json apps/web/tsconfig.test.json apps/web/preview-server.test.mjs` is empty, so the runners' inputs are byte-identical at the witnessed head; UTIL-002d's 2119 + this unit's 11 added `test(` declarations = 2130. `npm run typecheck` (`tsc --noEmit`) re-run on `9b15a443c` itself exited 0 with 0 `error TS` lines. Parity generators against the shipped source: `build-toolbar-parity.mjs --check` 139 Help rows / 139 verdicts, `scan-shortcut-catalogue.mjs --check` 26 rows, `extract-cubi-commands.mjs --check` 125 commands in 23 families, `build-help-coverage-matrix.mjs --check` 974 topics, `tools-verify-summary-quotes.cjs` 21/21 quotes and 4/4 derivations (`SUMMARY-QUOTES-OK`). Not measured locally: the Postgres suites - no server listens on `127.0.0.1:5433` in this session (`netstat` 0 listeners, `docker` not on PATH), so CI's `PostgreSQL Integration` job is the authority for that half and CI's whole-suite job is the independent witness for the 840 files.

**Gates on the head this PR merges (`b5c1203cf`) — the tree that carries both units reconciled.** The full
Python suite ran on the combined tree in 22 separate pytest processes, one per 40-file chunk of the sorted
list `git ls-files tests | grep -E '\.py$' | grep -E '(^|/)test_'` yields on it (842 files; of the 849 paths
`git ls-files tests` lists under `tests`, seven are not collectable modules: `tests/README.md`,
`tests/e2e-baseline-dialogs.ts`, `tests/e2e_baseline_inactivation_witness.py`, `tests/knowledge/conftest.py`,
`tests/p6_evm_test_support.py`, the nested repository at `tests/resources/repo`, `tests/scheduling/__init__.py`).
Whole-suite runs are SIGKILLed on this host, so each chunk printed its own summary line into
`merged-pytest-chunks.txt` — the head it collected, the chunk's file count, its `rc`, its verbatim pytest
summary line, and the `FAILED`/`ERROR` grep count over its full transcript — the moment it finished:
**8,176 passed / 394 skipped / 17 subtests passed / 0 failed over 842 files**, every chunk `rc=0`, and the per-chunk failure count is 0 in all 22. The 22 result lines span
04:32:15Z–05:45:48Z (4,413 s of wall clock) and the chunk summaries themselves sum to 4,392.18 s of pytest time run one
at a time. The full `-q` transcripts (≈4.4 MB) stay beside this folder in the unit's scratch directory rather
than in the repository; the committed digest is what the numbers here are read from. The sum is legitimate
because the chunks are slices of one list — 21 × 40 + 2 = 842 — and a set comparison over the 22 chunk files
counts 842 entries with 842 unique and 0 duplicates. It also closes against the branch it
merged: PR #2415 measured **8,159 passed / 394 skipped / 17 subtests** on its own head `59eaf38bb`, and
`git diff -U0 de337f608..HEAD -- tests` adds exactly 17 `def test_` across the three test files this unit owns
and removes none, so 8,159 + 17 = 8,176 with skipped and subtests unchanged. Every chunk ran with
`PYTHONPATH=src` after printing its module provenance as this clone's `src\construction_pm`.

Targeted, on `b5c1203cf` itself: **217 passed / 0 skipped / 0 failed over 15 files in 117 s** in three disjoint groups recorded in
`targeted-suites-final-b5c1203cf.txt` — 98 passed / 16.30 s over 5 files, 56 / 19.80 s over 3, 63 / 46.90 s
over 7, all `rc=0`, 15 files with none repeated — the suspend/resume suites including PR #2415's persistence
suite, the Apply-Actuals and read-provider suites, the workspace-presentation and curated-field-backfill
suites, the snapshot materializer, the activity-master HTTP routes and the activity-certification tranche.
Client: `npm test` exit 0 — `tsc -p tsconfig.test.json` clean, `tsx --test src/*.test.ts` 2132 tests / 2132
passed / 0 failed, `node --test preview-server.test.mjs` 16 / 16, two runners never summed — `npm run
typecheck` exit 0 with 0 `error TS` lines, and `npm run build` exit 0 producing
`apps/web/dist/web/src/main.bundle.js` at 5,231,713 bytes / sha256
`8f1b636daf1f3499bc89453b77dc66ee5dfbb93966fe8a005a3f83291d4b904a`, the same bytes the browser recorded
downloading in run 7. Those three stages are in `merged-client-gates.txt` with the head they ran on
(`2e2bd038d`, the merge commit); they carry to `b5c1203cf` by the proof appended to that same file —
`git diff --name-only` between the two lists one file, nothing under `apps/web` or `tests`, 68 bytes differ
inside one comment block, the AST dumps and all 48,098 node source positions are identical, and compiling the
two sources yields the identical marshal sha256 `6cd30607a7ab8b1b…`, so the delta cannot change a test or a
bundle. Parity generators re-run against the shipped source on this head: `build-toolbar-parity.mjs --check`
139 Help rows / 139 verdicts, `build-help-coverage-matrix.mjs --check` 974 topics,
`scan-shortcut-catalogue.mjs --check` 26 rows, `extract-cubi-commands.mjs --check` 125 commands in 23
families, `tools-verify-summary-quotes.cjs` 21/21 quotes and 4/4 derivations (`SUMMARY-QUOTES-OK`). Four of those registers came back stale by exactly 14 lines
for `project_lifecycle_routes.py` — 16 rows in `help-coverage-matrix.tsv`/`help-topic-verdicts.tsv` and 1 row
in each toolbar file, citation counts unchanged (21 lifecycle citations before and after in the matrix, 3 in
the toolbar register) — because they were generated before the merge added lines to that file; the regenerated
rows are part of this commit. Every register citation was additionally re-mapped with `citation-remap.cjs`
from `2e2bd038d` to this head and came back identity-mapped for all twelve cited files, so no row points at a
line that the comment rewrite moved. Not measured locally: the Postgres suites — no server listens on
`127.0.0.1:5433` in this session — so CI's `PostgreSQL Integration` job is the authority for that half, and
CI's whole-suite jobs are the independent witness for these 842 files. **Landed:** PR [#2418](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2418) was squash-merged into main as `ef7b090ab` at 10:13:31Z with every check green on the head `91dbeab04` (10 check-runs `success`, `Vercel – cubi-web-preview` = success, `mergeable=MERGEABLE`), and `git diff 91dbeab04 ef7b090ab` is empty, so main now holds exactly the tree these figures describe. The row stays `WIRED_WRITE`: the production witness still needs the owner's test account.

## Divergences and limits, recorded rather than closed

1. **The backward pass ignores the window.** The forward pass splits remaining work; late dates and float
   still come from an unbroken span. The pass runs in `src/construction_pm/scheduling/schedule.py`
   (`def backward_pass` at `:138`, called at `:1090`) and `grep -ic suspend` there is **0**; inside
   `scheduling/` only `activity.py` (10), `activity_suspend_resume.py` (43) and `forward_pass.py` (11)
   mention the interruption at all. A suspended activity therefore shows correct early dates and
   optimistic late dates until that half is done.
2. **A suspend date with no resume date leaves the activity interrupted to the horizon.** Help's
   procedure implies the resume arrives later ("When the activity resumes, enter a Resume date"), so the
   open-ended state is legal, but CUBI does not bound it at the data date the way the FAQ's scheduled
   buckets do.
3. **The FAQ's bucket lock is not implemented.** "you can no longer enter or edit data in buckets which
   are scheduled to be suspended" (`13075-13077`) is a resource-assignment behaviour; it is recorded in
   the Chapter 5 rows instead of being half-built here, which is why the topic verdict is PARTIAL and not
   MATCH.
4. **One Tip sentence is built, one is not.** On the merged tree, "You can show suspend and resume dates
   as columns" is shipped by PR #2415: `activity.suspend_date` / `activity.resume_date` are in the curated
   presentation catalogue (`p6_workspace_presentation.py:54-55`), the read provider serves them as stored
   day cells (`backend_p0/workspace_read_provider.py:559-560`), the activity table edits them inline
   (`main.ts:6129`, `:6158`), and both labels are localised (`workspace-ui-translations.ts:639-640`).
   "select the Activity nonwork intervals option to neck bars between suspend and resume dates"
   (`15206-15211`) is not: `grep -in "Activity nonwork" apps/web/src` is **0** and
   `grep -in "nonwork_interval\|nonworkInterval" apps/web/src` is **0**, so the only necking switch that
   exists is the separate *Calendar nonwork time* option (`workspace-presentation.ts:56`,
   `workspace-dialogs.ts:430`), which is a different bullet of the same Tip.
5. **The derived rules are named as derived.** `RESUME_DATE_NOT_AFTER_SUSPEND_DATE`,
   `RESUME_DATE_NOT_AFTER_ACTUAL_START` (Help states the precondition as "must have an actual start
   date", not as an ordering comparison) and `RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH` are not Help
   sentences; the verifier proves the three phrasings appear nowhere in the corpus, and the module
   comment at `:32-35` says the same. The six code strings themselves are the vocabulary PR #2415 already
   released, not a second one invented here — `:25-30` records that choice.
6. **The activity-type rule is unit-tested, not witnessed.** Scenario 08's `typeRule` is
   `{"skipped": "no non Task/Resource Dependent activity in the preview fixture"}`: the preview project
   contains only Task Dependent activities, so `SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT` was
   exercised against the repository in `tests/test_activity_suspend_resume_wiring.py` and through the
   route's 400 path in `tests/test_p6_activity_master_http_routes.py`, not through the browser. Extending
   the fixture is the honest fix and is left as an open item rather than claimed.
7. **The TIME_AWARE model has no suspend fields**, so a time-aware project cannot carry the pair; that is
   a separate roadmap row, not a silent exclusion from this one.
8. **p.4 of 68 says "enter", p.16 of 61 says "record"** the same suspend date. Both are quoted verbatim
   above; the UI wording follows the Status-tab page.

## Status, blocker, limits

`WIRED_WRITE`, not `VERIFIED`. The behaviour is proven end-to-end on the served preview bundle — stored,
validated, published, scheduled, displayed, refused, and restored — with the numbers above. Production
parity is unproven and stays unproven until the owner's test account exists: `production-readonly-probe.txt`
holds five unauthenticated GETs from 2026-12-12T01:22:37Z (health 200 `{"status":"ok"}`,
`/app?project=cubi-hq&view=live` 302, `/api/session` 401 `SESSION_REQUIRED`,
`/api/projects/cubi-hq/p6/activities` 401, `/api/projects/cubi-hq/p6/schedule/snapshots` 401). They prove
the missing account and nothing about the deployed build, so no production claim is made. Nothing was
written to production and no production setting was changed; every write went to `preview-rps-01` on a
local port.

The unit changed registers that encode source positions: 31 stale citations in
`help-topic-verdicts.tsv` / `toolbar-verdicts.tsv` / the acceptance matrix were remapped from
`git diff -U0 8a9a7a7f3..HEAD` and byte-checked against the base blob
(`citation-remap.cjs`, applied by `apply-citation-shifts.cjs`, listing helper `list-citations.cjs`, all
three kept in this folder), and the new
topic row made `build-help-coverage-matrix.mjs` regenerate `help-coverage-matrix.tsv` (974 topics, row 454
now `AUDITED_ROW` for this topic) with `--check` passing. Dated registers belonging to other units are
point-in-time records and were deliberately not rewritten.
