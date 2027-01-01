# CUBI Identity — stage-2 API map and data contract

**Document ID:** CUBI-IDENTITY-DATABIND-001
**Status:** all five visual identities are bound. Enterprise and Scenario landed in `#2786` → `9d8aef89d`
(2026-12-24) and Reports in `#2807` → `b052ea5de` (2026-12-24); the CUBI AI Assistant landed in `#2815` →
`42c68a230`, squash-merged and read back at 2026-12-24T23:51:21Z. The Workbench — the fifth and last, the one
this document used to leave unread — landed in `#2825` →
`769dcc66f591382b4ad720f992f55c1495b3dd76`, squash-merged and read back at 2026-12-25T04:56:09Z: the branch was cut
from `42c68a230`, carried onto `424adfa55`, and merged onto `4e31187a0`, which is what `main` named once #2824
landed while this PR's CI ran. No identity environment reads the labelled sample set, and no environment is left
unbound in this map. The two follow-ups this line needed after it landed the same way: the approved visual
identity assets in `#2849` → `cad3ffdfad7c981277aec09ea0db0b277fe1d338`, squash-merged and read back at
2026-12-26T04:49:01Z, and the shell's actor chip — item 16 below — in `#2854` →
`42bf4de17f2acd577631919b4468c0ae7b036e1f`, squash-merged on a tree-equality landing proof and read back at
2026-12-26T10:34:20Z. The group switch that unit 17 wrote is `#2860` →
`8122f289772fdb18400f565f5e313ecf8439be4d`, squash-merged on the same class of tree-equality proof (7 clauses,
3 controls biting) and read back at 2026-12-27T00:32:45Z. The over-cap register branch that unit 18 scripted is
`#2866` → `eba97bd734f467e991864e726997cc2c4e5103ff`, squash-merged against its gated head with an 8-clause
proof and the same 3 controls biting, read back at 2026-12-27T06:17:21Z. The shadowed Enterprise cap note that
unit 19 deleted is `#2874` → `90fda1bf0a1b517d8bfc000f8bc2b3becddcf215`, squash-merged against its gated head with
an 8-clause proof and 5 controls biting — main had moved by `#2873`'s three disjoint paths while its gates ran, so
the landing clause is ancestry plus zero path overlap rather than tree identity with the cut base — read back at
2026-12-27T22:25:09Z and re-run on the landed tree at 87 passed and 54/54. The KPI denominator card that unit 20
wrote is `#2879` → `7604a362d631d0d160341136f6c5e301aaae1411`, squash-merged against its gated head and read back
at 2026-12-28T00:57:35Z; that commit is the tree item 21 was cut from, measured against, and witnessed on.
**Date:** 2026-12-23; restamped 2026-12-24 for the stage-4 binding, 2026-12-25 for its carried-head gates,
2026-12-25 again for #2815's landing and the stage-5 Workbench binding, and 2026-12-25 once more to book #2825's
own landing, 2026-12-26 to book #2849's and #2854's landings, and 2026-12-26 again for the group switch that
closes item 17, and 2026-12-27 for the register's over-cap unit that closes item 18, and 2026-12-27 again
for the Enterprise cap statement that closes item 19, and 2026-12-28 for the register-counting KPI card that takes
that divergence up as item 20, and 2026-12-28 again for the resource register that takes the Engineering
Resources tab up as item 21.
**Basis:** measured on main at `0aa8d2feb0456b326cc70d23668dde0b5cfeb299` (the tree #2772 landed); the stage-4
head was carried onto `a3b25caa0` (main after #2809–#2813) and landed as `42c68a230`; the stage-5 head is
carried onto a later main, and §6 re-checks the protected blobs against each of those bases.
**Scope:** Enterprise Portfolio, Scenario Studio, Reports, CUBI AI Assistant, Workbench — the fifth binding
closes the line. Engineering Workspace remains out of scope. Item 21 is not a sixth environment and does not
re-open that sentence: it binds one *tab* of the Engineering document — the resource pool — while the
environment that tab lives in stays prototype, which is what `surfaceMode` (item 21) exists to make checkable.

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

The Reports binding was measured the same way (`D:/Temp/s2_reports_probe{,2,3,4,5}.py` plus
`s2_evm_probe.py`, `s2_datadate_probe.py`, `s2_currency_probe{,2,3}.py`, `s2_wbs_probe.py`,
`s2_rollup_probe.py`, `s2_series_probe.py`, `s2_series_keys.py`, `s2_keys_probe.py`, `s2_shape_probe{,2}.py`;
scratch, not committed). Four things came out of it that a route table cannot tell a screen:
`workbench/context` carries no top-level `project_id` — the identity sits on the nested `project` object
(`ai_workbench/http.py:208-224`), so a reader of `body.project_id` gets `null` and is left believing the URL;
a project's currency has to be collected from **both** families that state one, because cost records live in
`p6/expenses` and period actuals live in `p6/activity-period-actuals` and neither is guaranteed to be the
populated one; the earned-value read names a rollup only by `wbs_id`, so `p6/wbs` is the sole read allowed to
say what a rollup row is called; and the two measures take the *same* request object, because the series route
refuses any field the snapshot does not carry. The last point is why `runReports()` builds one `request` and
spreads it into both POSTs with only `contract_version` swapped: two literals written by hand are two ways for
the printed table and the printed curve to disagree about the date they were measured at.

The bound Reports document was then re-read the way the Enterprise one was (`D:/Temp/identity-stage3-docnums.mjs`,
scratch): the script opens `/identity/reports?project=<row>&lang=en` for **every** register row and prints the
painted `data-served` strings, not the resolver's internals. It shows what items 12 and 13 mean in numbers.
`CUBI-REF-001` — the row `register[0]` hands the witness — paints four tiles served as `185839305.40385`,
`190671249.93`, `0.9746582427716610500744935249` and `1.029966996699669966996699670`, a **49-row** rollup table
whose first row is named `Process Units - Commissioning - Package 02` by the WBS master, a **23-row** period
series, eleven meta rows, and two stated absences. `CUBI-REF-002` and `CUBI-REF-003` answer the same structure at
their own values (49 / 55 rollups, 21 / 22 periods, CPI `0.9756864002225899917023162289` /
`0.9752152639584407139915188924` — the second being the string §2 quotes, now read off the printed page). The two
preview rows paint **no tile at all** and print the read model's own `EVM_BASELINE_ID_REQUIRED` where the figures
would sit; `preview-nse-02` additionally answers no `data_date` on its workbench context, so its Data Date row is
an em-dash, while `preview-rps-01` measures at the context's own `12 Oct 2026`. Both halves of item 13 therefore
appear on one register, and the three reference rows print a stored-period date (`31 Oct 2026`) that is not the
platform date (`22 Nov 2026`) — the two rows the witness asserts separately.

Unlike the Scenario binding, nothing in the Reports read family needed a new mount: `report_api`, the
earned-value read and period APIs, the period-actuals API and the financial-period register are all passed to
the router in `deployment/production_runtime.py` (lines 2761-2787) as well as in the preview composition, so what this
document prints is a deployable contract and not a preview-only one.

The Assistant binding was measured the same way (`D:/Temp/identity-stage4-measure.mjs` and
`identity-stage4-refusals.mjs`, with `identity-stage4-measure.log` and `identity-stage4-refusals.log` beside
them; scratch, not committed). Two answers out of that pair decide what the screen may claim. The first is the
preview's own assistant state, read from the composed runtime rather than from an env dump:
`GET /preview/health` answers `enabled: false`, `turn_surface_composed: false` and
`provider_environment_complete: false` **beside** `actions_enabled: true` and 71 listed tools. That combination
is what the browser witness runs, because `startManagedRuntime` sets `CUBI_AI_ACTIONS_ENABLED=true` and nothing
else — and it is the reason `POST …/ai/assistant/turn` answers 503 `AI_ASSISTANT_NOT_CONFIGURED`
(`retryable: true`, `message_key: "error.ai_assistant.not_configured"`, `available_actions: ["retry"]`) on all
five register rows. The bound document therefore paints that literal code in the turn frame instead of an
answer; switching the flag on for a green screenshot would change the Engineering journeys that the other legs
of the same witness assert on, so the leg reads the flag and witnesses the refusal as the platform states it.

The second answer is what the environment *does* serve, and it is more than the route tables suggested.
`GET …/workbench/context` is 200 on all five rows with exactly 5 studios and `permissions
{can_read: true, can_propose: true}` for the planner persona, while the same route for the viewer persona
answers `{can_read: true, can_propose: false}` — the create gate on this screen is a server answer, as the
scenario menu gate was. `POST …/workbench/command` is 200 for every sentence probed on every row, and it echoes
the request's own `correlation_id`; a sentence no studio owns is not a failure but an answer with
`refusal: "INTENT_NOT_RESOLVED"`, `intent: "unknown"`, `studio: null`, both capabilities false, and a question
that offers the five studios to choose from. The action ledger splits by persona rather than by project:
`GET …/ai/actions/proposals` is **200 with `proposals: []`** for the planner session and **403
`AUTHORIZATION_PERMISSION_DENIED`** (`retryable: false`, `available_actions: []`) for the viewer session. The
ledger is therefore a permissioned read on this runtime, so the one §2 line this stage wrote in 2026-12-23
("404 without the AI runtime; 200 with it") is now three: the status also depends on who asks. The browser leg
branches on the answer the session it reuses actually receives — an empty list for the planner, the literal code
for a viewer — instead of asserting one fixed expectation.

Two more measured details bound what the composer may send and what the screen may print. The routes refuse
their own inputs — `400 LOCALE_INVALID`, `CORRELATION_ID_INVALID`, `COMMAND_REQUIRED`, `COMMAND_TOO_LONG` (each
body `{"code": …}` and nothing else), `405 METHOD_NOT_ALLOWED` for a `GET` on the command route and a `POST` on
the context route, `403 PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED` for a project outside the register — which is why
`source.js` clips the message, the retained history and the correlation id to those caps *before* asking: a
document that got 400 `COMMAND_TOO_LONG` would have to explain a rejection it caused itself. And a turn asked
with a deliberately malformed body answers the same 503 `AI_ASSISTANT_NOT_CONFIGURED`, because the wiring check
runs before the body is parsed — so on this runtime the screen cannot distinguish "bad request" from "assistant
not configured", and it does not pretend to.

Nothing in this family needed a new mount either: `AIWorkbenchHttpMiddleware` is composed in
`deployment/production_runtime.py:2817` and the turn and ledger routes live in
`http/project_lifecycle_routes.py:11439` and `:11601` (re-measured on this unit's rebase: `#2850` grew the file by
28 lines above both), which the production router serves. Unlike Scenario (§4 item 2), the assistant binding is therefore a
deployable contract whose *last* mile is a flag and a provider, not a missing HTTP layer.

## 2. Real reads, measured

| area | endpoint | contract_version | measured answer |
|---|---|---|---|
| session | `GET /api/session` | — | 200 `{user_id, tenant_id, roles[], expires_at}` |
| actor name | `GET /api/enterprise/users?limit=200` | `cubi-enterprise-users.v1` | 200 `{contract_version, items[6], next_cursor: null}` — `next_cursor` is a literal `None` in the handler (`enterprise_workbench_http.py:889`) and `limit` is clamped to 1–500 (`:375`), so the chip's one call is the whole catalogue and never a per-user probe. Each item is the stored payload flattened with the record columns (`_row`, `:330-340`): `user_id, display_name, email, roles[], status, demo` plus `tenant_id, kind, record_id, revision, created_at, updated_at, created_by_user_id, deleted_at`. The seeded `display_name` is the route's own `display_name or user_id` (`:264-266`), and on this preview it names the session's actor `Planner` for `preview-planner` |
| register | `GET /api/projects` | — | 200 `{projects[5]}`; row keys incl. `project_id, name, revision, settings_revision, status, start_date, date_system, business_domain, obs_responsible_manager, checkout_state, default_cost_account_id` |
| portfolio | `GET /api/session/portfolio` | `cubi-portfolio-selection.v1` | 200 `{portfolios[4]{key,label,project_count,source,project_ids[]}, current, persisted, current_project_count, total_project_count}`; groups are `all` (source `session-project-register`) and `industrial / infrastructure / oil_gas` (source `project.business_domain`) |
| enterprise records | `GET /api/enterprise/{portfolios,decisions,risks,dashboards,eps}` | `cubi-enterprise-<kind>.v1` | 200 with `items[]` **empty** in the seeded tenant |
| enterprise tasks | `GET /api/enterprise/tasks` | `cubi-enterprise-task-list.v1` | 200, `tasks[]` empty |
| WBS + milestones | `GET /api/projects/{p}/p6/wbs` | `p6-wbs-master-api.v1` | 200 `wbs_nodes[]`; node = `{contract_version,kind,scope,wbs{wbs_id,parent_kind,parent_wbs_id,code,name,sequence_number,record_revision,status,percent_complete_technique,percent_complete},milestones[]}`; 145 nodes on CUBI-REF-003, **0 milestones anywhere**; the root node (`parent_kind: "project"`) exists on all five projects and answers **`percent_complete: null`, `percent_complete_technique: "activities"`** — no seeded project answers a root completion percent |
| activities | `GET /api/projects/{p}/p6/activities` | `p6-activity-master-api.v1` | 200 `activities[]`; each row is an **envelope** `{activity,contract_version,kind,scope}` and the fields sit on `activity{activity_id,name,activity_type,status,status_code,duration_value,duration_unit,duration_type,percent_complete,percent_complete_type,wbs_id,cost_account_id,primary_resource_id,actual_start,actual_finish,expected_finish,planned_finish,remaining_duration,remaining_start,resume_date,suspend_date,original_duration,leveling_priority,short_name,record_revision}`; 180 on the reference projects, 14 / 6 on the two preview projects; **`?limit=` is ignored** (3 still returns 180) |
| expenses | `GET /api/projects/{p}/p6/expenses` | `p6-expense-api.v1` | 200 `{contract_version,expenses[]}`; rows are envelopes `{expense,contract_version,kind,scope}` with `expense{expense_id,name,category,vendor,expense_date,currency,planned_cost,actual_cost,remaining_cost,at_completion_cost,auto_compute_actuals,activity_id,wbs_id,note,record_revision}`; served **unfiltered** (233 rows on CUBI-REF-003, **0 rows** on both preview projects) and every seeded currency is **USD** — one of the two reads the identity document collects the project's currency from (the other is the period-actuals row below), because guessing an activity id first returns nothing and the earned-value read then refuses |
| relationships | `GET /api/projects/{p}/p6/relationships` | `p6-relationship-api.v1` | 200 `relationships[]{relationship{predecessor_id,successor_id,relationship_type,lag_value,lag_unit,record_revision}}` |
| period actuals | `GET /api/projects/{p}/p6/activity-period-actuals` | `p6-activity-period-actual-api.v1` | 200 `{contract_version, activity_period_actuals[]}`; rows are envelopes `{kind: "p6_activity_period_actual", scope, activity_period_actual{…currency…}}` (`p6_activity_period_actual_api.py:48-50`, `project_lifecycle_routes.py:9584`) — the **second** cost family, read together with `p6/expenses` so the screen learns a currency from every record that states one instead of guessing |
| baselines | `GET /api/projects/{p}/p6/baselines` | `p6-baseline-api.v1` | 200 `baselines[]{baseline{baseline_id,name,baseline_type,source_revision,created_at,notes}}` — 1 PRIMARY on CUBI-REF-001/002/003, **none** on preview-rps-01 / preview-nse-02 |
| EVM snapshot | `POST /api/projects/{p}/p6/earned-value` | `p6-earned-value-read-model.v1` | request `{contract_version,baseline_id,etc_method,data_date,currency}` → 200 envelope `{scope,baseline_id,data_date,currency,kind,contract_version,calculation_mode,pv_method,activities[],cost_adjustments[],wbs_rollups[],earned_value{}}`. **The canonical snapshot is served under `earned_value`, not at the top level and not under `canonical_snapshot`**: `planned_value, earned_value, actual_cost, cost_variance, schedule_variance, cost_performance_index, schedule_performance_index, etc_method, budget_at_completion, estimate_to_complete, estimate_at_completion, variance_at_completion, performance_factor` — every value a decimal string or null (`0.9752152639584407139915188924` on CUBI-REF-003). `wbs_rollups[]` = `{wbs_id,activity_count,planned_value,earned_value,actual_cost,budget_at_completion,currency}` with no parent link and no percent |
| EVM series | `POST /api/projects/{p}/p6/earned-value/periods` | `p6-earned-value-period-series.v1` | request = the snapshot request's own fields with `contract_version` swapped, **and nothing else**: an extra key is `400 EVM_REQUEST_UNKNOWN_FIELD` (`retryable: false`). 200 `{scope,baseline_id,data_date,currency,kind,contract_version,periods[22 on CUBI-REF-003 — one row per stored period, so 23 on CUBI-REF-001 and 21 on CUBI-REF-002],totals,limitations[],period_earned_value_available,unassigned_period_actuals[]}`; period row = `{period_id,name,start_date,end_date,status,planned_value,period_planned_value,period_actual_cost,cumulative_actual_cost,actual_activity_count,pv_method}` where `planned_value` and `cumulative_actual_cost` are the cumulative series the S-curve plots; `limitations` = `EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT`, `PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES`, `PLANNED_VALUE_IS_TIME_PHASED_AT_PERIOD_END`; `period_earned_value_available: false` |
| cash flow | `GET /api/projects/{p}/cost/cash-flow?from_date&to_date&currency` | `p6-cash-flow-read-model.v1` | 200 `{query, periods[], rows[], planned_total, actual_total, expense_count, unattributed_planned, …}` — real zeros/empties on the seed window |
| financial periods | `GET /api/projects/{p}/p6/financial-periods` | `p6-financial-period-api.v1` | 200 `financial_periods[]`; the register answers **23 rows on CUBI-REF-001, 21 on CUBI-REF-002, 22 on CUBI-REF-003 and 0 on both preview projects**, of which 22 / 20 / 21 are `status: "CLOSED"` — and on all three reference rows the newest CLOSED `end_date` is **`2026-10-31`** while `workbench/context` states **`data_date: 2026-11-22`**. The two dates differ on every seeded reference project, which is why the document prints them as two labelled rows rather than one |
| reports | `GET /api/projects/{p}/reports/catalogue`, `GET …/reports`, `…/reports/groups` | `p6-report-api.v1` | 200; `catalogue` = 3 subjects with typed `fields[{key,label,data_type}]`, `export_formats[3]`, `export_locales[2]`, `schedule_cadences[3]`; **`reports[]` and `groups[]` are empty** |
| scenario | `GET /api/scenario/source-links?projects=` | `cubi-scenario-source-links.v1` | 200 `{requested, unlinked[], orphaned[], links{}}` |
| scenario | `GET /api/projects/{p}/scenario/reflections` | `scenario-service.v1` | 200 `{source{tenant_id,project_id,name,revision,settings_revision,status}, reflections[]}` — list empty |
| scenario | `GET /api/projects/{p}/scenario/menu-state` | `cubi-scenario-menu-state.v1` | 200 `{what_if_status, has_source_link, source_project_id, link_status, create_reflection{visible,enabled,reason_code}, merge_reflection{visible,enabled,hidden_reason,blockers,source}, divergences[4]{code,clause,note}}` |
| scenario | `GET /api/projects/{unknown}/scenario/*` | — | **403 `PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`**, and the body carries **no `retryable` field** — this is the permission-denied state the screen must show without a retry control. The `viewer` persona reads `menu-state`, `copy-baselines` and `source-links` with 200, so its refusal appears only on the write |
| scenario | `GET /api/projects/{p}/scenario/copy-baselines` | `cubi-scenario-copy-baselines.v1` | 200 `{source{tenant_id,project_id,name,revision,settings_revision,status}, baselines[]{baseline_id,name,baseline_type,project_name,is_project_baseline,source_revision,created_at}, max_copy: 50}` — one PRIMARY baseline on the reference projects |
| scenario | `GET /api/projects/{p}/scenario`, `…/merge/history` | — | 404 `SCENARIO_NOT_A_REFLECTION` (correct: the probe project is a source, not a reflection) |
| scenario | `POST /api/projects/{p}/scenario/merge/preview` | — | 404 `SCENARIO_NOT_A_REFLECTION` for **both** planner and admin on a source project, and the register is byte-identical afterwards — a refusal that provably mutates nothing, which is why it is the only write the browser witness is allowed to click |
| scenario | `POST /api/projects/{p}/scenario/reflections` | `scenario-service.v1` | planner → **400** `{code, message, message_key, detail: "authorization denied for permission=project.admin"}`; admin → **201** `{kind, contract_version, source, reflection, scenario, copy}` **and a new register project** (`CUBI-REF-001` → `CUBI-REF-001-R1`) — a real mutation, so it is exercised by unit tests and the in-process probe only, never on a shared witness database |
| workbench | `GET /api/projects/{p}/workbench/context` | `cubi-ai-workbench.v1` | 200 **on all five register rows**: `{environment, data_date, actor{roles,user_id}, permissions{can_read,can_propose}, project{…}, studios[5]{id,intent,service,status,can_open,can_execute,blocked_reason,help_status,help_topic,help_url}}`. `environment` answers `"engineering"` there — the platform's own environment name, not the identity route — so the screen prints it as a served row and never lets it decide which environment the document is; that stays `bridge.js` reading the hash. `data_date` is `2026-11-22` on the three reference rows and `2026-10-12` on preview-rps-01, and **absent** on preview-nse-02, exactly as §1 found for Reports. Planner: `actor {roles:["planner"],user_id:"preview-planner"}`, `permissions {can_propose:true,can_read:true}`; viewer: `{can_propose:false,can_read:true}`. The five studios on CUBI-REF-001 are `import-staging` PARTIAL, `schedule-scenario` PARTIAL, `risk-analysis` WIRED_WRITE, `project-analysis` WIRED_READ, `decision-approval` WIRED_WRITE — `can_execute` true on **two** of the five (`risk-analysis`, `decision-approval`) and false on the two PARTIAL ones and on the WIRED_READ one, `blocked_reason` a served sentence on the two PARTIAL ones and `null` on the rest, every one carrying a verified `help_topic` and `help_url` |
| workbench | `POST /api/projects/{p}/workbench/command` | `cubi-ai-workbench.v1` | body is exactly `{command, locale, correlation_id}`. 200 for each of the four sentences probed on each row. Answer keys `assumptions, calculated, can_execute, can_open, command, constraints, contract_version, correlation_id, evidence, facts, intent, missing_inputs, objective, project{project_id,revision}, questions, reason, recommendations, refusal, resolved_at, status, studio`; `questions[]` = `{id, prompt, allow_unknown, options[{label,value}]}`, `facts[]` = strings such as `environment=engineering`, `actor=preview-planner`, `project=CUBI-REF-001`, `source_revision=1`, `data_date=2026-11-22` (no `data_date` fact on preview-nse-02, `source_revision=2` there). `"compare the scenarios"` → `intent:"scenario"`, `studio:"schedule-scenario"`, `can_open:true`, `can_execute:false`, `refusal:null`, the studio's own `reason`; a sentence no studio owns → `intent:"unknown"`, `studio:null`, both capabilities false, `refusal:"INTENT_NOT_RESOLVED"` and a question listing the five studios. The server echoes the request's `correlation_id` and stamps `resolved_at`. `locale:"fa"` answers Persian `prompt`s and Persian `options[].label`s while `reason` stays the server's English sentence and `contract_version` and the studio ids survive verbatim — which is why the witness compares those three untranslated |
| assistant | `POST /api/projects/{p}/ai/assistant/turn` | `ai-assistant-turn.v1` | **503 `AI_ASSISTANT_NOT_CONFIGURED`, `retryable: true`, `message_key: "error.ai_assistant.not_configured"`, `available_actions: ["retry"]`** — measured on all five rows *and* for a deliberately malformed body, because the route checks its own wiring before it parses; the composed preview sets `CUBI_AI_ACTIONS_ENABLED` only, so `/preview/health` says `enabled:false, turn_surface_composed:false`. The bound screen paints that literal code, never a provider's prose. What the route answers **once `CUBI_AI_ENABLED` composes an orchestrator** (`preview/runtime.py:2422`) is read from that wiring and not measured on this preview: **200** `{kind:"answer", message, proposal{proposal_id,tool_name,action,status,requires_human_approval,evidence_refs,project_revision_id,resource_domain,payload,result{…provenance,help_contract,omitted_surfaces,refusal}}}` — which is why §4 item 3 registers the answered turn as unproven rather than painting it as a state this build reached |
| assistant | `GET /api/projects/{p}/ai/actions/proposals` | `ai-action-runtime.v1` | planner → **200 `{contract_version, proposals: []}`**; viewer → **403 `AUTHORIZATION_PERMISSION_DENIED`** with `{retryable:false, message_key:"error.authorization.denied", available_actions:[]}`, while the same viewer session reads `workbench/context` and `workbench/command` with 200. `GET …/ai/actions/{unknown}` → 404 `AI_ACTION_PROPOSAL_NOT_FOUND` (`code,retryable,message_key,available_actions`). Without the AI runtime the family is 404 `ROUTE_NOT_FOUND` |
| assistant caps | refusals that bound what the client sends | — | `workbench/command`: 400 `LOCALE_INVALID`, 400 `CORRELATION_ID_INVALID`, 400 `COMMAND_REQUIRED`, 400 `COMMAND_TOO_LONG` — each body `{"code": …}` and nothing else — and 405 `METHOD_NOT_ALLOWED` for a `GET`; `workbench/context`: 405 for a `POST`; a project outside the register: 403 `PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`. `source.js` clips the message, the retained history and the correlation id to those caps before asking, so a 400 the document caused itself never becomes the printed state; the only codes the client observes for itself are `CONTRACT_MISMATCH` and `NO_PROJECT_REVISION`, and the screen names them as its own observation |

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
  the cookie and echo it. `source.js` sends that header on every non-GET it makes — both scenario writes,
  both earned-value measures and the session's group write — because `send()` adds it by method rather than
  by caller, which is why the switch needed no header of its own to be witnessed.
* Two bound screens *measure* rather than list: the Reports environment, and since map item 27 the Engineering
  costs tab, which reaches the same two read boundaries behind read-only route names - `/p6/earned-value` and
  `/p6/earned-value/periods` are POSTs, and everything else a printed document shows is a GET. The witness
  therefore fails a leg on any PUT, PATCH or DELETE it counts, and on a POST body that carries a field the
  snapshot contract does not take.
* The six bound legs are witnessed together in **one** Chrome profile against **one** served runtime, in
  product order — the group switch runs last, so the five environments are witnessed on the selection they
  find, and a later leg reuses the planner session the identity legs opened instead of signing in again —
  measured, not assumed, because each leg asks `/api/session` first and records which of the two branches it took.
  A bound environment that needed its own sign-in would not be the same product. Stage 4's four legs took 91 s,
  47 s, 55 s and 8 s on its pre-carry tree and **104 s, 27 s, 41 s and 7 s** after that head was carried onto
  `a3b25caa0`. On the certified code head `bd5ac7c44c6e63fc455db1512c1229d2c983eafb` — cut from #2815's `42c68a230`, carried onto `424adfa55`, with
  the app built from that tree — the five legs were witnessed against a served managed runtime in product order:
  **127 s, 51 s, 53 s, 12 s and 10 s**, all five green, `328` assertion sites across the five bodies, `82` of them
  the Workbench leg's (a site is any `assert(` the leg executes, including the sixteen `if (direct.…)` guards that
  fire only when the route answered that field). The spans are the runner's wall clock around each exported journey on a
  2-core host, so they measure this machine as much as the binding; what carries the verdict is that every leg
  finished green in one profile with no re-login between them.
* That pass is also where one pre-existing wait was re-measured rather than re-asserted. The bound Enterprise
  document issues **30 API reads** before its register paints, and three consecutive navigations on this host's
  served runtime took **46.4 s, 53.2 s and 59.0 s** to reach the painted state, against a 40 s budget an earlier,
  faster machine had happened to fit. The wait at the live-model gate was raised to 90 s to carry the measured
  span; the predicate it waits for, and every assertion after it, are untouched, so a build that never answers the
  live model still fails the leg. Nothing in the assistant leg depends on that change.
* `GET …/reports` answers `reports: []`, so an export has no definition to run. `exportReport()` refuses with
  its own `NO_REPORT_DEFINITION` before it touches the network, and the witness proves that by clicking the
  closed control and counting zero calls — not by reading the `disabled` attribute.
* `workbench/context` answers the project identity inside a nested `project` object (`ai_workbench/http.py:208-224`);
  it has no top-level `project_id`. Both the resolver and the witness read the nested shape, because a reader
  of `body.project_id` gets `null` and would then believe whatever the URL claimed instead of the server.
* The assistant is witnessed against the deployment state the preview states, never one the harness writes.
  `GET /preview/health` answers `enabled: false`, `turn_surface_composed: false` and
  `provider_environment_complete: false` beside `actions_enabled: true` here, so `…/ai/assistant/turn` answers
  `503 AI_ASSISTANT_NOT_CONFIGURED` for every body and the leg asserts the painted frame carries that literal.
  `CUBI_AI_ENABLED` is read and recorded, not set: the harness already tolerates this route's 503 through
  `allowedAssistant503`, and only while the recorded body states that code — flipping the flag for a screenshot
  would move the Engineering assistant that other journeys in the same file are certified against.
* `data-ai-section` is the address both sides share. The leg compares the *set* of painted keys with the resolver's
  `ASSISTANT_SECTION_KEYS` rather than counting nodes, because the markers repeat across the drawer and the page
  renderers and the total stays 5 across an ask: the plan and turn frames are repainted inside their own sections,
  not appended as new ones. A bare count would pass a screen that answered nothing, so the leg also asserts
  `plan_sections`, `turn_sections` and the exchange count move together with the request it made.
* The composer's correlation token is witnessed at all three points it passes through: the body the document sent
  carries an id matching the pattern the route validates (`^[A-Za-z0-9][A-Za-z0-9._:-]{7,63}$`,
  `ai_workbench/http.py:45`), the command answer repeats that exact token (the leg compares them for equality), and
  the printed line contains the id from the answer rather than a locally generated one. Before any sentence is
  typed, the same row prints empty — an id painted without a request would be the authored transcript again.
* The reload control is witnessed from two directions, because the call spy goes up after the document has already
  read its data. The click half is counted (`__aiCalls` gains a `/workbench/context` entry); the load half is proven
  by what the paint says — every row the leg re-reads from the route is printed on the screen, which an authored
  cache could not match at once — plus the resource entries the document itself produced.

## 4. Gaps registered instead of faked

1. `GET /api/enterprise/{portfolios→portfolio, evm, portlets}` — hard `503 ENGINEERING_SOURCE_NOT_CONNECTED`
   (`enterprise_workbench_http.py:866-868`). There is no server-side portfolio aggregate today; the identity
   Enterprise view computes its aggregate from `/api/session/portfolio` plus per-project p6 reads and states
   which contribution is missing.
2. **Scenario has no production mount.** `ScenarioHttpMiddleware` is composed only in
   `preview/runtime.py:3508`; `deployment/production_runtime.py` never references it. Binding Scenario to these real
   routes works on the served runtime and is *not* deployable until someone mounts it — that is a production
   composition change, i.e. a shared file with Engineering effect, so per the directive it is reported here
   and not performed.
3. `POST /api/projects/{p}/ai/assistant/turn` needs `CUBI_AI_ENABLED` to compose an orchestrator
   (`preview/runtime.py:2422`); without it the honest state is a retryable 503, and that is what the screen
   shows. Stage 4 measured that this preview cannot give any other state — `enabled: false` on its own health
   route, the 503 on all five register rows, and the same 503 for a malformed body because the wiring check
   precedes parsing. So no screen on this build can distinguish "bad request" from "assistant not configured",
   and the bound turn frame does not claim to.
4. No milestone rows exist in the seed (`p6/wbs` → `milestones: []`), and no risk, decision, task or report
   definitions either. Empty is therefore the true answer for those sections, and it is rendered as an
   empty state, never as sample rows.
5. **There is no thread or history API for the assistant.** The transcript this screen shipped with was two
   authored bubbles — a user line whose text came from an `ai.userQ` string, and an assistant line stamped
   `ai.verified` at a hard-coded `09:38` and carrying four invented activity citations (`A220/A230/A240/A300` with
   fixed dates). All of it is deleted rather than re-labelled: `ai.userQ` and `ai.verified` no longer exist in
   `i18n.js`, and the `09:38` literal no longer exists anywhere under `apps/web/identity/assets/js/`. The exchange
   list is therefore this document's own memory of the requests it sent and the answers it got, so a reload empties
   it and the frame says so in the platform's own words — no draft question, no earlier session, and nothing that
   survives a refresh. No history route is read either: the load asks two routes and one sentence asks two more
   (§5), which is the whole network surface of this screen. The one detail read this stage probed beside them —
   `GET …/ai/actions/proposals/nope` — answers 404 `AI_ACTION_PROPOSAL_NOT_FOUND` with `message_key` and
   `available_actions`, so an id the runtime does not hold stays a refusal, and the ledger card offers no row
   action for that reason.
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
11. **The export half of Reports cannot be witnessed on this register, and closing it is not the same claim as
    running it.** `GET …/reports` answers `reports: []`, so there is no definition to run and the screen prints
    the definitions read's own refusal (`NO_REPORT_DEFINITION`, or that read's server code if the read itself
    was blocked) without touching the network. The run path the resolver implements —
    `POST …/reports/{id}/run` with `{format}` — therefore stays unwitnessed end to end: witnessing it needs a
    definition, which is a write carrying `expected_revision` and an `Idempotency-Key` (§3), i.e. the same
    disposable-database decision as item 10. What *is* witnessed is the closed state, proven by counting zero
    requests after a click rather than by reading the `disabled` attribute.
