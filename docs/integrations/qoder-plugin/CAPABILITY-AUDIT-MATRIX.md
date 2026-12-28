# CUBI capability audit matrix (mission §3)

Development document. It exists so that the mission "complete the CUBI plugin for every real platform
capability" can be judged against the platform rather than against a tool count, and so that the next
unit does not have to re-discover which canonical services already exist. It carries no claim that
anything works in production: the statuses are what §3 of the mission allows, and every row names the
evidence a reader can open.

| Field | Value |
|---|---|
| Audited tree | `feat/assistant-mcp-full-capability-plugin-2026-12-26`, tip `492e58000`, cut from `origin/main` `5f254473c`. Two rows are newer than that base: domain O's durable-run row and the deployed id count below were re-measured on the `schedule.job_status`/`schedule.job_result` family, which lands on `4f8ed77d7`; and gap 5 below was re-measured on 2026-12-28 against the contract-integrity working tree over `dcd7a5888`, because every coordinate that paragraph cited moved when §2.A–§2.D landed. |
| Audit date | 2026-12-27 |
| Scope | the 177 id-shaped §4 items in domains A–N plus the 11 prose items of domain O = **188 items** |
| Instruments | booted stdio connector catalog (**70** ids), booted preview catalog (**78** ids), their union (**105**), the deployed composition read off its single `build_ai_action_tools(` call by keyword (**42** keywords → **102** ids), and a file-level census of `src/construction_pm` for canonical services and their absent call sites |
| Coordinate convention | bare paths are relative to `src/construction_pm/`; `http/`, `application/`, `deployment/`, `delay_analysis/`, `backend_p0/`, `intelligence/`, `scheduling/` and `importing/` are packages there |
| Not re-measured today | the live hosted wire (`cubi-gateway-hosted`). Its last figure, **94** tools, is the one `ASSISTANT_TOOL_REGISTRY.md:439` records and it was taken while the row was connected; the row is disconnected in this session, so this file does not derive any per-id wire diff from it. Reconnecting is the owner's action, not this unit's (§12: do not reset, reauthorize or replace the current Hosted MCP connection without cause). |

## The eight statuses

§3's vocabulary, and how it maps onto `CAPABILITY-STATUS.md`'s five-level model where the two differ:

| Status | Means here |
|---|---|
| VERIFIED | the capability was driven end to end through the surface this mission cares about, with returned ids, read-back and persisted evidence. **No row in this file is VERIFIED** — the first bullet under *Hard limits on reading this file* says why. |
| WIRED_READ | a canonical read is reachable from an assistant/MCP tool id that is registered on at least one shipped composition, with tests. |
| WIRED_WRITE | a canonical write is reachable from a registered id, with revision guard where the service needs one, audit, read-back and tests. |
| GATED_WRITE | the write is connected but a named gate keeps it from being taken as usable end to end. Carried by no counted row here; domain H's introduction says why. |
| PARTIAL | some canonical pieces of the mission item exist and are reachable, others do not exist or are unreachable; the row names which is which. |
| NOT_WIRED | the canonical logic exists, is served (usually by HTTP routes) and is tested on its own, but no assistant/MCP id answers from it. This is the mission's most important column: §2 forbids building a second engine for these, and §3 forbids ignoring them. |
| NOT_IMPLEMENTED | no canonical implementation on the audited tree. The row states what was searched. |
| NOT_AUDITED | named by §4 and not examined by this unit. **Deliberately unused in this file**: after this sweep the only items left unexamined are §4's own sub-clauses inside a PARTIAL row, which the note column names instead. |

## The surfaces, measured

One registry, three compositions, all through `ai_action_tool_registry.build_ai_action_tools` (45
keyword-only parameters, read off `inspect.signature` on 2026-12-27; each composition passes a
different subset, and that subset is the only thing that decides what its catalog holds).

| Surface | Ids | How measured |
|---|---|---|
| stdio connector (`mcp_server_cli.py:452`, 17 keywords) | **70** | `tests/test_mcp_server_lazy_composition.py` boots `mcp_server_cli.main()` and asserts the count with the seven `issue.*` ids listed |
| preview assistant (`preview/runtime.py:2797`, 42 keywords) | **78** | `tests/architecture/test_production_runtime_issue_wiring.py` boots `open_preview_runtime` with `CUBI_AI_ACTIONS_ENABLED` both ways and counts `runtime.ai_action_tools` |
| deployed gateway (`deployment/production_runtime.py:1924`, 42 keywords) | **100** | keyword arithmetic over the one call site, not a boot: the deployed repositories are Postgres-only and no `P6_TEST_POSTGRES_DSN` exists on this host |
| union of the two bootable surfaces | **105** | 70 ∪ 78: 43 ids shared, 27 connector-only (the 26 `form_*` plus `project.comparison`), 35 preview-only (the schedule/activity/calendar/WBS/resource/data-date/plan group plus `progress.read`, `tracking.read`, `workspace.read`, `baseline.*`, `evm.summary`, `global_change.*`, `management.report`, `field.log_event`) |

`report.catalogue` is the one id registered on the connector and the preview whose §4 item
(`report.templates.list`) needs a second read; the reverse also happens, and that is why the matrix maps
items to ids rather than to counts.

### The six ids the deployed runtime cannot register

Each of these is registered on a bootable surface today and structurally unreachable from
`production_runtime.py`. The unblocking path is named because the mission forbids leaving a gap as a
counted absence.

| Id | Registered on | Why the deployment cannot register it | Unblocking path |
|---|---|---|---|
| `project.comparison` | connector (`mcp_server_cli.py:452` passes `project_comparison=comparison_deps`) | the deployed call site passes no `project_comparison` keyword at all (probe over the 42 keywords) | hand `build_comparison_tools` the object the `/comparisons` window already builds; precedent is this line's own `issues=` bag |
| `project.plan.create` | preview only (`preview/runtime.py:2672`, added outside the builder by `build_project_plan_create_tool`) | no deployed or connector composition constructs the tool | construct it in the deployed composition next to the plan service the window routes use |
| `scenario.simulate_impact` | preview only (`ai_action_scenario_tools.py:872`) | the deployed call site passes no `scenario_simulation` keyword — gap 6 of the registry records this as the composition's own omission | pass a `ScenarioSimulation` dependency built over `ScenarioService` (`scenario_api.py:245`), whose Postgres repository already exists (`scenario_repository.py:715`) |
| `scenario.read_reflection` | preview only (`ai_action_scenario_read_tools.py:304`) | the deployed call site passes no `scenario_read` keyword; `build_scenario_read_tools` registers nothing without it | same dependency bag as the row above; `scenario_repository.py:307` (`SQLiteScenarioRepository`) and `scenario_repository.py:715` (`PostgresScenarioRepository`) both answer the read |
| `schedule.compare` | preview (`ai_action_schedule_tools.py:478`) | the keyword is passed at `deployment/production_runtime.py:1981` but its bag is `None`: `compose_comparisons_service` returns `None` at `http/production_composition.py:1072` when the connection is not a `sqlite3.Connection` | give the comparisons service a store that survives the Postgres request proxy — this is a real persistence seam, not a keyword |
| `progress.read` | preview (`ai_action_progress_tools.py:490`) | same shape: `compose_update_progress_service` returns `None` at `http/production_composition.py:692` on the non-SQLite branch, while `tracking.read` survives because it binds `ai_tracking_api` directly | same seam as the row above; `tests/architecture/test_production_runtime_progress_wiring.py` pins that the helper says no rather than half-mounting |

