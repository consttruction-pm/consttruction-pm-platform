# RES-006 — an activity carries a primary resource distinct from its assignment set

Matrix row: `RES-006` in
`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`.
Acceptance clause: "Setting the primary resource persists under revision control,
appears in the table and Details, and clears symmetrically."

Branch `feat/line3-res006-primary-resource`. Both witness records name the same tested head,
`a22506c73` — `origin/main` merged into this branch after its last behavioural change — and the
only commits after it touch this evidence bundle and the matrix row. The numbers in §4 and §5 are
copied out of the JSON records that sit next to this file, not retyped from memory.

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
| `src/construction_pm/activity_master_repository.py` | `ActivityMaster.primary_resource_id` (`:68`), stored and read in both directions; `validate()` (`:141`) trims, treats empty as `None`, caps at 120 characters and raises `INVALID_PRIMARY_RESOURCE_ID`. Mirrors the `cost_account_id` rules. |
| `src/construction_pm/http/project_lifecycle_routes.py` | `:3490-3527`: PATCH preserves an absent key, an empty string clears, `null` clears, an over-long or malformed id is refused with `INVALID_PRIMARY_RESOURCE_ID`, a register that cannot be read is refused with `P6_RESOURCE_MASTER_UNAVAILABLE`, and an id the register does not hold is refused with `P6_ACTIVITY_PRIMARY_RESOURCE_NOT_FOUND` — all as HTTP 400, and none of them touching the stored row. |
| `src/construction_pm/p6_activity_master_api.py` | The DTO carries `primary_resource_id`, so a read-back can distinguish "absent" from "cleared". |
| `src/construction_pm/p6_resource_master_repository.py` | `:98` defines `RESOURCE_IN_USE`; `:178-187` counts `activity_primary_resources` on both the blocking and the clean path, so a resource delete answers `RESOURCE_IN_USE` while an activity still points at the resource. |
| `src/construction_pm/backend_p0/workspace_read_provider.py` | `:563` always emits `activity.primary_resource_id` (empty string when unset); `:580-583` emits `activity.primary_resource` only when the register resolved the stored id, so a dangling reference shows as absent rather than echoing the id. |
| `src/construction_pm/p6_workspace_presentation.py` | `:70-71` add the pair to the curated catalogue; `ensure_project_presentation` became additive, so a project seeded before an addition backfills the missing entries instead of freezing at its first seed. |
| `src/construction_pm/preview/runtime.py` | The preview now passes `presentation_initializer` to `P6FieldRegistryApplicationService`, as the deployed composition already did. Before this, a project whose registry was never provisioned read **zero** fields. |
| `src/construction_pm/p6_field_registry_repository.py` | Comment only (`:496-501`): the field's own note claimed the preview leaves the initializer unset. That was the defect, not the design; the note now states that both compositions set it and the initializer only backfills. |
| `src/construction_pm/deployment/production_runtime.py`, `src/construction_pm/http/production_composition.py` | Wiring so the activity route can reach the resource register in both compositions. |
| `apps/web/src/main.ts` | `:5987-6024`: the inline activity editor offers a `select` named `primary_resource_id` built from the resource dictionary (`buildResourceChoices`), keeps the stored id selectable even when it is inactive or the register read failed, adds an explicit "No primary resource" clear, and `:6052` sends the value in the PATCH. Never a free-text box. |
| `tests/` | 74 passing tests across the five files the clause touches (§4). |

## 4. Gates

Every figure is the printed result of a run on the merged tree; the transcripts are the `.txt`
files beside this document, and the command for each is §7.

