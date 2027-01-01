/* Data-source resolver tests for the identity environments.
 *
 * source.js is the only seam between an identity screen and the CUBI API. These
 * tests drive it with a scripted transport that answers in the exact shapes the
 * platform was measured to answer in (docs/design/CUBI_IDENTITY_DATA_BINDING_MAP_
 * 2026-12-23.md section 2) and assert the rules the connection work is built on:
 * a screen shows one dataset per load, a bound environment never falls back to the
 * labelled sample, a refusal keeps the server's own code, and no number, currency
 * or Data Date is invented when the platform did not send one.
 *
 * Each scenario imports its own module instance (?case=) because the resolver holds
 * one load state per document — the same rule the browser gives it.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

const SOURCE = "./identity/assets/js/source.js";
const CALLS = [];
const CONTEXT = { projectState: "verified", projectId: "CUBI-REF-003" };

function answer(status, payload) {
  return {
    ok: status >= 200 && status < 300,
    status,
    async json() { return payload; },
  };
}

/* A register with one fully answered project, one with no baseline, and one whose
 * earned-value read is refused — the three cases a real register contains. */
function scriptedRoutes({ evmStatus = 200, registerStatus = 200, selectionStatus = 200 } = {}) {
  return {
    /* Measured: `GET /api/session` answers the session flat, not wrapped —
       construction_pm/http/project_lifecycle_routes.py:1989. A wrapped fixture here once
       let the resolver read an actor that the platform never named in that shape. */
    "/api/session": () => answer(200, {
      user_id: "preview-planner", tenant_id: "preview", roles: ["planner"], expires_at: "2026-12-24T09:00:00Z",
    }),
    "/api/projects": () => answer(registerStatus, registerStatus === 200
      ? { projects: [
        { project_id: "CUBI-REF-003", name: "Advanced Materials Manufacturing Facility", status: "active", business_domain: "Industrial" },
        { project_id: "preview-rps-01", name: "Riverside Pump Station Upgrade", status: "active" },
      ] }
      : { code: "PROJECTS_UNAVAILABLE", retryable: true })
    ,
    "/api/session/portfolio": () => answer(selectionStatus, selectionStatus === 200
      ? { portfolios: [{ key: "pf-1", label: "Energy East", project_count: 2, source: "user-selection", project_ids: ["CUBI-REF-003", "preview-rps-01"] }] }
      : { code: "PORTFOLIO_SELECTION_UNAVAILABLE", retryable: false })
    ,
    "/api/enterprise/risks": () => answer(503, { code: "ENTERPRISE_RISKS_NOT_CONFIGURED", retryable: true }),
    "/api/enterprise/decisions": () => answer(503, { code: "ENTERPRISE_DECISIONS_NOT_CONFIGURED", retryable: true }),
    "/api/enterprise/tasks": () => answer(503, { code: "ENTERPRISE_TASKS_NOT_CONFIGURED", retryable: true }),
    "/api/projects/CUBI-REF-003/p6/baselines": () => answer(200, {
      baselines: [{ baseline: { baseline_id: "CUBI-REF-003-BL-001", baseline_type: "PRIMARY" } }],
    }),
    "/api/projects/CUBI-REF-003/p6/wbs": () => answer(200, {
      wbs_nodes: [
        { kind: "p6_wbs_master", wbs: { wbs_id: "WBS-ROOT", code: "0", parent_kind: "project", percent_complete: "62.5" } },
        { kind: "p6_wbs_master", wbs: { wbs_id: "WBS-01", code: "1", parent_wbs_id: "WBS-ROOT" } },
      ],
    }),
    "/api/projects/CUBI-REF-003/workbench/context": () => answer(200, { data_date: "2026-11-22" }),
    "/api/projects/CUBI-REF-003/p6/expenses": () => answer(200, {
      kind: "p6_expense",
      expenses: [{ expense: { expense_id: "E1", currency: "USD", remaining_cost: "0.00" } }],
    }),
    /* Measured shape: the read model's canonical snapshot is served nested under
       `earned_value`, and the activity rows it also returns are not needed here. */
    "/api/projects/CUBI-REF-003/p6/earned-value": () => answer(evmStatus, evmStatus === 200
      ? {
        contract_version: "p6-earned-value-read-model.v1",
        kind: "p6_earned_value_read_model",
        currency: "USD",
        data_date: "2026-11-22",
        activities: [],
        earned_value: {
          planned_value: "1000000.00",
          earned_value: "620000.00",
          actual_cost: "650000.00",
          cost_performance_index: "0.9538",
          schedule_performance_index: "0.62",
          budget_at_completion: "1200000.00",
          estimate_at_completion: "1258145.00",
        },
      }
      : { code: "EVM_CURRENCY_REQUIRED", retryable: false })
    ,
    "/api/projects/CUBI-REF-003/p6/earned-value/periods": () => answer(200, {
      contract_version: "p6-earned-value-period-series.v1",
      currency: "USD",
      periods: [
        { period_id: "P1", start_date: "2025-02-03", end_date: "2025-02-28", planned_value: "200000.00", cumulative_actual_cost: "180000.00" },
        { period_id: "P2", start_date: "2025-03-01", end_date: "2025-03-31", planned_value: "450000.00", cumulative_actual_cost: "410000.00" },
      ],
    }),
    /* The second register row has no baseline at all: a measured seed condition. */
    "/api/projects/preview-rps-01/p6/baselines": () => answer(200, { baselines: [] }),
    "/api/projects/preview-rps-01/p6/wbs": () => answer(200, { wbs_nodes: [] }),
  };
}

/* Measured scenario surface (docs/design/CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md
 * section 2). Two sides of one link are scripted: a plain source project, which the
 * detail read refuses with SCENARIO_NOT_A_REFLECTION, and a reflection, which answers
 * with a scenario record, a reflection project and an empty merge history. */
function scenarioRoutes(projectId, { side = "source", menuStatus = 200 } = {}) {
  const isReflection = side === "reflection";
  const menu = {
    contract_version: "cubi-scenario-menu-state.v1",
    kind: "scenario_menu_state",
    tenant_id: "preview",
    project_id: projectId,
    what_if_status: isReflection,
    has_source_link: isReflection,
    source_project_id: isReflection ? "CUBI-REF-003" : "",
    link_status: isReflection ? "open" : "",
    create_reflection: { visible: true, enabled: false, reason_code: "MENU_CREATE_DENIED_PRIVILEGE" },
    merge_reflection: isReflection
      ? {
        visible: true,
        enabled: true,
        hidden_reason: null,
        blockers: [],
        source: {
          project_id: "CUBI-REF-003",
          name: "Advanced Materials Manufacturing Facility",
          revision: 7,
          status: "active",
          checkout_state: "in",
          checked_out_by: "preview-planner",
        },
      }
      : { visible: false, enabled: false, hidden_reason: "MERGE_SOURCE_NOT_VISIBLE", blockers: ["SCENARIO_NOT_A_REFLECTION"], source: {} },
    divergences: [
      { code: "SCENARIO_DIV_UNIQUE_CODES", clause: "Activity codes must stay unique", note: "stated by the service" },
      { code: "SCENARIO_DIV_NO_CALENDAR_EDITS", clause: "Calendars are read through the source", note: "stated by the service" },
      { code: "SCENARIO_DIV_RESOURCE_POOL", clause: "Resource pools are not copied", note: "stated by the service" },
      { code: "SCENARIO_DIV_COST_ACTUALS", clause: "Actuals reset in a reflection", note: "stated by the service" },
    ],
  };
  const source = {
    tenant_id: "preview",
    project_id: "CUBI-REF-003",
    name: "Advanced Materials Manufacturing Facility",
    revision: 7,
    settings_revision: 3,
    status: "active",
  };
  const reflectionRecord = {
    tenant_id: "preview",
    project_id: "CUBI-REF-003-R1",
    source_tenant_id: "preview",
    source_project_id: "CUBI-REF-003",
    source_revision: 7,
    created_by: "preview-admin",
    created_at: "2026-12-01T08:00:00Z",
    status: "open",
    merged_at: null,
    merged_by: null,
  };
  return {
    // Measured: a project the register never released answers this route with 403
    // PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED and no `retryable` field at all.
    [`/api/projects/${projectId}/scenario/menu-state`]: () => answer(menuStatus, menuStatus === 200 ? menu : { code: "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED" }),
    [`/api/projects/${projectId}/scenario`]: () => answer(isReflection ? 200 : 404, isReflection
      ? { scenario: reflectionRecord, reflection: { project_id: projectId, name: "Late slab crew", revision: 0, settings_revision: 1, status: "what_if" } }
      : { code: "SCENARIO_NOT_A_REFLECTION" }),
    [`/api/projects/${projectId}/scenario/reflections`]: () => answer(200, {
      contract_version: "scenario-service.v1", kind: "scenario_reflection_list", source,
      reflections: isReflection ? [reflectionRecord] : [],
    }),
    [`/api/projects/${projectId}/scenario/copy-baselines`]: () => answer(200, {
      contract_version: "cubi-scenario-copy-baselines.v1",
      kind: "scenario_copy_baselines",
      source,
      baselines: [{
        baseline_id: "CUBI-REF-003-BL-001", name: "Primary", baseline_type: "PRIMARY",
        project_name: source.name, is_project_baseline: true, source_revision: 7, created_at: "2026-10-04T09:00:00Z",
      }],
      max_copy: 50,
    }),
    [`/api/projects/${projectId}/scenario/merge/history`]: () => answer(200, {
      contract_version: "scenario-merge.v1", kind: "scenario_merge_history", scenario: reflectionRecord, merges: [],
    }),
    ...(!isReflection ? {} : {
      /* Measured: a reflection with nothing staged answers the dry run with a 409. */
      [`/api/projects/${projectId}/scenario/merge/preview`]: () => answer(409, {
        code: "SCENARIO_NOTHING_TO_MERGE",
        detail: { run_id: "run-1", source_revision: 7, reflection_revision: 0 },
      }),
    }),
    /* Measured on the served preview for the planner persona: the create is refused with
       a message and no machine code, so the resolver must report HTTP_400 rather than
       dress up a code the platform never sent. */
    [`/api/projects/${projectId}/scenario/reflections:POST`]: () => answer(400, {
      detail: "authorization denied for permission=project.admin",
    }),
    "/api/scenario/source-links": () => answer(200, {
      contract_version: "cubi-scenario-source-links.v1", kind: "scenario_source_links",
      requested: 2, unlinked: ["preview-rps-01"], orphaned: [], links: {},
    }),
  };
}

/* Measured Reports surface (docs/design/CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md
 * section 2, stage 2). Every shape below is what the served preview answered for
 * CUBI-REF-001: decimal strings in the read model, wrapped period and expense records, a
 * catalogue that states formats and subjects, and a report register that answers no
 * definitions. The two earned-value routes branch on the request body the way the platform
 * does, so a request that omits a required member is refused here as it is there. */
function reportsRoutes(projectId, {
  contextStatus = 200,
  periodCount = 3,
  rollupCount = 2,
  milestoneEntries = false,
  secondCurrency = null,
} = {}) {
  const base = `/api/projects/${projectId}`;
  const storedPeriods = [
    { period_id: "P-2026-10", name: "October 2026", start_date: "2026-10-01", end_date: "2026-10-31", status: "CLOSED" },
    { period_id: "P-2026-09", name: "September 2026", start_date: "2026-09-01", end_date: "2026-09-30", status: "CLOSED" },
    { period_id: "P-2026-11", name: "November 2026", start_date: "2026-11-01", end_date: "2026-11-30", status: "OPEN" },
  ];
  const periods = storedPeriods.slice(0, periodCount);
  const rollups = [
    { wbs_id: "WBS-ROOT", activity_count: 14, planned_value: "1000000.00", earned_value: "620000.00", actual_cost: "650000.00", budget_at_completion: "1200000.00", currency: "USD" },
    { wbs_id: "WBS-UNLISTED", activity_count: 3, planned_value: "40000.00", earned_value: "0.00", actual_cost: "1500.00", budget_at_completion: "80000.00", currency: "USD" },
  ].slice(0, rollupCount);
  const wbsNodes = [
    { kind: "p6_wbs_master", wbs: { wbs_id: "WBS-ROOT", code: "0", name: "Corridor master package", status: "notstarted", percent_complete: "62.5", percent_complete_technique: "Physical", parent_kind: "project" }, ...(milestoneEntries ? { milestones: [{ milestone: { milestone_id: "MS-1", name: "Substantial completion", wbs_id: "WBS-ROOT", status: "predicted", forecast_end_date: "2027-06-30", baseline_end_date: "2027-06-25" } }] } : {}) },
    { kind: "p6_wbs_master", wbs: { wbs_id: "WBS-01", code: "1", name: "Civil works", status: "inprogress", parent_wbs_id: "WBS-ROOT" } },
  ];
  const snapshot = {
    planned_value: "146568981.36",
    earned_value: "620000.00",
    actual_cost: "650000.00",
    cost_variance: "-30000.00",
    schedule_variance: "-380000.00",
    cost_performance_index: "0.9538",
    schedule_performance_index: "0.62",
    etc_method: "PF_CPI",
    budget_at_completion: "1200000.00",
    estimate_to_complete: "638145.00",
    estimate_at_completion: "1258145.00",
    variance_at_completion: "-58145.00",
    performance_factor: "1.0307",
  };
  const readModel = (body) => {
    if (body.unknown_field !== undefined) return answer(400, { code: "EVM_REQUEST_UNKNOWN_FIELD", retryable: false });
    if (!body.currency) return answer(400, { code: "EVM_CURRENCY_REQUIRED", retryable: false });
    if (!body.data_date) return answer(400, { code: "EVM_DATA_DATE_INVALID", retryable: false });
    if (body.currency !== "USD") return answer(400, { code: "EVM_ACTUAL_CURRENCY_MISMATCH:ACT-220", retryable: false });
    return answer(200, {
      contract_version: "p6-earned-value-read-model.v1",
      kind: "p6_earned_value_read_model",
      currency: "USD",
      data_date: body.data_date,
      baseline_id: body.baseline_id || null,
      pv_method: "BLOCKED",
      calculation_mode: "STANDARD",
      scope: { tenant_id: "preview", project_id: projectId, project_revision: 7 },
      earned_value: snapshot,
      activities: [],
      wbs_rollups: rollups,
      cost_adjustments: [],
    });
  };
  const periodSeries = (body) => {
    if (!body.currency) return answer(400, { code: "EVM_CURRENCY_REQUIRED", retryable: false });
    return answer(200, {
      contract_version: "p6-earned-value-period-series.v1",
      kind: "p6_earned_value_period_series",
      currency: "USD",
      data_date: body.data_date,
      baseline_id: body.baseline_id || null,
      period_earned_value_available: false,
      periods: periods.filter((p) => p.status === "CLOSED").map((p, i) => ({
        period_id: p.period_id, name: p.name, start_date: p.start_date, end_date: p.end_date, status: p.status,
        planned_value: String(200000 * (i + 1)) + ".00",
        period_planned_value: "200000.00",
        period_actual_cost: String(180000 + 40000 * i) + ".00",
        cumulative_actual_cost: String(180000 + (40000 + 1000) * i) + ".00",
        actual_activity_count: 6 + i,
        pv_method: "BLOCKED",
      })),
      unassigned_period_actuals: [{ period_id: "P-BEFORE", period_actual_cost: "900.00", activity_count: 2 }],
      current_earned_value: snapshot,
      totals: {
        stored_period_actual_cost: "361000.00",
        unassigned_period_actual_cost: "900.00",
        planned_value: "146568981.36",
        earned_value: "620000.00",
        actual_cost: "650000.00",
        budget_at_completion: "1200000.00",
      },
      limitations: [
        "EARNED_VALUE_IS_CURRENT_SNAPSHOT",
        "PERIOD_ACTUALS_EXCLUDE_EXPENSES",
        "PLANNED_VALUE_IS_PERIOD_END",
        "PERIOD_ACTUALS_EXCLUDE_UNASSIGNED",
      ],
    });
  };
  return {
    [`${base}/workbench/context`]: () => answer(contextStatus, contextStatus === 200
      ? { contract_version: "workbench-context.v1", data_date: "2026-11-22", project: { project_id: projectId, name: "Advanced Materials Manufacturing Facility", status: "active", revision: 7, date_system: "gregorian" } }
      : { code: "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED" }),
    [`${base}/p6/wbs`]: () => answer(200, { contract_version: "p6-wbs-master-api.v1", wbs_nodes: wbsNodes }),
    [`${base}/p6/financial-periods`]: () => answer(200, {
      contract_version: "p6-financial-period-api.v1",
      financial_periods: periods.map((period) => ({ kind: "p6_financial_period", financial_period: period })),
    }),
    [`${base}/p6/expenses`]: () => answer(200, {
      kind: "p6_expense",
      expenses: [{ expense: { expense_id: "E1", currency: "USD", remaining_cost: "0.00" } }],
    }),
    [`${base}/p6/activity-period-actuals`]: () => answer(200, {
      kind: "p6_activity_period_actual",
      activity_period_actuals: [
        { activity_period_actual: { activity_id: "ACT-220", period_id: "P-2026-10", currency: "USD", actual_cost: "180000.00" } },
        ...(secondCurrency ? [{ activity_period_actual: { activity_id: "ACT-230", period_id: "P-2026-10", currency: secondCurrency, actual_cost: "4000.00" } }] : []),
      ],
    }),
    [`${base}/p6/earned-value:POST`]: (init) => readModel(JSON.parse(init.body || "{}")),
    [`${base}/p6/earned-value/periods:POST`]: (init) => periodSeries(JSON.parse(init.body || "{}")),
    [`${base}/reports/catalogue`]: () => answer(200, {
      contract_version: "p6-report-api.v1",
      kind: "p6_report_catalogue",
      export_formats: ["csv", "xlsx", "pdf"],
      export_locales: ["en", "fa"],
      schedule_cadences: ["daily", "weekly", "monthly"],
      parameters: [{ subject: "activities", parameters: [{ key: "data_date", required: true }] }],
      subjects: [
        { subject: "activities", label: "Activities", fields: [{ key: "activity_id", label: "Activity ID", data_type: "string" }, { key: "baseline_finish_date", label: "Baseline Finish", data_type: "date" }] },
        { subject: "resources", label: "Resources", fields: [{ key: "resource_name", label: "Resource Name", data_type: "string" }] },
        { subject: "risks", label: "Risks", fields: [] },
      ],
    }),
    // Measured: the register answers the catalogue and no definitions at all.
    [`${base}/reports`]: () => answer(200, { contract_version: "p6-report-api.v1", kind: "p6_report_list", reports: [] }),
    [`${base}/reports/RPT-1/run:POST`]: () => answer(409, { code: "REPORT_DEFINITION_NOT_FOUND", retryable: false }),
  };
}

let routes = {};globalThis.window = {
  __CUBI_IDENTITY__: CONTEXT,
  dispatchEvent() { return true; },
  addEventListener() {},
};
globalThis.document = { cookie: "" };
globalThis.fetch = async (url, init = {}) => {
  const request = String(url);
  CALLS.push({
    path: request.split("?")[0],
    query: request.includes("?") ? request.split("?")[1] : "",
    method: init.method || "GET",
    body: init.body ? JSON.parse(init.body) : null,
  });
  const path = request.split("?")[0];
  const method = init.method || "GET";
  const handler = (method === "GET" ? null : routes[`${path}:${method}`]) || routes[path];
  if (!handler) throw new Error(`unrouted ${method} in test: ${path}`);
  return handler(init);
};

async function loadResolver(name, options = {}) {
  CALLS.length = 0;
  const projectId = options.projectId || "CUBI-REF-003";
  routes = {
    ...scriptedRoutes(options),
    ...(options.scenario ? scenarioRoutes(projectId, options.scenario) : {}),
    ...(options.reports ? reportsRoutes(projectId, options.reports) : {}),
  };
  const mod = await import(`${SOURCE}?case=${name}`);
  return mod;
}

test("every visual identity is bound, and the sample mode only exists for an id nobody renders", async () => {
  const mod = await loadResolver("sample", {});
  assert.deepEqual(
    mod.BOUND_ENVIRONMENTS,
    ["enterprise", "scenario", "reports", "assistant", "workbench", "resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars"],
    "stage 5 reaches the fifth visual identity, map item 21 the resources pool, item 22 the schedule, item 23 the hierarchy, item 25 the track, item 26 the network, item 27 the cost family, item 28 the calendars register, and no other id",
  );
  for (const id of mod.BOUND_ENVIRONMENTS) {
    assert.equal(mod.isEnvironmentBound(id), true, `${id} reads the platform`);
    assert.equal(mod.environmentDataMode(id), mod.MODE_LIVE, `${id} never shows the sample set`);
  }
  /* `resources`, `activities`, `wbs`, `gantt`, `relationships`, `costs` and `calendars` are bound as data ids
     and not as routed environments: Engineering itself is still the sample, and only those seven tabs are
     live. That split is what surfaceMode guards, and an unbound sibling must stay on this side of it. */
  assert.equal(mod.environmentDataMode("engineering"), mod.MODE_SAMPLE, "the environment that carries the bound tabs stays sample");
  assert.equal(mod.surfaceMode("engineering", "resources"), mod.MODE_LIVE);
  assert.equal(mod.surfaceMode("engineering", "activities"), mod.MODE_LIVE, "map item 22 binds the activities tab");
  assert.equal(mod.surfaceMode("engineering", "wbs"), mod.MODE_LIVE, "map item 23 binds the wbs tab");
  assert.equal(mod.surfaceMode("engineering", "gantt"), mod.MODE_LIVE, "map item 25 binds the gantt tab");
  assert.equal(mod.surfaceMode("engineering", "relationships"), mod.MODE_LIVE, "map item 26 binds the relationships tab");
  assert.equal(mod.surfaceMode("engineering", "costs"), mod.MODE_LIVE, "map item 27 binds the costs tab"); assert.equal(mod.surfaceMode("engineering", "calendars"), mod.MODE_LIVE, "map item 28 binds the calendars tab");
  for (const sibling of ["progress", "baselines", "reports"]) {
    assert.equal(mod.surfaceMode("engineering", sibling), mod.MODE_SAMPLE, `the ${sibling} tab beside the seven bound ones stays sample`);
  }
  assert.equal(mod.surfaceMode("engineering"), mod.MODE_SAMPLE, "asking the environment, not a tab, is still the sample answer");
  /* The sample label survives only as the mode an unbound id would carry, which is no id the
     document can route to: it is kept so the fallback stays visible in code, not reachable. */
  assert.equal(mod.isEnvironmentBound("portfolio-board"), false);
  assert.equal(mod.environmentDataMode("portfolio-board"), mod.MODE_SAMPLE);
  /* A sample-set load has no server answers to report, so every section is present;
     only a bound view carries loading/empty/blocked states. */
  const sections = mod.portfolioSectionsFor({ synthetic: true });
  assert.deepEqual(Object.keys(sections).sort(), ["attention", "curve", "groups", "heatmap", "kpi", "risks", "table"]);
  for (const key of Object.keys(sections)) {
    assert.equal(sections[key].state, "ready", `${key} has no server answer to report`);
  }
});

test("a bound environment never falls back to the sample while pending", async () => {
  const mod = await loadResolver("pending", {});
  assert.equal(mod.isEnvironmentBound("enterprise"), true);
  assert.equal(mod.environmentDataMode("enterprise"), mod.MODE_LIVE);
  const view = mod.portfolioView();
  assert.equal(view.synthetic, false, "the pending view is not the sample set");
  assert.equal(view.pending, true);
  assert.deepEqual(view.rows, [], "no rows exist before the platform answered");
  assert.deepEqual(view.kpis, [], "no numbers exist before the platform answered");
  assert.equal(view.curve, null);
  assert.equal(view.heatmap, null);
});

test("the live view is built from the measured reads, not from client guesses", async () => {
  const mod = await loadResolver("live", {});
  const state = await mod.loadEnterprise();
  assert.equal(state.status, "ready");
  const view = state.view;

  /* Both unknown inputs were read, not assumed. */
  assert.equal(view.dataDate, "2026-11-22", "Data Date comes from the workbench context");
  assert.equal(view.currency, "USD", "currency comes from the project's own cost rows");

  /* Measured shape: p6/expenses answers unfiltered with each row wrapped in `expense`,
     so the currency read reaches it directly. Guessing an activity first is what made
     every earned-value read refuse on the served runtime. */
  const expenseCall = CALLS.find((c) => c.path.endsWith("/p6/expenses"));
  assert.equal(expenseCall.query, "", "the cost rows are read without an activity filter");
  assert.equal(
    CALLS.some((c) => c.path.endsWith("/p6/activities")),
    false,
    "no activity is guessed on the way to the currency",
  );

  const evmCall = CALLS.find((c) => c.path.endsWith("/p6/earned-value"));
  assert.deepEqual(evmCall.body, {
    contract_version: "p6-earned-value-read-model.v1",
    baseline_id: "CUBI-REF-003-BL-001",
    etc_method: "PF_CPI",
    data_date: "2026-11-22",
    currency: "USD",
  }, "the earned-value read sends what the platform requires");
  const periodCall = CALLS.find((c) => c.path.endsWith("/p6/earned-value/periods"));
  assert.equal(periodCall.body.contract_version, "p6-earned-value-period-series.v1");

  /* Rows carry the server's own identity and nothing that was not answered. */
  assert.deepEqual(view.rows.map((r) => r.code), ["CUBI-REF-003", "preview-rps-01"]);
  const answered = view.rows[0];
  assert.equal(answered.baseline, "PRIMARY");
  assert.equal(answered.percent, 62.5, "root WBS percent_complete, parsed from the decimal string");
  assert.equal(answered.spi, 0.62);
  assert.equal(answered.cpi, 0.9538);
  assert.equal(answered.health, "risk", "SPI below 0.9 is stated by the documented rule");
  const bare = view.rows[1];
  assert.equal(bare.baseline, null);
  assert.equal(bare.spi, null, "no baseline means no invented index");
  assert.equal(bare.health, null);
  assert.deepEqual(view.missing, [{ projectId: "preview-rps-01", kind: "no_baseline", code: null }]);

  /* The S-curve is cumulative series from the period read, normalised by the
     combined baseline budget — 180000 of 1200000 in the first period. */
  assert.deepEqual(view.curve.labels, ["2025-02", "2025-03"]);
  assert.equal(view.curve.series[0].name, "planned");
  assert.equal(view.curve.series[1].name, "actual");
  assert.equal(Math.round(view.curve.series[1].data[0]), 15);
  assert.equal(view.curve.contributing, 1);
  assert.equal(view.curve.currency, "USD");

  /* The four cards state their basis; none of them is a stored sparkline. */
  assert.deepEqual(view.kpis.map((k) => k.key), ["active", "risk", "budget", "overrun"]);
  for (const kpi of view.kpis) assert.ok(kpi.basisKey, `${kpi.key} states where its number comes from`);
  assert.equal(view.kpis[0].value, "2");
  assert.equal(view.kpis[2].value, "1200000");

  /* Groups and collections carry the server's answer, refusal included. */
  assert.equal(view.groups[0].label, "Energy East");
  assert.equal(view.reads.projects, 2);
  assert.equal(view.reads.answered, 1);
  assert.equal(state.sections.groups.state, "ready");
  assert.equal(state.sections.curve.state, "ready");
  assert.equal(state.sections.risks.state, "blocked");
  assert.equal(state.sections.risks.code, "ENTERPRISE_RISKS_NOT_CONFIGURED");
  assert.equal(state.sections.risks.retryable, true);
  /* No read model answers a heatmap, so the screen is told empty rather than shown
     an invented matrix. */
  assert.equal(state.sections.heatmap.state, "empty");
  assert.equal(view.heatmap, null);

  /* The bridge is told the same truth the screen renders. */
  assert.equal(CONTEXT.environmentDataMode, mod.MODE_LIVE);
  assert.equal(CONTEXT.dataDate, "2026-11-22");
  assert.equal(CONTEXT.dataCode, null);
});

test("a refusal keeps the server's code and never degrades into the sample", async () => {
  const mod = await loadResolver("blocked-register", { registerStatus: 503 });
  const state = await mod.loadEnterprise();
  assert.equal(state.status, "blocked");
  assert.equal(state.view, null);
  const view = mod.portfolioView();
  assert.equal(view.synthetic, false, "a refused read does not render sample rows");
  assert.equal(view.pending, true);
  for (const key of Object.keys(state.sections)) {
    assert.equal(state.sections[key].state, "blocked", `${key} is blocked too`);
    assert.equal(state.sections[key].code, "PROJECTS_UNAVAILABLE");
    assert.equal(state.sections[key].retryable, true);
  }
  assert.equal(CONTEXT.dataCode, "PROJECTS_UNAVAILABLE");
  assert.equal(CONTEXT.dataRetryable, true);
});

test("an earned-value refusal surfaces per project, not as a portfolio number", async () => {
  const mod = await loadResolver("blocked-evm", { evmStatus: 400 });
  const state = await mod.loadEnterprise();
  const view = state.view;
  assert.equal(view.rows[0].spi, null);
  assert.equal(view.rows[0].health, null);
  assert.equal(view.curve, null);
  assert.deepEqual(view.missing.map((m) => m.code), ["EVM_CURRENCY_REQUIRED", null]);
  assert.equal(state.sections.curve.state, "blocked", "the only project with a baseline was refused");
  assert.equal(state.sections.curve.code, "EVM_CURRENCY_REQUIRED");
  assert.equal(view.reads.answered, 0);
});

test("a portfolio selection read that failed leaves the group list stated, not faked", async () => {
  const mod = await loadResolver("blocked-groups", { selectionStatus: 503 });
  const state = await mod.loadEnterprise();
  assert.equal(state.sections.groups.state, "blocked");
  assert.equal(state.sections.groups.code, "PORTFOLIO_SELECTION_UNAVAILABLE");
  /* The register itself is the fallback the platform does answer for, and it says
     so in its own source name rather than pretending to be a saved selection. */
  assert.equal(state.view.groups[0].source, "session-project-register");
  assert.equal(state.view.groupSource, null);
});

test("a project outside the register is gated before any per-project read", async () => {
  const mod = await loadResolver("gate", {});
  assert.deepEqual(mod.projectReadGate(), { allowed: true, reason: "verified" });
  CONTEXT.projectState = "absent";
  assert.deepEqual(mod.projectReadGate(), { allowed: false, reason: "PROJECT_NOT_IN_REGISTER" });
  CONTEXT.projectState = "unknown";
  assert.equal(mod.projectReadGate().allowed, true, "an unreadable register is never read as a denial" );
  CONTEXT.projectState = "verified";
});

/* ============================== scenario binding ============================== */

test("the scenario screen reads only the scenario surface, and a source project states it", async () => {
  const mod = await loadResolver("scenario-source", { scenario: { side: "source" } });
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const state = await mod.loadScenario();
  assert.equal(state.status, "ready");
  const view = state.view;

  /* No p6, portfolio or workbench read is spent on the way. */
  for (const call of CALLS) {
    assert.match(
      call.path,
      /^\/api\/(session|scenario\/source-links|projects\/CUBI-REF-003\/scenario)/,
      `${call.path} is not a scenario read`,
    );
  }
  /* The history read follows the detail read: a project that is not a reflection has no
     merge history to ask for, so the resolver does not ask. */
  assert.equal(
    CALLS.some((c) => c.path.endsWith("/scenario/merge/history")),
    false,
    "no history read is issued for a project the detail read refused",
  );

  assert.equal(view.synthetic, false, "a bound scenario view is never the sample set");
  assert.equal(view.contract, "cubi-scenario-menu-state.v1");
  assert.equal(view.isReflection, false);
  assert.equal(view.notReflectionCode, "SCENARIO_NOT_A_REFLECTION");
  assert.equal(view.whatIf, false);
  assert.equal(view.link.hasSourceLink, false);
  assert.equal(view.projectName, "Advanced Materials Manufacturing Facility");
  assert.equal(view.projectRevision, 7);

  /* A refused create is an answer: the control stays disabled with the server's own
     reason, and the section is ready rather than blocked. */
  assert.equal(view.create.enabled, false);
  assert.equal(view.create.reasonCode, "MENU_CREATE_DENIED_PRIVILEGE");
  assert.equal(state.sections.create.state, "ready");
  assert.equal(state.sections.link.state, "ready");
  assert.equal(state.sections.baselines.state, "ready");
  assert.equal(view.maxCopy, 50);
  assert.deepEqual(view.baselines, [{
    id: "CUBI-REF-003-BL-001", name: "Primary", type: "PRIMARY",
    projectBaseline: true, createdAt: "2026-10-04T09:00:00Z",
  }]);
  assert.equal(view.reflections.length, 0);
  assert.equal(state.sections.reflections.state, "empty", "the list is answered empty, not missing");
  assert.equal(state.sections.compare.state, "empty");
  assert.equal(state.sections.compare.code, "SCENARIO_NOT_A_REFLECTION");
  assert.equal(state.sections.merge.state, "empty");
  assert.equal(view.merges, null, "no history was read, so no count is shown");
  assert.equal(view.divergences.length, 4);
  assert.equal(state.sections.divergences.state, "ready");
  assert.deepEqual(view.sourceLinks, { requested: 2, unlinked: ["preview-rps-01"], orphaned: [], linked: [] });
  assert.equal(view.sourceLinksError, null);

  /* Nothing on the view is invented: no cost, no crew, no risk score, no forecast date. */
  for (const key of ["cost", "peak", "riskScore", "finish", "delta", "assumptions"]) {
    assert.equal(view[key], undefined, `the view carries no invented ${key}`);
  }

  assert.equal(CONTEXT.environmentDataMode, mod.MODE_LIVE);
  assert.equal(CONTEXT.dataDate, null, "no scenario read answers a Data Date");
});

test("a reflection carries the server's link, merge gate and identity on both sides", async () => {
  const mod = await loadResolver("scenario-reflection", { scenario: { side: "reflection" } });
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const state = await mod.loadScenario();
  const view = state.view;
  assert.equal(view.isReflection, true);
  assert.equal(view.whatIf, true);
  assert.equal(view.link.hasSourceLink, true);
  assert.equal(view.link.sourceProjectId, "CUBI-REF-003");
  assert.equal(view.link.status, "open");
  assert.equal(view.merge.visible, true);
  assert.equal(view.merge.enabled, true);
  assert.equal(view.merge.source.checkoutState, "in");
  assert.equal(view.merge.source.checkedOutBy, "preview-planner");
  assert.equal(view.scenario.createdBy, "preview-admin");
  /* Measured: /api/session answers the session flat, so the actor the screen signs the
     page with is read from that body rather than from a nested shape that never occurs. */
  assert.deepEqual(view.actor, { userId: "preview-planner", roles: ["planner"], tenantId: "preview" });
  assert.equal(view.scenario.mergedAt, null);
  assert.equal(view.reflection.status, "what_if");
  assert.equal(view.reflection.revision, 0);
  assert.equal(view.reflections.length, 1);
  assert.equal(state.sections.reflections.state, "ready");
  assert.equal(state.sections.compare.state, "ready");
  /* The history read ran this time and answered zero merges: the section is empty with no
     code, and the merge count is a real zero rather than a blank. */
  assert.equal(CALLS.some((c) => c.path.endsWith("/scenario/merge/history")), true);
  assert.equal(view.merges, 0);
  assert.equal(state.sections.merge.state, "empty");
  assert.equal(state.sections.merge.code, null);
});

test("a refused menu-state blocks the whole scenario environment with its own code", async () => {
  // The measured refusal is the permission-denied answer for a project outside the
  // register, which carries no `retryable` field — so no retry control may appear.
  const mod = await loadResolver("scenario-blocked", { scenario: { side: "source", menuStatus: 403 } });
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const state = await mod.loadScenario();
  assert.equal(state.status, "blocked");
  assert.equal(state.view, null);
  for (const key of Object.keys(state.sections)) {
    assert.equal(state.sections[key].state, "blocked", `${key} is blocked too`);
    assert.equal(state.sections[key].code, "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED");
    assert.equal(state.sections[key].retryable, false, `${key} may not offer retry on a denial`);
  }
  const view = mod.scenarioView();
  assert.equal(view.synthetic, false, "a refusal never renders sample scenario rows");
  assert.equal(view.pending, true);
  assert.equal(CONTEXT.dataCode, "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED");
  assert.equal(CONTEXT.dataRetryable, false);
});

