# Engineering Import Fidelity Matrix

**Revision:** 2026-12-11 (third)
**Evidence gate:** `CUBI_ROUNDTRIP_EVIDENCE`
**Evidence file:** [`roundtrip.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/roundtrip.json)
**Browser evidence:** [`browser-e2e.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/browser-e2e.json) · [`browser-e2e.md`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/browser-e2e.md)
**Witness:** [`docs/qa/tools/workbook-roundtrip-witness/witness.py`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/qa/tools/workbook-roundtrip-witness/witness.py) · tables regenerated with [`matrix_tables.py`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/qa/tools/workbook-roundtrip-witness/matrix_tables.py)
**Contract:** [`P6_EXCHANGE_API_CONTRACT.md`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/engineering/P6_EXCHANGE_API_CONTRACT.md)

This revision replaces the 2026-12-11 revision of the same file. That revision stated
"Fields compared: 2,958 (87 fields × 34 records)", "EXACT_MATCH: 2,958 (100%)", a
16-row test table ending in "**Total** | **230** | **230**", and an entity list of
"87 fields across 13 entity types". None of those figures were produced by a single
run: multiplying a field count by a record count is not a measurement, module counts
from overlapping suites were added together, and the workbook does not carry the 13
entities it claimed. The figures below are copied from `roundtrip.json`, which one
witness run wrote.

## Status vocabulary

A capability has to earn each status separately. A passing library function or unit
test does not produce any of them.

| Status | What must be observed |
| --- | --- |
| `IMPLEMENTED` | The canonical service, the application route and the UI action exist and are reachable through authorization, in the committed source. |
| `SYNTHETIC_FIDELITY_VERIFIED` | Field-level fidelity proven for fixture data built inside a test. |
| `PERSISTED_FIDELITY_VERIFIED` | Values read back from the canonical tables after a committed apply, not from the object that was written. |
| `FULL_MULTI_ENTITY_ROUND_TRIP_VERIFIED` | snapshot → complete XLSX export → application import → persistence → complete XLSX re-export → field-level comparison, with distinct source and target projects and a non-empty fixture. |
| `PREVIEW_END_TO_END_VERIFIED` | The same flow driven through the running preview application with an authenticated session, including the browser surface. |
| `REAL_ACCOUNT_VERIFIED` | The same flow on a project belonging to a real authenticated production account. |

## Capability matrix

| Capability | Implemented | Synthetic | Persisted | Multi-entity round trip | Preview E2E | Real account |
| --- | --- | --- | --- | --- | --- | --- |
| Workbook export (`GET …/exchange/workbook`) | yes | yes | yes | yes | yes | blocked |
| Workbook preview (`POST …/workbook/preview`) | yes | yes | yes | yes | yes | blocked |
| Workbook apply (`POST …/exchange/workbook`) | yes | yes | yes | yes | yes | blocked |
| Calendars, incl. exceptions and work hours | yes | yes | yes | yes | yes | blocked |
| Resources (hierarchy, calendar link, units) | yes | yes | yes | yes | yes | blocked |
| WBS with project-root policy | yes | yes | yes | yes | yes | blocked |
| Activities with `activity_id` identity | yes | yes | yes | yes | yes | blocked |
| Assignments (resource + role + costs) | yes | yes | yes | yes | no — 0 rows in the browser fixture | blocked |
| Costs / expenses | yes | yes | yes | yes | no — 0 rows in the browser fixture | blocked |
| Relationships: FS, SS, FF, SF with lag and lead | yes | yes | yes | yes | partial — FS and SS(lag 2) only | blocked |
| Seven-stage staging trail and audit | yes | yes | yes | yes | yes | blocked |
| Transaction-safe commit, rollback, idempotency | yes | yes | yes | yes | partial — replay in UI, rollback in witness | blocked |
| Project-level authorization on all workbook routes | yes | yes | yes | yes | yes | blocked |
| `project` sheet | yes | yes | no | read-only by contract | yes | n/a |
| `risks` sheet | yes | yes | no | read-only by contract | no — 0-row sheet, no refusal rendered | n/a |
| Baselines and baseline activity values | yes (own services) | partial | no | **no — `WORKBOOK_ENTITY_NOT_EXPORTED`** | no | blocked |
| Activity constraints | yes (own services) | partial | no | **no — `WORKBOOK_ENTITY_NOT_EXPORTED`** | no | blocked |
| User-defined fields | yes (own services) | partial | no | **no — `WORKBOOK_ENTITY_NOT_EXPORTED`** | no | blocked |
| Activity codes | yes (own services) | partial | no | **no — `WORKBOOK_ENTITY_NOT_EXPORTED`** | no | blocked |
| Roles | yes (own services) | partial | no | **no — `WORKBOOK_ENTITY_NOT_EXPORTED`** | no | blocked |

