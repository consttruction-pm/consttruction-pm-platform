# CUBI Identity — stage-2 API map and data contract

**Document ID:** CUBI-IDENTITY-DATABIND-001
**Status:** Measurement complete, implementation in progress (stage 2 of the visual-identity line)
**Date:** 2026-12-23
**Basis:** main at `0aa8d2feb0456b326cc70d23668dde0b5cfeb299` (the tree #2772 landed)
**Scope:** Enterprise Portfolio, Scenario Studio, Reports, CUBI AI Assistant. Workbench keeps its connection. Engineering Workspace is out of scope.

## 1. How this map was measured

Every line below is an answer that the real composed application gave, not a reading of source. The
`served-preview` composition was booted in-process (`construction_pm.preview.runtime.open_preview_runtime`
with a fresh temporary SQLite plus `PreviewApplication(require_web_build=False)`) and driven through its own
WSGI callable, persona by persona (`preview/storage.py` demo users: planner, viewer, enterprise, admin,
newcomer, free). No port was opened and no proxy was involved; the HTTP layer under test is the same
`/api/*` delegate the browser witness walks. Probe sources: `D:/Temp/s2_probe{,2,3,4,5}.py` with their output
files — scratch, deliberately not committed.

The point of doing it this way: the identity screens must be written against keys the server actually emits.
Four of the guesses taken from route tables turned out wrong (`/api/projects/{p}/baselines`, `/wbs`,
`/activities`, `/resources` are all `404 ROUTE_NOT_FOUND` — the real family is `/api/projects/{p}/p6/…`), and
one (`p6/summarize`) is not an aggregate read at all.

The Enterprise binding was re-measured the same way once the screen was live, because the served screen
showed indices as "—" while every unit gate stayed green. Three more readings were wrong in the first pass:
activity and expense rows are wrapped envelopes rather than flat rows, the earned-value snapshot is served
under `earned_value` rather than at the top level, and the period-series request refuses any field the
snapshot request does not carry. §2 now states those three as measured, and `identity-source.test.mjs`
carries fixtures in exactly these shapes so a regression to a flat read fails the unit gate too.

The Scenario binding was measured the same way before it was written (`D:/Temp/s2_seed_reflection.py`,
`s2_scenario_answers.py`, `s2_scenario_json.py`, `s2_menu_gate.py`, output kept on scratch). Two things came
out of that run which the route tables do not say: on a **source** project the menu's `merge_reflection.source`
is an empty object while `scenario/reflections` and `scenario/copy-baselines` each answer a populated `source`
(name, revision, status), so a resolver that reads the menu first loses the project's own name; and the two
writes behave very differently — the dry-run merge `POST` is a pure refusal that changes nothing, while the
reflection `POST` really adds a project to the register. §4 items 9 and 10 carry the consequences.

## 2. Real reads, measured

| area | endpoint | contract_version | measured answer |
|---|---|---|---|
| session | `GET /api/session` | — | 200 `{user_id, tenant_id, roles[], expires_at}` |
| register | `GET /api/projects` | — | 200 `{projects[5]}`; row keys incl. `project_id, name, revision, settings_revision, status, start_date, date_system, business_domain, obs_responsible_manager, checkout_state, default_cost_account_id` |
| portfolio | `GET /api/session/portfolio` | `cubi-portfolio-selection.v1` | 200 `{portfolios[4]{key,label,project_count,source,project_ids[]}, current, persisted, current_project_count, total_project_count}`; groups are `all` (source `session-project-register`) and `industrial / infrastructure / oil_gas` (source `project.business_domain`) |
| enterprise records | `GET /api/enterprise/{portfolios,decisions,risks,dashboards,eps}` | `cubi-enterprise-<kind>.v1` | 200 with `items[]` **empty** in the seeded tenant |
| enterprise tasks | `GET /api/enterprise/tasks` | `cubi-enterprise-task-list.v1` | 200, `tasks[]` empty |
| WBS + milestones | `GET /api/projects/{p}/p6/wbs` | `p6-wbs-master-api.v1` | 200 `wbs_nodes[]`; node = `{contract_version,kind,scope,wbs{wbs_id,parent_kind,parent_wbs_id,code,name,sequence_number,record_revision,status,percent_complete_technique,percent_complete},milestones[]}`; 145 nodes on CUBI-REF-003, **0 milestones anywhere**; the root node (`parent_kind: "project"`) exists on all five projects and answers **`percent_complete: null`, `percent_complete_technique: "activities"`** — no seeded project answers a root completion percent |
| activities | `GET /api/projects/{p}/p6/activities` | `p6-activity-master-api.v1` | 200 `activities[]`; each row is an **envelope** `{activity,contract_version,kind,scope}` and the fields sit on `activity{activity_id,name,activity_type,status,status_code,duration_value,duration_unit,duration_type,percent_complete,percent_complete_type,wbs_id,cost_account_id,primary_resource_id,actual_start,actual_finish,expected_finish,planned_finish,remaining_duration,remaining_start,resume_date,suspend_date,original_duration,leveling_priority,short_name,record_revision}`; 180 on the reference projects, 14 / 6 on the two preview projects; **`?limit=` is ignored** (3 still returns 180) |
| expenses | `GET /api/projects/{p}/p6/expenses` | `p6-expense-api.v1` | 200 `{contract_version,expenses[]}`; rows are envelopes `{expense,contract_version,kind,scope}` with `expense{expense_id,name,category,vendor,expense_date,currency,planned_cost,actual_cost,remaining_cost,at_completion_cost,auto_compute_actuals,activity_id,wbs_id,note,record_revision}`; served **unfiltered** (233 rows on CUBI-REF-003, **0 rows** on both preview projects) and every seeded currency is **USD** — this is the read the identity register uses for the project's currency, because guessing an activity id first returns nothing and the earned-value read then refuses |
| relationships | `GET /api/projects/{p}/p6/relationships` | `p6-relationship-api.v1` | 200 `relationships[]{relationship{predecessor_id,successor_id,relationship_type,lag_value,lag_unit,record_revision}}` |
| baselines | `GET /api/projects/{p}/p6/baselines` | `p6-baseline-api.v1` | 200 `baselines[]{baseline{baseline_id,name,baseline_type,source_revision,created_at,notes}}` — 1 PRIMARY on CUBI-REF-001/002/003, **none** on preview-rps-01 / preview-nse-02 |
| EVM snapshot | `POST /api/projects/{p}/p6/earned-value` | `p6-earned-value-read-model.v1` | request `{contract_version,baseline_id,etc_method,data_date,currency}` → 200 envelope `{scope,baseline_id,data_date,currency,kind,contract_version,calculation_mode,pv_method,activities[],cost_adjustments[],wbs_rollups[],earned_value{}}`. **The canonical snapshot is served under `earned_value`, not at the top level and not under `canonical_snapshot`**: `planned_value, earned_value, actual_cost, cost_variance, schedule_variance, cost_performance_index, schedule_performance_index, etc_method, budget_at_completion, estimate_to_complete, estimate_at_completion, variance_at_completion, performance_factor` — every value a decimal string or null (`0.9752152639584407139915188924` on CUBI-REF-003). `wbs_rollups[]` = `{wbs_id,activity_count,planned_value,earned_value,actual_cost,budget_at_completion,currency}` with no parent link and no percent |
| EVM series | `POST /api/projects/{p}/p6/earned-value/periods` | `p6-earned-value-period-series.v1` | request = the snapshot request's own fields with `contract_version` swapped, **and nothing else**: an extra key is `400 EVM_REQUEST_UNKNOWN_FIELD` (`retryable: false`). 200 `{scope,baseline_id,data_date,currency,kind,contract_version,periods[22],totals,limitations[],period_earned_value_available,unassigned_period_actuals[]}`; period row = `{period_id,name,start_date,end_date,status,planned_value,period_planned_value,period_actual_cost,cumulative_actual_cost,actual_activity_count,pv_method}` where `planned_value` and `cumulative_actual_cost` are the cumulative series the S-curve plots; `limitations` = `EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT`, `PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES`, `PLANNED_VALUE_IS_TIME_PHASED_AT_PERIOD_END`; `period_earned_value_available: false` |
| cash flow | `GET /api/projects/{p}/cost/cash-flow?from_date&to_date&currency` | `p6-cash-flow-read-model.v1` | 200 `{query, periods[], rows[], planned_total, actual_total, expense_count, unattributed_planned, …}` — real zeros/empties on the seed window |
| financial periods | `GET /api/projects/{p}/p6/financial-periods` | `p6-financial-period-api.v1` | 200 `financial_periods[22]` |
| reports | `GET /api/projects/{p}/reports/catalogue`, `GET …/reports`, `…/reports/groups` | `p6-report-api.v1` | 200; `catalogue` = 3 subjects with typed `fields[{key,label,data_type}]`, `export_formats[3]`, `export_locales[2]`, `schedule_cadences[3]`; **`reports[]` and `groups[]` are empty** |
| scenario | `GET /api/scenario/source-links?projects=` | `cubi-scenario-source-links.v1` | 200 `{requested, unlinked[], orphaned[], links{}}` |
| scenario | `GET /api/projects/{p}/scenario/reflections` | `scenario-service.v1` | 200 `{source{tenant_id,project_id,name,revision,settings_revision,status}, reflections[]}` — list empty |
| scenario | `GET /api/projects/{p}/scenario/menu-state` | `cubi-scenario-menu-state.v1` | 200 `{what_if_status, has_source_link, source_project_id, link_status, create_reflection{visible,enabled,reason_code}, merge_reflection{visible,enabled,hidden_reason,blockers,source}, divergences[4]{code,clause,note}}` |
| scenario | `GET /api/projects/{unknown}/scenario/*` | — | **403 `PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`**, and the body carries **no `retryable` field** — this is the permission-denied state the screen must show without a retry control. The `viewer` persona reads `menu-state`, `copy-baselines` and `source-links` with 200, so its refusal appears only on the write |
| scenario | `GET /api/projects/{p}/scenario/copy-baselines` | `cubi-scenario-copy-baselines.v1` | 200 `{source{tenant_id,project_id,name,revision,settings_revision,status}, baselines[]{baseline_id,name,baseline_type,project_name,is_project_baseline,source_revision,created_at}, max_copy: 50}` — one PRIMARY baseline on the reference projects |
| scenario | `GET /api/projects/{p}/scenario`, `…/merge/history` | — | 404 `SCENARIO_NOT_A_REFLECTION` (correct: the probe project is a source, not a reflection) |
| scenario | `POST /api/projects/{p}/scenario/merge/preview` | — | 404 `SCENARIO_NOT_A_REFLECTION` for **both** planner and admin on a source project, and the register is byte-identical afterwards — a refusal that provably mutates nothing, which is why it is the only write the browser witness is allowed to click |
| scenario | `POST /api/projects/{p}/scenario/reflections` | `scenario-service.v1` | planner → **400** `{code, message, message_key, detail: "authorization denied for permission=project.admin"}`; admin → **201** `{kind, contract_version, source, reflection, scenario, copy}` **and a new register project** (`CUBI-REF-001` → `CUBI-REF-001-R1`) — a real mutation, so it is exercised by unit tests and the in-process probe only, never on a shared witness database |
| workbench | `GET /api/projects/{p}/workbench/context` | `cubi-ai-workbench.v1` | 200 `{environment, data_date, actor{roles,user_id}, permissions{can_read,can_propose}, project{…}, studios[5]{id,intent,service,status,can_open,can_execute,blocked_reason,help_status,help_topic,help_url}}` |
| workbench | `POST /api/projects/{p}/workbench/command` | `cubi-ai-workbench.v1` | 200 (needs `correlation_id`) — envelope with `facts[], questions[], intent, reason, can_open, can_execute` |
| assistant | `POST /api/projects/{p}/ai/assistant/turn` | `ai-assistant-turn.v1` | **503 `AI_ASSISTANT_NOT_CONFIGURED`, `retryable: true`, `available_actions: ["retry"]`** by default; with `CUBI_AI_ENABLED=true` in the composed runtime: **200** `{kind:"answer", message, proposal{proposal_id,tool_name,action,status,requires_human_approval,evidence_refs,project_revision_id,resource_domain,payload,result{…provenance,help_contract,omitted_surfaces,refusal}}}` |
| assistant | `GET /api/projects/{p}/ai/actions/proposals` | `ai-action-runtime.v1` | 404 `ROUTE_NOT_FOUND` without the AI runtime; 200 with it |

## 3. Gates, measured rather than assumed

* No session → `401 SESSION_REQUIRED` on `/api/*`; the `/identity` document gate answers `302 /login?next=…`
  (unchanged from stage 1).
* `viewer` may read the register, portfolio selection, p6 reads and reports; writes are refused by the server.
* `GET /api/audit` for `planner` → `403 AUTHORIZATION_DENIED` (platform-owner only) — a genuine
  permission-denied state, not an empty list.
* Enterprise collections answer from `ENGINEERING_READ_ROLES`/write/admin sets; a session without the tier
  gets `403 ENTERPRISE_ACCESS_DENIED`, and `/api/admin/*` on this runtime is `503
  GLOBAL_ADMINISTRATION_NOT_MOUNTED`.
* EVM preconditions are typed: `EVM_BASELINE_ID_REQUIRED`, `EVM_CURRENCY_REQUIRED`,
  `EARNED_VALUE_ETC_METHOD_UNSUPPORTED` (valid `etc_method`: `REMAINING_COST`, `PF_ONE`, `PF_CPI`,
  `PF_CPI_SPI`, `USER_PF`), `EVM_ACTUAL_CURRENCY_MISMATCH:<activity_id>` — the seeded actuals are **USD**
  (`preview/fixtures.py:400,409`), so a EUR request is a real 409, which the screens must show as a conflict
  and never hide behind a number.
* Reports write path requires `expected_revision` on PATCH/DELETE and an `Idempotency-Key` on POST, like the
  rest of the platform.
* Assistant turn requires `expected_revision` matching the server's project revision → `409
  AI_ASSISTANT_STALE_REVISION`.
* The scenario create gate is a server answer, not a UI rule: the same menu route returns
  `create_reflection{visible: true, enabled: false, reason_code: "MENU_CREATE_DENIED_PRIVILEGE"}` for the
  planner persona and `{visible: true, enabled: true, reason_code: ""}` for the project-admin persona, while
  `merge_reflection` is `visible: false, hidden_reason: "MENU_MERGE_HIDDEN_NOT_REFLECTION"` for both on a
  source project. The screen therefore paints the control closed with the server's code and issues no request
  for it.
* Writes carry a real CSRF contract: `identity_session.py:50-51` defines cookie `cubi_csrf` plus header
  `X-CSRF-Token`, and `csrf_cookie_header()` deliberately omits `HttpOnly` so the browser resolver can read
  the cookie and echo it. `source.js` sends that header on both scenario POSTs.

## 4. Gaps registered instead of faked

1. `GET /api/enterprise/{portfolios→portfolio, evm, portlets}` — hard `503 ENGINEERING_SOURCE_NOT_CONNECTED`
   (`enterprise_workbench_http.py:866-868`). There is no server-side portfolio aggregate today; the identity
   Enterprise view computes its aggregate from `/api/session/portfolio` plus per-project p6 reads and states
   which contribution is missing.
2. **Scenario has no production mount.** `ScenarioHttpMiddleware` is composed only in
   `preview/runtime.py:3481`; `production_runtime.py` never references it. Binding Scenario to these real
   routes works on the served runtime and is *not* deployable until someone mounts it — that is a production
   composition change, i.e. a shared file with Engineering effect, so per the directive it is reported here
   and not performed.
3. `POST /api/projects/{p}/ai/assistant/turn` needs `CUBI_AI_ENABLED` to compose an orchestrator
   (`preview/runtime.py:2404`); without it the honest state is retryable-503, and that is what the screen
   shows.
4. No milestone rows exist in the seed (`p6/wbs` → `milestones: []`), and no risk, decision, task or report
   definitions either. Empty is therefore the true answer for those sections, and it is rendered as an
   empty state, never as sample rows.
5. There is no thread/history API for the assistant. The three prototype thread items in the identity AI
   screen are authored copy, so they are removed from the real-data view rather than re-labelled.
6. `p6/layouts` and `p6/fields` are not mounted (404); the Reports screen does not offer layout switching.
7. Project `name` is a single string from the API, not `{en, fa}`. Real names are shown verbatim in both
   locales; only UI labels are translated. Nothing invents a Persian project name.
8. **No read answers a project-level completion percent on the seeded runtime.** The root WBS node answers
   `percent_complete: null` with `percent_complete_technique: "activities"`, `p6/activities` answers a
   per-activity `percent_complete` but no rollup, and `wbs_rollups[]` on the earned-value answer carries
   money only. Deriving a root percent from 180 activity rows would be a second progress engine next to the
   one Engineering owns, so the register's COMPLETE column stays blank and its footnote says why.
9. **No seeded preview project is a scenario reflection, and none carries a source link.** All five register
   rows answer `what_if_status: false`, `has_source_link: false`, `source_project_id: ""` and an empty
   `merge_reflection`. The browser witness therefore sees the *gated* half of the screen — closed controls,
   an empty reflection list, a hidden merge — and cannot witness an enabled dry-run that returns a real
   merge plan. That half is proven by `identity-source.test.mjs` against the measured 409
   `SCENARIO_NOTHING_TO_MERGE` shape plus the in-process admin probe above, and
   it stays an open acceptance item for a runtime that has a reflection to open.
10. **Creating a reflection is not a witnessable action on a shared runtime**, because the answer is a new
    register project. The stage-2 browser leg clicks only the non-mutating dry-run refusal; a create leg needs
    its own disposable database, which is a decision about witness infrastructure rather than about this
    screen.

## 5. The data contract the screens bind to

`apps/web/identity/assets/js/screens-other.js:12` is the whole seam: the environments import
`{ project, portfolio, scenario, reports, wbs, activities }` from the labelled sample module and
`{ portfolioView, portfolioSectionsFor }` from the resolver. `data.js` keeps those exports untouched as the
labelled sample set, and `identity/assets/js/source.js` owns the choice for a load:

* `portfolioView()` returns **one** source for the whole load — either the sample module or a live model —
  never a merge of the two. A bound environment that has not answered yet returns a *pending* shape with no
  rows, no KPIs and no series, so an in-flight or refused read cannot show authored demo rows for a moment.
* The mode is stated **per environment**, not per document, because stage 2 lands one environment at a time:
  `BOUND_ENVIRONMENTS` in `source.js` and `IDENTITY_LIVE_ENVIRONMENTS` in
  `apps/web/src/identity-environments.ts` are the same list, and `environmentDataMode(env)` answers from it.
  Scenario, Reports and the assistant therefore keep `identity-sample-set` while Enterprise answers
  `live-cubi`; the Workbench card badge follows the same list. As of the Scenario leg the list is
  `["enterprise", "scenario"]`, and the served witness asserts that an *unbound* environment (Reports) still
  states the sample set in the same build and session.
* Each bound screen gets four real states per section from that model — `groups`, `kpi`, `table`, `curve`,
  `heatmap`, `risks`, `attention` — as `loading`, `ready`, `empty`, or `blocked` with the
  literal server `code` (`EVM_CURRENCY_REQUIRED`, `EVM_ACTUAL_CURRENCY_MISMATCH:*`,
  `ENTERPRISE_RISKS_NOT_CONFIGURED`, `PORTFOLIO_SELECTION_UNAVAILABLE`, `NETWORK_UNREACHABLE`, …) plus a
  retry only where the server says `retryable`.
* `source.js` writes the outcome onto the context object `bridge.js` already owns
  (`window.__CUBI_IDENTITY__`: `dataMode`, `environmentDataMode`, `dataDate`, `dataCode`, `dataRetryable`) and
  publishes a `cubi-identity:data` event, so the printed status line can never lag behind the screen; a
  refusal is printed as `Live read blocked: <server code>`. The tests that used to pin the sample wording now
  pin the correct label for the mode, which is a rewrite, not a loosening.
* Selected project continues to come from `?project=` and the product storage keys; the register read decides
  which projects are read, and `projectReadGate()` refuses a per-project read for a project the register
  reported `absent`. Opening another register row exits to `/app?view=live&project=<id>` — the address the
  workspace reads at bootstrap — and never writes a product storage key.
* Field mapping is explicit in the module (`mapRegisterRow`, `snapshotNumbers`, `periodPoint`), so a UI change
  cannot silently read a field the server never sent. Both required earned-value inputs are read, not assumed:
  the Data Date from `workbench/context`, the currency from the project's own `p6/expenses` rows.
* The S-curve plots only the two cumulative fields the series answers — `planned_value` and
  `cumulative_actual_cost` — normalised by the combined `budget_at_completion`, which keeps it inside the
  server's own stated limitations (`PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES` in particular). It never draws a
  period earned-value line, because that read answers `period_earned_value_available: false`.

The scenario screen binds to `SCENARIO_SECTION_KEYS = [link, create, reflections, baselines, divergences,
compare, merge]`, one `data-scn-section="<key>"` card per key, which is the address the browser witness uses
instead of matching on translated headings:

* `loadScenario()` reads the session, the menu state, the detail reflection, the reflection list, the copy
  baselines and the source-links in parallel, and only asks for `merge/history` when the detail read
  succeeded — a refused detail has no history to list, and inventing a second read would be a fake control.
  A refused session or menu state blocks the whole environment, because without the menu there is no honest
  way to say whether create or merge is offered.
* The project identity printed on the card (name, revision, status) comes from the first read that actually
  answers a `source` object, since the menu's own `merge_reflection.source` is empty on a source project.
  `projectName` is never taken from the URL or from a label.
* `compare` and `merge` carry the detail read's literal `SCENARIO_NOT_A_REFLECTION` as their *empty* reason.
  A disabled control with the server's reason is an answer, so `create` stays `ready` while
  `create.enabled === false`; only a refused read blocks a section.
* Nothing on the screen is computed. The prototype's assumption toggles, risk scores, peak-crew and day
  deltas had no backing read, so they are gone rather than re-labelled: `tests/test_identity_environment_routing.py`
  fails if any of those names returns inside the scenario block, and the witness fails if `EUR`, `riskScore`,
  "Peak crew" or "Assumption days" appears in the painted text.
* The two writes are the platform's own: `POST …/scenario/reflections` for a named reflection and
  `POST …/scenario/merge/preview` for the dry run. Each publishes `action = {kind, ok, code, retryable}` and
  the screen renders the refusal with the server's code. A real merge is deliberately not wired — it changes
  the source project, which is the owner's decision.

## 6. Isolation guardrails held by this stage

Only identity-owned files are edited (`apps/web/identity/**`, `apps/web/src/identity-*.ts`,
`apps/web/identity-bridge.test.mjs`) plus the existing served witness `apps/web/e2e/preview-e2e.mjs` and
identity-owned tests. No file owned by the four open line PRs (#2776, #2775, #2773, #2769) is touched:
notably `src/construction_pm/administration_api.py`, `administration_application.py`,
`tests/test_e2e_harness_register_census.py`, `tests/test_witness_ci_boot_contract.py`,
`apps/web/e2e/harness-selectors.test.mjs`, `docs/qa/tools/v26-help-parity-audit/*`. No new harness file is
added under `apps/web/e2e/` because the register census belongs to another line. `apps/web/app.html`,
`apps/web/styles.css`, `apps/web/public/styles.css`, `apps/web/src/main.ts` stay byte-identical, and the
identity family keeps loading no bundle: `type="module"` plain JS only, which
`tests/test_identity_environment_routing.py::test_mounted_identity_files_match_the_reviewed_design_deliverable`
enforces.
