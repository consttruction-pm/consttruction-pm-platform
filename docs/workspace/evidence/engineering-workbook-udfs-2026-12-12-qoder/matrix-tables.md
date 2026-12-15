### run

| field | value |
| --- | --- |
| HEAD | `ae3e347499799a9e59b2993961ae1bab7a0ddc43` |
| branch | `feat/stage2-ai-assistant-v1-completion` |
| generated at | `2026-12-11T23:26:47.899251+00:00` |
| python | 3.13.9 |
| runtime | construction_pm preview runtime (SQLite), authenticated demo users through the real HTTP routes |
| dirty paths | 9 |
| source export | `54011f17012db71bd47bdd6a1395dd16b58e5a20b6ebd4025770ec8547404df2` (20126 bytes) |
| re-export | `49de49ce7080ef7a1accf6921eecb1294691ba3c78772a333bca0938c8f08d31` (20204 bytes) |

### round-trip fidelity per dataset

| dataset | identity | fields | source rows | target rows | rows compared | field values compared | exact | documented | unsupported+warned | unexplained |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `activities` | `activity_id` | 10 | 4 / 4 | 4 | 4 | 40 | 40 | 0 | 0 | **0** |
| `assignments` | `assignment_id` | 13 | 2 / 2 | 2 | 2 | 26 | 26 | 0 | 0 | **0** |
| `calendars` | `calendar_id` | 18 | 5 / 5 | 6 | 5 | 90 | 90 | 0 | 0 | **0** |
| `code_assignments` | `_witness_key` | 5 | 4 / 4 | 4 | 4 | 20 | 20 | 0 | 0 | **0** |
| `code_definitions` | `_witness_key` | 8 | 6 / 6 | 6 | 6 | 48 | 48 | 0 | 0 | **0** |
| `constraints` | `constraint_id` | 4 | 6 / 6 | 6 | 6 | 24 | 24 | 0 | 0 | **0** |
| `costs` | `expense_id` | 11 | 2 / 2 | 2 | 2 | 22 | 22 | 0 | 0 | **0** |
| `relationships` | `relationship_id` | 6 | 4 / 4 | 4 | 4 | 24 | 24 | 0 | 0 | **0** |
| `resources` | `resource_id` | 9 | 3 / 3 | 3 | 3 | 27 | 27 | 0 | 0 | **0** |
| `udf_definitions` | `_witness_key` | 8 | 6 / 6 | 6 | 6 | 54 | 54 | 0 | 0 | **0** |
| `udf_values` | `_witness_key` | 5 | 10 / 10 | 10 | 10 | 60 | 60 | 0 | 0 | **0** |
| `wbs` | `wbs_id` | 5 | 4 / 4 | 4 | 3 | 15 | 13 | 2 | 0 | **0** |

### totals

| measurement | value |
| --- | --- |
| source rows in the fixture | 56 |
| rows compared | 55 |
| field values compared | 450 |
| exact match | 448 |
| documented semantic transformation | 2 |
| unsupported with explicit warning | 0 |
| unexplained mismatch | **0** |
| unexpected source-only rows | 0 |
| documented pairs that were not as declared | {} |
| source project untouched | True |
| fixture is not empty | True |
| source and target are different projects | 'wb-rt-src' vs 'wb-rt-dst' |

### workbook field coverage per dataset

| dataset | canonical table | table columns | workbook fields | entity columns not carried | which ones | fields not on the table | which ones |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `activities` | `activity_master` | 24 - 4 scope | 10 | 11 | `actual_finish`, `remaining_duration`, `remaining_start`, `percent_complete_type`, `planned_finish`, `leveling_priority`, `original_duration`, `status_code`, `duration_type`, `short_name`, `cost_account_id` | 1 | `wbs_id` |
| `assignments` | `p6_resource_assignment` | 22 - 3 scope | 13 | 6 | `note`, `calendar_version`, `is_driving`, `units_per_time`, `units_per_time_period`, `hours_per_units_time_period` | 0 | none |
| `calendars` | `calendar_master` | 11 - 4 scope | 18 | 0 | none | 11 | `definition_present`, `system`, `working_weekdays`, `holidays`, `daily_intervals`, `hours_per_day`, `hours_per_week`, `hours_per_month`, `hours_per_year`, `exceptions`, `work_hours` |
| `code_assignments` | `p6_code_assignment` | 8 - 3 scope | 5 | 0 | none | 0 | none |
| `code_definitions` | `p6_code_definition` | 9 - 3 scope | 8 | 1 | `values_json` | 3 | `value_id`, `value`, `description` |
| `constraints` | `constraint_master` | 8 - 4 scope | 4 | 0 | none | 0 | none |
| `costs` | `p6_expense` | 19 - 4 scope | 11 | 4 | `cost_account_id`, `accrual_type`, `idempotency_key`, `fingerprint` | 0 | none |
| `relationships` | `relationship_master` | 10 - 4 scope | 6 | 0 | none | 0 | none |
| `resources` | `p6_resource_master` | 13 - 4 scope | 9 | 0 | none | 0 | none |
| `udf_definitions` | `p6_user_defined_fields` | 13 - 3 scope | 8 | 3 | `registry_version`, `allowed_values_json`, `payload_json` | 1 | `allowed_values` |
| `udf_values` | `p6_user_defined_field_values` | 8 - 3 scope | 5 | 1 | `value_json` | 1 | `value` |
| `wbs` | `wbs_master` | 12 - 4 scope | 5 | 3 | `parent_kind`, `status`, `percent_complete_technique` | 0 | none |