`REAL_ACCOUNT_VERIFIED` is blocked for every row: no authenticated production account
was reachable during this work, and the reachable Render viewer and the local admin
fixture are not proof of real-account access. That is a statement about this
environment, not a claim that no application-level test path exists — the routes and
the UI are exercised end to end with application test identities, which is what the
first five columns record.

## The run that produced these numbers

Everything in this section is copied out of `roundtrip.json` by
`matrix_tables.py`. No number below was typed by hand.

### run

| field | value |
| --- | --- |
| HEAD | `b26cc97faaf81ea5a5f5925f9cc83d0acbe37ab9` |
| branch | `feat/stage2-ai-assistant-v1-completion` |
| generated at | `2026-12-11T08:30:52.837763+00:00` |
| python | 3.13.9 |
| runtime | construction_pm preview runtime (SQLite), authenticated demo users through the real HTTP routes |
| dirty paths | 14 |
| source export | `ffc65431007c7a0a532d1fcd9534ff2ab54650a2c2fad155687b9ff185d8dcd4` (15296 bytes) |
| re-export | `0ddd5d643d8f5ccd679ecfa0686213fc5be6e8684a2b818d4326d35a913e6cf2` (15371 bytes) |

The working tree was dirty while this increment was under test, so the run also pinned
the bytes of the eight sources it executed:

| measured source | sha256 |
| --- | --- |
| `docs/qa/tools/workbook-roundtrip-witness/witness.py` | `9957a58ad499c0717ce1aea3ee3f64dd6326a9488c6701a7a47b543c7d4c06c9` |
| `src/construction_pm/exchange_api.py` | `beff86912bcfb54d03564a03630cea5826249ef679bbeb44d63ee27d0a0532b0` |
| `src/construction_pm/exchange_application.py` | `430efccbe925da5fc1985d3bd6bf7b3eb5b07e72676a159646383fcdef50e12b` |
| `src/construction_pm/http/project_lifecycle_routes.py` | `97f0d18d8267dae73b2b7e1bde5111aaa1c5be835d204100c891d77c8acf227d` |
| `src/construction_pm/importing/round_trip_verification.py` | `9c721eb65915ee67cf08ec5983e3228be6daa0881e108975e1a4271aa4fcc30c` |
| `src/construction_pm/importing/staging_workflow.py` | `1f22ba6a26ba9616ea1ef39fde0f892b789f7853728f7a676a047d2c66e1c1e3` |
| `src/construction_pm/p6_resource_master_repository.py` | `03bb33cc180a2fe5b0865c95192baa0ef1dbebd77ea8f16c0999adfd944ba92e` |
| `tests/test_exchange_workbook.py` | `5958c08d99c4564dcbc2758a1eb8d375dc0d62882ae8c39976934eba91bfb00f` |

### sheets in the file that was exported and re-exported

Export order: `project`, `calendars`, `resources`, `wbs`, `activities`, `assignments`, `costs`, `relationships`, `risks`, `manifest`. The `manifest` sheet is the tenth
sheet and does not appear as a row of its own.

| sheet | rows in the source export | rows in the target re-export |
| --- | --- | --- |
| `activities` | 4 | 4 |
| `assignments` | 2 | 2 |
| `calendars` | 5 | 6 |
| `costs` | 2 | 2 |
| `manifest` | 16 | 16 |
| `project` | 1 | 1 |
| `relationships` | 4 | 4 |
| `resources` | 3 | 3 |
| `risks` | 0 | 0 |
| `wbs` | 4 | 4 |

`calendars` gains one row on the target because the target project has its own base
calendar; `wbs` keeps the same count because the file's root row is replaced by the
target's root row.

### round-trip fidelity per dataset