12. **What the Reports document can print depends on the register row it was opened with.** The two preview
    projects answer no `p6/baselines` row and no cost record, so both measures are refused for want of inputs
    and every figure is a stated absence; the reference projects answer both. The leg therefore takes
    `register[0]` — the row the same session's register lists — and compares the painted document to that row's
    own answers, instead of assuming a project it already knows measures.
13. **The period control is only witnessable where periods are stored.** `p6/financial-periods` answers 23 / 21 /
    22 rows on the three reference projects and **none** on the two preview rows (§2); on a register row with no
    stored periods the select is disabled and the document measures at the platform's own `data_date` instead.
    The leg asserts whichever of the two the register actually gives, so a green run never depends on a period the
    server did not answer.
14. **The answered turn is unwitnessed, and the assistant leg says which half it proved.** The leg types one
    sentence through the composer the document renders, waits for every call the document made to answer, and
    compares the painted plan card with a direct read of `workbench/command` — the screen's own request body, not
    the leg's. For the turn it asserts the frame carries the route's literal `AI_ASSISTANT_NOT_CONFIGURED` and
    that *no* assistant bubble was composed, beside the health answer that says why (`enabled: false`,
    `turn_surface_composed: false`). A `kind: "answer"` turn with a proposal behind it needs `CUBI_AI_ENABLED` and
    a provider, i.e. a deployment decision on a disposable runtime — not an edit to this screen. What the answer
    would paint is therefore unproven by browser witness and is stated as such in §2 rather than drawn.
15. **The ledger half is a branch, so no green run can claim a denial it did not receive.** The leg reuses the
    planner session the Enterprise leg opened, and on that session the ledger answers 200 with `proposals: []`
    (§2), so the witness asserts the served emptiness plus the runtime contract row; the 403
    `AUTHORIZATION_PERMISSION_DENIED` half is carried by `identity-source.test.mjs` against the measured viewer
    body. Neither half is asserted as both.
16. **The chip now says who the platform said, and only the path the preview answers is served-witnessed.**
    Seven authored values lived in the shell chrome: `SA`, `Sara Ahmadi` and `Project Controls` in the
    markup (`identity.html:137-144`, now three empty `data-actor` slots plus `data-actor-status`), and
    four in the account sheet they opened — its title, its `Project Controls Lead · CUBI EMEA` subtitle,
    a row printing the sample module's project id, and a role row printing `ai.role`, the CUBI AI
    assistant's own role string worn as a human's (that key is deleted from both bundles; `ai.rolesCol`
    is a different key and stays). The chip is filled by `paintActorChip` (`app.js:3030-3043`, called at
    `app.js:3171`) from `identityActorState()`, and the read is `source.js:2659-2745`: the two GETs the
    environments already mount, the platform's own `display_name or user_id` fallback rather than a name
    composed in the browser (`enterprise_workbench_http.py:264-266`, seeded through
    `preview/runtime.py:3444-3455`), initials derived only from a stored name because a `user_id` is a
    key and not a person, and a field stating which route answered. Measured on a managed preview
    booted from this tree (`apps/web/e2e/identity-actor-chip.mjs` — 11 scenarios, 58 checks, `ACTOR_CHIP_WITNESS
    passed`, report `apps/web/e2e/artifacts/identity-actor-chip.json`): `GET /api/session` answered
    `{user_id: "preview-planner", tenant_id: "cubi-preview-tenant", roles: ["planner"], expires_at}` and
    carried no `display_name` key at all, which is exactly why the chip cannot stop at the session
    (`project_lifecycle_routes.py:2002`); `GET /api/enterprise/users?limit=200` answered
    `cubi-enterprise-users.v1` with 6 items, `next_cursor: null`, and the actor's own row named
    `display_name "Planner"`. The painted chip was `Planner` / `planner` / `P` with
    `data-actor-status="ready"`, the shipped module's own state equalled both the DOM and the route, and
    the opened sheet read Account `preview-planner`, Tenant `cubi-preview-tenant`, Roles `planner` with
    its hint naming `/api/enterprise/users` — the route that named it. The census after the identity
    document loaded is 8 `/api/` requests, every one a GET: `/api/session` twice (the bridge's own read
    and the chip's), the catalogue once with `limit=200`, no per-user probe, zero 4xx/5xx, zero
    exceptions, zero console errors; a document-wide scan for the four authored strings returned `[]` on
    the Workbench document whose register offered `CUBI-REF-001`. The Persian sheet paints the same
    actor — `Account/Tenant/Roles` become `حساب کاربری/سازمان/نقش‌ها` while the three values do not move —
    and the name stays Latin-script because the catalogue stores one `display_name` seeded from
    `label_en`: a fact of the platform's data, not a translation this document may supply by inventing a
    field. Nothing shortens into a placeholder at small widths either: the sheet hides
    `.user-chip__meta` and keeps the served initial at tablet (`app.css:974-975`) and hides the whole
    chip at mobile (`app.css:992-994`). What stays registered rather than claimed: the four refusal
    shapes — the `session-user-id` fallback, `CONTRACT_MISMATCH`, `ACTOR_NOT_IN_CATALOGUE`, and `blocked`
    on a refused session — are carried by five scripted cases against a transport that answers them
    (`apps/web/identity-source.test.mjs:2108-2181`), because this preview refuses none of them and no served page
    has painted them. `data.js:311` keeps its `preparedBy` line for the reason first recorded above: the
    sample `reports` object no identity module imports is still read by the out-of-scope Engineering
    screens, and the ban lists in `tests/test_identity_environment_routing.py` keep it out of every bound
    slice — while its new pin (`:1048`) refuses the shell for any authored person at all. The harness is
    a file of its own because two identity branches edit `preview-e2e.mjs`'s export block at once, and it
    sits outside the witness workflow's discovery glob (`tests/test_e2e_harness_register_census.py:100`,
    `HARNESS_SUFFIX = "-v26.mjs"`), so it is a committed locally-run witness. Its surface now has a CI
    carriage of its own: the Enterprise leg of `preview-e2e.mjs` (`:2056-2131`) waits for
    `data-actor-status="ready"` and
    asserts the same three-way equality — the two routes' JSON, the shipped resolver's state, the text
    standing in the three slots — beside a `.topbar` scan for the four authored strings. That equality is
    what the per-screen read censuses had to pay for, and the paying was learned in CI rather than here:
    the first head's `web` leg failed with `the bound scenario screen may read nothing outside the scenario
    service: ["/api/enterprise/users?limit=200"]`, because resource timing cannot tell a chrome read from a
    screen read, so the shell's catalogue GET was being charged to whichever environment was open. Each
    census now splits that one path out (`screenReadsOnly`, `preview-e2e.mjs:1863-1877`) instead of adding
    the route to a screen's allowlist — a screen that reached the people catalogue for itself still trips
    its own ban — and the split is pinned from both sides in
    `tests/test_identity_environment_routing.py:967-973` and `:1123-1137`, which fail if the split is
    dropped or if `enterprise` ever appears inside the Workbench leg's `readAllowed`.
    The same census class bit again from the other side, this time in the shell's own pin: the chip block was
    sliced from its banner to end-of-file, so every section a later unit appends below the shell is charged
    to the chip. The group switch is the first such section, and naming `postJson` in its doc comment failed
    a chip assertion that neither unit had edited. The block now ends at the next section banner
    (`tests/test_identity_environment_routing.py:1180-1185`), the write section carries the banner the rest
    of the module already uses (`source.js:2756`), and the pin also requires `postJson` to exist *below* that
    boundary — so the repair cannot be bought by deleting the section, and the next unit that appends one
    is excluded without anyone editing this test again.
17. **The Workbench can change the group its session reads, and the change is witnessed on a served preview.**
    The portfolio card prints a `<select data-action="wb-group">` whose options are the served register and
    nothing else (`apps/web/identity/assets/js/screens-core.js:168-183`, routed at `app.js:2868-2872`), so a
    group the route did not answer cannot be chosen from it; the scripted cases hold to the same rule on the
    client side, that the resolver posts what the control holds and substitutes no key of its own
    (`apps/web/identity-source.test.mjs:2255-2367`), and the leg's own text refuses an authored domain name
    or a literal `"all"`. The write is the route's own: `selectPortfolioGroup` posts `{ portfolio_key }` to
    `/api/session/portfolio` (`source.js:2776-2783`) because `postJson` (`source.js:133`) is the only verb
    the identity transport has, while the dispatch answers GET, PUT and POST on one handler and states PUT
    as canonical (`construction_pm/http/project_lifecycle_routes.py:2110`) and the workspace's own
    `storePortfolioSelection` posts when its host has no `put` (`apps/web/src/workspace-portfolio.ts`). No
    endpoint, table or second store is added: the choice persists on the login session under the same
    `cubi-portfolio-selection.v1` contract the pulse already reads, and an accepted choice re-asks the screen
    through `loadWorkbench({ force: true })` instead of re-filtering the rows the page happens to hold, so
    the note beside the register states the re-read's answer rather than the click.
    The sixth identity leg (`preview-e2e.mjs:5092`, called last at `:7195` so the five above are witnessed
    against the selection they find) proves on a live preview: one POST per choice and exactly three non-GET
    calls in the leg; the served `current` equal to the clicked key with `persisted === true`; the painted
    register equal to the route's own first `Math.min(visible, WB_ROW_CAP)` rows and strictly shorter than
    before while `total_project_count` holds and `current_project_count` narrows, with the heading and note
    carrying the re-read's own total; the pulse note printing `current <key>` and `n of m` out of the answer
    rather than the click; and every served group keeping its number and provenance, which is what makes the
    choice reversible — the leg hands the session back the group it was found on and re-witnesses the
    original paint with no skeleton, no dead control, no dictionary key and no console error left behind.
    Its writes are counted by an interception installed before the document exists
    (`Page.addScriptToEvaluateOnNewDocument`) and removed after it, so a leg that lost its counter fails
    rather than passing quietly.
    Registered rather than claimed: the refusal this runtime can reach through the served route is the one an
    empty key draws, and `PORTFOLIO_REQUEST_INVALID` arrives word for word in both the `data-served`
    attribute and the printed sentence, while the window it spends is that single POST and it changes
    neither the group the screen holds nor the rows it prints (`preview-e2e.mjs:5395-5422`) — a refusal
    re-asks nothing. `PORTFOLIO_KEY_UNKNOWN` and `PORTFOLIO_STORE_UNAVAILABLE` are refused in the scripted
    suite only (`apps/web/identity-source.test.mjs:2309-2330`, `:2335-2348`, both languages printing the
    literal code): nothing here can make the store answer 503 or name a group the register does not hold, so
    those two codes are pinned as carried through `send()`, not witnessed as served.
    The same census class reached this leg on its first served run, and from the third direction: its
    tallies counted every call the document made, so the shell's actor-chip read of
    `/api/enterprise/users?limit=200` was charged to the Workbench screen and the load census went red on
    a route the shell legitimately reads. The leg now splits that read through the harness's own
    `screenReadsOnly`, the way the other identity censuses do, and its five bound patterns are untouched;
    the pin requires the split and refuses the chip route anywhere inside the leg, so absorbing a chrome
    read into a wider allowlist cannot buy the green.
18. **The register's over-cap branch is scripted, and its served shape stays registered.**
    `MAX_WORKBENCH_ROWS = 6` (`apps/web/identity/assets/js/source.js:56`) cuts the register at `source.js:2561`
    and states the cut at `screens-core.js:261`. Three scripted cases on the route the screen already reads
    take that branch: eight planted rows paint six with `registerCount` 8 and `registerTruncated` true, the six
    painted ids are the route's own first six in the served order, the document carries six openable rows and
    never names the two it dropped, and the Persian note carries both numbers in its own sentence
    (`apps/web/identity-source.test.mjs:1981-2083`). A six-row register is not a truncation while a seven-row one
    is, which pins the comparison as `>` rather than `>=`, and a refused read states no cut it never saw.
    Three mutations of the resolver each turn the suite red — the cap lifted 6→9, `>` widened to `>=`, and the
    slice dropped — so the green is measured rather than assumed.
    What stays open is the served half: this runtime answers 5 register rows, so `registerTruncated: true` has
    still never been *witnessed* in a painted document, and item 17's leg can only assert the served-five
    shape it was shown. The witness's own `WB_ROW_CAP = 6` (`apps/web/e2e/preview-e2e.mjs:4748`, `:5131`) is
    pinned against the client's cap by `tests/test_identity_environment_routing.py`, so the two constants
    cannot drift apart while the branch stays unexercised on a served page.

19. **The Enterprise cap statement is scripted, and the sentence it prints was a shadowed dictionary key.**
    `MAX_REGISTER_ROWS = 12` (`apps/web/identity/assets/js/source.js:53`) cuts the register at `source.js:660`, and
    `source.js:731` deliberately keeps two numbers apart: `reads.register` comes from the uncut array, so it is the
    route's own size, while `reads.projects` is how many rows the load read, and `screens-other.js:61` prints
    `ent.readsTruncated` only where the two differ. Nothing had put more than twelve rows in front of it — this
    runtime answers 5 register rows and the Enterprise fixture answers 2 — and the print site was unreachable a
    second, quieter time: `i18n.js` declared `ent.readsTruncated` twice in each language, a lookup answers the last
    declaration, and the last one was keyed to `{max}`, a variable that call site never sends and `t()`
    (`i18n.js:1712`) fills only with what it is handed. Measured before the delete, the note an over-cap load
    painted was `Register capped at {max} projects for this load.` — a brace word where both numbers belong —
    and of 438 `en` and 439 `fa` declarations that pair was the only collision in the file. This unit deletes the
    two shadowing entries (`i18n.js:151` en and `i18n.js:1497` fa survive) and scripts the branch on the route the
    screen already reads (`apps/web/identity-source.test.mjs:2369-2518`): fourteen planted rows read twelve, report
    `register` 14 against `projects` 12 with `truncated` true, print the dictionary's own sentence with both numbers
    in English and in Persian, carry exactly twelve openable rows in the served order, name the two dropped ids
    nowhere in the document, and ask those two projects nothing at all — the cut precedes the fan-out, which is
    the half of this branch the Workbench case cannot state. Twelve rows are whole and thirteen are a cut, which
    pins the comparison as `>` rather than `>=`, and a register that refuses claims no truncation and keeps the
    server's `PROJECTS_UNAVAILABLE`. Five mutations each turn the suite red — the shadowing entry put back
    (52/54), the cap lifted 12→15, `>` widened to `>=`, `register` read from the sliced array, and the fan-out
    moved before the cut — and `tests/test_identity_environment_routing.py` keeps the collision from returning by
    censusing both bundles for a second declaration of any key and requiring every placeholder the surviving
    sentence asks for to be one of the two variables `screens-other.js:61` sends.
    Two things stay open. `registerTruncated: true` has still never been *witnessed* in a painted document, because
    this runtime answers five register rows, so these cases are scripted and item 19 says so rather than letting a
    green suite imply a served proof. And past the cap the Enterprise screen's "Active projects" card counts the
    whole register (`source.js:736` reads the uncut array; measured as 14 against a twelve-row table) while the
    table prints what was read — inert at twelve rows or fewer, so this unit registers that divergence instead of
    quietly moving a KPI off the basis it states (`i18n.js:144`, "From your project register"). Item 20 takes that
    divergence up: it keeps the count and makes the card state the denominator.
    A third registration came out of this unit's own gate 4, and it belongs to the harness rather than to the
    screen. `apps/web/e2e/witness-teardown.test.mjs:96` waits a fixed 1200 ms (`:115`), asserts the holder process
    is alive (`:116`), and then requires `held_` (`:121`). Unit 18 read that assertion's red as load; on this head
    the direction is reversed and the theory is measured wrong — three solo runs of the suite came back 13/14 while
    the full `npm test` on the same tree came back 14/14, and a fixed sleep cannot become more reliable under load.
    A scratch driver outside the repo imported the real `removeTempProfile` and separated "the process started" from
    "the handle is open" by writing a sentinel file only after `openSync` returned: with the handle *verified* open
    the module answered `removed=false reason=held_EPERM`, the directory survived, and after the holder was killed
    the same profile reported `removed` — the held-detection is sound and the property the test claims is real. With
    the shipped fixed 1200 ms wait the sentinel had not appeared at all, so the child was alive but had not reached
    `openSync`, and `removed` was the *correct* answer for a profile nobody was holding. The defect is the wall
    clock: node startup on this host lands near 1200 ms, so whether a handle exists when the sweep runs is a race
    that nine suites' worth of process-cache warmth happens to win. The instrument needs to wait on the handle and
    then assert; that is a unit of its own, deliberately not patched inside a PR whose landing proof is a four-path
    file-set clause.

20. **The register-counting KPI card states the denominator the cap creates, in a slot the design already owns.**
    Item 19 left the count where it was and this unit leaves it there: `source.js:736` still filters the uncut
    register, because the card's own claim is register-scoped (`i18n.js:144`). What was wrong is that the card said
    nothing about the twelve rows the load actually read while the table under it printed exactly twelve, and that
    the one place holding the explanation — `screens-other.js:43` — built the tooltip with `t(L, k.basisKey)`, no
    variables. That is item 19's collision in a different slot: a dictionary sentence with a brace word meets a call
    site that sends nothing, and `t()` (`i18n.js:1712`) fills only what it is handed. So the unit adds one dictionary
    pair (`i18n.js:145` en, `i18n.js:1491` fa: `ent.kpiBasisRegisterTruncated`, both numbers named), switches the
    `active` card onto it under the same comparison that sets the truncation flag (`source.js:731`, repeated at
    `source.js:743` and `source.js:744` and pinned to three copies in the file so note and card cannot drift),
    hands `basisVars` to the render, and passes them through at the slot.
    `apps/web/identity-source.test.mjs:2520-2620` paints four
    cases over that seam: fourteen planted rows keep the card's value at `14` while its basis reads "14 projects,
    12 read", the three other cards keep their plain bases, twelve rows leave the basis exactly as the dictionary
    always had it, thirteen switch it, the Persian page carries the Persian sentence, and no unfilled `\{\w+\}`
    reaches either document. A fifth case is the *class* rather than this key: every basis the Enterprise cards can
    pick is walked from the served model and its placeholders are compared against the variables the card actually
    sends, which is the check that would have caught item 19's `{max}` without being told about it.
    Two halves stay open, and this item states them instead of letting a green suite imply them. The truncated
    basis is scripted, never served: the register this runtime answers is two rows, so no page booted here can put
    the card in the state where the switch fires — the same gap item 18 and item 19 carry, and the pin refuses the
    sentence being softened. And the basis lives in a `title` attribute, which is hover-only: not keyboard-reachable,
    not visible on touch, so the disclosure this unit adds is precise but quiet. Making the denominator part of the
    painted card — a visible slot for a KPI basis in `app.css:707`, where today only `.kpi__delta` carries small
    text and its two variants mean good/bad — is a design decision rather than a data-binding one, and it is
    registered here as the follow-up instead of being invented inside a binding unit.
    Inserting above line 715 moved every later coordinate in that file, so the six cites this unit's own edits
    invalidated were re-measured rather than carried: the actor read is `source.js:2659-2745`, the write banner
    `source.js:2756`, the group post `source.js:2776-2783`, the Workbench cut `source.js:2561` in the map and in
    item 18's suite banner, and the resolver's `correlationId` is `source.js:1749`. The last one is the finding
    worth keeping: on the head this unit branched from, that token sat at 1719, so the cite written by item 16 was
    already eighteen lines stale before this unit touched the file — a coordinate inherited from an earlier
    landing proof rather than re-measured. Landing on a fresh main moved a second family: `#2850` grew
    `http/project_lifecycle_routes.py` by 28 lines above the assistant routes, so the turn handler is
    `project_lifecycle_routes.py:11439`, the turn response `project_lifecycle_routes.py:11590`, the proposal append
    `project_lifecycle_routes.py:11653` and the action ledger `project_lifecycle_routes.py:12245`, in the map and in
    the comments that cite them; `project_lifecycle_routes.py:2001` and `project_lifecycle_routes.py:2109` were
    checked and did not move. All seventeen coordinates into that file were re-verified on the rebased tree, and the
    pin requires the re-pinned strings to be present, so the next unit inherits measurements instead of assumptions.