## A — Project management (11 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `project.create` | NOT_WIRED | — | `application/project_lifecycle_api.py:85` (`create_project`), served at `http/project_lifecycle_routes.py:11630`; `tests/test_project_lifecycle_api.py` | creating a project from the assistant would be a new side-effect class on the MCP surface, not a new engine |
| `project.read` | NOT_WIRED | — | `application/project_lifecycle_api.py:134` (`get_project`), GET `/api/projects/<id>`; `tests/test_project_lifecycle_http_routes.py` | the roadmap's `project.read` stays open for this reason: no canonical *analysis* read service exists, while the record read above does |
| `project.list` | NOT_WIRED | — | `application/project_lifecycle_api.py:56` (`list_projects`), GET `http/project_lifecycle_routes.py:2085`; shared refs `application/project_lifecycle_api.py:59` → `/api/shared-projects` | `cubi/project_select` and `cubi/workspace` (transport layer, dispatched at `mcp_server.py:667` and `:900`) list what the caller may select — they answer from the membership register, not from the project record |
| `project.update` | NOT_WIRED | — | `application/project_lifecycle_api.py:147` (`update_project`), PUT `http/project_lifecycle_routes.py:11678` | |
| `project.archive` | NOT_IMPLEMENTED | — | searched `def archive`, `archived`, `ARCHIVE` in `application/project_lifecycle*.py`, `postgres_project_lifecycle.py`, `http/` | the only hit outside tests is `privilege_gates.py:159`, which states `/api/projects-archive` is not a route |
| `project.status` | NOT_WIRED | — | `application/project_lifecycle_api.py:196` (`set_project_status`) and `application/project_lifecycle_api.py:230` (`project_status_history`), served at `http/project_lifecycle_routes.py:11555` and the `*/status-history` legs | two ids, one read and one write, would come from the same service |
| `project.members` | NOT_WIRED | — | `application/project_lifecycle_api.py:268/:273/:296` (list/invite/revoke), GET `http/project_lifecycle_routes.py:12061`; `tests/test_project_membership_v26.py` | invite and revoke are membership writes — a grant class above `project.write` |
| `project.settings` | PARTIAL | `project.data_date.read`, `project.data_date.update` | the read/write pair covers `P6ScheduleSnapshotPublicationAPI.save_settings`; the rest of the settings surface is `p6_general_settings.py:296` and `project_schedule_settings_repository.py`, served GET/PUT at `http/project_lifecycle_routes.py:3750` | a row that is two-thirds unwired is still two-thirds wired; the ids are Table D rows |
| `project.context` | WIRED_READ | transport-layer `cubi/project_context`, `cubi/project_select` | `mcp_project_context.py:210` (`resolve_project_context`), called from the connector at `mcp_server.py:429` | this is the MCP routing surface, not an AI-action capability, so it carries no `CapabilityContract` and no `side_effect` — see `QODER-CONNECTION.md` Table A |
| `project.data_date` | WIRED_WRITE | `project.data_date.read` (`ai_action_data_date_tools.py:52`), `project.data_date.update` (`:132`), gated on `ai_action_tool_registry.py:611/:620` | both over `P6ScheduleSnapshotPublicationAPI`, one object shared with the window | Table D anchors the exact lines; the update is `project.schedule`-permissioned because the service's own minimum is |
| `project.dashboard` | PARTIAL | `workspace.read`, `management.report`, `evm.summary` | canonical roll-ups `summarize.py:239` (`rollup_project`) and `enterprise_dashboard.py:301`, POST `/p6/summarize` `http/project_lifecycle_routes.py:1148`; `enterprise_dashboard_application.py:612` | the enterprise dashboard's `portlets`, `portfolio` and `evm` cells answer 503 (`enterprise_workbench_http.py:866`), and the seeded `CUBI-REF-003` Gantt-bar defect in `CAPABILITY-STATUS.md` sits on this same read |

## B — Form builder (13 items)

Twenty-six `form_*` ids are registered on the connector and on the deployed composition and on neither
of the other two surfaces; all of them answer from the one `FormBuilderAPI`
(`form_builder_api.py`) that the form routes serve, and their contracts are Tables A/A′/B/C of
`ASSISTANT_TOOL_REGISTRY.md`. Line anchors for the family: `ai_action_form_tools.py:529`
(`form_create`) and `:952` (`form_publish`).

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `form.create` | WIRED_WRITE | `form_create` | `ai_action_form_tools.py:529` over `FormBuilderAPI` | one of the connector's six write-shaped ids |
| `form.read` | WIRED_READ | `form_read` | plus `form_get_version`, `form_list_versions`, `form_compare_versions` | |
| `form.list` | WIRED_READ | `form_list`, `form_library_search` | | |
| `form.update` | WIRED_WRITE | `form_update` | | revision-guarded through the proposal lifecycle, not through the connector's (gap 8) |
| `form.delete` | NOT_IMPLEMENTED | — | searched `def delete` and `delete_form` in `form_builder_api.py` — no hit; the lifecycle vocabulary the API does carry is `approve/reject/issue/archive` (`:2186`) | the canonical API has no delete, so no tool can be added honestly over it |
| `form.configure` | PARTIAL | `form_validate`, `form_preview`, `form_workflow`, `form_test_formula` | the definition payload is validated and previewed before publish | configuration is the payload itself; there is no separate configure service to wire |
| `form.fields.create` | PARTIAL | — (carried inside `form_create`/`form_update`) | fields are elements of the form definition the create/update payloads carry | no per-field id exists; §2 forbids inventing one to raise the count |
| `form.fields.update` | PARTIAL | — (same two ids) | as above | |
| `form.validation.configure` | PARTIAL | `form_validate` (tests a definition), `form_submission_validate` (tests a submission) | `form_test_formula` exercises the formula authority (`p6_formula_authority_api.py`) | validation rules travel with the definition; there is no separate rules register to mount |
| `form.publish` | WIRED_WRITE | `form_publish` | `ai_action_form_tools.py:952`; `form_get_version`/`form_list_versions` carry the published history | the registry's gap 3: publish is wired but the connector evidence deliberately stops at `draft`, and the approval step between them belongs to the AI Action proposal lifecycle |
| `form.submissions.read` | WIRED_READ | `form_submission_read`, `form_submission_search` | | |
| `form.submissions.list` | WIRED_READ | `form_submission_list` | | |
| `form.workflow.configure` | WIRED_WRITE | `form_workflow`, `form_approval_status` | plus the generic `approvals`/`workflows` kinds in `enterprise_workbench_http.py:391/475` | one open §10 defect belongs here: `form_submission_write`'s published description names an `expected_revision` guard the tool's own input schema does not carry (`ai_action_form_tools.py:1785-1816` against `:1771-1772`) |

## C — Reports (11 items)