| dataset | identity | fields | source rows | target rows | rows compared | field values compared | exact | documented | unsupported+warned | unexplained |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `activities` | `activity_id` | 10 | 4 / 4 | 4 | 4 | 40 | 40 | 0 | 0 | **0** |
| `assignments` | `assignment_id` | 13 | 2 / 2 | 2 | 2 | 26 | 26 | 0 | 0 | **0** |
| `calendars` | `calendar_id` | 18 | 5 / 5 | 6 | 5 | 90 | 90 | 0 | 0 | **0** |
| `costs` | `expense_id` | 11 | 2 / 2 | 2 | 2 | 22 | 22 | 0 | 0 | **0** |
| `relationships` | `relationship_id` | 6 | 4 / 4 | 4 | 4 | 24 | 24 | 0 | 0 | **0** |
| `resources` | `resource_id` | 9 | 3 / 3 | 3 | 3 | 27 | 27 | 0 | 0 | **0** |
| `wbs` | `wbs_id` | 5 | 4 / 4 | 4 | 3 | 15 | 13 | 2 | 0 | **0** |

"source rows" is the row count the witness read back from the source project's canonical
tables, followed by the fixture's declared row count. "fields" is the number of contract
columns the workbook carries for that dataset, and "field values compared" is the number
of individual values the `RoundTripVerifier` actually read from both sides and matched.

### totals

| measurement | value |
| --- | --- |
| source rows in the fixture | 24 |
| rows compared | 23 |
| field values compared | 244 |
| exact match | 242 |
| documented semantic transformation | 2 |
| unsupported with explicit warning | 0 |
| unexplained mismatch | **0** |
| unexpected source-only rows | 0 |
| documented pairs that were not as declared | {} |
| source project untouched | True |
| fixture is not empty | True |
| source and target are different projects | 'wb-rt-src' vs 'wb-rt-dst' |

The two `documented_semantic_transformation` values are both `wbs.parent_wbs_id` on the
two children of the file root, which `wbs_root_policy=map` re-parents onto the target
project's own root. The witness was told in advance which pair of values that change had
to be (`{}` means every
declared pair happened exactly as declared), so the transformation is not counted as a
match and not counted as a failure. The file root row
`WBS-wb-rt-src` is expected to disappear and the target root row
`WBS-wb-rt-dst` is expected to be the only root; both are reported
rather than averaged away.

### workbook field coverage per dataset

| dataset | canonical table | table columns | workbook fields | entity columns not carried | which ones | fields not on the table | which ones |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `activities` | `activity_master` | 24 - 4 scope | 10 | 11 | `actual_finish`, `remaining_duration`, `remaining_start`, `percent_complete_type`, `planned_finish`, `leveling_priority`, `original_duration`, `status_code`, `duration_type`, `short_name`, `cost_account_id` | 1 | `wbs_id` |
| `assignments` | `p6_resource_assignment` | 22 - 3 scope | 13 | 6 | `note`, `calendar_version`, `is_driving`, `units_per_time`, `units_per_time_period`, `hours_per_units_time_period` | 0 | none |
| `calendars` | `calendar_master` | 11 - 4 scope | 18 | 0 | none | 11 | `definition_present`, `system`, `working_weekdays`, `holidays`, `daily_intervals`, `hours_per_day`, `hours_per_week`, `hours_per_month`, `hours_per_year`, `exceptions`, `work_hours` |
| `costs` | `p6_expense` | 19 - 4 scope | 11 | 4 | `cost_account_id`, `accrual_type`, `idempotency_key`, `fingerprint` | 0 | none |
| `relationships` | `relationship_master` | 10 - 4 scope | 6 | 0 | none | 0 | none |
| `resources` | `p6_resource_master` | 13 - 4 scope | 9 | 0 | none | 0 | none |
| `wbs` | `wbs_master` | 12 - 4 scope | 5 | 3 | `parent_kind`, `status`, `percent_complete_technique` | 0 | none |

"fields not on the table" names the workbook fields that are not columns of the canonical
table: for `calendars` they are derived from the stored calendar definition, and for
`activities` it is `wbs_id`, which is the WBS link the importer resolves.

### exported workbook manifest

| # | sheet | importable | fields | rows | note |
| --- | --- | --- | --- | --- | --- |
| 1 | `project` | no | 18 | 1 | `WORKBOOK_SHEET_PROJECT_IDENTITY_READONLY` |
| 2 | `calendars` | yes | 18 | 5 | `calendars: CALENDAR_DEFINITION_ABSENT:CAL-BARE:v1` |
| 3 | `resources` | yes | 9 | 3 | — |
| 4 | `wbs` | yes | 5 | 4 | — |
| 5 | `activities` | yes | 10 | 4 | — |
| 6 | `assignments` | yes | 13 | 2 | — |
| 7 | `costs` | yes | 11 | 2 | — |
| 8 | `relationships` | yes | 6 | 4 | — |
| 9 | `risks` | no | 11 | 0 | `WORKBOOK_SHEET_DATASET_READ_ONLY` |