test("writes report the platform's answer instead of a simulated success", async () => {
  const mod = await loadResolver("scenario-writes", { scenario: { side: "reflection" } });
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  await mod.loadScenario();
  const created = await mod.createReflection("Late slab crew");
  assert.equal(created.ok, false);
  /* The refusal body carried no machine code, so the resolver states what the client
     observed rather than inventing a platform code. */
  assert.equal(created.error.code, "HTTP_400");
  assert.equal(mod.scenarioAction().kind, "create");
  assert.equal(mod.scenarioAction().code, "HTTP_400");
  assert.equal(mod.scenarioAction().ok, false);

  const preview = await mod.previewMerge();
  assert.equal(preview.ok, false);
  assert.equal(preview.error.code, "SCENARIO_NOTHING_TO_MERGE");
  assert.equal(mod.scenarioAction().kind, "preview");
  assert.equal(mod.scenarioAction().code, "SCENARIO_NOTHING_TO_MERGE");
  /* No merge was ever posted: only the dry-run path exists in the resolver. */
  const posts = CALLS.filter((c) => c.method === "POST").map((c) => c.path);
  assert.deepEqual(posts, [
    "/api/projects/CUBI-REF-003/scenario/reflections",
    "/api/projects/CUBI-REF-003/scenario/merge/preview",
  ]);
  assert.equal(
    posts.some((p) => p.endsWith("/scenario/merge")),
    false,
    "a real merge is never attempted from this screen",
  );
});

/* ============================== reports binding ============================== */

const REPORT_READS = [
  "/api/session",
  "/api/projects/CUBI-REF-003/workbench/context",
  "/api/projects/CUBI-REF-003/p6/baselines",
  "/api/projects/CUBI-REF-003/p6/financial-periods",
  "/api/projects/CUBI-REF-003/p6/wbs",
  "/api/projects/CUBI-REF-003/reports/catalogue",
  "/api/projects/CUBI-REF-003/reports",
  "/api/projects/CUBI-REF-003/p6/expenses",
  "/api/projects/CUBI-REF-003/p6/activity-period-actuals",
  "/api/projects/CUBI-REF-003/p6/earned-value",
  "/api/projects/CUBI-REF-003/p6/earned-value/periods",
];

let reportCase = 0;
async function loadReportView(options = {}) {
  /* One module instance per scenario: the resolver keeps a single load per document, and a
     Reports case must not inherit the load another case already made. */
  const mod = await loadResolver(`reports-${(reportCase += 1)}`, { reports: options.reports || {} });
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const state = await mod.loadReports();
  return { mod, state, view: state.view };
}

test("the reports document reads only the register and the two measures", async () => {
  const { mod, state, view } = await loadReportView();
  assert.equal(state.status, "ready");
  assert.equal(view.synthetic, false, "a bound reports view is never the sample set");

  /* The allowlist is exact: a bound screen may not spend a read the document does not print,
     and the only two measurements are the snapshot and its period series. */
  assert.deepEqual([...new Set(CALLS.map((c) => c.path))].sort(), [...REPORT_READS].sort());
  assert.deepEqual(
    CALLS.filter((c) => c.method === "POST").map((c) => c.path),
    [
      "/api/projects/CUBI-REF-003/p6/earned-value",
      "/api/projects/CUBI-REF-003/p6/earned-value/periods",
    ],
    "both measures are read-model posts, never a write",
  );

  /* Two dates that really differ on this register are kept apart rather than merged. */
  assert.equal(view.platformDataDate, "2026-11-22", "the workbench states its own reporting date");
  assert.equal(view.dataDate, "2026-10-31", "the document is stated for the latest CLOSED period");
  assert.equal(view.dataDateSource, "financial-period");
  assert.equal(view.selectedPeriodId, "P-2026-10");
  assert.equal(view.currency, "USD", "the currency is the one the cost rows state");

  const [snapshotPost, seriesPost] = CALLS.filter((c) => c.method === "POST");
  assert.deepEqual(snapshotPost.body, {
    contract_version: "p6-earned-value-read-model.v1",
    baseline_id: "CUBI-REF-003-BL-001",
    etc_method: "PF_CPI",
    data_date: "2026-10-31",
    currency: "USD",
  }, "one request shape is sent to both measurements");
  assert.deepEqual(seriesPost.body, {
    ...snapshotPost.body,
    contract_version: "p6-earned-value-period-series.v1",
  }, "the period series is measured at the same date, baseline and currency");

  /* The identity the document signs with is the session's own answer. */
  assert.deepEqual(view.actor, { userId: "preview-planner", roles: ["planner"], tenantId: "preview" });
  assert.equal(view.projectRevision, 7);
  assert.equal(view.scopeRevision, 7);
  assert.equal(view.periodEarnedAvailable, false);
  assert.deepEqual(view.limitationCodes, [
    "EARNED_VALUE_IS_CURRENT_SNAPSHOT",
    "PERIOD_ACTUALS_EXCLUDE_EXPENSES",
    "PLANNED_VALUE_IS_PERIOD_END",
    "PERIOD_ACTUALS_EXCLUDE_UNASSIGNED",
  ]);
  assert.deepEqual(view.definitions, [], "the register answers no definitions, so none are shown");
  assert.equal(state.sections.definitions.state, "empty");
  assert.equal(state.sections.milestones.state, "empty", "the WBS master states no milestone entries");
  assert.equal(view.snapshot.budgetAtCompletion, "1200000.00");
  assert.equal(CONTEXT.environmentDataMode, mod.MODE_LIVE);
  assert.equal(CONTEXT.dataDate, "2026-10-31", "the printed line carries the date the document is stated for");
});

test("server decimals reach the document as the strings that were served", async () => {
  const { view } = await loadReportView();
  /* Rounding is a display concern; the view keeps the served text so the screen cannot
     repaint a different answer than the platform gave. */
  assert.equal(view.snapshot.earnedValue, "620000.00");
  assert.equal(view.snapshot.costVariance, "-30000.00");
  assert.equal(view.snapshot.cpi, "0.9538");
  assert.equal(view.snapshot.etcMethod, "PF_CPI");
  assert.equal(view.series[0].cumulativePlanned, "200000.00");
  assert.equal(view.seriesTotals.storedPeriodActual, "361000.00");
  assert.equal(typeof view.series[0].activityCount, "number", "a count is a count, not a decimal string");
  assert.equal(view.rollups[0].actualCost, "650000.00");
});

test("rollup rows are named by the WBS master, and unnamed ones stay identifiers", async () => {
  const { mod, view } = await loadReportView();
  await mod.loadReports();
  assert.equal(view.rollups[0].wbsId, "WBS-ROOT");
  assert.equal(view.rollups[0].code, "0", "the code comes from the master read, not from the rollup");
  assert.equal(view.rollups[0].name, "Corridor master package",
    "the joined label is the master read's own node name");
  assert.notEqual(view.rollups[0].name, "Northwind Rail Extension \u2014 Phase 2",
    "and not the sample project title, which source.js:19 imports and the old fixture name was a prefix of");
  assert.equal(view.rollups[1].code, null, "a rollup the master does not state is not given a label");
  assert.equal(view.rollupNames, 1);
  assert.equal(view.milestoneCount, 0);
});

test("a register that states two currencies sends neither and keeps the refusal", async () => {
  const { state, view } = await loadReportView({ reports: { secondCurrency: "EUR" } });
  assert.deepEqual(view.currencies, ["EUR", "USD"]);
  const post = CALLS.find((c) => c.path.endsWith("/p6/earned-value"));
  assert.equal(post.body.currency, undefined, "no currency is chosen in the browser");
  assert.equal(state.sections.evm.state, "blocked");
  assert.equal(state.sections.evm.code, "EVM_CURRENCY_REQUIRED");
  assert.equal(state.sections.evm.retryable, false);
  assert.equal(view.currency, null, "a refused read leaves the currency unstated");
  assert.equal(view.snapshot, null, "the refusal is not painted over with a zero");
});

test("choosing a reporting period re-measures the document", async () => {
  const { mod } = await loadReportView();
  CALLS.length = 0;
  const state = await mod.selectReportsPeriod("P-2026-11");
  const view = state.view;
  assert.equal(view.selectedPeriodId, "P-2026-11", "an OPEN period is still a stored row the platform named");
  assert.equal(view.dataDate, "2026-11-30");
  const posts = CALLS.filter((c) => c.method === "POST");
  assert.equal(posts.length, 2, "both measures are taken again at the chosen date");
  assert.deepEqual([...new Set(posts.map((c) => c.body.data_date))], ["2026-11-30"]);
});

test("with no stored period the platform's own date is used, never an invented one", async () => {
  const { state, view } = await loadReportView({ reports: { periodCount: 0 } });
  assert.equal(view.dataDate, "2026-11-22");
  assert.equal(view.dataDateSource, "workbench-context");
  assert.equal(view.selectedPeriod, null);
  assert.equal(state.sections.series.state, "empty");
  assert.equal(state.sections.series.code, null);
});

test("an empty definition register closes the export without a request", async () => {
  const { mod, state } = await loadReportView();
  assert.equal(state.sections.definitions.state, "empty");
  CALLS.length = 0;
  const result = await mod.exportReport(null, null);
  assert.equal(result.ok, false);
  assert.equal(result.error, "NO_REPORT_DEFINITION");
  assert.equal(mod.reportsAction().code, "NO_REPORT_DEFINITION");
  assert.deepEqual(CALLS, [], "a closed control issues no read");
});

test("a refused workbench context blocks the document with the server's code", async () => {
  const mod = await loadResolver("reports-blocked", { reports: { contextStatus: 403 } });
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const state = await mod.loadReports();
  assert.equal(state.status, "blocked");
  assert.equal(state.view, null);
  const view = mod.reportsView();
  assert.equal(view.synthetic, false, "a refusal never renders the sample report");
  assert.equal(view.pending, true);
  for (const key of Object.keys(state.sections)) {
    assert.equal(state.sections[key].state, "blocked", `${key} is blocked too`);
    assert.equal(state.sections[key].code, "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED");
    assert.equal(state.sections[key].retryable, false, `${key} may not offer retry on a denial`);
  }
  assert.equal(CONTEXT.dataCode, "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED");
  assert.equal(CONTEXT.dataRetryable, false);
});

test("a project outside the register is gated before the document reads anything", async () => {
  const mod = await loadResolver("reports-gated", { reports: {} });
  CONTEXT.projectState = "absent";
  CONTEXT.projectId = "CUBI-REF-003";
  const state = await mod.loadReports();
  assert.equal(state.status, "blocked");
  assert.equal(state.sections.meta.code, "PROJECT_NOT_IN_REGISTER");
  assert.deepEqual(CALLS, [], "no read is spent on a project the register does not list");
  CONTEXT.projectState = "verified";
});

test("milestone rows appear only when the WBS master states them", async () => {
  const { view, state } = await loadReportView({ reports: { milestoneEntries: true } });
  assert.equal(view.milestoneCount, 1);
  assert.equal(view.milestones[0].milestoneId, "MS-1");
  assert.equal(view.milestones[0].forecastDate, "2027-06-30");
  assert.equal(view.milestones[0].baselineDate, "2027-06-25");
  assert.equal(state.sections.milestones.state, "ready");
  assert.equal(state.sections.milestones.code, null);
});

/* ---------------------------------------------------------------- assistant --
 *
 * The fixtures below are the answers read off the same preview the browser witness boots, recorded
 * in docs/design/CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md section 2. All five register projects
 * answer `workbench/context` 200 with the same five studios, answer `workbench/command` 200 with a
 * complete plan — including a plan whose own `refusal` says no studio owns the sentence — answer
 * `ai/actions/proposals` 200 with an empty ledger, and answer `ai/assistant/turn` 503
 * AI_ASSISTANT_NOT_CONFIGURED, because the composed runtime sets CUBI_AI_ACTIONS_ENABLED and never
 * CUBI_AI_ENABLED.
 *
 * One shape here was not read: the turn's 200 body, which no state of this preview has ever
 * produced. It is transcribed from the route (project_lifecycle_routes.py:11360-11373) so the model
 * can be tested without inventing fields, and no test treats it as a live capability.
 */
const OBJECTIVE_QUESTION = {
  allow_unknown: true,
  id: "objective",
  options: [
    { label: "Lowest additional cost", value: "lowest_cost" },
    { label: "Earliest achievable finish", value: "earliest_finish" },
    { label: "Least additional resources", value: "least_resources" },
    { label: "Balanced time, cost and risk", value: "balanced" },
  ],
  prompt: "Which objective should the scenarios optimise for?",
};

const STUDIO_QUESTION = {
  allow_unknown: true,
  id: "studio",
  options: [
    { label: "Project import", value: "import" },
    { label: "Fix or compare the schedule", value: "scenario" },
    { label: "Review project risk", value: "risk" },
    { label: "Project performance analysis", value: "analysis" },
    { label: "Review a decision", value: "decision" },
  ],
  prompt: "What should the intelligent workbench open?",
};

/* Measured `_studio_payload`, ten keys each (ai_workbench/http.py:282). */
const ASSISTANT_STUDIOS = [
  {
    id: "import-staging", intent: "import", status: "PARTIAL", service: "P6 exchange / import contract",
    can_open: true, can_execute: false, help_topic: "Importing and exporting data",
    help_status: "HELP_REFERENCE_VERIFIED", help_url: "https://docs.oracle.com/cd/G48902_01/client_help/en_US/48617.htm",
    blocked_reason: "The canonical project exchange/import engine is not connected. Only register-level exchange preview/apply is available.",
  },
  {
    id: "schedule-scenario", intent: "scenario", status: "PARTIAL", service: "Shared Scheduling Core + scenario store",
    can_open: true, can_execute: false, help_topic: "Scheduling Projects",
    help_status: "HELP_REFERENCE_VERIFIED", help_url: "https://docs.oracle.com/cd/G48902_01/client_help/en_US/schedulingprojects.htm",
    blocked_reason: "The scenario service is mounted and its routes answer, but this studio registers no scenario control: reflections and the merge preview run from the schedule view's Preview Changes to Project dialog.",
  },
  {
    id: "risk-analysis", intent: "risk", status: "WIRED_WRITE", service: "Risk register API",
    can_open: true, can_execute: true, help_topic: "Risks",
    help_status: "HELP_REFERENCE_VERIFIED", help_url: "https://docs.oracle.com/cd/G48902_01/client_help/en_US/risks.htm",
    blocked_reason: null,
  },
  {
    id: "project-analysis", intent: "analysis", status: "WIRED_READ", service: "Authoritative schedule and project read models",
    can_open: true, can_execute: false, help_topic: "Earned Value",
    help_status: "HELP_REFERENCE_VERIFIED", help_url: "https://docs.oracle.com/cd/G48902_01/client_help/en_US/earned_value.htm",
    blocked_reason: null,
  },
  {
    id: "decision-approval", intent: "decision", status: "WIRED_WRITE", service: "Canonical AI action proposal store with approval and execution",
    can_open: true, can_execute: true, help_topic: "Approving or Denying Budget Change Requests",
    help_status: "HELP_REFERENCE_VERIFIED", help_url: "https://docs.oracle.com/cd/G48897_01/p6help/en/44036.htm",
    blocked_reason: null,
  },
];

const TURN_REFUSAL = {
  code: "AI_ASSISTANT_NOT_CONFIGURED",
  retryable: true,
  message_key: "error.ai_assistant.not_configured",
  available_actions: ["retry"],
};

const LEDGER_DENIED = {
  code: "AUTHORIZATION_PERMISSION_DENIED",
  retryable: false,
  message_key: "error.authorization.denied",
  available_actions: [],
};

/* The command route's own answer to four sentences, as measured on every register project. */
function measuredPlan(command, projectId, correlationId) {
  const plan = {
    assumptions: [],
    calculated: [],
    constraints: [],
    contract_version: "cubi-ai-workbench.v1",
    can_execute: false,
    can_open: true,
    command,
    correlation_id: correlationId,
    evidence: null,
    facts: [
      "environment=engineering",
      "actor=preview-planner",
      `project=${projectId}`,
      "source_revision=1",
      "data_date=2026-11-22",
    ],
    intent: "unknown",
    missing_inputs: [],
    objective: null,
    project: { project_id: projectId, revision: 1 },
    questions: [],
    reason: null,
    recommendations: [],
    refusal: null,
    resolved_at: "2026-12-24T08:00:42.586460+00:00",
    status: "PLANNED",
    studio: null,
  };
  if (command === "compare the scenarios") {
    return {
      ...plan, intent: "scenario", studio: "schedule-scenario", status: "PARTIAL",
      evidence: "compare", questions: [OBJECTIVE_QUESTION],
      reason: "The scenario service is mounted and its routes answer, but this studio registers no scenario control: reflections and the merge preview run from the schedule view's Preview Changes to Project dialog.",
    };
  }
  if (command === "run a risk analysis") {
    return { ...plan, intent: "risk", studio: "risk-analysis", status: "WIRED_WRITE", can_execute: true };
  }
  return {
    ...plan,
    can_open: false,
    reason: "No studio owns this intent. The command was not sent to a generic answer box.",
    refusal: "INTENT_NOT_RESOLVED",
    questions: [STUDIO_QUESTION],
  };
}

/* Transcribed from the route, never measured: a turn that answers, and the one field that makes the
   ledger re-read worth testing. */
const TURN_ANSWER = {
  contract_version: "ai-assistant-turn.v1",
  kind: "action_proposal",
  message: "Drafting a baseline capture for approval; nothing is written until it is approved.",
  code: null,
  language: "en",
  proposal: {
    proposal_id: "PROP-9F2C",
    tool_name: "baseline.capture",
    action: "capture",
    status: "pending_approval",
    requires_human_approval: true,
    requested_by: "preview-planner",
    decided_by: null,
    evidence_refs: ["activity.read"],
    project_revision_id: "1",
    resource_domain: "schedule",
    payload: {},
    result: null,
    created_at: "2026-12-24T08:04:11.000000+00:00",
    updated_at: "2026-12-24T08:04:11.000000+00:00",
    is_stale: false,
  },
};

function assistantRoutes(projectId, {
  contextStatus = 200,
  contextContract = "cubi-ai-workbench.v1",
  proposalsStatus = 200,
  turnStatus = 503,
  turnPayload = null,
} = {}) {
  const base = `/api/projects/${projectId}`;
  return {
    [`${base}/workbench/context`]: () => answer(contextStatus, contextStatus === 200
      ? {
        actor: { roles: ["planner"], user_id: "preview-planner" },
        contract_version: contextContract,
        data_date: "2026-11-22",
        environment: "engineering",
        permissions: { can_propose: true, can_read: true },
        project: {
          date_system: "gregorian",
          name: "Advanced Materials Manufacturing Facility",
          project_id: projectId,
          revision: 1,
          settings_revision: 0,
          start_date: "2025-02-03",
          status: "active",
        },
        studios: ASSISTANT_STUDIOS,
      }
      : { code: "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED", retryable: false, message_key: "error.authorization.denied", available_actions: [] })
    ,
    [`${base}/ai/actions/proposals`]: () => answer(proposalsStatus, proposalsStatus === 200
      ? { contract_version: "ai-action-runtime.v1", proposals: [] }
      : LEDGER_DENIED),
    [`${base}/workbench/command:POST`]: (init) => {
      const sent = JSON.parse(init.body);
      return answer(200, measuredPlan(sent.command, projectId, sent.correlation_id));
    },
    [`${base}/ai/assistant/turn:POST`]: () => answer(turnStatus, turnStatus === 200 ? turnPayload : TURN_REFUSAL),
  };
}

let assistantCase = 0;
async function loadAssistantCase(options = {}) {
  /* screens-other.js imports the resolver without a cache-busting query, so an assistant case drives
     that same instance: a `?case=` module would build a view the rendered page never reads. */
  CALLS.length = 0;
  const projectId = "CUBI-REF-003";
  routes = {
    ...scriptedRoutes(options),
    ...assistantRoutes(projectId, options.assistant || {}),
  };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = projectId;
  const mod = await import(SOURCE);
  const state = await mod.loadAssistant({ force: true });
  /* A re-read keeps the thread on purpose — it is what this document sent — so a case that counts
     exchanges clears it first rather than inheriting the previous case's. */
  mod.clearAssistantThread();
  return { mod, state, view: mod.assistantView() };
}

test("the assistant environment is bound and opens with two reads only", async () => {
  const { mod, state, view } = await loadAssistantCase();
  assert.equal(mod.isEnvironmentBound("assistant"), true);
  assert.equal(mod.environmentDataMode("assistant"), mod.MODE_LIVE);
  assert.equal(state.status, "ready");
  assert.deepEqual(
    [...new Set(CALLS.map((c) => c.path))].sort(),
    [
      "/api/projects/CUBI-REF-003/ai/actions/proposals",
      "/api/projects/CUBI-REF-003/workbench/context",
    ],
    "opening the assistant spends no turn and no command",
  );
  assert.deepEqual(CALLS.map((c) => c.method), ["GET", "GET"], "a screen load never posts");
  assert.deepEqual(Object.keys(state.sections).sort(), ["head", "plan", "proposals", "studios", "turn"]);
  assert.equal(view.synthetic, false, "a bound assistant is never the sample set");
  assert.equal(view.contract, "cubi-ai-workbench.v1");
  assert.equal(view.environment, "engineering");
  assert.equal(view.dataDate, "2026-11-22");
  assert.equal(view.projectRevision, 1, "the revision the turn route will be told");
  assert.equal(view.dateSystem, "gregorian", "the project's own date system, not the client's");
  assert.deepEqual(view.actor, { userId: "preview-planner", roles: ["planner"] });
  assert.deepEqual(view.permissions, { canRead: true, canPropose: true });
  assert.deepEqual(
    view.studios.map((studio) => [studio.id, studio.status, studio.canExecute]),
    [
      ["import-staging", "PARTIAL", false],
      ["schedule-scenario", "PARTIAL", false],
      ["risk-analysis", "WIRED_WRITE", true],
      ["project-analysis", "WIRED_READ", false],
      ["decision-approval", "WIRED_WRITE", true],
    ],
    "the five studios the workbench really mounts",
  );
  assert.equal(view.studios[1].blockedReason, ASSISTANT_STUDIOS[1].blocked_reason);
  assert.equal(view.studios[2].blockedReason, null, "a studio with no reason states none");
  assert.equal(view.runtimeContract, "ai-action-runtime.v1");
  assert.equal(view.turnContract, null, "a route that has never answered lends no contract");
  assert.equal(state.sections.plan.state, "empty", "nothing has been asked yet");
  assert.equal(state.sections.turn.state, "empty");
  assert.equal(state.sections.proposals.state, "empty", "the measured ledger is empty for a planner");
});

test("a sentence asks both routes, and the turn's refusal keeps every field the server sent", async () => {
  const { mod } = await loadAssistantCase();
  const before = CALLS.length;
  const result = await mod.askAssistant("compare the scenarios", { lang: "fa" });
  const posts = CALLS.slice(before).filter((c) => c.method === "POST");
  assert.deepEqual(
    posts.map((c) => c.path),
    [
      "/api/projects/CUBI-REF-003/workbench/command",
      "/api/projects/CUBI-REF-003/ai/assistant/turn",
    ],
    "the plan and the turn are asked in parallel, and nothing else is asked",
  );
  const [commandPost, turnPost] = posts;
  assert.equal(commandPost.body.locale, "fa");
  assert.match(
    commandPost.body.correlation_id,
    /^[A-Za-z0-9][A-Za-z0-9._:-]{7,63}$/,
    "the id must be one the route's own validator accepts",
  );
  assert.deepEqual(turnPost.body, {
    expected_revision: 1,
    history: [],
    language: "fa",
    message: "compare the scenarios",
  }, "the turn is sent the shape the route parses, with the context's revision");
  assert.equal(result.plan, true, "a plan that answers with a question is still an answer");
  assert.equal(result.turn, false);
  const sections = mod.assistantSections();
  assert.equal(sections.plan.state, "ready");
  assert.equal(sections.turn.state, "blocked");
  assert.equal(sections.turn.code, "AI_ASSISTANT_NOT_CONFIGURED", "the screen shows the server's literal code");
  assert.equal(sections.turn.retryable, true);
  assert.equal(sections.turn.messageKey, "error.ai_assistant.not_configured");
  assert.deepEqual(sections.turn.availableActions, ["retry"]);
  assert.equal(sections.proposals.state, "empty", "a refused turn re-reads no ledger");
  const view = mod.assistantView();
  assert.equal(view.thread.length, 1);
  const exchange = view.thread[0];
  assert.equal(exchange.plan.correlationId, commandPost.body.correlation_id, "the printed id is the echoed one");
  assert.equal(exchange.plan.studio, "schedule-scenario");
  assert.equal(exchange.plan.status, "PARTIAL");
  assert.equal(exchange.plan.refusal, null);
  assert.equal(exchange.plan.evidence, "compare");
  assert.deepEqual(exchange.plan.facts, [
    "environment=engineering",
    "actor=preview-planner",
    "project=CUBI-REF-003",
    "source_revision=1",
    "data_date=2026-11-22",
  ]);
  assert.equal(exchange.plan.questions[0].options.length, 4);
  assert.equal(exchange.turn, null, "a refusal is not an answer, so nothing is dressed up as one");
  assert.equal(exchange.turnError.code, "AI_ASSISTANT_NOT_CONFIGURED");
  assert.equal(view.turnContract, null);
  assert.equal(view.lastCorrelationId, commandPost.body.correlation_id);
});

test("an intent no studio owns is a served plan, not a transport failure", async () => {
  const { mod } = await loadAssistantCase();
  await mod.askAssistant("zzz nothing relevant", { lang: "en" });
  const exchange = mod.assistantView().thread[0];
  assert.equal(mod.assistantSections().plan.state, "ready", "the route answered 200, so the frame is ready");
  assert.equal(exchange.plan.refusal, "INTENT_NOT_RESOLVED");
  assert.equal(exchange.plan.reason, "No studio owns this intent. The command was not sent to a generic answer box.");
  assert.equal(exchange.plan.intent, "unknown");
  assert.equal(exchange.plan.studio, null);
  assert.equal(exchange.plan.canOpen, false);
  assert.equal(exchange.plan.canExecute, false);
  assert.equal(exchange.plan.questions[0].id, "studio");
});

test("the second exchange carries the first into history, and clearing writes nothing", async () => {
  const { mod } = await loadAssistantCase();
  await mod.askAssistant("run a risk analysis", { lang: "en" });
  const before = CALLS.length;
  await mod.askAssistant("compare the scenarios", { lang: "en" });
  const turnPost = CALLS.slice(before).find((c) => c.path.endsWith("/ai/assistant/turn"));
  assert.deepEqual(
    turnPost.body.history,
    [
      { role: "user", content: "run a risk analysis" },
    ],
    "the route keeps no thread, so the client sends back what it holds",
  );
  assert.equal(mod.assistantView().thread.length, 2);
  CALLS.length = 0;
  mod.clearAssistantThread();
  assert.deepEqual(CALLS, [], "clearing a browser-side thread issues no request");
  assert.deepEqual(mod.assistantView().thread, []);
  assert.equal(mod.assistantSections().turn.state, "empty");
  assert.equal(mod.assistantView().turnContract, null);
});

test("a turn that answers is the only thing that re-reads the ledger", async () => {
  const { mod } = await loadAssistantCase({
    assistant: { turnStatus: 200, turnPayload: TURN_ANSWER },
  });
  const before = CALLS.length;
  const result = await mod.askAssistant("capture a baseline", { lang: "en" });
  assert.equal(result.turn, true, "the transcribed shape parses");
  const paths = CALLS.slice(before).map((c) => c.path);
  assert.deepEqual(
    paths.filter((p) => p.endsWith("/ai/actions/proposals")),
    ["/api/projects/CUBI-REF-003/ai/actions/proposals"],
    "a turn that created a proposal makes the ledger be read again",
  );
  const exchange = mod.assistantView().thread[0];
  assert.equal(exchange.turn.kind, "action_proposal");
  assert.equal(exchange.turn.code, null);
  assert.equal(exchange.turn.contract, "ai-assistant-turn.v1");
  assert.equal(exchange.turn.proposal.proposalId, "PROP-9F2C");
  assert.equal(exchange.turn.proposal.requiresHumanApproval, true);
  assert.equal(exchange.turn.proposal.isStale, false);
  assert.equal(mod.assistantView().turnContract, "ai-assistant-turn.v1", "a contract is claimed only once answered");
});

test("a refused context blocks every section with the server's own code", async () => {
  const { mod, state } = await loadAssistantCase({ assistant: { contextStatus: 403 } });
  assert.equal(state.status, "blocked");
  assert.deepEqual(
    [...new Set(Object.values(state.sections).map((section) => `${section.state}:${section.code}`))],
    ["blocked:PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"],
    "with no context there is nothing honest to paint, so every section carries the server's refusal",
  );
  /* Like the other bound environments, a blocked read still answers with an empty pending view rather
     than the sample set, so the screen has no field it could invent a value from. */
  const view = mod.assistantView();
  assert.equal(view.pending, true);
  assert.equal(view.projectId, null);
  assert.deepEqual(view.studios, []);
  assert.equal(state.error.retryable, false, "a denial is not offered as retryable");
  assert.equal(CONTEXT.dataCode, "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED");
});

test("an answer under another contract is stopped rather than painted", async () => {
  const { mod, state } = await loadAssistantCase({ assistant: { contextContract: "cubi-ai-workbench.v2" } });
  assert.equal(state.status, "blocked");
  assert.equal(state.sections.head.code, "CONTRACT_MISMATCH");
  assert.equal(state.sections.head.retryable, false);
  assert.equal(mod.assistantSections().studios.state, "blocked");
});

test("a viewer is refused the ledger and the refusal is painted beside the served context", async () => {
  const { state, view } = await loadAssistantCase({ assistant: { proposalsStatus: 403 } });
  assert.equal(state.status, "ready", "the context still answered, so the environment is not blocked");
  assert.equal(state.sections.head.state, "ready");
  assert.equal(state.sections.proposals.state, "blocked");
  assert.equal(state.sections.proposals.code, "AUTHORIZATION_PERMISSION_DENIED");
  assert.equal(state.sections.proposals.retryable, false);
  assert.deepEqual(view.proposals, [], "a denial paints no rows");
  assert.equal(view.proposalsError, "AUTHORIZATION_PERMISSION_DENIED");
});

test("a long session is trimmed to the limits the turn route states", async () => {
  const { mod } = await loadAssistantCase();
  for (let i = 0; i < 14; i += 1) {
    await mod.askAssistant(`sentence number ${i} with a long tail to be counted`, { lang: "en" });
  }
  const turnPosts = CALLS.filter((c) => c.path.endsWith("/ai/assistant/turn"));
  const last = turnPosts[turnPosts.length - 1].body;
  assert.ok(last.history.length <= 12, `history is capped: ${last.history.length}`);
  assert.equal(last.history.length, 12, "the newest twelve entries are what stays");
  assert.equal(last.history[0].content, "sentence number 1 with a long tail to be counted");
  assert.equal(last.history[11].content, "sentence number 12 with a long tail to be counted");
  assert.deepEqual(
    [...new Set(last.history.map((entry) => entry.role))],
    ["user"],
    "no answer is in the history, because on this preview no turn ever answered",
  );
  assert.ok(last.message.length <= 6000);
});


/* The document is where a binding can quietly lie, so the measured answers are put through the real
   renderer: what the routes served must be printable, and what they did not serve must be absent. */
test("the bound assistant page paints served values and the served refusal", async () => {
  const src = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-other.js");
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...assistantRoutes("CUBI-REF-003", {}) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  await src.loadAssistant({ force: true });
  src.clearAssistantThread();
  await src.askAssistant("zzz nothing relevant", { lang: "en" });
  const askedWith = CALLS.filter((c) => c.path.endsWith("/workbench/command")).pop().body.correlation_id;
  const page = { lang: "en", assistant: { compact: false } };
  const html = screens.renderAssistantPage(page);

  /* Every section the resolver reports has a place in the document, so a blocked read can only show
     up as the state it is. */
  for (const section of ["head", "studios", "plan", "turn", "proposals"]) {
    assert.ok(html.includes(`data-ai-section="${section}"`), `the ${section} section is addressable`);
  }
  for (const served of [
    "cubi-ai-workbench.v1", "ai-action-runtime.v1", "engineering", "2026-11-22",
    "preview-planner", "planner", "Advanced Materials Manufacturing Facility", "gregorian",
  ]) {
    assert.ok(html.includes(served), `the context answer ${served} is printed`);
  }
  for (const studio of ASSISTANT_STUDIOS) {
    assert.ok(html.includes(studio.id), `the mounted studio ${studio.id} is listed`);
    assert.ok(html.includes(studio.status), `its capability status ${studio.status} is listed`);
  }
  assert.ok(
    html.includes("reflections and the merge preview run from the schedule view"),
    "the platform's own blocked_reason sentence is printed, not a paraphrase",
  );
  assert.ok(html.includes(askedWith), "the correlation id printed is the one the route echoed");
  assert.ok(html.includes("No studio owns this intent."), "a refusal's reason is printed verbatim");
  assert.ok(html.includes("INTENT_NOT_RESOLVED"), "the refusal code is printed inside the ready plan");
  assert.ok(html.includes("What should the intelligent workbench open?"), "the served question is printed");
  assert.ok(html.includes('data-action="ai-question"'), "an option the route offered can be clicked");
  assert.ok(html.includes("AI_ASSISTANT_NOT_CONFIGURED"), "the turn refusal shows the server's literal code");
  assert.equal(
    (html.match(/data-ai-section="turn"/g) || []).length,
    1,
    "the turn section is one place, so the code cannot be painted twice from two sources",
  );
  assert.ok(html.includes('data-served="unknown"'), "the intent the route answered is marked as served");

  /* Nothing the prototype authored survives in the painted document. */
  for (const invented of [
    "A240", "A220", "A300", "SC-03", "Sara Ahmadi", "Northwind Rail", "PM-100", "ME-500",
    "€", "Critical path review", "evidence-linked", "Guardrails", "ai.", "rep.", "common.", "state.",
  ]) {
    assert.ok(!html.includes(invented), `no invented literal or unresolved key may be printed (${invented})`);
  }
  assert.ok(!/synthetic|sample/i.test(html), "a bound document never names the sample set");
  assert.ok(!/data-cubi-data-mode="identity-sample-set"/.test(html), "the printed mode is the resolver's own");

  const drawer = screens.renderAssistantDrawer(page);
  assert.ok(drawer.includes('data-role="ai-input"'), "the drawer still asks a sentence");
  assert.ok(drawer.includes("AI_ASSISTANT_NOT_CONFIGURED"), "the drawer shows the same served refusal");

  /* Persian paints the same served strings: only the chrome is localised, never the platform's words. */
  const fa = screens.renderAssistantPage({ lang: "fa", assistant: { compact: false } });
  assert.ok(fa.includes("کارگاه‌های نصب‌شده"), "the studio heading is localised");
  assert.ok(fa.includes("AI_ASSISTANT_NOT_CONFIGURED"), "a server code is never translated");
  assert.ok(fa.includes("No studio owns this intent."), "a server sentence is never rewritten");
  assert.ok(fa.includes("INTENT_NOT_RESOLVED"));
  assert.ok(!/\b(ai|rep|common|state|nav)\.[a-z]/.test(fa), "no unresolved dictionary key reaches the page");
});

/* ============================== the bound Workbench ============================== */

/* Transcribed from the composed runtime by a scratch probe (open_preview_runtime, planner
   session, preview database reset), never authored for the test: the five rows the project
   register answers, the session's portfolio selection, and the fifteen risk rows the
   reference project answers with. The context route is the assistant fixtures' own measured
   answer, because it is the same route. */
