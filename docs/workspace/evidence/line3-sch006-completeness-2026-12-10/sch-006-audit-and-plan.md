# SCH-006 — every persisted schedule-eligible activity included: audit and build notes

- Line: `feat/line3-sch006-schedule-completeness`, successor unit to PRO-001 on the Line 3 queue; authority
  is the pass-2 audit row **SCH-006** in
  `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` (single-author; the row
  stays the owner's to move).
- Matrix row, verbatim: `SCH-006 | All persisted schedule-eligible activities included | CUBI owner
  requirement | Snapshot composer and evaluator | Compare stored activity count to snapshot and output
  count | NOT_AUDITED`.
- The audit pass only read files and the committed Help corpus. The build pass that followed is recorded in
  §6 with its measured numbers.

## 1. What the acceptance criterion demands, and what Help contributes

The row's Help column says *CUBI owner requirement*, so the behaviour authority for the numbers is CUBI's
own pipeline and the criterion is the count comparison. Its full text is **matrix §5, "High-volume
Activities and schedule inclusion tests"** (lines 262–283 of the same file): a 250-activity fixture across
four WBS levels, Schedule run in every display state, comparing *source project revision, persisted
schedule-eligible activity count, input snapshot activity count, evaluator output activity count, number of
returned facts, and project finish / critical path / float facts*, with the pass condition stated as
"no arbitrary constant such as 180, 200 or another UI-rendering threshold truncates the stored dataset,
query scope, schedule snapshot or exported records". That section is the acceptance text; this unit's
evidence has to name each of the six compared quantities. Help v26 still decides **how a count is
expressed**, and it is explicit about naming a population rather than implying one:

| Help location (printed page, footer rule) | Sentence this unit builds on |
| --- | --- |
| Schedule Checks, printed "Page 52 of 187" (`pages.txt`, PDF p.573) | "Milestones, WBS Summary activities, and Level of Effort activities are **not included in this analysis**." — a v26 report states its population and its exclusions by name |
| Schedule Checks, printed "Page 124 of 187" (PDF p.645) | "Started activities and start milestones are not required by this analysis to have predecessors. Completed activities and WBS summary activities are not included in this analysis." — exclusions differ **per analysis**, so one global "eligible" flag is not what Help describes |
| Data Date, printed "Page 4 of 28" (PDF p.712) | "The date to use as the starting point for schedule calculations." — the calculation the counts describe is the one anchored at the data date |
| Activity Types, printed "Page 6 of 68" (PDF p.200) | "You cannot apply constraints to Level of Effort and WBS Summary activities." — the classes that a date calculation treats differently are named, not assumed |

The convention this unit follows is therefore: *every* count the product serves carries the name of the
population it counted, and every activity left out of a population is named with a reason.

## 2. What CUBI had before this branch (measured in the worktree)

- `tests/test_activity_scale_snapshot_completeness.py` — 3 tests. `ACTIVITY_COUNT = 260`;
  `test_composer_reads_every_persisted_activity_without_a_row_cap` stores 260 activities and asserts the
  snapshot holds those exact 260 ids; the other two pin determinism across fresh reads and that
  `compose()` accepts no presentation or selection inputs. **This is the stored→snapshot half of the
  comparison, at 260 rows, in one test file.**
- `src/construction_pm/backend_p0/authoritative_schedule_query.py:426,465,478,494` — the served
  `activity_count` is `len(activities)` of the **output** (date result) or `len(result.time_activities)`
  (time result). The FILTER projection serves `count = len(selected)` (`:454`) where `selected` comes from
  `request.constraints["activity_ids"]`, i.e. a caller-chosen subset.
- `src/construction_pm/schedule_evaluator.py:345,394` — `schedule_check_population` is
  `{activities: len(source.activities), relationships: len(source.relationships)}`, i.e. the **snapshot**
  side, and `src/construction_pm/scheduling/schedule_checks.py:236-241` serves it as
  `schedule_check.population` with the comment "counted from the same input the findings came from so the
  report never guesses one".
- `apps/web/src/schedule-cycle.ts:177,189` — the client's `activityCount` is
  `Object.keys(facts.activities).length`: the **output** count recomputed in the browser; `:514` renders a
  served `activity_count` when present, and `:580/:611` label it "Activity count"/"تعداد فعالیت".
- `src/construction_pm/schedule_snapshot_materializer.py` — strict by construction: `_validate_snapshot_integrity`
  (`:100`) and zero `continue` statements in the file, so a row that reaches the materializer is not dropped
  silently there. `authoritative_schedule_input_composer.py` iterates every persisted activity and raises on
  a defect (`ACTIVITY_SCOPE_MISMATCH`, `ACTIVITY_WBS_NOT_FOUND`, …) instead of skipping a row.
- There is **no `count` method** on `activity_master_repository.py` or `backend_p0/repository.py`
  (grep `def count` returns nothing), so the *stored* number can only be obtained today by listing rows.

## 3. The gap that row describes, stated once

Three numbers existed in three places and **nothing compared them**: the persisted count (only derivable by
listing), the snapshot count (inside `schedule_check.population`), and the output count (the served
`activity_count`, recomputed again client-side). If an activity is dropped anywhere between the master and
the date result, the served answer simply gets smaller — the product had no field that says *which*
activities are missing and *why*, and no refusal for an unexplained difference. The row's criterion
("compare stored activity count to snapshot and output count") was therefore not met by any existing
surface, and the audit note's second half — "the output side of a real run at production scale, and the
browser count" — is unevidenced: the only scale test is 260 rows in one file, with no HTTP boundary in it.

## 3a. Line 1's witness, which this unit aligns with and does not rebuild

`docs/workspace/evidence/activity-scale-v26-2026-11-12/activity-scale-v26.json` (contract
`cubi-activity-scale-v26.v1`, `testedCodeSha` `2b9bec96`, 8/8 scenarios, 6 screenshots, zero
exceptions/console errors/API failures) is the **browser half of §5 already done**, and it is another
line's evidence: seeded 240 + baseline 14 = **254 persisted**, table draws 254 rows with `lastId A200`,
Gantt 254 bars, a quick filter narrowing to 240 rows while `snapshotCount` stays 254, collapsing every WBS
branch leaving `snapshotCount` 254, a hidden column keeping 254 rows, a reload returning 254 from the
server, and the Persian RTL cell with `overflow 0`. ACT-018/ACT-019 are `VERIFIED` on that bundle.

What that bundle never compares is the fourth number: the **evaluator output count**. Its `snapshotCount`
is the snapshot side; there is no scenario asserting `activity_count` of the calculated result equals it,
and no scenario names an activity that left the population. So what this unit supplies is the comparison
and the exclusion vocabulary — not another 254-row display pass. Line 1's bundle stays as it is and is
cited, not re-run.

## 4. Plan for the unit

1. A pure **completeness document** module: given (stored ids, snapshot ids, output ids) it produces
   `{stored, snapshot, output, included, excluded: [{activity_id, reason}], consistent: bool}` with a
   canonical digest, so a witness can point at the population a number counted. Reasons come from the
   pipeline's own vocabulary — never from a guess. **Done, §6.**
2. Serve it where the counts already are: the schedule query FACT/EXPLANATION envelopes gain the block next
   to `activity_count`, and `schedule_check.population` keeps its meaning (the denominator of the checks)
   rather than being redefined — two different things, two different names. **Done for FACT, EXPLANATION and
   FILTER, §6.**
3. Refuse loudly where silence is possible: a snapshot whose id set differs from the persisted
   schedule-eligible set **without a stated reason per missing id** answers an explicit error code instead
   of returning a short list. A FILTER subset is not a completeness failure and must say so (`requested`
   vs `calculated`). **`require_explained` and the refusal codes exist and are tested; the HTTP boundary
   now calls it after the projection, on the rows the answer still carries, and the stored half has a caller
   that supplies persisted ids. Done, §6 and §7.**
4. A stored-count read that does not require listing every row into memory (repository `count`), because a
   production-scale comparison built on `len(list(...))` is the thing being audited. **Done — `persisted_activity_count`
   publishes `activity_master_count` as its source, `tests/test_schedule_stored_population.py` covers it, and §7
   proves the aggregate and the rows describe one predicate.**
5. Scale witness, the half the audit note says is missing: a real run at production scale (≥ 2000
   activities with WBS, relationships, calendars, milestones, LOE and summary rows) proving
   stored == snapshot == output == **the count the HTTP route serves** == the count the browser recomputes,
   over the composed production app; then the same chain through a socket against the preview server, and a
   web-client witness that feeds the recorded bodies to the real client, as PRO-001/PRO-002 did. **Done at 2,100
   activities across in-process, socket and shipped-client module, §7, and the preview-server leg is now literal
   rather than equivalent — `open_preview_runtime` at 2,100 in the test suite and a live preview process at 2,100
   over HTTP, §10. The one thing still not done is a clicked browser reading the painted line, held in §8 and
   specified in §12.**
6. Client: show the population where the count already renders (schedule cycle status line and the
   Schedule Checks surface), en + fa, and make a non-empty `excluded` visible rather than folded away.
   **Done, §7 — one line, rendered in the run-result panel that already carries the count and mounts
   `renderScheduleCheck` below the table, so the population and the checks are read together; the exclusion list
   now prints each reason with its ids, and the client's stage whitelist knows the returned-side stage instead
   of dropping the whole line.**
7. Gates: this branch's own suites + the schedule suites it can affect
   (`test_activity_scale_snapshot_completeness`, `test_authoritative_schedule_snapshot_composer`,
   `test_schedule_snapshot_materializer`, `test_schedule_evaluator`, the schedule-query composition suite),
   then the full `pytest -q` once on the final head, then `npm test`; must-not-regress: PRO-001, PRO-002,
   SCH-005, TRK-002, UTIL-001. **Both gates ran on the pre-merge head, §9, and again on the head with current
   main merged in, §11 — the merge gate is the one that counts.**

## 5. Questions recorded rather than invented

- "Schedule-eligible" is not a stored flag anywhere in CUBI (grep finds no eligibility field). The unit
  derives it from the same code the composer uses and *states the derivation*: a new boolean column would
  create a second source of truth about what the schedule contains.
- Help's exclusions are per-analysis (milestones/summaries/LOE excluded from some Schedule Checks, started
  activities and start milestones exempt from a predecessor rule), so the completeness document reports the
  population of *this* calculation and never one global exclusion set.
