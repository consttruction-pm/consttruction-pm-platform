# TOOLS-001 — Project Checker: what Help v26 mandates and what this build can measure

- Line: `feat/line3-tools001-project-checker`, the unit queued by §Next of
  `docs/workspace/evidence/line3-audit-followup-2026-12-07/matrix-recount-2026-12-10.md` after SCH-006.
  Authority is the re-count row **TOOLS-001** in
  `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`, verbatim:
  `TOOLS-001 | Tools > Project Checker runs a rule pass over the open project and produces its report |
  Help: Tools > Project Checker, printed pages 29–31 of 31 (PDF pages 452–454) | Checker command, run surface
  and report | A named rule set runs against stored activities, the report lists findings per activity, and
  the run is read back in the same session | MISSING (source-inspected on 327de401c …)`.
- Help edition: G57535-02, October 9 2026, Ch.11 *Tools*, printed pages 29–31 of 31 (PDF pages 452–454) in
  `docs/reference/help/engineering-v26/pages.txt`. Printed numbers come from the `Page N of M` footer on each
  page, not from the PDF index, because Ch.11 restarts its numbering.

## 1. The mandate, clause by clause

Every requirement below is quoted from those three pages; the page and footer are named so a later reader can
re-open the same text.

1. **Purpose and the three check groups.** "Use the Project Checker to assess the health of the data that
   constitutes projects. The project checker searches for data that violates unique key constraints, foreign
   key constraints, and P6 Professional business rules." (printed 29) The three groups are the report's
   primary axis, and Help is explicit that a violation is information rather than a fault: "Violations of
   business rules, foreign keys and unique key constraints in a database are not necessarily a problem, but
   can be an indication that a database contains orphaned data that could be cleaned up." (printed 29–30)
2. **Access depends on the database.** "If P6 Professional is using Oracle, Microsoft SQL, or using Cloud
   Connect, only users with Admin Superuser or Project Superuser rights can access the Project Checker. Users
   with Project Superuser rights can only run the Project Checker against the projects for which they are a
   Project Superuser. **If P6 Professional is using SQLite, any user can access the Project Checker.**"
   (printed 30) This build's register families are SQLite-only (the builders return `None` on a Postgres
   connection), so clause 2 lands on the second sentence for every deployment this line has shipped, and the
   superuser scoping is written as a tested branch rather than left implied.
3. **Named examples per group** (printed 30): business rules — "a baseline can only be associated with one
   project at a time, and … if an activity has resources assigned one of them must be assigned as the primary
   resource"; foreign keys — "which activities belong to which projects, the roles assigned to each resource
   working on an activity, and how activity code values are associated with activity codes"; unique keys —
   "there being two activities with the same ID in the same project, or two projects with the same ID".
4. **The option set** (printed 30): *Business Rule Checks*, *Foreign Key Checks*, *Unique Key Constraints*
   each gate their own group; *Group By Options* decides the report's shape — selected, "the report will have
   expandable sections for each of the options you selected and each of the checks performed will be
   numbered"; cleared, "the report will list all checks … in a flat list without numbering".
5. **Priority and error filters** (printed 31): "If you choose to Run Priority Checks Only, severity 3 and 4
   checks will not be run against the projects selected. If you choose to clear this option, all checks will
   be run … regardless of the priority of the check." And "If you choose to Report Errors Only, the report
   will only list violations … If you choose to clear this option, the report will include information about
   all Business Rule, Foreign Key Constraint, and Unique Key Constraint checks **even where no violations were
   found**."
6. **Project selection** (printed 30): "Select at least one project from the list of available projects and
   click Add to list" — an empty selection is not a run.
7. **Report identity** (printed 31): *Overwrite Existing* on keeps one name; cleared, "P6 Professional will
   append the date and time in reversal notation to the report file name", e.g. 9:30:42 on April 17 2023 →
   `ProjectCheckReport202304017093042.html`, with `ProjectCheckReport.html` as the default.
8. **The report body** (printed 31): "The top of the report provides an overview grid. The grid breaks down
   the report results by check group (Business Rules, Foreign Key, and Unique Key) and the severity
   (Important, Significant, Moderate, and Low). You can view the failed checks for each grouping and severity
   cross-section by clicking on the number in the appropriate cell … You can view the SQL query used to check
   for each report criteria."
9. **Database-configuration gate** (printed 30, Tip): "On Oracle, MS SQL Server, and Cloud Connect, the Enable
   Project Checker option must be enabled during Database Configuration." SQLite is excluded by its own
   wording, so nothing in this build depends on it.

## 2. What the build already has, table by table

The checks must be real SQL over tables the composed app actually creates. Read from the DDL on
`355e91a58`:

