# CUBI-003 — read-only findings on line 2's scenario engine, before the Comparisons window

Date: 2026-12-08. Line 3, branch `feat/line3-help-parity-2026-12-07`. **Nothing here was written by
this line**: no file under `Documents/GitHub/cubi-v26-queue-2` and no file of line 2's branch was
opened for edit, and the engine is not vendored into this branch. The rule for CUBI-003 is that
`scenario_diff.py` is the reference and is never rewritten, and that any signature change is reported
read-only first. This document is that report.

## Where the engine actually lives

`src/construction_pm/scenario_diff.py` reached `main` through PR **#2287** (`9c947991a`, "Line 2:
scenario service — reflections, difference runs, merge with CAS"), which this branch now carries:
`origin/main` @ `57eaa9802` was merged in as `6b8fd5db6`, so the Comparisons stage does **not** have to
wait for a vendored copy. What the merge brought into line 3's tree:

| Path | Role |
| --- | --- |
| `src/construction_pm/scenario_diff.py` | 1371 lines; `DIFF_SERVICE_VERSION = "scenario-diff.v1"`, `ScenarioDifferenceService`, `FieldDifference`, `EntityDifference` |
| `src/construction_pm/scenario_api.py` | scenario service |
| `src/construction_pm/scenario_merge.py`, `scenario_repository.py` | merge with CAS, run store |
| `src/construction_pm/http/scenario_routes.py` | 348 lines; the transport under `/api/projects/{reflection}/scenario…` — the difference grid, the apply, and the log of a previous merge |
| `tests/test_scenario_diff.py`, `test_scenario_http_routes.py`, `test_scenario_service.py`, `test_scenario_merge*.py`, `tests/test_scenario_postgres_runs.py` | its own suites |

The transport is a middleware in front of the lifecycle app rather than an edit to the shared route
table, resolves the session from the same `cp_session` cookie, and holds no authorization logic of its
own: every refusal reaches an HTTP caller with the code the library raised (DEC-010). That is the
surface the Comparisons window must consume — line 3 adds a window, not a second comparison endpoint.


## Drift since the reference SHA `cd3afbbd4`

`scenario_diff.py` changed by 4 lines between `cd3afbbd4` and `9e0f36ca5`, and the change is internal:

```diff
-from .scenario_api import ScenarioError
+from .scenario_api import ScenarioError, session_of
…
-        actor = self._lifecycle.session(session_id, now=moment).user_id
+        actor = session_of(self._lifecycle, session_id, now=moment).user_id
```

`scenario_api.py` gained two module-level helpers in the same period (`session_of(lifecycle,
session_id, *, now)` and `actor_of(created)`), and `http/scenario_routes.py` is new since that base.
What did **not** change: `DIFF_SERVICE_VERSION` stays `scenario-diff.v1`; the status vocabulary
(`added`, `updated`, `not_in_reflection`, `duplicate_record`), the difference classes (`changed`,
`moved`, `renamed`, `added`, `removed`, `ambiguous`), `COMPARED_DOMAINS` (`project`, `wbs`,
`wbs_milestones`, `activities`, `relationships`) and the group-by modes (`activity`, `subject_area`)
are identical, as are the sizes of the result dataclasses' section of the file (1371 lines at both
refs). The engine's public surface is unchanged; only how it resolves the acting session moved.

Blob identity for the record: `cd3afbbd4:src/construction_pm/scenario_diff.py` = `e03f9bd23…`, the
version now in this branch = `9a464bead…`. Line 3 builds against the latter, and any further move of
that blob is line 2's to report, not line 3's to patch.

## What line 3 will therefore do, and not do

- Reuse `ScenarioDifferenceService` as-is and consume line 2's `/api/…` route namespace for the
  window's data, instead of inventing a line-3 comparison endpoint.
- Add only the Comparisons window and its API/UI wiring, matching the UI pattern already in
  `apps/web/src` (`/api/projects/<id>/p6/…` fetches such as `calendar-holidays.ts:54`).
- Re-check the `scenario-diff.v1` contract on the merged `main` before writing any UI, and report —
  not fix — if line 2 moved a vocabulary value.
- Note for the owner: **no client in `apps/web/src` calls the register namespaces line 3 built.**
  `grep -rn "p6/tracking-layouts\|p6/global-changes\|p6/leveling-log"` over that directory returns
  nothing; the tracking pane fetches only the wired read route
  (`apps/web/src/workspace-tracking.ts:303` → `/api/projects/<id>/tracking/read`), and the string
  `tracking-layout` there is a CSS class (`workspace-tracking.ts:788`), not an endpoint. So TRK-002 and
  SCH-005 are server-side only, and the visible-window half of both rows is still open work that the
  API evidence does not cover.

## Correction after the window shipped (same day)

The second bullet above was written before the wire was read, and it is wrong in one respect: **line 2
has no difference route to consume.** `ScenarioHttpMiddleware` is mounted with `scenarios=` and
`merge=` only (`preview/runtime.py:2595-2650`), so `scenario_differences` is built and never passed to
the transport; the only routes are `GET …/scenario`, `POST …/scenario/merge/preview`, `POST
…/scenario/merge`, `GET …/scenario/merge/history`. The difference set was reachable solely as a side
effect of a merge preview. Line 3 therefore added a read family of its own
(`/api/projects/<id>/p6/comparisons…`) that *calls* `ScenarioDifferenceService` — no rule re-implemented,
no line-2 file touched — rather than inventing a competing comparator. `comparisons-window-plan.md`
carries the delivered shape and the witnessed wire facts.

Two operational findings for the round-up, both observed on the served socket and neither patched here:

- **No HTTP feeder for `p6_current_activity_value`.** `POST …/p6/baselines/update-current` needs
  persisted current-side rows and answers 409 `BASELINE_UPDATE_CURRENT_EMPTY` without them, and no
  route in the preview writes that table. The witness seeds it through the product's own
  `PreviewRepositories.create(connection).current_activity_service`, which is a server-side path, not
  something an operator in the UI can do.
- **A captured baseline protects its activity rows against a confirmed delete**: 409
  `P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES` with `{"blocking_baseline": 1}`. Correct behaviour, but it
  means a comparison workflow that recycles a baseline id has to expect the delete to fail.
