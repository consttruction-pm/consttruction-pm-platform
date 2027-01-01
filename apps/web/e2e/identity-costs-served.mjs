/**
 * The served costs tab, witnessed on a served runtime (identity line, map item 27).
 *
 * Why this harness exists. The bound tab makes a claim no sibling tab on this line makes: it reaches a boundary
 * that answers with a POST. Six GETs bring the cost families, the baseline register and the workbench context, and
 * two POSTs — `/p6/earned-value` and `/p6/earned-value/periods` — bring the twelve header figures, the 48 WBS
 * rollups and the 23-row period series. Those two POSTs are read boundaries: `workbench_cost_read_routes` on the
 * first and `workbench_cost_period_read_routes` on the second, `project_lifecycle_routes.py:12496-12501` and
 * `:12531`. The tab's whole vocabulary depends on that being true on a running server rather than in a comment, so
 * this leg brackets the tab's own navigation with `GET /api/projects/<id>` on both sides and fails if the project
 * revision moved by one. A fixture can say "the POST is a read" forever; only a served runtime can contradict it.
 *
 * The second claim only this leg can make is the precision one. The earned-value read answers
 * `cost_performance_index` as a thirty-place decimal string and `budget_at_completion` as `244999999.80`. The
 * screen it replaces typed `0.98`, `128M`, `82%` and a variance subtracted on the client. So each figure is
 * harvested three ways in one page — the route's JSON, the shipped resolver's own view, and the painted wrapper
 * attribute and KPI cell — and compared as a string. A page that rounded, parsed through `Number`, or re-derived
 * CPI from EV and AC would show up as a mismatch between the route's characters and the printed ones.
 *
 * What it refuses to accept: a wrapper marker the payloads cannot reproduce; a painted rollup row the earned-value
 * envelope did not answer, or in another order; an expense row printed with a WBS element the read did not carry;
 * a cost account presented as if it held money, which the measured read never answers; an activity actual attributed
 * to a period other than the one the financial calendar names; a limitation clause this file typed instead of one
 * the series stated; a refusal code that is not the code the route answered; the sample tab's authored arrays,
 * literal percentages or header currency anywhere on the bound surface; a request the tab does not account for;
 * anything but the two declared POSTs anywhere in the session; and a retry or a reload that reads a different set.
 *
 * Why it is its own file. `identity-resources-pool.mjs`, `identity-activities-tab.mjs`, `identity-wbs-tree.mjs`,
 * `identity-gantt-served.mjs` and `identity-relationships-served.mjs` are the pattern: the surface belongs to a tab
 * rather than to a journey, and `preview-e2e.mjs` is carried by more than one identity branch at once. Like those
 * legs, this one is not wired into CI; it is run against a booted preview and its json is the record.
 *
 * Deliberate limits. No write is sent. The account, expense and period families answer POST, PATCH and DELETE
 * behind `PROJECT_WRITE`, an owned checkout lease and an integer `expected_revision`
 * (`project_lifecycle_routes.py:3599-3607`, `:9470-9568`), and this leg has no authorization to move a cost, so the
 * write claim here is the narrower one the tab actually makes: it offers one affordance, `cost-write-blocked`, and
 * that answers from the client. The English sentences are matched against the shipped dictionary's own templates,
 * fetched from `i18n.js` inside the page, because the leg boots in `en` and the Persian half of the same claims is
 * pinned in `identity-source.test.mjs`. `CUBI_PREVIEW_URL` still wins over a booted preview. The paint wait is the
 * 90 s the identity legs measured on this runtime.
 */

import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const ACCOUNT_CONTRACT = "p6-cost-account-api.v1";
const EXPENSE_CONTRACT = "p6-expense-api.v1";
const PERIOD_CONTRACT = "p6-financial-period-api.v1";
const ACTUAL_CONTRACT = "p6-activity-period-actual-api.v1";
const BASELINE_CONTRACT = "p6-baseline-api.v1";
const EVM_CONTRACT = "p6-earned-value-read-model.v1";
const SERIES_CONTRACT = "p6-earned-value-period-series.v1";

/** The eight requests the load issues, in the order `runCosts` sends them: six GETs that supply the inputs, then
 *  the two earned-value POSTs built from them. Restated here so a wider or narrower load is a disagreement this
 *  leg reports rather than absorbs, and so the method column is a claim about the screen rather than about this
 *  file's preference — the two POSTs are the reason this tab needs a booted runtime at all. */
const LOAD_READS = [
  ["accounts", "GET", "/p6/cost-accounts", ACCOUNT_CONTRACT],
  ["expenses", "GET", "/p6/expenses", EXPENSE_CONTRACT],
  ["periods", "GET", "/p6/financial-periods", PERIOD_CONTRACT],
  ["actuals", "GET", "/p6/activity-period-actuals", ACTUAL_CONTRACT],
  ["baselines", "GET", "/p6/baselines", null],
  ["context", "GET", "/workbench/context", null],
  ["evm", "POST", "/p6/earned-value", EVM_CONTRACT],
  ["series", "POST", "/p6/earned-value/periods", SERIES_CONTRACT],
];
/* The resolver names each read the way `costsReads` keys them, so a status can be tied to the address the leg
     re-asked rather than to a position in a list. */
const READ_ADDRESS = Object.fromEntries(LOAD_READS.map(([name, , p]) => [name, p]));
const GET_ADDRESSES = LOAD_READS.filter(([, method]) => method === "GET").map(([, , path]) => path);
const POST_ADDRESSES = LOAD_READS.filter(([, method]) => method === "POST").map(([, , path]) => path);

/** The member set one record arrived with on the measured runtime (`D:/Temp/u27/probe-cost.log` for the accounts
 *  and expenses, `probe-cost4.log` for the actual family). Sorted, so the comparison below is about which members
 *  a row carries rather than about the order `Object.keys` happened to enumerate them in. */
const MEASURED_ACCOUNT_MEMBERS = ["account_id", "description", "name", "parent_account_id"].sort().join("+");
const MEASURED_ACTUAL_MEMBERS = ["actual_cost", "actual_id", "actual_units", "activity_id", "currency",
  "note", "period_id", "unit"].sort().join("+");

/** The twelve figures the earned-value read answers, in the member names the route uses. The tab prints every one
 *  of them, so a member the read stops answering is a `—` on the page and a disagreement here. */
const SNAPSHOT_MEMBERS = ["planned_value", "earned_value", "actual_cost", "cost_variance", "schedule_variance",
  "cost_performance_index", "schedule_performance_index", "budget_at_completion", "estimate_to_complete",
  "estimate_at_completion", "variance_at_completion", "performance_factor"];

/** The four money members `costExpenseRecord` copies, listed so the census the wrapper prints is a count over
 *  named members rather than a scan for anything that looks like money. Same list decides whether a cost account
 *  row carries an amount at all, and on the measured reads it never does. */
const MONEY_FIELDS = ["planned_cost", "actual_cost", "remaining_cost", "at_completion_cost"];

/** The marker names the served wrapper declares, in the order `screens-core.js` writes them. The harvest projects
 *  the dataset through this list, so a marker added to the screen without being added here is invisible to the
 *  comparison — which is exactly the failure this leg must not have. */
const WRAPPER_KEYS = ["costAccounts", "costAccountsAmount", "costRollups", "costRollupRows", "costAdjustments",
  "costAdjustUnattributed", "costExpenses", "costExpensePlanned", "costExpenseActual", "costExpenseRemaining",
  "costExpenseEac", "costExpenseWbs", "costExpenseActivity", "costExpenseDated", "costExpenseDerived",
  "costActuals", "costActualsPriced", "costActualPeriods", "costActualActivities", "costPeriods",
  "costPeriodsOpen", "costSeries", "costPveva", "costLimitations", "costBac", "costEv", "costAc", "costEac",
  "costVac", "costCpi", "costSpi", "costCurrency", "costDataDate", "costBaseline", "costBaselineCount",
  "costRequests", "costEvmSent", "costEvmEcho", "costEvmCode", "costSeriesCode", "costEditsCode", "costContract",
  "costSeriesContract", "costAccountContract", "costExpenseContract", "costActualContract", "costPeriodContract",
  "costScopeRev"];

/** The ten cards the screen mounts, plus the provenance note. Scoped selectors in the harvest key off this list,
 *  and the `cardMarks` figure below is the negative control: two of these names (`data-cost-rollups`,
 *  `data-cost-accounts`, `data-cost-expenses`, `data-cost-actuals`, `data-cost-periods`, `data-cost-series`) also
 *  exist as census markers on the page wrapper, so an unscoped query would read the whole document as one card. */
const CARD_NAMES = ["inputs", "precision", "rollups", "accounts", "expenses", "actuals", "periods", "series",
  "refusals"];

/** Dictionary templates the leg fills and matches, taken from the shipped bundle rather than retyped here. */
const TEMPLATE_KEYS = ["eng.costTitle", "eng.tabCosts", "eng.costAccounts", "eng.costsTools", "eng.cpi",
  "eng.spi", "eng.eac", "eng.csBoundSub", "eng.csHelpRef", "eng.csInputsCard", "eng.csBaselineField",
  "eng.gtDataDateField", "eng.csCurrencyField", "eng.csPvMethodField", "eng.csModeField", "eng.csInputsNote",
  "eng.csPrecisionNote", "eng.csRollupCard", "eng.csRollupEmpty", "eng.csActivityCount", "eng.csAdjustNote",
  "eng.csAccountEmpty", "eng.csAccountField", "eng.csParentField", "eng.csDescriptionField", "eng.csAmountField",
  "eng.csNoAmountNote", "eng.csNoAmount", "eng.csNoParent", "eng.csExpenseCard", "eng.csExpenseEmpty",
  "eng.csExpenseField", "eng.csCategoryField", "eng.csPopulatedField", "eng.csJoinField",
  "eng.csCategoryCountField", "eng.csShownNote", "eng.csNoWbsNote", "eng.csNoWbs", "eng.csActualCard",
  "eng.csActualEmpty", "eng.csActualPricedField", "eng.csActualPeriodField", "eng.csActualUnitField",
  "eng.csActualOnePeriod", "eng.csPeriodCard", "eng.csPeriodEmpty", "eng.csPeriodNote", "eng.csSeriesCard",
  "eng.csSeriesEmpty", "eng.csTotalsField", "eng.csSeriesNote", "eng.csNoLimitations", "eng.csEditsCard",
  "eng.csEditsNote", "eng.csCurveNote", "eng.csHeaderCurrencyNote", "eng.csReadsNote", "eng.csSentNote",
  "eng.csEtcMethod", "eng.csCostVariance", "eng.csScheduleVariance", "eng.csPerformanceFactor",
  "eng.csWritesTitle", "eng.gtNoValue", "eng.gtReadOnly", "eng.gtNoContract", "eng.gtScopeRevField",
  "eng.tabProgress", "eng.tabBaselines", "eng.tabCalendars", "eng.tabReports",
  "eng.editDisabled", "eng.pasteBlocked", "state.retry", "common.export", "common.name"];

/** The figures the sample tab authored and the bound tab must not print anywhere: the five chip values it typed,
 *  the nine S-curve percentages it drew, and the two CPI/SPI constants the screen carried as literals. Held as
 *  strings so a rounded or reformatted descendant of one still matches. */
const AUTHORED_FIGURES = ["128M", "84.6M", "92.4M", "105.9M", "0.98", "0.96", "82%", "15%", "35%", "48%", "62%",
  "71%", "79%", "86%", "91%", "96%", "98%"];

/** Two addresses refuse before the tab is bound, and the tab names their codes rather than hiding them: the
 *  baseline-less earned-value POST answers `EVM_BASELINE_ID_REQUIRED`, and `GET /p6/earned-value` is not a route
 *  at all. Both are expected here and counted apart from an unclaimed failure, so a new 4xx is still a red row. */
const CLAIMED_REFUSALS = ["/p6/earned-value", "/p6/earned-value/periods"];

/* One refusal belongs to the platform rather than to this tab: the sign-in step lands on `/login`, whose redirect
   loads the legacy workbench document, and that document asks `/api/admin/dashboard`, which the preview answers 503.
   Named here so it is measured noise with a status and an address, not a failure swept under a filter, and so a new
   one is still a red row. */
const SHELL_REFUSALS = [["/api/admin/dashboard", 503]];

const PAINT_WAIT = 90000;

const startedAt = new Date().toISOString();
const checks = [];
const scenarios = [];
const requests = [];
/* The same ledger kept across every reset: `requests` is what the last step did, this is what the whole session
   did, which is the only honest basis for a claim like "nothing but the two declared POSTs was ever sent". */
const sessionRequests = [];
const sessionFailures = [];
/* The tab's own load census, frozen the moment the document paints, and the ledger index where the tab's traffic
   begins. The entry probe reads every project the register names on purpose, before the screen exists, so the
   project-scope claims in CS-CLEAN are measured from the navigation that opened the tab. */
let loadCensus = null;
let tabDistinct = [];
let tabLedgerFrom = 0;
const apiFailures = [];
const exceptions = [];
const consoleErrors = [];

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const outDir = artifactsDir;

function log(line) {
  console.log(`[costs-served] ${line}`);
}

/* A diagnosis reads the report, not the console, and the sentences this tab prints are long: a census line and the
   derived one differ at their tail most often, so the row keeps more characters than the gantt leg first allowed. */
function brief(value, max = 260) {
  const text = typeof value === "string" ? value : JSON.stringify(value);
  return String(text ?? "").replace(/\s+/g, " ").trim().slice(0, max);
}

function record(name, condition, observed) {
  checks.push({ name, status: condition ? "pass" : "fail", observed: brief(observed),
    detail: brief(observed, 900) });
  if (!condition) log(`FAIL ${name}: ${brief(observed)}`);
  return condition;
}

async function scenario(id, name, body) {
  const from = checks.length;
  let status = "pass";
  try {
    await body();
  } catch (error) {
    status = "error";
    record(`${id}-threw`, false, String((error && error.message) || error));
  }
  const rows = checks.slice(from);
  if (rows.some((row) => row.status === "fail")) status = "fail";
  scenarios.push({ id, name, status, checks: rows.length, failed: rows.filter((row) => row.status !== "pass").length });
  log(`${status.toUpperCase()} ${id} ${name} (${rows.length} checks)`);
  return status;
}

const num = (n) => new Intl.NumberFormat("en-GB").format(n);

/** Fill a dictionary template the way `t(lang, key, vars)` does. */
function fill(templates, key, vars) {
  let text = templates[key] ?? key;
  for (const [name, value] of Object.entries(vars || {})) {
    text = text.split(`{${name}}`).join(String(value));
  }
  return text;
}

const flat = (value) => String(value ?? "").replace(/\s+/g, " ").trim();
const txt = (value) => (value == null || value === "" ? null : String(value));
const pathOfUrl = (url) => { try { return new URL(url).pathname; } catch { return String(url); } };
const queryOfUrl = (url) => { const i = String(url).indexOf("?"); return i < 0 ? "" : String(url).slice(i); };
const isApi = (entry) => pathOfUrl(entry && entry.url).includes("/api/");
const inProject = (entry) => pathOfUrl(entry && entry.url).startsWith("/api/projects/");
/* One of the eight the screen issues, matched on the method the resolver uses as well as the address, so the two
   POST-as-read boundaries are counted as reads and a GET that happens to reach the same path is not. */
const isTabRead = (entry) => inProject(entry)
  && LOAD_READS.some(([, m, p]) => entry.method === m && pathOfUrl(entry.url).endsWith(p));