| Run | Printed result | Transcript |
| --- | --- | --- |
| the five suites the clause touches (`test_activity_master_repository`, `test_p6_activity_master_http_routes`, `test_p6_resource_http_routes`, `backend_p0/test_workspace_read_provider`, `test_p6_workspace_presentation`) | **74 passed in 11.15 s** | `res006-groupA.txt` |
| `npm run typecheck` (tsc --noEmit) | exit 0, no diagnostics | `res006-typecheck.txt` |
| `npm run build` | exit 0; the served bundle `dist/web/src/main.bundle.js` = **5,135,980 bytes**, placed before the browser witness because `/app` serves that bundle | `res006-build.txt` |
| `py -3 -m pytest -q` — the whole suite, `testpaths = ["tests"]`, CPython 3.13.9 | **8025 passed, 394 skipped, 33 warnings, 17 subtests passed in 3811.16 s (1:03:31)**; the transcript contains no `FAILED` or `ERROR` line and no "short test summary info" section (each counted 0), and the 394 skips are the postgres families that self-skip without a DSN (§7) | `res006-pytest-merged.txt` |
| `npm test` — `tsx --test src/*.test.ts`, then `node --test preview-server.test.mjs` | **2065 tests / 2065 pass / 0 fail**, then **16 tests / 16 pass / 0 fail** (the two halves print their own `ℹ` block; the file carries `ℹ fail 0` twice and no `✖` or `not ok` line) | `res006-npmtest.txt` |
| `npm run preview:smoke` | "CUBI preview smoke passed (26 checks)." — 26 `smoke ok` lines, no failure line | `res006-smoke.txt` |

The client suites count 2,081 passing tests here against the 2,007 recorded for the
Tracking-layouts unit on 2026-12-10: the difference is `origin/main`'s own added tests, not this
branch's — this unit adds no `*.test.ts` file.

One measurement caveat worth keeping: the detached `.cmd` wrapper was written with LF line endings,
and `cmd` drops the `echo *_EXIT=%ERRORLEVEL%` lines in that form (the plain `echo` markers landed
fine). So the gate verdicts above rest on the printed summary lines inside each transcript, which is
what a green run of these tools is made of, not on an echoed exit code. The typecheck and build exit
codes are from the shell that ran them directly and are present in their transcripts.


## 5. Witnesses

Both records next to this file carry the head they exercised (`tested_code_sha` in the
served JSON, `testedCodeSha`/`gitHead` in the browser JSON), so the numbers below are read
off runs of this tree rather than of a working directory. Both witnesses were re-run, not
carried over, after `origin/main` was merged into this branch: the merge brought one commit
(line 5's Publish-layouts witness, which also edits `apps/web/src/main.ts`), the client was
rebuilt for it, and every figure in §4 and §5 is from that combined tree.

### 5.1 Served witness — HTTP against `CUBI-REF-003`, 19 of 19 steps

`res-006-served-witness.py` drives the preview runtime on loopback against the 180-activity
reference project, seeding its resources through the register (`RES006035201`,
`RES006B035201`; the ids carry the run's timestamp). Each row is a step name from
`res-006-served.json` and the value it recorded.

| Half of the acceptance clause | Steps | Recorded value |
| --- | --- | --- |
| persists under revision control | `set-primary-resource-persists`, `read-back-persisted-and-revision-bumped` | 200; stored `RES006035201`; revision 1 → 2 |
| | `dto-carries-primary-resource` | before the write the DTO reads `null`, so "absent" is distinguishable from "cleared" |
| a stale revision cannot overwrite it | `stale-revision-refused`, `refusal-kept-stored-value` | 409 `REVISION_CONFLICT`; stored value and revision 2 unchanged |
| the id must belong to the register | `unknown-resource-refused`, `refusal-left-revision-unchanged` | 400 `P6_ACTIVITY_PRIMARY_RESOURCE_NOT_FOUND`; revision left at 2 |
| an absent key preserves the value | `absent-key-preserves` | 200; still `RES006035201`; revision 3 |
| appears in the read model | `read-model-carries-cells`, `read-model-resolves-name` | `activity.primary_resource_id` = `RES006035201`, `activity.primary_resource` = "RES-006 crew" |
| clears symmetrically | `clear-by-empty-string`, `re-point-then-clear-by-null` | empty string → returned `null`; after a re-point, `null` → `null` |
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
the client to go quiet instead of for its first read.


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
# served witness (HTTP only)
py -3 docs/workspace/evidence/line3-res006-primary-resource-2026-12-11/res-006-served-witness.py 4189 res-006-served.json

# browser witness — needs a FRESH preview database, because scenario 01 asserts the
# default layout and scenario 06 persists the two columns into the saved layout
py -3 -m construction_pm.preview.server --database <temp>/res006-browser.sqlite3 --port 4189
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

