# Apply Actuals register — what is now real, and what is still a claim

- Line: `feat/line3-pro002-apply-actuals` in `cubi-line3-pro002`, PR #2330
- Code commits: `fd770ba60` (window and client contract) + `c949b6d4e` (witnesses, transcripts, CSS migration)
  + `4a75e6cad` (the plan compare-and-set guard and the plan-totals label, with their pins)
- Combined tree gates: `41ffda19b` (branch + `origin/main` at `b16400972`), then `be038583f` (branch +
  `origin/main` at `3260d2bf9`), then `80a9ccf4c` (branch + `origin/main` at `2d42e8728`), then `1f73c44a2`
  (branch + `origin/main` at `62b219836`, the tree proposed for merge); the earliest pass sits on `8c3c84d58`
  (`origin/main` `ccc4eb078`)
- Merged: squash-merge of PR #2330 as `5ddc866c4`, `2026-12-09T14:06:14Z`. The green that carried it is the
  round-5 run on `d2804ec1b`; `main`'s sixth advance (`8dba61e25`) is recorded below as ungated by this unit
  and covered by the next unit's baseline, not claimed here
- Generated on 2026-12-09 on a 2-core / 4-thread host, suites run one at a time
- Owner policy applied: the CI gates (lint/type-check/tests/witnesses) ran in this environment; GitHub carries the commit and the PR; merge follows local green
- Scope: **Engineering module only**. Enterprise roles are declared, not implemented.
- Matrix: untouched. `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` is single-author; row PRO-002 is the owner's to move.

## Where it landed

Server (`src/construction_pm`):

| File | Lines | What it is |
|---|---|---|
| `apply_actuals.py` | 1 068 | the engine: request validation, the period walk, the per-activity branch, the receipt and its `content_sha256` |
| `apply_actuals_api.py` | 607 | `ApplyActualsService` — the row, the catalogue, plan, run, the register read-back |
| `apply_actuals_persistence.py` | 533 | `apply_actuals_runs` + `apply_actuals_periods`, append-only; the CAS guard is the **existing** `ProjectScheduleSettings.record_revision` (`read_settings`), so the data date has one owner, not two |
| `http/apply_actuals_routes.py` | 605 | the six routes under `/api/projects/<id>/p6/apply-actuals`, session, role, privilege and Admin-box gates |
| `http/production_composition.py` | +96 | the mount, in the way the deployment mounts it |
| `http/wsgi.py` | +3 | the namespace handed to the composed WSGI app |
| `privilege_gates.py` | +14 | `project.apply_actuals` → Admin Guide chunk 489, and gate rule `apply-actuals` on `POST\|PUT\|PATCH\|DELETE /api/projects/<id>/p6/apply-actuals[/…]` |
| `preview/runtime.py`, `deployment/production_runtime.py` | +8, +7 | the same namespace in preview and in the production runtime |

Client (`apps/web/src`):

| File | Lines | What it is |
|---|---|---|
| `apply-actuals-api.ts` | 952 | the request/response contract: envelope kinds, plan, run, register, the refusal codes |
| `workspace-apply-actuals.ts` | 835 | the dialog: the row it opens on, the period arrows, the two switches, the plan table, the register tab |
| `main.ts` | +21 | `case "tools.apply-actuals"` → `mountWorkspaceApplyActualsDialog`, handed the Admin box rather than a guess |
| `workspace-desktop-shell.ts` | +13 | the Tools ▸ Apply Actuals… item and its `Alt+T, A` mnemonic |
| `workspace-toolbar-registry.ts` | +7 | the toolbar row, placed where a data date exists |
| `workspace-command-icons.ts`, `workspace-command-help.ts` | +1, +5 | the icon, and the Help citation the shortcuts dialog shows |
| `styles.css` + `public/styles.css` | +73 each | the `.cp-modal-register` scope (owner decision ب) |
| `apply-actuals-api.test.ts` / `workspace-apply-actuals.test.ts` / `workspace-modal-register-css.test.ts` | 448 / 655 / 120 | 16 + 13 + the CSS guard tests, `node:test` only, no jsdom |

## The audit gap this closes

The matrix row, verbatim:

> `| PRO-002 | Apply actuals and store period performance | Help: Apply Actuals / Store Period Performance | Progress and period tools | Unit/cost/date reconciliation and immutable period records | WIRED_WRITE (stored period performance); MISSING (Apply Actuals) |`

The MISSING half is the subject of this package: nothing in `src/construction_pm` read the data date, walked the periods between two dates, or rewrote remaining duration; no route, no service, no dialog. The second half — Store Period Performance — was already wired and is deliberately **not** re-opened here; its suites (`tests/test_p6_financial_period*`, `tests/test_activity_period_actual*`) are in the regression list below and still pass unchanged.

Help basis, all of it read out of the committed v26 text (`docs/reference/help/engineering-v26/pages.txt`), not from memory:

| Claim in the implementation | Committed Help text | Printed page |
|---|---|---|
| the dialog updates *all activities and resource assignments for the periods between the current data date and the new data date* | G57535-02 Ch.6, steps 1–5 | "Page 16 of 61" |
| one switch: remaining duration recomputed for Fixed Units / Fixed Units/Time only, or for every activity | G57535-02 Ch.6 | "Page 17 of 61" |
| each project keeps its own data date; the dialog can move it | G57535-02 Ch.11 dialog notes | "Page 7 of 18" |
| the fields are the Ch.14 "Apply Actuals dialog box" | G57535-02 Ch.14 | "Page 12 of 187" |
| for Apply Actuals *jobs* the remaining duration follows the dialog setting | G57535-02 Ch.11 job services | "Page 14 of 31" |
| the option that authorises the write is Admin ▸ Project ▸ "Apply Actuals option" | G57530-01 chunk 489 | "Page 35 of 49" |

## What was added

**The engine** (`apply_actuals.py`) computes, for one project, the closed periods between the current data date and the new data date, then for every activity in each period:

- actual start / finish where the period forces them,
- remaining duration under one of three named formulas — `FORMULA_UNITS_OVER_RATE`, `FORMULA_RATIO_OF_DURATION`, `FORMULA_DURATION_ELAPSED` — chosen by the activity's duration type and by the `by_duration_type` / `always` switch, exactly the branch the catalogue advertises (`units_driven`, `duration_driven`, `always_recalculate`),
- the progress basis it read (`BASIS_ASSIGNMENT_UNITS`, `BASIS_PERCENT_COMPLETE`, `BASIS_ELAPSED_WORKING_DAYS`, `BASIS_NO_PROGRESS`), and
- the per-period `writes: False` promise on a plan that the run must reproduce byte-for-byte.

**The register** (`apply_actuals_persistence.py`) stores one row per applied period set in `apply_actuals_runs`, with the `content_sha256` of the digest input it keeps, and **no UPDATE and no DELETE statement exists for that table**. A correction is a new run; the same period never applies twice. The row also carries `expected_settings_revision`, which is what makes a second window on the same project lose rather than double-apply.

**The dialog** (`workspace-apply-actuals.ts`) does not invent a single date. The period candidates come from the server row (`period_candidates`), the two switches come from the catalogue, and the plan table shows the formula and the before/after per activity, so what the user approves is the arithmetic the engine already promised.

## The endpoints

| Method and path | Envelope `kind` | Notes |
|---|---|---|
| `GET /api/projects/<id>/p6/apply-actuals?project_name=…` | `p6_apply_actuals_row` | `current_data_date`, `settings_present`, `settings_revision`, `period_candidates`, `last_run` |
| `GET …/apply-actuals/catalogue` | `p6_apply_actuals_catalogue` | the two switches, the duration-type branches, the four progress bases, the six Help citations, the seven declared limitations |
| `POST …/apply-actuals/plan` | `p6_apply_actuals_plan` | the identical arithmetic, `writes: false`, per-activity promise; honours `expected_settings_revision` |
| `POST …/apply-actuals/run` | `p6_apply_actuals_run` | the same body; needs the role, the privilege and the Admin box |
| `GET …/apply-actuals/runs?limit=…` | `p6_apply_actuals_run_list` | the register page |
| `GET …/apply-actuals/runs/<run_id>` | `p6_apply_actuals_run` | one banked receipt, hash included |

Refusals keep their contract codes across HTTP: `APPLY_ACTUALS_DATE_REQUIRED`, `APPLY_ACTUALS_MODE_INVALID`,
`APPLY_ACTUALS_DATA_DATE_MODE_INVALID`, `APPLY_ACTUALS_NEW_DATA_DATE_REQUIRED`,
`APPLY_ACTUALS_NEW_DATA_DATE_INVALID`, `APPLY_ACTUALS_DATA_DATE_NOT_FORWARD`,
`APPLY_ACTUALS_WINDOW_EMPTY`, `APPLY_ACTUALS_RUN_ID_INVALID`, `APPLY_ACTUALS_LIMIT_INVALID`,
`APPLY_ACTUALS_RUN_NOT_FOUND`, `APPLY_ACTUALS_WRITE_NOT_AUTHORIZED`,
`APPLY_ACTUALS_SETTINGS_REVISION_INVALID`, `APPLY_ACTUALS_SETTINGS_STALE`, plus `SESSION_REQUIRED` with no
cookie and `METHOD_NOT_ALLOWED` on a verb the tail does not serve, and `apply_actuals.denied` and
`privilege.denied` audit actions on the two refusal paths. Every one of these was answered by the mounted
router over a socket, not by a unit (`apply-actuals-socket-witness.txt`). `APPLY_ACTUALS_ACTOR_REQUIRED` is
the service's own guard for a write that arrives without an actor; the router maps it, and the composition
suite pins it — it was not exercised over HTTP, so it is named separately.

The audit rule the new test pins in passing: `_record_denial_audit` writes `apply_actuals.refused` only for a
refusal that reaches 409 or above (`_status_for(exc.code) < 409` returns), so a malformed body is answered with
its code and no security trail, while a stale revision, a missing privilege or an unauthorised role always
leave one. The composition test asserts the exact action sequence — `[refused, plan, plan]` for a stale
revision, a non-numeric revision, and a good plan — which is that rule stated as an expectation.

## The drive, measured

`apply-actuals-live-witness.py` runs the composed application in-process over the real SQLite
repositories, thirteen numbered blocks, exit 0, every number after a write read back out of the
stores rather than out of the response. Transcripts: `apply-actuals-live-witness.txt` (908 lines).

| # | Block | Observed |
|---|---|---|
| 1 | `GET` the row the window opens on | current data date `2026-10-31`, settings revision `1`, period ends offered `['2026-11-30', '2026-12-31']` |
| 2 | `GET` the catalogue | `200 OK`, 2 modes, 2 data-date modes, 3 duration-type branches, 4 bases, 6 citations, 7 limitations |
| 3 | `POST` a plan | `writes: False`; data date unchanged; activity revisions `{A1:1,A2:1,A3:1}` before **and** after; register rows `0 → 0` |
| 4 | `POST` the run, same body | data date `2026-11-30`; revisions `{A1:2,A2:2,A3:1}` — A3 untouched; applied periods `['2026-11-01']`; register rows `0 → 1`; **plan equals the stored row: True for A1, A2 and A3** |
| 5 | `GET` the register and one run | stored `content_sha256` `48957081d5…` == recomputed over the digest input the register keeps == the hash the endpoint answered: True |
| 6 | the same period again | `400 APPLY_ACTUALS_DATA_DATE_NOT_FORWARD` (`current_data_date` and `new_data_date` both `2026-11-30`); data date unchanged; register rows still `1` |
| 7 | a window built on the revision it already spent | `409 APPLY_ACTUALS_SETTINGS_STALE`, details `{expected_settings_revision: 1, record_revision: 2}` — the spent-revision write is refused before any row is touched |
| 8 | the row re-read, the window's own refresh | settings revision `1 → 2`; candidates `['2026-11-30','2026-12-31'] → ['2026-12-31']`; `last_run` = `aa-a2259b6ae301e2a2055bf9dc` |
| 9–11 | a viewer | reads the row, cannot plan, cannot run; audit `['apply_actuals.denied', 'apply_actuals.denied']` |
| 12–13 | the Admin box off | cannot run and cannot plan; audit `['privilege.denied', 'privilege.denied']` |

