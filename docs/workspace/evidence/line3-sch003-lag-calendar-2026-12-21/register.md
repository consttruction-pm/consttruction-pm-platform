# Line 3 — SCH-003 per-relationship lag-calendar editor, and the SCH-002 shared-core witness

Date: 2026-12-21. Branch: `feat/line3-sch003-lag-calendar-editor`.
Base: `31d5aa09a` (main at the start of the unit). Code commit: `8fa684c99`.
Re-gated head after merging `origin/main` `2adf26403`: `3c82dcc06`.
Matrix rows: lines 79 (SCH-002) and 80 (SCH-003) of
`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`, plus one new section
2.1 row.

## What Help v26 says (grepped on this tree)

`docs/reference/help/engineering-v26/pages.txt:32043-32048` (Chapter 14, "General tab - Schedule
Options dialog box", footer `Page 78 of 187`):

> Calendar for scheduling Relationship Lag: Select a calendar to calculate the lag between
> predecessors and successors for all activities. If you do not select a calendar, Successor
> Activity Calendar is used to calculate lag. You can calculate lag based on the Predecessor
> Activity Calendar; calculate lag based on the 24 Hour Calendar that uses continuous work periods;
> or calculate lag using the Project Default Calendar which is the calendar selected as Default for
> New Activities on the Defaults tab of Project Details.

`docs/reference/help/engineering-v26/pages.txt:16179-16188` ("Choose a calendar for relationship
lag", footer `Page 34 of 61`): the procedure is Tools, Schedule, Options, then "select a calendar in
the Calendar for Scheduling Relationship Lag field", followed by the Note "Lag entered in a unit
other than hours is converted to hours based on the predecessor activity's calendar." The same Note
repeats at `pages.txt:32049-32050`. A corpus search of `engineering-v26` and `user-guide-v26` for
"Relationship Lag" answers four places, all of them this field: the table-of-contents entry at
`pages.txt:598` (whose page column also reads 34), the procedure and its Note at
`pages.txt:16179-16188`, and the field description and Note at
`pages.txt:32043-32050`.
So Help describes one project-wide selector.

## What the platform had before this unit

`ScheduleOptions.relationship_lag_calendar` stored the project-wide field, and the shared
calculation core already resolved a per-relationship row (`resolve_relationship_lag_resolvers`,
whose fallback at `src/construction_pm/scheduling/calendar_context.py:402` is `SUCCESSOR`), but no
API outside import could write that row and no panel could show it. Matrix line 80 therefore said
"repository/composer support but no editor".

## What this unit adds

**Server** — `src/construction_pm/p6_relationship_lag_api.py` (366 lines): contract
`P6_RELATIONSHIP_LAG_API_VERSION` :57, Help's four policies :60-65, the two fixed-calendar options
:70-72, `P6RelationshipLagAPI` :158 with `get` :169, `list` :181, `save` :188, `clear` :232 —
`PROJECT_READ` for reads, `PROJECT_WRITE` for writes, scope and checkout-lease guards on both.
`_validate_reference` :272-341 refuses at write time everything the composer refuses at schedule
time: `RELATIONSHIP_LAG_MODE_UNSUPPORTED` under TIME_AWARE (:299, mirroring the core's own
`TIME_AWARE_RELATIONSHIP_LAG_ASSIGNMENTS_UNSUPPORTED` at
`src/construction_pm/scheduling/authoritative_schedule.py:268`),
`RELATIONSHIP_LAG_RELATIONSHIP_NOT_FOUND` (:303), `RELATIONSHIP_LAG_AMBIGUOUS_PAIR` (:311),
`RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION:<OPTION>` for the two fixed calendars (:316),
`RELATIONSHIP_LAG_INCOMPLETE_CALENDAR_REFERENCE` (:321), and the calendar / kind / published-snapshot
refusals (:327, :332, :338). So a stored value can never be one the next run would reject.

**Reach** — `src/construction_pm/http/project_lifecycle_routes.py:5001-5075` (GET/POST/DELETE on
`/api/projects/{id}/p6/relationships/{rel}/lag-calendar`, audited as `relationship.lag_calendar`
:5040 and `relationship.lag_calendar.clear` :5062) and `:4938-4954` (the whole-register read
`/api/projects/{id}/p6/relationships/lag-calendar`). Refusals map through `_relationship_lag_error`
:12943 to 404 / 409 `RELATIONSHIP_LAG_STALE_REVISION` (:12958) / 400, and all three verbs answer
`ROUTE_NOT_FOUND` while the API is uncomposed (:4942, :5010).

**Storage** — `delete_relationship_lag` added to both twins, row-locked and revision-guarded like the
save path: SQLite `src/construction_pm/calendar_master_repository.py:320`, Postgres `:629`.

**Composition** — `deployment/production_runtime.py:1457`, `http/production_composition.py:1525`,
`preview/runtime.py:2261`.

**Web** — `apps/web/src/relationship-lag.ts` (384 lines): `validateRelationshipLagDraft` :87 refuses
the draft locally with the server's own codes before a request leaves the panel,
`saveRelationshipLag` :190 reads the row and writes under the revision it just saw,
`clearRelationshipLag` :228 never deletes a row that is not there, `loadRelationshipLagRegister` :347
with `applyRelationshipLagRegister` :371 stamp the register onto the Logic rows as explicit nulls so a
cleared row cannot keep its old choice, and `relationshipLagCopy` :255 gives each refusal its own
en/fa paragraph. The Logic panel's row editor renders at
`apps/web/src/workspace-view.ts:8252-8275` (Help's four policies, a version-bound calendar reference
read out of the loaded catalogue, "Follow the project option", clear button), its submit branch is at
`:1732-1747` and its clear dispatch at `:2147`; `apps/web/src/main.ts:477-484` hydrates the register
and `:7161` / `:7179` re-hydrate it after every write or clear, so the panel re-reads the server
instead of patching the row locally.

## Documented divergence, and the limits recorded

The per-relationship grammar — the sub-route, the `""` sentinel meaning "follow the project option",
and the whole-register read — is CUBI's addition on top of Help's vocabulary, not a Help sentence.
Help names only the project-wide field, so the vocabulary (the four policies) is Help's verbatim and
the unselected state keeps Help's exact behaviour for every project that never opens the editor.

- A failed register read leaves every row displayed on the project option; the panel cannot tell
  "no override" from "unreadable register".
- `AuthoritativeScheduleInput.validate()` refuses every stored lag assignment under TIME_AWARE
  scheduling, so the editor refuses the write up front rather than storing a row the next run rejects.
- The editor is proven over the real WSGI app and the renderer, not in a served browser on this
  host, so both matrix rows stay WIRED_WRITE rather than VERIFIED.
- `ScheduleOptions.relationship_lag_calendar`
  (`src/construction_pm/scheduling/schedule_options.py:93`) defaults to `PROJECT_DEFAULT` while
  Help's unselected field means Successor Activity Calendar. The resolver's own fallback
  (`calendar_context.py:402`) is already `SUCCESSOR`, but
  `project_schedule_settings_repository.py:144-148` refuses a stored payload that omits any option
  field, so flipping the dataclass default changes behaviour for every untouched project rather than
  migrating a schema. It is carried as the next unit of this line, not slipped into this PR.
- The generated ledger row `docs/qa/tools/v26-help-parity-audit/help-coverage-matrix.tsv:481` keeps
  its `AREA_REVIEWED` verdict untouched: `build-help-coverage-matrix.mjs:301` derives that verdict and
  `:482` writes the file, so any hand edit there is overwritten by the next regeneration.

## Tests executed on the merged head `3c82dcc06`

| Leg | File | Result |
|---|---|---|
| pytest | `tests/test_p6_relationship_lag_api.py` | 21 passed |
| pytest | `tests/test_p6_relationship_lag_http_routes.py` | 16 passed |
| pytest | `tests/architecture/test_production_runtime_route_wiring.py` | 18 passed |
| pytest | `tests/test_authoritative_schedule_snapshot_composer.py` | 41 passed |
| web | `apps/web/src/relationship-lag.test.ts` | 19 tests, 19 pass, 0 fail |
| web | `apps/web/src/workspace-view.test.ts` | 153 tests, 153 pass, 0 fail |

`tests/integration/test_postgres_calendar_master_repository.py` gains
`test_postgres_relationship_lag_delete_mirrors_the_sqlite_guard`; it is skipped on this host because
no `CONSTRUCTION_PM_POSTGRES_DSN` is configured, and it runs in CI. `tsc --noEmit` exit 0. The builtin
`compile()` gate over the 11 Python files this unit touched reported 0 syntax errors.

The SCH-002 legs in `tests/test_authoritative_schedule_snapshot_composer.py` pin numbers, not
directions: publishing the same project twice, the successor start moves 2026-10-28 → 2026-10-29
because the override names the predecessor's Monday-Thursday calendar and Friday is a non-working day
there, and the register row carried inside the published snapshot is asserted field for field.

Web suites that import the shared view/model modules, run one at a time (37 suites, 675 tests,
0 fail):

| Suite | Tests | Fail |
|---|---|---|
| `activity-dissolve.test.ts` | 6 | 0 |
| `p6-api.test.ts` | 8 | 0 |
| `project-bootstrap.test.ts` | 43 | 0 |
| `workspace-activity-details.test.ts` | 34 | 0 |
| `workspace-activity-filters.test.ts` | 17 | 0 |
| `workspace-activity-scale.test.ts` | 5 | 0 |
| `workspace-activity-scope.test.ts` | 8 | 0 |
| `workspace-auto-reorg.test.ts` | 9 | 0 |
| `workspace-codes.test.ts` | 14 | 0 |
| `workspace-context-add.test.ts` | 5 | 0 |
| `workspace-contract.test.ts` | 9 | 0 |
| `workspace-desktop-shell.test.ts` | 87 | 0 |
| `workspace-filter-sort.test.ts` | 8 | 0 |
| `workspace-grouping.test.ts` | 6 | 0 |
| `workspace-localization.test.ts` | 11 | 0 |
| `workspace-model.test.ts` | 36 | 0 |
| `workspace-navigation.test.ts` | 4 | 0 |
| `workspace-network-box-template.test.ts` | 7 | 0 |
| `workspace-network-copy-from.test.ts` | 4 | 0 |
| `workspace-network-layout.test.ts` | 12 | 0 |
| `workspace-network-positions.test.ts` | 7 | 0 |
| `workspace-network.test.ts` | 7 | 0 |
| `workspace-presentation.test.ts` | 18 | 0 |
| `workspace-publish-layouts.test.ts` | 10 | 0 |
| `workspace-resize.test.ts` | 5 | 0 |
| `workspace-scheduling-reference.test.ts` | 5 | 0 |
| `workspace-tab-groups-view.test.ts` | 13 | 0 |
| `workspace-tab-groups.test.ts` | 30 | 0 |
| `workspace-trace-logic.test.ts` | 10 | 0 |
| `workspace-usage-spreadsheet-fields.test.ts` | 23 | 0 |
| `workspace-usage-spreadsheet-top.test.ts` | 12 | 0 |
| `workspace-view-submenu-navigation.test.ts` | 2 | 0 |
| `workspace-view.test.ts` | 153 | 0 |
| `workspace-wbs-display.test.ts` | 15 | 0 |
| `workspace-wbs-hierarchy.test.ts` | 10 | 0 |
| `workspace-wbs-milestones.test.ts` | 3 | 0 |
| `relationship-lag.test.ts` | 19 | 0 |

## Non-vacuity — seven planted mutants

| Mutant | Leg outcome | Restore |
|---|---|---|
| `M1-server-time-aware-guard` | 1 failed, 20 passed in 8.99s + 1 failed, 15 passed in 15.43s | restored byte-identical, sha256 `a04564b3874c` |
| `M2-server-ambiguous-pair-guard` | 1 failed, 20 passed in 10.13s | restored byte-identical, sha256 `a04564b3874c` |
| `M3-client-fixed-option-refusal` | ℹ tests 19 ℹ pass 17 ℹ fail 2 | restored byte-identical, sha256 `0823bff52186` |
| `M4-client-expected-revision` | ℹ tests 19 ℹ pass 18 ℹ fail 1 | restored byte-identical, sha256 `0823bff52186` |
| `M5-register-explicit-null-stamp` | ℹ tests 19 ℹ pass 18 ℹ fail 1 | restored byte-identical, sha256 `0823bff52186` |
| `M6-view-follow-project-branch` | ℹ tests 153 ℹ pass 152 ℹ fail 1 | restored byte-identical, sha256 `751ee3de4a3f` |
| `M7-register-route-guard` | 2 failed, 14 passed in 24.88s | restored byte-identical, sha256 `2b0e859173ec` |

## Re-gate across the merge

`origin/main` moved to `2adf26403` while this unit was in flight (24 files, including
`apps/web/src/main.ts`, the matrix, and the three composition files). `git merge-tree --write-tree`
predicted a clean merge, `git merge --no-ff origin/main` produced `3c82dcc06` with no conflict, and
`origin/main` is an ancestor of the landed head. The four files the mutant controls touch are
byte-identical between `8fa684c99` and `3c82dcc06`, so the controls carry across the merge; all six
baseline legs and the compile gate were re-run on the merged head, and the full web sweep above is
from the merged head.

## Ledger effect

Matrix line 80's clause "per-relationship lag-calendar assignment has repository/composer support but
no editor" is rewritten (the override is now written, read, listed and cleared over HTTP and edited
from the Logic panel); matrix line 79 gains the numeric witness leg for the lag half of the shared
core. Both rows stay WIRED_WRITE. One section 2.1 row records the change with this register as its
evidence cell.
