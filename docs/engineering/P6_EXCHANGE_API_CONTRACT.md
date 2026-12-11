# P6 Exchange API contract (`p6-exchange-api.v1`)

Backend contract for the workspace Import / Export surface. The Web UI is Agent 1's
scope; this document defines what the backend accepts and returns.

## Endpoints

| Method | Path | Permission | Purpose |
| --- | --- | --- | --- |
| GET | `/api/projects/{project}/exchange/datasets` | `PROJECT_READ` | Catalogue: datasets, columns, importability, export formats. |
| GET | `/api/projects/{project}/exchange/export?dataset=...&format=csv\|xlsx` | `PROJECT_READ` | Download the dataset from authoritative stores. CSV is JSON-wrapped; XLSX streams bytes with `Content-Disposition` and `X-Content-SHA256`. |
| POST | `/api/projects/{project}/exchange/import/preview` | `PROJECT_READ` | Validate a file and return row diagnostics without writing. |
| POST | `/api/projects/{project}/exchange/import` | `PROJECT_WRITE` | Validate and atomically apply a file; requires `idempotency_key`. |
| GET | `/api/projects/{project}/exchange/imports` | `PROJECT_READ` | Newest-first run history. |
| GET | `/api/projects/{project}/exchange/workbook` | `PROJECT_READ` | Whole-project workbook as one `.xlsx` file: `X-Content-SHA256` plus `Content-Disposition`; see below. |
| POST | `/api/projects/{project}/exchange/workbook/preview` | `PROJECT_READ` | Validate a whole workbook and return the staging trail without writing. |
| POST | `/api/projects/{project}/exchange/workbook` | `PROJECT_WRITE` | Atomically apply a whole workbook; requires `idempotency_key`. |

Payload: `{dataset, content, format?, idempotency_key?}`. `format` is `csv`
(default) or `xlsx`; XLSX `content` is base64 of the workbook bytes. Maximum
content length is 1,000,000 characters.

## Datasets and columns

| Dataset | Importable | Columns |
| --- | --- | --- |
| `activities` | yes | `activity_id, name, activity_type, status, actual_start, expected_finish, duration_value, duration_unit, percent_complete, wbs_id` |
| `resources` | yes | `resource_id, name, resource_type, parent_resource_id, calendar_id, default_units_per_time, unit_of_measure, email, is_active` |
| `wbs` | yes | `wbs_id, code, name, parent_wbs_id, sequence_number` |
| `assignments` | yes | `assignment_id, activity_id, resource_id, role_id, units, actual_units, remaining_units, planned_cost, actual_cost, remaining_cost, unit, currency, calendar_id` |
| `costs` | yes | `expense_id, name, category, activity_id, wbs_id, expense_date, planned_cost, actual_cost, remaining_cost, currency, note` |
| `constraints` | yes | `constraint_id, activity_id, constraint_type, constraint_date` |
| `code_definitions` | yes | `code_id, value_id, name, subject_area, scope_kind, scope_key, value, description` |
| `code_assignments` | yes | `code_id, value_id, owner_type, owner_id, metadata` |
| `risks` | no | `risk_id, title, category, status, probability, impact, score, exposure, owner, response_strategy, date_identified` |

Imports are create-only. Existing IDs are rejected (`*_ALREADY_EXISTS`), as are
duplicate IDs inside the file. Identifiers stay text in XLSX; numeric and date
columns use typed cells where the contract defines them.

## Complete-project workbook (`p6-exchange-workbook.v1`)

The dataset routes move one table at a time. The workbook routes move a whole
project in one `.xlsx` and reuse the same catalogue, producers, field validators,
conflict detection and `ImportStagingWorkflow`; they are not a second import or
export implementation. Both workbook `POST` bodies are
`{content, wbs_root_policy}` plus `idempotency_key` on apply, where `content` is
base64 of the file bytes and is refused over `MAX_IMPORT_CHARS` (1,000,000
characters) before any sheet is decoded — the same bound the catalogue publishes
as `max_import_chars` and the standalone importer enforces.

| Order | Sheet | Importable | Contract fields |
| --- | --- | --- | --- |
| 1 | `project` | no | 18 read-only identity columns |
| 2 | `calendars` | yes | 18 |
| 3 | `resources` | yes | 9 |
| 4 | `wbs` | yes | 5 |
| 5 | `activities` | yes | 10 |
| 6 | `constraints` | yes | 4 |
| 7 | `code_definitions` | yes | 8 |
| 8 | `code_assignments` | yes | 5 |
| 9 | `assignments` | yes | 13 |
| 10 | `costs` | yes | 11 |
| 11 | `relationships` | yes | 6 |
| 12 | `risks` | no | 11 read-only columns |
| 13 | `manifest` | no | `kind, name, fields, field_count, row_count, importable, note` |