### staging session returned by apply

| stage | counters as returned by the server |
| --- | --- |
| stages reached | `upload` → `mapping` → `validation` → `conflict_detection` → `preview` → `commit` → `results` |
| session status | `completed` |
| current stage | `results` |
| upload | {"file_format": "xlsx", "file_name": "wb-rt-dst-exchange.xlsx", "sheet_count": 10, "total_rows": 24} |
| mapping | {"entity_mappings_applied": 7, "fields_mapped": 72, "fields_unmapped": 0} |
| validation | {"errors": 0, "passed": 24, "total_checks": 24, "warnings": 2} |
| conflict detection | {"baseline_conflicts": 0, "blocked_operations": 0, "calendar_conflicts": 0} |
| preview | {"estimated_duration_seconds": 0.0, "total_records": 24} |
| commit | {"committed_at": "2026-12-11T12:00:42.612670+03:30", "records_persisted": 23, "rolled_back": false, "transaction_id": "50a9c9a68506c4eb"} |
| results | {"completed_at": "2026-12-11T12:00:42.612765+03:30", "final_status": "completed", "total_errors": 0, "total_warnings": 0} |
| audit entries | 13 |

The preview of the same file reported the two read-only sheets instead of importing them:
["project: 1 row(s) not imported (WORKBOOK_SHEET_PROJECT_IDENTITY_READONLY)", "manifest: 16 row(s) not imported (WORKBOOK_SHEET_MANIFEST_READONLY)"].

### failure, replay and authorization scenarios

| scenario | observed result |
| --- | --- |
| idempotent replay | same key + same payload → HTTP `200`, `replayed: True`, created `23` again in the response only (no second write) |
| idempotency key reuse | same key + other policy → HTTP `409` `EXCHANGE_IDEMPOTENCY_KEY_REUSE` |
| commit failure | HTTP `400` `ACTIVITY_PERSISTENCE_FAULT`, `rolled_back: True`, nothing written: `True`; same-key retry after the fault: HTTP `200`, rows `23` |
| invalid reference | HTTP `400` `ACTIVITY_WBS_NOT_FOUND`, valid: `False`, table counts unchanged: `True` |
| unknown sheet / malformed row | HTTP `200`, valid: `False`, `ACTIVITY_WBS_NOT_FOUND, EXCHANGE_COLUMN_UNKNOWN, EXCHANGE_ROW_ARITY, WORKBOOK_SHEET_UNKNOWN`, table counts unchanged: `True` |
| cross-tenant access | foreign export → HTTP `403`, foreign preview → HTTP `403` |
| viewer apply | HTTP `403` `EXCHANGE_PERMISSION_DENIED`; rows written by refused roles: `False` |
| viewer export / preview | HTTP `200` / `200` (valid: `True`) — read paths stay open, the write path does not |

### regression gate, per module

