# Gantt `INVALID_GANTT_DATA` — Root-Cause Analysis and Fix

**Date:** 2026-12-12
**Branch:** `feat/stage2-ai-assistant-v1-completion`
**Affected project:** `CUBI-REF-003` (Advanced Materials Manufacturing Facility), revision 1
**Reported activities:** `CUBI-REF-003-ACT-0056`, `CUBI-REF-003-ACT-0140`
**Owner slice:** Shared Core schedule calculation (`src/construction_pm/scheduling/forward_pass.py`)

---

## 1. Symptom

Opening `/app?project=CUBI-REF-003` rendered no activity table. The workspace client
aborted with `INVALID_GANTT_DATA`, thrown by `validateGanttData` in
`apps/web/src/workspace-model.ts:1152-1167` when `finish < start`.

Two activities published an inverted bar:

| activity | gantt start | gantt finish | inverted |
| --- | --- | --- | --- |
| `CUBI-REF-003-ACT-0056` | 2025-10-20 | 2025-10-18 | yes |
| `CUBI-REF-003-ACT-0140` | 2026-11-16 | 2026-11-14 | yes |

This is **not** a workbook/XLSX serialization defect. The `activities` sheet has no
column for computed early dates, so the inverted pair cannot be written to a file;
the defect is produced by the schedule calculation and published through
`GET /api/v2/workspace/control-room/read`.

## 2. Root cause

`forward_pass()` normalized a **completed** activity's recorded actual dates through
the activity calendar, using two normalizations that move in opposite directions:

```python
# src/construction_pm/scheduling/forward_pass.py (before)
if completed:
    start = activity_resolver.normalize_start(activity.actual_start)    # -> next working day
    finish = activity_resolver.normalize_finish(activity.actual_finish) # -> previous working day
```

- `normalize_start` (`scheduling/calendar.py:400-410`) moves a date **forward** to the
  first working day.
- `normalize_finish` (`scheduling/calendar.py:412-422`) moves a date **backward** to the
  last working day.

When a completed activity's actual start and actual finish both fall on the **same
non-working day**, the two endpoints move apart in opposite directions and cross. The
result is `start > finish` — an impossible interval that the client validator rejects.

### Why these two activities

Both are `Completed`, `percent_complete = 100`, `remaining_duration = 0`, planned
duration 3 working days, and both are assigned to `CUBI-REF-003-CAL-SITE`, whose
working week is **Monday–Saturday** (`working_weekdays = [0,1,2,3,4,5]`) with
2026-01-01 as a holiday. Sunday is the only non-working weekday.

Both recorded their actuals on a **Sunday**:

| activity | actual start | actual finish | weekday | working day? |
| --- | --- | --- | --- | --- |
| `ACT-0056` | 2025-10-19 | 2025-10-19 | Sunday | no |
| `ACT-0140` | 2026-11-15 | 2026-11-15 | Sunday | no |

Normalization therefore produced:

- `ACT-0056`: start → Mon 2025-10-20, finish → Sat 2025-10-18 (**inverted**)
- `ACT-0140`: start → Mon 2026-11-16, finish → Sat 2026-11-14 (**inverted**)

These are exactly the values the published snapshot returned.

### Wider blast radius

The same normalization silently corrupted the recorded actual finish of **70 of the
139 completed activities** in this project (see `before-after.json`). Those bars were
not inverted, so they never tripped the validator, but they published a finish date
the project never recorded — for example `ACT-0001` recorded an actual finish of
Sat 2025-02-08 and published Fri 2025-02-07.

The two reported activities are the visible symptom of a systematic fidelity defect.

## 3. Correct domain behaviour

Actual dates are **recorded history, not schedule placements**. Work that already
happened occurred on the recorded days even when the calendar marks them non-working;
a completed activity cannot be moved to a different day. Normalizing them is wrong in
principle and unsafe in practice, because the two endpoints are normalized in opposite
directions.

For a completed activity there is no remaining work to place, so the published
interval is the recorded one. They are not "legitimately unavailable"; the
scheduling engine was manufacturing an invalid interval from valid input.

