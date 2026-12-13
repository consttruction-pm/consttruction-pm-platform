# RES-007 — Manual planning of future-period assignments across buckets

Matrix row **123** (`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`), clause
*"Editing a future bucket stores the planned units/cost, respects the limits and settings Help names, and
re-reads after reload"* in the *Resource Assignment window, buckets, limits*.

Started 2026-12-13 on a branch cut from `origin/main` at **`5db4b2478`**. Every code pointer below was
run on that head; every Help sentence is quoted from the committed corpus
`docs/reference/help/engineering-v26/pages.txt`, with the corpus line, the footer page it carries and the
PDF page computed from the form-feed count. The register's own two citations check out: printed page 31 of
68 is PDF page 225, printed page 54 of 68 is PDF page 248.

**Status stays MISSING.** Nothing in this file is a witness; it is a Help reading plus source inspection,
and the row only moves when the write path, the window and the two witnesses exist.

## 1. What Help says

### 1.1 The clause the row is named for (PDF 225, footer "Page 31 of 68", corpus 12321–12358)

> When you specify an activity's total budgeted or planned units, the budgeted or planned units for an
> assignment to that activity are spread evenly across the duration of the activity, in the timescale
> increment you choose.

> To achieve the most precise resource/role distribution plan, you can manually enter the budgeted or
> planned resource/role allocation per assignment in the timescale unit you choose (days, weeks, months,
> quarters, years, or financial periods).

> By manually entering the planned resource/role distribution in future period assignment buckets, you can
> create an accurate baseline plan to measure against current project progress.

> If work on an activity is not proceeding according to plan, you can manually update the remaining units
> for an assignment's future periods, enabling you to measure the remaining work for an assignment without
> changing the original plan.

### 1.2 The privilege (PDF 227, footer "Page 32 of 68", corpus 12383–12384)

> You must have the 'Edit Future Periods' project privilege to manually enter future period data.

The same requirement is repeated twice more in the chapter — at corpus 12439 ("No. You must have the 'Edit
Future Periods' project privilege to manually enter or edit data in …") and, in the procedure itself, at
corpus 13528–13529 — and the privilege guide closes the loop (PDF 492, corpus 26561–26565):

> **Edit Future Periods option** — Determines whether the profile will enable users to enter, modify, and
> delete future period assignment values in the Planned Units and Remaining (Early) Units fields of the
> Resource Usage Spreadsheet using P6 Professional. The 'Add/Edit Activities Except Relationships' project
> privilege is also required for this functionality.

That sentence fixes three things this unit must not invent: the operation set is **enter, modify, delete**;
the two editable fields are **Planned Units** and **Remaining (Early) Units**; and the window is the
**Resource Usage Spreadsheet**.

### 1.3 The spreadsheet and the *Manual* curve (PDF 245–246, footers "Page 51/52 of 68")

> You can enter future period budgeted or planned and remaining values in the Budgeted or Planned Units and
> Remaining (Early) Units fields in the Resource Usage Spreadsheet. (corpus 13416–13417)

> When you manually enter a value in a future period bucket for an assignment, the module automatically
> enters a value of Manual in the assignment's associated Curve column. (corpus 13437–13438)

> You can enter or edit future period assignment values manually per bucket for labor, non-labor, and
> material resource assignments, as well as for role assignments. (corpus 13495–13496)

> If the project option 'Link Budgeted or Planned and At Completion for not started activities' is selected
> (Project Details, Calculations tab) and you enter a value in the Planned or Budgeted Units field for a not
> started activity, the module automatically populates the Remaining Units field with the same value; the
> reverse is also true. If this setting is not marked, you can enter different values for the same future
> period in the Planned or Budgeted Units and Remaining Units fields. (corpus 13519–13525)

### 1.4 Total-spread, curve removal, editability colour (PDF 247, footer "Page 53 of 68")

> When you enter the total budgeted or planned or remaining units for an assignment, the values are spread
> evenly over the budgeted or planned duration of the activity. Then, you can modify the values manually to
> define the planned resource distribution. (corpus 13537–13539)

> Once you modify a resource curve's distribution, the curve is removed from the assignment. (corpus
> 13549–13550)

> Assignment buckets that are available for editing display with a white background; buckets you can not
> edit display with a gray background. (corpus 13551–13552)

### 1.5 The preference clause the row names (PDF 248, footer "Page 54 of 68", corpus 13618–13640)

