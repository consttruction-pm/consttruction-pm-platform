# Reference-to-CUBI Mapping Matrix

Status: Phase 3 blueprint.
Rule: the left column exists only for traceability. **No Oracle or Primavera name may appear in the CUBI interface, help text, tooltips or URLs.** CUBI labels are canonical and translatable.

## Menus

| Reference | CUBI menu | Notes |
| --- | --- | --- |
| File | Workspace | Project lifecycle and output |
| Edit | Edit | Editing and assignment |
| View | View | Layout and display |
| Project | Project | Project windows |
| Enterprise | Organization | Enterprise dictionaries and structure |
| Tools | Tools | Scheduling, leveling, reporting |
| Admin | Administration | Users/security/preferences |
| Help | Help | Guide, shortcuts, about |

Submenu mappings:

| Reference item | CUBI label |
| --- | --- |
| Enterprise Project Structure | Business Domains |
| OBS | Responsibility Structure |
| WPs & Docs | Documents |
| Assign Baselines / Maintain Baselines | Baselines → Assign / Manage |
| User Preferences | Preferences |
| Admin Preferences | Organization Preferences |
| Tab Groups | Tab Groups (unchanged) |

## Windows

| Reference window | CUBI window key | CUBI title | Status |
| --- | --- | --- | --- |
| Projects | `projects` | Projects | Preview |
| WBS | `wbs` | Work Breakdown | Partial |
| Activities | `activities` | Activities | Partial |
| Resource Assignments | `resource-assignments` | Resource Assignments | Partial |
| Resources | `resources` | Resources | Missing |
| Calendars | `calendars` | Calendars | Partial |
| Reports | `reports` | Reports | Preview |
| Tracking | `tracking` | Tracking | Missing |
| WPs & Docs | `documents` | Documents | Partial |
| Project Expenses | `expenses` | Expenses | Preview |
| Project Thresholds | `thresholds` | Thresholds | Missing |
| Project Issues | `issues` | Issues | Partial |
| Risks | `risks` | Risks | Missing |
| Administration dialogs | `administration` | Administration | Missing |

## Concepts

| Reference concept | CUBI concept | Storage / API today |
| --- | --- | --- |
| EPS | Business Domain tree | Project `sector` intent exists in assistant tooling; API field pending |
| Portfolio | Portfolio | Not implemented |
| Project | Project | `projects` table, `/api/projects`, revision |
| WBS | WBS | `wbs_master`, WBS APIs |
| Activity | Activity | Activity master + typed field registry |
| Relationship | Relationship | `relationships`, FS/SS/FF/SF + lag |
| Resource / Role | Resource / Role | Resource and capacity APIs; role dictionary partial |
| Calendar | Calendar | Project calendar + holidays; global calendars partial |
| Baseline | Baseline | Persistence: `docs/architecture/P6_BASELINE_PERSISTENCE_V1.md`; UI missing |
| Layout | Layout | `/api/projects/{id}/p6/layouts/{scope}/{viewId}` |
| Activity code | Activity code | Code persistence exists (`P6_CODE_SCOPE_PERSISTENCE_V1.md`); UI missing |
| UDF | Custom field | Not implemented |
| Expense | Expense | `P6_EXPENSE_PERSISTENCE_V1.md` |
| Step | Step | `P6_ACTIVITY_STEP_PERSISTENCE_V1.md` |
| Data date | Data date | Schedule options + workspace read |
| Critical path | Critical path | Computed by the core; Gantt display partial |
| Progress line | Progress line | Not implemented |
| Timescale | Timescale | Five scales in Gantt; dialog missing |

## Activity Details tabs

| Reference tab | CUBI tab | Decision |
| --- | --- | --- |
| General | General | Build |
| Status | Status | Build |
| Resources | Resources | Build |
| Predecessors | Predecessors | Build (logic panel data exists) |
| Successors | Successors | Build |
| Codes | Codes | Build after code UI |
| Tasks | — | Retired: EPPM-only |
| Discussion | — | Deferred: not a desktop differentiator; revisit with collaboration model |
| Notebook | Notebook | Build after notebook model |
| Steps | Steps | Build (persistence exists) |
| Feedback | — | Deferred |
| WPs & Docs | Documents | Build |
| Expenses | Expenses | Build |
| Summary | Summary | Build |
| Relationships | Relationships | Build |
| Risks | Risks | Build after risk API |
| UDFs | Custom Fields | Build after UDF model |
| Update History | History | Build after activity audit trail |

