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
| `resources`, `resource_assignments` | `resources/persistence.py` | `resources.id/code`, `resource_assignments PRIMARY KEY (activity_id, resource_id)` |
| `p6_code_definition`, `p6_code_assignment` | `p6_code_repository.py`, `p6_code_assignment_repository.py` | `code_id`, `value_id`, `owner_type`, `owner_id`, `values_json` |
| `p6_baseline`, `p6_baseline_activity` | `p6_baseline_repository.py`, `p6_baseline_activity_repository.py` | `baseline_id`, `name`, `activity_id`, `wbs_id` |
| `activity_progress_event` | `activity_progress_history.py` | activity-keyed progress rows written by PRO-001 |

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

## 4. Planned divergences, stated before the code

* Help writes the report to a file in the machine's Documents folder. The web product has no user filesystem,
  so the served report document carries the same name and the same reverse-notation timestamp rule, and the
  bytes the client would write are returned to it. Logged as **DOCUMENTED DIVERGENCE — delivery medium
  only**; the naming rule, the grid, the numbering and the per-check SQL are all kept.
* Clause 2's Admin Superuser / Project Superuser branch is implemented as the non-SQLite path and tested with
  a fake Postgres-flavoured connection, because the shipped deployments of this build are SQLite — every
  register family this line has shipped returns `None` on a Postgres connection, as recorded in
  `docs/workspace/evidence/line3-audit-followup-2026-12-07/apply-actuals-register.md`. Nothing is deleted from
  the branch; it is simply not the path the deployed app takes.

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