| module (own pytest invocation) | test functions | passed | failed | skipped | errors | exit code | wall clock |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `test_exchange_workbook` | 8 | 8 | 0 | 0 | 0 | 0 | 89.55s |
| `test_exchange_calendar_relationship` | 8 | 8 | 0 | 0 | 0 | 0 | 96.78s |
| `test_exchange_api` | 9 | 9 | 0 | 0 | 0 | 0 | 104.28s |
| `test_exchange_registers` | 5 | 5 | 0 | 0 | 0 | 0 | 40.21s |
| `test_exchange_wbs_root_policy` | 9 | 9 | 0 | 0 | 0 | 0 | 98.82s |
| `test_staging_workflow` | 21 | 21 | 0 | 0 | 0 | 0 | 3.32s |
| `test_staging_smoke` | 8 | 8 | 0 | 0 | 0 | 0 | 1.28s |
| `test_p6_calendar_api` | 37 | 39 | 0 | 0 | 0 | 0 | 3.72s |
| `test_project_xlsx_export` | 11 | 11 | 0 | 0 | 0 | 0 | 3.18s |
| `test_p6_xlsx_adapter_integration` | 1 | 1 | 0 | 0 | 0 | 0 | 5.32s |
| `test_p6_resource_write_api` | 10 | 10 | 0 | 0 | 0 | 0 | 0.87s |
| `test_p6_resource_master_api` | 17 | 17 | 0 | 0 | 0 | 0 | 4.39s |
| `test_complete_project_roundtrip` | 8 | 8 | 0 | 0 | 0 | 0 | 6.18s |
| `test_round_trip_verification` | 21 | 21 | 0 | 0 | 0 | 0 | 4.55s |
| `test_reverse_mapping` | 13 | 13 | 0 | 0 | 0 | 0 | 4.63s |
| `test_excel_fidelity` | 17 | 17 | 0 | 0 | 0 | 0 | 3.72s |
| `test_golden_datasets` | 24 | 24 | 0 | 0 | 0 | 0 | 3.22s |
| `test_import_fidelity` | 32 | 32 | 0 | 0 | 0 | 0 | 2.99s |
| `test_p6_interchange_mapping` | 12 | 12 | 0 | 0 | 0 | 0 | 5.1s |
| `test_p6_interchange_roundtrip` | 5 | 15 | 0 | 0 | 0 | 0 | 2.65s |
| `test_p6_xer_fidelity` | 11 | 11 | 0 | 0 | 0 | 0 | 6.04s |
| `test_p6_xer_typed_roundtrip_certification` | 1 | 1 | 0 | 0 | 0 | 0 | 4.31s |
| `test_p6_xml_fidelity` | 13 | 13 | 0 | 0 | 0 | 0 | 3.55s |
| `test_msproject_xml_fidelity` | 12 | 12 | 0 | 0 | 0 | 0 | 4.31s |
| `test_p6_xlsx_codec` | 9 | 9 | 0 | 0 | 0 | 0 | 4.17s |
| `test_p6_xlsx_scope_validation` | 1 | 1 | 0 | 0 | 0 | 0 | 2.12s |
| `test_p6_mapping_api` | 3 | 3 | 0 | 0 | 0 | 0 | 1.43s |
| `test_p6_mapping_registry` | 5 | 5 | 0 | 0 | 0 | 0 | 1.36s |
| `test_p6_mapping_registry_api` | 3 | 3 | 0 | 0 | 0 | 0 | 1.05s |

All modules exited zero: `True`. each module ran as its own pytest invocation; the matrix must report them per module and must not add them together.

`test_p6_calendar_api` reports more passes than test functions and
`test_p6_interchange_roundtrip` reports 15 passes for 5 functions because those modules
use parametrized cases; the function column counts definitions, the pass column counts
cases. This is why the two columns are both printed and neither is summed.

### web client gates

| gate | command | observed |
| --- | --- | --- |
| apps/web unit + DOM suite | `npm test` (`tsc -p tsconfig.test.json && tsx --test src/*.test.ts`) | 2062 tests in 11 suites, 0 fail, 0 cancelled, 0 skipped, 0 todo, exit 0 |
| preview server suite | `node --test preview-server.test.mjs` | 16 tests, 0 fail, 0 cancelled, 0 skipped, exit 0 |
| typecheck | `npm run typecheck` (`tsc --noEmit`) | exit 0 |
| production bundle | `npm run build` | exit 0; `dist/web/src/main.bundle.js` 4.9mb |

The workbook tests inside the DOM suite are
`apps/web/src/workspace-exchange-workbook.test.ts` (8 tests: staging-trail parsing,
fail-closed schema drift, base64 equivalence with what the route decodes, route and body
shape, digest verification on download, export tab, blocked preview, apply, viewer
refusal). They run as part of the 2062 above and are not counted again here.

### Preview end-to-end through the browser