## Commands retired from CUBI

| Reference command | Decision |
| --- | --- |
| Check In / Check Out | Retired: no checkout model — superseded 2026-12-11 for the wizard half: Help v26 Ch.13's remote-project exchange is mounted as the File-menu commands `file.check-out` / `file.check-in` (toolbar registrations `project.check-out` / `project.check-in`) over the served `p6-remote-exchange.v1` contract, PR #2398, evidence `docs/workspace/evidence/util-002c-remote-exchange-2026-12-11/`. Status `WIRED_WRITE`, not `VERIFIED` (the deployed witness still needs the owner's production test account). The keyboard-parity rows K011/K012 and the blocked-divergence inventory entries that quote this cell were measured before those menu rows existed and need the keyboard line's re-measurement. |
| Send Project (XER email) | Retired |
| Send to Unifier | Retired |
| Job Services / Job Status | Retired from workspace - superseded 2026-12-20: Help v26 Ch.11 "Choose Tools, Job Services." (engineering pages.txt:23579) is mounted as the Tools menu row `tools.job-services` on Alt-T, J and its toolbar button, over `p6-job-services.v1` (apps/web/src/workspace-job-services.ts, register src/construction_pm/job_services.py), PR #2601. Status PARTIAL, not VERIFIED: the Job Service Server component is absent, so a job is stored and scheduled but never executed, and the keyboard-parity row K092 and the blocked-divergence entry that quote this cell were measured before the menu row existed. |
| Visualizer | Replaced by Activity Network + Trace Logic |
| Approvals > Timesheets | Out of scope |
| Publish Project Web Site | Superseded 2026-12-20 (PUB-001): Tools > Publish > Project Web Site opens the Project Web Site Publisher window over `p6-project-website.v1` (`apps/web/src/workspace-project-website.ts`, `src/construction_pm/project_website.py`) with the Publish rail button `publish.web` running the same command. Status WIRED_WRITE, not VERIFIED: a static HTML site is rendered from the stored WBS, Activities, Resources, Roles, Documents and Issues, listed, retrieved from `/api/projects/<id>/p6/project-websites/<id>/files/index.html` and deleted alone; Help Ch.10 printed pp.1-5 of 5 Graphics/Reports tabs and per-element scheme editing are not built, and the keyboard-parity rows K102/K103 were measured before the menu row existed. |
| Tasks / EPPM-only fields | Retired by edition boundary |

## Naming rules

1. Product name is **CUBI**; "P6", "Primavera", "Oracle", "EPS", "OBS", "WPs & Docs" never appear in the UI.
2. "Business Domain" replaces EPS; "Responsibility Structure" replaces OBS; "Documents" replaces WPs & Docs.
3. Persian labels are authored natively, not transliterated: e.g. Activities = فعالیت‌ها, WBS = ساختار شکست کار, Resources = منابع, Calendars = تقویم‌ها, Reports = گزارش‌ها, Administration = مدیریت سیستم.
4. URLs use CUBI keys (`window=activities`, `dialog=columns`), never reference-product names.
5. Code identifiers may keep historical names (e.g. `p6_layouts` API path) for compatibility, but user-visible text must not.

## Parity status summary (2026-10-30)

| Area | Coverage | Evidence |
| --- | --- | --- |
| Menus | 0% UI (blueprint complete) | Audit: flat module bar only |
| Window tabs | 0% | No tablist in shell |
| Activities table | ~55% (grid, inline edit, WBS grouping, columns panel) | `workspace-view.ts`, `p6-field-chooser.ts` |
| Gantt | ~50% (bars, links, scales; no baseline/progress/critical styles) | `workspace-gantt.ts` |
| Activity Details | ~5% (selected id stub) | `workspace-view.ts:553` |
| Layouts | ~40% (API persistence, undo; no manager) | `p6-api.ts`, `main.ts` |
| Project creation | ~35% (name/description/start/date system) | `main.ts:1085-1290` |
| Resource assignments | ~25% (capacity only) | `p6-capacity-panel.ts` |
| Baselines | 0% UI, persistence exists | `P6_BASELINE_PERSISTENCE_V1.md` |
| Network / Trace Logic | 0% | — |
| Reports | ~5% (empty state) | `workspace-view.ts:567-608` |

Percentages are engineering estimates for planning, not acceptance claims.