Seven `report.*` ids (`ai_action_report_intelligence_tools.py`, anchors 221/240/271/314/338/362/408)
answer from the same `ReportAPI`/`ReportApplicationService` pair the report window uses, plus
`management.report` and five `form_report_*` reads over the form store.

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `report.create` | NOT_WIRED | — | definitions are created through the report service the window mounts (`report_api.py`), no tool id covers creation | |
| `report.read` | WIRED_READ | `report.read_definition`, `report.read_run` | | |
| `report.list` | WIRED_READ | `report.list_definitions`, `report.list_runs`, `report.catalogue` | | |
| `report.update` | NOT_WIRED | — | the definition write path exists server-side; no id | |
| `report.configure` | NOT_WIRED | — | same | |
| `report.run` | WIRED_WRITE | `report.run` (`:314`) | declares `requires_human_approval=True` | gap 8 is a real caveat on this row: measured on the connector, the run stored through `tools/call` with no CUBI approval step |
| `report.status` | WIRED_READ | `report.list_runs`, `report.read_run` | | |
| `report.results.read` | WIRED_READ | `report.read_run` | | |
| `report.export` | WIRED_READ | `report.export_run` (`:408`) | | |
| `report.schedule` | NOT_WIRED | — | the deployed composition builds a `report_schedule_store` and hands it to the report dependencies (`deployment/production_runtime.py`, the keyword list its `build_ai_action_tools(` call passes); no id reads or writes a schedule | the store exists, the tool does not |
| `report.templates.list` | PARTIAL | `report.catalogue` | the catalogue enumerates definitions, not templates | §4 asks for templates; the nearest canonical concept is a definition, and the row says so rather than renaming it |

## D — WBS, activities, calendars (19 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `wbs.create` | NOT_WIRED | — | `p6_wbs_master_api.py:153` (`create`), served under `/p6/wbs` | the window writes it; the assistant reads only `wbs.tree` |
| `wbs.read` | PARTIAL | `wbs.tree` (`ai_action_read_tools.py:619`) | same service | one read that returns the tree; no node-detail or filter id |
| `wbs.update` | NOT_WIRED | — | `p6_wbs_master_api.py:172` (`update`) | |
| `wbs.tree` | WIRED_READ | `wbs.tree` | | |
| `wbs.validate` | NOT_WIRED | — | validation lives inside `wbs_master_repository.py:58` and is not exposed as its own service call | |
| `schedule.create` | NOT_IMPLEMENTED | — | searched the API inventory for a schedule entity: the platform's schedule *is* the activity master (`p6_activity_master_api.py:130/:148`) plus `p6_schedule_snapshot_publication_api.py` | a tool named `schedule.create` would be a new concept, which §2 forbids |
| `schedule.read` | WIRED_READ | `schedule.critical_path`, `schedule.health_summary`, `activity.read`, `workspace.read`, `schedule.compare` | | five ids read the same schedule through five doors |
| `schedule.update` | PARTIAL | `activity.create/update/delete`, `calendar.working_days.update`, `project.data_date.update` | the schedule settings PUT (`http/project_lifecycle_routes.py:3750`) has no id | |
| `schedule.validate` | WIRED_READ | `compliance.rule_set` (`:332`), `compliance.run_checks` (`:484`) | `project_checker_api.py` over 20 runnable rules; `tests/integration/test_postgres_project_checker_live.py` | §10 defect noted elsewhere in this mission: `run_checks` appends a run record yet is classified `read` → `none` |
| `activity.create` | WIRED_WRITE | `activity.create` | `p6_activity_master_api.py:130` | Table E row, anchored |
| `activity.read` | WIRED_READ | `activity.read` | `ai_action_activity_tools.py:1444` region | |
| `activity.update` | WIRED_WRITE | `activity.update` | | |
| `activity.delete` | WIRED_WRITE | `activity.delete` | | destructive-class in the family's own contract |
| `activity.dependencies` | WIRED_WRITE | `relationship.create` (`:249`), `relationship.update` (`:509`), `relationship.delete` (`:656`) | `p6_relationship_api.py:65/:74/:126`, plus `p6_relationship_lag_api.py` | |
| `activity.assign` | PARTIAL | `resource.assignment.create` (`ai_action_resource_tools.py:254`) | `p6_resource_write_api.py:118` (assignment), `:132/:143/:230` (allocation, spreads) | create only: assignment update and removal have no canonical delete path — `def delete_assignment\|remove_assignment` has zero hits repo-wide, only `delete_future_bucket:299` |
| `calendar.read` | WIRED_READ | `calendar.read` (`ai_action_calendar_working_days_tools.py:123`) | `p6_calendar_api.py`, `p6_calendar_read_api.py` | |
| `calendar.update` | PARTIAL | `calendar.working_days.update` (`:237`) | exceptions and work-hours are served (`p6_calendar_api.py:419/:424/:517/:548`, routes under `.../exceptions` and `.../work-hours`) with no id | working days wired, exceptions/work-hours not |
| `milestone.create` | NOT_WIRED | — | `p6_wbs_master_api.py:327` (`replace_milestones`), PUT `/p6/wbs/<id>/milestones` | bulk replace only; there is no per-milestone entity to create |
| `milestone.update` | NOT_WIRED | — | same method | |

## E — Time impact and progress control (10 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `cpm.calculate` | WIRED_WRITE | `schedule.calculate` (`ai_action_schedule_tools.py:805`) | `scheduling/forward_pass.py:30`, `scheduling/time_forward_pass.py:128`, `scheduling/schedule.py:138/:528`; the durable register is `scheduling_job_api.py:127` | composed on the deployed runtime alone through `SchedulingJobApiHolder`; the preview answers `AI_ACTION_SCHEDULE_CALCULATE_NOT_MOUNTED` because no job API reaches its builder |
| `schedule.health.analyze` | WIRED_READ | `schedule.health_summary` (`ai_action_read_tools.py:1150`) | `schedule_completeness.py:159`, `scheduling/schedule_checks.py:94` | |
| `schedule.impact.simulate` | WIRED_WRITE | `scenario.simulate_impact` (`ai_action_scenario_tools.py:872`) | `scenario_api.py:245` over `scenario_repository.py:307/:715` | preview-only — the second row of the six-id asymmetry table above |
| `critical_path.read` | WIRED_READ | `schedule.critical_path` (`ai_action_read_tools.py:383`) | | |
| `progress.update` | NOT_WIRED | — | the whole write path exists and is route-served: `update_progress_api.py:181` (`UpdateProgressService`, `plan:362`, `run:422`) via `http/update_progress_routes.py`, and `apply_actuals_api.py:133` via `http/apply_actuals_routes.py` | the strongest gap in this file: the assistant can read progress (`progress.read`) and cannot write it, while the dialog that writes it is served by the same process |
| `baseline.create` | WIRED_WRITE | `baseline.capture` (`ai_action_baseline_tools.py:187`) | `p6_baseline_capture.py`, `p6_baseline_api.py:63` | |
| `baseline.read` | WIRED_READ | `baseline.variance` (`ai_action_read_tools.py:502`) | `p6_baseline_api.py:63/:82`, `p6_baseline_activity_api.py`, `p6_baseline_assignment_api.py` | |
| `baseline.compare` | PARTIAL | `project.comparison` (`ai_action_comparison_tools.py:209`), `schedule.compare` (`ai_action_schedule_tools.py:478`) | `comparisons_api.py:130`, `project_comparison.py`, `scenario_diff.py` | both comparison ids are surface-limited: the first is connector-only, the second preview-only (store gate) |
| `delay.analyze` | NOT_WIRED | — | `delay_analysis/time_impact.py:34` (`TimeImpactAssessment`), `:77` (`TimeImpactAnalysisExecutor`) | orphan verified rather than assumed: `delay_analysis\|TimeImpact` has exactly one hit across `src/` and `tests/` — its own file. No route, no importer, no test, so mounting a tool on it needs the seam first |
| `schedule.forecast` | NOT_IMPLEMENTED | — | searched `def forecast`, `class .*Forecast` and a `*forecast*` module in `src/construction_pm`: zero hits | `CAPABILITY-STATUS.md` records the same absence on its Project analysis row |

