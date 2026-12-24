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
    "/api/session": () => answer(200, { session: { user_id: "preview-planner", roles: ["planner"] } }),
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

let routes = {};

globalThis.window = {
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
  routes = { ...scriptedRoutes(options), ...(options.scenario ? scenarioRoutes(options.projectId || "CUBI-REF-003", options.scenario) : {}) };
  const mod = await import(`${SOURCE}?case=${name}`);
  return mod;
}

test("unbound environments stay on the labelled sample mode", async () => {
  const mod = await loadResolver("sample", {});
  assert.deepEqual(mod.BOUND_ENVIRONMENTS, ["enterprise", "scenario"], "stage 2 binds one environment at a time");
  for (const id of ["workbench", "reports", "assistant"]) {
    assert.equal(mod.isEnvironmentBound(id), false, `${id} is not bound yet`);
    assert.equal(mod.environmentDataMode(id), mod.MODE_SAMPLE, `${id} still shows the sample set`);
  }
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