The `Preview E2E` column is filled from
[`browser-e2e.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/browser-e2e.json),
written up in
[`browser-e2e.md`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/browser-e2e.md),
with the exported files kept in [`browser/`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/browser).
That run drives the same flow through the rendered application in a real browser: clicks on
the accessibility tree, a real file chooser, and files read back from disk, so its digests
are independent of the witness.

| measurement | value |
| --- | --- |
| source export, as the page reported it | `preview-nse-02-exchange.xlsx · 14512 bytes · sha256 a66ae5cb…` |
| source file saved from the browser | 14512 bytes, sha256 `a66ae5cbfc05e761b6d6dcd2b9364870187a2f5a66de4a1c7748409ddd77778c` — equal to the digest the page displayed |
| staging rows after Apply | `upload`→`mapping`→`validation`→`conflict_detection`→`preview`→`commit`→`results`, all `completed` |
| rows counted / persisted | 18 / 17 (`project` and `manifest` rows are declared read-only) |
| created block | `calendars: 2 · resources: 1 · wbs: 2 · activities: 6 · relationships: 6` |
| second Apply with the same key | notice `Replayed import: 17 records`, one `apply` row in the history |
| keyed field comparison, source → target | 134 fields, 132 exact, 2 `documented_semantic_transformation`, **0 unexplained** |
| WBS root policy, `reject` | `accepted: 17 · rejected: 1`, error row `wbs\|r4\|parent_wbs_id\|WBS_ROOT_CONFLICT`, Apply disabled |
| WBS root policy, `map` | `accepted: 18 · rejected: 0`, Apply enabled |
| viewer | file input `disabled`, no `workbook-preview` action, notice `Your role cannot import data.`, HTTP apply → `403 EXCHANGE_PERMISSION_DENIED`, target export unchanged afterwards |
| foreign project as an unrelated admin | preview → `403 EXCHANGE_PROJECT_FORBIDDEN` |
| source project after every write | re-exported: 10 sheets, 394 cells, 0 differences |

`yes` in the column means the browser flow exercised that capability on real cells, not that
every field of it appeared in the browser fixture. For `calendars` the two rows carry the
Jalali system, a holiday and a populated split-shift `daily_intervals`, while `exceptions`
and `work_hours` were empty arrays; for `resources` the row carries a calendar link and a
unit of measure and the fixture has no resource hierarchy. The witness is what proves those
shapes. `assignments` and `costs` are `no` because the browser fixture carried zero rows of
each, and `relationships` is `partial` because only FS and SS-with-lag appear in it.

## Gantt-bar defect observed on the preview runtime

Reading every preview project through the authenticated application route
`GET /api/v2/workspace/control-room/read` as `preview-admin` (a copy of the demo SQLite
database served over HTTP on `127.0.0.1:4179`, 2026-12-11) returns 574 activity rows, 560 of
which carry a `gantt` object. Exactly two bars violate `finish >= start`, both in the seeded
reference project `CUBI-REF-003`; the machine-readable form of this probe is
[`gantt-defect-probe.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/gantt-defect-probe.json):

| activity | name | `gantt.start` | `gantt.finish` | recorded data |
| --- | --- | --- | --- | --- |
| `CUBI-REF-003-ACT-0056` | Safety guarding installation | 2025-10-20 | 2025-10-18 | 3 working days, `actual_start` = `actual_finish` = 2025-10-19, 100 % complete, Completed |
| `CUBI-REF-003-ACT-0140` | Electrical handover | 2026-11-16 | 2026-11-14 | 3 working days, `actual_start` = `actual_finish` = 2026-11-15, 100 % complete, Completed |