## F — Resources, cost, budget, EVM (15 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `resource.create` | NOT_WIRED | — | `p6_resource_master_api.py:180` (`create`) under `/p6/resources`; `tests/test_p6_resource_master_api.py` | |
| `resource.read` | NOT_WIRED | — | `p6_resource_master_api.py:308` (`get`), `:338` (`list`); `p6_resource_read_api.py`, `p6_resource_rate_read_api.py` | the three wired resource reads answer capacity/availability/leveling, not the master record |
| `resource.update` | NOT_WIRED | — | `p6_resource_master_api.py:214` (`update`), `:251` (`delete`) | the delete half has no §4 item either; both belong to the same mount |
| `resource.availability` | WIRED_READ | `resource.check_availability` (`ai_action_read_tools.py:1458`) | `p6_resource_capacity_read_api.py` | the canonical map grants this read at `project.write`, which is why it appears in Table D's permission column and not in the read bundle |
| `resource.assign` | WIRED_WRITE | `resource.assignment.create` (`ai_action_resource_tools.py:254`) | `p6_resource_write_api.py:118` | see `activity.assign` for the missing update/removal half |
| `resource.allocation` | NOT_WIRED | — | `p6_resource_write_api.py:132/:143/:230`, `/p6/resource-assignments`, `/p6/resource-spreads`; `p6_resource_spread_api.py` | |
| `resource.analysis` | PARTIAL | `resource.leveling` (`ai_action_read_tools.py:824`) | `leveling_log_api.py`, `http/leveling_log_routes.py`, `intelligence/` | one leveling verdict read; the analysis the §4 item implies (utilisation across projects) has no service |
| `cost.record` | PARTIAL | `expense.create`, `expense.update`, `expense.delete` (`ai_action_expense_tools.py:736` region) | the expense writes answer `p6_expense_api.py`; cost-account posting is `cost_api.py:65/:109` with no id | |
| `cost.read` | WIRED_READ | `cost.read` (`ai_action_cost_tools.py:407`) | one `CostAPI` object shared with the risk tools' overrun figures | the only id of this family the connector registers |
| `budget.read` | NOT_WIRED | — | `budget_api.py:39` (`list_lines`) with `tests/test_budget_http_routes.py` | full service, full routes, zero ids |
| `budget.update` | NOT_WIRED | — | `budget_api.py:345` (`put_spending`), `:178` (`transition_change`) | `transition_change` is an approval-shaped write, which needs the owner's gate decision first |
| `evm.read` | WIRED_READ | `evm.summary` (`ai_action_read_tools.py:238`) | `p6_earned_value_read_model_api.py:40`, `p6_earned_value_period_series_api.py`, `/p6/earned-value` | |
| `evm.calculate` | NOT_WIRED | — | the calculation itself is `scheduling/earned_value.py:189` | the read model is wired, the trigger to recompute is not |
| `cashflow.read` | NOT_WIRED | — | `p6_cash_flow_api.py:54` (`read`), `/p6/cash-flow`, `tests/test_p6_cash_flow_http.py` | |
| `cost.forecast` | NOT_IMPLEMENTED | — | searched `forecast` classes/functions and `*forecast*` modules: zero hits | |

## G — Risk and scenarios (16 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `risk.create` | WIRED_WRITE | `risk.create` | `risk_api.py:21/:97/:119/:143` | connector + preview booted figures carry both writes; destructive-class member of the family is `risk.delete` |
| `risk.read` | WIRED_READ | `risk.register_read` (`:906`) | | |
| `risk.list` | WIRED_READ | `risk.register_read` | | |
| `risk.update` | WIRED_WRITE | `risk.update` | | |
| `risk.assess` | PARTIAL | `risk.identify` (`:1527`) | scoring helper `risk_persistence.py:52` (`risk_exposure_level`) | qualitative identification is wired; quantitative assessment (probability × impact distributions) has no service — `CAPABILITY-STATUS.md` says the same on its Risk register row |
| `risk.response.create` | NOT_WIRED | — (carried as fields) | response fields live on the risk row: `risk_persistence.py:99-103` (`response_strategy/owner/due_date`) via `risk.update` | no separate response entity exists, so a dedicated id would invent one |
| `risk.response.update` | NOT_WIRED | — (same fields) | | |
| `risk.matrix` | NOT_IMPLEMENTED | — | searched `matrix` classes/functions in the risk modules: only `administration_api.py:360` (`permission_matrix`), which is unrelated | |
| `risk.report` | NOT_IMPLEMENTED | — | no risk-report service; the nearest generic surface is `report_api.py` and `management.report` | |
| `project.analysis` | PARTIAL | `workspace.read`, `baseline.variance`, `evm.summary`, `schedule.health_summary` | the v2 control-room read | `CAPABILITY-STATUS.md` keeps this row at WIRED_READ for the canonical read only, with the `CUBI-REF-003` inverted-early-date defect (`INVALID_GANTT_DATA`) recorded against it |
| `scenario.create` | NOT_WIRED | — | `scenario_api.py:302` (`create_reflection`) → POST `/scenario/reflections`; `:521` (`copy_baselines`) → `/copy-baselines`; `http/scenario_routes.py:217/:242` | Scenario Studio is served and migrated; the assistant's door to it is the missing piece, which is what `CAPABILITY-STATUS.md` now records as NOT_WIRED |
| `scenario.read` | WIRED_READ | `scenario.read_reflection` (`ai_action_scenario_read_tools.py:304`) | `scenario_api.py:482` (`get_reflection`), `:499` (`list_for_source`) | preview-only (six-id table) |
| `scenario.update` | NOT_IMPLEMENTED | — | `ScenarioService` exposes `create_reflection/get_reflection/list_for_source/copy_baselines/source_links/require_reflection` — no update | |
| `scenario.run` | NOT_IMPLEMENTED | — | same method inventory: no run method | running a scenario is what `schedule.calculate` does against the live project, not what the scenario service does |
| `scenario.compare` | NOT_WIRED | — | `scenario_diff.py`, `scenario_merge.py`, routes `/merge`, `/merge/preview`, `/merge/history` (`http/scenario_routes.py:260-288`) | |
| `scenario.sensitivity` | NOT_IMPLEMENTED | — | searched `sensitivity` repo-wide: no implementation | |

## H — Change, issues, decisions, approvals (15 items)