`Activity` already guarantees the recorded interval is valid
(`activity.py:173-174`: `actual_finish must not precede actual_start`), so preserving
the actuals verbatim can never produce an inversion.

### Authority for this behaviour

Registering the governing clause per the Version 26 evidence protocol. Two sources
agree, and an earlier draft of this document overstated one of them; that
overstatement is corrected below.

**1. CUBI shared-core contract (primary, binding on this repository).**
`docs/engineering/CORE_COMPLETION_EXECUTION_LEDGER.md`, Stage 2 "Data Date and
remaining-start anchoring": *"completed activities keep actual dates; remaining work
starts at the Data Date; unstarted activities keep CPM early dates"*. The forward pass
was violating its own approved contract. Commits recorded there: `dba5000b`,
`68f9fc92`, `235aed7f`.

**2. P6 Professional Help (G57535-02, dated 2026-10-09), Chapter 5 "Adding Activities
to a Project", section "Activity dates".** Corpus page 196, in-chapter footer
"Page 2 of 68". The date-field table defines the fields that feed the Gantt bar:

- `Start` — for started activities, the Actual Start date.
- `Finish` — for completed activities, the Actual Finish date.

`Early Start` and `Early Finish` are defined separately as the earliest date the
**remaining work** can begin or finish. A completed activity has no remaining work, so
the early pair is not the field that carries its dates; `authoritative_schedule_query.py`
builds the bar from `value.start` / `value.finish`, which is the `Start` / `Finish` pair.

**Correction to an earlier draft of this document.** This section previously asserted
"for a completed activity the early dates *are* its actual dates — this is the P6
semantic (`Early Start = Actual Start`, `Early Finish = Actual Finish`)". That is not
what the Help says: the Help assigns the actual dates to the `Start` and `Finish`
fields, and reserves `Early Start`/`Early Finish` for remaining work. The implemented
behaviour is unchanged — it is the bar's `start`/`finish` that now carry the recorded
actuals — but the citation supporting it is the `Start`/`Finish` rows above, not an
early-date identity.

Per the register's rule that a UI guide alone is not sufficient evidence of numeric
calculation parity, the claim rests first on the CUBI shared-core contract and only
second on the Help field definitions.

### Independent measurement of the normalization

The root cause was confirmed without going through `forward_pass`, by feeding the two
normalizers the dates and calendar exactly as persisted, read from
`calendar_master_snapshot.snapshot_json` for `CUBI-REF-003-CAL-SITE`
(`working_weekdays [0,1,2,3,4,5]`, `holidays ["2026-01-01"]`):

| activity | recorded actuals | `normalize_start` | `normalize_finish` | result |
| --- | --- | --- | --- | --- |
| `ACT-0056` | Sun 2025-10-19 (= finish) | Mon 2025-10-20 (+1) | Sat 2025-10-18 (−1) | `start > finish` |
| `ACT-0140` | Sun 2026-11-15 (= finish) | Mon 2026-11-16 (+1) | Sat 2026-11-14 (−1) | `start > finish` |

These reproduce the two published bars exactly, from the persisted calendar alone.


## 4. Fix

`src/construction_pm/scheduling/forward_pass.py` — the completed branch now preserves
the recorded actual dates:

```python
if completed:
    if activity.actual_start is None or activity.actual_finish is None:
        raise ValueError("completed activity requires actual dates")
    # Actual dates are recorded history, not schedule placements. Work
    # that is already finished happened on the recorded days even when
    # the calendar marks them non-working, so they are never normalized.
    # Normalizing them is unsafe in both directions at once:
    # normalize_start moves forward and normalize_finish moves backward,
    # so actuals on a non-working day cross and produce start > finish.
    # Activity guarantees actual_finish >= actual_start, so the recorded
    # interval is always valid and is preserved verbatim here.
    start = activity.actual_start
    finish = activity.actual_finish
    remaining_start = None
    remaining_finish = None
```