- Level of Effort and WBS Summary rows: CUBI's snapshot carries activity types, and the core derives their
  dates after the regular work is placed while leaving them out of the predecessor-driven network
  (`scheduling/forward_pass.py::_NON_DRIVING_ACTIVITY_TYPES`). This unit reports membership; it does not
  change date semantics.
- Whether the stored count is taken at the project revision the snapshot names (the composer is bound to a
  `project_revision`); if a write lands mid-calculation the comparison must not be read as a defect. The
  witness will pin the revision it counted at.

That last one is now a record rather than a promise: every witness on this head states the revision it counted —
revision 26 in `tests/test_schedule_completeness_scale.py`, the preview store's own revision 7 in
`tests/test_schedule_completeness_preview_runtime.py` (read out of `runtime.store.project_rows()`, not hardcoded),
and revision 7 again in the live-server runs of §10, where `identity.project_revision` and the answer's `scope` are
both in the committed envelope.

## 6. What landed first, and what it measured

Branch base: `origin/main` at `18f32bd14`.

- `src/construction_pm/schedule_completeness.py` (new, 404 lines) — contract
  `cubi-schedule-completeness.v1`. Counts `stored / snapshot / output / returned_facts / requested /
  cpm_network / cpm_network_excluded`, an `equality` triple, `excluded` entries as
  `{activity_id, stage, reason_code, reason_detail}`, `unexplained_activity_ids`,
  `unnamed_stored_shortfall`, `consistent`, `stored_count_source`, `identity`, and a canonical `digest`.
  Reason codes are the pipeline's own: `activity_type_out_of_cpm_network` (the class
  `_NON_DRIVING_ACTIVITY_TYPES` never drives with), `stated_by_input` (an exclusion the caller supplied),
  `outside_requested_selection` (a FILTER's narrower question), `activity_outside_snapshot_input` (an id the
  output invented), and `unexplained_shortfall` — which makes the document `consistent: false` and raises
  `ScheduleCompletenessError` from `require_explained`, with codes
  `SCHEDULE_COMPLETENESS_UNEXPLAINED_SHORTFALL` / `SCHEDULE_COMPLETENESS_UNEXPECTED_ACTIVITY`. A stored
  *count* with no ids still shows the size of the hole (`unnamed_stored_shortfall`) instead of going quiet.
