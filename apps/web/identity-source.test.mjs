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
  const handler = routes[path];
  if (!handler) throw new Error(`unrouted read in test: ${path}`);
  return handler();
};

async function loadResolver(name, options) {
  CALLS.length = 0;
  routes = scriptedRoutes(options);
  const mod = await import(`${SOURCE}?case=${name}`);
  return mod;
}

test("unbound environments stay on the labelled sample mode", async () => {
  const mod = await loadResolver("sample", {});
  assert.deepEqual(mod.BOUND_ENVIRONMENTS, ["enterprise"], "stage 2 binds one environment at a time");
  for (const id of ["workbench", "scenario", "reports", "assistant"]) {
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
  assert.equal(mod.projectReadGate().allowed, true, "an unreadable register is never read as a denial");
});