**Scope of the change:** the completed branches only — the task branch above and the
level-of-effort branch in §4.1. In-progress and not-started activities still normalize
through the calendar, which is correct — their remaining work has not happened yet and
must be placed on working days. Actual dates, remaining durations, relationships,
constraints, calendars, baseline values, progress and out-of-sequence semantics are all
untouched.

**Why this is not a workaround:** no validation was weakened, no error suppressed, no
date swapped, and no source data changed. The engine now publishes the dates the
project actually recorded, which is what the domain requires.

### 4.1 Second site of the same root cause: level of effort

`_schedule_level_of_effort` in the same module normalized recorded actuals the same way,
but instead of publishing an inverted bar it **tripped its own guard and aborted the
whole forward pass**:

```python
start = resolver.normalize_start(activity.actual_start)   # forward
finish = resolver.normalize_finish(activity.actual_finish) # backward
if finish < start:
    raise ValueError(f"level-of-effort actual dates are invalid:{activity.id}")
```

Measured on the pre-fix tree: a completed LOE activity with actuals on Sun 2025-10-19
raised `ValueError: level-of-effort actual dates are invalid:LOE-1`, failing the
schedule for every activity in the project — a strictly worse outcome than the reported
symptom. `CUBI-REF-003` carries no LOE activities (its 180 activities are all
`Task Dependent`), which is why this site never surfaced there. No test in the
repository had ever constructed a completed LOE activity, which is why it survived.

The completed LOE branch now preserves the recorded actuals, and publishes
`duration = 0`, matching the task branch, where `scheduled_duration` is already 0 for a
completed activity. `duration = 0` is also the only defensible value here: working-day
arithmetic cannot express a span resting entirely on non-working days —
`DayIndex.duration_ordinal` normalizes its endpoints in the same opposite directions
and raises `finish must not precede start` for exactly this input. That shared helper
is left alone: for schedule placements, which is what every other caller passes it,
working-day normalization is correct.


## 5. Verification

### 5.1 Before / after on the two reported activities

Live read route, `GET /api/v2/workspace/control-room/read`, project `CUBI-REF-003`:

| activity | before (start → finish) | after (start → finish) | recorded actuals | total float |
| --- | --- | --- | --- | --- |
| `ACT-0056` | 2025-10-20 → 2025-10-18 (inverted) | 2025-10-19 → 2025-10-19 | 2025-10-19 → 2025-10-19 | 263 (unchanged) |
| `ACT-0140` | 2026-11-16 → 2026-11-14 (inverted) | 2026-11-15 → 2026-11-15 | 2026-11-15 → 2026-11-15 | 2 (unchanged) |

Late dates and total float are unchanged for both, so the backward pass and float
calculation are unaffected.

### 5.2 Project-wide consistency (live read route, 180 activities)

| check | result |
| --- | --- |
| inverted bars | **0** (was 2) |
| invalid `progressPercent` | 0 |
| non-boolean `critical` | 0 |
| inverted `activity.early_*` cells | 0 |
| dangling relationship endpoints | 0 |
| activities with unresolved `wbs_id` | 0 |
| activities with negative float | 3 (valid, reportable) |

Every bar now satisfies every condition `validateGanttData` applies.

### 5.3 Tests

`tests/scheduling/test_completed_activity_actual_dates.py` — 47 focused regression
tests, all passing: the 29 task-branch cases plus 18 level-of-effort cases added in
`3e56635d9`. They cover the two reported activities with the exact persisted
calendar and dates, completed activities on non-working days and holidays, a 14-day
sweep proving no day can invert, predecessor/successor interaction, out-of-sequence
progress, negative float, the refusal path for a completed activity missing an actual
date, the full `schedule()` path, and the workspace validator contract. The
level-of-effort half covers the same shapes plus the case that previously aborted the
whole forward pass.

**The tests were proved to catch the defect:** with the task-branch fix temporarily
reverted, 16 of the original 29 fail; with the level-of-effort fix temporarily
reverted, 7 of the 18 added tests fail with
`ValueError: level-of-effort actual dates are invalid:LOE-1`. With both fixes applied,
all 47 pass.

### 5.4 Gates