- `src/construction_pm/schedule_evaluator.py` — `ScheduleEvaluationResult` carries
  `schedule_completeness` built at the boundary that holds both sides (date-based and time-based paths), and
  exposes `evaluated_activity_ids` / `evaluated_activity_count`, so the fourth number is a named quantity
  rather than the length of a payload someone else chose.
- `src/construction_pm/backend_p0/authoritative_schedule_query.py` — the FACT, EXPLANATION and both
  time-based envelopes serve `schedule_completeness` beside `activity_count`; the FILTER envelope serves a
  selection-aware block that keeps `output` at the full calculated population, reports `requested` apart,
  and adds `requested_not_calculated` for ids the request named that the calculation does not have.
- `tests/test_schedule_completeness_document.py` — 19 tests: the equal chain, an unexplained drop refused by
  id, a WBS-Summary-typed drop explained by the network rule, a caller-stated exclusion kept verbatim, an
  invented output id refused, a selection reported apart from a loss, `returned_facts` as its own stage, the
  stored-count-without-ids shortfall, stored ids closing the chain, a **1200-id** chain that stays intact
  with 200 summary rows named out of the CPM network (§5's no-arbitrary-constant condition), digest
  determinism and sensitivity, plus the real evaluator on a 4-activity snapshot (task, relationship, WBS
  summary, start milestone): `evaluated_activity_ids == ("A","B","M","S")`, `counts.output ==
  schedule_check_population["activities"]`, two evaluations agreeing on the digest, and the served
  `activity_count` equal to the block's own number.
- The last two tests carry this unit's relation to line 1's witness. `test_line_1_measured_the_populations_
  and_never_the_output_count` reads `docs/workspace/evidence/activity-scale-v26-2026-11-12/activity-scale-v26.json`
  (contract `cubi-activity-scale-v26.v1`, 8/8 pass, zero exceptions/consoleErrors/apiFailures, the persisted
  population a single value 254 across the display scenarios, 14 baseline + 240 seeded) and asserts that no
  scenario in it records an evaluator output count — the gap this unit fills, quoted rather than re-measured.
  `test_nothing_is_lost_at_the_population_line_one_measured` then runs the real evaluator at that same
  population read out of the bundle (254 activities, five of them WBS Summary) and requires
  `snapshot == output == 254`, `consistent`, and the five summary ids named out of the CPM network; a
  second block hands the bundle's 254 in as the stored count and shows `stored_equals_snapshot` with
  `unnamed_stored_shortfall == 0`.

Measured runs on this head (worktree `cubi-line3-sch006`, `PYTHONPATH=src`, import provenance asserted to
this worktree in the suite itself):

| Suite | Result |
| --- | --- |
| `tests/test_schedule_completeness_document.py` | 19 passed |
| `tests/test_schedule_evaluator.py` + `tests/test_authoritative_schedule_query.py` | 35 passed |
| scale + composer + materializer + persisted-leveling-resolver | 113 passed |
| ai schedule tools + tool registry + scheduling-job HTTP + p6 code reference | 50 passed |
| **branch total so far** | **217 passed, 0 failed** |

That table is the head it was taken on. On the final head the unit's own files collect 64 tests —
`test_schedule_completeness_document.py` 24 (five added after this table, among them the `returned_facts` stage and
the line-1 alignment pair), `test_schedule_stored_population.py` 16, `test_schedule_query_production_composition.py`
11, `test_schedule_completeness_scale.py` 8, `test_schedule_completeness_preview_runtime.py` 5 (§10) — all inside the
§11 total.

Remaining after that head: the repository-side stored count that does not list rows and the
`require_explained` call at the HTTP read boundary (both landed next, with
`tests/test_schedule_stored_population.py`); the ≥2000-activity scale witness; the en + fa population line;
then the full `pytest -q` and `npm test` gates on the final head.

## 7. Those links, closed

- `src/construction_pm/schedule_completeness.py` — `returned_facts` stopped being a restatement.
  `attach_returned_facts(document, output_ids=…, facts_ids=…, selection=…)` compares the ids a projection
  actually returns against the ids the calculation produced, records the count as a measurement
  (`returned_facts_measured`, `returned_facts_scope`), turns a row the answer dropped into an
  `output_to_facts` / `unexplained_shortfall` entry, and invents a new stage for the mirror case —
  `facts_outside_output` with reason `activity_outside_calculated_output`, refused as
  `SCHEDULE_COMPLETENESS_UNEXPECTED_ACTIVITY:returned:<n>:<ids>`. `require_explained` gained
  `include_stored`, and the canonical digest now covers the measured fields, so a folded document cannot
  keep an older digest.
- `src/construction_pm/backend_p0/authoritative_schedule_query.py` — the FACT map is built before the
  envelope and its keys are what `returned_facts` counts; the time-based FACT counts its own projection.
  After the projection runs, `execute` re-measures the rows the answer *still* carries
  (`_served_activity_ids` reads the served map, or reports `None` for the envelopes that never had one) and
  calls `require_explained(…, include_stored=False)` — so a cap applied on the way out, which is §5's actual
  failure and not an exotic one, is refused by naming the ids instead of being served as a smaller
  population. The measured document is what gets served, which keeps the digest reachable from the payload a
  client holds. FILTER stays a selection (`requested_selection`), and a stored table that outgrew its
  snapshot is still servable: the growth is published beside the answer rather than refusing a read, per §5.
- `tests/test_schedule_completeness_document.py` — 19 → 24 tests: a matching return adds provenance only, a
  dropped row is refused by id, an invented row is refused as unexpected, a selection measures without loss,
  and folding moves the digest so an id can only be lost once.
- `tests/test_schedule_completeness_scale.py` (new, 8 tests) — §5's five numbers above every constant §5
  names, from one calculation, at three layers. The population is **2,100** activities at revision **26**,
  snapshot `S-SCALE-2100`: a WBS Summary on every 20th id and a Level of Effort on every 21st (coprime
  strides, so the groups overlap only on multiples of 420 and read as 105 + 95 = **200** non-driving rows),
  a **1,899**-link driving chain over the remaining 1,900 task rows, and each LOE linked to the neighbouring
  tasks the core requires — a relationship that touches a non-driving row is ignored for scheduling, so
  those links widen the population without joining it to the network. In-process, over a loopback socket
  (`PreviewThreadingWSGIServer` bound to port 0, answered by `urllib`), and through the shipped client
  module running in Node on the served bytes, all three layers report `stored 2,100` from
  `activity_master_count`, `snapshot 2,100`, `output 2,100`, `returned_facts 2,100`, `cpm_network 1,900`,
  `cpm_network_excluded 200`, zero excluded entries, zero unexplained ids, `consistent: true`, and one
  shared digest `260dbe0ff1f8515570237f7c71dea84489b5353132ba24b3c20afb76c10072dd`; the served document is
  compared field-for-field, not by shape, and the client's own recount of the payload rows is the full
  2,100. `test_a_projection_that_returns_one_row_fewer_is_not_servable` then removes one id after the
  envelope is assembled and the read refuses with `SCHEDULE_COMPLETENESS_UNEXPLAINED_SHORTFALL` naming
  `A-2100`. `scale-witness.json` in this folder carries the numbers, the served document and both rendered
  lines as the runtime produced them. The stored leg is not taken on trust either: the test compares the
  aggregate against the repository's own `list` (2,100 rows, in `activity_id` order, id-for-id) and against
  `persisted_activity_ids`, so the count and the rows cannot be descriptions of two different predicates.
- `apps/web/src/schedule-cycle.ts` — `extractScheduleCompleteness` reads the served block strictly (a
  malformed block yields `null` rather than invented zeros, and `stored: null` stays unknown), and
  `renderSchedulePopulation` prints the chain — stored · snapshot · calculated · returned — with the
  non-driving count, the growth difference, an unexplained drop by count, the measurement source and the
  digest, each number isolated for bidi. `schedulePopulationLabels(locale)` supplies en + fa from the same
  key set, and the two suites assert the placeholder sets match. Both stylesheets carry
  `.cp-schedule-population` on the existing warning/error tokens. 6 → 17 client tests.
  Two things written while closing item 6, both of which the earlier tests would have missed:
  **§4's "make a non-empty `excluded` visible rather than folded away"** is now literal — each reason code is
  listed with its full count and up to twelve ids (`data-population-exclusion`), and when the list is
  shortened the sentence says how many ids are not shown, so a printed list can never be read as the
  population. And the client's stage whitelist was still the five-stage set from §6, which silently
  rejected the new `facts_outside_output` stage — a returned-side invention would have rendered as *no
  line at all*, the exact silence this unit refuses; the whitelist and a test now cover it.

| Suite | Result |
| --- | --- |
| `tests/test_schedule_completeness_document.py` + `tests/test_schedule_completeness_scale.py` | 32 passed |
| document + scale + production composition + stored population | 59 passed |
| `tests/test_authoritative_schedule_query.py` + `tests/test_activity_scale_snapshot_completeness.py` | 22 passed |
| `apps/web/src/schedule-cycle.test.ts` (`tsx --test`) | 17 passed, `npx tsc --noEmit` clean |

These are the targeted runs that built §7 file by file. §9 is the whole repository's gate on the final head.

## 8. Where this head stops short of §4's wording, left for the owner

- §4 item 5 asks for the socket leg "against the preview server". `tests/test_schedule_completeness_scale.py`
  runs it against `build_project_lifecycle_wsgi_app`, which is *the same call the preview runtime makes* with
  the same `activity_master_repository` argument (`preview/runtime.py:2439`), so the composition is the
  product's; what differed was which SQLite file backed it and how large the population was. That gap is now
  closed on two layers rather than argued: `tests/test_schedule_completeness_preview_runtime.py` carries 2,100
  activities through `open_preview_runtime` itself, and a live preview server process answers the same
  population over HTTP — §10. Nothing in §4 item 5 is held open on the server side any more.
- The demo-scale run is kept as its own record rather than overwritten: a real
  `python -m construction_pm.preview.server` process on a freshly seeded demo database, driven through exactly
  the three calls the run panel makes (session → publish snapshot → `/api/v1/schedule/query` as `kind=fact`),
  answers `stored 14 · snapshot 14 · output 14 · returned_facts 14`, `cpm_network 14` with nothing excluded, all
  three equalities true, `stored_count_source == activity_master_count`, 14 activity rows in the answer, in both
  `en` and `fa` — `sch-006-preview-served.txt`, `preview-served-en.json`, `preview-served-fa.json` and
  `sch-006-browser-witness-served.py` in this folder. §10 is the same chain at 2,100.
- No live browser pass on this head. The client leg executes the shipped module in Node over served bytes, which
  is the code a browser runs but not a click-through — the same posture PRO-001 merged under. The attempt made
  here reached the preview from the in-app Browser and the login page reads correctly in its accessibility tree,
  but the surface reports `visible=false, attached=false`, so no pointer action can be issued against it and the
  run button cannot be pressed. Structural inspection works; a click-through does not. It needs the chat's
  Browser panel open, which is the owner's action, not a scripted substitute for it. §12 states the exact click.

Must-not-regress rows (§4 item 7) ride on the gates in §9 and §11, not on a separate spot-check. §11 is the
matrix-facing half: the row moves to `WIRED_WRITE` on this branch's own witness, and stays short of `VERIFIED`
until the §12 click is witnessed.

## 9. The full gates, on the head before main was merged

These ran on the branch head as it stood before `origin/main` was merged in. §11 repeats both gates on the
combined head, which is the head the merge gate is judged on; nothing here is reinterpreted.

Python, CI's command (`python -m pytest -q`, `PYTHONPATH=src`, this worktree):

```
7162 passed, 367 skipped, 30 warnings, 17 subtests passed in 3438.61s (0:57:18)
```

No `FAILED` and no `ERROR` line appears in the log. That number is the second attempt at this head: the first
was cut off at 48% with 61 failures and 211 errors, all of them
`OSError: [Errno 28] No space left on device` from the retained `Temp/pytest-of-*` directories of earlier runs,
and the owner chose to remove only the ones untouched for more than about nine hours, on the ground that the
rest might belong to a suite still running. After that the same command was rerun unchanged, and it is the
line above. So it is a statement about the disk of this host, not about this branch.

Everything §4 item 7 names as must-not-regress ran inside that total rather than being spot-checked, by file:
PRO-001 `tests/test_activity_progress_history.py`, `tests/test_preview_progress.py`,
`tests/test_progress_production_composition.py`, `tests/scheduling/test_progress_state.py`; PRO-002
`tests/test_apply_actuals.py` and its `_persistence`, `_production_composition`, `_routes` siblings; SCH-005
`tests/test_leveling_log_model.py`, `_persistence`, `_production_composition`, `_routes`, plus
`tests/test_persisted_resource_leveling_resolver.py`; TRK-002 `tests/test_tracking_layout_model.py`,
`_routes`, `_store`, `_http_routes`, `tests/test_tracking_read_model.py`, `tests/test_tracking_production_composition.py`;
UTIL-001 `tests/test_global_change_routes.py`, `tests/test_global_change_api.py` and the definition suites.
A full `pytest -q tests` collects all of them, which is why no separate must-not-regress run was added on this
head. The 367 skips are the runner's own decision and were not enumerated on this head; if the owner wants the
skip list, `-rs` on the same command is a rerun, not a reinterpretation. The transcript is
`sch-006-full-pytest.txt` in this folder.

Client, `npm test`'s three stages on the same head: `tsc -p tsconfig.test.json` clean, then **176 test files,
1,920 tests, 0 failures**, then `node --test preview-server.test.mjs` 16/16 — 1,936 client tests against this
branch. The first attempt was the script verbatim, and six files died partway with
`FATAL ERROR: Zone Allocation failed` and `fatal error: runtime: cannot allocate memory`: a 7.9 GB host with a
sibling session's gate on it could not hold `tsx --test`'s default fan-out, and the `&&` chain stopped before the
preview-server stage. Those six are `workspace-budget`, `workspace-codes`, `workspace-command-help`,
`workspace-comparisons`, `workspace-contrast`, `workspace-cost` — read as an allocator, not as a test result, and
then run again one file per process: 6 + 14 + 4 + 8 + 21 + 17 passed, 0 failed. `schedule-cycle.test.ts` is 17/17
inside the same run. `sch-006-npm-gates.txt` carries both runs: the per-file exit and TAP totals for all 176, and
the allocator lines from the run that died.

## 10. The preview composition, at the scale §5 asks about

§8 left one half open: the production composition had been measured at 2,100 activities, the
preview composition only at its fourteen demo rows. Both halves are now closed, at two layers.

**In-process, in the repository.** `tests/test_schedule_completeness_preview_runtime.py` opens
`open_preview_runtime` on a fresh temporary database, reads the revision the preview's own
store reports for `preview-rps-01`, and seeds the project up to exactly 2,100 stored activities
through `SQLiteActivityMasterRepository` over the same connection the mounted routes use — every
twentieth row a WBS Summary, each row carrying a real `wbs_id`, because the repository refuses an
unassigned activity in a project that has a canonical WBS tree. It then calls the two routes the
Schedule run panel calls, over `runtime.app` with a real session cookie:
`POST /api/projects/preview-rps-01/p6/schedule/snapshots` then `POST /api/v1/schedule/query` as
`kind=fact`. Five tests, all passing: the stored side is 2,100 before any query is issued
(`stored_count_source == activity_master_count`, and `list` materialises the same 2,100); the
document reports `stored 2,100 · snapshot 2,100 · output 2,100 · returned_facts 2,100` with all
three equalities true, `excluded == []`, no unexplained ids, `unnamed_stored_shortfall == 0`,
`consistent`, and `identity.project_revision` equal to the revision that was seeded — the fifth
quantity §5 names; `cpm_network 1,995` with `cpm_network_excluded 105`, and the 105 ids in
`cpm_network_excluded_activity_ids` are exactly the seeded twentieth rows; the answer carries
2,100 activity rows whose id set equals the stored id set, so the returned facts are the
population and not a page of it; and the served digest is the contract digest of that document,
which changes if `stored` is rewritten to 200 — the §5 constant cannot be a page of a larger
number without the digest noticing.

**Out-of-process, over a socket.** The same population was put into a real
`python -m construction_pm.preview.server` process on loopback (the seeded database of the
browser witness, port 4188) and read back with `sch-006-browser-witness-served.py`, which grew a
fourth argument to keep the untouched answer envelope. `sch-006-preview-served-2100.txt` carries
both locale runs: `stored 2,100 · snapshot 2,100 · output 2,100 · returned_facts 2,100`,
`cpm_network 1,995`, `cpm_network_excluded 105`, three equalities true, 2,100 rows in the answer,
`preview-served-2100-en.json` and `preview-served-2100-fa.json` next to it. The digests differ
between the two runs, and that is the contract working: `identity` carries
`calculation_run_identity`, so a digest is per answer, not per population — the populations,
equalities and sources are what the two runs agree on.

**And the client over those bytes.** `sch-006-client-line-2100.txt` is
`apps/web/src/schedule-cycle.ts` executing in Node over the served envelope:
`extractScheduleCompleteness` → `renderSchedulePopulation`, English and Persian, each line carrying
all four numbers, the 105 non-driving rows, the source string and the same
`data-population-digest` the server sent. That is the string the browser will paint; the click
that paints it is still the owner's, and it is specified in §12.

**What is in the two envelopes.** `preview-served-2100-en.json` and `preview-served-2100-fa.json` are the
untouched `schedule-query-result.v1` answers: `contract_version`, `scope`, `query_id`, `answer_key`,
`proposed_actions`, and under `data` the keys `activities`, `activity_count`, `calculation_run_identity`,
`diagnostics`, `project_finish`, `schedule_check`, `schedule_completeness`. Each carries 2,100 entries under
`data.activities`, `data.activity_count == 2100`, and a `data.schedule_completeness` block whose counts read
`stored 2,100 · snapshot 2,100 · output 2,100 · returned_facts 2,100`. The two digests differ
(`a1648ad93cf54271…` for `en`, `2d52c7521f3fdd4d…` for `fa`) while every population figure agrees.
`preview-served-2100-summary-en.json` and `preview-served-2100-summary-fa.json` are the witness's own compact
record of the same two runs — the completeness document, the equality triple, `served_rows`, `snapshot_id` and
`snapshot_hash` — so the numbers can be read without opening 1.5 MB of rows.

**And the workspace read model on the same population.** The v2 control-room read is the surface §5's display
half talks to, so it was probed too: `GET /api/v2/workspace/control-room/read` against the same live server, with
the three context headers the route requires, returns 200 with 2,152,367 bytes, `workspace.activities` carrying
2,100 distinct activity rows whose first and last ids are `A100` and `Z2100` — the seeded population, not a page of
it — in 6.0 s on a host that was running the merged-tree `pytest` at the same time. `sch-006-workspace-read-2100.txt`
is that transcript and `sch-006-workspace-read-probe.py` is the probe, kept because the browser cell will sit on top
of this read rather than on top of the query.

One display limit does exist, and §5 permits exactly this kind. The per-reason exclusion note lists
at most `POPULATION_EXCLUDED_IDS_SHOWN = 12` ids before saying how many more there are
(`apps/web/src/schedule-cycle.ts:284`, `:419-429`), while the count printed beside them stays the
full `ids.length`. Grepping the server side for the other kind — `LIMIT`, a slice, a named cap —
across `authoritative_schedule_query.py`, `schedule_completeness.py`, `schedule_evaluator.py` and
`activity_master_repository.py` returns only the two `SELECT 1 … LIMIT 1` existence probes against
`wbs_master` (`activity_master_repository.py:411`, `:626`); nothing on the activity path slices a
population.

## 11. Merging main, and the gates on the combined head

§9's two gates were run on the last head this branch made before `origin/main` moved.
The owner's rule is that the merge gate runs on current main, so main was fetched and merged in
rather than rebased over: 39 commits between the merge-base `18f32bd14…` and `origin/main`
`c1c5e5b57…`, touching 150 files — 41 under `docs/workspace`, 35 under `src/construction_pm`,
26 under `apps/web`. The merge commit is clean, with no conflict in the three files both
sides changed (`deployment/production_runtime.py`, `http/production_composition.py`,
`preview/runtime.py`), and the unit's own wiring survived it verbatim: `attach_returned_facts` and
`require_explained` still appear in `authoritative_schedule_query.py` and `schedule_completeness.py`, and
`persisted_activity_count` is still defined once — `activity_master_repository.py:733`, beside
`persisted_activity_ids` at `:758` — and still passed in by all three compositions:
`deployment/production_runtime.py:1267`, `http/production_composition.py:776`, and
`stored_activity_counter=lambda scope: persisted_activity_count(` at `preview/runtime.py:1963`.

After the merge came §10's preview-runtime witness. Both gates below are on that combined head, so
the numbers §9 recorded for the pre-merge head are superseded rather than repeated:

The merge also brought the files §4 item 7 had no chance to include, because they were written after
the pre-merge head: PRO-001's `tests/test_update_progress.py`, `tests/test_update_progress_routes.py` and
`tests/test_update_progress_production_composition.py`. They are not a separate must-not-regress run; the
combined-tree command below collects them with everything else, which is the point of running the gate after
the merge rather than before it.

Python, CI's command (`python -m pytest -q`, `PYTHONPATH=src`, this worktree, on the merged head, the worktree
recorded clean before the first test ran — the head's SHA is in the transcript's own `head=` line):