| Table | Declaring module | Columns the checks use |
| --- | --- | --- |
| `activity_master` | `activity_master_repository.py` | PK `(tenant_id, project_id, activity_id)`, `activity_type`, `status`, `actual_start`, `actual_finish`, `expected_finish`, `name` |
| `activity_wbs_assignment` | `activity_master_repository.py` | PK `(tenant_id, project_id, activity_id)`, `wbs_id` |
| `wbs_master` | `wbs_master_repository.py` | `(tenant_id, project_id, wbs_id)`, `parent_kind` |
| `relationship_master` | `relationship_master_repository.py` | PK `(tenant_id, project_id, relationship_id)`, `predecessor_id`, `successor_id`, `relationship_type` |
| `resources`, `resource_assignments` | `resources/persistence.py` | `resources.id/code`, `resource_assignments PRIMARY KEY (activity_id, resource_id)` — **declared but not created by the composed app**, which mounts no resource family |
| `p6_resource_assignment` | `p6_resource_assignment_repository.py` | `tenant_id, project_id, project_revision, assignment_id, activity_id, resource_id, role_id, units, actual_units, …` — created by the composed app, written by PRO-002's fixture |
| `p6_resource_master` | `p6_resource_master_repository.py` | the resource rows the assignment table points at; declared here, instantiated by the resource family rather than by Apply Actuals |
| `p6_code_definition`, `p6_code_assignment` | `p6_code_repository.py`, `p6_code_assignment_repository.py` | `code_id`, `value_id`, `owner_type`, `owner_id`, `values_json` |
| `p6_baseline`, `p6_baseline_activity` | `p6_baseline_repository.py`, `p6_baseline_activity_repository.py` | `baseline_id`, `name`, `activity_id`, `wbs_id` |
| `activity_progress_event` | `activity_progress_history.py` | activity-keyed progress rows written by PRO-001 |

What the composed application actually creates was read off the running app, not off this table:
`activity_master, activity_wbs_assignment, p6_activity_period_actual, p6_financial_period,
p6_resource_assignment, project_schedule_settings, schedule_calculation_context,
schedule_input_snapshot, wbs_master, wbs_milestone`. Every check therefore declares
`requires=(...)`, and a check whose table is absent is reported with the status `table_absent` and a
count of zero — it is *not run*, which is not the same claim as *clean*, and `violation_count` returns
0 for it so an unrun statement cannot inflate the overview grid. BR-07, FK-02 and FK-03 were moved onto
`p6_resource_assignment` for this reason: on the legacy `resource_assignments` table they could only
ever report `table_absent` in the deployed composition, which is the difference between a rule that
runs and a rule that is only written down.

Two gaps that change the check set, both verified rather than assumed:

* **No primary-resource marker is stored.** `resource_assignments` has no primary column, and the only
  `primary_resource` occurrences in the tree are the field registry (`p6_field_registry.py:118/:408/:409`)
  and a display cell (`apps/web/src/workspace-activity-details.ts:653` reads `row.other`). Help's second
  business-rule example is therefore not satisfiable by storage in this build. The check is still implemented
  — it is a true statement about the data — but it is declared **severity 4 (Low)** so that "Run Priority
  Checks Only" skips it, which is the documented mechanism for exactly this situation, and the report line
  names the storage gap instead of hiding it. This also gives RES-006 its first machine-readable witness.
* **Duplicate-ID checks are structurally empty** because the primary keys above already forbid the duplicate.
  They are still run and still reported, because clause 5 requires every selected-group check to appear when
  *Report Errors Only* is cleared; a check that returns zero violations is a result, and the SQL is shown.

## 3. Contract `cubi-project-checker.v1`

```
run(tenant, projects[], options) -> report
options = { groups: [business_rule, foreign_key, unique_key] (≥1),
            group_by_options: bool, priority_only: bool, errors_only: bool }
report    = { run_id, digest, generated_at, projects[], options,
              overview: [{group, severity, checks, violations}],   # 3 × 4 grid, clause 8
              sections: [{group, checks: [{check_id, title, severity, sql,
                                           findings: [{subject, detail, activity_id?}],
                                           violation_count, run: bool}]}],
              flat: [check_id…] when group_by_options is false (no numbering, clause 4),
              report_name: "ProjectCheckReport.html" | ProjectCheckReport<YYYYMMDDHHMMSS>.html (clause 7),
              skipped: [{check_id, reason: priority|group}] }
```

Rules the tests pin, each traceable to a clause: an empty `projects[]` is refused (4/6); a group not
selected contributes no sections and its checks appear in `skipped` with `reason=group` (4); `priority_only`
removes severity 3 and 4 from execution *and* from the grid, without renumbering the survivors (5);
`errors_only` removes zero-violation checks from the body but not from the run (5); `group_by_options`
numbers checks within each section and the flat list carries no numbers (4); every check carries the SQL text
that produced its finding count, and re-running the same SQL over the same database returns the same count (8);
the run is stored and readable back by `run_id` in the same session, which is the matrix row's own
acceptance phrase ("read back in the same session").

Two more rules the witnesses forced, both pinned in `tests/test_project_checker.py`: a check whose
status is not `ran` contributes **zero** violations, so `totals.violations` and the overview cells count
data problems only (an unrun statement is a fact about the database, not a finding); and the `digest`
covers the findings, not the wall clock — `run_id`, `digest`, `generated_at` and `report_file_name` are
excluded, because two runs over the same data 31 seconds apart must agree that the data is the same.
The file name still changes between them when *Overwrite Existing* is cleared, which is clause 7's own
rule; `test_the_clock_does_not_change_what_the_findings_are` pins both halves.

