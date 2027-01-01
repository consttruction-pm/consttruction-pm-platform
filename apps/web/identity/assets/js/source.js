/* ==========================================================================
   CUBI identity — data-source resolver

   One seam between the environment screens and the CUBI backend. A screen asks
   this module for its model and gets exactly one source for the whole load: the
   labelled identity sample set, or a live model built from server reads. The two
   are never merged, so a row on a bound screen is either a real answer or it is
   stated as the design sample.

   The live reads are the endpoints measured in
   docs/design/CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md §2. Nothing here
   invents a route, a field or a stand-in value: when the server refuses, the
   section keeps the server's own code and the screen renders that code.

   Server key -> screen key mapping is explicit (mapRegisterRow, snapshotNumbers,
   periodPoint) so a UI change cannot silently read a field the API never sent.
   ========================================================================== */

import { portfolio as SAMPLE_PORTFOLIO, project as SAMPLE_PROJECT } from "./data.js";

export const MODE_SAMPLE = "identity-sample-set";
export const MODE_LIVE = "live-cubi";

/* Environments whose screens are bound to server reads. The connection lands one
   environment at a time in the owner's order (Enterprise, Scenario, Reports,
   Assistant, Workbench); an unbound environment keeps the sample model and says so. With the
   Workbench bound last, no identity *environment* reads the sample set any more.
   `resources`, `activities`, `wbs`, `gantt`, `relationships`, `costs` and `calendars` are different in kind
   and are named here anyway: they are the seven bound surfaces inside the Engineering environment, whose
   other tabs (progress, baselines, reports) are still the prototype's. So for those seven tabs the printed
   mode is the surface's, not the environment's — see `surfaceMode`
   and the status line in app.js — and an unbound Engineering tab must never inherit any bound name's live
   claim. They are data ids and not routed environments: no visitor can ask for `/identity/activities`. */
export const BOUND_ENVIRONMENTS = ["enterprise", "scenario", "reports", "assistant", "workbench", "resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars"];

const EVM_READ_CONTRACT = "p6-earned-value-read-model.v1";
const EVM_PERIOD_CONTRACT = "p6-earned-value-period-series.v1";
/* A measured member of the server's etc_method vocabulary. The read model refuses
   anything else with EARNED_VALUE_ETC_METHOD_UNSUPPORTED. */
const EVM_METHOD = "PF_CPI";
/* The assistant's two contracts, measured on the composed runtime: one workbench
   contract serves both `workbench/context` and `workbench/command`, and a second one
   names a conversational turn. The third is the proposal ledger's own contract, which
   the surface states on every answer it gives. */
const WORKBENCH_CONTRACT = "cubi-ai-workbench.v1";
const TURN_CONTRACT = "ai-assistant-turn.v1";
const ACTION_RUNTIME_CONTRACT = "ai-action-runtime.v1";
/* The Workbench environment's other two reads, measured on the composed runtime: the session's own
   portfolio selection (which is what names a project count per group) and the project's risk
   register (which is the only route on this environment that states a date something is due). */
const PORTFOLIO_SELECTION_CONTRACT = "cubi-portfolio-selection.v1";
const RISK_REGISTER_CONTRACT = "p6-risk-api.v1";
/* The turn route's own stated limits (project_lifecycle_routes.py:11208-11335), kept
   here so the client trims to what the server accepts rather than sending a body the
   route answers 400 to. */
const MAX_TURN_HISTORY = 12;
const MAX_TURN_HISTORY_CHARS = 12000;
const MAX_TURN_MESSAGE = 6000;
const MAX_REGISTER_ROWS = 12;
/* The Workbench is a landing screen, not a table: it prints the first rows of the register the
   session holds and the first due dates the risk register states, and says how many it left out. */
const MAX_WORKBENCH_ROWS = 6;
const MAX_WORKBENCH_DUE = 4;
const PROJECT_CONCURRENCY = 3;
const CSRF_COOKIE = "cubi_csrf";
const CSRF_HEADER = "X-CSRF-Token";

/* ============================== transport ============================== */

function encoded(value) {
  return encodeURIComponent(String(value));
}

function csrfToken() {
  if (typeof document === "undefined" || !document.cookie) return "";
  for (const part of document.cookie.split(";")) {
    const [name, ...rest] = part.trim().split("=");
    if (name === CSRF_COOKIE) return rest.join("=");
  }
  return "";
}

/* A read either yields the server's payload or the server's own error. A
   transport failure has no server code, so it is reported as something the client
   observed rather than dressed up as a platform answer. */