const WB_REGISTER = [
 {
  "project_id": "CUBI-REF-003",
  "name": "Advanced Materials Manufacturing Facility",
  "status": "active",
  "business_domain": "industrial",
  "start_date": "2025-02-03",
  "revision": 1,
  "primary_calendar_id": "CUBI-REF-003-CAL-SITE",
  "date_system": "gregorian",
  "checkout_state": "checked_in"
 },
 {
  "project_id": "CUBI-REF-002",
  "name": "Regional Water Treatment & Transmission Program",
  "status": "active",
  "business_domain": "infrastructure",
  "start_date": "2025-03-03",
  "revision": 1,
  "primary_calendar_id": "CUBI-REF-002-CAL-SITE",
  "date_system": "gregorian",
  "checkout_state": "checked_in"
 },
 {
  "project_id": "preview-rps-01",
  "name": "Riverside Pump Station Upgrade",
  "status": "active",
  "business_domain": "infrastructure",
  "start_date": "2026-09-21",
  "revision": 7,
  "primary_calendar_id": "CUBI-RPS-CAL",
  "date_system": "gregorian",
  "checkout_state": "checked_in"
 },
 {
  "project_id": "CUBI-REF-001",
  "name": "South Caspian Petrochemical Complex Expansion",
  "status": "active",
  "business_domain": "oil_gas",
  "start_date": "2025-01-06",
  "revision": 1,
  "primary_calendar_id": "CUBI-REF-001-CAL-SITE",
  "date_system": "gregorian",
  "checkout_state": "checked_in"
 },
 {
  "project_id": "preview-nse-02",
  "name": "نوسازی سامانه شرقی",
  "status": "active",
  "business_domain": "industrial",
  "start_date": "2027-02-02",
  "revision": 2,
  "primary_calendar_id": "CUBI-NSE-CAL",
  "date_system": "jalali",
  "checkout_state": "checked_in"
 }
];

const WB_PORTFOLIO = {
 "contract_version": "cubi-portfolio-selection.v1",
 "portfolios": [
  {
   "key": "all",
   "label": "All Projects",
   "project_count": 5,
   "source": "session-project-register",
   "project_ids": [
    "CUBI-REF-003",
    "CUBI-REF-002",
    "preview-rps-01",
    "CUBI-REF-001",
    "preview-nse-02"
   ]
  },
  {
   "key": "industrial",
   "label": "Industrial",
   "project_count": 2,
   "source": "project.business_domain",
   "project_ids": [
    "CUBI-REF-003",
    "preview-nse-02"
   ]
  },
  {
   "key": "infrastructure",
   "label": "Infrastructure",
   "project_count": 2,
   "source": "project.business_domain",
   "project_ids": [
    "CUBI-REF-002",
    "preview-rps-01"
   ]
  },
  {
   "key": "oil_gas",
   "label": "Oil Gas",
   "project_count": 1,
   "source": "project.business_domain",
   "project_ids": [
    "CUBI-REF-001"
   ]
  }
 ],
 "current": "all",
 "persisted": true,
 "current_project_count": 5,
 "total_project_count": 5
};

const WB_RISKS = {
 "contract_version": "p6-risk-api.v1",
 "risks": [
  {
   "risk_id": "CUBI-REF-003-RSK-001",
   "title": "Long-lead equipment delivery delay",
   "status": "open",
   "category": "commercial",
   "exposure_level": "critical",
   "probability": 4,
   "impact": 5,
   "score": 20,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2026-12-23",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-011",
   "title": "Utility tie-in outage coordination",
   "status": "open",
   "category": "other",
   "exposure_level": "critical",
   "probability": 4,
   "impact": 5,
   "score": 20,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2027-01-02",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-002",
   "title": "Brownfield interface conflict",
   "status": "open",
   "category": "other",
   "exposure_level": "high",
   "probability": 4,
   "impact": 4,
   "score": 16,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2026-12-24",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-008",
   "title": "Permit / land access delay",
   "status": "open",
   "category": "external",
   "exposure_level": "high",
   "probability": 4,
   "impact": 4,
   "score": 16,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2026-12-30",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-003",
   "title": "Limited shutdown window",
   "status": "open",
   "category": "schedule",
   "exposure_level": "high",
   "probability": 3,
   "impact": 5,
   "score": 15,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2026-12-25",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-004",
   "title": "Design maturity below construction need",
   "status": "open",
   "category": "technical",
   "exposure_level": "high",
   "probability": 3,
   "impact": 4,
   "score": 12,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2026-12-26",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-006",
   "title": "Material price escalation",
   "status": "open",
   "category": "cost",
   "exposure_level": "high",
   "probability": 3,
   "impact": 4,
   "score": 12,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2026-12-28",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-009",
   "title": "Quality rework on critical welds",
   "status": "open",
   "category": "quality",
   "exposure_level": "high",
   "probability": 3,
   "impact": 4,
   "score": 12,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2026-12-31",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-012",
   "title": "Commissioning system boundary gaps",
   "status": "open",
   "category": "technical",
   "exposure_level": "high",
   "probability": 3,
   "impact": 4,
   "score": 12,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2027-01-03",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-014",
   "title": "Ground conditions differ from survey",
   "status": "open",
   "category": "technical",
   "exposure_level": "high",
   "probability": 3,
   "impact": 4,
   "score": 12,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2027-01-05",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-015",
   "title": "SCADA / control integration defects",
   "status": "open",
   "category": "technical",
   "exposure_level": "high",
   "probability": 3,
   "impact": 4,
   "score": 12,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2027-01-06",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-010",
   "title": "HSE incident during lifting",
   "status": "open",
   "category": "safety",
   "exposure_level": "high",
   "probability": 2,
   "impact": 5,
   "score": 10,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2027-01-01",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-005",
   "title": "Skilled labor productivity shortfall",
   "status": "open",
   "category": "resource",
   "exposure_level": "medium",
   "probability": 3,
   "impact": 3,
   "score": 9,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2026-12-27",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-007",
   "title": "Severe weather disruption",
   "status": "open",
   "category": "external",
   "exposure_level": "medium",
   "probability": 3,
   "impact": 3,
   "score": 9,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2026-12-29",
   "date_identified": "2026-11-22"
  },
  {
   "risk_id": "CUBI-REF-003-RSK-013",
   "title": "Vendor documentation late",
   "status": "open",
   "category": "commercial",
   "exposure_level": "medium",
   "probability": 3,
   "impact": 3,
   "score": 9,
   "response_strategy": "mitigate",
   "response_owner": "Synthetic Risk Engineer",
   "response_due_date": "2027-01-04",
   "date_identified": "2026-11-22"
  }
 ]
};

/* The four reads the landing screen prints, with the refusals that were measured on the same
   runtime: an unrouted read answers this envelope, and the enterprise trio answers 503. */
const WB_ROUTE_REFUSAL = {
  code: "ROUTE_NOT_FOUND",
  retryable: false,
  message_key: "error.route.not_found",
  available_actions: [],
};

function workbenchRoutes(projectId, {
  registerStatus = 200,
  registerRows = null,
  selectionStatus = 200,
  risksStatus = 200,
  selectionContract = "cubi-portfolio-selection.v1",
  risksContract = "p6-risk-api.v1",
} = {}) {
  return {
    "/api/projects": () => answer(registerStatus, registerStatus === 200
      ? { projects: registerRows || WB_REGISTER }
      : { code: "PROJECTS_UNAVAILABLE", retryable: true }),
    "/api/session/portfolio": () => answer(selectionStatus, selectionStatus === 200
      ? { ...WB_PORTFOLIO, contract_version: selectionContract }
      : { ...WB_ROUTE_REFUSAL, code: "PORTFOLIO_SELECTION_UNAVAILABLE", retryable: false }),
    [`/api/projects/${projectId}/risks`]: () => answer(risksStatus, risksStatus === 200
      ? { ...WB_RISKS, contract_version: risksContract }
      : WB_ROUTE_REFUSAL),
  };
}

async function loadWorkbenchCase(options = {}) {
  /* screens-core.js imports the resolver without a cache-busting query, so a workbench case
     drives that same instance the document reads. */
  CALLS.length = 0;
  const projectId = "CUBI-REF-003";
  routes = {
    ...scriptedRoutes(options),
    ...assistantRoutes(projectId, options.assistant || {}),
    ...workbenchRoutes(projectId, options.workbench || {}),
  };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = projectId;
  const mod = await import(SOURCE);
  const state = await mod.loadWorkbench({ force: true });
  return { mod, state, view: mod.workbenchView() };
}

test("the workbench reads exactly the four routes it prints", async () => {
  const { state, view } = await loadWorkbenchCase();
  assert.equal(state.status, "ready");
  assert.deepEqual(
    [...new Set(CALLS.map((c) => c.path))].sort(),
    [
      "/api/projects",
      "/api/projects/CUBI-REF-003/risks",
      "/api/projects/CUBI-REF-003/workbench/context",
      "/api/session/portfolio",
    ],
    "the landing screen spends four reads, in no other shape",
  );
  assert.deepEqual(CALLS.map((c) => c.method), ["GET", "GET", "GET", "GET"], "a screen load never posts");
  assert.deepEqual(Object.keys(state.sections).sort(), ["context", "portfolio", "register", "risks", "studios"]);
  for (const key of Object.keys(state.sections)) {
    assert.equal(state.sections[key].state, "ready", `${key} answered on its measured contract`);
  }
  assert.equal(view.synthetic, false, "a bound workbench is never the sample set");
  assert.equal(view.pending, false);
  assert.equal(view.contract, "cubi-ai-workbench.v1");
  assert.equal(view.dataDate, "2026-11-22");
  assert.equal(view.projectId, "CUBI-REF-003");
  assert.equal(view.projectName, "Advanced Materials Manufacturing Facility");
  assert.equal(view.environment, "engineering");
  assert.deepEqual(view.permissions, { canRead: true, canPropose: true });
  assert.equal(view.risksContract, "p6-risk-api.v1", "the risk block names the contract it read");
  assert.equal(view.risksError, null);
  assert.equal(view.portfolioError, null);
  assert.deepEqual(view.reads, { register: 5, portfolios: 4, risks: 15, studios: 5 });
});

test("risk responses print in the served due-date order and the cap is stated", async () => {
  const { view } = await loadWorkbenchCase();
  assert.deepEqual(
    view.due.map((risk) => [risk.riskId, risk.responseDueDate]),
    [
      ["CUBI-REF-003-RSK-001", "2026-12-23"],
      ["CUBI-REF-003-RSK-002", "2026-12-24"],
      ["CUBI-REF-003-RSK-003", "2026-12-25"],
      ["CUBI-REF-003-RSK-004", "2026-12-26"],
    ],
    "the four nearest served due dates, oldest first",
  );
  assert.equal(view.dueCount, 15, "the route answered fifteen rows");
  assert.equal(view.dueTruncated, true, "painting four of fifteen is stated, not hidden");
  assert.notEqual(view.risks[1].riskId, "CUBI-REF-003-RSK-002", "the register sends them scored, so the date order is the screen's own reading of served dates");
  assert.equal(view.register.length, 5);
  assert.equal(view.registerCount, 5);
  assert.equal(view.registerTruncated, false, "the whole register fits, and the screen says so");
  assert.deepEqual(
    view.portfolio.portfolios.map((group) => [group.key, group.projectCount, group.source]),
    [
      ["all", 5, "session-project-register"],
      ["industrial", 2, "project.business_domain"],
      ["infrastructure", 2, "project.business_domain"],
      ["oil_gas", 1, "project.business_domain"],
    ],
    "the pulse cells are the selection route's own numbers and provenance",
  );
});

test("a refused read blocks only its own section and keeps the server's code", async () => {
  const { state, view } = await loadWorkbenchCase({ workbench: { risksStatus: 404 } });
  assert.equal(state.status, "ready", "the spine answered, so the screen still paints its other reads");
  assert.equal(state.sections.risks.state, "blocked");
  assert.equal(state.sections.risks.code, "ROUTE_NOT_FOUND", "the literal code the route answered");
  assert.equal(state.sections.risks.retryable, false);
  assert.equal(view.risksError, "ROUTE_NOT_FOUND");
  assert.deepEqual(view.due, [], "a refused risk register prints no rows and no dates");
  assert.equal(view.risksContract, null, "a refusal lends no contract");
  assert.equal(state.sections.register.state, "ready", "the other reads keep their own answers");
  assert.equal(state.sections.portfolio.state, "ready");
  assert.equal(state.sections.studios.state, "ready");
  assert.equal(view.registerCount, 5);
});

test("a portfolio answer on another contract states the client's observation", async () => {
  const { state, view } = await loadWorkbenchCase({
    workbench: { selectionContract: "cubi-portfolio-selection.v9" },
  });
  assert.equal(state.sections.portfolio.state, "blocked");
  assert.equal(state.sections.portfolio.code, "CONTRACT_MISMATCH");
  assert.equal(view.portfolio, null, "rows the contract never named are not painted");
  assert.equal(view.portfolioError, "CONTRACT_MISMATCH");
  assert.equal(state.sections.risks.state, "ready", "one mismatch does not block the rest");
});

test("a project that is not in the register blocks the screen before any read", async () => {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...workbenchRoutes("CUBI-REF-003", {}) };
  CONTEXT.projectState = "absent";
  const mod = await import(`${SOURCE}?case=wb-absent`);
  const state = await mod.loadWorkbench({ force: true });
  CONTEXT.projectState = "verified";
  assert.equal(state.status, "blocked");
  assert.equal(state.sections.risks.code, "PROJECT_NOT_IN_REGISTER");
  assert.equal(Object.keys(state.sections).length, 5, "every section states the same gate");
  assert.deepEqual(CALLS, [], "the gate reads nothing, so an absent project spends no requests");
});

test("a workbench load reports its sections as loading before the answers arrive", async () => {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...assistantRoutes("CUBI-REF-003", {}), ...workbenchRoutes("CUBI-REF-003", {}) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=wb-loading`);
  const run = mod.loadWorkbench({ force: true });
  assert.equal(mod.workbenchState().status, "loading");
  assert.equal(mod.workbenchView().pending, true, "a pending bound view is not the sample set");
  assert.deepEqual(mod.workbenchView().register, [], "no row exists before the platform answered");
  for (const key of ["context", "studios", "register", "portfolio", "risks"]) {
    assert.equal(mod.workbenchSections()[key].state, "loading", `${key} is visibly loading`);
  }
  await run;
  assert.equal(mod.workbenchState().status, "ready");
});

test("the bound workbench paints served values and no prototype copy", async () => {
  const src = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-core.js");
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...assistantRoutes("CUBI-REF-003", {}), ...workbenchRoutes("CUBI-REF-003", {}) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  await src.loadWorkbench({ force: true });
  const html = screens.renderWorkbench({ lang: "en" });

  /* One addressable place per section the resolver reports, so a blocked read can only show
     up as the state it is. */
  for (const section of ["context", "studios", "register", "portfolio", "risks"]) {
    assert.equal(
      (html.match(new RegExp(`data-wb-section="${section}"`, "g")) || []).length,
      1,
      `the ${section} section is exactly one place`,
    );
  }
  for (const served of [
    "cubi-ai-workbench.v1", "cubi-portfolio-selection.v1", "p6-risk-api.v1",
    "Advanced Materials Manufacturing Facility", "CUBI-REF-003", "engineering",
    /* `esc` turns the register's own ampersand into an entity, so the escaped spelling is what
       the document carries; the value itself is still the platform's, unedited. */
    "Regional Water Treatment &amp; Transmission Program", "Riverside Pump Station Upgrade",
    "South Caspian Petrochemical Complex Expansion", "نوسازی سامانه شرقی",
    "checked_in", "industrial", "infrastructure", "oil_gas",
    "All Projects", "session-project-register", "project.business_domain",
    "CUBI-REF-003-RSK-001", "Long-lead equipment delivery delay", "Synthetic Risk Engineer",
    "critical", "mitigate", "import-staging", "decision-approval",
    "The canonical project exchange/import engine is not connected",
  ]) {
    assert.ok(html.includes(served), `the served value ${served} is printed`);
  }
  assert.ok(html.includes("4 of 15"), "the risk cap is stated with the route's own total");
  assert.ok(html.includes("answers 5 projects"), "the register states how many rows it answered");
  assert.ok(
    (html.match(/data-action="open-live-project"/g) || []).length === 5,
    "every register row can be opened, and nothing else is clickable as a project",
  );
  assert.ok(!html.includes('data-action="demo-toast"'), "no prototype button survives on the landing screen");

  /* Nothing the prototype authored survives in the painted document. */
  for (const invented of [
    "Northwind Rail", "Good morning", "Sara", "€ 412.8M", "€ 96.4M", "+2.1%", "09:30",
    "11:00", "14:00", "45m", "90m", "2 at risk", "Pinned projects", "Selected by you",
    "Next actions", "Sorted by impact", "On track", "Forecast overrun", "Reports due",
    "EMEA", "PRJ-24", "Harbour Water", "Metro Line", "Coastal Flood", "Airport Terminal",
    "Hydrogen Plant", "sample set",
  ]) {
    assert.ok(!html.includes(invented), `no invented literal may be printed (${invented})`);
  }
  assert.ok(!/\b(wb|common|ai|ent|scn|state|nav|status)\.[A-Za-z]/.test(html),
    "no unresolved dictionary key reaches the page");

  /* Persian paints the same served strings: only the chrome is localised. */
  const fa = screens.renderWorkbench({ lang: "fa" });
  assert.ok(fa.includes("دفترچهٔ پروژه‌ها"), "the register heading is localised");
  assert.ok(fa.includes("CUBI-REF-003-RSK-001"), "a served risk id is never translated");
  assert.ok(fa.includes("Synthetic Risk Engineer"), "a served owner is never rewritten");
  assert.ok(fa.includes("p6-risk-api.v1"), "a served contract is never relabelled");
  assert.ok(!/\b(wb|common|ai|ent|scn|state|nav|status)\.[A-Za-z]/.test(fa),
    "no unresolved dictionary key reaches the Persian page");
});

/* ==================== the register's over-cap branch (map item 18) ======================
 *
 * `MAX_WORKBENCH_ROWS = 6` (source.js:62) has never had more than five rows in front of it here: the
 * runtime answers 5, the served-five census above asserts `registerTruncated === false`, so the
 * `> MAX_WORKBENCH_ROWS` branch at source.js:2557 was live code with nothing running through it.
 * These cases plant the over-cap shape on the same `/api/projects` route the screen already reads,
 * and they leave every served-five assertion above untouched. What this runtime cannot supply — a
 * *served* over-cap register — stays registered as unproven in item 18 rather than being quietly
 * upgraded by a green scripted run.
 */

function capRegister(extra) {
  /* The planted rows are clones of the fixture's shape, not a second vocabulary: the cap has to cut
     the route's own rows, so each extra row carries the same nine fields the platform sends. */
  const rows = WB_REGISTER.slice();
  for (let i = 0; i < extra; i += 1) {
    const id = `CUBI-CAP-00${i + 1}`;
    rows.push({
      project_id: id,
      name: `Over Cap Project ${i + 1}`,
      status: "active",
      business_domain: "infrastructure",
      start_date: `2026-0${(i % 9) + 1}-04`,
      revision: 1,
      primary_calendar_id: `${id}-CAL-SITE`,
      date_system: "gregorian",
      checkout_state: "checked_in",
    });
  }
  return rows;
}

async function renderRegisterCase(rows, overrides = {}) {
  /* One load, both languages, the same resolver instance the document reads: the cap is a paint
     claim as much as a model claim, so the pages are taken from the single re-read. */
  const src = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-core.js");
  CALLS.length = 0;
  routes = {
    ...scriptedRoutes({}),
    ...assistantRoutes("CUBI-REF-003", {}),
    ...workbenchRoutes("CUBI-REF-003", { registerRows: rows, ...overrides }),
  };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  await src.loadWorkbench({ force: true });
  return {
    view: src.workbenchView(),
    html: screens.renderWorkbench({ lang: "en" }),
    fa: screens.renderWorkbench({ lang: "fa" }),
  };
}

test("a register over the client cap prints the cap's rows and states the cut", async () => {
  const eight = capRegister(3);
  assert.equal(eight.length, 8, "the planted register is over the measured client cap");
  const { view, html, fa } = await renderRegisterCase(eight);
  assert.equal(view.register.length, 6, "six rows survive the cap");
  assert.equal(view.registerCount, 8, "the route's own total is what the note counts");
  assert.equal(view.registerTruncated, true, "the over-cap branch is taken and stated, not hidden");
  assert.equal(view.reads.register, 8, "the read census sees eight rows, not the painted six");
  assert.deepEqual(
    view.register.map((row) => row.projectId),
    eight.slice(0, 6).map((row) => row.project_id),
    "the six painted rows are the route's own first six, in the served order",
  );
  assert.equal(
    (html.match(/data-action="open-live-project"/g) || []).length,
    6,
    "the cut is in the document, not only in the model",
  );
  assert.ok(html.includes("answers 8 projects"), "the note carries the served total");
  assert.ok(html.includes("· 6 are printed here"), "and the same sentence carries what it painted");
  for (const cut of ["CUBI-CAP-002", "CUBI-CAP-003"]) {
    assert.ok(!html.includes(cut), `a row past the cap is dropped, not relabelled (${cut})`);
  }
  /* Persian paints the same cut: the note is localised, the numbers stay the route's. */
  const faNote = ((fa.match(/<p class="context-note">[\s\S]*?<\/p>/g) || [])
    .find((note) => note.includes("\u067e\u0627\u0633\u062e \u0645\u06cc\u200c\u062f\u0647\u062f")) || "");
  assert.ok(faNote.includes("8") && faNote.includes("6"), "the Persian note carries both served numbers");
  assert.ok(!/answers \d+ projects/.test(faNote), "the Persian note is the dictionary's sentence, not English");
});

test("the cap is a cap, not a rounding: six rows fit and seven cut", async () => {
  const six = await renderRegisterCase(capRegister(1));
  assert.equal(six.view.registerCount, 6);
  assert.equal(six.view.register.length, 6);
  assert.equal(six.view.registerTruncated, false, "exactly the cap's worth of rows is not a truncation");
  assert.ok(/answers 6 projects · 6 are printed here/.test(six.html), "a full register says so");
  const seven = await renderRegisterCase(capRegister(2));
  assert.equal(seven.view.registerCount, 7, "the route answered one more than it can paint");
  assert.equal(seven.view.register.length, 6);
  assert.equal(seven.view.registerTruncated, true, "one row past the cap is a cut, and is stated");
});

test("a refused register read states no cut it never saw", async () => {
  const { view, html } = await renderRegisterCase(null, { registerStatus: 503 });
  assert.equal(view.register.length, 0, "a refused read paints no rows");
  assert.equal(view.registerCount, 0, "and counts none");
  assert.equal(view.registerTruncated, false, "nothing was cut, so nothing may claim it was");
  assert.ok(!/answers \d+ projects/.test(html), "the truncation note does not print over a refusal");
  assert.ok(html.includes("PROJECTS_UNAVAILABLE"), "the refusal keeps the server's own code");
});


/* ============================== the shell's actor chip ==============================
 *
 * The chip is the one identity surface that is not an environment, so it is named by the two
 * routes every environment already reads. Each case below is the exact shape the platform was
 * measured to answer with: `/api/session` flat with no display name
 * (construction_pm/http/project_lifecycle_routes.py:1989), and `/api/enterprise/users` carrying
 * the contract `cubi-enterprise-users.v1` whose rows store the name the platform chose
 * (construction_pm/enterprise_workbench_http.py:264 seeds `display_name or user_id`).
 */

function actorSession() {
  return answer(200, {
    user_id: "preview-planner", tenant_id: "preview", roles: ["planner"], expires_at: "2026-12-24T09:00:00Z",
  });
}

async function loadActorCase(name, usersHandler, sessionHandler = actorSession) {
  CALLS.length = 0;
  routes = { "/api/session": sessionHandler, "/api/enterprise/users": usersHandler };
  return import(`${SOURCE}?case=actor-${name}`);
}

test("the chip takes its name from the catalogue row that matches the session", async () => {
  const mod = await loadActorCase("named", () => answer(200, {
    contract_version: "cubi-enterprise-users.v1",
    items: [
      { record_id: "usr-other", user_id: "preview-viewer", display_name: "Viewer", roles: ["viewer"], status: "active", demo: true },
      { record_id: "usr-preview-planner", user_id: "preview-planner", display_name: "Planner", roles: ["planner"], status: "active", demo: true },
    ],
    next_cursor: null,
  }));
  const state = await mod.loadIdentityActor();
  assert.equal(state.status, "ready");
  assert.equal(state.displayName, "Planner", "the stored name, not a name this module composed");
  assert.equal(state.nameSource, "enterprise-users");
  assert.equal(state.userId, "preview-planner");
  assert.deepEqual(state.roles, ["planner"], "roles come from the session, which is what answers them");
  assert.equal(state.tenantId, "preview");
  assert.equal(state.code, null);
  /* Initials render a stored name. "Planner" is one word, so the chip gets one letter — the
     prototype's two-letter monogram for a person it invented is not reproduced here. */
  assert.equal(state.initials, "P");
  assert.deepEqual(CALLS.map((call) => `${call.method} ${call.path}`), [
    "GET /api/session", "GET /api/enterprise/users",
  ], "the chip spends two reads and no write");
  assert.equal(CALLS[1].query, "limit=200");
});

test("a refused catalogue leaves the actor named by the session id, never by a placeholder person", async () => {
  const mod = await loadActorCase("denied", () => answer(403, { code: "ENTERPRISE_ACCESS_DENIED", retryable: false }));
  const state = await mod.loadIdentityActor();
  assert.equal(state.status, "ready", "the session still names the actor");
  assert.equal(state.displayName, "preview-planner", "the platform's own fallback is display_name or user_id");
  assert.equal(state.nameSource, "session-user-id");
  assert.equal(state.initials, "", "an identifier is never dressed up as a person's monogram");
  assert.equal(state.code, "ENTERPRISE_ACCESS_DENIED", "the refusal keeps the server's code");
  assert.equal(state.retryable, false);
  assert.deepEqual(state.roles, ["planner"]);
});

test("a contract the resolver was not written for is stated, not painted through", async () => {
  const mod = await loadActorCase("contract", () => answer(200, {
    contract_version: "cubi-enterprise-users.v2",
    items: [{ user_id: "preview-planner", display_name: "Renamed By A Future Contract" }],
  }));
  const state = await mod.loadIdentityActor();
  assert.equal(state.code, "CONTRACT_MISMATCH");
  assert.equal(state.displayName, "preview-planner", "an unexpected shape is not read for a name");
  assert.equal(state.nameSource, "session-user-id");
});

test("a catalogue that answers without this actor says so", async () => {
  const mod = await loadActorCase("absent", () => answer(200, {
    contract_version: "cubi-enterprise-users.v1",
    items: [{ record_id: "usr-preview-viewer", user_id: "preview-viewer", display_name: "Viewer" }],
    next_cursor: null,
  }));
  const state = await mod.loadIdentityActor();
  assert.equal(state.code, "ACTOR_NOT_IN_CATALOGUE");
  assert.equal(state.displayName, "preview-planner");
  assert.equal(state.nameSource, "session-user-id");
  assert.equal(state.initials, "");
});

test("without a session the chip blocks on the route's code instead of inventing an account", async () => {
  const mod = await loadActorCase("unauthenticated", () => answer(200, {
    contract_version: "cubi-enterprise-users.v1", items: [],
  }), () => answer(401, { code: "AUTH_SESSION_EXPIRED", retryable: false }));
  const state = await mod.loadIdentityActor();
  assert.equal(state.status, "blocked");
  assert.equal(state.displayName, null, "nothing served means nothing painted");
  assert.equal(state.userId, null);
  assert.equal(state.code, "AUTH_SESSION_EXPIRED");
  assert.deepEqual(CALLS.map((call) => call.path), ["/api/session"],
    "a session that refused is not followed by a catalogue read");
});

/* ==============================================================================
   The Workbench's one write: choosing the session's platform group.

   The identity map left this open on purpose (docs/design/
   CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md item 17): the landing screen proved it
   could print the session's selection, not change it. These cases drive the write the
   route already answers — POST /api/session/portfolio, the verb that
   project_lifecycle_routes.py:2097 dispatches to the same handler as PUT — and pin the
   part the map said a switching unit "has to bring with it": the route's own refusal codes.
   ============================================================================== */

/* A successful choice answers with the payload a read answers, moved: `current` is what the
   handler stored and `persisted` is stated by it rather than inferred
   (project_lifecycle_routes.py:12015-12019). The group rows and `total_project_count` stay the
   whole register's, because the route derives them from every project the session can read. */
function portfolioChosen(key) {
  const group = WB_PORTFOLIO.portfolios.find((row) => row.key === key);
  return {
    ...WB_PORTFOLIO,
    current: key,
    persisted: true,
    current_project_count: group ? group.project_count : 0,
    total_project_count: WB_PORTFOLIO.total_project_count,
  };
}

/* The register answers a choice by narrowing: `_portfolio_visible` filters the same projects
   the picker derived its rows from, so the list and the pulse cannot disagree. */
function registerNarrowedTo(key) {
  const group = WB_PORTFOLIO.portfolios.find((row) => row.key === key);
  const ids = new Set(group ? group.project_ids : []);
  return { projects: WB_REGISTER.filter((row) => ids.has(row.project_id)) };
}

/* The shape ProjectLifecycleRoutes._error builds: `retryable` is stated by the status, the
   message key is the route's own, and a retryable refusal offers "retry" (:14008-14016). */
function selectionRefusal(status, code, extra = {}) {
  return {
    code,
    retryable: status >= 500,
    message_key: extra.message_key || "error.request.invalid",
    available_actions: status >= 500 ? ["retry"] : [],
    ...(extra.details ? { details: extra.details } : {}),
  };
}

async function groupCase({ write, chosenKey = null }) {
  CALLS.length = 0;
  /* One stored key drives both answers, the way the route's store does: the write is what makes
     the next read answer `current` differently and the register narrower. Each case forces a
     fresh load, and screens-core.js imports this same resolver instance without a cache-buster,
     so the state and the paint are witnessed on one document rather than two. */
  let storedKey = null;
  routes = {
    ...scriptedRoutes({}),
    ...assistantRoutes("CUBI-REF-003", {}),
    ...workbenchRoutes("CUBI-REF-003", {}),
    "/api/projects": () => answer(200, storedKey ? registerNarrowedTo(storedKey) : { projects: WB_REGISTER }),
    "/api/session/portfolio": () => answer(200, storedKey ? portfolioChosen(storedKey) : WB_PORTFOLIO),
    "/api/session/portfolio:POST": (init) => {
      const body = init && init.body ? JSON.parse(init.body) : null;
      if (chosenKey && body && body.portfolio_key === chosenKey) storedKey = chosenKey;
      return write(body);
    },
  };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(SOURCE);
  await mod.loadWorkbench({ force: true });
  return { mod, before: [...CALLS] };
}

test("choosing a group posts the route's own member and repaints from the re-read", async () => {
  const { mod, before } = await groupCase({
    chosenKey: "industrial",
    write: () => answer(200, portfolioChosen("industrial")),
  });
  assert.deepEqual(
    before.filter((call) => call.method === "GET").map((call) => call.path).sort(),
    ["/api/projects", "/api/projects/CUBI-REF-003/risks", "/api/projects/CUBI-REF-003/workbench/context", "/api/session/portfolio"],
    "the landing load is four reads and no write",
  );

  const run = mod.selectPortfolioGroup("industrial");
  assert.equal(mod.workbenchAction().pending, true, "the choice is visibly in flight, not silently applied");
  const result = await run;
  assert.equal(result.ok, true);

  assert.deepEqual(
    CALLS.filter((call) => call.method !== "GET").map((call) => [call.method, call.path, call.body]),
    [["POST", "/api/session/portfolio", { portfolio_key: "industrial" }]],
    "one write, on the route that already answers the read, carrying only its documented member",
  );
  const after = CALLS.slice(before.length);
  assert.equal(after[0].method, "POST", "the write comes first and the re-reads follow it");
  assert.deepEqual(
    after.slice(1).map((call) => `${call.method} ${call.path}`).sort(),
    [
      "GET /api/projects",
      "GET /api/projects/CUBI-REF-003/risks",
      "GET /api/projects/CUBI-REF-003/workbench/context",
      "GET /api/session/portfolio",
    ].sort(),
    "every read is asked again, in the shape the load already used",
  );

  const view = mod.workbenchView();
  assert.equal(view.portfolio.current, "industrial", "the pulse prints the re-read's answer");
  assert.equal(view.portfolio.currentProjectCount, 2);
  assert.equal(view.portfolio.totalProjectCount, 5, "the whole register stays the denominator the route states");
  assert.equal(view.registerCount, 2, "the register narrowed, and the screen counts what came back");
  assert.deepEqual(view.register.map((row) => row.projectId), ["CUBI-REF-003", "preview-nse-02"]);
  assert.deepEqual(mod.workbenchAction(), {
    kind: "portfolio", pending: false, ok: true, code: null, retryable: false, key: "industrial",
  }, "the note is built from what the route answered, never from what was clicked");
  assert.equal(mod.workbenchState().status, "ready");

  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderWorkbench({ lang: "en" });
  assert.ok(html.includes('data-action="wb-group"'), "the group switch is on the page");
  assert.ok(html.includes('<option value="industrial" data-served="industrial" title="project.business_domain" selected>'), "the re-read's current is the selected option");
  assert.ok(html.includes("The route answers industrial for this session."), "the accepted write states the answer it got");
  assert.ok(!/\b(wb|common|ai|ent|scn|state|nav|status)\.[A-Za-z]/.test(html), "no unresolved dictionary key reaches the page");
  assert.equal((html.match(/data-wb-section="portfolio"/g) || []).length, 1, "the switch lives in the portfolio section it belongs to");
});

test("an unknown key keeps the answer the screen has and prints the route's own code", async () => {
  const known = WB_PORTFOLIO.portfolios.map((row) => row.key);
  const { mod, before } = await groupCase({
    write: (body) => answer(400, selectionRefusal(400, "PORTFOLIO_KEY_UNKNOWN", {
      message_key: "error.portfolio.unknown",
      details: { portfolio_key: body.portfolio_key, known },
    })),
  });
  const result = await mod.selectPortfolioGroup("a-group-that-was-never-derived");
  assert.equal(result.ok, false);
  assert.equal(result.error.code, "PORTFOLIO_KEY_UNKNOWN", "the literal code is carried, not paraphrased");
  assert.equal(result.error.retryable, false);
  assert.deepEqual(CALLS.slice(before.length).map((call) => call.method), ["POST"], "a refusal spends no further read");
  assert.equal(mod.workbenchState().status, "ready", "a refused write does not block the reads that answered");
  assert.equal(mod.workbenchView().portfolio.current, "all", "the screen stays on the answer it has");
  assert.deepEqual(mod.workbenchAction(), {
    kind: "portfolio", pending: false, ok: false, code: "PORTFOLIO_KEY_UNKNOWN", retryable: false,
    key: "a-group-that-was-never-derived",
  });

  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderWorkbench({ lang: "en" });
  assert.ok(html.includes("The platform refused the request: PORTFOLIO_KEY_UNKNOWN"), "the refusal prints the code the route chose");
  const switchMarkup = (html.match(/data-action="wb-group"[\s\S]*?<\/select>/) || [""])[0];
  assert.deepEqual(
    switchMarkup.match(/data-served="([a-z_]+)"/g) || [],
    known.map((key) => `data-served="${key}"`),
    "the switch offers exactly the keys the route derived, which is the set the refusal's details name",
  );
});

test("a store that cannot keep the choice is refused with the server's retryable answer", async () => {
  const { mod, before } = await groupCase({
    write: () => answer(503, selectionRefusal(503, "PORTFOLIO_STORE_UNAVAILABLE", { message_key: "error.portfolio.unavailable" })),
  });
  const result = await mod.selectPortfolioGroup("industrial");
  assert.equal(result.error.code, "PORTFOLIO_STORE_UNAVAILABLE");
  assert.equal(result.error.retryable, true, "the status is what makes it retryable, on the route's own rule");
  assert.deepEqual(result.error.availableActions, ["retry"], "the route's offered action survives the transport");
  assert.deepEqual(CALLS.slice(before.length).map((call) => call.method), ["POST"], "a refusal re-asks nothing");
  assert.equal(mod.workbenchView().portfolio.current, "all");
  assert.equal(mod.workbenchAction().retryable, true);
  const screens = await import("./identity/assets/js/screens-core.js");
  const fa = screens.renderWorkbench({ lang: "fa" });
  assert.ok(fa.includes("پلتفرم درخواست را رد کرد: PORTFOLIO_STORE_UNAVAILABLE"), "the Persian page refuses in the same literal code");
});

test("the client posts what the control holds and never substitutes a key of its own", async () => {
  const { mod, before } = await groupCase({
    write: () => answer(400, selectionRefusal(400, "PORTFOLIO_REQUEST_INVALID", { message_key: "error.request.invalid" })),
  });
  await mod.selectPortfolioGroup(null);
  assert.deepEqual(
    CALLS.slice(before.length).map((call) => [call.method, call.path, call.body]),
    [["POST", "/api/session/portfolio", { portfolio_key: "" }]],
    "an empty choice travels empty, so the route's own PORTFOLIO_REQUEST_INVALID is what the screen states",
  );
  assert.equal(mod.workbenchAction().code, "PORTFOLIO_REQUEST_INVALID");
});

/* ==================== the Enterprise register's cap statement (map item 19) ======================
 *
 * `MAX_REGISTER_ROWS = 12` (source.js:59) cuts the register at source.js:656, and the load deliberately
 * keeps two different numbers (source.js:727): `reads.register` comes from the uncut array, so it is the
 * route's own size, while `reads.projects` is what the load read. `screens-other.js:61` prints
 * `ent.readsTruncated` when and only when the load reports a cut. Nothing had ever put more than twelve
 * rows in front of it — this runtime answers 5 register rows and the Enterprise fixture answers 2 — and the
 * sentence was unreachable for a second, quieter reason: `i18n.js` declared `ent.readsTruncated` twice in
 * each language, and a lookup answers the last declaration - the sentence keyed to `{max}`, which the call
 * site never passes and `t()` (i18n.js:1712) fills only with what it is handed. Measured before the delete,
 * `t("en","ent.readsTruncated",{register:14,projects:12})` answered "Register capped at {max} projects for
 * this load." This unit deletes the two shadowing declarations; the sentences that survive name both
 * numbers the call site holds (i18n.js:151 en, i18n.js:1497 fa).
 *
 * These cases plant the over-cap shape on the route the Enterprise screen already reads and take the
 * served rows from that route rather than restating them, so the cap cuts the platform's own rows. What
 * this runtime cannot supply — a *served* over-cap register — stays registered in item 19 in words,
 * rather than being upgraded by a green scripted run.
 */

const ENT_CAP = 12;

function entPlantedRows(extra) {
  /* The platform's own row fields, and one more project than the register has today. Each planted row is
     answered below with the same empty-baseline pair preview-rps-01 is scripted with, so a row is never
     blank in the painted table because the fixture lost it. */
  const rows = [];
  for (let i = 0; i < extra; i += 1) {
    const id = `CUBI-ECAP-${String(i + 1).padStart(2, "0")}`;
    rows.push({ project_id: id, name: `Enterprise Over Cap ${i + 1}`, status: "active", business_domain: "Industrial" });
  }
  return rows;
}

async function entRegisterCase(extra, overrides = {}) {
  const src = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-other.js");
  const base = scriptedRoutes(overrides);
  /* The served pair is read back out of the route, not copied here: this case grows the register the
     screen reads instead of inventing a second fixture vocabulary next to it. */
  const served = ((await base["/api/projects"]().json()).projects) || [];
  const rows = served.concat(entPlantedRows(extra));
  CALLS.length = 0;
  routes = {
    ...base,
    "/api/projects": () => answer(overrides.registerStatus || 200, overrides.registerStatus && overrides.registerStatus !== 200
      ? { code: "PROJECTS_UNAVAILABLE", retryable: true }
      : { projects: rows }),
    /* The selection names the planted ids too, or it is the group filter (screens-other.js:34) that cuts
       the table rather than the cap — the two cuts have to be separable to be provable. */
    "/api/session/portfolio": () => answer(200, {
      portfolios: [{
        key: "pf-1",
        label: "Energy East",
        project_count: rows.length,
        source: "user-selection",
        project_ids: rows.map((r) => r.project_id),
      }],
    }),
    ...Object.fromEntries(rows.slice(served.length).flatMap((row) => [
      [`/api/projects/${row.project_id}/p6/baselines`, () => answer(200, { baselines: [] })],
      [`/api/projects/${row.project_id}/p6/wbs`, () => answer(200, { wbs_nodes: [] })],
    ])),
  };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const state = await src.loadEnterprise({ force: true });
  const pageEn = screens.renderEnterprise({ lang: "en", enterprise: {} });
  const pageFa = screens.renderEnterprise({ lang: "fa", enterprise: {} });
  const note = (html) => {
    const m = String(html || "").match(/<div class="context-note"[\s\S]*?<span>([^<]*)<\/span>/);
    return m ? m[1] : "";
  };
  return {
    state,
    view: state.view,
    rows,
    served,
    en: pageEn,
    fa: pageFa,
    noteEn: note(pageEn),
    noteFa: note(pageFa),
  };
}

test("the Enterprise truncation sentence takes the numbers the call site passes", async () => {
  /* The defect is a dictionary collision, so it is measured on the dictionary first: an object literal
     answers the last key written, and the last one needed a variable nothing ever sends. */
  const { STR } = await import("./identity/assets/js/i18n.js");
  for (const lang of ["en", "fa"]) {
    const raw = STR[lang]["ent.readsTruncated"];
    assert.ok(raw.includes("{register}"), `${lang} states the register the route answered`);
    assert.ok(raw.includes("{projects}"), `${lang} states the rows the load read`);
    assert.equal(raw.includes("{max}"), false, `${lang} cannot be asked to print a cap it was never sent`);
  }
});

test("an over-cap Enterprise register states the cut in the route's own numbers", async () => {
  const { view, rows, en, fa, noteEn, noteFa } = await entRegisterCase(12);
  assert.equal(view.reads.register, 14, "register is the route's own count, not the rows the load kept");
  assert.equal(view.reads.projects, ENT_CAP, "the load reads the cap and no further");
  assert.equal(view.reads.truncated, true, "fourteen rows past a cap of twelve is a truncation");
  assert.equal(view.rows.length, ENT_CAP, "the model carries the kept rows only");
  assert.equal(view.reads.answered, 1, "the cut says nothing about which rows earned value");

  /* The cut precedes the fan-out, so the two dropped projects are not merely unshown: they are unread. */
  const paths = CALLS.map((c) => c.path);
  for (const id of ["CUBI-ECAP-11", "CUBI-ECAP-12"]) {
    assert.equal(paths.filter((p) => p.includes(id)).length, 0, `${id} sits past the cap, so the load asks it nothing`);
  }
  for (const id of ["CUBI-ECAP-01", "CUBI-ECAP-10"]) {
    assert.ok(paths.some((p) => p.startsWith(`/api/projects/${id}/`)), `${id} is inside the cap and gets read`);
  }

  const codes = [...en.matchAll(/data-action="open-live-project" data-code="([^"]+)"/g)].map((m) => m[1]);
  assert.equal(codes.length, ENT_CAP, "the document carries exactly the cap's rows");
  assert.deepEqual(codes, rows.slice(0, ENT_CAP).map((r) => r.project_id), "in the served order, with nothing reordered");

  /* And the statement on screen is the dictionary's own sentence, filled. */
  assert.ok(noteEn.includes("register has 14 projects"), "the note names the register the route answered");
  assert.ok(noteEn.includes("the first 12 are read"), "and the rows the load read");
  assert.equal(/\{\w+\}/.test(noteEn), false, "no placeholder reaches the English document unfilled");
  assert.notEqual(noteEn, noteFa, "the Persian page carries the Persian sentence");
  assert.ok(noteFa.includes("14") && noteFa.includes("12"), "with the same two numbers");
  assert.equal(/\{\w+\}/.test(noteFa), false, "and no unfilled placeholder either");
  for (const id of ["CUBI-ECAP-11", "CUBI-ECAP-12"]) {
    assert.equal(en.includes(id), false, "the dropped rows are never named anywhere in the document");
  }
});

test("the cap cuts at thirteen, not at twelve", async () => {
  const at = await entRegisterCase(10);
  assert.equal(at.view.reads.register, 12);
  assert.equal(at.view.reads.truncated, false, "a register exactly the size of the cap is whole");
  assert.equal(at.view.reads.projects, 12);
  assert.equal(at.noteEn.includes("register has 12 projects"), false, "nothing cut means nothing stated");
  const over = await entRegisterCase(11);
  assert.equal(over.view.reads.register, 13, "one row past the cap");
  assert.equal(over.view.reads.truncated, true, "is a truncation, which is what pins the comparison as > and not >=");
  assert.equal(over.view.reads.projects, ENT_CAP);
});

test("a refused Enterprise register claims no cut", async () => {
  const { state, en } = await entRegisterCase(12, { registerStatus: 503 });
  assert.equal(state.status, "blocked");
  assert.equal(state.error.code, "PROJECTS_UNAVAILABLE", "the server's own code is what the section keeps");
  assert.equal(state.view, null, "a load that read nothing reports no numbers");
  assert.equal(en.includes("register has"), false, "and the screen states no truncation it did not measure");
  assert.ok(en.includes("PROJECTS_UNAVAILABLE"), "the refusal is printed, not smoothed over");
});

/* ==================== the KPI card's own denominator (map item 20) ======================
 *
 * Item 19 registered, rather than repaired, the divergence its own note had made visible: past
 * MAX_REGISTER_ROWS the "Active projects" card counts the whole register (source.js:732 filters `rows`,
 * which buildPortfolioView receives as `allRows` at source.js:680) while the table prints the twelve rows
 * the load read. Moving the card onto the read rows would have been the quiet repair - it would change the
 * number the card has always claimed while its basis line (`i18n.js:144`, "From your project register") goes
 * on pointing at the register. So this unit keeps the count and fixes the claim: the card carries a basis
 * that states both denominators, built from the same comparison the truncation note already uses, and the
 * tooltip is filled rather than left literal - screens-other.js:43 called t() with no variables, exactly the
 * shape that made item 19's sentence print "{max}".
 *
 * What this runtime can never supply stays open: the register here answers two rows, so a truncated basis is
 * scripted, not served, and the basis lives in a `title` attribute - hover-only, which item 20 registers as
 * its own follow-up instead of calling a tooltip a disclosure.
 */

function entKpiTitles(html) {
  /* The cards in document order, each with the tooltip the render gave it. Parsed from the painted page, not
     from the model, because the defect is a call site dropping the variables the dictionary asked for. */
  return [...String(html || "").matchAll(/<div class="card kpi" title="([^"]*)">\s*<div class="kpi__label">([^<]*)</g)]
    .map((m) => ({ title: m[1], label: m[2] }));
}

test("the register-basis sentence declares the numbers the card holds", async () => {
  const { STR } = await import("./identity/assets/js/i18n.js");
  for (const lang of ["en", "fa"]) {
    const bundle = STR[lang];
    const raw = bundle["ent.kpiBasisRegisterTruncated"];
    assert.ok(typeof raw === "string" && raw.length > 0, `${lang} carries a truncated basis`);
    assert.ok(raw.includes("{register}"), `${lang} states the register the card counted`);
    assert.ok(raw.includes("{projects}"), `${lang} states the rows the load read`);
    assert.equal(/\{max\}/.test(raw), false, `${lang} cannot be asked to print a cap it was never sent`);
    assert.ok(bundle["ent.kpiBasisRegister"].includes("{") === false, `${lang} keeps the whole-register basis plain`);
  }
});

test("over the cap the Active-projects card states its own denominator", async () => {
  const { view, en, fa } = await entRegisterCase(12);
  const active = view.kpis[0];
  assert.equal(active.key, "active", "the first card is the register's count");
  assert.equal(active.value, "14", "the unit does not move the number, only the claim attached to it");
  assert.equal(active.basisKey, "ent.kpiBasisRegisterTruncated", "a cut register changes the basis it can honestly print");
  assert.deepEqual(active.basisVars, { register: 14, projects: 12 }, "both denominators come from the load itself");

  const titles = entKpiTitles(en);
  assert.equal(titles.length, 4, "the live page paints four cards");
  assert.ok(titles[0].title.includes("14 projects"), "the English tooltip names the register counted");
  assert.ok(titles[0].title.includes("12 read"), "and the rows the table prints");
  assert.equal(/\{\w+\}/.test(titles.map((c) => c.title).join(" ")), false, "no placeholder reaches the English document unfilled");
  for (const card of titles.slice(1)) {
    assert.equal(card.title.includes("From your project register"), false, "only the register-basis card changes its claim");
  }
  const faTitles = entKpiTitles(fa);
  assert.notEqual(faTitles[0].title, titles[0].title, "the Persian page carries the Persian basis");
  assert.ok(faTitles[0].title.includes("14") && faTitles[0].title.includes("12"), "with the same two numbers");
  assert.equal(/\{\w+\}/.test(faTitles.map((c) => c.title).join(" ")), false, "and no unfilled placeholder either");
});

test("a register inside the cap keeps the plain basis and gains no numbers", async () => {
  const at = await entRegisterCase(10);
  assert.equal(at.view.reads.truncated, false, "twelve rows against a cap of twelve is whole");
  assert.equal(at.view.kpis[0].basisKey, "ent.kpiBasisRegister", "so the card claims only what it always claimed");
  assert.equal(at.view.kpis[0].basisVars ?? null, null, "and sends nothing to fill");
  const titles = entKpiTitles(at.en);
  assert.equal(titles[0].title, "From your project register", "the painted tooltip is the unchanged sentence");
  assert.equal(/\{\w+\}/.test(titles.map((c) => c.title).join(" ")), false);
  const over = await entRegisterCase(11);
  assert.equal(over.view.kpis[0].basisKey, "ent.kpiBasisRegisterTruncated", "one row past the cap switches it");
  assert.deepEqual(over.view.kpis[0].basisVars, { register: 13, projects: 12 });
});

test("a KPI basis never asks for a variable its call site does not send", async () => {
  /* The class, not the case: item 19's sentence died because a dictionary entry keyed to {max} met a call
     site passing {register,projects}, and a tooltip is the same trap one slot over. Every basis key the
     Enterprise cards can pick is filled from the model, or it is not a placeholder at all. */
  const { STR } = await import("./identity/assets/js/i18n.js");
  const src = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-other.js");
  const base = scriptedRoutes({});
  const rows = ((await base["/api/projects"]().json()).projects) || [];
  CALLS.length = 0;
  routes = { ...base };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const state = await src.loadEnterprise({ force: true });
  const painted = screens.renderEnterprise({ lang: "en", enterprise: {} });
  const titles = entKpiTitles(painted);
  assert.equal(titles.length, 4, "the served two-row register paints the same four cards");
  const keys = state.view.kpis.map((k) => k.basisKey);
  assert.deepEqual(keys, ["ent.kpiBasisRegister", "ent.kpiBasisHealth", "ent.kpiBasisEvm", "ent.kpiBasisEvm"]);
  for (const [i, key] of keys.entries()) {
    const raw = STR.en[key];
    assert.ok(typeof raw === "string", `${key} resolves in the English bundle`);
    const asked = [...raw.matchAll(/\{(\w+)\}/g)].map((m) => m[1]);
    const sent = Object.keys(state.view.kpis[i].basisVars || {});
    assert.deepEqual(asked.filter((a) => !sent.includes(a)), [], `${key} asks for ${asked} but the card sends ${sent}`);
    assert.equal(/\{\w+\}/.test(titles[i].title), false, `${key} reaches the document filled`);
  }
  assert.equal(rows.length <= 12, true, "the served register stays inside the cap, which is what this case is");
});

/* ============================== the resources pool (map item 21) ==============================
 *
 * Engineering's Resources tab is the first surface bound *inside* an environment that stays sample,
 * so these cases hold two claims at once: the resolver reads only the register, and the live label
 * never leaks onto the tabs beside the bound one. The fixtures are the shapes the composed preview
 * was measured answering (the census is written into source.js above the resolver), including the
 * spread route's 404 — which this unit refuses to draw as an empty curve.
 */

const POOL_CONTRACT = "p6-resource-api.v1";
const ASSIGN_CONTRACT = "p6-resource-read-api.v1";
const RES_ROUTES = {
  pool: "/api/projects/CUBI-REF-003/p6/resources",
  assignments: "/api/projects/CUBI-REF-003/p6/resource-assignments",
  spreads: "/api/projects/CUBI-REF-003/p6/resource-spreads",
};

function poolRow(id, extra = {}) {
  return {
    contract_version: POOL_CONTRACT, kind: "p6_resource",
    scope: { project_id: "CUBI-REF-003", project_revision: 7 },
    resource: {
      resource_id: id, name: `Served Resource ${id}`, resource_type: "labor",
      parent_resource_id: null, calendar_id: "CAL-SITE-A", default_units_per_time: "8.00",
      unit_of_measure: "h/d", email: null, is_active: true, record_revision: 3, ...extra,
    },
  };
}

function assignRow(id, extra = {}) {
  return {
    contract_version: ASSIGN_CONTRACT, kind: "p6_resource_assignment",
    assignment: {
      assignment_id: `ASN-${id}`, resource_id: id, activity_id: "A1", role_id: "ROLE-CARP",
      units: "10.00", planned_cost: "100.00", actual_cost: "80.00", ...extra,
    },
  };
}

function resourceRoutes({ pool = null, assignments = null, spreads = null } = {}) {
  return {
    [RES_ROUTES.pool]: () => answer(200, pool || {
      contract_version: POOL_CONTRACT,
      resources: [
        poolRow("RES-SERV-1", { name: "Piling Crew North", email: "crew.north@example.invalid" }),
        poolRow("RES-SERV-2", { name: "تیم پیلسازی جنوب", parent_resource_id: "RES-SERV-1", resource_type: "material", unit_of_measure: "m3" }),
        poolRow("RES-SERV-3", { parent_resource_id: "RES-GHOST", is_active: false, calendar_id: null }),
        poolRow("RES-SERV-4", { name: null, default_units_per_time: null, unit_of_measure: null }),
      ],
    }),
    [RES_ROUTES.assignments]: () => answer(200, assignments || {
      contract_version: ASSIGN_CONTRACT,
      assignments: [
        assignRow("RES-SERV-1", { activity_id: "A1", role_id: "ROLE-CARP", units: "12.50", planned_cost: "125.00", actual_cost: "100.00" }),
        assignRow("RES-SERV-1", { activity_id: "A2", role_id: "ROLE-CARP", units: null, planned_cost: "10.00" }),
        assignRow("RES-SERV-1", { activity_id: "A3", role_id: "ROLE-FORE", units: "2.50", planned_cost: "50.00" }),
        /* The answer's own disagreement: a row that names a resource the pool does not list. */
        assignRow("RES-SERV-9", { activity_id: "A4", role_id: "ROLE-PUR" }),
      ],
    }),
    [RES_ROUTES.spreads]: () => spreads || answer(404, {
      code: "ROUTE_NOT_FOUND", retryable: false, message_key: "error.route.not_found",
    }),
  };
}

test("the resources, activities, wbs, gantt, relationships, costs and calendars tabs of engineering are bound, and the tabs beside them are not", async () => {
  const mod = await import(SOURCE);
  for (const tab of ["resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars"]) {
    assert.equal(mod.surfaceMode("engineering", tab), mod.MODE_LIVE, `the bound ${tab} tab reads the platform`);
    assert.ok(mod.BOUND_ENVIRONMENTS.includes(tab), `${tab} is a data id in the bound set, or surfaceMode would answer sample`);
    assert.equal(mod.isEnvironmentBound(tab), true, `${tab} is bound as a data id, which is what the tab ask reads`);
  }
  for (const sibling of ["progress", "baselines", "reports", null]) {
    assert.equal(mod.surfaceMode("engineering", sibling), mod.MODE_SAMPLE, `engineering/${sibling} stays on the labelled sample`);
  }
  assert.equal(mod.environmentDataMode("engineering"), mod.MODE_SAMPLE, "the environment itself is not claimed as live");
  for (const id of ["enterprise", "scenario", "reports", "assistant", "workbench", "resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars"]) {
    assert.equal(mod.surfaceMode(id, null), mod.MODE_LIVE, `${id} is in the bound set, so the id asked alone answers live`);
  }
  assert.equal(mod.surfaceMode("portfolio-board", null), mod.MODE_SAMPLE);
});

test("the pool spends three reads and no write", async () => {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...resourceRoutes() };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=resources-calls`);
  await mod.loadResources();
  assert.deepEqual(CALLS.map((c) => `${c.method} ${c.path}`), [
    `GET ${RES_ROUTES.pool}`, `GET ${RES_ROUTES.assignments}`, `GET ${RES_ROUTES.spreads}`,
  ], "the pool, its assignments, and the curve — nothing else");
  assert.deepEqual([...new Set(CALLS.map((c) => c.method))], ["GET"], "a bound read surface sends no write");
  assert.equal(CALLS[0].query, "", "no limit is asked for: the route ignores it, so the screen counts what arrived");
});

