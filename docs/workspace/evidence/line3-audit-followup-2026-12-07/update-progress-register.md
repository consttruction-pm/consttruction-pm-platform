# PRO-001 — Update Progress register: what is now real, and what is still a claim

Date: 2026-12-10. Line 3, worktree `cubi-line3-pro002`, branch `feat/line3-pro001-update-progress`,
PR **#2348** (squash-merged into main as `73686162a` on 2026-12-10, after the gates in the Layer 5 section
below). Code head before the evidence commits:
`e993831c8` + `23dd6cbd5`; the merge of `origin/main` landed as `cfa13de31`, the product fix after it as
`d118481f3`, witnesses as `51eb1de25`, `c055bdb8e`, `3f115ae3a`, and the extended socket probes as
`344e9bc58`. Python 3.11.4, Windows host, every
command pinning this worktree's `src` (site-packages still points the editable install at line 2's
`cubi-v26-queue-2/src`, so an unpinned interpreter imports the wrong package).

Authority for the behaviour is the pass-2 audit row **PRO-001** and its read-only pre-analysis in
`update-progress-audit.md`; the acceptance matrix itself was not touched (single-author, the owner's).

## Where it landed

| File | ± lines | Role |
| --- | --- | --- |
| `src/construction_pm/update_progress.py` | +832 | the arithmetic: the spotlight window, the two scopes, six named formulas, thirteen limitation codes, the plan document and its digest |
| `src/construction_pm/update_progress_api.py` | +733 | the service: `row`, `catalogue`, `counts`, `plan`, `run`, `list_runs`, `open_run` over the real repositories |
| `src/construction_pm/update_progress_persistence.py` | +257 | the append-only register `update_progress_runs` (20 columns), insert-or-replay, summary/payload split, digest re-derivation on read-back |
| `src/construction_pm/http/update_progress_routes.py` | +666 | six routes, the gate order, the error envelope, the verb table |
| `src/construction_pm/http/production_composition.py` | +94 | `_build_update_progress_routes` + the mount inside `build_project_lifecycle_wsgi_app` |
| `src/construction_pm/http/wsgi.py` | +4 | query-string passthrough for `/p6/update-progress` (`?new_data_date=`, `?limit=`) |
| `src/construction_pm/p6_resource_assignment_repository.py` | +104/−6 | the one validated write path for assignment actual/remaining units (Help's third Apply bullet) |
| `src/construction_pm/privilege_gates.py` | +11 | one gate rule, no new privilege (see "The Admin box" below) |
| `apps/web/src/update-progress-api.ts` | +1145 | the contract client: envelopes, typed readers, refusals |
| `apps/web/src/workspace-update-progress.ts` | +805 | the dialog: data date, three scope rules with counted windows, the recalculate switch, the per-activity preview, two-step Apply, the run register |
| `apps/web/src/workspace-desktop-shell.ts`, `main.ts` | +13/−6, +23 | `Tools > Update Progress` / `Alt+T, U` opens the dialog instead of parking the user on the Progress window |
| tests | +3454 | `test_update_progress.py` (569), `test_update_progress_routes.py` (803), `test_update_progress_production_composition.py` (573), `test_p6_resource_assignment_progress_units.py` (207), `update-progress-api.test.ts` (612), `workspace-update-progress.test.ts` (672), `workspace-desktop-shell.test.ts` (+18/−6) |

20 files, **8141 insertions**, 6 deletions, excluding this evidence folder. Contract
`p6-update-progress.v1`.

## The audit gap this closes

`update-progress-audit.md` §3: `Tools > Update Progress` was a menu row that only activated the
per-activity Progress window (`ProgressPageOptions` takes `initialActivityId`), and there was **no dialog
implementing Help's six controls and no route that updates more than one activity in one guarded,
journaled, auditable operation**. Both halves are now implemented; nothing about them is a claim.

## The endpoints

| Verb | Path | Answers |
| --- | --- | --- |
| GET | `/api/projects/<id>/p6/update-progress` | the dialog row: current data date, settings presence + revision, activity count, both scope/recalculate vocabularies, the last run, the seven Help citations |
| GET | `…/catalogue` | the two switches, the six formula names, the thirteen limitation codes, the duration-type branches, the immutability sentence, and `not_implemented` |
| GET | `…/counts?new_data_date=` | **advisory**: bare `{facts, facts_source, highlighted, refused}`; a half-typed date answers 200 with only an `error` code and the facts it could count |
| POST | `…/plan` | **strict**: per-activity promised values, the formula and limitation names behind each, and `content_sha256`. Writes nothing (`writes: false`) |
| POST | `…/run` | the Apply: activity rows, assignment unit rows, one progress event per moved activity, the data date under compare-and-set, the banked receipt |
| GET | `…/runs` / `…/runs/<run_id>` | the register listing (12 summary columns, plan payload deliberately excluded) and one receipt with the digest re-derived (`verified`) |

Gate order, measured rather than assumed: session → module gate → open project → cross-scope → the
privilege/Admin box (`_write_denial`) → dispatch. The box decides **before** the coarse `PROJECT_WRITE`
check, which is why the viewer's POST answers `UPDATE_PROGRESS_WRITE_NOT_AUTHORIZED` (403) rather than a
generic write refusal.

## The arithmetic, and where each operand comes from

Help Ch.14 (printed "Page 181–182 of 187") lists Apply's four effects; each is a named formula so a
witness can point at the sentence behind a value:

1. `actual_start_is_planned_start_when_earlier` — the activity's own planned start (see *deviations*).
2. `remaining_is_early_finish_minus_new_data_date` — `early_finish` is not on the activity row; it comes
   from the published schedule facts projection the Gantt uses, and when that projection is missing the
   row is refused with `UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING` instead of the dialog inventing a CPM result.
3. `actual_duration_is_original_minus_remaining` — reported, not stored: `UPDATE_PROGRESS_ACTUAL_DURATION_REPORTED_NOT_STORED`.
4. `actual_units_is_percent_complete_times_at_complete` — with `at_complete` derived from the row read
   *before* the update (Actual + Remaining), because the registry has no `at_complete` column. The ratio
   operand is reported by basis (`RATIO_FROM_UNITS_PERCENT`, `RATIO_FROM_UNITS_RATIO`,
   `RATIO_FROM_DURATION_PERCENT`, `RATIO_MISSING`), since CUBI stores one percent whose meaning the
   percent-complete type decides.
5. `remaining_units_follow_the_new_data_date` — assignment units, the write that had no owner before.
6. `actual_finish_is_planned_finish_when_earlier`.

The recalculate switch reuses `apply_actuals`' vocabulary (`by_duration_type` / `always`,
`DURATION_DRIVEN_TYPES` / `UNITS_DRIVEN_TYPES`) rather than defining a second one, exactly as the audit
plan required. The data date moves through the same `record_revision` compare-and-set as Apply Actuals —
`UPDATE_PROGRESS_SETTINGS_STALE` (409) on a spent or future revision, `…_SETTINGS_REVISION_INVALID` (400)
on a non-number — so there is one store of the live date, not two.

## The defects this unit's own drive exposed

1. **The client was sending a value the server never answers.** The live witness posted the body the
   client had been building and got 400 `UPDATE_PROGRESS_RECALCULATE_MODE_INVALID`: `always_recalculate`
   is the catalogue's *sentence key* (`duration_type_branches.always_recalculate`), not one of the two
   modes (`by_duration_type`, `always`). Fixed in `23dd6cbd5`: the window reads both controls through
   `updateProgressScopeMode` / `updateProgressRecalculateMode`, so a value the family never answers cannot
   reach the wire, and the refusal itself is pinned by tests.
2. **The register rewired a connection it does not own.** `SQLiteUpdateProgressRunStore.__init__` set
   `connection.row_factory = sqlite3.Row` so its own read-back could select by name. The deployment hands
   *one* SQLite connection to every P6 family, and sibling families compare raw `fetchall()` rows against
   tuples — so merely building the register changed Apply Actuals' reads, and on the merged tree
   `test_a_period_applied_once_is_never_applied_again` failed with a `sqlite3.Row` where a tuple was
   expected. Fixed in `d118481f3` in the product, not in the sibling test: the register selects its own
   20 columns by name and zips them (the `apply_actuals_persistence` pattern), and a regression test now
   pins that the connection keeps its owner's row class across a real run *and* that the register still
   reads its own receipt back by name.
3. **The socket witness over-reached before it was correct.** Its first run reported "0 agree, 8 drift"
   because it compared `status`/`status_code` (the plan documents no status change) and `actual_duration`
   (not a column of the activity row the route serves), and because it compared refused rows whose
   `after` is `{}`. The comparison was narrowed to the seven fields the plan does promise, over rows that
   are `in_scope` and carry an `after` — the second run measured **1 agree, 0 drift**. No assertion was
   weakened; the promise set was stated correctly.
4. **Assignment actual/remaining units had no writer anywhere in the product** (the register is
   insert-only), so Help's third Apply bullet would have been skipped silently. `70e2acd1a` added a narrow
   validated write on both backends (`p6_resource_assignment_repository.py`), covered by
   `tests/test_p6_resource_assignment_progress_units.py`.
5. Three client guesses against the captured wire were corrected while building the dialog: `counts`
   answers bare and may answer with only a refusal code; a partial snapshot block is refused rather than
   drawn as half a promise; a past run reads back with the service's `kind`/`contract_version`/`help`
   stamped over the stored digest and with `applied` **absent**, because that counter measured writes as
   they happened and was never a column.

## DOCUMENTED DIVERGENCE from Help v26

Recorded here and, where the product can say it itself, in the catalogue's `not_implemented` list, so the
dialog shows the gap rather than hiding it:

- **"Update Progress For" has three rules in Help; the contract has two scopes.** *All of the highlighted
  activities* and *only the selected* are `all_highlighted` / `selected`. The third rule (all activities)
  is reachable as the counted window the server reports, and the client labels come from the row, not from
  a local list.
- **There is no Progress Spotlight curtain in CUBI**, so "highlighted" can only mean the server-computed
  window between the last data date and the new one. This is an interpretation, not parity with a
  spotlight display state.
- **Help says spotlighting "turns off automatic scheduling."** CUBI's schedule is not in that mode, so this
  unit does not emulate it; it is listed as an unimplemented Help side-effect.
- **Help writes "Actual Start to *Project* Planned Start"** while the operation is per activity. The
  implementation uses the activity's own planned start and says so; the Help sentence stays quoted verbatim
  in the citations rather than being presented as if it decided the matter.
- **"At Complete Units" is not a registry field** (`p6_field_registry.py` has no `at_complete` column). It is
  derived from the row read before the update, per Help's own definition (Activity Details, Units tab:
  At Complete = Actual + Remaining), and a row whose operands are missing is refused with
  `UPDATE_PROGRESS_AT_COMPLETE_UNITS_MISSING`.