21. **The Engineering resources tab reads the resource register, and the binding stops at that tab.**
    Engineering is not a sixth identity environment and this unit does not smuggle one in. `BOUND_ENVIRONMENTS`
    (`source.js:34`) gains `resources` because a data id has to be in the module's bound set before
    `environmentDataMode` may answer live for it, and the unit of binding is carried by the new
    `BOUND_TABS = { engineering: ["resources"] }` and `surfaceMode(environment, tab)` at `source.js:584-589`, which
    asks the tab before it asks the environment. The bridge's card list still names five environments and a pin
    refuses a sixth; `environmentDataMode("engineering")` is still `MODE_SAMPLE`, and the three cases added to the
    pre-existing bound-set pin at `apps/web/identity-source.test.mjs:380-384` are what keep those two statements from
    collapsing into each other. The shell's chip reads `surfaceMode(state.route.name, state.route.sub)`
    (`app.js:335`), so the resources tab says "LIVE CUBI READS · READ-ONLY — NO WRITE PATH FROM HERE" while the
    activities tab beside it says "DESIGN PROTOTYPE · SYNTHETIC DEMO DATA — NOT PRODUCTION" — read from one browser
    session in one leg, with `tr.res-row` counted at zero on the sample tab, rather than asserted in one file about
    another.
    The reads, measured on the served composition at `7604a362d`: `GET /api/projects/{p}/p6/resources` answers 200
    with **40** rows under `p6-resource-api.v1`, `GET …/p6/resource-assignments` answers 200 with **240** rows under
    `p6-resource-read-api.v1`, and `GET …/p6/resource-spreads` answers **404 `ROUTE_NOT_FOUND`, `retryable: false`,
    `message_key: "error.route.not_found"`** because the route is composed only when the spread API is passed as a
    kwarg (`http/project_lifecycle_routes.py:10291-10293`) — the refusal is the platform's answer, not this unit's
    excuse. `?limit=3` still answers all 40 rows, so the resolver asks for none; anonymous is 401
    `SESSION_REQUIRED` and planner/viewer are both 200. The resolver (`source.js:2809-3051`) takes the pool as the
    spine, folds the 240 assignment rows onto it, sums units and planned cost from the served decimal strings in the
    open, counts the rows whose `resource_id` the pool never answered (`assignmentsWithoutPoolRow`, 0 on this
    runtime), census-counts which of nine fields the answer actually carried (`parent_resource_id` and `email` carry
    on none of the 40), and publishes `dataDate: null` because the resource envelope sends no `data_date` — the
    screen therefore claims no "as of". The screen (`screens-core.js:843-1033`) prints served ids and names, labels
    its two computed columns as computed here, keeps the refused curve card on the page with the route's own code and
    message key inside `[data-res-usage]`, prints the read census in `[data-res-provenance]`, and offers no write:
    the three add/modify/delete controls are `disabled` with a reason, and rates, capacities, proficiency, notes,
    dated limits and every write stay in `eng.resNotRead` / `eng.resLimitsAbsent` / `eng.resRatesAbsent` /
    `eng.resNotesAbsent` rather than in an invented cell. `resBook` survives at `screens-core.js:829` for the
    prototype screens and dialogs that still use it and is unreachable from this renderer, which is pinned by
    refusing the identifier inside the block.
    Gates. Ten cases in `apps/web/identity-source.test.mjs:2622-2874`, red before the implementation (58 pass / 10
    fail at the cut) and 68/68 after; `tests/test_identity_environment_routing.py` at 36 passed before this unit's
    leg pin landed and 37 after, its enterprise /
    scenario / production-session siblings at 6, 5 and 26 passed and the command-register check at 4 skipped; a
    twenty-defect control battery over the four new python pins (`D:/Temp/u21/controls-py.py`) bit 20/20 with the
    files restored byte-for-byte and every pin green again after every plant. Three of those plants did not
    bite on the first run of the battery and the battery was reported red rather than the plants dropped: the pin
    checked a string that the leg writes twice, so renaming one copy left the other to satisfy it. The leg now has
    its route set taken as a set, its phantom-envelope read refused by name, and its activities wait pinned to the
    whole predicate — which is the same lesson item 20 recorded, in a new place. A second battery over the
    map-claim loop (`D:/Temp/u21/controls-map2.py`) then planted nine defects in the sentences this item added there
    and bit 9/9, the map's sha identical after every restore — a claim list only defends the sentences it reads.
    Then the part items 18-20 could not
    do: this unit's central claim is a *refusal*, and a fixture can be written to refuse anything, so
    `apps/web/e2e/identity-resources-pool.mjs` witnessed it on a booted preview — **46/46 checks over 10 scenarios**,
    first at head `7604a362d` with this unit's diff in the working tree, then re-run clean at `267da64b2`, which is
    the head `gitHead` stamps in `apps/web/e2e/artifacts/identity-resources-pool.json`; the chip witness was re-run
    at the same head and came back `ACTOR_CHIP_WITNESS passed`, 58 checks over 11 scenarios
    (`D:/Temp/u21/witness-chip-final.log`) —
    three GETs and no write in the tab's own load census, route JSON / resolver state / painted
    DOM shown to be the same 40 rows, the 404 painted rather than drawn as an empty curve, and no authored row from
    the sample pool anywhere in the document. It aborted first (a fresh worktree has no web build, and the managed
    preview exits 2 rather than serving a stale one) and was red twice on the way: 38/43, where the harness read the
    refusal code off the envelope instead of the body, expected a `resource_id` entry in a census that tracks the nine
    optional fields, counted its own `?limit=3` probe as one of the document's reads, and waited on `tr[data-act]` /
    `.eng-sub` — selectors the activities tab does not paint (`tr.row-activity` / `.eng-viewbar` do); then 45/46 on
    a probe check that matched the word "limit" and so caught the shell's `/api/enterprise/users?limit=200`. Every
    red was the harness measuring the wrong thing, and every fix is a check the leg now actually runs.
    A second round of reds came from the unit's own harnesses, and both were measured before either was edited.
    `npm test` at `36ef612c8` ran seven stages green (3262+16+12+68+71+18, zero failures) and then went **11/12 red**
    in `e2e/witness-boot.test.mjs`: the new leg serialised its report through a local, so no JSON reached
    `apps/web/e2e/artifacts/identity-resources-pool` and the CI gate would have had no artifact to read — the write
    line was fixed, the rule was not. The chain then ran whole at `267da64b2`: **3262+16+12+68+71+18+12+3+14+14 =
    3490 tests, 3490 pass, 0 fail**, exit 0 (`D:/Temp/u21/npm-test-final.log`), the totals read off the log's own
    `ℹ tests/pass/fail` lines and summed by hand rather than taken from a glance at the tail. The same change then invalidated a claim the *older* legs carry:
    `runIdentityEnterpriseJourney` compares the served `BOUND_ENVIRONMENTS` against a literal that named five ids, so
    on a booted preview the six legs came back **5/6 green** with
    `ASSERTION_FAILED: the browser's own bound list must be the five visual identities:
    ["enterprise","scenario","reports","assistant","workbench","resources"]` (`D:/Temp/u21/legs-red.log`, while the
    other five legs stayed green — the red belonged to that one claim). The leg now reads the six-id set *and* asks
    the served module the tab question — `surfaceMode` for `engineering:resources`, `:activities`, `:summary`, plus
    the environment's own mode — so six ids cannot be mistaken for six environments; re-run **6/6 green**
    (`D:/Temp/u21/legs-green.log`), and the routing file grew a pin for both halves (37 passed) that refuses the
    phrase the leg retired.

    Coordinates: this unit inserts lines above most of the map's cites, so the 34 claimed coordinates in the map, the
    suite banners, the python pins and `source.js`'s own comments were re-measured against HEAD and re-pointed
    (`D:/Temp/u21/drift.py`, `drift2.py`, `repoint.py`, checked both-ends by `verify_repoint.py`); one span was
    corrected *after* the first re-point, because a cite that opens on `}` must take the offset of the fingerprinted
    line rather than of the brace. The re-verified coordinates are `source.js:53→59`, `56→62`, `127→133`, `635→654`,
    `659→678`, `706→725`, `711→730`, `718→737`, `719→738`, `1724→1743`, `2235→2254`, `2333-2419→2352-2438`,
    `2430→2449`, `2450-2457→2469-2476`, `i18n.js:844→772`, `740→778`, `938→976`, `app.js:2737-3071→3079-3083`,
    `3193-3206→3205-3218`, `3319→3326`, and the six suite ranges in §4, each shifted by five lines. `i18n.js:144`,
    `i18n.js:145`, `i18n.js:151`, `screens-core.js:20`, `screens-core.js:261`, `screens-other.js:43`,
    `screens-other.js:61`, `screens-other.js:737`, `data.js:311`, `app.js:11` and `source.js:19` were re-checked and
    did not move. The leg correction then inserted 27 lines into `preview-e2e.mjs`, so the 7 coordinates this map
    cites inside that file were re-measured the same way (`preview-e2e.mjs:5057→5084`, `:7161→7187`,
    `:5357-5384→5384-5411`, `:4713→4740`, `:5096→5123`, `:6709→6736`, `:6742→6769`) and each verified at both ends.
    `D:/Temp/u21/drift3.py` read all 183 `preview-e2e.mjs:NN` cites in the repository against HEAD for the same
    question: 109 still resolve, 71 move with this unit, 3 were already false at the head this branch was cut from.
    The other 66 are left to their owners and counted here rather than silently rewritten — 42 in
    `docs/workspace/` evidence and audit records, which are transcripts of the head they were written at, 11 in other
    lines' `apps/web/e2e` harness comments, and 13 in `docs/qa`, `docs/audit`, `docs/governance`, `docs/deploy`.
    What stays open. Only reads: `p6/resources` carries no rates, no capacities and no notes on this composition, the
    spread route is not mounted, so demand-vs-capacity over time cannot be shown at all and this unit ships the
    refusal instead of a curve. Nothing writes; the resource write family (`POST …/p6/resources`, the modify and
    delete routes composed beside them) is untouched, so the bound tab is genuinely read-only rather than dressed as
    one. Per-project selection still comes from the workbench context, and a resource row that names an activity
    outside the loaded project is counted (`eng.resOutsidePool`) rather than linked, because the activity read is a
    different unit's surface. And the register the witness proved this against is the preview's own two projects:
    the census of 40 rows is that seeded pool, not a customer's, so "40" is a measurement of this runtime's answer
    and not a promise about any other.
22. **The Engineering activities tab reads the schedule, its nodes and its network, and the binding stops at that
    tab.** Item 21 built the tab boundary; this unit is the second surface that crosses it. `BOUND_ENVIRONMENTS`
    (`source.js:34`) gains `activities` — a seventh *data id*, not a seventh environment, and the bridge's card list
    still names five — while `BOUND_TABS` (`source.js:580` then, `:584` here) read `{ engineering: ["resources", "activities"] }`
    and `surfaceMode(environment, tab)` (`source.js:586-589`) still answers `MODE_SAMPLE` for Engineering itself.
    The shell hands the tab over: `screens-eng.js:50` dispatches `sub === "activities"` to `renderActivities(state)`
    and leaves `renderScheduleWorkspace` to the gantt route alone (`screens-eng.js:59` at that head; item 25 bound it), the dock and the mobile
    drawer that speak of an authored `A100` by id were restricted to the sample routes (`screens-eng.js:51-52`; `:43-44` after item 25), and
    the authored filter strip is removed from the bound tab (`screens-eng.js:228`, constant deleted by item 25) because a control that filters
    rows the tab no longer prints is a control that lies. The tab's count is now the read's: `screens-eng.js:92-93`
    prints nothing until `activitiesState().status === "ready"` and then the answered row count, replacing
    `activities.length` — the seventeen rows of `data.js:102` that the chip used to advertise. `app.js` carries the
    view: the import at `:28`, the vocabularies at `:133-134` above the sessionStorage restore at `:184-190` (item
    21's temporal-dead-zone lesson, re-applied before it could be re-learned), the persistence field at `:229`, the
    click handlers at `:1604-1618`, the mode and section actions at `:2546-2547`, the environment switcher's target
    at `:324-325`, the read trigger at `:3134`, and the chip at `:335` — which is why the same browser session showed
    "LIVE CUBI READS · READ-ONLY · NO WRITE PATH FROM HERE" on Activities and "DESIGN PROTOTYPE · SYNTHETIC DEMO
    DATA · NOT PRODUCTION" on the gantt route beside it, with zero bound rows counted there; item 25 bound that tab.
    **What was wrong here before this unit changed anything.** The tab shipped a claim about the runtime, and the
    runtime disagreed with it. `renderActivities` framed `/p6/relationships` as unreachable and printed
    `SOURCE_UNREACHABLE` on the logic card; the booted preview answers that address **200** with **238** edges under
    `p6-relationship-api.v1`. The route is composed whenever the runtime is handed a relationship repository
    (`http/production_composition.py:2480-2488`, kwarg `p6_relationship_api=` at :2637) and the preview hands it one
    (`preview/runtime.py:3204`), so the card was inventing a refusal over the answer it had just read. The fixture
    suite never caught it because no fixture had ever served a 200 relationship payload — `identity-source.test.mjs`
    stayed **79/79** green while its own screen was wrong (`D:/Temp/u22/binding-red-1.log`); flipping the fixture
    default made the same suite go **77 pass / 2 fail** (`binding-red-2.log`) and the two reds became the assertions
    that now hold the fold. The fabrication was removed rather than relabelled: no `SOURCE_UNREACHABLE` literal
    survives anywhere in `renderActivities`, which is pinned by refusing the string inside the function's own slice.
    Two sentences in the copy were wrong the same way and were measured red before they were rewritten. The
    write-lock tooltip said insert/split/delete "would post to /p6/activity-operations, which this preview composes":
    nothing on this tab calls that address, and the only measurement available is that a *GET* there is refused by
    name (`AT-ROUTES-activity-operations-refused-to-a-get`, 404 `ROUTE_NOT_FOUND`), which says nothing about the
    POST — so the sentence claimed a composition it had never seen and quoted a status code on a surface that had
    not read yet, the second of which `identity-source.test.mjs` already forbids for the pending paint. The pin
    caught it at **38 passed / 1 failed** (`D:/Temp/u22/writes-red-1.log`) for the composition claim; the first
    correction over-corrected by printing `404 ROUTE_NOT_FOUND` in the tooltip, which the same pin caught at
    **39 / 1** (`writes-red-2.log`) and `identity-source.test.mjs` at **80 / 2**, and the sentence now claims only
    what the tab does. The two gap sentences promised "composed reads" for calendars, activity codes and UDFs and
    named an "Activity Usage" route; this backend has a calendar-usage API (`preview/runtime.py:3251`) and a codes
    route (`http/project_lifecycle_routes.py:11027`) and no activity-usage route at all, so both sentences now say
    that these are reads of their own which this tab spends none of — a statement about the tab, verifiable against
    its own four-address census, instead of a statement about a runtime this unit did not probe.
    The reads, measured on the served composition at the head this unit's code carries, `96f55059d` (the leg
    stamps its own `gitHead` and `testedCodeSha` with it), against the preview's register — every figure in this
    paragraph is read off `apps/web/e2e/artifacts/identity-activities-tab.json`, not transcribed from a screen:
    `GET …/p6/activities` answers
    200 with **180** rows under `p6-activity-master-api.v1`, naming twenty-five members per row; `GET …/p6/wbs` 200
    with **129** nodes under `p6-wbs-master-api.v1`; `GET …/p6/relationships` 200 with **238** edges whose members
    are exactly `lag_unit, lag_value, predecessor_id, record_revision, relationship_id, relationship_type,
    successor_id`, typed **FF 30 · FS 143 · SS 65**, of which **59** carry a non-zero lag and **0** omit the lag
    member; `GET …/p6/layouts` answers **404 `ROUTE_NOT_FOUND`** because the composed address is
    `…/p6/layouts/{scope}/{view_id}` and no activity answer carries a view id to ask with; `GET …/p6/activity-operations`
    the same; `?limit=3` still answers all 180 rows, so the resolver asks for none.
    The resolver (`source.js:3205-3330`, driven from `runActivities` at `:3333`) spends exactly those four reads
    (`:3341-3346`, enumerated as a list rather than asserted one at a time by the pin) and no fifth. The schedule is
    the spine: its refusal blocks the screen (`:3349`) and a schedule on an unknown contract blocks it too
    (`:3350-3352`). Node codes come from the node read, never from the activity row (`:3208-3219`) — an id under a
    heading that says "code" would be this screen's invention — and a row whose `wbs_id` the node read did not list
    is printed after the tree and counted (`activitiesWithoutWbsNode`, 0 on this runtime). Edges are folded only when
    the relationship read answered *and* its contract is the one the fold was written for (`:3229-3230`); an end the
    schedule did not answer is named beside its id and counted (`linksWithoutActivity`, 0) rather than dropped. The
    answer's optional fields are census-counted over twelve names (`ACTIVITY_CARRIED_FIELDS` at `:3105-3107`):
    `name`, `status_code`, `duration_unit`, `wbs_id` and `original_duration` carry on 180 rows each, `actual_start`
    on 138 and `actual_finish` on 136, while `short_name`, `cost_account_id`, `primary_resource_id`,
    `suspend_date`, `resume_date` carry on **none**, so the screen prints "not carried" rather than a dash a reader
    could mistake for a zero. `dataDate` is published `null` because the activity envelope sends no `data_date`.
    Four frames state four answers (`:3312-3328`): `activities`, `wbs` and `logic` are ready on what arrived, and
    `layout` is blocked — with the route's own code when the route refused (`refusalOf` at `:3194`) and
    `LAYOUT_NOT_BOUND` when it answered with a shape this screen does not apply (`:3310`).
    The screen (`screens-core.js:1043-1302`) prints served ids and names, labels its computed columns as computed
    here, and gives the witness addresses rather than prose: the logic card is `[data-act-logic]` with
    `data-act-links`, `data-act-logic-status` and `data-act-edges` (`:1209-1211`), each printed edge is
    `[data-act-link]` carrying `data-dir`, `data-type`, `data-end`, `data-missing` (`:1195-1196`), the selected
    activity's panel is `[data-act-panel]` (`:1276`), and the read census is `[data-act-provenance]` (`:1288`), so
    the leg compares the DOM against the route JSON it fetched in the same session instead of trusting a caption.
    A refusal is a card with the route's own code, status, retryable and message key inside it (`:1166-1182`), not
    an empty table. Nothing writes: three controls are `disabled` with a reason (`:1253-1255`), and the whole
    document's load census is `['/p6/activities', '/p6/wbs', '/p6/relationships', '/p6/layouts']` with no POST in
    it. `resBook` (`screens-core.js:829`) and the duplicate `renderEngineering` (`screens-core.js:311`, whose nav
    still hard-codes `<span class="count">17</span>` at `:343`) are unreachable from this renderer — `app.js:14`
    imports the Engineering renderer from `screens-eng.js`, not from this file — and are counted below rather than
    quietly deleted, because a dead twin that prints a literal 17 is the exact thing a future reader will trust.
    Gates. Fourteen cases in `apps/web/identity-source.test.mjs:2876-3329`, written after the suite had proved it
    could not see the defect — 79/79 with the fabricated refusal still on the card, 77/2 the moment the fixture
    served the 200 network the runtime really answers, 80/2 when the copy corrections invalidated two assertions of
    its own, and 82/82 at the head this item describes;
    `tests/test_identity_environment_routing.py` at 39 passed / 1 failed before the served-network pin landed and
    40 after, twice more red on the copy corrections, and 41 at the head this item describes — the extra case being
    the pin on this leg's own shape, `test_served_activities_witness_reads_the_routes_and_frames_it_claims`, which
    fails if the witness stops reading the four routes, stops naming the head it read them at, or starts trusting a
    `dataset` camel-case the screen never paints; and the booted
    leg `apps/web/e2e/identity-activities-tab.mjs` — **99/99 checks over 14 scenarios**, after an aborted first run
    on a worktree with no built `dist` and three measured reds on the way (63/71 `activities-leg-2.log`, 84/88
    `activities-leg-3.log`, 91/97 `activities-leg-4.log`). Every one of those reds was the harness measuring the
    wrong thing: it read `dataset.actDir` where the screen paints `data-dir`, evaluated its cell probe without
    `awaitPromise`, and waited on a repaint that never came because the reload it performed is not the reload a
    visitor gets. The last of those three is a finding, not a fix, and is recorded below.
    Coordinates: this unit's insertions sit above most of the cites the older items carry, so each was re-measured
    against HEAD on this tree (`D:/Temp/u22/drift.py`, content checked at both ends rather than shifted by an
    assumed offset). In `app.js`: `287→313`, `3067-3071→3140-3144`, `3079-3083→3152-3156`, `3205-3218→3284-3297`,
    `3326→3407`. In `i18n.js`: `734→832`, `772→870`, `778→876`, `976→1074` — 19 cites into that file in the
    repository, 10 still true, 9 moved, none already false; the moved ones include two in
    `tests/test_identity_environment_routing.py:1460` and two in `identity-source.test.mjs:2380`/`:2383`, all
    re-pointed. In `apps/web/identity-source.test.mjs`: `1972→1976`, `2099→2103`, `2246→2250`, `2300→2304`,
    `2360→2364`, `2511→2515`, and item 21's own block `2613-2862→2617-2869`, whose lower edge moves by seven rather
    than four because this unit extended a case inside it. `preview-e2e.mjs` grew one line net at this head — eleven
    lines added, ten removed, every hunk inside `runIdentityEnterpriseJourney` at `:2282-2321` — so the six cites this map
    carries inside it move by one (`:5084→5085`, `:5384-5411→5385-5412`, `:4740→4741`, `:5057…5084`, `:6769→6770`,
    `:6736→6737`), as do the seven target numbers item 21 recorded in its own coordinate paragraph and the one cite
    at `source.js:3069` (`:6265→6266`), and all are re-pointed here. A census of every `preview-e2e.mjs:NN` in the
    repository — 185 of them — answers the same question for the rest: 119 still resolve, 60 move with this unit, 6
    were already false at the head this branch was cut from. The 60 are counted rather than silently rewritten: 30
    in `docs/workspace` evidence and transcripts, which record the head they were written at, 11 in other legs' own
    harness comments, 4 in `docs/audit`, 3 in `docs/deploy`, 3 in `docs/qa`, 2 in `docs/governance`, and the 6 above
    that this map owns. Read again at this head, after the re-point and the rebase onto `fe23e4fff`, the census of the
    same 185 cites leaves 181 pointing at a line that exists and carries content and 4 that do not. (At this head the
    driver's two sides are the same commit, so that run measures the coordinates, not the content: the content
    comparison is the 119/60/6 split just described.) Of the four, one is
    `apps/web/e2e/admin-currencies-rail-v26.mjs:224` → `:2190`, a blank line at the cut base, at
    `fe23e4fff` and here, so it was false before this unit and stays this line's finding to report rather than fix.
    The other three are the `sc26-blind-cite-anchoring-2026-12-14` outputs → `:9062`, three of the counted 60: that
    line held the `// Typed calculation options` comment at the cut base and sits at `:9063` now, which is what
    `drift.py` reported as a move and this unit deliberately leaves unrewritten in evidence that names its own head.
    Two of the six stale at the cut base (`:4977`, `:8715`) carry content again at this head — main advanced between
    them, not this unit. `source.js` and `screens-core.js` needed no re-point at all (40 and 11 cites, 39 and 11
    true); the single stale statement into `source.js` was `:578` itself, and it is stale because its *content*
    changed here — the line item 21 quoted as `{ engineering: ["resources"] }` now also names `activities` — which is
    why item 21's sentence is left standing as what that unit shipped and the correction is made here rather than
    back there.
    What stays open. **A reload of a path-shaped identity address does not return the tab.** The leg seeded the
    stored window, reloaded `…/identity/workbench?project=…#/engineering/activities`, and came back on
    `#/workbench` with zero rows (`reload_href` → `reload_snap` in the report) — not because the restore is broken
    but because `identity/bridge.js:153-163` derives the environment from the *pathname* and writes the hash from it
    (`:161`), so on a path-shaped address the path always wins over the fragment the visitor left. The window does
    survive where the address carries no environment in its path: a fresh load of `…/identity/?project=…
    #/engineering/activities` came back with 180 rows, the mode, the section and the same selected activity, which is
    the half the leg now witnesses (`AT-RELOAD-*`). Fixing the path-wins rule belongs to the bridge, not to this
    tab, and this unit ships the measurement instead of an untested change to a file four other legs depend on.
    The WBS fold is joined on `wbsRead.ok` only (`source.js:3207`), where the relationship fold also checks its
    contract (`:3229`); a mismatched node answer therefore still paints ids, with `CONTRACT_MISMATCH` on its own
    frame (`:3323`) — `activityNodeRecord` reads named members, so an alien payload yields nulls rather than
    garbage, and the asymmetry is registered here instead of being changed without a leg to prove the change.
    Saved layouts are not applied: the read that would carry them needs a `view_id` this answer does not name, so the
    card states the platform's refusal and the column set stays this screen's. Float, the critical path and any
    CPM arithmetic stay out of the tab: the edges are printed as answered and the scheduler is not re-implemented
    here. And as with item 21, the 180 rows, 129 nodes and 238 edges are the preview's own seeded register — a
    measurement of this runtime's answer, not a promise about a customer's.