> The values you enter in the Budgeted or Planned Units and Remaining (Early) Units fields are converted to
> the Unit/Time specified in the User Preferences, Time Units tab. For example, if the Unit/Time user
> preference is set to Hour and you enter 1d, the value is converted to 8h.

> Additionally, your user preference setting for 'Interval for time-distributed resource calculations'
> (User Preferences, Resource Analysis tab) determines the minimum timescale interval in which you can enter
> or edit data. For example, if this option is set to Week, you can only enter or edit data in weekly,
> monthly, quarterly, or financial period timescale buckets. … When you display timescale intervals smaller
> than the interval specified as your user preference, the buckets are not editable.

## 2. Decomposition of the row's expected result

| # | Help obligation | where it must live |
| --- | --- | --- |
| R1 | a bucket for one assignment can be **entered** | assignment-period write path |
| R2 | a stored bucket can be **modified** and **deleted** | same path, currently insert-only |
| R3 | the two fields **Planned Units** and **Remaining (Early) Units** are separate | assignment-period store has one series today |
| R4 | the **Edit Future Periods** privilege gates enter/modify/delete | `privilege_gates.py` rule + catalogue key |
| R5 | entered value is **converted to the Unit/Time preference** (1d → 8h) | write path, over the existing rate fields |
| R6 | a bucket finer than **'Interval for time-distributed resource calculations'** is not editable | server refusal + client gray cell |
| R7 | typing a bucket stamps the assignment's **Curve = Manual** | assignment record + read model |
| R8 | the project option **'Link Budgeted or Planned and At Completion for not started activities'** mirrors the two fields | write path |
| R9 | entering the **total** spreads it evenly over the planned duration | existing spread helper, wired to the write path |
| R10 | the window shows buckets per timescale with white/gray editability | Resource Usage Spreadsheet surface |
| R11 | the value **re-reads after reload** | GET leg (exists) + the new fields |

## 3. The measured gap on `5db4b2478`

**Storage exists, and it is the schedule's own input.** `P6ResourceAssignmentPeriodValue`
(`src/construction_pm/p6_resource_assignment_repository.py:549-575`) is keyed
(tenant, project, assignment, period_start) and carries `units` + `cost`. The importer fills it from
`resource_assignment_spreads` rows using their `budgeted_units`
(`src/construction_pm/importing/reference_persistence.py:1015-1026`), and the authoritative schedule
composer reads it back (`src/construction_pm/authoritative_schedule_input_composer.py:84`, `:96`, `:337`).
So this table, not the resource-spread bucket table, is what Help's *Planned Units* bucket means.

**R2 is refused by design today.** `SQLiteP6ResourceAssignmentPeriodRepository.upsert`
(`:653-690`) compares the stored row and raises `IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE` on any change
to `activity_id`, `resource_id`, `units` or `cost` (`:664-672`); the Postgres class at `:737+` mirrors it.
A test pins that behaviour (`tests/integration/test_p6_resource_assignment_postgres_live.py:120`). Editing
a bucket — the word Help uses three times — is therefore impossible.

**R3 has no store.** The model has one `units` series; there is no planned/remaining discriminator, and the
assignment-level remaining total (`P6ResourceAssignment.remaining_units`) is a single number, not per bucket.