The project-issue family §4 names three of its seven ids. All seven are registered on all three
compositions — the builder takes one `issues=` bag at `mcp_server_cli.py`, `preview/runtime.py:2970`
and `deployment/production_runtime.py:1996`, and the seven declarations are
`ai_action_issue_tools.py:653/:731/:818/:933/:1073/:1206/:1329`. `issue.delete` would read GATED_WRITE
if §4 named it as an item: the write is connected, and the gate is §6's — no destructive execution has
been authorised against a live project, and the hosted wire has not carried the family since a
redeploy. It is the family's destructive half rather than a §4 item, so it is stated here instead of
counted below, which is why the rollup carries no GATED_WRITE column.

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `change.create` | WIRED_WRITE | `change.draft_request` (`ai_action_change_tools.py:170`) | `change_claim_api.py`, `global_change_definition_api.py` | |
| `change.read` | WIRED_READ | `change.history.read` (`ai_action_global_change_tools.py:272`), `global_change.preview` (`:112`) | `global_change_api.py` | |
| `change.update` | NOT_WIRED | — | the definition service carries no separate update seam exposed to the assistant | |
| `change.assess` | NOT_WIRED | — | `change_claim_api.py` impact assessment paths | |
| `change.approve` | NOT_WIRED | — | `document_api.py:232` and `budget_api.py:178` are the two canonical approve/transition methods; no approve id exists over them | |
| `issue.create` | WIRED_WRITE | `issue.create` (`ai_action_issue_tools.py:933`) | `p6_issue_api.py:171` (`P6IssueAPI`, CRUD 225-389) | one of the seven ids of this slice; `issue.list` (`ai_action_issue_tools.py:653`), `issue.read` (`:731`), `issue.history` (`:818`), `issue.comment` (`:1206`) are the further ids §4 did not name |
| `issue.read` | WIRED_READ | `issue.read` (`:731`) | | |
| `issue.update` | WIRED_WRITE | `issue.update` (`:1073`) | the status-transition table is the API's | |
| `decision.create` | WIRED_WRITE | `decision.record` (`ai_action_decision_tools.py:453`) | the workbench decision register: `enterprise_workbench_http.py:570` (`record_decision`) | the *portfolio* decision plane is unwired and uncomposed: nothing constructs a `PortfolioDecisionAPI` (`portfolio_decision_api.py:47/:53`), and `portfolio_decisions` has no migration step — recorded as a parked owner question, not as a finished row |
| `decision.read` | WIRED_READ | `decision.read` (`:323`) | `:659` decisions read | |
| `decision.update` | NOT_WIRED | — | the register appends; no update method | |
| `decision.approve` | NOT_WIRED | — | generic `approvals`/`workflows` kinds at `enterprise_workbench_http.py:391/:475`, `:667` (`publish_workflow`) | |
| `approval.request` | NOT_IMPLEMENTED | — | searched for an approval-request service: the platform's approvals are workbench rows of kind `approvals`, never a request entity with its own API | |
| `approval.status` | PARTIAL | `form_approval_status` | form plane only | the enterprise plane has no status id |
| `approval.history` | PARTIAL | `audit.read` (`ai_action_audit_tools.py:278`), `change.history.read` | `central_audit.py`, GET `/api/audit` (`http/project_lifecycle_routes.py:1998`) | history exists as audit and change history; an approval-specific history service does not |

## I — Documents and records (13 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `document.create` | NOT_WIRED | — | `document_api.py:31` (`create`) | three `document.*` reads are wired (`search/read/version`); none of the writes is |
| `document.read` | WIRED_READ | `document.read` (`ai_action_document_tools.py:487`) | content route `/api/projects/<id>/documents/.../content` | |
| `document.list` | NOT_WIRED | — | `document_api.py:69` (`list`) | |
| `document.update` | NOT_WIRED | — | `document_api.py:124` (`update`) | |
| `document.version` | WIRED_READ | `document.version` | `document_persistence.py` version rows | |
| `document.attach` | NOT_WIRED | — | `document_api.py:148` (`upload_content`) | |
| `document.download` | NOT_WIRED | — | `document_api.py:189` (`download_content`) | a download through an MCP answer would carry bytes; §8's response-size rule is why this needs its own design |
| `record.create` | NOT_WIRED | — | `enterprise_workbench_http.py:342/:355` generic kind writes | |
| `record.read` | NOT_WIRED | — | `:391` kind read | |
| `record.update` | NOT_WIRED | — | `:475` | |
| `record.search` | NOT_WIRED | — | `search=` parameter on the same list path (`:884`) | |
| `correspondence.create` | NOT_IMPLEMENTED | — | searched `correspondence` and `RFI`: the only hit is a document-type token in `document_persistence.py:29` | no entity, no table, no service |
| `correspondence.read` | NOT_IMPLEMENTED | — | same | |

## J — Engineering quantities and estimates (10 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `quantity.takeoff` | NOT_IMPLEMENTED | — | searched `takeoff` repo-wide: zero code hits | |
| `quantity.read` | NOT_IMPLEMENTED | — | searched `class .*Quantity`: `intelligence/units.py` and `scheduling/time_duration.py` are unit parsing, not quantities | |
| `estimate.create` | NOT_WIRED | — | top-down estimation is served at `/api/projects/<id>/p6/top-down-estimation`: POST `/function-points`, POST `/plan`, PUT/DELETE `/weights` (`http/top_down_estimation_routes.py:12/:13/:10/:11`); `tests/test_top_down_estimation_routes.py` | a whole calculation surface with no assistant door |
| `estimate.read` | NOT_WIRED | — | GET the same namespace plus `/catalogue` and `/weights` (`:7/:8/:9`) | |
| `estimate.update` | NOT_WIRED | — | PUT `/weights` | |
| `estimate.compare` | NOT_WIRED | — | estimation has no comparison seam; the platform's comparison objects are schedule-shaped (`comparisons_api.py:130`) | |
| `design.review` | NOT_IMPLEMENTED | — | searched `design_review`, `DesignReview`: zero hits | |
| `design.analysis` | NOT_IMPLEMENTED | — | same search | |
| `feasibility.analyze` | NOT_IMPLEMENTED | — | `feasibility` appears only as a leveling verdict word in `http/leveling_log_routes.py:49` | |
| `engineering.calculation` | PARTIAL | `form_test_formula` (form plane) | `p6_formula_engine.py:38`, `p6_formula_definition_api.py`, `p6_formula_authority_api.py` | the formula authority is canonical and reachable through one form-scoped test id; no general calculation id exists, and §2 forbids a second engine |

## K — Procurement, bids, contracts, vendors (12 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `procurement.create` | NOT_WIRED | — | `procurement.py`, `backend_p0/procurement_references.py` (`ProcurementResource:20`, `ProcurementCommitment:1358` in `backend_p0/models.py`) | migration step 62 brought the Postgres register (registry gap 6), so the deployment can answer; the assistant cannot |
| `procurement.read` | NOT_WIRED | — | same modules | |
| `procurement.update` | NOT_WIRED | — | same | |
| `procurement.evaluate` | PARTIAL | `procurement.bid_compare` (`ai_action_bid_tools.py:681`) | `bid_comparison.py`, `bid_comparison_policy.py` | |
| `bid.create` | NOT_WIRED | — | `procurement.py` bid rows | the family's three wired ids are all reads (`bid_read:795`, `bid_compare:681`, `bid_policy_read:887`) |
| `bid.read` | WIRED_READ | `procurement.bid_read` | | |
| `bid.compare` | WIRED_READ | `procurement.bid_compare`, `procurement.bid_policy_read` | | |
| `contract.create` | NOT_IMPLEMENTED | — | searched `class .*Contract`: `ai_gateway.py` (permission contracts) and `p6_resource_capacity_contract.py` (a capacity shape) are unrelated; the platform keeps contracts as generic workbench rows of kind `contracts` (`enterprise_workbench_http.py:69-71/:135-137`) | |
| `contract.read` | NOT_WIRED | — | the generic kind read at `:391` | |
| `contract.update` | NOT_WIRED | — | `:475` | |
| `vendor.read` | NOT_WIRED | — | generic kind `vendors` (`:69-71/:135-137`), read at `:391` | no vendor entity, so no vendor service — a `vendor.*` family would be a new concept |
| `vendor.update` | NOT_WIRED | — | `:475` | |

