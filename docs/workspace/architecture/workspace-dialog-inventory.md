# CUBI Workspace Dialog Inventory

Status: Phase 3 blueprint.
Rule: a dialog may be built before its backend, but it must state its implementation state and must never show a fabricated success. Fields below are the minimum contract; additional fields may be added only with a data source.

## Project and file

| Dialog | Purpose | Minimum controls | Data / API | Status |
| --- | --- | --- | --- | --- |
| New Project — Step 1 Business Domain | Classify the project | Domain cards: Construction, Oil & Gas, Infrastructure, Industrial, Energy, Other; organisation (optional) | `sector`/`domain` on project create | Missing |
| New Project — Step 2 Identity | Name and ID | Project name (2–120), Project ID (auto from name, editable, unique check), description (≤2000) | `POST /api/projects` | Partial (name/description exist; no ID/domain) |
| New Project — Step 3 Configuration | Planning defaults | Start date (Gregorian/Jalali), finish target, calendar, responsible organisation, date system, default activity duration type, default calendar | Project create + calendars API | Partial (start/date system only) |
| New Project — Step 4 Development | Seed the plan | WBS template or blank, activity template, copy from project, create sample activities | WBS/activity APIs | Missing |
| Open Project | Choose project | Search, domain filter, recent, role badge | `GET /api/projects`, `POST /open` | Implemented as picker, not dialog |
| Import / Export | Interchange | Format, project, mapping preview, conflict policy | Existing interchange API | Implemented (panel) |
| Print Preview / Print / Page Setup | Output | Layout, page, scale, margins, header/footer | Print profile API (not built) | **Partial — Page Setup implemented and witnessed by CB-19 (2026-12-11, testedCodeSha edcd33637, docs/workspace/evidence/line5-print-letters-v26-2026-12-11/summary.md)**: File > Page Setup (Alt+F, U) raises a real dialog carrying Help's paper fields — paper size (A3/A4/A5/Letter/Legal/Tabloid), orientation, four margins in mm over 0–60, OK/Cancel/Default — OK writes `cubi:workspace-page-setup:v1:<user>:<project>` and rewrites the `@page` rule the print pass reads, a reload re-injects that rule without the dialog being opened, Cancel stores nothing, Default restores A4 landscape 10 mm. Absent: scaling, header, footer and the Options tab (measured at control level, not assumed), and any printer surface — File > Print Setup / Print Preview / Print (Alt+F, S / V / P) all dispatch `window.print()` to the browser's own sheet, so printer choice stays the open owner decision recorded on keyboard row ENG-KEY-K005 |
| Project Settings | Edit metadata | Name, description, start, date system, primary calendar, revision | `GET/PATCH /api/projects/{id}` | Implemented (modal) |
| Compare Projects — CMP-01 / Issue #1669 | Guided read-only comparison setup for project/project, revision/revision and project/baseline | Mode; reference A and compared B source/revision/baseline; whole-project or WBS/activity/resource scope; comparison domains; coverage preview; identity-map suggestions and ambiguity resolution; unit/calendar/currency/context warnings; preview and run | Versioned CMP-01 comparison API over immutable snapshots; no comparison API is claimed yet | **Specified / Missing — mandatory implementation tracked by #1669** |

## Layout and data display