| gate | command | result | measured at |
| --- | --- | --- | --- |
| New regression suite | `pytest tests/scheduling/test_completed_activity_actual_dates.py` | 47 passed | `3e56635d9` |
| Scheduling suite | `pytest tests/scheduling/` | 1687 passed, 32 skipped | `3e56635d9` |
| p6 suite | `pytest tests/p6/` | 147 passed | `d65e3e752` |
| backend_p0 + architecture | `pytest tests/backend_p0/ tests/architecture/` | 142 passed | `d65e3e752` |
| p6 + backend_p0 + architecture combined | `pytest tests/p6/ tests/backend_p0/ tests/architecture/` | 289 passed | `3e56635d9` |
| Authoritative schedule | 6 schedule suites | 167 passed | `d65e3e752` |
| Progress / workspace / round-trip | 7 suites | 72 passed | `d65e3e752` |
| Exchange + fidelity | 6 suites | 89 passed | `d65e3e752` |
| Combined selection (authoritative + progress + workspace + round-trip + exchange + fidelity) | 11 suites, exit code 0 | 405 passed, 6 skipped | `3e56635d9` |
| Full backend suite | 851 test files in 22 disjoint chunks of ≤40 files, each `pytest <chunk> -q --tb=line -p no:randomly` | **8281 passed, 394 skipped, 0 failed, 0 errors, 17 subtests passed**; every chunk exit 0 | `45bf40c63` |
| Python compile | `py -m py_compile` on both touched modules | clean | `3e56635d9` |
| TypeScript | `npm run typecheck` | clean | `d65e3e752` |
| Web tests | `npm test` | 2062 + 16 passed, 0 failed | `d65e3e752` |
| Production build | `npm run build` | 5 bundles emitted | `d65e3e752` |

The full-suite figure is an aggregate over a proven-disjoint file partition rather than
the transcript of one pytest process; the single-process run was `SIGKILL`ed at about 80%
under memory pressure on this host. `docs/engineering/CORE_COMPLETION_EXECUTION_LEDGER.md`,
Stage 12, records the same measurement with its per-chunk detail. The web gates were run
before `3e56635d9`; that commit changes only server-side Python scheduling, so no client
source differs.

### 5.5 Cross-project sweep re-measured on the fixed tree (2026-12-13, head `673683c88`)

The 2026-12-11 seven-project probe predates the fix, so it was re-run against this
head. `cross-project-sweep.py` (this directory; `cross-project-sweep.json` holds its
output) starts a preview server on an **isolated copy** of
`.preview/cubi-preview.sqlite3`, signs in through `/preview/login`, and reads every
project through the same route the client consumes,
`GET /api/v2/workspace/control-room/read`. Every figure below is read back from that
HTTP response; nothing is recomputed.

| project | HTTP | rows | gantt bars | completed | inverted bars | completed publishing non-recorded dates | negative float |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `CUBI-REF-001` | 200 | 180 | 180 | 136 | 0 | 0 | 0 |
| `CUBI-REF-002` | 200 | 180 | 180 | 143 | 0 | 0 | 0 |
| `CUBI-REF-003` | 200 | 180 | 180 | 139 | **0** (was 2) | **0** (was 70) | 3 |
| `preview-nse-02` | 200 | 6 | 6 | 0 | 0 | 0 | 0 |
| `preview-rps-01` | 200 | 14 | 14 | 3 | 0 | 0 | 0 |
| `rt-fix-test` | 200 | 14 | **0** | 3 | n/a | n/a | 0 |

- Totals: 6 of 6 projects read `200`; **0 inverted bars**; **0 of the completed
  activities that publish a bar** (421 of 424) published a date other than the one
  recorded in `activity_master`. `invalid_progressPercent` and `non_boolean_critical`
  are 0 everywhere.
- **`rt-fix-test` is a coverage gap, not a pass.** All 14 of its rows publish
  `gantt = null`, so its `0 inverted / 0 mismatch` line inspected no bar and must not be
  read as confirmation. The sweep now records `rows_without_gantt_bar` for exactly this
  reason.
