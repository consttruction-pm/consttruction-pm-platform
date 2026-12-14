### run

| field | value |
| --- | --- |
| HEAD | `5df89b1e5fd4146ea644ae95a4d57c1b351f46a4` |
| branch | `feat/stage2-ai-assistant-v1-completion` |
| generated at | `2026-12-11T22:35:15.496252+00:00` |
| python | 3.13.9 |
| runtime | construction_pm preview runtime (SQLite), authenticated demo users through the real HTTP routes |
| dirty paths | 9 |
| source export | `c38be988b9f42f311806f036cb75e87a552b56ac12160b3d23fff465cf35f9e2` (18042 bytes) |
| re-export | `b44b8213f28ca73c1f6cd06012446fcaed9ad2b6ec2aa558e95520d92747ab8d` (18115 bytes) |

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
| `wbs` | `wbs_id` | 5 | 4 / 4 | 4 | 3 | 15 | 13 | 2 | 0 | **0** |

### totals

| measurement | value |
| --- | --- |
| source rows in the fixture | 40 |
| rows compared | 39 |
| field values compared | 336 |
| exact match | 334 |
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
| `wbs` | `wbs_master` | 12 - 4 scope | 5 | 3 | `parent_kind`, `status`, `percent_complete_technique` | 0 | none |

### exported workbook manifest

| # | sheet | importable | fields | rows | note |
| --- | --- | --- | --- | --- | --- |
| 1 | `project` | no | 18 | 1 | `WORKBOOK_SHEET_PROJECT_IDENTITY_READONLY` |
| 2 | `calendars` | yes | 18 | 5 | `calendars: CALENDAR_DEFINITION_ABSENT:CAL-BARE:v1` |
| 3 | `resources` | yes | 9 | 3 | — |
| 4 | `wbs` | yes | 5 | 4 | — |
| 5 | `activities` | yes | 10 | 4 | — |
| 6 | `constraints` | yes | 4 | 6 | — |
| 7 | `code_definitions` | yes | 8 | 6 | — |
| 8 | `code_assignments` | yes | 5 | 4 | — |
| 9 | `assignments` | yes | 13 | 2 | — |
| 10 | `costs` | yes | 11 | 2 | — |
| 11 | `relationships` | yes | 6 | 4 | — |
| 12 | `risks` | no | 11 | 0 | `WORKBOOK_SHEET_DATASET_READ_ONLY` |

### Entities the manifest declares as not exported

| entity not exported | manifest code |
| --- | --- |
| `baselines` | `WORKBOOK_ENTITY_NOT_EXPORTED` |
| `baseline_activity_values` | `WORKBOOK_ENTITY_NOT_EXPORTED` |
| `user_defined_fields` | `WORKBOOK_ENTITY_NOT_EXPORTED` |
| `roles` | `WORKBOOK_ENTITY_NOT_EXPORTED` |

### staging session returned by apply

| stage | counters as returned by the server |
| --- | --- |
| stages reached | `upload` → `mapping` → `validation` → `conflict_detection` → `preview` → `commit` → `results` |
| session status | `completed` |
| current stage | `results` |
| upload | {"file_format": "xlsx", "file_name": "wb-rt-dst-exchange.xlsx", "sheet_count": 13, "total_rows": 40} |
| mapping | {"entity_mappings_applied": 10, "fields_mapped": 89, "fields_unmapped": 0} |
| validation | {"errors": 0, "passed": 40, "total_checks": 40, "warnings": 2} |
| conflict detection | {"baseline_conflicts": 0, "blocked_operations": 0, "calendar_conflicts": 0} |
| preview | {"estimated_duration_seconds": 0.0, "total_records": 40} |
| commit | {"committed_at": "2026-12-12T02:05:08.436207+03:30", "records_persisted": 36, "rolled_back": false, "transaction_id": "5f0513baa7341900"} |
| results | {"completed_at": "2026-12-12T02:05:08.436366+03:30", "final_status": "completed", "total_errors": 0, "total_warnings": 0} |
| audit entries | 13 |

### failure, replay and authorization scenarios

| scenario | observed result |
| --- | --- |
| idempotent replay | same key + same payload → HTTP `200`, `replayed: True`, created `36` again in the response only (no second write) |
| idempotency key reuse | same key + other policy → HTTP `409` `EXCHANGE_IDEMPOTENCY_KEY_REUSE` |
| commit failure | HTTP `400` `ACTIVITY_PERSISTENCE_FAULT`, `rolled_back: True`, nothing written: `True`; same-key retry after the fault: HTTP `200`, rows `36` |
| invalid reference | HTTP `400` `ACTIVITY_WBS_NOT_FOUND`, valid: `False`, table counts unchanged: `True` |
| unknown sheet / malformed row | HTTP `200`, valid: `False`, `ACTIVITY_WBS_NOT_FOUND, EXCHANGE_COLUMN_UNKNOWN, EXCHANGE_ROW_ARITY, WORKBOOK_SHEET_UNKNOWN`, table counts unchanged: `True` |
| cross-tenant access | foreign export → HTTP `403`, foreign preview → HTTP `403` |
| viewer apply | HTTP `403` `EXCHANGE_PERMISSION_DENIED`; rows written by refused roles: `False` |
| viewer export / preview | HTTP `200` / `200` (valid: `True`) — read paths stay open, the write path does not |

### regression gate, per module

| module (own pytest invocation) | test functions | passed | failed | skipped | errors | exit code | wall clock |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `test_exchange_workbook` | 10 | 10 | 0 | 0 | 0 | 0 | 58.39s |
| `test_exchange_api` | 9 | 9 | 0 | 0 | 0 | 0 | 61.69s |
| `test_exchange_registers` | 5 | 5 | 0 | 0 | 0 | 0 | 24.95s |
| `test_exchange_calendar_relationship` | 8 | 8 | 0 | 0 | 0 | 0 | 72.49s |
| `test_p6_constraint_api` | 6 | 6 | 0 | 0 | 0 | 0 | 5.23s |
| `test_exchange_wbs_root_policy` | 9 | 9 | 0 | 0 | 0 | 0 | 57.77s |

All modules exited zero: `True`. each module ran as its own pytest invocation; the matrix must report them per module and must not add them together.