/* What the identity shell reads around a tab, measured in this leg's own window rather than assumed: the session
   probe, the project list the header paints from, the portfolio the chip census asks for, the people read that
   arrives as `/api/enterprise/users?limit=200`, the risks row the nav chip counts, and the workbench context -
   which is also one of this tab's eight. A navigation that opens the costs tab asks `/workbench/context` twice in
   one window, once for the shell and once for the screen, so the census scopes to the tab and names the shell
   instead of absorbing it: a read in neither list is still a failure. */
const SHELL_READS = ["/api/session", "/api/projects", "/api/session/portfolio", "/api/enterprise/users",
  "/risks", "/workbench/context"];
const isShellRead = (entry) => SHELL_READS.some((p) => { const q = pathOfUrl(entry.url);
  return q === p || q.endsWith(p); });
const tabRequests = (ledger, from) => (ledger || []).slice(from).filter(isApi).filter(isTabRead);
const shellNoise = (ledger) => (ledger || []).filter((entry) => isApi(entry) && !isTabRead(entry) && isShellRead(entry))
  .map((entry) => [entry.method, pathOfUrl(entry.url)]);

/** What the costs screen paints for a member the read did not answer: `na`, built on the dictionary's
 *  `eng.gtNoValue` at `screens-core.js:2407`, which reads "not carried". A leg that matches its own guess of the
 *  placeholder would be testing the guess, so every empty-cell claim below takes the harvested string and keeps
 *  "no value" and the em dash as the older wordings the same family still prints. */
const isEmptyCell = (cell, templates) => [String((templates || {})["eng.gtNoValue"] ?? ""), "—", ""]
  .includes(String(cell)) || /no value/i.test(String(cell));

/** The number the page prints for a census figure: `fmtNum` runs it through the same locale this leg formats with. */
const fmt = (n) => num(Number(n) || 0);

/**
 * One read of everything the bound tab claims, taken in the page so the three witnesses cannot be from different
 * loads: the eight routes' JSON, the resolver's own state, and the painted wrapper, cards and rows.
 */
async function readCosts(page, projectId) {
  return page.evaluate(`(async () => {
    const pid = ${JSON.stringify(projectId)};
    const base = "/api/projects/" + encodeURIComponent(pid);
    const grab = async (path, init) => {
      const response = await fetch(base + path, Object.assign({ credentials: "same-origin",
        headers: { Accept: "application/json", "content-type": "application/json" }, cache: "no-store" }, init || {}));
      let body = null;
      try { body = await response.json(); } catch { body = null; }
      return { status: response.status, body, raw: JSON.stringify(body) };
    };
    /* The two POST bodies are the shipped resolver's own, read out of the ready view rather than rebuilt here: if
       the screen sent something else, the route answered something else, and this leg must compare the printed
       figures against the answer to what was actually asked. */
    const mod = await import("/identity/assets/js/source.js");
    const state = mod.costsState();
    const view = mod.costsView() || {};
    const sent = view.evmSent || {};
    const truth = {};
    for (const path of ${JSON.stringify(GET_ADDRESSES)}) {
      truth[path] = await grab(path);
    }
    truth["/p6/earned-value"] = await grab("/p6/earned-value", { method: "POST", body: JSON.stringify(sent) });
    truth["/p6/earned-value/periods"] = await grab("/p6/earned-value/periods", { method: "POST",
      body: JSON.stringify(Object.assign({}, sent, { contract_version: "p6-earned-value-period-series.v1" })) });

    const i18n = await import("/identity/assets/js/i18n.js");
    const text = (sel) => { const el = document.querySelector(sel); return el ? el.textContent.replace(/\\s+/g, " ").trim() : ""; };
    /* A card body is not one string: the shipped facts() helper paints a label element and a value element side by
       side, and the gap the reader sees is CSS. Each fact is harvested as a label/value pair with one space at every
       element edge; single-element sentences keep the raw harvest. */
    const spaced = (node) => {
      let line = "";
      for (const child of (node && node.childNodes) || []) {
        if (child.nodeType === 3) line += child.nodeValue;
        else if (child.nodeType === 1) line += " " + spaced(child) + " ";
      }
      return line.replace(/\\s+/g, " ").trim();
    };
    const flat = (value) => String(value ?? "").replace(/\\s+/g, " ").trim();
    const txt = (value) => (value == null || value === "" ? null : String(value));
    const factsOf = (sel) => Array.from(document.querySelectorAll(sel + " .res-fact")).map((fact) => ({
      label: flat(fact.querySelector(".caps-label")?.textContent),
      value: fact.children.length > 1 ? spaced(fact.children[1]) : "",
    }));
    const notesOf = (sel) => Array.from(document.querySelectorAll(sel + " .context-note span")).map((el) => spaced(el));
    const monosOf = (sel) => Array.from(document.querySelectorAll(sel + " p.mono")).map((el) => spaced(el));
    const attrs = (sel, keep) => {
      const el = document.querySelector(sel);
      if (!el) return null;
      const out = {};
      for (const key of keep) out[key] = el.dataset[key] === undefined ? null : el.dataset[key];
      return out;
    };
    const card = (name) => (name === "provenance"
      ? "div.context-note[data-cost-provenance]" : "div.card[data-cost-" + name + "]");
    const harvestRows = (sel, fields) => Array.from(document.querySelectorAll(sel)).map((row) => {
      const out = { cells: Array.from(row.children).map((td) => td.textContent.replace(/\\s+/g, " ").trim()),
        numCells: Array.from(row.querySelectorAll("td.num")).map((td) => td.textContent.replace(/\\s+/g, " ").trim()),
        badges: Array.from(row.querySelectorAll(".badge")).map((b) => b.textContent.replace(/\\s+/g, " ").trim()) };
      for (const field of fields) out[field] = row.dataset[field] ?? null;
      return out;
    });
    const chips = Array.from(document.querySelectorAll("[data-cost-figure]")).map((el) => ({
      field: el.dataset.costFigure ?? null,
      label: (el.querySelector(".kpi__label") || {}).textContent?.trim() ?? null,
      value: (el.querySelector(".kpi__value") || {}).textContent?.trim() ?? null,
    }));
    const navChip = document.querySelector('.eng-nav a[href="#/engineering/costs"] .count');
    return {
      resolver: {
        status: state.status,
        synthetic: view.synthetic === undefined ? "absent" : view.synthetic,
        pending: view.pending === undefined ? "absent" : view.pending,
        projectId: view.projectId ?? "absent",
        accountContract: txt(view.accountContract), expenseContract: txt(view.expenseContract),
        periodContract: txt(view.periodContract), actualContract: txt(view.actualContract),
        baselineContract: txt(view.baselineContract), evmContract: txt(view.evmContract),
        seriesContract: txt(view.seriesContract),
        scopeRevision: view.scopeRevision === undefined ? "absent" : txt(view.scopeRevision),
        kind: txt(view.kind), pvMethod: txt(view.pvMethod), calculationMode: txt(view.calculationMode),
        baselineId: txt(view.baselineId), baselineCount: view.baselineCount, baselineType: txt(view.baselineType),
        dataDate: txt(view.dataDate), currency: txt(view.currency), currencies: view.currencies || [],
        evmSent: view.evmSent || null, evmBaselineId: txt(view.evmBaselineId), evmDataDate: txt(view.evmDataDate),
        evmCurrency: txt(view.evmCurrency), seriesBaselineId: txt(view.seriesBaselineId),
        snapshot: view.snapshot || null, census: view.census || null, categories: view.categories || null,
        actualPeriodIds: view.actualPeriodIds || [], actualUnits: view.actualUnits || [],
        actualCurrencies: view.actualCurrencies || [],
        seriesTotals: view.seriesTotals || null, seriesCurrent: view.seriesCurrent || null,
        periodEarnedValueAvailable: view.periodEarnedValueAvailable === undefined ? "absent" : view.periodEarnedValueAvailable,
        unassignedPeriodActuals: view.unassignedPeriodActuals === undefined ? "absent" : view.unassignedPeriodActuals,
        limitations: view.limitations || [], reads: view.reads || null,
        evmCode: txt(view.evmCode), seriesCode: txt(view.seriesCode),
        rowCount: (view.rollups || []).length,
        rollups: (view.rollups || []).map((r) => ({ wbsId: r.wbsId, activityCount: r.activityCount,
          plannedValue: r.plannedValue, earnedValue: r.earnedValue, actualCost: r.actualCost,
          budgetAtCompletion: r.budgetAtCompletion, currency: r.currency })),
        accounts: (view.accounts || []).map((a) => ({ accountId: a.accountId, name: a.name,
          parentAccountId: a.parentAccountId, description: a.description, hasAmount: a.hasAmount })),
        expenses: (view.expenses || []).map((e) => ({ expenseId: e.expenseId, category: e.category,
          activityId: e.activityId, wbsId: e.wbsId, plannedCost: e.plannedCost, actualCost: e.actualCost,
          remainingCost: e.remainingCost, atCompletionCost: e.atCompletionCost, currency: e.currency })),
        actuals: (view.actuals || []).map((a) => ({ actualId: a.actualId, activityId: a.activityId,
          periodId: a.periodId, actualUnits: a.actualUnits, actualCost: a.actualCost, unit: a.unit,
          currency: a.currency })),
        financialPeriods: (view.financialPeriods || []).map((p) => ({ periodId: p.periodId, startDate: p.startDate,
          endDate: p.endDate, status: p.status })),
        series: (view.series || []).map((s) => ({ periodId: s.periodId, status: s.status,
          plannedValue: s.plannedValue, periodPlannedValue: s.periodPlannedValue, periodActualCost: s.periodActualCost,
          cumulativeActualCost: s.cumulativeActualCost, actualActivityCount: s.actualActivityCount })),
        adjustments: (view.adjustments || []).map((a) => ({ wbsId: a.wbsId, actualCost: a.actualCost,
          remainingCost: a.remainingCost })),
      },
      sections: mod.costsSections() || null,
      templates: Object.fromEntries(${JSON.stringify(TEMPLATE_KEYS)}.map((k) => [k, i18n.STR.en[k] ?? null])),
      dom: {
        wrapper: attrs("[data-cost-served]", ${JSON.stringify(WRAPPER_KEYS)}),
        cards: Object.fromEntries([${JSON.stringify(CARD_NAMES)}, "provenance"].flat().map((name) =>
          [name, Boolean(document.querySelector(card(name)))])),
        cardMarks: [${JSON.stringify(CARD_NAMES)}, "provenance"].flat().map((name) => [name, document.querySelectorAll(card(name)).length]),
        rowCount: {
          rollups: document.querySelectorAll("[data-cost-rollup-row]").length,
          accounts: document.querySelectorAll("[data-cost-account-row]").length,
          expenses: document.querySelectorAll("[data-cost-expense-row]").length,
          actuals: document.querySelectorAll("[data-cost-actual-row]").length,
          periods: document.querySelectorAll("[data-cost-period-row]").length,
          series: document.querySelectorAll("[data-cost-series-row]").length,
        },
        rollupRows: harvestRows("[data-cost-rollup-row]", []),
        accountRows: harvestRows("[data-cost-account-row]", []),
        expenseRows: harvestRows("[data-cost-expense-row]", []),
        actualRows: harvestRows("[data-cost-actual-row]", []),
        periodRows: harvestRows("[data-cost-period-row]", []),
        seriesRows: harvestRows("[data-cost-series-row]", []),
        chips,
        badges: Array.from(document.querySelectorAll("[data-cost-served] .row .badge.mono"))
          .map((el) => spaced(el)),
        headText: text("[data-cost-served] .page-head"),
        toolRow: (() => { const el = document.querySelector("[data-cost-served] .page-head + .row"); return el ? spaced(el) : ""; })(),
        inputFacts: factsOf(card("inputs")),
        inputNotes: notesOf(card("inputs")),
        precisionNotes: notesOf(card("precision")),
        rollupNotes: notesOf(card("rollups")),
        accountNotes: notesOf(card("accounts")),
        expenseFacts: factsOf(card("expenses")),
        expenseNotes: notesOf(card("expenses")),
        actualFacts: factsOf(card("actuals")),
        actualNotes: notesOf(card("actuals")),
        periodNotes: notesOf(card("periods")),
        seriesFacts: factsOf(card("series")),
        seriesNotes: notesOf(card("series")),
        seriesLimits: Array.from(document.querySelectorAll(card("series") + " ul li")).map((li) => spaced(li)),
        refusalMonos: monosOf(card("refusals")),
        provenanceText: (() => { const el = document.querySelector(card("provenance"));
          return el ? Array.from(el.querySelectorAll("span")).map((s) => spaced(s)).filter(Boolean) : []; })(),
        cardHeads: ${JSON.stringify(CARD_NAMES)}.map((name) => {
          const el = document.querySelector(card(name) + " .card__head");
          return el ? spaced(el) : "";
        }),
        cardTitles: ${JSON.stringify(CARD_NAMES)}.map((name) => {
          const el = document.querySelector(card(name) + " .card__head .card__title");
          return el ? spaced(el) : "";
        }),
        actions: Array.from(document.querySelectorAll("[data-cost-served] [data-action]")).map((el) => el.dataset.action),
        fields: Array.from(document.querySelectorAll("[data-cost-served] [data-field]")).map((el) => el.dataset.field),
        hasRetry: Boolean(document.querySelector('[data-action="source-retry"]')),
        skeleton: Boolean(document.querySelector("[data-cost-served] .skeleton")),
        stateBoxes: Array.from(document.querySelectorAll("[data-cost-served] .state-box")).map((el) => spaced(el)),
        /* Nothing on the bound surface may reach a write: no input, textarea, select, dialog opener or pager. The
           sample tab offered a cost-account editor and a currency switcher; the bound tab offers a button that
           answers from the client. */
        writeControls: document.querySelectorAll('[data-cost-served] input, [data-cost-served] textarea,'
          + ' [data-cost-served] select, [data-cost-served] [data-action*="edit"], [data-cost-served] [data-action*="save"],'
          + ' [data-cost-served] [data-action*="add"], [data-cost-served] .pager').length,
        /* The sample tab drew an S-curve and a bar set out of typed percentages; the bound tab draws nothing, and
           the svg path selector is the one test that tells a painted curve apart from a card icon. */
        curveNodes: document.querySelectorAll("[data-cost-served] svg path").length,
        charts: document.querySelectorAll("[data-cost-served] .chart, [data-cost-served] canvas").length,
        navChips: Array.from(document.querySelectorAll(".eng-nav a")).map((a) => ({
          href: a.getAttribute("href"), current: a.getAttribute("aria-current") === "page",
          count: (a.querySelector(".count") || {}).textContent?.trim() ?? null,
        })),
        costChipCount: navChip ? navChip.textContent.trim() : null,
        pageText: (() => { const el = document.querySelector(".page"); return el ? spaced(el) : ""; })(),
      },
      truth,
    };
  })()`, { awaitPromise: true });
}