## L — Quality, inspections, field events (11 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `inspection.create` | NOT_WIRED | — | model + store only: `backend_p0/models.py:556`, `backend_p0/persistence.py:688`, served by `backend_p0/api.py:21/:62` | no project route, no test family of its own, no id |
| `inspection.read` | NOT_WIRED | — | `backend_p0/api.py:21` | |
| `inspection.update` | NOT_WIRED | — | `backend_p0/api.py:62` | |
| `quality.record` | NOT_WIRED | — | `backend_p0/models.py:624` | |
| `quality.issue` | NOT_IMPLEMENTED | — | no quality-issue entity; the nearest canonical object is the project issue register (`p6_issue_api.py:171`) | §4 should be satisfied by the seven `issue.*` ids rather than by a second issue engine |
| `field.event.create` | WIRED_WRITE | `field.log_event` (`ai_action_field_tools.py:163`) | `field_operations_api.py:71/:102`, `field_assurance_application.py:71/:88/:104` | |
| `field.event.read` | NOT_WIRED | — | the same services' read halves, plus `p6_field_registry_api.py` | write wired, read not — the inverse of most of this file |
| `field.event.update` | NOT_IMPLEMENTED | — | field events are an append-only log; searched for an update seam in `field_operations_api.py` | |
| `nonconformance.create` | NOT_IMPLEMENTED | — | searched `NonConformance\|nonconformance`: only form template fields (`form_builder_templates.py:601/:611`) | |
| `nonconformance.update` | NOT_IMPLEMENTED | — | same | |
| `corrective.action.create` | NOT_IMPLEMENTED | — | searched `Corrective`: zero hits | |

## M — Team, tasks, competence (9 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `team.read` | WIRED_READ | `team.collaboration_roster` (`ai_action_team_tools.py:892`), `team.task_read` (`:623`), `team.briefing_prepare` (`:776`) | `project_collaboration.py:630` | |
| `team.update` | NOT_WIRED | — | `enterprise_organization_access.py:101/:131/:158`; generic `teams` kind rows | |
| `task.create` | NOT_WIRED | — | `enterprise_task_application.py:88` (`create_task`) → `/api/enterprise/tasks` (`enterprise_task_http.py:26`) | the assistant reads tasks and cannot write them |
| `task.read` | WIRED_READ | `team.task_read` | `enterprise_task.py` | |
| `task.update` | NOT_WIRED | — | `enterprise_task_application.py:142` (`update_task`) | |
| `task.assign` | NOT_WIRED | — | assignee fields on the same object (`enterprise_task.py:70-71`) | |
| `training.read` | NOT_IMPLEMENTED | — | searched `class .*Training`: zero hits | the platform's nearest concept is the coaching surface, which is a different thing and is already wired |
| `training.create` | NOT_IMPLEMENTED | — | same search | |
| `competency.read` | NOT_IMPLEMENTED | — | searched `Competency`: zero hits | |

## N — Organization, tenancy, governance (12 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| `organization.read` | NOT_WIRED | — | `enterprise_organization_access.py:93`, `enterprise_identity.py:48`, generic workbench kinds | |
| `organization.settings.read` | NOT_WIRED | — | the same workbench read path | |
| `organization.settings.update` | NOT_WIRED | — | the same workbench write path | |
| `tenant.context` | WIRED_READ | transport layer (`mcp_server.py`, `ai_gateway.py`) | `_scope_available` at `ai_gateway.py:651-660` needs a principal whose scope carries the tenant; grants resolve it (`mcp_authentication.py:200`) | every discovery and call is tenant-scoped already; §8's isolation rule is enforced here rather than by a tool |
| `membership.read` | NOT_WIRED | — | `application/project_lifecycle_api.py:268`, `administration_api.py` membership surface, `project_collaboration.py:442-459` | `team.collaboration_roster` is the nearest wired read and it is not the same rows |
| `roles.read` | NOT_WIRED | — | `p6_role_api.py:55` (`P6RoleAPI`) | the *enterprise* roles register was deliberately removed (`enterprise_workbench_http.py:82-88`), so this row is about the P6 role master only |
| `permissions.read` | NOT_WIRED | — | `administration_api.py:360` (`permission_matrix`), `privilege_gates.py`, `application/authorization.py:190-207` | the map that decides every grant in `ASSISTANT_TOOL_REGISTRY.md` Table D is itself unwired |
| `grants.read` | NOT_WIRED | — | `http/oauth_routes.py:462` (`_grants`), GET `/api/oauth/grants` | a read of the caller's own grants is the least-privilege answer §6 asks for; no id carries it |
| `audit.read` | WIRED_READ | `audit.read` (`ai_action_audit_tools.py:278`) | `central_audit.py`, GET `/api/audit` (`http/project_lifecycle_routes.py:1998`) | filters ride the same id, which is why §4's `audit.search` is not a second row below |
| `audit.search` | WIRED_READ | `audit.read` | | §4 lists it as its own capability; the canonical answer is the same id with filter parameters, and adding a second id for the same call is what §5 forbids |
| `workflow.read` | PARTIAL | `form_workflow`, `form_approval_status` | `form_builder_api.py:1531`; generic `workflows` kind | the form plane is wired, the enterprise plane is a kind row with no id |
| `workflow.status` | NOT_WIRED | — | the generic kind read; `:667` (`publish_workflow`) | |

## O — Cross-cutting surfaces (11 items)

| Mission item | Status | Assistant ids | Canonical implementation, or the absent call site | Note |
|---|---|---|---|---|
| جست‌وجو و فیلتر (search and filtering) | PARTIAL | `document.search`, `knowledge.search`, `form_library_search`, `form_submission_search`, `report.catalogue` | `document_search.py:72`, `knowledge/search.py:763`, `intelligence/rules.py:337` | search is per-domain; there is no cross-entity search service, so a global search id would need one first |
| داشبوردها (dashboards) | PARTIAL | `workspace.read`, `management.report`, `evm.summary` | `enterprise_dashboard_application.py:612`, `enterprise_dashboard.py:301` | three of the enterprise dashboard cells answer 503 (`enterprise_workbench_http.py:866`) |
| اعلان‌ها (notifications) | NOT_IMPLEMENTED | — | searched `class .*Notification`: zero hits; the only notify path is `p6_issue_api.py:440`, and notifications exist as a generic workbench kind | |
| Help و Knowledge | WIRED_READ | `knowledge.read` (`ai_action_knowledge_tools.py:455`), `knowledge.search` (`:377`), `knowledge.ask` (`:569`) | `knowledge/api.py:122` | six archived corpora in `docs/reference/help/`, and the language engine answers in thirteen languages over them |
| Import / Export | NOT_WIRED | — | `/p6/interchange/<fmt>/import\|export` (`http/project_lifecycle_routes.py:2723/:2751`), `p6_xer_codec.py`, `p6_xlsx_codec.py`, `project_xlsx_export.py`, `importing/` (Excel/P6 XER/P6 XML/MS Project fidelity engines) | the largest unwired surface in this file. `CAPABILITY-STATUS.md` carries the workbook round trip at WIRED_WRITE for the *routes*, with the round-trip witness and its 334-of-336 exact field counts; nothing reaches an assistant id |
| وضعیت عملیات طولانی (long-running job status) | WIRED_READ | `schedule.job_status` (`ai_action_schedule_tools.py:1218`), `schedule.job_result` (`:1364`) | `scheduling_job_api.py:127/:263/:267/:282` through `SchedulingJobApiHolder`, served at `http/project_lifecycle_routes.py:13872/:13876`; worker legs `/api/v1/schedule/worker/status\|tick` | the pair rides `schedule.calculate`'s own gate (`ai_action_tool_registry.py:822`) rather than a new keyword, so an assistant that can queue a run can ask what became of it and one that cannot gets neither id. Mounted on the deployed composition alone; `tests/test_ai_action_schedule_job_read_tools.py` and `tests/architecture/test_production_runtime_scheduling_job_wiring.py` drive it against the same register the operator's `GET` answers from. The worker lease and tick legs stay unwired on purpose — an assistant that leases a job would be a second worker, and the reads refuse `worker_token` by name |
| تاریخچه تغییرات (change history) | WIRED_READ | `audit.read`, `change.history.read`, `issue.history`, `document.version` | `central_audit.py` | |
| پیوست‌ها (attachments) | NOT_WIRED | — | `document_api.py:148` (upload) and the content routes `http/project_lifecycle_routes.py:5548/:5571/:5653` | same size-class objection as `document.download` |
| جست‌وجوی موجودیت‌ها (entity search) | NOT_IMPLEMENTED | — | no global entity-search service exists; the per-domain reads above are the only search paths | |
| دریافت Context پروژه (project context) | WIRED_READ | transport layer `cubi/project_context` | `mcp_project_context.py:210`, `mcp_server.py:429` | pinned by `tests/architecture/test_production_runtime_route_wiring.py` that the hosted composition mounts with no config, so the product path always reads membership |
| مدیریت خطا و وضعیت سرویس (error handling and service health) | PARTIAL | (standardised error envelope on every id) | `api_errors.py`, `http/operational.py:116` (`/api/health/live`, `/api/health/ready`) | tool refusals are machine-readable codes — the issue family passes `ISSUE_*` through untouched — but no id reports health, and the report API's empty-message bug (registry gap 9) is an open defect on the envelope itself |