23. **The Engineering wbs tab reads the hierarchy the platform answers, and the binding stops at that tab.**
    Item 21 built the tab boundary and item 22 crossed it twice; this unit is the third surface inside the same
    environment. `BOUND_ENVIRONMENTS` (`source.js:34`) gains `wbs` — an eighth *data id*, not an eighth
    environment, and the bridge's card list still names five — while `BOUND_TABS` (`source.js:580` then, `:584` here) read
    `{ engineering: ["resources", "activities", "wbs"] }` and `surfaceMode` (`source.js:586-589`) is the only
    place that turns the register into a per-tab answer, so Engineering itself stays `MODE_SAMPLE` and seven of
    its ten tabs (`screens-eng.js:17-27`) are still the prototype's. The shell hands the tab over
    (`screens-eng.js:49`), the sample-surface rule narrows from `["gantt", "wbs"].includes(sub)` to
    `sub === "gantt"` (`screens-eng.js:228` there; item 25 deleted the constant) so the toolbar that filters an authored schedule cannot appear on a
    bound screen, the chip counts the read (`screens-eng.js:92-102`, its `wbs` arm at `:94-95` printing no
    number at all until `wbsState().status === "ready"`, then `wbsView().nodes.length`), and `app.js` carries the
    window: the import
    at `:29`, `WBS_MODES` at `:138` above the sessionStorage restore at `:195-199` — item 21's
    temporal-dead-zone lesson, re-applied before it could be re-learned — the persisted field at `:230`, the
    row hit at `:2465`, the mode action at `:2549`, the forced read on a retry at `:2731`, the filter
    input at `:2917` and the read trigger at `:3135`.
    **What was wrong here before this unit changed anything.** The tab read nothing. On the head this branch was
    cut from, `screens-eng.js:49` dispatched `sub === "wbs"` to `renderWbsExplorer`, which folded the authored
    `wbsNodes` of `data.js` through `computeSchedule` (`cpm.js`) and printed the result: a hierarchy whose
    shape came from a JavaScript calculation, codes like `1.COM` that happen to exist in the real register
    only by luck, a per-node activity count that was `r.count` from the sample model, and columns for a start
    date, a finish date, a float and a cost — four fields `/p6/wbs` does not answer, since its node DTO carries
    exactly `code, name, parent_kind, parent_wbs_id, percent_complete, percent_complete_technique,
    record_revision, sequence_number, status, wbs_id`. Worse, that screen offered a live write control:
    `<button … data-action="add-wbs">`, handled at `app.js:2634` by `wbsDialog(null, null)`, on a document whose
    own status line says *no write path from here*. The dialogs and `toggle-wbs` stayed where the sample routes
    then needed them (the gantt tree at `screens-eng.js:384, 458, 653`, deleted by item 25) and are simply no longer what the
    bound tab prints, which is the difference this unit is able to claim because its witness counts the write
    actions on the painted page and finds only the two mode buttons.
    The reads, measured on the served composition against every project the register answers
    (`D:/Temp/u23/probe-live.log`, taken at `317b54142`, the head this unit's code sits on): `GET …/p6/wbs`
    answers 200 with the envelope's exactly two top members `contract_version, wbs_nodes` under
    `p6-wbs-master-api.v1` — **145** nodes for `CUBI-REF-003`, **129** for `CUBI-REF-001`, **7** for
    `preview-rps-01`, **3** for `preview-nse-02` — and every node row is a five-member DTO
    (`contract_version, kind, milestones, scope, wbs`) carrying the ten named fields above, so the fold has no
    optional-member census to make. `GET …/p6/activities` answers 200 under `p6-activity-master-api.v1` with
    180 / 180 / 14 / 6 rows, of which 54 / 48 / 6 / 2 distinct `wbs_id` values appear, and **zero** rows name a
    node the hierarchy read did not list. The register's own shape is uniform and narrow: `parent_kind` is
    `project` on exactly one node per project and `wbs` on every other, `status` is `planned` on all
    145 / 129 / 7 / 3 nodes, `percent_complete_technique` is `activities` everywhere, `percent_complete` is
    carried on every row and is **null** on every row (0/145, 0/129, 0/7, 0/3 non-null), `milestones` is carried
    on every row and is empty on every row (non-empty 0), one root, no orphan parents, depth 3 on the two
    reference projects and 1 on the two preview ones. Codes are *not* unique — `preview-rps-01` answers
    `1, 1, 2, 3, 4, 5, 6` and `preview-nse-02` answers `1, ۱, ۲` — which is why the tree keys on `wbs_id` and
    prints the code as an answered label rather than an identity. Two addresses the tab does not spend do
    answer, and the leg spends them as probes: `GET …/p6/wbs/{wbs_id}` returns 200 with `kind: "p6_wbs_master"`
    and the row's own scope, and `GET …/p6/wbs/{wbs_id}/milestones` returns 200 with
    `kind: "p6_wbs_milestones"` and an echoed `wbs_id` (`WBS-CUBI-REF-003`, `WBS-RPS-ROOT`, `WBS-NSE-ROOT`), so
    the empty milestone column is the register's answer and not a missing route — the sentence the gaps card
    prints. The write family composes on this runtime (`POST …/p6/wbs` answers 201,
    `http/project_lifecycle_routes.py:4876-4884`), and that is stated on the card as a fact about the platform
    beside a count of what this tab sent: zero. Nothing in this unit sends it; the leg refuses a POST out of
    its own source (`method: "POST"` appears nowhere in `identity-wbs-tree.mjs`).
    The resolver (`source.js:3470-3725`, driven from `runWbs` at `:3642`) spends exactly those two reads
    (`:3650-3653`, enumerated as a list by the pin so a third address cannot join quietly). The node read is the
    spine: its refusal blocks the tab (`:3654`) and a node answer on an unknown contract blocks it too
    (`:3655-3657`). The schedule is a join: `countsAnswered: scheduleRows !== null` (`:3596`) and a node with no
    activity under it keeps a served `0` while an unanswered schedule keeps `null` (`:3568`), so "no activities"
    and "not counted" are different words on the page. The hierarchy is the answer's `parent_wbs_id` links and
    its own row order (`:3511-3521`), never a code split — `1.COM` and `1.CON` are siblings whose prefix means
    nothing to the platform, and `preview-rps-01`'s duplicate `1` would merge two nodes into one branch. Depth is
    walked with a seen-set (`:3529-3538`) because a chain that loops is a register to print, not to recurse into;
    a node no root reaches is appended, flagged `detached`, and counted in `detachedNodes` (`:3541-3549`) rather
    than dropped, and `duplicateIds` (`:3607`) keeps a repeated `wbs_id` from being a silent `Map` overwrite.
    `percent` keeps the answered value including `null` (`:3495`) and `milestoneRows` distinguishes an empty
    member from an absent one (`:3484`, `milestonesCarried` at `:3612`) — the two coercions this tab's own
    history makes expensive, since a `?? 0` would print a completion the platform declined and a dropped member
    would print a route change as a fact about the project.
    The screen (`screens-core.js:1312-1498`) gives a witness addresses rather than prose: the table is
    `[data-wbs-tree]` with `data-wbs-mode`, `data-wbs-nodes`, `data-wbs-roots`, `data-wbs-depth`
    (`:1411-1413`), each row is `tr.wbs-row[data-wbs]` carrying `data-id`, `data-depth`, `data-parent-kind`,
    `data-status`, `data-detached`, `data-orphan`, `data-selected` (`:1343-1345`) with the code alone in its own
    `.pkg-code` span (`:1346`), the selected node's panel is `[data-wbs-panel]` (`:1430`), the join census is
    `[data-wbs-counts][data-wbs-answered]` with `[data-wbs-count-census]` (`:1437-1441`), the shape sentence is
    `[data-wbs-shape]` (`:1421`), the status and technique censuses are `[data-wbs-tally]` (`:1452`), the read
    census is `[data-wbs-provenance]` (`:1484`) and the open questions are `[data-wbs-open]` (`:1494`). Eleven
    header cells, none of them a start, finish, cost, baseline or roll-up (`:1414-1418`); those four fields are
    a gaps card that says *not answered* in words (`:1460-1465`). Three write controls are `disabled` with a
    reason (`:1399-1401`), the milestone address is named with its path parameter (`:1472`) rather than a filled
    id, and `{wbs_id}` never reaches the page.
    Gates. Fifteen cases in `apps/web/identity-source.test.mjs` — the register list at `:380-399`, the
    tab-boundary case at `:2687`, the activities case at `:3006` whose sibling loop is `:3015-3017`, and fourteen
    new cases at `:3437-3770` in the region that opens at `:3329` — written after the suite had proved it could
    not see the defect: **82 cases, 79 pass / 3 fail** with the widening applied and the old expectations
    untouched (`D:/Temp/u23/red1-identity-source.log`: *every visual identity is bound…*, *the resources and
    activities tabs of engineering are bound…*, *the activities tab is bound as a data id…*), against **82/82**
    on the base commit before any of this unit's code (`base-identity-source.log`). The new cases were committed
    before the resolver could satisfy them, so the walk to green is four measured runs rather than one: **96 pass
    / 93 / 3** (the answered-order assertion at `:3483`, the milestone-member count at `:3543`, and a served
    orphan row the screen did not paint yet, `identity-source.test.mjs:3644`), **96/94/2** (the status tally the fold did not build,
    `:3492`, and the panel's percentage line, `:3661`), **96/95/1**, then **96 pass / 0 fail in 4431 ms**
    (`green1…green4-identity-source.log`). The third of those was this unit's fixture rather than its code: the
    two nodes that share a code were built with the very parent link the assertion asked not to hold, so
    `assert.notEqual` compared `'WBS-01'` with `'WBS-01'`, and the case now tests the node one link lower — the
    uncle a code split would have got wrong (`:3497-3498`). Seven falsifications were then planted, one at a
    time, by `D:/Temp/u23/battery.py`: **7 defects, 7 caught** — a detached walk
    that emits a looping node twice (96/91/5), a null percentage coerced to `0` (96/94/2), a Start column added
    back to the served table (96/95/1), the tab unbound from `BOUND_TABS` (96/93/3), the empty-state sentence
    dropped from the English bundle (96/94/2), the node contract left unchecked (96/95/1), and a third read the
    tab was not written for (96/95/1) — each restore verified byte-for-byte by sha256 and the suite green again
    after every one of them (`plant-D1.log` … `plant-D7.log`). A second battery then attacked the guards this unit
    added last rather than the unit's own suite — seven plants by `D:/Temp/u23/p-battery.py`, each measured against
    `tests/test_identity_environment_routing.py`: a row's depth read off a dataset key the element does not carry
    (1 failed / 43 passed), a third address joining the leg's probe pair (1/43), the load census taken after the
    probes instead of at paint (1/43), one of the two milestone probes dropped (1/43), a refusal this leg never
    measured written into its expected list (1/43), the tab unbound from `BOUND_TABS` (2/42 — the resources leg
    pins the same literal), and one served fact deleted from this item (1/43). **7 plants, 7 caught**, each restore
    byte-exact by sha256 and the suite green again after every one of them
    (`plantp-P1.log` … `plantp-P7.log`).
    `tests/test_identity_environment_routing.py`: **39 passed / 2 failed** the moment `source.js` was widened
    and before any pin moved (`D:/Temp/u23/routing-1.log`: the bound-list literal at `:420`/`:426` and the tab-list
    pin at `:1485`), **41** with the three register pins corrected and the enterprise leg brought along,
    and **44** at the head this item describes — the three new cases being
    `test_wbs_tab_reads_the_served_hierarchy_and_prints_only_served_values`, which refuses a code-split tree,
    a `?? 0` percentage and a twelfth column; `test_the_bound_wbs_copy_is_translated_in_both_bundles`, which
    walks 71 keys and refuses a sentence asking for a variable its call site does not send; and
    `test_served_wbs_witness_reads_the_routes_and_frames_it_claims`, the pin on this unit's own leg. That last
    one now also holds the enterprise leg to the module: `runIdentityEnterpriseJourney` writes the bound set
    into a literal, so the pin compares that literal against `BOUND_ENVIRONMENTS` as `source.js` ships it
    instead of trusting a third copy of the same list. `node --test e2e/witness-boot.test.mjs` **12 pass / 0
    fail**: the leg joins the corpus by importing the shared harness and stamping its report before it releases.
    The leg itself is `apps/web/e2e/identity-wbs-tree.mjs` — **125 checks over 14 `WB-*` scenarios**, its
    in-page code statically measured at 27 evaluated blocks, all parsing, none carrying a collapsed escape
    (`D:/Temp/u23/leg-eval-syntax.mjs`), and it recomputes the fold out of the route JSON instead of calling
    `buildWbsView`, so the harness is allowed to disagree with the screen. Its served run was owed at that head —
    a booted preview plus Chrome did not fit in the 1.8 GB this host had free while those gates ran, and a
    contention-induced red enters the ledger as a product failure, so the number had to be measured on a quiet
    window rather than guessed at from the static pass. Item 25 collected it at head 190c357cf, after four of this
    leg's checks were found unfalsifiable and repaired: `apps/web/e2e/artifacts/identity-wbs-tree.json` answers
    **125/125 over the same 14 `WB-*` scenarios** with `gitHead`, `head` and `testedCodeSha` all
    `190c357cfdaac7de8cf64f1151fdfa192ea8e2fe` (`started_at` 16:48:43Z, `D:/Temp/u26/boot-legs-25b.log`). The 121/125
    the first booted run answered was a finding about the harness, not about the runtime.
    Coordinates: this unit moves lines in seven of the files the older items point into — `source.js` +304,
    `screens-core.js` +196, `screens-eng.js` −45, `app.js` +51, `i18n.js` +138, `identity-source.test.mjs` +445,
    the routing suite +363, and `preview-e2e.mjs` +2 across six hunks all inside `runIdentityEnterpriseJourney`
    between `:2282` and `:2321` — so every coordinate in this map was adjudicated against the diff rather than a
    search (`D:/Temp/u23/mapcheck.py` takes, for each cite, HEAD's number, the tree's number, and the offset
    `git diff -U0` gives HEAD's line, and asks whether the cite moved exactly as far as the file did). A content
    search cannot decide this question: where a shift is uniform, HEAD's line at N and the tree's at N+k carry the
    same text, so a cite at N reads as both "already re-pointed" and "stale", and `i18n.js` carries each key twice
    while hundreds of `source.js` lines are a bare brace. The first offset pass failed in a way worth recording —
    it filled the table between hunks but not the tail below a file's last hunk header, so every cite under a
    file's final insertion was skipped silently, which is how `app.js:3078`, eight `preview-e2e.mjs` numbers and
    `i18n.js:870`/`:876`/`:1074` reached this item stale. The second slip was in the driver rather than the
    document: fourteen coordinates name the HTTP layer by its suffix (`http/project_lifecycle_routes.py:11439`),
    while the file sits at `src/construction_pm/http/project_lifecycle_routes.py`, so the first pass looked for a
    path this checkout does not have and reported all fourteen as sitting past the end of their own file. Given the
    real path they resolve where they stand, because this unit never edited that file — `:4875-4883` below is one of
    them, and it is read by hand here too: `4868` opens the `if method == "POST"` branch and `4872-4875` answer
    `201`. Measured at the head this item describes, that pass counted **149** resolvable coordinates: **66** answer at
    the number the diff gives them — 23
    written by the history pass just described (`D:/Temp/u23/apply-map-fixes.py`, on map lines `354`, `425`, `440`,
    `442`, `464`, `476`, `479`, `520`, `521`, `711`, `988`, `1024`) after the tail bug was found, the rest by the
    offset pass before it — **68** resolve where they stand (the fourteen above among them), and **13** point at code
    this unit rewrote. Nine of the
    thirteen carry the number their sentence had to name at that head: `BOUND_TABS` at `source.js:580` (map `557`, `660`,
    `:584` since item 25), `surfaceMode` at `:586-589` (map `661`), `sampleSurface` at `:227` (map `665`, deleted), the chip rule at
    `:98-99` (map `666`), the pin loop at `test_identity_environment_routing.py:1460` with
    `identity-source.test.mjs:2380` and `:2383` (map `760`), and `source.js:3069` (map `767`). Four stay where they
    are because the pointer is right and only the code at it grew: `source.js:34` twice (map `555`, `659` — the bound
    set gained `wbs`), `screens-eng.js:52` there, `:44` on this tree (map `664`, the mobile-details condition gained `wbs`) and
    `screens-core.js:14` (map `816`, the import gained `renderWbs`). Two spans were read rather than shifted: map
    `661`, where `582-585` replaces the offset's `584-588` because this unit's function body is shorter than the
    range item 22 quoted, and map `740`, which lands exactly on an insertion boundary. That a pin sees this class of
    error is measured rather than assumed: the routing suite's coordinate pin answered **1 failed / 43 passed**
    twice while the map still carried old numbers — `source.js:2352-2438` (`routing-4-mapstale.log`) and
    `i18n.js:1074` (`routing-6-i18nstale.log`), both from
    `test_the_painted_kpi_basis_states_the_denominator_the_cap_creates` — and **44 passed** after each sentence was
    corrected (`routing-5-pinfix.log`, `routing-7-green.log`). The sweep over the whole
    repository counted **122** coordinates whose target moved here: the 49 the map itself carried at the first
    pass, 7 in the routing pins, 7 in `identity-source.test.mjs`'s own case comments, 2 in `source.js`'s comments
    (`:740`, `:3069`, all re-pointed and read back — `source.js:684` does pass `allRows` and
    `preview-e2e.mjs:6274` is the figure that sentence asserts on — and 59 left exactly as written: 28 in
    `docs/workspace` evidence and transcripts, 13 in other legs' harness comments, 16 in older architecture,
    deploy, audit, qa and governance documents, each of which names the head it was written at. The routing suite
    grew 363 lines in thirteen hunks, and only one of them is above the coordinate pin: five lines insert at `:1450`,
    which is what moved that pin from `:1451` to `:1455`, and item 25's four comment lines moved it again to `:1459`, so it stays the only map number this file's growth changes,
    while fourteen go in around the enterprise leg at `:1674`–`:1703` and 344 land from `:1988` onward — the served
    WBS cases and the claims loop that reads this item back. `app.js:2633` is the coordinate that is correct and dead: it points
    where `add-wbs` is still handled, and nothing sends it any more.
    What stays open. **The booted WBS leg ran at head 190c357cf**, so the served claims in the two paragraphs
    above rest on a painted page rather than on `probe-live.log` and the scripted fixtures — the distinction item
    22's leg exists to make — and they rest there only after four of the leg's own checks were repaired, which is
    item 25's record. Seven Engineering tabs remain the prototype's at that head (`costs`,
    `progress`, `baselines`, `calendars`, `relationships`, `reports`, `gantt`), and the environment chip still
    says *design prototype* because three bound tabs did not add up to a bound environment then, and the four tabs
    the record stands at after item 25 do not add up to one now. The `…/milestones`
    answer is read and its kind is checked, but the tab does not enumerate per-node milestone rows: the
    register answers an empty list for every node, so there is nothing to print and a screen built to print it
    would be a screen no served project can falsify. `percent_complete` is null on every node this runtime
    knows, so the percentage path is exercised by a fixture that sends `"62.5"`
    (`identity-source.test.mjs:56-58`) and by nothing on the served preview; the leg therefore asserts the
    absence is *worded*, never that a number is printed. The authoring path survives where the sample needs it:
    the node menu (`app.js:1523-1538`) offers `wbs-add`, `wbs-edit` and `wbs-delete` to `:2439-2441`, and it opens
    only from `data-ctx-node`, whose sole emitter was `screens-eng.js:383`. Item 25 deleted the sample gantt row
    that carried it, so `add-wbs` at `app.js:2634` and `toggle-wbs` at `:2489` are handlers with no sender anywhere in the
    repository — dead code this unit exposed rather than created, and the next unit to touch `app.js` should
    remove it. `eng.wbsSummary` is a dictionary key
    with no reader, and it had none before this unit either (`identity-source.test.mjs:3775-3777` counts it
    among the orphans at the cut base rather than claiming this unit made it). And as with items 21 and 22, the
    145 nodes, 180 rows and 54 joined ids are this preview's own seeded register: a measurement of what the
    platform answers, not a promise about a customer's project.
    Then main moved under this item. `origin/main` went from `317b54142` to `94b776b56` while this branch was open,
    and that merge alone grows `source.js` by 301 lines (one pure insertion after `:2074`), `project_lifecycle_routes.py`
    by 201, `screens-other.js` by 98 net, `i18n.js` by 34, `app.js` by 23, `production_composition.py` by 37 and
    `preview-e2e.mjs` by 20 net. The branch was rebased onto it and the rebased tree is `90bea9ac3`, identical to what
    `git merge-tree --write-tree` previews for the same two commits, so nothing was resolved silently. Every coordinate
    above is a position in one of those files, so all of them were re-measured: `D:/Temp/u24/carry.py` built a
    per-file old-line -> new-line table from `git diff -U0 4b8450d14 8fddb7e55` and rewrote **58** numbers across **44**
    map lines, holding the 123 the table leaves alone and skipping 8 arrow pairs.
    That pass had a hole that is this document's own shape: it took a coordinate's file from the line the cite sits on,
    while these paragraphs run sentences across wrapped lines, so a bare cite two lines under the `source.js` sentence
    that owns it had no owner and stayed where it was. `D:/Temp/u24/residual.py` walks the map by paragraph instead — 290
    coordinates where a per-line owner sees 181 — and pairs every one with the same coordinate at `8fddb7e55`. Reading
    the carried file cannot settle it: inside a region that shifted uniformly a stale cite lands on real neighbouring
    code and looks consistent both ways, so the verdict comes from history and a fix is written only when the cited
    line is the same line of code in both trees. Second pass: **66** strays on 31 lines, **64** written. Two were held
    instead: `:5057…5084` on map `765` is an arrow pair in an ellipsis spelling the first rule did not know, and
    `refusalOf` at `:2887` (map `725`) was never a carry miss — the origin audit reads `4b8450d14` too and finds that
    line blank there with the function at `2889`, so the sentence sat two lines low before main moved, and it is
    corrected to `:3190` rather than carried.
    The audit caught a mis-attribution no amount of carrying would have fixed and five quotations it would have
    falsified. `data.js:6-10` is not a range in `data.js`, whose line 6 is blank in both trees, but the bound screen's
    `data.js` import block — `screens-core.js:6-10` — and is re-worded where section 5 lists the sample-module
    imports. Six numbers in the two paragraphs above quote a log line or a document state rather than a position:
    `source.js:2352-2438` and `i18n.js:1074` are what `routing-4-mapstale.log` and `routing-6-i18nstale.log` print, and
    `apps/web/identity/assets/js/app.js:3407`, `i18n.js:870`/`:876`/`:1074` are the numbers as this item received them; the first pass moved all of
    them by their file's growth and they are back where the evidence has them. Item 22's `:9062`/`:9063` pair is held
    by the same rule and says so in its own words.
    Coordinates written inside code and tests moved the same way. `comment-sweep.py` printed **18** cites on 13 lines
    across the WBS witness header, four `source.js` comments, three `identity-source.test.mjs` comments and the routing
    pin's twelve literals; `repoint.py` rewrote them as 15 anchored edits plus **2** the map's first pass could not see
    — a cite sharing its line with an arrow pair, and a bare pair whose owner is named without a colon — **17**
    edits across **5** files, each logged with before/after sha256 and its CRLF count. `quote-sweep.py` then hunts the
    shape all of those miss: a number stored without its colon, as the claims leg keeps `"4862-4870"`. It reported 8
    candidates and one real hit, now `"4868-4876"` beside the two route claims and the `source.js` comment naming the
    same span; the other seven are the already-re-pointed ends of the pin tuple read a second time, a millisecond
    figure, and a comment that pairs two pre-rebase numbers, which now names its head instead of moving. Re-gated on
    the carried tree the coordinate pin answered **1 failed / 43 passed** on `source.js:2354-2440` before the pin was
    re-pointed (`D:/Temp/u24/carry-1-routing.log`); every count after the re-point belongs to the head named in this
    item's PR record. On that tree the pin leg came back **44 passed** and the node suite **96 tests / 96 pass /
    0 fail** (`D:/Temp/u24/carry-2-identity-source.log`). `drift.py` finds **0** moved cites in the files this unit
    opened beside **7** lines whose own digits the re-point rewrote, and `resolve.py` — skipping the five held lines
    and this record — reads **222** located coordinates, **221** resolving on text and **7** basenames it cannot
    place uniquely. One cite lands nowhere: item 21 ends a range on line 3050 of `source.js`, blank there as blank at
    `:2753` before the carry, and stays a registered limitation rather than a nudge onto a neighbouring line.

24. **A fixture coincidence in the Reports rollup test is closed, so the assertion names one derivation.**
    `identity-source.test.mjs:230` built the `/p6/wbs` answer whose root node was named `"Northwind Rail"`, while
    `data.js:11` and `:269` name the sample project "Northwind Rail Extension — Phase 2" — a title
    `source.js:19` imports into the very module this test drives. The expectation there, at
    `identity-source.test.mjs:816`, was correct but not exclusive: it held because the join reads the master
    node, and it would have kept holding if a later join labelled rollups from the project the register
    describes, since that label starts with the same words.
    The product is not at fault and was not touched — `source.js:1277` takes the label off
    `index.get(row.wbs_id)`, the master read's own map — so this unit moves the fixture: the served root is now
    `"Corridor master package"`, a string `git grep` finds on no line anywhere at `94b776b56` nor at `04e2cc63f`;
    The test follows it at `identity-source.test.mjs:816`, and `:818` names the title the rollup must not wear.
    Five readings, all re-measured on the rebased tree by `D:/Temp/u25/witness-2905.py`, one node process at a time,
    each leg asking for a free host before it starts. Baseline `rb-base.log`: **96 tests / 96 pass / 0 fail** on
    main's own file (3762 lines, working sha256 `865139745230a851…`). Plant, the fixture line only, `rb-plant.log`:
    **96 / 95 / 1** — the one case is *rollup rows are named by the WBS master, and unnamed ones stay identifiers*,
    with `actual: 'Corridor master package'`, `expected: 'Northwind Rail'`, `operator: 'strictEqual'`, which is the
    premise measured rather than argued. Fix `rb-fix.log`: **96 / 96 / 0**. The suite is fourteen cases larger than
    the 82 this unit first counted because `04e2cc63f` brought #2904's tests with it, not because this unit added any;
    the four figures above move together and the ratio does not. The control runs the other way
    (`rb-c1-derivation.log`): rewriting `source.js:1277` to `SAMPLE_PROJECT.name.en` — the derivation the new
    negative refuses — turns that same case red at **96 / 95 / 1**, and the restore gives the file back byte for
    byte (sha256 `2cf2a6c5c836960e…`, equal to the stamp taken before the control) with **96 / 96 / 0** again at
    `rb-c1-restored.log`. A negative assertion can be vacuous, so `control-title.mjs` imports the live `data.js` and
    compares its title to the string the test carries: **CONTROL_TITLE_OK**, a hand-built project-title label trips
    both assertions and the master-read label passes both. Gates at this head, every figure copied from the log's
    own summary line: routing **44 passed in 30.78s** (`rb-g1-routing.log` — 41 became 44 when #2904 landed, so the
    sentence that explained 41 as main's count against a branch still open is removed, not re-numbered),
    `identity-source.test.mjs` **96 tests / 96 pass / 0 fail in 8.49s** (`rb-g2-identity-source.log`),
    `e2e/witness-boot.test.mjs` **12 tests / 12 pass / 0 fail in 23.41s** (`rb-g3-witness-boot.log`), `node --check`
    clean on both modules, `git diff --check` clean, and one code file in the diff — `identity-source.test.mjs` +5 /
    −2, 3762 lines to 3765, the fixture string this unit introduces standing on 2 lines of HEAD's blob and on none
    of main's, while `Northwind Rail` drops from 5 lines to 4. Two instrument faults are recorded rather than
    hidden. The plant script first replaced the whole matched *line* instead of the span inside it, truncated the
    object literal, and died at module load at `tests 1 / fail 1` (`plant-2-identity-source.log`): a harness fault,
    not a measurement, so the file went back to the baseline sha and the sha was read to prove it, and every write
    since runs `node --check` and restores the bytes if it fails — which is what the rebased plant leg above did.
    The fix stage then seeded three lone LF into a CRLF file (`CRLF kept 3317 of 3320`, the cut tree's file),
    normalised by `D:/Temp/u25/eol.py`; on this tree the object stores the file LF throughout (3765 newlines, 0 CRLF
    in the blob, sha `291a348837fc731c…`) and after the whole re-measurement `git status` came back clean apart from
    this document. PR #2904 landed as `04e2cc63f` after the first readings were taken at `94b776b56`, the tree this
    unit was cut from, so the rebase this item forecast has happened and the numbers moved with it: the joined-label
    assertion that was at `identity-source.test.mjs:811 → :812`, and the derivation `source.js:1271 → :1273`, while
    `data.js:11` and `:269`, `source.js:19` and `identity-source.test.mjs:230` held where they were. The re-point is
    measured by anchor and not by offset (`D:/Temp/u25/repoint-2905.py`): each cite is re-derived from the text it
    names, and the run refuses an anchor that more than one line can answer — the same standard this unit applied to
    the fixture name, and the reason the script's first version, whose anchors matched two and three lines each, is
    not the evidence here. One claim needed more than a re-point: `source.js:578 → :580`, because two live tabs at
    the cut tree are three on the landed one, `wbs` having joined with unit 23, so the closing non-claim below is
    re-worded rather than re-numbered.
    The coordinates are walked, not trusted: `cites.py` resolves all twenty (20) against this tree and
    `control-cites.py` plants two dead ones in a copy — one on a line `source.js` leaves blank, one past its end —
    and refuses unless both come back flagged: **CONTROL_BIT**: 22 coordinates on the copy with 1 blank and 1 past
    EOF, 20 clean on the document itself. What this unit does not claim: no boot, no browser, no served read —
    the transport is scripted — and no change to which surfaces are bound, which on this tree is `resources`,
    `activities` and `wbs` at `source.js:580` then, `:584` on this tree.

25. **The Engineering gantt tab spends nine served reads on the answer's own track, and prints the two refusals it gets.**
    What was wrong here before this unit changed anything. `engineering` is still the sample environment, and at the
    cut base exactly three of its tabs were bound: `BOUND_TABS` read `{ engineering: ["resources", "activities",
    "wbs"] }` at line 580 of `source.js` at `4ba52e7c5`, and `surfaceMode` answered the environment's own mode for
    any other sub from lines 582-585 there. So the tab a planner opens to find out whether the plan is real drew a
    fixture under the live project's name, and the fixture was the whole workspace: line 67 of `screens-eng.js` sent
    the gantt sub — and every hash that named no tab at all — into `renderScheduleWorkspace` (its own line 300
    there), whose window is the literal `2026-09-01..2027-07-31` of `G_START`/`G_END` (lines 31-33), whose
    Saturday/Sunday columns are computed by `getUTCDay()` (line 564), whose summary bars come from an `eng-model.js`
    rollup, whose critical styling is a boolean stored on the sample row, whose "today" line is the browser clock,
    and whose toolbar existed only because of one constant — `sampleSurface` at line 227, which the banner this unit
    wrote names along with the other four (`screens-core.js:1500-1509`). The nav refused to count the tab as much as
    it drew it: the chip rule gave a number to `activities` and `wbs` alone, so Gantt printed nothing while the
    sample Relationships tab printed `state.eng.links.length`.
    What this unit bound. `gantt` joins `BOUND_ENVIRONMENTS` at `source.js:34` and the tab list at `:584`, under the
    sentence at `:580-583` that says which four inventions the claim used to rest on, and `surfaceMode` moved to
    `:586-589` with its rule untouched. The resolver's gantt region is `source.js:3805-4275`: five contract
    constants at `:3805-3809`, the eight section keys the screen waits on at `:3810`, the seven `schedule_options`
    members that configure criticality at `:3814-3816`, three client-observed codes at `:3825-3827` under a comment
    that names the branch each one is reserved for, `buildGanttView` at `:3947-4155`, `buildGanttSections` at
    `:4156-4191` and the read itself at `:4192-4246`.
    Nine GETs and no write. Seven are made together at `source.js:4204-4210`; two exist only because an answer names
    their address — the stored window at `:4222`, asked for by the baseline id the list returns, and the calendar's
    exception layer at `:4228`, asked for by the `project_calendar` the settings read names. The served fold came
    back activity master 200 (`p6-activity-master-api.v1`), settings 200 (`p6-project-schedule-settings-api.v1`),
    baselines 200 (`p6-baseline-api.v1`), the window 200 (`p6-baseline-activity-api.v1`), constraints 200
    (`p6-constraint-api.v1`), relationships 200 (`p6-relationship-api.v1`), day-facts 200
    (`p6-calendar-day-facts.v1`) — plus two refusals read off the routes instead of typed into a fixture:
    `/p6/schedule/snapshots` answers 405 with `P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED` and
    `error.request.invalid`, and `/p6/comparisons/latest` answers 409 with `COMPARISONS_NOT_A_REFLECTION` and
    `error.comparisons.not_a_reflection`. Those two bodies are what the tab prints where a critical path and a
    baseline delta used to be drawn. `SCHEDULE_SNAPSHOT_NOT_READABLE`, `BASELINE_COMPARISON_NOT_READABLE` and
    `PROJECT_CALENDAR_NOT_NAMED` stay what `source.js:3818-3824` calls them — the client's own words for a branch it
    measured as unreachable — and the leg is pinned so it cannot type a refusal code it intends to match.
    What the runtime answered, as its own artifact records it (`apps/web/e2e/artifacts/identity-gantt-served.json`,
    written by `apps/web/e2e/identity-gantt-served.mjs` — 192 checks over 14 scenarios, **192/192** green by the
    artifact's own `total_checks` and `passed_checks`, `routes_sent 25`, every one a GET, zero writes, zero authored
    ids painted). The project is ranked out of the served register rather than
    named: `CUBI-REF-002` is the richest schedule in it, with 143 actual pairs against 139 and 136 for the other
    reference rows and 0 for both preview rows. The fold holds 180 activity rows, 180 baseline bars and 143 actual
    bars, 0 rows with no pair to place, 3 rows pairing an actual start with a planned finish and 34 with a finish
    only. Ten constraints, every one naming a row this master listed, all of type `START_NO_EARLIER_THAN`, spanning
    2025-05-11 → 2027-03-05. 238 edges, all 238 drawable between rows this screen prints, `59 carry a lag`, typed
    `SS 65` · `FS 143` · `FF 30`. Settings names `CUBI-REF-002-CAL-SITE` version 1 and day-facts answers exactly one
    exception for it — `2026-01-01 off local` — so the only shaded day on the track is a served row rather than a
    weekday rule. The axis runs 2025-03-03 → 2027-04-30: `449 distinct days` out of nine date families, `842 values`,
    26 months, and its right edge is the last date a read answered, not a project finish the read left null.
    The screen is `renderGanttServed` at `screens-core.js:1514-1873`, reached from `screens-eng.js:49-51` beside
    `wbs`. `screens-core.js:1652-1663` is the wrapper's fifteen served figures, `:1603` the row markup that
    publishes `data-gantt-row`, `:1704` the ruler and chart, `:1738` the detail panel and `:1859-1868` the nine
    statuses the census line prints. It offers two controls and no more — `screens-core.js:1670` is the search
    field (`data-field="ganttFilter"`) and `:1671` the retry (`data-action="source-retry"`) — and `app.js` answers
    each: the input arm at `:2924-2927`, the row click at `:2468`, the forced read at `:2732`, the read on boot at
    `:3136` and the restore of a stored window at `:206-211`. `eng.gtTitle` is the page title, 104 `eng.gt*` keys
    sit in each bundle (`i18n.js:589-692` and `:1187-1290`), and the track is styled by the fourteen `.gs-*` rules
    at `app.css:598-611` — which is what `engineering.css:247` says it shares nothing with.
    What this unit deleted, and what deleting it exposed. `screens-eng.js` is 995 lines at the cut base and 558 here
    (+67 / −504), and `app.js` gives up sixteen `case` labels and ten binder/dialog functions with it (+74 / −404, no
    name of the ten still referenced there): the authored grid, the dock, the resizer, the three view-mode buttons,
    the toolbar, the legend and the link layer are gone, and a hash that names no tab now says plainly that it is the
    prototype (`screens-eng.js:114-130`) instead of painting the workspace. That removal took away the last sender of
    five `app.js` cases that other surfaces still answer, so each was restored on its evidence rather than assumed
    dead:
    `density` (`:2678`), `set-theme` (`:2684`), `set-lang` (`:2689`) and `detail-tab` (`:2695`), sent from
    `screens-other.js:1085`, `:1089`, `:1095`, `:1101` and from the bound drawer at `screens-eng.js:482`, plus
    `open-project` (`:2702`), which the portfolio still emits through a ternary at `screens-other.js:104`. The pair
    `add-wbs` and `toggle-wbs` is still sender-less, exactly as item 23 recorded it, and the duplicate workspace in
    `screens-core.js:682` is unreachable for the same reason it was before: `app.js` imports `renderEngineering`
    from `screens-eng.js` and never the copy at `:312`.
    Gates. Twelve new cases in `apps/web/identity-source.test.mjs` (`:3960`-`:4188`, in the region that opens at
    `:3782-3788` with the item banner and the served constants at `:3790-3795`) drive the resolver against scripted
    answers and refuse a read the tab does not make, a status tallied twice, and a sentence with no key behind it;
    the register case asserts the gantt tab is live at `:396` while `:402` keeps the environment itself sample, and
    `:3775-3777` is the orphan assert the retired bar-style vocabulary feeds. The suite is
    **108 tests / 108 pass / 0 fail** (`gate-source-6.log`), twelve more cases than the 96 item 24 carried, and
    `gate-source-7.log` answers the same 108 with the pins and this item in the tree.
    `tests/test_identity_environment_routing.py` read **44 passed** before this item's pins (`routing-2.log`), the
    count item 24 states, and its three new cases are
    `test_served_gantt_witness_reads_the_routes_and_frames_it_claims` (`:2430`),
    `test_map_item_25_states_the_facts_its_own_leg_measured` (`:2594`) and
    `test_the_bound_gantt_screen_leaves_no_control_orphaned` (`:2624`): with the pins in and this item unwritten the
    suite answered **1 failed / 46 passed** (`routing-pre-item25.log`), which is the map-block pin reading this
    document rather than a paraphrase of it, and at this head it answers **47 passed** (`routing-4.log`). Each pin
    was then shown to
    bite: `bite-25.py` plants one defect, runs only the case meant to notice it, and restores the file from the bytes
    read before the plant — a refusal code typed into the leg answers `COMPARISONS_NOT_A_REFLECTION is typed into the
    harness`, one wrapper key dropped answers `14 == 15`, this item's `449 distinct days` shortened answers the claim
    by name, and a renamed `open-project` case answers `open-project` — four plants, four reds, every file
    byte-identical afterwards (`bite-25.log`). `node --check` is clean on the six modules, on the leg and on
    `bridge.js`; `identity-bridge.test.mjs` answers **12 tests / 12 pass / 0 fail** with its sample-tab fixture moved
    to `costs` (`gate-bridge-2.log`); and `git diff --check` is clean. The booted leg took four runs to settle —
    **179/187**, **176/178** and **189/192** (`boot-leg-2.log` … `boot-leg-4.log`), each death an environment fault
    that its own log line names (a preview listener left by the previous run answering on the port this run had
    chosen) — and **192/192** once the sweep ran before the boot (`boot-leg-5.log`). Re-run after the commit, on a
    tree whose only difference from it is this document, the leg answers **192/192** again and the artifact it writes
    stamps `gitHead` `58d88db12` (`boot-leg-6.log`).
    Then main moved under this item. `origin/main` went from `4ba52e7c5` to `3710a2512` while the PR was open — six
    merges, 95 paths — and **none of the 95 is a path this branch touches**, while 0 of them sit under `src/`, so the
    served runtime these legs boot is byte-identical at both ends; the three `tests/` files among them are
    `test_key_matrix_check.py`, `test_line_regime_needles_v26.py` and `test_witness_ci_boot_contract.py`, none of
    them this unit's suite. The branch was rebased, so the certified heads are `e3c4f481e` (the binding) and
    `71619befb` (the four wbs repairs and this item's corrections), and the head both legs re-ran at is `190c357cf`.
    The rebase brought `31044a5c1`'s cite gate with it, and that gate went red on this branch for a reason worth
    keeping: the unit's edit to `runIdentityEnterpriseJourney` had added one line net, which pushed the two spans
    the decision register cites into `apps/web/e2e/preview-e2e.mjs` one line off the code they quote, and
    `register-path-claims.mjs --md --check` read `PATHCHECK STALE` on exactly those two rows. Re-emitting the table
    would have made the gate pass while pointing one line away from another line's evidence, so the fix went into
    this unit's own edit instead: the two surface assertions now sit one line each side of the summary check,
    eleven lines added and eleven removed against the cut base, the file its own length again, and the gate answers
    **`PATHCHECK GREEN` over 778 cites with `markdown-path-claims.tsv` unchanged at 780 lines**. Both served legs then
    ran in one boot at `190c357cf` (`D:/Temp/u26/boot-legs-25b.log`): `identity-gantt-served.mjs` again **192/192
    over 14 scenarios** (`started_at` 16:41:15Z) and `identity-wbs-tree.mjs`, with the four repairs above in the
    tree, **125/125 over its 14 `WB-*` scenarios** (`started_at` 16:48:43Z) — the figure item 23 was owed. Both
    artifacts stamp `gitHead`, `head` and `testedCodeSha` as `190c357cfdaac7de8cf64f1151fdfa192ea8e2fe`, and the
    port was swept by pid rather than guessed at (`listener 17856 still up at sweep 1`, `LEFT=0`). The journey this
    unit edited needed three boots in the same window: two died on a document-load wait
    (`WAIT_TIMEOUT: identity Enterprise in Persian document` at 116.5 s, then
    `WAIT_TIMEOUT: the live portfolio is re-read before the exit` at 264.4 s — `D:/Temp/u26/legs-25c.log`,
    `legs-25d.log`) with the host measured at 85–91 % load and 0.70–0.87 GB free, and the third answers
    **green in 170.7 s** over eleven `ok` lines ending `identity Enterprise exits to /app carrying the chosen
    register row` (`legs-25e.log`). No budget was raised to get that pass: both waits already carry the enlarged
    figures an earlier unit wrote for exactly this host's slowness (90 s beside "46.4 s, 53.2 s, 59.0 s on this
    host's served runtime", 60 s beside "measured 15.5 s to the first painted row on the CI-class host"), and the
    assertion is the one that shipped. A sweep of the 48 orphaned shells the machine was holding was tried and
    abandoned: `taskkill /PID … /F` did not return inside five seconds, which is the contention itself rather than a
    finding about a tab.
    Coordinates: this unit inserts above most of the cites the older items carry, so each was settled by content and
    not by offset. `repoint-final-25.py` moved **34** numbers — a cite moves only when the line the cut base carries
    under the old number is the line this tree carries under the new one — `patch-map-25.py` rewrote **15** sentences
    that arithmetic cannot see, and `patch-final-25.py` **10** more: item 21's chip call site at `app.js:3164`, item
    22's six `app.js` offsets, item 23's forced read and filter at `:2729` and `:2915` with its register range at
    `:380-399`, and item 24's mobile-details pointer, which is `screens-eng.js:52` there and `:44` here. Arrow pairs
    and history-labelled quotations are left alone on purpose: they name a head, not a position. At this tree
    `resolve-25.py` reads **294 located / 294 resolving on text / 7 ambiguous** and **0 coordinates do not resolve**
    (290 before this item's own re-measurements added four cites);
    the seven are basenames this document uses for two files at once, registered where item 23 registered them.
    What stays open. **No GET on this composition answers a computed CPM result or a baseline delta**, so the two
    refused reads are made in order to be printed and nothing else consumes them; a card that turned a future 200
    into a critical path would be the same lie pointing the other way, which is the branch
    `source.js:3818-3824` keeps the three client codes for. Progress, baselines and reports are
    still the prototype's, and the tab-count claim stays per-tab for that reason: `engineering` answers
    `MODE_SAMPLE` at `identity-source.test.mjs:402` while seven of its tabs do not. Relationships is the last
    Engineering tab with a composed read family behind it — `p6-relationship-api.v1` answers 238 edges while its own
    tab paints the authored 16-row table and its chip counts the module — so it is the next unit, and it is why
    three legs that had been proving the sample half of the boundary on `#/engineering/gantt` were moved here onto
    `#/engineering/relationships` (`identity-resources-pool.mjs`, `identity-activities-tab.mjs`,
    `identity-wbs-tree.mjs`) rather than left to assert a shape this unit deleted. Item 26 is that unit, and the
    sentence above is kept because it records why those three legs moved: at this head the tab it names is bound,
    and the register count lives there rather than here.

26. **The Engineering relationships tab spends five served reads on the network it draws, and prints the one refusal it gets.**
    What was wrong here before this unit changed anything. `engineering` is still the sample environment, and at the
    cut base four of its ten tabs were bound: `BOUND_TABS` read `{ engineering: ["resources", "activities", "wbs",
    "gantt"] }` at line 584 of `source.js` at `cfa616e39`, and `surfaceMode` answered the environment's own mode for
    any other sub at lines 586-589 there. So the tab a planner opens to ask what depends on what drew
    `state.eng.links` - the sixteen rows authored at `data.js:204-221`, whose pairs are `A100|A110` and `A110|A200` -
    through `renderRelationshipsPage` (`screens-eng.js:530-558` at that head): a type `<select>` and a lag `<input>`
    on every row (`:550`, `:551`), a delete button per row (`:553`) and a "critical" badge on six of the sixteen
    rows that was a boolean stored on the authored row (`screens-eng.js:552`). The add-relationship button at `:541`
    opened a dialog that wrote straight into the array (`app.js:1061`, `:1101`, `:1108` there), and back in
    `screens-eng.js` the filter select at `:538` narrowed a table no read had made. The rail counted the same
    invention: line 100 of that head's `screens-eng.js` printed `state.eng.links.length`, so the tab said 16 under
    the live project's own name while `/p6/relationships` answered 238 edges for that project.
    What this unit bound. `relationships` joins `BOUND_ENVIRONMENTS` at `source.js:34` and the tab list at `:584`,
    under the sentence at `:583` that names what the claim used to rest on, and `surfaceMode` stays at `:586-589`
    with its rule untouched. The resolver's relationships block opens at `:4326` with the measurement it was written
    against - one GET-only pass over the five projects the register lists, 40 requests, 29 distinct method+path
    pairs, zero non-GET, logged to `D:/Temp/u27/probe-rel.log` - and its machinery runs to `:4794`, the last line of
    the file: the lag contract
    at `:4388`, the seven section keys the screen waits on at `:4389`, the four-member type vocabulary at `:4393`,
    the client's own name for a write this line does not bind at `:4400`, the tab's state holder at `:4402`,
    `relationshipLagOverrideRecord` at `:4408`, `relationshipEdgeRecord` at `:4425`, `relationshipHasCycle` at
    `:4451`, `answeredOnContract` at `:4487`, `buildRelationshipsView` at `:4491-4652`, `readError` at `:4656`,
    `buildRelationshipsSections` at `:4664-4685` and the read itself at `:4687-4726`.
    Five GETs and no write. All five are made together at `source.js:4702-4706` - the edge register, the per-edge
    lag-calendar override register, the activity master, the project schedule settings, the computed snapshot - and
    none is made again for a filter, a sort or a row: the list route ignores `?predecessor_id` and `?page_size`,
    both still answering the full 238 rows, so a second read would only refetch the envelope the tab already holds.
    The served fold came back edges 200 (`p6-relationship-api.v1`, envelope `{contract_version, relationships}`),
    overrides 200 (`p6-relationship-lag-api.v1`, envelope `{contract_version, assignments}`), activities 200
    (`p6-activity-master-api.v1`), settings 200 (`p6-project-schedule-settings-api.v1`, `kind`
    `project_schedule_settings`) - plus one refusal read off the route instead of typed into a fixture:
    `/p6/schedule/snapshots` answers 405 with `P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED` and `error.request.invalid`,
    `retryable` false, the same refusal item 25 measured on this runtime. That body is what the critical card prints
    where six authored badges used to stand. `RELATIONSHIP_EDITS_NOT_BOUND` at `source.js:4400` stays what its
    comment calls it - the client's word for a family this line does not bind, since `POST`, `PATCH` and `DELETE`
    there each demand `PROJECT_WRITE`, an owned checkout lease and an `expected_revision` - and the leg is pinned so
    it cannot type a route's code into its own harness.
    What the runtime answered, as its own artifact records it
    (`apps/web/e2e/artifacts/identity-relationships-served.json`, written by
    `apps/web/e2e/identity-relationships-served.mjs` - 169 checks over 16 scenarios, **169/169** green by the
    artifact's own `total_checks` and `passed_checks`, `routes_sent 9` (four of them the shell's - `/api/session`
    twice, `/api/projects`, `/api/enterprise/users` - and five this tab's), every one a GET, zero writes. The project is
    ranked out of the served register rather than named: the probe asked all five rows the register returned and
    chose `CUBI-REF-001` on the edge count, with `CUBI-REF-002` and `CUBI-REF-003` tied on the same 238 and the two
    preview rows answering 15 and 6, the tie broken by id. The fold holds 238 edges, 238 painted and 0 unpainted,
    180 activity rows, 180 endpoint slots, 0 ends with no activity row, 238 distinct ids, 0 self-loops, 0 repeated
    predecessor/successor/type triples, 0 pairs carrying two types, cyclic no, 1 distinct `record_revision` - and the
    census line under the network card is that arithmetic in print: `238 edges - 238 distinct relationship_id - 180
    activity rows - 179 as predecessor + 179 as successor = 180 endpoint slots - 238 joined on both ends`. Types
    `FS 143` - `SS 65` - `FF 30` - `SF 0`, the served zero printed behind the vocabulary's fourth option rather than
    the option dropped. Lag is a string on all 238 rows - `"0"` on 179, `"1"` on 59, 0 null, 0 negative, two distinct
    values - and `working-day` is the only unit, so the column prints the served number with its unit instead of the
    page's bare integer. The override register is this unit's distinguishing claim: it answers 200 with
    `assignments` of length zero on every project probed, the card then prints the sentence behind
    `eng.rlOverrideEmpty` - "The register answered, and it is empty" - and the wrapper's `overrides` marker stays the
    empty string for a register that never answered (`screens-core.js:2196`), because an answered-empty register and
    an unread one are different claims and no fixture-following harness can tell them apart.
    The screen is `renderRelationshipsServed` at `screens-core.js:2128-2380`, reached from `screens-eng.js:57`. It is
    the file's last screen until item 27, and `identity-source.test.mjs:4572` pins that the costs renderer and,
    since item 28, the calendars renderer are the two screens appended after it and that nothing else moved,
    which is what keeps every earlier cite in this document where it is. Back in `screens-core.js`, `:2167` is the row markup, publishing the edge id,
    type, lag, unit, join and revision on `tr.rl-row`; `:2184-2201` is the wrapper's twenty-nine served figures;
    `:2221` is the network card, carrying the table at `:2225`, the census sentence at `:2232` and the integrity
    sentence at `:2241`; then endpoints `:2255`, the lag histogram `:2274`, the override register `:2293`, the
    project calendar `:2308`, the refusals `:2328`, the gaps `:2345` and the provenance note `:2369`. It offers two
    controls and no more - `:2209` is the type filter (`data-action="rel-filter"`), answered by the arm the shell
    already had, which repaints from the held rows and costs nothing (`app.js:2853-2855`), and `:2215` is the add
    button (`data-action="rel-write-blocked"`), answered at `app.js:2559` with the read-only notice rather than a
    dialog. The forced read is `app.js:2733` and the boot read `:3137`, beside the comment at `:3128-3132` that now
    counts six bound surfaces. `eng.rlTitle` is the page title and 66 `eng.rl*` keys sit in each bundle
    (`i18n.js:693-758` and `:1291-1356`); the two sentences that called this tab sample were corrected rather than
    left, `eng.noSuchSurfaceNote` now reading "Six tabs" and `eng.wbsUsageNote` naming this tab bound since item 26,
    the WBS half at `identity-source.test.mjs:4594-4599` and, once item 27 raised that count, both sentences
    again at `:4991-5000`.
    What this unit deleted, and what deleting it exposed. `screens-eng.js` is 559 lines at the cut base and 527 here
    (+11 / -43): `renderRelationshipsPage` is gone with the `rel-page-table` markup, its authored filter select, its
    add-relationship and export buttons and its badge column, and the chip rule at `:92-102` now takes
    `census.edges` from the read's own state (`:98-99`) instead of the authored array - the sample branch of that rule,
    which printed `state.eng.links.length`, was deleted rather than left unreachable. Four sentences outlived the
    screen and are registered as orphans instead of cut out of lines that still carry read keys
    (`eng.relationshipsTitle`, `eng.relationshipsSub`, `eng.predecessorId`, `eng.successorId` - that exact set at
    `identity-source.test.mjs:4591`). What deleting the page exposed is the authored editor that survives beside it:
    `relRows` at `screens-eng.js:257` still emits `rel-type` (`:265`), `rel-lag` (`:268`) and `rel-remove` (`:272`),
    and `app.js` still keeps the path they drive (`:1042`, `:1048`, `:1103`, `:1109`) with its undo snapshot
    (`:583`, `:616`), because the activity drawer's Relationships tab is a different surface from this one. That
    drawer is mounted only where `boundDetails` at `screens-eng.js:43` is false, so no authored edge can be painted, filtered or
    edited on `#/engineering/relationships`, and the leg measures the overlap between the sixteen authored pairs and
    the 238 printed ones as 0.
    Gates. Thirteen new cases in `apps/web/identity-source.test.mjs` take the suite from 108 to
    **121 tests / 121 pass / 0 fail**: the bound-list case at `:2691` holds the eleven ids beside the comment at
    `:389-391`, `:4288`
    counts the tab's five reads and refuses a sixth or any write, `:4307` through `:4494` drive the fold against the
    pending frames, the master join, the served lag string, the repeat and cycle census, the empty register, a
    refused read and two foreign contracts, `:4514` renders the served screen, `:4546` proves the filter costs no
    request, and `:4560` is the both-languages and orphan case above.
    `tests/test_identity_environment_routing.py` read **47 passed** at item 25's head; this unit's witness leg
    alone took it to **48**, and with this item's pin in place and its text unwritten the suite answered
    **1 failed / 48 passed**, which is the pin reading this document rather than a paraphrase of it. At this
    head it answers **49 passed**. Both directions were then shown to bite: `pin26-bite.py` plants one defect in
    the leg, runs only
    the case meant to notice it, and restores the file from the bytes read before the plant - an unscoped card
    selector, a dictionary key dropped from the harvest, the wrapper marker list shortened, a route code typed into
    the harness, a reload wait that accepts a stored select value instead of painted rows - five plants, five reds,
    every file byte-identical afterwards (`pin26-bite.txt`); `bite-26.py` mutates the resolver four ways (a secondary
    contract no longer checked, the edits code renamed, a census field dropped from the pending frame, a lag string
    coerced to a number) and each is noticed by the case that owns it, `source.js` restored byte-identical. The
    booted leg took five runs to settle: **25/48** with a session whose reads answered 400
    `P6_RELATIONSHIP_REQUEST_INVALID` before the register was read, then **154/166**, **162/167** and **167/168** as
    the measured member list, the card-head wording, the provenance line's element and the override sentence were
    matched to what the screen actually prints, and **169/169** at `rl-run5.log`. The three legs item 25 moved to
    `#/engineering/calendars` were re-run here against the new routing: `identity-wbs-tree.mjs` **125/125** and
    `identity-activities-tab.mjs` **99/99** unchanged, while `identity-gantt-served.mjs` fell to **191/192** and
    `identity-resources-pool.mjs` to **45/46**, each on an instrument this unit corrected rather than a page: the
    gantt chip round trip asserted that the calendars tab prints the module's whole book, where the screen prints one
    scope behind its Global/Project/Resource chips (**194/194** once the claim names the selected scope and follows
    the three clicks), and the resources leg charged the shell's own `/api/admin/dashboard` 503 to the tab it
    witnesses (**47/47** once the ledger separates a `/p6/` refusal from chrome noise and keeps a claim for each).
    `preview-e2e.mjs` moves +11 / -11 with the register and stays at the line count the decision register cites it at: the bound list names five tab ids, the note reads "the sixth
    through tenth ids", and `engineering:relationships` joins the live-surface conjunction. `node --check` is clean
    on the six modules, on the new leg and on `bridge.js`; `identity-bridge.test.mjs` answers **12 tests / 12 pass /
    0 fail** with its sample-tab fixture still on `costs`; and `git diff --check` is clean.
    Coordinates: this unit inserts 132 dictionary rows, thirteen cases, a resolver region and a screen, so every live
    cite in this document had to be settled by content and not by offset. `repoint-26.py` moved **69** map numbers
    under the rule the older items use - a cite moves only when the line the cut base carries under the old number is
    the line this tree carries under the new one - `manual-26.py` re-typed **3** whose neighbours had moved, and
    **66** were held on purpose because they sit inside coordinate-history prose (an arrow pair, an "at the cut this
    unit replaced" clause, a paragraph naming a head) where rewriting the number would falsify another unit's
    evidence. `verify-26b.py` pairs the old and new numbers on every changed line and re-reads both files, reporting
    **43 paired cites and 0 faults**. `resolve-26.py` then reads the finished document's tokens against this tree and
    resolves each path the way the register tool does, and inside this item **0 coordinates do not resolve**: its
    **11** unresolved tokens are **7** pre-binding `screens-eng.js` numbers that resolve at the head it names, plus
    the four faults below, which it registers rather than repairs. Across the finished document the same sweep reads
    **517** tokens: **486** resolve where they stand, **9** are coordinates earlier items label to a head they name,
    and the **22** that resolve at neither are all prose about a stale number - five in item 22, four in item 23,
    three in item 25, six in the guardrails section, and the four this paragraph names. Before the repair the sweep
    read 23, and the extra one belonged to this line: item 17 cited its sixth identity leg at 5094 and 7197, numbers
    that were true on a tree carrying three more lines above it than this one does and that land here on a blank line
    and on `await identityChrome.stop();`. Those two are the only coordinates outside this item this unit moved, and
    they read `preview-e2e.mjs:5092` and `:7195`, which is where the leg opens and where the harness awaits it last.
    A second sweep (`ccites-26d.py`)
    covered a class no earlier item had audited - cites inside shipped JavaScript, inside dictionary strings and
    inside test prose, **98** of them - and `patch-26c.py` re-pointed **4** (`source.js:3069`, `source.js:4485`,
    `identity-source.test.mjs:2380`, `identity-source.test.mjs:2383`) plus the two routing literals at
    `test_identity_environment_routing.py:1461`, each destination proved by the text it carries. The sweep flags a
    cite whenever the target line differs between the cut base and this tree, so it names **20** of the 98 and
    **14** of those carry no head wording; every one of the 14 was read against the claim its own sentence makes
    here rather than against the number it carried. **5** point into lines this unit wrote (`screens-core.js:2184`,
    `:2187`, `:2201`, `source.js:4695`, `:4707`), **4** are the dictionary rows the pin asserts (`i18n.js:1598`,
    `:1383`), **2** are the pre-rebase pair inside the pin's own history comment, **1** is unit 22's join case as
    this tree carries it (`identity-source.test.mjs:3191`), **1** is the chip rule whose code this unit grew
    (`screens-eng.js:92-100`), and **1** was stale for a reason this unit owns: a comment line above the routing
    suite moved its `for coord in` loop from 1459 to 1460, and items 22 and 23 name that loop and those two
    dictionary lines, so their three numbers are re-pointed here with the pin's. Two of the four were
    already wrong at the cut base: they pointed into `i18n.js` at numbers an earlier unit had moved, and they go to
    the line that holds the claim here rather than the number they carried. The routing literals moved with the
    dictionary insertions, and the suite was measured both ways: **1 failed / 47 passed** with the old pair restored
    and **48 passed** with the new one (`red-26e.py`, the file byte-identical afterwards); that pair was measured before this item added its own case, which is why the finished suite reads **49 passed**. Four pre-existing faults
    are registered here rather than rewritten: `source.js:3731` cites `screens-eng.js:31-32` for the two gantt date
    constants where line 32 is blank at both heads; `screens-core.js:1505` cites `screens-eng.js:494-619` and labels
    it "at the cut this unit replaced", which is true at item 25's cut and out of range at this one, where that file
    is 527 lines; item 25's `apps/web/identity/assets/js/app.js:3407` is past this tree's 3168-line `app.js` for the same reason; and the
    `identity-source.test.mjs:3644` in item 21's ledger falls on a blank line here, which is the offset-only cite already open as a resources
    follow-up. The follow-up is closed in item 27's unit: both offset-only cites are made self-naming
    (`identity-source.test.mjs:3644`, `apps/web/identity/assets/js/app.js:3407`), so no reader has to chain
    them off the previous sentence's file. The blank-line claim above stands as item 26's head arithmetic; at
    the landed head the named line is a non-blank fixture line and the resolver counts it in its census.
    What stays open. **Five of the ten Engineering tabs are bound now** - `resources`, `activities`, `wbs`, `gantt`
    and `relationships` - and the counts older items carry are each their own head's arithmetic: item 23's "Seven
    Engineering tabs remain the prototype's at that head" and item 25's "exactly three of its tabs were bound" stand
    as written, and the one live sentence in item 25's open list moves here from four tabs to five. Costs, progress,
    baselines, calendars and reports were the five still the prototype's at that head: item 27 binds the cost
    figures, so the count sentence above moves there from five tabs to six and this paragraph keeps the number it
    measured. Three follow-ups are this unit's own. The
    `source.js:4226` calendar fold still keys off `settingsRead.ok` with no contract stamp, the divergence item 25
    left behind: this tab gates the same envelope through `answeredOnContract` at `:4487`, so the two surfaces now
    treat one read differently and the gantt side is the one to bring up. The authored editor in the activity drawer
    (`screens-eng.js:257-277`) still writes into `state.eng.links`, which is honest on a sample route and one step
    from dishonest anywhere the drawer is mounted beside a served table. And the tab draws the network as a table of
    238 rows in the read's own order with no picture of it: a graph or a per-activity fan is a screen, not a binding,
    so it is not this line's work.


27. **The Engineering costs tab prints the read model's own decimals and says what none of its eight reads answers.**
    What was wrong here before this unit changed anything. `engineering` is still the sample environment, and at the
    cut base five of its ten tabs were bound: `BOUND_TABS` read `{ engineering: ["resources", "activities", "wbs",
    "gantt", "relationships"] }` at line 584 of `source.js` at `cd0ad2da5`, and `surfaceMode` answered the
    environment's own mode for any other sub at lines 586-589 there. So the tab a planner opens to ask what the
    project has cost drew `renderCosts` (`screens-core.js:1881-1915` at that head), and that screen asked the
    platform nothing at all: five KPI chips of typed text (`21.9M`, `7.58M`, `7.72M`, `22.28M`, `0.34M`, at
    `:1883-1885`), a table built by `wbs.map` over the six authored rows whose Actual column came from the literal
    `[148, 3068, 3696, 806, 0, 0]` and whose Forecast came from `[164, 6260, 6000, 3216, 2720, 3920]`
    (`:1897-1899`), a Variance column the page subtracted itself (`va = w.cost - forecast`, `:1900`), and a CPI/SPI
    card printing `0.98` and `0.96` above two progress bars whose widths were those same numbers as percentages
    (`:1907-1908`). The rail printed no count for this tab because the chip rule at `screens-eng.js:92-100` in that
    head had no costs arm, and the toolbar's "Cost accounts" button - `legacyBar`'s `costs` entry at
    `screens-eng.js:134` - was answered by `demoFeature` at `app.js:2564` there, a toast describing a screen.
    What this unit bound. `costs` joins `BOUND_ENVIRONMENTS` at `source.js:34`, which is eleven ids now, and the tab
    list at `:584`, under the sentence at `:583`; `surfaceMode` stays at `:586-589` with its rule untouched. The
    resolver's costs block opens at `:4796` with the measurement it was written against - one pass over the three
    lowest project ids the register returns, ten requests apiece: five 200 GETs, two 404 GETs and two 400 POSTs,
    logged to `D:/Temp/u27/probe-cost.log` - and runs to the two exports at `:5264` and `:5271`. Between them sit the
    four list contracts at `:4886-4889`, the two earned-value contracts this tab borrows from the Reports
    environment at `:36-37` and the method constant at `:40`, the eight section keys the screen waits on at `:4890`,
    the four money members an expense row can carry at `:4895`, the client's own name for a write this line does not
    bind at `:4901`, the state holder at `:4903`, `costAccountRecord` at `:4913` with its `hasAmount` at `:4920`, the
    rollup record at `:4979`, the request builder `costEvmRequest` at `:5045`, `buildCostsView` at `:5055`, the eight
    frames at `:5196-5205`, `runCosts` at `:5208` and `failCosts` at `:5256`.
    Six GETs, two POSTs, and no write verb. The six GETs are one `Promise.all` at `:5222-5229` - the cost-account
    register, the expense register, the financial-period register, the activity-period actuals, the baseline
    register, and the workbench context that carries the data date - and the two POSTs follow at `:5238-5241` to
    `/p6/earned-value` and `/p6/earned-value/periods`. The order is the point: the boundary refuses without a
    baseline id, a data date and a currency, and all three are served facts, so `costEvmRequest` at `:5045` emits the
    two constants it is allowed to invent (`contract_version`, `etc_method: PF_CPI` at `:40`) plus at most those
    three, and drops any it was not given. Nothing on this tab is asked twice for a filter, a sort or a period
    selection, because the expense route answered the whole 233-row family and the actual route the whole 180. This
    is the second bound surface that *measures* rather than lists, and the two POSTs are read boundaries behind
    read-only route names: `GET /p6/earned-value` answers 404 `ROUTE_NOT_FOUND` and a bare POST 400
    `EVM_BASELINE_ID_REQUIRED` (`project_lifecycle_routes.py:12531` is the method guard and the docstring at
    `:12524-12530` says the boundary accepts no client-computed earned value). No PUT, PATCH or DELETE is
    issued or offered: those verbs exist on these families behind
    `PROJECT_WRITE`, an owned checkout lease and an integer `expected_revision`
    (`project_lifecycle_routes.py:3599-3607`, `:9470-9568`), and `COST_EDIT_NOT_BOUND` at `source.js:4901` is what
    this client calls a family this line does not bind - the same shape of claim `RELATIONSHIP_EDITS_NOT_BOUND` is,
    not a code a route issued.
    What the runtime answered, as the probe records it (`D:/Temp/u27/probe-cost2.log`, `probe-cost3.log`,
    `probe-cost4.log`, read against `CUBI-REF-001` while its `GET /api/projects/CUBI-REF-001` revision was 1 before
    and 1 after). Cost accounts: 8 rows, four members each (`account_id`, `name`, `parent_account_id`,
    `description`) and **no amount member on any of them**, which is why the accounts card prints a hierarchy and a
    sentence instead of a budget column. Expenses: 233 rows, populated by member - `planned_cost` 45, `actual_cost`
    53, `remaining_cost` 233, `at_completion_cost` 53, `expense_date` 8, `activity_id` 225, and `wbs_id` on none of
    them; 180 of the 233 are the platform's own derived row named `Derived remaining cost`, one `vendor` member is
    present and empty, and the only currency is USD, so the request can carry one. Financial periods: 23, of which
    22 are `CLOSED` and exactly one is `OPEN` - `CUBI-REF-001-PER-23`, 2026-11-01 to 2026-11-30 - and the same single
    open period is what all 180 activity-period actuals name (`distinct_periods 1` over 180 distinct activities,
    every row carrying money in `actual_cost`). Baselines: 1, `CUBI-REF-001-BL-001` of type `PRIMARY`; context
    `data_date` 2026-11-22. The snapshot POST answers thirteen members, twelve of them decimal strings, printed
    verbatim rather than rounded: `planned_value 185888888.7371428571428571429`, `earned_value 185839305.40385`,
    `actual_cost 190671249.93`, `cost_variance -4831944.52615`, `schedule_variance -49583.3332928571428571429`, and
    `cost_performance_index 0.9746582427716610500744935249` - thirty places, because the precision of a number this
    page did not compute is the read model's to decide. Its envelope also carries `wbs_rollups` 48,
    `cost_adjustments` 8 whose first row has `wbs_id: null`, and `activities` as 180 positional arrays. The series
    POST answers 23 rows with `period_earned_value_available` **false**, six-member `totals`, and three limitation
    clauses the card prints instead of folding away: `EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT`,
    `PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES`, `PLANNED_VALUE_IS_TIME_PHASED_AT_PERIOD_END`. The two registers that
    differ between projects are named so: financial periods answer 23, 21 and 22 on the three projects probed,
    while accounts, expenses and actuals answer 8, 233 and 180 on all three.
    The screen. `screens-eng.js:53` is the only route into `renderCostsServed` at `screens-core.js:2391-2704`, the
    file's last screen at that head - item 28 appends `renderCalendarsServed` after it and
    `identity-source.test.mjs:4572` counts the two appended screens now - and `screens-core.js` keeps every line
    above that block where it was; it is 314 lines and 24,688 characters of markup carrying 61 distinct
    `data-cost-*` markers, so
    the leg reads the DOM rather than a caption. Its row helpers come first - `limitList` `:2414`, `adjustNote`
    `:2420`, `rollupRow` `:2422`, `accountRow` `:2431`, `expenseRow` `:2438`, `actualRow` `:2449`, `periodRow`
    `:2457`, `seriesRow` `:2463` - then the wrapper census at `:2473-2505`, whose `data-cost-requests` at `:2496` says
    eight and counts the two POSTs as reads because that is what they are. Three controls and no more, in the same
    file: `:2513` is `source-retry`, `:2514` is `cost-write-blocked` under the label `eng.costsTools`, `:2515` is
    `export`, the shell's own toast. The shell answers the first two: the retry arm this unit added reaches
    `loadCosts({ force: true })` at `app.js:2734`, `cost-write-blocked` is answered at `:2560` with
    `eng.csWritesTitle` and a notice rather than a dialog, and the boot read at `:3138` sits beside the comment at
    `:3128-3132` that counted six bound surfaces at that head (item 28 grows the comment and the count to seven).
    Back in `screens-core.js` come the figures: six chips labelled
    with the API member names and deliberately not translated (`data-cost-figure`, `:2521-2529`), six badges for CPI,
    SPI, ETC, cost variance, schedule variance and the performance factor (`:2532-2537`), the inputs card that shows
    the body the POST was sent with (`:2539-2558`), the precision note that says why the decimals are long
    (`:2560-2567`), and the read's own cards - rollups `:2569`, accounts `:2578`, expenses `:2594`, actuals `:2618`,
    periods `:2642`, the series `:2657`, provenance `:2690`. `eng.costTitle` is the page title, `eng.csBoundSub` the
    bound line under it, and 56 `eng.cs*` keys sit in each bundle (`i18n.js:760-815` en, `:1358-1413` fa).
    What this unit deleted, and what deleting it left behind. `screens-eng.js` is 527 lines at the cut base and 528
    here (+10 / -9): the `costs` entry in `legacyBar`'s item map is gone, so the tab offers no "Cost accounts"
    toolbar command of the old kind, `boundDetails` at `:43` names five surfaces instead of four, and the chip rule
    at `:92-102` takes `census.rollups` from the read's own state at `:100` instead of printing nothing.
    `renderCosts` itself is still there at `screens-core.js:1881`, and that is deliberate rather than an oversight:
    the unreachable duplicate `renderEngineering` still routes to it at `:386`, the dead twin item 21 counted in its
    own Gates paragraph instead of quietly deleting. It paints the five literal chips and the two typed arrays
    on a function no import reaches, so this document keeps saying so - and the new screen's own banner
    comment at `:2382-2390` names the numbers it replaced, which is what stops a future reader trusting the
    twin. `eng.costsTools` is not
    orphaned: `:2514` re-uses it as the label of the button the read-only notice answers. Unlike items 25 and 26
    this unit orphans no sentence at all, and the case at `identity-source.test.mjs:4961` asserts that as a census
    (`/^eng\.(cost|cs)/` over both bundles, `orphaned == []`) rather than as a claim.
    Gates. Ten new cases in `apps/web/identity-source.test.mjs` take the suite from 121 to **131 tests / 131 pass /
    0 fail**: the bound-list case at `:2691` holds the eleven ids, `:4774` counts six reads, two POSTs and no write
    verb, `:4798` proves the request carries three served members and never a client date, `:4824` frames all eight
    cards before the family answers, `:4843` drives a thirty-place decimal to the screen, `:4875` makes the accounts
    card say that no account carries an amount, `:4897` the expense census say that no expense names a WBS element,
    `:4913` the actuals and series name the one open period and the three clauses, `:4930` shows a refused boundary
    blocking its two cards while the six reads it answered stay, `:4954` blocks the whole tab on a second contract,
    and `:4961` is the both-languages and orphan case above; the fixtures they run against are measured rows copied
    from the probe log at `:4614-4703`. `tests/test_identity_environment_routing.py` read **49 passed** at item 26's
    head; this unit's witness pin took it to **50** (**50 passed**) and this item's own pin makes it **51**, which is
    the pin reading this document rather than a paraphrase of it: `pin27-bite.py` changes one figure in the paragraph
    below, runs only the case meant to notice, and restores the bytes it read first - five plants, five reds, the map
    byte-identical afterwards. The control ran a second time after the booted leg rewrote that paragraph, because a
    pin that has been edited is a pin that has to bite again. The booted leg is part of this unit's green
    column, and the run is the only gate that found what it found: `apps/web/e2e/identity-costs-served.mjs` is
    1790 lines, 21 scenarios, 169 declared checks and 186 executed ones, and
    `D:/Temp/u27/booted-27-merged.log` ends `COSTS_SERVED_WITNESS passed` at `checks=186/186` and `scenarios=21`,
    and `apps/web/e2e/artifacts/identity-costs-served.json` records `status passed` over the same
    186 checks. That figure has been read at four shipping states - `cs-run6.log` before `apply-27aj.py` took the
    retyped precision indices out of this file, `cs-run7.log` before the fault below, `cs-run8.log` on those bytes,
    and the merged tree in the run named above - because a green artifact has to be the artifact of the file that
    ships. The fault the first two runs could not see was found by a gate this unit had not run:
    `harness-selectors.test.mjs:3803` refuses a witness that hands the page an escape its own evaluate
    template eats, and
    `apps/web/e2e/identity-costs-served.mjs:295` did exactly that - the file wrote `/\s+/g` inside the template, so
    the document received `/s+/g` and the harvest's `flat()` folded runs of the letter *s* rather than whitespace.
    No row of the 186 turned red over it, because none of the strings this tab prints carries an adjacent pair of
    `s`, which is why a static guard owns that claim; the escape is doubled, and the harness suite answers
    71 tests / 71 pass / 0 fail at this head. The artifact is a local file, not a commit: `.gitignore:20` keeps `apps/web/e2e/artifacts/` out of
    the repository, so the pin asserts the leg's declared shape from its source instead of a result, and the run
    itself is evidence only in the sense this paragraph and that log line are evidence. Four booted answers came
    before the green one - 54/75, then 175/182, then 185/186, then **186/186** - and every red among them was this
    file asserting something the shipped code does not do, which is what a booted run is for. `apply-27x.py` took two
    causes for the first number: `readCosts` hands the page a function *string*, so a helper declared in this file's
    own scope does not exist inside the document and every scenario that read the paint harvest afterwards died on
    `undefined`; and the load window is not the tab's alone, because opening the tab boots the identity shell -
    `/api/session`, `/api/projects` twice, `/api/session/portfolio`, one `/risks`, the shell's `?limit=200` people
    read, and `/workbench/context`, which is also one of the tab's eight, so the window holds that address twice and
    three checks written as "exactly the eight" were measuring the shell (CS-LOAD, CS-CENSUS, CS-RELOAD, CS-CLEAN).
    `apply-27z.py` took the seven claims behind 175/182: `costsView().reads` carries an HTTP status per named read
    rather than a status string, so the row states what the member is (CS-PAINT, CS-SAMPLE); the census row tried to
    re-derive a marker's census key by name-mangling, which no shipped name satisfies, so what is asserted now is a
    declared marker-to-collection table, its independence, and the one double measurement the tab admits to
    (CS-CENSUS); the empty money cell is the dictionary's `eng.gtNoValue` - `na` is built on it at
    `screens-core.js:2407` and `i18n.js:594` is the bundle line that says "not carried" - rather than the "no value"
    this file guessed, and two further sites were about to repeat that guess (CS-EXPENSES, CS-ROLLUPS, CS-ACCOUNTS);
    the precision card is a note, since `screens-core.js:2560-2567` renders a `.card__body` with no `.card__head`, so
    the tab paints eight titles across nine cards and the row now compares each title positionally against the key
    that builds it (CS-CARDS); the same note quotes `0.98` and `0.96` deliberately, being the sentence that names
    them as the figures this tab no longer types, so a whole-document sweep for an authored figure matched the
    negative and the sweep is now scoped to what the tab prints, with the note checked as a mention
    (CS-SAMPLE-the-prototype-indices-appear-only-as-the-negative-they-are-named); and the sign-in step's legacy
    document asks `/api/admin/dashboard`, which the preview answers 503, so that refusal is named with its status
    and required to be present rather than swept under a filter, which keeps any new refusal a red row (CS-CLEAN).
    `apply-27ab.py` took the last one: the scope revision is an integer the read answered that no collection counts,
    the census row refused to pass it through an unnamed exclusion, and the non-counts are now declared beside the
    row in this file that measures each of them
    (CS-CENSUS-every-integer-marker-is-a-count-or-a-revision-this-leg-can-name). No repair loosened a claim to fit
    the answer; each was rewritten against what the shipped screen does, and `apply-27ad.py` then removed the two
    dictionary keys `TEMPLATE_KEYS` had listed twice, so the list's length is the 77 this paragraph states. The two
    sibling legs whose claims this unit moved were corrected in the same way rather than left, and both were re-run
    booted at this head: `identity-relationships-served.mjs` (+10 / -7) moves `#/engineering/costs` from its
    sample-chip list into the bound-but-never-opened list and renames its usage-note case to the four tabs that
    remain, and answered **169/169** over 16 scenarios; `identity-gantt-served.mjs` (+4 / -2) says the same in the
    comment behind `GT-CHIP-no-tab-without-an-answered-read-prints-a-count` and answered **194/194** over 14
    scenarios. Three legs this unit did not touch ran anyway, as the landing gate for the whole bound set:
    `identity-resources-pool.mjs` answered **47/47** over 10 scenarios, `identity-activities-tab.mjs` **99/99**
    over 14 and `identity-wbs-tree.mjs` **125/125** over 14, so every one of the six bound tabs has a booted
    served witness at this head and the four that remain the prototype's have none. All six were run again after the
    carry below landed on this branch, at head `45ee01970`, and returned the same six totals: four answered inside
    `booted-27-merged.log`, and the last two in `act-merged.log` and `res-merged.log` after that chain lost its
    fifth leg to this host - the log stopped growing at 916 bytes for 26 minutes with no node or chrome process
    alive at 83 % load and 1.32 GB of 7.91 free, which is how a run dies here without a test failing.
    `preview-e2e.mjs` (+11 / -10) carries the register's half of the claim: the tab walk now includes `costs`, the
    eleven-id literal ends with it, the live-surface conjunction names `engineering:costs`, and the sample half still
    holds at `engineering:progress`, `engineering:summary` and `portfolio-board`.
    `node --check` is clean on the six modules, the new leg and `bridge.js`, and `git diff --check` is clean.
    Coordinates: this unit inserts 114 dictionary rows, ten cases, a resolver region and a screen, so every live cite
    in this document had to be settled by content and not by offset. `apply-27n.py` moved **82** map numbers under
    the rule the older items use - a cite moves only when the line the cut base carries under the old number is the
    line this tree carries under the new one - and **24** hand needles repaired the claims no coordinate tool can
    see: the two lists in section 5 that still said five ids, the six-tab counts, the "last screen" sentence, the
    chip rule, the bound-list case and the POST-exclusivity passage this unit made false about itself. **50** rows
    were held for a human read instead of moved: **22** sit inside coordinate-history prose (an arrow pair, a
    log-quoted number, a paragraph naming a head) where rewriting the digits would falsify another unit's evidence,
    **11** are arrow pairs, **7** are bare cites whose target line is not unique in the base file, **5** are lines
    this unit rewrote, **3** whose neighbour moved, **1** past the base end, and **1** a range whose two ends shift
    by different amounts. `ranges-27n.py` covered the blind spot in that arithmetic - the ranges that *span* an
    insertion - and found **5**, of which four the needles already carried and one (`screens-eng.js:92-100`) is
    item 26's own record. `shift-27c.py` then swept the shipped files and both suites, and `apply-27o.py` re-pointed
    **10** coordinate values in **8** needle edits outside the map, with the text at each destination proved -
    the `screens-eng.js:482` cite in the four-preference-case note at `app.js:2676`, two cites in `source.js`,
    two in `identity-source.test.mjs`, and five in the routing suite: the pair the dictionary loop asserts, the
    same pair restated in the comment above it, and the chip-rule range in the leg message. That suite's tuple
    now reads `i18n.js:1712` and `:1497`: `tuple-27.py` planted item 26's
    pair back into `test_the_painted_kpi_basis_states_the_denominator_the_cap_creates` and the case answered
    **1 failed**, then **1 passed** as shipped and **1 passed** again after the file was restored byte for byte.
    `resolve-27.py` reads the finished document's tokens against this tree and resolves each path the way the
    register tool does, and inside this item **0 coordinates do not resolve**. At this head it counted **650**
    tokens document-wide: **618** name a line in this tree, **3** name one only at the cut base this branch was
    cut from, and **29** name neither, and every one of those 32 sits in items 22, 23, 25, 26 or the guardrails
    section, where those units registered the fault rather than inventing a number. The one cite this paragraph's own
    method could not prove is the boot comment item 26 cited as `app.js:3126-3129`: this unit grew it to five lines
    and rewrote its text, so the shift was right and the content proof refused it, and it is re-typed here to
    `:3128-3132` after reading the comment in this tree. Reading rather than shifting also caught a cite
    `apply-27o.py` had carried forward: `source.js:3069` names the twenty-fixture figure the journey asserts at
    `apps/web/e2e/preview-e2e.mjs:6273`, while the `:6275` it had been given is the record field two lines below
    that assertion, so the live comment moves in a file this unit already opens and item 26's ledger keeps the
    number it registered there.
    While this PR was in review `main` moved from `cd0ad2da5` to `3aefe9b1c`, and #2920 landed on this register's
    derived table, so the branch carries it as a merge and re-emits `markdown-path-claims.tsv` rather than trusting
    a textual merge of a generated file. That advance grew `src/construction_pm/preview/runtime.py` by 17 lines at
    three points (`+1` above `:533`, `+8` above `:1584`, `+8` above `:2041`), which moves every older live cite
    below `:2031` by 17: five of them are re-pointed arithmetically to the same text they named at the cut base -
    `:2404`->`:2421` (twice), `:3178`->`:3195`, `:3224`->`:3241`, `:3417-3428`->`:3434-3445`, `:3481`->`:3498` - and
    none of those sentences' claims are touched, because they are other units' records. This unit's own cite above
    is re-pointed by reading instead: `CUBI_AI_ACTIONS_ENABLED` is now consumed at `:2432-2434`. The one
    `production_composition.py` range this document cites, `:2480-2488`, sat above that file's insertions at the head item 27
    measured and stayed where it was then; the AI-credits advance grew the file above it, and the
    number moved by twelve with the text unchanged.    What stays open. **Six of the ten Engineering tabs are bound now** - `resources`, `activities`, `wbs`, `gantt`,
    `relationships` and `costs` - and the counts older items carry are each their own head's arithmetic: item 23's
    "Seven Engineering tabs remain the prototype's at that head", item 25's "exactly three of its tabs were bound",
    item 26's "Five of the ten Engineering tabs are bound now" and its `527`-line `screens-eng.js` and
    `3168`-line `app.js` all stand as written, because this unit's insertions are what make the pair 528 and 3172
    here. Progress, baselines, calendars and reports were the four still the prototype's at that head: item 28
    binds the calendars register, so the count sentence above moves there from six tabs to seven and this
    paragraph keeps the number it measured. This count is a correction this unit owes the reader rather than a
    quiet edit: this
    paragraph, and the sentence item 26's open list carries above, each counted a hand-typed hash as a fifth
    unbound tab, and the shell's tab inventory has ten entries none of them named that - the hash is answered by
    the unknown surface exactly because it names no tab of the workspace, and it is deliberately not the class a
    bound screen owns. Four tabs remain the prototype's at this head, and the whole-set sentence in this item now
    reads four with them. The next unit has to be chosen from the routes rather than from the list: `calendars` is the
    one remaining tab with a read family of its own (`/p6/calendars` answers four addresses and the resolver already
    reads the calendar envelope for the Gantt tab at `source.js:4226`, which is also where item 26's ungated
    `settingsRead.ok` waits for it), `baselines` answers one register route - `/p6/baselines`, which this tab now
    reads at `:5222-5229` - and `progress` answers none at all: no `/p6/progress` path exists in
    `project_lifecycle_routes.py`, so binding that tab means deciding which of the actual and snapshot reads this
    unit made it may reuse, which is a decision rather than a binding. Two follow-ups are this unit's own, because
    the third ran: the costs leg, its
    artifact and both sibling legs were booted at this head, and the Gates paragraph above carries their verdicts
    rather than a promise to fetch them. What this host could not settle is the composed journey in
    `apps/web/e2e/preview-e2e.mjs`, and the reason is measured rather than assumed. Two managed previews answered
    48 ok steps in the same order and stopped on the same assertion - `D:/Temp/u27/pv-run27b.log` on the file this
    unit ships, `D:/Temp/u27/pv-base27.log` on a copy of `apps/web/e2e/preview-e2e.mjs` taken from the cut base
    `cd0ad2da5` with this unit's six hunks absent - and both named
    `the register must report the server total: 5 از 5 پروژه`, which is the assert at
    `preview-e2e.mjs:1385` and appears nowhere else in the file. That sits 897 lines above this unit's first hunk at
    `preview-e2e.mjs:2282` and the copy without them reproduces it exactly, so the register's Persian render is the
    journey's own carry-over and the managed run in CI is the gate that reads it - and it has read it green on this
    branch: the Actions log for head `c1fb94e3d` ends that leg `CUBI full-stack preview E2E passed (181 recorded
    checks)`, with the identity journey's own `ok identity` steps above it. One earlier stop was this
    operator's rather than the branch's: a preview booted by hand omits `CUBI_AI_ACTIONS_ENABLED`, which
    `startManagedRuntime` passes at `preview-e2e.mjs:5553` and the preview reads at
    `src/construction_pm/preview/runtime.py:2432-2434`, so the proposal POST answered `ROUTE_NOT_FOUND` and
    `preview-e2e.mjs:988` refused it as a failure of the canonical service. The earned-value series answers no
    per-period earned value, so the tab
    prints 23 rows, six totals and three clauses with no EV column: a cost-over-time chart needs the platform to
    answer that, not this page to interpolate it. And the accounts register carries no amount while the expense
    register joins to no WBS element, so the rollup card's 48 rows come from the earned-value envelope and the
    eight accounts are a hierarchy only - a screen that put an expense total under an account would be joining two
    families the reads say are unjoined.


28. **The Engineering calendars tab reads the calendar register and answers three follow-ups for every calendar the catalog names.**
    What was wrong here before this unit changed anything. `engineering` is still the sample environment, and at the
    cut base six of its ten tabs were bound: `BOUND_TABS` read `{ engineering: ["resources", "activities", "wbs",
    "gantt", "relationships", "costs"] }` at `source.js:584` and `surfaceMode` answered the environment's own mode
    for any other sub at `:586-589`. So the tab a planner opens to ask which calendars the project runs drew
    `renderCalendars` (`screens-core.js:1956` here), the authored book the sample module carries:
    `calendarBook(calendars, activities, resources)` at `:1958`, `book.scoped(view.scope)` behind the
    Global/Project/Resource chips at `:1960` and `:2029-2031`, rows on `tr.cal-row` carrying `data-cal`, `data-id`
    and `data-scope` at `:2002-2007`, a month grid of `.cal-cell` at `:1981-1991`, and the
    add/modify/delete/undo bar at `:2033-2037`. It asked the platform nothing at all, and the names it printed
    were the module's own (`Global Standard 5 Day`, `NWX Resource Calendar`, `Ramadan Shift Calendar`), which the
    bound screen's own ban list names so they can never reach a served document.
    What this unit bound. `calendars` joins `BOUND_ENVIRONMENTS` at `source.js:34`, which is twelve ids now, and
    the tab list at `:584` under the sentence at `:583`; `surfaceMode` stays at `:586-589` with its rule
    untouched. The resolver's calendars block opens at `:5365` with the three contracts it stamps -
    `p6-calendar-read-api.v1` at `:5365`, `p6-calendar-usage-api.v1` at `:5366`, `p6-calendar-day-facts.v1` at
    `:5367` - and the four section keys at `:5368`. Between them sit the state holder at `:5370`,
    `calendarRecord` at `:5372`, `calendarFollowError` at `:5387`, `runCalendars` at `:5393`, the contract guard
    at `:5405`, `failCalendars` at `:5436`, and the six exports `loadCalendars` `:5444`, `calendarsState`
    `:5451`, `calendarsView` `:5455`, `calendarsSections` `:5461`, the blocked frame `pendingCalendarsView`
    `:5467`, and the two builders `buildCalendarsView` `:5478` and `buildCalendarsSections` `:5524`, to the
    file's end at 5572 lines.
    One catalog GET, three follow-ups per calendar it names, and no write verb. The loader asks `/p6/calendars`
    first and addresses every follow-up by the catalog's own `calendar_id` and `calendar_version` - never by a
    name, an index or a client-side guess - three GETs per row: `/snapshot`, `/uses` and `/day-facts`. The order
    is the point: a follow-up the catalog did not name is not asked, an answerless catalog blocks the tab
    instead of painting an empty register, and a refused follow-up is folded with the route's own code rather
    than re-worded, its figure left null instead of a served zero. Nothing on this tab is asked twice for a
    filter or a selection, and no PUT, PATCH or DELETE is issued or offered.
    What the runtime answered, as the probe and the booted artifact record it (`D:/Temp/ivid/probe-cal.log` and
    `apps/web/e2e/artifacts/identity-calendars-served.json`). The catalog answers three rows on all five
    projects the probe reached (`CUBI-REF-001`, `-002`, `-003`, `preview-nse-02`, `preview-rps-01`), nine
    members each - `base_calendar_id`, `base_calendar_version`, `calendar_id`, `calendar_type`,
    `calendar_version`, `kind`, `name`, `record_revision`, `schedulable` - and on `CUBI-REF-001` the three are
    `CUBI-REF-001-CAL-OFFICE`, `CUBI-REF-001-CAL-SHIFT` and `CUBI-REF-001-CAL-SITE`, every `calendar_version`
    the string `"1"`, every `schedulable` true, named `Office Calendar`, `Specialist / Shift Calendar` and
    `Site Calendar`. The snapshots answer the same read contract and four definition members - `holidays`,
    `system`, `time_period_factors`, `working_weekdays` - printed as the register's own words rather than
    translated into sentences, because a contract member name is not a dictionary key. The usage register
    answers `p6-calendar-usage-api.v1` with `total`, `counts` and `usages`: 163 rows for the office calendar
    (72 `activity_calendar_assignment`, 78 `resource_assignment_calendar`, 13 `resource_calendar_assignment`),
    **zero for the shift calendar with an empty `counts`** - an answered-empty register, not a refusal - and 297
    for the site calendar. The day-facts answer `p6-calendar-day-facts.v1` with one override on every calendar
    probed: `2026-01-01`, `working` false, source `local`. A usage row carries the register's own `kind`,
    `reference_id` and `details`, and the first office row names `CUBI-REF-001-ACT-0001` with `record_revision`
    1.
    What the platform does not answer here, and what the screen therefore does not draw. No route answers a
    working-day expansion or a month grid: the sample screen computed its `.cal-cell` month view on the client
    from the authored book, and this binding refuses to fake that computation. The bound tab prints what the
    four addresses answer - the register, each calendar's definitions, its usage census and its day-facts
    overrides - and nothing between the overrides, which is a server dependency named here rather than a gap
    papered over with a client-side fill.
    The screen. `screens-eng.js:55` is the only route into `renderCalendarsServed` at `screens-core.js:2710`,
    the file's last screen (2830 lines here). Its catalog rows publish `data-cal-row` and `data-cal-version` at
    `:2723`, the catalog table is `data-cal-catalog` at `:2761`, and the detail grid is `data-cal-detail` at
    `:2766`, so the leg reads the DOM rather than a caption. `boundDetails` at `screens-eng.js:43` names six
    surfaces, and the chip rule at `:92-102` gained its seventh arm at `:100`, counting `calendarsView().rows`
    while the read is ready and printing nothing before it - folded onto the same lines the earlier arms sit
    on, so the range this document cites keeps its shape. The nine chrome keys ride the calendar dictionary
    lines in each bundle (`i18n.js:416` en, `:1016` fa), and the WBS tab's usage note at `i18n.js:585` and
    `:1183` now names the three tabs still drawing the prototype instead of four.
    What this unit deleted, and what deleting it left behind. `screens-eng.js` is 528 lines at the cut base and
    528 here (five lines rewritten and none added): the `calendars` dispatch at `:55` replaced the sample
    route, `boundDetails` at `:43` names six surfaces instead of five, and the chip rule carries the seventh
    arm. `renderCalendars` itself is still there at `screens-core.js:1956`, and that is deliberate rather than
    an oversight: the unreachable duplicate `renderEngineering` still routes to it at `:388`, the dead twin
    item 21 counted in its own Gates paragraph instead of quietly deleting. It paints the authored book on a
    function no import reaches, so this document keeps saying so - and the bound witness's `INVENTED` list
    (`apps/web/e2e/identity-calendars-served.mjs`) names the book's own names, which is what stops a future
    reader trusting the twin. This unit orphans no sentence: the nine chrome keys are read by the new renderer,
    and the case appended at the end of `identity-source.test.mjs` asserts their presence in both bundles as a
    census rather than as a claim.
    Gates. Four new cases in `apps/web/identity-source.test.mjs` take the suite from 131 to **135 tests / 135
    pass / 0 fail**: the call census (one catalog read and three follow-ups per calendar it named, and no
    write), the fold (served strings kept as sent, the refused usage register folded with the route's own code
    and a null total instead of a served zero), the blocked path (an answerless catalog blocks the tab instead
    of painting an empty register), and the both-languages census at the file's end; the two screens-core shape
    cases moved with the appended renderer - the relationships case counts the two screens appended after it
    and the costs case bounds its body at the next export - and the loader fixtures are the probe's own rows.
    `tests/test_identity_environment_routing.py` read **51 passed** at item 27's head; the pins this unit moved
    keep it at 51, and this item's own pin makes it **52**. The harness guard answers **71 tests / 71 pass / 0
    fail** and the bridge **12 tests / 12 pass** at this head. The booted legs are the landing gate for the
    whole bound set, run on the bytes this item ships after the chip arm landed: the calendars leg is 527
    lines, 11 scenarios and 42 declared checks and answered **42/42**; the wbs leg **126/126**
    over 14 scenarios; activities **99/99** over 14; resources **47/47**
    over 10; costs **186/186** over 21; relationships **169/169** over
    16; gantt **194/194** over 14 - seven legs, **863** checks over
    **100** scenarios, all green. Two of
    them went red on the way: the first calendars run answered 38 of 40 and named the two faults itself - the
    names agreement compared served names against a 400-character slice of the workspace text, and the family
    census measured the identity shell's boot reads as the tab's own - and the wbs quiet check red-penned the
    shell's own dashboard refusal as its surface's. Both repairs are registered in the headers of
    `u2k4-caleg-fix.py` and `u2k5-wbs-quiet.py` rather than in a claim: the names agreement now takes each
    painted row's own text, the census is cut to the calendar family with the shell's reads recorded beside it,
    and the wbs quiet check measures the two halves the way the resources and calendars legs do. `node --check`
    is clean on the five modules and the seven legs, and `git diff --check` is clean. The pin-bite control
    `pin28-bite.py` changes one figure in the paragraph below, runs only the case meant to notice, and restores
    the bytes it read first - three plants, three reds, the map byte-identical afterwards.
    Coordinates: this unit inserts one resolver region and one screen, and the nine chrome keys ride the
    dictionary's existing calendar lines, so every live cite in this document had to be settled by content and
    not by offset. The live-count prose this unit re-points is the rule the older items use: item 25's one live
    sentence moves from six bound tabs to seven, item 27's sentence freezes to the four still the prototype's
    at that head with the pointer the register writes, the two last-screen claims re-point at the shape case's
    two appended screens, and the boot-comment claim freezes to "counted six at that head" while the comment
    itself grew to seven; two needles in sections 5 and 6 move the seam sentence from six Engineering tab ids
    to seven. The item-27 pin's string moved with the freeze, and that pin's slice now stops at this item's
    heading, which is what "bounded on both ends" has to mean once a unit lands after it. At this head the
    resolver counted **698** tokens document-wide: **669** name a line in this tree and **29**
    name neither. The base-only class is empty at this head - the three offsets item 27 counted there hold suite
    lines now that this unit's pin edits grew the suites under them, which is what the history paragraphs around
    those cites already say rather than a repair - and every neither row sits in the older items or the
    guardrails section, where those units registered the fault rather than inventing a number. Inside this item
    **0 coordinates do not resolve**.
    While this unit carried, `main` advanced under it: the AI-credits line's pull request landed and grew
    `src/construction_pm/http/project_lifecycle_routes.py` by 29 lines at four points,
    `src/construction_pm/http/production_composition.py` by 13 and
    `src/construction_pm/deployment/production_runtime.py` by 5. Twenty-three live tokens in this document name
    text in those three files, and every one of them is re-pointed arithmetically to the same text it named
    before the advance - the window proof is the rule the older carries use, a cite moves only when the line the
    old number names is the line the new number names - and the same numbers quoted in `source.js` at five
    sites, in the costs leg at two and in seven pin strings move in lockstep. The one record sentence that said
    the
    `production_composition.py` range sat above that file's insertions keeps its claim at its own head and names
    what moved it. `markdown-path-claims.tsv` is re-emitted from the tool rather than merged by hand.

    `main` advanced a second time before this unit shipped: the PWRC-24 line and the Interchange panel landed,
    and this branch merged them rather than rebasing, so the bytes the legs below run are the merge. That merge
    adds thirteen net lines to `preview-e2e.mjs` in its schedule-check region, which moves every number the
    appendix gives for text below it, and measuring all seven tokens the appendix and section 2 point into that
    file found a second class beside it: four of them were written before the identity legs grew that file above
    them, so they named the right passage and the wrong line. All seven are re-pointed to the line their own
    sentence claims - the two `WB_ROW_CAP` definitions, the enterprise and workbench call sites, the locale pin's
    comment block and its export - each verified against the shipped bytes by `u2l3-preview-audit.py` rather than
    by arithmetic, and the appendix's one inequality about another unit's diff is frozen to that unit and pointed
    at this one's hunk instead of being left to read as this head's count. No coordinate is added or removed, so
    the census above stands, and the seven legs re-run on the merged bytes because the harness module they import
    from is one of the files the merge moved.

    `main` advanced a third time before this unit shipped, and further than the first two: forty commits and 134
    files. The witness-boot line is the advance that reached this unit's own code. Its new corpus guard reads every
    harness that imports the shared boot, and the calendars leg resolved its preview through an inline expression the
    guard does not recognise, so the boot is now the shape the shared module documents - the module address, the
    module logger, and a health read that precedes the first product request and throws into the teardown that stamps
    the run's own death. Forty-two checks over eleven scenarios are untouched; the leg is five lines longer at 527.
    That merge moves 29 coordinates in this register and 64 more in the shipped code - 37 in the source module, 12 in
    the routing suite, 7 in the fixture suite, 4 in the costs leg, 2 in the copy table, 1 in the shared boot and 1 in
    the selector harness - each re-pointed only where the text the old number named is the text the new number names,
    proved by a window that grows until it matches once. Three name the relationship kwarg in the composition, and
    those move by content rather than by window: the number they carried had pointed at a comment before this merge,
    and the kwarg the sentences describe is read at its own line in the shipped file. The harness cite names another
    line's sync tool whose function was refactored rather than shifted; its tail is found by reading both sides. A
    report-family range in section 1 was forty-two lines off before this merge started and is corrected the same way.
    Seventeen coordinates stay where they are, because their sentences are arithmetic about someone else's advance
    rather than claims about this tree: item 20's pair it records as checked and unmoved, item 23's POST-branch range
    it says it read by hand, and item 27's record of the AI-credits growth. One routing pin quoted a number this
    carry moves and went red before it followed, which is the proof that the pin holds. Nothing here is a coordinate:
    no number is written as an address, so the token count holds at 698, the census printed above stands, and all
    seven booted legs re-run on the merged bytes.
    What stays open. **Seven of the ten Engineering tabs are bound now** - `resources`, `activities`, `wbs`,
    `gantt`, `relationships`, `costs` and `calendars` - and the counts older items carry are each their own
    head's arithmetic: item 27's "Six of the ten Engineering tabs are bound now" is quoted here once and stands
    as written, and its paragraph keeps the number it measured. Progress, baselines and reports are still the
    prototype's, and the tab-count claim stays per-tab for that reason: `engineering` answers `MODE_SAMPLE` at
    `identity-source.test.mjs:402` while seven of its tabs do not. `baselines` answers one register route the
    costs tab already reads and `progress` answers none at all, so binding either is a decision about which
    served reads a screen may reuse rather than a binding. Two owner deferrals stand unchanged: the portfolio
    group selection and the over-cap branch stay Deferred until the input and the permission for them arrive,
    and neither is reported as complete anywhere in this document. The register's own remaining mission work -
    the reports tab, the baselines and progress tabs, the Engineering card and the `MODE_SAMPLE` removal, and
    the `registerTruncated` status, which needs the owner's input and permission - is open work of this line
    rather than a promise here. What this host could not settle is still the composed journey in
    `apps/web/e2e/preview-e2e.mjs`; item 27's disclosure stands unchanged and the managed run in CI is the gate
    that reads it.


## 5. The data contract the screens bind to

`apps/web/identity/assets/js/screens-other.js:10-16` is the seam for four of the five environments, and
stages 2–4 emptied it of the sample module: the file that renders Enterprise, Scenario, Reports and the Assistant
now imports `{ t, tr, fmtNum, fmtDate, pct }` from `i18n.js` and `{ portfolioView, portfolioSectionsFor,
scenarioView, scenarioSections, scenarioAction, reportsView, reportsSections, reportsAction, assistantView,
assistantSections }` from the resolver — **no import from `data.js` at all**, which is what "bound" means there in
a checkable form. The fifth environment is rendered by `screens-core.js`, a file the out-of-scope Engineering
screens share, so its binding is stated per block rather than per file: between the `Workbench` and `Engineering`
banners that screen imports nothing from the sample module — it takes `{ workbenchView, workbenchSections,
workbenchAction, resourcesView, resourcesSections }` from the resolver at `screens-core.js:14`, the Workbench trio
and the two resource resolvers sharing one import line because item 21 binds a tab of this file's own Engineering
screen rather than a sixth environment, and the hoisted `dataState` frame at `screens-core.js:20` is the one refusal
shape all five environments now use. `test_workbench_screen_reads_the_bound_routes_and_prints_only_served_values`
slices exactly that block and refuses it for thirty invented strings, so a regression to `data.js` inside the bound
screen fails the unit gate even though the file keeps its `screens-core.js:6-10` import of `data.js` for Engineering. The labelled
sample module is still read, and still untouched, by the authored pages and the fallback path: `app.js:11`,
`eng-model.js:7`, `screens-core.js:6-10` (Engineering only), `screens-eng.js:8`, and `source.js:19`
(`SAMPLE_PORTFOLIO`, `SAMPLE_PROJECT`) — which is what an environment *would* answer from, with none left unbound.
`identity/assets/js/source.js` owns the choice for a load:

* `portfolioView()` returns **one** source for the whole load — either the sample module or a live model —
  never a merge of the two. A bound environment that has not answered yet returns a *pending* shape with no
  rows, no KPIs and no series, so an in-flight or refused read cannot show authored demo rows for a moment.
* The mode is stated **per environment**, not per document, because the stage binds one environment at a time:
  `BOUND_ENVIRONMENTS` in `source.js` and `IDENTITY_LIVE_ENVIRONMENTS` in
  `apps/web/src/identity-environments.ts` were one list until item 21 put a tab id in the served one, and
  `environmentDataMode(env)` answers from the longer of the two; the card list stayed five, because a bound tab
  is a data id inside Engineering rather than a sixth visual identity, which is the divergence the leg below
  has to assert.
  The list grew `["enterprise"]` → `["enterprise", "scenario"]` → `["enterprise", "scenario", "reports"]` →
  `[…, "assistant"]` → `[…, "workbench"]`, and the card badges follow it, so no identity environment answers
  `identity-sample-set` in this build. The served witness carries both halves of that rule, and every binding
  moved the sample half with it: stage 4 read it from `/identity/workbench` (before that, from `/identity/ai`),
  and stage 5 leaves no unbound document to read it from. The Enterprise leg therefore navigates the same
  Workbench address in the same build and session and asks the module the served document imports:
  `BOUND_ENVIRONMENTS` must be the five environments plus the seven Engineering tab ids, and `environmentDataMode`
  must answer `live-cubi` for each of them, the
  id no identity route can reach (`portfolio-board`) must still answer the sample mode, and the printed status
  line must state a live read and not contain the word "sample". `identity-source.test.mjs` pins the module half
  of the same rule, so the sample mode stays visible in code and unreachable in the product. The two lists are
  pinned as one by `tests/test_identity_environment_routing.py`, so a badge cannot claim an environment the
  resolver has not bound.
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
  the measure date comes from the project's own stored periods, falling back to `workbench/context`'s
  `data_date` when a row stores none (§4 item 13), and the currency is collected from every cost record that
  states one — `p6/expenses` together with `p6/activity-period-actuals`, not the expenses read alone.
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

The reports screen binds to `REPORT_SECTION_KEYS = [meta, evm, series, rollups, milestones, catalogue,
definitions]` — one `data-rep-section` block per key, which is also what the phone-width leg counts — plus
two `data-rep-figure` charts (`curve`, `cost`) and four toolbar controls (`rep-period`, `rep-refresh`,
`rep-export`, `rep-print`):

* `loadReports()` reads the session, the workbench context, `p6/baselines`, `p6/financial-periods`, `p6/wbs`,
  `reports/catalogue`, `reports` and both cost families in parallel. A refused `workbench/context` blocks the
  whole environment rather than degrading the header, because that read is the only thing that names the
  project, its revision and the platform's own reporting date.
* One request shape — `contract_version`, `baseline_id`, `etc_method: "PF_CPI"`, `data_date`, `currency` — is
  sent to `/p6/earned-value` and, with only the contract swapped, to `/p6/earned-value/periods`. The series
  route answers `EVM_REQUEST_UNKNOWN_FIELD` for any extra key, so sharing one object is also the only way the
  two halves of the document are guaranteed to be measured at the same date and baseline.
* The two real dates are kept apart and labelled. The document's Data Date is the stored period it measures
  at, or the platform's `data_date` where the register holds no stored period (§4 item 13); a separate
  `rep.platformDataDate` row prints what `workbench/context` stated. They are equal only when the newest
  CLOSED period happens to end on it, and the witness asserts the two rows independently.
* The currency is read, not assumed: `readCostCurrencies()` collects the distinct codes from `p6/expenses` and
  `p6/activity-period-actuals` together. One value is sent; several are a real conflict, in which case the
  screen sends none and prints the read model's own refusal instead of choosing a currency in the browser.
* Nothing formatted is a claim. Each KPI tile carries the served string in `data-served` and each table cell
  carries it in its `title`, so the witness compares the server's exact decimal text — `0.9752152639584407139915188924`
  — while the visible cell keeps the rounded display. A leg cannot round its way to a number that merely
  agrees.
* A rollup is named only where `p6/wbs` names it: `wbs_rollups[]` answers `wbs_id` and money with no label and
  no parent link, so the table prints the WBS master's `name` for ids the master states and nothing else. The
  root completion percent stays blank for the reason item 8 gives.
* The curve plots the series' own cumulative columns on the read model's `budget_at_completion` axis and draws
  no earned-value line, because the series answers `period_earned_value_available: false`; the cost figure
  plots the rollups the master names. Both carry the series' `limitations[]` in the footnotes verbatim.
* The milestone table and the definition list are stated empty from the reads that answered them, and the
  export control is closed: `GET …/reports` answers `reports: []`, so `exportReport()` refuses with
  `NO_REPORT_DEFINITION` and issues no request. The witness proves the closed state by counting calls, not by
  reading styling.
* Choosing a period re-measures (`selectReportsPeriod`) rather than interpolating a period out of the figures
  already held, and the document is read-only throughout: the leg fails if any PUT, PATCH or DELETE is seen.

The assistant screen binds to `ASSISTANT_SECTION_KEYS = [head, studios, plan, turn, proposals]` — one
`data-ai-section="<key>"` block per key, which is what both the witness and the phone-width leg count. The markers
repeat across the drawer and the page renderers, so the leg compares the *set* of painted keys with the resolver's
list rather than a count of nodes:

* `loadAssistant()` asks two routes and only two: `workbench/context` and `ai/actions/proposals`. The context is
  the spine — it names the actor, the two permissions, the studios, and the revision the turn route demands — so a
  refused context blocks the whole environment with the server's code rather than degrading the header, and an
  answer under another `contract_version` blocks on `CONTRACT_MISMATCH`, the client's own observation, named as one.
  A refused ledger blocks only its own card: the surface still prints the context it has.
* One sentence is two routes. `askAssistant()` posts the typed text to `workbench/command` and to
  `ai/assistant/turn` with the request shapes each route parses and nothing else — `{command, locale,
  correlation_id}` and `{expected_revision, message, language, history}` — and each half of the exchange prints its
  own outcome. `NO_PROJECT_REVISION` exists for the case the context answered without an integer revision, because
  asking the turn route a body it cannot accept would produce a server code the document did not earn.
* The plan card is the command answer, not a summary of it. The four badges print the route's own `intent`,
  `studio`, `status` and `refusal` strings, the question blocks print the route's `prompt` and its `options[].label`
  as buttons that re-ask the chosen label, the fact chips print `facts[]` verbatim, and the trace row states
  `can_open` / `can_execute` as the served booleans. A sentence no studio owns is a *ready* card carrying
  `INTENT_NOT_RESOLVED` — the platform's answer to a question, not a failure of the screen.
* The correlation id is a request token. The client generates one that matches the route's own pattern, and what the
  document paints comes from the parsed answer: `assistantPlanCard` prints `plan.correlationId`
  (`screens-other.js:737`) and the exchange list prints `exchange.plan.correlationId` (`:1070`), both fed by
  `correlationId: payload.correlation_id || null` in the resolver (`source.js:1749`). The locally generated token is
  kept on the exchange for the next request, never for the screen — the routing test refuses the expression that
  would paint it.
* The turn frame is the refusal or the answer, never a paraphrase: `code`, `language` and `contract` are printed
  from the route's reply, and where the reply carries a proposal its status and `requires_human_approval` are
  printed as served. This build cannot answer a turn (§2), so the frame states the literal code and the leg asserts
  that no assistant bubble was composed. **No approval control exists anywhere on this page** — the ledger's
  decision routes belong to the Engineering workspace, and the leg counts zero of them.
* The thread is the load's own memory. There is no thread API, so `turnHistory()` rebuilds the exchange list from
  what this document sent and received, clipped to the turn route's caps (12 entries, 4 000 characters each,
  12 000 in the body, 6 000 for the message) from the oldest end. Nothing is computed: no `toFixed`, no rounding,
  no `reduce` over served rows, and the derived-arithmetic ban in the routing test keeps it that way.

## 6. Isolation guardrails held by this stage

Stage 5 edits eleven files, all of them identity-owned: the five modules under `apps/web/identity/assets/js`
(`app.js`, `i18n.js`, `screens-core.js`, `screens-other.js`, `source.js`), `apps/web/src/identity-environments.ts`
with its test, `apps/web/identity-source.test.mjs`, the existing served witness `apps/web/e2e/preview-e2e.mjs`, this
map, and the one identity tests module `tests/test_identity_environment_routing.py`. The ten code and test files
carry 2 080 insertions over 201 deletions, counted with this map excluded so the sentence cannot be falsified by its
own edit. `apps/web/identity-bridge.test.mjs` is *not* in this diff: stage 4 pinned the bridge there, and binding the
fifth environment needed no new assertion on that side.

The branch is cut from #2815's landing `42c68a230` and carried onto `424adfa55`, which is what `main` names after
#2814, #2816, #2819, #2820, #2818, #2822, #2823 and #2821. That carry moves 41 files and shares exactly one path with
the eleven: the witness harness itself, which #2818 also edited. The two lines' hunks there are in different
passages — #2818 adds an import at `:24` and retires runtime scratch at `:5023`, `:12315` and `:12334`, while this
stage's hunks start at `:1871` and its largest block is the fifth leg at `:4248`-`:4941` — so the carry merged with
no conflict and no hunk of either side moved another. `tests/test_e2e_harness_register_census.py` moved on `main`
twice over this stage (#2816, then #2821 and #2823) while this stage only *runs* that pair — 39 passed in
7.16 s on the carried head — and of the 41 files the carry moves, only that one harness path is also in
this diff. Each stage's diff against `main` is that stage's work and nothing else.

No new harness file is added under `apps/web/e2e/`, because the register census belongs to another line. The fifth
leg is a function appended to the harness that already exists — `runIdentityWorkbenchJourney`, called at
`apps/web/e2e/preview-e2e.mjs:7191` from the same identity Chrome profile as the other four and exported beside them —
and `tests/test_identity_environment_routing.py` pins both halves of that contract, the call site and the export
line, because a leg no harness can import is a leg nothing counts. The same test pins the leg's two read censuses —
the path allowlist and the injected method counter — because a leg that silently lost its injection would still
pass a path census and claim a read-only load it never measured. That module also pins the one passage *outside* the
new function that this stage had to rewrite: with the fifth environment bound there is no unbound identity document
left to read the sample set from, so the Enterprise leg now imports `source.js` inside the served page and asserts
that `BOUND_ENVIRONMENTS` is the five environments plus the seven Engineering tab ids, that `environmentDataMode`
answers `live-cubi` for every one of them, and that the sample mode is still reachable in code for the single id
no identity route can open (`portfolio-board`).
`identity-sample-set` no longer appears anywhere in the harness file.

The four protected files are byte-identical to the carried base and to current `main` — `git hash-object` equals
`git rev-parse HEAD:<path>` equals `git rev-parse origin/main:<path>` for each, checked rather than eyeballed:
`apps/web/app.html` (`50c59fa8b`, unchanged since the `0aa8d2feb` basis of this map), `apps/web/styles.css` and
`apps/web/public/styles.css` (`1b4f9d56c`, which `main` itself moved from `3aadb4850` on the print-sheet line #2809 —
no identity commit ever wrote them), and `apps/web/src/main.ts` (`9acea11ee`). Nothing in an Engineering screen,
stylesheet or route moved in this stage; the Workbench binding is one block inside a file Engineering also reads,
which is why §5 states it per block rather than per file.

Every number below was measured on the certified code head `bd5ac7c44c6e63fc455db1512c1229d2c983eafb`, rather than cited from the pre-carry
tree; this map's own commit is docs-only and changes no measurement, because the three files that name
`CUBI_IDENTITY_DATA_BINDING_MAP` at all (`source.js`, `screens-other.js` and `identity-source.test.mjs`) cite
it inside comments and none of them reads it.

`node --max-old-space-size=1500 node_modules/typescript/bin/tsc --noEmit` exits 0 with no output; `apps/web`
`npm test` exits 0 with ten suites — 3 145, 16, 12, 38, 56, 18, 12, 3, 14 and 14 tests, `fail 0` in each. The
tenth is #2818's `e2e/witness-teardown.test.mjs`, which the carried `main` appended to the package's `test` script
(`identity-source`
grew 31 → 38 with this unit's checks; the `src/*.test.ts` suite moved 3 140 → 3 145 on `main`'s account —
`apps/web/src` holds 3 086 top-level `test(` declarations at `42c68a230` and 3 091 at `79a1e9198`, at `424adfa55` and
at this head, so those five are #2820's, and this unit's own `identity-environments.test.ts` keeps nine of them at
every one while growing 246 → 254 lines); `pytest tests -k identity` gives 251 passed and 44 skipped in 181.70 s
against 248 and 44 at #2815's landing, the whole delta being this module's 23 → 26 `def test_` entries; and the served
witness gives the five spans §3 records.

One local fact is reported rather than edited away. `main()` runs the pre-existing `runEnterpriseJourney` at
`apps/web/e2e/preview-e2e.mjs:7158`, twenty-one lines before the identity block, and that leg asserts English
register copy at `:1385`. This host's Chrome answers Persian: a fresh profile started by the harness's own
`launchChrome()` — which the carried file still gives no `--lang` flag — with no earlier scenario and
`localStorage["cubi:workspace-locale"]` null, reports `navigator.language === "fa"` (languages `fa, en-US, en`) and
paints `5 از 5 پروژه` over the correct five rows, so the whole-harness run stops at a leg that carry cannot reach — no hunk of
item 20's diff lands before `:1871`, and this unit's own hunk in that file is the tab list item 28
cites, which sits well below it. The remedy is already the harness's own (`pinWorkspaceLanguage`, documented at
`:12942`-`:12949` as the cure for exactly this cross-scenario leak and exported at `:13051`), and applying it to an
Engineering leg is that line's decision, not this stage's.
CI runs the entire harness on `en-US` Chrome — `.github/workflows/web.yml:71` invokes
`npm run test:e2e:preview` — and its `web` job is green on the heads this branch sits on (run 51717119270 at
`424adfa55`, run 51705401093 at `d0fa8343a`), so the closed set is witnessed by CI end to end and leg by leg here.
The same head carries one red that is not this line's and not a witness's: the `build` job of
`.github/workflows/deploy-pages.yml` fails at "Verify GitHub Pages configuration" (run 51717119264 at `424adfa55`,
already failing at `d0fa8343a`), which is Pages configuration on trunk. This unit deploys nothing, so the red is
named here instead of being worked around.

The identity family keeps loading no bundle: `type="module"` plain JS only, which
`tests/test_identity_environment_routing.py::test_mounted_identity_files_match_the_reviewed_design_deliverable`
enforces.