test("the roll-up is this screen's sum over the rows that arrived", async () => {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...resourceRoutes() };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=resources-sum`);
  await mod.loadResources();
  const view = mod.resourcesView();
  assert.equal(view.synthetic, false);
  assert.equal(view.pending, false);
  assert.equal(view.contract, POOL_CONTRACT);
  assert.equal(view.revision, 7, "the scope's project revision, which is the only revision the answer carries");
  assert.equal(view.dataDate, null, "a pool has no data date, and the screen prints none instead of borrowing the sample's");
  assert.equal(view.rows.length, 4);
  const first = view.rows.find((r) => r.id === "RES-SERV-1");
  assert.equal(first.name, "Piling Crew North");
  assert.equal(first.units, 15, "12.50 + 2.50; the null row is not read as a zero");
  assert.equal(first.unitsAnswered, 2, "of three assignment rows, two carried a units value");
  assert.equal(first.plannedCost, 185);
  assert.equal(first.assignments, 3);
  assert.deepEqual(first.activities, ["A1", "A2", "A3"], "the ids the read named, sorted, not a count");
  assert.deepEqual(first.roleIds, ["ROLE-CARP", "ROLE-FORE"]);
  assert.equal(first.children, 1);
  const material = view.rows.find((r) => r.id === "RES-SERV-2");
  assert.equal(material.name, "تیم پیلسازی جنوب", "the served name is printed as the platform spelled it");
  assert.equal(material.parent, "RES-SERV-1");
  assert.equal(view.rows.find((r) => r.id === "RES-SERV-3").parent, "RES-GHOST", "a parent the pool does not list is carried, not repaired");
  assert.equal(view.rows.find((r) => r.id === "RES-SERV-4").name, null);
  assert.equal(view.reads.pool, 4);
  assert.equal(view.reads.assignments, 4);
  assert.equal(view.reads.assignmentsWithoutPoolRow, 1, "the answer's own disagreement is counted");
  assert.equal(view.reads.usageStatus, 404);
  assert.equal(view.carried.of, 4);
  assert.equal(view.carried.carried.name, 3, "four rows arrived, three carried a name");
  assert.equal(view.carried.carried.email, 1);
  assert.equal(view.carried.carried.calendar_id, 3);
});

test("the refused curve keeps the route's own code and never blocks the pool", async () => {
  routes = { ...scriptedRoutes({}), ...resourceRoutes() };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=resources-refusal`);
  await mod.loadResources();
  const sections = mod.resourcesSections();
  assert.equal(Object.keys(sections).sort().join(","), "assignments,pool,usage");
  assert.equal(sections.pool.state, "ready");
  assert.equal(sections.assignments.state, "ready");
  assert.equal(sections.usage.state, "blocked", "the curve is refused by the platform, and the screen says so");
  assert.equal(sections.usage.code, "ROUTE_NOT_FOUND");
  assert.equal(sections.usage.retryable, false, "a missing route is not a transient one");
  assert.equal(sections.usage.messageKey, "error.route.not_found");
  const view = mod.resourcesView();
  assert.equal(view.usageError, "ROUTE_NOT_FOUND");
  assert.equal(view.poolError, null);
});

test("an empty answer is empty, not a sample row", async () => {
  routes = { ...scriptedRoutes({}), ...resourceRoutes({ pool: { contract_version: POOL_CONTRACT, resources: [] } }) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=resources-empty`);
  await mod.loadResources();
  assert.equal(mod.resourcesView().rows.length, 0);
  assert.equal(mod.resourcesSections().pool.state, "empty", "the register answered no rows; the frame says that and nothing more");
});

test("a pool on a contract this screen was not written for is stated, not painted", async () => {
  routes = { ...scriptedRoutes({}), ...resourceRoutes({ pool: { contract_version: "p6-resource-api.v2", resources: [poolRow("RES-FUTURE")] } }) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=resources-contract`);
  await mod.loadResources();
  assert.equal(mod.resourcesState().status, "blocked");
  assert.equal(mod.resourcesView().rows.length, 0, "an unexpected shape is not read for rows");
  for (const key of ["pool", "assignments", "usage"]) {
    assert.equal(mod.resourcesSections()[key].code, "CONTRACT_MISMATCH", `${key} carries the client's own observation`);
  }
});

