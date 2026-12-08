# CUBI-003 — Comparisons window: the plan this line will build to

Date: 2026-12-08. Line 3, branch `feat/line3-help-parity-2026-12-07` at `6b8fd5db6` (which merges
`origin/main` @ `57eaa9802`, so line 2's scenario engine is in this tree). Written before the code, so
the scope is reviewable: **the window and its API/UI wiring only — the engine is not rewritten.**

## The row being closed

`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` line 107:

> CUBI-003 | Project compare/difference | CUBI product requirements | Comparisons window | Immutable
> runs, field variance, WBS grouping and source revision | NOT_AUDITED |

Every clause of that acceptance cell already exists on the server side, produced by line 2's engine:

| Acceptance clause | Engine fact (read-only, unchanged) |
| --- | --- |
| Immutable runs | `SQLiteScenarioRepository` + `RUN_DIFFERENCE`; `ScenarioDifferenceService.compare(..., persist=True)` |
| Field variance | `FieldDifference` (`as_dict()`, `label()`) inside `EntityDifference` |
| WBS grouping | `DifferenceResult.grouped(group_by)` bands by activity id, WBS code, or subject area |
| Source revision | `compare()` re-reads the source "at its current revision instead of trusting the stored link" (CMP-01 §213), and denies a cross-tenant link (CMP-01 §211) |

## Help basis, and the honest split between Engineering and Enterprise

Owner's scope rule for this stage: **Engineering per Help v26 is built; Enterprise roles are announced
in the round-up only, not implemented.** That matches what the corpus actually contains:

- **Engineering (G57535-02, the window this line builds).** Ch.16 *Activities Window*,
  `docs/reference/help/engineering-v26/pages.txt` page index **738** (printed "Page 2 of 79"):
  "Compare projects against each other or against their baselines in an additional activities column".
  That is the only comparison command in the Engineering guide, and it is a *view* of differences
  inside the activities workspace — which is what the CUBI Comparisons window is.
- **Enterprise / EPPM side (announced only).** The rich comparison *report* configuration lives in the
  Visualizer Help v26: Ch.4 "Schedule Comparison Options" (p.36), Ch.6 *Layout Options* "Projects tab
  of the Layout Options page (Schedule Comparison Only) … select projects to compare" (p.74), and the
  data-type checklist (pp.75-77: WBS, project information, budgets, scheduling options, activity codes,
  costs, durations, general information, notebook topics, relationships, steps, UDFs, constraints,
  dates, expenses, percent completes, resource assignments, units). CUBI-003 does **not** claim that
  surface; this line records it as the Enterprise-side shape for the round-up and builds nothing there.

## What is missing, precisely

Line 2 mounted `ScenarioHttpMiddleware` (in `src/construction_pm/preview/runtime.py:2595-2650`) with
`scenarios=` and `merge=` only — `scenario_differences` is built but **never passed to the transport**.
Its routes are therefore `GET /api/projects/<r>/scenario`, `POST …/scenario/merge/preview`,
`POST …/scenario/merge`, `GET …/scenario/merge/history`: the difference set is reachable only as a
side effect of a merge preview. A Comparisons window that shows the difference run without pretending
to merge it has no endpoint.

The fix is additive and touches no line-2 file: line 3 constructs the same
`ScenarioDifferenceService` (same `SQLiteScenarioRepository`, same lifecycle API, same audit recorder)
behind a new read family, exactly the way the leveling-log and tracking-layout registers were mounted.

## The package this line will deliver

1. `src/construction_pm/comparisons_api.py` — a thin service that calls
   `ScenarioDifferenceService.compare(session_id, project_id, group_by=…, persist=…)` and
   `latest_difference(...)`. No re-implementation of any diff rule; the only logic is shape and scope.
2. `src/construction_pm/http/comparisons_routes.py` —
   `GET  /api/projects/<id>/p6/comparisons` (the difference run: sides, summary, grouped bands)
   `GET  /api/projects/<id>/p6/comparisons/latest` (the stored run, no recompute)
   `?group_by=activity|subject_area` validated against the engine's own constants;
   reads need the ordinary project read; writes are refused (`COMPARISONS_READ_ONLY`), because a
   difference run is produced by comparing, and applying is line 2's merge route — not this window's.
3. Additive mount in `http/production_composition.py` + the `/p6/comparisons` query-string rule in
   `http/wsgi.py` — the same two-line pattern used by the other two registers.
4. `apps/web/src/workspace-comparisons.ts` + tests: a Comparisons window on the existing
   `WorkspaceMenuKey`/`workspace-windows.ts` registry, rendering `source` vs `reflection`, the summary
   counts, and the grouped difference grid with per-field variance. En/fa labels. The window links to
   line 2's merge dialog instead of duplicating it.
5. Tests: API (unit + wire through the composed WSGI app), an end-to-end witness that creates a real
   reflection, changes it, and reads the comparison back; web unit tests plus `npm run typecheck`.

## Boundaries

- `scenario_diff.py`, `scenario_merge.py`, `scenario_api.py`, `scenario_repository.py` and
  `http/scenario_routes.py` stay byte-identical; if any of them moves, that is reported, not patched.
- `apps/client-sync`, `apps/desktop`, `apps/mobile` and any Enterprise role work are out of scope.
- The matrix row stays NOT_AUDITED until the window is observed in official Preview with image evidence.

## Delivered, and what the wire actually says

Built on this branch (2026-12-08): `comparisons_api.py` (451 lines), `http/comparisons_routes.py`
(492), the additive mount (+78/-1 in `http/production_composition.py`, +3 in `http/wsgi.py`),
`tests/test_comparisons_api.py` + `tests/test_comparisons_routes.py` (1571, 75 tests),
`tests/test_comparisons_production_composition.py` (998, 25 tests),
`apps/web/src/workspace-comparisons.ts` (1107) + its tests (544, 8 tests), and +15/-4 of wiring in
`main.ts` / `workspace-view.ts` / `workspace-view.test.ts`.

Owner's rule for this package was that showing a page is not enough: the real connection behind
`/p6/comparisons` has to be measured against `ScenarioDifferenceService` behaviour and operational
data, with a witness of the difference between two projects/baselines and of the endpoint answers.
That witness is `comparisons-live-witness.py`, which boots the preview exactly as
`python -m construction_pm.preview.server` does, serves it through `PreviewThreadingWSGIServer` on
a loopback port, and reads every line below off that socket (`comparisons-live-witness.txt`).

Wire facts that the plan could not know in advance, each one observed rather than assumed:

- **`group_by` is `subject_area`.** The hyphen spelling is a 400, and the two groupings are not
  symmetric: an activity band carries `band_label` and `merge_selectable`, a Subject Area band
  has only `band`, `group_by`, `merge_selectable: false` — so the client renders the band key as
  its label and drops the Merge column instead of inventing either.
- **Three value forms for one cell.** The route serializes with `json.dumps(..., default=str)`, so
  `GET …/p6/comparisons` answers `before: "33"`, while `GET …/run/<id>` answers the stored payload,
  where the same cell is `before: {"type": "decimal", "value": "33"}`. The display columns come from
  the server's own `value_before_merging` / `value_after_merging`; the typed pair is kept so
  Decimal precision survives.
- **The capture instant is part of the run identity.** `run_id` is `diff-<tenant>-<project>-<digest[:16]>`
  over a payload that includes `provenance.captured_at`. A view and a record agree byte for byte
  only when the record happens at the same tick, so the honest cross-check pins a second engine to
  the instant the window itself reported: identity match `True`, grid match `True`; the same engine
  one microsecond later matches the grid but not the identity. A run id therefore cannot be reused
  as a cache key for "the current difference".
- **Reads are silent, banks are audited.** `GET` view/run/history add nothing to `cubi_audit_event`
  (13 → 13 rows observed); `scenario.difference.compute` appears only where a run is persisted —
  the window's `POST` and line 2's merge preview, which passes `persist=True` itself
  (`scenario_merge.py:389`).
- **`HEAD` is answered 405 with no body** by the family, not served as a page.
- **Apply is refused here by design**: `apply` answers `COMPARISONS_APPLY_ELSEWHERE`, and
  `PUT`/`PATCH`/`DELETE` on a banked run answer `COMPARISONS_IMMUTABLE` (409). No second, weaker
  merge path was added, and no read route fabricates a privilege — a session without membership is
  denied (403) rather than granted a viewer role it does not hold.
- **Operational constraints the compared pair exposed** (recorded because they bound what a
  witness may claim): a captured baseline protects its activity rows even against a confirmed
  `DELETE` (409 `P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES {"blocking_baseline": 1}`); `baselines/capture`
  refuses to invent a currency (400 `BASELINE_CAPTURE_CURRENCY_REQUIRED`); the compare endpoint
  rejects a client-supplied current side (400 `BASELINE_UPDATE_CURRENT_BODY_FORBIDDEN`) and needs
  persisted `p6_current_activity_value` rows (409 `BASELINE_UPDATE_CURRENT_EMPTY`) — and the preview
  has **no HTTP feeder** for that table, so the witness seeds it through the product's own
  `PreviewRepositories.create(connection).current_activity_service`. That gap is a finding for the
  round-up, not something this line patched.
- **Baseline half of Help p.2** is served by `POST /api/projects/<p>/p6/baselines/<id>/compare`:
  the witnessed changed row reports `finish_variance_days: 2`, `budget_variance: "125.50"`,
  `start_variance_days: 0`.

The window is mounted from the Projects register's what-if row ("Compare with Source" →
`mountWorkspaceComparisonsDialog`), which is the shape line 2 shipped for Reflections. It was **not**
added as a 22nd `WorkspaceMenuKey`: that change reaches the navigation snapshot tests, the surface
matrix, toolbar rails, command help, assistant guide, icons and module routes at once, and doing it
properly is its own package rather than a side effect of this one. The window's data path is real
either way: every grid line, band flag and run identity it renders comes from the served endpoints.