Block 4 is the one that matters most. A preview that agrees with nothing but itself is theatre, so the
witness compares the plan's promised `status / status_code / remaining_duration / remaining_start /
actual_start / actual_finish` against `ActivityMasterRepository` **after** the run and prints the drift,
per activity, per field. It printed none.

## The defects the drive exposed

Four, and every one of them lives at a seam rather than inside a unit:

1. `timedelta` was never imported in `apply_actuals`, so any run that started raised `NameError`. Every
   unit test of the arithmetic passed around it because each one checked a value the engine produced
   before the first delta was needed.
2. `validate_request` refused the ISO date text a JSON body can only contain, so the dialog's own
   request shape was rejected by the service it talked to.
3. **`POST /plan` accepted `expected_settings_revision` and ignored it.** The socket witness sent the body
   the dialog sends with a revision five thousand ahead of the row's own and the router answered
   `200 kind=p6_apply_actuals_plan` — a preview computed against a settings window the caller no longer
   holds, presented to the user as a promise. The run path had the guard; the plan path did not. Fixed by
   lifting the check into one `_check_settings_revision` on the service (`apply_actuals_api.py`) that both
   `plan` and `run` call, and by forwarding the field through the route only when the envelope names it
   (`_revision` in `http/apply_actuals_routes.py`, which also coerces the text digit a form-encoded body
   carries). Re-measured: `apply-actuals-socket-witness.txt` step 7 → `409 APPLY_ACTUALS_SETTINGS_STALE`,
   step 7b (the revision the row reports) → `200`, step 7c (`"not-a-number"`) → `400
   APPLY_ACTUALS_SETTINGS_REVISION_INVALID`. Pinned twice: `test_the_preview_honours_the_revision_the_dialog_sends`
   in the composition suite (refusal, details `{expected_settings_revision: 1, record_revision: 2}`, stores
   untouched, then the same body at the live revision plans) and
   `test_the_plan_forwards_the_revision_when_the_envelope_names_one` in the router suite (coerces `"8"` → `8`,
   omits the key when the body does not name it).
4. **Two counts in the plan totals read as the same number.** The preview served
   `activities_in_window: 0` beside `activities_changed: 11` for the same window, which is correct — the
   first counts activities whose period-bounded actuals fall in the walk, the second counts rows the
   arithmetic rewrote — but the dialog labelled the first "activities in window" next to a bare "changed",
   so the row that looked empty was also the row that moved 11 activities. The label now reads
   **rows with actuals in window** (Persian: ردیف دارای عملکرد در بازه), the `data-apply-plan-totals`
   hook is unchanged, and `apply_actuals.totals()` carries a comment saying the two are not the same
   quantity. Pinned in `workspace-apply-actuals.test.ts` with a fixture whose two counts differ (0 vs 2,
   the shape the socket measured): the rendered line must carry both numbers under their own labels, and
   must not contain the old ambiguous string. Falsified before it was trusted — reverting the label to
   "activities in window" turns that test red, restoring it turns it green.

The first two are pinned in `tests/test_apply_actuals_production_composition.py` (docstring lines 27–30 name
them), which is the suite that mounts the application the way the deployment does. Neither is reachable from a
unit suite over the pure engine, which is the argument for keeping a composition-level suite in this family.
The third was reachable from no suite at all: the in-process witness plans without the field, so only a
request that *names* it over the mounted router exposes it. That is the argument for the socket layer.


## Two claims this package had to correct

- **"Plan and run agree" is not one claim, it is two.** An earlier pass compared the plan's rows under
  `rows`; the plan answers under `activities`, so the loop printed nothing and looked like agreement. The
  witness now asserts `promised_rows` is non-empty before it compares, and prints the field-by-field pairs.
- **The register's hash has to be re-derived, not re-read.** `verified == True` against the endpoint's own
  answer proves nothing; the witness recomputes `content_sha256` over the digest input the register keeps
  and requires stored == recomputed == served.
- **This document's own tables were wrong twice, and the socket run is what caught it.** The endpoint table
  claimed envelope kinds `p6_apply_actuals_receipt` and `p6_apply_actuals_runs`; the code emits
  `p6_apply_actuals_run` and `p6_apply_actuals_run_list` (`apply_actuals.py:925`, `apply_actuals_api.py:234`),
  and the socket transcript shows the router answering those. Live-witness block 7 was written up as
  `APPLY_ACTUALS_SETTINGS_REVISION_INVALID`; the transcript at head 4a75e6cad reads
  `409 APPLY_ACTUALS_SETTINGS_STALE` with `{expected_settings_revision: 1, record_revision: 2}` — the field
  was a number, so it is a stale revision, not an invalid one. Both are corrected above rather than left as
  prose that a later reader would trust.

## Honest deviations from Help v26

Each is a declared limitation the catalogue serves and the dialog renders, not a silent omission:

| Code | Why it is a limitation here |
|---|---|
| `APPLY_ACTUALS_PROGRESS_BASIS_MISSING` | an activity with no recorded progress basis is reported, not guessed |
| `APPLY_ACTUALS_UNITS_PER_TIME_MISSING` | Fixed Units/Time with no `units_per_time` cannot yield a remaining duration; the row is left and named |
| `APPLY_ACTUALS_WORKING_DAY_CALENDAR_UNBOUND` | `BASIS_ELAPSED_WORKING_DAYS` needs a bound calendar; CUBI's activity master does not carry one in this path |
| `PERCENT_COMPLETE_LEFT_AS_ENTERED` | the dialog's percent-complete field is not recomputed from the new dates, per Ch.14's field list |
| `PROJECT_OPTION_RECALCULATE_ACTUAL_UNITS_AND_COST_ABSENT` | the P6 project option that would authorise rewriting actual units/cost is not modelled; this window changes dates and remaining duration only |
| `APPLY_ACTUALS_TIMESHEET_ANCHORS_ARE_PERIOD_ENDS` | CUBI has no timesheet anchors, so period ends anchor the walk |
| `APPLY_ACTUALS_ASSIGNMENT_BUCKETS_NOT_REWRITTEN` | assignment time buckets are left alone; a corrected bucket history is a new run, not an edit |

## Verification

Transcripts: `apply-actuals-gates.txt` (sections 1–9, finished `2026-12-09T06:49:39Z`, addendum
`07:11:54Z`), `apply-actuals-combined-tree.txt` (the same gates after the first `origin/main` merge,
finished `07:30:29Z`), `apply-actuals-final-gates.txt` — sections 1–8 on the tree that carries the three
fixes, sections 9–16 on the tree that carries `origin/main` at the time, its section 17 summarising the last
tree — and `apply-actuals-gates-round2.txt` (sections 17–27), `apply-actuals-gates-round3.txt` (sections 1–9)
and `apply-actuals-gates-round4.txt` (sections 1–9), round 4 being the last full gate run and the one that
describes what is proposed for merge.

On the branch, before the three fixes:

- `npx tsc --noEmit` exit 0 and `npx tsc -p tsconfig.test.json --noEmit` exit 0.
- This family's web files, one at a time: `apply-actuals-api.test.ts` 16/16,
  `workspace-apply-actuals.test.ts` 13/13, `workspace-modal-register-css.test.ts` 7/7. The neighbours the
  shell, the toolbar and the stylesheet change touch were run in the same style: `workspace-global-changes`
  16, `workspace-comparisons` 8, `workspace-desktop-shell` 70, `workspace-desktop-hotkeys` 11,
  `workspace-toolbar-rails` 16, `workspace-command-help` 4, `workspace-presentation-css` 6,
  `workspace-contrast` 21, `cubi-visual-system` 4, `help-registry` 13 — 205 tests across the 13 files, every
  line in the transcript reading `fail 0`. (`workspace-toolbar-registry.test.ts` is recorded as skipped: the
  file does not exist in this tree.)
- Python, one suite at a time: `test_apply_actuals.py` **26 passed**, `test_apply_actuals_persistence.py`
  **13**, `test_apply_actuals_routes.py` **30**, `test_apply_actuals_production_composition.py` **15** —
  84 tests for the new family. Regression, unchanged and passing: `test_privilege_gates_v26.py` **93**
  (the two new rules present), `test_global_change_definition_routes.py` **67**, `test_global_change_api.py`
  **35**, `test_scenario_merge.py` **35**.
- CUBI-003 byte-identity holds: the seven files this line may not edit hash the same in the worktree and on
  `origin/main` (`scenario_diff.py 9a464bead565`, `scenario_merge.py 18c492eb6044`, `scenario_api.py
  4eec3539c257`, `scenario_repository.py 3b1544bd62e8`, `http/scenario_routes.py 6b666acadbe5`,
  `scenario-api.ts 325becfa46cd`, `scenario-merge-dialog.ts 7ca201cbd291`).
- Full web suite on the final tree: `npm test`, npm exit **0**, **1 885 tests, 1 885 pass, 0 fail, 0
  cancelled, 0 skipped**, then `preview-server.test.mjs` 16/16; `'not ok'` lines in the whole run: **0**.
- Two witnesses, in order: the live witness (13 blocks, exit 0) and `apply-actuals-web-parse.mts`, which is
  fed the *same* JSON bodies the composition served — **90 checks, 0 failed**, "ALL WEB-CLIENT CHECKS
  PASSED against the bodies the composition served" (`apply-actuals-web-witness.txt`). The two checks the
  label fix added are the totals line read back out of the rendered HTML, and the absence of the old
  ambiguous wording.

On the tree that carries the three fixes (`4a75e6cad`), `apply-actuals-final-gates.txt` sections 1–8,
started `2026-12-09T08:08:06Z` — every exit 0:

1. the delta against the merged tree: 9 files, +158/−44 (the code lives in `apply_actuals.py`,
   `apply_actuals_api.py`, `http/apply_actuals_routes.py`, two test files, the client and its test).
2. three apps/web type-checks: `npx tsc --noEmit`, `-p tsconfig.test.json`, `-p tsconfig.build.json` — exit
   **0, 0, 0**.
3. this family's web files, one at a time: 16, **13**, 7, 16, 8, 70, 16, 11 → **157 tests, `fail 0` on every
   line**. The `workspace-apply-actuals` count stayed 13 because the label pin went into an existing test
   rather than a new one, which is also why the aggregate below did not move.
4. python, one suite at a time: **26, 13, 31, 16** for the family (routes was 30, composition was 15 — the two
   new pins), then **93, 67, 35, 35** for the neighbours → **316 tests, 0 failures, 0 errors**.
5. CUBI-003: seven files blob-for-blob against `origin/main`, all `identical`, `differences: 0`.
6. the witnesses: live witness exit **0** (33 523-byte body dump, 908 transcript lines, 13 blocks, 0 red
   lines), web witness exit **0** (**90 checks, 0 failed**), socket witness exit **0** (38 lines, 23 steps),
   modal-scope reach exit **0** (`modal-register-css-reach-final-gates.txt`).
7. full web suite: `npm test` exit **0**, **1 885 / 1 885 pass / 0 fail / 0 cancelled / 0 skipped**, then
   `preview-server.test.mjs` **16/16**; `'not ok'` lines: **0**.

On the final combined tree — `origin/main` at `b16400972` merged into the branch as `41ffda19b` — the same
transcript, sections 9–16, finished `2026-12-09T08:49:57Z`, every exit 0:

1. what main brought: **13 files, +1 030/−27**, and **0 of them** under `src/` or `apps/web/src/` (docs,
   evidence markdown, four PNGs, one scenario evidence JSON, and two `apps/web/e2e` probe scripts).
2. the three type-checks again: exit **0, 0, 0**.
3. CUBI-003 against the new `origin/main`: **identical on all seven, differences: 0**.
4. python again: 26 + 13 + 31 + 16 + 93 + 67 + 35 + 35 = **316, exit 0 each**.
5. the family's web files again: 16, 13, 7, 16, 8, 70, 16, 11 = **157, `fail 0` each**.
6. all three witnesses again on this tree: live witness exit **0** (908 lines, 13 blocks, 0 red lines, the
   same stored digest `48957081d5…`, `plan equals the stored row: True`); web witness exit **0** with
   **90 checks / 0 FAIL** (`apply-actuals-web-witness-combined.txt`); socket witness exit **0**,
   38 recorded lines against a fresh preview on 127.0.0.1:4181 with its own gitignored database
   (`apply-actuals-socket-witness-combined.txt`) — steps 7/7b/7c still `409 / 200 / 400`, step 19 banks
   `run_id=aa-533da6ae4ccd06f589e084ee` moving `2026-10-12 → 2026-10-31`, the listed hash equals the receipt
   hash `b75c41dee3bd0baa`, 11 activities read differently, plan-vs-stored **8 agree / 0 drift**, and the
   repeat window is refused `400 APPLY_ACTUALS_DATA_DATE_NOT_FORWARD`.
7. `npm test` on the combined tree: exit **0** (0 `npm ERR`, 0 `not ok` in 1 943 lines of output),
   **1 885 / 1 885 pass / 0 fail / 0 cancelled / 0 skipped**, `preview-server.test.mjs` **16/16**.
8. self-check over the combined sections: **non-zero exits: 0**, CUBI-003 differences: **0**, witness FAIL
   lines: **0**.

`main` moved again while those gates ran, so the merge and the whole gate set were repeated on the newer
tree — `origin/main` at `3260d2bf9` merged into the branch as `be038583f`, transcript
`apply-actuals-gates-round2.txt` sections 17–27, closed `2026-12-09T09:21:45Z`, every exit 0:

1. what that merge brought: **11 files, +1 585/−40**, six of them under `src/` —
   `ai_action_activity_tools.py`, `ai_action_baseline_tools.py`, `ai_action_tool_registry.py`,
   `p6_activity_operations.py`, `deployment/production_runtime.py`, `preview/runtime.py`. None is a file this
   unit owns, but three of them are files this unit's composition tests import and the preview server loads,
   which is why the gates could not be carried over from the previous tree.
2. the interpreter loads this worktree, not the sibling clone: `construction_pm` is a namespace package whose
   `__path__` lists `cubi-line3-pro002\src\construction_pm` before `consttruction-pm-platform\…`, and with
   `PYTHONPATH=src` the four loaded modules resolve inside this worktree
   (`apply_actuals_api`, `p6_activity_operations`, `preview.server`, `privilege_gates`). The sibling clone has
   no `apply_actuals*` module at all, so nothing this family measures can come from there.
3. the three type-checks: exit **0, 0, 0**.
4. CUBI-003 against the new `origin/main`: **identical on all seven, differences: 0**.
5. python: 26 + 13 + 31 + 16 + 93 + 67 + 35 + 35 + 6 + 6 = **328, exit 0 each** — the last two suites are the
   AI tool suites `main` added with this merge, run here to show the combined tree keeps them green.
6. the family's web files: exit **0** on all eight; the three unit-critical files re-measured at
   **16/16, 13/13, 7/7**, and their siblings are inside the aggregate of item 8.
7. all three witnesses again on this tree: live witness exit **0** (908 lines, 13 blocks, 0 red lines,
   `apply-actuals-live-witness-round2.txt`); web witness exit **0** with **90 PASS / 0 FAIL**
   (`apply-actuals-web-witness-round2.txt`); socket witness exit **0** against a fresh preview on
   127.0.0.1:4182 with its own gitignored database (`apply-actuals-socket-witness-round2.txt`) — steps
   7/7b/7c still `409 APPLY_ACTUALS_SETTINGS_STALE / 200 / 400 APPLY_ACTUALS_SETTINGS_REVISION_INVALID`,
   step 19 banks `run_id=aa-6575b3c5fb89a0ebd4b9bc7d` moving `2026-10-12 → 2026-10-31` to settings revision 2,
   the register answers `count=1` and contains that run, the listed hash equals the receipt hash
   `50b098246e3c1692`, 11 activities read differently, plan-vs-rows **8 agree / 0 drift**, and the repeat
   window is refused `400 APPLY_ACTUALS_DATA_DATE_NOT_FORWARD`.
8. `npm test`: exit **0** (0 `npm ERR`, 0 `not ok` in 1 943 lines), **1 885 / 1 885 pass / 0 fail / 0
   cancelled / 0 skipped**, `preview-server.test.mjs` **16/16**.
9. sections 17, 18 and 22 of that transcript were measured wrongly the first time (a parent-to-parent diff
   instead of the merge delta, `construction_pm.__file__` on a namespace package, and a grep that missed
   node's `ℹ` summary prefix). Section 26 carries the corrected numbers above and leaves the original output
   in place; the verdict in section 27 is stated on the corrected values.

`main` moved a third time. `origin/main` at `2d42e8728` merged into the branch as `80a9ccf4c`, and the whole
gate set ran on that tree — transcript `apply-actuals-gates-round3.txt` sections 1–9, closed
`2026-12-09T12:51:37Z`, every exit 0. This tree was the merge candidate until `main` moved once more (next
block), so it is kept as the record of the third pass:

1. what that merge brought: **25 files, +1 779/−220**, seven of them under `src/` or `apps/web/src/` —
   `workspace-command-help.ts`, `workspace-desktop-shell.ts` and its test, `ai_action_resource_tools.py`,
   `ai_action_tool_registry.py`, `deployment/production_runtime.py`, `preview/runtime.py`. **Zero** of them a
   file this unit also edits. One real conflict: `apps/web/src/workspace-desktop-shell.ts`, where main added
   a `tools.level-resources` row (`Shift+F9`, Help's own chord) and this unit added `tools.apply-actuals`; the
   resolution keeps both rows, and the auto-merged test file asserts both (`fa === "ثبت عملکرد…"` and
   `shortcut === "Shift+F9"`), which is why that suite now reports **72** tests where it reported 70.
2. the interpreter-load proof, rerun: `__path__` lists this worktree first and the four loaded submodules
   resolve inside it; the sibling clone holds no `apply_actuals` module.
3. the three type-checks: exit **0, 0, 0**.
4. CUBI-003 against the new `origin/main`: **identical on all seven, differences: 0**.
5. python: 26 + 13 + 31 + 16 + 93 + 67 + 35 + 35 + 4 + 7 + 6 + 6 = **339, exit 0 each**, twelve suites run one
   at a time. Section 5 covers the first five, section 5c the remaining seven; the split is not a choice — the
   host restarted mid-run (see item 9) — and both halves are the same checked-out tree.
6. the family's web files: exit **0** on all eight, **16 + 13 + 7 + 16 + 8 + 72 + 16 + 11 = 159**, 0 failed,
   0 cancelled, 0 skipped.
7. all three witnesses on this tree: live witness exit **0** (908 lines, 13 blocks, 33 523 body bytes, 0 red
   lines, `apply-actuals-live-witness-round3.txt`) with the same stored `content_sha256` as rounds 1 and 2,
   `48957081d513f84b…ff464a`, and `plan equals the stored row: True`; web witness exit **0** with
   **90 PASS / 0 FAIL** (`apply-actuals-web-witness-round3.txt`); socket witness exit **0** against a fresh
   preview on 127.0.0.1:4185 with its own gitignored database (`apply-actuals-socket-witness-round3.txt`) —
   steps 7/7b/7c still `409 APPLY_ACTUALS_SETTINGS_STALE / 200 / 400 APPLY_ACTUALS_SETTINGS_REVISION_INVALID`,
   step 19 banks `run_id=aa-2b749b23dda0b30974a5d18a` moving `2026-10-12 → 2026-10-31` to settings revision 2,
   the register answers `count=1` and contains that run, the listed hash equals the receipt hash
   `3893145886838470`, 11 activities read differently (six ids named), plan-vs-rows **8 agree / 0 drift**, and
   the repeat window is refused `400 APPLY_ACTUALS_DATA_DATE_NOT_FORWARD`.
8. `npm test`: exit **0** (0 `npm ERR`, 0 `not ok` in 1 945 lines), **1 887 / 1 887 pass / 0 fail / 0
   cancelled / 0 skipped** — two more than round 2, because main's merged desktop-shell rows added tests — and
   `preview-server.test.mjs` **16/16**.
9. the run was interrupted: the host restarted mid-transcript, every python and node process of this session
   was gone, and the file had not advanced for hours. Sections 1–5 were already written on `80a9ccf4c`; the
   rest was resumed by a second script on the same head after confirming `origin/main` had not moved again, so
   no further merge was needed. Because the two scripts appended to one file concurrently, their blocks landed
   interleaved; the transcript was re-ordered by line pattern afterwards, verbatim, and says so at its foot.

`main` moved a fourth time before the merge could run, so the whole set ran again on that tree — `origin/main`
at `62b219836` merged into the branch as `1f73c44a2`, transcript `apply-actuals-gates-round4.txt` sections 1–9,
one writer, closed `2026-12-09T13:19:22Z`, **every exit 0**. This was the tree slated for the squash until `main` moved once more (next block):

1. what that merge brought: **8 files, +922/−1**, five under `src/` — the calendar-assignment boundary
   (`p6_calendar_assignment_api.py`), its AI tool (`ai_action_calendar_tools.py`), the registry entry, and the
   same two composition files as last round (`deployment/production_runtime.py`, `preview/runtime.py`).
   **Zero** of them a file this unit edits, and the merge reported no conflict; the round-3 conflict
   resolution in `workspace-desktop-shell.ts` carried through untouched.
2. the interpreter-load probe now includes main's new module: `apply_actuals_api`, `p6_activity_operations`,
   `preview.server`, `privilege_gates` and `p6_calendar_assignment_api` all resolve inside this worktree.
3. the three type-checks: exit **0, 0, 0**.
4. CUBI-003 against the new `origin/main`: **identical on all seven, differences: 0**.
5. python: 26 + 13 + 31 + 16 + 93 + 67 + 35 + 35 + 5 + 7 + 6 + 6 + 9 + 9 = **358, exit 0 each**, fourteen
   suites run one at a time. The registry suite is 5 where it was 4 (main widened it), and the two calendar
   suites are main's own, run here to prove the combined tree keeps them green.
6. the family's web files: exit **0** on all eight, **16 + 13 + 7 + 16 + 8 + 72 + 16 + 11 = 159**, 0 failed,
   0 cancelled, 0 skipped.
7. all three witnesses: live witness exit **0** (908 lines, 13 blocks, 33 523 body bytes, 0 red lines,
   `apply-actuals-live-witness-round4.txt`) with the unchanged stored `content_sha256`
   `48957081d513f84b…ff464a` and `plan equals the stored row: True`; web witness exit **0** with
   **90 PASS / 0 FAIL** (`apply-actuals-web-witness-round4.txt`); socket witness exit **0** against a fresh
   preview on 127.0.0.1:4186 with its own gitignored database (`apply-actuals-socket-witness-round4.txt`) —
   steps 7/7b/7c `409 APPLY_ACTUALS_SETTINGS_STALE / 200 / 400 APPLY_ACTUALS_SETTINGS_REVISION_INVALID`,
   step 19 banks `run_id=aa-94578f776cb61d0b6db8295c` moving `2026-10-12 → 2026-10-31` to settings revision 2,
   the register answers `count=1` and contains that run, listed hash `c9352caf453ed844` equals the receipt hash,
   11 activities read differently, plan-vs-rows **8 agree / 0 drift**, repeat window refused
   `400 APPLY_ACTUALS_DATA_DATE_NOT_FORWARD`.
8. `npm test`: exit **0** (0 `npm ERR`, 0 `not ok` in 1 945 lines), **1 887 / 1 887 pass / 0 fail / 0
   cancelled / 0 skipped**, `preview-server.test.mjs` **16/16**.
9. the progress watcher announced sections 5 and 6 before the file contained them, so nothing here rests on it:
   every number above was read out of the transcript after the driver printed `ROUND4_COMPLETE non-zero=0`, and
   the transcript's own section 9 confirms the head did not move during the run.

`main` moved a fifth time in the same window. `origin/main` at `53c5ad653` merged into the branch as
`d2804ec1b` and the full set ran again — transcript `apply-actuals-gates-round5.txt`, closed
`2026-12-09T13:56:44Z`, **every exit 0**. That merge brought **2 files, +495/−0**: an evidence note and
`tests/e2e_baseline_inactivation_witness.py`. **Nothing under `src/` or `apps/web/src/`, nothing this unit
edits, no conflict**, and no suite in sections 5–8 imports or collects either file — so this round exists to
make the claim unconditional rather than because anything could have broken. It is the tree the unit merged
on:

1. the three type-checks: exit **0, 0, 0**.
2. CUBI-003 against `origin/main` `53c5ad653`: **identical on all seven, differences: 0**.
3. python: **14 suites, 14 of 14 exit 0, 358 passed / 0 failed** — the same twelve this family owns plus
   main's calendar suites; the totals are identical to round 4, which is the expected result when the delta is
   documentation.
4. web: **8 files, 8 of 8 exit 0, 159 passed / 0 failed**.
5. witnesses: live exit **0** (908 lines, 13 blocks, 33 523 body bytes, 0 red lines, same stored
   `content_sha256` `48957081d513f84b…ff464a`, `plan equals the stored row: True`); web exit **0** with
   **90 PASS / 0 FAIL**; socket exit **0** against a fresh preview on 127.0.0.1:4188 with its own gitignored
   database — `run_id=aa-b6453b7ad5137da1be2f5ac7` moving `2026-10-12 → 2026-10-31` to settings revision 2,
   `count=1` containing the run, listed hash `065f5e4949b65a2d` equal to the receipt hash, 11 activities read
   differently, **8 agree / 0 drift**, repeat window refused `400 APPLY_ACTUALS_DATA_DATE_NOT_FORWARD`.
6. `npm test`: exit **0** (0 `npm ERR`, 0 `not ok` in 1 945 lines), **1 887 / 1 887 pass / 0 fail**, and
   `preview-server.test.mjs` **16/16**.
7. the suites ran slower than in round 4 (the same 14 suites took roughly three times as long) because
   another line was executing on this 2-core host at the same time. No suite was stopped, deselected or
   retried; the counts are unchanged.

The merge, and the one thing it does not claim. PR #2330 was squash-merged at **`2026-12-09T14:06:14Z`** as
**`5ddc866c4`** (`gh pr view 2330 --json state,mergedAt,mergeCommit`: `MERGED`), i.e. this unit's nine files
applied onto `main` at **`8dba61e25`** — `main`'s sixth advance ("feat(ai): let the assistant answer read-only
project questions", 10 files, +980/−67) landed in the nine minutes between round 5 closing (`13:56:44Z`) and
the merge, so it sat inside **no** gate run of this unit. Recording it rather than smoothing it over: that
advance edits `deployment/production_runtime.py` and `preview/runtime.py`, the same two composition-wiring
files the third and fourth merges moved, and it touches no apply-actuals module and none of line 2's seven
frozen blobs. What covers it is the next unit's baseline, taken on the merged main:
`update-progress-baseline-main-5ddc866c4.txt`, started `14:08:55Z` at head `5ddc866c4` — **17 suites measured,
15 green on the first pass**, the other two being exit-4 "no such file" guesses in section 3 that section 3b
corrects to two real suites (`test_activity_progress_history.py` 9, `test_progress_production_composition.py`
6), so **389 tests, 0 failures**; CUBI-003 **identical on all seven** against this main; and
`test_ai_action_tool_registry.py` now reporting **6** tests where round 4 reported 5, which is the widening the
sixth advance made to main's own suite rather than anything this line changed.

The earlier combined pass, kept for the record — `8c3c84d58`, branch + `origin/main` `ccc4eb078`, 14 commits
main had added — `apply-actuals-combined-tree.txt`, finished `2026-12-09T07:30:29Z`, every section green:

1. what main brought in: 40 files, +6 768/−92, none of them a file this family owns.
2. both apps/web type-checks: exit 0.
3. `npm test`: npm exit **0**, **1 885 tests / 1 885 pass / 0 fail / 0 cancelled / 0 skipped**, then
   `preview-server.test.mjs` **16/16**; `'not ok'` lines in the whole run: **0**. The transcript shows this
   unit's own tests inside that aggregate by name ("line 2's scenario merge dialog is not edited for the
   shared scope", "the two stylesheet copies stay byte-identical across the migration").
4. the family's web files again, one at a time: 16, 13, 7, 16, 8, 70, 16, **and `scenario-merge-dialog.test.ts`
   11** — 157 tests, every block `fail 0`.
5. python again, one at a time: 26 + 13 + 30 + 15 for the family, then 93 privilege-gate, 67 GCD routes,
   35 GCD api, 35 scenario merge — **8 suites, 314 tests, 0 failures**. (The transcript's own self-check prints
   `pytest summaries: 7` where 8 `N passed` lines are visible a few lines above; the per-suite lines are the
   evidence, the grep in the footer under-counts. `python failure lines: 0` is the load-bearing number.)
6. CUBI-003: seven files, blob for blob against `origin/main`, `identical` on all seven; `CUBI-003
   differences: 0`.
7. both witnesses re-run on the merged tree: live witness exit **0** at head `8c3c84d58`, same numbers
   (data date → `2026-11-30`, revisions `{A1:2,A2:2,A3:1}`, applied periods `['2026-11-01']`, register rows 1,
   `plan equals the stored row: True` for A1/A2/A3, hash verified True, viewer/box-off refusals with their audit
   actions, 3 audit records written by the family); web witness exit **0**, `PASS lines: 88`, 0 failed.
8. modal-scope reach re-measured on the merged tree, identical to the branch: 135/71/1 (global change),
   135/71/1 (comparisons), 96/57/0 (apply actuals), 56/30/0 (scenario), 24 rules carrying the scope, both
   stylesheet copies `identical=True`, and the migration re-derived dry against the merged file again reports
   `rules widened: 0; alias selectors added: 0`.

## The socket layer

`apply-actuals-socket-witness.py` talks to a preview server started in this worktree on 127.0.0.1:4179 with
its own database (`/tmp`-independent, `.preview/apply-actuals-socket.sqlite3`, gitignored) — the routes as the
browser meets them: no session, the preview's own role sign-in, the row, the catalogue, a plan, a dd/mm/yyyy
body, a revision far ahead, the run, the two register reads, a wrong method, and a second role. Steps 14–23 go
further: the preview's demo project ships with no financial period after its data date, so the witness creates
one through the app's own `POST /p6/financial-periods` route — the same route the Admin dialog uses — and then
plans, runs, and reads the whole thing back over HTTP. `apply-actuals-socket-witness.txt` is that run: exit
**0**, 38 recorded lines, head `8c3c84d58`, against the rebuilt bundle.

| Step | What the socket answered |
|---|---|
| 1 | `GET` with no cookie → **401 `SESSION_REQUIRED`** |
| 2–3 | `POST /login role=admin` → 303 with `cp_session`; the row → 200, `p6-apply-actuals.v1`, data date `2026-10-12`, revision 1, **0 period candidates**, six help citations |
| 4 | the catalogue → both recalculate modes, both data-date modes, 3 duration-type branches, **7 limitations** |
| 5 | `POST /plan` for `2099-01-01` → 200, 14 rows promised, totals `{in_window: 0, changed: 11}` |
| 6 | the same plan with `30/11/2026` → **400 `APPLY_ACTUALS_NEW_DATA_DATE_INVALID`** |
| 7 / 7b / 7c | revision far ahead → **409 `APPLY_ACTUALS_SETTINGS_STALE`**; the revision the row reports → **200**; text revision → **400 `APPLY_ACTUALS_SETTINGS_REVISION_INVALID`** |
| 8 | `POST /run` for a window with no actuals → **409 `APPLY_ACTUALS_WINDOW_EMPTY`**; the register reads identically afterwards |
| 9–12 | `runs?limit=50` → 200 `count=0`; `limit=5000` → **400 `APPLY_ACTUALS_LIMIT_INVALID`**; unknown id → **404 `APPLY_ACTUALS_RUN_NOT_FOUND`**; `POST runs` → **405 `METHOD_NOT_ALLOWED`** |
| 13 | as `viewer`: the row reads (200), `POST /plan` → **403**, `POST /run` → **403**, both `APPLY_ACTUALS_WRITE_NOT_AUTHORIZED` |
| 14–17 | admin session; `GET financial-periods` stored=0; `POST financial-periods` → 200; the row now offers `['2026-10-31']` |
| 18 | `POST /plan` on the real window → 200, `in_window=0 changed=11`, `writes=False` |
| 19 | `POST /run` → **200 `p6_apply_actuals_run`**, `run_id=aa-dec35393e06dc65aecab1657`, data date **`2026-10-12 → 2026-10-31`**, hash `6c02bcac3c915af4` |
| 20 | the row re-reads: data date `2026-10-31`, **revision 2**, candidates `[]`, `last_run` = that id |
| 21–22 | `runs?limit=50` → `count=1`, contains the run; `runs/<id>` hash **equals** the listed hash |
| — | `GET /p6/activities` before vs after: **11 activities read differently** (`A130 A140 A145 A150 A155 A160 …`) |
| — | plan-vs-stored over HTTP on the first 8 promised rows: **8 agree, 0 drift** (the repository's own `record_revision` counter is excluded — the plan promises values, not a stamp) |
| 23 | the same window again → **400 `APPLY_ACTUALS_DATA_DATE_NOT_FORWARD`**, data date still `2026-10-31` |

Steps 7 and 18 are the two this layer exists to catch: the first turned into defect 3 above, the second into
defect 4. Where the preview fixture cannot satisfy a request, the refusal *is* the recorded result — that is
how a witness stays honest when the happy path is not available.

What is deliberately **not** claimed here: no screenshot stands in for any of the above, and no rendered-page
measurement was taken at a stated viewport in this package. The client evidence is the 90-check witness over
the bodies the composition served, plus the modal-scope CSS metric below. If the owner wants the row at
1 366×768 in `fa` with the dialog open, that is a separate capture pass.


## The styling decision (ب), taken and applied

The previous register closed with an open gap: four body-appended modal windows reused register markup that
only applied inside `.cp-p6`, so they rendered unframed. The owner decided option ب — introduce a shared
`.cp-modal-register` scope in this unit and migrate those four windows onto it; the app-wide sweep stays out
of scope. That is what this package did, measured rather than asserted.

`modal-register-css-migrate.py` adds the scope; `modal-register-css-reach.py` — one code path, one metric, run
before and after — produced `modal-register-css-reach-before.txt` and `modal-register-css-reach-after.txt`:

| Window | rules naming its classes | reachable as a modal | classes with no reachable rule |
|---|---|---|---|
| Apply Actuals | 72 → **96** | 20 → **57** | 6 → **0** |
| Global Change specifications | 111 → **135** | 19 → **71** | 9 → **1** |
| Comparisons | 111 → **135** | 19 → **71** | 9 → **1** |
| line 2's scenario merge dialog | 51 → **56** | 19 → **30** | 0 → **0** |

The metric counts parsed rules, so the whole change is small where it should be: **3 995 rules before,
3 996 after** (one base `.cp-modal-register` rule), 24 rules carry the scope (`modal-register-css-reach-after.txt`
lines 84–96) and the client witness counts the same scope in 27 selectors; the migration script counts 4 106
because it splits comma-separated selectors. Both tracked copies of the stylesheet are verified
byte-identical again after the change (`apps/web/styles.css`, `apps/web/public/styles.css`). The frame classes
the four windows actually emit — `cp-apply-actuals-dialog`, `cp-comparisons-dialog`, `cp-desktop-dialog`,
`cp-gchange-dialog` — were folded into the scope compound, the 1 481 window-nested `.cp-p6` alternatives were
left alone, and re-running the migration dry against the migrated tree reports *rules widened: 0, alias
selectors added: 0*, i.e. it is idempotent.

One caption caveat so nobody misreads the transcripts: `modal-register-css-reach.py` prints a fixed date line
that says "after the migration" in both files. The difference between them is the measured input, stated on
line 3–4 of each: the *before* transcript parses a pristine copy of `apps/web/styles.css` at branch head
`b447a8e0c` (3 995 rules), the *after* transcript parses the migrated working tree (3 996).

The residual is stated so nobody has to rediscover it: `.cp-register-filters` still has no reachable rule, and
`.cp-admin-body`, `.cp-calendar-notice`, `.cp-register-notice`, `.cp-register-table`, `.cp-table-scroll` and
the frame classes are styled *partially*. That is the difference between "the modal is a framed window with
tabs, a toolbar and buttons" and "every register widget has a modal-specific rule". `workspace-modal-register-css.test.ts`
pins the parts this unit actually relies on — including that every `.cp-modal-register` alias in the stylesheet
corresponds to a class a register window's markup can actually produce (0 selectors fail that check) — so a
future migration that renames the scope breaks a test instead of quietly restyling nothing.
