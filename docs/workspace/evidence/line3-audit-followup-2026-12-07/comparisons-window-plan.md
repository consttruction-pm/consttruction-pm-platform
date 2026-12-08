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