```
7435 passed, 367 skipped, 33 warnings, 17 subtests passed in 4956.50s (1:22:36)
```

No `FAILED` and no `ERROR` line appears in that log, and its stderr file is empty. The total is 273 passing tests
above §9's: main's 39 commits brought their own suites, PRO-001's `test_update_progress*` among them, and this
unit's preview-runtime witness added five. The skip count is unchanged from §9's head at 367. The warnings went
from 30 to 33; the block is the same population as §9's — the unregistered `postgres` mark on five files, the
`datetime.utcnow()` DeprecationWarning in `global_change_persistence.py:621`, the per-worker-thread psycopg
skip notices in `tests/test_scheduling_job_postgres.py`, and the xpdf build-mismatch note in
`tests/test_v26_reference_reproduction.py` — and the three extra lines were not attributed one by one, which is
stated rather than inferred. The run took 1:22:36 against §9's 0:57:18; that difference is this host's contention,
not the branch's, and it is the reason the gate is reported as a total rather than as a duration.

Transcript: `sch-006-merged-pytest.txt`.

Client, the six commands CI's web workflow runs — `npm test`'s three stages (`tsc -p tsconfig.test.json`, the
`src/*.test.ts` sweep, `preview-server.test.mjs`), then `npm run typecheck`, `npm run build`,
`npm run preview:smoke` — on the same combined tree:

```
tsc -p tsconfig.test.json      exit 0
179 files src/*.test.ts        1,990 pass, 0 fail          (serially, one node process per file)
node --test preview-server     16 tests, 16 pass, 0 fail
npm run typecheck              exit 0
npm run build                  exit 0   (five bundles, esbuild "Done in 4065ms")
npm run preview:smoke          exit 0   ("CUBI preview smoke passed (26 checks).", port 4173)
```

**2,006 client tests, 0 failures, on 180 files.** The sweep is CI's own file set run through CI's own loader, one
process per file instead of the single fan-out `tsx --test src/*.test.ts` invocation, because that fan-out is what
killed §9's first attempt on this host's memory; the difference is process scheduling, not the code under test.
The file count went from §9's 176 to 179 because main's merge brought three more client suites; the test count went
1,920 → 1,990 for the same reason. §9's allocator deaths are not repeated here: this sweep ran after the Python
gate had finished, with a free-memory wait in front of each file, and no file needed a retry.
`sch-006-merged-npm.txt` carries the per-stage summary and the stages 4–6 log; `sch-006-merged-npm-tap.txt` is the
runner's full TAP output for all 179 files, unedited, including the PowerShell `RemoteException` lines that are how
PowerShell renders esbuild's stderr progress — every stage exited 0.