### exported workbook manifest

| # | sheet | importable | fields | rows | note |
| --- | --- | --- | --- | --- | --- |
| 1 | `project` | no | 18 | 1 | `WORKBOOK_SHEET_PROJECT_IDENTITY_READONLY` |
| 2 | `calendars` | yes | 18 | 5 | `calendars: CALENDAR_DEFINITION_ABSENT:CAL-BARE:v1` |
| 3 | `resources` | yes | 9 | 3 | — |
| 4 | `wbs` | yes | 5 | 4 | — |
| 5 | `udf_definitions` | yes | 8 | 6 | — |
| 6 | `activities` | yes | 10 | 4 | — |
| 7 | `udf_values` | yes | 5 | 10 | — |
| 8 | `constraints` | yes | 4 | 6 | — |
| 9 | `code_definitions` | yes | 8 | 6 | — |
| 10 | `code_assignments` | yes | 5 | 4 | — |
| 11 | `assignments` | yes | 13 | 2 | — |
| 12 | `costs` | yes | 11 | 2 | — |
| 13 | `relationships` | yes | 6 | 4 | — |
| 14 | `risks` | no | 11 | 0 | `WORKBOOK_SHEET_DATASET_READ_ONLY` |

### Entities the manifest declares as not exported

| entity not exported | manifest code |
| --- | --- |
| `baselines` | `WORKBOOK_ENTITY_NOT_EXPORTED` |
| `baseline_activity_values` | `WORKBOOK_ENTITY_NOT_EXPORTED` |
| `roles` | `WORKBOOK_ENTITY_NOT_EXPORTED` |

### staging session returned by apply

| stage | counters as returned by the server |
| --- | --- |
| stages reached | `upload` → `mapping` → `validation` → `conflict_detection` → `preview` → `commit` → `results` |
| session status | `completed` |
| current stage | `results` |
| upload | {"file_format": "xlsx", "file_name": "wb-rt-dst-exchange.xlsx", "sheet_count": 15, "total_rows": 56} |
| mapping | {"entity_mappings_applied": 12, "fields_mapped": 102, "fields_unmapped": 0} |
| validation | {"errors": 0, "passed": 56, "total_checks": 56, "warnings": 2} |
| conflict detection | {"baseline_conflicts": 0, "blocked_operations": 0, "calendar_conflicts": 0} |
| preview | {"estimated_duration_seconds": 0.0, "total_records": 56} |
| commit | {"committed_at": "2026-12-12T02:56:38.951633+03:30", "records_persisted": 52, "rolled_back": false, "transaction_id": "5be138d376d0068d"} |
| results | {"completed_at": "2026-12-12T02:56:38.951765+03:30", "final_status": "completed", "total_errors": 0, "total_warnings": 0} |
| audit entries | 13 |

### failure, replay and authorization scenarios

| scenario | observed result |
| --- | --- |
| idempotent replay | same key + same payload → HTTP `200`, `replayed: True`, created `52` again in the response only (no second write) |
| idempotency key reuse | same key + other policy → HTTP `409` `EXCHANGE_IDEMPOTENCY_KEY_REUSE` |
| commit failure | HTTP `400` `ACTIVITY_PERSISTENCE_FAULT`, `rolled_back: True`, nothing written: `True`; same-key retry after the fault: HTTP `200`, rows `52` |
| invalid reference | HTTP `400` `ACTIVITY_WBS_NOT_FOUND`, valid: `False`, table counts unchanged: `True` |
| unknown sheet / malformed row | HTTP `200`, valid: `False`, `ACTIVITY_WBS_NOT_FOUND, EXCHANGE_COLUMN_UNKNOWN, EXCHANGE_ROW_ARITY, WORKBOOK_SHEET_UNKNOWN`, table counts unchanged: `True` |
| cross-tenant access | foreign export → HTTP `403`, foreign preview → HTTP `403` |
| viewer apply | HTTP `403` `EXCHANGE_PERMISSION_DENIED`; rows written by refused roles: `False` |
| viewer export / preview | HTTP `200` / `200` (valid: `True`) — read paths stay open, the write path does not |

### regression gate, per module

| module (own pytest invocation) | test functions | passed | failed | skipped | errors | exit code | wall clock |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `test_exchange_workbook` | 10 | 10 | 0 | 0 | 0 | 0 | 105.36s |
| `test_exchange_api` | 9 | 9 | 0 | 0 | 0 | 0 | 70.46s |
| `test_exchange_registers` | 5 | 5 | 0 | 0 | 0 | 0 | 36.32s |
| `test_exchange_calendar_relationship` | 8 | 8 | 0 | 0 | 0 | 0 | 61.66s |
| `test_p6_constraint_api` | 6 | 6 | 0 | 0 | 0 | 0 | 1.54s |
| `test_exchange_wbs_root_policy` | 9 | 9 | 0 | 0 | 0 | 0 | 74.92s |

All modules exited zero: `True`. each module ran as its own pytest invocation; the matrix must report them per module and must not add them together.