`WORKBOOK_IMPORT_ORDER` is fixed so every reference resolves before the row that
needs it: calendars before resources and assignments, wbs before activities,
activities before constraints, code assignments and costs, code definitions
before code assignments, activities and resources before assignments,
activities/wbs before costs, and activities before relationships. The `manifest` sheet is written by the exporter
and states, per sheet and per entity, the field count, the row count, whether the
rows are importable, and a note for anything the reader must not assume.
Unsupported sheets and read-only sheets are reported, never dropped:
`project` and `risks` carry `WORKBOOK_SHEET_PROJECT_IDENTITY_READONLY` /
`WORKBOOK_SHEET_DATASET_READ_ONLY`, and an unknown sheet fails validation with
`WORKBOOK_SHEET_UNKNOWN`.

`GET` answers with the file itself; the client checks the body's SHA-256 against
`X-Content-SHA256` before it offers the download. A dataset with no rows keeps its
sheet with `row_count: 0`, because a sheet that vanished cannot be told apart from
one the writer never tried to write.

Both `POST` routes return the `staging` session of the run they just drove: the
seven stages `upload, mapping, validation, conflict_detection, preview, commit,
results` with their counters, the workflow's own `current_stage` and `status`, and
the audit entries. Preview stops at `preview`; apply is the only route that reaches
`commit`, and a commit that fails is reported as `rolled_back` with
`records_persisted: 0`. The client renders these values as they arrive and does not
recount them.

The workspace Import/Export page is the reference client
(`apps/web/src/workspace-exchange.ts`: `downloadProjectWorkbook`,
`previewWorkbook`, `applyWorkbook`, `parseWorkbookCheck`). It refuses a workbook
whose `schema_version` it does not know instead of guessing, so an older or newer
file cannot be half-applied.

### WBS root policy

A project root exists on both sides, so the file's root row cannot be written
blindly. `wbs_root_policy` is `reject` (default) or `map`; any other value is
`EXCHANGE_WBS_ROOT_POLICY_UNKNOWN`, and a non-`reject` policy on a non-`wbs`
dataset is `EXCHANGE_WBS_ROOT_POLICY_NOT_APPLICABLE`. The plan the preview reports
as `wbs_root` is one of four actions: `create` when the target project has no WBS
root, `reuse` when the file root and the target root are the same node, `map` when
the file root's children are re-parented onto the target's own root, and otherwise
— `reject` with two different roots — a `WBS_ROOT_CONFLICT` row error on
`parent_wbs_id`. `map` never overwrites the target root's code, name or sequence,
and neither policy can create a second project root: the
`uq_wbs_master_project_root` constraint stays in force.

### Constraint sheet

`CONSTRAINT_COLUMNS` is `constraint_id · activity_id · constraint_type ·
constraint_date`. A constraint travels in its own sheet and is never folded into the
activity row, because the stored pin is a scheduling *input* while the activity's
early and late dates are scheduler *output*: exporting them together would make the
two indistinguishable on the far side. The sheet therefore carries no computed dates.
`constraint_date` is written as a typed date cell and read back as `YYYY-MM-DD`.

Row validation refuses, per row, what the write boundary refuses on apply:
`INVALID_CONSTRAINT_ID`, `INVALID_ACTIVITY_ID`, `INVALID_CONSTRAINT_TYPE` (there is
nothing to infer, unlike a relationship type), `INVALID_CONSTRAINT_DATE` and
`CONSTRAINT_DATE_REQUIRED`. Reference checks add `CONSTRAINT_ALREADY_EXISTS`,
`CONSTRAINT_ID_DUPLICATE_IN_FILE`, `CONSTRAINT_ACTIVITY_NOT_FOUND`,
`DUPLICATE_CONSTRAINT_TYPE` and
`CONSTRAINT_ACTIVITY_TYPE_UNSUPPORTED:<activity type>`. The activity a row points at
may be one the same file is about to create, so the activities sheet is consulted for
its *type* and not only its identity, and a level-of-effort or WBS-summary target is
refused at preview instead of failing the batch. Apply re-reads the register after
writing and reports `EXCHANGE_CONSTRAINT_NOT_PERSISTED` or
`EXCHANGE_CONSTRAINT_VERIFICATION_FAILED` if a stored tuple drifted.