Gates (local, per the owner's policy — `comparisons-gates.txt`, `comparisons-web-witness.txt`):
25 passed composition, 75 passed Comparisons API/route tests, 215 passed with line 2's scenario
suites, 373 passed in the composition/lifecycle regression batch, 8 passed web tests with 138 in
the register batch and 72 in the adjacent suites, `tsc --noEmit` clean. CUBI-003 holds:
`git diff origin/main` over `scenario_diff.py`, `scenario_merge.py`, `scenario_api.py`,
`scenario_repository.py`, `http/scenario_routes.py` — and line 2's `scenario-api.ts` /
`scenario-merge-dialog.ts` — is empty. The matrix row stays NOT_AUDITED until Preview observation
with image evidence lands.

## Shipped

Committed on this branch as `44a05c79d` (code: 12 files, +5279/-6) and `85cc81a8b` (this evidence: 6
files, +1145), pushed, opened as PR **#2296** and squash-merged into `main` as **`90033e9bc`**
(`e2fdb32d3..90033e9bc`, 18 files, +6424/-6) on the local-green policy. The merge proves the
byte-identity claim from the other side: `git diff e2fdb32d3 origin/main` over the five engine files
and line 2's two web files is empty, so nothing on this line's path changed the comparator — it only
gained a reader.