- **No separate Admin > Project box exists for Update Progress** in G57530-01's matrix, so no privilege was
  invented: both POSTs answer to `project.apply_actuals` — the box that owns bulk actuals — and the reads
  stay on the ordinary project read. Help p.489 is the cited page.
- **Timesheet-driven recalculation is not implemented** (the switch is honoured; there are no timesheets).
- **The register is SQLite-only**, like the Apply Actuals, Global Change, leveling-log and tracking-layout
  registers before it: `_build_update_progress_routes` returns `None` unless the activity master carries a
  real `sqlite3.Connection` *and* a schedule-facts provider, so a Postgres deployment answers 404 for
  `/p6/update-progress` rather than pretending a run was logged. This is the same limitation PRO-002
  recorded, and it is why the post-deploy witness matters (below).

## Verification

Suites this branch owns, run with `PYTHONPATH=src py -3 -m pytest -q`:

| Suite | Result |
| --- | --- |
| `tests/test_update_progress.py` | 26 passed |
| `tests/test_update_progress_routes.py` | 29 passed |
| `tests/test_update_progress_production_composition.py` | 18 passed (includes the `row_factory` regression) |
| `tests/test_p6_resource_assignment_progress_units.py` | 10 passed |
| Both PRO families together (`test_apply_actuals{,_persistence,_routes,_production_composition}.py` + the four above) | **159 passed** in 19.33s — the grouping that failed on the merged tree before `d118481f3` |
| Web: `update-progress-api.test.ts`, `workspace-update-progress.test.ts`, `workspace-desktop-shell.test.ts` | 21 / 17 / 72 tests, run per file (a combined `node --test` only summarised the first file) |