Transcript: `sch-006-merged-npm.txt`. The client stages ran thirteen porcelain entries after the head — the four
documents and evidence files this section is written from, plus the transcripts themselves — and
`git status --porcelain -- src apps/web tests deployment` is empty, so no code file differed from
the head the Python gate ran on.

## 12. The click that is still owed, stated exactly

Everything in this unit except one rendered line is witnessed. That line needs a visible Browser
surface, which the in-app Browser reports it does not have while the chat's Browser panel is closed
(`NATIVE_BROWSER_VIEWPORT_UNAVAILABLE`, `visible=false, attached=false`); pointer actions and
screenshots are refused against a detached surface, and a scripted substitute would witness the
script, not the product. The sequence is:

1. The preview server is already up on this machine: `python -m construction_pm.preview.server
   --database %TEMP%\sch006-browser.sqlite3 --port 4188`, process id in `%TEMP%\sch006-preview.pid`,
   health on `GET /preview/health`. Its `preview-rps-01` now holds the 2,100 activities of §10, so the
   line is witnessed at volume rather than at the demo fourteen.
2. In the chat's Browser panel, open `http://127.0.0.1:4188/login?next=%2Fapp.html`.
3. Click the submit button of the third form on that page — **Project administrator مدیر پروژه**
   (accessibility index `[11]`, uid `3_11` in the last observation). It posts `/preview/login` with
   `next=/workbench/`, so a successful click lands in the workspace, not back on the login page.
