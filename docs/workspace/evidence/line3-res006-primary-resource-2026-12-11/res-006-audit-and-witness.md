# RES-006 — an activity carries a primary resource distinct from its assignment set

Matrix row: `RES-006` in
`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`.
Acceptance clause: "Setting the primary resource persists under revision control,
appears in the table and Details, and clears symmetrically."

Branch `feat/line3-res006-primary-resource`. Both witness records name the same tested head,
`b4122a70a` — `origin/main` merged into this branch a second time, after line 5's UTIL-002c commit
moved both `apps/web/src/main.ts` and `src/construction_pm/http/production_composition.py`, the
files this clause writes through. The earlier head (`a22506c73`, which combined main up to the
Publish-layouts commit) had the same witnesses passing; those records were replaced here rather than
kept side by side, so every figure below describes the tree at that merge commit; the only commits
after it touch this evidence bundle and the matrix row. §4 and §5 are copied out of the JSON and
`.txt` records that sit next to this file, not retyped from memory.

## 1. What Help actually says, and where

Every quotation was located in `docs/reference/help/engineering-v26/pages.txt`, and the
printed page is the footer that *closes* the page the quoted line sits on, not the page
the section opens on. `outline.json` names the section, `index.json` gives the PDF page.

| Help text | Section | Printed page | PDF page |
| --- | --- | --- | --- |
| "Display Activity Details, then click the General tab." (steps 1-3) | Ch. 5, *Associate a primary resource with an activity* | 25 of 68 | 219 |
| "In the Primary Resource field, click" / "Choose a resource, then click Select." | Ch. 5, *Associate a primary resource with an activity* | 26 of 68 | 220 |
| "P6 Professional allows you to assign primary resources to activities. An activity's primary resource is typically the resource who is responsible for coordinating an activity's work." | Ch. 3, *Primary Resources* (inside *Defining Resources and Roles*) | 49 of 66 | 171 |
| "Primary Resource: The name of the selected activity's primary resource. The primary resource is the person responsible for the overall work on the activity." | Ch. 16, *General tab - Activity Details* (section opens on printed page 27 of 79) | 28 of 79 | 764 |
| "Resource ID: Lists the ID of each resource in your organization." | Ch. 14, *Select Primary Resource dialog box* | 153 of 187 | 674 |

The row's Help column had cited printed page 25 of 68 (PDF 219) for the field itself.
That is the page the procedure opens on; the two quoted steps are on the following page.
The citations in code now carry both numbers.

## 2. What was missing before this unit

The re-count's source inspection stopped at three facts: `p6_field_registry.py` defined
`activity.primary_resource` and `activity.primary_resource_id`, and
`workspace-activity-details.ts:825` rendered a Primary Resource value on the activity's
own Details General tab. (The row's old pointer, `:653`, is a different cell — the
resource name of a predecessor/successor row.) Nothing else on the clause existed:

- `ActivityMaster` had no field, so nothing could store the reference;
- the activity PATCH/POST route had no writer, no register membership check, and no
  clear semantics;
- the workspace read model emitted no cell for either the id or the resolved name;
- the resource delete path did not count activities that reference a resource;
- the curated activity presentation catalogue (`ACTIVITY_PRESENTATION_FIELD_IDS`) left
  the pair out, so the Columns dialog could never offer it and the "appears in the table"
  half of the clause was unreachable.

The last point is why the row cannot be closed by the Details renderer alone: Help puts
the field on the activity's General tab, and the matrix clause asks for the table too.

## 3. Implementation map

| File | What it now does |
| --- | --- |
| `src/construction_pm/activity_master_repository.py` | `ActivityMaster.primary_resource_id` (`:71`), stored and read in both directions; `validate()` (`:144`) trims, treats empty as `None`, caps at 120 characters and raises `INVALID_PRIMARY_RESOURCE_ID`. Mirrors the `cost_account_id` rules. On the combined head the field is the last of the persisted set, and every reader slices the stored prefix through `_ACTIVITY_MASTER_PREFIX_WIDTH = 25` (`:213`), which now also covers PRO-004's two dates. |
| `src/construction_pm/http/project_lifecycle_routes.py` | `:3491-3525`: PATCH preserves an absent key, an empty string clears, `null` clears, an over-long or malformed id is refused with `INVALID_PRIMARY_RESOURCE_ID`, a register that cannot be read is refused with `P6_RESOURCE_MASTER_UNAVAILABLE`, and an id the register does not hold is refused with `P6_ACTIVITY_PRIMARY_RESOURCE_NOT_FOUND` — all as HTTP 400, and none of them touching the stored row. |
| `src/construction_pm/p6_activity_master_api.py` | The DTO carries `primary_resource_id`, so a read-back can distinguish "absent" from "cleared". |
| `src/construction_pm/p6_resource_master_repository.py` | `:98` defines `RESOURCE_IN_USE`; `:178-187` counts `activity_primary_resources` on both the blocking and the clean path, so a resource delete answers `RESOURCE_IN_USE` while an activity still points at the resource. |
| `src/construction_pm/backend_p0/workspace_read_provider.py` | `:563` always emits `activity.primary_resource_id` (empty string when unset); `:580-583` emits `activity.primary_resource` only when the register resolved the stored id, so a dangling reference shows as absent rather than echoing the id. |
| `src/construction_pm/p6_workspace_presentation.py` | `:74-75` add the pair to the curated catalogue. On the combined head `ensure_project_presentation` stays additive — a project seeded before an addition backfills the missing entries instead of freezing at its first seed. |
| `src/construction_pm/preview/runtime.py` | The preview passes `presentation_initializer` to `P6FieldRegistryApplicationService` at `:644`, as the deployed composition already did; before this, a project whose registry was never provisioned read **zero** fields. After the merge the initializer is main's `backfill_curated_fields` (`:898`) widened at `:917` to `CURATED_FIELD_IDS + ACTIVITY_PRESENTATION_FIELD_IDS`, so RES-006's pair is reachable while a project's saved column order is still never rewritten. §8 records why the union took that shape. |
| `src/construction_pm/p6_field_registry_repository.py` | Comment only (`:496-501`): the field's own note claimed the preview leaves the initializer unset. That was the defect, not the design; the note now states that both compositions set it and the initializer only backfills. |
| `src/construction_pm/deployment/production_runtime.py`, `src/construction_pm/http/production_composition.py` | Wiring so the activity route can reach the resource register in both compositions. |
| `apps/web/src/main.ts` | `:6158-6195`: the inline activity editor offers a `select` named `primary_resource_id` built from the resource dictionary (`buildResourceChoices`), keeps the stored id selectable even when it is inactive or the register read failed, adds an explicit "No primary resource" clear, and `:6245` sends the value in the PATCH (`:6055` is where the payload type carries the key). Never a free-text box. These are the numbers of the witnessed combined head `768b46e42`; on the earlier `b4122a70a` the same block sat at `:6024-6061` with the send at `:6089`, and §8 records the merge that moved them. |
| `tests/` | 74 passing tests across the five files the clause touches (§4); on the combined head the same files plus main's `test_preview_curated_field_backfill` run 83 passed (§8). |