- **`CUBI-DAM-001` is absent from this database**, not passing: `activity_master` holds
  no rows for that project id, so it was reported as unavailable rather than substituted
  with a synthetic project. The roadmap therefore still owes `CUBI-DAM-001` acceptance
  against a target that actually contains it.
- The negative-float column is the sweep's own non-vacuity check. Float lives in
  `cells["activity.total_float"]`, not on the bar, and reading it yields the three
  activities independently found on 2026-12-12 — `CUBI-REF-003-ACT-0138`,
  `ACT-0139`, `ACT-0141`. A check that inspected nothing would have printed `0`.
  Negative float is valid and reportable; it is not a defect.
- Recorded while building this sweep: editing `activity_master.actual_start` /
  `actual_finish` in an isolated copy does **not** change the published dates. The
  authoritative input for the read route is `schedule_input_snapshot.canonical_payload`,
  which still carried the original values. Any future seeded-date experiment must rewrite
  that payload, or it will silently test nothing.

**Re-run on the merged tree (2026-12-14, head `6b0434ec1`).** After `origin/main 13dd9d032`
was merged into the branch, the same sweep was executed against a server started from the
merged working tree over the same isolated database copy, and the figures above reproduce
exactly: 6 of 6 `200`, 0 inverted bars, 0 date mismatches among the 421 completed activities
that publish a bar, and the same 3 negative floats in `CUBI-REF-003`. Machine-readable
output: `cross-project-sweep-merged-6b0434ec1.json`. The merge's own gates (73 focused tests,
`scheduling/` 1687/32, 80-file compile sweep, clean typecheck) are recorded in ledger Stage 14.

**Re-stamped at the PR head (2026-12-14, head `28892afc0`).** `origin/main` moved once more
(`6c4754218`, 9 audit-evidence files, zero overlap with this branch) and was merged as
`28892afc0`; that merge changes **no** file under `src/`, `tests/` or `apps/web/`, so the
scheduling and typecheck figures carry by blob identity instead of being re-run. The sweep
itself was re-executed against a server started from this tree, on a **fresh** isolated copy
of the preview database taken through the SQLite backup API (574 activity rows) because the
earlier `iso.sqlite3` had been written to by the abandoned seeding experiment in §5.5. Same
outcome: 6 of 6 `200`, 0 inverted bars, 0 of 421 completed-activity date mismatches, 0 invalid
progress, 0 non-boolean critical, same 3 negative floats. Machine-readable output:
`cross-project-sweep-merged-28892afc0.json`.

### 5.6 Browser-rendered witness — attempted on this host, **not achieved**

The workspace bundle was built from this head (`npm run build`, exit 0, 5 bundles in
`apps/web/dist/web/src`) and served by the same isolated preview server, then opened in
the real in-app browser.

1. `CUBI-REF-003` — the persona form login succeeded, `POST /api/projects/CUBI-REF-003/open`
   returned 200, and the client's `GET /api/v2/workspace/control-room/read` was **aborted by
   the client**. Measured latency for that 346,792-byte response from the same server,
   back-to-back: **56.2 s and 70.4 s**, against `API_REQUEST_TIMEOUT_MS = 45_000`
   (`apps/web/src/client.ts:3`). The rendered page is the workspace failure card with the
   reference `NETWORK_TIMEOUT`, captured from the accessibility tree. So the *affected*
   project cannot be opened in a browser on this 2-core host at all, independently of the
   Gantt defect.
2. `preview-rps-01` — its read returned 200 in 0.3 s and the client rendered the workspace
   without raising `INVALID_GANTT_DATA`, but the rendered rows were never captured: while
   the page kept loading, every browser observation (accessibility snapshot, script
   evaluation, console listing) hit the automation host's 15 s per-operation ceiling, and a
   screenshot is refused without a visible Browser surface
   (`NATIVE_BROWSER_VIEWPORT_UNAVAILABLE`).
3. No screenshot of any rendered Gantt exists. Limitation 1 in §7 stays open.

This is recorded as a blocked step with its measurements rather than closed. The HTTP
sweep in §5.5 and the 47 tests in §5.3 are what the fix is currently claimed on.

## 6. Files changed