## Rollup

Derived by the command at the end of this file rather than counted by hand.

<!-- ROLLUP-BEGIN -->
| Domain | Items | WIRED_READ | WIRED_WRITE | PARTIAL | NOT_WIRED | NOT_IMPLEMENTED |
|---|---|---|---|---|---|---|---|
| A — پروژه‌مدیری | 11 | 1 | 1 | 2 | 6 | 1 |
| B — فرم‌ساز | 13 | 4 | 4 | 4 | — | 1 |
| C — گزارش‌ها | 11 | 5 | 1 | 1 | 4 | — |
| D — WBS و فعالیت‌ها | 19 | 5 | 4 | 4 | 5 | 1 |
| E — کنترل زمان | 10 | 3 | 3 | 1 | 2 | 1 |
| F — منابع و هزینه | 15 | 3 | 1 | 2 | 8 | 1 |
| G — ریسک و سناریو | 16 | 3 | 2 | 2 | 4 | 5 |
| H — تغییر، مسئله، تصمیم | 15 | 3 | 4 | 2 | 5 | 1 |
| I — اسناد و سوابق | 13 | 2 | — | — | 9 | 2 |
| J — مهندسی و تعداد | 10 | — | — | 1 | 4 | 5 |
| K — تأمین و پیمان | 12 | 2 | — | 1 | 8 | 1 |
| L — کیفیت و صحنه | 11 | — | 1 | — | 5 | 5 |
| M — تیم و وظایف | 9 | 2 | — | — | 4 | 3 |
| N — سازمان و حاکمیت | 12 | 3 | — | 1 | 8 | — |
| O — سطوح مشترک | 11 | 4 | — | 3 | 2 | 2 |
| **All domains** | **188** | **40** | **21** | **24** | **74** | **29** |

188 of 188 §4 items carry a verdict; 40 WIRED_READ, 21 WIRED_WRITE, 24 PARTIAL, 74 NOT_WIRED, 29 NOT_IMPLEMENTED.
<!-- ROLLUP-END -->

## Gap register — what closes each class of absence

Grouped by the shape of the work, because §2's rule ("do not build a parallel API, engine or data
source for a capability") decides the method, not the domain.

1. **Door-only mounts** (the canonical service exists and the operator's own routes already construct
   it; what is missing is the assistant's way in): `project.create/read/list/update/status/members`, `budget.read/update`,
   `cashflow.read`, `evm.calculate`, `resource.create/read/update`, `resource.allocation`,
   `wbs.create/update`, `milestone.create/update`, `task.create/update/assign`, `roles.read`,
   `permissions.read`, `grants.read`, `organization.*`, `membership.read`, `workflow.status`,
   `estimate.*`, `field.event.read`, `procurement.*`, `record.*`, `team.update`,
   `contract.read/update`, `vendor.read/update`, `scenario.create/compare`, `document.*` writes,
   `report.create/update/configure/schedule`, `change.update/assess/approve`, `decision.update/approve`.
   Each needs the dependency bag plus the tool module. The shape this line has already used for the
   issue family is the precedent: build the service beside the routes that serve it, wrap it in one
   dependency bag, and pass that bag as one keyword on the builder call — no second engine anywhere.
2. **Store or seam work before any mount** (a tool would half-answer on the deployed backend):
   `schedule.compare`, `progress.read`, `progress.update`. `compose_comparisons_service` and
   `compose_update_progress_service` answer `None` off a `sqlite3.Connection` test
   (`http/production_composition.py:1072`, `:692`); the progress write path has the same shape through
   `update_progress_api.py`. The unblocking work is a Postgres-safe repository for those registers, not
   an MCP change.
3. **Surface asymmetry with no code missing** (six ids, table above): owner decision about which
   composition carries which family, which the registry's gap 6 explicitly declines to make.
4. **New canonical implementations, which this mission must not invent**: `project.archive`,
   `schedule.create` (as an entity), `schedule.forecast`, `cost.forecast`, `risk.matrix`, `risk.report`,
   `scenario.update/run/sensitivity`, `approval.request`, `correspondence.*`, `quantity.*`,
   `design.*`, `feasibility.analyze`, `nonconformance.*`, `corrective.action.*`, `training.*`,
   `competency.*`, `contract.create`, notifications, cross-entity search, `delay.analyze` (logic exists
   as an orphan and needs its seam first). §3's rule "report gaps honestly" is what these rows are for.
5. **Contract truth rather than capability** (§10 items on already-registered ids — closed on this head
   except where this paragraph says otherwise, and re-measured rather than remembered). The register used
   to publish one literal `idempotent=True` for every contract. It no longer does:
   `qoder_capability_registration.py:358` derives the promise as `idempotent=side_effect == "none"`, so
   the 68 reads claim replay safety and the 37 write-class ids (32 writes, 5 destructive) explicitly do
   not. What is genuinely still open is the key behind that promise: `global_change.execute` remains the
   only tool that takes an `idempotency_key` from the caller
   (`ai_action_global_change_tools.py:199`), so `qoder_capability_registration.py:444` still answers an
   absent key with `proposal_id=idempotency_key or str(uuid4())` — a fresh proposal id per attempt for
   the other 36 writes, which §2.A's tier census in `ASSISTANT_TOOL_REGISTRY.md` measures per id (14
   replayed from the store, 14 deduped inside their own application service, 9 with no guard) instead of
   asserting. The placeholder `output_schema={"type":"object","additionalProperties":True}` is gone
   because `:339` resolves `tool.output_schema or output_schema_for(capability_id)` against a catalog
   that types all 105 ids from runtime measurement, and the §2.C census found no handler under `src/`
   that declares an `output_schema` of its own, so the precedence never overrides a measurement —
   `tests/architecture/test_ai_action_output_schemas.py` replays the recorded shapes both ways. The three
   ids that declared a read while their modules appended were reclassified, not defended:
   `coaching.progress_record` (`ai_action_coaching_tools.py:858` now says `action="create"` for the row
   named at `:845`) and `compliance.run_checks` (`ai_action_compliance_tools.py:484`, whose durable call
   is `:436`) became writes that need the human approval, and `knowledge.ask`
   (`ai_action_knowledge_tools.py:569`) stays a read because what the gap path at `:556` appends is the
   assistant's own memory and audit journal, never a project row. `cubi_project_select`'s description —
   "remembered for this credential only, never for the account" (`mcp_server.py:513`) — now matches the
   store rather than contradicting it: the durable row is keyed on `(tenant_id, user_id, grant_id)`
   (`:354`) and a login that carries no grant stores nothing at all (`:352`). `form_submission_write` used
   to call `expected_revision` optional (`ai_action_form_tools.py:1816`) while its own validator refused a
   save without it (`:1771`); the schema now states the conditional the validator enforces (`:1801-1809`),
   and `tests/test_ai_action_form_tools.py::test_the_advertised_conditional_is_the_validators_rule_and_no_more`
   plus `::test_submission_write_refuses_what_its_conditional_schema_promises` pin the two against each
   other — the first planted-control run, with the guard commented out, turned the second leg red on a
   leaked `REVISION_CONFLICT` rather than the promised code. `form_workflow` was already honest (`:1880`
   marks the key required). And no write on any surface executes without a server-side approval record
   bound to the exact operation, arguments, user and project: `tests/test_hosted_write_approval.py` drives
   missing, expired, reused and mismatched approvals against the real gate, which is the part of §6 this
   file is allowed to call closed. What it is not allowed to call closed is gap 2: none of this is
   `LIVE_VERIFIED` evidence, because no row here was clicked inside a deployed runtime at an exact commit.

