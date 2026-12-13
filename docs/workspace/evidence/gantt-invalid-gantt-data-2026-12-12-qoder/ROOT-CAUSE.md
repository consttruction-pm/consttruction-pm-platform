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

## 6. Files changed

| file | change |
| --- | --- |
| `src/construction_pm/scheduling/forward_pass.py` | both completed branches (task and level-of-effort) preserve recorded actual dates |
| `tests/scheduling/test_completed_activity_actual_dates.py` | new — 47 regression tests |
| `docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/before-after.json` | new — per-activity before/after evidence |
| `docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/ROOT-CAUSE.md` | new — this document |
| `docs/engineering/ENGINEERING_IMPORT_FIDELITY_MATRIX.md` | resolution status for the observed Gantt defect |
| `docs/engineering/CORE_COMPLETION_EXECUTION_LEDGER.md` | Stage 12 — the full-suite gate measurement |

## 7. Remaining limitations

1. **No browser screenshot.** The fix was verified over the live HTTP read route against
   an isolated copy of the preview database, which is the surface that produced the
   defective values. The client validator contract is asserted in a test rather than by
   a rendered screenshot. A browser-rendered witness on Preview remains **not done**.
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
5. **The cross-project sweep was not re-measured on the fixed tree.** The 574-row
   seven-project probe dates from 2026-12-11 and was run before these commits; it found
   inversions only in `CUBI-REF-003`. Re-measuring all seven projects against this head
   remains **unverified**, and the workbook round-trip witness has likewise not been
   refreshed at this head.
6. **Merged-tree gates are pending.** `origin/main` `2d8b19345` merges cleanly by
   `git merge-tree` and the combined `forward_pass.py` blob keeps both fixes and main's
   `_suspend_split_remaining_span` in disjoint branches, with all three overlapping
   Python files passing `py_compile`. That is a static probe, not a gate: the suite and
   the witness still have to be re-run on the actual combined tree. Nothing has been
   merged, and the branch is not yet pushed.