| Dialog | Controls | Behaviour | Status |
| --- | --- | --- | --- |
| Columns | Available/selected lists, add/remove, up/down, width, title, alignment, visibility | Apply to active layout; save with layout | Partial (field chooser panel, no modal) |
| Filters | Any/All rows; field; operator; value; add/delete/order; named filters | Apply to table/Gantt; show filter name in layout bar | Partial (free-text filter only) |
| Group and Sort | Group bands (up to 10), sort levels (up to 10), ascending/descending, summary options | WBS default; persist per layout | Partial (one group + one sort) |
| Timescale | Scale (day/week/month/quarter/year), range, date format, fiscal options | Gantt ticks and labels | Partial (five scale buttons) |
| Bars | Bar list, add/delete, style, label, filter, timescale, preview | Gantt bar rendering | Missing |
| Bar Chart Options | Relationship lines, background lines, legend, data date line, progress line | Gantt display | Partial (link toggle only) — stays Partial for its own controls; the chart box Help reaches through View > Chart Box Template (Alt+V, X) is a separate surface and is implemented and witnessed by CB-22 (2026-12-12, testedCodeSha 5c9439c76, docs/workspace/evidence/line5-chart-box-v26-2026-12-12/summary.md): the dialog edits the stored `wbs.chartBoxTemplate` / `wbs.chartBoxSizes` order and per-element Width/Height within Help's limits (40–400 × 10–60), repaints the WBS chart box at the typed sizes, and publishes through the layout route (13 writes, revisions 290–302, all 200) |
| Table Font and Row | Font scale, row height, colours | Table rendering | Missing |
| Bottom Layout Options / Customize Details | Tab list, visible, order | Activity Details tabs | Missing |
| Layout Manager (New/Open/Save As/Delete/Import/Export) | Name, scope (user/project), default flag, duplicate | Persist through layout API | Partial (API + undo, no manager) |
| Collapse To | Group band | Collapse table to band | Missing |
| Find / Replace | Field scope, text, direction, match case | Highlight/next | Partial (the Find toolbar and the Replace dialog are both witnessed in CI - `edit-replace-v26.mjs` on `e6338947e`, run 51322411837, 8/8 - across name, short_name and wbs_id; direction and match case are still not built, and the definitions window's own replace_text step shape is booked as CB-66c) |
| Renumber Activity IDs | Prefix, start, increment, scope (selected/all) | Preview + apply; revision guard | Missing |

## Assignment and activity

| Dialog | Controls | Status |
| --- | --- | --- |
| Assign Resources | Resource list, search, assigned list, units/time, cost, curve | Missing |
| Assign Resources by Role | Role, candidates, units | Missing |
| Assign Roles | Role list, proficiency, assigned | Missing |
| Assign Activity Codes | Code dictionary, values, assigned | Missing |
| Assign Predecessors / Successors | Activity search, relationship type (FS/SS/FF/SF), lag | Partial (logic panel) |
| New/Edit Activity | ID, name, type, duration, calendar, WBS, dates, constraints | Partial (inline form) |
| New/Edit WBS | Code, name, parent, sequence, status | Implemented (forms) |
| New/Edit Relationship | Predecessor, successor, type, lag | Implemented (forms) |
| Dissolve Activity | Confirmation, resulting FS link preview | Missing |
| Activity Details > General/Status/Resources/... | See `workspace-window-inventory.md` | Missing |

## Tools

| Dialog | Controls | Status |
| --- | --- | --- |
| Schedule | Data date, project scope, options (existing schedule-cycle fields: leveling priority, level all, within float) | Implemented (options + run) |
| Level Resources | Leveling options (Help's eight controls), resource list, leveling priority order (thirteen Help rows, eight the engine applies), float limit, last run read back from the leveling log | Implemented (CB-16) - Tools > Level Resources, the rail button and Help's `Shift+F9` chord (ENG-KEY-K133) all open this dialog |
| Apply Actuals | Project list with each project's own current data date and planned start, new data date, period rows, applied receipt | Implemented (PRO-002) - Tools > Apply Actuals runs `workspace-apply-actuals.ts` over `p6-apply-actuals.v1`; the dialog reads the project list from the service rather than inventing dates |
| Update Progress | New Data Date, "Update Progress For" (all highlighted / selected in the layout / all activities), recalculation switch, counted window, preview with per-activity before/after arithmetic, run register | Implemented (PRO-001) - Tools > Update Progress (Alt+T, U) runs `workspace-update-progress.ts` over `p6-update-progress.v1`; every label, count and formula name comes from the server's row/catalogue/plan reads, and Apply is gated by the Admin > Project "Apply Actuals" box (Help p.489) |
| Recalculate Assignment Costs | Scope, confirmation | Missing |
| Store Period Performance | Financial period, project | Missing |
| Global Change | Specification register: fields, operators, statements in order, if/where clauses, preview and run history | Implemented (Line 3 register unit) - Tools > Global Change runs `workspace-global-changes.ts` over the `/p6/global-change-definitions` family; the catalogue read decides which fields and operators the window offers |
| Monitor Thresholds / Issue Navigator | Scope and results | Missing |
| Reports runner | Report, parameters, preview, export | Missing (the runner only) - the surfaces that hold the data are built and were witnessed on `6d7f1d91a` (`docs/workspace/evidence/line5-reports-flyout-v26-2026-12-11/summary.md`): the Reports window over stored definitions (`apps/web/src/workspace-reports.ts`), Report Groups and Batch Reports over the stored outline/registry (`workspace-report-organizations.ts`), and the Report Wizard over `GET /reports/catalogue` (`workspace-report-wizard.ts`); Tools > Reports carries Help's own `P`/`G`/`B` letters and `Alt-T, W` runs the wizard (ENG-KEY-K098-K101). Absent: turning a stored definition into previewed or exported output. |

## Administration

| Dialog | Controls | Status |
| --- | --- | --- |
| Users | User list, roles, project access | Partial (shipped as the `users` tab of the Administration window: General / Contact / Global Access / Project Access / Module Access fields with Add, Delete, Password and the count panel - apps/web/src/workspace-administration.ts renderUsers, src/construction_pm/user_directory.py, tests/test_user_directory_v26.py; PR #2279). Absent: the LDAP domain import (G57530-01 pp.73-74) and OBS responsible-manager assignment (p.59 step 5, p.75 step 4). |
| Security Profiles | Profiles, privileges | Implemented (`security` tab: global and project profiles created, edited and deleted against the 55 + 44 privilege catalogue with the locked Admin/Project Superuser profiles - src/construction_pm/security_profiles.py, tests/test_security_profiles_v26.py, PR #2277). The old “editing a profile is missing” note was superseded by that PR. |
| Admin Preferences | Defaults, help location, numbering | Partial (`preferences` tab stores currency, view currency, unit of measure, date system, decimal places, fiscal-year start, WBS category name and the password-policy flag - src/construction_pm/administration_persistence.py PREFERENCE_DEFAULTS, tests/test_administration_api.py). Absent: the Online Help location, ID-length maxima, global code separator and industry type (Chapter 12 rows). The week start day is not absent: the General tab stores it and every week-shaped read follows it (`tests/test_p6_week_start_day_v26.py`, 2026-12-21 by ADM-004e); the other four keep the verdict their own units recorded and are not restated here. |
| Admin Categories | Category/value dictionaries | Implemented (`dictionaries` tab over ten dictionary codes - baseline type, cost, risk, issue, document type/status, expense, notebook topic, unit of measure, WBS category - apps/web/src/workspace-administration.ts ADMIN_DICTIONARY_CODES, tests/test_admin_categories_v26.py, tests/test_administration_api.py). Missing half: tab ordering and rename propagation. |
| Currencies | Currency, symbol, decimals, base flag | Implemented (currency dictionary with the General and Appearance fields of G57530-01 §6 pp.52-53, one base row, view-currency selection and conversion - src/construction_pm/administration_api.py:462-607, src/construction_pm/administration_application.py:606-852 (currency_conversion at :797), tests/test_admin_currencies_v26.py, PR #2280). |
| Financial Period Calendars | Period calendar, start/end, generate periods | Partial (period register lists, reads and creates periods over `/p6/financial-periods`, gated by `global.add_edit_delete_financial_period_calendars` - src/construction_pm/http/project_lifecycle_routes.py, tests/test_p6_financial_period_api.py). Absent: batch create and delete (G57530-01 pp.56-57). |
| Business Domains / Portfolios | Tree/list, add/edit/delete | Missing |
| Calendars | Calendar list, workweek, shifts, holidays, exceptions | Partial (holidays only) |
| Codes (activity/resource/role/project) | Dictionary tree, values, colours | Missing |
| UDFs | Subject, data type, formula, values | Partial (`udfs` tab over the P6 UDF definition registry and per-record values - `POST/GET /p6/udfs/<registry>`, src/construction_pm/p6_user_defined_fields_repository.py, src/construction_pm/p6_udf_value_api.py). Absent: the formula column of Help's UDF dialog. |
| Cost Accounts / Funding Sources | Dictionary trees | Partial (hierarchical cost-account dictionary over `/p6/cost-accounts` with parent_account_id, plus funding-source list/create/update in the budget API - src/construction_pm/p6_cost_account_api.py, src/construction_pm/budget_api.py:199-250). Absent: cost-account update/delete. |
| Resource Shifts / Curves | Shift windows, curve points | Missing |

## Cross-dialog rules

1. **Revision guard:** every mutation sends `expected_revision`; a `409` keeps the dialog open, shows the fresh revision and offers reload.
2. **Validation:** required fields are marked; inline errors; no submit until valid; server errors are mapped to fields where possible.
3. **Permission:** denied dialogs open in read-only or do not open, with a reason.
4. **Unsaved changes:** closing with changes asks to discard, save or cancel.
5. **No fake affordances:** buttons without a backend are disabled with a visible "Available after <capability>" note.
6. **Keyboard:** Enter submits, Esc cancels, Tab order follows visual order, focus returns to the invoking control.
7. **RTL:** dialog order mirrors, but numeric and ID fields remain LTR.