## Hard limits on reading this file

- No row here is VERIFIED, and none can be made so by editing a status cell: gap 2 of
  `ASSISTANT_TOOL_REGISTRY.md` requires browser evidence on a named deployed runtime at an exact commit,
  which this host cannot produce without an owner-side account and a redeploy.
- A registered id is not a clicked-through capability. Registry gap 7 says this of Table D and it says
  it of every WIRED_* row above.
- A WIRED_* row is not a *speakable* capability either, and the durable-run row of domain O is the
  proof: `schedule.job_status` and `schedule.job_result` carry no lexicon row, so nothing a user types
  resolves to them today — a run question lists them among its candidates, and the bare id does not
  even do that (`tests/test_intelligence_language_engine.py` pins both outcomes and says why the
  lexicon change is its own unit). The row is WIRED_READ because the answer is reachable and tested on
  the deployed composition, not because the sentence reaches it.
- The counts in the surface table describe a branch that has not merged. PR #2862 is open; nothing here
  was deployed and no project data was touched.
- Where this file disagrees with `ASSISTANT_TOOL_REGISTRY.md`, the registry's anchored tables win on
  permissions, verbs and line anchors; this file is the only place that states the NOT_WIRED /
  NOT_IMPLEMENTED verdicts, because the registry tables list ids and cannot describe their absence.

## Re-deriving this file

One instrument, run from the root of the audited tree. It reads the tables rather than a sidecar list,
so the document is the data.

```bash
# Structure: every row carries one of the eight statuses, every domain carries the number of
# items section 4 names for it (11/13/11/19/10/15/16/15/13/10/12/11/9/12/11 = 188), and the
# rollup block below equals the tables.
PYTHONPATH=src py -3 -X utf8 tools/assistant_audit_matrix.py

# Ids: boot the stdio connector's composition and a preview runtime, then require that every
# backticked id the "Assistant ids" column cites is in one of those two catalogs. The three
# transport-layer names (cubi/project_context, cubi/project_select, cubi/workspace) are exempt
# because they are JSON-RPC methods, not capabilities, and the matrix says so on each row that
# uses one. The three ids of the durable-run family (schedule.calculate, schedule.job_status,
# schedule.job_result) are exempt on a different basis — the deployed composition is the only one
# that passes their shared builder keyword, and the leg re-proves that from the three call sites and
# from a greppable tool_name declaration rather than trusting this file.
PYTHONPATH=src CUBI_AI_ACTIONS_ENABLED=1 py -3 -X utf8 tools/assistant_audit_matrix.py --ids

# Coordinates: resolve every module.py:NN in the file and refuse a missing file, an ambiguous one,
# an off-the-end line, or a blank one — and resolve each bare ":NNN" continuation against the file
# named before it on the same line, so a citation cannot silently inherit the wrong module.
PYTHONPATH=src py -3 -X utf8 tools/assistant_audit_matrix.py --cites
```

A cell that must contain a pipe — a grep pattern, a route alternation — writes it as `\|`. The
renderer needs that, and so does the parse: an unescaped pipe splits the row into six cells, and a
six-cell row is not a row at all, which is how a matrix loses five items while still printing 183.

`--write` regenerates the rollup block between the two HTML comments; the default run refuses a
mismatch instead of silently agreeing, and refuses to write at all over a structure that does not
parse.

Non-vacuity, measured on 2026-12-27. The instrument was imported with its `DOC` repointed at copies
of this file written outside the repository, so the coordinates still resolved against the real tree
and nothing under `D:/CUBI` was written. Nine planted faults, nine caught:

| Planted fault | Leg | What it printed |
|---|---|---|
| `project.create` re-stated as `DONE` | structure | `status 'DONE' is not one of the eight, on row` followed by that item |
| the `milestone.update` row deleted | structure | `domain D carries 18 rows, §4 names 19` and `187 rows parsed, §4 names 188` |
| the all-domains item count changed from 188 to 187 | rollup | `the embedded rollup block does not match the tables (run with --write)` |
| `decision.read` → `decision.teleport` in one ids cell | ids | `ids cited by the matrix that neither booted surface registers: ['decision.teleport']`, with `84 ids cited, 83 found` |
| the `issue.create` citation's line number pushed past the end of that module | cites | `ai_action_issue_tools.py` — the file has 1415 lines |
| the data-date read-tool citation moved onto an empty line | cites | `ai_action_data_date_tools.py` — blank line |
| the attachment row's three content routes rewritten as bare continuations under the file named just before them | cites | `after document_api.py` — the file has 505 lines |
| one escaped pipe in domain L un-escaped | structure | `domain L carries 10 rows, §4 names 11` |
| a preview copy given the `schedule_calculate=` keyword | ids exemption | one line per exempted id, each ending `schedule_calculate= is now passed off deployed too, so the id boots` — the control demands all three, so a family that stops riding the one keyword cannot keep the exemption by inheriting it from a sibling |

The last control is the one that matters for the deployed-only exemption: the row does not stay
exempted because this file says so. Mount that family anywhere else and the instrument stops
accepting the exemption, which is the same pressure that made the six-id table above necessary.

These descriptions are written the way they are for a reason. The first draft of this table spelled
the planted faults out in the document's own coordinate form — a module name with a bad line number —
and the --cites leg failed the audit file on its own evidence section, three rows deep, before any
matrix row was reached. The instrument does not distinguish a citation from a sentence about a
citation, so an example of a broken coordinate has to be described rather than shown.

Against the shipped file, on the same day: the default run prints `ok — 188 rows, rollup matches`;
`--ids` prints `connector 70 preview 78 union 105; 84 ids cited, 84 found, ['schedule.calculate',
'schedule.job_result', 'schedule.job_status'] exempt as deployed-only`; `--cites` prints
`resolved 278 coordinates, 76 of them bare continuations, across 101 files`.