4. Choose project `preview-rps-01`, open the **Schedule** menu, and in the Run Schedule window
   (`section#cp-schedule-run`) press the button whose label is **Calculate and show results**
   (`button[data-run-schedule]`; in Persian «محاسبه و نمایش نتیجه»). That is one click; the panel then
   publishes a snapshot and issues the `kind=fact` query by itself.
5. The witness is the paragraph the panel paints under the results table:
   `#cp-schedule-run .cp-schedule-population`, with its `data-schedule-population` attribute and its
   `data-population-digest` attribute. Expected text is the English line in
   `sch-006-client-line-2100.txt` — stored 2,100 · in the snapshot 2,100 · calculated 2,100 ·
   returned 2,100, 105 of them Level of Effort or WBS Summary — and the digest must equal the
   `digest` field of the answer that run returns, not the digest in the file, because digests are
   per calculation run.

When that is done the row can move from `WIRED_WRITE` to `VERIFIED` with the browser cell named.
Until then the matrix row says what §10 and §11 record: implemented, witnessed at three layers and at
volume, with the browser cell open.

> **§12 discharged on 2026-12-14, on the pushed head.** The click above was made against a preview server started
> from `c117e491d`'s build on `127.0.0.1:4199`: third login form submitted, `preview-rps-01` opened,
> **Calculate and show results** pressed once per locale. The paragraph `#cp-schedule-run .cp-schedule-population`
> was read off the painted page in English and in Persian, all four counts 2,100 with 105 named exclusions, and the
> painted `data-population-digest` matched the answer digest of that same run in each locale (`185ea04c…` en,
> `0147bb5b…` fa) rather than `sch-006-client-line-2100.txt`'s `a1648ad9…`. 2/2 scenarios pass, 0 exceptions, 0
> console errors, 0 API failures. Artifact: `docs/workspace/evidence/line2-sch006-population-browser-2026-12-12/`
> (`schedule-population-evidence.json`, `b-en-population-line.png`, `b-fa-population-line.png`), recorded in §2.1 of
> the matrix under 2026-12-14. What this does **not** cover is named above: §5's finish/critical-path/float
> comparison under filter, collapse and scroll states remains with line 1's bundle.