## 4. Open decisions, both options costed

Six clauses of Ch.11 and Ch.14 cannot be answered exactly as the reference product does in this build.
None of them is settled here: `OPEN_DECISIONS` in `project_checker_api.py` carries the same six, and the
window renders them at `/catalogue`, so a reader sees the choice where they would look for the control.
A `DOCUMENTED DIVERGENCE` label is a proposal, not a decision, so the matrix row stays **BLOCKED** until
the owner picks a side. Costs are this host's, not estimates in the abstract.

| # | Clause | Option A — implement, and what it costs | Option B — diverge, and what it costs |
| --- | --- | --- | --- |
| 1 | Index 454 saves the report as `ProjectCheckReport.html` in the machine's Documents folder; index 637 names the field *Save Report To*. | Add a *Save Report To* field, write the rendered document there, refuse anything outside an allow-list: ~70 lines across service and router, a path-handling review, 4 tests, and a writable reports directory per tenant on the deployment. | Serve the same document at `runs/<id>/report.html` under the same file name: no file lands in a Documents folder, so a reader used to the reference artifact saves the served page. |
| 2 | Index 453: "if an activity has resources assigned one of them must be assigned as the primary resource". | Add `is_primary` to `resource_assignments`, a toggle in the Resources tab of Activity Details and the write path through the resource family: one schema migration, persistence and API changes, a cell in `workspace-activity-details.ts`, tests across the resource family. PRO-002's arithmetic is unaffected — the marker is not a quantity. | Leave the marker unmodelled and keep BR-07 reporting every assigned activity at severity 4: the Help rule can never be satisfied, so that row is permanent noise rather than a finding a user can clear. |
| 3 | Index 453: unique keys prevent "two activities with the same ID in the same project, or two projects with the same ID". | Relax the primary keys to unique indexes that permit duplicates and let the checker find them: touches every repository that updates `activity_master` or the project registry by primary key, the revision compare-and-set paths and the seeded fixtures — a data-model change outside one unit that would leave stored rows the writers cannot address. | Keep the keys; UK-01 and UK-02 run and honestly report zero: two of Help's five unique-key examples can never fire here, while the three that can (duplicate WBS code, duplicate resource code, two WBS parents) still do. |
| 4 | Ch.14 printed page 49 of 187 (index 570) puts *Enable Project Checker* in the Database Configuration dialog box; index 453 repeats it as a tip. | Model it as an administrative preference and hide the Tools entry when off: a preference row, an Admin dialog cell, a menu visibility rule in the desktop shell — and that persistence belongs to the Administration line, so the row belongs to ADM-004. | Leave the option out while the deployment is SQLite: an operator who wants the tool unavailable has no switch to turn. |
| 5 | Index 453 gates the tool to Admin Superuser / Project Superuser on Oracle, MS SQL and Cloud Connect, and to any user on SQLite. | Gate the run to a superuser role for any non-SQLite backend: blocked on the backend itself — no Oracle or MS SQL deployment exists here, so the branch would ship untested; it needs the Enterprise connector line. | Keep the single SQLite rule, which is the sentence that describes this build: if the product later runs on Oracle or MS SQL, any reader could run the checker, which Help forbids. |
| 6 | Index 454 states "append the date and time in reverse notation" and its own example reads `ProjectCheckReport202304017093042.html` — the example repeats the day (`04` and `17` for April 17), which the stated rule does not. | Reproduce the printed example byte for byte, including the repeated day: one line in `report_file_name` and one assertion in the engine suite. | Follow the stated rule (14 digits, `20261210093042`): the file name differs from Help's example while following the sentence the example illustrates. |

The rest of Ch.11 is not open. The three groups, the option set, the priority and error filters, the
project selection, the overview grid, the numbering, the per-check SQL and the read-back in the same
session are implemented and tested; the Check columns in Ch.14's *Project Checker Dialog Box* (printed
page 116 of 187, corpus index 637) are the control names the window uses verbatim — *Add to list*,
*Remove from list*, *Business Rule Checks*, *Foreign Key Checks*, *Unique Key Checks*, *Group By
Options*, *Overwrite Existing*, *Run Priority Checks Only*, *Report Errors Only*.

## 5. Build order

1. `src/construction_pm/project_checker.py` — check set, severities, SQL, option semantics (no I/O).
2. `project_checker_persistence.py` — stored runs and read-back; SQLite-only, `None` on Postgres, matching
   the other register families.
3. `project_checker_api.py` + `http/project_checker_routes.py` — the run and report endpoints over the
   service, mounted additively at the end of `build_project_lifecycle_wsgi_app` per the boundary note filed
   for line 5 in #2356.
4. Web: `apps/web/src/project-checker-api.ts`, `workspace-project-checker.ts` as a body-appended `<dialog>`
   register under the shared `.cp-modal-register` scope, wired in `main.ts` / `workspace-desktop-shell.ts`.
5. Witnesses: in-process live witness over the composed app (real SQLite stores, printed request/response
   bodies, a seeded orphan and a seeded duplicate-revision case so the report names a real finding), then the
   Preview browser pass on the shipped client.