/** A lightweight re-harvest for the steps that only need to know the screen did not move. */
async function snap(page) {
  return page.evaluate(`(() => {
    const wrap = document.querySelector("[data-cost-served]");
    const pick = (el) => { const o = {}; for (const k of ${JSON.stringify(WRAPPER_KEYS)}) {
      o[k] = el.dataset[k] === undefined ? null : el.dataset[k]; } return o; };
    return {
      hash: location.hash,
      attrs: wrap ? pick(wrap) : null,
      rollups: document.querySelectorAll("[data-cost-rollup-row]").length,
      accounts: document.querySelectorAll("[data-cost-account-row]").length,
      expenses: document.querySelectorAll("[data-cost-expense-row]").length,
      actuals: document.querySelectorAll("[data-cost-actual-row]").length,
      periods: document.querySelectorAll("[data-cost-period-row]").length,
      series: document.querySelectorAll("[data-cost-series-row]").length,
      chips: Array.from(document.querySelectorAll("[data-cost-figure]")).map((el) =>
        (el.querySelector(".kpi__value") || {}).textContent?.trim() ?? null),
      skeleton: Boolean(document.querySelector("[data-cost-served] .skeleton")),
      stateBoxes: document.querySelectorAll("[data-cost-served] .state-box").length,
      current: (() => { const a = document.querySelector('.eng-nav a[aria-current="page"]'); return a ? a.getAttribute("href") : null; })(),
    };
  })()`);
}

/**
 * Fold the eight answers into the figures the tab claims, computed here rather than trusted from the resolver. The
 * rules are the shipped ones (`costAccountRecord`, `costExpenseRecord`, `costActualRecord`, `buildCostsView`)
 * restated over the raw payload, so a disagreement is a fact about the screen rather than a tautology about the
 * module. `inner` unwraps the per-row envelope the p6 reads use (`{contract_version, kind, <member>}`).
 */
function recompute(truth) {
  const body = (path) => ((truth || {})[path] || {}).body || {};
  const inner = (row) => {
    for (const key of Object.keys(row || {})) {
      if (key !== "contract_version" && key !== "kind" && key !== "scope" && row[key] && typeof row[key] === "object") {
        return { data: row[key], contract: row.contract_version || null, kind: row.kind || null };
      }
    }
    return { data: row || {}, contract: (row || {}).contract_version || null, kind: (row || {}).kind || null };
  };
  const list = (path, member) => (Array.isArray(body(path)[member]) ? body(path)[member] : []).map(inner);
  const accounts = list("/p6/cost-accounts", "cost_accounts");
  const expenses = list("/p6/expenses", "expenses");
  const periods = list("/p6/financial-periods", "financial_periods");
  const actuals = list("/p6/activity-period-actuals", "activity_period_actuals");
  const baselines = list("/p6/baselines", "baselines");
  const evm = body("/p6/earned-value");
  const series = body("/p6/earned-value/periods");
  const nn = (v) => (v == null || String(v).trim() === "" ? null : String(v));
  const money = (row, field) => nn(row[field]);

  const rollups = (Array.isArray(evm.wbs_rollups) ? evm.wbs_rollups : []).map((r) => ({
    wbsId: nn(r.wbs_id) || "", activityCount: nn(r.activity_count), plannedValue: money(r, "planned_value"),
    earnedValue: money(r, "earned_value"), actualCost: money(r, "actual_cost"),
    budgetAtCompletion: money(r, "budget_at_completion"), currency: nn(r.currency),
  }));
  const adjustments = (Array.isArray(evm.cost_adjustments) ? evm.cost_adjustments : []).map((r) => ({
    wbsId: nn(r.wbs_id), actualCost: money(r, "actual_cost"), remainingCost: money(r, "remaining_cost"),
  }));
  const snapshot = {};
  const ev = (evm.earned_value && typeof evm.earned_value === "object") ? evm.earned_value : evm;
  const MEMBER_FIELD = {
    plannedValue: "planned_value", earnedValue: "earned_value", actualCost: "actual_cost",
    costVariance: "cost_variance", scheduleVariance: "schedule_variance", cpi: "cost_performance_index",
    spi: "schedule_performance_index", budgetAtCompletion: "budget_at_completion",
    estimateToComplete: "estimate_to_complete", estimateAtCompletion: "estimate_at_completion",
    varianceAtCompletion: "variance_at_completion", performanceFactor: "performance_factor",
  };
  for (const [field, member] of Object.entries(MEMBER_FIELD)) snapshot[field] = money(ev, member);
  snapshot.etcMethod = nn(ev.etc_method);

  const seriesRows = (Array.isArray(series.periods) ? series.periods : []).map((p) => ({
    periodId: nn(p.period_id) || "", status: nn(p.status), plannedValue: money(p, "planned_value"),
    periodPlannedValue: money(p, "period_planned_value"), periodActualCost: money(p, "period_actual_cost"),
    cumulativeActualCost: money(p, "cumulative_actual_cost"), actualActivityCount: nn(p.actual_activity_count),
  }));

  const currencySet = [...new Set(expenses.map((e) => nn(e.data.currency)).filter(Boolean))];
  const actualPeriodIds = [...new Set(actuals.map((a) => nn(a.data.period_id)).filter(Boolean))];
  const census = {
    accounts: accounts.length,
    accountsWithAmount: accounts.filter((a) => MONEY_FIELDS.some((f) => nn(a.data[f]) != null)).length,
    accountRoots: accounts.filter((a) => nn(a.data.parent_account_id) == null).length,
    expenses: expenses.length,
    expensePlanned: expenses.filter((e) => money(e.data, "planned_cost") != null).length,
    expenseActual: expenses.filter((e) => money(e.data, "actual_cost") != null).length,
    expenseRemaining: expenses.filter((e) => money(e.data, "remaining_cost") != null).length,
    expenseAtCompletion: expenses.filter((e) => money(e.data, "at_completion_cost") != null).length,
    expenseWbs: expenses.filter((e) => nn(e.data.wbs_id) != null).length,
    expenseActivity: expenses.filter((e) => nn(e.data.activity_id) != null).length,
    expenseDated: expenses.filter((e) => nn(e.data.expense_date) != null).length,
    expenseDerived: expenses.filter((e) => nn(e.data.category) === "Derived remaining cost").length,
    actuals: actuals.length,
    actualsPriced: actuals.filter((a) => money(a.data, "actual_cost") != null).length,
    actualsPeriods: actualPeriodIds.length,
    actualsActivities: new Set(actuals.map((a) => nn(a.data.activity_id)).filter(Boolean)).size,
    actualsUnits: new Set(actuals.map((a) => nn(a.data.unit)).filter(Boolean)).size,
    rollups: rollups.length,
    rollupsWithoutMoney: rollups.filter((r) => r.actualCost == null && r.earnedValue == null).length,
    adjustments: adjustments.length,
    adjustmentsUnattributed: adjustments.filter((r) => r.wbsId == null).length,
    periods: periods.length,
    periodsClosed: periods.filter((p) => nn(p.data.status) === "CLOSED").length,
    periodsOpen: periods.filter((p) => nn(p.data.status) === "OPEN").length,
    series: seriesRows.length,
    seriesActual: seriesRows.filter((r) => r.periodActualCost != null).length,
  };
  const categories = {};
  for (const e of expenses) {
    const key = nn(e.data.category) || "—";
    categories[key] = (categories[key] || 0) + 1;
  }
  return {
    accounts, expenses, periods, actuals, baselines, rollups, adjustments, seriesRows, snapshot, census,
    categories, actualPeriodIds,
    currencies: currencySet,
    baseline: baselines.length ? (baselines[0].data.baseline_id ? baselines[0].data : null) : null,
    dataDate: nn(body("/workbench/context").data_date),
    evmContract: nn(evm.contract_version), seriesContract: nn(series.contract_version),
    scopeRevision: nn(evm.scope && evm.scope.project_revision),
    pvMethod: nn(evm.pv_method), calculationMode: nn(evm.calculation_mode), kind: nn(evm.kind),
    evmBaselineId: nn(evm.baseline_id), evmDataDate: nn(evm.data_date), evmCurrency: nn(evm.currency),
    periodEarnedValueAvailable: typeof series.period_earned_value_available === "boolean"
      ? series.period_earned_value_available : null,
    unassignedPeriodActuals: Array.isArray(series.unassigned_period_actuals)
      ? series.unassigned_period_actuals.length : null,
    limitations: (Array.isArray(series.limitations) ? series.limitations : []).map((x) => String(x)),
    totals: (series.totals && typeof series.totals === "object") ? series.totals : null,
    seriesCurrentSnapshot: (series.current_earned_value && typeof series.current_earned_value === "object")
      ? String(series.current_earned_value.budget_at_completion ?? "") : null,
    accountMembers: [...new Set(accounts.map((a) => Object.keys(a.data).sort().join("+")))],
    actualMembers: [...new Set(actuals.map((a) => Object.keys(a.data).sort().join("+")))],
    expenseMembers: [...new Set(expenses.map((e) => Object.keys(e.data).sort().join("+")))],
  };
}

/** A refusal the route issued, as the tab prints it: the code only, taken from the answer rather than this file. */
function foldRefusal(entry) {
  const body = (entry && entry.body) || {};
  const code = body.code || (body.error && body.error.code) || null;
  if (!code) return null;
  return { code: String(code), retryable: body.retryable === undefined ? null : String(body.retryable),
    message_key: txt(body.message_key) };
}

