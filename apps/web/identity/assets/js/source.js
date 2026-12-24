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
   Assistant); an unbound environment keeps the sample model and says so. */
export const BOUND_ENVIRONMENTS = ["enterprise", "scenario"];

const EVM_READ_CONTRACT = "p6-earned-value-read-model.v1";
const EVM_PERIOD_CONTRACT = "p6-earned-value-period-series.v1";
/* A measured member of the server's etc_method vocabulary. The read model refuses
   anything else with EARNED_VALUE_ETC_METHOD_UNSUPPORTED. */
const EVM_METHOD = "PF_CPI";
const MAX_REGISTER_ROWS = 12;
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
let scenario = { status: "idle", view: null, sections: pendingSections(SCENARIO_SECTION_KEYS), error: null, promise: null, action: null };

/* Whichever environment last answered owns the printed status line, because the line
   describes the screen the visitor is looking at. */
let publishedEnvironment = "enterprise";

function publish(reason, environment = publishedEnvironment) {
  /* The bridge owns the printed context line and reads the outcome from the same
     object it already publishes, so no second source of truth appears. */
  const ctx = bridgeContext();
  publishedEnvironment = environment;
  if (ctx) {
    const state = environment === "scenario" ? scenario : enterprise;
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
        basisKey: "ent.kpiBasisRegister",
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
  const actor = session.ok && session.payload.session ? session.payload.session : null;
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
    actor: actor ? { userId: actor.user_id || null, roles: actor.roles || [] } : null,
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

