# Update Progress (PRO-001) — read-only audit, before any code

- Line: `feat/line3-pro002-apply-actuals` successor unit; authority is the pass-2 audit row **PRO-001** in
  `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` (single-author; the row stays
  the owner's to move).
- Method: Help v26 read-only pass, then the CUBI surfaces that already answer part of it. No file outside this
  evidence folder was touched while writing it.
- Status: **audit only**. Implementation has not started, so nothing here is a VERIFIED claim about behaviour.

## 1. What Help v26 actually says (G57535-02, October 9 2026)

Printed page numbers follow the footer rule (`Page N of M`).

| Help location | Citation | What it demands |
| --- | --- | --- |
| Ch.2 shortcut table, printed "Page …" of Ch.2 (`pages.txt` line 2178) | `Alt-T, U → Update Progress` | the command is on the Tools menu with that chord |
| Ch.3 toolbar table (`pages.txt` 3717–3721) | "Update Progress — Opens the Update Progress dialog box. In this dialog box, you can estimate progress for spotlighted or selected activities." | two scopes, named |
| Ch.6 *Progress Spotlight*, printed "Page 13 of 61" (`pages.txt` 15039–15059) | highlights "the activities that fall between the last data date and the new data date"; turning spotlight on "turns off automatic scheduling"; F9 reschedules | the candidate set is a date window, not a stored user state |
| Ch.6 *Update progress for spotlighted activities*, printed "Page 13 of 61" (`pages.txt` 15071–15084) | steps 1–5: Tools > Update Progress → pick a new data date → "update all highlighted activities in the Gantt Chart, or … the activities that have been selected" → recalculate remaining duration by activity duration type or always → Apply | the procedure the window has to walk |
| Ch.6, printed "Page 18 of 61" (`pages.txt` 15325–15339) | "Estimating progress only for those activities that were supposed to take place." … "P6 Professional will apply actual dates to the activities that should have started and finished, update the actual and remaining durations, and update the remaining units according to the new data date." | the arithmetic promise |
| Ch.14 *Update Progress dialog box*, printed "Page 181 of 187" and "Page 182 of 187" (`pages.txt` 37323–37350) | Current Data Date (display), New Data Date (select), "When using progress spotlight update progress for: all of the highlighted … or only selected", "When actuals are applied from timesheets, calculate activity remaining durations: … based on the activity duration type or … always recalculate. If you choose to always recalculate, all activities are treated as Fixed Units and Fixed Units/Time", Apply → ① Actual Start = Planned Start if earlier than the new data date ② Remaining Duration (Early Finish − new Data Date) and Actual Duration (Original Duration − Remaining Duration) ③ Actual Units (Units Percent Complete × At Complete Units) ④ Actual Finish = Planned Finish if Planned Finish is earlier than the new data date — and "changes Current Data date to the New Data Date you specify" | the exact field list and the four formulas |

## 2. What CUBI has today (measured in this worktree, not assumed)

- `src/construction_pm/p6_activity_progress_api.py` — `P6ActivityProgressAPI.update(activity,
  expected_revision=…, auth_context=…)` writes **one** activity through `P6ActivityMasterAPI` and appends one
  immutable `activity_progress_event` (`event_id = {activity_id}@{to_record_revision}`) in the same
  transaction, with `diff_progress_fields` + `evaluate_out_of_sequence`. `history(...)` is per activity id.
- `src/construction_pm/http/project_lifecycle_routes.py` — the write is reached by
  `PATCH /api/projects/{id}/p6/activities/{activity_id}` (line ~3400) and the read by
  `GET …/p6/activities/{activity_id}/progress-history` (line ~3353). No bulk progress route exists.
- `src/construction_pm/p6_activity_operations.py` — the bulk pattern this unit should follow:
  `OPERATIONS = ("copy", "move", "delete")`, `execute(...)` with `_validate_selection`, per-id
  `expected_revisions`, `confirm_dependencies` strict-bool check, `_stable_hash` request hash, and an
  append-only `p6_activity_operation` + `p6_activity_operation_audit` journal with reserve/finalize replay.
- **Data date authority**: `ProjectScheduleSettings` has no data-date field of its own; the live date is
  `settings.schedule_options.data_date`, read through `P6ApplyActualsAPI.current_data_date(scope)`
  (`apply_actuals_api.py:151`) and guarded by `record_revision`. PRO-002 already proved the compare-and-set
  path (`APPLY_ACTUALS_SETTINGS_STALE` 409 / `…_REVISION_INVALID` 400). Update Progress moves the same field,
  so it must go through the same guard, not a second store.
- **Early Finish** (formula ②) is real, not a guess: `activity.early_finish` is a registry field
  (`p6_field_registry.py:111` EarlyFinishDate) and the client already renders server-computed
  `early_start/early_finish/late_start/late_finish` from `AuthoritativeScheduleFacts`
  (`apps/web/src/schedule-cycle.ts:209`, `workspace-model.ts:963`), served by
  `PublishedScheduleFactsProvider` (`backend_p0/authoritative_schedule_facts.py`, injected at
  `http/production_composition.py:660`).
- **Recalculate modes already exist**: `apply_actuals.py:74–98` defines `RECALCULATE_BY_DURATION_TYPE` /
  `RECALCULATE_ALWAYS` plus `DURATION_DRIVEN_TYPES` / `UNITS_DRIVEN_TYPES` for the *same* Help sentence. The
  Update Progress window must import that vocabulary, not define a second one.
- **Selection already exists client-side**: `WorkspaceState.selectedActivityIds` +
  `selectActivityRange`/`toggleActivitySelection` (matrix row ACT-020, WIRED_READ).
- **Period cost/unit actuals already exist**: `p6-activity-period-actual-api.v1`
  (`p6_activity_period_actual_api.py`, `kind: p6_activity_period_actual`, carries `actual_units` and
  `actual_cost`) mounted at `/p6/activity-period-actuals`, with `apps/web/src/workspace-period-actuals.ts`.
  The matrix note's "no period cost/unit actuals" gap is therefore already closed elsewhere; this unit does
  not re-implement it.

## 3. The remaining gap, stated once

`Tools > Update Progress` is a menu row (`workspace-desktop-shell.ts:1292 … window: "progress"`) that only
activates the per-activity Progress window; `ProgressPageOptions` takes `initialActivityId`
(`workspace-progress.ts:80-86`). There is **no dialog that implements the six Help controls** (two data dates,
the two scopes, the recalculate switch, Apply's four formulas) and **no route that updates more than one
activity in one guarded, journaled, auditable operation**.

## 4. Plan for the unit (nothing built yet)

1. Contract `p6-update-progress.v1`, routes under `/api/projects/<id>/p6/update-progress`, mirroring the
   Apply Actuals family's shape: `GET ""` (dialog row: current data date, settings revision, both scope
   counts), `POST /plan` (per-activity promised values + refusals + content hash), `POST /run` (apply),
   `GET /runs`, `GET /runs/<run_id>`, `GET /catalogue` (the two Help switches and the duration-type names).
2. Scope resolution server-side: `all_highlighted` = the activities whose planned/early dates fall inside
   `previous data date → new data date` (Help's spotlight window), `selected` = the ids the client sends,
   validated by `_validate_selection` with a per-id `expected_revisions` map.
3. The four formulas computed in one pure module (like `apply_actuals.py`), each result carrying the formula
   name it used, so a witness can point at which bullet produced which value.
4. Writes go through `P6ActivityProgressAPI.update(...)` per activity — so every bulk change still appends one
   progress event per activity — inside one transaction, then the data date moves under the
   `record_revision` compare-and-set; the run is journaled append-only with `content_sha256`.
5. Client: a real dialog on the `tools.update-progress` command, the four controls, the candidate table, en +
   fa, migrated onto `.cp-modal-register`, and the workspace re-read after Apply (rows change).
6. Witnesses, same three layers as PRO-002: in-process live witness, web-client parse witness fed the identical
   bodies, and an HTTP socket witness against the preview server; plus one browser pass.
7. `docs/workspace/architecture/workspace-dialog-inventory.md` still lists both dialogs as **Missing** (lines
   58–59: "Apply Actuals | Data date, project scope | Missing", "Update Progress | Scope, percent/actual entry |
   Missing"). The Apply Actuals row is already false on this branch's code and gets corrected once PRO-002 is on
   `main`; the Update Progress row is corrected by this unit. The acceptance matrix itself stays untouched.

## 5. Open questions to record rather than invent

- Help writes "Actual Start to **Project** Planned Start" while the operation is per activity. The only
  per-activity reading is the activity's own planned start; the implementation will say so explicitly in the
  register and keep the Help sentence quoted verbatim, instead of pretending the text decides it.
- "At Complete Units" (formula ③) is not a field name in the registry: `p6_field_registry.py` has **no**
  `at_complete` column at all, and PRO-002's arithmetic works from `planned_units`. Help does define the term
  (Activity Details, Units tab, `pages.txt` 42276-42279): "At Complete Units(or Cost) = Actual Units(or Cost) +
  Remaining Units(or Cost)". So the formula is implementable only as a derivation from the row read *before* the
  update, and the plan must name the source of each operand instead of storing a new column.
- CUBI has no Progress Spotlight curtain (matrix ACT-008 area), so "all highlighted" can only mean the
  server-computed window. Documented as an interpretation, not as parity.
- Help also says spotlighting "turns off automatic scheduling"; CUBI's schedule is not in that mode, so this
  unit does not emulate it, and the register records it as an unimplemented Help side-effect.
