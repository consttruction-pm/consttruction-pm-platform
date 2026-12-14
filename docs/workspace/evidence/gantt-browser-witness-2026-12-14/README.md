# Browser-rendered Gantt witness — completed-activity actual dates (#2442)

Date: 2026-12-14. Probe: `apps/web/e2e/gantt-completed-actual-dates.mjs`.
Target: `CUBI-REF-003`, revision 1, tenant `cubi-preview-tenant` — the project that reported
`INVALID_GANTT_DATA`.

This closes the item previously recorded as BLOCKED ("56–70 s against a 45 s client timeout").
The route was made faster; no timeout, budget, or assertion was loosened to obtain a pass.

## Data isolation

The server ran against an isolated sqlite copy, never the source database:
`sqlite3.backup()` of `.preview/cubi-preview.sqlite3` into
`%LOCALAPPDATA%/Temp/gantt-witness-2026-12-13/iso_gw.sqlite3`, served by
`python -m construction_pm.preview --database <copy> --port 4481`. The expected values came
from `activity_master` in that copy via sqlite directly, not from the API, so the comparison is
against the recorded data rather than against the product's own output. Ports 4216, 4226 and
4299 belong to other lines and were not touched.

## Root cause of the blocked witness

`py-spy` on the live read process (after logging in, because an unauthenticated read answers
401 in 0.18 s and profiles nothing) put the time in:

`evaluate_schedule_snapshot` → `schedule()` → `_multiple_float_paths` / `_max_holding_delay` →
`WorkingTimeResolver.next_working_day` / `add_working_duration` / `working_days_between` →
`ExceptionAwareWorkingCalendar.effective_rule` → a fresh `CalendarExceptionResolver` per date
probe, whose `resolve()` rebuilds both by-date maps from every exception on every call.

An exception overlay deliberately has no working-day index, so the resolver steps day by day and
re-derived the same date rules repeatedly. Fix: memoize the effective rule per date in both
overlays (`_rule_cache`, plus `_intervals_cache` for the time overlay). Layers are frozen tuples
and the cached rule/interval values are immutable, so a memoized answer cannot go stale.

`API_REQUEST_TIMEOUT_MS` (45 s, `apps/web/src/client.ts:3`) was left unchanged.

## Measured effect (same host, same database copy, same project)

| Tree | control-room read (3 warm reads) | click-to-rows render |
| --- | --- | --- |
| before the memoization | 43.35 / 45.72 / 47.20 / 50.32 s | never completed inside the harness |
| after, at `36ccd4d7b` | 7.07 / 7.71 / 8.28 s | 19.2 s |
| after, on the combined tree `063b2fe26` + this change | 10.28 / 9.53 / 9.67 s | 23.1 s |

## Results on the combined head (`gantt-completed-actual-dates-final.json`)

- 01 PASS — no `.cp-shell-error`, no `INVALID_GANTT_DATA` in page exceptions or console; 180 grid
  rows, 180 Gantt rows, Gantt pane visible, 180 primary bars.
- 02 PASS — the browser's own authenticated read publishes the recorded actuals for 139/139
  completed activities; 0 inverted intervals; payload 353 307 bytes in 18.4 s from inside the page.
- 03 PASS — every completed activity has a primary Gantt bar (`missing_bars = 0`).
- 04 PASS — `CUBI-REF-003-ACT-0056` and `CUBI-REF-003-ACT-0140` show `2025-10-19 / 2025-10-19` and
  `2026-11-15 / 2026-11-15` in the details Status panel, each with a rendered bar. Both are
  milestones at 100 %, which is why the bars are zero-width.
- 05 PASS — `gantt-CUBI-REF-003-full.png` captured from the rendered page.

The page rendered in its default `fa` locale; no locale pin was applied, and every assertion is on
ISO date values or DOM attributes, which the details pane renders identically in `fa` and `en`.

## Non-vacuity control (`gantt-completed-actual-dates-control-final.json`)

The identical probe against the identical server, with two recorded actuals deliberately shifted in
the expectation file (ACT-0056 finish +3 d, ACT-0140 finish −5 d), must fail and does:
scenario 01 passes, scenario 02 fails naming exactly the two perturbed ids and nothing else.
The comparator is therefore live, not tautological.

## Superseded files kept in this directory

- `gantt-completed-actual-dates-witness.json` — first run at `36ccd4d7b`; scenario 04 failed
  because the probe looked for `data-activity-detail-tab`, a name the live DOM does not use. That
  was a probe defect, corrected before any pass was claimed.
- `gantt-completed-actual-dates-witness2.json` / `…-control2.json` / `…-2.json` for the same tree:
  5/5 pass and the control failure, before the branch was rebased onto current main.
- `gantt-completed-actual-dates-control2.json` — control on the same pre-rebase tree.

## Open observation, not caused by this change

Every full witness run records 3–6 page exceptions of the form
`TypeError: Cannot read properties of null (reading 'calendars')` from `mountSettingsPanel`
(`apps/web/src/schedule-cycle.ts:1112`). The served bundle line dereferences
`calendarsResult.data` after checking `calendarsResult.ok`, and `apps/web/src/client.ts:220-224`
returns `{ ok: true, data: null }` for any 2xx response whose body does not parse, so a null
payload there is a client-side robustness gap independent of scheduling. The preview server logged
`200 873` with valid JSON for all 50 calendar-catalog requests during these runs, and an isolated
instrumented load of the same route showed 0 exceptions with every body parsing to an object, so
the trigger is tied to the repeated re-renders the witness performs, not to the calendar data.
The change in this PR is server-side only and ships the same bundle before and after; this is
recorded as a separate finding for a dedicated unit rather than fixed here.