**R4 is a dead catalogue entry.** `grep -rn "edit_future_periods" src/construction_pm --include=*.py`
returns exactly one line — the catalogue definition at `src/construction_pm/security_privileges.py:886`
(which does carry Help's own description and the `also_requires` pairing). `privilege_gates.py` has 33
`_rule(...)` entries and none names an assignment-period or spreadsheet route;
`grep -n spread src/construction_pm/privilege_gates.py` prints nothing. The write boundary itself only asks
for the generic `Permission.PROJECT_WRITE`
(`src/construction_pm/p6_resource_write_api.py:85-94`, and the same at
`src/construction_pm/p6_resource_spread_api.py:81`).

**R5 and R6 do not exist on the write path.** The route
(`src/construction_pm/http/project_lifecycle_routes.py:8718-8861`) converts the JSON body straight into
`Decimal(str(payload["units"]))` (`:8858`) with no unit-of-time normalisation, and nothing in the tree
models 'Interval for time-distributed resource calculations' (`grep -rn "time_distributed"
src/construction_pm` reaches only prose in `tracking_layout.py:10,26`). The pieces R5 needs are already
carried per assignment — `units_per_time`, `units_per_time_period`, `hours_per_units_time_period` in
`p6_resource_write_api.py:119-121` — and `authoritative_schedule_input_composer.py:170-237` already resolves
calendar `hours_per_day`, so the conversion has a host rather than needing a new constant.

**R7 has no field.** There is no per-assignment curve column anywhere: `grep -rn "resource_curve|curve_type"
src/construction_pm` finds only the tenant-wide privilege names `global.add_edit_delete_resource_curves`
(`security_privileges.py:516`, `security_profiles.py:313`) and the pure helper
`src/construction_pm/resources/curves.py:7`, which nothing outside its own test calls.

**R10/R11 — the window is a form, not a spreadsheet.** The client's assignment module knows the endpoint
(`apps/web/src/workspace-assignments.ts:241-243`), lists periods (`:366`), builds a payload
(`:461-479`) and posts it (`:481-504`, submitted from the handler at `:1423-1452`). That handler is a
one-bucket form — a single `periodStart`, `units`, `cost` drafted empty after each save — so there is no
per-timescale bucket grid, no planned-vs-remaining column pair, and no white/gray editability state
(Help's p.53 note). `apps/web/src/resource-usage.ts:291` (`groupResourceUsageBuckets`) is a read-only
bar chart over stored period values whose own hint says "a stored amount is never spread across days and no
bucket width is inferred".

**Correction to the pre-audit note.** The scratch survey written earlier today said `grep -rn
"resource-spreads" apps/web/src` matched test files. Re-run on both this head and the ISSUE-002 branch, the
string matches **no file under `apps/` or `docs/qa` at all** (`grep -rln "resource-spread" apps/web
--include=*.ts` prints nothing). The resource-spread register is server-side only, and per
`src/construction_pm/p6_resource_capacity_contract.py:20-23` its buckets are explicitly *not* capacity, so
the row's word "limits" is satisfied by R6's editability rule rather than by a capacity ceiling — Help
never states a capacity rejection for entering a future bucket.

## 4. Gates and witnesses

Empty until the code exists. Planned legs, in this row's shape: a `compile()` sweep over the branch delta,
the targeted backend suites run together *and* apart, the shortcut/typecheck/build legs, `npm test`, a
served HTTP witness over the enter→modify→delete cycle with the privilege both granted and withheld, and a
page witness driving the bucket grid (white vs gray cells, the *Manual* stamp after typing, reload
persistence). Each figure gets its head SHA and its transcript file here, and no two counts are added
together.

## 5. Decisions this unit does not make alone

1. **Schema.** Serving Planned and Remaining per bucket needs a field discriminator on
   `p6_resource_assignment_period_value`, i.e. a primary-key change and a rebuild migration on SQLite plus
   an ALTER on Postgres. The alternative — a second table — would leave the schedule composer reading one
   series and the UI writing the other, which fails R11's intent. Recommendation: extend the existing table.
2. **Immutability.** R2 requires that the `IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE` rule no longer apply
   to buckets the user owns. Whether the importer's rows stay immutable (they are provenance from a reference
   file) while manual rows become editable is a real behavioural split; recommendation: key it on origin.
3. **Delete.** Help says delete; there is no DELETE route for the period table today.
4. **Where the interval preference lives.** 'Interval for time-distributed resource calculations' is a
   *user* preference in the reference product; CUBI has no per-user preference store on this path
   (`p6_general_settings.py` and `project_schedule_settings_repository.py` are the nearest hosts). Server-side
   refusal needs one of them, or a documented default.
5. **The *Manual* stamp.** Store a curve field on the assignment record, or derive it from "this assignment
   has manual-origin buckets"? Derivation is cheaper but cannot express Help's curve-removal rule (p.53)
   once a real resource curve is introduced.

## 6. Reproduction

```
cd "C:/Users/SAAM FF/Documents/GitHub/cubi-line3-res007"
grep -rn "edit_future_periods" src/construction_pm --include=*.py
grep -n "IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE" src/construction_pm/p6_resource_assignment_repository.py
grep -rln "resource-spread" apps/web --include=*.ts          # empty
sed -n '12316p;13633p' docs/reference/help/engineering-v26/pages.txt   # pages 31 and 54 of 68
```

## 7. What this row still cannot claim

No bucket can be edited, deleted, or entered as a Remaining value today; the Edit Future Periods privilege
is unenforced; the entered number is not converted to the Unit/Time preference; no interval rule makes
buckets non-editable; no window presents a bucket grid. Nothing here has been run against a live server in
this file's support, so row 123 stays **MISSING** until §4 fills with witnessed numbers.