### Code sheets

The workbook carries activity codes as two sheets: `code_definitions` (the
dictionary of code types and their ordered values) and `code_assignments` (the
links between activities and code values). The register stores each code
definition as a single row with an ordered `values_json` list, so the sheet
flattens that list into one row per `(code_id, value_id)` pair; the import
reconstitutes the register rows from those pairs.

`code_definitions` validation refuses, per row:
`CODE_VALUE_ID_REQUIRED` (a value row without a value_id),
`CODE_DEFINITION_CONFLICT_IN_FILE` (two rows for the same code_id carry
different name, subject_area, scope_kind or scope_key),
`CODE_ALREADY_EXISTS` (the code_id already exists in the target project's
register), `DUPLICATE_CODE_VALUE` (the same value_id appears twice under one
code_id in the file), and `CODE_DEFINITION_MIXED_ROWS` (a row mixes value-level
fields with code-level-only fields).

`code_assignments` validation refuses, per row:
`CODE_ASSIGNMENT_DUPLICATE_IN_FILE` (the same assignment key appears twice),
`CODE_ASSIGNMENT_CODE_NOT_FOUND` (the code_id is neither in the register nor in
the same file's definitions sheet), `CODE_ASSIGNMENT_VALUE_NOT_FOUND` (the
value_id is not among that code's values), and
`CODE_ASSIGNMENT_OWNER_NOT_FOUND` (the owner activity does not exist in the
project or in the same file). Apply writes nothing when any row is refused; the
refusal codes are reported per row and the batch does not partially commit.

Formula escaping applies to code names and values: a leading `= + - @` is
prefix-escaped with an apostrophe on export and stored as literal text on
import, so `=SUM(...)` in a code value survives the round trip without being
interpreted as a spreadsheet formula.

### Entities the workbook does not carry yet

`baselines`, `baseline_activity_values`, `user_defined_fields` and `roles` are
listed in the manifest as `WORKBOOK_ENTITY_NOT_EXPORTED`
(`WORKBOOK_UNEXPORTED_ENTITIES`). Export is therefore not a complete substitute
for those entities, and no capability document may claim a persisted round trip
for them.

## Validation

- Required/unknown columns, row arity, blank rows and duplicate headers fail with
  row/field/code diagnostics; preview never writes.
- Enum values: activity type, status, duration unit, resource type.
- WBS: parent must exist in the project or in the same file; cycles and
  `PROJECT`-kind roots that conflict with the existing root fail closed.
- Activities: WBS is required; dates and percentages are validated.
- Assignments: activity and resource must exist; decimals must be finite.
- Costs: activity/WBS references must exist; expense date is ISO.
- Constraints: the target activity must exist in the project or in the same file, its
  type must be one the scheduler can pin, and one activity cannot carry the same
  constraint type twice.
- Code definitions: code_id must be unique within the file; value_id must be unique
  within a code_id; name, subject_area, scope_kind and scope_key must not conflict
  across rows of the same code_id; scope_kind is one of GLOBAL, PROJECT, EPS.
- Code assignments: the (code_id, value_id) pair must exist in the register or in
  the same file's definitions sheet; the owner activity must exist in the project
  or in the same file; no duplicate assignment keys within the file.
- Cross-tenant/project references never resolve; every read and write is scoped.
- Spreadsheet formula injection is neutralised on export (leading `= + - @ TAB CR`
  becomes an apostrophe-prefixed literal); imports store text as data.

## Atomicity and idempotency

Apply validates the full dependency graph first, then writes inside one
application-owned transaction. A failing row, repository exception, constraint
violation or stale reference rolls back the entire batch. A register written inside
that transaction does not commit for itself: it detects the open transaction and
leaves the commit, and with it the durability of every earlier row of the batch, to
the caller. The run record and the
idempotency reservation are part of the same transaction, so a rolled-back batch
does not reserve its key. Same key + same normalized payload returns the stored
run with `replayed: true`; same key + different payload returns HTTP 409
`EXCHANGE_IDEMPOTENCY_KEY_REUSE`.

## Formats

- CSV: UTF-8, `csv.DictReader`/`DictWriter`, quoted fields, embedded delimiters
  and multiline cells supported.
- XLSX: one worksheet, header row, typed numeric/date cells, base64 transport.
- XML: not part of this contract. No versioned XML register schema exists in the
  repository, so the backend does not invent one.

## Compatibility

CSV remains the default. The contract only adds datasets, `format`, and
`atomic`/`created` fields; existing `resources` CSV clients keep working.