async function send(path, { query, method = "GET", body } = {}) {
  const url = query ? `${path}?${new URLSearchParams(query)}` : path;
  const headers = { Accept: "application/json" };
  const token = method === "GET" ? "" : csrfToken();
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers[CSRF_HEADER] = token;
  let response;
  try {
    response = await fetch(url, {
      method,
      credentials: "same-origin",
      cache: "no-store",
      headers,
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
  } catch {
    return { ok: false, status: 0, error: { code: "NETWORK_UNREACHABLE", retryable: true } };
  }
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (!response.ok) {
    return {
      ok: false,
      status: response.status,
      error: {
        code: (payload && payload.code) || `HTTP_${response.status}`,
        retryable: Boolean(payload && payload.retryable),
        /* The assistant refusals name the message key and the actions the route itself offers
           (measured: 503 AI_ASSISTANT_NOT_CONFIGURED carries available_actions ["retry"]), so the
           turn frame can print what was answered instead of paraphrasing it. */
        ...((payload && payload.message_key) ? { messageKey: payload.message_key } : {}),
        ...(payload && Array.isArray(payload.available_actions)
          ? { availableActions: payload.available_actions.map(String) } : {}),
      },
    };
  }
  if (!payload || typeof payload !== "object") {
    return { ok: false, status: response.status, error: { code: "RESPONSE_NOT_JSON", retryable: false } };
  }
  return { ok: true, status: response.status, payload };
}

const readJson = (path, query) => send(path, { query });
const postJson = (path, body) => send(path, { method: "POST", body });

async function mapLimit(items, limit, worker) {
  const out = new Array(items.length);
  let cursor = 0;
  const runners = Array.from({ length: Math.min(limit, items.length) || 0 }, async () => {
    while (cursor < items.length) {
      const index = cursor;
      cursor += 1;
      out[index] = await worker(items[index], index);
    }
  });
  await Promise.all(runners);
  return out;
}

function numberOr(value) {
  if (value == null || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

/* ============================== section states ============================== */

const SECTION_KEYS = ["groups", "kpi", "table", "curve", "heatmap", "risks", "attention"];

/* Scenario Studio has its own surfaces, so it carries its own key list: the link
   state, the two controls the platform really offers, and the three lists it
   answers. */
const SCENARIO_SECTION_KEYS = ["link", "create", "reflections", "baselines", "divergences", "compare", "merge"];

/* Reports is a document, so its surfaces are the parts of one: the header the platform
   names, the earned-value snapshot, the period series, the WBS rollups, the milestones,
   the export catalogue and the report definitions the register actually holds. The order is
   the product contract, mirroring SCENARIO_SECTION_KEYS. */
const REPORT_SECTION_KEYS = ["meta", "evm", "series", "rollups", "milestones", "catalogue", "definitions"];

/* The Assistant is a conversation with a surface, not a table, so its sections are the five
   things a visitor can ask the platform about it: who the session is and what it may do
   (`head`), the studios the workbench actually mounts (`studios`), the plan a typed command
   resolved to (`plan`), the conversational turn's own answer (`turn`), and the proposal ledger
   the runtime keeps (`proposals`). */
const ASSISTANT_SECTION_KEYS = ["head", "studios", "plan", "turn", "proposals"];

/* The Workbench is the landing screen of the same session, so its sections are the four things a
   visitor arrives to find: the workbench context that names the project and the data date
   (`context`), the studios that context mounts (`studios`), the project register (`register`), the
   portfolio selection the session persists (`portfolio`), and the risk register whose response dates
   are the only due items the platform states (`risks`). */
const WORKBENCH_SECTION_KEYS = ["context", "studios", "register", "portfolio", "risks"];

function pendingSections(keys = SECTION_KEYS) {
  const sections = {};
  for (const key of keys) sections[key] = { state: "loading", code: null, retryable: false };
  return sections;
}

function blockedSections(error, keys = SECTION_KEYS) {
  const sections = {};
  for (const key of keys) {
    sections[key] = { state: "blocked", code: (error && error.code) || "SOURCE_UNREACHABLE", retryable: Boolean(error && error.retryable) };
  }
  return sections;
}

/* ============================== sample contract ============================== */

/* The reviewed design deliverable's sparkline series. They belong to the sample
   set, so they live here rather than inside a screen. */
const SAMPLE_SPARK = {
  active: [2, 3, 3, 4, 4, 5, 5, 6],
  risk: [1, 1, 2, 1, 2, 2, 2, 2],
  budget: [360, 372, 380, 388, 396, 404, 409, 413],
  overrun: [0.6, 0.8, 1.1, 1.3, 1.6, 1.8, 2.0, 2.1],
};

/* The three "attention needed" rows of the design deliverable, kept where the
   sample set lives so the bound view never renders them. */
const SAMPLE_ATTENTION = [
  { score: 16, tone: "danger", title: "Metro Line C — recover 3.1 months of systems delay", meta: "Decision owner: Systems board · due 27 Nov" },
  { score: 12, tone: "warn", title: "Hydrogen plant permits remain open", meta: "Decision owner: Country director · due 4 Dec" },
  { score: 9, tone: "warn", title: "Northwind Rail — approve steel price mitigation", meta: "Decision owner: Procurement · due 2 Dec" },
];

function samplePortfolioView() {
  const p = SAMPLE_PORTFOLIO;
  return {
    synthetic: true,
    label: p.name || SAMPLE_PROJECT.name,
    groups: [{ key: "all", label: "All", projectCount: p.projects.length, source: "identity-sample-set" }],
    group: "all",
    dataDate: SAMPLE_PROJECT.dataDate || null,
    currency: SAMPLE_PROJECT.currency || null,
    kpis: p.kpis.map((k) => ({
      key: k.key,
      label: k.label,
      value: k.value,
      tone: k.tone,
      delta: k.delta,
      series: SAMPLE_SPARK[k.key] || SAMPLE_SPARK.active,
      basisKey: "common.demoData",
    })),
    rows: p.projects.map((r) => ({
      code: r.code,
      name: r.name,
      domain: r.region,
      status: "active",
      baseline: "PRIMARY",
      percent: r.pct,
      spi: r.spi,
      cpi: r.cpi,
      bac: r.budget,
      actual: null,
      health: r.health,
    })),
    risks: p.risks.map((r) => ({ id: null, score: r.score, title: r.title, meta: r.meta, tone: r.tone })),
    attention: SAMPLE_ATTENTION.map((r) => ({ ...r, id: null })),
    heatmap: { levels: p.heatmap, basisKey: "ent.heatmapSample" },
    curve: {
      labels: p.sCurve.labels,
      series: [
        { name: "planned", data: p.sCurve.planned },
        { name: "actual", data: p.sCurve.actual },
        { name: "forecast", data: p.sCurve.forecast },
      ],
      basisKey: "ent.curveSub",
    },
    missing: [],
    reads: { projects: p.projects.length, earnedValue: p.projects.length, truncated: false },
  };
}

/* ============================== live reads ============================== */

/* project_id -> facts, for the life of the document: switching the portfolio
   group re-renders from what the server already answered instead of re-reading. */
const registerFacts = new Map();

async function loadProjectFacts(registerRow) {
  const cached = registerFacts.get(registerRow.project_id);
  if (cached) return { ...cached, registerRow };
  const base = `/api/projects/${encoded(registerRow.project_id)}`;
  const facts = {
    projectId: registerRow.project_id,
    registerRow,
    baselines: null,
    baselineError: null,
    roots: [],
    wbsError: null,
    dataDate: null,
    currency: null,
    evm: null,
    evmError: null,
    curve: null,
    curveError: null,
  };
  const [baselineRead, wbsRead] = await Promise.all([
    readJson(`${base}/p6/baselines`),
    readJson(`${base}/p6/wbs`),
  ]);
  if (baselineRead.ok) facts.baselines = baselineRead.payload.baselines || [];
  else facts.baselineError = baselineRead.error;
  if (wbsRead.ok) {
    facts.roots = (wbsRead.payload.wbs_nodes || [])
      .map((node) => node && node.wbs)
      .filter((wbs) => wbs && (wbs.parent_kind === "project" || (!wbs.parent_wbs_id && String(wbs.code) === "0")));
  } else {
    facts.wbsError = wbsRead.error;
  }

  const primary = facts.baselines && facts.baselines[0];
  const baselineId = primary && primary.baseline ? primary.baseline.baseline_id : null;
  if (!baselineId) {
    registerFacts.set(registerRow.project_id, facts);
    return facts;
  }

  /* The earned-value read requires both a Data Date and a currency and rejects a
     guessed one with a typed error, so both are read rather than assumed: the
     platform's reporting Data Date comes from the workbench context, the currency
     from the expense rows the read model itself validates against. */
  const [dataDate, currency] = await Promise.all([readDataDate(base), readCostCurrency(base)]);
  const request = {
    contract_version: EVM_READ_CONTRACT,
    baseline_id: baselineId,
    etc_method: EVM_METHOD,
    ...(dataDate ? { data_date: dataDate } : {}),
    ...(currency ? { currency } : {}),
  };
  const evmRead = await postJson(`${base}/p6/earned-value`, request);
  if (!evmRead.ok) {
    facts.evmError = evmRead.error;
    registerFacts.set(registerRow.project_id, facts);
    return facts;
  }
  facts.evm = snapshotNumbers(evmRead.payload);
  facts.currency = evmRead.payload.currency || currency || null;
  facts.dataDate = evmRead.payload.data_date || dataDate || null;
  const seriesRead = await postJson(`${base}/p6/earned-value/periods`, {
    ...request,
    contract_version: EVM_PERIOD_CONTRACT,
  });
  if (seriesRead.ok) {
    facts.curve = (seriesRead.payload.periods || []).map(periodPoint);
    facts.curveCurrency = seriesRead.payload.currency || facts.currency;
  } else {
    facts.curveError = seriesRead.error;
  }
  registerFacts.set(registerRow.project_id, facts);
  return facts;
}

/* The platform's own reporting Data Date, from the read the Engineering workbench
   already uses. Never today's date. */
async function readDataDate(base) {
  const ctx = await readJson(`${base}/workbench/context`);
  return ctx.ok && ctx.payload.data_date ? ctx.payload.data_date : null;
}

/* The currency recorded on the project's own cost rows, not a client preference:
   the read model answers 409 EVM_ACTUAL_CURRENCY_MISMATCH for anything else. The
   expense family is served unfiltered and each row wraps its fields in `expense`
   (measured: p6-expense-api.v1), so no activity has to be guessed first. */
async function readCostCurrency(base) {
  const expenses = await readJson(`${base}/p6/expenses`);
  if (!expenses.ok) return null;
  for (const row of expenses.payload.expenses || []) {
    const currency = row && row.expense && row.expense.currency;
    if (typeof currency === "string" && currency.trim()) return currency.trim().toUpperCase();
  }
  return null;
}

/* The read model's canonical snapshot is served under `earned_value`, and every number
   in it is a decimal string or null (measured: p6-earned-value-read-model.v1). */
function snapshotNumbers(payload) {
  const snapshot =
    payload && typeof payload.earned_value === "object" && payload.earned_value
      ? payload.earned_value
      : payload || {};
  return {
    plannedValue: numberOr(snapshot.planned_value),
    earnedValue: numberOr(snapshot.earned_value),
    actualCost: numberOr(snapshot.actual_cost),
    costVariance: numberOr(snapshot.cost_variance),
    scheduleVariance: numberOr(snapshot.schedule_variance),
    cpi: numberOr(snapshot.cost_performance_index),
    spi: numberOr(snapshot.schedule_performance_index),
    budgetAtCompletion: numberOr(snapshot.budget_at_completion),
    estimateToComplete: numberOr(snapshot.estimate_to_complete),
    estimateAtCompletion: numberOr(snapshot.estimate_at_completion),
    varianceAtCompletion: numberOr(snapshot.variance_at_completion),
  };
}

/* Period planned_value and cumulative_actual_cost are already cumulative (measured
   §2); the label is the period's month from its own end date. */
function periodPoint(row) {
  return {
    label: String(row.end_date || row.start_date || row.period_id || "").slice(0, 7),
    planned: numberOr(row.planned_value),
    actual: numberOr(row.cumulative_actual_cost),
  };
}

function mapRegisterRow(registerRow, facts) {
  const root = facts && facts.roots && facts.roots.length === 1 ? facts.roots[0] : null;
  const evm = facts && facts.evm;
  return {
    code: registerRow.project_id,
    name: registerRow.name || registerRow.project_id,
    domain: registerRow.business_domain || null,
    status: registerRow.status || null,
    baseline: facts && facts.baselines && facts.baselines.length ? (facts.baselines[0].baseline.baseline_type || "PRIMARY") : null,
    percent: root ? numberOr(root.percent_complete) : null,
    spi: evm ? evm.spi : null,
    cpi: evm ? evm.cpi : null,
    bac: evm ? evm.budgetAtCompletion : null,
    actual: evm ? evm.actualCost : null,
    /* Stated rule, not a server field: an index below parity is a watch, below
       0.9 is at risk, and a project the read model cannot answer has no claim. */
    health: evm ? healthOf(evm) : null,
  };
}

function healthOf(evm) {
  if (!evm || (evm.spi == null && evm.cpi == null)) return null;
  if ((evm.spi != null && evm.spi < 0.9) || (evm.cpi != null && evm.cpi < 0.9)) return "risk";
  if ((evm.spi != null && evm.spi < 1) || (evm.cpi != null && evm.cpi < 1)) return "watch";
  return "healthy";
}

/* Portfolio S-curve: cumulative planned and cumulative actual summed across the
   projects that answered, as a percentage of their combined baseline budget. */
function mergeCurve(factsList) {
  const totals = new Map();
  let bac = 0;
  let contributing = 0;
  const errors = [];
  for (const facts of factsList) {
    if (facts && facts.curveError) errors.push(facts.curveError.code);
    if (!facts || !facts.curve || !facts.curve.length) continue;
    const projectBac = facts.evm && facts.evm.budgetAtCompletion;
    if (!projectBac) continue;
    contributing += 1;
    bac += projectBac;
    for (const point of facts.curve) {
      if (!point.label) continue;
      const seen = totals.get(point.label) || { planned: 0, actual: 0 };
      seen.planned += point.planned || 0;
      seen.actual += point.actual || 0;
      totals.set(point.label, seen);
    }
  }
  if (!totals.size || !bac) return { series: null, contributing, errors: [...new Set(errors)] };
  const labels = [...totals.keys()].sort();
  return {
    series: {
      labels,
      series: [
        { name: "planned", data: labels.map((l) => (totals.get(l).planned / bac) * 100) },
        { name: "actual", data: labels.map((l) => (totals.get(l).actual / bac) * 100) },
      ],
    },
    contributing,
    errors: [...new Set(errors)],
  };
}

function sumFacts(factsList) {
  const answered = factsList.filter((f) => f && f.evm);
  const sum = (pick) => answered.reduce((acc, f) => acc + (pick(f.evm) || 0), 0);
  const planned = sum((e) => e.plannedValue);
  const earned = sum((e) => e.earnedValue);
  const actual = sum((e) => e.actualCost);
  return {
    answered: answered.length,
    planned,
    earned,
    actual,
    bac: sum((e) => e.budgetAtCompletion),
    eac: sum((e) => e.estimateAtCompletion),
    spi: planned ? earned / planned : null,
    cpi: actual ? earned / actual : null,
  };
}

/* Enterprise records keep their server identity; no title, owner or score is
   composed here that the platform did not send. */
function enterpriseItem(item) {
  const id = (item && (item.risk_id || item.decision_id || item.task_id || item.id)) || null;
  const title = item && (item.title || item.name || item.summary || item.code);
  const meta = item && (item.owner || item.responsible_manager || item.assigned_to || item.status || item.due_date);
  const score = numberOr(item && (item.score ?? item.probability ?? item.impact));
  const severity = String((item && (item.severity || item.risk_level)) || "").toLowerCase();
  return { id, title: title || null, meta: meta ? String(meta) : null, score, tone: severity === "high" ? "danger" : "warn" };
}

/* ============================== load orchestration ============================== */

const listeners = new Set();

let enterprise = { status: "idle", view: null, sections: pendingSections(), error: null, promise: null };
let scenario = { status: "idle", view: null, sections: pendingSections(SCENARIO_SECTION_KEYS), error: null, promise: null, action: null, periodId: null };
let reports = { status: "idle", view: null, sections: pendingSections(REPORT_SECTION_KEYS), error: null, promise: null, action: null, periodId: null, request: null };
let assistant = {
  status: "idle", view: null, sections: pendingSections(ASSISTANT_SECTION_KEYS), error: null, promise: null,
  asked: null, thread: [], running: false,
};
let workbench = { status: "idle", view: null, sections: pendingSections(WORKBENCH_SECTION_KEYS), error: null, promise: null, action: null };

/* Each bound environment owns one load state, and the printed status line describes the
   screen the visitor is on, so the resolver reads the live binding rather than a copy. */
function stateFor(environment) {
  if (environment === "scenario") return scenario;
  if (environment === "reports") return reports;
  if (environment === "assistant") return assistant;
  if (environment === "workbench") return workbench;
  if (environment === "resources") return resources;
  return enterprise;
}

/* Whichever environment last answered owns the printed status line, because the line
   describes the screen the visitor is looking at. */
let publishedEnvironment = "enterprise";

function publish(reason, environment = publishedEnvironment) {
  /* The bridge owns the printed context line and reads the outcome from the same
     object it already publishes, so no second source of truth appears. */
  const ctx = bridgeContext();
  publishedEnvironment = environment;
  if (ctx) {
    const state = stateFor(environment);
    const mode = environmentDataMode(environment);
    const blocked = state.status === "blocked";
    ctx.dataMode = mode;
    ctx.environmentDataMode = mode;
    ctx.dataDate = state.view ? state.view.dataDate || null : null;
    ctx.dataCode = blocked && state.error ? state.error.code : null;
    ctx.dataRetryable = blocked && Boolean(state.error && state.error.retryable);
  }
  if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent === "function") {
    window.dispatchEvent(new CustomEvent("cubi-identity:data", { detail: { reason } }));
  }
  for (const listener of [...listeners]) {
    try {
      listener();
    } catch {
      /* one failing subscriber must not stop the others */
    }
  }
}

export function onModelChange(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function bridgeContext() {
  const ctx = typeof window !== "undefined" ? window.__CUBI_IDENTITY__ : null;
  return ctx && typeof ctx === "object" ? ctx : null;
}

export function enterpriseState() {
  return enterprise;
}

export function isEnvironmentBound(environment) {
  return BOUND_ENVIRONMENTS.includes(environment);
}

/* The mode is stated per environment, not per document: while the connection is
   staged, one environment is live and the next is still the labelled sample, and
   the status line has to say which one the visitor is looking at. A bound
   environment never reports the sample set — when its read is refused the screen
   shows the server's own code (ctx.dataCode), not a fallback. */
export function environmentDataMode(environment) {
  return isEnvironmentBound(environment) ? MODE_LIVE : MODE_SAMPLE;
}

/* A tab inside an unbound environment can be bound on its own, which is exactly the state the
   Resources screen is in: the Engineering environment still renders the prototype, and its Resources
   tab now renders the register. The printed line describes the surface under the visitor's eyes, so
   the tab is named here rather than inheriting the environment's answer — and a tab that is not on
   this list keeps the environment's mode, so no other Engineering tab can borrow this claim.
   `wbs` joins with unit 23: the hierarchy the tab draws is the served `p6/wbs` read, so the sample
   explorer's invented dates, cost and milestone rollup no longer stand under a live label.
   `gantt` joins with unit 25: every bar is a served window — the stored baseline pair from
   `p6/baselines/{id}/activities` or the answered `actual_start`/`actual_finish` — on an axis built from the
   dates the reads named, so the fixed `2026-09-01..2027-07-31` track, the weekend rule, the summary bars and
   the critical styling no longer stand under a live label either; `relationships` joins with unit 26: every row is a served edge of `p6/relationships` folded onto the activity master, so the authored 16-row network, its unitless lag column and its six critical badges no longer stand under a live label either. */
const BOUND_TABS = { engineering: ["resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars"] };

export function surfaceMode(environment, tab) {
  if (tab && (BOUND_TABS[environment] || []).includes(tab)) return environmentDataMode(tab);
  return environmentDataMode(environment);
}

/* The shape a bound screen renders before the platform has answered. It carries no
   rows and no numbers on purpose: every card on the screen is driven by its section
   state, so the pending view cannot be mistaken for data. */
function pendingView() {
  return {
    synthetic: false,
    pending: true,
    label: null,
    groups: [],
    group: "",
    groupSource: null,
    groupError: null,
    dataDate: null,
    dataDates: [],
    currency: null,
    currencies: [],
    reads: { projects: 0, answered: 0, total: 0, truncated: false },
    kpis: [],
    rows: [],
    risks: [],
    attention: [],
    heatmap: null,
    curve: null,
    curveErrors: [],
    totals: null,
    missing: [],
    registerCount: 0,
  };
}

export function portfolioView() {
  if (enterprise.view) return enterprise.view;
  /* A bound environment does not fall back to the sample set: showing labelled
     demo rows while a real read is in flight is exactly the mixing the connection
     rules forbid. */
  if (isEnvironmentBound("enterprise")) return pendingView();
  return samplePortfolioView();
}

export function portfolioSections() {
  return enterprise.sections;
}

/* A sample-set load has no server answers to report, so every section is simply
   present; the bound view is the only one that carries states. */
export function portfolioSectionsFor(view) {
  if (view.synthetic) {
    const sections = {};
    for (const key of SECTION_KEYS) sections[key] = { state: "ready", code: null, retryable: false };
    return sections;
  }
  return enterprise.sections;
}

export function loadEnterprise({ force = false } = {}) {
  if (enterprise.promise && !force) return enterprise.promise;
  if (force) registerFacts.clear();
  const run = (async () => {
    enterprise = { ...enterprise, status: "loading", sections: pendingSections(), error: null };
    publish("loading");
    const session = await readJson("/api/session");
    if (!session.ok) return failLoad(session.error);
    const [registerRead, selectionRead] = await Promise.all([
      readJson("/api/projects"),
      readJson("/api/session/portfolio"),
    ]);
    if (!registerRead.ok) return failLoad(registerRead.error);

    const allRows = registerRead.payload.projects || [];
    const rows = allRows.slice(0, MAX_REGISTER_ROWS);
    const factsList = await mapLimit(rows, PROJECT_CONCURRENCY, (row) =>
      loadProjectFacts(row).catch(() => ({
        projectId: row.project_id,
        registerRow: row,
        evmError: { code: "READ_FAILED", retryable: true },
      })),
    );
    const collectionReads = await Promise.all([
      readJson("/api/enterprise/risks"),
      readJson("/api/enterprise/decisions"),
      readJson("/api/enterprise/tasks"),
    ]);
    const [risksRead, decisionsRead, tasksRead] = collectionReads;
    const groups = selectionRead.ok
      ? (selectionRead.payload.portfolios || []).map((g) => ({
        key: g.key,
        label: g.label,
        projectCount: g.project_count,
        source: g.source,
        projectIds: g.project_ids || [],
      }))
      : [];
    const mapped = rows.map((row, index) => mapRegisterRow(row, factsList[index]));
    const view = buildPortfolioView({ rows: allRows, mapped, factsList, groups, risksRead, decisionsRead, tasksRead, selectionRead });
    const sections = buildSections({ view, factsList, risksRead, decisionsRead, tasksRead, selectionRead, groups });
    enterprise = { ...enterprise, status: "ready", view, sections, error: null };
    publish("ready");
    return enterprise;
  })();
  enterprise = { ...enterprise, promise: run };
  return run;
}

function failLoad(error) {
  enterprise = { ...enterprise, status: "blocked", view: null, sections: blockedSections(error), error };
  publish("blocked");
  return enterprise;
}

function buildPortfolioView({ rows, mapped, factsList, groups, risksRead, decisionsRead, tasksRead, selectionRead }) {
  const totals = sumFacts(factsList);
  const curve = mergeCurve(factsList);
  const currencies = [...new Set(factsList.map((f) => f && f.currency).filter(Boolean))];
  const dataDates = [...new Set(factsList.map((f) => f && f.dataDate).filter(Boolean))];
  const risks = risksRead.ok ? (risksRead.payload.items || []).map(enterpriseItem) : [];
  const decisions = decisionsRead.ok ? (decisionsRead.payload.items || []).map(enterpriseItem) : [];
  const tasks = tasksRead.ok ? (tasksRead.payload.tasks || []).map(enterpriseItem) : [];
  const missing = [];
  for (const facts of factsList) {
    if (!facts || facts.evm) continue;
    if (facts.baselineError) missing.push({ projectId: facts.projectId, kind: "error", code: facts.baselineError.code });
    else if (!facts.baselines || !facts.baselines.length) missing.push({ projectId: facts.projectId, kind: "no_baseline", code: null });
    else if (facts.evmError) missing.push({ projectId: facts.projectId, kind: "error", code: facts.evmError.code });
    else if (facts.curveError) missing.push({ projectId: facts.projectId, kind: "error", code: facts.curveError.code });
  }
  return {
    synthetic: false,
    label: groups.length ? groups[0].label : null,
    groups: groups.length
      ? groups
      : [{ key: "all", label: "All Projects", projectCount: rows.length, source: "session-project-register", projectIds: rows.map((r) => r.project_id) }],
    group: groups.length ? groups[0].key : "all",
    groupSource: selectionRead.ok ? "cubi-portfolio-selection.v1" : null,
    groupError: selectionRead.ok ? null : selectionRead.error.code,
    dataDate: dataDates.length === 1 ? dataDates[0] : null,
    dataDates,
    currency: currencies.length === 1 ? currencies[0] : null,
    currencies,
    /* `projects` counts the rows this load actually read, never the whole register;
       `register` says how big the register is, and truncation is stated on screen. */
    reads: { projects: mapped.length, register: rows.length, answered: totals.answered, truncated: rows.length > MAX_REGISTER_ROWS, total: mapped.length },
    kpis: [
      {
        key: "active",
        label: { en: "Active projects", fa: "پروژه‌های فعال" },
        value: String(rows.filter((r) => r.status === "active").length),
        tone: "neutral",
        series: null,
        /* Past the cap this card counts projects the table will never print, because `rows` is the whole
           register (source.js:680 passes allRows) while the fan-out ran over the slice. The number stays
           register-scoped, so the claim attached to it has to say which register and how much of it was read.
           Same comparison as the truncation flag above, carried on both card lines and pinned to three copies. */
        basisKey: rows.length > MAX_REGISTER_ROWS ? "ent.kpiBasisRegisterTruncated" : "ent.kpiBasisRegister",
        basisVars: rows.length > MAX_REGISTER_ROWS ? { register: rows.length, projects: mapped.length } : null,
      },
      {
        key: "risk",
        label: { en: "Behind its index", fa: "عقب‌تر از شاخص" },
        value: String(mapped.filter((r) => r.health === "risk").length),
        tone: mapped.some((r) => r.health === "risk") ? "bad" : "good",
        series: null,
        basisKey: "ent.kpiBasisHealth",
      },
      {
        key: "budget",
        label: { en: "Budget at completion", fa: "بودجه تا پایان" },
        value: totals.bac ? totals.bac.toFixed(0) : null,
        tone: "neutral",
        series: curve.series ? curve.series.series[0].data : null,
        basisKey: "ent.kpiBasisEvm",
        amount: true,
      },
      {
        key: "overrun",
        label: { en: "Forecast at completion", fa: "پیش‌بینی تا پایان" },
        value: totals.eac && totals.bac ? (totals.eac - totals.bac).toFixed(0) : null,
        tone: totals.eac && totals.bac && totals.eac > totals.bac ? "bad" : "good",
        series: curve.series ? curve.series.series[1].data : null,
        basisKey: "ent.kpiBasisEvm",
        amount: true,
      },
    ],
    rows: mapped,
    risks,
    attention: [...decisions, ...tasks],
    heatmap: null,
    curve: curve.series
      ? { ...curve.series, basisKey: "ent.curveBasisLive", contributing: curve.contributing, answered: totals.answered, currency: factsCurrency(factsList) }
      : null,
    curveErrors: curve.errors,
    totals,
    missing,
    registerCount: mapped.length,
  };
}

function factsCurrency(factsList) {
  const currencies = [...new Set(factsList.map((f) => f && f.curveCurrency).filter(Boolean))];
  return currencies.length === 1 ? currencies[0] : null;
}

function buildSections({ view, factsList, risksRead, decisionsRead, tasksRead, selectionRead, groups }) {
  const wanted = factsList.filter((f) => f && f.baselines && f.baselines.length);
  const refused = wanted.filter((f) => f.evmError);
  const firstRefusal = refused[0] && refused[0].evmError;
  const sections = {
    groups: groups.length ? { state: "ready", code: null, retryable: false } : { state: "blocked", code: (selectionRead.error && selectionRead.error.code) || "PORTFOLIO_SELECTION_UNAVAILABLE", retryable: Boolean(selectionRead.error && selectionRead.error.retryable) },
    kpi: { state: view.rows.length ? "ready" : "empty", code: null, retryable: false },
    table: { state: view.rows.length ? "ready" : "empty", code: null, retryable: false },
    curve: {
      state: view.curve ? "ready" : wanted.length && refused.length === wanted.length ? "blocked" : "empty",
      code: view.curve ? null : (firstRefusal && firstRefusal.code) || null,
      retryable: Boolean(firstRefusal && firstRefusal.retryable),
    },
    /* No read model answers a portfolio risk heatmap — the gap is registered in the
       binding map — so the bound screen states it as empty instead of inventing a
       matrix. The risks read's own refusal still travels in the code. */
    heatmap: {
      state: "empty",
      code: risksRead.ok ? null : risksRead.error.code,
      retryable: Boolean(risksRead.error && risksRead.error.retryable),
    },
    risks: {
      state: risksRead.ok ? (view.risks.length ? "ready" : "empty") : "blocked",
      code: risksRead.ok ? null : risksRead.error.code,
      retryable: Boolean(risksRead.error && risksRead.error.retryable),
    },
    attention: {
      state: decisionsRead.ok && tasksRead.ok ? (view.attention.length ? "ready" : "empty") : "blocked",
      code: decisionsRead.ok ? (tasksRead.ok ? null : tasksRead.error.code) : decisionsRead.error.code,
      retryable: Boolean((decisionsRead.error && decisionsRead.error.retryable) || (tasksRead.error && tasksRead.error.retryable)),
    },
  };
  return sections;
}

/* A project the register does not list must not quietly render another project's
   numbers. The bridge measured the answer; per-project environments obey it. */
export function projectReadGate() {
  const ctx = bridgeContext();
  if (!ctx) return { allowed: true, reason: "no_bridge" };
  if (ctx.projectState === "absent") return { allowed: false, reason: "PROJECT_NOT_IN_REGISTER" };
  return { allowed: true, reason: ctx.projectState || "unknown" };
}

/* ============================== scenario binding ============================== */

/* Scenario Studio's prototype arithmetic — assumption toggles turning into days, cost,
   peak crew and a risk score — has no counterpart in the platform, so the bound screen
   carries none of it. What it shows instead is what the scenario service really answers:
   the reflection state of the selected project, the two controls the server itself
   enables or refuses with its own reason code, the baselines a create would copy, and
   the documented divergence clauses. Nothing here is computed on the client. */

function pendingScenarioView() {
  return {
    synthetic: false,
    pending: true,
    projectId: null,
    projectName: null,
    projectRevision: null,
    projectStatus: null,
    contract: null,
    isReflection: false,
    notReflectionCode: null,
    whatIf: false,
    link: { hasSourceLink: false, sourceProjectId: null, status: null },
    actor: null,
    create: { visible: false, enabled: false, reasonCode: null },
    merge: { visible: false, enabled: false, hiddenReason: null, blockers: [], source: null },
    divergences: [],
    baselines: [],
    maxCopy: null,
    reflections: [],
    scenario: null,
    reflection: null,
    merges: [],
    sourceLinks: null,
    sourceLinksError: null,
    dataDate: null,
  };
}

export function scenarioState() {
  return scenario;
}

export function scenarioView() {
  if (scenario.view) return scenario.view;
  if (isEnvironmentBound("scenario")) return pendingScenarioView();
  return null;
}

export function scenarioSections() {
  return scenario.sections;
}

function failScenario(error) {
  scenario = {
    ...scenario,
    status: "blocked",
    view: null,
    sections: blockedSections(error, SCENARIO_SECTION_KEYS),
    error,
  };
  publish("blocked", "scenario");
  return scenario;
}

function scenarioReflection(record) {
  /* A reflection list entry is the scenario record itself: the platform stores no
     display name for it, so the screen names it by its project id and says nothing
     more than the record answers. */
  if (!record) return null;
  return {
    projectId: record.project_id || null,
    sourceProjectId: record.source_project_id || null,
    sourceRevision: record.source_revision ?? null,
    status: record.status || null,
    createdBy: record.created_by || null,
    createdAt: record.created_at || null,
    mergedAt: record.merged_at || null,
    mergedBy: record.merged_by || null,
  };
}

function buildScenarioView({ projectId, menu, detailRead, reflectionsRead, baselinesRead, linksRead, historyRead, session }) {
  const detail = detailRead.ok ? detailRead.payload : null;
  const create = menu.create_reflection || {};
  const merge = menu.merge_reflection || {};
  /* Measured: on a source project the menu's merge block carries an empty `source`
     object, while copy-baselines and the reflection list answer a populated one. The
     first candidate that actually names the project wins, so an empty shell never
     erases a read the platform gave. */
  const answers = (candidate) => Boolean(candidate
    && (candidate.name || candidate.project_id || candidate.revision != null));
  const source = [
    merge.source,
    baselinesRead.ok && baselinesRead.payload.source,
    reflectionsRead.ok && reflectionsRead.payload.source,
  ].find(answers) || {};
  const actor = session && session.ok ? sessionActor(session.payload) : null;
  return {
    synthetic: false,
    projectId: menu.project_id || projectId,
    projectName: source.name || null,
    projectRevision: source.revision ?? null,
    projectStatus: source.status || null,
    contract: menu.contract_version || null,
    isReflection: Boolean(detail),
    notReflectionCode: detailRead.ok ? null : detailRead.error.code,
    whatIf: Boolean(menu.what_if_status),
    link: {
      hasSourceLink: Boolean(menu.has_source_link),
      sourceProjectId: menu.source_project_id || null,
      status: menu.link_status || null,
    },
    actor,
    create: {
      visible: create.visible !== false,
      enabled: Boolean(create.enabled),
      reasonCode: create.reason_code || null,
    },
    merge: {
      visible: Boolean(merge.visible),
      enabled: Boolean(merge.enabled),
      hiddenReason: merge.hidden_reason || null,
      blockers: merge.blockers || [],
      source: answers(merge.source)
        ? {
          projectId: merge.source.project_id || null,
          name: merge.source.name || null,
          revision: merge.source.revision ?? null,
          status: merge.source.status || null,
          checkoutState: merge.source.checkout_state || null,
          checkedOutBy: merge.source.checked_out_by || null,
        }
        : null,
    },
    divergences: (menu.divergences || []).map((d) => ({ code: d.code, clause: d.clause, note: d.note })),
    baselines: baselinesRead.ok
      ? (baselinesRead.payload.baselines || []).map((b) => ({
        id: b.baseline_id,
        name: b.name,
        type: b.baseline_type,
        projectBaseline: Boolean(b.is_project_baseline),
        createdAt: b.created_at,
      }))
      : [],
    maxCopy: baselinesRead.ok ? baselinesRead.payload.max_copy ?? null : null,
    baselinesError: baselinesRead.ok ? null : baselinesRead.error.code,
    reflections: reflectionsRead.ok ? (reflectionsRead.payload.reflections || []).map(scenarioReflection) : [],
    reflectionsError: reflectionsRead.ok ? null : reflectionsRead.error.code,
    scenario: detail ? scenarioReflection(detail.scenario) : null,
    reflection: detail && detail.reflection
      ? {
        projectId: detail.reflection.project_id || null,
        name: detail.reflection.name || null,
        revision: detail.reflection.revision ?? null,
        settingsRevision: detail.reflection.settings_revision ?? null,
        status: detail.reflection.status || null,
      }
      : null,
    merges: historyRead && historyRead.ok ? (historyRead.payload.merges || []).length : null,
    sourceLinks: linksRead.ok
      ? {
        requested: linksRead.payload.requested ?? null,
        unlinked: linksRead.payload.unlinked || [],
        orphaned: linksRead.payload.orphaned || [],
        linked: Object.keys(linksRead.payload.links || {}),
      }
      : null,
    sourceLinksError: linksRead.ok ? null : linksRead.error.code,
    /* No scenario read answers a reporting Data Date, and the status line must not
       borrow the Enterprise one: the screen states the date it was given or none. */
    dataDate: null,
  };
}

function buildScenarioSections({ view, menuRead, detailRead, reflectionsRead, baselinesRead, linksRead, historyRead }) {
  const refused = (read) => (read && !read.ok ? read.error : null);
  const state = (read, count) => {
    const error = refused(read);
    if (error) return { state: "blocked", code: error.code, retryable: Boolean(error.retryable) };
    return { state: count ? "ready" : "empty", code: null, retryable: false };
  };
  const notReflection = view.notReflectionCode;
  return {
    link: { state: menuRead.ok ? "ready" : "blocked", code: menuRead.ok ? null : menuRead.error.code, retryable: Boolean(menuRead.error && menuRead.error.retryable) },
    /* A disabled control with the server's own reason is an answer, not a failure, so
       the section is ready; only the refused read blocks it. */
    create: menuRead.ok
      ? { state: view.create.visible ? "ready" : "empty", code: null, retryable: false }
      : { state: "blocked", code: menuRead.error.code, retryable: Boolean(menuRead.error.retryable) },
    reflections: state(reflectionsRead, view.reflections.length),
    baselines: state(baselinesRead, view.baselines.length),
    divergences: { state: view.divergences.length ? "ready" : "empty", code: null, retryable: false },
    compare: view.isReflection
      ? { state: "ready", code: null, retryable: false }
      : { state: "empty", code: notReflection || null, retryable: false },
    merge: historyRead
      ? state(historyRead, view.merges)
      : { state: "empty", code: notReflection || null, retryable: false },
  };
}

export function loadScenario({ force = false } = {}) {
  if (scenario.promise && !force) return scenario.promise;
  const run = (async () => {
    scenario = {
      ...scenario,
      status: "loading",
      sections: pendingSections(SCENARIO_SECTION_KEYS),
      error: null,
    };
    publish("loading", "scenario");
    const gate = projectReadGate();
    if (!gate.allowed) return failScenario({ code: gate.reason, retryable: false });
    const ctx = bridgeContext() || {};
    const projectId = ctx.projectId || "CUBI-REF-001";
    const base = `/api/projects/${encoded(projectId)}`;
    const [session, menuRead, detailRead, reflectionsRead, baselinesRead, linksRead] = await Promise.all([
      readJson("/api/session"),
      readJson(`${base}/scenario/menu-state`),
      readJson(`${base}/scenario`),
      readJson(`${base}/scenario/reflections`),
      readJson(`${base}/scenario/copy-baselines`),
      readJson("/api/scenario/source-links", { projects: projectId }),
    ]);
    if (!session.ok) return failScenario(session.error);
    /* The menu state is the spine of the screen: without it there is no honest way to
       say whether a create or a merge is offered, so the whole environment blocks. */
    if (!menuRead.ok) return failScenario(menuRead.error);
    const historyRead = detailRead.ok ? await readJson(`${base}/scenario/merge/history`) : null;
    const view = buildScenarioView({ projectId, menu: menuRead.payload, detailRead, reflectionsRead, baselinesRead, linksRead, historyRead, session });
    scenario = {
      ...scenario,
      status: "ready",
      view,
      sections: buildScenarioSections({ view, menuRead, detailRead, reflectionsRead, baselinesRead, linksRead, historyRead }),
      error: null,
    };
    publish("ready", "scenario");
    return scenario;
  })();
  scenario = { ...scenario, promise: run };
  return run;
}

/* The two writes the platform offers from this screen. Both are the server's own
   operations, and the screen renders the answer it gets — including a refusal — instead
   of pretending the action succeeded. A real merge is deliberately not wired: it changes
   the source project and is the owner's decision, not a screen's. */
export async function createReflection(name) {
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const result = await postJson(`/api/projects/${encoded(projectId)}/scenario/reflections`, { name });
  scenario = { ...scenario, action: { kind: "create", ok: result.ok, code: result.ok ? null : result.error.code, retryable: result.ok ? false : Boolean(result.error.retryable) } };
  publish("action", "scenario");
  return result;
}

export async function previewMerge() {
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const result = await postJson(`/api/projects/${encoded(projectId)}/scenario/merge/preview`, {});
  scenario = { ...scenario, action: { kind: "preview", ok: result.ok, code: result.ok ? null : result.error.code, retryable: result.ok ? false : Boolean(result.error.retryable) } };
  publish("action", "scenario");
  return result;
}

export function scenarioAction() {
  return scenario.action;
}

/* ============================== reports binding ============================== */

/* The Reports environment is the same read model the Enterprise screen already uses, laid
   out as a document: the platform's earned-value snapshot, its period series, its WBS
   rollups, and its report catalogue. Three measured facts decide what the screen may say.

   * Every figure is a server decimal string that is *formatted*, never recomputed. The
     prototype's "EV − AC" variance column and its 0.98 / 0.96 / €7.58M literals are gone,
     because the read model itself answers cost_variance, schedule_variance and
     variance_at_completion, and nothing may be derived beside them.
   * The read model refuses a missing input instead of guessing it (measured: 400
     EVM_CURRENCY_REQUIRED, 400 EVM_DATA_DATE_INVALID), so the currency comes from the
     project's own cost rows and the Data Date comes from a stored financial period. When
     neither exists the section keeps the refusal, not a default.
   * An export is a report-definition run, and this register answers `reports: []`, so the
     export control stays closed and states the read that made it so. */

export function reportsState() {
  return reports;
}

export function reportsView() {
  if (reports.view) return reports.view;
  if (isEnvironmentBound("reports")) return pendingReportsView();
  return null;
}

export function reportsSections() {
  return reports.sections;
}

export function reportsAction() {
  return reports.action;
}

function pendingReportsView() {
  return {
    synthetic: false,
    pending: true,
    projectId: null,
    projectName: null,
    projectRevision: null,
    projectStatus: null,
    dateSystem: null,
    actor: null,
    platformDataDate: null,
    dataDate: null,
    dataDateSource: null,
    contract: null,
    currency: null,
    currencies: [],
    currencyError: null,
    baselineId: null,
    baselineType: null,
    baselines: [],
    baselineError: null,
    periods: [],
    selectedPeriod: null,
    selectedPeriodId: null,
    snapshot: null,
    snapshotError: null,
    snapshotRetryable: false,
    activityCount: null,
    adjustmentCount: null,
    calculationMode: null,
    pvMethod: null,
    scopeRevision: null,
    series: null,
    seriesTotals: null,
    seriesError: null,
    seriesRetryable: false,
    rollups: [],
    rollupNames: 0,
    milestones: [],
    milestoneCount: 0,
    milestoneError: null,
    catalogue: null,
    catalogueError: null,
    definitions: [],
    definitionsError: null,
    limitationCodes: [],
    periodEarnedAvailable: null,
    unassignedPeriodActuals: null,
  };
}

function failReports(error) {
  reports = {
    ...reports,
    status: "blocked",
    view: null,
    sections: blockedSections(error, REPORT_SECTION_KEYS),
    error,
  };
  publish("blocked", "reports");
  return reports;
}

/* Measured: `GET /api/session` answers the session flat — user_id, tenant_id, roles,
   expires_at (construction_pm/http/project_lifecycle_routes.py:1988). A wrapped form is
   accepted too, so a proxy that nests it cannot erase the actor the platform named. */
function sessionActor(payload) {
  const record = payload && payload.session ? payload.session : payload;
  if (!record || !record.user_id) return null;
  return { userId: record.user_id, roles: record.roles || [], tenantId: record.tenant_id || null };
}

/* The distinct currencies this project's own cost records state, across both families that
   carry them. One value is the project's currency; several are a real conflict, and the
   honest answer to a conflict is to send none and let the read model refuse in its own
   words rather than choose a currency in the browser. */
async function readCostCurrencies(base) {
  const [expenses, actuals] = await Promise.all([
    readJson(`${base}/p6/expenses`),
    readJson(`${base}/p6/activity-period-actuals`),
  ]);
  const found = new Set();
  for (const row of (expenses.ok && expenses.payload.expenses) || []) {
    const currency = row && row.expense && row.expense.currency;
    if (typeof currency === "string" && currency.trim()) found.add(currency.trim().toUpperCase());
  }
  for (const row of (actuals.ok && actuals.payload.activity_period_actuals) || []) {
    const currency = row && row.activity_period_actual && row.activity_period_actual.currency;
    if (typeof currency === "string" && currency.trim()) found.add(currency.trim().toUpperCase());
  }
  const error = !expenses.ok && !actuals.ok ? expenses.error || actuals.error : null;
  return { currencies: [...found].sort(), error };
}

/* Rollup and milestone identity: the earned-value read names each rollup only by wbs_id,
   and the WBS master read is the only thing that says what that id is called. Measured on
   this register: 129 nodes, 48 rollups, every rollup id matched a node, and zero milestone
   entries — which is why the milestone table is stated empty rather than filled. */
function wbsModel(payload) {
  const byId = new Map();
  const milestones = [];
  for (const entry of (payload && payload.wbs_nodes) || []) {
    const node = entry && entry.wbs;
    if (node && node.wbs_id) {
      byId.set(node.wbs_id, {
        code: node.code || null,
        name: node.name || null,
        status: node.status || null,
        percent: numberOr(node.percent_complete),
        technique: node.percent_complete_technique || null,
      });
    }
    for (const record of (entry && entry.milestones) || []) {
      const ms = record && record.milestone ? record.milestone : record;
      if (!ms) continue;
      milestones.push({
        milestoneId: ms.milestone_id || ms.activity_id || null,
        name: ms.name || ms.title || null,
        code: ms.code || null,
        wbsId: ms.wbs_id || null,
        status: ms.status || null,
        plannedDate: ms.planned_end_date || ms.planned_date || null,
        forecastDate: ms.forecast_end_date || ms.data_date || null,
        baselineDate: ms.baseline_end_date || ms.target_end_date || null,
      });
    }
  }
  return { byId, milestones };
}

/* Server strings in server order. No variance is computed here: the read model states
   variance once, at the snapshot, and a per-WBS variance is not its answer to give. */
function rollupRows(payload, index) {
  return ((payload && payload.wbs_rollups) || []).map((row) => ({
    wbsId: row.wbs_id || null,
    code: (index.get(row.wbs_id) || {}).code || null,
    name: (index.get(row.wbs_id) || {}).name || null,
    activityCount: row.activity_count ?? null,
    plannedValue: String(row.planned_value ?? ""),
    earnedValue: String(row.earned_value ?? ""),
    actualCost: String(row.actual_cost ?? ""),
    budgetAtCompletion: String(row.budget_at_completion ?? ""),
    currency: row.currency || null,
  }));
}

function periodRows(payload) {
  return ((payload && payload.financial_periods) || []).map((entry) => {
    const period = entry && entry.financial_period ? entry.financial_period : entry;
    return {
      periodId: period.period_id || null,
      name: period.name || period.period_id || null,
      startDate: period.start_date || null,
      endDate: period.end_date || null,
      status: period.status || null,
    };
  });
}

function seriesRows(payload) {
  return ((payload && payload.periods) || []).map((row) => ({
    periodId: row.period_id || null,
    name: row.name || null,
    startDate: row.start_date || null,
    endDate: row.end_date || null,
    status: row.status || null,
    cumulativePlanned: String(row.planned_value ?? ""),
    periodPlanned: String(row.period_planned_value ?? ""),
    periodActual: String(row.period_actual_cost ?? ""),
    cumulativeActual: String(row.cumulative_actual_cost ?? ""),
    activityCount: row.actual_activity_count ?? null,
    method: row.pv_method || null,
  }));
}

/* The snapshot is printed exactly as served: each member is the server's decimal string, so
   the document cannot round its way into a different answer than the platform gave. */
function snapshotStrings(payload) {
  const snapshot = (payload && payload.earned_value) || {};
  const text = (value) => (value == null ? "" : String(value));
  return {
    plannedValue: text(snapshot.planned_value),
    earnedValue: text(snapshot.earned_value),
    actualCost: text(snapshot.actual_cost),
    costVariance: text(snapshot.cost_variance),
    scheduleVariance: text(snapshot.schedule_variance),
    cpi: text(snapshot.cost_performance_index),
    spi: text(snapshot.schedule_performance_index),
    budgetAtCompletion: text(snapshot.budget_at_completion),
    estimateToComplete: text(snapshot.estimate_to_complete),
    estimateAtCompletion: text(snapshot.estimate_at_completion),
    varianceAtCompletion: text(snapshot.variance_at_completion),
    performanceFactor: snapshot.performance_factor == null ? null : text(snapshot.performance_factor),
    etcMethod: snapshot.etc_method || null,
  };
}

function catalogueModel(payload) {
  if (!payload) return null;
  const parameters = payload.parameters || [];
  return {
    contract: payload.contract_version || null,
    formats: payload.export_formats || [],
    locales: payload.export_locales || [],
    cadences: payload.schedule_cadences || [],
    subjects: (payload.subjects || []).map((subject) => ({
      subject: subject.subject || null,
      label: subject.label || subject.subject || null,
      fields: (subject.fields || []).map((field) => ({
        key: field.key || null,
        label: field.label || field.key || null,
        dataType: field.data_type || null,
      })),
      parameters: (parameters.find((entry) => entry && entry.subject === subject.subject) || {}).parameters || [],
    })),
  };
}

function buildReportsView({ projectId, sessionRead, contextRead, baselinesRead, periodsRead, wbsRead, currencyRead, evmRead, seriesRead, catalogueRead, definitionsRead, selectedPeriod }) {
  const context = contextRead.ok ? contextRead.payload : null;
  const project = (context && context.project) || {};
  const baselines = baselinesRead.ok
    ? (baselinesRead.payload.baselines || []).map((entry) => (entry && entry.baseline ? entry.baseline : entry))
    : [];
  const primary = baselines[0] || null;
  const periods = periodRows(periodsRead.ok ? periodsRead.payload : null);
  const wbs = wbsRead.ok ? wbsModel(wbsRead.payload) : { byId: new Map(), milestones: [] };
  const evmPayload = evmRead.ok ? evmRead.payload : null;
  const seriesPayload = seriesRead.ok ? seriesRead.payload : null;
  const rollups = evmPayload ? rollupRows(evmPayload, wbs.byId) : [];
  return {
    synthetic: false,
    projectId: (context && context.project_id) || projectId,
    projectName: project.name || null,
    projectRevision: project.revision ?? null,
    projectStatus: project.status || null,
    dateSystem: project.date_system || null,
    actor: sessionRead.ok ? sessionActor(sessionRead.payload) : null,
    /* Two real dates, kept apart. The workbench states the platform's reporting Data Date;
       a controls report is stated for a period, so the document prints the stored period's
       own end date and names where it came from. On this register they differ. */
    platformDataDate: (context && context.data_date) || null,
    dataDate: selectedPeriod ? selectedPeriod.endDate : (context && context.data_date) || null,
    dataDateSource: selectedPeriod ? "financial-period" : (context && context.data_date ? "workbench-context" : null),
    contract: (evmPayload && evmPayload.contract_version) || null,
    currency: (evmPayload && evmPayload.currency) || null,
    currencies: currencyRead.currencies,
    currencyError: currencyRead.error ? currencyRead.error.code : null,
    baselineId: primary ? primary.baseline_id || null : null,
    baselineType: primary ? primary.baseline_type || null : null,
    baselines,
    baselineError: baselinesRead.ok ? null : baselinesRead.error.code,
    periods,
    periodsError: periodsRead.ok ? null : periodsRead.error.code,
    selectedPeriod,
    selectedPeriodId: selectedPeriod ? selectedPeriod.periodId : null,
    snapshot: evmPayload ? snapshotStrings(evmPayload) : null,
    activityCount: evmPayload ? (evmPayload.activities || []).length : null,
    adjustmentCount: evmPayload ? (evmPayload.cost_adjustments || []).length : null,
    calculationMode: (evmPayload && evmPayload.calculation_mode) || null,
    pvMethod: (evmPayload && evmPayload.pv_method) || null,
    scopeRevision: evmPayload && evmPayload.scope ? evmPayload.scope.project_revision ?? null : null,
    snapshotError: evmRead.ok ? null : evmRead.error.code,
    snapshotRetryable: Boolean(evmRead.error && evmRead.error.retryable),
    series: seriesPayload ? seriesRows(seriesPayload) : null,
    seriesTotals: seriesPayload && seriesPayload.totals
      ? {
        storedPeriodActual: String(seriesPayload.totals.stored_period_actual_cost ?? ""),
        unassignedPeriodActual: String(seriesPayload.totals.unassigned_period_actual_cost ?? ""),
        plannedValue: String(seriesPayload.totals.planned_value ?? ""),
        earnedValue: String(seriesPayload.totals.earned_value ?? ""),
        actualCost: String(seriesPayload.totals.actual_cost ?? ""),
        budgetAtCompletion: String(seriesPayload.totals.budget_at_completion ?? ""),
      }
      : null,
    seriesError: seriesRead.ok ? null : seriesRead.error ? seriesRead.error.code : null,
    seriesRetryable: Boolean(seriesRead.error && seriesRead.error.retryable),
    rollups,
    rollupNames: rollups.filter((row) => row.code || row.name).length,
    milestones: wbs.milestones,
    milestoneCount: wbs.milestones.length,
    milestoneError: wbsRead.ok ? null : wbsRead.error.code,
    catalogue: catalogueRead.ok ? catalogueModel(catalogueRead.payload) : null,
    catalogueError: catalogueRead.ok ? null : catalogueRead.error.code,
    definitions: definitionsRead.ok ? definitionsRead.payload.reports || [] : [],
    definitionsError: definitionsRead.ok ? null : definitionsRead.error.code,
    limitationCodes: (seriesPayload && seriesPayload.limitations) || [],
    periodEarnedAvailable: seriesPayload ? Boolean(seriesPayload.period_earned_value_available) : null,
    unassignedPeriodActuals: seriesPayload ? (seriesPayload.unassigned_period_actuals || []).length : null,
  };
}

function buildReportsSections({ contextRead, evmRead, seriesRead, wbsRead, catalogueRead, definitionsRead, view }) {
  const blocked = (error) => ({
    state: "blocked",
    code: (error && error.code) || "SOURCE_UNREACHABLE",
    retryable: Boolean(error && error.retryable),
  });
  const list = (read, n) => (read.ok ? { state: n ? "ready" : "empty", code: null, retryable: false } : blocked(read.error));
  return {
    meta: contextRead.ok ? { state: "ready", code: null, retryable: false } : blocked(contextRead.error),
    /* A snapshot that answered is ready even when the register has no rollups beside it,
       and a refusal keeps the read model's own code instead of becoming a zero. */
    evm: evmRead.ok
      ? { state: view.snapshot ? "ready" : "empty", code: null, retryable: false }
      : blocked(evmRead.error),
    series: seriesRead.ok
      ? { state: view.series && view.series.length ? "ready" : "empty", code: null, retryable: false }
      : blocked(seriesRead.error),
    rollups: evmRead.ok
      ? { state: view.rollups.length ? "ready" : "empty", code: null, retryable: false }
      : blocked(evmRead.error),
    milestones: wbsRead.ok
      ? { state: view.milestoneCount ? "ready" : "empty", code: null, retryable: false }
      : blocked(wbsRead.error),
    catalogue: list(catalogueRead, view.catalogue ? view.catalogue.subjects.length : 0),
    definitions: list(definitionsRead, view.definitions.length),
  };
}

/* The latest CLOSED period the platform stores. A report opened on an OPEN period would
   state a figure for time the platform has not closed, so the default is the real one and
   every other choice still comes from a stored row. */
function defaultPeriod(rows) {
  const closed = rows.filter((row) => String(row.status).toUpperCase() === "CLOSED");
  if (closed.length) return closed.reduce((a, b) => (String(a.endDate) >= String(b.endDate) ? a : b));
  return rows.length ? rows[rows.length - 1] : null;
}

async function runReports({ periodId = null } = {}) {
  reports = { ...reports, status: "loading", sections: pendingSections(REPORT_SECTION_KEYS), error: null };
  publish("loading", "reports");
  const gate = projectReadGate();
  if (!gate.allowed) return failReports({ code: gate.reason, retryable: false });
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  const [sessionRead, contextRead, baselinesRead, periodsRead, wbsRead, catalogueRead, definitionsRead, currencyRead] = await Promise.all([
    readJson("/api/session"),
    readJson(`${base}/workbench/context`),
    readJson(`${base}/p6/baselines`),
    readJson(`${base}/p6/financial-periods`),
    readJson(`${base}/p6/wbs`),
    readJson(`${base}/reports/catalogue`),
    readJson(`${base}/reports`),
    readCostCurrencies(base),
  ]);
  /* The workbench context is the spine of the document: it is what names the project, its
     revision and the platform's own reporting date. Without it there is nothing honest to
     print in the header, so the environment blocks with the server's code. */
  if (!contextRead.ok) return failReports(contextRead.error);
  const rows = periodRows(periodsRead.ok ? periodsRead.payload : null);
  const selectedPeriod = rows.find((row) => row.periodId === periodId) || defaultPeriod(rows);
  const baselines = baselinesRead.ok
    ? (baselinesRead.payload.baselines || []).map((entry) => (entry && entry.baseline ? entry.baseline : entry))
    : [];
  const baselineId = baselines.length ? baselines[0].baseline_id || null : null;
  const dataDate = selectedPeriod ? selectedPeriod.endDate : contextRead.payload.data_date || null;
  /* Both measurements carry one request shape, so the period series is stated at the same
     Data Date, baseline and currency as the snapshot above it. */
  const request = {
    contract_version: EVM_READ_CONTRACT,
    ...(baselineId ? { baseline_id: baselineId } : {}),
    etc_method: EVM_METHOD,
    ...(dataDate ? { data_date: dataDate } : {}),
    ...(currencyRead.currencies.length === 1 ? { currency: currencyRead.currencies[0] } : {}),
  };
  const [evmRead, seriesRead] = await Promise.all([
    postJson(`${base}/p6/earned-value`, request),
    postJson(`${base}/p6/earned-value/periods`, { ...request, contract_version: EVM_PERIOD_CONTRACT }),
  ]);
  const view = buildReportsView({
    projectId, sessionRead, contextRead, baselinesRead, periodsRead, wbsRead, currencyRead,
    evmRead, seriesRead, catalogueRead, definitionsRead, selectedPeriod,
  });
  reports = {
    ...reports,
    status: "ready",
    view,
    periodId: view.selectedPeriodId,
    request,
    sections: buildReportsSections({
      contextRead, evmRead, seriesRead, wbsRead, catalogueRead, definitionsRead, view,
    }),
    error: null,
  };
  publish("ready", "reports");
  return reports;
}

export function loadReports({ force = false } = {}) {
  if (reports.promise && !force) return reports.promise;
  const run = runReports({ periodId: reports.periodId });
  reports = { ...reports, promise: run };
  return run;
}

/* Choosing a reporting period re-measures the document. The read model answers earned value
   only at the date it is given, so the screen asks again rather than interpolating a period
   out of the figures it already has. */
export function selectReportsPeriod(periodId) {
  reports = { ...reports, periodId, promise: null };
  const run = runReports({ periodId });
  reports = { ...reports, promise: run };
  return run;
}

/* An export is a report-definition run, and this register answers no definitions, which is
   why the control is closed in the screen. Given a definition the screen really has, the run
   is the platform's own operation, and its answer — including a refusal — is what is shown. */
export async function exportReport(definitionId, format) {
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  if (!definitionId) {
    reports = {
      ...reports,
      action: { kind: "export", ok: false, code: reports.sections.definitions.state === "blocked" ? reports.sections.definitions.code : "NO_REPORT_DEFINITION", retryable: false },
    };
    publish("action", "reports");
    return { ok: false, error: reports.action.code };
  }
  const result = await postJson(
    `/api/projects/${encoded(projectId)}/reports/${encoded(definitionId)}/run`,
    { format },
  );
  reports = {
    ...reports,
    action: {
      kind: "export",
      ok: result.ok,
      code: result.ok ? null : result.error.code,
      retryable: result.ok ? false : Boolean(result.error.retryable),
    },
  };
  publish("action", "reports");
  return result;
}

/* ============================== assistant binding ============================== */

/* The Assistant environment is a conversation with a surface, so its binding has two halves: a
   read that says who the session is and which studios the workbench mounts, and an ask that sends
   the visitor's own sentence to the two routes that answer sentences. Five measured facts decide
   what the screen may say.

   * `workbench/context` answers the actor, its permissions and exactly five studios, each with its
     own capability status (`PARTIAL`, `WIRED_READ`, `WIRED_WRITE`), and `workbench/command` is
     read-only by design: it resolves a sentence to a studio and states a refusal, so witnessing it
     needs no approval and changes no revision.
   * A sentence no studio owns still answers 200, with `refusal: INTENT_NOT_RESOLVED` and a
     question. That is the platform's answer, not a transport failure, so the plan frame reads
     *ready* and prints the refusal code inside it.
   * The conversational turn route is the one surface of this environment that is closed on this
     preview: `/preview/health` states `enabled: false` (the runtime sets CUBI_AI_ACTIONS_ENABLED
     only, never CUBI_AI_ENABLED) and the route answers 503 AI_ASSISTANT_NOT_CONFIGURED, retryable,
     available_actions ["retry"] — for a well-formed body and a malformed one alike, because the
     route checks its own wiring before it parses. The frame shows that literal state instead of a
     provider's prose, and the flag is not flipped for a leg: the harness's own 5xx gate
     (`allowedAssistant503` in `e2e/preview-e2e.mjs`) tolerates this route's 503 only while the recorded
     body states that code, so composing an answer would make this run a different build than the one the
     Engineering journeys are certified against.
   * The proposal ledger is the runtime's own list. A planner sees an empty one; a viewer is refused
     with 403 AUTHORIZATION_PERMISSION_DENIED, which the ledger frame paints as served.
   * Nothing is added beside what the routes answer. The prototype's evidence table (A220/A230/
     A240/A300), its sources panel, its guardrail prose and its three thread items were authored
     copy with no route behind them — there is no thread API, only a turn that takes the history
     the client holds — so a thread here is exactly the exchanges this document sent and the answers
     it received.

   One client-observed code exists: NO_PROJECT_REVISION, used when the context answered without the
   revision the turn route requires as an integer. Following `send`, it is reported as something the
   client observed rather than dressed up as a platform answer. */

function assistantBlockedFrame(error) {
  return {
    state: "blocked",
    code: (error && error.code) || "SOURCE_UNREACHABLE",
    retryable: Boolean(error && error.retryable),
    ...(error && error.messageKey ? { messageKey: error.messageKey } : {}),
    ...(error && error.availableActions ? { availableActions: error.availableActions } : {}),
  };
}

function assistantReadyFrame(state) {
  return { state, code: null, retryable: false };
}

/* A screen that paints a contract's fields has to know it is looking at that contract. The three
   constants above are what was measured on this platform; if a route ever answers under another
   one, the members below are no longer guaranteed to mean what this screen says they mean, so the
   frame carries the client's own observation rather than guessing at the new shape. */
function contractMismatch(served, expected) {
  return Boolean(served) && served !== expected;
}

const CONTRACT_MISMATCH = { code: "CONTRACT_MISMATCH", retryable: false };

function blockedAssistant(error) {
  const sections = {};
  for (const key of ASSISTANT_SECTION_KEYS) sections[key] = assistantBlockedFrame(error);
  return sections;
}

export function assistantState() {
  return assistant;
}

export function assistantView() {
  if (assistant.view) return assistant.view;
  if (isEnvironmentBound("assistant")) return pendingAssistantView();
  return null;
}

export function assistantSections() {
  return assistant.sections;
}

function pendingAssistantView() {
  return {
    synthetic: false,
    pending: true,
    projectId: null,
    projectName: null,
    projectRevision: null,
    projectStatus: null,
    dateSystem: null,
    environment: null,
    contract: null,
    turnContract: null,
    runtimeContract: null,
    dataDate: null,
    actor: null,
    permissions: null,
    studios: [],
    proposals: [],
    proposalsError: null,
    proposalsRetryable: false,
    thread: [],
    asked: null,
    running: false,
    lastCorrelationId: null,
  };
}

function failAssistant(error) {
  assistant = {
    ...assistant,
    status: "blocked",
    view: null,
    sections: blockedAssistant(error),
    error,
  };
  publish("blocked", "assistant");
  return assistant;
}

/* The workbench's studio list is the whole truth about what the assistant can open. The fields are
   the route's own (`_studio_payload`, ai_workbench/http.py:282), including the blocked_reason the
   platform wrote for the two studios that cannot execute. */
function studioRows(payload) {
  return ((payload && payload.studios) || []).map((studio) => ({
    id: studio.id || null,
    intent: studio.intent || null,
    status: studio.status || null,
    service: studio.service || null,
    canOpen: Boolean(studio.can_open),
    canExecute: Boolean(studio.can_execute),
    blockedReason: studio.blocked_reason || null,
    helpTopic: studio.help_topic || null,
    helpStatus: studio.help_status || null,
    helpUrl: studio.help_url || null,
  }));
}

/* A plan is the command route's answer to one sentence (orchestrator.py:95-132 plus the three
   fields the HTTP layer adds). Every list member is a plain string, and the refusal, reason and
   question are the platform's own words, so they are carried verbatim. */
function planModel(payload) {
  const project = payload.project || {};
  return {
    contract: payload.contract_version || null,
    command: payload.command || null,
    intent: payload.intent || null,
    studio: payload.studio || null,
    status: payload.status || null,
    canOpen: Boolean(payload.can_open),
    canExecute: Boolean(payload.can_execute),
    refusal: payload.refusal || null,
    reason: payload.reason || null,
    objective: payload.objective == null ? null : payload.objective,
    evidence: payload.evidence == null ? null : String(payload.evidence),
    facts: (payload.facts || []).map(String),
    missingInputs: (payload.missing_inputs || []).map(String),
    assumptions: (payload.assumptions || []).map(String),
    calculated: (payload.calculated || []).map(String),
    recommendations: (payload.recommendations || []).map(String),
    constraints: (payload.constraints || []).map(String),
    questions: (payload.questions || []).map((question) => ({
      id: question && question.id ? question.id : null,
      prompt: (question && question.prompt) || null,
      allowUnknown: Boolean(question && question.allow_unknown),
      options: ((question && question.options) || []).map((option) => ({
        label: (option && option.label) || null,
        value: (option && option.value) || null,
      })),
    })),
    projectId: project.project_id || null,
    projectRevision: project.revision == null ? null : project.revision,
    correlationId: payload.correlation_id || null,
    resolvedAt: payload.resolved_at || null,
  };
}

/* A proposal record, from the runtime's own serialisation (project_lifecycle_routes.py:11415 and
   :11305, which are the same field list). Nothing is derived from it: `is_stale` and
   `requires_human_approval` are the runtime's answers, not a client's inference. */
function proposalRecord(record) {
  if (!record) return null;
  return {
    proposalId: record.proposal_id || null,
    toolName: record.tool_name || null,
    action: record.action || null,
    status: record.status || null,
    requiresHumanApproval: record.requires_human_approval == null
      ? null
      : Boolean(record.requires_human_approval),
    requestedBy: record.requested_by || null,
    decidedBy: record.decided_by == null ? null : String(record.decided_by),
    evidenceRefs: (record.evidence_refs || []).map(String),
    projectRevisionId: record.project_revision_id == null ? null : String(record.project_revision_id),
    resourceDomain: record.resource_domain || null,
    createdAt: record.created_at || null,
    updatedAt: record.updated_at || null,
    isStale: record.is_stale == null ? null : Boolean(record.is_stale),
  };
}

function proposalRows(payload) {
  return ((payload && payload.proposals) || []).map(proposalRecord).filter(Boolean);
}

/* The turn route's success shape is read from the route (project_lifecycle_routes.py:11359), not
   measured on this preview, because the composed preview keeps the provider off and every turn
   answers 503. `kind` is one of answer|query|action_proposal|clarification and `code` the language
   engine's own reason (NO_MATCH, AMBIGUOUS, MISSING_PARAMETERS, INVALID_PARAMETER,
   NO_REGISTERED_COMMANDS) — both printed verbatim, neither mapped onto a client label. */
function turnModel(payload) {
  if (!payload) return null;
  return {
    contract: payload.contract_version || null,
    kind: payload.kind || null,
    message: typeof payload.message === "string" ? payload.message : null,
    code: payload.code || null,
    language: payload.language || null,
    proposal: proposalRecord(payload.proposal),
  };
}

function assistantContextModel(payload, fallbackProjectId) {
  const project = payload.project || {};
  const permissions = payload.permissions || {};
  const actor = payload.actor || {};
  return {
    projectId: project.project_id || fallbackProjectId,
    projectName: project.name || null,
    projectRevision: project.revision == null ? null : project.revision,
    projectStatus: project.status || null,
    dateSystem: project.date_system || null,
    settingsRevision: project.settings_revision == null ? null : project.settings_revision,
    startDate: project.start_date || null,
    environment: payload.environment || null,
    contract: payload.contract_version || null,
    dataDate: payload.data_date || null,
    actor: actor.user_id
      ? { userId: actor.user_id, roles: (actor.roles || []).map(String) }
      : null,
    permissions: {
      canRead: Boolean(permissions.can_read),
      canPropose: Boolean(permissions.can_propose),
    },
    studios: studioRows(payload),
  };
}

function buildAssistantSections({ contextRead, proposalsRead, planRead, turnRead, view }) {
  return {
    head: contextRead.ok ? assistantReadyFrame("ready") : assistantBlockedFrame(contextRead.error),
    studios: contextRead.ok
      ? assistantReadyFrame(view.studios.length ? "ready" : "empty")
      : assistantBlockedFrame(contextRead.error),
    /* A frame only becomes interesting once a sentence has been sent. Before that it is honestly
       empty; once sent, a read that answered is ready even when its answer is a refusal, and a
       read the route refused keeps the route's own code. */
    plan: planRead === "pending"
      ? assistantReadyFrame("empty")
      : planRead && planRead.ok
        ? assistantReadyFrame("ready")
        : assistantBlockedFrame(planRead && planRead.error),
    turn: turnRead === "pending"
      ? assistantReadyFrame("empty")
      : turnRead && turnRead.ok
        ? assistantReadyFrame("ready")
        : assistantBlockedFrame(turnRead && turnRead.error),
    proposals: proposalsRead.ok
      ? (contractMismatch(proposalsRead.payload && proposalsRead.payload.contract_version, ACTION_RUNTIME_CONTRACT)
        ? assistantBlockedFrame(CONTRACT_MISMATCH)
        : assistantReadyFrame(view.proposals.length ? "ready" : "empty"))
      : assistantBlockedFrame(proposalsRead.error),
  };
}

/* The route caps its own request: an integer revision, a message of 1..6000 characters, at most
   twelve history entries of at most 4000 characters each and 12000 characters in all
   (project_lifecycle_routes.py:11227-11232). Trimming to those limits here keeps a long working
   session asking the route something it accepts, and drops from the oldest end so what stays is
   what the visitor last saw. */
function turnHistory() {
  const flat = [];
  for (const exchange of assistant.thread) {
    if (exchange.asked) flat.push({ role: "user", content: exchange.asked });
    const answer = exchange.turn && exchange.turn.message;
    if (answer) flat.push({ role: "assistant", content: answer });
  }
  const kept = [];
  let chars = 0;
  for (let i = flat.length - 1; i >= 0 && kept.length < MAX_TURN_HISTORY; i -= 1) {
    const content = String(flat[i].content).slice(0, 4000).trim();
    if (!content || chars + content.length > MAX_TURN_HISTORY_CHARS) break;
    chars += content.length;
    kept.unshift({ role: flat[i].role, content });
  }
  return kept;
}

/* `correlation_id` must match ^[A-Za-z0-9][A-Za-z0-9._:-]{7,63}$ (ai_workbench/http.py). The
   generated value is only a request token; the screen prints the id the server echoed back. */
function newCorrelationId() {
  const random = Math.random().toString(36).slice(2, 10).padEnd(8, "0");
  return `identity-${Date.now().toString(36)}-${random}`.slice(0, 64);
}

/* The route validates a locale against ^[a-z]{2,3}(-tag)?$ and answers LOCALE_INVALID for
   anything else, and the measured behaviour is that a Persian locale serves Persian question copy
   while `reason` stays English. The screen prints both verbatim rather than localising either. */
function localeFor(lang) {
  const value = String(lang || "").trim().toLowerCase();
  return /^[a-z]{2,3}(-[a-z0-9]+)*$/.test(value) ? value : "en";
}

async function runAssistant() {
  assistant = {
    ...assistant,
    status: "loading",
    sections: pendingSections(ASSISTANT_SECTION_KEYS),
    error: null,
  };
  publish("loading", "assistant");
  const gate = projectReadGate();
  if (!gate.allowed) return failAssistant({ code: gate.reason, retryable: false });
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  const [contextRead, proposalsRead] = await Promise.all([
    readJson(`${base}/workbench/context`),
    readJson(`${base}/ai/actions/proposals`),
  ]);
  /* The context is the spine of the whole environment: it is what names the actor, the permission
     to propose, the studios, and the revision the turn route demands. Without it there is nothing
     honest to print, so the environment blocks with the server's code. */
  if (!contextRead.ok) return failAssistant(contextRead.error);
  /* The workbench contract is what names the fields below. An answer under another one is not this
     screen's read model, so the environment blocks on the client's own observation instead of
     painting a shape it has never measured. */
  if (contractMismatch(contextRead.payload.contract_version, WORKBENCH_CONTRACT)) {
    return failAssistant(CONTRACT_MISMATCH);
  }
  const context = assistantContextModel(contextRead.payload, projectId);
  const last = assistant.thread.length ? assistant.thread[assistant.thread.length - 1] : null;
  const ledgerServed = proposalsRead.ok
    && !contractMismatch(proposalsRead.payload && proposalsRead.payload.contract_version, ACTION_RUNTIME_CONTRACT);
  const view = {
    ...pendingAssistantView(),
    pending: false,
    ...context,
    turnContract: last && last.turn && last.turn.contract ? last.turn.contract : null,
    runtimeContract: proposalsRead.ok && proposalsRead.payload.contract_version
      ? proposalsRead.payload.contract_version
      : null,
    proposals: ledgerServed ? proposalRows(proposalsRead.payload) : [],
    proposalsError: proposalsRead.ok
      ? (ledgerServed ? null : CONTRACT_MISMATCH.code)
      : proposalsRead.error.code,
    proposalsRetryable: Boolean(proposalsRead.error && proposalsRead.error.retryable),
    thread: assistant.thread,
    asked: assistant.asked,
    running: false,
    lastCorrelationId: last && last.plan ? last.plan.correlationId : null,
  };
  assistant = {
    ...assistant,
    status: "ready",
    view,
    sections: buildAssistantSections({
      contextRead, proposalsRead, planRead: "pending", turnRead: "pending", view,
    }),
    error: null,
  };
  publish("ready", "assistant");
  return assistant;
}

export function loadAssistant({ force = false } = {}) {
  if (assistant.promise && !force) return assistant.promise;
  const run = runAssistant();
  assistant = { ...assistant, promise: run };
  return run;
}

/* One sentence, two routes. The command route resolves it to a studio and the turn route answers
   it as conversation; both are asked in parallel because neither depends on the other's words, and
   each frame keeps its own outcome — a refusal from one does not erase the other's answer. */
export async function askAssistant(text, { lang = "en" } = {}) {
  const command = String(text || "").trim();
  const revision = assistant.view ? assistant.view.projectRevision : null;
  const ctx = bridgeContext() || {};
  const projectId = (assistant.view && assistant.view.projectId) || ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  const locale = localeFor(lang);
  const correlationId = newCorrelationId();
  assistant = { ...assistant, running: true, asked: command };
  publish("ask", "assistant");
  const [rawPlanRead, rawTurnRead] = await Promise.all([
    postJson(`${base}/workbench/command`, { command, locale, correlation_id: correlationId }),
    typeof revision === "number"
      ? postJson(`${base}/ai/assistant/turn`, {
        expected_revision: revision,
        message: command.slice(0, MAX_TURN_MESSAGE),
        language: locale,
        history: turnHistory(),
      })
      /* The turn route wants the revision as an integer, and the context is what names it. With no
         revision there is nothing honest to send, so the frame states the client's own observation. */
      : Promise.resolve({ ok: false, error: { code: "NO_PROJECT_REVISION", retryable: true } }),
  ]);
  const underMeasuredContract = (read, expected) => read.ok
    && !contractMismatch(read.payload && read.payload.contract_version, expected);
  const planRead = underMeasuredContract(rawPlanRead, WORKBENCH_CONTRACT)
    ? rawPlanRead
    : { ok: false, error: rawPlanRead.ok ? CONTRACT_MISMATCH : rawPlanRead.error };
  const turnRead = underMeasuredContract(rawTurnRead, TURN_CONTRACT)
    ? rawTurnRead
    : { ok: false, error: rawTurnRead.ok ? CONTRACT_MISMATCH : rawTurnRead.error };
  /* A turn that produced a proposal changed the ledger, so the list is re-read rather than
     assumed; a turn that was refused, and this preview's turn is always refused, leaves it alone. */
  let proposalsRead = null;
  if (turnRead.ok && turnRead.payload && turnRead.payload.proposal) {
    proposalsRead = await readJson(`${base}/ai/actions/proposals`);
  }
  const exchange = {
    correlationId,
    asked: command,
    locale,
    plan: planRead.ok ? planModel(planRead.payload) : null,
    planError: planRead.ok ? null : planRead.error,
    turn: turnRead.ok ? turnModel(turnRead.payload) : null,
    turnError: turnRead.ok ? null : turnRead.error,
    resolvedAt: planRead.ok && planRead.payload.resolved_at ? planRead.payload.resolved_at : null,
  };
  const thread = [...assistant.thread, exchange];
  const last = proposalsRead && proposalsRead.ok
    && !contractMismatch(proposalsRead.payload.contract_version, ACTION_RUNTIME_CONTRACT)
    ? proposalsRead
    : null;
  const sections = {
    ...assistant.sections,
    plan: planRead.ok ? assistantReadyFrame("ready") : assistantBlockedFrame(planRead.error),
    turn: turnRead.ok ? assistantReadyFrame("ready") : assistantBlockedFrame(turnRead.error),
    ...(proposalsRead
      ? {
        proposals: last
          ? assistantReadyFrame(proposalRows(last.payload).length ? "ready" : "empty")
          : assistantBlockedFrame(proposalsRead.ok ? CONTRACT_MISMATCH : proposalsRead.error),
      }
      : {}),
  };
  assistant = {
    ...assistant,
    status: "ready",
    running: false,
    asked: command,
    thread,
    sections,
    error: null,
    view: assistant.view
      ? {
        ...assistant.view,
        pending: false,
        thread,
        asked: command,
        running: false,
        /* The turn contract is stated only once a turn has actually answered under it, so the
           header never claims a contract the route refused to serve. */
        turnContract: turnRead.ok ? turnRead.payload.contract_version || null : assistant.view.turnContract,
        lastCorrelationId: exchange.plan ? exchange.plan.correlationId : correlationId,
        ...(last
          ? {
            proposals: proposalRows(last.payload),
            proposalsError: null,
            runtimeContract: last.payload.contract_version || null,
          }
          : {}),
      }
      : assistant.view,
  };
  publish("asked", "assistant");
  return { ok: planRead.ok && turnRead.ok, plan: planRead.ok, turn: turnRead.ok };
}

/* The thread is cleared in the browser only. No route is called, because the platform keeps no
   thread to delete (design map §4 item 5), and the four read frames keep the states the last reads
   gave them rather than falling back to a sample. */
export function clearAssistantThread() {
  assistant = {
    ...assistant,
    asked: null,
    thread: [],
    sections: {
      ...assistant.sections,
      plan: assistantReadyFrame("empty"),
      turn: assistantReadyFrame("empty"),
    },
    view: assistant.view
      ? { ...assistant.view, asked: null, thread: [], running: false, turnContract: null, lastCorrelationId: null }
      : null,
  };
  publish("cleared", "assistant");
}

/* ============================== provider gateway ============================== */

/* One unified provider gateway answers two routes on the same project base. The status read lists
   every SHIPPED provider with its environment-presence state, and the chat route runs one model turn
   through the gateway (Provider -> adapter -> AI Gateway -> Tool Registry -> CUBI Core API). The two
   contracts were measured on `src/construction_pm/http/project_lifecycle_routes.py` (status at
   :11253, chat at :11404). Credentials never reach this document: the status read carries the NAME
   of an environment variable and a presence boolean, and nothing else exists to print. When the
   composition is not wired the route itself answers 503 AI_PROVIDERS_NOT_CONFIGURED, which the card
   prints verbatim — the gateway's absence is a served state, not an invented one, and the native
   assistant above is unaffected by it. */

const PROVIDER_STATUS_CONTRACT = "ai-provider-status.v1";
const PROVIDER_CHAT_CONTRACT = "ai-provider-chat.v1";
/* The document keeps its recent model exchanges for context and for the screen; the route caps
   history itself, so this is a display bound, not a second validation layer. */
const MAX_PROVIDER_TURNS = 8;

let provider = {
  status: "idle",
  view: null,
  error: null,
  turns: [],
  running: false,
  draft: { mode: "auto", model: "" },
  draftTouched: false,
  promise: null,
};

export function providerState() {
  return provider;
}

/* A provider answer repaints the screen through the shared listeners, but it does not touch the
   printed context line: that line belongs to the environment read it describes, and a model turn
   refusing must not rewrite what the assistant's own reads reported. */
function publishProvider(reason) {
  if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent === "function") {
    window.dispatchEvent(new CustomEvent("cubi-identity:data", { detail: { reason } }));
  }
  for (const listener of [...listeners]) {
    try {
      listener();
    } catch {
      /* one failing subscriber must not stop the others */
    }
  }
}

function providerBase() {
  const ctx = bridgeContext() || {};
  const projectId = (assistant.view && assistant.view.projectId) || ctx.projectId || "CUBI-REF-001";
  return `/api/projects/${encoded(projectId)}`;
}

function providerStatusModel(payload) {
  return {
    contract: payload.contract_version || null,
    enabled: Boolean(payload.enabled),
    advertisedTools: Number.isFinite(payload.advertised_tools) ? payload.advertised_tools : null,
    selection: {
      mode: payload.selection && payload.selection.mode === "manual" ? "manual" : "auto",
      model: String((payload.selection && payload.selection.model) || ""),
    },
    providers: (payload.providers || []).map((entry) => ({
      providerId: entry.provider_id || null,
      displayName: entry.display_name || entry.provider_id || "—",
      configured: Boolean(entry.configured),
      // §6 operator switch; absent (older server) counts as enabled.
      enabled: entry.enabled !== false,
      health: (entry.health && entry.health.state) || null,
      models: (entry.models || []).map((model) => ({
        modelId: model.model_id || null,
        displayName: model.display_name || model.model_id || "—",
        providerId: entry.provider_id || null,
        toolCalling: Boolean(model.tool_calling),
        reasoning: Boolean(model.reasoning),
      })),
    })),
  };
}

async function runProviderStatus() {
  provider = { ...provider, status: "loading", error: null };
  publishProvider("provider-loading");
  const gate = projectReadGate();
  if (!gate.allowed) return failProvider({ code: gate.reason, retryable: false });
  const read = await readJson(`${providerBase()}/ai/provider/status`);
  if (!read.ok) return failProvider(read.error);
  if (contractMismatch(read.payload.contract_version, PROVIDER_STATUS_CONTRACT)) return failProvider(CONTRACT_MISMATCH);
  const view = providerStatusModel(read.payload);
  provider = {
    ...provider,
    status: "ready",
    view,
    error: null,
    /* Until the visitor chooses, the draft mirrors the selection the server remembers; after a
       reload that memory is empty again, and Auto is the honest default it falls back to. */
    draft: provider.draftTouched ? provider.draft : { mode: view.selection.mode, model: view.selection.model },
  };
  publishProvider("provider-ready");
  return provider;
}

function failProvider(error) {
  provider = { ...provider, status: "blocked", view: null, error };
  publishProvider("provider-blocked");
  return provider;
}

export function loadProviderStatus({ force = false } = {}) {
  if (provider.promise && !force) return provider.promise;
  const run = runProviderStatus();
  provider = { ...provider, promise: run };
  return run;
}

/* The two controls below are the whole selection surface: Auto lets the router choose per message,
   Manual pins one model id and the route refuses — with its own code — when that model's provider
   has no credential. Neither control writes anything by itself; the choice travels with the next
   sentence, which is where the server remembers it. */
export function setProviderMode(mode) {
  const next = mode === "manual" ? "manual" : "auto";
  provider = {
    ...provider,
    draftTouched: true,
    draft: next === "auto" ? { mode: "auto", model: "" } : provider.draft,
  };
  publishProvider("provider-mode");
}

export function setProviderModel(model) {
  const value = String(model || "").slice(0, 64);
  provider = { ...provider, draftTouched: true, draft: { mode: "manual", model: value } };
  publishProvider("provider-model");
}

function providerResultModel(payload) {
  const routing = payload.routing || {};
  const usage = payload.usage || {};
  return {
    contract: payload.contract_version || null,
    kind: payload.kind || null,
    text: String(payload.text || ""),
    providerId: payload.provider_id || null,
    modelId: payload.model_id || null,
    steps: Number.isFinite(payload.steps) ? payload.steps : null,
    switchedFrom: payload.switched_from || null,
    mode: routing.mode || null,
    reason: routing.reason || null,
    considered: Array.isArray(routing.considered) ? routing.considered.length : null,
    tools: (payload.tools || []).map((tool) => ({
      tool: tool.tool || null,
      outcome: tool.outcome || null,
      proposalId: tool.proposal_id || null,
      detail: tool.detail || null,
    })),
    pendingProposals: (payload.pending_proposals || []).map(String),
    usage: {
      prompt: Number.isFinite(usage.prompt_tokens) ? usage.prompt_tokens : null,
      completion: Number.isFinite(usage.completion_tokens) ? usage.completion_tokens : null,
      total: Number.isFinite(usage.total_tokens) ? usage.total_tokens : null,
    },
    error: payload.error && payload.error.code
      ? { code: String(payload.error.code), message: String(payload.error.message || ""), retryable: Boolean(payload.error.retryable) }
      : null,
  };
}

/* Only plain user/assistant text replays, and only real answers: a truncated or refused turn's
   partial words are not handed back as if the model had finished. The route re-caps history —
   tool results and reasoning are server-owned and cannot be injected through this seam. */
function providerHistory() {
  const flat = [];
  for (const exchange of provider.turns) {
    if (exchange.asked) flat.push({ role: "user", content: exchange.asked });
    const answer = exchange.result && exchange.result.kind === "answer" ? exchange.result.text : "";
    if (answer) flat.push({ role: "assistant", content: answer });
  }
  const kept = [];
  let chars = 0;
  for (let i = flat.length - 1; i >= 0 && kept.length < MAX_TURN_HISTORY; i -= 1) {
    const content = String(flat[i].content).slice(0, 4000).trim();
    if (!content || chars + content.length > MAX_TURN_HISTORY_CHARS) break;
    chars += content.length;
    kept.unshift({ role: flat[i].role, content });
  }
  return kept;
}

/* A refused or failed provider turn still answers under the chat contract (503 unavailable,
   502 failed), and the refusal's own code is the honest content of the card. `send` would drop a
   non-2xx payload and report only HTTP_x, so this seam keeps the payload beside the status. */
async function postProviderChat(path, body) {
  const headers = { Accept: "application/json", "Content-Type": "application/json" };
  const token = csrfToken();
  if (token) headers[CSRF_HEADER] = token;
  let response;
  try {
    response = await fetch(path, {
      method: "POST",
      credentials: "same-origin",
      cache: "no-store",
      headers,
      body: JSON.stringify(body),
    });
  } catch {
    return { ok: false, status: 0, payload: null, error: { code: "NETWORK_UNREACHABLE", retryable: true } };
  }
  let payload = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  return {
    ok: response.ok,
    status: response.status,
    payload,
    error: response.ok
      ? null
      : {
        code: (payload && ((payload.error && payload.error.code) || payload.code)) || `HTTP_${response.status}`,
        retryable: Boolean(payload && payload.error && payload.error.retryable),
      },
  };
}

export async function askProvider(text, { lang = "en" } = {}) {
  const command = String(text || "").trim();
  if (!command) return null;
  const revision = assistant.view ? assistant.view.projectRevision : null;
  const base = providerBase();
  const locale = localeFor(lang);
  const mode = provider.draft.mode === "manual" ? "manual" : "auto";
  const model = mode === "manual" ? provider.draft.model : "";
  provider = { ...provider, running: true };
  publishProvider("provider-ask");
  const read = typeof revision === "number"
    ? await postProviderChat(`${base}/ai/provider/chat`, {
      expected_revision: revision,
      message: command.slice(0, MAX_TURN_MESSAGE),
      language: locale,
      mode,
      ...(model ? { model } : {}),
      history: providerHistory(),
    })
    /* The chat route wants the revision as an integer and the workbench context is what names it.
       With no context there is nothing honest to send, so the card states the client's own
       observation instead of asking a route it knows will refuse. */
    : { ok: false, status: 0, payload: null, error: { code: "NO_PROJECT_REVISION", retryable: true } };
  const served = Boolean(read.payload && read.payload.contract_version === PROVIDER_CHAT_CONTRACT);
  const exchange = {
    asked: command,
    locale,
    result: served ? providerResultModel(read.payload) : null,
    error: served ? null : (read.ok ? CONTRACT_MISMATCH : read.error),
  };
  provider = {
    ...provider,
    running: false,
    turns: [...provider.turns, exchange].slice(-MAX_PROVIDER_TURNS),
    draft: served && read.payload.selection
      ? {
        mode: read.payload.selection.mode === "manual" ? "manual" : "auto",
        model: String(read.payload.selection.model || ""),
      }
      : provider.draft,
  };
  /* A turn that filed proposals changed the ledger, so the list is re-read rather than assumed;
     a turn that was refused or answered without proposals leaves the frame alone. */
  if (served && (read.payload.pending_proposals || []).length) {
    const proposalsRead = await readJson(`${base}/ai/actions/proposals`);
    const ledgerServed = proposalsRead.ok
      && !contractMismatch(proposalsRead.payload && proposalsRead.payload.contract_version, ACTION_RUNTIME_CONTRACT);
    assistant = {
      ...assistant,
      sections: {
        ...assistant.sections,
        proposals: ledgerServed
          ? assistantReadyFrame(proposalRows(proposalsRead.payload).length ? "ready" : "empty")
          : assistantBlockedFrame(proposalsRead.ok ? CONTRACT_MISMATCH : proposalsRead.error),
      },
      view: assistant.view
        ? {
          ...assistant.view,
          ...(ledgerServed
            ? {
              proposals: proposalRows(proposalsRead.payload),
              proposalsError: null,
              runtimeContract: proposalsRead.payload.contract_version || null,
            }
            : { proposalsError: proposalsRead.ok ? CONTRACT_MISMATCH.code : proposalsRead.error.code }),
        }
        : assistant.view,
    };
  }
  publishProvider("provider-asked");
  return exchange;
}

/* ============================== workbench binding ============================== */

/* The Workbench is the screen a visitor lands on, so it is bound last and to reads that already
   exist: nothing here opens a new endpoint, a new table or a new engine, and the one write the
   screen offers is a verb a bound route already answers. Seven measured facts decide
   what this screen may say.

   * `workbench/context` (`cubi-ai-workbench.v1`) is the spine: it names the project, its revision
     and status, the data date the platform is answering as of, the environment, the actor and the
     two permissions. The assistant binding already maps that payload, so the Workbench reads the
     same mapper rather than a second copy of the field list.
   * `/api/projects` answers five register rows. The fields a landing screen can print are the ones
     the register states — `project_id`, `name`, `status`, `business_domain`, `start_date`,
     `revision`, `primary_calendar_id`, `date_system`, `checkout_state` — and no completion
     percentage, budget or health band, because the register states none.
   * `/api/session/portfolio` (`cubi-portfolio-selection.v1`) is the only route that states a
     project count, and it states it per portfolio with the `source` that produced it, plus
     `current`, `persisted`, `current_project_count` and `total_project_count`. The pulse cells are
     those served numbers; no band, trend or overrun is computed here.
   * That same route answers the choice: `selectPortfolioGroup` below posts `{portfolio_key}` to
     `/api/session/portfolio`, which is the write the platform already dispatches and already
     refuses with its own literal codes. It is a session-scoped choice, not tenant data — the
     reason the route is absent from `privilege_gates` — so the screen states it as a preference
     whose `persisted` member the route itself reports.
   * `/risks` (`p6-risk-api.v1`) is the only read on this environment that states a date something
     is due: `response_due_date`, beside the served `title`, `exposure_level`, `score`, `status`,
     `response_strategy` and `response_owner`. The rows are sorted by that served date, which is an
     ordering of served rows and not a derived value.
   * No route serves an agenda, a pinned-project list or a next-action queue. Measured on the
     composed runtime, `tasks`, `milestones`, `news`, `decisions` and `p6/layouts` answer 404
     ROUTE_NOT_FOUND and `p6/calendar-exceptions` likewise, so the prototype's three timed agenda
     rows, its "Pinned projects · Selected by you" claim and its three impact-sorted next actions
     are deleted rather than relabelled. What replaces the action list is the studio list the
     context itself mounts, in the platform's own words.
   * `reports/prepared_by` and the sample `reports` object in `data.js` are printed by no bound
     screen: the Reports environment takes its actor from the session and the workbench context.

   One client-observed cap exists: MAX_WORKBENCH_ROWS register rows and MAX_WORKBENCH_DUE risk rows
   are painted, and `view.registerTruncated` / `view.dueTruncated` state that the read sent more than
   that. `view.registerCount` and `view.dueCount` carry the served totals, so the screen can say how
   many rows the platform answered rather than leaving a cut invisible. */

function blockedWorkbench(error) {
  const sections = {};
  for (const key of WORKBENCH_SECTION_KEYS) sections[key] = assistantBlockedFrame(error);
  return sections;
}

export function workbenchState() {
  return workbench;
}

export function workbenchView() {
  if (workbench.view) return workbench.view;
  if (isEnvironmentBound("workbench")) return pendingWorkbenchView();
  return null;
}

export function workbenchSections() {
  return workbench.sections;
}

function pendingWorkbenchView() {
  return {
    synthetic: false,
    pending: true,
    contract: null,
    environment: null,
    dataDate: null,
    actor: null,
    permissions: null,
    projectId: null,
    projectName: null,
    projectRevision: null,
    projectStatus: null,
    startDate: null,
    dateSystem: null,
    settingsRevision: null,
    studios: [],
    register: [],
    registerCount: 0,
    registerTruncated: false,
    portfolio: null,
    portfolioError: null,
    risks: [],
    risksError: null,
    risksContract: null,
    due: [],
    dueCount: 0,
    dueTruncated: false,
    reads: { register: 0, portfolios: 0, risks: 0, studios: 0 },
  };
}

/* A register row, field for field, from the answer measured on the composed runtime. A member the
   register does not state stays absent here rather than being filled in: the screen has to be able
   to tell "the platform answered nothing for this" apart from a value it did answer. */
function workbenchRegisterModel(payload) {
  return (payload.projects || []).map((row) => ({
    projectId: row.project_id || null,
    name: row.name || null,
    status: row.status || null,
    domain: row.business_domain || null,
    startDate: row.start_date || null,
    revision: row.revision == null ? null : row.revision,
    calendarId: row.primary_calendar_id || null,
    dateSystem: row.date_system || null,
    checkoutState: row.checkout_state || null,
    description: row.description ? String(row.description) : null,
  }));
}

/* The session's own portfolio selection. `project_count` and `source` are the route's numbers and
   its stated provenance for each group, so the pulse prints them instead of counting rows here. */
function workbenchPortfolioModel(payload) {
  return {
    contract: payload.contract_version || null,
    current: payload.current || null,
    persisted: payload.persisted == null ? null : Boolean(payload.persisted),
    currentProjectCount: payload.current_project_count == null ? null : payload.current_project_count,
    totalProjectCount: payload.total_project_count == null ? null : payload.total_project_count,
    portfolios: (payload.portfolios || []).map((group) => ({
      key: group.key || null,
      label: group.label || null,
      projectCount: group.project_count == null ? null : group.project_count,
      source: group.source || null,
      projectIds: (group.project_ids || []).map(String),
    })),
  };
}

/* A risk row is printed with the platform's own words only. `probability`, `impact` and `score`
   arrive as numbers from the register; they are carried, never multiplied here. */
function workbenchRiskModel(payload) {
  return (payload.risks || []).map((risk) => ({
    riskId: risk.risk_id || null,
    title: risk.title || null,
    status: risk.status || null,
    category: risk.category || null,
    exposureLevel: risk.exposure_level || null,
    probability: numberOr(risk.probability),
    impact: numberOr(risk.impact),
    score: numberOr(risk.score),
    responseStrategy: risk.response_strategy || null,
    responseOwner: risk.response_owner || null,
    responseDueDate: risk.response_due_date || null,
    dateIdentified: risk.date_identified || null,
  }));
}

/* Due items are served rows ordered by the served date. A row with no stated due date is kept, last,
   and prints an em dash rather than a guessed day; ties keep the register's own order because
   Array.prototype.sort is stable, so nothing here invents a ranking between equals. */
function workbenchDueRows(risks) {
  return risks
    .filter((risk) => risk.status !== "closed")
    .slice()
    .sort((a, b) => {
      const left = a.responseDueDate || "";
      const right = b.responseDueDate || "";
      if (left === right) return 0;
      if (!left) return 1;
      if (!right) return -1;
      return left < right ? -1 : 1;
    });
}

function buildWorkbenchView({ context, registerRead, selectionRead, risksRead }) {
  const register = registerRead.ok ? workbenchRegisterModel(registerRead.payload) : [];
  const risksServed = risksRead.ok
    && !contractMismatch(risksRead.payload.contract_version, RISK_REGISTER_CONTRACT);
  const selectionServed = selectionRead.ok
    && !contractMismatch(selectionRead.payload.contract_version, PORTFOLIO_SELECTION_CONTRACT);
  const risks = risksServed ? workbenchRiskModel(risksRead.payload) : [];
  const due = workbenchDueRows(risks);
  return {
    ...pendingWorkbenchView(),
    ...context,
    pending: false,
    register: register.slice(0, MAX_WORKBENCH_ROWS),
    registerCount: register.length,
    registerTruncated: register.length > MAX_WORKBENCH_ROWS,
    portfolio: selectionServed ? workbenchPortfolioModel(selectionRead.payload) : null,
    portfolioError: selectionRead.ok
      ? (selectionServed ? null : CONTRACT_MISMATCH.code)
      : (selectionRead.error ? selectionRead.error.code : null),
    risks,
    due: due.slice(0, MAX_WORKBENCH_DUE),
    dueCount: due.length,
    dueTruncated: due.length > MAX_WORKBENCH_DUE,
    risksError: risksRead.ok ? (risksServed ? null : CONTRACT_MISMATCH.code) : (risksRead.error ? risksRead.error.code : null),
    risksContract: risksServed ? risksRead.payload.contract_version || null : null,
    reads: {
      register: register.length,
      portfolios: selectionServed ? (selectionRead.payload.portfolios || []).length : 0,
      risks: risks.length,
      studios: context.studios.length,
    },
  };
}

/* Each of the four reads earns its own frame, built by the same frame helper the assistant binding
   introduced — a section state is one shape for the whole family, not one per environment.
   The context is the spine, and a register, selection or
   risk answer that arrived without the measured contract states the client's own observation rather
   than painting rows the contract never named. */
function buildWorkbenchSections({ contextRead, registerRead, selectionRead, risksRead, view }) {
  const servedFrame = (read, expected, empty) => {
    if (!read.ok) return assistantBlockedFrame(read.error);
    if (contractMismatch(read.payload && read.payload.contract_version, expected)) {
      return assistantBlockedFrame(CONTRACT_MISMATCH);
    }
    return assistantReadyFrame(empty ? "empty" : "ready");
  };
  return {
    context: contextRead.ok ? assistantReadyFrame("ready") : assistantBlockedFrame(contextRead.error),
    studios: contextRead.ok
      ? assistantReadyFrame(view.studios.length ? "ready" : "empty")
      : assistantBlockedFrame(contextRead.error),
    register: registerRead.ok
      ? assistantReadyFrame(view.registerCount ? "ready" : "empty")
      : assistantBlockedFrame(registerRead.error),
    portfolio: servedFrame(selectionRead, PORTFOLIO_SELECTION_CONTRACT, !view.portfolio || view.portfolio.portfolios.length === 0),
    risks: servedFrame(risksRead, RISK_REGISTER_CONTRACT, view.due.length === 0),
  };
}

async function runWorkbench() {
  workbench = {
    ...workbench,
    status: "loading",
    sections: pendingSections(WORKBENCH_SECTION_KEYS),
    error: null,
    /* A write note belongs to the load it was answered on. Re-entering the document asks the
       routes again, so the previous answer's verdict is not carried into a new one. */
    action: null,
  };
  publish("loading", "workbench");
  const gate = projectReadGate();
  if (!gate.allowed) return failWorkbench({ code: gate.reason, retryable: false });
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  const [contextRead, registerRead, selectionRead, risksRead] = await Promise.all([
    readJson(`${base}/workbench/context`),
    readJson("/api/projects"),
    readJson("/api/session/portfolio"),
    readJson(`${base}/risks`),
  ]);
  /* As on the assistant page, the context is what names every field below it, and without it there
     is nothing honest for a landing screen to say — so the environment blocks on the server's code
     instead of painting the rows a register read happened to return. */
  if (!contextRead.ok) return failWorkbench(contextRead.error);
  if (contractMismatch(contextRead.payload.contract_version, WORKBENCH_CONTRACT)) {
    return failWorkbench(CONTRACT_MISMATCH);
  }
  const context = assistantContextModel(contextRead.payload, projectId);
  const view = buildWorkbenchView({ context, registerRead, selectionRead, risksRead });
  workbench = {
    ...workbench,
    status: "ready",
    view,
    sections: buildWorkbenchSections({ contextRead, registerRead, selectionRead, risksRead, view }),
    error: null,
  };
  publish("ready", "workbench");
  return workbench;
}

function failWorkbench(error) {
  workbench = {
    ...workbench,
    status: "blocked",
    view: null,
    sections: blockedWorkbench(error),
    error,
  };
  publish("blocked", "workbench");
  return workbench;
}

export function loadWorkbench({ force = false } = {}) {
  if (workbench.promise && !force) return workbench.promise;
  const run = runWorkbench();
  workbench = { ...workbench, promise: run };
  return run;
}

/* ============================== the shell's actor ==============================

   The user chip is the one identity surface that belongs to the shell rather than to an
   environment, so it is named by the routes every environment already reads instead of by a
   string this document writes down. Measured contract: `GET /api/session` answers the session
   flat — user_id, tenant_id, roles, expires_at — and no display name
   (construction_pm/http/project_lifecycle_routes.py:1988), while the platform's own name for a
   user lives in the enterprise catalogue, `GET /api/enterprise/users`, whose seeded rows set
   `display_name` to `display_name or user_id` (construction_pm/enterprise_workbench_http.py:264).
   The chip repeats that same fallback rather than composing a person in the browser, and it says
   which of the two answered so a witness can refuse the claim instead of trusting it. */

const ACTOR_USERS_CONTRACT = "cubi-enterprise-users.v1";

let actor = {
  status: "idle",
  promise: null,
  userId: null,
  displayName: null,
  nameSource: null,
  initials: "",
  roles: [],
  tenantId: null,
  code: null,
  retryable: false,
};

export function identityActorState() {
  return actor;
}

/* Initials are a rendering of a name the platform chose, never a rendering of an identifier:
   a user_id is a key, and dressing it up as a person's initials would be the same invention in
   one letter instead of two. So the chip shows initials only when the catalogue answered. */
function initialsOf(name) {
  const words = String(name || "").trim().split(/[\s-]+/).filter(Boolean);
  if (!words.length) return "";
  return words.slice(0, 2).map((word) => [...word][0].toUpperCase()).join("");
}

async function runActor() {
  const session = await readJson("/api/session");
  if (!session.ok) {
    /* Without the session there is nothing served to say, so the chip keeps its unresolved
       state and prints the route's own code rather than a placeholder identity. */
    actor = {
      ...actor,
      status: "blocked",
      userId: null, displayName: null, nameSource: null, roles: [], tenantId: null,
      code: session.error.code,
      retryable: Boolean(session.error.retryable),
    };
    publish("actor-blocked");
    return actor;
  }
  const base = sessionActor(session.payload) || { userId: null, roles: [], tenantId: null };
  const users = await readJson("/api/enterprise/users", { limit: 200 });
  const contractOk = users.ok && !contractMismatch(users.payload.contract_version, ACTOR_USERS_CONTRACT);
  const row = contractOk
    ? (users.payload.items || []).find((item) => String((item && item.user_id) || "") === String(base.userId)) || null
    : null;
  const stored = row && typeof row.display_name === "string" && row.display_name.trim()
    ? row.display_name.trim()
    : null;
  actor = {
    status: "ready",
    promise: actor.promise,
    userId: base.userId,
    /* `nameSource` is the chip's own condition: which route named this actor. */
    displayName: stored || base.userId,
    nameSource: stored ? "enterprise-users" : "session-user-id",
    initials: stored ? initialsOf(stored) : "",
    roles: (base.roles || []).map(String),
    tenantId: base.tenantId,
    code: users.ok ? (contractOk ? (row ? null : "ACTOR_NOT_IN_CATALOGUE") : "CONTRACT_MISMATCH") : users.error.code,
    retryable: users.ok ? false : Boolean(users.error.retryable),
  };
  publish("actor");
  return actor;
}

export function loadIdentityActor({ force = false } = {}) {
  if (actor.promise && !force) return actor.promise;
  const run = runActor();
  actor = { ...actor, promise: run };
  return run;
}

/* ============================== the session's group write ==============================

   Choosing a platform group is the one write this environment offers, and it is a write the
   selection route already documents rather than a new endpoint: the dispatch at
   src/construction_pm/http/project_lifecycle_routes.py:2096 answers GET, PUT and POST for
   `/api/session/portfolio` on one handler, and states in its own comment that PUT is canonical
   while POST answers the identical single-value write "because the client transport guarantees
   post() and only optionally put()". The identity transport is that client — `postJson` at
   source.js:133 is the only verb it has — so this screen posts, exactly as the workspace's own
   `storePortfolioSelection` does when its host has no `put` (apps/web/src/workspace-portfolio.ts).
   Nothing is added to the server, no table and no second store: the choice persists on the login
   session under the same `cubi-portfolio-selection.v1` contract the pulse already reads.

   A choice changes what the other reads answer — `/api/projects` narrows through the same
   selection, which is why the route states `current_project_count` beside
   `total_project_count` — so a successful write re-asks the four routes instead of re-filtering
   the rows the page happens to hold. The note the card prints afterwards is the re-read answer's
   own `current`, never the key that was clicked, and a refusal keeps the literal code the route
   chose: PORTFOLIO_REQUEST_INVALID, PORTFOLIO_KEY_UNKNOWN, PORTFOLIO_STORE_UNAVAILABLE, or a
   `PortfolioSelectionError` message, all carried through `send()` untouched. */
export async function selectPortfolioGroup(portfolioKey) {
  const requested = String(portfolioKey || "");
  workbench = {
    ...workbench,
    action: { kind: "portfolio", pending: true, ok: null, code: null, retryable: false },
  };
  publish("action", "workbench");
  const result = await postJson("/api/session/portfolio", { portfolio_key: requested });
  const action = {
    kind: "portfolio",
    pending: false,
    ok: result.ok,
    code: result.ok ? null : (result.error ? result.error.code : null),
    retryable: result.ok ? false : Boolean(result.error && result.error.retryable),
  };
  if (result.ok) {
    await loadWorkbench({ force: true });
    /* The route's own answer is what names the group now in force. If the re-read could not say,
       the note says so by printing nothing rather than repeating the click as a fact. */
    const served = workbench.view && workbench.view.portfolio ? workbench.view.portfolio.current : null;
    action.key = served;
  } else {
    action.key = requested;
  }
  workbench = { ...workbench, action };
  publish("action", "workbench");
  return result;
}

export function workbenchAction() {
  return workbench.action;
}

/* ============================== the resources pool (map item 21) ==============================

   Engineering's Resources screen was the last surface this document still let present a pool it
   shipped itself: `screens-core.js:829` handed `resources.js` fourteen sample crews, six roles and
   twenty-five assignments, and the screen printed them under the heading "resource pool" as though
   they belonged to a project. The platform does keep a resource register, and this runtime answers it.
   Measured on the composed preview (`construction_pm.preview.runtime.open_preview_runtime`, fresh
   SQLite, admin session), for `CUBI-REF-001`:

     · `GET /api/projects/{p}/p6/resources` → 200, 40 rows, envelope `{contract_version, resources}`,
       each row `{contract_version: "p6-resource-api.v1", kind: "p6_resource", scope, resource}` and
       `resource` carrying exactly `resource_id, name, resource_type, parent_resource_id, calendar_id,
       default_units_per_time, unit_of_measure, email, is_active, record_revision`
       (http/project_lifecycle_routes.py:3453 matched, :3477-3480 built).
     · `GET …/p6/resource-assignments` → 200, 240 rows, `p6-resource-read-api.v1`, the roll-up this
       screen's Units and Cost columns had been inventing.
     · `GET …/p6/resource-spreads` → **404 `ROUTE_NOT_FOUND`, `retryable: false`,
       `message_key: "error.route.not_found"`** — the route is composed only when its API kwarg is
       present (`http/project_lifecycle_routes.py:10277`), and this preview does not pass it. So the
       usage curve is refused by the server, not by this document: the first refusal in this line that
       a booted page witnesses rather than a fixture scripts.
     · `?limit=3` on the pool read still answers 40 rows — the same ignored parameter item 19 measured
       on `/p6/activities`, so the pool census has to count what arrived, not what was asked for.
     · anonymous → 401 `SESSION_REQUIRED`, planner and viewer → 200: the register is not role-gated on
       this composition, so no permission state is claimed here.

   Nothing in this block falls back to the sample pool. A row the platform did not answer is absent
   from the table; a field the rows did not carry is counted as absent and said so; the curve card
   paints the route's own code. */

const RESOURCE_POOL_CONTRACT = "p6-resource-api.v1";
const RESOURCE_ASSIGNMENT_CONTRACT = "p6-resource-read-api.v1";
const RESOURCES_SECTION_KEYS = ["pool", "assignments", "usage"];

let resources = { status: "idle", view: null, sections: pendingSections(RESOURCES_SECTION_KEYS), error: null, promise: null };

/** The pool row as the route answers it. Keys are the served names; nothing is renamed into a nicer shape. */
function resourceRecord(row) {
  const r = (row && row.resource) || row || {};
  return {
    id: r.resource_id == null ? "" : String(r.resource_id),
    name: r.name == null ? null : String(r.name),
    type: r.resource_type == null ? null : String(r.resource_type),
    parent: r.parent_resource_id == null || r.parent_resource_id === "" ? null : String(r.parent_resource_id),
    calendar: r.calendar_id == null || r.calendar_id === "" ? null : String(r.calendar_id),
    unitsPerTime: r.default_units_per_time == null ? null : String(r.default_units_per_time),
    unit: r.unit_of_measure == null || r.unit_of_measure === "" ? null : String(r.unit_of_measure),
    email: r.email == null || r.email === "" ? null : String(r.email),
    active: r.is_active !== false,
    revision: r.record_revision == null ? null : String(r.record_revision),
  };
}

/* Which fields the answer actually carried, counted over the rows that arrived. The screen prints this
   census beside the pool so a column that is empty because the platform is empty is never read as a
   column that is empty because this unit forgot to fill it. */
function carriedFields(rows) {
  const names = ["name", "resource_type", "parent_resource_id", "calendar_id", "default_units_per_time",
    "unit_of_measure", "email", "is_active", "record_revision"];
  const carried = {};
  for (const key of names) {
    carried[key] = rows.reduce((n, row) => {
      const v = (row && row.resource ? row.resource : row || {})[key];
      return v == null || v === "" ? n : n + 1;
    }, 0);
  }
  return { carried, of: rows.length };
}

function decimalSum(values) {
  /* The register answers money and units as decimal strings. They are added here, in the open, and the
     column header says the sum is computed by the screen — the platform never sends a roll-up. */
  let total = 0;
  let answered = 0;
  for (const value of values) {
    if (value == null || value === "") continue;
    const n = Number(value);
    if (!Number.isFinite(n)) continue;
    total += n;
    answered += 1;
  }
  return { total, answered };
}

function buildResourcesView({ projectId, poolRead, assignmentsRead, usageRead }) {
  const poolRows = poolRead.ok ? (poolRead.payload.resources || []) : [];
  const assignmentRows = assignmentsRead.ok ? (assignmentsRead.payload.assignments || []) : [];
  const roll = new Map();
  for (const row of assignmentRows) {
    const a = (row && row.assignment) || row || {};
    const id = a.resource_id == null ? "" : String(a.resource_id);
    if (!id) continue;
    if (!roll.has(id)) roll.set(id, { assignments: 0, activities: new Set(), roles: new Set(), units: [], planned: [], actual: [] });
    const bucket = roll.get(id);
    bucket.assignments += 1;
    if (a.activity_id) bucket.activities.add(String(a.activity_id));
    if (a.role_id) bucket.roles.add(String(a.role_id));
    bucket.units.push(a.units);
    bucket.planned.push(a.planned_cost);
    bucket.actual.push(a.actual_cost);
  }
  const rows = poolRows.map(resourceRecord).map((r) => {
    const bucket = roll.get(r.id);
    const units = bucket ? decimalSum(bucket.units) : null;
    const planned = bucket ? decimalSum(bucket.planned) : null;
    return {
      ...r,
      assignments: bucket ? bucket.assignments : 0,
      /* The ids the assignment rows name, kept as the strings the register sent so the screen can print
         them instead of a count; a count would hide which activity or role it came from. */
      activities: bucket ? [...bucket.activities].sort() : [],
      roleIds: bucket ? [...bucket.roles].sort() : [],
      units: units ? units.total : null,
      unitsAnswered: units ? units.answered : 0,
      plannedCost: planned ? planned.total : null,
      costAnswered: planned ? planned.answered : 0,
    };
  });
  const childCounts = new Map();
  for (const r of rows) if (r.parent) childCounts.set(r.parent, (childCounts.get(r.parent) || 0) + 1);
  for (const r of rows) r.children = childCounts.get(r.id) || 0;
  const assignedButAbsent = [...roll.keys()].filter((id) => !rows.some((r) => r.id === id)).length;
  return {
    synthetic: false,
    pending: false,
    projectId,
    contract: poolRead.ok ? poolRead.payload.contract_version || null : null,
    revision: poolRead.ok && poolRead.payload.resources && poolRead.payload.resources[0]
      && poolRead.payload.resources[0].scope ? poolRead.payload.resources[0].scope.project_revision ?? null : null,
    /* The register answers no "as of" date for a pool: `record_revision` is per row and the scope
       carries a project revision, not a data date. The field exists because the printed status line
       reads it for every environment, and here it reads as nothing rather than as a date invented. */
    dataDate: null,
    rows,
    poolError: poolRead.ok ? (contractMismatch(poolRead.payload && poolRead.payload.contract_version, RESOURCE_POOL_CONTRACT) ? CONTRACT_MISMATCH.code : null) : (poolRead.error ? poolRead.error.code : null),
    assignmentContract: assignmentsRead.ok ? assignmentsRead.payload.contract_version || null : null,
    assignmentError: assignmentsRead.ok
      ? (contractMismatch(assignmentsRead.payload && assignmentsRead.payload.contract_version, RESOURCE_ASSIGNMENT_CONTRACT) ? CONTRACT_MISMATCH.code : null)
      : (assignmentsRead.error ? assignmentsRead.error.code : null),
    usageError: usageRead.ok ? null : (usageRead.error ? usageRead.error.code : "SOURCE_UNREACHABLE"),
    usageRetryable: Boolean(usageRead.error && usageRead.error.retryable),
    usageMessageKey: usageRead.error && usageRead.error.messageKey ? usageRead.error.messageKey : null,
    carried: carriedFields(poolRows),
    reads: {
      pool: poolRows.length,
      assignments: assignmentRows.length,
      /* The rows the assignment register names that the pool does not list: the answer's own
         disagreement, stated rather than repaired in the browser. */
      assignmentsWithoutPoolRow: assignedButAbsent,
      usageStatus: usageRead.ok ? 200 : usageRead.status || null,
    },
  };
}

function buildResourcesSections({ poolRead, assignmentsRead, usageRead, view }) {
  const servedFrame = (read, expected, empty) => {
    if (!read.ok) return assistantBlockedFrame(read.error);
    if (contractMismatch(read.payload && read.payload.contract_version, expected)) return assistantBlockedFrame(CONTRACT_MISMATCH);
    return assistantReadyFrame(empty ? "empty" : "ready");
  };
  return {
    pool: servedFrame(poolRead, RESOURCE_POOL_CONTRACT, view.rows.length === 0),
    assignments: servedFrame(assignmentsRead, RESOURCE_ASSIGNMENT_CONTRACT, view.reads.assignments === 0),
    usage: usageRead.ok
      ? assistantReadyFrame("ready")
      : assistantBlockedFrame({ code: usageRead.error ? usageRead.error.code : "SOURCE_UNREACHABLE", retryable: usageRead.error ? usageRead.error.retryable : false, messageKey: usageRead.error ? usageRead.error.messageKey : null }),
  };
}

async function runResources() {
  resources = { ...resources, status: "loading", sections: pendingSections(RESOURCES_SECTION_KEYS), error: null, view: null };
  publish("loading", "resources");
  const gate = projectReadGate();
  if (!gate.allowed) return failResources({ code: gate.reason, retryable: false });
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  const [poolRead, assignmentsRead, usageRead] = await Promise.all([
    readJson(`${base}/p6/resources`),
    readJson(`${base}/p6/resource-assignments`),
    readJson(`${base}/p6/resource-spreads`),
  ]);
  /* The pool is the spine: without it there is no id for an assignment to hang on, and the screen
     would be inventing the very join this unit exists to remove. */
  if (!poolRead.ok) return failResources(poolRead.error);
  if (contractMismatch(poolRead.payload && poolRead.payload.contract_version, RESOURCE_POOL_CONTRACT)) {
    return failResources(CONTRACT_MISMATCH);
  }
  const view = buildResourcesView({ projectId, poolRead, assignmentsRead, usageRead });
  resources = { ...resources, status: "ready", view, error: null, sections: buildResourcesSections({ poolRead, assignmentsRead, usageRead, view }) };
  publish("ready", "resources");
  return resources;
}

function failResources(error) {
  const sections = {};
  for (const key of RESOURCES_SECTION_KEYS) sections[key] = assistantBlockedFrame(error);
  resources = { ...resources, status: "blocked", view: null, sections, error };
  publish("blocked", "resources");
  return resources;
}

export function loadResources({ force = false } = {}) {
  if (resources.promise && !force) return resources.promise;
  const run = runResources();
  resources = { ...resources, promise: run };
  return run;
}

export function resourcesState() {
  return resources;
}

export function resourcesView() {
  if (resources.view) return resources.view;
  if (isEnvironmentBound("resources")) return pendingResourcesView();
  return null;
}

export function resourcesSections() {
  return resources.sections;
}

/* Empty on purpose: a bound screen shows a frame, not a row, until the platform answers. */
function pendingResourcesView() {
  return {
    synthetic: false,
    pending: true,
    projectId: null,
    contract: null,
    revision: null,
    dataDate: null,
    rows: [],
    poolError: null,
    assignmentContract: null,
    assignmentError: null,
    usageError: null,
    usageRetryable: false,
    usageMessageKey: null,
    carried: { carried: {}, of: 0 },
    reads: { pool: 0, assignments: 0, assignmentsWithoutPoolRow: 0, usageStatus: null },
  };
}

/* ============================== the activities schedule (map item 22) ==============================

   The Activities tab is the surface this document has described most often and bound least: it is the
   tab whose header count `screens-core.js:338` printed as the literal 17, whose rows come from
   `data.js:102` (seventeen authored activities, each with a float, an EUR cost, a baseline finish and a
   start date the platform never answers), and whose logic panel is drawn from `data.js:204` links. The
   platform does keep an activity master, and this runtime answers it. Measured on the composed preview
   (`construction_pm.preview.runtime.open_preview_runtime`, fresh SQLite, planner session), 2026-12-28:

     · `GET /api/projects/{p}/p6/activities` → 200, envelope `{contract_version, activities}`, row
       `{contract_version: "p6-activity-master-api.v1", kind: "p6_activity_master", scope, activity}`;
       the `activity` member carries exactly the 25 keys `_dto` builds
       (`p6_activity_master_api.py:55-91`), `duration_value` as a decimal string, `percent_complete` as a
       float, dates as ISO or null, and **no as-of date and no planned start anywhere in it**.
     · Rows answer per project: the register's `CUBI-REF-*` projects answer 0, and the two preview
       fixtures answer 14 (`preview-rps-01`) and 6 (`preview-nse-02`) — 20 in the seeded table, which is
       the figure `apps/web/e2e/preview-e2e.mjs:6273` asserts on. So the tab's census counts what the
       route answered for the project under the visitor's eyes, and a register project reads as empty.
     · `GET …/p6/wbs` → 200, `p6-wbs-master-api.v1`, rows `{kind, wbs:{wbs_id, parent_kind, parent_wbs_id,
       code, name, sequence_number, record_revision, status, percent_complete_technique, percent_complete}}`
       (`p6_wbs_master_api.py:77-89`, envelope at `http/project_lifecycle_routes.py:4857-4861`). That is
       the read a served `wbs_id` becomes a code through; the activity answer itself carries the id only.
     · `GET …/p6/relationships` → **200**, envelope `{contract_version, relationships}` with one row per
       edge, `{kind: "p6_relationship", scope, relationship:{relationship_id, predecessor_id,
       successor_id, relationship_type, lag_value, lag_unit, record_revision}}` (`p6_relationship_api.py:39-53`,
       envelope at `http/project_lifecycle_routes.py:5040-5042`). The handler serves it whenever the
       composition was handed a relationship repository, and this preview hands it one
       (`preview/runtime.py:3178`, into the app built at :3151; api at
       `http/production_composition.py:2238-2246`, kwarg at :2395). Measured on the booted page: 200 with
       238 rows for `CUBI-REF-003`, `lag_value` a decimal string like the duration. So the edges this tab
       paints are the platform's, and the arrows the sample drew are gone.
     · bare `GET …/p6/layouts` → **404 `ROUTE_NOT_FOUND`** as well: the layout family *is* composed here
       (`preview/runtime.py:3193`), but every layouts route is addressed `/p6/layouts/{scope}/{view_id}`
       (`http/project_lifecycle_routes.py:10987`), and an activity answer carries no layout id to ask with.
     · `?limit=3` on the activities read still answers every row — the same ignored parameter item 19 and
       item 21 measured on the other families — and `GET …/p6/activities/{id}/links` and GET on
       `…/p6/activity-operations` are 404 too, so there is nothing here for the tab to enumerate.
     · `POST …/p6/activity-operations` **is** composed (`preview/runtime.py:3163`, handler at
       `http/project_lifecycle_routes.py:4644`), so unlike the pool this screen's writes are reachable: the
       bound tab refuses them by choice, and the leg counts the absence of any non-GET in its census.

   Nothing in this block falls back to the sample schedule. A row the platform did not answer is absent;
   a `wbs_id` the node read did not list is printed as the id it is and counted; an edge whose end the
   activity read did not list is printed as the id it is and counted; the layout refusal paints the code
   the route answered; and the counts beside the table are this screen's arithmetic over the served
   `status` strings, labelled as such. */

const ACTIVITY_MASTER_CONTRACT = "p6-activity-master-api.v1";
const ACTIVITY_WBS_CONTRACT = "p6-wbs-master-api.v1";
const ACTIVITY_RELATIONSHIP_CONTRACT = "p6-relationship-api.v1";
const ACTIVITIES_SECTION_KEYS = ["activities", "wbs", "logic", "layout"];

/* The members `_dto` may answer as null. Counted row by row so a column that is empty because the
   register is empty is never read as a column that is empty because this unit forgot to fill it. */
const ACTIVITY_CARRIED_FIELDS = ["name", "short_name", "status_code", "duration_unit", "cost_account_id",
  "primary_resource_id", "actual_start", "actual_finish", "suspend_date", "resume_date", "wbs_id",
  "original_duration"];

let activitiesSchedule = {
  status: "idle", view: null, sections: pendingSections(ACTIVITIES_SECTION_KEYS), error: null, promise: null,
};

/** The activity row as the route answers it. Keys are the served names; nothing is renamed into a nicer shape. */
function activityRecord(row) {
  const a = (row && row.activity) || row || {};
  const text = (value) => (value == null || value === "" ? null : String(value));
  return {
    id: a.activity_id == null ? "" : String(a.activity_id),
    name: a.name == null ? null : String(a.name),
    shortName: text(a.short_name),
    type: text(a.activity_type),
    status: text(a.status),
    statusCode: text(a.status_code),
    /* Carried as the served decimal string. The platform builds it with str(Decimal), so "3.50" is the
       answer; coercing it here would print 3.5 and claim a figure the register did not send. */
    duration: a.duration_value == null ? null : String(a.duration_value),
    durationUnit: text(a.duration_unit),
    durationType: text(a.duration_type),
    remaining: a.remaining_duration == null ? null : a.remaining_duration,
    original: a.original_duration == null ? null : a.original_duration,
    percent: a.percent_complete == null ? null : a.percent_complete,
    percentType: text(a.percent_complete_type),
    wbsId: text(a.wbs_id),
    resource: text(a.primary_resource_id),
    costAccount: text(a.cost_account_id),
    actualStart: text(a.actual_start),
    actualFinish: text(a.actual_finish),
    remainingStart: text(a.remaining_start),
    plannedFinish: text(a.planned_finish),
    expectedFinish: text(a.expected_finish),
    suspendDate: text(a.suspend_date),
    resumeDate: text(a.resume_date),
    leveling: text(a.leveling_priority),
    revision: a.record_revision == null ? null : String(a.record_revision),
  };
}

/** The WBS node as the route answers it, reduced to what the schedule joins on. */
function activityNodeRecord(row) {
  const w = (row && row.wbs) || row || {};
  const text = (value) => (value == null || value === "" ? null : String(value));
  return {
    id: w.wbs_id == null ? "" : String(w.wbs_id),
    code: text(w.code),
    name: text(w.name),
    parent: text(w.parent_wbs_id),
    parentKind: text(w.parent_kind),
    status: text(w.status),
    revision: w.record_revision == null ? null : String(w.record_revision),
  };
}

/** The relationship edge as the route answers it: the two ends, the type, the lag, the row's own revision. */
function activityLinkRecord(row) {
  const r = (row && row.relationship) || row || {};
  const text = (value) => (value == null || value === "" ? null : String(value));
  return {
    id: r.relationship_id == null ? "" : String(r.relationship_id),
    predecessor: text(r.predecessor_id),
    successor: text(r.successor_id),
    type: text(r.relationship_type),
    /* Kept as the served decimal string for the same reason the duration is: `_dto` builds it with
       str(Decimal), so "0" is the answer and 0 would be this screen rewriting it. */
    lag: r.lag_value == null ? null : String(r.lag_value),
    lagUnit: text(r.lag_unit),
    revision: r.record_revision == null ? null : String(r.record_revision),
  };
}

function activityCarried(rows) {
  const carried = {};
  for (const key of ACTIVITY_CARRIED_FIELDS) {
    carried[key] = rows.reduce((n, row) => {
      const v = (row && row.activity ? row.activity : row || {})[key];
      return v == null || v === "" ? n : n + 1;
    }, 0);
  }
  return { carried, of: rows.length };
}

/** A refusal as the route answered it: its own code, its own retryability, its own message key. */
function refusalOf(read) {
  if (read.ok) return null;
  const error = read.error || {};
  return {
    code: error.code || "SOURCE_UNREACHABLE",
    retryable: Boolean(error.retryable),
    messageKey: error.messageKey || null,
    status: read.status || null,
  };
}

function buildActivitiesView({ projectId, scheduleRead, wbsRead, logicRead, layoutRead }) {
  const activityRows = scheduleRead.ok ? (scheduleRead.payload.activities || []) : [];
  const nodeRows = wbsRead.ok ? (wbsRead.payload.wbs_nodes || []) : [];
  const nodes = nodeRows.map(activityNodeRecord);
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const rows = activityRows.map(activityRecord).map((r) => {
    const node = r.wbsId ? byId.get(r.wbsId) : null;
    return {
      ...r,
      /* The code and name come from the node read, never from the activity row: the answer carries an id,
         and printing the id under a heading that says "code" would be this screen's invention. A node the
         read did not list leaves both null, and the row says so beside its id. */
      wbsCode: node ? node.code : null,
      wbsName: node ? node.name : null,
      nodeMissing: Boolean(r.wbsId) && !node,
    };
  });
  const statusCounts = {};
  let rowsWithoutStatus = 0;
  for (const r of rows) {
    if (r.status == null) { rowsWithoutStatus += 1; continue; }
    statusCounts[r.status] = (statusCounts[r.status] || 0) + 1;
  }
  /* The edges are the relationship read's own, folded onto the ids the activity read answered. An end the
     schedule did not list is printed as the id it is and counted rather than dropped: a disagreement inside
     the platform's answer has to stay visible, not become a shorter list this screen invented. */
  const linkRows = logicRead.ok && !contractMismatch(logicRead.payload && logicRead.payload.contract_version, ACTIVITY_RELATIONSHIP_CONTRACT)
    ? (logicRead.payload.relationships || []) : [];
  const activityIds = new Set(rows.map((r) => r.id));
  const links = linkRows.map(activityLinkRecord).map((l) => ({
    ...l,
    predMissing: Boolean(l.predecessor) && !activityIds.has(l.predecessor),
    succMissing: Boolean(l.successor) && !activityIds.has(l.successor),
  }));
  const linkTypes = {};
  const inCount = new Map();
  const outCount = new Map();
  let linksWithoutActivity = 0;
  let linksWithLag = 0;
  let linksWithoutLag = 0;
  for (const l of links) {
    const kind = l.type || "—";
    linkTypes[kind] = (linkTypes[kind] || 0) + 1;
    if (l.predMissing || l.succMissing) linksWithoutActivity += 1;
    if (l.lag == null) linksWithoutLag += 1;
    else if (Number(l.lag) !== 0) linksWithLag += 1;
    if (l.successor) inCount.set(l.successor, (inCount.get(l.successor) || 0) + 1);
    if (l.predecessor) outCount.set(l.predecessor, (outCount.get(l.predecessor) || 0) + 1);
  }
  for (const r of rows) {
    r.linkIn = inCount.get(r.id) || 0;
    r.linkOut = outCount.get(r.id) || 0;
  }
  const logic = refusalOf(logicRead);
  const layout = refusalOf(layoutRead);
  return {
    synthetic: false,
    pending: false,
    projectId,
    contract: scheduleRead.ok ? scheduleRead.payload.contract_version || null : null,
    revision: scheduleRead.ok && activityRows[0] && activityRows[0].scope
      ? activityRows[0].scope.project_revision ?? null : null,
    /* The activity master answers no data date: `scope` carries a project revision, and the dates in the
       row are the row's own. The workbench context route does serve a data_date, but borrowing it would
       date rows this read never dated, so the field reads as nothing. */
    dataDate: null,
    rows,
    nodes,
    statusCounts,
    scheduleError: scheduleRead.ok
      ? (contractMismatch(scheduleRead.payload && scheduleRead.payload.contract_version, ACTIVITY_MASTER_CONTRACT) ? CONTRACT_MISMATCH.code : null)
      : (scheduleRead.error ? scheduleRead.error.code : null),
    wbsContract: wbsRead.ok ? wbsRead.payload.contract_version || null : null,
    wbsError: wbsRead.ok
      ? (contractMismatch(wbsRead.payload && wbsRead.payload.contract_version, ACTIVITY_WBS_CONTRACT) ? CONTRACT_MISMATCH.code : null)
      : (wbsRead.error ? wbsRead.error.code : null),
    refused: { logic, layout },
    links,
    linkTypes,
    linkContract: logicRead.ok ? logicRead.payload.contract_version || null : null,
    logicError: logicRead.ok
      ? (contractMismatch(logicRead.payload && logicRead.payload.contract_version, ACTIVITY_RELATIONSHIP_CONTRACT) ? CONTRACT_MISMATCH.code : null)
      : (logicRead.error ? logicRead.error.code : null),
    carried: activityCarried(activityRows),
    reads: {
      activities: activityRows.length,
      wbs: nodeRows.length,
      /* Rows that named a node the WBS read did not list: the answer's own disagreement, stated rather
         than repaired by inventing a code. */
      activitiesWithoutWbsNode: rows.filter((r) => r.nodeMissing).length,
      rowsWithoutStatus,
      /* The same disagreement stated for the network: an edge that reaches an activity this read did not
         answer, plus how much lag the answer actually carries. */
      links: linkRows.length,
      linksWithoutActivity,
      linksWithLag,
      linksWithoutLag,
      logicStatus: logic ? logic.status : 200,
      layoutStatus: layout ? layout.status : 200,
    },
  };
}

/* The layout family is addressed `/p6/layouts/{scope}/{view_id}` on this runtime, so the collection read
   this tab makes answers with a route code and there is no contract for the frame to be checked against.
   If the address ever starts answering, the screen names that it has nothing bound to paint rather than
   handing out a ready frame over rows no card reads. */
const ACTIVITIES_LAYOUT_NOT_BOUND = { code: "LAYOUT_NOT_BOUND", retryable: false };

function buildActivitiesSections({ scheduleRead, wbsRead, logicRead, layoutRead, view }) {
  const servedFrame = (read, expected, empty) => {
    if (!read.ok) return assistantBlockedFrame(read.error);
    if (contractMismatch(read.payload && read.payload.contract_version, expected)) return assistantBlockedFrame(CONTRACT_MISMATCH);
    return assistantReadyFrame(empty ? "empty" : "ready");
  };
  /* Four frames, each stating the answer its own read gave. A read that answered is never framed as a
     refusal: the first cut of this tab did exactly that, printing SOURCE_UNREACHABLE over the 238 edges the
     platform had served a moment earlier. */
  return {
    activities: servedFrame(scheduleRead, ACTIVITY_MASTER_CONTRACT, view.rows.length === 0),
    wbs: servedFrame(wbsRead, ACTIVITY_WBS_CONTRACT, view.reads.wbs === 0),
    logic: servedFrame(logicRead, ACTIVITY_RELATIONSHIP_CONTRACT, view.reads.links === 0),
    layout: layoutRead.ok
      ? assistantBlockedFrame(ACTIVITIES_LAYOUT_NOT_BOUND)
      : assistantBlockedFrame(refusalOf(layoutRead)),
  };
}

async function runActivities() {
  activitiesSchedule = {
    ...activitiesSchedule, status: "loading", sections: pendingSections(ACTIVITIES_SECTION_KEYS), error: null, view: null,
  };
  publish("loading", "activities");
  const gate = projectReadGate();
  if (!gate.allowed) return failActivities({ code: gate.reason, retryable: false });
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  const [scheduleRead, wbsRead, logicRead, layoutRead] = await Promise.all([
    readJson(`${base}/p6/activities`),
    readJson(`${base}/p6/wbs`),
    readJson(`${base}/p6/relationships`),
    readJson(`${base}/p6/layouts`),
  ]);
  /* The schedule is the spine: without it there is no activity for a node to be printed against, and the
     screen would be inventing the very join this unit exists to remove. */
  if (!scheduleRead.ok) return failActivities(scheduleRead.error);
  if (contractMismatch(scheduleRead.payload && scheduleRead.payload.contract_version, ACTIVITY_MASTER_CONTRACT)) {
    return failActivities(CONTRACT_MISMATCH);
  }
  const view = buildActivitiesView({ projectId, scheduleRead, wbsRead, logicRead, layoutRead });
  activitiesSchedule = {
    ...activitiesSchedule,
    status: "ready",
    view,
    error: null,
    sections: buildActivitiesSections({ scheduleRead, wbsRead, logicRead, layoutRead, view }),
  };
  publish("ready", "activities");
  return activitiesSchedule;
}

function failActivities(error) {
  const sections = {};
  for (const key of ACTIVITIES_SECTION_KEYS) sections[key] = assistantBlockedFrame(error);
  activitiesSchedule = { ...activitiesSchedule, status: "blocked", view: null, sections, error };
  publish("blocked", "activities");
  return activitiesSchedule;
}

export function loadActivities({ force = false } = {}) {
  if (activitiesSchedule.promise && !force) return activitiesSchedule.promise;
  const run = runActivities();
  activitiesSchedule = { ...activitiesSchedule, promise: run };
  return run;
}

export function activitiesState() {
  return activitiesSchedule;
}

export function activitiesView() {
  if (activitiesSchedule.view) return activitiesSchedule.view;
  if (isEnvironmentBound("activities")) return pendingActivitiesView();
  return null;
}

export function activitiesSections() {
  return activitiesSchedule.sections;
}

/* Empty on purpose: a bound screen shows a frame, not a row, until the platform answers. */
function pendingActivitiesView() {
  return {
    synthetic: false,
    pending: true,
    projectId: null,
    contract: null,
    revision: null,
    dataDate: null,
    rows: [],
    nodes: [],
    statusCounts: {},
    scheduleError: null,
    wbsContract: null,
    wbsError: null,
    refused: { logic: null, layout: null },
    links: [],
    linkTypes: {},
    linkContract: null,
    logicError: null,
    carried: { carried: {}, of: 0 },
    reads: {
      activities: 0, wbs: 0, activitiesWithoutWbsNode: 0, rowsWithoutStatus: 0,
      links: 0, linksWithoutActivity: 0, linksWithLag: 0, linksWithoutLag: 0,
      logicStatus: null, layoutStatus: null,
    },
  };
}

/* ============================== Engineering · WBS tab (map item 23) ==============================

   What the platform answers here, measured on the booted preview rather than read off the handler
   (`D:/Temp/u23/probe-live.log`, `D:/Temp/u23/probe-live.mjs`, against the runtime this branch is cut from):

     · `GET …/p6/wbs` → **200**, envelope `{contract_version: "p6-wbs-master-api.v1", wbs_nodes}`, one row per
       node shaped `{contract_version, kind: "p6_wbs_master", scope, wbs, milestones}` with `wbs` carrying
       exactly the ten members `_dto` builds — `wbs_id, parent_kind, parent_wbs_id, code, name,
       sequence_number, record_revision, status, percent_complete_technique, percent_complete`
       (`p6_wbs_master_api.py:66-92`, envelope at `http/project_lifecycle_routes.py:4863-4867`). The answer
       carries **no dates and no cost anywhere**: the sample explorer this unit replaced printed a start, a
       finish, a percentage and a cost per node (`renderWbsExplorer`/`wbsNodeRow` at `317b54142`, computed over
       `eng-model.js nodeStats`), and this read does not answer them.
     · Node counts on this register: 129 for `CUBI-REF-001` (the resolver's default project, and the figure
       map item 22 printed beside 180 activities), 145 for `CUBI-REF-003`, 7 for `preview-rps-01`, 3 for
       `preview-nse-02`. Exactly one root per project (`parent_kind: "project"`), deepest chain 3 for the two
       reference projects and 1 for the fixtures, and **no node names a parent the read did not list** —
       `_visible_wbs_ids` (`p6_wbs_master_api.py:104+`) can in principle narrow a caller's set, so the
       orphan-parent case is still counted and printed rather than assumed away.
     · `percent_complete` is **null on every row of every project probed**, because the technique the register
       answers is `activities` everywhere and `_dto` computes a percentage only for the `MILESTONES`
       technique (`p6_wbs_master_api.py:70-75`). The screen therefore prints no completion figure at all —
       a zero here would be this document doing arithmetic the platform declined to do.
     · `milestones` is present on every row and **empty on every row** of this register, so the tab states the
       count it was given (0) instead of the milestone rollup the sample drew. `GET …/p6/wbs/{id}/milestones`
       does answer 200 with `kind: "p6_wbs_milestones"` for the same node, which is why the absence is
       reported as the answer's, not as a route that does not exist.
     · Codes are **not unique**. `preview-rps-01` answers the code `1` for two different nodes and
       `preview-nse-02` answers `1`, `۱`, `۲` — Latin and Persian digits side by side. Everything below keys
       on `wbs_id`; the code is printed exactly as answered, with its length and its duplicates counted.
     · `status` answers `planned` on all 404 rows probed across the four projects, so the status column here
       is the platform's answer and not the sample's four-tone badge.
     · The activity counts come from `GET …/p6/activities` (`p6-activity-master-api.v1`, the read map item 22
       bound): 180 rows name 48 distinct `wbs_id`s inside `CUBI-REF-001`'s 129 nodes and 54 inside
       `CUBI-REF-003`'s 145, and no row names a node the read did not list. So most served nodes have no
       activity under them, and the tab says which, rather than drawing a tree of only the populated branch.
     · `POST …/p6/wbs` **is** composed on this runtime and answers 201 with the created row
       (`http/project_lifecycle_routes.py:4875-4883`) — the opposite of the resource pool, where the write
       family is absent. The tab still sends nothing: the unit binds reads, and the leg counts the absence of
       any non-GET the way item 21 and item 22 count it.

   Nothing in this block falls back to `data.js wbsNodes`. A node the read did not answer is absent, a
   percentage the read left null is printed as null, and the counts beside the tree are this screen's
   arithmetic over the served `wbs_id`s, labelled as such. */

const WBS_NODE_CONTRACT = "p6-wbs-master-api.v1";
const WBS_SCHEDULE_CONTRACT = "p6-activity-master-api.v1";
const WBS_SECTION_KEYS = ["wbs", "activities"];

let wbsTree = {
  status: "idle", view: null, sections: pendingSections(WBS_SECTION_KEYS), error: null, promise: null,
};

/** The node as `/p6/wbs` answers it. Served names in, no renames into a friendlier shape. */
function wbsNodeRecord(row) {
  const w = (row && row.wbs) || row || {};
  const text = (value) => (value == null || value === "" ? null : String(value));
  /* `milestones` distinguishes "the answer carried the member and it was empty" from "the answer carried no
     such member": the first is this register's fact, the second would be a contract change. */
  const carried = Array.isArray(row && row.milestones) ? row.milestones.length : null;
  return {
    id: w.wbs_id == null ? "" : String(w.wbs_id),
    code: text(w.code),
    name: text(w.name),
    parent: text(w.parent_wbs_id),
    parentKind: text(w.parent_kind),
    status: text(w.status),
    technique: text(w.percent_complete_technique),
    /* Kept as the answered value, `null` included. `_dto` returns a float only for the milestones
       technique; coercing null to 0 would print a completion this read refused to compute. */
    percent: w.percent_complete === undefined ? null : w.percent_complete,
    percentCarried: w.percent_complete != null,
    sequence: w.sequence_number == null ? null : String(w.sequence_number),
    revision: w.record_revision == null ? null : String(w.record_revision),
    milestoneRows: carried,
    scopeRevision: row && row.scope && row.scope.project_revision != null
      ? String(row.scope.project_revision) : null,
  };
}

function buildWbsView({ projectId, nodesRead, scheduleRead }) {
  const nodeRows = nodesRead.ok ? (nodesRead.payload.wbs_nodes || []) : [];
  const nodes = nodeRows.map(wbsNodeRecord);
  const byId = new Map(nodes.map((n) => [n.id, n]));
  /* The tree is the answer's own parent links, not a code split: `1.COM` and `1.CON` are siblings whose
     prefix means nothing to the platform, and the duplicate codes in `preview-rps-01` would merge them. */
  const kids = new Map();
  let parentMissing = 0;
  for (const n of nodes) {
    const known = Boolean(n.parent) && byId.has(n.parent);
    n.parentMissing = Boolean(n.parent) && !known;
    if (n.parentMissing) parentMissing += 1;
    const key = known ? n.parent : "";
    kids.set(key, [...(kids.get(key) || []), n]);
  }
  const order = new Map(nodes.map((n, i) => [n.id, i]));
  for (const list of kids.values()) list.sort((a, b) => order.get(a.id) - order.get(b.id));
  const roots = nodes.filter((n) => n.parentKind === "project" || !n.parent || !byId.has(n.parent));
  const rootsByLink = nodes.filter((n) => n.parentKind === "project").length;
  /* Depth is walked with a seen-set, because a parent chain that loops is a register the screen has to
     print rather than recurse into. A node the roots cannot reach is not dropped: it is appended at the top
     of the list, flagged `detached`, and counted, so the tab prints the node it was given and says the
     chain never reaches a project. The count is of every unreachable node, while the push emits each id
     once — a two-node loop is two unreachable nodes and one detached chain head, not two rows per node. */
  const walk = (node, depth, seen) => {
    const next = new Set(seen);
    next.add(node.id);
    const out = [];
    for (const child of kids.get(node.id) || []) {
      if (next.has(child.id)) continue;
      out.push({ node: child, depth: depth + 1 }, ...walk(child, depth + 1, next));
    }
    return out;
  };
  const tree = [];
  for (const root of roots) tree.push({ node: root, depth: 0 }, ...walk(root, 0, new Set()));
  const unreachable = new Set(nodes.map((n) => n.id));
  for (const entry of tree) unreachable.delete(entry.node.id);
  const detachedNodes = unreachable.size;
  for (const n of nodes) {
    if (!unreachable.has(n.id)) continue;
    const chain = [{ node: n, depth: 0, detached: true }, ...walk(n, 0, new Set())];
    for (const entry of chain) unreachable.delete(entry.node.id);
    tree.push(...chain);
  }
  const maxDepth = tree.reduce((n, entry) => Math.max(n, entry.depth), 0);

  /* The counts are the schedule read's, folded onto the ids this read listed. A node with no activity under
     it is a real shape of the register, so it is kept and counted rather than filtered out of the tree. */
  const scheduleRows = scheduleRead.ok ? (scheduleRead.payload.activities || []) : null;
  const under = new Map();
  let activitiesWithoutNode = 0;
  let rowsCarryingNode = 0;
  if (scheduleRows) {
    for (const row of scheduleRows) {
      const a = (row && row.activity) || row || {};
      const id = a.wbs_id == null || a.wbs_id === "" ? null : String(a.wbs_id);
      if (!id) continue;
      rowsCarryingNode += 1;
      if (!byId.has(id)) { activitiesWithoutNode += 1; continue; }
      under.set(id, (under.get(id) || 0) + 1);
    }
  }
  for (const n of nodes) n.activityCount = under.has(n.id) ? under.get(n.id) : (scheduleRows ? 0 : null);

  const codeSeen = new Map();
  for (const n of nodes) codeSeen.set(n.code, (codeSeen.get(n.code) || 0) + 1);
  const duplicateCodes = [...codeSeen.entries()].filter(([code, n]) => code !== null && n > 1);
  const statuses = {};
  const techniques = {};
  for (const n of nodes) {
    statuses[n.status || "—"] = (statuses[n.status || "—"] || 0) + 1;
    techniques[n.technique || "—"] = (techniques[n.technique || "—"] || 0) + 1;
  }
  return {
    synthetic: false,
    pending: false,
    projectId,
    contract: nodesRead.ok ? nodesRead.payload.contract_version || null : null,
    scopeRevision: nodes.length ? nodes[0].scopeRevision : null,
    rows: tree,
    nodes,
    /* The write family exists on this runtime; the tab's choice not to use it is stated, not implied by a
       missing route. The card prints `refused: null` and the reason next to the disabled control. */
    writes: { composed: true, attempted: false, route: "POST …/p6/wbs → 201 (project_lifecycle_routes.py:4875-4883)" },
    nodeError: nodesRead.ok
      ? (contractMismatch(nodesRead.payload && nodesRead.payload.contract_version, WBS_NODE_CONTRACT) ? CONTRACT_MISMATCH.code : null)
      : (nodesRead.error ? nodesRead.error.code : null),
    scheduleError: scheduleRead.ok
      ? (contractMismatch(scheduleRead.payload && scheduleRead.payload.contract_version, WBS_SCHEDULE_CONTRACT) ? CONTRACT_MISMATCH.code : null)
      : (scheduleRead.error ? scheduleRead.error.code : null),
    countsAnswered: scheduleRows !== null,
    refused: { activities: refusalOf(scheduleRead) },
    statuses,
    techniques,
    reads: {
      nodes: nodes.length,
      rows: tree.length,
      roots: roots.length,
      rootsByParentKind: rootsByLink,
      maxDepth,
      detachedNodes,
      duplicateIds: nodes.length - byId.size,
      parentMissing,
      percentCarried: nodes.filter((n) => n.percentCarried).length,
      milestoneRows: nodes.reduce((sum, n) => sum + (n.milestoneRows || 0), 0),
      milestoneNodes: nodes.filter((n) => (n.milestoneRows || 0) > 0).length,
      milestonesCarried: nodes.every((n) => n.milestoneRows !== null) && nodes.length > 0,
      duplicateCodeValues: duplicateCodes.length,
      duplicateCodeExamples: duplicateCodes.slice(0, 3).map(([code, n]) => `${code}×${n}`),
      maxCodeLength: nodes.reduce((n, node) => Math.max(n, node.code ? node.code.length : 0), 0),
      activities: scheduleRows ? scheduleRows.length : null,
      activitiesCarryingNode: scheduleRows ? rowsCarryingNode : null,
      activitiesWithoutNode,
      nodesWithActivities: scheduleRows ? nodes.filter((n) => (n.activityCount || 0) > 0).length : null,
      nodesWithoutActivities: scheduleRows ? nodes.filter((n) => n.activityCount === 0).length : null,
      nodesReadStatus: nodesRead.status || null,
      scheduleStatus: scheduleRead.status || null,
    },
  };
}

function buildWbsSections({ nodesRead, scheduleRead, view }) {
  const frame = (read, expected, empty) => {
    if (!read.ok) return assistantBlockedFrame(read.error);
    if (contractMismatch(read.payload && read.payload.contract_version, expected)) return assistantBlockedFrame(CONTRACT_MISMATCH);
    return assistantReadyFrame(empty ? "empty" : "ready");
  };
  /* Two frames. The node read is the spine; the schedule read only feeds the counts, so a schedule refusal
     becomes a stated absence beside the tree (`countsAnswered: false`) rather than a blocked tab — the tree
     the platform answered is still the platform's tree. */
  return {
    wbs: frame(nodesRead, WBS_NODE_CONTRACT, view.reads.nodes === 0),
    activities: frame(scheduleRead, WBS_SCHEDULE_CONTRACT, view.reads.activities === 0),
  };
}

async function runWbs() {
  wbsTree = { ...wbsTree, status: "loading", sections: pendingSections(WBS_SECTION_KEYS), error: null, view: null };
  publish("loading", "wbs");
  const gate = projectReadGate();
  if (!gate.allowed) return failWbs({ code: gate.reason, retryable: false });
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  const [nodesRead, scheduleRead] = await Promise.all([
    readJson(`${base}/p6/wbs`),
    readJson(`${base}/p6/activities`),
  ]);
  if (!nodesRead.ok) return failWbs(nodesRead.error);
  if (contractMismatch(nodesRead.payload && nodesRead.payload.contract_version, WBS_NODE_CONTRACT)) {
    return failWbs(CONTRACT_MISMATCH);
  }
  const view = buildWbsView({ projectId, nodesRead, scheduleRead });
  wbsTree = {
    ...wbsTree,
    status: "ready",
    view,
    error: null,
    sections: buildWbsSections({ nodesRead, scheduleRead, view }),
  };
  publish("ready", "wbs");
  return wbsTree;
}

function failWbs(error) {
  const sections = {};
  for (const key of WBS_SECTION_KEYS) sections[key] = assistantBlockedFrame(error);
  wbsTree = { ...wbsTree, status: "blocked", view: null, sections, error };
  publish("blocked", "wbs");
  return wbsTree;
}

export function loadWbs({ force = false } = {}) {
  if (wbsTree.promise && !force) return wbsTree.promise;
  const run = runWbs();
  wbsTree = { ...wbsTree, promise: run };
  return run;
}

export function wbsState() {
  return wbsTree;
}

export function wbsView() {
  if (wbsTree.view) return wbsTree.view;
  if (isEnvironmentBound("wbs")) return pendingWbsView();
  return null;
}

export function wbsSections() {
  return wbsTree.sections;
}

/* Empty on purpose: a bound screen shows a frame, not a hierarchy, until the platform answers. */
function pendingWbsView() {
  return {
    synthetic: false,
    pending: true,
    projectId: null,
    contract: null,
    scopeRevision: null,
    rows: [],
    nodes: [],
    writes: { composed: true, attempted: false, route: "POST …/p6/wbs" },
    nodeError: null,
    scheduleError: null,
    countsAnswered: false,
    refused: { activities: null },
    statuses: {},
    techniques: {},
    reads: {
      nodes: 0, rows: 0, roots: 0, rootsByParentKind: 0, maxDepth: 0, detachedNodes: 0, duplicateIds: 0,
      parentMissing: 0, percentCarried: 0, milestoneRows: 0, milestoneNodes: 0, milestonesCarried: false,
      duplicateCodeValues: 0, duplicateCodeExamples: [], maxCodeLength: 0,
      activities: null, activitiesCarryingNode: null, activitiesWithoutNode: 0,
      nodesWithActivities: null, nodesWithoutActivities: null,
      nodesReadStatus: null, scheduleStatus: null,
    },
  };
}

/* ============================== Engineering · Gantt tab (map item 25) ==============================

   The Gantt was the tab this identity most often *looked* like and least often *was*: its whole geometry
   came from authored numbers. `G_START = Date.UTC(2026,8,1)` and `G_END = Date.UTC(2027,6,31)` were
   constants of the page (`screens-eng.js:31-32`), the weekend shading was a `getUTCDay()` rule the
   browser invented (`:561-570`), the summary bars were `eng-model.js nodeStats` rollups over sample
   children (`:575-581`), the bars were `data.js:102` activities drawn at `a.start`/`a.finish`
   (`:584-598`), and `critical` was a field on that sample row that coloured both bars and legend
   (`:494-507`, `:509`). Measured on the booted preview at this cut — three GET-only passes, four
   projects, 34 + 50 + 32 requests, zero non-GET (`D:/Temp/u26/probe-gantt.log`,
   `D:/Temp/u26/probe-gantt2.log`, `D:/Temp/u26/probe-gantt3.log`) — the platform answers a different
   set, and it answers it completely for the projects that have data:

     · `GET …/p6/schedule/settings` → **200**, `p6-project-schedule-settings-api.v1`,
       `kind: "project_schedule_settings"`, members `{mode: "DATE_BASED", project_calendar:{calendar_id,
       calendar_version, kind, system}, project_start, project_finish, record_revision,
       link_planned_and_at_completion, project_leveling_priority, schedule_options}`. `project_start` is
       served on all four projects (`2025-01-06`, `2025-02-03`, `2026-09-21`, `2027-02-02`) and
       **`project_finish` is null on all four**, so the read gives this tab a left edge and not a right
       one. `schedule_options` carries 27 members and exactly one date in them — `data_date`, served
       `2026-11-22` on both reference projects, `2026-10-12` on `preview-rps-01`, **absent** on
       `preview-nse-02` — which is the as-of date this screen prints, and the reason it prints
       "not carried" rather than a browser clock for the project that has none.
     · The same `schedule_options` carries the criticality *configuration* —
       `critical_activity_float_threshold`, `critical_activity_path_type`, `compute_total_float_type`,
       `multiple_float_paths_enabled`, `maximum_multiple_float_paths`,
       `make_open_ended_activities_critical`, `preserve_scheduled_early_and_late_dates` — while no page
       route answers their *result*. This is the sentence the bound tab prints in place of a red bar.
     · `GET …/p6/activities` → 200, the read map item 22 bound (`p6-activity-master-api.v1`). Its rows
       carry `actual_start`, `actual_finish` and `planned_finish`, and **no planned start**, so a bar from
       this read is only honest where both ends are answered: measured 136/180 and 139/180 rows carry the
       actual pair, 3/14 on `preview-rps-01`, 0/6 on `preview-nse-02`. `activity_type` answers
       `Task Dependent` on every row of every project and `duration_value` is never zero (min 3 on the
       reference projects), so the milestone diamond has no served row to sit on. `percent_complete` is
       numeric on every row of all four projects, which is what the bar fill below is drawn from.
     · `GET …/p6/baselines` → 200, `p6-baseline-api.v1`, one baseline per reference project
       (`…-BL-001`, `baseline_type: "PRIMARY"`, `created_at` a datetime string) and **zero rows on both
       fixtures**. `GET …/p6/baselines/{id}/activities` → 200, `p6-baseline-activity-api.v1`, envelope
       `{contract_version, kind, scope, baseline_id, activities}` with rows
       `{activity_id, planned_start, planned_finish, budgeted_cost, currency, wbs_id,
       earned_value_technique}`: **180 of 180 rows carry both dates** on each reference project, every id
       is present in the activity master, and the window spans `2025-01-06..2027-07-03` on
       `CUBI-REF-001`. So the stored plan is a real served bar family, and it is the only place a planned
       start exists on this surface.
     · `GET …/p6/constraints` → 200, `p6-constraint-api.v1`, 10 rows on each reference project
       (`{constraint_id, activity_id, constraint_type, constraint_date, record_revision}`), all
       `START_NO_EARLIER_THAN`, all 10 joining the master, dates `2025-03-27..2027-05-01` (REF-001) and
       `2025-04-18..2027-04-02` (REF-003); both fixtures answer 0 rows. The sample Gantt never drew a
       constraint, so this is a served family the binding adds rather than one it retires.
     · `GET …/p6/relationships` → 200, the same read item 22 bound: 238 edges on each reference project,
       types `FS`/`SS`/`FF`, `lag_value` a decimal string that is never null. Edges are drawn here only
       between rows the tab actually paints, and the edges it cannot paint are counted, not hidden.
     · `GET …/p6/calendars/{id}/{version}/day-facts` → **200 with an exception layer only**. Asked for
       the calendar the settings read names — `…-CAL-SITE@1` on both reference projects — it answers
       `{contract_version, kind, scope, calendar:{calendar_id, calendar_version, kind, system,
       record_revision}, overrides}` with exactly one override,
       `{"date":"2026-01-01","working":false,"source":"local"}`, and the same one on `…-CAL-OFFICE` and
       `…-CAL-SHIFT`. Both fixtures answer `overrides: []` on every calendar. The module builds only the
       exception set (`p6_calendar_day_facts_api.py:102-142`), and the calendar list itself carries no
       weekday pattern (`{calendar_id, calendar_version, kind, calendar_type, name, record_revision,
       base_calendar_id, base_calendar_version, schedulable}`). So a non-working band may be drawn for
       the served day and for no other; the sample's Saturday/Sunday shading is deleted, not relabelled.
     · **No computed CPM read answers over GET.** `GET …/p6/schedule/snapshots` → **405** (the handler is
       POST-only, `http/project_lifecycle_routes.py:3951-3958`), `GET …/p6/comparisons/latest` → **409**,
       `GET …/p6/earned-value` → **404**, `GET …/p6/summarize` → 200 with no date leaf anywhere in it.
       The platform has the fields — `ai_action_read_tools.py:269-279` names early/late/float and
       `:290-291` says criticality comes from "the same Shared Core CPM run the Gantt uses" — but that is
       an AI-action read tool, not a page route. So this tab draws no critical bars, no float, no
       early/late strip, and prints the route's own two refusals instead.
     · `GET …/p6/wbs` answers no date on any node (item 23 measured `date_like_keys=[]` on all 404 nodes),
       so the summary bar has no served window either, and its legend swatch goes with it.

   Nothing in this block falls back to the sample schedule. A row whose ends the platform did not answer
   is not painted, and is counted as unpainted beside the chart; the axis is the union of the served
   dates this document collected, labelled as that union; the only calendar bands are the days the
   day-facts read returned; the bar fill is the served `percent_complete`; and the two refusals carry the
   code, status and message key the routes answered. */

const GANTT_SETTINGS_CONTRACT = "p6-project-schedule-settings-api.v1";
const GANTT_BASELINE_CONTRACT = "p6-baseline-api.v1";
const GANTT_BASELINE_ACTIVITY_CONTRACT = "p6-baseline-activity-api.v1";
const GANTT_CONSTRAINT_CONTRACT = "p6-constraint-api.v1";
const GANTT_DAY_FACTS_CONTRACT = "p6-calendar-day-facts.v1";
const GANTT_SECTION_KEYS = ["bars", "timebase", "baseline", "constraints", "logic", "calendar", "critical", "comparison"];

/* The seven `schedule_options` members that configure criticality, listed because the read answers them
   and the tab has to say why it shows no critical path while showing them. */
const GANTT_CRITICALITY_SETTINGS = ["critical_activity_float_threshold", "critical_activity_path_type",
  "compute_total_float_type", "multiple_float_paths_enabled", "maximum_multiple_float_paths",
  "make_open_ended_activities_critical", "preserve_scheduled_early_and_late_dates"];

/* Three client-observed codes, each for a branch this cut measured as unreachable rather than as a
   platform answer. Following `send`, they are reported as what the client could not read, never dressed
   up as a route's own code:
     · the snapshot/comparison reads are made so their refusals can be printed; if a runtime ever answers
       them 200, this tab has no card that consumes those rows, so a ready frame would be a lie.
     · the day-facts address needs a calendar id, and the only way this tab gets one is the settings read
       naming it. If settings ever answers without `project_calendar`, there is nothing to ask with. */
const GANTT_CPM_NOT_BOUND = { code: "SCHEDULE_SNAPSHOT_NOT_READABLE", retryable: false };
const GANTT_COMPARISON_NOT_BOUND = { code: "BASELINE_COMPARISON_NOT_READABLE", retryable: false };
const GANTT_CALENDAR_NOT_NAMED = { code: "PROJECT_CALENDAR_NOT_NAMED", retryable: false };

/** A served ISO day, or null. Dates arriving as datetimes (`created_at`) are kept as text elsewhere:
    truncating one to a day here would print a date the read answered at a precision it did not use. */
function servedDay(value) {
  return typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : null;
}

let ganttTree = {
  status: "idle", view: null, sections: pendingSections(GANTT_SECTION_KEYS), error: null, promise: null,
};

/** The time base exactly as `…/p6/schedule/settings` answers it. */
function ganttSettingsRecord(payload) {
  const s = payload || {};
  const cal = s.project_calendar || {};
  const opts = s.schedule_options || {};
  const text = (value) => (value == null || value === "" ? null : String(value));
  return {
    contract: text(s.contract_version),
    mode: text(s.mode),
    projectStart: servedDay(s.project_start),
    projectFinish: servedDay(s.project_finish),
    /* `null` and "absent" are different facts on this screen: the route answers the member with a null
       value on all four projects probed, so the card says the read answered it empty. */
    projectFinishCarried: s.project_finish != null,
    recordRevision: s.record_revision == null ? null : String(s.record_revision),
    dataDate: servedDay(opts.data_date),
    dataDateCarried: opts.data_date != null,
    scheduleOptionKeys: Object.keys(opts).length,
    criticalityConfig: GANTT_CRITICALITY_SETTINGS.filter((key) => opts[key] !== undefined)
      .map((key) => ({ key, value: text(opts[key]) === null ? "null" : text(opts[key]) })),
    calendar: cal.calendar_id
      ? {
        id: String(cal.calendar_id),
        version: cal.calendar_version == null ? null : String(cal.calendar_version),
        kind: text(cal.kind),
        system: text(cal.system),
      }
      : null,
  };
}

/** The baseline header as `…/p6/baselines` answers it. */
function ganttBaselineRecord(row) {
  const b = (row && row.baseline) || row || {};
  const text = (value) => (value == null || value === "" ? null : String(value));
  return {
    id: b.baseline_id == null ? "" : String(b.baseline_id),
    name: text(b.name),
    type: text(b.baseline_type),
    sourceRevision: b.source_revision == null ? null : String(b.source_revision),
    created: b.created_at == null ? null : String(b.created_at),
    notes: text(b.notes),
    contract: text(row && row.contract_version),
  };
}

/** One stored plan window: the pair the activity master has no member for. */
function ganttBaselineWindowRecord(row) {
  const r = row || {};
  const text = (value) => (value == null || value === "" ? null : String(value));
  return {
    id: r.activity_id == null ? "" : String(r.activity_id),
    start: servedDay(r.planned_start),
    finish: servedDay(r.planned_finish),
    startRaw: text(r.planned_start),
    finishRaw: text(r.planned_finish),
    cost: r.budgeted_cost == null ? null : String(r.budgeted_cost),
    currency: text(r.currency),
    wbsId: text(r.wbs_id),
    technique: text(r.earned_value_technique),
  };
}

/** A date constraint: an activity, a type, and the day the register names for it. */
function ganttConstraintRecord(row) {
  const c = (row && row.constraint) || row || {};
  const text = (value) => (value == null || value === "" ? null : String(value));
  return {
    id: c.constraint_id == null ? "" : String(c.constraint_id),
    activityId: c.activity_id == null ? "" : String(c.activity_id),
    type: text(c.constraint_type),
    date: servedDay(c.constraint_date),
    dateRaw: text(c.constraint_date),
    revision: c.record_revision == null ? null : String(c.record_revision),
  };
}

/** A calendar exception day: the member list is exactly `{date, working, source}` on this runtime. */
function ganttDayFactRecord(row) {
  const o = row || {};
  return {
    date: servedDay(o.date),
    working: o.working === true ? true : (o.working === false ? false : null),
    source: o.source == null || o.source === "" ? null : String(o.source),
  };
}

/** min/max over the dates the reads actually answered. This is the served-value ordering item 22 and 23
 *  use for their sorts, not a computed schedule: no date below is derived from another date. */
function servedSpan(values) {
  let lo = null;
  let hi = null;
  let n = 0;
  const days = new Set();
  for (const value of values) {
    const day = servedDay(value);
    if (!day) continue;
    n += 1;
    days.add(day);
    if (lo === null || day < lo) lo = day;
    if (hi === null || day > hi) hi = day;
  }
  /* `n` is the served date values this screen was handed, `distinct` the days among them. The census
     line needs both: the axis is drawn over the days, and the number of values says how much served
     material agreed on them. */
  return { lo, hi, n, distinct: days.size };
}

function buildGanttView({
  projectId, activityRead, settingsRead, baselineListRead, baselineRowsRead,
  constraintRead, logicRead, dayFactsRead, cpmRead, comparisonRead,
}) {
  const activityRows = activityRead.ok ? (activityRead.payload.activities || []) : [];
  const rows = activityRows.map(activityRecord);
  const ids = new Set(rows.map((r) => r.id));
  const settings = settingsRead.ok ? ganttSettingsRecord(settingsRead.payload) : null;

  /* The window read is addressed by a baseline id, so an empty list leaves it genuinely unread rather
     than read-and-empty. Both cases print, and they print differently. */
  const baselineRows = (baselineListRead && baselineListRead.ok)
    ? (baselineListRead.payload.baselines || []).map(ganttBaselineRecord)
    : [];
  const chosen = baselineRows.find((b) => b.type === "PRIMARY") || baselineRows[0] || null;
  const windows = (baselineRowsRead && baselineRowsRead.ok)
    ? (baselineRowsRead.payload.activities || []).map(ganttBaselineWindowRecord)
    : null;
  const windowById = new Map();
  let baselineDuplicateIds = 0;
  if (windows) {
    for (const w of windows) {
      if (windowById.has(w.id)) baselineDuplicateIds += 1;
      windowById.set(w.id, w);
    }
  }

  const constraints = (constraintRead && constraintRead.ok)
    ? (constraintRead.payload.constraints || []).map(ganttConstraintRecord)
    : null;
  const byActivity = new Map();
  let constraintsOutside = 0;
  for (const c of (constraints || [])) {
    if (!ids.has(c.activityId)) { constraintsOutside += 1; continue; }
    byActivity.set(c.activityId, [...(byActivity.get(c.activityId) || []), c]);
  }

  const links = (logicRead && logicRead.ok)
    ? (logicRead.payload.relationships || []).map(activityLinkRecord)
    : null;

  const facts = (dayFactsRead && dayFactsRead.ok)
    ? (dayFactsRead.payload.overrides || []).map(ganttDayFactRecord)
    : null;

  /* Paint the rows the reads can support, and count the ones they cannot. A `mixedPair` (an answered
     actual start with only a planned finish) is deliberately not a bar: it joins two families the card
     labels separately, so it is counted and printed as its two served dates instead. */
  const painted = rows.map((r) => {
    const window = windowById ? windowById.get(r.id) || null : null;
    const own = byActivity.get(r.id) || [];
    return {
      ...r,
      window,
      baselinePair: Boolean(window && window.start && window.finish),
      actualPair: Boolean(r.actualStart && r.actualFinish),
      mixedPair: Boolean(r.actualStart && !r.actualFinish && r.plannedFinish),
      startOnly: Boolean(r.actualStart && !r.actualFinish && !r.plannedFinish),
      constraints: own,
    };
  });
  const baselineBars = painted.filter((r) => r.baselinePair).length;
  const actualBars = painted.filter((r) => r.actualPair).length;
  const rowsWithBar = painted.filter((r) => r.baselinePair || r.actualPair).length;

  /* The axis: every date this screen was given, from four families, min and max only. The screen says
     which families fed it, because a left edge from `settings` and a right edge from a `planned_finish`
     are not one interval the platform computed. */
  const axisSources = [];
  const dates = [];
  if (settings && settings.projectStart) { axisSources.push("settings.project_start"); dates.push(settings.projectStart); }
  if (settings && settings.projectFinish) dates.push(settings.projectFinish);
  if (settings && settings.dataDate) { axisSources.push("schedule_options.data_date"); dates.push(settings.dataDate); }
  if (painted.some((r) => r.actualStart)) { axisSources.push("activity.actual_start"); dates.push(...painted.map((r) => r.actualStart)); }
  if (painted.some((r) => r.actualFinish)) { axisSources.push("activity.actual_finish"); dates.push(...painted.map((r) => r.actualFinish)); }
  if (painted.some((r) => r.plannedFinish)) { axisSources.push("activity.planned_finish"); dates.push(...painted.map((r) => r.plannedFinish)); }
  if (windowById) {
    const anyStart = [...windowById.values()].some((w) => w.start);
    const anyFinish = [...windowById.values()].some((w) => w.finish);
    if (anyStart) { axisSources.push("baseline.planned_start"); dates.push(...[...windowById.values()].map((w) => w.start)); }
    if (anyFinish) { axisSources.push("baseline.planned_finish"); dates.push(...[...windowById.values()].map((w) => w.finish)); }
  }
  if ((constraints || []).length) { axisSources.push("constraint.constraint_date"); dates.push(...constraints.map((c) => c.date)); }
  if ((facts || []).length) { axisSources.push("calendar.override"); dates.push(...facts.map((f) => f.date)); }
  const axis = servedSpan(dates);

  const typeCounts = {};
  const statusCounts = {};
  for (const r of rows) {
    typeCounts[r.type || "—"] = (typeCounts[r.type || "—"] || 0) + 1;
    statusCounts[r.status || "—"] = (statusCounts[r.status || "—"] || 0) + 1;
  }
  const constraintTypes = {};
  for (const c of (constraints || [])) constraintTypes[c.type || "—"] = (constraintTypes[c.type || "—"] || 0) + 1;
  const linkTypes = {};
  for (const l of (links || [])) linkTypes[l.type || "—"] = (linkTypes[l.type || "—"] || 0) + 1;
  const drawable = new Set(painted.filter((r) => r.baselinePair || r.actualPair).map((r) => r.id));
  const linksDrawable = (links || []).filter((l) => drawable.has(l.predecessor) && drawable.has(l.successor)).length;

  return {
    synthetic: false,
    pending: false,
    projectId,
    /* The bars are activity rows, so the master is the spine this screen is labelled by; the time base
       is a second contract and the head prints both. */
    contract: activityRead.ok ? (activityRead.payload.contract_version || null) : null,
    settingsContract: settings ? settings.contract : null,
    scopeRevision: activityRows.length && activityRows[0].scope && activityRows[0].scope.project_revision != null
      ? String(activityRows[0].scope.project_revision) : null,
    dataDate: settings ? settings.dataDate : null,
    settings,
    rows: painted,
    axis: {
      /* `dates` is the day count the axis sentence and the wrapper attribute carry; `values` is the
         number of served date values behind it, which is a different figure and is labelled as one. */
      start: axis.lo, end: axis.hi, dates: axis.distinct, values: axis.n,
      families: [...new Set(axisSources)],
      /* `project_finish` is null on every project probed, so the right edge is whatever a served date
         reaches; the screen prints that as the read's own absence rather than a computed data date. */
      finishCarried: Boolean(settings && settings.projectFinishCarried),
    },
    baselines: baselineRows,
    baselineChosen: chosen ? chosen.id : null,
    baselineWindows: windows,
    constraints: constraints,
    links: links,
    overrides: facts,
    typeCounts,
    statusCounts,
    constraintTypes,
    linkTypes,
    errors: {
      activities: activityRead.ok
        ? (contractMismatch(activityRead.payload && activityRead.payload.contract_version, ACTIVITY_MASTER_CONTRACT) ? CONTRACT_MISMATCH.code : null)
        : (activityRead.error ? activityRead.error.code : null),
      settings: settingsRead.ok
        ? (contractMismatch(settingsRead.payload && settingsRead.payload.contract_version, GANTT_SETTINGS_CONTRACT) ? CONTRACT_MISMATCH.code : null)
        : (settingsRead.error ? settingsRead.error.code : null),
      baseline: baselineListRead && baselineListRead.ok
        ? (contractMismatch(baselineListRead.payload && baselineListRead.payload.contract_version, GANTT_BASELINE_CONTRACT) ? CONTRACT_MISMATCH.code : null)
        : (baselineListRead && baselineListRead.error ? baselineListRead.error.code : null),
      baselineRows: baselineRowsRead && baselineRowsRead.ok
        ? (contractMismatch(baselineRowsRead.payload && baselineRowsRead.payload.contract_version, GANTT_BASELINE_ACTIVITY_CONTRACT) ? CONTRACT_MISMATCH.code : null)
        : (baselineRowsRead && baselineRowsRead.error ? baselineRowsRead.error.code : null),
      constraints: constraintRead && constraintRead.ok
        ? (contractMismatch(constraintRead.payload && constraintRead.payload.contract_version, GANTT_CONSTRAINT_CONTRACT) ? CONTRACT_MISMATCH.code : null)
        : (constraintRead && constraintRead.error ? constraintRead.error.code : null),
      logic: logicRead && logicRead.ok
        ? (contractMismatch(logicRead.payload && logicRead.payload.contract_version, ACTIVITY_RELATIONSHIP_CONTRACT) ? CONTRACT_MISMATCH.code : null)
        : (logicRead && logicRead.error ? logicRead.error.code : null),
      calendar: dayFactsRead && dayFactsRead.ok
        ? (contractMismatch(dayFactsRead.payload && dayFactsRead.payload.contract_version, GANTT_DAY_FACTS_CONTRACT) ? CONTRACT_MISMATCH.code : null)
        : (dayFactsRead && dayFactsRead.error ? dayFactsRead.error.code : null),
    },
    refused: {
      settings: refusalOf(settingsRead),
      baseline: refusalOf(baselineListRead),
      baselineRows: baselineRowsRead ? refusalOf(baselineRowsRead) : null,
      constraints: refusalOf(constraintRead),
      logic: refusalOf(logicRead),
      calendar: dayFactsRead ? refusalOf(dayFactsRead) : null,
      cpm: refusalOf(cpmRead),
      comparison: refusalOf(comparisonRead),
    },
    reads: {
      activities: rows.length,
      baselineBars,
      actualBars,
      rowsWithBar,
      rowsWithoutBar: rows.length - rowsWithBar,
      mixedPairs: painted.filter((r) => r.mixedPair).length,
      startOnly: painted.filter((r) => r.startOnly).length,
      /* 42/180 and 39/180 on the reference projects: a row the master gave a finish for and no start,
         which is a bar this screen cannot place and says so in the census line. */
      finishNoStart: rows.filter((r) => !r.actualStart && (r.actualFinish || r.plannedFinish)).length,
      percentNumeric: rows.filter((r) => r.percent != null).length,
      zeroDurationRows: rows.filter((r) => r.duration != null && Number(r.duration) === 0).length,
      milestoneTypeRows: rows.filter((r) => /milestone/i.test(r.type || "")).length,
      baselineList: baselineRows.length,
      baselineRows: windows ? windows.length : null,
      baselineRowsJoining: windows ? windows.filter((w) => ids.has(w.id)).length : null,
      baselineRowsOutside: windows ? windows.filter((w) => !ids.has(w.id)).length : null,
      baselineDuplicateIds,
      constraints: constraints ? constraints.length : null,
      constraintsJoining: constraints ? constraints.length - constraintsOutside : null,
      constraintsOutside,
      constraintActivities: new Set((constraints || []).map((c) => c.activityId)).size,
      links: links ? links.length : null,
      linksDrawable,
      linksOutsideRows: links ? links.length - linksDrawable : null,
      linksWithLag: links ? links.filter((l) => l.lag != null && l.lag !== "0").length : null,
      overrides: facts ? facts.length : null,
      overridesNonWorking: facts ? facts.filter((f) => f.working === false).length : null,
      overridesWorking: facts ? facts.filter((f) => f.working === true).length : null,
      overridesOther: facts ? facts.filter((f) => f.working === null).length : null,
      axisDates: axis.distinct, axisValues: axis.n,
      activityStatus: activityRead.status || null,
      settingsStatus: settingsRead.status || null,
      baselineListStatus: baselineListRead ? baselineListRead.status || null : null,
      baselineRowsStatus: baselineRowsRead ? baselineRowsRead.status || null : null,
      constraintStatus: constraintRead ? constraintRead.status || null : null,
      logicStatus: logicRead ? logicRead.status || null : null,
      dayFactsStatus: dayFactsRead ? dayFactsRead.status || null : null,
      cpmStatus: cpmRead ? cpmRead.status || null : null,
      comparisonStatus: comparisonRead ? comparisonRead.status || null : null,
    },
  };
}

function buildGanttSections({
  activityRead, settingsRead, baselineListRead, baselineRowsRead,
  constraintRead, logicRead, dayFactsRead, cpmRead, comparisonRead, view,
}) {
  const frame = (read, expected, empty) => {
    if (!read || !read.ok) return assistantBlockedFrame(read ? read.error : null);
    if (contractMismatch(read.payload && read.payload.contract_version, expected)) return assistantBlockedFrame(CONTRACT_MISMATCH);
    return assistantReadyFrame(empty ? "empty" : "ready");
  };
  /* Eight frames, each stating the answer its own read gave. The two follow-up reads are framed by their
     prerequisite when they were never made: an empty baseline list means the window read has no address,
     which is a stated absence and not a refusal the platform issued. */
  const followUp = (read, expected, empty, prerequisite, notAddressed) => {
    if (!prerequisite || !prerequisite.ok) return assistantBlockedFrame(prerequisite ? prerequisite.error : null);
    if (!read) return assistantBlockedFrame(notAddressed);
    return frame(read, expected, empty);
  };
  return {
    bars: frame(activityRead, ACTIVITY_MASTER_CONTRACT, view.rows.length === 0),
    timebase: frame(settingsRead, GANTT_SETTINGS_CONTRACT, !view.settings),
    baseline: followUp(baselineRowsRead, GANTT_BASELINE_ACTIVITY_CONTRACT,
      !(view.baselineWindows && view.baselineWindows.length), baselineListRead,
      { code: "NO_BASELINE_TO_READ", retryable: false }),
    constraints: frame(constraintRead, GANTT_CONSTRAINT_CONTRACT, !(view.constraints || []).length),
    logic: frame(logicRead, ACTIVITY_RELATIONSHIP_CONTRACT, !(view.links || []).length),
    calendar: followUp(dayFactsRead, GANTT_DAY_FACTS_CONTRACT, !(view.overrides || []).length,
      settingsRead, GANTT_CALENDAR_NOT_NAMED),
    critical: cpmRead.ok
      ? assistantBlockedFrame(GANTT_CPM_NOT_BOUND)
      : assistantBlockedFrame(refusalOf(cpmRead)),
    comparison: comparisonRead.ok
      ? assistantBlockedFrame(GANTT_COMPARISON_NOT_BOUND)
      : assistantBlockedFrame(refusalOf(comparisonRead)),
  };
}

async function runGantt() {
  ganttTree = { ...ganttTree, status: "loading", sections: pendingSections(GANTT_SECTION_KEYS), error: null, view: null };
  publish("loading", "gantt");
  const gate = projectReadGate();
  if (!gate.allowed) return failGantt({ code: gate.reason, retryable: false });
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  /* Seven independent GETs. The two CPM-family reads are made on purpose: their refusals are the proof the
     tab prints in place of a critical path, and a code this document typed is worth less than a code the
     route answered, which is the rule `…/p6/layouts` follows on the activities tab. */
  const [activityRead, settingsRead, baselineListRead, constraintRead, logicRead, cpmRead, comparisonRead] = await Promise.all([
    readJson(`${base}/p6/activities`),
    readJson(`${base}/p6/schedule/settings`),
    readJson(`${base}/p6/baselines`),
    readJson(`${base}/p6/constraints`),
    readJson(`${base}/p6/relationships`),
    readJson(`${base}/p6/schedule/snapshots`),
    readJson(`${base}/p6/comparisons/latest`),
  ]);
  if (!activityRead.ok) return failGantt(activityRead.error);
  if (contractMismatch(activityRead.payload && activityRead.payload.contract_version, ACTIVITY_MASTER_CONTRACT)) {
    return failGantt(CONTRACT_MISMATCH);
  }
  /* Follow-up 1: the stored window read, addressed by the id the list answers. */
  const headers = baselineListRead.ok
    ? (baselineListRead.payload.baselines || []).map(ganttBaselineRecord)
    : [];
  const chosen = headers.find((b) => b.type === "PRIMARY") || headers[0] || null;
  const baselineRowsRead = chosen && chosen.id
    ? await readJson(`${base}/p6/baselines/${encoded(chosen.id)}/activities`)
    : null;
  /* Follow-up 2: the exception layer of the calendar the settings read names, because that is the only
     calendar this tab has an address for. A refusal here degrades the shading to nothing drawn, counted. */
  const namedCalendar = settingsRead.ok ? (settingsRead.payload && settingsRead.payload.project_calendar) || null : null;
  const dayFactsRead = namedCalendar && namedCalendar.calendar_id && namedCalendar.calendar_version != null
    ? await readJson(`${base}/p6/calendars/${encoded(namedCalendar.calendar_id)}/${encoded(namedCalendar.calendar_version)}/day-facts`)
    : null;
  const view = buildGanttView({
    projectId, activityRead, settingsRead, baselineListRead, baselineRowsRead,
    constraintRead, logicRead, dayFactsRead, cpmRead, comparisonRead,
  });
  ganttTree = {
    ...ganttTree,
    status: "ready",
    view,
    error: null,
    sections: buildGanttSections({
      activityRead, settingsRead, baselineListRead, baselineRowsRead,
      constraintRead, logicRead, dayFactsRead, cpmRead, comparisonRead, view,
    }),
  };
  publish("ready", "gantt");
  return ganttTree;
}

function failGantt(error) {
  const sections = {};
  for (const key of GANTT_SECTION_KEYS) sections[key] = assistantBlockedFrame(error);
  ganttTree = { ...ganttTree, status: "blocked", view: null, sections, error };
  publish("blocked", "gantt");
  return ganttTree;
}

export function loadGantt({ force = false } = {}) {
  if (ganttTree.promise && !force) return ganttTree.promise;
  const run = runGantt();
  ganttTree = { ...ganttTree, promise: run };
  return run;
}

export function ganttState() {
  return ganttTree;
}

export function ganttView() {
  if (ganttTree.view) return ganttTree.view;
  if (isEnvironmentBound("gantt")) return pendingGanttView();
  return null;
}

export function ganttSections() {
  return ganttTree.sections;
}

/* Empty on purpose: a bound chart shows a frame, not a timeline, until the platform answers. Every field
   below is the shape a ready view has, so no card can read a `null` as a served zero. */
function pendingGanttView() {
  return {
    synthetic: false,
    pending: true,
    projectId: null,
    contract: null,
    settingsContract: null,
    scopeRevision: null,
    dataDate: null,
    settings: null,
    rows: [],
    axis: { start: null, end: null, dates: 0, values: 0, families: [], finishCarried: false },
    baselines: [],
    baselineChosen: null,
    baselineWindows: null,
    constraints: null,
    links: null,
    overrides: null,
    typeCounts: {},
    statusCounts: {},
    constraintTypes: {},
    linkTypes: {},
    errors: {
      activities: null, settings: null, baseline: null, baselineRows: null,
      constraints: null, logic: null, calendar: null,
    },
    refused: {
      settings: null, baseline: null, baselineRows: null, constraints: null,
      logic: null, calendar: null, cpm: null, comparison: null,
    },
    reads: {
      activities: 0, baselineBars: 0, actualBars: 0, rowsWithBar: 0, rowsWithoutBar: 0,
      mixedPairs: 0, startOnly: 0, finishNoStart: 0, percentNumeric: 0, zeroDurationRows: 0,
      milestoneTypeRows: 0, baselineList: 0, baselineRows: null, baselineRowsJoining: null,
      baselineRowsOutside: null, baselineDuplicateIds: 0, constraints: null, constraintsJoining: null,
      constraintsOutside: null, constraintActivities: 0, links: null, linksDrawable: 0,
      linksOutsideRows: null, linksWithLag: null, overrides: null, overridesNonWorking: null,
      overridesWorking: null, overridesOther: null, axisDates: 0, axisValues: 0,
      activityStatus: null, settingsStatus: null, baselineListStatus: null, baselineRowsStatus: null,
      constraintStatus: null, logicStatus: null, dayFactsStatus: null, cpmStatus: null, comparisonStatus: null,
    },
  };
}




/* ============================== Engineering · Relationships tab (map item 26) ==============================

   The Relationships tab was the last Engineering screen whose rows the page was told to invent.
   `state.eng.links` is the authored 16-row array (`data.js:204-221`), each row
   `{from, to, type, lag, critical}`, drawn by `renderRelationshipsPage` (`screens-eng.js:530-558` at the cut this
   unit replaced) with a type `<select>` and a lag `<input>` on every row, a "critical" badge on six of
   those rows, an `add_relationship` dialog and a `rel-remove` button that both mutated the array in place
   (`app.js:1061`, `:1101`, `:1108`). Measured on the booted preview at the cut this unit opened on
   (`cfa616e391e06e91d7dbdb4ca9a6f93702c0d9b9`) in one GET-only pass over the five projects the register
   lists — 40 requests, 29 distinct method+path pairs, zero non-GET (`D:/Temp/u27/probe-rel.log`) — the
   platform answers a much larger network, and answers none of the four things the page implied:

     · `GET …/p6/relationships` → **200**, `p6-relationship-api.v1`, envelope `{contract_version,
       relationships}`; each item is `{contract_version, kind: "p6_relationship",
       scope: {tenant_id, project_id, project_revision}, relationship: {relationship_id, predecessor_id,
       successor_id, relationship_type, lag_value, lag_unit, record_revision}}`
       (`p6_relationship_api.py:39-53`). **238 edges on each of `CUBI-REF-001`, `-002` and `-003`**, 6 on
       `preview-nse-02`, 15 on `preview-rps-01` — 735 measured, against the 16 rows the page drew. Ids are
       distinct per project (`CUBI-REF-001-REL-00001`-style on the reference projects, `REL-RPS-100` on
       the fixture) and every row's `record_revision` is 1.
     · **Every end of every edge is a served activity.** Folded onto `GET …/p6/activities`
       (`p6-activity-master-api.v1`, the read item 22 bound): 238/238 edges have both ends inside the 180
       activity rows on each reference project, 6/6 inside 6 and 15/15 inside 14 on the fixtures; the
       reference projects carry 179 distinct predecessors and 179 distinct successors. Zero self-loops,
       zero repeated predecessor/successor/type triples, and a depth-first walk of the served edges found
       **no cycle** on any of the five projects.
     · The type vocabulary has four members (`scheduling/relationships.py:10-13`) and the read answered
       three: `FS` 143, `SS` 65, `FF` 30 on each reference project, and **`SF` zero on all five**. So the
       filter keeps the option the vocabulary has and prints the served zero behind it.
     · `lag_value` is a decimal string and never null — `p6_relationship_api.py:49` builds it with
       `str(Decimal)` — with `"0"` on 179 of the 238 reference edges and `"1"` on the other 59; the
       fixtures reach `"2"` and `"5"`. `lag_unit` comes from a two-member vocabulary
       (`scheduling/time_duration.py:11-12`) and answered **`working-day` on all 735 rows**, so the unit is
       printed beside the number instead of the page's bare, unitless `lag` column.
     · `GET …/p6/relationships/lag-calendar` → **200**, `p6-relationship-lag-api.v1`, envelope
       `{contract_version, assignments}` (`http/project_lifecycle_routes.py:5060-5065`) with **zero
       assignments on all five projects**. The per-edge lag-calendar override register is a real served
       family that is empty here, which is what its card says.
     · `GET …/p6/relationships/{id}` → 200 with the byte-identical `relationship` object for an id the
       list answered; a planted id → **404** carrying `{code, retryable, message_key, available_actions}`
       with `P6_RELATIONSHIP_NOT_FOUND` (`:5072-5076`). An id is a real address, so the row prints one.
     · **The list route filters nothing.** `?predecessor_id=<a served id>` and `?page_size=1` each still
       answered the full 238 edges, so the type filter on this screen is the client narrowing a complete
       read and says so; changing it costs no request.
     · **Nothing computed is answered over GET.** `…/p6/schedule/snapshots` → **405**
       `P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED`, the same refusal item 25 measured. The "critical" badge
       the page painted on six authored rows has no served source, so this tab prints the route's own
       refusal where the badge stood. The calendar the lag arithmetic would be resolved against is the one
       `…/p6/schedule/settings` names, and that read is made here for its name and its as-of date.

   The four write affordances stay in the document and change what they mean. `POST`, `PATCH` and `DELETE`
   do exist on this family (`:5066-5111`, `p6_relationship_api.py:65-81`), each demanding
   `PROJECT_WRITE`, an owned checkout lease and an `expected_revision`; this line binds reads, and this cut
   sent no write verb, so the edits card carries `RELATIONSHIP_EDITS_NOT_BOUND` — a code the client
   observed, not a refusal a route issued — and the handler paths that reach it state that instead of
   mutating `state.eng.links`.

   Nothing in this block falls back to the sample network. The rows are the served edges in the order the
   read answered them, an edge whose end the master did not answer is counted and not painted, the lag is
   the served string, the unit is the served unit, the override count is the register's own, and the
   critical card is a refusal. */

const REL_LAG_CONTRACT = "p6-relationship-lag-api.v1";
const REL_SECTION_KEYS = ["edges", "endpoints", "lag", "overrides", "calendar", "critical", "edits"];

/* The stored link-type vocabulary, listed in full so a served zero is distinguishable from a type this
   document did not look for. `outsideVocabulary` counts any row that answers something else. */
const REL_TYPE_VOCABULARY = ["FS", "SS", "FF", "SF"];

/* One client-observed code, for the branch no read of this unit can reach. The family answers POST, PATCH
   and DELETE behind `PROJECT_WRITE`, an owned checkout lease and an integer `expected_revision`
   (`p6_relationship_api.py:65-81`), and this cut measured only reads. Following `send`, and the way
   `GANTT_CPM_NOT_BOUND` is used above, it is reported as what this client will not do rather than dressed
   up as a code the route issued. */
const REL_EDIT_NOT_BOUND = { code: "RELATIONSHIP_EDITS_NOT_BOUND", retryable: false };

let relTree = {
  status: "idle", view: null, sections: pendingSections(REL_SECTION_KEYS), error: null, promise: null,
};

/** The override register's row exactly as `p6_relationship_lag_api.py:142-153` builds it. Every project
    this unit measured answered the register empty, so no card in this cut claims to have seen a value. */
function relationshipLagOverrideRecord(row) {
  const a = (row && row.assignment) || row || {};
  const text = (value) => (value == null || value === "" ? null : String(value));
  return {
    relationshipId: a.relationship_id == null ? "" : String(a.relationship_id),
    option: text(a.option),
    calendarId: text(a.calendar_id),
    calendarVersion: a.calendar_version == null ? null : String(a.calendar_version),
    revision: a.record_revision == null ? null : String(a.record_revision),
    contract: text(row && row.contract_version),
    kind: text(row && row.kind),
  };
}

/** One served edge, folded onto the activity rows the master answered for its two ends. The edge itself is
    `activityLinkRecord`'s shape: the ids, the type, the lag as the route's own decimal string, the unit,
    and the row's revision. */
function relationshipEdgeRecord(row, byId) {
  const link = activityLinkRecord(row);
  const pred = link.predecessor ? byId.get(link.predecessor) || null : null;
  const succ = link.successor ? byId.get(link.successor) || null : null;
  return {
    ...link,
    predName: pred ? pred.name : null,
    predStatus: pred ? pred.status : null,
    succName: succ ? succ.name : null,
    succStatus: succ ? succ.status : null,
    /* Which end the master did not answer, measured per row rather than assumed. All 735 edges measured
       joined on both ends, so on this preview both flags are false and every row paints whole. */
    predMissing: !pred,
    succMissing: !succ,
    scopeRevision: row && row.scope && row.scope.project_revision != null
      ? String(row.scope.project_revision)
      : null,
    /* A flag on the served string, so a negative lag would print the sign the read carried rather than one
       this client inferred. Zero of them on all five projects measured. */
    lagNegative: link.lag != null && Number(link.lag) < 0,
  };
}

/** The same depth-first walk the platform runs before it stores an edge (`p6_relationship_api.py:143-164`),
    run over the edges it answered. A cycle here would mean the read and the write boundary disagree, which
    is a fact this screen prints instead of hiding behind a drawn arrow. */
function relationshipHasCycle(adj) {
  const state = new Map();
  const stack = [];
  for (const start of adj.keys()) {
    if (state.get(start)) continue;
    stack.push([start, 0]);
    while (stack.length) {
      const top = stack[stack.length - 1];
      const node = top[0];
      if (top[1] === 0) state.set(node, 1);
      const neighbours = adj.get(node) || [];
      let descended = false;
      while (top[1] < neighbours.length) {
        const next = neighbours[top[1]];
        top[1] += 1;
        const seen = state.get(next);
        if (seen === 1) return true;
        if (!seen) {
          stack.push([next, 0]);
          descended = true;
          break;
        }
      }
      if (!descended) {
        state.set(node, 2);
        stack.pop();
      }
    }
  }
  return false;
}

/** Whether a read answered with an envelope this screen's cards describe. A refusal and a foreign contract
    are both "no data here", and the card prints which of the two `readError` names; unit 22 settled this
    rule for a join read (`identity-source.test.mjs:3195`), and the relationships tab applies it to all
    three of its secondary reads rather than only to the spine. */
function answeredOnContract(read, expected) {
  return !!read && read.ok && !contractMismatch(read.payload && read.payload.contract_version, expected);
}

function buildRelationshipsView({ projectId, edgeRead, lagRegRead, activityRead, settingsRead, cpmRead }) {
  const edgeRows = edgeRead.ok ? (edgeRead.payload || {}).relationships || [] : [];
  const activityRows = answeredOnContract(activityRead, ACTIVITY_MASTER_CONTRACT) ? ((activityRead.payload || {}).activities || []).map(activityRecord) : [];
  const byId = new Map();
  for (const a of activityRows) if (a.id && !byId.has(a.id)) byId.set(a.id, a);
  const rows = edgeRows.map((row) => relationshipEdgeRecord(row, byId));
  const painted = rows.filter((r) => !r.predMissing && !r.succMissing);
  /* The time base is read for two members only: the calendar the lag unit would resolve against, and the
     as-of date. `ganttSettingsRecord` is reused rather than re-derived so both tabs print one reading of
     the same envelope. */
  const settings = answeredOnContract(settingsRead, GANTT_SETTINGS_CONTRACT) ? ganttSettingsRecord(settingsRead.payload) : null;
  const assignments = answeredOnContract(lagRegRead, REL_LAG_CONTRACT)
    ? ((lagRegRead.payload || {}).assignments || []).map(relationshipLagOverrideRecord)
    : null;

  const typeCounts = {};
  for (const ty of REL_TYPE_VOCABULARY) typeCounts[ty] = 0;
  let outsideVocabulary = 0;
  const lagHist = {};
  const lagUnitCounts = {};
  const edgeIds = new Set();
  const idsSeen = new Set();
  const tripleSeen = new Set();
  const pairTypes = new Map();
  const adj = new Map();
  let lagNull = 0;
  let lagZero = 0;
  let lagNonZero = 0;
  let lagNegative = 0;
  let selfLoops = 0;
  let dupTriples = 0;
  let dupPairs = 0;
  let dupIds = 0;
  for (const r of rows) {
    if (r.type && typeCounts[r.type] !== undefined) typeCounts[r.type] += 1;
    else outsideVocabulary += 1;
    if (r.lag == null) {
      lagNull += 1;
    } else {
      lagHist[r.lag] = (lagHist[r.lag] || 0) + 1;
      const n = Number(r.lag);
      if (n === 0) lagZero += 1;
      else lagNonZero += 1;
      if (n < 0) lagNegative += 1;
    }
    const unit = r.lagUnit || "—";
    lagUnitCounts[unit] = (lagUnitCounts[unit] || 0) + 1;
    if (r.id) {
      if (idsSeen.has(r.id)) dupIds += 1;
      idsSeen.add(r.id);
    }
    const p = r.predecessor || "";
    const s = r.successor || "";
    if (p) edgeIds.add(p);
    if (s) edgeIds.add(s);
    if (p && p === s) selfLoops += 1;
    const triple = `${p}|${s}|${r.type || ""}`;
    if (tripleSeen.has(triple)) dupTriples += 1;
    else tripleSeen.add(triple);
    const pair = `${p}|${s}`;
    if (!pairTypes.has(pair)) pairTypes.set(pair, new Set());
    pairTypes.get(pair).add(r.type || "");
    if (!adj.has(p)) adj.set(p, []);
    adj.get(p).push(s);
  }
  /* Repeated triples and multi-type pairs are different figures: one pair the read answered with two types
     is not a duplicate edge, it is two edges. Both are printed. */
  for (const set of pairTypes.values()) if (set.size > 1) dupPairs += 1;
  let lagLo = null;
  let lagHi = null;
  for (const key of Object.keys(lagHist)) {
    const n = Number(key);
    if (!Number.isFinite(n)) continue;
    if (lagLo === null || n < Number(lagLo)) lagLo = key;
    if (lagHi === null || n > Number(lagHi)) lagHi = key;
  }
  const overrideJoining = assignments
    ? assignments.filter((a) => a.relationshipId && idsSeen.has(a.relationshipId)).length
    : null;
  const overrideOptions = {};
  for (const a of assignments || []) {
    const k = a.option || "—";
    overrideOptions[k] = (overrideOptions[k] || 0) + 1;
  }

  return {
    synthetic: false,
    pending: false,
    projectId,
    /* The edge read is the spine this screen is labelled by; the register and the master are named beside
       it because the tab reads all three to draw one table. */
    contract: edgeRead.ok ? (edgeRead.payload || {}).contract_version || null : null,
    lagContract: lagRegRead.ok ? (lagRegRead.payload || {}).contract_version || null : null,
    activityContract: activityRead.ok ? (activityRead.payload || {}).contract_version || null : null,
    settingsContract: settings ? settings.contract : null,
    scopeRevision: rows.length && rows[0].scopeRevision ? rows[0].scopeRevision : null,
    dataDate: settings ? settings.dataDate : null,
    calendar: settings ? settings.calendar : null,
    rows,
    typeCounts,
    outsideVocabulary,
    lagHist,
    lagUnitCounts,
    /* The register's own rows, or null when the read was refused: an empty array and an unanswered
       register are different sentences and the card prints whichever the read gave. */
    overrides: assignments,
    overrideOptions,
    overrideJoining,
    criticalityConfig: settings ? settings.criticalityConfig : [],
    census: {
      edges: rows.length,
      painted: painted.length,
      unpainted: rows.length - painted.length,
      activities: activityRows.length,
      edgeEndpoints: edgeIds.size,
      distinctPred: new Set(rows.map((r) => r.predecessor || "")).size,
      distinctSucc: new Set(rows.map((r) => r.successor || "")).size,
      missingPred: rows.filter((r) => r.predMissing).length,
      missingSucc: rows.filter((r) => r.succMissing).length,
      distinctIds: idsSeen.size,
      dupIds,
      distinctTriples: tripleSeen.size,
      dupTriples,
      dupPairs,
      selfLoops,
      cyclic: relationshipHasCycle(adj),
      lagNull,
      lagZero,
      lagNonZero,
      lagNegative,
      lagDistinct: Object.keys(lagHist).length,
      lagMin: lagLo,
      lagMax: lagHi,
      lagUnits: Object.keys(lagUnitCounts).length,
      revDistinct: new Set(rows.map((r) => r.revision || "")).size,
      overrides: assignments ? assignments.length : null,
    },
    errors: {
      edges: readError(edgeRead, ACTIVITY_RELATIONSHIP_CONTRACT),
      endpoints: readError(activityRead, ACTIVITY_MASTER_CONTRACT),
      overrides: readError(lagRegRead, REL_LAG_CONTRACT),
      calendar: readError(settingsRead, GANTT_SETTINGS_CONTRACT),
    },
    refused: {
      edges: refusalOf(edgeRead),
      endpoints: refusalOf(activityRead),
      overrides: refusalOf(lagRegRead),
      calendar: refusalOf(settingsRead),
      critical: refusalOf(cpmRead),
    },
    reads: {
      edges: edgeRows.length,
      activities: activityRows.length,
      painted: painted.length,
      edgeStatus: edgeRead.status || null,
      lagRegStatus: lagRegRead.status || null,
      activityStatus: activityRead.status || null,
      settingsStatus: settingsRead.status || null,
      cpmStatus: cpmRead.status || null,
    },
  };
}

/** A section's own refusal: the code the route answered, or CONTRACT_MISMATCH when it answered a contract
    this screen's cards do not describe. Shared with nothing else so a card cannot inherit another's error. */
function readError(read, expected) {
  if (!read) return null;
  if (read.ok) {
    return contractMismatch(read.payload && read.payload.contract_version, expected) ? CONTRACT_MISMATCH.code : null;
  }
  return read.error ? read.error.code : null;
}

function buildRelationshipsSections({ edgeRead, lagRegRead, activityRead, settingsRead, cpmRead, view }) {
  const frame = (read, expected, empty) => {
    if (!read || !read.ok) return assistantBlockedFrame(read ? read.error : null);
    if (contractMismatch(read.payload && read.payload.contract_version, expected)) return assistantBlockedFrame(CONTRACT_MISMATCH);
    return assistantReadyFrame(empty ? "empty" : "ready");
  }
  /* Seven frames, each stating the answer its own read gave. Two of them are framed by the same
     `…/p6/relationships` read because the lag column has no read of its own — the card says so rather
     than implying a second request — and two are typed by this client: `critical`, whose route answered
     405 and is framed by that refusal, and `edits`, which no read of this cut reached. */
  return {
    edges: frame(edgeRead, ACTIVITY_RELATIONSHIP_CONTRACT, view.census.edges === 0),
    endpoints: frame(activityRead, ACTIVITY_MASTER_CONTRACT, view.census.activities === 0),
    lag: frame(edgeRead, ACTIVITY_RELATIONSHIP_CONTRACT, view.census.edges === 0),
    overrides: frame(lagRegRead, REL_LAG_CONTRACT, !(view.overrides && view.overrides.length)),
    calendar: frame(settingsRead, GANTT_SETTINGS_CONTRACT, !view.calendar),
    critical: cpmRead.ok
      ? assistantBlockedFrame(GANTT_CPM_NOT_BOUND)
      : assistantBlockedFrame(refusalOf(cpmRead)),
    edits: assistantBlockedFrame(REL_EDIT_NOT_BOUND),
  };
}

async function runRelationships() {
  relTree = { ...relTree, status: "loading", sections: pendingSections(REL_SECTION_KEYS), error: null, view: null };
  publish("loading", "relationships");
  const gate = projectReadGate();
  if (!gate.allowed) return failRelationships({ code: gate.reason, retryable: false });
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  /* Five independent GETs and no follow-up. The snapshot read is made on purpose: its 405 is the proof this
     tab prints in place of a critical badge, and a code the route answered is worth more than one this
     document typed. The CPM address and the settings address are the same two item 25 measured; the tab
     reads them for their refusals and their names, not for numbers it would have to compute itself.
     No filter, sort or row selection costs a request: the route ignores `predecessor_id` and `page_size`
     (both still answered 238 rows), so a second read would fetch the same envelope again. */
  const [edgeRead, lagRegRead, activityRead, settingsRead, cpmRead] = await Promise.all([
    readJson(`${base}/p6/relationships`),
    readJson(`${base}/p6/relationships/lag-calendar`),
    readJson(`${base}/p6/activities`),
    readJson(`${base}/p6/schedule/settings`),
    readJson(`${base}/p6/schedule/snapshots`),
  ]);
  if (!edgeRead.ok) return failRelationships(edgeRead.error);
  if (contractMismatch(edgeRead.payload && edgeRead.payload.contract_version, ACTIVITY_RELATIONSHIP_CONTRACT)) {
    return failRelationships(CONTRACT_MISMATCH);
  }
  const view = buildRelationshipsView({
    projectId, edgeRead, lagRegRead, activityRead, settingsRead, cpmRead,
  });
  relTree = {
    ...relTree,
    status: "ready",
    view,
    error: null,
    sections: buildRelationshipsSections({
      edgeRead, lagRegRead, activityRead, settingsRead, cpmRead, view,
    }),
  };
  publish("ready", "relationships");
  return relTree;
}

function failRelationships(error) {
  const sections = {};
  for (const key of REL_SECTION_KEYS) sections[key] = assistantBlockedFrame(error);
  relTree = { ...relTree, status: "blocked", view: null, sections, error };
  publish("blocked", "relationships");
  return relTree;
}

export function loadRelationships({ force = false } = {}) {
  if (relTree.promise && !force) return relTree.promise;
  const run = runRelationships();
  relTree = { ...relTree, promise: run };
  return run;
}

export function relationshipsState() {
  return relTree;
}

export function relationshipsView() {
  if (relTree.view) return relTree.view;
  if (isEnvironmentBound("relationships")) return pendingRelationshipsView();
  return null;
}

export function relationshipsSections() {
  return relTree.sections;
}

/* Empty on purpose: a bound table shows frames, not rows, until the platform answers. Every field below is
   the shape a ready view has, so no card can read a `null` as a served zero. */
function pendingRelationshipsView() {
  return {
    synthetic: false,
    pending: true,
    projectId: null,
    contract: null,
    lagContract: null,
    activityContract: null,
    settingsContract: null,
    scopeRevision: null,
    dataDate: null,
    calendar: null,
    rows: [],
    typeCounts: REL_TYPE_VOCABULARY.reduce((acc, ty) => { acc[ty] = null; return acc; }, {}),
    outsideVocabulary: null,
    lagHist: {},
    lagUnitCounts: {},
    overrides: null,
    overrideOptions: {},
    overrideJoining: null,
    criticalityConfig: [],
    census: {
      edges: 0, painted: 0, unpainted: 0, activities: 0, edgeEndpoints: 0,
      distinctPred: 0, distinctSucc: 0, missingPred: 0, missingSucc: 0,
      distinctIds: 0, dupIds: 0, distinctTriples: 0, dupTriples: 0, dupPairs: 0,
      selfLoops: 0, cyclic: false, lagNull: 0, lagZero: 0, lagNonZero: 0, lagNegative: 0,
      lagDistinct: 0, lagMin: null, lagMax: null, lagUnits: 0, revDistinct: 0, overrides: null,
    },
    errors: { edges: null, endpoints: null, overrides: null, calendar: null },
    refused: { edges: null, endpoints: null, overrides: null, calendar: null, critical: null },
    reads: {
      edges: 0, activities: 0, painted: 0,
      edgeStatus: null, lagRegStatus: null, activityStatus: null, settingsStatus: null, cpmStatus: null,
    },
  };
}

/* ============================== Engineering · Costs tab (map item 27) ==============================

   The Costs tab was the Engineering screen whose every number the page invented. `renderCosts` drew five KPI
   chips (`€ 21.9M`, `€ 7.58M`, `€ 7.72M`, `€ 22.28M`, `−€ 0.34M`, screens-core.js:1883-1885 at the cut this unit
   replaced), a cost-account table whose budget column came from the authored `wbs` array's `cost` field and whose
   actual and forecast columns came from two literal arrays (`[148, 3068, 3696, 806, 0, 0]`,
   `[164, 6260, 6000, 3216, 2720, 3920]`, `:1897-1899`), a variance column subtracted on the client at `:1900`, and
   a CPI/SPI card with `0.98` and `0.96` typed into the markup at `:1907-1908`. Measured on the booted preview of
   this tree (`cd0ad2da57b5e8d19bd2e173845910616abe2b1b`) over four read-only passes
   (`D:/Temp/u27/probe-cost.log`, `probe-cost2.log`, `probe-cost3.log`, `probe-cost4.log`) the platform answers the
   money itself, and answers a different set of questions than the page implied:

     · `GET …/p6/cost-accounts` → **200**, `p6-cost-account-api.v1`, envelope `{contract_version, kind, scope,
       cost_accounts}`, each row a wrapper whose `cost_account` member carries exactly
       `{account_id, name, parent_account_id, description}`. **Eight rows on each reference project, and no amount
       field on any of them** — the union of the eight rows' keys is those four names, and the single-account
       address answers the same wrapper for an id the list served. So the table this tab drew under the heading
       "Cost accounts", with Budget / Actual / Forecast / Variance columns, is not this read: the money lives in two
       other families, and this cut prints the account rows for the hierarchy they are and says plainly that they
       carry no figures.
     · `GET …/p6/expenses` → **200**, `p6-expense-api.v1`, **233 rows** per reference project, each wrapped in
       `expense` with `{expense_id, name, category, activity_id, wbs_id, expense_date, planned_cost, actual_cost,
       remaining_cost, currency, note, vendor, auto_compute_actuals, at_completion_cost}`. Of the 233:
       `remaining_cost` on all of them, `planned_cost` on **45**, `actual_cost` on **53**, `at_completion_cost` on
       **53**, `expense_date` on **8**, `activity_id` on 225, **`wbs_id` on none** and `vendor` on none; `category`
       on all, with **180 of the 233 named "Derived remaining cost"**; and `currency` `USD` on all 233. So the
       expense read is the money the page wanted and cannot be laid out as the page wanted it: no expense row names
       a WBS element, so no served read joins this family to the cost-account hierarchy, and this tab prints the
       census rather than a per-account total it would have to compute.
     · `GET …/p6/financial-periods` → **200**, `p6-financial-period-api.v1`, **23 rows** on `CUBI-REF-001`
       (21 on `-002`, 22 on `-003`), each `{period_id, name, start_date, end_date, status}`, **22 `CLOSED` and 1
       `OPEN`**. The read carries no money for a period.
     · **Nothing earned-value answers over GET.** `GET …/p6/earned-value` → **404** `ROUTE_NOT_FOUND`, which is
       what this document already recorded at `source.js:3791`; `POST` with no body → **400**
       `EVM_BASELINE_ID_REQUIRED`. The boundary is a read model reached by POST (`project_lifecycle_routes.py:12503`
       returns for any other method) and it requires the baseline id and the currency rather than guessing them: a
       guessed currency is refused `EVM_ACTUAL_CURRENCY_MISMATCH`.
     · `GET …/p6/baselines` → **200**, `p6-baseline-api.v1`, **one** baseline on each reference project
       (`CUBI-REF-001-BL-001`, `PRIMARY`, `source_revision 1`), so the id the POST needs is a served field, not a
       page constant. The Data Date comes from `GET …/workbench/context` (`2026-11-22` here), and the currency from
       the expense rows above — the same three-input rule the Reports environment already follows at
       `:1498-1511`, and no client today's date.
     · `POST …/p6/earned-value` → **200** with `p6-earned-value-read-model.v1` and twelve snapshot figures, each a
       decimal string: `planned_value 185888888.7371428571428571429`, `earned_value 185839305.40385`,
       `actual_cost 190671249.93`, `cost_variance -4831944.52615`, `schedule_variance -49583.3332928571428571429`,
       `cost_performance_index 0.9746582427716610500744935249`,
       `schedule_performance_index 0.9997332635983263598326359830`, `budget_at_completion 244999999.80`,
       `estimate_to_complete 60698911.47476800820302486542`,
       `estimate_at_completion 251370161.4047680082030248654`,
       `variance_at_completion -6370161.6047680082030248654`, `performance_factor 1.026000659632523020936854978`.
       Every one of the five chips the page invented has a served counterpart, and the two it printed as
       two-decimal constants are served to thirty places. The envelope echoes the three inputs it accepted
       (`baseline_id`, `data_date`, `currency`), and states `pv_method`
       `LINEAR_WORKING_DAYS_ACTIVITY_BUDGET` and `calculation_mode` `PLANNED_VALUES_PLANNED_DATES`.
     · **Per-WBS money is served**, in the same envelope: `wbs_rollups` answers **48 rows** of
       `{wbs_id, activity_count, planned_value, earned_value, actual_cost, budget_at_completion, currency}` — that
       is the table this tab draws, with the four columns the read has and no fifth the client would have to
       subtract. `cost_adjustments` answers **8 rows** of `{wbs_id, actual_cost, remaining_cost}` and its first row
       carries **`wbs_id: null`**, so the card prints the unattributed row as unattributed. `activities` answers 180
       entries as positional arrays rather than objects, which is why the per-activity column the prototype implied
       is not printed here.
     · `POST …/p6/earned-value/periods` → **200** with `p6-earned-value-period-series.v1`, **23 period rows** of
       `{period_id, name, start_date, end_date, status, planned_value, period_planned_value, period_actual_cost,
       cumulative_actual_cost, actual_activity_count, pv_method}`, `period_earned_value_available` **false**,
       `unassigned_period_actuals` empty, a `totals` object of six served figures, a `current_earned_value` snapshot
       repeating the twelve, and three served `limitations`:
       `EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT`, `PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES`,
       `PLANNED_VALUE_IS_TIME_PHASED_AT_PERIOD_END`. The prototype drew an S-curve here from nine literal
       percentages; the curve is the Progress tab's screen, and what this tab prints instead is the period table
       with the read model's own three clauses beside it.
     · **Activity actuals are booked in one period only.** `GET …/p6/activity-period-actuals` → **200**,
       `p6-activity-period-actual-api.v1`, **180 rows** wrapped in `activity_period_actual` of
       `{actual_id, activity_id, period_id, actual_units, actual_cost, unit, currency, note}` and **every field
       populated on all 180** — the only cost read of the family with no nulls. Of those rows **180 name the same
       period, `CUBI-REF-001-PER-23`**, which is the one `OPEN` financial period above, over 180 distinct
       activities. That is the served reason the period series states `PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES` and
       answers `period_earned_value_available` false: per-activity money exists for the status-date period and
       nowhere else, so a closed period's cost column is the rollups' figure, not this one's.
     · **The two POSTs read and do not write.** Each pass bracketed them with the project revision the server
       reports for `GET …/api/projects/{id}`: `revision_before 1`, `revision_after 1` on all three reference
       projects and again on the fourth pass. The route computes the answer from stored facts and accepts no client
       figure (`project_lifecycle_routes.py:12468-12473`), which is what lets a read-only tab ask it by POST at all.

   The write affordances beside this tab stay in the document and change what they mean. Cost accounts are created
   by `POST …/p6/cost-accounts` behind `PROJECT_WRITE`, an owned checkout lease and an `expected_revision`
   (`project_lifecycle_routes.py:3598-3606`), and expenses and financial periods answer their own POST/PATCH/DELETE
   pair; this cut sent no write verb — the eight requests are six GETs and two POSTs to read boundaries. So the
   edits card carries `COST_EDITS_NOT_BOUND`, a code the client observed about itself, and the `accounts` and
   `export` buttons in the tab's own toolbar are answered by the read-only notice rather than a dialog or a toast. */

const COST_ACCOUNT_CONTRACT = "p6-cost-account-api.v1";
const COST_EXPENSE_CONTRACT = "p6-expense-api.v1";
const COST_FINANCIAL_PERIOD_CONTRACT = "p6-financial-period-api.v1";
const COST_PERIOD_ACTUAL_CONTRACT = "p6-activity-period-actual-api.v1";
const COST_SECTION_KEYS = ["snapshot", "rollups", "accounts", "expenses", "actuals", "periods", "series", "edits"];

/* The four amount fields one expense row can carry, listed so the census the tab prints is a count over named
   members rather than a scan for "anything that looks like money". The same list decides whether a cost-account
   row carries an amount at all, and on the measured reads it never does. */
const COST_EXPENSE_MONEY_FIELDS = ["planned_cost", "actual_cost", "remaining_cost", "at_completion_cost"];

/* One client-observed code, for the branch no read of this unit can reach. POST, PATCH and DELETE exist on these
   families behind `PROJECT_WRITE`, an owned checkout lease and an integer `expected_revision`
   (`project_lifecycle_routes.py:3598-3606`, `:9469-9567`), and this cut measured reads only. Named the way
   `RELATIONSHIP_EDITS_NOT_BOUND` above is: what this client will not do, not a refusal a route issued. */
const COST_EDIT_NOT_BOUND = { code: "COST_EDITS_NOT_BOUND", retryable: false };

let costBook = {
  status: "idle", view: null, sections: pendingSections(COST_SECTION_KEYS), error: null, promise: null,
};

const costText = (value) => (value == null || value === "" ? null : String(value));
const costMoney = (value) => (value == null || value === "" ? null : String(value));

/** One cost account exactly as the read wraps it. No amount is copied here because none is answered; `hasAmount`
    is the tab's claim that the row itself carries no money field, tested against the four named expense fields
    rather than against a guess at what a money field would be called. */
function costAccountRecord(row) {
  const a = (row && row.cost_account) || row || {};
  return {
    accountId: costText(a.account_id) || "",
    name: costText(a.name),
    parentAccountId: costText(a.parent_account_id),
    description: costText(a.description),
    hasAmount: COST_EXPENSE_MONEY_FIELDS.some((f) => a[f] != null && a[f] !== ""),
    contract: costText(row && row.contract_version),
    kind: costText(row && row.kind),
  };
}

/** One expense row, every figure kept as the served decimal string. */
function costExpenseRecord(row) {
  const e = (row && row.expense) || row || {};
  return {
    expenseId: costText(e.expense_id) || "",
    name: costText(e.name),
    category: costText(e.category),
    activityId: costText(e.activity_id),
    wbsId: costText(e.wbs_id),
    expenseDate: costText(e.expense_date),
    plannedCost: costMoney(e.planned_cost),
    actualCost: costMoney(e.actual_cost),
    remainingCost: costMoney(e.remaining_cost),
    atCompletionCost: costMoney(e.at_completion_cost),
    currency: costText(e.currency),
    autoComputeActuals: e.auto_compute_actuals === true,
    contract: costText(row && row.contract_version),
    kind: costText(row && row.kind),
  };
}

/** One financial period as `p6-financial-period-api.v1` names it — identity, window and status only. */
function costFinancialPeriodRecord(row) {
  const p = (row && row.financial_period) || row || {};
  return {
    periodId: costText(p.period_id) || "",
    name: costText(p.name),
    startDate: costText(p.start_date),
    endDate: costText(p.end_date),
    status: costText(p.status),
    contract: costText(row && row.contract_version),
    kind: costText(row && row.kind),
  };
}

/** One activity period actual as `p6-activity-period-actual-api.v1` wraps it — the family with no nulls, and the
    only one that names both an activity and a period next to its money. */
function costActualRecord(row) {
  const a = (row && row.activity_period_actual) || row || {};
  return {
    actualId: costText(a.actual_id) || "",
    activityId: costText(a.activity_id),
    periodId: costText(a.period_id),
    actualUnits: costMoney(a.actual_units),
    actualCost: costMoney(a.actual_cost),
    unit: costText(a.unit),
    currency: costText(a.currency),
    note: costText(a.note),
    contract: costText(row && row.contract_version),
    kind: costText(row && row.kind),
  };
}

/** One WBS rollup from inside the earned-value envelope: four served money columns and the row's own count. */
function costRollupRecord(row) {
  const r = row || {};
  return {
    wbsId: costText(r.wbs_id) || "",
    activityCount: costText(r.activity_count),
    plannedValue: costMoney(r.planned_value),
    earnedValue: costMoney(r.earned_value),
    actualCost: costMoney(r.actual_cost),
    budgetAtCompletion: costMoney(r.budget_at_completion),
    currency: costText(r.currency),
  };
}

/** One cost-adjustment row, including the served rows that name no WBS element at all. */
function costAdjustmentRecord(row) {
  const r = row || {};
  return {
    wbsId: costText(r.wbs_id),
    actualCost: costMoney(r.actual_cost),
    remainingCost: costMoney(r.remaining_cost),
  };
}

/** The twelve figures the read model answers under `earned_value`, field for field, string for string. Takes the
    whole envelope or a bare snapshot, because the same shape arrives twice: once under `earned_value` and once as
    the period series' `current_earned_value`. */
function costSnapshotRecord(source) {
  const s = (source && source.earned_value && typeof source.earned_value === "object") ? source.earned_value : source || {};
  return {
    plannedValue: costMoney(s.planned_value),
    earnedValue: costMoney(s.earned_value),
    actualCost: costMoney(s.actual_cost),
    costVariance: costMoney(s.cost_variance),
    scheduleVariance: costMoney(s.schedule_variance),
    cpi: costMoney(s.cost_performance_index),
    spi: costMoney(s.schedule_performance_index),
    budgetAtCompletion: costMoney(s.budget_at_completion),
    estimateToComplete: costMoney(s.estimate_to_complete),
    estimateAtCompletion: costMoney(s.estimate_at_completion),
    varianceAtCompletion: costMoney(s.variance_at_completion),
    performanceFactor: costMoney(s.performance_factor),
    etcMethod: costText(s.etc_method),
  };
}

/** One period row of the series, with only the columns the series itself answers. */
function costSeriesRecord(row) {
  const p = row || {};
  return {
    periodId: costText(p.period_id) || "",
    name: costText(p.name),
    startDate: costText(p.start_date),
    endDate: costText(p.end_date),
    status: costText(p.status),
    plannedValue: costMoney(p.planned_value),
    periodPlannedValue: costMoney(p.period_planned_value),
    periodActualCost: costMoney(p.period_actual_cost),
    cumulativeActualCost: costMoney(p.cumulative_actual_cost),
    actualActivityCount: costText(p.actual_activity_count),
  };
}

/* The three POST inputs, each taken from a read rather than typed. The currency rule is the Reports
   environment's (`:1506`): one distinct currency on the expense rows is a served fact, two are an ambiguity the
   tab states and does not resolve by preference. */
function costEvmRequest({ baselineId, dataDate, currencies }) {
  return {
    contract_version: EVM_READ_CONTRACT,
    ...(baselineId ? { baseline_id: baselineId } : {}),
    etc_method: EVM_METHOD,
    ...(dataDate ? { data_date: dataDate } : {}),
    ...(currencies.length === 1 ? { currency: currencies[0] } : {}),
  };
}

function buildCostsView({
  projectId, accountRead, expenseRead, periodRead, actualRead, baselineRead, contextRead, evmRead, seriesRead,
}) {
  const accountRows = accountRead.ok ? (accountRead.payload || {}).cost_accounts || [] : [];
  const expenseRows = expenseRead.ok ? (expenseRead.payload || {}).expenses || [] : [];
  const periodRows = periodRead.ok ? (periodRead.payload || {}).financial_periods || [] : [];
  const actualRows = actualRead.ok ? (actualRead.payload || {}).activity_period_actuals || [] : [];
  const baselineRows = baselineRead.ok ? (baselineRead.payload || {}).baselines || [] : [];
  const accounts = accountRows.map(costAccountRecord);
  const expenses = expenseRows.map(costExpenseRecord);
  const financialPeriods = periodRows.map(costFinancialPeriodRecord);
  const actuals = actualRows.map(costActualRecord);
  const baseline = baselineRows.length ? (baselineRows[0] && baselineRows[0].baseline) || baselineRows[0] : null;
  const baselineId = baseline ? costText(baseline.baseline_id) : null;
  const dataDate = contextRead.ok && contextRead.payload ? costText(contextRead.payload.data_date) : null;
  const currencies = [...new Set(expenses.map((e) => e.currency).filter(Boolean))];
  const evmPayload = evmRead.ok ? evmRead.payload || {} : {};
  const rollups = Array.isArray(evmPayload.wbs_rollups) ? evmPayload.wbs_rollups.map(costRollupRecord) : [];
  const adjustments = Array.isArray(evmPayload.cost_adjustments) ? evmPayload.cost_adjustments.map(costAdjustmentRecord) : [];
  const seriesPayload = seriesRead.ok ? seriesRead.payload || {} : {};
  const seriesRows = Array.isArray(seriesPayload.periods) ? seriesPayload.periods.map(costSeriesRecord) : [];
  const limitations = Array.isArray(seriesPayload.limitations) ? seriesPayload.limitations.map((x) => String(x)) : [];
  /* The activity-actual family's own shape, stated as sets rather than as a join: which periods the rows are
     booked in, how many activities they name, which units and currencies they carry. */
  const actualPeriodIds = [...new Set(actuals.map((a) => a.periodId).filter(Boolean))];
  const actualActivities = new Set(actuals.map((a) => a.activityId).filter(Boolean));
  const actualUnits = [...new Set(actuals.map((a) => a.unit).filter(Boolean))];
  const actualCurrencies = [...new Set(actuals.map((a) => a.currency).filter(Boolean))];
  /* Census over the rows the reads answered — how many carry each named field — never an arithmetic total. */
  const census = {
    accounts: accounts.length,
    accountsWithAmount: accounts.filter((a) => a.hasAmount).length,
    accountRoots: accounts.filter((a) => a.parentAccountId == null).length,
    expenses: expenses.length,
    expensePlanned: expenses.filter((e) => e.plannedCost != null).length,
    expenseActual: expenses.filter((e) => e.actualCost != null).length,
    expenseRemaining: expenses.filter((e) => e.remainingCost != null).length,
    expenseAtCompletion: expenses.filter((e) => e.atCompletionCost != null).length,
    expenseWbs: expenses.filter((e) => e.wbsId != null).length,
    expenseActivity: expenses.filter((e) => e.activityId != null).length,
    expenseDated: expenses.filter((e) => e.expenseDate != null).length,
    expenseDerived: expenses.filter((e) => e.category === "Derived remaining cost").length,
    actuals: actuals.length,
    actualsPriced: actuals.filter((a) => a.actualCost != null).length,
    actualsPeriods: actualPeriodIds.length,
    actualsActivities: actualActivities.size,
    actualsUnits: actualUnits.length,
    rollups: rollups.length,
    rollupsWithoutMoney: rollups.filter((r) => r.actualCost == null && r.earnedValue == null).length,
    adjustments: adjustments.length,
    adjustmentsUnattributed: adjustments.filter((r) => r.wbsId == null).length,
    periods: financialPeriods.length,
    periodsClosed: financialPeriods.filter((p) => p.status === "CLOSED").length,
    periodsOpen: financialPeriods.filter((p) => p.status === "OPEN").length,
    series: seriesRows.length,
    seriesActual: seriesRows.filter((r) => r.periodActualCost != null).length,
  };
  const categories = {};
  for (const e of expenses) {
    const key = e.category || "—";
    categories[key] = (categories[key] || 0) + 1;
  }
  const request = costEvmRequest({ baselineId, dataDate, currencies });
  return {
    synthetic: false,
    pending: false,
    projectId,
    accountContract: accountRead.ok ? costText((accountRead.payload || {}).contract_version) : null,
    expenseContract: expenseRead.ok ? costText((expenseRead.payload || {}).contract_version) : null,
    periodContract: periodRead.ok ? costText((periodRead.payload || {}).contract_version) : null,
    actualContract: actualRead.ok ? costText((actualRead.payload || {}).contract_version) : null,
    baselineContract: baselineRead.ok ? costText((baselineRead.payload || {}).contract_version) : null,
    evmContract: evmRead.ok ? costText(evmPayload.contract_version) : null,
    seriesContract: seriesRead.ok ? costText(seriesPayload.contract_version) : null,
    scopeRevision: evmPayload.scope ? costText(evmPayload.scope.project_revision) : null,
    kind: costText(evmPayload.kind),
    pvMethod: costText(evmPayload.pv_method),
    calculationMode: costText(evmPayload.calculation_mode),
    baselineId,
    baselineCount: baselineRows.length,
    baselineName: baseline ? costText(baseline.name) : null,
    baselineType: baseline ? costText(baseline.baseline_type) : null,
    dataDate,
    currency: currencies.length === 1 ? currencies[0] : null,
    currencies,
    evmSent: request,
    evmBaselineId: evmRead.ok ? costText(evmPayload.baseline_id) : null,
    evmDataDate: evmRead.ok ? costText(evmPayload.data_date) : null,
    evmCurrency: evmRead.ok ? costText(evmPayload.currency) : null,
    seriesBaselineId: seriesRead.ok ? costText(seriesPayload.baseline_id) : null,
    snapshot: evmRead.ok ? costSnapshotRecord(evmPayload) : null,
    rollups,
    adjustments,
    accounts,
    expenses,
    financialPeriods,
    actuals,
    actualPeriodIds,
    actualUnits,
    actualCurrencies,
    series: seriesRows,
    seriesTotals: seriesPayload.totals && typeof seriesPayload.totals === "object" ? seriesPayload.totals : null,
    seriesCurrent: seriesPayload.current_earned_value && typeof seriesPayload.current_earned_value === "object"
      ? costSnapshotRecord(seriesPayload.current_earned_value)
      : null,
    periodEarnedValueAvailable: typeof seriesPayload.period_earned_value_available === "boolean"
      ? seriesPayload.period_earned_value_available
      : null,
    unassignedPeriodActuals: Array.isArray(seriesPayload.unassigned_period_actuals)
      ? seriesPayload.unassigned_period_actuals.length
      : null,
    limitations,
    census,
    categories,
    reads: {
      accounts: accountRead.status || null,
      expenses: expenseRead.status || null,
      periods: periodRead.status || null,
      actuals: actualRead.status || null,
      baselines: baselineRead.status || null,
      context: contextRead.status || null,
      evm: evmRead.status || null,
      series: seriesRead.status || null,
    },
    evmCode: evmRead.ok ? null : evmRead.error && evmRead.error.code ? String(evmRead.error.code) : null,
    seriesCode: seriesRead.ok ? null : seriesRead.error && seriesRead.error.code ? String(seriesRead.error.code) : null,
  };
}

function buildCostsSections({ accountRead, expenseRead, periodRead, actualRead, evmRead, seriesRead, view }) {
  const frame = (read, expected, empty) => {
    if (!read || !read.ok) return assistantBlockedFrame(read ? read.error : null);
    if (contractMismatch(read.payload && read.payload.contract_version, expected)) return assistantBlockedFrame(CONTRACT_MISMATCH);
    return assistantReadyFrame(empty ? "empty" : "ready");
  };
  /* Eight frames, each stating the answer the read behind it gave. Two of them are framed by the same
     earned-value POST, because the per-WBS table and the header figures come out of one envelope — the card says
     so rather than implying a second request — and one is the client's own word for a family this line does not
     bind. The period series is framed by its own POST, which is the read that states the three limitations the
     card prints. The baseline and context reads have no card of their own: they are inputs the POST needs, and a
     card for them would be a card about this tab's plumbing. */
  return {
    snapshot: frame(evmRead, EVM_READ_CONTRACT, !view.snapshot),
    rollups: frame(evmRead, EVM_READ_CONTRACT, view.census.rollups === 0),
    accounts: frame(accountRead, COST_ACCOUNT_CONTRACT, view.census.accounts === 0),
    expenses: frame(expenseRead, COST_EXPENSE_CONTRACT, view.census.expenses === 0),
    actuals: frame(actualRead, COST_PERIOD_ACTUAL_CONTRACT, view.census.actuals === 0),
    periods: frame(periodRead, COST_FINANCIAL_PERIOD_CONTRACT, view.census.periods === 0),
    series: frame(seriesRead, EVM_PERIOD_CONTRACT, view.census.series === 0),
    edits: assistantBlockedFrame(COST_EDIT_NOT_BOUND),
  };
}

async function runCosts() {
  costBook = { ...costBook, status: "loading", sections: pendingSections(COST_SECTION_KEYS), error: null, view: null };
  publish("loading", "costs");
  const gate = projectReadGate();
  if (!gate.allowed) return failCosts({ code: gate.reason, retryable: false });
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  /* Six GETs, then two POSTs. The order is not a style choice: the earned-value boundary refuses without a
     baseline id, a data date and a currency, and all three are served facts — the first from the baseline
     register, the second from the workbench context, the third from the expense rows. Asking the POST before those
     reads would be asking it to guess, and a guessed currency is one of the refusals the route states. No filter,
     sort or period selection costs a request: the expense route answered the whole 233-row family and the actual
     route the whole 180, so the censuses the cards print narrow a complete read. */
  const [accountRead, expenseRead, periodRead, actualRead, baselineRead, contextRead] = await Promise.all([
    readJson(`${base}/p6/cost-accounts`),
    readJson(`${base}/p6/expenses`),
    readJson(`${base}/p6/financial-periods`),
    readJson(`${base}/p6/activity-period-actuals`),
    readJson(`${base}/p6/baselines`),
    readJson(`${base}/workbench/context`),
  ]);
  if (!accountRead.ok) return failCosts(accountRead.error);
  if (contractMismatch(accountRead.payload && accountRead.payload.contract_version, COST_ACCOUNT_CONTRACT)) {
    return failCosts(CONTRACT_MISMATCH);
  }
  const pre = buildCostsView({
    projectId, accountRead, expenseRead, periodRead, actualRead, baselineRead, contextRead,
    evmRead: { ok: false }, seriesRead: { ok: false },
  });
  const [evmRead, seriesRead] = await Promise.all([
    postJson(`${base}/p6/earned-value`, pre.evmSent),
    postJson(`${base}/p6/earned-value/periods`, { ...pre.evmSent, contract_version: EVM_PERIOD_CONTRACT }),
  ]);
  const view = buildCostsView({
    projectId, accountRead, expenseRead, periodRead, actualRead, baselineRead, contextRead, evmRead, seriesRead,
  });
  costBook = {
    ...costBook,
    status: "ready",
    view,
    error: null,
    sections: buildCostsSections({ accountRead, expenseRead, periodRead, actualRead, evmRead, seriesRead, view }),
  };
  publish("ready", "costs");
  return costBook;
}

function failCosts(error) {
  const sections = {};
  for (const key of COST_SECTION_KEYS) sections[key] = assistantBlockedFrame(error);
  costBook = { ...costBook, status: "blocked", view: null, sections, error };
  publish("blocked", "costs");
  return costBook;
}

export function loadCosts({ force = false } = {}) {
  if (costBook.promise && !force) return costBook.promise;
  const run = runCosts();
  costBook = { ...costBook, promise: run };
  return run;
}

export function costsState() {
  return costBook;
}

export function costsView() {
  if (costBook.view) return costBook.view;
  if (isEnvironmentBound("costs")) return pendingCostsView();
  return null;
}

export function costsSections() {
  return costBook.sections;
}

/* Empty on purpose: a bound table shows frames, not figures, until the platform answers. Every field below is the
   shape a ready view has, so no card can read a `null` as a served zero — the case that matters most on this tab,
   where a missing `variance_at_completion` and a served `0.00` would otherwise look identical. */
function pendingCostsView() {
  return {
    synthetic: false,
    pending: true,
    projectId: null,
    accountContract: null,
    expenseContract: null,
    periodContract: null,
    actualContract: null,
    baselineContract: null,
    evmContract: null,
    seriesContract: null,
    scopeRevision: null,
    kind: null,
    pvMethod: null,
    calculationMode: null,
    baselineId: null,
    baselineCount: null,
    baselineName: null,
    baselineType: null,
    dataDate: null,
    currency: null,
    currencies: [],
    evmSent: null,
    evmBaselineId: null,
    evmDataDate: null,
    evmCurrency: null,
    seriesBaselineId: null,
    snapshot: null,
    rollups: [],
    adjustments: [],
    accounts: [],
    expenses: [],
    financialPeriods: [],
    actuals: [],
    actualPeriodIds: [],
    actualUnits: [],
    actualCurrencies: [],
    series: [],
    seriesTotals: null,
    seriesCurrent: null,
    periodEarnedValueAvailable: null,
    unassignedPeriodActuals: null,
    limitations: [],
    census: {
      accounts: null, accountsWithAmount: null, accountRoots: null,
      expenses: null, expensePlanned: null, expenseActual: null, expenseRemaining: null,
      expenseAtCompletion: null, expenseWbs: null, expenseActivity: null, expenseDated: null,
      expenseDerived: null, rollups: null, rollupsWithoutMoney: null, adjustments: null,
      adjustmentsUnattributed: null, periods: null, periodsClosed: null, periodsOpen: null,
      actuals: null, actualsPriced: null, actualsPeriods: null, actualsActivities: null, actualsUnits: null,
      series: null, seriesActual: null,
    },
    categories: {},
    reads: {
      accounts: null, expenses: null, periods: null, actuals: null, baselines: null, context: null,
      evm: null, series: null,
    },
    evmCode: null,
    seriesCode: null,
  };
}
/* ============================== the calendars register (mission unit 2) ==============================

   Measured on the composed preview (`D:/Temp/ivid/probe-cal.log`, head 4415d0b7f, planner session,
   2027-01-01): `GET /api/projects/{p}/p6/calendars` -> 200 `p6-calendar-read-api.v1`, `calendars[3]` with
   rows `{calendar_id, calendar_version, kind, calendar_type, name, record_revision, base_calendar_id,
   base_calendar_version, schedulable}` — this runtime seeds OFFICE and SITE as `working-day` and SHIFT as
   `working-time`, each at version "1". Per calendar the list names three more addresses, each 200:
   `/{id}/{v}/snapshot` `p6-calendar-read-api.v1` `{calendar, snapshot}`, `/{id}/{v}/uses`
   `p6-calendar-usage-api.v1` `{calendar, total, counts, usages[]}` (OFFICE 163, SHIFT 0, SITE 297 here),
   and `/{id}/{v}/day-facts` `p6-calendar-day-facts.v1` `{calendar, overrides[]}` with row
   `{date, working, source}` (one local non-working override per seeded calendar).

   GETs only. The catalog is the spine: without its id and version a follow-up has no address. The three
   reads per calendar are addressed by exactly what the catalog answered, never by a guessed id. */

const CAL_READ_CONTRACT = "p6-calendar-read-api.v1";
const CAL_USAGE_CONTRACT = "p6-calendar-usage-api.v1";
const CAL_DAY_FACTS_CONTRACT = "p6-calendar-day-facts.v1";
const CAL_SECTION_KEYS = ["catalog", "snapshots", "usages", "facts"];

let calBook = { status: "idle", view: null, sections: pendingSections(CAL_SECTION_KEYS), error: null, promise: null };

function calendarRecord(row) {
  const r = row && typeof row === "object" ? row : {};
  return {
    id: r.calendar_id == null ? "" : String(r.calendar_id),
    version: r.calendar_version == null ? "" : String(r.calendar_version),
    kind: r.kind == null ? null : String(r.kind),
    calendarType: r.calendar_type == null ? null : String(r.calendar_type),
    name: r.name == null ? null : String(r.name),
    recordRevision: r.record_revision == null ? null : String(r.record_revision),
    baseId: r.base_calendar_id == null ? null : String(r.base_calendar_id),
    baseVersion: r.base_calendar_version == null ? null : String(r.base_calendar_version),
    schedulable: r.schedulable == null ? null : Boolean(r.schedulable),
  };
}

function calendarFollowError(read) {
  if (!read) return { code: null, retryable: false };
  if (read.ok) return null;
  return { code: read.error ? read.error.code || null : null, retryable: read.error ? Boolean(read.error.retryable) : false };
}

async function runCalendars() {
  calBook = { ...calBook, status: "loading", sections: pendingSections(CAL_SECTION_KEYS), error: null, view: null };
  publish("loading", "calendars");
  const gate = projectReadGate();
  if (!gate.allowed) return failCalendars({ code: gate.reason, retryable: false });
  const ctx = bridgeContext() || {};
  const projectId = ctx.projectId || "CUBI-REF-001";
  const base = `/api/projects/${encoded(projectId)}`;
  /* One GET first: the catalog is the spine, and the three follow-ups per calendar need the exact id and
     version it answers. */
  const listRead = await readJson(`${base}/p6/calendars`);
  if (!listRead.ok) return failCalendars(listRead.error);
  if (contractMismatch(listRead.payload && listRead.payload.contract_version, CAL_READ_CONTRACT)) {
    return failCalendars(CONTRACT_MISMATCH);
  }
  const headers = (listRead.payload.calendars || []).map(calendarRecord);
  /* Follow-ups, addressed by the catalog's own id+version. The usage read can only be made after the list
     names the calendar; a refusal is kept as the route's own code and printed in place of a count. */
  const follow = await mapLimit(headers, 4, async (cal) => {
    const at = cal.id && cal.version
      ? `${base}/p6/calendars/${encoded(cal.id)}/${encoded(cal.version)}`
      : null;
    const [snapshotRead, usageRead, factsRead] = at
      ? await Promise.all([
          readJson(`${at}/snapshot`),
          readJson(`${at}/uses`),
          readJson(`${at}/day-facts`),
        ])
      : [null, null, null];
    return { cal, snapshotRead, usageRead, factsRead };
  });
  const view = buildCalendarsView({ projectId, listRead, follow });
  calBook = {
    ...calBook,
    status: "ready",
    view,
    error: null,
    sections: buildCalendarsSections({ listRead, follow, view }),
  };
  publish("ready", "calendars");
  return calBook;
}

function failCalendars(error) {
  const sections = {};
  for (const key of CAL_SECTION_KEYS) sections[key] = assistantBlockedFrame(error);
  calBook = { ...calBook, status: "blocked", view: null, sections, error };
  publish("blocked", "calendars");
  return calBook;
}

export function loadCalendars({ force = false } = {}) {
  if (calBook.promise && !force) return calBook.promise;
  const run = runCalendars();
  calBook = { ...calBook, promise: run };
  return run;
}

export function calendarsState() {
  return calBook;
}

export function calendarsView() {
  if (calBook.view) return calBook.view;
  if (isEnvironmentBound("calendars")) return pendingCalendarsView();
  return null;
}

export function calendarsSections() {
  return calBook.sections;
}

/* Empty on purpose: a bound screen shows a frame, not an authored row, until the platform answers. Every
   field below is the shape a ready view has, so no card can read a `null` as a served zero. */
function pendingCalendarsView() {
  return {
    synthetic: false,
    pending: true,
    projectId: null,
    contract: null,
    rows: [],
    reads: { catalog: 0, snapshots: 0, snapshotErrors: 0, usages: 0, usageErrors: 0, facts: 0, factsErrors: 0 },
  };
}

function buildCalendarsView({ projectId, listRead, follow }) {
  const rows = follow.map(({ cal, snapshotRead, usageRead, factsRead }) => {
    const snapPayload = snapshotRead && snapshotRead.ok ? snapshotRead.payload || {} : null;
    const usagePayload = usageRead && usageRead.ok ? usageRead.payload || {} : null;
    const factsPayload = factsRead && factsRead.ok ? factsRead.payload || {} : null;
    const overrides = factsPayload && Array.isArray(factsPayload.overrides) ? factsPayload.overrides : [];
    return {
      ...cal,
      /* The snapshot's own envelope and definition are kept as the register sent them: the calendar dto the
         snapshot read answers and the definition object, neither recomputed nor renamed. */
      snapshotCalendar: snapPayload ? calendarRecord(snapPayload.calendar) : null,
      snapshotKeys: snapPayload && snapPayload.snapshot && typeof snapPayload.snapshot === "object"
        ? Object.keys(snapPayload.snapshot) : [],
      snapshot: snapPayload ? snapPayload.snapshot ?? null : null,
      usageTotal: usagePayload && usagePayload.total != null ? String(usagePayload.total) : null,
      usageCounts: usagePayload && usagePayload.counts && typeof usagePayload.counts === "object"
        ? usagePayload.counts : null,
      usages: usagePayload && Array.isArray(usagePayload.usages) ? usagePayload.usages : [],
      overrides: overrides.map((o) => ({
        date: o && o.date != null ? String(o.date) : null,
        working: o && o.working != null ? Boolean(o.working) : null,
        source: o && o.source != null ? String(o.source) : null,
      })),
      snapshotError: calendarFollowError(snapshotRead),
      usageError: calendarFollowError(usageRead),
      factsError: calendarFollowError(factsRead),
    };
  });
  return {
    synthetic: false,
    pending: false,
    projectId,
    contract: listRead.payload.contract_version || null,
    rows,
    reads: {
      catalog: rows.length,
      snapshots: rows.filter((r) => !r.snapshotError).length,
      snapshotErrors: rows.filter((r) => r.snapshotError).length,
      usages: rows.filter((r) => !r.usageError).length,
      usageErrors: rows.filter((r) => r.usageError).length,
      facts: rows.filter((r) => !r.factsError).length,
      factsErrors: rows.filter((r) => r.factsError).length,
    },
  };
}

function buildCalendarsSections({ listRead, follow, view }) {
  const codes = (pick) => follow.map(pick).filter(Boolean);
  return {
    catalog: {
      status: "ready",
      code: null,
      error: null,
      note: {
        contract: listRead.payload.contract_version || null,
        rows: view.rows.length,
        unschedulable: view.rows.filter((r) => r.schedulable === false).length,
        ids: view.rows.map((r) => r.id),
      },
    },
    snapshots: {
      status: "ready",
      code: null,
      error: null,
      note: {
        answered: view.reads.snapshots,
        refusals: view.reads.snapshotErrors,
        codes: codes((f) => (f.snapshotRead && !f.snapshotRead.ok ? f.snapshotRead.error && f.snapshotRead.error.code : null)),
      },
    },
    usages: {
      status: "ready",
      code: null,
      error: null,
      note: {
        answered: view.reads.usages,
        refusals: view.reads.usageErrors,
        totals: view.rows.map((r) => ({ id: r.id, total: r.usageTotal })),
        codes: codes((f) => (f.usageRead && !f.usageRead.ok ? f.usageRead.error && f.usageRead.error.code : null)),
      },
    },
    facts: {
      status: "ready",
      code: null,
      error: null,
      note: {
        answered: view.reads.facts,
        refusals: view.reads.factsErrors,
        overrides: view.rows.reduce((n, r) => n + r.overrides.length, 0),
        codes: codes((f) => (f.factsRead && !f.factsRead.ok ? f.factsRead.error && f.factsRead.error.code : null)),
      },
    },
  };
}