| file | change |
| --- | --- |
| `src/construction_pm/scheduling/forward_pass.py` | both completed branches (task and level-of-effort) preserve recorded actual dates |
| `tests/scheduling/test_completed_activity_actual_dates.py` | new — 47 regression tests |
| `docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/before-after.json` | new — per-activity before/after evidence |
| `docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/ROOT-CAUSE.md` | new — this document |
| `docs/engineering/ENGINEERING_IMPORT_FIDELITY_MATRIX.md` | resolution status for the observed Gantt defect |
| `docs/engineering/CORE_COMPLETION_EXECUTION_LEDGER.md` | Stage 12 — the full-suite gate measurement; Stage 13 — the cross-project sweep and the blocked browser witness |
| `docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/cross-project-sweep.py` | new — six-project sweep driver; head, base URL, database and output path are passed through `SWEEP_BASE` / `SWEEP_DB` / `SWEEP_HEAD` / `SWEEP_DATE` / `SWEEP_OUT` |
| `docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/cross-project-sweep.json` | new — its output at `673683c88` |
| `docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/cross-project-sweep-merged-6b0434ec1.json` | new — the same sweep re-run against the merged tree |
| `docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/cross-project-sweep-merged-28892afc0.json` | new — the sweep re-stamped at the PR head over a fresh isolated database copy |

## 7. Remaining limitations

1. **No browser screenshot, and the affected project cannot be opened in a browser on
   this host.** The fix was verified over the live HTTP read route against an isolated
   copy of the preview database, which is the surface that produced the defective values.
   The client validator contract is asserted in a test rather than by a rendered screenshot.
   The attempt is measured in §5.6: the `CUBI-REF-003` read takes 56–70 s against the
   client's 45 s request budget, so the workspace aborts with `NETWORK_TIMEOUT` before any
   bar can render, and browser observation of the one project that does load stayed inside
   no captured artifact. A browser-rendered witness on Preview remains **not done**.
2. **Preview verification used an isolated copy.** `.preview/cubi-preview.sqlite3` was
   copied to a temporary path and the server was pointed at the copy; the user's source
   project was never written to.
3. **`workspace-model.ts` still aborts the whole workspace on a single invalid bar.**
   The probe recorded this as a separate defect (`workspace-aborts-on-a-single-invalid-bar`):
   `withActivities` validates every row up front, so one bad row prevents the table from
   rendering instead of degrading that row. The scheduling fix removes the cause for this
   project, but the client remains all-or-nothing. That is a separate slice and was not
   changed here.
4. **70 activities now publish a different (correct) finish date.** Any downstream
   consumer that cached the previously truncated values will see a change; the new values
   are the ones the project recorded.
5. **The cross-project sweep is re-measured, and it found nothing further.** The
   2026-12-11 574-row probe predates these commits; §5.5 replaces it with a run at
   `673683c88` over every project present in the preview database. Zero inversions, zero
   completed-activity date mismatches, `CUBI-REF-003` still carrying its 3 valid negative
   floats. Two coverage gaps remain inside that result: `rt-fix-test` publishes no Gantt
   bar for any of its 14 rows, and `CUBI-DAM-001` is absent from this database, so neither
   was actually exercised. The workbook round-trip witness has likewise still not been
   refreshed at this head.
6. **Merged-tree gates are done for the affected slice; the full suite is not re-run there.**
   `origin/main` moved twice after the first static probe (`2d8b19345` → `74a3db721` →
   `13dd9d032`), so the merge was measured against current main and executed on this branch as
   `6b0434ec1` with no conflicts — 668 files in, six files changed on both sides. On that tree:
   73 focused tests pass, `tests/scheduling/` is **1687 passed / 32 skipped / 0 failed**, all
   **80** merged Python files compile, the client typechecks, and the §5.5 sweep reproduces zero
   inversions. Still not re-run at this head: the chunked full backend suite, the workbook
   round-trip witness, and any browser witness — and because 25 client sources arrived from main,
   the on-disk web bundle is stale until `npm run build` is repeated. `main` itself is untouched
   and nothing from this branch has been merged into it.
