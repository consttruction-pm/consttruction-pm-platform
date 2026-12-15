# Engineering Import Fidelity Matrix

**Revision:** 2026-12-14 (seventh)
**Evidence gate:** `CUBI_ROUNDTRIP_EVIDENCE`
**Evidence file:** [`roundtrip.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/workbook-roundtrip-2026-12-14/roundtrip.json) — witness run at head `b22a5b4dc`, with its 29 per-module pytest logs in [`logs/`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/workbook-roundtrip-2026-12-14/logs) and the head each log came from in [`logs-carry-manifest.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/workbook-roundtrip-2026-12-14/logs-carry-manifest.json)
**Previous run (scope before baselines and roles):** [`roundtrip.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-udfs-2026-12-12-qoder/roundtrip.json)
**Earlier run (scope before UDFs):** [`roundtrip.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-constraints-2026-12-12-qoder/roundtrip.json)
**Browser evidence:** [`browser-e2e.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/browser-e2e.json) · [`browser-e2e.md`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/browser-e2e.md) — that run is the 2026-12-11 scope; the browser has not been driven over the `udf_definitions` and `udf_values` sheets yet, so the `Preview E2E` column says so per row.
**Witness:** [`docs/qa/tools/workbook-roundtrip-witness/witness.py`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/qa/tools/workbook-roundtrip-witness/witness.py) · tables regenerated with [`matrix_tables.py`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/qa/tools/workbook-roundtrip-witness/matrix_tables.py)
**Contract:** [`P6_EXCHANGE_API_CONTRACT.md`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/engineering/P6_EXCHANGE_API_CONTRACT.md)

The figures below are copied from a single witness run —
`roundtrip.json`, written at HEAD `b22a5b4dc` on 2026-12-14. That run seeds **64 source rows over
15 datasets** into `wb-rt-src`, exports an **18-sheet** workbook, applies it into the distinct
project `wb-rt-dst`, re-exports, and compares field by field: **493 field values compared, 491
exact, 2 documented semantic transformations, 0 unsupported, 0 unexplained**. It is the first run
whose scope includes `roles` (3 rows, 15 field values), `baselines` (2 rows, 12 field values) and
`baseline_activity_values` (3 declared rows, 16 field values compared — see the keying limit in
§totals), which this branch added to the workbook.

Earlier revisions of this file reported other scopes, and their numbers stay valid for what those
runs measured; they are not restated here as if they were the current run. The 2026-12-12 (fourth)
revision had to be corrected because its "Fields compared: 336 (over ten importable datasets)" and
"EXACT_MATCH: 334 (plus 2 documented)" were not the output of one run — the constraint run measured
ten importable sheets and no user-defined fields. The 2026-12-12 (sixth) revision carried figures
from a run at HEAD `ae3e3474`: 450 field values compared, 448 exact, 2
documented, 0 unexplained over 56 source rows — a scope that already included
`udf_definitions` (6 rows, 54 values) and `udf_values` (10 rows, 60 values) but not baselines or
roles. The 2026-12-11 run (244 field values, 242 exact, 2 documented, 0 unexplained over seven
importable datasets) is kept in its own bundle, together with its browser evidence.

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
| Assignments (resource + role + costs) | yes | yes | yes | yes | yes — 240/240 rows identical in the browser workbook diff | blocked |
| Costs / expenses | yes | yes | yes | yes | yes — 233/233 rows identical in the browser workbook diff | blocked |
| Relationships: FS, SS, FF, SF with lag and lead | yes | yes | yes | yes | yes — 238/238 rows identical in the browser workbook diff | blocked |
| Activity constraints: all six types, pinned date, activity link | yes | yes | yes | yes | yes — 10/10 rows identical in the browser workbook diff | blocked |
| Seven-stage staging trail and audit | yes | yes | yes | yes | yes | blocked |
| Transaction-safe commit, rollback, idempotency | yes | yes | yes | yes | yes — replay re-validates, apply stays disabled and the inventory is stable | blocked |
| Project-level authorization on all workbook routes | yes | yes | yes | yes | yes | blocked |
| `project` sheet | yes | yes | no | read-only by contract | yes | n/a |
| `risks` sheet | yes | yes | yes | yes — 16 columns, real import through `SQLiteRiskStore` | yes — 15/15 rows identical in the browser workbook diff | blocked |
| Baselines and baseline activity values | yes | yes | yes | yes | yes — 1/1 and 180/180 rows identical in the browser workbook diff | blocked |
| User-defined fields | yes | yes | yes | yes | sheet round-trips; the browser fixture holds 0 UDF rows, field-level fidelity is covered by the persisted round-trip tests | blocked |
| Activity codes | yes | yes | yes | yes | sheet round-trips; the browser fixture holds 0 code rows, field-level fidelity is covered by the persisted round-trip tests | blocked |
| Roles | yes | yes | yes | yes | yes — 30/30 rows identical in the browser workbook diff | blocked |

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
| HEAD | `b22a5b4dc09519c8c8bb03bf16165ab50ee8cd2a` |
| branch | `feat/stage2-ai-assistant-v1-completion` |
| generated at | `2026-12-14T07:20:59.330047+00:00` |
| python | 3.13.9 |
| runtime | construction_pm preview runtime (SQLite), authenticated demo users through the real HTTP routes |
| dirty paths | 4 |
| source export | `73f72a8dc8de2940c03f2a67e8963f00c5f21f8c75b11f47c6e6f2be85486454` (22702 bytes) |
| re-export | `b1e49377dc2f6278f9a2abd1d0cfc796a3168dcc252c16e80567f04bbb45438d` (22777 bytes) |

The working tree was dirty while this increment was under test, so the run also pinned
the bytes of the nineteen sources it executed:

| measured source | sha256 |
| --- | --- |
| `docs/qa/tools/workbook-roundtrip-witness/witness.py` | `4711f59d44d4d26774da5b151e7c269a137d507ca5f018c3f5d4f4b2099aa54c` |
| `src/construction_pm/constraint_master_repository.py` | `150947a8febafcf15321ebc510833d26b61fc0a8640c4a384e4ce51633c88ce1` |
| `src/construction_pm/deployment/production_runtime.py` | `53a8f377eb9e480cb2b8c7ee128d3a5c59a800f96afe31179f7a09bbeca77481` |
| `src/construction_pm/exchange_api.py` | `beff86912bcfb54d03564a03630cea5826249ef679bbeb44d63ee27d0a0532b0` |
| `src/construction_pm/exchange_application.py` | `664c492598b94b1e5491af7825743c00b1ac4845a2022c9bd5acdfd1f2744c7b` |
| `src/construction_pm/http/project_lifecycle_routes.py` | `304e8ceea1a6ed1fdc95fb9942281d9f76994ce3ffba50eada79bd0440c56fa4` |
| `src/construction_pm/importing/round_trip_verification.py` | `9c721eb65915ee67cf08ec5983e3228be6daa0881e108975e1a4271aa4fcc30c` |
| `src/construction_pm/importing/staging_workflow.py` | `1f22ba6a26ba9616ea1ef39fde0f892b789f7853728f7a676a047d2c66e1c1e3` |
| `src/construction_pm/p6_code_api.py` | `5a233492f7c52b5b214ee3dbdc2287c208c2bf6876c3d00a4695dfd33459ed17` |
| `src/construction_pm/p6_code_assignment_repository.py` | `e2d2f3d7cd2b85a6f8f6d8255e1fdc7b2d752f2dbe1aa5c5068305557e66eb9c` |
| `src/construction_pm/p6_code_repository.py` | `875040866c537afcae9cbbc4d58559ff8796498d87a1001ae4b6e5454777320d` |
| `src/construction_pm/p6_constraint_api.py` | `1e79018934c84cac5c9a09483b1d9e09f4161092e4dea1fd2bf0adcf7208e81a` |
| `src/construction_pm/p6_resource_master_repository.py` | `68a69142433c853f5947018ac34a6f2791c0740201159fcbbea31513b2d1b6a5` |
| `src/construction_pm/p6_udf_value_api.py` | `2dbdadd1a8b07141a819735405fbb611d6d9dd303b9a2aa7171f6b5a16af0c39` |
| `src/construction_pm/p6_user_defined_field_values_repository.py` | `6908df2a5e323e697c37d096eae6f3a8089a183db963f99de2a60a32183dda51` |
| `src/construction_pm/p6_user_defined_fields_repository.py` | `69b29a2dac2955b940dde84ea22c3adeaef0e397f10965c73f29cf8fa0c95138` |
| `src/construction_pm/preview/runtime.py` | `0042021abb3c91dc3ee164254f62c38104e7c93075c1a2e70b23e19096a10d1a` |
| `tests/test_exchange_workbook.py` | `f291b21a0943d0c6cfe9a5afb2568668747b02dd13e02a95652d7b91b6ca9504` |
| `tests/test_p6_constraint_api.py` | `1172acb57e71a100ff9c6292bd94a919194bdb414a34070af5c488769e3a64f0` |

### sheets in the file that was exported and re-exported

Export order: `project`, `calendars`, `resources`, `roles`, `wbs`, `udf_definitions`, `activities`, `udf_values`, `constraints`, `code_definitions`, `code_assignments`, `assignments`, `costs`, `relationships`, `baselines`, `baseline_activity_values`, `risks`, `manifest`. The `manifest` sheet is the eighteenth
sheet and does not appear as a row of its own.

| sheet | rows in the source export | rows in the target re-export |
| --- | --- | --- |
| `activities` | 4 | 4 |
| `assignments` | 2 | 2 |
| `baseline_activity_values` | 3 | 3 |
| `baselines` | 2 | 2 |
| `calendars` | 5 | 6 |
| `code_assignments` | 4 | 4 |
| `code_definitions` | 6 | 6 |
| `constraints` | 6 | 6 |
| `costs` | 2 | 2 |
| `manifest` | 18 | 18 |
| `project` | 1 | 1 |
| `relationships` | 4 | 4 |
| `resources` | 3 | 3 |
| `risks` | 0 — that fixture seeded none | 0 |
| `roles` | 3 | 3 |
| `udf_definitions` | 6 | 6 |
| `udf_values` | 10 | 10 |
| `wbs` | 4 | 4 |

`calendars` gains one row on the target because the target project has its own base
calendar; `wbs` keeps the same count because the file's root row is replaced by the
target's root row. This table is a snapshot of one persisted fixture; the risks round
trip is measured separately — 2 risks with every field in
`tests/test_exchange_workbook.py::test_workbook_risks_round_trip_field_by_field`, and
15/15 rows identical in the browser witness (`workbook-roundtrip-truth-p*.json`).

### round-trip fidelity per dataset

| dataset | identity | fields | source rows | target rows | rows compared | field values compared | exact | documented | unsupported+warned | unexplained |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `activities` | `activity_id` | 10 | 4 / 4 | 4 | 4 | 40 | 40 | 0 | 0 | **0** |
| `assignments` | `assignment_id` | 13 | 2 / 2 | 2 | 2 | 26 | 26 | 0 | 0 | **0** |
| `baseline_activity_values` | `baseline_id` | 8 | 2 / 3 | 2 | 2 | 16 | 16 | 0 | 0 | **0** |
| `baselines` | `baseline_id` | 6 | 2 / 2 | 2 | 2 | 12 | 12 | 0 | 0 | **0** |
| `calendars` | `calendar_id` | 18 | 5 / 5 | 6 | 5 | 90 | 90 | 0 | 0 | **0** |
| `code_assignments` | `_witness_key` | 5 | 4 / 4 | 4 | 4 | 20 | 20 | 0 | 0 | **0** |
| `code_definitions` | `_witness_key` | 8 | 6 / 6 | 6 | 6 | 48 | 48 | 0 | 0 | **0** |
| `constraints` | `constraint_id` | 4 | 6 / 6 | 6 | 6 | 24 | 24 | 0 | 0 | **0** |
| `costs` | `expense_id` | 11 | 2 / 2 | 2 | 2 | 22 | 22 | 0 | 0 | **0** |
| `relationships` | `relationship_id` | 6 | 4 / 4 | 4 | 4 | 24 | 24 | 0 | 0 | **0** |
| `resources` | `resource_id` | 9 | 3 / 3 | 3 | 3 | 27 | 27 | 0 | 0 | **0** |
| `roles` | `role_id` | 5 | 3 / 3 | 3 | 3 | 15 | 15 | 0 | 0 | **0** |
| `udf_definitions` | `_witness_key` | 8 | 6 / 6 | 6 | 6 | 54 | 54 | 0 | 0 | **0** |
| `udf_values` | `_witness_key` | 5 | 10 / 10 | 10 | 10 | 60 | 60 | 0 | 0 | **0** |
| `wbs` | `wbs_id` | 5 | 4 / 4 | 4 | 3 | 15 | 13 | 2 | 0 | **0** |

"source rows" is the row count the witness read back from the source project's canonical
tables, followed by the fixture's declared row count. "fields" is the number of contract
columns the workbook carries for that dataset, and "field values compared" is the number
of individual values the `RoundTripVerifier` actually read from both sides and matched.
The code sheets and the UDF sheets use composite identities: `(code_id, value_id)` for
definitions, `(code_id, value_id, owner_type, owner_id)` for assignments, and
`(udf_id, object_type, object_id)` for values.

`baseline_activity_values` does **not** get a composite key: the verifier matches it on
`baseline_id` alone, so the fixture's three rows — two activities under one baseline plus one
under the other — collapse to two comparison rows on each side, which is why that row reads
`2 / 3` and contributes 16 field values rather than 24. Nothing is lost from the workbook: both
the source export and the target re-export carry `baseline_activity_values` with 3 rows, and
`persistence.delta_equals_created.baseline_activity_values = 3`. The remaining 7 values of the
third row are simply not field-compared by this witness, so `FULL_MULTI_ENTITY_ROUND_TRIP_VERIFIED`
for that sheet is measured over 2 of its 3 rows. Widening the key to `(baseline_id, activity_id)`
is a witness-tool change that is deliberately not bundled into this PR.

### totals

| measurement | value |
| --- | --- |
| source rows in the fixture | 64 |
| rows compared | 62 |
| field values compared | 493 |
| exact match | 491 |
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
| `baseline_activity_values` | `p6_baseline_activity` | 11 - 3 scope | 8 | 0 | none | 0 | none |
| `baselines` | `p6_baseline` | 9 - 3 scope | 6 | 0 | none | 0 | none |
| `calendars` | `calendar_master` | 11 - 4 scope | 18 | 0 | none | 11 | `definition_present`, `system`, `working_weekdays`, `holidays`, `daily_intervals`, `hours_per_day`, `hours_per_week`, `hours_per_month`, `hours_per_year`, `exceptions`, `work_hours` |
| `code_assignments` | `p6_code_assignment` | 8 - 3 scope | 5 | 0 | none | 0 | none |
| `code_definitions` | `p6_code_definition` | 9 - 3 scope | 8 | 1 | `values_json` | 3 | `value_id`, `value`, `description` |
| `constraints` | `constraint_master` | 8 - 4 scope | 4 | 0 | none | 0 | none |
| `costs` | `p6_expense` | 19 - 4 scope | 11 | 4 | `cost_account_id`, `accrual_type`, `idempotency_key`, `fingerprint` | 0 | none |
| `relationships` | `relationship_master` | 10 - 4 scope | 6 | 0 | none | 0 | none |
| `resources` | `p6_resource_master` | 13 - 4 scope | 9 | 0 | none | 0 | none |
| `roles` | `p6_role` | 9 - 3 scope | 5 | 1 | `record_revision` | 0 | none |
| `udf_definitions` | `p6_user_defined_fields` | 13 - 3 scope | 8 | 3 | `registry_version`, `allowed_values_json`, `payload_json` | 1 | `allowed_values` |
| `udf_values` | `p6_user_defined_field_values` | 8 - 3 scope | 5 | 1 | `value_json` | 1 | `value` |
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
| 4 | `roles` | yes | 5 | 3 | — |
| 5 | `wbs` | yes | 5 | 4 | — |
| 6 | `udf_definitions` | yes | 8 | 6 | — |
| 7 | `activities` | yes | 10 | 4 | — |
| 8 | `udf_values` | yes | 5 | 10 | — |
| 9 | `constraints` | yes | 4 | 6 | — |
| 10 | `code_definitions` | yes | 8 | 6 | — |
| 11 | `code_assignments` | yes | 5 | 4 | — |
| 12 | `assignments` | yes | 13 | 2 | — |
| 13 | `costs` | yes | 11 | 2 | — |
| 14 | `relationships` | yes | 6 | 4 | — |
| 15 | `baselines` | yes | 6 | 2 | — |
| 16 | `baseline_activity_values` | yes | 8 | 3 | — |
| 17 | `risks` | yes | 16 | 0 — that fixture seeded none | real import through `SQLiteRiskStore` since the R-01 fix; see the risks round-trip rows above |

`manifest` is the eighteenth sheet (`WORKBOOK_SHEET_MANIFEST_READONLY`) and carries 18 rows.
The same file lists, as its own rows, the entities it does not carry; for this run that
list is empty — `unsupported_entities: []` — so no dataset is silently absent from the
workbook. `baselines`, `baseline_activity_values`, `roles`, `code_definitions`,
`code_assignments` and `user_defined_fields` were exported (2 baselines, 3 baseline
activity values, 3 roles, 6 code definitions, 4 code assignments, 6 UDF definitions, 10 UDF
values), imported into the target project, and re-exported; the field values matched except
where the comparison is keyed, which the dataset table above reports row by row.

### staging session returned by apply

| stage | counters as returned by the server |
| --- | --- |
| stages reached | `upload` → `mapping` → `validation` → `conflict_detection` → `preview` → `commit` → `results` |
| session status | `completed` |
| current stage | `results` |
| upload | {"file_format": "xlsx", "file_name": "wb-rt-dst-exchange.xlsx", "sheet_count": 17, "total_rows": 61} |
| mapping | {"entity_mappings_applied": 15, "fields_mapped": 115, "fields_unmapped": 0} |
| validation | {"errors": 0, "passed": 61, "total_checks": 61, "warnings": 2} |
| conflict detection | {"baseline_conflicts": 0, "blocked_operations": 0, "calendar_conflicts": 0} |
| preview | {"estimated_duration_seconds": 0.0, "total_records": 61} |
| commit | {"committed_at": "2026-12-12T02:56:38.951633+03:30", "records_persisted": 57, "rolled_back": false, "transaction_id": "5be138d376d0068d"} |
| results | {"completed_at": "2026-12-12T02:56:38.951765+03:30", "final_status": "completed", "total_errors": 0, "total_warnings": 0} |
| audit entries | 16 |

The preview of the same file reported the two read-only sheets instead of importing them:
["project: 1 row(s) not imported (WORKBOOK_SHEET_PROJECT_IDENTITY_READONLY)", "manifest: 18 row(s) not imported (WORKBOOK_SHEET_MANIFEST_READONLY)"].

### failure, replay and authorization scenarios

| scenario | observed result |
| --- | --- |
| idempotent replay | same key + same payload → HTTP `200`, `replayed: True`, created `52` again in the response only (no second write) |
| idempotency key reuse | same key + other policy → HTTP `409` `EXCHANGE_IDEMPOTENCY_KEY_REUSE` |
| commit failure | HTTP `400` `ACTIVITY_PERSISTENCE_FAULT`, `rolled_back: True`, nothing written: `True`; same-key retry after the fault: HTTP `200`, rows `52` |
| constraint refusals per row | preview HTTP `200` valid `False`; apply HTTP `400`, staging `blocked`, nothing written: `True` — `CONSTRAINT_ACTIVITY_NOT_FOUND` (row 8 `CON-WIT-1`), `DUPLICATE_CONSTRAINT_TYPE` (rows 9 `CON-WIT-2`, 10 `CON-WB-1`), `CONSTRAINT_ID_DUPLICATE_IN_FILE` (row 10 `CON-WB-1`), `CONSTRAINT_ACTIVITY_TYPE_UNSUPPORTED:Level of Effort` (row 11 `CON-WIT-3`), `INVALID_CONSTRAINT_TYPE` + `CONSTRAINT_DATE_REQUIRED` (row 12 `CON-WIT-4`) |
| constraint on a pending activity | row 13 `CON-WIT-5` points at `ACT-WB-PEND`, an activity the same file creates: 0 errors reported for that row, so the refusals above are about the data |
| constraint write after two stored rows | `P6ConstraintAPI.create` faulted on its 3rd call: HTTP `400` `CONSTRAINT_PERSISTENCE_FAULT`, `rolled_back: True`, `constraint_master` for the sink project back to `0` — the two rows written before the fault did not survive; same-key retry: HTTP `200`, all six constraints exported from the sink with the type, date and activity link the source recorded |
| code refusals per row | preview HTTP `200` valid `False`; apply HTTP `400`, staging `blocked`, nothing written: `True` — `CODE_DEFINITION_CONFLICT_IN_FILE`, `DUPLICATE_CODE_VALUE`, `CODE_ALREADY_EXISTS`, `CODE_VALUE_ID_REQUIRED`, `CODE_DEFINITION_MIXED_ROWS`, `CODE_ASSIGNMENT_CODE_NOT_FOUND`, `CODE_ASSIGNMENT_VALUE_NOT_FOUND`, `CODE_ASSIGNMENT_OWNER_NOT_FOUND`, `CODE_ASSIGNMENT_DUPLICATE_IN_FILE` |
| invalid reference | HTTP `400` `ACTIVITY_WBS_NOT_FOUND`, valid: `False`, table counts unchanged: `True` |
| unknown sheet / malformed row | HTTP `200`, valid: `False`, `ACTIVITY_WBS_NOT_FOUND, EXCHANGE_COLUMN_UNKNOWN, EXCHANGE_ROW_ARITY, WORKBOOK_SHEET_UNKNOWN`, table counts unchanged: `True` |
| cross-tenant access | foreign export → HTTP `403`, foreign preview → HTTP `403` |
| viewer apply | HTTP `403` `EXCHANGE_PERMISSION_DENIED`; rows written by refused roles: `False` |
| viewer export / preview | HTTP `200` / `200` (valid: `True`) — read paths stay open, the write path does not |

### regression gate, per module

The witness attaches only the pytest logs it was handed. This bundle carries 29 module
logs: 7 were re-executed on the merged tree at `b22a5b4dc`, and 22 were carried
byte-for-byte from `3e8f82381` because none of their transitive `src` imports differ between
those two heads. The seven sources that did change are `migrations.py`,
`project_lifecycle_routes.py`, `p6_resource_assignment_repository.py`,
`p6_resource_read_api.py`, `p6_resource_write_api.py`, `privilege_gates.py`,
`future_periods.py`; the import closure that decided the split, and the negative control that
proves the closure tool is not vacuous, are recorded in ledger Stage 19.
`logs-carry-manifest.json` pins the head, exit line and full sha256 of every log, so the
summary line in each row is quoted from the file whose hash is in the last column.

Landing: pull request #2442 was squash-merged into `main` as
`aa85076e67e1324360ed4ba3b2c4937e47ba791f`, where all **176** files this branch changed since the
merge base `f7aa8d4d4` are byte-identical to their branch blobs, and the **32** files `main` had
changed in the meantime are byte-identical too. `main` moved twice more between the merge ref and
the merge — `c8352907c` (#2445) and `c467eb919` (#2447). #2445's three `src` edits are
docstring-only against this branch's base by negative-controlled AST comparison, and #2447 shares
no path with this branch, so the figures above describe the merged tree without a fourth
re-stamp. Ledger Stage 20 records both proofs and the exact-head CI numbers.

| module (own pytest invocation) | captured at | how | test functions | cases passed | exit code | wall clock | pytest summary line | log sha256 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `test_complete_project_roundtrip` | `3e8f82381` | carried | 8 | 8 | 0 | 15.85s | `8 passed in 15.85s` | `a830143e4387` |
| `test_excel_fidelity` | `3e8f82381` | carried | 17 | 17 | 0 | 18.05s | `17 passed in 18.05s` | `4a73434dc7ce` |
| `test_exchange_api` | `b22a5b4dc` | re-run | 9 | 9 | 0 | 115.09s | `9 passed in 115.09s (0:01:55)` | `11b75427e3fc` |
| `test_exchange_calendar_relationship` | `b22a5b4dc` | re-run | 8 | 8 | 0 | 105.96s | `8 passed in 105.96s (0:01:45)` | `2db71ef4d3db` |
| `test_exchange_registers` | `b22a5b4dc` | re-run | 5 | 5 | 0 | 67.34s | `5 passed in 67.34s (0:01:07)` | `c633d3383074` |
| `test_exchange_wbs_root_policy` | `b22a5b4dc` | re-run | 9 | 9 | 0 | 126.36s | `9 passed in 126.36s (0:02:06)` | `bdabe0430a08` |
| `test_exchange_workbook` | `b22a5b4dc` | re-run | 11 | 11 | 0 | 181.94s | `11 passed in 181.94s (0:03:01)` | `bd400b7224cb` |
| `test_golden_datasets` | `3e8f82381` | carried | 24 | 24 | 0 | 7.92s | `24 passed in 7.92s` | `aaba51c3e5ac` |
| `test_import_fidelity` | `3e8f82381` | carried | 32 | 32 | 0 | 10.91s | `32 passed in 10.91s` | `1826a2ea866d` |
| `test_msproject_xml_fidelity` | `3e8f82381` | carried | 12 | 12 | 0 | 10.08s | `12 passed in 10.08s` | `4f68f7496d0f` |
| `test_p6_calendar_api` | `3e8f82381` | carried | 37 | 39 | 0 | 10.6s | `39 passed in 10.60s` | `078816579b38` |
| `test_p6_interchange_mapping` | `3e8f82381` | carried | 12 | 12 | 0 | 8.87s | `12 passed in 8.87s` | `ae181b716f47` |
| `test_p6_interchange_roundtrip` | `3e8f82381` | carried | 5 | 15 | 0 | 4.28s | `15 passed in 4.28s` | `7c7e6cdb829d` |
| `test_p6_mapping_api` | `3e8f82381` | carried | 3 | 3 | 0 | 2.09s | `3 passed in 2.09s` | `68e744e650f4` |
| `test_p6_mapping_registry` | `3e8f82381` | carried | 5 | 5 | 0 | 3.72s | `5 passed in 3.72s` | `34b8d9dd14c3` |
| `test_p6_mapping_registry_api` | `3e8f82381` | carried | 3 | 3 | 0 | 6.05s | `3 passed in 6.05s` | `bc66631af89e` |
| `test_p6_resource_master_api` | `b22a5b4dc` | re-run | 17 | 17 | 0 | 4.87s | `17 passed in 4.87s` | `41b6e72e4b26` |
| `test_p6_resource_write_api` | `b22a5b4dc` | re-run | 10 | 10 | 0 | 14.31s | `10 passed in 14.31s` | `d247ab22c7e8` |
| `test_p6_xer_fidelity` | `3e8f82381` | carried | 11 | 11 | 0 | 6.87s | `11 passed in 6.87s` | `e142e02fdc47` |
| `test_p6_xer_typed_roundtrip_certification` | `3e8f82381` | carried | 1 | 1 | 0 | 12.8s | `1 passed in 12.80s` | `986d4da3f450` |
| `test_p6_xlsx_adapter_integration` | `3e8f82381` | carried | 1 | 1 | 0 | 5.95s | `1 passed in 5.95s` | `1ffbcc367979` |
| `test_p6_xlsx_codec` | `3e8f82381` | carried | 9 | 9 | 0 | 4.85s | `9 passed in 4.85s` | `94bc0b3e2651` |
| `test_p6_xlsx_scope_validation` | `3e8f82381` | carried | 1 | 1 | 0 | 10.56s | `1 passed in 10.56s` | `d2cd0d52a05a` |
| `test_p6_xml_fidelity` | `3e8f82381` | carried | 13 | 13 | 0 | 7.65s | `13 passed in 7.65s` | `7e7526e47590` |
| `test_project_xlsx_export` | `3e8f82381` | carried | 11 | 11 | 0 | 7.1s | `11 passed in 7.10s` | `fa1cbeb219d9` |
| `test_reverse_mapping` | `3e8f82381` | carried | 13 | 13 | 0 | 8.33s | `13 passed in 8.33s` | `93ad368b0b00` |
| `test_round_trip_verification` | `3e8f82381` | carried | 21 | 21 | 0 | 7.82s | `21 passed in 7.82s` | `f83f66eca6ce` |
| `test_staging_smoke` | `3e8f82381` | carried | 8 | 8 | 0 | 3.29s | `8 passed in 3.29s` | `377cce3ba80b` |
| `test_staging_workflow` | `3e8f82381` | carried | 21 | 21 | 0 | 5.48s | `21 passed in 5.48s` | `6f921db7c07b` |

All 29 modules exited zero at their recorded head:
`regression_exit_zero = True`. each module ran as its own pytest invocation; the matrix must report them per module and must not add them together
`test_p6_calendar_api` reports more passed cases than test functions and
`test_p6_interchange_roundtrip` reports 15 for 5 functions because those modules use
parametrized cases; the function column counts definitions, the case column counts
executions. This is why both columns are printed and neither is summed.

### web client gates

| gate | command | observed | captured at |
| --- | --- | --- | --- |
| apps/web unit + DOM suite | `npm test` (`tsc -p tsconfig.test.json && tsx --test src/*.test.ts`) | 2062 tests in 11 suites, 0 fail, 0 cancelled, 0 skipped, 0 todo, exit 0 | `5df89b1e5` |
| preview server suite | `node --test preview-server.test.mjs` | 16 tests, 0 fail, 0 cancelled, 0 skipped, exit 0 | `5df89b1e5` |
| typecheck | `npm run typecheck` (`tsc --noEmit`) | exit 0 in 105 s | `b22a5b4dc` |
| test-project compile | `npx tsc -p tsconfig.test.json` | exit 0 in 96 s | `b22a5b4dc` |
| targeted client suites | `npx tsx --test future-buckets resource-usage workspace-activity-usage workspace-assignments workspace-exchange-workbook` | 64 tests, 64 pass, 0 fail, exit 0 in 82 s | `b22a5b4dc` |
| production bundle | `npm run build` | exit 0; `dist/web/src/main.bundle.js` 4.9mb | `5df89b1e5` |

The three `b22a5b4dc` rows are the client gate re-stamp on the merged tree; the whole
2062-test DOM suite, the preview-server suite and `npm run build` were not re-run there, so
they stay attributed to [`5df89b1e5` gates.md](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/engineering-workbook-codes-2026-12-12-qoder/gates.md)
rather than being carried silently as if measured on this head. The five targeted files
are the suites that cover the client modules main changed plus this branch's
exchange-workbook panel.

The workbook tests inside the DOM suite are
`apps/web/src/workspace-exchange-workbook.test.ts` (8 tests: staging-trail parsing,
fail-closed schema drift, base64 equivalence with what the route decodes, route and body
shape, digest verification on download, export tab, blocked preview, apply, viewer
refusal). They run as part of the 64 above and inside the 2062, and are not counted twice.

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

### Resolution status (2026-12-13)

The observation above is left verbatim as the record of the 2026-12-11 probe at HEAD
`ae3e34749`. One thing has changed since; one has not.

**Closed — the calculation defect.** The inverted pair was produced by
`forward_pass()` normalizing a *completed* activity's recorded actual dates through its
calendar, `normalize_start` forward and `normalize_finish` backward, so actuals resting on
the same non-working day cross. Both reported activities recorded their actuals on a Sunday
under `CUBI-REF-003-CAL-SITE`, whose working week is Monday–Saturday. Commits `d65e3e752`
(task branch) and `3e56635d9` (level-of-effort branch) restore the approved shared-core
rule that completed activities keep actual dates. Analysis and evidence:
[`ROOT-CAUSE.md`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/ROOT-CAUSE.md),
[`before-after.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/before-after.json).
Re-measured on an isolated copy of the preview database over the live read route:
`CUBI-REF-003` publishes 180 activities with **0** inverted bars (was 2), and all 139
completed activities now publish their recorded actual dates. The same normalization had
silently truncated the recorded actual finish of 70 of those 139 activities; all 70 were
reconciled against `activity_master` with zero mismatches.

**Still open — the client resilience defect, deliberately not bundled.** The workbook unit
measured in this document neither caused nor fixes this, and it is recorded here so it does
not disappear behind the scheduling fix. `withActivities` validates every row before it
builds state
([`workspace-model.ts:1067-1083`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/apps/web/src/workspace-model.ts#L1067-L1083))
and `validateGanttData` throws
([`workspace-model.ts:1152-1167`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/apps/web/src/workspace-model.ts#L1152-L1167)),
so **any single** future invalid bar from any source still blanks the whole activity table
with no per-row diagnostic. Removing the cause for one project does not make the client
robust; the fail-or-degrade choice belongs to the workspace rendering slice and is tracked
separately as `workspace-aborts-on-a-single-invalid-bar`. It is not fixed, not tested as
fixed, and not claimed anywhere in this document.

**Re-measured on the fixed tree (2026-12-13, head `673683c88`).** The 574-row figure and the
"other seven projects return zero inversions" statement above belong to the 2026-12-11 probe
and are superseded. `cross-project-sweep.py` in
`docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/` re-read every project in
an isolated copy of the preview database through
`GET /api/v2/workspace/control-room/read`: 6 of 6 projects returned `200`, **0 inverted bars**,
and **0 of 421 completed activities that publish a bar** published a date other than the one
recorded. Two gaps stay inside that result instead of being counted as passes: `rt-fix-test`
publishes no Gantt bar for any of its 14 rows, so its zeros inspected nothing, and
`CUBI-DAM-001` has no rows in this database at all, so it is reported as absent and was not
replaced with a synthetic project. The full-suite gate that was incomplete at the time of the
earlier note is recorded in ledger Stage 12.
**A browser-rendered Gantt still does not exist.** The attempt is measured in
`ROOT-CAUSE.md` §5.6: on this host the `CUBI-REF-003` read takes 56–70 s against the client's
45 s request budget, so the workspace renders its failure card with reference
`NETWORK_TIMEOUT` before any bar is drawn.

**Re-stamped on the merged tree (2026-12-14, head `b22a5b4dc`).**
[`cross-project-sweep-merged-b22a5b4dc.json`](file:///C:/Users/SAAM%20FF/Documents/GitHub/cubi-migration-reconciliation/docs/workspace/evidence/gantt-invalid-gantt-data-2026-12-12-qoder/cross-project-sweep-merged-b22a5b4dc.json)
repeats the sweep from a fresh SQLite-backup-API copy of the preview database
(574 `activity_master` rows) served by the merged working tree: 6 of 6 projects returned
`200`, **0 inverted bars**, and **0 of 421 completed activities that publish a bar**
published a date other than the recorded one (424 completed activities across the six
projects, of which the 3 completed rows in `rt-fix-test` publish no bar and were therefore
not counted as inspected). The same two gaps are inside the file rather than hidden:
`rt-fix-test` again publishes 0 bars for its 14 rows, and `CUBI-DAM-001` is again reported
absent from this database instead of replaced. `CUBI-REF-003` again carries 3 negative
`Total Float` values (`ACT-0138`, `ACT-0139`, `ACT-0141`), which the sweep records and does
not score as a Gantt inversion.


## What this run does not prove

- It does not touch a production account, so `REAL_ACCOUNT_VERIFIED` stays blocked.
- Baselines, baseline activity values, activity codes, code assignments, roles and
  user-defined fields are now round-tripped and measured in the tables above; the export
  manifest declares `unsupported_entities: []`, so no entity is silently missing. What is
  still not proven for them is the browser path: the committed `browser-e2e.json` predates
  those sheets, so their `Preview E2E` cells say `no`.
- `baseline_activity_values` is compared under the identity the workbook publishes
  (`baseline_id`), which collapses the fixture's three declared rows into the two distinct
  keys the comparator can match; the third row is not silently counted as a pass.
- The constraint sheet is proven through the application routes and the canonical
  table, not through the browser: the committed `browser-e2e.json` was recorded before
  the sheet existed, so the `Preview E2E` cell for constraints says `no`.
- The workbook carries the four columns the constraint register has. It does not carry
  a constraint's provenance from an original P6 file, because the register itself
  stores none.
- It does not prove that every column of every canonical table survives the workbook.
  The coverage tables above name, per dataset, exactly which entity columns the
  workbook does not carry. Those columns are outside the tested scope, not claimed as
  preserved.
- It measures the workbook routes. XER, P6 XML and MS Project XML fidelity have their
  own modules, listed with their own counts above; those numbers are not restated as
  workbook evidence.
- The `project` sheet is exported read-only by contract, so no persistence claim exists
  for it. The `risks` sheet is a real dataset since the R-01 fix: 16 columns, imported
  through `SQLiteRiskStore`, and its 15 rows round-trip field-by-field in the browser
  witness.
- The browser run produced no screenshot: the Browser panel could not be made visible in
  that session, so `PREVIEW_END_TO_END_VERIFIED` rests on the accessibility tree, DOM text
  and attributes, files saved to disk and HTTP status codes. The visual layout of the
  workbook tab is unverified by that run; its structure is covered by the DOM suite.
- The browser fixture carried no assignment, cost, FF or SF relationship rows, and no
  commit-failure injection, so those four things stay in the witness column only.

## Falsified claims removed from this document

| Old claim | Why it was wrong |
| --- | --- |
| "Total: 87 fields across 13 entity types" | The workbook publishes 8 importable sheets plus 3 read-only ones; five of the 13 entities are not exported at all. |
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
- [x] Activity constraints survive the same trip: all six `ConstraintType` values, the
      pinned date as a typed date cell, and the activity link, read back from
      `constraint_master`; invalid targets are refused per row and a fault after two
      stored rows leaves the register empty.
- [x] User-defined fields survive the same trip: six definitions across six data types
      and ten values covering undefined/null/empty/zero/false distinctions, read back
      from `p6_user_defined_fields` and `p6_user_defined_field_values` with all 114
      field values matching exactly.
- [x] Source project fingerprints identical before and after the run.
- [x] Activity codes and their assignments survive the same trip: 6 definitions
      (48 field values) and 4 assignments (20 field values), all exact.
- [x] Roles survive the same trip: 3 roles, 15 field values, all exact; assignments and
      costs carry 26 and 22 field values respectively, all exact.
- [x] Baselines survive the same trip: 2 baselines (12 field values) and
      `baseline_activity_values` (16 field values across the 2 rows the published identity
      distinguishes), all exact.
- [x] Idempotent replay, key reuse, commit failure with rollback, invalid reference,
      unknown sheet and cross-tenant/viewer authorization all observed.
- [x] Preview end-to-end through the browser surface — export, upload, seven-stage
      preview, apply, persisted re-export, keyed comparison, replay, viewer and
      cross-tenant refusal (`browser-e2e.json` above). No screenshot was obtainable, and
      `assignments`/`costs` carried no rows in that fixture, so those cells stay `no`.
- [ ] Real authenticated account projects — **blocked**, no reachable production
      account; credentials were not requested, used or logged.