## 13. CI on the pushed head, and the one thing it caught

The head §11 pushed went through GitHub's own gates, and the result was not the local picture:

| Job | Result |
| --- | --- |
| `postgres` | pass, 1m36s |
| `web` (npm test / typecheck / build / preview:smoke) | pass, 3m48s |
| `typecheck (apps/web)` / `(apps/client-sync)` / `(apps/desktop)` / `(apps/mobile)` | pass, 1m23s / 49s / 33s / 33s |
| `test (3.11)` | **fail**, 9m3s — `3 failed, 7852 passed, 24 skipped, 5 warnings, 17 subtests passed in 501.12s (0:08:21)` |
| `test (3.12)` | **fail**, 7m33s — `3 failed, 7852 passed, 24 skipped, 31 warnings, 17 subtests passed in 395.82s (0:06:35)` |
| `test (3.13)` | **fail**, 9m40s — `3 failed, 7852 passed, 24 skipped, 31 warnings, 17 subtests passed in 526.54s (0:08:46)` |
| Vercel preview | fail — `Deployment rate limited — retry in 24 hours`, the account's build quota, not a build of this branch |

Every one of the three failures was the same three tests in this unit's own file, and every one of them was
green on this machine:
`test_the_completeness_module_under_test_is_this_worktrees_copy`, and the two line-1 tests
(`test_line_1_measured_the_populations_and_never_the_output_count`,
`test_nothing_is_lost_at_the_population_line_one_measured`) through the same helper. The cause was not the
product and not the evidence — `docs/workspace/evidence/activity-scale-v26-2026-11-12/activity-scale-v26.json`
is tracked on main and present in the runner's checkout. The cause was that the path guard named in §1's
method — "assert the loaded module path before trusting a rehearsal", which exists because the editable
install on this machine points at a sibling clone — was written as a match against *this worktree's directory
name* instead of against *which checkout was loaded*. Both guards required the substring `cubi-line3-sch006`
in the path: the module guard in the test body, and `line_one_bundle()` in the shared helper, which is why the
two line-1 tests failed with the bundle path as their message. On a runner the checkout is
`/home/runner/work/consttruction-pm-platform/consttruction-pm-platform`, so the guard rejected a checkout that
was entirely correct.

The guard is kept, and stated portably. `CHECKOUT_ROOT = Path(__file__).resolve().parents[1]` is the checkout the
test file itself belongs to; the module guard now asserts `Path(loaded).resolve().is_relative_to(CHECKOUT_ROOT / "src")`
for `schedule_completeness`, `schedule_evaluator` and `authoritative_schedule_query` — which is what a sibling
clone violates, because `pip install -e .` resolves each module under the checkout that installed it — and the
bundle guard asserts `BUNDLE_PATH.is_relative_to(CHECKOUT_ROOT)` plus `BUNDLE_PATH.is_file()`, which is the
condition the two line-1 tests actually depend on. The renamed test is
`test_the_completeness_module_under_test_is_this_checkouts_copy`. The file still collects 24 tests and all 24 pass
here (`24 passed in 4.05s`), so no coverage was traded for portability; no source file, and no other test file,
differs. A sweep of `tests/` for the same disease (`cubi-line`, `AppData`, `Documents/GitHub`) returns this one
file and no other hit, so the CI suite's remaining 7,852 passes are the same tests the local run ran, and the
difference in the skip column (367 here, 24 there) is conditional skips resolving differently between this host
and the runner rather than a suite mismatch.

This is why the row merges on CI green and not on the local transcript alone: the local gate was the witness that
hid the bug. §11's numbers stay as this machine's record. On the head that carries this section, CI went green on
every real check — `test (3.11)` in 9m59s, `test (3.12)` in 7m24s, `test (3.13)` in 12m29s, `postgres` in 1m31s,
`web` in 3m50s, and `typecheck (apps/client-sync)` / `(apps/desktop)` / `(apps/mobile)` / `(apps/web)` in 43s / 45s /
51s / 1m18s — with the Vercel preview alone still reporting the account's build quota rather than a build failure.
The pull request was squash-merged into main as `86d3218b0` on 2026-12-10, which is the base this audit's follow-up
unit is cut from; the row's status is unchanged by the merge, because what the merge moves is the code's location
and not the browser witness §12 still asks for. Transcripts: `sch-006-ci-test311-failed.log`,
`sch-006-ci-test312-failed.log`, `sch-006-ci-test313-failed.log` — GitHub's own failed-step logs for the three jobs,
each carrying the tracebacks of the same three guards and its own summary line.