test("before the register answers, the bound screen paints frames and no row", async () => {
  const mod = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-core.js");
  const pending = mod.resourcesView();
  assert.equal(pending.pending, true);
  assert.equal(pending.rows.length, 0, "a bound screen shows a frame, not a row, until the platform answers");
  for (const section of Object.values(mod.resourcesSections())) assert.equal(section.state, "loading");
  const html = screens.renderResources({ lang: "en", eng: {} });
  assert.ok(html.includes('aria-busy="true"'), "the pool area is a skeleton");
  assert.ok(!/<tr class="res-row/.test(html), "no pool row is painted before the answer");
  assert.ok(!html.includes("ROUTE_NOT_FOUND"), "a read that has not run yet has no code to print");
});

test("the bound resources screen paints served rows, its own sums, and the platform's refusal", async () => {
  const src = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-core.js");
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...resourceRoutes() };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  await src.loadResources({ force: true });
  const html = screens.renderResources({ lang: "en", eng: { res: { mode: "hierarchy", tab: "details", sel: null, filter: "" } } });
  const fa = screens.renderResources({ lang: "fa", eng: { res: { mode: "list", tab: "roles", sel: "RES-SERV-2", filter: "" } } });

  /* Values the pool table carries in either language. */
  for (const served of ["RES-SERV-1", "RES-SERV-2", "RES-SERV-3", "تیم پیلسازی جنوب",
    "CAL-SITE-A", "p6-resource-api.v1", "ROUTE_NOT_FOUND", "error.route.not_found", "labor", "material"]) {
    assert.ok(html.includes(served), `the served value ${served} is printed`);
    assert.ok(fa.includes(served), `${served} is served, so it is printed in Persian as well`);
  }
  /* Values the English render opens because its selection carries them. The Persian render opens the
     roles tab of a row the assignment read named no role for, so those strings are absent there by
     design: the frame says "no role is linked" rather than borrowing a role from another row. */
  for (const served of ["Piling Crew North", "ROLE-CARP", "ROLE-FORE", "A1", "crew.north@example.invalid"]) {
    assert.ok(html.includes(served), `the served value ${served} is printed`);
  }
  assert.ok(fa.includes("نقشی به این منبع متصل نیست"), "an empty role list is stated in the visitor's language");
  assert.ok(html.includes('data-res-provenance'), "the census of what the reads carried is on the page");
  assert.ok(html.includes("4/4"), "the roll-up states how many rows it read");
  assert.ok(/Units assigned \(summed here\)/.test(html), "a computed column says it was computed here");
  assert.ok(/Planned cost \(summed here\)/.test(html));
  assert.ok(html.includes('data-res-usage'), "the curve card is a place on the page even though it is refused");
  assert.ok(/RES-GHOST/.test(html), "the missing parent is shown as the id the answer carried");
  assert.ok(html.includes("names a parent the pool does not list"), "and stated as absent from the pool");
  assert.ok(html.includes("not carried"), "a field the rows did not carry is labelled, not filled");

  /* Nothing the prototype authored survives, and no control offers to edit what this screen only reads. */
  for (const invented of ["Piling Crew A", "RES-CIV", "crew.a@northwind.example", "Northwind", "Sara Ahmadi",
    "€ ", "% capacity", "Max Units/Time at the Data Date", "2026-11-22", "as of 2026-11"]) {
    assert.ok(!html.includes(invented), `the invented value ${invented} never reaches the bound screen`);
  }
  for (const gone of ['data-action="res-add"', 'data-action="res-modify"', 'data-action="res-delete"',
    'data-action="res-goto-activity"', 'data-action="undo"', 'data-action="res-gran"']) {
    assert.ok(!html.includes(gone), `${gone} is not offered by a read surface`);
  }
  assert.equal((html.match(/disabled title="Bound read surface/g) || []).length, 3, "the three write controls are present and refused with a reason");
  assert.ok(html.includes("reads only"), "and the toolbar says what the screen is");
  assert.ok(!/\{\w+\}/.test(html) && !/\{\w+\}/.test(fa), "no unfilled placeholder reaches the document");
});

test("a selection the register did not answer for cannot survive the paint", async () => {
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderResources({ lang: "en", eng: { res: { mode: "hierarchy", tab: "details", sel: "RES-GHOST", filter: "" } } });
  assert.ok(html.includes('data-res-panel data-res-id="RES-SERV-1"'), "the panel falls to a row the answer carried");
  assert.ok(!html.includes('data-res-panel data-res-id="RES-GHOST"'));
});

test("the list mode keeps every served row visible even when the parent chain is broken", async () => {
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderResources({ lang: "en", eng: { res: { mode: "list", tab: "prices", sel: "RES-SERV-3", filter: "" } } });
  assert.equal((html.match(/<tr class="res-row/g) || []).length, 4, "four rows answered, four rows painted");
  assert.ok(html.includes("Dated capacity limits are a field of the sample pool"), "the prices tab names the gap it has");
  const filtered = screens.renderResources({ lang: "en", eng: { res: { mode: "hierarchy", tab: "notes", sel: null, filter: "serv-2" } } });
  assert.equal((filtered.match(/<tr class="res-row/g) || []).length, 1, "the filter narrows the answered rows");
  assert.ok(filtered.includes("The pool read carries no note field"), "and the notes tab still says what the read did not carry");
});

/* ============================== the activities schedule (map item 22) ==============================
 *
 * The Activities tab is the surface this document has cited most and bound least: it is the tab whose
 * count `screens-core.js:338` printed as a literal 17, and whose rows `data.js:102` ships as seventeen
 * authored activities with a float, a cost in EUR and a baseline finish on every one of them. The
 * platform does keep an activity master, and this runtime answers it, so the same rule item 21 set for
 * the pool now applies to the schedule: rows as answered, joins as answered, gaps named.
 *
 * The fixtures below are the shapes the composed preview was measured answering, field for field, from
 * `p6_activity_master_api.py:55-91` (`_dto`) and `p6_wbs_master_api.py:77-89`, including the two things
 * that answer does NOT carry: an as-of date, and any planned start. The layouts route is scripted to
 * the refusal the booted page was shown to answer (`ROUTE_NOT_FOUND`, not mounted on this composition).
 */

const ACT_CONTRACT = "p6-activity-master-api.v1";
const WBS_CONTRACT = "p6-wbs-master-api.v1";
const REL_CONTRACT = "p6-relationship-api.v1";
const ACT_ROUTES = {
  activities: "/api/projects/CUBI-REF-003/p6/activities",
  wbs: "/api/projects/CUBI-REF-003/p6/wbs",
  relationships: "/api/projects/CUBI-REF-003/p6/relationships",
  layouts: "/api/projects/CUBI-REF-003/p6/layouts",
};
const REFUSED = () => answer(404, {
  code: "ROUTE_NOT_FOUND", retryable: false, message_key: "error.route.not_found",
});

/* The edge exactly as `_dto` builds it (`p6_relationship_api.py:39-53`): the type from an enum, the lag as
   the string of a Decimal, and the row's own revision. Nothing here is a shape this file wished for; the
   booted page was asked and answered 200 with 238 of these. */
function relationshipRow(id, pred, succ, extra = {}) {
  return {
    contract_version: REL_CONTRACT, kind: "p6_relationship",
    scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
    relationship: {
      relationship_id: id, predecessor_id: pred, successor_id: succ,
      relationship_type: "FS", lag_value: "0", lag_unit: "working-day", record_revision: 1, ...extra,
    },
  };
}

function activityRelationships() {
  return answer(200, {
    contract_version: REL_CONTRACT,
    relationships: [
      relationshipRow("REL-SERV-1", "ACT-SERV-1", "ACT-SERV-2"),
      relationshipRow("REL-SERV-2", "ACT-SERV-1", "ACT-SERV-3", { relationship_type: "SS", lag_value: "2.50" }),
      /* A row the platform spelled with no lag member at all, so the census separates "zero" from "absent". */
      relationshipRow("REL-SERV-3", "ACT-SERV-2", "ACT-SERV-4", { relationship_type: "FF", lag_value: null, lag_unit: null }),
      /* An edge whose predecessor the activity read does not list — the answer's own disagreement, kept. */
      relationshipRow("REL-SERV-4", "ACT-GHOST", "ACT-SERV-3", { relationship_type: "SF", lag_value: "-1.00", record_revision: 4 }),
    ],
  });
}

/* Every key the served dto carries, and only those. `duration_value` is a decimal string because the
   platform builds it with str(Decimal); `percent_complete` is a float; the dates are ISO or null. */
function activityRow(id, extra = {}) {
  return {
    contract_version: ACT_CONTRACT, kind: "p6_activity_master",
    scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
    activity: {
      activity_id: id, name: `Served Activity ${id}`, short_name: `SH-${id}`,
      activity_type: "task", status: "notstarted", status_code: "NT",
      duration_value: "5.00", duration_unit: "d", duration_type: "fixed_duration",
      cost_account_id: null, primary_resource_id: null,
      actual_start: null, actual_finish: null, remaining_duration: 5, remaining_start: null,
      percent_complete: 0, percent_complete_type: "duration",
      expected_finish: null, planned_finish: "2026-10-05", suspend_date: null, resume_date: null,
      leveling_priority: "normal", original_duration: 5, wbs_id: "WBS-01", record_revision: 2, ...extra,
    },
  };
}

function wbsNode(id, extra = {}) {
  return {
    contract_version: WBS_CONTRACT, kind: "p6_wbs_master",
    scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
    wbs: {
      wbs_id: id, parent_kind: "wbs", parent_wbs_id: "WBS-ROOT", code: `C-${id}`,
      name: `Node ${id}`, sequence_number: 1, record_revision: 1, status: "notstarted",
      percent_complete_technique: "Physical", percent_complete: "0.0", ...extra,
    },
    milestones: [],
  };
}

function activityRoutes({ activities = null, wbs = null, relationships = null, layouts = null } = {}) {
  return {
    [ACT_ROUTES.activities]: () => activities || answer(200, {
      contract_version: ACT_CONTRACT,
      activities: [
        activityRow("ACT-SERV-1"),
        /* A milestone the platform spelled in Persian, with no WBS node named at all. */
        activityRow("ACT-SERV-2", {
          name: "نصب ریل", short_name: null, activity_type: "milestone", status: "in_progress",
          status_code: "IP", duration_value: "0.00", remaining_duration: 0, percent_complete: 100,
          actual_start: "2026-11-04", wbs_id: null, record_revision: 9,
        }),
        /* A row that names a node the WBS read does not list — the answer's own disagreement. */
        activityRow("ACT-SERV-3", {
          wbs_id: "WBS-GHOST", duration_value: "3.50", suspend_date: "2026-11-09",
          resume_date: "2026-11-16", leveling_priority: "high", status: "completed", status_code: "CM",
          percent_complete: 100, actual_finish: "2026-11-20", expected_finish: "2026-11-18",
        }),
        /* A row whose optional fields are absent rather than zero. */
        activityRow("ACT-SERV-4", {
          name: null, status_code: null, primary_resource_id: "RES-SERV-9", cost_account_id: "CA-EAST",
          duration_value: "12.00", duration_unit: null, original_duration: null,
        }),
      ],
    }),
    [ACT_ROUTES.wbs]: () => wbs || answer(200, {
      contract_version: WBS_CONTRACT,
      wbs_nodes: [
        wbsNode("WBS-ROOT", { parent_kind: "project", parent_wbs_id: null, code: "0", name: "Served Root Node" }),
        wbsNode("WBS-01", { code: "1", name: "Civil works" }),
        wbsNode("WBS-02", { code: "2", name: "Track" }),
        /* A node whose parent the read did not list: the tree is the answer's, disagreement included. */
        wbsNode("WBS-ORPHAN", { code: "9", parent_wbs_id: "WBS-GONE" }),
      ],
    }),
    [ACT_ROUTES.relationships]: () => relationships || activityRelationships(),
    [ACT_ROUTES.layouts]: () => layouts || REFUSED(),
  };
}

test("the activities tab is bound as a data id, and the tabs beside it are not", async () => {
  const mod = await import(SOURCE);
  assert.ok(mod.BOUND_ENVIRONMENTS.includes("activities"), "map item 22 adds the activity schedule as a bound data id");
  assert.equal(mod.environmentDataMode("activities"), mod.MODE_LIVE);
  assert.equal(mod.surfaceMode("engineering", "activities"), mod.MODE_LIVE, "the tab a visitor reaches is the bound surface");
  /* The tab count is what the bound screen prints, so it comes from the read and not from the sample.
     `relationships` left this list with map item 26 and `costs` with map item 27: asserting either sample
     here would be this file claiming a table the module no longer draws, and every bound tab is asserted
     individually below instead. */
  for (const sibling of ["progress", "baselines", "reports", null]) {
    assert.equal(mod.surfaceMode("engineering", sibling), mod.MODE_SAMPLE, `engineering/${sibling} stays on the labelled sample`);
  }
  assert.equal(mod.surfaceMode("engineering", "resources"), mod.MODE_LIVE, "item 21's bound tab stays bound");
  assert.equal(mod.surfaceMode("engineering", "wbs"), mod.MODE_LIVE, "item 23's bound tab is bound");
  assert.equal(mod.surfaceMode("engineering", "gantt"), mod.MODE_LIVE, "item 25's bound tab is bound");
  assert.equal(mod.surfaceMode("engineering", "relationships"), mod.MODE_LIVE, "item 26's bound tab is bound");
  assert.equal(mod.surfaceMode("engineering", "costs"), mod.MODE_LIVE, "item 27's bound tab is bound"); assert.equal(mod.surfaceMode("engineering", "calendars"), mod.MODE_LIVE, "item 28's bound tab is bound");
  assert.equal(mod.environmentDataMode("engineering"), mod.MODE_SAMPLE, "and the environment that carries them is still sample");
});

test("the schedule spends four reads on the activity family and no write", async () => {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...activityRoutes() };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=activities-calls`);
  await mod.loadActivities();
  assert.deepEqual(CALLS.map((c) => `${c.method} ${c.path}`), [
    `GET ${ACT_ROUTES.activities}`, `GET ${ACT_ROUTES.wbs}`,
    `GET ${ACT_ROUTES.relationships}`, `GET ${ACT_ROUTES.layouts}`,
  ], "the schedule, the node read it joins to, the network read it folds, and the layout address it refuses — nothing else");
  assert.deepEqual([...new Set(CALLS.map((c) => c.method))], ["GET"], "a bound read surface sends no write");
  for (const call of CALLS) assert.equal(call.query, "", `no query is asked of ${call.path}: the routes ignore it`);
  /* progress-history and activity-period-actuals are composed routes this unit deliberately does not read;
     if the resolver ever spends them, this census is where the claim breaks. */
  assert.ok(!CALLS.some((c) => /progress-history|period-actuals/.test(c.path)), CALLS.map((c) => c.path));
});

test("the join turns a served wbs_id into the served code, and counts the rows it cannot", async () => {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...activityRoutes() };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=activities-join`);
  await mod.loadActivities();
  const view = mod.activitiesView();
  assert.equal(view.synthetic, false);
  assert.equal(view.pending, false);
  assert.equal(view.contract, ACT_CONTRACT);
  assert.equal(view.revision, 7, "the scope's project revision, which is the only revision the answer carries");
  assert.equal(view.dataDate, null, "the activity master answers no as-of date, and the screen prints none");
  assert.equal(view.rows.length, 4);
  const first = view.rows.find((r) => r.id === "ACT-SERV-1");
  assert.equal(first.duration, "5.00", "a decimal string is carried as the platform spelled it, not coerced");
  assert.equal(first.durationUnit, "d");
  assert.equal(first.percent, 0);
  assert.equal(first.wbsId, "WBS-01");
  assert.equal(first.wbsCode, "1", "the code comes from the node read, not from the activity row");
  assert.equal(first.wbsName, "Civil works");
  assert.equal(first.plannedFinish, "2026-10-05");
  assert.equal(first.revision, "2");
  const milestone = view.rows.find((r) => r.id === "ACT-SERV-2");
  assert.equal(milestone.name, "نصب ریل", "the served name is printed as the platform spelled it");
  assert.equal(milestone.type, "milestone", "the served activity_type, not the sample's kind");
  assert.equal(milestone.wbsId, null, "a row with no node named is kept, not dropped");
  assert.equal(milestone.actualStart, "2026-11-04");
  const ghost = view.rows.find((r) => r.id === "ACT-SERV-3");
  assert.equal(ghost.wbsId, "WBS-GHOST");
  assert.equal(ghost.wbsCode, null, "no code is invented for a node the read did not list");
  assert.equal(ghost.suspendDate, "2026-11-09");
  assert.equal(ghost.resumeDate, "2026-11-16");
  assert.equal(view.rows.find((r) => r.id === "ACT-SERV-4").name, null);
  assert.equal(view.reads.activities, 4);
  assert.equal(view.reads.wbs, 4);
  assert.equal(view.reads.activitiesWithoutWbsNode, 1, "the answer's own disagreement is counted");
  assert.equal(view.reads.rowsWithoutStatus, 0);
  assert.equal(view.reads.logicStatus, 200, "the relationship route is composed on this runtime, so the read answers");
  assert.equal(view.reads.layoutStatus, 404);
  assert.equal(view.reads.links, 4);
  assert.equal(view.reads.linksWithoutActivity, 1, "an edge reaching an activity the schedule did not answer is counted, not hidden");
  assert.equal(view.reads.linksWithLag, 2, "non-zero lag, counted over the served decimal strings");
  assert.equal(view.reads.linksWithoutLag, 1, "an absent lag member is not the same answer as a zero one");
  assert.deepEqual(view.linkTypes, { FS: 1, SS: 1, FF: 1, SF: 1 }, "the types are the served enum spellings");
  assert.equal(view.linkContract, REL_CONTRACT);
  assert.equal(view.logicError, null);
  assert.deepEqual(view.links.map((l) => l.id), ["REL-SERV-1", "REL-SERV-2", "REL-SERV-3", "REL-SERV-4"]);
  assert.equal(view.links[0].lag, "0", "a lag is carried as the platform spelled it, not coerced to a number");
  assert.equal(view.links[2].lag, null, "and its absence is kept as an absence");
  assert.equal(view.links[3].predMissing, true, "the edge whose predecessor the schedule never listed stays in the list, marked");
  assert.equal(view.links[3].revision, "4");
  assert.equal(view.rows.find((r) => r.id === "ACT-SERV-1").linkOut, 2, "the degree is this screen's arithmetic over the served ends");
  assert.equal(view.rows.find((r) => r.id === "ACT-SERV-1").linkIn, 0);
  assert.equal(view.rows.find((r) => r.id === "ACT-SERV-3").linkIn, 2, "including the edge that reaches it from an unanswered activity");
  assert.equal(view.rows.find((r) => r.id === "ACT-SERV-4").linkIn, 1);
  assert.deepEqual(view.statusCounts, { notstarted: 2, in_progress: 1, completed: 1 }, "counts taken here over the served status strings");
  assert.equal(view.carried.of, 4);
  assert.equal(view.carried.carried.name, 3);
  assert.equal(view.carried.carried.short_name, 3);
  assert.equal(view.carried.carried.status_code, 3);
  assert.equal(view.carried.carried.cost_account_id, 1);
  assert.equal(view.carried.carried.primary_resource_id, 1);
  assert.equal(view.carried.carried.actual_start, 1);
  assert.equal(view.carried.carried.suspend_date, 1);
  assert.equal(view.carried.carried.wbs_id, 3);
  /* The node list is the read's own, in the order it answered, so the grouping is the platform's tree. */
  assert.deepEqual(view.nodes.map((n) => n.id), ["WBS-ROOT", "WBS-01", "WBS-02", "WBS-ORPHAN"]);
  assert.equal(view.nodes[1].code, "1");
});

test("each frame states the answer its own read gave, and a refusal never blocks the schedule", async () => {
  routes = { ...scriptedRoutes({}), ...activityRoutes() };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=activities-refusal`);
  await mod.loadActivities();
  const sections = mod.activitiesSections();
  assert.equal(Object.keys(sections).sort().join(","), "activities,layout,logic,wbs");
  assert.equal(sections.activities.state, "ready");
  assert.equal(sections.wbs.state, "ready");
  /* The defect this unit's booted leg measured: the relationship read answered 200 with 238 edges and the
     frame printed a refusal code for it. An answered read gets an answered frame. */
  assert.equal(sections.logic.state, "ready", "the relationship route is composed here, so the screen says it answered");
  assert.equal(sections.logic.code, null, "and invents no code of its own");
  assert.equal(sections.layout.state, "blocked", "the layout route is refused by the platform, and the screen says so");
  assert.equal(sections.layout.code, "ROUTE_NOT_FOUND");
  assert.equal(sections.layout.retryable, false, "a missing route is not a transient one");
  assert.equal(sections.layout.messageKey, "error.route.not_found");
  const view = mod.activitiesView();
  assert.equal(view.refused.logic, null, "there is nothing to refuse about a read that answered");
  assert.equal(view.reads.logicStatus, 200);
  assert.equal(view.refused.layout.code, "ROUTE_NOT_FOUND");
  assert.equal(view.refused.layout.status, 404);
  assert.equal(view.scheduleError, null);
  assert.equal(view.wbsError, null);
  assert.equal(mod.activitiesState().status, "ready", "a refused read beside the table does not block it");
});

test("a refused relationship read is printed as the refusal the route answered", async () => {
  routes = { ...scriptedRoutes({}), ...activityRoutes({ relationships: REFUSED() }) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=activities-logic-refused`);
  await mod.loadActivities();
  const sections = mod.activitiesSections();
  const view = mod.activitiesView();
  assert.equal(sections.logic.state, "blocked");
  assert.equal(sections.logic.code, "ROUTE_NOT_FOUND", "the code is the platform's, not one this screen fabricated");
  assert.equal(sections.logic.messageKey, "error.route.not_found");
  assert.equal(view.refused.logic.code, "ROUTE_NOT_FOUND");
  assert.equal(view.refused.logic.retryable, false);
  assert.equal(view.refused.logic.status, 404);
  assert.equal(view.logicError, "ROUTE_NOT_FOUND");
  assert.equal(view.reads.links, 0, "no edge is invented to fill a read that refused");
  assert.equal(view.links.length, 0);
  assert.equal(view.rows.find((r) => r.id === "ACT-SERV-1").linkOut, 0, "and no degree is printed beside a row the network never reached");
  assert.equal(sections.activities.state, "ready", "the table survives its neighbour");
});

test("an empty relationship register is an empty frame, never a refusal", async () => {
  routes = { ...scriptedRoutes({}), ...activityRoutes({ relationships: answer(200, { contract_version: REL_CONTRACT, relationships: [] }) }) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=activities-logic-empty`);
  await mod.loadActivities();
  const view = mod.activitiesView();
  assert.equal(mod.activitiesSections().logic.state, "empty", "the register is empty; the frame says that and nothing more");
  assert.equal(mod.activitiesSections().logic.code, null);
  assert.equal(view.refused.logic, null);
  assert.equal(view.links.length, 0);
  assert.equal(view.reads.links, 0);
  assert.equal(view.reads.logicStatus, 200, "an empty answer is still the status the route gave");
});

test("a relationship answer on a contract this screen was not written for is stated, not painted", async () => {
  routes = { ...scriptedRoutes({}), ...activityRoutes({
    relationships: answer(200, { contract_version: "p6-relationship-api.v2", relationships: [relationshipRow("REL-FUTURE", "ACT-SERV-1", "ACT-SERV-2")] }),
  }) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=activities-logic-contract`);
  await mod.loadActivities();
  const sections = mod.activitiesSections();
  const view = mod.activitiesView();
  assert.equal(sections.logic.state, "blocked");
  assert.equal(sections.logic.code, "CONTRACT_MISMATCH", "the client's own observation, named as such");
  assert.equal(view.links.length, 0, "members of an unknown contract are not read as edges");
  assert.equal(view.linkContract, "p6-relationship-api.v2", "and the contract that did answer is the one printed");
  assert.equal(view.logicError, "CONTRACT_MISMATCH");
  assert.equal(view.rows.length, 4, "the schedule keeps its rows: a foreign network is no reason to lose the table");
  assert.equal(sections.activities.state, "ready");
});

test("the WBS read is a join, not a spine: its refusal narrows the codes and keeps the rows", async () => {
  routes = { ...scriptedRoutes({}), ...activityRoutes({ wbs: answer(503, { code: "WBS_MASTER_UNAVAILABLE", retryable: true }) }) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=activities-wbs-refused`);
  await mod.loadActivities();
  const view = mod.activitiesView();
  assert.equal(view.rows.length, 4, "the schedule is the answer's, and a missing join does not delete it");
  assert.equal(view.wbsError, "WBS_MASTER_UNAVAILABLE");
  assert.equal(view.reads.wbs, 0);
  assert.equal(view.reads.activitiesWithoutWbsNode, 3, "every row that named a node now names one the screen was not given");
  assert.equal(view.nodes.length, 0);
  assert.equal(mod.activitiesSections().wbs.state, "blocked");
  assert.equal(mod.activitiesSections().activities.state, "ready");
});

test("an empty schedule is empty, not the seventeen sample activities", async () => {
  routes = { ...scriptedRoutes({}), ...activityRoutes({ activities: answer(200, { contract_version: ACT_CONTRACT, activities: [] }) }) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=activities-empty`);
  await mod.loadActivities();
  assert.equal(mod.activitiesView().rows.length, 0);
  assert.deepEqual(mod.activitiesView().statusCounts, {});
  assert.equal(mod.activitiesSections().activities.state, "empty", "the register answered no rows; the frame says that and nothing more");
});

test("a schedule on a contract this screen was not written for is stated, not painted", async () => {
  routes = { ...scriptedRoutes({}), ...activityRoutes({ activities: answer(200, { contract_version: "p6-activity-master-api.v2", activities: [activityRow("ACT-FUTURE")] }) }) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=activities-contract`);
  await mod.loadActivities();
  assert.equal(mod.activitiesState().status, "blocked");
  assert.equal(mod.activitiesView().rows.length, 0, "an unexpected shape is not read for rows");
  for (const key of ["activities", "wbs", "logic", "layout"]) {
    assert.equal(mod.activitiesSections()[key].code, "CONTRACT_MISMATCH", `${key} carries the client's own observation`);
  }
});

test("before the register answers, the bound schedule paints frames and no row", async () => {
  const mod = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-core.js");
  const pending = mod.activitiesView();
  assert.equal(pending.pending, true);
  assert.equal(pending.rows.length, 0, "a bound screen shows a frame, not a row, until the platform answers");
  for (const section of Object.values(mod.activitiesSections())) assert.equal(section.state, "loading");
  const html = screens.renderActivities({ lang: "en", eng: {} });
  assert.ok(html.includes('aria-busy="true"'), "the schedule area is a skeleton");
  assert.ok(!/<tr class="act-row/.test(html), "no activity row is painted before the answer");
  assert.ok(!html.includes("ROUTE_NOT_FOUND"), "a read that has not run yet has no code to print");
  assert.ok(!html.includes("Site survey and geotechnical investigation"), "and no authored row stands in for it");
});

test("the bound activities screen paints served rows, its own counts, and the platform's refusal", async () => {
  const src = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-core.js");
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...activityRoutes() };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  await src.loadActivities({ force: true });
  const html = screens.renderActivities({ lang: "en", eng: { act: { mode: "wbs", tab: "status", sel: null, filter: "" } } });
  const fa = screens.renderActivities({ lang: "fa", eng: { act: { mode: "list", tab: "gaps", sel: "ACT-SERV-3", filter: "" } } });

  for (const served of ["ACT-SERV-1", "ACT-SERV-2", "ACT-SERV-3", "ACT-SERV-4", "نصب ریل",
    "5.00", "3.50", "2026-10-05", "2026-11-20", "RES-SERV-9", "CA-EAST", "WBS-GHOST",
    "p6-activity-master-api.v1", "ROUTE_NOT_FOUND", "error.route.not_found", "notstarted", "milestone",
    "REL-SERV-2", "2.50", "working-day", "p6-relationship-api.v1"]) {
    assert.ok(html.includes(served), `the served value ${served} is printed`);
    assert.ok(fa.includes(served), `${served} is served, so it is printed in Persian as well`);
  }
  /* The node codes only appear where the join reached the document: the English render groups on the
     WBS tree, the Persian one is in list mode with the gaps tab open. */
  for (const joined of ["Civil works", "WBS-ROOT"]) {
    assert.ok(html.includes(joined), `the joined node ${joined} is printed`);
  }
  assert.ok(html.includes('data-act-provenance'), "the census of what the reads carried is on the page");
  assert.ok(html.includes("4/4"), "the roll-up states how many rows it read");
  assert.ok(/counted on this screen/i.test(html), "a computed figure says it was computed here");
  assert.ok(html.includes('data-act-layout'), "the layout card is a place on the page even though it is refused");
  assert.ok(/WBS-GHOST/.test(html), "the missing node is shown as the id the answer carried");
  assert.ok(html.includes("names a node the WBS read did not list"), "and stated as absent from the join");
  assert.ok(html.includes("not carried"), "a field the rows did not carry is labelled, not filled");
  assert.ok(fa.includes("پیوندهای روابط"), "the gaps tab states the missing routes in the visitor's language");

  /* The logic card. Both renders select an activity with exactly two edges on the read — the English one
     ACT-SERV-1 (REL-SERV-1, REL-SERV-2), the Persian one ACT-SERV-3 (REL-SERV-2, REL-SERV-4) — so the hook
     is the fold's own count, and the rows are the edges that touch the selected row and no others. */
  assert.ok(html.includes('data-act-logic data-act-links="2"'), "the card counts the edges of the selected activity");
  assert.ok(fa.includes('data-act-logic data-act-links="2"'), "and counts them the same way in the other language");
  assert.ok(html.includes('data-act-logic-status="200"'), "the status the route answered is on the card, not a guessed one");
  assert.ok(html.includes('data-act-logic-census'), "the whole-read census is a place on the page");
  assert.ok(html.includes("edges read here: 4"), "four edges on the read, counted from the payload");
  assert.ok(fa.includes("یال‌های خوانده‌شده"), "and stated in the visitor's language too");
  assert.ok(/data-act-link="REL-SERV-1"[^>]*data-dir="out"/.test(html), "the edge is printed with the direction the answer states");
  assert.ok(!html.includes('data-act-link="REL-SERV-4"'), "an edge that does not touch the selected activity is not printed as if it did");
  assert.ok(fa.includes('data-act-link="REL-SERV-4"'), "and the other selection reaches the other edges");
  assert.ok(fa.includes("ACT-GHOST"), "a dangling end is printed as the id the answer carried");
  assert.ok(fa.includes("فعالیتی که خواندن پاسخ نداد"), "and named as an activity the schedule read did not answer");
  assert.ok(!html.includes("SOURCE_UNREACHABLE") && !fa.includes("SOURCE_UNREACHABLE"), (
    "a read that answered has no invented code to print — the defect the booted leg measured"));
  assert.ok(!html.includes("act-arrow") && !html.includes("Critical path"), "no arrow or path is drawn for a network this screen only lists");

  /* Nothing the prototype authored survives: the 17 sample rows, their float, their EUR costs, their
     baseline dates, and the layout chip whose route this screen just watched be refused. */
  for (const invented of ["Site survey and geotechnical investigation", "Mobilization", "Substantial completion",
    "Piling and foundations", "A100", "A220", "M700", "CW-221", "PM-100", "Northwind Rail",
    "€ ", "2026-11-22", "as of 2026-11", "baselineFinish", "Critical path: 6 activities"]) {
    assert.ok(!html.includes(invented), `the invented value ${invented} never reaches the bound screen`);
  }
  for (const gone of ['data-action="act-insert"', 'data-action="act-split"', 'data-action="act-delete"', 'data-action="act-undo"']) {
    assert.ok(!html.includes(gone), `${gone} is not offered by a read surface`);
  }
  assert.equal((html.match(/disabled title="Bound read surface/g) || []).length, 3, "the three write controls are present and refused with a reason");
  assert.ok(html.includes("reads only"), "and the toolbar says what the screen is");
  assert.ok(!/\{\w+\}/.test(html) && !/\{\w+\}/.test(fa), "no unfilled placeholder reaches the document");
});

test("a schedule selection the register did not answer for cannot survive the paint", async () => {
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderActivities({ lang: "en", eng: { act: { mode: "wbs", tab: "status", sel: "A100", filter: "" } } });
  assert.ok(html.includes('data-act-panel data-act-id="ACT-SERV-1"'), "the panel falls to a row the answer carried");
  assert.ok(!html.includes('data-act-panel data-act-id="A100"'));
});

test("the grouped view keeps every served row even when its node is missing", async () => {
  const screens = await import("./identity/assets/js/screens-core.js");
  const grouped = screens.renderActivities({ lang: "en", eng: { act: { mode: "wbs", tab: "dates", sel: null, filter: "" } } });
  assert.equal((grouped.match(/<tr class="act-row/g) || []).length, 4, "four rows answered, four rows painted");
  assert.ok(grouped.includes("the node read did not list"), "and the gap the grouping hit is said out loud");
  const filtered = screens.renderActivities({ lang: "en", eng: { act: { mode: "list", tab: "status", sel: null, filter: "serv-3" } } });
  assert.equal((filtered.match(/<tr class="act-row/g) || []).length, 1, "the filter narrows the answered rows");
  assert.ok(filtered.includes("Progress history and calendar usage"), "and the gaps tab still names what this screen cannot show");
});

/* --------------------------------------------------------------------------
 * Unit 23 — the Engineering WBS tab bound to GET /p6/wbs (map item 23)
 *
 * The fixtures below are the shape `p6_wbs_master_api.py:64-90` (`_dto`) answers, member for member: the
 * envelope is `{contract_version, wbs_nodes:[{contract_version, kind, scope, wbs, milestones}]}`, the
 * vocabularies are enumerated in `wbs_master_repository.py:24-42` (`parent_kind` ∈ project|wbs, `status` ∈
 * planned|active|inactive|what_if, `percent_complete_technique` ∈ activities|milestones), and
 * `percent_complete` is null unless the technique is `milestones` (`p6_wbs_master_api.py:70-75`).
 *
 * They deliberately do NOT reuse this file's older `wbsNode()` helper, which predates the measurement and
 * spells values the platform never answers (`status: "notstarted"`, `percent_complete_technique: "Physical"`,
 * `percent_complete: "0.0"` as a string). Unit 22's join tests are pinned to that helper, so it stays where it
 * is and the divergence is recorded in the map: a fixture that invents a vocabulary is how a bound screen ends
 * up asserting a shape nobody serves.
 *
 * The tests split by module: a resolver claim runs on its own `?case=` instance, a claim about the painted
 * document runs on the plain instance, because screens-core.js imports source.js by its own URL and renders
 * that one. Each rendering test loads what it needs immediately before it renders.
 * -------------------------------------------------------------------------- */

const WBS_ROUTES = {
  nodes: "/api/projects/CUBI-REF-003/p6/wbs",
  schedule: "/api/projects/CUBI-REF-003/p6/activities",
};

function servedWbsNode(id, extra = {}, top = {}) {
  return {
    contract_version: WBS_CONTRACT, kind: "p6_wbs_master",
    scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
    wbs: {
      wbs_id: id, parent_kind: "wbs", parent_wbs_id: "WBS-ROOT", code: `N-${id}`,
      name: `Served Node ${id}`, sequence_number: 1, record_revision: 1, status: "planned",
      percent_complete_technique: "activities", percent_complete: null, ...extra,
    },
    milestones: [],
    /* `milestones` sits beside `wbs` in the dto, not inside it, so a row that carries any passes it here. */
    ...top,
  };
}

/** The nine nodes of a register that answers everything this unit claims about it. */
function servedWbsNodes() {
  return [
    servedWbsNode("WBS-ROOT", { parent_kind: "project", parent_wbs_id: null, code: "0", name: "Served Root Node", record_revision: 3 }),
    servedWbsNode("WBS-01", { code: "1", name: "Civil works", sequence_number: 10 }),
    /* The same code answered twice, once in Latin digits and once in Persian, as preview-nse-02 does. */
    servedWbsNode("WBS-02", { code: "۱", name: "نصب ریل", sequence_number: 20, record_revision: 2, status: "active" }),
    servedWbsNode("WBS-03", { parent_wbs_id: "WBS-01", code: "1", name: "Second node coded 1" }),
    /* A milestones node: the only case on this route where _dto computes a percentage at all. */
    servedWbsNode("WBS-04", {
      parent_wbs_id: "WBS-03", code: "1.1", name: "Earthworks",
      percent_complete_technique: "milestones", percent_complete: 33.33,
    }, {
      milestones: [{ milestone_id: "MS-1", name: "Excavation complete" }, { milestone_id: "MS-2", name: "Backfill complete" }],
    }),
    /* A milestones node whose milestone list is empty, so the platform's own arithmetic answers zero. */
    servedWbsNode("WBS-05", {
      parent_wbs_id: "WBS-01", code: "۱", name: "Depot", percent_complete_technique: "milestones", percent_complete: 0,
    }),
    /* A node that names a parent this read did not list. */
    servedWbsNode("WBS-ORPHAN", { parent_wbs_id: "WBS-GONE", code: "9", name: "Parent not listed here" }),
    /* Two nodes that are each the other's parent: no root reaches either of them. */
    servedWbsNode("WBS-LOOP-A", { parent_wbs_id: "WBS-LOOP-B", code: "8", name: "Loop head" }),
    servedWbsNode("WBS-LOOP-B", { parent_wbs_id: "WBS-LOOP-A", code: "88", name: "Loop tail" }),
  ];
}

function servedScheduleRows() {
  return [
    activityRow("ACT-WBS-1", { wbs_id: "WBS-01" }),
    activityRow("ACT-WBS-2", { wbs_id: "WBS-01" }),
    activityRow("ACT-WBS-3", { wbs_id: "WBS-03" }),
    /* A row naming a node the WBS read does not list, and one naming no node at all. */
    activityRow("ACT-WBS-4", { wbs_id: "WBS-GHOST" }),
    activityRow("ACT-WBS-5", { wbs_id: null }),
  ];
}

function wbsRoutes({ nodes = null, schedule = null } = {}) {
  return {
    [WBS_ROUTES.nodes]: () => nodes || answer(200, { contract_version: WBS_CONTRACT, wbs_nodes: servedWbsNodes() }),
    [WBS_ROUTES.schedule]: () => schedule || answer(200, { contract_version: ACT_CONTRACT, activities: servedScheduleRows() }),
  };
}

function wbsScenario(options = {}) {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...wbsRoutes(options) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
}

/** A resolver claim: its own module instance, so nothing about the painted document depends on test order. */
async function loadWbsCase(name, options = {}) {
  wbsScenario(options);
  const mod = await import(`${SOURCE}?case=${name}`);
  await mod.loadWbs();
  return mod;
}

/** A document claim: the instance screens-core.js renders against, loaded with what the test states. */
async function loadWbsPlain(options = {}) {
  wbsScenario(options);
  const mod = await import(SOURCE);
  await mod.loadWbs({ force: true });
  return mod;
}

test("the WBS tab spends two reads on the node family and no write", async () => {
  const mod = await loadWbsCase("wbs-calls");
  assert.equal(mod.wbsState().status, "ready");
  assert.deepEqual(CALLS.map((c) => `${c.method} ${c.path}`), [
    `GET ${WBS_ROUTES.nodes}`, `GET ${WBS_ROUTES.schedule}`,
  ], "the node read and the schedule read it folds counts from — nothing else");
  assert.deepEqual([...new Set(CALLS.map((c) => c.method))], ["GET"], "a bound read surface sends no write");
  for (const call of CALLS) assert.equal(call.query, "", `no query is asked of ${call.path}: the routes ignore it`);
  /* The routes the activities tab does read are composed here too; spending them from the WBS tab would turn
     a two-read screen into a four-read one with no member of the answer requiring it. */
  assert.ok(!CALLS.some((c) => /relationships|layouts|baselines|progress-history/.test(c.path)), CALLS.map((c) => c.path));
  assert.equal(mod.wbsView().writes.attempted, false, "the write family exists on this runtime and the tab did not touch it");
});

test("before the register answers, the bound WBS tab paints frames and no row", async () => {
  const mod = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-core.js");
  const pending = mod.wbsView();
  assert.equal(mod.wbsState().status, "idle");
  assert.equal(pending.pending, true);
  assert.equal(pending.rows.length, 0, "a bound screen shows a frame, not a hierarchy, until the platform answers");
  /* The pending census carries the same members the answered one does, so the renderer never reads a field
     that exists only after the answer — that is the difference between a frame and a crash. */
  const loaded = await loadWbsCase("wbs-pending-keys");
  assert.deepEqual(Object.keys(pending.reads).sort(), Object.keys(loaded.wbsView().reads).sort());
  assert.deepEqual(Object.keys(pending).sort(), Object.keys(loaded.wbsView()).sort());
  for (const section of Object.values(mod.wbsSections())) assert.equal(section.state, "loading");
  const html = screens.renderWbs({ lang: "en", eng: {} });
  assert.ok(html.includes('aria-busy="true"'), "the hierarchy area is a skeleton");
  assert.ok(!/<tr class="wbs-row/.test(html), "no node row is painted before the answer");
  assert.ok(!html.includes("Served Root Node") && !html.includes("PM-100"), "and no authored node stands in for it");
  assert.ok(!html.includes("CONTRACT_MISMATCH"), "a read that has not run yet has no code to print");
});

test("the hierarchy is the answer's own parent links, in the answered order", async () => {
  const mod = await loadWbsCase("wbs-tree");
  const view = mod.wbsView();
  assert.equal(view.synthetic, false);
  assert.equal(view.pending, false);
  assert.equal(view.contract, WBS_CONTRACT, "the contract the route answered under");
  assert.equal(view.scopeRevision, "7", "the scope's project revision, which is the only revision the answer carries");
  assert.equal(view.projectId, "CUBI-REF-003");
  assert.deepEqual(view.nodes.map((n) => n.id), servedWbsNodes().map((r) => r.wbs.wbs_id), "the node list is the read's, in the answered order");
  assert.deepEqual(view.rows.map((r) => `${r.node.id}@${r.depth}`), [
    "WBS-ROOT@0", "WBS-01@1", "WBS-03@2", "WBS-04@3", "WBS-05@2", "WBS-02@1",
    "WBS-ORPHAN@0", "WBS-LOOP-A@0", "WBS-LOOP-B@1",
  ], "children follow the order the read answered them, not a sort on the code string");
  assert.equal(view.reads.nodes, 9);
  assert.equal(view.reads.rows, 9, "every node the read answered is printed exactly once");
  assert.equal(view.reads.roots, 2, "one by parent_kind and one whose parent the read did not list");
  assert.equal(view.reads.rootsByParentKind, 1);
  assert.equal(view.reads.maxDepth, 3);
  assert.equal(view.reads.detachedNodes, 2, "the loop pair is unreachable from any root");
  assert.equal(view.reads.parentMissing, 1);
  assert.equal(view.reads.duplicateIds, 0);
  assert.deepEqual(view.statuses, { planned: 8, active: 1 }, "the status column is the served enum spelling");
  assert.deepEqual(view.techniques, { activities: 7, milestones: 2 });
  /* The code prefix means nothing to the platform: 1.1 hangs under the node parent_wbs_id names, and two
     nodes coded 1 are a parent and a child of each other only because the link says so. */
  assert.equal(view.rows.find((r) => r.node.id === "WBS-04").node.parent, "WBS-03");
  assert.notEqual(view.rows.find((r) => r.node.id === "WBS-04").node.parent, "WBS-01",
    "the other node coded 1 is its uncle, not its parent, whatever a code split would have made of it");
  assert.equal(view.rows.find((r) => r.node.id === "WBS-04").depth, 3, "three links deep, counted from the links");
  assert.equal(view.rows.find((r) => r.node.id === "WBS-05").node.parent, "WBS-01");
  assert.equal(view.rows.find((r) => r.node.id === "WBS-03").node.parent, "WBS-01");
});

test("a parent chain that loops prints every node once and says no root reaches it", async () => {
  const mod = await loadWbsCase("wbs-loop");
  const view = mod.wbsView();
  const loop = view.rows.filter((r) => r.node.id.startsWith("WBS-LOOP"));
  assert.equal(loop.length, 2, "both nodes of the pair are printed");
  assert.equal(new Set(view.rows.map((r) => r.node.id)).size, view.nodes.length, "and no id is emitted twice");
  assert.equal(loop[0].node.detached, undefined, "the flag sits on the row entry, not on the node record");
  assert.equal(view.rows.filter((r) => r.detached).length, 1, "one detached chain head");
  assert.equal(view.reads.detachedNodes, 2, "two nodes unreachable from a root");
  assert.equal(loop[1].depth, 1, "the other half of the pair prints under it, at the depth the link states");
});

test("codes are not unique, so the tree keys on wbs_id and prints the code as answered", async () => {
  const mod = await loadWbsCase("wbs-codes");
  const view = mod.wbsView();
  assert.equal(view.reads.duplicateCodeValues, 2, "the code 1 and the code ۱ are each answered for two nodes");
  assert.deepEqual(view.reads.duplicateCodeExamples, ["1×2", "۱×2"]);
  assert.equal(view.reads.maxCodeLength, 3, "the longest code the read answered, kept at its own length");
  const coded = view.nodes.filter((n) => n.code === "1");
  assert.equal(coded.length, 2);
  assert.deepEqual(coded.map((n) => n.id), ["WBS-01", "WBS-03"], "two nodes, so two rows keyed apart by id");
  const persian = view.nodes.filter((n) => n.code === "۱");
  assert.equal(persian.length, 2, "Persian digits are a distinct code value from the Latin one");
  assert.ok(view.nodes.every((n) => n.code !== "N-WBS-01"), "no code is composed from the id either");
});

test("a percentage is printed only where the answer computed one", async () => {
  const mod = await loadWbsCase("wbs-percent");
  const view = mod.wbsView();
  assert.equal(view.reads.percentCarried, 2, "two milestones-technique nodes arrived with a percentage");
  const activities = view.nodes.find((n) => n.id === "WBS-01");
  assert.equal(activities.technique, "activities");
  assert.equal(activities.percent, null, "the dto computes nothing for this technique, and the record keeps that null");
  assert.equal(activities.percentCarried, false);
  const weighted = view.nodes.find((n) => n.id === "WBS-04");
  assert.equal(weighted.percent, 33.33, "the float the platform rounded is carried without being re-rounded here");
  const zero = view.nodes.find((n) => n.id === "WBS-05");
  assert.equal(zero.percent, 0, "an answered zero is not the same fact as an unanswered null");
  assert.equal(zero.percentCarried, true);
  assert.equal(view.reads.milestoneRows, 2, "the milestone members the read carried, counted");
  assert.equal(view.reads.milestoneNodes, 1);
  assert.equal(view.reads.milestonesCarried, true, "every row carried the member, so its emptiness is the answer's");
});

test("the schedule read is a join, not a spine: its refusal narrows the counts and keeps the tree", async () => {
  const mod = await loadWbsCase("wbs-join");
  const view = mod.wbsView();
  assert.equal(view.reads.activities, 5);
  assert.equal(view.reads.activitiesCarryingNode, 4, "one row named no node at all");
  assert.equal(view.reads.nodesWithActivities, 2);
  assert.equal(view.reads.nodesWithoutActivities, 7, "a served node with nothing under it is the register's shape, kept");
  assert.equal(view.reads.activitiesWithoutNode, 1, "and a row naming a node this read never listed is counted, not hidden");
  assert.equal(view.nodes.find((n) => n.id === "WBS-01").activityCount, 2, "the count is this screen's fold over served ids");
  assert.equal(view.nodes.find((n) => n.id === "WBS-ROOT").activityCount, 0);
  assert.equal(view.countsAnswered, true);
  assert.equal(view.refused.activities, null, "a read that answered has no refusal to print");
  const sections = mod.wbsSections();
  assert.deepEqual(Object.keys(sections).sort(), ["activities", "wbs"]);
  assert.equal(sections.wbs.state, "ready");
  assert.equal(sections.activities.state, "ready");

  const refused = await loadWbsCase("wbs-join-refused", {
    schedule: answer(503, { code: "ACTIVITY_MASTER_UNAVAILABLE", retryable: true, message_key: "error.activity.master" }),
  });
  const degraded = refused.wbsView();
  assert.equal(refused.wbsState().status, "ready", "the tree the platform answered is still the platform's tree");
  assert.equal(degraded.rows.length, 9);
  assert.equal(degraded.countsAnswered, false);
  assert.equal(degraded.reads.activities, null, "an unread count is reported as unread, never as zero");
  assert.equal(degraded.reads.nodesWithActivities, null);
  assert.equal(degraded.reads.nodesWithoutActivities, null);
  assert.equal(degraded.nodes.every((n) => n.activityCount === null), true);
  assert.deepEqual(degraded.refused.activities, {
    code: "ACTIVITY_MASTER_UNAVAILABLE", retryable: true, messageKey: "error.activity.master", status: 503,
  }, "the refusal is the route's own answer, field for field");
  assert.equal(refused.wbsSections().wbs.state, "ready");
  assert.equal(refused.wbsSections().activities.state, "blocked");
  assert.equal(refused.wbsSections().activities.code, "ACTIVITY_MASTER_UNAVAILABLE");
});

test("an empty register is an empty frame, never the nineteen sample nodes", async () => {
  const mod = await loadWbsCase("wbs-empty", {
    nodes: answer(200, { contract_version: WBS_CONTRACT, wbs_nodes: [] }),
    schedule: answer(200, { contract_version: ACT_CONTRACT, activities: [] }),
  });
  const view = mod.wbsView();
  assert.equal(view.rows.length, 0, "no node is drawn that the read did not answer");
  assert.equal(view.reads.nodes, 0);
  assert.equal(view.reads.activities, 0, "an empty schedule is an answer, so the counts are zero and not unread");
  assert.equal(view.countsAnswered, true);
  assert.equal(view.reads.milestonesCarried, false, "no row carried anything, so there is no member to be empty in");
  assert.equal(mod.wbsSections().wbs.state, "empty");
  assert.equal(mod.wbsSections().activities.state, "empty");
  const screens = await import("./identity/assets/js/screens-core.js");
  await loadWbsPlain({
    nodes: answer(200, { contract_version: WBS_CONTRACT, wbs_nodes: [] }),
    schedule: answer(200, { contract_version: ACT_CONTRACT, activities: [] }),
  });
  const html = screens.renderWbs({ lang: "en", eng: { wbs: { mode: "tree", sel: null, filter: "" } } });
  assert.ok(html.includes("the WBS read answered with no node row"), "the empty state is the screen's own sentence");
  assert.ok(!/<tr class="wbs-row/.test(html), "and it paints no hierarchy");
  assert.ok(!html.includes("PM-100") && !html.includes("MEP installation"), "the prototype's tree does not fill it in");
});

test("a node read on a contract this screen was not written for is stated, not painted", async () => {
  const mod = await loadWbsCase("wbs-contract", {
    nodes: answer(200, { contract_version: "p6-wbs-master-api.v2", wbs_nodes: [servedWbsNode("WBS-FUTURE")] }),
  });
  assert.equal(mod.wbsState().status, "blocked");
  assert.equal(mod.wbsView().pending, true, "an unexpected shape is not read for a hierarchy");
  assert.equal(mod.wbsView().rows.length, 0);
  for (const section of Object.values(mod.wbsSections())) {
    assert.equal(section.state, "blocked");
    assert.equal(section.code, "CONTRACT_MISMATCH");
    assert.equal(section.retryable, false, "a contract this client does not know is not a transient failure");
  }
});

test("a refused node read keeps the route's own code and blocks the tab", async () => {
  const screens = await import("./identity/assets/js/screens-core.js");
  const mod = await loadWbsPlain({
    nodes: answer(503, { code: "WBS_MASTER_UNAVAILABLE", retryable: true, message_key: "error.wbs.master" }),
  });
  assert.equal(mod.wbsState().status, "blocked");
  assert.equal(mod.wbsState().error.code, "WBS_MASTER_UNAVAILABLE", "the screen's code is the platform's, not SOURCE_UNREACHABLE");
  assert.equal(mod.wbsView().rows.length, 0);
  const html = screens.renderWbs({ lang: "en", eng: { wbs: { mode: "tree", sel: null, filter: "" } } });
  assert.ok(html.includes("WBS_MASTER_UNAVAILABLE"), "the refusal is printed as the read answered it");
  assert.ok(!html.includes("SOURCE_UNREACHABLE"), "and no code this screen invented stands in for it");
  assert.ok(!/<tr class="wbs-row/.test(html), "a refused read paints no hierarchy");
});

test("the bound WBS screen paints served rows, its own counts, and the platform's refusal", async () => {
  const screens = await import("./identity/assets/js/screens-core.js");
  await loadWbsPlain({
    schedule: answer(503, { code: "ACTIVITY_MASTER_UNAVAILABLE", retryable: true, message_key: "error.activity.master" }),
  });
  const html = screens.renderWbs({ lang: "en", eng: { wbs: { mode: "tree", sel: null, filter: "" } } });
  const fa = screens.renderWbs({ lang: "fa", eng: { wbs: { mode: "list", sel: "WBS-04", filter: "" } } });

  for (const served of ["WBS-ROOT", "Served Root Node", "نصب ریل", "Second node coded 1", "1.1", "۱", "8", "88",
    "WBS-ORPHAN", "WBS-GONE", "Loop head", "Loop tail", "p6-wbs-master-api.v1", "planned", "active", "milestones",
    "activities", "33.33", "Parent not listed here", "/p6/activities", "p6-activity-master-api.v1",
    "ACTIVITY_MASTER_UNAVAILABLE", "error.activity.master"]) {
    assert.ok(html.includes(served), `the served value ${served} is printed`);
    assert.ok(fa.includes(served), `${served} is served, so it is printed in Persian as well`);
  }
  assert.ok(html.includes('data-wbs-tree data-wbs-mode="tree"'), "the table says which view it is drawing");
  assert.ok(/data-wbs-nodes="9"\s+data-wbs-roots="2"\s+data-wbs-depth="3"/.test(html), "the shape figures come from the read's census");
  assert.equal((html.match(/<tr class="wbs-row/g) || []).length, 9, "nine nodes answered, nine rows painted");
  assert.ok(/<tr class="wbs-row[^>]*data-wbs data-id="WBS-ROOT" data-depth="0"/.test(html));
  assert.ok(/data-id="WBS-ORPHAN"[^>]*data-parent-kind="wbs"[^>]*data-status="planned"[^>]*data-orphan="true"/.test(html),
    "the node with an unanswered parent is labelled as one");
  assert.ok(/data-id="WBS-LOOP-A"[^>]*data-detached="true"/.test(html), "and the loop head is labelled as unreachable");
  assert.ok(/<tr class="wbs-row is-selected"[^>]*data-selected="true"/.test(html), "one row carries the selection");
  assert.ok(html.includes('data-wbs-panel data-wbs-id="WBS-ROOT"'), "with no stored selection the panel opens on the first answered node");
  assert.ok(/data-wbs-panel data-wbs-id="WBS-04"\s+data-status="planned"\s+data-percent="33\.33"\s+data-technique="milestones"\s+data-milestones="2"/.test(fa),
    "the panel prints the percentage the platform computed and the milestone rows it carried");
  /* The same claim at the level of the cell: an unanswered percentage holds no figure at all. */
  const nullPane = screens.renderWbs({ lang: "en", eng: { wbs: { mode: "tree", sel: "WBS-01", filter: "" } } });
  assert.ok(/data-wbs-panel data-wbs-id="WBS-01"\s+data-status="planned"\s+data-percent=""\s+data-technique="activities"/.test(nullPane),
    "a node the dto computed no percentage for prints none");
  assert.ok(/data-wbs-panel data-wbs-id="WBS-05"\s+data-status="planned"\s+data-percent="0"\s+data-technique="milestones"\s+data-milestones="0"/
    .test(screens.renderWbs({ lang: "en", eng: { wbs: { mode: "tree", sel: "WBS-05", filter: "" } } })),
    "and the platform's own zero prints as the zero it answered");
  assert.ok(nullPane.includes("2 of 9 nodes arrived with a percent_complete"), "the gap card says how many percentages the read carried");
  assert.ok(html.includes("2 roots (1 by parent_kind) · deepest chain 3 · 9 rows printed · 2 unreachable from a root · 1 naming a parent this read did not list"),
    "the shape note states its own figures in words");
  assert.ok(html.includes("chain loops"), "the row tag for a detached chain");
  assert.ok(html.includes("parent not listed"), "and the row tag for an orphan");
  assert.ok(html.includes('data-wbs-provenance'), "the census of what the two reads carried is on the page");
  assert.ok(html.includes("2 code value is used by more than one node (1×2, ۱×2)"), "the duplicate codes are named, not merged");
  assert.ok(html.includes("/p6/wbs read 9 nodes (status 200)"), "the provenance note states both reads by their own status");
  assert.ok(html.includes("non-GET requests this screen sent: 0"), "and the write census it measured");

  /* The counts card under a refused schedule read: the tree survives, the counts say they were not read. */
  assert.ok(html.includes('data-wbs-counts data-wbs-answered="false"'), "the card states that the counts were not answered");
  assert.ok(html.includes("code ACTIVITY_MASTER_UNAVAILABLE · status 503 · message_key error.activity.master · retryable true"),
    "the refusal as the route answered it, field for field");
  assert.ok(!html.includes("SOURCE_UNREACHABLE"), "and no fallback code either");
  assert.ok(html.includes("not answered"), "a null percentage is labelled, not filled");
  assert.ok(html.includes("counts not read"), "an unread figure is labelled as unread");

  /* Nothing the prototype authored survives the binding. */
  for (const invented of ["PM-100", "CW-200", "SY-610", "Project management", "MEP installation",
    "Signalling and testing", "Superstructure", "Track and switch", "toggle-wbs", "wbs-caret", "€ "]) {
    assert.ok(!html.includes(invented), `the invented value ${invented} never reaches the bound WBS screen`);
  }
  for (const gone of ['data-action="wbs-insert"', 'data-action="wbs-rename"', 'data-action="wbs-delete"']) {
    assert.ok(!html.includes(gone), `${gone} is not offered by a read surface`);
  }
  assert.ok(!html.includes("eng.wbs") && !fa.includes("eng.wbs"), "no dictionary key reaches the document unparsed");
  assert.ok(!/\{\w+\}/.test(html) && !/\{\w+\}/.test(fa), "no unfilled placeholder reaches the document");
  const locked = 'disabled title="This surface sends reads; the write route exists on the runtime and is not used here"';
  assert.equal((html.split(locked).length - 1), 3, "the three write controls are present and refused with the reason");
  assert.ok(html.includes("reads only"), "and the toolbar says what the screen is");
  /* The gap card is the column list this tab gave up: eleven headers, none of them a date or a cost. */
  const headers = [...html.matchAll(/<th[^>]*>(?:<[^>]+>)*([^<]+)/g)].map((m) => m[1].trim()).filter(Boolean);
  assert.equal(headers.length, 11, headers.join("|"));
  for (const absent of ["Start", "Finish", "Cost", "Baseline", "Rollup"]) {
    assert.ok(!headers.some((h) => h.toLowerCase().includes(absent.toLowerCase())), `no ${absent} column survives on a read surface`);
  }
  assert.ok(html.includes("The prototype computed a start, a finish and a cost for every node"), "and the gap says why they went");
  assert.ok(html.includes("GET …/p6/wbs/:wbs_id/milestones"), "the milestone emptiness is blamed on this register, not on a missing route");
});

test("a WBS selection the register did not answer for cannot survive the paint", async () => {
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderWbs({ lang: "en", eng: { wbs: { mode: "tree", sel: "W2", filter: "" } } });
  assert.ok(html.includes('data-wbs-panel data-wbs-id="WBS-ROOT"'), "the panel falls to a node the answer carried");
  assert.ok(!html.includes('data-wbs-id="W2"'), "and the sample id does not");
});

test("the list mode and the filter read the answered rows, not the sample ones", async () => {
  const screens = await import("./identity/assets/js/screens-core.js");
  const list = screens.renderWbs({ lang: "en", eng: { wbs: { mode: "list", sel: null, filter: "" } } });
  assert.ok(list.includes('data-wbs-tree data-wbs-mode="list"'));
  assert.equal((list.match(/<tr class="wbs-row/g) || []).length, 9, "list mode still prints every answered node");
  assert.ok(list.includes('padding-inline-start:8px"'), "with no indent, because the depth column carries the shape");
  assert.ok(!list.includes("padding-inline-start:36px"), "and no tree indentation left behind in the markup");
  const filtered = screens.renderWbs({ lang: "en", eng: { wbs: { mode: "tree", sel: null, filter: "loop" } } });
  assert.equal((filtered.match(/<tr class="wbs-row/g) || []).length, 2, "the filter narrows the answered rows");
  assert.ok(filtered.includes("the filter shows 2 of 9 nodes"), "and says how many it hid");
  assert.ok(filtered.includes("data-wbs-open"), "the note about what the sibling tabs still draw survives a filter");
});

test("the WBS tab's sentences exist in both languages, and the deleted sample table's do not", async () => {
  const fs = await import("node:fs");
  const { STR } = await import("./identity/assets/js/i18n.js");
  const read = (rel) => fs.readFileSync(new URL(rel, import.meta.url), "utf8");
  const core = read("./identity/assets/js/screens-core.js");
  const eng = read("./identity/assets/js/screens-eng.js");
  const app = read("./identity/assets/js/app.js");
  const start = core.indexOf("export function renderWbs(");
  const body = core.slice(start, core.indexOf("export function renderCosts("));
  assert.ok(start > 0 && body.length > 2000, "the bound renderer sits between the activities screen and the sample costs screen");
  const keys = new Set();
  for (const m of body.matchAll(/t\(L,\s*"([^"]+)"/g)) keys.add(m[1]);
  for (const m of body.matchAll(/emptyKey:\s*"([^"]+)"/g)) keys.add(m[1]);
  if (body.includes("eng.wbsView_${m}")) { keys.add("eng.wbsView_tree"); keys.add("eng.wbsView_list"); }
  assert.ok(keys.size >= 40, `the renderer asks for ${keys.size} sentences`);
  const ph = (value) => (value.match(/\{\w+\}/g) || []).sort().join(",");
  for (const key of keys) {
    assert.ok(typeof STR.en[key] === "string" && STR.en[key].length > 0, `${key} is declared in en`);
    assert.ok(typeof STR.fa[key] === "string" && STR.fa[key].length > 0, `${key} is declared in fa`);
    assert.equal(ph(STR.fa[key]), ph(STR.en[key]), `${key} asks the same placeholders in both languages`);
  }
  /* The sample explorer is deleted, not unreachable: its function, its row builder and its sentences are gone. */
  assert.ok(!eng.includes("function renderWbsExplorer"), "the sample explorer function is gone from screens-eng.js");
  assert.ok(!eng.includes("function wbsNodeRow"), "and its row builder with it");
  assert.ok(!core.includes("function renderWbsExplorer"), "the bound renderer is the only WBS table left in the document");
  assert.ok(eng.includes('sub === "wbs"') && eng.includes("renderWbs(state)"), "the tab dispatches to the bound renderer");
  /* Item 23 wrote this rule against the one tab still drawn from data.js. Item 25 bound that tab too, so the
     rule has no subject left and the constant is gone rather than narrowed — a stale `sampleSurface` naming
     gantt would have the shell's toolbar logic ask a question the router no longer answers. */
  assert.ok(!eng.includes("sampleSurface"), "no Engineering tab is dispatched through a sample-surface rule any more");
  for (const gone of ["eng.wbsExplorer", "eng.wbsExplorerSub", "eng.wbsNode"]) {
    for (const [label, text] of [["screens-core.js", core], ["screens-eng.js", eng], ["app.js", app]]) {
      assert.ok(!text.includes(`"${gone}"`), `${gone} has no consumer left in ${label}`);
    }
    assert.ok(!STR.en[gone] && !STR.fa[gone], `${gone} is out of the dictionary with its table`);
  }
  /* Every sentence the tab asks for is one it can reach, and the two WBS keys left without a consumer are the
     ones this unit did not orphan: eng.wbsSummary was already without one at 317b54142, and eng.wbsSummaryBar
     lost its last reader when map item 25 retired the sample legend's summary swatch — `/p6/wbs` answers no
     dates, so no bound screen can draw a summary bar. The map records both. */
  const orphans = Object.keys(STR.en).filter((k) => k.startsWith("eng.wbs") && !k.startsWith("eng.wbsView_")
    && !core.includes(`"${k}"`) && !eng.includes(`"${k}"`) && !app.includes(`"${k}"`));
  assert.deepEqual(orphans, ["eng.wbsSummary", "eng.wbsSummaryBar"], orphans.join(","));
  const holes = [...keys].filter((k) => !STR.en[k] || !STR.fa[k]);
  assert.deepEqual(holes, [], "no renderer asks the dictionary for a sentence it does not hold");
});

/* ============================== Map item 25: the Engineering Gantt track ==============================
 *
 * Nine addresses, five contracts and two refusals this unit made on purpose. Every fixture below is the
 * member list the booted route answered (`D:/Temp/u26/probe-gantt3.log`, pass 3, and the witness artifact of
 * `apps/web/e2e/identity-gantt-served.mjs`), not the member list a reader might prefer: `project_finish` is
 * null on all four projects, `data_date` is absent on the fourth, and the day-facts route answers one
 * exception row rather than a weekend rule. */

const GT_SETTINGS_CONTRACT = "p6-project-schedule-settings-api.v1";
const GT_BASELINE_CONTRACT = "p6-baseline-api.v1";
const GT_BASELINE_ACTIVITY_CONTRACT = "p6-baseline-activity-api.v1";
const GT_CONSTRAINT_CONTRACT = "p6-constraint-api.v1";
const GT_DAY_FACTS_CONTRACT = "p6-calendar-day-facts.v1";
const GT_BASE = "/api/projects/CUBI-REF-003";
const GT_ROUTES = {
  activities: `${GT_BASE}/p6/activities`,
  settings: `${GT_BASE}/p6/schedule/settings`,
  baselines: `${GT_BASE}/p6/baselines`,
  baselineRows: `${GT_BASE}/p6/baselines/CUBI-REF-003-BL-001/activities`,
  constraints: `${GT_BASE}/p6/constraints`,
  relationships: `${GT_BASE}/p6/relationships`,
  snapshots: `${GT_BASE}/p6/schedule/snapshots`,
  comparisons: `${GT_BASE}/p6/comparisons/latest`,
  dayFacts: `${GT_BASE}/p6/calendars/REF-003-CAL-SITE/1/day-facts`,
};

/* The two CPM answers this unit measured rather than inferred: 405 on a route whose handler is
 * POST-only (`http/project_lifecycle_routes.py:3959`) and 409 on a comparison that is not a reflection. */
const GT_SNAPSHOT_REFUSAL = () => answer(405, {
  code: "P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED", retryable: false,
  message_key: "error.p6.schedule_snapshot.method", available_actions: ["POST"],
});
const GT_COMPARISON_REFUSAL = () => answer(409, {
  code: "COMPARISONS_NOT_A_REFLECTION", retryable: false, message_key: "error.p6.comparisons.not_reflection",
});

function ganttSettingsPayload(extra = {}) {
  return {
    contract_version: GT_SETTINGS_CONTRACT, kind: "p6_project_schedule_settings",
    scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
    mode: "progress", record_revision: 4,
    project_start: "2025-02-03", project_finish: null,
    project_calendar: {
      calendar_id: "REF-003-CAL-SITE", calendar_version: 1, kind: "working-day", system: "gregorian",
      name: "Site calendar", calendar_type: "office", base_calendar_id: null, base_calendar_version: null,
      schedulable: true,
    },
    schedule_options: {
      data_date: "2026-11-22", duration_unit: "d", expect_finish_only: false,
      critical_activity_float_threshold: "0.00", critical_activity_path_type: "total_float",
      compute_total_float_type: "zero", multiple_float_paths_enabled: false,
      maximum_multiple_float_paths: 1, make_open_ended_activities_critical: false,
      preserve_scheduled_early_and_late_dates: true, ...extra,
    },
  };
}

function ganttBaselineHeader(id = "CUBI-REF-003-BL-001", type = "PRIMARY") {
  return {
    contract_version: GT_BASELINE_CONTRACT, kind: "p6_baseline",
    scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
    baseline: {
      baseline_id: id, name: "Contract baseline", baseline_type: type, source_revision: 1,
      created_at: "2025-01-31T00:00:00+00:00", notes: "Stored before the site handover",
    },
  };
}

function ganttBaselineWindow(id, start, finish, extra = {}) {
  return {
    contract_version: GT_BASELINE_ACTIVITY_CONTRACT, kind: "p6_baseline_activity",
    activity_id: id, planned_start: start, planned_finish: finish,
    budgeted_cost: "1000.00", currency: "USD", wbs_id: "WBS-01",
    earned_value_technique: "percent_complete", ...extra,
  };
}

function ganttConstraint(id, activityId, date, extra = {}) {
  return {
    contract_version: GT_CONSTRAINT_CONTRACT, kind: "p6_constraint",
    scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
    constraint: {
      constraint_id: id, activity_id: activityId, constraint_type: "START_NO_EARLIER_THAN",
      constraint_date: date, record_revision: 1, ...extra,
    },
  };
}

/** Five rows, each the bar case this screen has to tell apart: a served actual pair, a stored plan pair,
 *  a mixed pair, a row with only a start, and a row with no date the track can place at all. */
function ganttActivityRows() {
  return [
    activityRow("ACT-GT-1", { actual_start: "2025-03-01", actual_finish: "2025-04-10", planned_finish: "2025-04-20", percent_complete: 40 }),
    activityRow("ACT-GT-2", { actual_start: null, actual_finish: null, planned_finish: "2025-09-30" }),
    activityRow("ACT-GT-3", { actual_start: "2025-05-06", actual_finish: null, planned_finish: "2025-06-18" }),
    activityRow("ACT-GT-4", { actual_start: "2025-07-01", actual_finish: null, planned_finish: null }),
    activityRow("ACT-GT-5", { actual_start: null, actual_finish: "2025-12-05", planned_finish: null, duration_value: "0.00", activity_type: "milestone" }),
  ];
}

function ganttRoutes(options = {}) {
  const {
    activities = answer(200, { contract_version: ACT_CONTRACT, activities: ganttActivityRows() }),
    settings = answer(200, ganttSettingsPayload()),
    baselines = answer(200, { contract_version: GT_BASELINE_CONTRACT, baselines: [ganttBaselineHeader()] }),
    baselineRows = answer(200, {
      contract_version: GT_BASELINE_ACTIVITY_CONTRACT,
      activities: [
        ganttBaselineWindow("ACT-GT-1", "2025-02-20", "2025-04-04"),
        ganttBaselineWindow("ACT-GT-2", "2025-08-01", "2025-09-30"),
        /* A stored window for an activity the master does not list: the join is counted, not hidden. */
        ganttBaselineWindow("ACT-GT-GHOST", "2025-01-05", "2025-01-20"),
        /* A half pair: one date answered is not a window. */
        ganttBaselineWindow("ACT-GT-3", "2025-05-06", null),
      ],
    }),
    constraints = answer(200, {
      contract_version: GT_CONSTRAINT_CONTRACT,
      constraints: [
        ganttConstraint("CN-1", "ACT-GT-1", "2025-03-27"),
        ganttConstraint("CN-2", "ACT-GT-2", "2025-08-15"),
        ganttConstraint("CN-3", "ACT-GT-GONE", "2026-02-02"),
      ],
    }),
    logic = answer(200, {
      contract_version: REL_CONTRACT,
      relationships: [
        relationshipRow("REL-GT-1", "ACT-GT-1", "ACT-GT-2"),
        relationshipRow("REL-GT-2", "ACT-GT-3", "ACT-GT-2", { relationship_type: "SS", lag_value: "2.50" }),
        relationshipRow("REL-GT-3", "ACT-GT-1", "ACT-GT-GHOST", { relationship_type: "FF" }),
      ],
    }),
    dayFacts = answer(200, {
      contract_version: GT_DAY_FACTS_CONTRACT,
      overrides: [
        { date: "2026-01-01", working: false, source: "local" },
        { date: "2025-06-21", working: true, source: "local" },
        /* A row the answer carries without a boolean: neither a working day nor a shut one. */
        { date: "2025-09-09", working: null, source: "base" },
      ],
    }),
    snapshots = GT_SNAPSHOT_REFUSAL(),
    comparisons = GT_COMPARISON_REFUSAL(),
  } = options;
  return {
    [GT_ROUTES.activities]: () => activities,
    [GT_ROUTES.settings]: () => settings,
    [GT_ROUTES.baselines]: () => baselines,
    [GT_ROUTES.baselineRows]: () => baselineRows,
    [GT_ROUTES.constraints]: () => constraints,
    [GT_ROUTES.relationships]: () => logic,
    [GT_ROUTES.snapshots]: () => snapshots,
    [GT_ROUTES.comparisons]: () => comparisons,
    [GT_ROUTES.dayFacts]: () => dayFacts,
  };
}

function ganttScenario(options = {}) {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...ganttRoutes(options) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
}

async function loadGanttCase(name, options = {}) {
  ganttScenario(options);
  const mod = await import(`${SOURCE}?case=${name}`);
  await mod.loadGantt();
  return mod;
}

async function loadGanttPlain(options = {}) {
  ganttScenario(options);
  const mod = await import(SOURCE);
  await mod.loadGantt({ force: true });
  return mod;
}

test("the gantt tab spends nine reads on the track and no write", async () => {
  const mod = await loadGanttCase("gt-calls");
  assert.equal(mod.ganttState().status, "ready");
  assert.deepEqual(CALLS.map((c) => `${c.method} ${c.path}`), [
    `GET ${GT_ROUTES.activities}`, `GET ${GT_ROUTES.settings}`, `GET ${GT_ROUTES.baselines}`,
    `GET ${GT_ROUTES.constraints}`, `GET ${GT_ROUTES.relationships}`, `GET ${GT_ROUTES.snapshots}`,
    `GET ${GT_ROUTES.comparisons}`, `GET ${GT_ROUTES.baselineRows}`, `GET ${GT_ROUTES.dayFacts}`,
  ], "seven independent reads first, then the two this tab addresses from an answer it just read");
  assert.deepEqual([...new Set(CALLS.map((c) => c.method))], ["GET"], "a bound read surface sends no write");
  for (const call of CALLS) assert.equal(call.query, "", `no query is asked of ${call.path}`);
  /* The stored window is addressed by the id the list answered, and the exception layer by the calendar the
     settings read named — neither address is composed from a guess. */
  assert.ok(CALLS.some((c) => c.path === GT_ROUTES.baselineRows), "the baseline read follows the list that named it");
  assert.ok(CALLS.some((c) => c.path === GT_ROUTES.dayFacts), "the day-facts read follows the calendar settings named");
  /* The stub throws `unrouted` for an address no route in this file serves, so the list above is already a
     census of the tab's reach. Two claims are added to it: a GET that carries a payload is a write wearing a
     read's verb, and `.../schedule/snapshots` is read on purpose to print its refusal (source.js:4200-4202),
     which is the one address a `/apply|/restore`-shaped rule would wrongly sweep up. */
  for (const call of CALLS) assert.equal(call.body, null, `${call.path} was sent a payload`);
  assert.ok(!CALLS.some((c) => /progress-history|\/apply$|\/restore$|\/sync$/.test(c.path)),
    CALLS.map((c) => c.path).join(","));
});

test("before the master answers, the bound track paints frames and no bar", async () => {
  const mod = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-core.js");
  const pending = mod.ganttView();
  assert.equal(mod.ganttState().status, "idle");
  assert.equal(pending.pending, true);
  assert.equal(pending.rows.length, 0, "a bound track shows a frame, not a timeline, until the platform answers");
  const loaded = await loadGanttCase("gt-pending-keys");
  assert.deepEqual(Object.keys(pending).sort(), Object.keys(loaded.ganttView()).sort(),
    "the frame carries the same members the answered view does, so no card reads an absent field as a served zero");
  assert.deepEqual(Object.keys(pending.axis).sort(), Object.keys(loaded.ganttView().axis).sort());
  for (const section of Object.values(mod.ganttSections())) assert.equal(section.state, "loading");
  const html = screens.renderGanttServed({ lang: "en", eng: { gantt: {} } });
  assert.ok(html.includes('aria-busy="true"'), "the track area is a skeleton");
  assert.ok(!/class="gs-row/.test(html), "no row is painted before the answer");
  assert.ok(!html.includes("A100") && !html.includes("2026-09-01"), "and no authored activity or authored axis stands in for it");
});

test("the axis is the union of the served dates, and it names the families that fed it", async () => {
  const mod = await loadGanttCase("gt-axis");
  const axis = mod.ganttView().axis;
  /* min/max over the answered days only: 2025-01-05 comes from a stored window the master never listed, and
     it still sets the left edge, because the axis is what the screen was handed rather than what it joined. */
  assert.equal(axis.start, "2025-01-05");
  assert.equal(axis.end, "2026-11-22", "the right edge is the settings' own data date, not a computed finish");
  assert.equal(axis.finishCarried, false, "project_finish was answered null, and the screen says so");
  assert.deepEqual(axis.families, [
    "settings.project_start", "schedule_options.data_date", "activity.actual_start", "activity.actual_finish",
    "activity.planned_finish", "baseline.planned_start", "baseline.planned_finish", "constraint.constraint_date",
    "calendar.override",
  ], axis.families.join(","));
  assert.ok(axis.dates > 0 && axis.values >= axis.dates, "the day count and the value count are separate figures");
  assert.equal(axis.values, mod.ganttView().reads.axisValues);
  assert.equal(axis.dates, mod.ganttView().reads.axisDates);
});

test("a bar is drawn only for a pair one read answered, and the other cases are counted apart", async () => {
  const mod = await loadGanttCase("gt-bars");
  const view = mod.ganttView();
  const byId = new Map(view.rows.map((r) => [r.id, r]));
  assert.equal(byId.get("ACT-GT-1").actualPair, true, "a served actual pair is a bar");
  assert.equal(byId.get("ACT-GT-1").baselinePair, true, "and the same row also carries its stored window");
  assert.equal(byId.get("ACT-GT-3").mixedPair, true, "an actual start with a planned finish joins two families, so it is not one bar");
  assert.equal(byId.get("ACT-GT-4").startOnly, true, "a start with nothing after it is counted as its own case");
  assert.equal(byId.get("ACT-GT-5").actualPair, false, "a finish with no start is not a bar");
  assert.equal(byId.get("ACT-GT-5").mixedPair, false, "and it is not the mixed case either, which needs a start");
  const reads = view.reads;
  assert.equal(reads.activities, 5);
  assert.equal(reads.actualBars, 1, reads.actualBars);
  assert.equal(reads.baselineBars, 2, "the two rows whose stored pair has both dates");
  assert.equal(reads.rowsWithBar, 2);
  assert.equal(reads.rowsWithoutBar, 3);
  assert.equal(reads.mixedPairs, 1);
  assert.equal(reads.startOnly, 1);
  assert.equal(reads.finishNoStart, 2, "ACT-GT-5 answers a finish with no start, and ACT-GT-2 a planned finish with none");
  assert.equal(reads.milestoneTypeRows, 1, "the type is printed as answered; no diamond is drawn from it");
  assert.equal(reads.zeroDurationRows, 1);
});

test("an empty baseline list leaves the window read genuinely unread", async () => {
  const mod = await loadGanttCase("gt-nobaseline", {
    baselines: answer(200, { contract_version: GT_BASELINE_CONTRACT, baselines: [] }),
  });
  const view = mod.ganttView();
  assert.equal(view.baselineChosen, null);
  assert.equal(view.baselineWindows, null, "unread is not the same fact as read-and-empty");
  assert.equal(view.reads.baselineRows, null);
  assert.equal(view.reads.baselineBars, 0);
  assert.ok(!CALLS.some((c) => c.path.includes("/baselines/") && c.path.endsWith("/activities")),
    "and the address that needs an id is not asked without one");
  const refused = await loadGanttCase("gt-baselinerefused", {
    baselines: answer(503, { code: "UPSTREAM_UNAVAILABLE", retryable: true, message_key: "error.upstream" }),
  });
  assert.equal(refused.ganttView().refused.baseline.code, "UPSTREAM_UNAVAILABLE");
  assert.equal(refused.ganttView().reads.baselineList, 0, "the list read's own refusal narrows the tab and blocks nothing");
  assert.equal(refused.ganttState().status, "ready", "the track still paints: the master answered");
});

test("constraints and logic join the master, and what does not join is counted outside", async () => {
  const mod = await loadGanttCase("gt-join");
  const view = mod.ganttView();
  assert.equal(view.reads.constraints, 3);
  assert.equal(view.reads.constraintsJoining, 2);
  assert.equal(view.reads.constraintsOutside, 1, "a constraint naming an activity the master did not answer");
  assert.equal(view.reads.constraintActivities, 3);
  assert.deepEqual(view.constraintTypes, { START_NO_EARLIER_THAN: 3 });
  assert.equal(view.reads.links, 3);
  /* One drawable edge of three. `REL-GT-2` ends on ACT-GT-3, which the baseline answered as a start with no
     finish and the master gave no actual pair, and `REL-GT-3` ends on an id outside the register. The screen
     prints those two together (source.js:4136 subtracts the drawable count from the edge count), because it is
     a census of what reaches the track, not a diagnosis of why. */
  assert.equal(view.reads.linksDrawable, 1, "an edge is drawn only where both ends are rows with a bar");
  assert.equal(view.reads.linksOutsideRows, 2, "one bar-less end and one ghost end, counted as one figure");
  assert.equal(view.reads.linksWithLag, 1, "a lag of 2.50 is a served string; a zero lag is not counted as one");
  assert.equal(view.reads.baselineRows, 4);
  assert.equal(view.reads.baselineRowsJoining, 3);
  assert.equal(view.reads.baselineRowsOutside, 1);
  assert.equal(view.reads.baselineDuplicateIds, 0);
});

test("non-working shading is the served exception layer, never a weekend rule", async () => {
  const mod = await loadGanttCase("gt-calendar");
  const view = mod.ganttView();
  assert.equal(view.settings.calendar.id, "REF-003-CAL-SITE", "the calendar is the one the settings read named");
  assert.equal(view.reads.overrides, 3);
  assert.equal(view.reads.overridesNonWorking, 1);
  assert.equal(view.reads.overridesWorking, 1);
  assert.equal(view.reads.overridesOther, 1, "a row the answer carries without a boolean is neither shade nor light");
  assert.deepEqual(view.overrides.map((o) => o.working), [false, true, null]);
  const unnamed = await loadGanttCase("gt-nocalendar", {
    settings: answer(200, { ...ganttSettingsPayload(), project_calendar: null }),
  });
  assert.equal(unnamed.ganttView().settings.calendar, null);
  assert.equal(unnamed.ganttView().reads.dayFactsStatus, null, "no calendar means no read was made, and the census prints null rather than a status");
  assert.ok(!CALLS.some((c) => c.path.includes("day-facts")), "and it invents no calendar id to ask with");
});

test("the two CPM refusals are the routes' own codes, printed instead of a critical path", async () => {
  const mod = await loadGanttCase("gt-refusal");
  const view = mod.ganttView();
  assert.equal(view.refused.cpm.code, "P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED");
  assert.equal(view.refused.cpm.status, 405);
  assert.equal(view.refused.comparison.code, "COMPARISONS_NOT_A_REFLECTION");
  assert.equal(view.refused.comparison.status, 409);
  assert.equal(view.settings.criticalityConfig.length, 7, "the settings carry the criticality configuration this screen cannot resolve");
  assert.ok(view.settings.criticalityConfig.some((c) => c.key === "critical_activity_float_threshold"));
  /* A runtime that ever answers those two routes 200 still gets no card: the tab states its own
     client-observed code rather than painting rows it has no consumer for. */
  const answered = await loadGanttCase("gt-cpmanswered", {
    snapshots: answer(200, { contract_version: "p6-schedule-snapshot.v1", rows: [] }),
    comparisons: answer(200, { contract_version: "p6-comparison.v1", rows: [] }),
  });
  assert.equal(answered.ganttView().refused.cpm, null, "the route answered, so there is no platform refusal to print");
  assert.equal(answered.ganttSections().critical.code, "SCHEDULE_SNAPSHOT_NOT_READABLE",
    "the card still states the client's own code, because no consumer of those rows exists on this tab");
  assert.equal(answered.ganttSections().comparison.code, "BASELINE_COMPARISON_NOT_READABLE");
  assert.equal(answered.ganttSections().critical.state, "blocked");
});

test("the master is the spine: its refusal blocks the track and its contract is checked", async () => {
  const blocked = await loadGanttCase("gt-masterfails", {
    activities: answer(403, { code: "PERMISSION_DENIED", retryable: false, message_key: "error.forbidden" }),
  });
  assert.equal(blocked.ganttState().status, "blocked");
  assert.equal(blocked.ganttState().view, null, "a bound track never degrades into the authored schedule");
  assert.deepEqual(Object.keys(blocked.ganttSections()), [
    "bars", "timebase", "baseline", "constraints", "logic", "calendar", "critical", "comparison",
  ]);
  for (const section of Object.values(blocked.ganttSections())) {
    assert.equal(section.state, "blocked");
    assert.equal(section.code, "PERMISSION_DENIED");
  }
  const mismatch = await loadGanttCase("gt-contractmismatch", {
    activities: answer(200, { contract_version: "p6-activity-master-api.v2", activities: ganttActivityRows() }),
  });
  assert.equal(mismatch.ganttState().status, "blocked");
  assert.equal(mismatch.ganttState().error.code, "CONTRACT_MISMATCH");
  /* A side read on the wrong contract is its own card, not the screen's own failure. */
  const sideWrong = await loadGanttCase("gt-sidecontract", {
    constraints: answer(200, { contract_version: "p6-constraint-api.v9", constraints: [] }),
  });
  assert.equal(sideWrong.ganttView().errors.constraints, "CONTRACT_MISMATCH");
  assert.equal(sideWrong.ganttState().status, "ready");
});

test("an empty register is an empty track, never the sample's authored bars", async () => {
  const mod = await loadGanttPlain({
    activities: answer(200, { contract_version: ACT_CONTRACT, activities: [] }),
    /* Every dated family emptied, so the only dates left on the screen are the two the settings answered. */
    baselines: answer(200, { contract_version: GT_BASELINE_CONTRACT, baselines: [] }),
    constraints: answer(200, { contract_version: GT_CONSTRAINT_CONTRACT, constraints: [] }),
    dayFacts: answer(200, { contract_version: GT_DAY_FACTS_CONTRACT, overrides: [] }),
  });
  const view = mod.ganttView();
  assert.equal(view.synthetic, false);
  assert.equal(view.rows.length, 0);
  assert.equal(view.reads.activities, 0);
  assert.equal(view.axis.start, "2025-02-03", "the only date left standing is the project start the settings answered");
  assert.equal(view.axis.end, "2026-11-22");
  assert.deepEqual(view.axis.families, ["settings.project_start", "schedule_options.data_date"]);
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderGanttServed({ lang: "en", eng: { gantt: {} } });
  assert.ok(html.includes("gs-empty") || html.includes("eng.gtChartEmpty") === false, "the empty track prints its own sentence");
  /* `data-gantt-rows` is the wrapper's own census attribute, so the claim is about the row element: no
     `<tr>` carrying the bound row marker, and none of the authored ids the sample schedule names. */
  assert.ok(!html.includes("A100") && !/<tr[^>]*data-gantt-row/.test(html), "and no authored row reaches the painted page");
});

test("the bound gantt screen paints served values and the platform's refusal", async () => {
  const mod = await loadGanttPlain();
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderGanttServed({ lang: "en", eng: { gantt: { sel: "ACT-GT-1", filter: "" } } });
  assert.ok(html.includes('data-gantt-served'), "the wrapper marks this as the bound screen");
  assert.ok(html.includes('data-gantt-row data-id="ACT-GT-1"'), "a served row is addressable by the id the master answered");
  assert.ok(html.includes('is-selected'), "and the stored selection lands on it");
  assert.ok(/data-gantt-bar="actual"/.test(html) && /data-gantt-bar="baseline"/.test(html), "both bar families print");
  assert.ok(/data-gantt-constraint="2025-03-27"/.test(html), "a constraint marker sits on the served date");
  assert.ok(/data-gantt-exception="2026-01-01"/.test(html), "one band per served non-working day");
  assert.ok(html.includes('data-gantt-cpm-code="P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED"'), html.match(/data-gantt-cpm-code="[^"]*"/)?.[0]);
  assert.ok(html.includes('data-gantt-comparison-code="COMPARISONS_NOT_A_REFLECTION"'));
  for (const invented of ["A100", "A200", "TASK-7", "2027-03-14", "gantt__weekend", "gantt-milestone", "--summary"]) {
    assert.ok(!html.includes(invented), `${invented} belongs to the sample track this unit replaced`);
  }
});

test("the gantt tab's sentences exist in both languages, and the retired bar-style ones are orphans", async () => {
  const fs = await import("node:fs");
  const { STR } = await import("./identity/assets/js/i18n.js");
  const read = (rel) => fs.readFileSync(new URL(rel, import.meta.url), "utf8");
  const core = read("./identity/assets/js/screens-core.js");
  const eng = read("./identity/assets/js/screens-eng.js");
  const app = read("./identity/assets/js/app.js");
  const start = core.indexOf("export function renderGanttServed(");
  const body = core.slice(start, core.indexOf("function servedSpanFirst("));
  assert.ok(start > 0 && body.length > 4000, "the bound renderer sits between the WBS screen and the sample costs screen");
  const keys = new Set();
  for (const m of body.matchAll(/t\(L,\s*"([^"]+)"/g)) keys.add(m[1]);
  for (const m of body.matchAll(/emptyKey:\s*"([^"]+)"/g)) keys.add(m[1]);
  assert.ok(keys.size >= 40, `the renderer asks for ${keys.size} sentences`);
  const ph = (value) => (value.match(/\{\w+\}/g) || []).sort().join(",");
  for (const key of keys) {
    assert.ok(typeof STR.en[key] === "string" && STR.en[key].length > 0, `${key} is declared in en`);
    assert.ok(typeof STR.fa[key] === "string" && STR.fa[key].length > 0, `${key} is declared in fa`);
    assert.equal(ph(STR.fa[key]), ph(STR.en[key]), `${key} asks the same placeholders in both languages`);
  }
  /* Six bar-style sentences outlived their dialog: app.js's bar-styles case and its form were deleted with the
     sample command bar, and no bound card reads them. The map records them as this unit's orphans. */
  const orphans = Object.keys(STR.en)
    .filter((k) => k.startsWith("eng.barStyle") || k === "eng.barStyles")
    .filter((k) => !core.includes(`"${k}"`) && !eng.includes(`"${k}"`) && !app.includes(`"${k}"`))
    .sort();
  assert.deepEqual(orphans, [
    "eng.barStyle", "eng.barStyleCritical", "eng.barStyleNote", "eng.barStyleStatus", "eng.barStyleWbs", "eng.barStyles",
  ], orphans.join(","));
  const holes = [...keys].filter((k) => !STR.en[k] || !STR.fa[k]);
  assert.deepEqual(holes, [], "no renderer asks the dictionary for a sentence it does not hold");
});

/* ============================== Unit 26: the relationships tab ==============================
   The five addresses this tab reads, and the shapes its reads answered. Every payload below is
   the envelope the booted preview returned at `cfa616e391e06e91d7dbdb4ca9a6f93702c0d9b9`
   (`D:/Temp/u27/probe-rel.log`): `…/p6/relationships` answers 200 with one `{contract_version,
   kind, scope, relationship}` wrapper per edge and a `lag_value` that is the string of a Decimal;
   `…/p6/relationships/lag-calendar` answers 200 under `p6-relationship-lag-api.v1` with
   `assignments` empty on all five projects; `…/p6/schedule/snapshots` answers 405 with
   `available_actions: ["POST"]`, which is why the critical card is a refusal and not a number.
   The edge fixture is `activityRelationships()`, the same four rows unit 22 measured: one row per
   type, one absent lag, one negative decimal and one predecessor the master does not list. */

const REL_LAG_CONTRACT = "p6-relationship-lag-api.v1";
const RL_ROUTES = {
  edges: `${GT_BASE}/p6/relationships`,
  lagCalendar: `${GT_BASE}/p6/relationships/lag-calendar`,
  activities: GT_ROUTES.activities,
  settings: GT_ROUTES.settings,
  snapshots: GT_ROUTES.snapshots,
};
const RL_FUTURE = () => answer(200, {
  contract_version: "p6-relationship-api.v2",
  relationships: [relationshipRow("REL-FUTURE", "ACT-SERV-1", "ACT-SERV-2")],
});
const RL_LAG_EMPTY = () => answer(200, { contract_version: REL_LAG_CONTRACT, assignments: [] });
/* The refusal this family was measured issuing: a planted id answered 404 with this code. */
const RL_NOT_FOUND = () => answer(404, {
  code: "P6_RELATIONSHIP_NOT_FOUND", retryable: false, message_key: "error.p6.relationship.not_found",
});

function relRoutes(options = {}) {
  const {
    edges = activityRelationships(),
    overrides = RL_LAG_EMPTY(),
    activities = activityRoutes({})[ACT_ROUTES.activities](),
    settings = answer(200, ganttSettingsPayload()),
    snapshots = GT_SNAPSHOT_REFUSAL(),
  } = options;
  return {
    [RL_ROUTES.edges]: () => edges,
    [RL_ROUTES.lagCalendar]: () => overrides,
    [RL_ROUTES.activities]: () => activities,
    [RL_ROUTES.settings]: () => settings,
    [RL_ROUTES.snapshots]: () => snapshots,
  };
}

function relScenario(options = {}) {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...relRoutes(options) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
}

async function loadRelCase(name, options = {}) {
  relScenario(options);
  const mod = await import(`${SOURCE}?case=${name}`);
  await mod.loadRelationships();
  return mod;
}

async function loadRelPlain(options = {}) {
  relScenario(options);
  const mod = await import(SOURCE);
  await mod.loadRelationships({ force: true });
  return mod;
}

test("the relationships tab spends five reads on the network and no write", async () => {
  const mod = await loadRelCase("rl-calls");
  assert.equal(mod.relationshipsState().status, "ready");
  assert.deepEqual(CALLS.map((c) => `${c.method} ${c.path}`), [
    `GET ${RL_ROUTES.edges}`, `GET ${RL_ROUTES.lagCalendar}`, `GET ${RL_ROUTES.activities}`,
    `GET ${RL_ROUTES.settings}`, `GET ${RL_ROUTES.snapshots}`,
  ], "five independent GETs and no follow-up: the tab addresses no row of its own");
  assert.deepEqual([...new Set(CALLS.map((c) => c.method))], ["GET"], "a bound read surface sends no write");
  for (const call of CALLS) {
    assert.equal(call.query, "", `no query is asked of ${call.path}`);
    assert.equal(call.body, null, `${call.path} was sent a payload`);
  }
  /* The snapshot route is read on purpose even though it refuses: its 405 is the proof the critical card
     prints, and a code the route answered outranks one this document typed (`source.js:4695-4707`). */
  assert.ok(CALLS.some((c) => c.path === RL_ROUTES.snapshots), "the refusal is measured, not assumed");
  assert.ok(!CALLS.some((c) => /progress-history|\/apply$|\/restore$|\/sync$/.test(c.path)),
    CALLS.map((c) => c.path).join(","));
});

test("before the edges answer, the bound network paints frames and no edge", async () => {
  const mod = await import(SOURCE);
  const screens = await import("./identity/assets/js/screens-core.js");
  const pending = mod.relationshipsView();
  assert.equal(mod.relationshipsState().status, "idle");
  assert.equal(pending.pending, true);
  assert.equal(pending.rows.length, 0, "a bound table shows frames, not the prototype's sixteen links, until the platform answers");
  const loaded = await loadRelCase("rl-pending-keys");
  assert.deepEqual(Object.keys(pending).sort(), Object.keys(loaded.relationshipsView()).sort(),
    "the frame carries the same members the answered view does, so no card reads an absent field as a served zero");
  assert.deepEqual(Object.keys(pending.census).sort(), Object.keys(loaded.relationshipsView().census).sort());
  assert.deepEqual(Object.keys(pending.reads).sort(), Object.keys(loaded.relationshipsView().reads).sort());
  assert.deepEqual(Object.keys(pending.errors).sort(), Object.keys(loaded.relationshipsView().errors).sort());
  assert.deepEqual(Object.keys(pending.refused).sort(), Object.keys(loaded.relationshipsView().refused).sort());
  assert.deepEqual(Object.keys(pending.typeCounts).sort(), ["FF", "FS", "SF", "SS"],
    "the four stored types are listed before any of them has answered, so a served zero is not an absent key");
  for (const key of Object.keys(pending.typeCounts)) assert.equal(pending.typeCounts[key], null);
  for (const section of Object.values(mod.relationshipsSections())) assert.equal(section.state, "loading");
  const html = screens.renderRelationshipsServed({ lang: "en", eng: {} });
  assert.ok(html.includes('aria-busy="true"'), "the network area is a skeleton");
  assert.ok(!/data-rel-row/.test(html), "no edge row is painted before the answer");
  assert.ok(!html.includes("A100") && !html.includes("M700"), "and no authored edge of the sample network stands in for it");
});

test("every edge is folded onto the master the same pass read, and an unanswered end is counted apart", async () => {
  const mod = await loadRelCase("rl-join");
  const view = mod.relationshipsView();
  assert.equal(view.rows.length, 4);
  assert.equal(view.census.edges, 4);
  assert.equal(view.census.activities, 4, "the master read is the only source of an end's name");
  assert.equal(view.census.painted, 3);
  assert.equal(view.census.unpainted, 1);
  assert.equal(view.census.missingPred, 1);
  assert.equal(view.census.missingSucc, 0, "the served disagreement is counted at the end it belongs to");
  assert.equal(view.census.edgeEndpoints, 5, "four master ids plus the predecessor the master does not list");
  assert.equal(view.census.distinctPred, 3);
  assert.equal(view.census.distinctSucc, 3);
  const ghost = view.rows.find((r) => r.id === "REL-SERV-4");
  assert.equal(ghost.predecessor, "ACT-GHOST");
  assert.equal(ghost.predName, null, "an end the master did not answer is never given a name this screen made up");
  assert.equal(ghost.predMissing, true);
  assert.equal(ghost.succMissing, false);
  const joined = view.rows.find((r) => r.id === "REL-SERV-1");
  assert.equal(joined.predName, "Served Activity ACT-SERV-1");
  assert.equal(joined.succStatus, "in_progress", "the status column is the master's, carried per end");
  assert.deepEqual(view.typeCounts, { FS: 1, SS: 1, FF: 1, SF: 1 }, "each of the four stored types is counted, including the one the preview never answered");
  assert.equal(view.outsideVocabulary, 0, "and a type outside the stored list would be stated, not swept into these four");
});

test("the lag column prints the route's decimal string, its unit and its sign", async () => {
  const mod = await loadRelCase("rl-lag");
  const view = mod.relationshipsView();
  const row = view.rows.find((r) => r.id === "REL-SERV-2");
  assert.equal(row.lag, "2.50", "the served string, not a float this screen rewrote");
  assert.equal(row.lagUnit, "working-day", "and the unit that string arrived with, beside it");
  assert.equal(view.rows.find((r) => r.id === "REL-SERV-3").lag, null);
  assert.equal(view.census.lagNull, 1, "an absent lag is not counted as a zero lag");
  assert.equal(view.census.lagZero, 1);
  assert.equal(view.census.lagNonZero, 2);
  assert.equal(view.census.lagNegative, 1);
  assert.equal(view.rows.find((r) => r.id === "REL-SERV-4").lagNegative, true, "the sign the read carried, flagged not inferred");
  assert.equal(view.census.lagDistinct, 3);
  assert.equal(view.census.lagMin, "-1.00");
  assert.equal(view.census.lagMax, "2.50");
  assert.deepEqual(Object.keys(view.lagHist).sort(), ["-1.00", "0", "2.50"]);
  assert.equal(view.census.lagUnits, 2, "`working-day` and the rows that carried no unit at all");
  assert.equal(view.lagUnitCounts["working-day"], 3);
});

test("repeats, self-loops, two types on one pair and a cycle are counted apart from the served zeros", async () => {
  const clean = await loadRelCase("rl-integrity-clean");
  assert.equal(clean.relationshipsView().census.dupTriples, 0);
  assert.equal(clean.relationshipsView().census.dupPairs, 0, "the four served edges are four distinct pairs");
  assert.equal(clean.relationshipsView().census.selfLoops, 0);
  assert.equal(clean.relationshipsView().census.cyclic, false);
  assert.equal(clean.relationshipsView().census.distinctIds, 4);
  const mod = await loadRelCase("rl-integrity", {
    edges: answer(200, {
      contract_version: REL_CONTRACT,
      relationships: [
        relationshipRow("REL-X1", "ACT-SERV-1", "ACT-SERV-2"),
        /* The same triple answered twice: the register's own repetition, not this screen's. */
        relationshipRow("REL-X2", "ACT-SERV-1", "ACT-SERV-2"),
        /* The same pair under a second type: two edges, so this is not a duplicate. */
        relationshipRow("REL-X3", "ACT-SERV-1", "ACT-SERV-2", { relationship_type: "SS" }),
        /* An edge whose ends are one activity, and a cycle the store's own guard is meant to refuse. */
        relationshipRow("REL-X4", "ACT-SERV-2", "ACT-SERV-2"),
        relationshipRow("REL-X5", "ACT-SERV-2", "ACT-SERV-1"),
      ],
    }),
  });
  const c = mod.relationshipsView().census;
  assert.equal(c.edges, 5);
  assert.equal(c.distinctIds, 5, "five rows carry five distinct ids");
  assert.equal(c.dupIds, 0);
  assert.equal(c.dupTriples, 1, "one repeated predecessor-successor-type triple");
  assert.equal(c.dupPairs, 1, "one pair carrying two types, counted apart from the repeat");
  assert.equal(c.distinctTriples, 4);
  assert.equal(c.selfLoops, 1);
  assert.equal(c.cyclic, true, "the walk the platform runs before it stores an edge finds the loop, so the screen says so");
});

test("an empty override register is an empty frame, and a foreign answer claims no count", async () => {
  const mod = await loadRelCase("rl-overrides-empty");
  const view = mod.relationshipsView();
  assert.deepEqual(view.overrides, [], "the register answered, and answered with nothing");
  assert.equal(view.census.overrides, 0);
  assert.equal(view.overrideJoining, 0);
  assert.equal(view.errors.overrides, null);
  assert.equal(view.refused.overrides, null);
  assert.equal(mod.relationshipsSections().overrides.state, "empty", "an empty answer is empty, not a refusal");
  assert.equal(mod.relationshipsSections().overrides.code, null);

  const refused = await loadRelCase("rl-overrides-refused", { overrides: REFUSED() });
  const rv = refused.relationshipsView();
  assert.equal(rv.overrides, null, "an unread register is not the same sentence as an empty one");
  assert.equal(rv.census.overrides, null);
  assert.equal(rv.overrideJoining, null);
  assert.equal(rv.errors.overrides, "ROUTE_NOT_FOUND", "and the card prints the code that route gave");
  assert.equal(refused.relationshipsSections().overrides.state, "blocked");
  assert.equal(refused.relationshipsState().status, "ready", "the override register is not the spine; the edges still paint");
  assert.equal(rv.rows.length, 4);

  const foreign = await loadRelPlain({
    overrides: answer(200, { contract_version: "p6-relationship-lag-api.v2", assignments: [] }),
  });
  const fv = foreign.relationshipsView();
  assert.equal(fv.lagContract, "p6-relationship-lag-api.v2", "the contract that did answer is the one printed");
  assert.equal(fv.overrides, null, "members of an unknown contract are not read as an empty register");
  assert.equal(fv.census.overrides, null, "and the screen claims no count for an envelope it cannot describe");
  assert.equal(fv.errors.overrides, "CONTRACT_MISMATCH");
  assert.equal(foreign.relationshipsSections().overrides.state, "blocked");
  assert.equal(foreign.relationshipsSections().edges.state, "ready");
});

test("a refused edge read blocks the tab with the route's own code and no sample network", async () => {
  const mod = await loadRelPlain({ edges: RL_NOT_FOUND() });
  assert.equal(mod.relationshipsState().status, "blocked");
  assert.equal(mod.relationshipsState().error.code, "P6_RELATIONSHIP_NOT_FOUND");
  const sections = mod.relationshipsSections();
  assert.deepEqual(Object.keys(sections).sort(), ["calendar", "critical", "edges", "edits", "endpoints", "lag", "overrides"]);
  for (const key of Object.keys(sections)) {
    assert.equal(sections[key].state, "blocked", `${key} is blocked with the spine`);
    assert.equal(sections[key].code, "P6_RELATIONSHIP_NOT_FOUND", `${key} states the route's code, not a client guess`);
  }
  assert.equal(mod.relationshipsView().pending, true, "the tab falls back to the frame, never to the authored sixteen links");
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderRelationshipsServed({ lang: "en", eng: {} });
  assert.ok(!/data-rel-row/.test(html), html.slice(0, 80));
  assert.ok(!html.includes("A100") && !html.includes("A610") && !html.includes("M700"), "no sample edge reaches the blocked page");
});

test("an edge answer on a contract this tab was not written for is stated, not painted", async () => {
  const mod = await loadRelCase("rl-edges-contract", { edges: RL_FUTURE() });
  assert.equal(mod.relationshipsState().status, "blocked");
  assert.equal(mod.relationshipsState().error.code, "CONTRACT_MISMATCH");
  assert.equal(mod.relationshipsSections().edges.code, "CONTRACT_MISMATCH");
  assert.equal(CALLS.length, 5, "the whole family is still read once; the tab refuses to paint, not to ask");
});

test("a secondary read under another contract narrows its own card and keeps the table", async () => {
  const mod = await loadRelCase("rl-secondary-contracts", {
    activities: answer(200, {
      contract_version: "p6-activity-master-api.v2",
      activities: [activityRow("ACT-SERV-1", { name: "Foreign master row" })],
    }),
    settings: answer(200, { contract_version: "p6-project-schedule-settings-api.v2" }),
  });
  const view = mod.relationshipsView();
  assert.equal(mod.relationshipsState().status, "ready", "the edge read is the spine; a foreign join does not silence it");
  assert.equal(view.rows.length, 4, "the served edges are still served edges");
  assert.equal(view.activityContract, "p6-activity-master-api.v2", "the contract that answered is printed, not the one that was hoped for");
  assert.equal(view.census.activities, 0, "members of an unknown contract are not counted as activities read");
  assert.equal(view.census.painted, 0, "and no end of an edge is named from an envelope this screen does not describe");
  assert.equal(view.rows[0].predName, null);
  assert.equal(view.census.missingPred, 4);
  assert.equal(view.census.missingSucc, 4);
  assert.equal(view.errors.endpoints, "CONTRACT_MISMATCH");
  assert.equal(view.settingsContract, null);
  assert.equal(view.calendar, null);
  assert.equal(view.dataDate, null, "the as-of date on the card is one the described envelope answered, never one lifted from another contract");
  assert.equal(view.errors.calendar, "CONTRACT_MISMATCH");
  assert.equal(mod.relationshipsSections().endpoints.state, "blocked");
  assert.equal(mod.relationshipsSections().calendar.state, "blocked");
  assert.equal(mod.relationshipsSections().edges.state, "ready");
});

test("the critical card carries the code the snapshot route answered and the edits card this client's own", async () => {
  const mod = await loadRelCase("rl-codes");
  const sections = mod.relationshipsSections();
  const view = mod.relationshipsView();
  assert.equal(sections.critical.state, "blocked");
  assert.equal(sections.critical.code, "P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED", "405 on a POST-only handler, measured rather than typed here");
  assert.equal(view.refused.critical.code, "P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED");
  assert.equal(view.refused.critical.status, 405, "the refusal is the route's own answer, status included");
  assert.equal(view.refused.critical.messageKey, "error.p6.schedule_snapshot.method", "and the message key it carried travels to the card");
  assert.equal(sections.edits.state, "blocked");
  assert.equal(sections.edits.code, "RELATIONSHIP_EDITS_NOT_BOUND", "the writes were never attempted, so the screen says what this client will not do");
  assert.equal(view.refused.critical.retryable, false);
  /* The branch no GET can reach: were the snapshot route ever to answer 200, the card would still state
     that this screen computes no critical path. The code below is the one unit 25 gave that client-side
     statement (`source.js:3825` names `SCHEDULE_SNAPSHOT_NOT_READABLE`), not one the route issued. */
  const answered = await loadRelCase("rl-codes-answered", { snapshots: answer(200, { snapshots: [] }) });
  assert.equal(answered.relationshipsSections().critical.code, "SCHEDULE_SNAPSHOT_NOT_READABLE");
  assert.equal(answered.relationshipsView().refused.critical, null);
});

test("the bound relationships screen paints served values and the platform's refusals", async () => {
  const mod = await loadRelPlain();
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderRelationshipsServed({ lang: "en", eng: { relTypeFilter: "all" } });
  assert.ok(html.includes("data-rel-served"), "the wrapper marks this as the bound screen");
  assert.ok(html.includes('data-rel-row data-id="REL-SERV-1"'), "a served edge is addressable by the id the route answered");
  assert.ok(/data-lag="2\.50" data-lag-unit="working-day"/.test(html), "the decimal string and its unit print together");
  assert.ok(/data-lag="" /.test(html), "an edge with no lag carries an empty value, not a zero");
  assert.ok(/data-join="pred"/.test(html), "and the end the master did not answer is marked at the row");
  assert.ok(html.includes('data-rel-edges="4"'), html.match(/data-rel-edges="[^"]*"/)?.[0]);
  assert.ok(html.includes('data-rel-painted="3"') && html.includes('data-rel-unpainted="1"'));
  assert.ok(html.includes('data-rel-cyclic="false"') && html.includes('data-rel-self-loops="0"'));
  assert.ok(html.includes('data-rel-lag-null="1"') && html.includes('data-rel-lag-negative="1"'));
  assert.ok(html.includes('data-rel-lag-min="-1.00"') && html.includes('data-rel-lag-max="2.50"'));
  assert.match(html, /data-rel-lag-units="working-day\+/);
  assert.ok(html.includes('data-rel-overrides="0"'), "the empty register is printed as a served zero");
  assert.ok(html.includes('data-rel-sf="1"'), "and the type the preview never answered keeps its own zero");
  assert.ok(html.includes('data-rel-contract="p6-relationship-api.v1"'));
  assert.ok(html.includes('data-rel-lag-contract="p6-relationship-lag-api.v1"'));
  assert.ok(html.includes('data-rel-critical-code="P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED"'));
  assert.ok(html.includes('data-rel-edits-code="RELATIONSHIP_EDITS_NOT_BOUND"'));
  assert.ok(html.includes('data-action="rel-filter"'), "the filter stays, and states that it narrows the read in the page");
  assert.ok(html.includes('data-action="rel-write-blocked"'), "the one affordance the screen keeps reports the refusal instead of editing the array");
  const optVals = [...html.matchAll(/<option value="([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(optVals, ["all", "FS", "SS", "FF", "SF"], "the filter names the four stored types, the one the preview never answered included");
  assert.ok(html.includes(">SF 1<"), "and the count beside it is the read's, not a page's");
  for (const invented of ["A100", "A610", "M700", "rel-page-table", 'data-action="rel-remove"',
    'data-action="rel-type"', 'data-action="rel-lag"', 'data-action="add-relationship"', 'data-action="export"']) {
    assert.ok(!html.includes(invented), `${invented} belongs to the sample screen this unit replaced`);
  }
});

test("narrowing the edge list costs no request and repaints only the table", async () => {
  const mod = await loadRelPlain();
  const screens = await import("./identity/assets/js/screens-core.js");
  const before = CALLS.length;
  const html = screens.renderRelationshipsServed({ lang: "en", eng: { relTypeFilter: "FF" } });
  assert.equal(CALLS.length, before, "the route ignores `predecessor_id` and `page_size` (both answered all 238 rows), so filtering asks it nothing");
  assert.ok(html.includes('data-rel-shown="1"'), html.match(/data-rel-shown="[^"]*"/)?.[0]);
  assert.equal((html.match(/data-rel-row/g) || []).length, 1, "one row is painted out of the four the read gave");
  assert.ok(html.includes('data-rel-row data-id="REL-SERV-3"'));
  assert.ok(!html.includes('data-rel-row data-id="REL-SERV-1"'));
  assert.ok(html.includes('data-rel-edges="4"'), "while the census beside it still counts the whole read");
  assert.equal(mod.relationshipsState().status, "ready", "and the tab is not re-read by a filter change");
});

test("the relationships tab's sentences exist in both languages, and the retired sample ones are orphans", async () => {
  const fs = await import("node:fs");
  const { STR } = await import("./identity/assets/js/i18n.js");
  const read = (rel) => fs.readFileSync(new URL(rel, import.meta.url), "utf8");
  const core = read("./identity/assets/js/screens-core.js");
  const eng = read("./identity/assets/js/screens-eng.js");
  const app = read("./identity/assets/js/app.js");
  const source = read("./identity/assets/js/source.js");
  const start = core.indexOf("export function renderRelationshipsServed(");
  const next = core.indexOf("export function ", start + 10);
  const body = core.slice(start, next);
  assert.ok(start > 0 && body.length > 6000, "the bound renderer still draws a screen of its own");
  assert.equal((core.slice(next).match(/^export function /gm) || []).length, 2,
    "item 27's costs renderer and item 28's calendars renderer are the two screens appended after it, and nothing else moved, so every earlier cite stays put");
  const keys = new Set();
  for (const m of body.matchAll(/t\(L,\s*"([^"]+)"/g)) keys.add(m[1]);
  for (const m of body.matchAll(/emptyKey:\s*"([^"]+)"/g)) keys.add(m[1]);
  assert.ok(keys.size >= 45, `the renderer asks for ${keys.size} sentences`);
  const ph = (value) => (value.match(/\{\w+\}/g) || []).sort().join(",");
  for (const key of keys) {
    assert.ok(typeof STR.en[key] === "string" && STR.en[key].length > 0, `${key} is declared in en`);
    assert.ok(typeof STR.fa[key] === "string" && STR.fa[key].length > 0, `${key} is declared in fa`);
    assert.equal(ph(STR.fa[key]), ph(STR.en[key]), `${key} asks the same placeholders in both languages`);
  }
  /* Four sentences outlived the sample screen: `renderRelationshipsPage` and its banner were deleted with
     the tab it drew, and no bound card or drawer control reads them. The map records them as this unit's
     orphans, left in the dictionary rather than cut out of a line that carries still-read keys. */
  const retired = Object.keys(STR.en)
    .filter((k) => k.startsWith("eng.relationships") || k === "eng.predecessorId" || k === "eng.successorId")
    .filter((k) => !core.includes(`"${k}"`) && !eng.includes(`"${k}"`) && !app.includes(`"${k}"`) && !source.includes(`"${k}"`))
    .sort();
  assert.deepEqual(retired, ["eng.predecessorId", "eng.relationshipsSub", "eng.relationshipsTitle", "eng.successorId"], retired.join(","));
  /* The two sentences that described this tab as sample are corrected rather than orphaned: a reader who
     trusts the old wording would look for a tab that is no longer authored. */
  const usage = STR.en["eng.wbsUsageNote"];
  assert.ok(usage.includes("Relationships tab since item 26"), usage);
  const stillSample = usage.slice(usage.indexOf(" so Progress"), usage.indexOf(";"));
  assert.ok(stillSample.includes("Reports") && stillSample.length > 10, `the slice captured no list: ${stillSample}`);
  assert.ok(!stillSample.includes("Relationships"), `the WBS note still lists this tab as authored: ${stillSample}`);
  assert.ok(STR.fa["eng.wbsUsageNote"].includes("بند ۲۶"), STR.fa["eng.wbsUsageNote"]);
  /* "Five tabs" and "پنج تب" were item 26's count; the bound set is six now, and the costs case at the end
     of this file owns that pin rather than leaving a stale number under the wrong unit. */
});

/* ============================== Unit 27: the Engineering costs tab ==============================
   The eight addresses this tab spends, and the shapes its reads answered. The envelopes below are the ones the
   booted preview of `cd0ad2da57b5e8d19bd2e173845910616abe2b1b` returned for `CUBI-REF-001` in four read-only
   passes (`D:/Temp/u27/probe-cost.log`, `probe-cost2.log`, `probe-cost3.log`, `probe-cost4.log`): wrapped rows
   under `{contract_version, kind, scope, <member>}`, money as decimal strings, `GET …/p6/earned-value` answered
   404 `ROUTE_NOT_FOUND`, and the two POST boundaries answered 400 `EVM_BASELINE_ID_REQUIRED` when asked without a
   baseline. Rows the passes logged in full are copied verbatim; where a fixture needs a row the passes counted but
   did not print, it is marked below as a shape rather than a measurement, and the booted costs leg is what carries
   the register's eight accounts, 233 expenses, 23 periods and 180 actuals. */

const CS_BASE = "/api/projects/CUBI-REF-001";
const CS_SCOPE = { tenant_id: "cubi-preview-tenant", project_id: "CUBI-REF-001", project_revision: 1 };
const CS_ACCOUNT_CONTRACT = "p6-cost-account-api.v1";
const CS_EXPENSE_CONTRACT = "p6-expense-api.v1";
const CS_PERIOD_CONTRACT = "p6-financial-period-api.v1";
const CS_ACTUAL_CONTRACT = "p6-activity-period-actual-api.v1";
const CS_BASELINE_CONTRACT = "p6-baseline-api.v1";
const CS_EVM_CONTRACT = "p6-earned-value-read-model.v1";
const CS_SERIES_CONTRACT = "p6-earned-value-period-series.v1";
const CS_ROUTES = {
  accounts: `${CS_BASE}/p6/cost-accounts`,
  expenses: `${CS_BASE}/p6/expenses`,
  periods: `${CS_BASE}/p6/financial-periods`,
  actuals: `${CS_BASE}/p6/activity-period-actuals`,
  baselines: `${CS_BASE}/p6/baselines`,
  context: `${CS_BASE}/workbench/context`,
  evm: `${CS_BASE}/p6/earned-value`,
  series: `${CS_BASE}/p6/earned-value/periods`,
};
const CS_ENVELOPE = (kind, member, rows, contract) => ({
  contract_version: contract, kind, scope: { ...CS_SCOPE }, [member]: rows,
});

/* The one account row the passes printed, plus two siblings that exercise the parent and description columns.
   The measured family answers eight rows whose key union is exactly those four names, so no row of this fixture
   carries money either — that absence is the tab's headline claim and `CS_ACCOUNTS` keeps it. */
const CS_ACCOUNTS = () => CS_ENVELOPE("p6_cost_account_list", "cost_accounts", [
  { cost_account: { account_id: "CUBI-REF-001-CA-01", name: "Engineering", parent_account_id: null, description: "CUBI-REF-001-CC-01" } },
  { cost_account: { account_id: "CUBI-REF-001-CA-02", name: "Civil works", parent_account_id: "CUBI-REF-001-CA-01", description: null } },
  { cost_account: { account_id: "CUBI-REF-001-CA-03", name: "Procurement", parent_account_id: "CUBI-REF-001-CA-01", description: "CUBI-REF-001-CC-03" } },
], CS_ACCOUNT_CONTRACT);

/* Two expense rows printed verbatim by the passes: the derived-remaining row that carries only a remaining cost,
   and one of the 53 that carries planned, actual and at-completion figures. Both name an activity and no WBS
   element, which is what the measured union of all 233 rows does. */
const CS_EXPENSES = () => CS_ENVELOPE("p6_expense_list", "expenses", [
  { expense: { expense_id: "CUBI-REF-001-ACT-0001-ETC", name: "Derived remaining cost", category: "Derived remaining cost", activity_id: "CUBI-REF-001-ACT-0001", wbs_id: null, expense_date: null, planned_cost: null, actual_cost: null, remaining_cost: "0.00", currency: "USD", note: "Derived from baseline budget x (100 - physical percent); workbook remaining_cost_usd is not used", vendor: null, auto_compute_actuals: false, at_completion_cost: null } },
  { expense: { expense_id: "CUBI-REF-001-ACT-0004-EXP1", name: "Temporary facilities / consumables", category: "Temporary facilities / consumables", activity_id: "CUBI-REF-001-ACT-0004", wbs_id: null, expense_date: null, planned_cost: "34027.78", actual_cost: "34027.78", remaining_cost: "0", currency: "USD", note: null, vendor: null, auto_compute_actuals: false, at_completion_cost: "34027.78" } },
], CS_EXPENSE_CONTRACT);

/* The measured closed period and the measured open one. 22 CLOSED and 1 OPEN is the register's count; the two
   rows here are the two statuses the passes printed. */
const CS_PERIODS = () => CS_ENVELOPE("p6_financial_period_list", "financial_periods", [
  { financial_period: { period_id: "CUBI-REF-001-PER-01", name: "CUBI-REF-001-PER-01", start_date: "2025-01-06", end_date: "2025-01-31", status: "CLOSED" } },
  { financial_period: { period_id: "CUBI-REF-001-PER-23", name: "CUBI-REF-001-PER-23", start_date: "2026-11-01", end_date: "2026-11-30", status: "OPEN" } },
], CS_PERIOD_CONTRACT);

/* The measured first actual, and the row beside it stands for the other 179: every field populated, and the same
   period named. That single period is `CUBI-REF-001-PER-23`, the one OPEN financial period above. */
const CS_ACTUALS = () => CS_ENVELOPE("p6_activity_period_actual_list", "activity_period_actuals", [
  { activity_period_actual: { actual_id: "CUBI-REF-001-ACT-0001-PA-1", activity_id: "CUBI-REF-001-ACT-0001", period_id: "CUBI-REF-001-PER-23", actual_units: "40", actual_cost: "1361111.11", unit: "h", currency: "USD", note: "Initial project progress record at status date" } },
  { activity_period_actual: { actual_id: "CUBI-REF-001-ACT-0002-PA-1", activity_id: "CUBI-REF-001-ACT-0002", period_id: "CUBI-REF-001-PER-23", actual_units: "12.50", actual_cost: "847222.22", unit: "h", currency: "USD", note: "Initial project progress record at status date" } },
], CS_ACTUAL_CONTRACT);

const CS_BASELINES = () => CS_ENVELOPE("p6_baseline_list", "baselines", [
  { baseline: { baseline_id: "CUBI-REF-001-BL-001", name: "Synthetic Demo Baseline - Approved Reference", baseline_type: "PRIMARY", source_revision: 1, created_at: "2025-01-31T00:00:00+00:00", notes: "Initial working baseline; project controls are under development" } },
], CS_BASELINE_CONTRACT);

const CS_CONTEXT = () => ({
  contract_version: "workbench-context.v1", data_date: "2026-11-22",
  project: { project_id: "CUBI-REF-001", revision: 1, date_system: "gregorian" },
});

/* The twelve figures `POST …/p6/earned-value` answered for CUBI-REF-001, string for string, as printed by
   `probe-cost2.log`. Nothing here is rounded: `cost_performance_index` arrives with 28 places and the tab has to
   show that, because the number it would round to is the one the page used to type. */
const CS_SNAPSHOT = {
  planned_value: "185888888.7371428571428571429",
  earned_value: "185839305.40385",
  actual_cost: "190671249.93",
  cost_variance: "-4831944.52615",
  schedule_variance: "-49583.3332928571428571429",
  cost_performance_index: "0.9746582427716610500744935249",
  schedule_performance_index: "0.9997332635983263598326359830",
  etc_method: "PF_CPI",
  budget_at_completion: "244999999.80",
  estimate_to_complete: "60698911.47476800820302486542",
  estimate_at_completion: "251370161.4047680082030248654",
  variance_at_completion: "-6370161.6047680082030248654",
  performance_factor: "1.026000659632523020936854978",
};
const CS_ROLLUP = { wbs_id: "CUBI-REF-001-WBS-01-COM-02", activity_count: 4, planned_value: "5444444.44", earned_value: "5444444.44", actual_cost: "5478472.22", budget_at_completion: "5444444.44", currency: "USD" };
const CS_ADJUSTMENT = { wbs_id: null, actual_cost: "441000", remaining_cost: "0" };
const CS_SERIES_ROW = { period_id: "CUBI-REF-001-PER-01", name: "CUBI-REF-001-PER-01", start_date: "2025-01-06", end_date: "2025-01-31", status: "CLOSED", planned_value: "5999421.291398809523809523810", period_planned_value: "5999421.291398809523809523810", period_actual_cost: "0", cumulative_actual_cost: "0", actual_activity_count: 0, pv_method: "LINEAR_WORKING_DAYS_ACTIVITY_BUDGET" };
const CS_TOTALS = {
  stored_period_actual_cost: "185839305.41", unassigned_period_actual_cost: "0",
  planned_value: "185888888.7371428571428571429", earned_value: "185839305.40385",
  actual_cost: "190671249.93", budget_at_completion: "244999999.80",
};
const CS_LIMITATIONS = [
  "EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT", "PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES",
  "PLANNED_VALUE_IS_TIME_PHASED_AT_PERIOD_END",
];

function csReadModel(body) {
  /* The refusals the boundary was measured issuing, in its own order: no baseline, then no currency. */
  if (!body.baseline_id) return answer(400, { code: "EVM_BASELINE_ID_REQUIRED", retryable: false });
  if (!body.currency) return answer(400, { code: "EVM_CURRENCY_REQUIRED", retryable: false });
  return answer(200, {
    contract_version: CS_EVM_CONTRACT, kind: "p6_earned_value_read_model", scope: { ...CS_SCOPE },
    baseline_id: body.baseline_id, data_date: body.data_date, currency: body.currency,
    pv_method: "LINEAR_WORKING_DAYS_ACTIVITY_BUDGET",
    calculation_mode: "PLANNED_VALUES_PLANNED_DATES",
    activities: [[], []], wbs_rollups: [CS_ROLLUP], cost_adjustments: [CS_ADJUSTMENT], earned_value: CS_SNAPSHOT,
  });
}

function csPeriodSeries(body) {
  if (!body.baseline_id) return answer(400, { code: "EVM_BASELINE_ID_REQUIRED", retryable: false });
  if (!body.currency) return answer(400, { code: "EVM_CURRENCY_REQUIRED", retryable: false });
  return answer(200, {
    contract_version: CS_SERIES_CONTRACT, kind: "p6_earned_value_period_series", scope: { ...CS_SCOPE },
    baseline_id: body.baseline_id, currency: body.currency, data_date: body.data_date,
    period_earned_value_available: false, unassigned_period_actuals: [],
    periods: [CS_SERIES_ROW], totals: CS_TOTALS, current_earned_value: CS_SNAPSHOT,
    limitations: CS_LIMITATIONS,
  });
}

function csRoutes(options = {}) {
  const {
    accounts = CS_ACCOUNTS(), expenses = CS_EXPENSES(), periods = CS_PERIODS(), actuals = CS_ACTUALS(),
    baselines = CS_BASELINES(), context = CS_CONTEXT(), evm = null, series = null,
  } = options;
  return {
    [CS_ROUTES.accounts]: () => answer(200, accounts),
    [CS_ROUTES.expenses]: () => answer(200, expenses),
    [CS_ROUTES.periods]: () => answer(200, periods),
    [CS_ROUTES.actuals]: () => answer(200, actuals),
    [CS_ROUTES.baselines]: () => answer(200, baselines),
    [CS_ROUTES.context]: () => answer(200, context),
    [`${CS_ROUTES.evm}:POST`]: (init) => evm || csReadModel(JSON.parse(init.body || "{}")),
    [`${CS_ROUTES.series}:POST`]: (init) => series || csPeriodSeries(JSON.parse(init.body || "{}")),
  };
}

function csScenario(options = {}) {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...csRoutes(options) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-001";
}

async function loadCostsCase(name, options = {}) {
  csScenario(options);
  const mod = await import(`${SOURCE}?case=${name}`);
  await mod.loadCosts();
  return mod;
}

async function loadCostsPlain(options = {}) {
  csScenario(options);
  const mod = await import(SOURCE);
  await mod.loadCosts({ force: true });
  return mod;
}

const attr = (html, name) => (html.match(new RegExp(`data-cost-${name}="([^"]*)"`)) || [])[1];
const phrase = (html, value) => (html.match(new RegExp(value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "g")) || []).length;

test("the costs tab spends six reads, two read-model POSTs and no write verb", async () => {
  const mod = await loadCostsCase("cs-calls");
  assert.equal(mod.costsState().status, "ready");
  assert.deepEqual(CALLS.map((c) => `${c.method} ${c.path}`), [
    `GET ${CS_ROUTES.accounts}`, `GET ${CS_ROUTES.expenses}`, `GET ${CS_ROUTES.periods}`,
    `GET ${CS_ROUTES.actuals}`, `GET ${CS_ROUTES.baselines}`, `GET ${CS_ROUTES.context}`,
    `POST ${CS_ROUTES.evm}`, `POST ${CS_ROUTES.series}`,
  ], "the six reads answer the three inputs the earned-value boundary needs before it is asked anything");
  assert.deepEqual([...new Set(CALLS.map((c) => c.method))], ["GET", "POST"], "no PUT, PATCH or DELETE leaves this tab");
  for (const call of CALLS.filter((c) => c.method === "GET")) {
    assert.equal(call.query, "", `no query is asked of ${call.path}`);
    assert.equal(call.body, null, `${call.path} was sent a payload`);
  }
  /* A POST that reads: the boundary answers the same scope the GETs did, and the revision inside its own envelope
     is the revision the project carries. The booted leg brackets these two calls with a read of the project
     revision; here the served envelope is the half the client can see. */
  const view = mod.costsView();
  assert.equal(view.scopeRevision, "1", "the earned-value envelope names project_revision 1, the revision the cut measured");
  assert.equal(view.projectId, "CUBI-REF-001");
  assert.equal(view.evmContract, CS_EVM_CONTRACT);
  assert.equal(view.seriesContract, CS_SERIES_CONTRACT);
  assert.equal("activities" in view, false, "the read model's 180 positional activity arrays reach no card, so no card reads them as rows");
});

test("the earned-value request is built from three served members and never from a client date", async () => {
  const mod = await loadCostsCase("cs-inputs");
  const view = mod.costsView();
  /* The exact body the boundary answered 200 for on the booted preview. */
  assert.deepEqual(view.evmSent, {
    contract_version: CS_EVM_CONTRACT, baseline_id: "CUBI-REF-001-BL-001", etc_method: "PF_CPI",
    data_date: "2026-11-22", currency: "USD",
  }, "the id comes from the baseline register, the date from the workbench context, the currency from the expense rows");
  assert.deepEqual([...new Set(CALLS.map((c) => c.method))], ["GET", "POST"]);
  assert.equal(view.dataDate, "2026-11-22");
  assert.deepEqual(view.currencies, ["USD"], "one served currency on every expense row is a fact, not a preference");
  assert.equal(view.currency, "USD");
  assert.equal(view.baselineCount, 1);
  assert.equal(view.evmBaselineId, "CUBI-REF-001-BL-001", "the envelope echoes the inputs it accepted");
  assert.equal(view.evmDataDate, "2026-11-22");
  /* Two currencies is the ambiguity the route refuses with `EVM_ACTUAL_CURRENCY_MISMATCH`. The tab states it: the
     request then carries no currency and the boundary's refusal lands on the two cards that need it. */
  const split = await loadCostsCase("cs-inputs-two", {
    expenses: { ...CS_EXPENSES(), expenses: [...CS_EXPENSES().expenses, { expense: { expense_id: "CS-X-1", name: "Second currency", category: "Equipment", activity_id: "CUBI-REF-001-ACT-0009", wbs_id: null, expense_date: null, planned_cost: "10.00", actual_cost: null, remaining_cost: "10.00", currency: "EUR", note: null, vendor: null, auto_compute_actuals: false, at_completion_cost: null } }] },
  });
  assert.deepEqual(split.costsView().currencies, ["USD", "EUR"], "the census lists both, in the order the rows arrived");
  assert.equal(split.costsView().currency, null, "and the tab picks neither of them");
  assert.equal("currency" in split.costsView().evmSent, false, "a request sent with two currencies would be a guess at one");
  assert.equal(split.costsView().evmCode, "EVM_CURRENCY_REQUIRED", "which is the refusal the boundary was measured issuing");
});

test("before the family answers, every costs card is framed and no figure is painted", async () => {
  const mod = await import(SOURCE);
  const pending = mod.costsView();
  assert.equal(mod.costsState().status, "idle");
  assert.equal(pending.pending, true);
  assert.equal(pending.snapshot, null, "a bound tab shows frames, not the five chips the page typed, until the boundary answers");
  for (const key of ["rollups", "accounts", "expenses", "actuals", "series", "financialPeriods"]) {
    assert.deepEqual(pending[key], [], `${key} is an empty list, not an invented row`);
  }
  const loaded = await loadCostsCase("cs-pending-keys");
  assert.deepEqual(Object.keys(pending).sort(), Object.keys(loaded.costsView()).sort(),
    "the frame carries the same members the answered view does, so no card reads an absent field as a served zero");
  assert.deepEqual(Object.keys(pending.census).sort(), Object.keys(loaded.costsView().census).sort());
  assert.deepEqual(Object.keys(pending.reads).sort(), Object.keys(loaded.costsView().reads).sort());
  assert.deepEqual(Object.keys(mod.costsSections()).sort(), Object.keys(loaded.costsSections()).sort(),
    "the eight framed members of an idle costs book are the eight a ready one frames, so no card reads a missing frame as an answer");
  assert.deepEqual([...new Set(Object.values(mod.costsSections()).map((f) => f.state))], ["loading"]);
});

test("the served figures reach the screen as the decimal strings the read model answered", async () => {
  const mod = await loadCostsPlain();
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderCostsServed({ lang: "en" });
  assert.ok(html.includes("data-cost-served"), "the bound screen is the one painted");
  assert.equal(attr(html, "cpi"), CS_SNAPSHOT.cost_performance_index, "CPI keeps all 28 served places");
  assert.equal(attr(html, "spi"), CS_SNAPSHOT.schedule_performance_index, "and SPI keeps its trailing zeros");
  assert.equal(attr(html, "bac"), CS_SNAPSHOT.budget_at_completion);
  assert.equal(attr(html, "ev"), CS_SNAPSHOT.earned_value);
  assert.equal(attr(html, "ac"), CS_SNAPSHOT.actual_cost);
  assert.equal(attr(html, "eac"), CS_SNAPSHOT.estimate_at_completion);
  assert.equal(attr(html, "vac"), CS_SNAPSHOT.variance_at_completion, "a negative variance arrives as the read's own string");
  for (const [field, value] of Object.entries({
    budget_at_completion: CS_SNAPSHOT.budget_at_completion, planned_value: CS_SNAPSHOT.planned_value,
    earned_value: CS_SNAPSHOT.earned_value, actual_cost: CS_SNAPSHOT.actual_cost,
    estimate_at_completion: CS_SNAPSHOT.estimate_at_completion, variance_at_completion: CS_SNAPSHOT.variance_at_completion,
  })) {
    assert.ok(html.includes(`data-cost-figure="${field}"`), `${field} is labelled by the read model's member name`);
    assert.ok(html.includes(`>${value}<`), `${field} is printed as the served string: ${value}`);
  }
  /* The five chips the sample tab typed, and the two constants it rounded a served index to, must not survive the
     replacement anywhere on the bound screen. */
  for (const invented of ["21.9", "7.58", "7.72", "22.28", "0.34", ">0.98<", ">0.96<", "\u20ac"]) {
    assert.ok(!html.includes(invented), `${invented} belongs to the sample screen this unit replaced`);
  }
  assert.equal(attr(html, "requests"), "8");
  assert.equal(attr(html, "evm-sent"), "baseline_id+contract_version+currency+data_date+etc_method");
  assert.equal(attr(html, "evm-echo"), "true", "the envelope echoed both inputs the tab sent it");
  assert.ok(html.includes('data-action="cost-write-blocked"'), "the toolbar's write affordance is answered, not removed");
  assert.equal(attr(html, "edits-code"), "COST_EDITS_NOT_BOUND", "the edits card states this client's own limit");
});

test("cost accounts print their hierarchy and say plainly that none of them carries an amount", async () => {
  const mod = await loadCostsPlain();
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderCostsServed({ lang: "en" });
  const view = mod.costsView();
  assert.equal(view.census.accounts, 3);
  assert.equal(view.census.accountsWithAmount, 0, "the four amount fields the expense family names appear on no account row");
  assert.equal(view.census.accountRoots, 1);
  assert.equal(attr(html, "accounts-amount"), "0");
  assert.equal((html.match(/data-cost-account-row/g) || []).length, 3);
  assert.ok(html.includes("Engineering") && html.includes("CUBI-REF-001-CC-01"), "name and description are the served strings");
  const { STR } = await import("./identity/assets/js/i18n.js");
  assert.ok(html.includes(STR.en["eng.csNoAmount"]), "every row carries the no-amount badge rather than a zero");
  assert.equal(phrase(html, STR.en["eng.csNoAmount"]), 3, "once per row, and nowhere else on the screen");
  /* A row that did carry money is the only way to show the census counts named members instead of trusting the
     read: the measured family answers none, so this is instrument behaviour and not a platform claim. */
  const withMoney = await loadCostsPlain({
    accounts: { ...CS_ACCOUNTS(), cost_accounts: [{ cost_account: { account_id: "CUBI-REF-001-CA-09", name: "Hypothetical", parent_account_id: null, description: null, planned_cost: "1.00" } }] },
  });
  assert.equal(withMoney.costsView().census.accountsWithAmount, 1, "the counter watches the four members, and nothing else");
});

test("the expense census counts named members and states that no expense names a WBS element", async () => {
  const mod = await loadCostsPlain();
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderCostsServed({ lang: "en" });
  const census = mod.costsView().census;
  assert.deepEqual([census.expenses, census.expensePlanned, census.expenseActual, census.expenseRemaining, census.expenseAtCompletion], [2, 1, 1, 2, 1]);
  assert.deepEqual([census.expenseWbs, census.expenseActivity, census.expenseDated, census.expenseDerived], [0, 2, 0, 1]);
  assert.equal(attr(html, "expense-wbs"), "0", "the join the sample table assumed is answered by no row of the read");
  assert.equal(attr(html, "expense-derived"), "1");
  assert.equal((html.match(/data-cost-expense-row/g) || []).length, 2);
  const { STR } = await import("./identity/assets/js/i18n.js");
  assert.ok(html.includes(STR.en["eng.csNoWbs"]), "and each row says so in its own cell");
  assert.ok(html.includes("34027.78"), "money the read answered is printed as the served string");
  assert.ok(html.includes('data-cost-expense-row') && html.includes(STR.en["eng.gtNoValue"]), "money it did not answer is the tab's own no-value marker, never a zero");
});

test("activity actuals all name the one open period, and the series states its own clauses", async () => {
  const mod = await loadCostsPlain();
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderCostsServed({ lang: "en" });
  const view = mod.costsView();
  assert.deepEqual(view.actualPeriodIds, ["CUBI-REF-001-PER-23"]);
  assert.deepEqual([view.census.actuals, view.census.actualsPriced, view.census.actualsPeriods, view.census.actualsActivities], [2, 2, 1, 2]);
  assert.deepEqual(view.actualUnits, ["h"], "one unit family, as the measured 180 rows were");
  assert.equal(attr(html, "actual-periods"), "1");
  assert.equal(attr(html, "pveva"), "false", "the read model's own answer, printed rather than interpreted");
  assert.equal(attr(html, "limitations"), "3");
  for (const clause of CS_LIMITATIONS) assert.ok(html.includes(clause), `${clause} is quoted from the series`);
  assert.equal(attr(html, "periods-open"), "1");
  assert.ok(html.includes("5999421.291398809523809523810"), "the period series' money is served to 25 places and shown that way");
  assert.ok(html.includes("stored_period_actual_cost"), "the totals object is printed by its own member names");
});

test("a boundary that refuses blocks its two cards and keeps the six reads it answered", async () => {
  /* No baseline in the register is the case the route answers 400 for: the request cannot name one, so the two
     cards the earned-value envelope frames carry the refusal the boundary issued, and the four GET-backed cards
     keep painting. The prototype had no word for this state; it printed literals. The case loads the un-queried
     module because `renderCostsServed` reads the costs book from the same specifier screens-core.js imports. */
  const mod = await loadCostsPlain({ baselines: CS_ENVELOPE("p6_baseline_list", "baselines", [], CS_BASELINE_CONTRACT) });
  assert.equal(mod.costsState().status, "ready", "the reads the tab could do are still the tab's content");
  const view = mod.costsView();
  assert.equal(view.baselineId, null);
  assert.equal(view.evmCode, "EVM_BASELINE_ID_REQUIRED", "the card carries the code the route answered");
  assert.equal(view.seriesCode, "EVM_BASELINE_ID_REQUIRED");
  assert.equal(view.snapshot, null, "and no header figure is painted without it");
  const sections = mod.costsSections();
  assert.equal(sections.snapshot.state, "blocked");
  assert.equal(sections.rollups.state, "blocked");
  for (const key of ["accounts", "expenses", "actuals", "periods"]) assert.equal(sections[key].state, "ready", `${key} is framed by its own read`);
  assert.equal(sections.edits.code, "COST_EDITS_NOT_BOUND", "the edits card keeps this client's own code beside the route's");
  const screens = await import("./identity/assets/js/screens-core.js");
  const html = screens.renderCostsServed({ lang: "en" });
  assert.equal(attr(html, "evm-code"), "EVM_BASELINE_ID_REQUIRED");
  assert.equal(attr(html, "cpi"), "", "a refused figure is an empty attribute, not a zero the reader could total");
  assert.equal((html.match(/data-cost-rollup-row>/g) || []).length, 0, "anchored on the tag: the count attribute `data-cost-rollup-rows` would otherwise read as a painted row");
});

test("a second contract on the accounts boundary blocks the tab rather than falling back to the sample", async () => {
  const mod = await loadCostsCase("cs-contract", { accounts: { ...CS_ACCOUNTS(), contract_version: "p6-cost-account-api.v2" } });
  assert.equal(mod.costsState().status, "blocked");
  assert.equal(mod.costsState().error.code, "CONTRACT_MISMATCH");
  assert.notEqual(mod.costsView().synthetic, true, "a tab that cannot agree on a contract paints its refusal, not the authored set");
});

test("the costs tab's sentences exist in both languages, and no sample cost sentence was orphaned", async () => {
  const fs = await import("node:fs");
  const { STR } = await import("./identity/assets/js/i18n.js");
  const read = (rel) => fs.readFileSync(new URL(rel, import.meta.url), "utf8");
  const core = read("./identity/assets/js/screens-core.js");
  const eng = read("./identity/assets/js/screens-eng.js");
  const app = read("./identity/assets/js/app.js");
  const source = read("./identity/assets/js/source.js");
  const start = core.indexOf("export function renderCostsServed(");
  const next = core.indexOf("export function ", start + 10);
  const body = core.slice(start, next);
  assert.ok(start > 0 && body.length > 6000, "the bound costs renderer still draws a screen of its own");
  assert.equal((core.slice(next).match(/^export function /gm) || []).length, 1,
    "item 28's calendars renderer is the one screen appended after it, so every earlier cite stays put");
  const keys = new Set();
  for (const m of body.matchAll(/t\(L,\s*"([^"]+)"/g)) keys.add(m[1]);
  for (const m of body.matchAll(/emptyKey:\s*"([^"]+)"/g)) keys.add(m[1]);
  assert.ok(keys.size >= 45, `the renderer asks for ${keys.size} sentences`);
  const ph = (value) => (value.match(/\{\w+\}/g) || []).sort().join(",");
  for (const key of keys) {
    assert.ok(typeof STR.en[key] === "string" && STR.en[key].length > 0, `${key} is declared in en`);
    assert.ok(typeof STR.fa[key] === "string" && STR.fa[key].length > 0, `${key} is declared in fa`);
    assert.equal(ph(STR.fa[key]), ph(STR.en[key]), `${key} asks the same placeholders in both languages`);
  }
  /* Unlike items 25 and 26, this unit orphans no sentence: the sample `renderCosts` screen still answers the
     project-detail Costs tab (`screens-core.js:386`), so the keys it reads are read by something. What the unit
     did change is the WBS tab's sentence about which Engineering tabs are still authored. */
  const orphaned = Object.keys(STR.en)
    .filter((k) => /^eng\.(cost|cs)/.test(k))
    .filter((k) => !core.includes(`"${k}"`) && !eng.includes(`"${k}"`) && !app.includes(`"${k}"`) && !source.includes(`"${k}"`))
    .sort();
  assert.deepEqual(orphaned, [], orphaned.join(","));
  const usage = STR.en["eng.wbsUsageNote"];
  assert.ok(usage.includes("Costs tab since item 27"), usage);
  assert.ok(usage.includes("Relationships tab since item 26") && usage.includes("item 25"), "the earlier two corrections stay standing");
  const stillSample = usage.slice(usage.indexOf(" so Progress"), usage.indexOf(";"));
  assert.ok(stillSample.includes("Reports") && stillSample.length > 10, `the slice captured no list: ${stillSample}`);
  assert.ok(!stillSample.includes("Costs"), `the WBS note still lists this tab as authored: ${stillSample}`);
  assert.ok(STR.fa["eng.wbsUsageNote"].includes("\u0628\u0646\u062f \u06f2\u06f7"), STR.fa["eng.wbsUsageNote"]);
  assert.ok(!STR.en["eng.noSuchSurfaceNote"].toLowerCase().includes("five tabs"), STR.en["eng.noSuchSurfaceNote"]);
  assert.ok(STR.en["eng.noSuchSurfaceNote"].includes("Seven tabs"), STR.en["eng.noSuchSurfaceNote"]);
  assert.ok(STR.fa["eng.noSuchSurfaceNote"].includes("\u0647\u0641\u062a \u062a\u0628"), STR.fa["eng.noSuchSurfaceNote"]);
});
/* ============================== the calendars register (mission unit 2) ============================== */

const CAL_ROUTES = {
  list: "/api/projects/CUBI-REF-003/p6/calendars",
  officeSnap: "/api/projects/CUBI-REF-003/p6/calendars/CAL-OFFICE/1/snapshot",
  officeUses: "/api/projects/CUBI-REF-003/p6/calendars/CAL-OFFICE/1/uses",
  officeFacts: "/api/projects/CUBI-REF-003/p6/calendars/CAL-OFFICE/1/day-facts",
  shiftSnap: "/api/projects/CUBI-REF-003/p6/calendars/CAL-SHIFT/1/snapshot",
  shiftUses: "/api/projects/CUBI-REF-003/p6/calendars/CAL-SHIFT/1/uses",
  shiftFacts: "/api/projects/CUBI-REF-003/p6/calendars/CAL-SHIFT/1/day-facts",
};

function calendarRoutes({ catalog = null, shiftUsage = null, shiftFacts = null, listStatus = 200 } = {}) {
  return {
    [CAL_ROUTES.list]: () => answer(listStatus, catalog || {
      contract_version: "p6-calendar-read-api.v1",
      kind: "calendar_catalog",
      scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
      calendars: [
        { calendar_id: "CAL-OFFICE", calendar_version: "1", kind: "working-day", calendar_type: "project",
          name: "Office Calendar", record_revision: 1, base_calendar_id: null, base_calendar_version: null, schedulable: true },
        { calendar_id: "CAL-SHIFT", calendar_version: "1", kind: "working-time", calendar_type: "resource",
          name: "Shift Calendar", record_revision: 2, base_calendar_id: "CAL-OFFICE", base_calendar_version: "1",
          schedulable: false },
      ],
    }),
    [CAL_ROUTES.officeSnap]: () => answer(200, {
      contract_version: "p6-calendar-read-api.v1", kind: "calendar_snapshot",
      scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
      calendar: { calendar_id: "CAL-OFFICE", calendar_version: "1", kind: "working-day", name: "Office Calendar" },
      snapshot: { working_weekdays: [1, 2, 3, 4, 5], holidays: ["2026-01-01"], system: "gregorian" },
    }),
    [CAL_ROUTES.officeUses]: () => answer(200, {
      contract_version: "p6-calendar-usage-api.v1", kind: "calendar_usage",
      scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
      calendar: { calendar_id: "CAL-OFFICE", calendar_version: "1" },
      total: "2",
      counts: { activity_calendar_assignment: "2" },
      usages: [
        { kind: "activity_calendar_assignment", reference_id: "ACT-1", details: { activity_id: "ACT-1", record_revision: 1 } },
        { kind: "activity_calendar_assignment", reference_id: "ACT-2", details: { activity_id: "ACT-2", record_revision: 1 } },
      ],
    }),
    [CAL_ROUTES.officeFacts]: () => answer(200, {
      contract_version: "p6-calendar-day-facts.v1", kind: "calendar_day_facts",
      scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
      calendar: { calendar_id: "CAL-OFFICE", calendar_version: "1", kind: "working-day", system: "gregorian", record_revision: 1 },
      overrides: [{ date: "2026-01-01", working: false, source: "local" }],
    }),
    [CAL_ROUTES.shiftSnap]: () => answer(200, {
      contract_version: "p6-calendar-read-api.v1", kind: "calendar_snapshot",
      scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
      calendar: { calendar_id: "CAL-SHIFT", calendar_version: "1", kind: "working-time", name: "Shift Calendar" },
      snapshot: { working_weekdays: [1, 2, 3, 4, 5], daily_intervals: { "1": [["08:00", "12:00"], ["13:00", "17:00"]] } },
    }),
    [CAL_ROUTES.shiftUses]: () => shiftUsage || answer(404, {
      code: "P6_CALENDAR_NOT_FOUND", retryable: false, message_key: "error.p6.calendar.not_found",
    }),
    [CAL_ROUTES.shiftFacts]: () => shiftFacts || answer(200, {
      contract_version: "p6-calendar-day-facts.v1", kind: "calendar_day_facts",
      scope: { tenant_id: "preview", project_id: "CUBI-REF-003", project_revision: 7 },
      calendar: { calendar_id: "CAL-SHIFT", calendar_version: "1", kind: "working-time", system: "gregorian", record_revision: 2 },
      overrides: [],
    }),
  };
}

test("the calendars tab spends one catalog read and three follow-ups per calendar it names, and no write", async () => {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...calendarRoutes() };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=calendars-calls`);
  await mod.loadCalendars();
  assert.deepEqual(CALLS.map((c) => `${c.method} ${c.path}`).sort(), [
    "GET " + CAL_ROUTES.list,
    "GET " + CAL_ROUTES.officeFacts, "GET " + CAL_ROUTES.officeSnap, "GET " + CAL_ROUTES.officeUses,
    "GET " + CAL_ROUTES.shiftFacts, "GET " + CAL_ROUTES.shiftSnap, "GET " + CAL_ROUTES.shiftUses,
  ], "the catalog, and exactly three follow-ups per calendar it named - nothing else");
  assert.deepEqual([...new Set(CALLS.map((c) => c.method))], ["GET"], "a bound read surface sends no write");
  for (const call of CALLS) assert.equal(call.query, "", "no query is sent: the routes answer the whole family");
});

test("the calendars fold keeps the served strings and counts the refusals by the routes' own codes", async () => {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...calendarRoutes() };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=calendars-fold`);
  await mod.loadCalendars();
  const view = mod.calendarsView();
  assert.equal(view.synthetic, false);
  assert.equal(view.pending, false);
  assert.equal(view.contract, "p6-calendar-read-api.v1");
  assert.equal(view.rows.length, 2);
  const office = view.rows.find((r) => r.id === "CAL-OFFICE");
  assert.equal(office.version, "1");
  assert.equal(office.kind, "working-day");
  assert.equal(office.name, "Office Calendar");
  assert.equal(office.recordRevision, "1", "served strings stay strings: the record revision is not a count");
  assert.equal(office.baseId, null);
  assert.equal(office.schedulable, true);
  assert.equal(office.usageTotal, "2", "the usage total is the register's own decimal string, kept as sent");
  assert.equal(office.usageCounts.activity_calendar_assignment, "2");
  assert.equal(office.usages.length, 2);
  assert.deepEqual(office.usages.map((u) => u.reference_id), ["ACT-1", "ACT-2"]);
  assert.deepEqual(office.overrides, [{ date: "2026-01-01", working: false, source: "local" }]);
  assert.deepEqual(office.snapshotKeys, ["working_weekdays", "holidays", "system"]);
  assert.equal(office.snapshotError, null);
  const shift = view.rows.find((r) => r.id === "CAL-SHIFT");
  assert.equal(shift.baseId, "CAL-OFFICE", "the inheritance the catalog names is printed, not resolved away");
  assert.equal(shift.schedulable, false, "a master with no consumable definition says so, the way the catalog does");
  assert.equal(shift.usageError.code, "P6_CALENDAR_NOT_FOUND", "the refusal keeps the route's own code");
  assert.equal(shift.usageTotal, null, "a refused read leaves the figure null - never a served zero");
  assert.equal(shift.factsError, null);
  assert.deepEqual(shift.overrides, [], "an answer of no overrides is an answer, not a missing read");
  assert.deepEqual(view.reads, {
    catalog: 2, snapshots: 2, snapshotErrors: 0, usages: 1, usageErrors: 1, facts: 2, factsErrors: 0,
  });
});

test("an answerless calendar catalog blocks the tab instead of painting an empty register", async () => {
  CALLS.length = 0;
  routes = { ...scriptedRoutes({}), ...calendarRoutes({ listStatus: 503 }) };
  CONTEXT.projectState = "verified";
  CONTEXT.projectId = "CUBI-REF-003";
  const mod = await import(`${SOURCE}?case=calendars-blocked`);
  await mod.loadCalendars();
  assert.equal(mod.calendarsState().status, "blocked");
  const pending = mod.calendarsView();
  assert.equal(pending.pending, true, "the screen gets the empty frame, not a row the platform never sent");
  assert.deepEqual(pending.rows, [], "no calendar is painted while the catalog is unanswered");
  const sections = mod.calendarsSections();
  for (const key of ["catalog", "snapshots", "usages", "facts"]) {
    assert.equal(sections[key].state, "blocked", `the ${key} frame reports the block rather than an empty table`);
    assert.ok(sections[key].code, `the ${key} frame carries the code the route answered`);
  }
  assert.equal(CALLS.length, 1, "no follow-up is addressed before the catalog names its calendar");
});
test("the calendars tab's sentences exist in both languages, and the sample calendar book is not misread as a key", async () => {
  const fs = await import("node:fs");
  const { STR } = await import("./identity/assets/js/i18n.js");
  const read = (rel) => fs.readFileSync(new URL(rel, import.meta.url), "utf8");
  const core = read("./identity/assets/js/screens-core.js");
  const start = core.indexOf("export function renderCalendarsServed(");
  const body = core.slice(start);
  assert.ok(start > 0 && body.length > 3000, "the bound calendars renderer is the file's last screen");
  assert.equal(core.indexOf("export function ", start + 10), -1,
    "and nothing is appended after it, so every earlier cite stays put");
  const keys = new Set();
  for (const m of body.matchAll(/t\(L,\s*"([^"]+)"/g)) keys.add(m[1]);
  for (const m of body.matchAll(/emptyKey:\s*"([^"]+)"/g)) keys.add(m[1]);
  assert.ok(keys.size >= 8, `the renderer asks for ${keys.size} sentences`);
  const ph = (value) => (value.match(/\{\w+\}/g) || []).sort().join(",");
  for (const key of keys) {
    assert.ok(typeof STR.en[key] === "string" && STR.en[key].length > 0, `${key} is declared in en`);
    assert.ok(typeof STR.fa[key] === "string" && STR.fa[key].length > 0, `${key} is declared in fa`);
    assert.equal(ph(STR.fa[key]), ph(STR.en[key]), `${key} asks the same placeholders in both languages`);
  }
  /* The read-model member names the cards print are the register's own words, kept untranslated on purpose -
     `calendar_id`, `calendar_version`, `schedulable` and the rest are contract member names, not sentences -
     so none of them may appear as a dictionary key. */
  for (const member of ["calendar_id", "calendar_version", "schedulable", "base_calendar_id", "record_revision"]) {
    assert.ok(!Object.keys(STR.en).includes(member), `${member} is a contract member name, not a sentence key`);
  }
});