async function main() {
  let head = "";
  try {
    head = gitHead();
  } catch {
    head = null;
  }
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  let chrome = null;
  const observed = {};
  let target = "";

  try {
    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1100, deviceScaleFactor: 1, mobile: false });
    page.cdp.on("Network.requestWillBeSent", (params) => {
      const url = params.request?.url ?? "";
      if (!url.includes("/api/")) return;
      /* A URL with no query has indexOf("?") at -1, and slice(-1) is the last character, not an empty query. */
      const entry = { method: params.request.method, url, query: queryOfUrl(url) };
      requests.push(entry);
      sessionRequests.push(entry);
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const url = params.response?.url ?? "";
      if (url.includes("/api/") && params.response.status >= 400) {
        const row = { status: params.response.status, url };
        apiFailures.push(row);
        sessionFailures.push(row);
      }
    });
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown");
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
    });

    await scenario("CS-SIGNIN", "a planner session is signed in on the served runtime", async () => {
      const signedIn = await page.evaluate(
        `fetch("/api/session", { credentials: "same-origin", headers: { Accept: "application/json" } })
          .then((response) => response.ok).catch(() => false)`,
        { awaitPromise: true },
      );
      if (!signedIn) {
        await page.navigate(`${baseUrl}/login`, 'form[action="/preview/login"]', "identity sign-in");
        await page.click('button[name="role"][value="planner"]');
        await page.waitFor(`location.pathname === "/workbench/"`, "planner lands on the Personal Workbench", 30000);
      }
      const settled = await page.evaluate(
        `fetch("/api/session", { credentials: "same-origin", headers: { Accept: "application/json" } })
          .then((response) => response.ok)`,
        { awaitPromise: true },
      );
      record("CS-SIGNIN-session-route-answers", settled === true, { before: signedIn, after: settled });
      record("CS-SIGNIN-the-probe-sent-nothing-but-get",
        sessionRequests.every((entry) => entry.method === "GET"),
        sessionRequests.filter((entry) => entry.method !== "GET").slice(0, 4));
    });

    await scenario("CS-ENTRY", "the register names a project whose earned-value read actually answers rollups", async () => {
      const register = await page.evaluate(
        `fetch("/api/projects", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
          .then((response) => response.json())
          .then((payload) => (payload.projects || []).map((row) => String(row.project_id)).sort())`,
        { awaitPromise: true },
      );
      observed.register = register;
      const probed = {};
      for (const id of register || []) {
        probed[id] = await page.evaluate(`(async () => {
          const base = "/api/projects/" + encodeURIComponent(${JSON.stringify(id)});
          const grab = async (path, init) => {
            const response = await fetch(base + path, Object.assign({ credentials: "same-origin",
              headers: { Accept: "application/json", "content-type": "application/json" }, cache: "no-store" }, init || {}));
            return { status: response.status, body: await response.json().catch(() => null) };
          };
          const rev = async () => {
            const r = await grab("");
            return (r.body && r.body.project && r.body.project.revision !== undefined)
              ? String(r.body.project.revision) : "?";
          };
          const inner = (row) => {
            for (const key of Object.keys(row || {})) {
              if (key !== "contract_version" && key !== "kind" && key !== "scope"
                && row[key] && typeof row[key] === "object") return row[key];
            }
            return row || {};
          };
          const revisionBefore = await rev();
          const [accounts, expenses, periods, actuals, baselines, context] = await Promise.all([
            grab("/p6/cost-accounts"), grab("/p6/expenses"), grab("/p6/financial-periods"),
            grab("/p6/activity-period-actuals"), grab("/p6/baselines"), grab("/workbench/context"),
          ]);
          const accountRows = ((accounts.body || {}).cost_accounts || []).map(inner);
          const expenseRows = ((expenses.body || {}).expenses || []).map(inner);
          const periodRows = ((periods.body || {}).financial_periods || []).map(inner);
          const actualRows = ((actuals.body || {}).activity_period_actuals || []).map(inner);
          const baselineRows = ((baselines.body || {}).baselines || []).map(inner);
          const baselineId = baselineRows.length ? baselineRows[0].baseline_id : null;
          const dataDate = (context.body || {}).data_date || null;
          const currencies = [...new Set(expenseRows.map((e) => e.currency).filter(Boolean))];
          const request = { contract_version: "p6-earned-value-read-model.v1",
            ...(baselineId ? { baseline_id: baselineId } : {}), etc_method: "PF_CPI",
            ...(dataDate ? { data_date: dataDate } : {}),
            ...(currencies.length === 1 ? { currency: currencies[0] } : {}) };
          const evm = await grab("/p6/earned-value", { method: "POST", body: JSON.stringify(request) });
          const series = await grab("/p6/earned-value/periods", { method: "POST",
            body: JSON.stringify(Object.assign({}, request, { contract_version: "p6-earned-value-period-series.v1" })) });
          const revisionAfter = await rev();
          const eb = evm.body || {};
          const sb = series.body || {};
          /* One bare GET on the earned-value address, to record what the boundary says about itself. Measured, it is
             not a route at all: the tab's "the snapshot is a POST read" sentence rests on this answer. */
          const bareGet = await grab("/p6/earned-value");
          const barePost = await grab("/p6/earned-value", { method: "POST",
            body: JSON.stringify({ contract_version: "p6-earned-value-read-model.v1", etc_method: "PF_CPI" }) });
          return {
            accounts: accountRows.length, accountStatus: accounts.status,
            accountContract: (accounts.body || {}).contract_version ?? null,
            accountMembers: Object.keys(accountRows[0] || {}).sort().join("+"),
            accountMoney: accountRows.filter((a) => ["planned_cost", "actual_cost", "remaining_cost",
              "at_completion_cost"].some((f) => a[f] !== undefined)).length,
            accountRoots: accountRows.filter((a) => a.parent_account_id == null).length,
            expenses: expenseRows.length, expenseStatus: expenses.status,
            expenseContract: (expenses.body || {}).contract_version ?? null,
            expenseMembers: Object.keys(expenseRows[0] || {}).sort().join("+"),
            expenseWbs: expenseRows.filter((e) => e.wbs_id != null && String(e.wbs_id) !== "").length,
            expenseDerived: expenseRows.filter((e) => e.category === "Derived remaining cost").length,
            expenseCurrencies: currencies,
            periods: periodRows.length, periodStatus: periods.status,
            periodContract: (periods.body || {}).contract_version ?? null,
            periodsOpen: periodRows.filter((p) => p.status === "OPEN").length,
            actuals: actualRows.length, actualStatus: actuals.status,
            actualContract: (actuals.body || {}).contract_version ?? null,
            actualMembers: Object.keys(actualRows[0] || {}).sort().join("+"),
            actualPriced: actualRows.filter((a) => a.actual_cost !== null && a.actual_cost !== undefined).length,
            actualPeriods: [...new Set(actualRows.map((a) => a.period_id).filter(Boolean))],
            actualActivities: new Set(actualRows.map((a) => a.activity_id).filter(Boolean)).size,
            baselines: baselineRows.length, baselineStatus: baselines.status, baselineId,
            baselineType: baselineRows.length ? baselineRows[0].baseline_type ?? null : null,
            contextStatus: context.status, dataDate,
            evmStatus: evm.status, evmContract: eb.contract_version ?? null, evmCode: eb.code ?? null,
            rollups: (Array.isArray(eb.wbs_rollups) ? eb.wbs_rollups : []).length,
            adjustments: (Array.isArray(eb.cost_adjustments) ? eb.cost_adjustments : []).length,
            snapshot: eb.earned_value ? Object.keys(eb.earned_value).length : 0,
            cpi: eb.earned_value ? String(eb.earned_value.cost_performance_index ?? "") : null,
            bac: eb.earned_value ? String(eb.earned_value.budget_at_completion ?? "") : null,
            pvMethod: eb.pv_method ?? null, calculationMode: eb.calculation_mode ?? null,
            scopeRev: eb.scope ? String(eb.scope.project_revision ?? "") : null,
            seriesStatus: series.status, seriesContract: sb.contract_version ?? null, seriesCode: sb.code ?? null,
            seriesRows: (Array.isArray(sb.periods) ? sb.periods : []).length,
            limitations: (Array.isArray(sb.limitations) ? sb.limitations.length : null),
            pveva: typeof sb.period_earned_value_available === "boolean" ? sb.period_earned_value_available : null,
            bareGetStatus: bareGet.status, bareGetCode: (bareGet.body || {}).code ?? null,
            barePostStatus: barePost.status, barePostCode: (barePost.body || {}).code ?? null,
            revisionBefore, revisionAfter,
          };
        })()`, { awaitPromise: true });
      }
      observed.entry_probe = probed;
      /* The tab is worth witnessing where the earned-value read answers the most WBS rollups: the row-by-row and
         census checks below need real material rather than an empty table that is trivially correct. */
      const ranked = Object.entries(probed)
        .filter(([, read]) => read.evmStatus === 200 && read.rollups > 0)
        .sort((a, b) => (b[1].rollups - a[1].rollups) || String(a[0]).localeCompare(String(b[0])));
      target = ranked.length ? ranked[0][0] : "";
      observed.target_rule = { ranked: ranked.map(([id, r]) => [id, r.rollups, r.expenses, r.actuals]), chosen: target };
      record("CS-ENTRY-register-non-empty", Array.isArray(register) && register.length > 0, register);
      record("CS-ENTRY-an-earned-value-read-answers-rollups", Boolean(target),
        Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, [v.evmStatus, v.rollups]])));
      record("CS-ENTRY-the-answering-read-is-on-the-measured-contract",
        Boolean(target) && probed[target].evmContract === EVM_CONTRACT, probed[target]);
      record("CS-ENTRY-the-period-series-is-on-its-own-contract",
        Boolean(target) && probed[target].seriesContract === SERIES_CONTRACT, probed[target]);
      record("CS-ENTRY-every-cost-family-answers-on-its-measured-contract",
        Object.values(probed).every((read) => (read.accounts === 0 || read.accountContract === ACCOUNT_CONTRACT)
          && (read.expenses === 0 || read.expenseContract === EXPENSE_CONTRACT)
          && (read.periods === 0 || read.periodContract === PERIOD_CONTRACT)
          && (read.actuals === 0 || read.actualContract === ACTUAL_CONTRACT)),
        Object.fromEntries(Object.entries(probed).map(([k, v]) => [k,
          [v.accountContract, v.expenseContract, v.periodContract, v.actualContract]])));
      /* The claim that decides whether the tab is honest about its own two POSTs. If any register project moved a
         revision between the bracketing reads, the sentence "eight reads and no write" is false, and this leg —
         not the map — is the place that has to say so. */
      record("CS-ENTRY-the-two-posted-reads-left-the-project-revision-alone",
        Object.values(probed).every((read) => read.revisionBefore === read.revisionAfter),
        Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, [v.revisionBefore, v.revisionAfter]])));
      record("CS-ENTRY-the-cost-account-family-carries-no-money-member",
        Object.values(probed).every((read) => read.accountMoney === 0),
        Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, [v.accounts, v.accountMoney]])));
      record("CS-ENTRY-the-earned-value-address-answers-nothing-to-a-get",
        Object.values(probed).every((read) => read.bareGetStatus !== 200),
        Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, [v.bareGetStatus, v.bareGetCode]])));
      record("CS-ENTRY-a-posted-snapshot-without-a-baseline-refuses-with-its-own-code",
        Object.values(probed).every((read) => read.baselineId === null || read.barePostStatus !== 200),
        Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, [v.barePostStatus, v.barePostCode, v.baselineId]])));
      record("CS-ENTRY-every-project-answers-one-currency-or-none",
        Object.values(probed).every((read) => read.expenseCurrencies.length <= 1),
        Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, v.expenseCurrencies])));
    });

    await scenario("CS-ROUTES", "the eight addresses answer as the tab says they do, and the revision does not move", async () => {
      requests.length = 0;
      apiFailures.length = 0;
      const probe = await page.evaluate(`(async () => {
        const base = "/api/projects/" + encodeURIComponent(${JSON.stringify(target)});
        const grab = async (path, init) => {
          const response = await fetch(base + path, Object.assign({ credentials: "same-origin",
            headers: { Accept: "application/json", "content-type": "application/json" }, cache: "no-store" }, init || {}));
          const text = await response.text();
          let body = null;
          try { body = JSON.parse(text); } catch { body = null; }
          return { status: response.status, body, raw: text.slice(0, 400) };
        };
        const rev = async () => {
          const r = await grab("");
          return (r.body && r.body.project && r.body.project.revision !== undefined)
            ? String(r.body.project.revision) : "?";
        };
        const inner = (row) => {
          for (const key of Object.keys(row || {})) {
            if (key !== "contract_version" && key !== "kind" && key !== "scope"
              && row[key] && typeof row[key] === "object") return row[key];
          }
          return row || {};
        };
        const revisionBefore = await rev();
        const out = {};
        for (const path of ${JSON.stringify(GET_ADDRESSES)}) out[path] = await grab(path);
        const baselineId = (((out["/p6/baselines"].body || {}).baselines) || []).map(inner)[0]?.baseline_id || null;
        const dataDate = (out["/workbench/context"].body || {}).data_date || null;
        const expenseRows = ((out["/p6/expenses"].body || {}).expenses) || [];
        const currencies = [...new Set(expenseRows.map((e) => inner(e).currency).filter(Boolean))];
        const request = { contract_version: "p6-earned-value-read-model.v1",
          ...(baselineId ? { baseline_id: baselineId } : {}), etc_method: "PF_CPI",
          ...(dataDate ? { data_date: dataDate } : {}),
          ...(currencies.length === 1 ? { currency: currencies[0] } : {}) };
        out["/p6/earned-value"] = await grab("/p6/earned-value", { method: "POST", body: JSON.stringify(request) });
        out["/p6/earned-value/periods"] = await grab("/p6/earned-value/periods", { method: "POST",
          body: JSON.stringify(Object.assign({}, request, { contract_version: "p6-earned-value-period-series.v1" })) });
        out.__request = { status: 200, body: request };
        out.__revisions = { before: revisionBefore, after: await rev() };
        return out;
      })()`, { awaitPromise: true });
      const fold = recompute(probe);
      const routes = {};
      for (const [name, method, path, contract] of LOAD_READS) {
        const entry = probe[path] || {};
        const body = entry.body || {};
        routes[name] = { method, path, status: entry.status ?? null,
          contract: typeof body.contract_version === "string" ? body.contract_version : null,
          kind: typeof body.kind === "string" ? body.kind : null, refusal: foldRefusal(entry),
          wantContract: contract, envelopeKeys: Object.keys(body).sort(),
          scopeProject: typeof (body.scope || {}).project_id === "string" ? body.scope.project_id : null,
          scopeRevision: (body.scope || {}).project_revision === undefined ? null
            : String(body.scope.project_revision),
          rows: Array.isArray(body.cost_accounts) ? body.cost_accounts.length
            : Array.isArray(body.expenses) ? body.expenses.length
              : Array.isArray(body.financial_periods) ? body.financial_periods.length
                : Array.isArray(body.activity_period_actuals) ? body.activity_period_actuals.length
                  : Array.isArray(body.baselines) ? body.baselines.length
                    : Array.isArray(body.periods) ? body.periods.length
                      : Array.isArray(body.wbs_rollups) ? body.wbs_rollups.length : null };
      }
      observed.routes = routes;
      observed.routes_request = probe.__request?.body ?? null;
      observed.routes_revisions = probe.__revisions ?? null;
      for (const [name, method, path, contract] of LOAD_READS) {
        record(`CS-ROUTES-${name}-answers-200-on-${method}`, routes[name].status === 200, routes[name]);
        if (method === "POST") {
          /* What makes the earned-value POST a read is on the answer, not on the verb: the envelope names the
             project this leg is standing in and the revision the bracket measured before and after it. A write
             would move that revision, and the record below would go red with it. */
          record(`CS-ROUTES-${name}-answers-inside-the-project-and-revision-it-was-asked-about`,
            routes[name].scopeProject === target && routes[name].scopeRevision === (probe.__revisions || {}).before
              && routes[name].scopeRevision !== null,
            { scope: routes[name].scopeProject, revision: routes[name].scopeRevision,
              bracket: probe.__revisions });
        }
        if (contract) {
          record(`CS-ROUTES-${name}-is-on-the-contract-the-tab-declares`, routes[name].contract === contract,
            { answered: routes[name].contract, want: contract });
        }
      }
      record("CS-ROUTES-the-tab-s-addresses-were-all-asked", Object.keys(routes).length === 8, Object.keys(routes));
      record("CS-ROUTES-the-revision-bracket-closed-equal",
        probe.__revisions && probe.__revisions.before === probe.__revisions.after, probe.__revisions);
      record("CS-ROUTES-the-scope-in-the-envelope-agrees-with-the-bracket",
        fold.scopeRevision === (probe.__revisions || {}).before, { scope: fold.scopeRevision,
          bracket: probe.__revisions });
      record("CS-ROUTES-the-earned-value-envelope-names-both-families",
        Array.isArray((probe["/p6/earned-value"].body || {}).wbs_rollups)
          && Array.isArray((probe["/p6/earned-value"].body || {}).cost_adjustments)
          && (probe["/p6/earned-value"].body || {}).earned_value !== undefined,
        Object.keys((probe["/p6/earned-value"].body || {}).earned_value || {}).length);
      record("CS-ROUTES-the-series-states-its-own-limitations", fold.limitations.length >= 1, fold.limitations);
      record("CS-ROUTES-this-probe-sent-the-two-posted-reads-and-nothing-else",
        requests.filter((entry) => entry.method === "POST").map((entry) => pathOfUrl(entry.url)).sort()
          .join(" ") === POST_ADDRESSES.map((p) => `/api/projects/${encodeURIComponent(target)}${p}`).sort().join(" "),
        requests.filter((entry) => entry.method === "POST").map((entry) => [entry.method, pathOfUrl(entry.url)]));
      record("CS-ROUTES-the-probe-threw-nothing", exceptions.length === 0, exceptions.slice(0, 3));
    });

    await scenario("CS-LOAD", "the tab is opened the way a visitor opens it, and eight reads paint the figures", async () => {
      requests.length = 0;
      apiFailures.length = 0;
      exceptions.length = 0;
      consoleErrors.length = 0;
      await page.navigate(`${baseUrl}/identity/workbench?project=${encodeURIComponent(target)}`,
        "[data-cubi-context]", "identity shell");
      await page.waitFor(
        `(() => { const c = window.__CUBI_IDENTITY__; return Boolean(c) && c.environment === "workbench"; })()`,
        "the identity shell renders", PAINT_WAIT);
      await page.evaluate(`location.hash = "#/engineering/costs"`);
      /* From here on every request in the session ledger is the tab's own doing; CS-ENTRY and CS-ROUTES above are
         this file asking the platform, and CS-CLEAN may not charge them to the screen. */
      tabLedgerFrom = sessionRequests.length;
      const painted = await page.waitFor(
        `(() => Boolean(document.querySelector("[data-cost-served]"))
          && (document.querySelectorAll("[data-cost-rollup-row]").length > 0
            || Boolean(document.querySelector("[data-cost-served] .state-box"))))()`,
        "the served figures or their frames paint", PAINT_WAIT);
      loadCensus = requests.filter(isTabRead).map((entry) => ({ method: entry.method, path: pathOfUrl(entry.url),
        query: queryOfUrl(entry.url) }));
      tabDistinct = [...new Set(loadCensus.map((entry) => `${entry.method} ${entry.path}`))].sort();
      const counts = {};
      for (const entry of loadCensus) { const k = `${entry.method} ${entry.path}`; counts[k] = (counts[k] || 0) + 1; }
      const first = await snap(page);
      observed.entered = { painted, hash: first.hash, rollups: first.rollups, expenses: first.expenses,
        periods: first.periods, series: first.series, skeleton: first.skeleton,
        stateBoxes: first.stateBoxes };
      record("CS-LOAD-route-is-the-costs-tab", painted === true && first.hash === "#/engineering/costs",
        { painted, hash: first.hash });
      record("CS-LOAD-the-served-wrapper-is-what-painted", Boolean(first.attrs) && !first.skeleton,
        { attrs: Boolean(first.attrs), skeleton: first.skeleton });
      record("CS-LOAD-the-load-drew-rollup-rows", first.rollups > 0, { rollups: first.rollups });
      const want = LOAD_READS.map(([, method, path]) =>
        `${method} /api/projects/${encodeURIComponent(target)}${path}`).sort();
      record("CS-LOAD-the-load-asked-each-of-the-eight-addresses",
        JSON.stringify(tabDistinct) === JSON.stringify(want), { asked: tabDistinct, want });
      record("CS-LOAD-no-cost-read-was-asked-twice",
        Object.entries(counts).filter(([k, n]) => n > 1 && !k.endsWith("/workbench/context")).length === 0, counts);
      record("CS-LOAD-the-shared-context-read-was-asked-at-most-twice",
        (counts[`GET /api/projects/${encodeURIComponent(target)}/workbench/context`] || 0) <= 2,
        counts[`GET /api/projects/${encodeURIComponent(target)}/workbench/context`] || 0);
      record("CS-LOAD-none-of-the-tab-s-reads-carried-a-query-string",
        loadCensus.every((entry) => entry.query === ""), loadCensus.filter((entry) => entry.query !== ""));
      const unnamed = requests.filter(isApi).filter((entry) => !isTabRead(entry) && !isShellRead(entry))
        .map((entry) => `${entry.method} ${pathOfUrl(entry.url)}`);
      record("CS-LOAD-every-read-in-the-window-was-the-tab-s-or-the-shell-s", unnamed.length === 0,
        [...new Set(unnamed)].slice(0, 8));
      record("CS-LOAD-only-the-two-declared-addresses-were-posted",
        loadCensus.filter((entry) => entry.method !== "GET").map((entry) => entry.path).sort().join(" ")
          === POST_ADDRESSES.map((p) => `/api/projects/${encodeURIComponent(target)}${p}`).sort().join(" "),
        loadCensus.filter((entry) => entry.method !== "GET"));
      record("CS-LOAD-the-tab-blamed-nothing-on-the-shell",
        shellNoise(requests).filter(([method]) => method !== "GET").length === 0,
        shellNoise(requests).slice(0, 6));
      record("CS-LOAD-nothing-under-the-tab-failed",
        apiFailures.filter((row) => !CLAIMED_REFUSALS.some((p) => pathOfUrl(row.url).endsWith(p))).length === 0,
        apiFailures.map((row) => [row.status, pathOfUrl(row.url)]).slice(0, 6));
      record("CS-LOAD-booting-the-tab-threw-nothing", exceptions.length === 0, exceptions.slice(0, 3));
      record("CS-LOAD-booting-the-tab-logged-no-console-error", consoleErrors.length === 0, consoleErrors.slice(0, 3));
    });

    await scenario("CS-PAINT", "one harvest: routes, resolver and painted figures from the same document", async () => {
      const read = await readCosts(page, target);
      observed.paint = read;
      const fold = recompute(read.truth);
      observed.paint_census = fold.census;
      record("CS-PAINT-the-resolver-reports-the-same-project", read.resolver.projectId === target,
        { resolver: read.resolver.projectId, target });
      record("CS-PAINT-the-bound-view-is-not-the-sample", read.resolver.synthetic === false
        && read.resolver.pending === false && read.resolver.status === "ready",
        { synthetic: read.resolver.synthetic, pending: read.resolver.pending, status: read.resolver.status });
      const shared = Object.keys(read.resolver.census || {});
      const drift = shared.filter((key) => String(read.resolver.census[key]) !== String(fold.census[key]))
        .map((key) => [key, read.resolver.census[key], fold.census[key]]);
      record("CS-PAINT-the-resolver-and-the-routes-agree",
        shared.length >= 25 && drift.length === 0, { shared: shared.length, drift: drift.slice(0, 8) });
      record("CS-PAINT-the-renderer-painted-the-read-s-own-rows",
        read.resolver.rowCount === fold.census.rollups && read.dom.rowCount.rollups === fold.census.rollups,
        { resolver: read.resolver.rowCount, painted: read.dom.rowCount.rollups, read: fold.census.rollups });
      /* Eight sections: seven state what their own read answered and one is framed by this client alone — the
         edits card, by the write boundary this line does not bind. A read-backed frame left blocked is a screen
         that stopped answering, so of the seven only `edits` may be blocked, and it may not be anything else. */
      record("CS-PAINT-seven-frames-answer-and-the-edits-frame-is-the-client-s-own",
        ["snapshot", "rollups", "accounts", "expenses", "actuals", "periods", "series"]
          .every((key) => ["ready", "empty"].includes(read.sections?.[key]?.state))
          && read.sections?.edits?.state === "blocked"
          && Object.keys(read.sections || {}).length === 8, read.sections);
      record("CS-PAINT-every-card-mounted-exactly-once",
        read.dom.cardMarks.every(([, n]) => n === 1) && read.dom.cardMarks.length === 10, read.dom.cardMarks);
      /* `costsView().reads` is the screen's own record of how each address answered, and what it records is the
         HTTP status: eight integers, one per named read, each equal to the answer this leg got when it re-asked that
         address from inside the same document. A status is not a figure, which is the point of the row - there is
         nothing in this member for a printed decimal to have come from. */
      record("CS-PAINT-the-eight-read-statuses-are-in-the-view",
        Object.keys(read.resolver.reads || {}).length === 8
          && Object.entries(read.resolver.reads).every(([name, v]) => name in READ_ADDRESS
            && Number.isInteger(v) && v >= 100 && v < 600 && (read.truth[READ_ADDRESS[name]] || {}).status === v),
        { reads: read.resolver.reads, asked: Object.fromEntries(Object.keys(read.resolver.reads || {})
          .map((name) => [name, (read.truth[READ_ADDRESS[name]] || {}).status])) });
    });

    await scenario("CS-CENSUS", "every marker the wrapper declares is a figure the payloads reproduce", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const w = read.dom.wrapper || {};
      const want = {
        costAccounts: fmt(fold.census.accounts), costAccountsAmount: fmt(fold.census.accountsWithAmount),
        costRollups: fmt(fold.census.rollups), costRollupRows: fmt(read.resolver.rollups.length),
        costAdjustments: fmt(fold.census.adjustments),
        costAdjustUnattributed: fmt(fold.census.adjustmentsUnattributed),
        costExpenses: fmt(fold.census.expenses), costExpensePlanned: fmt(fold.census.expensePlanned),
        costExpenseActual: fmt(fold.census.expenseActual), costExpenseRemaining: fmt(fold.census.expenseRemaining),
        costExpenseEac: fmt(fold.census.expenseAtCompletion), costExpenseWbs: fmt(fold.census.expenseWbs),
        costExpenseActivity: fmt(fold.census.expenseActivity), costExpenseDated: fmt(fold.census.expenseDated),
        costExpenseDerived: fmt(fold.census.expenseDerived), costActuals: fmt(fold.census.actuals),
        costActualsPriced: fmt(fold.census.actualsPriced), costActualPeriods: fmt(fold.census.actualsPeriods),
        costActualActivities: fmt(fold.census.actualsActivities), costPeriods: fmt(fold.census.periods),
        costPeriodsOpen: fmt(fold.census.periodsOpen), costSeries: fmt(fold.census.series),
        costPveva: String(fold.periodEarnedValueAvailable), costLimitations: fmt(fold.limitations.length),
        costBac: fold.snapshot.budgetAtCompletion ?? "", costEv: fold.snapshot.earnedValue ?? "",
        costAc: fold.snapshot.actualCost ?? "", costEac: fold.snapshot.estimateAtCompletion ?? "",
        costVac: fold.snapshot.varianceAtCompletion ?? "", costCpi: fold.snapshot.cpi ?? "",
        costSpi: fold.snapshot.spi ?? "", costCurrency: (fold.currencies.length === 1 ? fold.currencies[0] : "") ?? "",
        costDataDate: fold.dataDate ?? "", costBaseline: fold.baseline ? String(fold.baseline.baseline_id) : "",
        costBaselineCount: fmt(fold.baselines.length), costRequests: fmt(8),
        costContract: fold.evmContract ?? "", costSeriesContract: fold.seriesContract ?? "",
        costAccountContract: (read.truth["/p6/cost-accounts"].body || {}).contract_version ?? "",
        costExpenseContract: (read.truth["/p6/expenses"].body || {}).contract_version ?? "",
        costActualContract: (read.truth["/p6/activity-period-actuals"].body || {}).contract_version ?? "",
        costPeriodContract: (read.truth["/p6/financial-periods"].body || {}).contract_version ?? "",
        costScopeRev: fold.scopeRevision ?? "",
      };
      const mismatch = Object.entries(want).filter(([key, value]) => String(w[key] ?? "") !== String(value))
        .map(([key, value]) => [key, w[key], value]);
      record("CS-CENSUS-every-wrapper-marker-matches-its-payload",
        Object.keys(want).length >= 38 && mismatch.length === 0, mismatch.slice(0, 10));
      record("CS-CENSUS-the-wrapper-declares-no-marker-this-leg-cannot-check",
        WRAPPER_KEYS.filter((k) => !(k in want) && !["costEvmSent", "costEvmEcho", "costEvmCode", "costSeriesCode",
          "costEditsCode"].includes(k)).length === 0,
        WRAPPER_KEYS.filter((k) => !(k in want)));
      record("CS-CENSUS-the-two-posted-reads-are-counted-in-the-declared-request-marker",
        w.costRequests === fmt(tabDistinct.length), { marker: w.costRequests, ledger: tabDistinct.length });
      record("CS-CENSUS-the-request-ledger-is-eight", tabDistinct.length === 8, tabDistinct);
      /* The POST body the tab sent, stated as the sorted member set the wrapper prints. That set has to be the
         resolver's own input list: a tab that dropped `currency` or invented a field would print a different set
         than the one this leg re-derived from the payload. */
      record("CS-CENSUS-the-evm-request-marker-is-the-body-the-route-accepted",
        w.costEvmSent === Object.keys(read.resolver.evmSent || {}).sort().join("+")
          && String(read.resolver.evmSent?.etc_method) === "PF_CPI",
        { marker: w.costEvmSent, sent: read.resolver.evmSent });
      record("CS-CENSUS-the-echo-marker-says-the-route-took-what-was-sent",
        w.costEvmEcho === "true" && read.resolver.evmBaselineId === read.resolver.baselineId
          && read.resolver.evmDataDate === read.resolver.dataDate,
        { marker: w.costEvmEcho, evm: [read.resolver.evmBaselineId, read.resolver.evmDataDate],
          sent: [read.resolver.baselineId, read.resolver.dataDate] });
      /* Each count the wrapper prints is tied above to one named count over the served rows. The claim that table
         does not carry is independence: no marker may restate another marker's count, because then one of the numbers
         on the tab is a repetition rather than a separate fact the read answers. `costRollups` and `costRollupRows`
         are the declared pair - the answered `wbs_rollups` length and the count of rows the screen painted - and the
         row after this one is the claim that the two measurements agree rather than one being copied from the other. */
      const COUNT_SOURCES = {
        costAccounts: "accounts", costAccountsAmount: "accountsWithAmount", costAdjustments: "adjustments",
        costAdjustUnattributed: "adjustmentsUnattributed", costExpenses: "expenses",
        costExpensePlanned: "expensePlanned", costExpenseActual: "expenseActual",
        costExpenseRemaining: "expenseRemaining", costExpenseEac: "expenseAtCompletion",
        costExpenseWbs: "expenseWbs", costExpenseActivity: "expenseActivity", costExpenseDated: "expenseDated",
        costExpenseDerived: "expenseDerived", costActuals: "actuals", costActualsPriced: "actualsPriced",
        costActualPeriods: "actualsPeriods", costActualActivities: "actualsActivities", costPeriods: "periods",
        costPeriodsOpen: "periodsOpen", costSeries: "series",
      };
      const restated = Object.entries(COUNT_SOURCES)
        .filter(([, src]) => Object.values(COUNT_SOURCES).filter((v) => v === src).length > 1).map(([k]) => k);
      const unserved = Object.values(COUNT_SOURCES).filter((src) => !(src in fold.census));
      record("CS-CENSUS-no-census-marker-restates-another-marker-s-count",
        restated.length === 0 && unserved.length === 0, { restated, unserved });
      record("CS-CENSUS-the-painted-rollup-count-is-the-answered-one",
        String(w.costRollupRows) === String(w.costRollups) && String(want.costRollups) === String(w.costRollups),
        { painted: w.costRollupRows, answered: w.costRollups, rollups: fold.census.rollups });
      /* The numbers the tab prints come in two families. One is counts, and each of those is bound to a served
         collection in the table above. The other is integers that are not counts, and listing them by hand is only
         an admission that they went unmeasured unless each one names the row in this file that measures it - so
         they are declared here with that row, and the check below runs in both directions. `costScopeRev` is the
         case the earlier draft of this row refused: it is the scope's own revision, an integer the read answered
         and no collection counts, and it reaches the page through `fold.scopeRevision`, which the marker row
         compares character for character and the CS-CLEAN revision row ties to the answer the routes gave. */
      const NON_COUNTS = {
        costRequests: "CS-CENSUS-the-two-posted-reads-are-counted-in-the-declared-request-marker",
        costRollups: "CS-CENSUS-the-painted-rollup-count-is-the-answered-one",
        costRollupRows: "CS-CENSUS-the-painted-rollup-count-is-the-answered-one",
        costLimitations: "the limitation clauses CS-REFUSAL reads out of the same envelopes",
        costBaselineCount: "the baseline list CS-CARDS prints the baseline marker from",
        costScopeRev: "CS-CLEAN-the-project-revision-the-tab-reported-is-the-scope-s-own",
      };
      const unbound = Object.entries(want)
        .filter(([key, value]) => /^-?\d+$/.test(String(value)) && !(key in COUNT_SOURCES)
          && !(key in NON_COUNTS)).map(([key]) => key);
      record("CS-CENSUS-every-integer-marker-is-a-count-or-a-revision-this-leg-can-name",
        unbound.length === 0 && Object.keys(NON_COUNTS).every((k) => k in want)
          && Object.keys(COUNT_SOURCES).every((k) => k in want),
        { unbound, absent: Object.keys(NON_COUNTS).filter((k) => !(k in want)) });
      record("CS-CENSUS-the-measured-member-sets-are-what-the-rows-still-carry",
        fold.accountMembers.join(" ") === MEASURED_ACCOUNT_MEMBERS
          && fold.actualMembers.join(" ") === MEASURED_ACTUAL_MEMBERS,
        { accounts: fold.accountMembers, actuals: fold.actualMembers, expenses: fold.expenseMembers });
      record("CS-CENSUS-the-account-family-still-answers-no-money", fold.census.accountsWithAmount === 0,
        { withAmount: fold.census.accountsWithAmount, accounts: fold.census.accounts,
          roots: fold.census.accountRoots });
      record("CS-CENSUS-the-expense-family-still-names-no-wbs-element", fold.census.expenseWbs === 0,
        { wbs: fold.census.expenseWbs, expenses: fold.census.expenses,
          activity: fold.census.expenseActivity, derived: fold.census.expenseDerived });
    });

    await scenario("CS-KPI", "the header figures are the read's own characters, printed as strings", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const w = read.dom.wrapper || {};
      const chips = Object.fromEntries((read.dom.chips || []).map((c) => [c.field, c.value]));
      /* The five figures that also carry a wrapper marker are checked twice on purpose: once as the chip the
         reader sees, once as the attribute the census is built from. `planned_value` is a chip only, and the
         record below is where it is compared. */
      const pairs = [
        ["budget_at_completion", "costBac", fold.snapshot.budgetAtCompletion],
        ["earned_value", "costEv", fold.snapshot.earnedValue],
        ["actual_cost", "costAc", fold.snapshot.actualCost],
        ["estimate_at_completion", "costEac", fold.snapshot.estimateAtCompletion],
        ["variance_at_completion", "costVac", fold.snapshot.varianceAtCompletion],
      ];
      for (const [field, marker, value] of pairs) {
        record(`CS-KPI-${field}-printed-as-served`, String(chips[field] ?? "") === String(value ?? "")
          && String(w[marker] ?? "") === String(value ?? ""), { chip: chips[field], marker: w[marker], route: value });
      }
      /* Every chip label has to be a member the earned-value answer carries rather than an abbreviation this file
         chose, so the route's own JSON text is the authority for the name and `SNAPSHOT_MEMBERS` for the family. */
      record("CS-KPI-the-six-chips-are-the-read-model-s-own-member-names",
        Object.keys(chips).length === 6 && Object.keys(chips).every((f) => SNAPSHOT_MEMBERS.includes(f)
          && String((read.truth["/p6/earned-value"] || {}).raw || "").includes(`"${f}"`)),
        { chips: Object.keys(chips), members: SNAPSHOT_MEMBERS });
      record("CS-KPI-planned_value-is-printed-too", chips.planned_value === fold.snapshot.plannedValue,
        { chip: chips.planned_value, route: fold.snapshot.plannedValue });
      /* The precision claim, stated as a string comparison against the raw JSON text of the answer: the route's
         characters must appear in the envelope and on the page, unrounded. */
      const raw = (read.truth["/p6/earned-value"] || {}).raw || "";
      const longForm = String(fold.snapshot.cpi || "");
      record("CS-KPI-cpi-arrives-longer-than-two-places-and-is-printed-that-way",
        longForm.replace(/^-?0*\.?/, "").length > 6 && String(w.costCpi) === longForm
          && raw.includes(longForm), { printed: w.costCpi, places: longForm.replace(/^-?0*\.?/, "").length });
      record("CS-KPI-spi-is-printed-as-the-route-answered-it", String(w.costSpi) === String(fold.snapshot.spi ?? ""),
        { printed: w.costSpi, route: fold.snapshot.spi });
      const badgeText = read.dom.badges.join(" | ");
      record("CS-KPI-the-six-badge-figures-are-on-the-page-as-served",
        [fold.snapshot.cpi, fold.snapshot.spi, fold.snapshot.estimateToComplete, fold.snapshot.costVariance,
          fold.snapshot.scheduleVariance, fold.snapshot.performanceFactor]
          .every((v) => v != null && badgeText.includes(String(v))), badgeText.slice(0, 400));
      record("CS-KPI-the-etc-method-is-the-route-s-own", badgeText.includes(String(fold.snapshot.etcMethod)),
        { etc_method: fold.snapshot.etcMethod });
      record("CS-KPI-the-pv-method-and-mode-are-answered-and-printed",
        read.resolver.pvMethod === fold.pvMethod && read.resolver.calculationMode === fold.calculationMode
          && read.dom.inputFacts.some((f) => f.value.includes(String(fold.pvMethod)))
          && read.dom.inputFacts.some((f) => f.value.includes(String(fold.calculationMode))),
        { pv: read.resolver.pvMethod, mode: read.resolver.calculationMode });
      record("CS-KPI-no-header-figure-was-rounded-to-a-short-string",
        Object.entries(chips).every(([, value]) => value === null || !/^\d+(\.\d+)?[MK]$/i.test(String(value))),
        Object.entries(chips).filter(([, v]) => /^\d+(\.\d+)?[MK]$/i.test(String(v))));
      record("CS-KPI-the-variance-carries-the-sign-the-route-gave-it",
        String(chips.variance_at_completion || "").startsWith(String(fold.snapshot.varianceAtCompletion || "").slice(0, 2))
          || String(chips.variance_at_completion) === String(fold.snapshot.varianceAtCompletion),
        { chip: chips.variance_at_completion, route: fold.snapshot.varianceAtCompletion });
    });

    await scenario("CS-ROLLUPS", "every painted rollup row is one the earned-value envelope answered, in its order", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const rows = read.dom.rollupRows || [];
      record("CS-ROLLUPS-the-paint-counts-every-row-the-envelope-answered",
        rows.length === fold.rollups.length && rows.length > 0, { painted: rows.length,
          answered: fold.rollups.length });
      const order = JSON.stringify(rows.map((r) => r.cells[0])) === JSON.stringify(fold.rollups.map((r) => r.wbsId || "—"));
      record("CS-ROLLUPS-the-rows-are-in-the-read-s-own-order", order,
        { painted: rows.slice(0, 4).map((r) => r.cells[0]), answered: fold.rollups.slice(0, 4).map((r) => r.wbsId) });
      const bad = [];
      rows.forEach((row, i) => {
        const r = fold.rollups[i] || {};
        const cells = row.cells;
        const expect = [r.wbsId || "—", r.activityCount ?? "—", r.plannedValue ?? "—", r.earnedValue ?? "—",
          r.actualCost ?? "—", r.budgetAtCompletion ?? "—", r.currency || "—"];
        for (let c = 0; c < expect.length; c += 1) {
          const got = String(cells[c] ?? "").trim();
          const want = String(expect[c]);
          const isMoney = c >= 2 && c <= 5;
          if (isMoney && (want === "—" || want === "")) {
            if (!isEmptyCell(got, read.templates)) bad.push([i, c, got, want]);
            continue;
          }
          if (got !== want) bad.push([i, c, got, want]);
        }
      });
      record("CS-ROLLUPS-every-cell-is-the-member-it-was-answered-as",
        bad.length === 0 && rows.length > 0, bad.slice(0, 8));
      const viewDrift = fold.rollups.filter((r, i) => {
        const v = read.resolver.rollups[i] || {};
        return v.wbsId !== r.wbsId || v.plannedValue !== r.plannedValue || v.earnedValue !== r.earnedValue
          || v.actualCost !== r.actualCost || v.budgetAtCompletion !== r.budgetAtCompletion;
      }).length;
      record("CS-ROLLUPS-the-resolver-copied-the-envelope-without-a-rewrite", viewDrift === 0,
        { drift: viewDrift, rows: fold.rollups.length });
      record("CS-ROLLUPS-the-card-states-the-join-it-did-not-make",
        read.dom.rollupNotes.some((n) => n.includes(fill(read.templates, "eng.csAdjustNote",
          { rows: fmt(fold.census.adjustments), unattributed: fmt(fold.census.adjustmentsUnattributed) }))),
        read.dom.rollupNotes.slice(-1));
      record("CS-ROLLUPS-the-served-nulls-stay-null",
        fold.rollups.filter((r) => r.earnedValue == null).length === rows.filter((r) => r.cells[3] === "—").length
          || fold.rollups.every((r) => r.earnedValue != null),
        { nulls: fold.rollups.filter((r) => r.earnedValue == null).length,
          printed: rows.filter((r) => r.cells[3] === "—").length });
    });

    await scenario("CS-ACCOUNTS", "the account table prints identity and says, in the row, that no money is answered", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const rows = read.dom.accountRows || [];
      record("CS-ACCOUNTS-every-account-row-is-a-row-the-read-answered",
        rows.length === fold.accounts.length && rows.length > 0, { painted: rows.length,
          answered: fold.accounts.length });
      const ids = rows.map((r) => r.cells[0]);
      const wantIds = fold.accounts.map((a) => String(a.data.account_id ?? "—"));
      record("CS-ACCOUNTS-the-ids-are-the-read-s-in-its-order", JSON.stringify(ids) === JSON.stringify(wantIds),
        { painted: ids.slice(0, 4), answered: wantIds.slice(0, 4) });
      const noAmount = rows.filter((r) => r.cells.some((c) => /no amount field/i.test(c)));
      record("CS-ACCOUNTS-every-row-says-it-carries-no-amount", noAmount.length === rows.length,
        { rows: rows.length, badges: noAmount.length, sample: rows[0] ? rows[0].cells : null });
      const names = rows.filter((r, i) => {
        const want = String(fold.accounts[i].data.name ?? "");
        return want === "" ? !isEmptyCell(r.cells[1], read.templates) : r.cells[1] !== want;
      }).length;
      record("CS-ACCOUNTS-a-name-the-read-did-not-answer-is-not-invented", names === 0,
        { mismatched: names, painted: rows[0] ? rows[0].cells[1] : null });
      const roots = rows.filter((r) => /no parent/i.test(r.cells[2])).length;
      record("CS-ACCOUNTS-the-roots-are-counted-as-the-hierarchy-serves-them",
        roots === fold.census.accountRoots, { painted: roots, read: fold.census.accountRoots });
      record("CS-ACCOUNTS-the-card-states-the-count-it-earned",
        read.dom.accountNotes.some((n) => n.includes(fill(read.templates, "eng.csNoAmountNote",
          { accounts: fmt(fold.census.accounts), withAmount: fmt(fold.census.accountsWithAmount),
            roots: fmt(fold.census.accountRoots) }))), read.dom.accountNotes.slice(-1));
      record("CS-ACCOUNTS-no-money-column-was-filled-from-another-family",
        rows.every((r) => r.cells.length === 5), rows.map((r) => r.cells.length));
    });

    await scenario("CS-EXPENSES", "the expense card prints served rows and refuses a join the read cannot make", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const rows = read.dom.expenseRows || [];
      record("CS-EXPENSES-the-card-shows-a-front-of-a-larger-read",
        rows.length === Math.min(fold.expenses.length, 6) && fold.expenses.length > rows.length,
        { painted: rows.length, answered: fold.expenses.length });
      const drift = rows.filter((row, i) => {
        const e = fold.expenses[i].data;
        return row.cells[0] !== String(e.expense_id ?? "—") || row.cells[1] !== String(e.category ?? "—");
      }).length;
      record("CS-EXPENSES-the-painted-rows-are-the-read-s-first-rows", drift === 0,
        { drift, painted: rows.map((r) => r.cells[0]).slice(0, 4), answered: fold.expenses.slice(0, 4).map((e) => e.data.expense_id) });
      const money = rows.map((r) => r.numCells.length);
      record("CS-EXPENSES-the-four-money-columns-are-the-served-strings",
        money.every((n) => n === 4) && rows.every((r, i) => {
          const e = fold.expenses[i].data;
          return ["planned_cost", "actual_cost", "remaining_cost", "at_completion_cost"]
            .every((f, c) => String(e[f] ?? "") === ""
              ? r.numCells[c] === read.templates["eng.gtNoValue"]
              : r.numCells[c] === String(e[f]));
        }), { perRow: money, sample: rows[0] ? rows[0].numCells : null });
      record("CS-EXPENSES-every-row-badges-its-missing-wbs-element",
        rows.every((r) => r.cells.some((c) => /no WBS element/i.test(c))),
        rows.map((r) => r.cells[3]));
      record("CS-EXPENSES-the-no-join-sentence-uses-the-read-s-own-counts",
        read.dom.expenseNotes.some((n) => n.includes(fill(read.templates, "eng.csNoWbsNote",
          { expenses: fmt(fold.census.expenses), wbs: fmt(fold.census.expenseWbs),
            derived: fmt(fold.census.expenseDerived) }))), read.dom.expenseNotes.slice(-1));
      record("CS-EXPENSES-the-shown-count-says-what-it-counted",
        read.dom.expenseNotes.some((n) => n.includes(fill(read.templates, "eng.csShownNote",
          { shown: fmt(rows.length), total: fmt(fold.census.expenses) }))), read.dom.expenseNotes.slice(0, 2));
      const facts = Object.fromEntries(read.dom.expenseFacts.map((f) => [f.label, f.value]));
      record("CS-EXPENSES-the-populated-fact-is-four-counts-over-named-members",
        Object.values(facts).some((v) => v === `planned / actual / remaining / at-completion: ${fmt(fold.census.expensePlanned)} / ${fmt(fold.census.expenseActual)} / ${fmt(fold.census.expenseRemaining)} / ${fmt(fold.census.expenseAtCompletion)}`),
        facts);
      record("CS-EXPENSES-the-category-fact-is-the-read-s-own-vocabulary",
        Object.values(facts).some((v) => Object.keys(fold.categories).slice(0, 5)
          .every((k) => v.includes(k) && v.includes(fmt(fold.categories[k])))), facts);
      record("CS-EXPENSES-no-sum-was-computed-for-a-total",
        read.dom.pageText.match(/Derived remaining cost/g) === null
          || read.dom.expenseFacts.length === 3, { facts: read.dom.expenseFacts.length });
    });

    await scenario("CS-ACTUALS", "the activity actuals name one period, and the card says which", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const rows = read.dom.actualRows || [];
      record("CS-ACTUALS-the-card-shows-a-front-of-the-answered-family",
        rows.length === Math.min(fold.actuals.length, 6) && fold.actuals.length > rows.length,
        { painted: rows.length, answered: fold.actuals.length });
      const drift = rows.filter((row, i) => {
        const a = fold.actuals[i].data;
        return row.cells[0] !== String(a.activity_id ?? "—") || row.cells[1] !== String(a.period_id ?? "—")
          || row.cells[5] !== String(a.currency ?? "—");
      }).length;
      record("CS-ACTUALS-every-painted-cell-is-a-answered-member", drift === 0,
        { drift, painted: rows[0] ? rows[0].cells : null });
      record("CS-ACTUALS-the-family-books-in-exactly-the-periods-the-read-names",
        fold.census.actualsPeriods === fold.actualPeriodIds.length && fold.actualPeriodIds.length >= 1,
        { marker: fold.census.actualsPeriods, ids: fold.actualPeriodIds });
      record("CS-ACTUALS-every-row-is-priced", fold.census.actualsPriced === fold.census.actuals,
        { priced: fold.census.actualsPriced, rows: fold.census.actuals });
      const openPeriod = fold.periods.find((p) => p.data.status === "OPEN");
      record("CS-ACTUALS-the-booked-period-is-the-calendar-s-open-one",
        fold.actualPeriodIds.length === 1 && openPeriod
          ? fold.actualPeriodIds[0] === String(openPeriod.data.period_id) : fold.actualPeriodIds.length !== 1,
        { booked: fold.actualPeriodIds, open: openPeriod ? openPeriod.data.period_id : null });
      record("CS-ACTUALS-the-one-period-sentence-carries-the-calendar-fact",
        read.dom.actualNotes.some((n) => n.includes(fill(read.templates, "eng.csActualOnePeriod", {
          actuals: fmt(fold.census.actuals), periods: fmt(fold.census.actualsPeriods),
          activities: fmt(fold.census.actualsActivities), list: fold.actualPeriodIds.join(", ") || "—",
          open: fmt(fold.census.periodsOpen) }))), read.dom.actualNotes.slice(-1));
      const facts = Object.fromEntries(read.dom.actualFacts.map((f) => [f.label, f.value]));
      record("CS-ACTUALS-the-fact-row-counts-rows-and-not-a-total",
        Object.values(facts).some((v) => v === `${fmt(fold.census.actualsPriced)} / ${fmt(fold.census.actuals)}`),
        facts);
    });

    await scenario("CS-PERIODS", "the financial calendar is printed as answered, money included by its absence", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const rows = read.dom.periodRows || [];
      record("CS-PERIODS-every-answered-period-is-painted", rows.length === fold.periods.length && rows.length > 0,
        { painted: rows.length, answered: fold.periods.length });
      const drift = rows.filter((row, i) => {
        const p = fold.periods[i].data;
        return row.cells[0] !== String(p.period_id ?? "—") || row.cells[1] !== String(p.start_date ?? "—")
          || row.cells[2] !== String(p.end_date ?? "—") || row.cells[3] !== String(p.status ?? "—");
      }).length;
      record("CS-PERIODS-the-window-and-status-are-the-read-s-own-strings", drift === 0, { drift,
        painted: rows[0] ? rows[0].cells : null });
      record("CS-PERIODS-the-open-and-closed-counts-are-the-calendar-s",
        rows.filter((r) => r.cells[3] === "OPEN").length === fold.census.periodsOpen
          && rows.filter((r) => r.cells[3] === "CLOSED").length === fold.census.periodsClosed,
        { open: fold.census.periodsOpen, closed: fold.census.periodsClosed });
      record("CS-PERIODS-the-card-states-what-the-calendar-does-not-carry",
        read.dom.periodNotes.some((n) => n.includes(fill(read.templates, "eng.csPeriodNote",
          { periods: fmt(fold.census.periods), closed: fmt(fold.census.periodsClosed),
            open: fmt(fold.census.periodsOpen) }))), read.dom.periodNotes.slice(-1));
      record("CS-PERIODS-no-money-column-was-invented-for-the-calendar",
        rows.every((r) => r.cells.length === 4), rows.map((r) => r.cells.length).slice(0, 6));
    });

    await scenario("CS-SERIES", "the period series prints its own totals, flag and limitation clauses", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const rows = read.dom.seriesRows || [];
      record("CS-SERIES-every-answered-period-row-is-painted",
        rows.length === fold.seriesRows.length && rows.length > 0, { painted: rows.length,
          answered: fold.seriesRows.length });
      const drift = rows.filter((row, i) => {
        const s = fold.seriesRows[i];
        return row.cells[0] !== (s.periodId || "—") || row.cells[1] !== (s.status || "—")
          || (s.periodPlannedValue != null && row.cells[2] !== s.periodPlannedValue)
          || (s.cumulativeActualCost != null && row.cells[5] !== s.cumulativeActualCost);
      }).length;
      record("CS-SERIES-the-columns-are-the-series-own-members", drift === 0, { drift, painted: rows[0] ? rows[0].cells : null });
      record("CS-SERIES-the-earned-value-flag-is-the-route-s-own-word",
        String(read.dom.wrapper.costPveva) === String(fold.periodEarnedValueAvailable),
        { marker: read.dom.wrapper.costPveva, route: fold.periodEarnedValueAvailable });
      record("CS-SERIES-the-limitation-list-is-the-route-s-sentences",
        JSON.stringify(read.dom.seriesLimits) === JSON.stringify(fold.limitations)
          && fold.limitations.length >= 1, { painted: read.dom.seriesLimits, route: fold.limitations });
      record("CS-SERIES-the-limitation-marker-counts-those-clauses",
        String(read.dom.wrapper.costLimitations) === fmt(fold.limitations.length),
        { marker: read.dom.wrapper.costLimitations, route: fold.limitations.length });
      const factValues = read.dom.seriesFacts.map((f) => f.value).join(" ");
      record("CS-SERIES-the-totals-fact-is-the-served-six-and-not-a-recount",
        fold.totals && Object.keys(fold.totals).every((k) => factValues.includes(`${k} ${fold.totals[k]}`)),
        { totals: fold.totals, printed: factValues.slice(0, 300) });
      record("CS-SERIES-the-series-note-states-the-refusal-and-its-code",
        read.dom.seriesNotes.some((n) => n.includes(fill(read.templates, "eng.csSeriesNote", {
          flag: String(fold.periodEarnedValueAvailable), unassigned: fmt(fold.unassignedPeriodActuals ?? 0),
          rows: fmt(fold.census.series), code: read.resolver.seriesCode || "—" }))),
        read.dom.seriesNotes.slice(-1));
      record("CS-SERIES-the-cumulative-figure-never-equals-a-sum-this-file-made",
        rows.every((r, i) => String(r.cells[5]) === String(fold.seriesRows[i].cumulativeActualCost ?? "—")),
        { painted: rows.slice(-1).map((r) => r.cells[5]), route: fold.seriesRows.slice(-1).map((r) => r.cumulativeActualCost) });
    });

    await scenario("CS-CARDS", "each card's sentence is the dictionary's own, filled with the read's own figures", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const T = read.templates;
      const page = read.dom.pageText;
      record("CS-CARDS-headline-and-eyebrow-are-the-dictionary-s",
        page.includes(String(T["eng.costTitle"])) && page.includes(String(T["eng.tabCosts"])),
        { title: T["eng.costTitle"], eyebrow: T["eng.tabCosts"] });
      record("CS-CARDS-subline-names-the-project-and-the-eight-reads",
        page.includes(fill(T, "eng.csBoundSub", { project: target })), page.slice(0, 300));
      record("CS-CARDS-help-reference-is-the-map-item-s-own", page.includes(String(T["eng.csHelpRef"])),
        T["eng.csHelpRef"]);
      record("CS-CARDS-inputs-card-states-the-baseline-and-data-date-it-took",
        page.includes(String(fold.baseline ? fold.baseline.baseline_id : "—")) && page.includes(String(fold.dataDate || "—")),
        { baseline: fold.baseline && fold.baseline.baseline_id, dataDate: fold.dataDate });
      record("CS-CARDS-inputs-note-is-the-route-s-answer-not-a-typed-code",
        read.dom.inputNotes.some((n) => n.includes(fill(T, "eng.csInputsNote", {
          baseline: fold.baseline ? String(fold.baseline.baseline_id) : "—", date: fold.dataDate || "—",
          currency: fold.currencies.length === 1 ? fold.currencies[0] : "—",
          code: read.resolver.evmCode || "—" }))), read.dom.inputNotes);
      record("CS-CARDS-precision-note-prints-the-two-long-decimals",
        read.dom.precisionNotes.some((n) => n.includes(fill(T, "eng.csPrecisionNote",
          { cpi: fold.snapshot.cpi, spi: fold.snapshot.spi }))), read.dom.precisionNotes);
      /* Nine cards, eight titles: the precision card is a note and has no head at all
         (`screens-core.js:2560-2567` renders its `.card__body` with a single `.context-note`), so the row states the
         exception by position instead of accepting any head that happens to mention a method. Compared exactly, in
         card order, against the key each head is built from. */
      record("CS-CARDS-every-card-head-title-is-the-dictionary-s-in-card-order",
        JSON.stringify(read.dom.cardTitles) === JSON.stringify(["eng.csInputsCard", "", "eng.csRollupCard",
          "eng.costAccounts", "eng.csExpenseCard", "eng.csActualCard", "eng.csPeriodCard", "eng.csSeriesCard",
          "eng.csEditsCard"].map((k) => (k ? String(T[k]) : ""))), read.dom.cardTitles);
      record("CS-CARDS-refusal-card-carries-the-client-code-and-two-omissions",
        read.dom.refusalMonos.length === 3
          && read.dom.refusalMonos[0].includes(fill(T, "eng.csEditsNote", { code: "COST_EDITS_NOT_BOUND" }))
          && read.dom.refusalMonos[1].includes(String(T["eng.csCurveNote"]))
          && read.dom.refusalMonos[2].includes(fill(T, "eng.csHeaderCurrencyNote",
            { served: fold.currencies.length === 1 ? fold.currencies[0] : "—" })),
        read.dom.refusalMonos);
      record("CS-CARDS-provenance-notes-the-eight-reads-and-what-it-sent",
        read.dom.provenanceText.some((n) => n.includes(fill(T, "eng.csReadsNote", {
          accounts: read.resolver.reads.accounts, expenses: read.resolver.reads.expenses,
          periods: read.resolver.reads.periods, actuals: read.resolver.reads.actuals,
          baselines: read.resolver.reads.baselines, context: read.resolver.reads.context,
          evm: read.resolver.reads.evm, series: read.resolver.reads.series })))
          && read.dom.provenanceText.some((n) => n.includes(fill(T, "eng.csSentNote", { get: fmt(6), post: fmt(2) }))),
        read.dom.provenanceText);
      record("CS-CARDS-no-card-empties-into-a-typed-placeholder",
        read.dom.stateBoxes.every((b) => b.length > 0) && read.dom.cards.provenance === true,
        read.dom.stateBoxes);
      record("CS-CARDS-the-readonly-badge-and-contract-line-are-on-the-toolbar",
        read.dom.toolRow.includes(String(T["eng.gtReadOnly"]))
          && read.dom.toolRow.includes(EVM_CONTRACT)
          && read.dom.toolRow.includes(String(T["eng.gtScopeRevField"])), read.dom.toolRow);
    });

    await scenario("CS-REFUSAL", "the codes the tab prints are the answers it received, not ones it typed", async () => {
      const read = observed.paint;
      const w = read.dom.wrapper || {};
      const routes = observed.routes || {};
      record("CS-REFUSAL-the-evm-code-marker-is-empty-because-the-read-answered",
        String(w.costEvmCode || "") === "" && (routes.evm || {}).status === 200,
        { marker: w.costEvmCode, status: (routes.evm || {}).status });
      record("CS-REFUSAL-the-series-code-marker-is-empty-because-the-read-answered",
        String(w.costSeriesCode || "") === "" && (routes.series || {}).status === 200,
        { marker: w.costSeriesCode, status: (routes.series || {}).status });
      record("CS-REFUSAL-the-edits-code-is-the-client-s-own-single-name",
        w.costEditsCode === "COST_EDITS_NOT_BOUND", { marker: w.costEditsCode });
      record("CS-REFUSAL-the-edits-frame-carries-that-code-and-no-other",
        read.sections?.edits?.state === "blocked"
          && JSON.stringify(read.sections?.edits?.code || read.sections?.edits?.error?.code || "")
            .includes("COST_EDITS_NOT_BOUND"),
        { frame: read.sections?.edits });
      record("CS-REFUSAL-the-omitted-figures-are-stated-in-words-not-drawn",
        read.dom.refusalMonos.join(" ").includes(String(read.templates["eng.csCurveNote"])),
        read.dom.refusalMonos);
      record("CS-REFUSAL-no-refusal-this-leg-cannot-name-appeared",
        Object.values(routes).every((route) => route.status === 200 || route.refusal !== null),
        Object.entries(routes).filter(([, r]) => r.status !== 200));
      record("CS-REFUSAL-the-limitations-are-the-route-s-sentences-not-this-file-s",
        read.dom.seriesLimits.every((line) => String(line).length > 20)
          && !read.dom.seriesLimits.some((line) => /TODO|placeholder/i.test(line)), read.dom.seriesLimits);
    });

    await scenario("CS-WRITE", "the tab offers one write affordance and it answers from the client", async () => {
      const read = observed.paint;
      const T = read.templates;
      const before = await snap(page);
      requests.length = 0;
      await page.click('[data-action="cost-write-blocked"]');
      /* `blockedWrite("eng.csWritesTitle")` is the shipped handler (app.js:2560) and it opens the shared dialog
         (app.js:1011 -> openDialog, app.js:412), so the claim to test is that the notice is a read-only notice:
         the dictionary's own sentence, the platform's two standing clauses, and no field to type into. */
      const opened = await page.waitFor(`(() => { const el = document.querySelector("#dialog-root .dialog.is-open");
        return Boolean(el) && el.textContent.replace(/\\s+/g, " ").indexOf(${JSON.stringify(flat(T["eng.csWritesTitle"]))}) >= 0; })()`,
        "the blocked-write dialog names the unbound cost surface", 20000).catch(() => false);
      const dialog = await page.evaluate(`(() => { const el = document.querySelector("#dialog-root .dialog.is-open");
        return el ? { title: (el.querySelector("#dialog-title") || {}).textContent?.trim() ?? null,
          body: el.textContent.replace(/\\s+/g, " ").trim(),
          inputs: el.querySelectorAll("input, textarea, select").length,
          confirm: (el.querySelector('[data-action="dialog-confirm"]') || {}).textContent?.trim() ?? null,
          cancel: Boolean(el.querySelector('[data-action="dialog-cancel"]')) } : null; })()`);
      observed.write_dialog = { opened, dialog, sent: requests.map((e) => [e.method, pathOfUrl(e.url)]) };
      record("CS-WRITE-the-bound-tab-offers-the-cost-affordance",
        (read.dom.actions || []).includes("cost-write-blocked"), read.dom.actions);
      record("CS-WRITE-the-affordance-opens-a-notice-not-an-editor",
        opened === true && dialog?.title === flat(T["eng.csWritesTitle"]) && (dialog?.inputs ?? 1) === 0, dialog);
      record("CS-WRITE-the-notice-is-the-shared-read-only-wording",
        Boolean(dialog) && dialog.body.includes(flat(T["eng.editDisabled"]))
          && dialog.body.includes(flat(T["eng.pasteBlocked"])), dialog?.body?.slice(0, 300));
      record("CS-WRITE-the-affordance-answered-from-the-client-with-no-request",
        requests.filter((entry) => isApi(entry)).length === 0, requests.slice(0, 4));
      await page.click('#dialog-root [data-action="dialog-confirm"]');
      const closed = await page.waitFor(`(() => !document.querySelector("#dialog-root .dialog.is-open"))()`,
        "the notice dismisses", 10000).catch(() => false);
      const after = await snap(page);
      record("CS-WRITE-the-notice-dismisses-and-the-figures-stand",
        closed === true && JSON.stringify(after.attrs) === JSON.stringify(before.attrs)
          && after.rollups === before.rollups && after.rollups > 0,
        { closed, rollups: [before.rollups, after.rollups],
          drift: WRAPPER_KEYS.filter((k) => after.attrs?.[k] !== before.attrs?.[k])
            .map((k) => [k, after.attrs?.[k], before.attrs?.[k]]) });
      record("CS-WRITE-no-input-control-anywhere-on-the-bound-surface",
        (observed.paint.dom || {}).writeControls === 0, (observed.paint.dom || {}).writeControls);
      record("CS-WRITE-the-export-button-is-the-shell-s-own-and-answers-locally",
        (observed.paint.dom.actions || []).includes("export")
          && (observed.paint.dom.actions || []).filter((a) => /edit|save|add|delete/.test(a)).length === 0,
        observed.paint.dom.actions);
      record("CS-WRITE-the-served-shape-of-the-session-has-no-write-address",
        sessionRequests.slice(tabLedgerFrom).filter((entry) => entry.method === "POST")
          .map((entry) => pathOfUrl(entry.url)).every((p) => POST_ADDRESSES.some((q) => p.endsWith(q))),
        sessionRequests.slice(tabLedgerFrom).filter((entry) => entry.method !== "GET")
          .map((entry) => [entry.method, pathOfUrl(entry.url)]));
    });

    await scenario("CS-NAV", "the chip counts the read, and the still-sample tabs beside it stay sample", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const chips = read.dom.navChips || [];
      const costs = chips.find((c) => c.href === "#/engineering/costs");
      record("CS-NAV-the-costs-chip-is-current", Boolean(costs) && costs.current === true, chips);
      record("CS-NAV-the-chip-counts-the-rollup-rows-the-read-answered",
        Boolean(costs) && String(costs.count) === fmt(fold.census.rollups)
          && read.dom.costChipCount === fmt(fold.census.rollups),
        { chip: costs && costs.count, harvested: read.dom.costChipCount, rollups: fold.census.rollups });
      /* `ENG_TABS` (screens-eng.js:17-28) is the authority for which tabs exist; a bound tab counts its own read
         only while that read is ready (screens-eng.js:92-102), so the six bound tabs this session never opened
         carry no number, and the three sample tabs never carry one. */
      const bound = chips.filter((c) => ["#/engineering/gantt", "#/engineering/wbs", "#/engineering/activities",
        "#/engineering/resources", "#/engineering/relationships", "#/engineering/calendars"].includes(c.href));
      record("CS-NAV-a-bound-tab-this-session-never-opened-prints-no-number",
        bound.length === 6 && bound.every((c) => c.count === null), bound.map((c) => [c.href, c.count]));
      const sample = chips.filter((c) => ["#/engineering/progress", "#/engineering/baselines",
        "#/engineering/reports"].includes(c.href));
      record("CS-NAV-every-still-sample-tab-has-no-count",
        sample.length === 3 && sample.every((c) => c.count === null), sample.map((c) => [c.href, c.count]));
      record("CS-NAV-the-ten-tabs-are-the-shell-s-own-list",
        chips.length === 10 && chips.filter((c) => c.current).length === 1,
        chips.map((c) => [c.href, c.current, c.count]));
      record("CS-NAV-the-shell-offers-retry-and-export-only",
        read.dom.actions.filter((a) => a !== "source-retry" && a !== "cost-write-blocked" && a !== "export").length === 0,
        read.dom.actions);
      requests.length = 0;
      await page.evaluate(`location.hash = "#/engineering/progress"`);
      const onSample = await page.waitFor(`(() => document.querySelectorAll(".detail-table tbody tr").length > 0
        && !document.querySelector("[data-cost-served]"))()`, "the progress tab paints instead", PAINT_WAIT)
        .catch(() => false);
      const sampleTab = await page.evaluate(`(() => {
        return { hash: location.hash, cells: document.querySelectorAll(".detail-table tbody tr").length,
          served: Boolean(document.querySelector("[data-cost-served]")),
          actions: Array.from(document.querySelectorAll(".eng-workspace [data-action]")).map((n) => n.dataset.action) };
      })()`);
      observed.sample_tab = { onSample, sampleTab, sent: requests.map((e) => [e.method, pathOfUrl(e.url)]) };
      record("CS-NAV-the-still-sample-tab-paints-its-own-markers",
        onSample === true && sampleTab.cells > 0 && !sampleTab.served, sampleTab);
      record("CS-NAV-the-still-sample-tab-claims-no-cost-read",
        sampleTab.actions.filter((a) => ["source-retry", "cost-write-blocked"].includes(a)).length === 0
          && sampleTab.actions.filter((a) => /cost/.test(a)).length === 0, sampleTab.actions);
      requests.length = 0;
      await page.evaluate(`location.hash = "#/engineering/costs"`);
      const back = await page.waitFor(`(() => { const el = document.querySelector("[data-cost-served]");
        return Boolean(el) && el.getAttribute("data-cost-rollups")
          === ${JSON.stringify(read.dom.wrapper.costRollups)}; })()`,
        "the served figures come back", PAINT_WAIT).catch(() => false);
      const returned = await snap(page);
      record("CS-NAV-leaving-and-returning-asks-the-platform-nothing",
        requests.filter((entry) => isApi(entry)).length === 0, requests.slice(0, 4));
      record("CS-NAV-the-tab-returns-with-the-read-s-own-figures",
        back === true && JSON.stringify(returned.attrs) === JSON.stringify(read.dom.wrapper)
          && returned.rollups === read.dom.rowCount.rollups,
        { rollups: [returned.rollups, read.dom.rowCount.rollups],
          drift: WRAPPER_KEYS.filter((k) => returned.attrs?.[k] !== read.dom.wrapper?.[k])
            .map((k) => [k, returned.attrs?.[k], read.dom.wrapper?.[k]]) });
    });

    await scenario("CS-RETRY", "the retry re-reads the same eight addresses and prints the same figures", async () => {
      requests.length = 0;
      const before = await snap(page);
      await page.click('[data-action="source-retry"]');
      const settled = await page.waitFor(
        `(() => { const w = document.querySelector("[data-cost-served]");
          return Boolean(w) && !document.querySelector("[data-cost-served] .skeleton"); })()`,
        "the retry repaints the figures", PAINT_WAIT);
      const after = await snap(page);
      const retryPaths = requests.filter(isApi).map((e) => `${e.method} ${pathOfUrl(e.url)}`).sort();
      const want = LOAD_READS.map(([, m, p]) => `${m} /api/projects/${encodeURIComponent(target)}${p}`).sort();
      observed.retry_requests = retryPaths;
      record("CS-RETRY-the-retry-completed", settled === true, { settled });
      record("CS-RETRY-the-retry-asked-the-same-eight-addresses", JSON.stringify(retryPaths) === JSON.stringify(want),
        { asked: retryPaths, want });
      record("CS-RETRY-the-figures-did-not-change", JSON.stringify(before.attrs) === JSON.stringify(after.attrs),
        Object.entries(before.attrs || {}).filter(([k, v]) => String(v) !== String(after.attrs?.[k])).slice(0, 6));
      record("CS-RETRY-the-rows-were-re-painted-not-cached", after.rollups === before.rollups && after.rollups > 0,
        { before: before.rollups, after: after.rollups });
      record("CS-RETRY-the-retry-sent-nothing-but-the-two-declared-posts",
        requests.filter((e) => e.method === "POST").map((e) => pathOfUrl(e.url))
          .every((p) => POST_ADDRESSES.some((q) => p.endsWith(q))),
        requests.filter((e) => e.method !== "GET").map((e) => [e.method, pathOfUrl(e.url)]));
      record("CS-RETRY-the-retry-threw-nothing", exceptions.length === 0, exceptions.slice(0, 3));
    });

    await scenario("CS-SAMPLE", "none of the authored cost surface survives on the bound tab", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const page = read.dom.pageText;
      /* An authored literal is only a survival if the reads did not answer the same characters: the sample screen
         typed `0.98` as a CPI, and the earned-value envelope answers a CPI that begins with those two digits.
         The strings the payloads produced are listed here so the exemption is visible in the row's own evidence. */
      const served = [Object.values(fold.snapshot || {}), Object.values(fold.census || {}), fold.limitations,
        Object.values(fold.categories || {}), (fold.seriesRows || []).map((r) => r.periodId)].flat()
        .map((v) => String(v ?? "")).filter((s) => s.length > 2);
      /* The document's own text is not the tab's figures. The precision note quotes the prototype's `0.98` and
         `0.96` on purpose - that sentence is the negative the card exists to state - so a survival is a literal that
         reaches something the tab *prints*: a wrapper marker, a chip, a table cell or a badge. */
      const cells = [];
      for (const rows of [read.dom.rollupRows, read.dom.accountRows, read.dom.expenseRows, read.dom.actualRows,
        read.dom.periodRows, read.dom.seriesRows]) {
        for (const r of rows || []) cells.push(...(r.cells || []), ...(r.numCells || []), ...(r.badges || []));
      }
      const printed = [...Object.values(read.dom.wrapper || {}),
        ...read.dom.chips.map((c) => c.value), ...read.dom.badges, ...cells].map((v) => String(v ?? ""));
      const hits = AUTHORED_FIGURES.filter((literal) => printed.some((p) => p.includes(literal))
        && !served.some((s) => s.includes(literal)));
      record("CS-SAMPLE-no-authored-figure-the-reads-did-not-also-answer", hits.length === 0,
        { hits, printed: printed.length, served: served.length });
      const notes = [...(read.dom.precisionNotes || []), ...(read.dom.inputNotes || [])].join(" ");
      const idx = AUTHORED_FIGURES.filter((f) => /^0\.\d\d$/.test(f));
      record("CS-SAMPLE-the-prototype-indices-appear-only-as-the-negative-they-are-named",
        idx.length === 2 && idx.every((f) => notes.includes("`" + f + "`"))
          && !read.dom.chips.some((c) => idx.includes(String(c.value || "").trim()))
          && !idx.some((f) => printed.includes(f)), { note: notes.slice(0, 200), idx });
      record("CS-SAMPLE-the-renderCosts-function-is-not-what-painted",
        Boolean(read.dom.wrapper) && read.resolver.synthetic === false, { wrapper: Boolean(read.dom.wrapper) });
      record("CS-SAMPLE-the-legacy-toolbar-entry-is-gone",
        read.dom.actions.filter((a) => a === "costs-accounts").length === 0, read.dom.actions);
      record("CS-SAMPLE-no-svg-curve-or-bar-was-left-on-the-tab",
        read.dom.curveNodes === 0 && read.dom.charts === 0,
        { curveNodes: read.dom.curveNodes, charts: read.dom.charts });
      record("CS-SAMPLE-the-currency-is-the-read-s-and-not-the-header-s",
        String(read.dom.wrapper.costCurrency || "") !== "" && read.dom.refusalMonos.join(" ").length > 0,
        { served: read.dom.wrapper.costCurrency });
      record("CS-SAMPLE-the-data-module-does-not-decide-a-printed-figure",
        read.resolver.reads && Object.values(read.resolver.reads).every((v) => Number.isInteger(v) && v >= 100
          && v < 600)
          && !Object.values(read.dom.wrapper || {}).some((v) => /^\d*\.\d+$/.test(String(v))
            && Object.values(read.resolver.reads).includes(Number(String(v).split(".")[0]))),
        read.resolver.reads);
    });

    await scenario("CS-RELOAD", "a fresh document asks the eight reads again and re-answers the same figures", async () => {
      const before = await snap(page);
      requests.length = 0;
      apiFailures.length = 0;
      const seed = Math.random().toString(36).slice(2);
      observed.reload_seed = seed;
      await page.navigate(`${baseUrl}/identity/workbench?project=${encodeURIComponent(target)}&r=${seed}`,
        "[data-cubi-context]", "identity shell reload");
      await page.waitFor(
        `(() => { const c = window.__CUBI_IDENTITY__; return Boolean(c) && c.environment === "workbench"; })()`,
        "the shell comes back", PAINT_WAIT);
      await page.evaluate(`location.hash = "#/engineering/costs"`);
      const back = await page.waitFor(
        `(() => { const w = document.querySelector("[data-cost-served]");
          return Boolean(w) && w.dataset.costRollups !== undefined
            && document.querySelectorAll("[data-cost-rollup-row]").length > 0; })()`,
        "the figures come back", PAINT_WAIT);
      const after = await snap(page);
      const reloadPaths = [...new Set(requests.filter(isTabRead)
        .map((e) => `${e.method} ${pathOfUrl(e.url)}`))].sort();
      observed.reload_reads = reloadPaths;
      record("CS-RELOAD-the-tab-came-back", back === true && Boolean(after.attrs), { back });
      record("CS-RELOAD-the-document-asked-the-eight-addresses-again",
        JSON.stringify(reloadPaths) === JSON.stringify(LOAD_READS
          .map(([, m, p]) => `${m} /api/projects/${encodeURIComponent(target)}${p}`).sort()),
        { asked: reloadPaths });
      record("CS-RELOAD-the-answers-are-the-same-figures",
        JSON.stringify(before.attrs) === JSON.stringify(after.attrs),
        Object.entries(before.attrs || {}).filter(([k, v]) => String(v) !== String(after.attrs?.[k])).slice(0, 6));
      record("CS-RELOAD-nothing-failed-on-the-way-back",
        apiFailures.filter((row) => !CLAIMED_REFUSALS.some((p) => pathOfUrl(row.url).endsWith(p))).length === 0,
        apiFailures.map((row) => [row.status, pathOfUrl(row.url)]).slice(0, 6));
    });

    await scenario("CS-CLEAN", "the tab wrote nothing, asked for nothing it cannot name, and invented no figure", async () => {
      const tab = tabRequests(sessionRequests, tabLedgerFrom);
      const methods = [...new Set(tab.map((entry) => entry.method))].sort();
      observed.session_paths = [...new Set(tab.map((entry) => pathOfUrl(entry.url)))].sort();
      observed.session_queries = [...new Set(tab.filter((entry) => queryOfUrl(entry.url) !== "")
        .map((entry) => `${pathOfUrl(entry.url)}${queryOfUrl(entry.url)}`))].sort();
      record("CS-CLEAN-the-tab-s-own-traffic-is-get-plus-the-two-declared-post-reads",
        methods.join("+") === "GET+POST", methods);
      record("CS-CLEAN-every-post-was-a-declared-read-boundary",
        tab.filter((entry) => entry.method === "POST")
          .every((entry) => POST_ADDRESSES.some((p) => pathOfUrl(entry.url).endsWith(p))),
        tab.filter((entry) => entry.method === "POST").map((entry) => pathOfUrl(entry.url)));
      record("CS-CLEAN-the-tab-named-every-address-it-asked-for",
        tab.every((entry) => isTabRead(entry) || isShellRead(entry)),
        [...new Set(tab.filter((entry) => !isTabRead(entry) && !isShellRead(entry))
          .map((entry) => `${entry.method} ${pathOfUrl(entry.url)}`))]);
      record("CS-CLEAN-only-the-shell-s-people-read-carried-a-query-string",
        observed.session_queries.every((q) => q === "/api/enterprise/users?limit=200"), observed.session_queries);
      record("CS-CLEAN-the-project-revision-the-tab-reported-is-the-scope-s-own",
        String(observed.paint.dom.wrapper.costScopeRev || "") === String(observed.routes_revisions?.before),
        { marker: observed.paint.dom.wrapper.costScopeRev, bracket: observed.routes_revisions });
      record("CS-CLEAN-the-bracket-closed-equal-across-the-tab-s-own-navigation",
        observed.routes_revisions && observed.routes_revisions.before === observed.routes_revisions.after,
        observed.routes_revisions);
      const unclaimed = sessionFailures.filter((row) => !CLAIMED_REFUSALS.some((p) => pathOfUrl(row.url)
        .endsWith(p)) && !SHELL_REFUSALS.some(([p, s]) => pathOfUrl(row.url).endsWith(p)
        && Number(row.status) === s));
      record("CS-CLEAN-no-failed-answer-went-unclaimed", unclaimed.length === 0,
        unclaimed.map((row) => [row.status, pathOfUrl(row.url)]).slice(0, 6));
      record("CS-CLEAN-every-named-refusal-was-indeed-answered",
        SHELL_REFUSALS.every(([p, s]) => sessionFailures.some((row) => pathOfUrl(row.url).endsWith(p)
          && Number(row.status) === s))
          && CLAIMED_REFUSALS.every((p) => sessionFailures.some((row) => pathOfUrl(row.url).endsWith(p))),
        { failures: [...new Set(sessionFailures.map((row) => `${row.status} ${pathOfUrl(row.url)}`))].slice(0, 8) });
      record("CS-CLEAN-the-session-threw-nothing", exceptions.length === 0, exceptions.slice(0, 3));
      record("CS-CLEAN-the-session-logged-no-console-error", consoleErrors.length === 0, consoleErrors.slice(0, 3));
    });
  } finally {
    try {
      const still = await page.evaluate(`(() => {
        const w = document.querySelector("[data-cost-served]");
        return w ? { rollups: document.querySelectorAll("[data-cost-rollup-row]").length,
          accounts: document.querySelectorAll("[data-cost-account-row]").length } : null;
      })()`).catch(() => null);
      observed.returned = still;
    } catch {
      observed.returned = null;
    }
    if (chrome) {
      try {
        await chrome.stop();
      } catch (error) {
        log(`browser teardown: ${error instanceof Error ? error.message : error}`);
      }
    }
    if (witness) await witness.stop();
  }

  const report = {
    harness: "identity-costs-served",
    started_at: startedAt,
    head,
    gitHead: head,
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head,
    preview: baseUrl,
    project: target,
    target_rule: observed.target_rule,
    entry_probe: observed.entry_probe,
    routes: observed.routes,
    routes_request: observed.routes_request,
    routes_revisions: observed.routes_revisions,
    entered: observed.entered,
    paint_census: observed.paint_census,
    retry_requests: observed.retry_requests,
    reload_seed: observed.reload_seed,
    reload_reads: observed.reload_reads,
    write_dialog: observed.write_dialog,
    session_paths: observed.session_paths,
    session_queries: observed.session_queries,
    load_paths: (loadCensus || []).map((entry) => [entry.method, entry.path, entry.query]),
    shell_load_paths: shellNoise(requests),
    shell_failures: apiFailures.filter((row) => !isApi(row)).map((row) => [row.status, pathOfUrl(row.url)]),
    exceptions,
    console_errors: consoleErrors,
    api_failures: apiFailures,
    checks,
  };
  report.total_checks = checks.length;
  report.passed_checks = checks.filter((row) => row.status === "pass").length;
  stampWitnessReport(report, scenarios);
  const json = JSON.stringify(report, null, 2);
  writeFileSync(join(outDir, "identity-costs-served.json"), `${json}\n`);
  log(`report: ${join(outDir, "identity-costs-served.json")} (${report.passed_checks}/${report.total_checks} checks, verdict ${report.status})`);
  console.log(`COSTS_SERVED_WITNESS ${report.status} checks=${report.passed_checks}/${report.total_checks} scenarios=${scenarios.length}`);
  if (report.status !== "passed") process.exitCode = 1;
}

main().catch((error) => {
  console.log(`COSTS_SERVED_WITNESS aborted: ${error instanceof Error ? error.stack : String(error)}`);
  process.exitCode = 1;
});