## 4. Gates

Every figure is the printed result of a run on the merged tree; the transcripts are the `.txt`
files beside this document, and the command for each is §7. §4 and §5 measure head `b4122a70a`;
§8 re-measures the same runs on the head that carries `origin/main`, and the two sets are kept
apart rather than merged into one number.

| Run | Printed result | Transcript |
| --- | --- | --- |
| the five suites the clause touches (`test_activity_master_repository`, `test_p6_activity_master_http_routes`, `test_p6_resource_http_routes`, `backend_p0/test_workspace_read_provider`, `test_p6_workspace_presentation`) | **74 passed in 15.70 s** | `res006-groupA.txt` |
| `npm run typecheck` (tsc --noEmit) | exit 0, no diagnostics | `res006-typecheck.txt` |
| `npm run build` | exit 0; the served bundle `dist/web/src/main.bundle.js` = **5,204,952 bytes** (the size of the file that run produced, listed after it; the log prints it as `5.0mb`), placed before the browser witness because `/app` serves that bundle | `res006-build.txt` |
| `py -3 -m pytest -q` — the whole suite, `testpaths = ["tests"]`, CPython 3.13.9 | **8144 passed, 394 skipped, 33 warnings, 17 subtests passed in 3882.76 s (1:04:42)**; the transcript contains no `FAILED` or `ERROR` line and no "short test summary info" section (each counted 0), and the 394 skips are the postgres families that self-skip without a DSN (§7) | `res006-pytest-merged.txt` |
| `npm test` — `tsx --test src/*.test.ts`, then `node --test preview-server.test.mjs` | **2107 tests / 2107 pass / 0 fail**, then **16 tests / 16 pass / 0 fail** (the two halves print their own `ℹ` block; the file carries `ℹ fail 0` twice and no `✖` or `not ok` line) | `res006-npmtest.txt` |
| `npm run preview:smoke` | "CUBI preview smoke passed (26 checks)." — 26 `smoke ok` lines, no failure line | `res006-smoke.txt` |

Every one of those six runs, and both witnesses, ended in a transcript line the driving shell wrote
after the step: `GROUPA_EXIT=0`, `TYPECHECK_EXIT=0`, `BUILD_EXIT=0`, `PYTEST_EXIT=0`,
`NPMTEST_EXIT=0`, `SMOKE_EXIT=0`, `SERVED_EXIT=0`, `BROWSER_EXIT=0`. The verdicts therefore rest on
both the printed summary line and an echoed exit status from the same invocation.

The client suites count 2,107 + 16 passing tests here against the 2,007 recorded for the
Tracking-layouts unit on 2026-12-10, and the python suite 8,144 against the 8,007 that the SCH-007
entry recorded on its own merged tree the same day. The growth
is `origin/main`'s own: line 5's Publish-layouts commit added `workspace-publish-layouts.test.ts`,
`workspace-desktop-hotkeys.test.ts` and `workspace-desktop-shell.test.ts`, and UTIL-002c added
`remote-exchange-api.test.ts` and `workspace-remote-exchange.test.ts` beside the server files
`test_p6_remote_exchange.py`, `test_remote_exchange_routes.py` and
`test_remote_exchange_production_composition.py`. This unit adds no `*.test.ts` file; its own tests
are the five python files in the first row above.


## 5. Witnesses

Both records next to this file carry the head they exercised (`tested_code_sha` in the
served JSON, `testedCodeSha`/`gitHead` in the browser JSON), so the numbers below are read
off runs of this tree rather than of a working directory. Both witnesses were re-run, not
carried over, after each merge of `origin/main`. The first brought line 5's Publish-layouts
commit, which edits `apps/web/src/main.ts`. The second brought UTIL-002c, which edits
`apps/web/src/main.ts` again and also `src/construction_pm/http/production_composition.py` —
the composition that wires this route to the resource register. The client was rebuilt for
that head before the browser run, and `res006-module-origin.txt` records the resolved
`construction_pm.preview.server` path so the served witness can be shown to have exercised
this checkout rather than the other clone that shares the interpreter.

### 5.1 Served witness — HTTP against `CUBI-REF-003`, 19 of 19 steps