Full CI-equivalent gate on this tree (head `344e9bc58`; `git diff --name-only 3f115ae3a..HEAD` is this
evidence folder's witness script alone, so every product and test file is the one `3f115ae3a` carries).
Run as `PYTHONPATH=src py -3 -m pytest -q` with **no `--ignore` flags** this time:
`benchmark_fixtures.py` now guards its POSIX `import resource`, so the historical 11 ignores are obsolete
and the run is directly comparable to `.github/workflows/ci.yml`): **7187 passed, 367 skipped, 0 failed,
17 subtests passed in 4559.32 s (1:15:59)**, exit 0, log `update-progress-full-pytest.txt` in this folder.
Zero `F` and zero `E` characters in the whole transcript, so the three residuals this host had produced in
earlier runs — `test_vercel_preview_runtime.py::test_deployment_database_is_scoped_to_the_deployment` and
the two CRLF hash tests in `test_v26_reference_reproduction.py` — were not deselected, they simply did not
fail here. The first attempt reached
**81% of the collection with zero `F` and zero `E` characters in its output** before the tool's own 60-minute
limit stopped the process (`update-progress-full-pytest-partial.txt` is that truncated log; it has no summary
line and is not a gate result). The complete run was repeated on the same tree and its number is above.

After that green run `origin/main` advanced twice more. The first advance (`18f32bd14` → `30c3ad254`, 35
files, mostly line 1's Qoder-plugin foundation) touches two of this branch's own integration points,
`apps/web/src/main.ts` and `apps/web/src/workspace-desktop-shell.ts`, so the intersection with main is not
zero and the combined tree was merged in as `27dfa224a` rather than merged blind; the web gate below was
re-run on it. While the Python suite was still running on that tree main advanced again — line 5's mount of
the Dissolve and Fill Down routes (`cad9ec460`, PR #2357, which follows the mount-boundary note this line
filed in #2356) and this line's own matrix re-count (`b05a76455`, PR #2360, docs only). Six files came with
#2357 and one of them, `src/construction_pm/http/production_composition.py`, is also a file this branch
edits; the two edits are additive and sit in different parts of `build_project_lifecycle_wsgi_app`, so
merging main again is clean (`e8b37dbe2`) and the composed app now mounts all five register families
(apply actuals, update progress, comparisons, dissolve, fill down — lines 1099-1103 of that file). Measured
on the combined head: `tests/test_update_progress_production_composition.py`,
`tests/test_activity_dissolve_api.py` and `tests/test_activity_fill_down_api.py` together give **25 passed
in 22.50 s**, so line 5's mount and this unit's mount coexist rather than shadow each other.

Because `e8b37dbe2` is the head `#2348` merges, the Python run that was in progress on `27dfa224a` was
stopped at 60 % rather than finished on a tree that is no longer the merge target; that transcript has no
summary line and is not a gate result. The full suite below is the one CI-equivalent run, made on
`e8b37dbe2`.

Web gate on the merged tree (`npm test` in `apps/web`, i.e. `tsc -p tsconfig.test.json && tsx --test
src/*.test.ts && node --test preview-server.test.mjs`): **exit 0 — 1947 passed / 0 failed** in the `tsx`
stage and **16 passed / 0 failed** in the preview-server stage (1 963 checks, 1 974 `✔` lines, 0 `✖`),
recorded in `update-progress-npm-test-merged.txt` in this folder. The same gate on the pre-merge tree gave
1939 + 16 (`update-progress-npm-test.txt`); the eight-test difference is main's own web tests arriving with
`30c3ad254`, none of them written by this unit.

### Layer 1 — the in-process live witness over the composed app

`update-progress-live-witness.py` mounts the family the way the deployment mounts it, over the real SQLite
stores, and prints the served bodies (74674 bytes, sha256 `7b8e5f98ee068ef7…`). Fifteen blocks plus the
gate block: the row, catalogue and bare counts; a preview that writes nothing; Help Ch.6's promise
(printed "Page 18 of 61") landing in the stored rows including the Units tab's At Complete identity; the
append-only register row read back as the same receipt document with its digest recomputed there; the
spent revision and the Admin box refusing before anything is written; the sentence-key mode the client used
to send; a frozen-clock duplicate apply banking nothing; and a final apply through the progress API the
composition wires, proving every moved activity owns a row in `activity_progress_events`. Block 14b is the
block that says *which* gate answers a preview: the box does, so a profile that cannot read the dialog row
is still handed a 200 plan when it names no revision, and its 409 with a spent revision is the
compare-and-set speaking rather than an authorization refusal.

### Layer 2 — the shipped client over those same bodies

`update-progress-web-parse.mts` replays the recorded bodies through `FetchApiTransport` and the dialog:
**111 checks, 0 failed** (head `d118481f3`). Two client normalisations are asserted rather than smoothed
over (an empty snapshot arrives as `null`; a nested plan carries the empty digest of its type), the rendered
numbers are read from the elements that carry them, and the style check confirms the dialog frame carries
the shared modal scope (27 selectors in `apps/web/styles.css`) — the owner's styling decision (b), applied.

### Layer 3 — the routes over a real socket

`update-progress-socket-witness.py` against the preview server on `127.0.0.1:4185`;
`update-progress-socket-witness.txt` holds **48 recorded lines** at head `344e9bc58` (product files
identical to `3f115ae3a`, which is the tree the Python gate covers). Measured, verbatim from
that transcript:

- `401 SESSION_REQUIRED` before the login; `303` on `POST /login role=admin`; the row then reports
  `2026-10-12`, `settings_present true`, `revision 1`, 14 activities, and carries seven Help citations.
- The advisory/strict split: `GET counts` with no date is 400, the same date typed `dd/mm/yyyy` is a **200**
  carrying `error=UPDATE_PROGRESS_NEW_DATA_DATE_MISSING` plus the 14 facts it could count, and the same
  malformed date on `POST /plan` is a 400.
- Refusals keep their codes across HTTP: `UPDATE_PROGRESS_RECALCULATE_MODE_INVALID`,
  `…_SELECTED_IDS_INVALID`, `…_SETTINGS_STALE` (409, revision far ahead), `…_SETTINGS_REVISION_INVALID`
  (400, revision as text), `…_LIMIT_INVALID`, `…_RUN_NOT_FOUND` (404), `METHOD_NOT_ALLOWED` (405 twice).
- The date must move forward (Ch.14, step 2): a `new_data_date` equal to the current one is 400
  `UPDATE_PROGRESS_DATA_DATE_NOT_FORWARD` on **both** writes, with `{"current_data_date": "2026-10-12",
  "new_data_date": "2026-10-12"}` in the detail, the row still answering `2026-10-12` afterwards, and the
  register listing in the next step still `count=0` — a refusal banks no receipt.
- The other scope and the other half of the switch: `POST /plan` with `scope_mode=selected`,
  `recalculate_mode=always` and two ids read from the activities route answers 200 with
  `counts {considered: 2, in_scope: 2, changed: 0, refused: 0}`, `writes: false`, rows `['A100', 'A110']`
  and **nothing outside the selection** (`outside the selection=[]`). `changed: 0` on in-scope rows is the
  register distinguishing "in scope, nothing to write" from a refusal, which is why the counters are four
  and not two.
- The accepted plan (`counts: considered 14, in_scope 1, changed 1, refused 13`, `writes: false`,
  hash `2e1971926e39ae5e`) and then the Apply: `run_id up-01e7f59684f959cd22ed563c`, hash
  `85a33b78c82ff5fa`, `updated ['A130']`, `events ['A130@2']`, data date `2026-10-12 → 2026-10-13`,
  `applied {activities_updated: 1, assignment_units_updated: 0, progress_events_recorded: 1,
  settings_revision: 2}`.
- Read-backs: the row shows the new date and revision 2 with `last_run` named; the listing contains the run
  and excludes `plan_payload` (12 summary columns); the receipt re-verifies (`verified: True`) and its hash
  **agrees** with the listing hash (`85a33b78c82ff5fa` both sides).
- Promise against stored over the same socket: 1 of 14 rows promised, **1 agree, 0 drift** on the seven
  fields the plan documents; `A130` is `In Progress/Active` at revision 2 (was 1); `GET
  …/activities/A130/progress-history` answers 200 with 1 event and names `A130@2`.
- Replay of the same window: 409 `UPDATE_PROGRESS_SETTINGS_STALE`, and the data date is still `2026-10-13`
  — the date moved once.
- A `viewer` session reads the row and the register (200) and is refused both POSTs (403
  `UPDATE_PROGRESS_WRITE_NOT_AUTHORIZED`), leaving the date untouched.

This run also reproduces the earlier one (44 lines, head `c055bdb8e`): with the header and the four new
probe lines removed, and the derived `run_id`/`content_sha256` pair aside, every measured line is
byte-identical — same dates, same counters, same code strings, same 12 listing columns, same
`1 agree, 0 drift`. The register's identity is per-Apply, so a fresh preview banks a fresh id for the same
arithmetic; that is the only difference the two transcripts show.

### Layer 4 — the browser pass, not performed

`update-progress-audit.md` §4.6 asked for "plus one browser pass". It has not been done: this host's RAM
gate (≥ ~2.5 GB free, one heavy suite at a time) did not allow a `npm run build` of `apps/web` plus a
preview server plus a browser session alongside the full suite, and the owner logs in to Preview personally.
So there is no rendered-page observation of `Tools ▸ Update Progress` in this package, and the row is not
eligible for `مطابق و تأییدشده` on line 3's evidence alone.

### Layer 5 — the re-gate against the current main (2026-12-10, later in the day)

`origin/main` advanced again after `e8b37dbe2` (SC-12's register row `7559057bf` and the commits behind it).
Two runs were needed, and the cheaper one was not allowed to stand in for the harder one:

| Head | What ran | Result |
| --- | --- | --- |
| `e9b259b5d` | `PYTHONPATH=src py -3 -m pytest -q`, no `--ignore`, the whole repository | **7 521 passed, 418 skipped, 0 failed, 6 966 subtests passed in 4 957.71 s (1:22:37)**, exit 0 — log `pro001-full-pytest-e9b259b5d.log`. 334 more passes than the `e8b37dbe2` run because main's own suites arrived with it. |
| `09ebdb1de` (= `e9b259b5d` + `origin/main 7559057bf`) | the suites this unit owns (`test_update_progress{,_routes,_production_composition}.py`, `test_p6_resource_assignment_progress_units.py`, the four `test_apply_actuals*.py`) plus the two runtime suites main brought (`test_production_runtime_boot_ddl.py`, `test_production_runtime_readiness_counters.py`) | **180 passed in 40.99 s**, exit 0 — log `pro001-combined-09ebdb1de.log`. Provenance pinned first: `construction_pm.update_progress_api.__file__` resolves inside this worktree, which it would not on an unpinned interpreter. |

`git merge-base --is-ancestor` says the base is `019e4782c`; between that base and `7559057bf` main changed
17 files, and exactly **one** of them is also in this branch's 35-file diff: `apps/web/src/main.ts`. The
merge is additive and clean, so no Python file's behaviour changed between the full run and the merge target
— which is why the combined tree is re-measured with the targeted suites and the web gate rather than with a
second 1:22:37 run. The web gate on `09ebdb1de` is the one that matters for that file, because a dispatcher
line is precisely what `main.ts` is.

Web gate on `09ebdb1de` (`npm test` in `apps/web`: `tsc -p tsconfig.test.json && tsx --test src/*.test.ts
&& node --test preview-server.test.mjs`): **exit 0 — 1 962 pass / 0 fail** in the `tsx` stage and **16 pass /
0 fail** in the preview-server stage (1 978 checks, 1 943 `✔` lines, 0 `✖`), transcript
`update-progress-npm-test-09ebdb1de.txt` in this folder. Fifteen of those tests are main's own (line 2's
scenario and view suites arriving with `7559057bf`); none belongs to this unit, and none of them fails. The
targeted Python transcript is `update-progress-targeted-09ebdb1de.txt` and the full run is
`update-progress-full-pytest-e9b259b5d.txt`.

On those two green transcripts — the full Python run on `e9b259b5d` and the targeted-plus-web runs on
`09ebdb1de` — PR #2348 was squash-merged as `73686162a`. Nothing in this unit was merged on the earlier
`e8b37dbe2` numbers alone; they are kept above because the row's history is the record, not a convenience.

## Matrix consequence

- Row **PRO-001** (Update Progress) has: the window, the contract, the register, the gate rule, three
  witness layers and unit tests. It is **not** marked VERIFIED by this register — the charter forbids a row
  moving on the merge of an implementation PR, and the browser pass above is missing.
- `docs/workspace/architecture/workspace-dialog-inventory.md` is corrected on this branch for the three rows
  that had gone stale: Apply Actuals (PRO-002), Update Progress (this unit) and Global Change (the line's
  register unit) move from *Missing* to *Implemented* with what each window actually reads.
- **Referral to line 4 for a post-deploy witness.** `git diff --name-only origin/main...HEAD` carries no
  change to `deployment/production_runtime.py` or `preview/runtime.py` — Update Progress is mounted inside
  `build_project_lifecycle_wsgi_app`, which the deployed runtime calls at `production_runtime.py:1730`, so
  the family arrives in the deployment without a wiring change there. What line 4 should measure on the
  deployed app is the SQLite condition: on the Postgres deployment the family answers 404 (the builder
  returns `None`), the same behaviour PRO-002 recorded for `/p6/apply-actuals` at
  `production_runtime.py:1878`. Until a Postgres transaction path exists, the deployed window cannot Apply,
  and that is a real product limit rather than a preview artefact.
- No matrix row was edited here, and no row of another line's was claimed on that line's behalf.