The bar is a copy of the published fact, not a client-side derivation:
[`workspace_read_provider.py:564-583`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/src/construction_pm/backend_p0/workspace_read_provider.py#L564-L583)
takes `start`/`finish` from the snapshot and only rejects an empty string. In the stored
snapshot `CUBI-REF-003-REF-SNAP-1` the early dates of these two activities are themselves
inverted (`activity.early_start` 2025-10-20 against `activity.early_finish` 2025-10-18, and
2026-11-16 against 2026-11-14). Both carry out-of-sequence progress: a three-working-day
activity finished in one recorded day, placed between neighbours whose actuals run later
(`ACT-0055` FS predecessor finished 2025-10-30, `ACT-0057` SS successor started 2025-10-22;
`ACT-0139` FS predecessor is 86.7 % with no actual finish, `ACT-0141` FS successor started
2026-11-18). The other seven projects return zero inversions, three of them because they
carry no bars at all.

The consequence is a whole-page failure rather than one bad row:
`validateGanttData` throws `INVALID_GANTT_DATA`
([`workspace-model.ts:1152-1167`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/apps/web/src/workspace-model.ts#L1152-L1167))
and `withActivities` validates every row before it builds state
([`workspace-model.ts:1067-1083`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/apps/web/src/workspace-model.ts#L1067-L1083)),
so opening `/app?project=CUBI-REF-003` renders no activity table and no per-row diagnostic.
This document records it instead of fixing it: the date invariant belongs to the Shared Core
forward pass and the fail-or-degrade choice belongs to the workspace rendering slice, neither
of which is the workbook unit measured above.

Relation to the workbook: exporting the very project whose bars are inverted proves the
defect does not travel through the exchange file. `GET
/api/projects/CUBI-REF-003/exchange/workbook` answered 200 with 56635 bytes whose digest
`b3b3aeec4d5b7f9a53fa514906b69bb043923fb74a7cfc6c03086e2b79411372` equals the `X-Content-SHA256`
header, and its `activities` sheet carries 180 rows under the header `activity_id · name ·
activity_type · status · actual_start · expected_finish · duration_value · duration_unit ·
percent_complete · wbs_id`. There is no column for the computed early dates, and for both
affected activities the row exports `actual_start` with `expected_finish` empty, so
`rows_with_both_actual_start_and_expected_finish = 0` and `inverted_date_pairs_in_export = 0`.
The five committed browser workbooks say nothing either way on this point: their 30 activity
rows carry no dates at all, because that fixture is entirely `Not Started`. So this is an open
calculation and rendering defect on a seeded fixture, not evidence of an import or export
fidelity failure.

## What this run does not prove

- It does not touch a production account, so `REAL_ACCOUNT_VERIFIED` stays blocked.
- It does not round-trip baselines, baseline activity values, activity constraints,
  user-defined fields, activity codes or roles; the exported manifest declares them
  `WORKBOOK_ENTITY_NOT_EXPORTED` instead of the file silently lacking them.
- It does not prove that every column of every canonical table survives the workbook.
  The coverage tables above name, per dataset, exactly which entity columns the
  workbook does not carry. Those columns are outside the tested scope, not claimed as
  preserved.
- It measures the workbook routes. XER, P6 XML and MS Project XML fidelity have their
  own modules, listed with their own counts above; those numbers are not restated as
  workbook evidence.
- The `project` and `risks` sheets are exported read-only by contract, so no
  persistence claim exists for them.
- The browser run produced no screenshot: the Browser panel could not be made visible in
  that session, so `PREVIEW_END_TO_END_VERIFIED` rests on the accessibility tree, DOM text
  and attributes, files saved to disk and HTTP status codes. The visual layout of the
  workbook tab is unverified by that run; its structure is covered by the DOM suite.
- The browser fixture carried no assignment, cost, FF or SF relationship rows, and no
  commit-failure injection, so those four things stay in the witness column only.

## Falsified claims removed from this document

| Old claim | Why it was wrong |
| --- | --- |
| "Total: 87 fields across 13 entity types" | The workbook publishes 7 importable sheets plus 3 read-only ones; six of the 13 entities are not exported at all. |
| "Fields compared: 2,958 (87 fields × 34 records)" | A product of two counts is not an observation; the witness compares the values it actually read. |
| "EXACT_MATCH: 2,958 (100%)" | No run reported this. The measured totals are in the tables above. |
| "**Total** \| **230** \| **230**" | Module counts overlapped and were added together; the counts are now per module and each module is one pytest invocation. |
| "Preview authentication: Requires browser-based session" (as a blocker) | The preview runtime serves its own sign-in page and the witness drives the authenticated routes with an application session, so this was never a blocker for the routes. |
| "Activities 13 fields" | `ACTIVITY_COLUMNS` carries 10 contract fields. |

## Definition of Done, as measured

- [x] Complete XLSX export and import reachable through authenticated application routes
      (three workbook routes behind `PROJECT_READ` / `PROJECT_WRITE`, mounted in
      `/app/exchange/`).
- [x] Calendars, relationships, resources, WBS, activities, assignments and costs
      survive a persisted multi-entity round trip with zero unexplained mismatches.
- [x] Source project fingerprints identical before and after the run.
- [x] Idempotent replay, key reuse, commit failure with rollback, invalid reference,
      unknown sheet and cross-tenant/viewer authorization all observed.
- [x] Preview end-to-end through the browser surface — export, upload, seven-stage
      preview, apply, persisted re-export, keyed comparison, replay, viewer and
      cross-tenant refusal (`browser-e2e.json` above). No screenshot was obtainable, and
      `assignments`/`costs` carried no rows in that fixture, so those cells stay `no`.
- [ ] Real authenticated account projects — **blocked**, no reachable production
      account; credentials were not requested, used or logged.