`res-006-served-witness.py` drives the preview runtime on loopback against the 180-activity
reference project, on activity `CUBI-REF-003-ACT-0001`, seeding its resources through the
register (`RES006052825`, `RES006B052825`; the ids carry the run's timestamp). Each row is a
step name from `res-006-served.json` and the value it recorded.

| Half of the acceptance clause | Steps | Recorded value |
| --- | --- | --- |
| persists under revision control | `set-primary-resource-persists`, `read-back-persisted-and-revision-bumped` | 200; stored `RES006052825`; revision 1 → 2 |
| | `dto-carries-primary-resource` | before the write the DTO reads `null`, so "absent" is distinguishable from "cleared" |
| a stale revision cannot overwrite it | `stale-revision-refused`, `refusal-kept-stored-value` | 409 `REVISION_CONFLICT`; stored value and revision 2 unchanged |
| the id must belong to the register | `unknown-resource-refused`, `refusal-left-revision-unchanged` | 400 `P6_ACTIVITY_PRIMARY_RESOURCE_NOT_FOUND`; revision left at 2 |
| an absent key preserves the value | `absent-key-preserves` | 200; still `RES006052825`; revision 3 |
| appears in the read model | `read-model-carries-cells`, `read-model-resolves-name` | `primary_resource_id` = `RES006052825` with `primary_resource` = "RES-006 crew" — the registry cells `activity.primary_resource_id` and `activity.primary_resource` |
| clears symmetrically | `clear-by-empty-string`, `re-point-then-clear-by-null` | empty string → returned `null`; after a re-point to `RES006B052825`, `null` → `null` |
| the reference is real, not decorative | `delete-refused-while-referenced`, `delete-succeeds-after-clear` | 409 `RESOURCE_IN_USE` with `activity_primary_resources: 1`, then 200 once cleared |

### 5.2 Browser witness — Chrome over the served client, 11 of 11 scenarios

`apps/web/e2e/res006-primary-resource-v26.mjs` logs in through the preview's demo role picker,
opens `preview-rps-01`, and works on activity `A100` with `RES006PRIM` ("RES-006 foreman") and
`RES006SECOND` ("RES-006 crew lead") seeded through the register. Its record is
`res006-primary-resource-v26.json`, with the eight PNGs named in its `screenshots` list beside it.

- **01** the default layout carries 10 headers and neither Primary Resource column, so scenario
  06 cannot pass by accident. The scenario refuses to run against a database a previous run
  extended rather than degrading.
- **02** the control is a `select` with 3 register options plus an explicit "No primary
  resource" clear, `notice: null`, `overflow: 0` — the picker Help describes, never free text.
- **03** choosing a resource is one PATCH (`patchCount: 1`) and the stored revision moves 1 → 2.
- **04** reopening the editor preselects `RES006PRIM`, shown as "RES-006 foreman (RES006PRIM)".
- **05** the activity's Details General tab reads "RES-006 foreman" — the resolved name, not the id.
- **06** the Columns dialog offers both registry entries (`columnsCatalogueOffers: 2`) and both
  columns in the table came from that dialog (`addedFromDialog`: `activity.primary_resource`,
  `activity.primary_resource_id`), landing at header positions 8 and 9.
- **07 / 08** seen from the page's own traffic: an id the register does not hold comes back
  `P6_ACTIVITY_PRIMARY_RESOURCE_NOT_FOUND` with `RES006PRIM` still stored, an omitted key keeps
  it, and a re-point follows to `RES006SECOND`.
- **09** clearing through the picker leaves the API at `stored: null`, Details at "Not
  available", the name cell at "—" and the id cell empty.
- **10** at 1280x720 in fa/RTL the field is "منبع اصلی" with 4 options and no overflow.
- **11** zero uncaught exceptions, zero console errors, zero responses of 500 or worse; the
  designed 400 in scenario 07 is counted separately from failures.

An earlier run of this scenario set failed at 04, and the cause is recorded as §6.5 rather
than hidden: the client's post-save repaint can replace a reopened editor. The passing run
above is the one whose recorded head matches the tree, after the witness was made to wait for
the client to go quiet instead of for its first read. Both witnesses passed on the previous
head too (`a22506c73`, 19/19 and 11/11); those records were overwritten by the runs above, so
this bundle holds one head's evidence at a time and names it.

### 5.3 CI on the same head

`gh pr checks 2406` for `b4122a70a` returns nine check runs, all `SUCCESS`: `test (3.11)` 762 s,
`test (3.12)` 772 s, `test (3.13)` 805 s (the CI mirror of §4's `python -m pytest -q`, and the run
that exercises the postgres families against a service container), `postgres` 113 s,
`ConstructionPM Web CI` 226 s, and the four `Client Typecheck` jobs (34–68 s). The only red on the
head is the commit status `Vercel – cubi-web-preview`, whose recorded description is
"Deployment rate limited — retry in 24 hours." — the account's build quota, the same state the
SCH-007 entry met, and not a property of this code. The docs-only commit that followed this bundle
(`16129e4f9`) changes nothing outside `docs/`, and on it every leg returned green together, including
`Vercel – cubi-web-preview` = `success` once that rate-limit window passed.
On the next docs-only head `d6556c956` the same nine check runs came back `SUCCESS` and the commit status went back to "Deployment rate limited — retry in 24 hours." – the account quota again, not this code. Every CI claim on this row is therefore tied to a named head: `b4122a70a` (code), `16129e4f9` (docs, all legs green including Vercel) and `d6556c956` (docs, nine legs green, Vercel rate-limited) and `cdb33e7d5` (docs, the same pair: nine `SUCCESS` runs, Vercel back on the quota text). The pair moves with the account, not with the tree.


## 6. Open decisions, costed, owner-owned

1. **Delete refusal as an integrity guard.** Help does not say what happens when a
   resource referenced as a primary resource is deleted. CUBI now answers
   `RESOURCE_IN_USE` with `activity_primary_resources` counted (served witness step
   `delete-refused-while-referenced`, 409). The alternatives are to cascade the clear or
   to allow an orphaned id. *Option kept because a silent cascade would rewrite activities
   the user never opened.* Decided by: owner.
2. **The create form has no Primary Resource control.** Help sets the field on the
   activity's own General tab after the activity exists, and the editor leg is witnessed;
   the creation dialog does not offer it. Adding it is a separate row-sized change.
3. **Preview-versus-production registry seeding.** Production materialized the canonical
   catalogue on first read; the preview did not, so CUBI-REF-003 served zero fields before
   this unit. Both paths now run the same initializer. Any project that was read while the
   preview lacked it is repaired by the additive backfill on the next read.
4. **Control-room read latency on large projects.** The served read for `CUBI-REF-003`
   (180 activities) took 40.91 s against 0.09 s for `preview-rps-01` (14 activities). This
   predates RES-006 and is not part of the clause; the browser witness therefore runs
   against `preview-rps-01` and the served witness covers `CUBI-REF-003` over HTTP.
5. **Post-save repaint race** (`knownGaps` in the browser JSON).
   `apps/web/src/main.ts` removes the inline editor synchronously and awaits the workspace
   re-read afterwards, so an editor reopened while that re-read is in flight is replaced
   when it lands. Pre-existing, applies to every field the editor writes. The repaint is not
   one request — the client also re-reads the field registry and the layouts — so the witness
   now waits until the page has made no successful API read for 900 ms, and asserts that an
   opened editor survives 350 ms rather than letting a replaced editor fail as a missing one.

## 7. Reproduction

Both witnesses run against the preview runtime on loopback, with the demo role picker —
no owner credential is involved.

```
# 0. pin the interpreter to THIS checkout's package, then prove it
#    `construction_pm` is a namespace package and this machine also has it
#    editable-installed from another clone, so an unpinned `py -3 -m
#    construction_pm...` silently serves that other tree. Every witness run here
#    therefore exports PYTHONPATH first and prints the resolved origin.
export PYTHONPATH="<checkout>/src"
py -3 -c "import importlib.util as u; print(u.find_spec('construction_pm.preview.server').origin)"
# must print <checkout>/src/construction_pm/preview/server.py

# 1. browser witness needs a FRESH preview database, because scenario 01 asserts the
#    default layout and scenario 06 persists the two columns into the saved layout.
#    The served witness runs against the same instance, so it starts first.
py -3 -m construction_pm.preview.server --database <temp>/res006-browser.sqlite3 --port 4189

# 2. served witness (HTTP only) — pass the bundle path, a bare filename lands in the cwd
py -3 docs/workspace/evidence/line3-res006-primary-resource-2026-12-11/res-006-served-witness.py \
  4189 docs/workspace/evidence/line3-res006-primary-resource-2026-12-11/res-006-served.json

# 3. browser witness — CUBI_TESTED_CODE_SHA names the commit the tree is at
cd apps/web && CUBI_PREVIEW_URL=http://127.0.0.1:4189 CUBI_TESTED_CODE_SHA=<head> \
  node e2e/res006-primary-resource-v26.mjs
```

The browser run writes `res006-primary-resource-v26.json` and eight PNGs into the
artifacts directory and copies them here. Re-running against a database the previous run
extended fails at scenario 01 with that remedy named, rather than passing quietly.

The gates, in the order the transcripts name them:

```
# the five suites the clause touches  -> res006-groupA.txt
py -3 -m pytest -q tests/test_activity_master_repository.py \
  tests/test_p6_activity_master_http_routes.py tests/test_p6_resource_http_routes.py \
  tests/backend_p0/test_workspace_read_provider.py tests/test_p6_workspace_presentation.py

cd apps/web                                    # -> res006-typecheck.txt, res006-build.txt
npm run typecheck && npm run build

py -3 -m pytest -q                             # -> res006-pytest-merged.txt
cd apps/web && npm test && npm run preview:smoke   # -> res006-npmtest.txt, res006-smoke.txt
```

Each pytest command here also carried `-p no:cacheprovider`, so the run wrote no
`.pytest_cache` into a checkout another line was reading; it changes nothing about the result.

`py -3` here is CPython 3.13.9. The postgres families (`tests/integration/*_postgres_live.py`,
which read `CONSTRUCTION_PM_POSTGRES_DSN`, and the p6 suites, which read
`P6_TEST_POSTGRES_DSN`) self-skip locally because no DSN is set; CI runs them against a service
container, and the skip count in the full-suite transcript is those suites.

## 8. Merging PRO-004's suspend/resume work in — head `768b46e42`

`origin/main` moved while this row waited: PRO-004 landed (`03668e184`, then the reconciliation
`ef7b090ab` through #2418) and the register's own history grew. The branch was therefore merged
onto main head `69da22944` rather than merged on top of a stale base, and every figure below is
from the resulting tree `768b46e42`. §4 and §5 keep their `b4122a70a` numbers untouched; nothing
here re-states them, and no count from the two heads is added to a count from the other.

The merge was not clean. `git merge-tree --write-tree --name-only 83d5013eb 69da22944` reproduces
the pre-resolution state and lists **seven** conflicted files carrying **31** conflict hunks:
`activity_master_repository.py` 19, `apps/web/src/main.ts` 4, the acceptance matrix 2,
`project_lifecycle_routes.py` 2, `p6_workspace_presentation.py` 2, `preview/runtime.py` 1,
`tests/backend_p0/test_workspace_read_provider.py` 1.

### 8.1 The shape of the collision

Both units added columns to the *same* table at the *same* position, which is why the repository
file alone held 19 hunks. The resolution is a superset, not a side: `ActivityMaster` now ends
`cost_account_id`, `suspend_date`, `resume_date`, `primary_resource_id` (`:71`), the select list
ends in that order (`:205`), and every reader slices the stored prefix through
`_ACTIVITY_MASTER_PREFIX_WIDTH = 25` (`:213`) — 21 for the select indices, 22 suspend, 23 resume,
24 primary resource — with `project_revision` at `row[25]`. Both dialects create or alter all
three columns, the INSERT writes 27 columns and the UPDATE assigns 24. PRO-004's own positional
helpers still decode indices 22 and 23, and `_from_row` reads `primary_resource_id` from 24.

`apps/web/src/main.ts` and `project_lifecycle_routes.py` collided for the same reason in a smaller
form: both sides appended to the same activity record type, the same PATCH payload and the same
route body. Each union keeps both units' lines in the order the file reads them — the RES-006
writer block at `:3491-3525` first, then main's `suspend_date`/`resume_date`/`activity_type`
resolution — and the constructor call passes `primary_resource_id=primary_resource_id,` (`:3616`)
beside main's `suspend_date=`/`resume_date=`.

### 8.2 The one place a side had to be chosen

`preview/runtime.py` had to pick a `presentation_initializer`. RES-006 wired
`ensure_project_presentation(fields, layouts, scope)`, which reaches
`ACTIVITY_PRESENTATION_FIELD_IDS` but installs the default layout over a project's saved column
order. Main wired `backfill_curated_fields(fields, scope)` precisely so that a saved order is
never rewritten, and added `tests/test_preview_curated_field_backfill.py` to hold that behaviour;
but `CURATED_FIELD_IDS` does not contain the primary-resource pair. Taking either side whole
breaks the other. The merged tree keeps main's function and widens its target set
(`runtime.py:917`):

```python
wanted = tuple(dict.fromkeys((*CURATED_FIELD_IDS, *ACTIVITY_PRESENTATION_FIELD_IDS)))
missing = tuple(field_id for field_id in wanted if field_id not in seeded)
```

so RES-006's pair is reachable in the preview (`:644` passes the initializer) while main's
layout-preservation test still passes. Browser scenario 06 is the behavioural check that the pair
really is addable to a table.

### 8.3 Two guards, both with controls

*Tests-file union.* `tests/backend_p0/test_workspace_read_provider.py` conflicted in one hunk that
sat across a `try:`/`finally:` boundary, so a naive concatenation of both sides left a `try` with
no `finally` at line 543. The merged file restores `finally: connection.close()` and holds ten
top-level tests (seven from the base, two from this branch, one from main). Because of that trap
the sweep runs `compile()`, not a parser-only check, over every Python file in the branch's delta
against the pre-work base `4223ae865`: **33 files scanned, 0 failures**
(`res006-combined-compile-sweep.txt`). The delta is 33 rather than this unit's own file count
because the merge carried main's Python changes into the same range.

*Column consistency.* A purpose-built static checker
(`%LOCALAPPDATA%\cubi-gates\check-merge-amr.py`, transcript `res006-merge-checker.txt`) rejoins
adjacent string literals into the SQL the driver would receive and compares column lists against
placeholder counts, against the select prefix, against the migration tuple and against the
dataclass. It reports `RESULT=OK` on `768b46e42` with `PRIMARY_ROW_INDEX=24`,
`suspend_date` at row index 22 and `resume_date` at 23, and all three columns present on both
dialects. It is not vacuous: on the RES-006 tip `83d5013eb` it prints explicit `RESULT=FAILED`
lines for the missing suspend/resume columns and exits 1, and on the pre-work base `4223ae865`
and on main `69da22944` it exits 1 while reading a file that does not yet define
`_ACTIVITY_MASTER_PREFIX_WIDTH`. Those two abort rather than itemise, so the load-bearing control
is `83d5013eb`.

### 8.4 Gates and witnesses re-measured on `768b46e42`

Counts are recorded per run and never summed across §4.

| Run | Printed result | Transcript |
| --- | --- | --- |
| `npm run typecheck` | exit 0, no diagnostics | `res006-combined-2026-12-13-typecheck.txt` |
| `npm run build` | exit 0, `Done in 22355ms`; served `dist/web/src/main.bundle.js` = **5,254,277 bytes**, sha256 `b3e750b8…4e6ed7` | `res006-combined-2026-12-13-build.txt` |
| `npm test` | **2137 tests / suites 11 / 2137 pass / 0 fail / 385646.19 ms**, then **16 tests / 16 pass / 0 fail / 3219.31 ms** | `res006-combined-2026-12-13-npmtest.txt` |
| the six backend suites the clause touches (the five of §4 plus main's `test_preview_curated_field_backfill.py`) | **83 passed in 62.43 s** | `res006-combined-2026-12-13-targeted.txt` |
| module origin of the imported package | first `PACKAGE_PATHS` entry and all three `MODULE_ORIGIN_*` lines resolve inside `cubi-line3-sch007\src`; `construction_pm` is a namespace package, so the other clone's path also appears in `PACKAGE_PATHS` and is what the pin guards against | `res006-combined-2026-12-13-module-origin.txt` |
| served HTTP witness, 19 steps, fresh database on port 4189, `CUBI-REF-003` | **19/19 steps passed**, `SERVED_EXIT=0`, and `res-006-served-combined.json` records `"tested_code_sha": "768b46e42898be06f2c3f28fa7bb16670d35622b"` | `res006-served-witness-combined.txt` |
| browser witness, 11 scenarios over the bundle that the run above built | **11/11 scenarios passed**, `BROWSER_EXIT=0`, `res006-primary-resource-v26.json` records `"testedCodeSha": "768b46e42"` | `res006-browser-witness-combined.txt` |
| whole `py -3 -m pytest -q` suite | **no count is claimed from this head.** The run stood at 79% with 0 `FAILED` and 0 `ERROR` lines when the planned `chkdsk` restart ended it; the partial transcript was discarded rather than committed, because an unfinished run is not evidence. The whole-suite gate is the §9 run on the final head. | — |

The two witnesses ran in §7's order against one fresh preview database (HTTP first, then the browser
run extends the same database), and the script closed its own server: `SERVER_CLOSED`. The eight
PNGs in this bundle are now the `768b46e42` run; `res006-served-witness.txt` and
`res006-browser-witness.txt` stay as the `b4122a70a` transcripts.

### 8.5 Citation re-pointing

§3 now cites `768b46e42`. The pointers that moved, with their `b4122a70a` values:

| Symbol | `b4122a70a` | `768b46e42` |
| --- | --- | --- |
| `activity_master_repository.py` field | `:68` | `:71` |
| `activity_master_repository.py` `INVALID_PRIMARY_RESOURCE_ID` raise | `:141` | `:144` |
| `activity_master_repository.py` prefix constant | `= 23` at `:187` | `= 25` at `:213` |
| `p6_workspace_presentation.py` curated pair | `:70-71` | `:74-75` |
| `main.ts` editor picker block | `:6024-6061` | `:6158-6195` |
| `main.ts` PATCH send | `:6089` | `:6245` |
| `project_lifecycle_routes.py` writer block | cited as `:3490-3527` | `:3491-3525` (re-read; the old range was one line wide at each end) |

Unchanged on both heads: `workspace_read_provider.py:563` and `:580-583`,
`p6_resource_master_repository.py:98` and `:178-187`, and the `p6_field_registry_repository.py`
comment at `:496-501`. `workspace-activity-details.ts:825` is a pre-work-tree citation and keeps
the head it was read from, because that file belongs to another line's tree.

### 8.6 CI per head

CI runs against the PR head, and the PR head is now the docs-only successor of the witnessed code
head. That substitution is safe to read here because it is measured rather than assumed:
`git diff --name-only 768b46e42..339d51ad5` lists 20 files, **0 of them outside `docs/`**, and
`git diff --stat 768b46e42..339d51ad5 -- src apps` prints nothing, so the two heads carry identical
code. CI on `339d51ad5` is therefore CI on the tree both witnesses ran against.

`gh api repos/…/commits/339d51ad5/check-runs` and `…/status` were polled to settlement
(`$LOCALAPPDATA\cubi-gates\ci-339d51ad5.txt`, copied here as `res006-ci-339d51ad5.txt`). At poll 9,
2026-12-13T10:38:48Z, **eleven check runs had all settled `completed :: success`**:
`test (3.11)` 10:29:45Z, `test (3.12)` 10:36:59Z, `test (3.13)` 10:29:33Z, `postgres` 10:23:02Z,
`web` 10:25:28Z, the four `typecheck (apps/*)` jobs 10:21:40–10:22:25Z, and
`Vercel Preview Comments` 10:22:23Z. The separate commit-status API, which is not the same object as
a check run, reported `combined=success` with `Vercel – cubi-web-preview :: success ::
"Deployment has completed"`. That is the first head on this row where the Vercel quota redness §5.3
carried on `b4122a70a`, `d6556c956` and `cdb33e7d5` is absent, so every leg and every context is
green together rather than green-but-for-the-account.

### 8.7 Park record — 2026-12-13

The round was parked for a planned `chkdsk` and restart. Nothing was merged into `main`, and no
new unit, PR or merge was opened at park time.

* Branch `feat/line3-res006-primary-resource`, HEAD `339d51ad5`, and
  `origin/feat/line3-res006-primary-resource` = `339d51ad5`: this round's code, register row,
  §8 prose, gate transcripts and both witnesses are committed and pushed.
* One untracked file remains, deliberately: `res006-pytest-combined.txt`, the whole-suite run that
  was still executing (79% at the last read, no `FAILED`/`ERROR` line observed up to that point). An
  incomplete transcript is not evidence, so it is neither committed nor quoted as a count, and the
  restart will end the run.
* No stale locks and no half-finished history: the worktree's git directory
  (`consttruction-pm-platform/.git/worktrees/cubi-line3-sch007`) holds no `index.lock`, no
  `MERGE_HEAD` and no rebase directory, so there is nothing to abort and nothing to protect.
* Owed before this row can be merged, in order: merge current main `829611d48` into the branch
  (verified conflict-free beforehand — `git merge-tree --write-tree --name-only HEAD origin/main`
  printed a tree OID and exited 0), re-run typecheck / build / `npm test` / the six targeted suites,
  both witnesses and the whole suite on that final head with `CUBI_TESTED_CODE_SHA` set to it, fill
  §9 and the 2026-12-13 §2.1 history row with those numbers, then squash-merge #2406.
  `%LOCALAPPDATA\cubi-gates\res006-final-gates.sh`, `res006-final-witnesses.sh` (port 4190, fresh
  database, `-final` transcripts so this head's evidence is not overwritten) and
  `res006-full-pytest-final.sh` are already written for that pass.
* `feat/line3-issue002-issue-navigator` at `6ed2a9c59` is also conflict-free against
  `829611d48` by the same `merge-tree` test, so the next unit can be advanced onto the new main
  without a resolution pass.


Reactivation, same day: the interrupted run left `res006-pytest-combined.txt` behind at 79%, and that
partial file was deleted rather than committed — §8.4's suite row now says outright that this head
carries no whole-suite count. `origin/main` had moved again in the meantime, to `74a3db721`, whose
delta over `829611d48` is the single file `docs/deploy/PRODUCTION_VERCEL.md`. `git merge-tree
--write-tree --name-only HEAD origin/main` printed a tree OID and exited 0, so the merge onto that
head is conflict-free, and §9 records the resulting final head together with the full set of
measurements re-entered on it.

## 9. The final head `7f0299147` — merged onto current main, and the closing measurement set

### 9.1 What the restart broke, and how it was repaired

`origin/main` had moved again while the host was offline, to `74a3db721`, and the C: cleanup had
removed the sibling worktree `cubi-line3-sch006`. That mattered because this checkout's
`apps/web/node_modules` was not a directory but a symlink into that sibling
(`node_modules -> …/GitHub/cubi-line3-sch006/apps/web/node_modules`, created 2026-12-11), so the
link was dangling and the first gate pass on the merged tree failed with
`'tsc' is not recognized as an internal or external command` in all three npm legs. `git status`
showed nothing missing — `node_modules` is ignored — which is why the failure looked like redness in
the code until the symlink was inspected. The repair is a toolchain restore, not a change to the
unit: the link was removed and `npm ci` installed the lockfile's 6 packages
(`res006-npm-ci.out`; `typescript` 5.9.3, `tsx`, `@types/node`, esbuild 0.28.2). No count was taken
from the failed pass.

### 9.2 The merge itself

`7f0299147` is a `--no-ff` merge with parents `2ec8844ee` (this branch, docs-only successor of
`768b46e42`) and `74a3db721` (main). Measured rather than assumed:

* main's delta over the previously merged `829611d48` is one file,
  `docs/deploy/PRODUCTION_VERCEL.md`; `git merge-tree --write-tree --name-only HEAD origin/main`
  printed a tree OID and exited 0 before the merge, and the merge itself reported no conflict.
* **None of the files this row cites differ between `768b46e42` and `7f0299147`** —
  `git diff --name-only 768b46e42..HEAD -- activity_master_repository.py project_lifecycle_routes.py
  p6_workspace_presentation.py preview/runtime.py workspace_read_provider.py
  p6_resource_master_repository.py p6_field_registry_repository.py apps/web/src/main.ts` prints
  nothing — so every line pointer in §3 and §8.5 holds verbatim on the final head.
* The merge's entire non-`docs/` delta is main's own work: 14 files under
  `src/construction_pm/scenario_*.py`, `apps/web/src/{workspace-view,scenario-merge-dialog}*` and
  `tests/test_scenario_*.py`. RES-006 touches none of them.

### 9.3 Gates on `7f0299147`

| Run | Printed result | Transcript |
| --- | --- | --- |
| `compile()` sweep over the branch's Python delta from `4223ae865` | **40 files scanned, 0 failures**, exit 0 (40 rather than §8.3's 33 because main's scenario files joined the same range) | `res006-final-2026-12-13-compile-sweep.txt` |
| column-consistency checker on the merged repository file | `RESULT=OK`, `CHECKER_EXIT=0`, `PRIMARY_ROW_INDEX=24`, suspend at row 22 and resume at row 23, `POSITIONAL_BOUNDARY_LITERALS=['0','5','9'] STALE=[]` | `res006-final-2026-12-13-merge-checker.txt` |
| `npm run typecheck` | exit 0, no diagnostics | `res006-final-2026-12-13-typecheck.txt` |
| `npm run build` | exit 0, esbuild `Done in 4727ms`; served `dist/web/src/main.bundle.js` = **5,254,614 bytes**, sha256 `663f34fdcd7d558bbc11a6ab53127f261f876debe55b9499bfb75815e44d7851` | `res006-final-2026-12-13-build.txt` |
| `npm test` | **2138 tests / 11 suites / 2138 pass / 0 fail / 129029.27 ms**, then **16 tests / 16 pass / 0 fail / 839.74 ms** (one more client test than `768b46e42`'s 2137 — main's scenario work added it; the count is this run's own) | `res006-final-2026-12-13-npmtest.txt` |
| the six backend suites the clause touches | **83 passed in 51.97 s** | `res006-final-2026-12-13-targeted.txt` |
| module origin | first `PACKAGE_PATHS` entry and all three `MODULE_ORIGIN_*` lines resolve inside `cubi-line3-sch007\src` | `res006-final-2026-12-13-module-origin.txt` |

### 9.4 Witnesses on `7f0299147`

Two passes were needed, and both failures were in the harness rather than in the unit, so they are
recorded here instead of being quietly re-run:

* **The readiness probe lied.** The first pass launched the preview server and declared it ready
  after one second, then both legs failed with `WinError 10061` and
  `PREVIEW_DID_NOT_START: fetch failed`. The probe compared `curl -w %{http_code}` output against the
  string `000` while also `|| echo 000`-ing on failure, so a refused connection printed `000000`,
  which is not `000`, and the loop exited as though the port were bound. The server answers `/login`
  after 6–9 s with a fresh database. The loop now accepts only a real `200/302/401/404`, and the
  aborted pass is quoted nowhere as a count.
* **Port 4190 is on the browser's restricted-port list.** With the probe fixed the served leg passed
  (19/19) but the browser leg still could not reach the same server. `node:http` and `curl` both got
  `HTTP 200` from `http://127.0.0.1:4190/preview/health`, while `fetch` on that URL failed with
  `cause: bad port` — and on the unused neighbours 4188, 4189 and 4191 the same call failed one layer
  lower, with `connect ECONNREFUSED`. That difference is the port number and not the server: nothing
  is listening on those three, whereas on 4190 the request never leaves the URL parser, because the
  port sits on Chromium's/undici's restricted-port list that this Node build also enforces. The run
  moved to **port 4192**, verified reachable by node's own `fetch`, with a fresh database and a fresh
  server, and the readiness gate now comes from that same `fetch` rather than from `curl`, so the two
  witnesses can no longer be told "ready" on an address they cannot use. No threshold, bundle or
  product setting was changed to get either leg green.

| Witness | Result on `7f0299147` | Transcript |
| --- | --- | --- |
| served HTTP, 19 steps | **19 of 19 steps passed**, `SERVED_EXIT=0`; `res-006-served-final.json` records `"tested_code_sha": "7f0299147a881a83caab5f657113f701cc437446"` — the full SHA of the head this section measures. The refusals are in the transcript: stale write → `409 REVISION_CONFLICT` with the stored value and revision untouched, unregistered id → `400 P6_ACTIVITY_PRIMARY_RESOURCE_NOT_FOUND`, delete while referenced → `409 RESOURCE_IN_USE` with `activity_primary_resources: 1`, delete after clearing → `200` | `res006-served-witness-final.txt`, `res-006-served-final.json` |
| browser, 11 scenarios | **11 of 11 scenarios passed**, `BROWSER_EXIT=0`; `res006-primary-resource-v26-final.json` records `"testedCodeSha": "7f0299147"`, `"passed": 11`, `"failed": 0`, 0 exceptions and 0 console errors, and scenario 11 is the run-wide "no unexpected exception, console error or 5xx" check. All eight PNGs in the bundle carry this run's timestamp (19:49), and the run's own proof is the JSON's `testedCodeSha` rather than the frames: seven of the eight re-rendered byte-identical to `768b46e42`'s pass because those screens are deterministic, and `09-cleared-en-1440.png` differs by 40 bytes | `res006-browser-witness-final.txt`, `res006-primary-resource-v26-final.json` |

The server closed cleanly at the end of the run (`SERVER_CLOSED`), on its own SQLite file under
`%LOCALAPPDATA%\cubi-gates`, not on the deployed app.

### 9.5 CI on the closing head

CI ran on `7f0299147` itself, the head both witnesses measured — not on a docs-only successor as in
§8.6 — because the branch was fast-forward-pushed before any further commit. The watcher settled at
poll 10, 2026-12-13T16:38:27Z (`res006-ci-7f0299147.txt`), and the two API objects are recorded apart:

* `GET /commits/7f0299147/check-runs` reports `TOTAL=10` and **all ten `completed :: success`**:
  `test (3.11)` 16:37:44Z, `test (3.12)` 16:30:31Z, `test (3.13)` 16:36:40Z, `postgres` 16:23:00Z,
  `web` 16:24:34Z, `typecheck (apps/client-sync)` 16:22:01Z, `typecheck (apps/mobile)` 16:21:57Z,
  `typecheck (apps/desktop)` 16:22:08Z, `typecheck (apps/web)` 16:22:47Z,
  `Vercel Preview Comments` 16:22:26Z.
* the separate commit-status API reports `combined=success` with
  `Vercel – cubi-web-preview :: success :: "Deployment has completed"`, so the account quota that
  §5.3 carried on `b4122a70a`, `d6556c956` and `cdb33e7d5` is absent here too.

Nothing is red on this head in either object. The whole-suite number is the remaining line:
`res006-full-pytest-final.sh` ran `pytest -q -p no:cacheprovider` over this checkout with
`PYTHONPATH` set to its own `src`, writing `res006-pytest-final.txt` beside the other
`7f0299147` transcripts. It is the first whole-suite count attached to this row — §8.4 deliberately
carried none, because the run on `768b46e42` was ended by the planned restart at 79%. §9.6 records what
that run printed, including the one failure in it.

### 9.6 The whole-suite result and the one red mark in it

The run ended `1 failed, 8191 passed, 394 skipped, 33 warnings, 17 subtests passed in 5175.30s
(1:26:15)`, `FULL_PYTEST_EXIT=1`. It is recorded as it printed, not as a pass.

The failure is `tests/test_document_scan_http.py::test_concurrent_scans_return_independent_verdicts`,
which raises `DocumentScanUnavailable: SCANNER_UNAVAILABLE` out of
`src/construction_pm/document_scan_http.py:131` after the test's own
`ThreadingHTTPServer` recorder died writing its response:

```
File "…\tests\test_document_scan_http.py", line 52, in do_POST
    self.wfile.write(RECORDER.response)
File "…\Lib\socketserver.py", line 845, in write
    self._sock.sendall(b)
ConnectionAbortedError: [WinError 10053] An established connection was aborted by the software in your host machine
```

Four such aborts appear on stderr, immediately after the `[ 49%]` progress marker; the run's first
half is where the socket layer failed, and the summary attributes one of them to the assertion. The
attribution of this failure to anything other than the host is ruled out by measurement:

* **The code is not this unit's.** `git diff --quiet origin/main..HEAD --
  tests/test_document_scan_http.py src/construction_pm/document_scan_http.py
  src/construction_pm/document_scan.py` prints nothing (both the test and the module are byte-identical
  to main), and `git diff --name-only 4223ae865..HEAD | grep -i document_scan` returns no files —
  this branch touches nothing in that subsystem. The test was added on 2026-11-13 by `b80dd8f7b`
  (PR #1843), another line's work.
* **It passes on this head when re-run.** `tests/test_document_scan_http.py` alone: `9 passed in
  3.81s`; the named test alone, five consecutive times: `1 passed in 1.51 / 1.81 / 2.17 / 2.26 /
  1.76 s` — six green re-runs, in a transcript of their own
  (`res006-final-2026-12-13-reflap-document-scan.txt` for the file re-run). Those re-runs happened
  while ISSUE-002's own whole-suite pass was already saturating the same four threads, so they are not
  a "quieter machine" result.
* **CI's three Python legs are green on the very same head** (`res006-ci-7f0299147.txt`, §9.5):
  `test (3.11)` / `test (3.12)` / `test (3.13)` all `completed :: success`, and that workflow runs the
  repository suite. So the same code with the same test is green in CI and red once locally on a
  `WinError 10053` from a loopback socket — which is what a saturated 2-core host does to a
  thread-per-request test server, and the reason this row keeps the local whole-suite count separate
  from the gate figures.

No product file, threshold, fixture or setting was changed for this result; nothing was re-run into
submission. The honest statement on the row is the one written there: **8,191 passed / 394 skipped /
1 failed**, with that one failure being main's own loopback-socket flake, green in six re-runs and in
CI on this head.

### 9.7 Merge of #2406

The owner pre-authorized this merge for the point at which every real check on the final head was green.
At the time of writing that set is: gates §9.3 (compile sweep, column checker, typecheck, build, client
suites, targeted suites, module origin), witnesses §9.4 (19 of 19 and 11 of 11, both stamped with this
head), CI §9.5 (ten check runs and the commit status, both objects green), and the whole suite §9.6 —
whose single red is main's own loopback test, green in six re-runs on this head and green across CI's
three Python legs. GitHub reports the PR `mergeable=MERGEABLE` / `mergeStateStatus=CLEAN` with
`headRefOid=7f0299147a881a83caab5f657113f701cc437446` while `refs/heads/main` is still `74a3db721`, the
commit already carried as this head's second parent, so the merge introduces no delta beyond what is
measured above.

It is executed as a squash, never as a direct push to `main` and never with force, so the commit that
lands carries the tree this section measured. The landing SHA is recorded in the same day's §2.1 history
row rather than here: that row is written after main moves, and a SHA quoted before the merge would be a
prediction rather than a measurement.

