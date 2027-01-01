/**
 * The served relationship network, witnessed on a served runtime (identity line, map item 26).
 *
 * Why this harness exists. The bound tab makes two kinds of claim at once. It claims what the platform answers -
 * five GETs, of which one answers with a refusal - and it claims what the tab does with those answers: one row
 * per edge in the read's own order, each end resolved against the activity master and flagged when the master
 * did not answer it, the lag printed as the route's own decimal string with the unit that string arrived in, and
 * an integrity census (repeated ids, repeated triples, multi-type pairs, self-loops, a cycle walk) computed over
 * the edges rather than asserted beside them. Every one of those was an invention on the sample surface this unit
 * replaced: `data.js:204-221` authored sixteen links, the drawer offered a type `<select>` naming all four codes
 * and an integer lag input with no unit beside it, and six rows carried a `critical` literal no read answers. A
 * fixture can be written to say anything about the served replacement, and this tab's figures are the kind a
 * fixture gets wrong quietly: an unpainted edge counted as painted, a lag string rewritten through `Number` so
 * `"0"` becomes `0`, a code typed into the document instead of read from the route. So each figure below is taken
 * in one page, in one session: the five routes' JSON, read with the visitor's cookie; the shipped resolver's
 * state, from the module instance the screen imported; and the painted table with every row attribute.
 *
 * The one claim only this leg can make. The tab prints a refusal code in place of a critical path, and its gaps
 * card says plainly that no edge is coloured critical. A fixture can assert that sentence forever without the
 * platform noticing. On a served runtime `GET …/p6/schedule/snapshots` answers 405 with its own `code`,
 * `message_key` and `retryable`, `GET …/p6/relationships/lag-calendar` answers 200 with an empty register on
 * every project in the register, and `lag_value` arrives as a string of `"0"` and `"1"` only. This leg compares
 * those answered figures against what the card prints, so if a future runtime ever answers a critical path or a
 * non-zero lag, the leg reports the disagreement rather than letting the tab keep claiming a refusal it did not
 * receive. It also holds the route to what the filter select implies: `?predecessor_id=` and `?page_size=1` were
 * measured answering all 238 edges, so the select must narrow the read's own rows and cost no request.
 *
 * What it refuses to accept. A painted row the edges read did not answer, or a row attribute that differs from
 * the payload's member; a lag printed through a numeric rewrite; a unit the read did not carry; an endpoint name
 * the master did not answer; a census, integrity, lag-histogram or override figure the payload cannot reproduce;
 * a refusal code this file typed instead of read; the authored sixteen links anywhere in the document; the
 * sample screen's add/remove affordances or its unitless lag input; a filter, a write attempt or a round trip
 * that costs a read; a retry that reads a different set than the load did; anything but GET anywhere in the
 * session; and a live label on the still-sample tab beside it.
 *
 * Why it is its own file. `identity-resources-pool.mjs`, `identity-activities-tab.mjs`, `identity-wbs-tree.mjs`
 * and `identity-gantt-served.mjs` are the pattern: the surface belongs to a tab rather than to a journey, and
 * `preview-e2e.mjs` is carried by more than one identity branch at once. Like those legs, this one is not wired
 * into CI; it is run against a booted preview and its json is the record.
 *
 * Deliberate limits. No write is sent: the relationship family answers POST, PATCH and DELETE behind
 * `PROJECT_WRITE` and an `expected_revision`, and this leg has no authorization to create an edge, so the write
 * claim here is narrower than the routes - it is that the bound tab offers no control that reaches them, and
 * that the one affordance it does offer (`rel-write-blocked`) answers from the client. The English sentences are
 * matched against the shipped dictionary's own templates, fetched from `i18n.js` inside the page, because the leg
 * boots in `en` and the Persian half of the same claims is pinned in the fixture test. `CUBI_PREVIEW_URL` still
 * wins over a booted preview. The paint wait is the 90 s the identity legs measured on this runtime.
 */

import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const EDGE_CONTRACT = "p6-relationship-api.v1";
const LAG_CONTRACT = "p6-relationship-lag-api.v1";
const ACTIVITY_CONTRACT = "p6-activity-master-api.v1";
const SETTINGS_CONTRACT = "p6-project-schedule-settings-api.v1";
/* The member set one relationship record arrived with on the measured runtime (`D:/Temp/u27/probe-rel.log`,
   `first_row.relKeys` for every project the register names). Sorted so the comparison below is about which
   members a row carries, not about the order `Object.keys` happened to enumerate them in. */
const MEASURED_EDGE_MEMBERS = ["lag_unit", "lag_value", "predecessor_id", "record_revision",
  "relationship_id", "relationship_type", "successor_id"].sort().join("+");

/** The twenty-nine markers the served wrapper declares, in the order `screens-core.js:2184-2201` writes them.
 *  The boot harvest projects the dataset through this list and so does each round-trip harvest: a full
 *  `Object.assign({}, dataset)` compared against a whitelist of the same wrapper differs by key order alone,
 *  which is enough to make two identical networks read as a disagreement. */
const WRAPPER_KEYS = ["relEdges", "relPainted", "relUnpainted", "relShown", "relActivities", "relEndpoints",
  "relMissingPred", "relMissingSucc", "relDistinctIds", "relDupIds", "relDupTriples", "relDupPairs",
  "relSelfLoops", "relCyclic", "relLagZero", "relLagNonzero", "relLagNull", "relLagNegative", "relLagDistinct",
  "relLagMin", "relLagMax", "relLagUnits", "relOverrides", "relSf", "relCriticalCode", "relEditsCode",
  "relContract", "relLagContract", "revDistinct"];

/** The five reads the load issues (`source.js` `runRelationships`), restated so a wider or narrower load is a
 *  disagreement this leg reports rather than absorbs. The contracts are what each route answered at this cut;
 *  the snapshot address answers a refusal, so it names none. */
const LOAD_READS = [
  ["edges", "/p6/relationships", EDGE_CONTRACT],
  ["overrides", "/p6/relationships/lag-calendar", LAG_CONTRACT],
  ["activities", "/p6/activities", ACTIVITY_CONTRACT],
  ["settings", "/p6/schedule/settings", SETTINGS_CONTRACT],
  ["cpm", "/p6/schedule/snapshots", null],
];

/** The seven `schedule_options` members the calendar card lists as criticality configuration — the same list the
 *  Gantt tab reads, because `ganttSettingsRecord` is reused rather than re-derived. */
const CRITICALITY_SETTINGS = ["critical_activity_float_threshold", "critical_activity_path_type",
  "compute_total_float_type", "multiple_float_paths_enabled", "maximum_multiple_float_paths",
  "make_open_ended_activities_critical", "preserve_scheduled_early_and_late_dates"];

/** The four codes the filter select names. Measured, the read answered FS, SS and FF and never SF on any of the
 *  five register projects, so a zero beside an option is a fact about the read rather than a page still loading —
 *  and the option list staying four-wide is what makes that zero an honest one. */
const RL_TYPES = ["FS", "SS", "FF", "SF"];

/** The four figures the gaps card says are not drawn. They are held as dictionary keys rather than typed English,
 *  so a renamed row is still caught by the same check and a fifth drawn figure is still a disagreement: the sample
 *  surface showing through would paint, not name. */
const NOT_DRAWN = ["eng.rlGapCriticalField", "eng.rlGapWritesField", "eng.rlGapOverrideField", "eng.rlGapPageField"];

/** 405 on the snapshot address is the answer the tab's whole "no critical path" claim rests on, so it is expected
 *  here and counted apart from an unclaimed refusal. */
const CLAIMED = ["/p6/schedule/snapshots"];

/** Dictionary templates the leg fills and matches, taken from the shipped bundle rather than retyped here. */
const TEMPLATE_KEYS = ["eng.rlTitle", "eng.rlBoundSub", "eng.rlHelpRef", "eng.rlFilterLabel", "eng.rlFilterAll",
  "eng.rlFilterNote", "eng.rlNetworkCard", "eng.rlNetworkEmpty", "eng.rlColId", "eng.rlColPred",
  "eng.rlColPredName", "eng.rlColSucc", "eng.rlColSuccName", "eng.rlColLag", "eng.rlEndAbsent", "eng.rlCensus",
  "eng.rlIntegrity", "eng.rlCyclicYes", "eng.rlCyclicNo", "eng.rlEndpointsCard", "eng.rlEndpointsEmpty",
  "eng.rlMasterField", "eng.rlRowsWord", "eng.rlJoinedField", "eng.rlOfEdges", "eng.rlAbsentField",
  "eng.rlNoneAbsent", "eng.rlPredWord", "eng.rlSuccWord", "eng.rlFanField", "eng.rlEndpointsNote",
  "eng.rlLagCard", "eng.rlLagEmpty", "eng.rlLagHistField", "eng.rlLagZeroField", "eng.rlLagNonZeroField",
  "eng.rlLagNullField", "eng.rlLagExtentField", "eng.rlLagUnitField", "eng.rlLagSameRead", "eng.rlLagNegative",
  "eng.rlOverrideCard", "eng.rlOverrideEmpty", "eng.rlOverrideCountField", "eng.rlOverrideJoinField",
  "eng.rlOverrideOptionsField", "eng.rlCalendarCard", "eng.rlCalendarEmpty", "eng.rlOptionsField",
  "eng.rlCalendarNote", "eng.rlRefusalsCard", "eng.rlCriticalCard", "eng.rlCriticalNote", "eng.rlEditsCard",
  "eng.rlEditsNote", "eng.rlGapsCard", "eng.rlGapCriticalField", "eng.rlGapWritesField",
  "eng.rlGapOverrideField", "eng.rlGapPageField", "eng.rlGapCritical", "eng.rlGapWrites", "eng.rlGapSF",
  "eng.rlGapNoPage", "eng.rlReadsNote", "eng.rlWritesTitle", "eng.gtNoValue", "eng.gtReadOnly", "eng.gtRevField",
  "eng.gtCalendarField", "eng.gtDataDateField", "eng.gtRefusalNote", "eng.gtSentNote", "eng.gtNoContract",
  "eng.gtScopeRevField", "eng.gtNotDrawn", "eng.type", "state.retry", "state.blocked", "eng.addRelationship",
  "eng.tabRelationships", "eng.editDisabled", "common.close", "eng.wbsUsageNote",
  /* The two sentences the sample drawer printed for an edge's two ends. They are read here only so RL-SAMPLE can
     prove the bound table carries neither of them. */
  "eng.predecessorId", "eng.successorId"];

const PAINT_WAIT = 90000;

const startedAt = new Date().toISOString();
const checks = [];
const scenarios = [];
const requests = [];
/* The same two ledgers kept across every reset: `requests` is what the last step did, these are what the whole
   session did, which is the only honest basis for a claim like "nothing but GET was ever sent". */
const sessionRequests = [];
const sessionFailures = [];
/* The tab's own load census, frozen the moment the document paints. Every probe below is taken before it, so
   "what this screen asked for on load" is a claim about the load rather than about this file's curiosity. */
let loadCensus = null;
/* Where the tab's own traffic begins inside the whole-session ledger. The leg's entry probe reads every project
   the register names — on purpose, and before the screen exists — so the project-scope claims in RL-CLEAN are
   measured from the navigation that opened the tab rather than from the start of the session. */
let tabLedgerFrom = 0;
const apiFailures = [];
const exceptions = [];
const consoleErrors = [];

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const outDir = artifactsDir;

function log(line) {
  console.log(`[relationships-served] ${line}`);
}

/* A diagnosis reads the report, not the console, so a row keeps enough of the printed sentence to compare against
   the fold's own. The gantt leg learned this the hard way: a 220-character brief hid the tail of the census
   lines, which is exactly where the printed sentence and the derived one differ. */
function brief(value, max = 220) {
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

/** The page's own number formatting, so an expected sentence cannot differ from a printed one by a separator. */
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
const digits = (value) => (value == null || value === "" ? null : Number(String(value).replace(/[^0-9.-]/g, "")));
const txt = (value) => (value == null || value === "" ? null : String(value));
const pathOfUrl = (url) => { try { return new URL(url).pathname; } catch { return String(url); } };
const queryOfUrl = (url) => { const i = String(url).indexOf("?"); return i < 0 ? "" : String(url).slice(i); };
const isP6 = (entry) => pathOfUrl(entry && entry.url).includes("/p6/");
const p6Reads = (ledger) => (ledger || []).filter(isP6);
const p6Pairs = (ledger) => p6Reads(ledger).map((entry) => [entry.method, pathOfUrl(entry.url)]);
const shellNoise = (ledger) => (ledger || []).filter((entry) => !isP6(entry))
  .map((entry) => [entry.method, pathOfUrl(entry.url)]);

/**
 * One read of everything the bound tab claims, taken in the page so the three witnesses cannot be from different
 * loads: the five routes' JSON, the resolver's own state, and the painted table with every row attribute.
 */
async function readNet(page, projectId) {
  return page.evaluate(`(async () => {
    const grab = async (path) => {
      const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
      let body = null;
      try { body = await response.json(); } catch { body = null; }
      return { status: response.status, body };
    };
    const pid = ${JSON.stringify(projectId)};
    const base = "/api/projects/" + encodeURIComponent(pid);
    const [edges, overrides, activities, settings, cpm] = await Promise.all([
      grab(base + "/p6/relationships"),
      grab(base + "/p6/relationships/lag-calendar"),
      grab(base + "/p6/activities"),
      grab(base + "/p6/schedule/settings"),
      grab(base + "/p6/schedule/snapshots"),
    ]);

    /* The module this tab replaced, read from the bundle rather than recounted here: the note the critical card
       prints names how many of the authored rows wore a badge, and that figure has to come from the shipped data
       module for the sentence to be a claim about the product instead of a number typed into this file. */
    const sample = await import("/identity/assets/js/data.js")
      .then((m) => ({ links: (m.links || []).map((l) => [l.from, l.to, l.type]),
        critical: (m.links || []).filter((l) => l && l.critical === true).length,
        activities: (m.activities || []).map((a) => String(a.id)) }))
      .catch(() => ({ links: [], critical: null, activities: [] }));
    const i18n = await import("/identity/assets/js/i18n.js");
    const mod = await import("/identity/assets/js/source.js");
    const state = mod.relationshipsState();
    const view = mod.relationshipsView() || {};

    const text = (sel) => { const el = document.querySelector(sel); return el ? el.textContent.replace(/\\s+/g, " ").trim() : ""; };
    /* A card body is not one string: the shipped facts() helper paints a label element and a value element side by
       side, and the gap the reader sees between "Edges the read answered" and "238" is CSS, not a character in the
       text. Read raw, the pair arrives glued, so each fact is harvested as a label/value pair with one space at
       every element edge. Single-element sentences (the census and the integrity lines) keep the raw harvest. */
    const spaced = (node) => {
      let line = "";
      for (const child of node.childNodes) {
        if (child.nodeType === 3) line += child.nodeValue;
        else if (child.nodeType === 1) line += " " + spaced(child) + " ";
      }
      return line.replace(/\\s+/g, " ").trim();
    };
    /* Collapse the whitespace an HTML source carries, for a label that must compare against the dictionary's own
       sentence. The node side has a helper of the same name; the page cannot see it, so the harvest declares its
       own rather than reaching out of the document. */
    const flat = (value) => String(value ?? "").replace(/\\s+/g, " ").trim();
    const factsOf = (sel) => Array.from(document.querySelectorAll(sel + " .res-fact")).map((fact) => ({
      label: flat(fact.querySelector(".caps-label")?.textContent),
      value: fact.children.length > 1 ? spaced(fact.children[1]) : "",
    }));
    /* A refusal the read issued is printed as one p.mono line under the card it refuses, so each card's mono
       paragraphs are harvested apart from its facts: the refusal checks below compare those exact lines against
       the note the route's own answer would produce, rather than grepping the whole document. */
    const monosOf = (sel) => Array.from(document.querySelectorAll(sel + " p.mono")).map((el) => spaced(el));
    const notesOf = (sel) => Array.from(document.querySelectorAll(sel + " .context-note span"))
      .map((el) => spaced(el));
    const attrs = (sel, keep) => {
      const el = document.querySelector(sel);
      if (!el) return null;
      const out = {};
      for (const key of keep) out[key] = el.dataset[key] === undefined ? null : el.dataset[key];
      return out;
    };
    /* Every card harvest is scoped to the card element. The page wrapper carries census attributes whose names
       collide with two of the card markers — screens-core.js:2187 puts an endpoints count on the wrapper beside
       the endpoints card at :2255, and :2196 does the same for overrides — so a bare [data-rel-endpoints] query
       resolves to the wrapper and reads the whole page as that one card: a missing card would still count as
       mounted, and a refusal note printed under one card would be charged to its neighbours. The cardMarks figure below
       is the negative control for this scope: it fails if a marker ever matches zero or more than one card. */
    const CARD_NAMES = ["network", "endpoints", "lag", "overrides", "calendar", "refusals", "gaps", "provenance"];
    const card = (name) => (name === "provenance"
      ? "div.context-note[data-rel-provenance]" : "div.card[data-rel-" + name + "]");
    const rows = Array.from(document.querySelectorAll("tr.rl-row"));
    const rowsOut = rows.map((row) => ({
      id: row.dataset.id ?? null, type: row.dataset.type ?? null, lag: row.dataset.lag ?? null,
      lagUnit: row.dataset.lagUnit ?? null, join: row.dataset.join ?? null, rev: row.dataset.rev ?? null,
      cells: Array.from(row.children).map((td) => td.textContent.replace(/\\s+/g, " ").trim()),
      absentBadges: row.querySelectorAll(".badge--warning").length,
      lagSpans: Array.from(row.querySelectorAll("td.num")).map((td) => td.textContent.replace(/\\s+/g, " ").trim()),
    }));
    const select = document.querySelector('[data-action="rel-filter"]');
    const navChip = document.querySelector('.eng-nav a[href="#/engineering/relationships"] .count');
    return {
      resolver: {
        status: state.status,
        synthetic: view.synthetic === undefined ? "absent" : view.synthetic,
        pending: view.pending === undefined ? "absent" : view.pending,
        projectId: view.projectId ?? "absent",
        contract: view.contract ?? "absent",
        lagContract: view.lagContract ?? "absent",
        activityContract: view.activityContract ?? "absent",
        settingsContract: view.settingsContract ?? "absent",
        scopeRevision: view.scopeRevision === undefined ? "absent" : view.scopeRevision,
        dataDate: view.dataDate === undefined ? "absent" : view.dataDate,
        calendar: view.calendar ?? null,
        census: view.census ?? null,
        typeCounts: view.typeCounts ?? null,
        outsideVocabulary: view.outsideVocabulary === undefined ? "absent" : view.outsideVocabulary,
        lagHist: view.lagHist ?? null,
        lagUnitCounts: view.lagUnitCounts ?? null,
        overrides: view.overrides === null ? null : (Array.isArray(view.overrides) ? view.overrides.length : "present"),
        overrideJoining: view.overrideJoining === undefined ? "absent" : view.overrideJoining,
        overrideOptions: view.overrideOptions ?? null,
        criticalityConfig: view.criticalityConfig ?? null,
        errors: view.errors ?? null,
        refused: view.refused ?? null,
        reads: view.reads ?? null,
        rowCount: (view.rows || []).length,
        rows: (view.rows || []).map((r) => ({ id: r.id, type: r.type, lag: r.lag, lagUnit: r.lagUnit,
          predecessor: r.predecessor, successor: r.successor, revision: r.revision,
          predName: r.predName, succName: r.succName, predMissing: r.predMissing, succMissing: r.succMissing,
          lagNegative: r.lagNegative, scopeRevision: r.scopeRevision })),
      },
      sections: mod.relationshipsSections() || null,
      templates: Object.fromEntries(${JSON.stringify(TEMPLATE_KEYS)}.map((k) => [k, i18n.STR.en[k] ?? null])),
      dom: {
        wrapper: attrs("[data-rel-served]", ${JSON.stringify(WRAPPER_KEYS)}),
        cards: Object.fromEntries(CARD_NAMES.map((name) => [name, Boolean(document.querySelector(card(name)))])),
        cardMarks: CARD_NAMES.map((name) => [name, document.querySelectorAll(card(name)).length]),
        cardHeads: ["network", "endpoints", "lag", "overrides", "calendar"].map((name) => {
          const el = document.querySelector(card(name) + " .card__head");
          return el ? spaced(el) : "";
        }),
        rowCount: rows.length,
        rowIds: rows.map((row) => row.dataset.id),
        rows: rowsOut,
        tableAttrs: attrs("[data-rel-table]", ["relShown"]),
        headers: Array.from(document.querySelectorAll("[data-rel-table] thead th"))
          .map((th) => th.textContent.replace(/\\s+/g, " ").trim()),
        censusText: text("[data-rel-census]"),
        integrityText: text("[data-rel-integrity]"),
        filterNotes: Array.from(document.querySelectorAll(card("network") + " p.mono.tertiary"))
          .map((el) => el.textContent.replace(/\\s+/g, " ").trim()),
        endpointFacts: factsOf(card("endpoints")),
        endpointNotes: notesOf(card("endpoints")),
        lagFacts: factsOf(card("lag")),
        lagNotes: notesOf(card("lag")),
        overrideFacts: factsOf(card("overrides")),
        overrideMonos: monosOf(card("overrides")),
        overrideBoxes: Array.from(document.querySelectorAll(card("overrides") + " .state-box"))
          .map((el) => spaced(el)),
        calendarFacts: factsOf(card("calendar")),
        calendarNotes: notesOf(card("calendar")),
        calendarMonos: monosOf(card("calendar")),
        networkMonos: monosOf(card("network")),
        endpointMonos: monosOf(card("endpoints")),
        refusalText: spaced(document.querySelector(card("refusals")) || { childNodes: [] }),
        gapFacts: factsOf(card("gaps")),
        gapNotes: notesOf(card("gaps")),
        provenanceText: (() => { const el = document.querySelector(card("provenance"));
          return el ? Array.from(el.querySelectorAll("span")).map((s) => spaced(s)).filter(Boolean) : []; })(),
        headText: (() => { const el = document.querySelector("[data-rel-served] .page-head");
          return el ? spaced(el) : ""; })(),
        toolRow: (() => { const el = document.querySelector("[data-rel-served] .page-head + .row");
          return el ? spaced(el) : ""; })(),
        filterValue: select ? select.value : null,
        filterOptions: select ? Array.from(select.options).map((o) => [o.value, o.textContent.replace(/\\s+/g, " ").trim()]) : [],
        selectedOption: select ? (() => { const o = select.selectedOptions[0]; return o ? o.textContent.replace(/\\s+/g, " ").trim() : null; })() : null,
        /* The four figures the gaps card names and the screen must not draw, counted in the bound wrapper only. */
        forbiddenNodes: document.querySelectorAll('[data-rel-served] .rel-page-table, [data-rel-served] [data-action="add-relationship"],'
          + ' [data-rel-served] [data-action="remove-relationship"], [data-rel-served] select[data-field="rel-type"],'
          + ' [data-rel-served] input[data-field="rel-lag"], [data-rel-served] .badge--critical,'
          + ' [data-rel-served] [data-critical], [data-rel-served] .pager, [data-rel-served] [data-action^="rel-page"]').length,
        criticalNodes: document.querySelectorAll('[data-rel-served] [data-critical], [data-rel-served] .badge--critical,'
          + ' [data-rel-served] [data-rel-type="critical"]').length,
        writeControls: document.querySelectorAll('[data-rel-served] input, [data-rel-served] textarea,'
          + ' [data-rel-served] select:not([data-action="rel-filter"])').length,
        actions: Array.from(document.querySelectorAll("[data-rel-served] [data-action]")).map((el) => el.dataset.action),
        fields: Array.from(document.querySelectorAll("[data-rel-served] [data-field]")).map((el) => el.dataset.field),
        hasRetry: Boolean(document.querySelector('[data-action="source-retry"]')),
        skeleton: Boolean(document.querySelector("[data-rel-served] .skeleton")),
        stateBoxes: Array.from(document.querySelectorAll("[data-rel-served] .state-box"))
          .map((el) => el.textContent.replace(/\\s+/g, " ").trim()),
        navChips: Array.from(document.querySelectorAll(".eng-nav a")).map((a) => ({
          href: a.getAttribute("href"), current: a.getAttribute("aria-current") === "page",
          count: (a.querySelector(".count") || {}).textContent?.trim() ?? null,
        })),
        relChipCount: navChip ? navChip.textContent.trim() : null,
        sampleLinks: sample.links,
        sampleCritical: sample.critical,
        sampleIds: sample.activities,
        pageText: (() => { const el = document.querySelector(".page"); return el ? spaced(el) : ""; })(),
      },
      truth: { edges, overrides, activities, settings, cpm },
    };
  })()`, { awaitPromise: true });
}

/** A lightweight re-harvest for the steps that only need to know the screen did not move. */
async function snap(page) {
  return page.evaluate(`(() => {
    const wrap = document.querySelector("[data-rel-served]");
    const pick = (el) => { const o = {}; for (const k of ${JSON.stringify(WRAPPER_KEYS)}) {
      o[k] = el.dataset[k] === undefined ? null : el.dataset[k]; } return o; };
    const select = document.querySelector('[data-action="rel-filter"]');
    return {
      hash: location.hash,
      attrs: wrap ? pick(wrap) : null,
      rows: document.querySelectorAll("tr.rl-row").length,
      shown: (document.querySelector("[data-rel-table]") || {}).dataset?.relShown ?? null,
      census: (document.querySelector("[data-rel-census]") || {}).textContent?.replace(/\\s+/g, " ").trim() ?? null,
      filterNotes: Array.from(document.querySelectorAll('div.card[data-rel-network] p.mono.tertiary'))
        .map((el) => el.textContent.replace(/\\s+/g, " ").trim()),
      filterValue: select ? select.value : null,
      rowTypes: Array.from(document.querySelectorAll("tr.rl-row")).map((r) => r.dataset.type),
      skeleton: Boolean(document.querySelector("[data-rel-served] .skeleton")),
      current: (() => { const a = document.querySelector('.eng-nav a[aria-current="page"]'); return a ? a.getAttribute("href") : null; })(),
    };
  })()`);
}

/**
 * Fold the five answers into the figures the tab claims, computed here rather than trusted from the resolver.
 * The rules are the shipped ones (`relationshipEdgeRecord`, `buildRelationshipsView`) restated over the raw
 * payload, so a disagreement is a fact about the screen rather than a tautology about the module.
 */
function recompute(read) {
  const edgeBody = (read.edges && read.edges.body) || {};
  const rows = (edgeBody.relationships || []).map((entry) => {
    const r = (entry && entry.relationship) || entry || {};
    return {
      id: r.relationship_id == null ? "" : String(r.relationship_id),
      pred: txt(r.predecessor_id), succ: txt(r.successor_id), type: txt(r.relationship_type),
      lag: r.lag_value == null ? null : String(r.lag_value), lagUnit: txt(r.lag_unit),
      rev: r.record_revision == null ? null : String(r.record_revision),
      scopeRevision: entry && entry.scope && entry.scope.project_revision != null
        ? String(entry.scope.project_revision) : null,
      lagRawType: typeof r.lag_value,
      keys: Object.keys(r).sort(),
    };
  });

  const activityBody = (read.activities && read.activities.body) || {};
  const master = (activityBody.activities || []).map((entry) => {
    const a = (entry && entry.activity) || entry || {};
    return { id: a.activity_id == null ? "" : String(a.activity_id), name: txt(a.name), status: txt(a.status) };
  });
  const byId = new Map();
  for (const a of master) if (a.id && !byId.has(a.id)) byId.set(a.id, a);

  const withJoin = rows.map((r) => ({
    ...r,
    predMissing: !r.pred || !byId.has(r.pred),
    succMissing: !r.succ || !byId.has(r.succ),
    predName: r.pred && byId.has(r.pred) ? byId.get(r.pred).name : null,
    succName: r.succ && byId.has(r.succ) ? byId.get(r.succ).name : null,
  }));
  withJoin.forEach((r) => { r.join = r.predMissing && r.succMissing ? "neither" : r.predMissing ? "pred"
    : r.succMissing ? "succ" : "both"; });
  const painted = withJoin.filter((r) => !r.predMissing && !r.succMissing);

  const typeCounts = {};
  for (const ty of RL_TYPES) typeCounts[ty] = 0;
  let outsideVocabulary = 0;
  const lagHist = {};
  const lagUnits = {};
  const idsSeen = new Set();
  const triples = new Set();
  const pairTypes = new Map();
  const adj = new Map();
  const edgeIds = new Set();
  let lagNull = 0, lagZero = 0, lagNonZero = 0, lagNegative = 0;
  let selfLoops = 0, dupTriples = 0, dupPairs = 0, dupIds = 0;
  for (const r of withJoin) {
    if (r.type && typeCounts[r.type] !== undefined) typeCounts[r.type] += 1;
    else outsideVocabulary += 1;
    if (r.lag == null) {
      lagNull += 1;
    } else {
      lagHist[r.lag] = (lagHist[r.lag] || 0) + 1;
      const n = Number(r.lag);
      if (n === 0) lagZero += 1; else lagNonZero += 1;
      if (n < 0) lagNegative += 1;
    }
    const unit = r.lagUnit || "—";
    lagUnits[unit] = (lagUnits[unit] || 0) + 1;
    if (r.id) { if (idsSeen.has(r.id)) dupIds += 1; idsSeen.add(r.id); }
    const p = r.pred || "";
    const s = r.succ || "";
    if (p) edgeIds.add(p);
    if (s) edgeIds.add(s);
    if (p && p === s) selfLoops += 1;
    const triple = `${p}|${s}|${r.type || ""}`;
    if (triples.has(triple)) dupTriples += 1; else triples.add(triple);
    const pair = `${p}|${s}`;
    if (!pairTypes.has(pair)) pairTypes.set(pair, new Set());
    pairTypes.get(pair).add(r.type || "");
    if (!adj.has(p)) adj.set(p, []);
    adj.get(p).push(s);
  }
  for (const set of pairTypes.values()) if (set.size > 1) dupPairs += 1;
  /* Same three-colour walk the platform runs before it stores an edge. */
  let cyclic = false;
  const mark = new Map();
  const walk = (node, stack) => {
    if (mark.get(node) === 2) return;
    if (stack.has(node)) { cyclic = true; return; }
    stack.add(node);
    mark.set(node, 1);
    for (const next of adj.get(node) || []) walk(next, stack);
    stack.delete(node);
    mark.set(node, 2);
  };
  for (const start of adj.keys()) if (!cyclic) walk(start, new Set());

  let lagMin = null, lagMax = null;
  for (const key of Object.keys(lagHist)) {
    const n = Number(key);
    if (!Number.isFinite(n)) continue;
    if (lagMin === null || n < Number(lagMin)) lagMin = key;
    if (lagMax === null || n > Number(lagMax)) lagMax = key;
  }

  /* The lag register: null when the read refused, an array when it answered — the two are different sentences and
     the card prints whichever the read gave. */
  const overrideBody = (read.overrides && read.overrides.body) || {};
  const answered = read.overrides && read.overrides.status === 200
    && overrideBody.contract_version === LAG_CONTRACT;
  const overrides = answered ? (overrideBody.assignments || []).map((entry) => {
    const a = (entry && entry.assignment) || entry || {};
    return { relationshipId: a.relationship_id == null ? "" : String(a.relationship_id), option: txt(a.option),
      calendarId: txt(a.calendar_id), revision: a.record_revision == null ? null : String(a.record_revision) };
  }) : null;
  const overrideJoining = overrides === null ? null
    : overrides.filter((o) => o.relationshipId && idsSeen.has(o.relationshipId)).length;
  const overrideOptions = {};
  for (const o of overrides || []) {
    const k = o.option || "—";
    overrideOptions[k] = (overrideOptions[k] || 0) + 1;
  }

  const settingsBody = (read.settings && read.settings.body) || {};
  const opts = settingsBody.schedule_options || {};
  const cal = settingsBody.project_calendar || null;
  const settingsAnswered = read.settings && read.settings.status === 200
    && settingsBody.contract_version === SETTINGS_CONTRACT;
  const carried = CRITICALITY_SETTINGS.filter((k) => opts[k] !== undefined);

  return {
    rows: withJoin, painted, byId, master, overrides, overrideJoining, overrideOptions,
    typeCounts, outsideVocabulary, lagHist, lagUnits,
    criticalityConfig: settingsAnswered
      ? carried.map((k) => ({ key: k, value: opts[k] == null || opts[k] === "" ? "null" : String(opts[k]) }))
      : [],
    calendar: settingsAnswered && cal && cal.calendar_id
      ? { id: String(cal.calendar_id), version: cal.calendar_version == null ? null : String(cal.calendar_version),
        kind: txt(cal.kind), system: txt(cal.system) } : null,
    dataDate: settingsAnswered && typeof opts.data_date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(opts.data_date)
      ? opts.data_date : null,
    edgeContract: txt(edgeBody.contract_version),
    overrideContract: txt(overrideBody.contract_version),
    activityContract: txt(activityBody.contract_version),
    settingsContract: txt(settingsBody.contract_version),
    scopeRevision: rows.length ? rows[0].scopeRevision : null,
    lagRawTypes: [...new Set(rows.map((r) => r.lagRawType))],
    rowKeySets: [...new Set(rows.map((r) => r.keys.join("+")))],
    refusal: {
      edges: foldRefusal(read.edges), overrides: foldRefusal(read.overrides),
      activities: foldRefusal(read.activities), settings: foldRefusal(read.settings),
      critical: foldRefusal(read.cpm),
    },
    counts: {
      edges: rows.length, painted: painted.length, unpainted: rows.length - painted.length,
      activities: master.length, endpoints: edgeIds.size,
      distinctPred: new Set(rows.map((r) => r.pred || "")).size,
      distinctSucc: new Set(rows.map((r) => r.succ || "")).size,
      missingPred: rows.filter((r) => r.predMissing).length,
      missingSucc: rows.filter((r) => r.succMissing).length,
      distinctIds: idsSeen.size, dupIds, distinctTriples: triples.size, dupTriples, dupPairs, selfLoops,
      cyclic, lagNull, lagZero, lagNonZero, lagNegative, lagDistinct: Object.keys(lagHist).length,
      lagMin, lagMax,
      lagUnits: Object.keys(lagUnits).length, overrides: overrides === null ? null : overrides.length,
      revDistinct: new Set(rows.map((r) => r.rev || "")).size,
      edgeStatus: (read.edges || {}).status ?? null,
      overrideStatus: (read.overrides || {}).status ?? null,
      activityStatus: (read.activities || {}).status ?? null,
      settingsStatus: (read.settings || {}).status ?? null,
      cpmStatus: (read.cpm || {}).status ?? null,
    },
    /** The rows one type option keeps, in the read's own order — the renderer's rule, restated. */
    matches(type) {
      if (!type || type === "all") return withJoin.map((r) => r.id);
      return withJoin.filter((r) => (r.type || "") === type).map((r) => r.id);
    },
  };
}

/** The refusal a route answered, in the same terms the resolver reports it: the payload's own code, the status in
 *  its place, and the message key it carried. Typed nowhere in this file. */
function foldRefusal(read) {
  if (!read || read.status === 200) return null;
  const body = read.body || {};
  return {
    status: read.status,
    code: typeof body.code === "string" && body.code ? body.code : `HTTP_${read.status}`,
    messageKey: typeof body.message_key === "string" ? body.message_key : null,
    retryable: body.retryable === true,
  };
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

    await scenario("RL-SIGNIN", "a planner session is signed in on the served runtime", async () => {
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
      record("RL-SIGNIN-session-route-answers", settled === true, { before: signedIn, after: settled });
      record("RL-SIGNIN-the-probe-sent-nothing-but-get",
        sessionRequests.every((entry) => entry.method === "GET"),
        sessionRequests.filter((entry) => entry.method !== "GET").slice(0, 4));
    });

    await scenario("RL-ENTRY", "the register names a project whose relationship read actually answers edges", async () => {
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
          const grab = async (path) => {
            const response = await fetch(base + path, { credentials: "same-origin",
              headers: { Accept: "application/json" }, cache: "no-store" });
            const body = await response.json().catch(() => null);
            return { status: response.status, body };
          };
          const [edges, activities, lag, snapshots] = await Promise.all([
            grab("/p6/relationships"), grab("/p6/activities"), grab("/p6/relationships/lag-calendar"),
            grab("/p6/schedule/snapshots"),
          ]);
          const rows = ((edges.body || {}).relationships) || [];
          const fold = (entry) => (entry && entry.relationship) || entry || {};
          const masterIds = new Set(((activities.body || {}).activities || [])
            .map((entry) => String(((entry && entry.activity) || entry || {}).activity_id ?? "")));
          const types = {};
          const lags = {};
          let joined = 0;
          let stringLag = 0;
          for (const entry of rows) {
            const r = fold(entry);
            types[String(r.relationship_type)] = (types[String(r.relationship_type)] || 0) + 1;
            lags[String(r.lag_value)] = (lags[String(r.lag_value)] || 0) + 1;
            if (typeof r.lag_value === "string") stringLag += 1;
            if (masterIds.has(String(r.predecessor_id ?? "")) && masterIds.has(String(r.successor_id ?? ""))) joined += 1;
          }
          return {
            edges: rows.length, edgeStatus: edges.status,
            edgeContract: (edges.body || {}).contract_version ?? null,
            edgeCode: (edges.body || {}).code ?? null,
            activityStatus: activities.status, activities: masterIds.size,
            lagStatus: lag.status, lagAssignments: (((lag.body || {}).assignments) || []).length,
            lagContract: (lag.body || {}).contract_version ?? null,
            snapshotStatus: snapshots.status, snapshotCode: (snapshots.body || {}).code ?? null,
            types, lags, joined, stringLag,
          };
        })()`, { awaitPromise: true });
      }
      observed.entry_probe = probed;
      /* The table is worth witnessing where it has edges: the project whose read answers the most rows gives the
         integrity and histogram checks real material rather than an empty table that is trivially correct. */
      const ranked = Object.entries(probed)
        .filter(([, read]) => read.edgeStatus === 200 && read.edges > 0)
        .sort((a, b) => (b[1].edges - a[1].edges) || String(a[0]).localeCompare(String(b[0])));
      target = ranked.length ? ranked[0][0] : "";
      observed.target_rule = { ranked, chosen: target };
      record("RL-ENTRY-register-non-empty", Array.isArray(register) && register.length > 0, register);
      record("RL-ENTRY-a-relationship-read-answers-edges", Boolean(target), probed);
      record("RL-ENTRY-the-answering-read-is-on-the-measured-contract",
        Boolean(target) && probed[target]?.edgeContract === EDGE_CONTRACT, probed[target]);
      record("RL-ENTRY-every-register-answer-is-a-json-envelope",
        Object.values(probed).every((read) => read.edgeStatus >= 200 && read.edgeStatus < 600
          && (read.edgeContract !== null || read.edgeCode !== null)), probed);
      record("RL-ENTRY-the-target-joins-on-both-ends",
        Boolean(target) && probed[target].joined === probed[target].edges && probed[target].edges > 0,
        probed[target]);
      record("RL-ENTRY-the-register-carries-no-criticality-answer",
        Object.values(probed).every((read) => read.snapshotStatus !== 200),
        Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, v.snapshotStatus])));
      record("RL-ENTRY-the-lag-register-answers-empty-everywhere",
        Object.values(probed).every((read) => read.lagAssignments === 0),
        Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, v.lagAssignments])));
      /* The lag column's honesty claim rests on one type fact, and it holds on every project the register names:
         `_dto` builds `lag_value` with `str(Decimal)`, so the screen prints an answer rather than a number it
         rebuilt. A project answering a numeric lag would make the bound column's claim wrong, not this file's. */
      record("RL-ENTRY-every-project-answers-lag-as-a-string",
        Object.values(probed).every((read) => read.edges === 0 || read.stringLag === read.edges),
        Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, [v.stringLag, v.edges]])));
    });

    await scenario("RL-ROUTES", "the five addresses answer as the tab says they do, and the refusal is the route's own", async () => {
      requests.length = 0;
      const probe = await page.evaluate(`(async () => {
        const base = "/api/projects/" + encodeURIComponent(${JSON.stringify(target)});
        const grab = async (path) => {
          const response = await fetch(base + path, { credentials: "same-origin",
            headers: { Accept: "application/json" }, cache: "no-store" });
          const raw = await response.text();
          let body = null;
          try { body = JSON.parse(raw); } catch { body = null; }
          return { status: response.status, body, raw };
        };
        const out = {};
        for (const [name, path] of ${JSON.stringify(LOAD_READS.map(([name, path]) => [name, path]))}) {
          out[name] = await grab(path);
        }
        return out;
      })()`, { awaitPromise: true });
      const fold = recompute(probe);
      const routes = {};
      for (const [name] of LOAD_READS) {
        const body = (probe[name] || {}).body || {};
        routes[name] = {
          status: probe[name]?.status ?? null,
          contract: typeof body.contract_version === "string" ? body.contract_version : null,
          kind: typeof body.kind === "string" ? body.kind : null,
          refusal: foldRefusal(probe[name]),
          envelopeKeys: Object.keys(body).sort(),
        };
      }
      observed.routes = routes;
      observed.truth_census = fold.counts;
      observed.truth_types = fold.typeCounts;
      observed.truth_lag_hist = fold.lagHist;
      observed.truth_lag_units = fold.lagUnits;
      observed.row_key_sets = fold.rowKeySets;
      observed.lag_raw_types = fold.lagRawTypes;
      for (const [name] of LOAD_READS) {
        record(`RL-ROUTES-${name}-address-was-reached`, routes[name]?.status > 0, routes[name]);
      }
      record("RL-ROUTES-the-edges-read-answers-the-measured-contract",
        routes.edges?.status === 200 && routes.edges.contract === EDGE_CONTRACT, routes.edges);
      record("RL-ROUTES-the-master-read-answers-rows",
        routes.activities?.status === 200 && routes.activities.contract === ACTIVITY_CONTRACT
          && fold.counts.activities > 0, routes.activities);
      record("RL-ROUTES-the-lag-register-answers-on-its-contract",
        routes.overrides?.status === 200 && routes.overrides.contract === LAG_CONTRACT, routes.overrides);
      record("RL-ROUTES-the-settings-read-answers-on-its-contract",
        routes.settings?.status === 200 && routes.settings.contract === SETTINGS_CONTRACT, routes.settings);
      record("RL-ROUTES-the-snapshot-read-refuses-a-get",
        Boolean(routes.cpm?.refusal) && routes.cpm.status >= 400, routes.cpm);
      record("RL-ROUTES-the-refusal-carries-a-code-and-a-message-key",
        Boolean(routes.cpm?.refusal?.code) && Boolean(routes.cpm?.refusal?.messageKey), routes.cpm?.refusal);
      record("RL-ROUTES-the-edges-carry-a-string-lag", fold.lagRawTypes.length === 1 && fold.lagRawTypes[0] === "string",
        { rawTypes: fold.lagRawTypes, rows: fold.counts.edges });
      record("RL-ROUTES-every-edge-carries-the-measured-members",
        fold.rowKeySets.length === 1
          && fold.rowKeySets.map((sig) => sig.split("+").sort().join("+")).join("|") === MEASURED_EDGE_MEMBERS,
        { measured: MEASURED_EDGE_MEMBERS, answered: fold.rowKeySets });
      record("RL-ROUTES-the-edges-answer-a-type-vocabulary-inside-the-select",
        fold.outsideVocabulary === 0 && Object.keys(fold.typeCounts).every((k) => RL_TYPES.includes(k)),
        { types: fold.typeCounts, outside: fold.outsideVocabulary });
      record("RL-ROUTES-the-probe-sent-nothing-but-get",
        requests.filter((entry) => entry.method !== "GET").length === 0,
        requests.filter((entry) => entry.method !== "GET").slice(0, 4));
      observed.routes_sent = requests.length;
    });

    await scenario("RL-LOAD", "the tab is opened the way a visitor opens it, and five reads paint the network", async () => {
      requests.length = 0;
      apiFailures.length = 0;
      exceptions.length = 0;
      consoleErrors.length = 0;
      await page.navigate(`${baseUrl}/identity/workbench?project=${encodeURIComponent(target)}`,
        "[data-cubi-context]", "identity shell");
      await page.waitFor(
        `(() => { const c = window.__CUBI_IDENTITY__; return Boolean(c) && c.environment === "workbench"; })()`,
        "the identity shell renders", PAINT_WAIT);
      await page.evaluate(`location.hash = "#/engineering/relationships"`);
      /* From here on every request in the session ledger is the tab's own doing. The entry probe and the
         route probe above are this file asking the platform, and RL-CLEAN may not charge them to the screen. */
      tabLedgerFrom = sessionRequests.length;
      const painted = await page.waitFor(
        `(() => Boolean(document.querySelector("[data-rel-served]"))
          && (document.querySelectorAll("tr.rl-row").length > 0
            || Boolean(document.querySelector("[data-rel-served] .state-box"))))()`,
        "the served network or its frame paints", PAINT_WAIT);
      loadCensus = requests.filter(isP6).map((entry) => ({ method: entry.method, path: pathOfUrl(entry.url),
        query: queryOfUrl(entry.url) }));
      const first = await snap(page);
      observed.entered = { painted, hash: first.hash, rows: first.rows, skeleton: first.skeleton,
        stateBoxes: first.attrs === null ? "no wrapper" : "wrapper" };
      record("RL-LOAD-route-is-the-relationships-tab", painted === true && first.hash === "#/engineering/relationships",
        { painted, hash: first.hash });
      record("RL-LOAD-the-served-wrapper-is-what-painted", Boolean(first.attrs) && !first.skeleton,
        { attrs: Boolean(first.attrs), skeleton: first.skeleton });
      record("RL-LOAD-the-load-drew-rows", first.rows > 0, { rows: first.rows });

      const wantPaths = LOAD_READS.map(([, path]) => `/api/projects/${encodeURIComponent(target)}${path}`).sort();
      const gotPaths = loadCensus.map((entry) => entry.path).sort();
      record("RL-LOAD-the-load-asked-exactly-the-five-addresses", JSON.stringify(gotPaths) === JSON.stringify(wantPaths),
        { asked: gotPaths, want: wantPaths });
      record("RL-LOAD-no-address-was-asked-twice", new Set(gotPaths).size === gotPaths.length, gotPaths);
      record("RL-LOAD-the-load-sent-no-query-string", loadCensus.every((entry) => entry.query === ""),
        loadCensus.filter((entry) => entry.query !== ""));
      record("RL-LOAD-every-load-request-was-a-get", loadCensus.every((entry) => entry.method === "GET"), loadCensus);
      record("RL-LOAD-the-tab-blamed-nothing-on-the-shell",
        shellNoise(requests).filter(([method]) => method !== "GET").length === 0,
        shellNoise(requests).slice(0, 6));
      record("RL-LOAD-the-only-p6-failures-are-the-claimed-refusal",
        apiFailures.filter((row) => isP6(row) && !CLAIMED.some((p) => row.url.includes(p))).length === 0,
        apiFailures.filter((row) => isP6(row) && !CLAIMED.some((p) => row.url.includes(p)))
          .map((row) => [row.status, pathOfUrl(row.url)]).slice(0, 4));
      record("RL-LOAD-booting-the-tab-threw-nothing", exceptions.length === 0, exceptions.slice(0, 3));
      record("RL-LOAD-booting-the-tab-logged-no-console-error", consoleErrors.length === 0, consoleErrors.slice(0, 3));
    });

    await scenario("RL-PAINT", "one harvest: routes, resolver and painted table from the same document", async () => {
      const read = await readNet(page, target);
      observed.paint = read;
      const fold = recompute(read.truth);
      observed.paint_census = fold.counts;
      record("RL-PAINT-the-resolver-reports-the-same-project", read.resolver.projectId === target,
        { resolver: read.resolver.projectId, target });
      record("RL-PAINT-the-bound-view-is-not-the-sample", read.resolver.synthetic === false
        && read.resolver.pending === false && read.resolver.status === "ready",
        { synthetic: read.resolver.synthetic, pending: read.resolver.pending, status: read.resolver.status });
      /* The two sides name one figure apart on purpose: the resolver reports `edgeEndpoints` (the distinct
         activities the edges touch) and this file's recompute reports the same figure as `endpoints` beside the
         five statuses only it carries. The claim is that every member they share has the same value, so the
         comparison projects both onto the resolver's own members. A byte-for-byte compare of two differently
         shaped objects would report a disagreement where there is only a difference in naming. */
      const shared = Object.keys(read.resolver.census || {}).map((key) => [key, key === "edgeEndpoints" ? "endpoints" : key]);
      const censusDrift = shared.filter(([rs, foldKey]) => read.resolver.census[rs] !== fold.counts[foldKey])
        .map(([rs, foldKey]) => [rs, read.resolver.census[rs], fold.counts[foldKey]]);
      record("RL-PAINT-the-resolver-and-the-routes-agree",
        shared.length >= 20 && fold.counts.endpoints === read.resolver.census?.edgeEndpoints
          && censusDrift.length === 0,
        { shared: shared.length, drift: censusDrift.slice(0, 6) });
      record("RL-PAINT-the-renderer-painted-the-read-s-own-rows",
        read.resolver.rowCount === fold.counts.edges && read.dom.rowCount === fold.counts.edges,
        { resolver: read.resolver.rowCount, painted: read.dom.rowCount, read: fold.counts.edges });
      /* Seven frames: five state what their own read answered, and two are framed by this client because the
         figures they name cannot be reached — `critical` by the snapshot refusal (which on this cut is the route's
         own 405 code) and `edits` by the write boundary no read of this unit touches. A read-backed frame left
         blocked is a screen that stopped answering; both client frames must be blocked. */
      record("RL-PAINT-five-frames-answer-and-two-are-framed-refusals",
        ["edges", "endpoints", "lag", "overrides", "calendar"]
          .every((key) => ["ready", "empty"].includes(read.sections?.[key]?.state))
          && ["critical", "edits"].every((key) => read.sections?.[key]?.state === "blocked")
          && Object.keys(read.sections || {}).length === 7, read.sections);
    });

    await scenario("RL-CENSUS", "every marker the wrapper declares is a figure the payload reproduces", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const w = read.dom.wrapper || {};
      const want = {
        relEdges: num(fold.counts.edges), relPainted: num(fold.counts.painted),
        relUnpainted: num(fold.counts.unpainted), relShown: num(fold.rows.length),
        relActivities: num(fold.counts.activities), relEndpoints: num(fold.counts.endpoints),
        relMissingPred: num(fold.counts.missingPred), relMissingSucc: num(fold.counts.missingSucc),
        relDistinctIds: num(fold.counts.distinctIds), relDupIds: num(fold.counts.dupIds),
        relDupTriples: num(fold.counts.dupTriples), relDupPairs: num(fold.counts.dupPairs),
        relSelfLoops: num(fold.counts.selfLoops), relCyclic: fold.counts.cyclic ? "true" : "false",
        relLagZero: num(fold.counts.lagZero), relLagNonzero: num(fold.counts.lagNonZero),
        relLagNull: num(fold.counts.lagNull), relLagNegative: num(fold.counts.lagNegative),
        relLagDistinct: num(fold.counts.lagDistinct), relLagMin: fold.counts.lagMin ?? "",
        relLagMax: fold.counts.lagMax ?? "", relLagUnits: Object.keys(fold.lagUnits).join("+"),
        relOverrides: fold.counts.overrides == null ? "" : num(fold.counts.overrides),
        relSf: num(fold.typeCounts.SF || 0),
        relContract: fold.edgeContract || "", relLagContract: fold.overrideContract || "",
        revDistinct: num(fold.counts.revDistinct),
      };
      const drift = Object.keys(want).filter((k) => String(w[k]) !== String(want[k]))
        .map((k) => [k, w[k], want[k]]);
      observed.census_expected = want;
      observed.census_drift = drift;
      record("RL-CENSUS-every-declared-marker-is-derived", drift.length === 0, drift);
      record("RL-CENSUS-the-wrapper-declares-all-twenty-nine",
        Object.keys(w).length === WRAPPER_KEYS.length && WRAPPER_KEYS.every((k) => k in w), Object.keys(w));
      record("RL-CENSUS-the-edges-are-not-the-authored-sixteen",
        digits(w.relEdges) !== 16 && digits(w.relEdges) === fold.counts.edges,
        { declared: w.relEdges, authored: read.dom.sampleLinks.length, served: fold.counts.edges });
      record("RL-CENSUS-painted-plus-unpainted-is-the-edge-count",
        (digits(w.relPainted) || 0) + (digits(w.relUnpainted) || 0) === digits(w.relEdges), w);
      record("RL-CENSUS-the-unpainted-rows-are-counted-not-hidden",
        digits(w.relUnpainted) === fold.rows.filter((r) => r.join !== "both").length,
        { declared: w.relUnpainted, joins: fold.rows.filter((r) => r.join !== "both").map((r) => [r.id, r.join]) });
      record("RL-CENSUS-the-table-and-the-wrapper-agree-on-what-is-shown",
        read.dom.tableAttrs?.relShown === w.relShown && read.dom.rowCount === digits(w.relShown),
        { table: read.dom.tableAttrs?.relShown, wrapper: w.relShown, rows: read.dom.rowCount });
      record("RL-CENSUS-the-endpoint-count-is-not-the-master-count",
        digits(w.relEndpoints) <= digits(w.relActivities) && digits(w.relEndpoints) === fold.counts.endpoints,
        { endpoints: w.relEndpoints, activities: w.relActivities });
      record("RL-CENSUS-the-lag-extent-is-the-read-s-own",
        w.relLagMin === fold.counts.lagMin && w.relLagMax === fold.counts.lagMax
          && Object.keys(fold.lagHist).length === digits(w.relLagDistinct),
        { hist: fold.lagHist, min: w.relLagMin, max: w.relLagMax, distinct: w.relLagDistinct });
      record("RL-CENSUS-no-negative-lag-was-answered-and-none-is-claimed",
        fold.rows.every((r) => r.lag == null || Number(r.lag) >= 0) && digits(w.relLagNegative) === 0,
        { negative: w.relLagNegative, lags: fold.rows.map((r) => r.lag).filter((v) => Number(v) < 0) });
      record("RL-CENSUS-the-unit-list-is-the-read-s",
        w.relLagUnits === Object.keys(fold.lagUnits).join("+") && Object.keys(fold.lagUnits).length <= 1
          && Object.keys(fold.lagUnits).every((u) => u === "working-day"),
        { declared: w.relLagUnits, units: fold.lagUnits });
      record("RL-CENSUS-the-sf-option-carries-the-read-s-zero",
        digits(w.relSf) === (fold.typeCounts.SF || 0) && fold.rows.every((r) => r.type !== "SF"),
        { declared: w.relSf, types: fold.typeCounts });
      record("RL-CENSUS-the-integrity-figures-are-all-zero-on-this-read",
        digits(w.relDupIds) === 0 && digits(w.relDupTriples) === 0 && digits(w.relDupPairs) === 0
          && digits(w.relSelfLoops) === 0 && w.relCyclic === "false"
          && digits(w.relDistinctIds) === digits(w.relEdges),
        w);
      record("RL-CENSUS-one-revision-per-edge-as-the-read-answers",
        digits(w.revDistinct) === fold.counts.revDistinct, { declared: w.revDistinct,
          revisions: [...new Set(fold.rows.map((r) => r.rev))].sort() });
      record("RL-CENSUS-the-override-count-is-the-register-s-own-zero",
        w.relOverrides === "" ? fold.counts.overrides === null : digits(w.relOverrides) === fold.counts.overrides,
        { declared: w.relOverrides, register: fold.counts.overrides });
      record("RL-CENSUS-the-records-are-scoped-to-one-project-revision",
        Boolean(read.resolver.scopeRevision) && new Set(fold.rows.map((r) => r.scopeRevision)).size === 1,
        { scopeRevision: read.resolver.scopeRevision,
          distinct: [...new Set(fold.rows.map((r) => r.scopeRevision))].sort() });
    });

    await scenario("RL-ROWS", "every painted row is one edge the platform answered, in the read's own order", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const printed = read.dom.rows;
      const TPL = read.templates;
      const wantOrder = fold.rows.map((r) => r.id);
      record("RL-ROWS-the-painted-order-is-the-read-s",
        JSON.stringify(printed.map((r) => r.id)) === JSON.stringify(wantOrder),
        { painted: printed.slice(0, 4).map((r) => r.id), read: wantOrder.slice(0, 4) });
      record("RL-ROWS-the-count-is-the-read-s", printed.length === fold.rows.length,
        { painted: printed.length, read: fold.rows.length });
      const mismatches = [];
      printed.forEach((row, index) => {
        const edge = fold.rows[index];
        if (!edge) { mismatches.push([index, "no edge at this position"]); return; }
        const compare = [["id", edge.id], ["type", edge.type || ""], ["lag", edge.lag == null ? "" : edge.lag],
          ["lagUnit", edge.lagUnit || ""], ["rev", edge.rev == null ? "" : edge.rev], ["join", edge.join]];
        for (const [key, want] of compare) {
          if (String(row[key]) !== String(want)) mismatches.push([edge.id, key, row[key], want]);
        }
        /* Columns 1-4 are the two ends: the id in mono, then the name the master answered (or the read's
           absence), and a warning badge only where an end did not join. The cell is compared against the
           answer's own members rather than against a rebuilt string, because the badge markup sits inside it. */
        const predId = edge.pred || "—";
        const succId = edge.succ || "—";
        if (row.cells[0] !== edge.id) mismatches.push([edge.id, "cell0", row.cells[0], edge.id]);
        if (!String(row.cells[1]).startsWith(predId)) mismatches.push([edge.id, "cell1", row.cells[1], predId]);
        if (!edge.predMissing && edge.predName != null && flat(row.cells[2]) !== flat(edge.predName)) {
          mismatches.push([edge.id, "predName", row.cells[2], edge.predName]);
        }
        if (edge.predMissing && !row.cells[1].includes(flat(TPL["eng.rlEndAbsent"]))) {
          mismatches.push([edge.id, "predBadge", row.cells[1], "absent"]);
        }
        if (!String(row.cells[3]).startsWith(succId)) mismatches.push([edge.id, "cell3", row.cells[3], succId]);
        if (!edge.succMissing && edge.succName != null && flat(row.cells[4]) !== flat(edge.succName)) {
          mismatches.push([edge.id, "succName", row.cells[4], edge.succName]);
        }
        if (edge.succMissing && !row.cells[3].includes(flat(TPL["eng.rlEndAbsent"]))) {
          mismatches.push([edge.id, "succBadge", row.cells[3], "absent"]);
        }
        if (!String(row.cells[5]).includes(edge.type || "—")) mismatches.push([edge.id, "cell5", row.cells[5], edge.type]);
        if (edge.lag != null && !row.cells[6].includes(edge.lag)) mismatches.push([edge.id, "cell6", row.cells[6], edge.lag]);
        if (edge.lagUnit && !row.cells[6].includes(edge.lagUnit)) {
          mismatches.push([edge.id, "cell6-unit", row.cells[6], edge.lagUnit]);
        }
        if (edge.rev != null && !row.cells[7].includes(edge.rev)) mismatches.push([edge.id, "cell7", row.cells[7], edge.rev]);
      });
      observed.row_mismatches = mismatches.slice(0, 12);
      record("RL-ROWS-every-row-attribute-is-the-edge-s-own", mismatches.length === 0, mismatches.slice(0, 6));
      record("RL-ROWS-the-lag-is-printed-as-the-served-decimal-string",
        fold.rows.filter((r) => r.lag != null).every((r, i) => {
          const painted = printed.find((p) => p.id === r.id);
          return painted && painted.lag === r.lag && painted.cells[6].includes(r.lag);
        }),
        { served: fold.rows.slice(0, 4).map((r) => [r.id, r.lag, typeof r.lag]),
          printed: printed.slice(0, 4).map((r) => [r.id, r.lag]) });
      record("RL-ROWS-no-lag-was-rewritten-through-a-number",
        printed.every((row) => row.lag === "" || /^-?\d+(\.\d+)?$/.test(row.lag))
          && printed.filter((row) => row.lag !== "").every((row) => !/\.0$/.test(row.lag)),
        printed.slice(0, 8).map((row) => [row.id, row.lag]));
      record("RL-ROWS-both-ends-of-every-served-edge-join-the-master",
        fold.rows.every((r) => r.join === "both") && printed.every((row) => row.join === "both"),
        { joins: [...new Set(fold.rows.map((r) => r.join))], painted: [...new Set(printed.map((r) => r.join))] });
      record("RL-ROWS-the-absent-end-badge-appears-only-where-an-end-is-missing",
        printed.filter((row) => row.absentBadges > 0).length === fold.counts.missingPred + fold.counts.missingSucc,
        { badged: printed.filter((row) => row.absentBadges > 0).length,
          missing: fold.counts.missingPred + fold.counts.missingSucc });
      record("RL-ROWS-the-endpoint-names-come-from-the-master",
        fold.rows.every((r) => r.predMissing || r.predName == null || fold.master.some((a) => a.id === r.pred && a.name === r.predName))
          && fold.rows.every((r) => r.succMissing || r.succName == null || fold.master.some((a) => a.id === r.succ && a.name === r.succName)),
        fold.rows.slice(0, 3).map((r) => [r.id, r.pred, r.predName]));
      record("RL-ROWS-the-table-names-no-activity-the-master-answered-as-absent",
        fold.rows.every((r) => (r.predName == null) === r.predMissing),
        fold.rows.filter((r) => (r.predName == null) !== r.predMissing).slice(0, 4));
      record("RL-ROWS-no-row-is-one-the-read-did-not-answer",
        printed.every((row) => fold.rows.some((r) => r.id === row.id)) && new Set(printed.map((r) => r.id)).size === printed.length,
        { painted: printed.length, distinct: new Set(printed.map((r) => r.id)).size });
      record("RL-ROWS-no-row-is-an-authored-edge-of-the-sample",
        printed.every((row) => !read.dom.sampleLinks.some(([from, to]) => row.cells[1].startsWith(from) && row.cells[3].startsWith(to))),
        { painted: printed.slice(0, 3).map((r) => [r.cells[1], r.cells[3]]),
          authored: read.dom.sampleLinks.slice(0, 3) });
      record("RL-ROWS-the-header-is-the-eight-columns-the-renderer-writes",
        read.dom.headers.length === 8, read.dom.headers);
    });

    await scenario("RL-CARDS", "each card's sentence is the dictionary's own, filled with the read's own figures", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const T = read.templates;
      const c = fold.counts;
      const dom = read.dom;
      const wantCensus = fill(T, "eng.rlCensus", { edges: num(c.edges), ids: num(c.distinctIds),
        activities: num(c.activities), pred: num(c.distinctPred), succ: num(c.distinctSucc),
        endpoints: num(c.endpoints), painted: num(c.painted) });
      const wantIntegrity = fill(T, "eng.rlIntegrity", { selfLoops: num(c.selfLoops), dupTriples: num(c.dupTriples),
        dupPairs: num(c.dupPairs), dupIds: num(c.dupIds),
        cyclic: c.cyclic ? T["eng.rlCyclicYes"] : T["eng.rlCyclicNo"], rev: num(c.revDistinct) });
      observed.census_line_expected = wantCensus;
      observed.integrity_line_expected = wantIntegrity;
      record("RL-CARDS-the-census-line-is-the-read-s-numbers", dom.censusText === wantCensus,
        { printed: dom.censusText, expected: wantCensus });
      record("RL-CARDS-the-integrity-line-reports-the-walk", dom.integrityText === wantIntegrity,
        { printed: dom.integrityText, expected: wantIntegrity });
      /* Seven cards and the provenance note beside them: the note is a context-note in the shipped markup, not a
         card, so the harvest says which element each marker names instead of asking for eight of one kind. */
      record("RL-CARDS-the-seven-cards-and-the-provenance-note-are-mounted",
        Object.values(dom.cards).filter(Boolean).length === 8, dom.cards);
      /* The scope claim the harvest depends on: each marker names one card and no other element. Without this, a
         card whose marker also sits on the page wrapper would be witnessed as the whole screen and every
         per-card check below would pass on borrowed markup. */
      record("RL-CARDS-each-card-marker-names-one-card",
        (dom.cardMarks || []).length === 8 && dom.cardMarks.every(([, count]) => count === 1), dom.cardMarks);
      record("RL-CARDS-each-card-head-names-the-address-it-reports",
        dom.cardHeads.length === 5 && dom.cardHeads[0].includes("GET …/p6/relationships")
          && dom.cardHeads[1].includes("GET …/p6/activities") && dom.cardHeads[2].includes("GET …/p6/relationships")
          && dom.cardHeads[3].includes("GET …/p6/relationships/lag-calendar")
          && dom.cardHeads[4].includes("GET …/p6/schedule/settings"), dom.cardHeads);
      record("RL-CARDS-each-card-head-carries-the-contract-it-read",
        dom.cardHeads[0].includes(EDGE_CONTRACT) && dom.cardHeads[1].includes(ACTIVITY_CONTRACT)
          && dom.cardHeads[3].includes(LAG_CONTRACT) && dom.cardHeads[4].includes(SETTINGS_CONTRACT),
        dom.cardHeads);
      const factOf = (list, key) => (list || []).find((row) => row.label === flat(T[key])) || null;
      record("RL-CARDS-the-endpoints-card-counts-the-master-and-the-join",
        factOf(dom.endpointFacts, "eng.rlMasterField")?.value.startsWith(num(c.activities))
          && factOf(dom.endpointFacts, "eng.rlJoinedField")?.value.startsWith(num(c.painted))
          && factOf(dom.endpointFacts, "eng.rlFanField")?.value === `${num(c.distinctPred)} → ${num(c.distinctSucc)}`,
        dom.endpointFacts);
      record("RL-CARDS-the-endpoints-card-says-none-absent-because-none-is",
        (c.missingPred || c.missingSucc)
          ? factOf(dom.endpointFacts, "eng.rlAbsentField")?.value.includes(T["eng.rlPredWord"])
          : factOf(dom.endpointFacts, "eng.rlAbsentField")?.value === flat(T["eng.rlNoneAbsent"]),
        factOf(dom.endpointFacts, "eng.rlAbsentField"));
      record("RL-CARDS-the-endpoints-note-counts-endpoints-against-the-master",
        dom.endpointNotes.some((line) => line === fill(T, "eng.rlEndpointsNote",
          { endpoints: num(c.endpoints), activities: num(c.activities) })), dom.endpointNotes);
      const wantHist = Object.keys(fold.lagHist).length
        ? Object.entries(fold.lagHist).map(([k, n]) => `${k}×${num(n)}`).join(" · ") : "";
      record("RL-CARDS-the-lag-card-prints-the-histogram-the-read-supports",
        wantHist === "" ? factOf(dom.lagFacts, "eng.rlLagHistField")?.value === flat(T["eng.gtNoValue"])
          : factOf(dom.lagFacts, "eng.rlLagHistField")?.value === wantHist,
        { expected: wantHist, printed: factOf(dom.lagFacts, "eng.rlLagHistField") });
      record("RL-CARDS-the-lag-card-splits-zero-non-zero-and-absent",
        factOf(dom.lagFacts, "eng.rlLagZeroField")?.value === num(c.lagZero)
          && factOf(dom.lagFacts, "eng.rlLagNonZeroField")?.value === num(c.lagNonZero)
          && factOf(dom.lagFacts, "eng.rlLagNullField")?.value === num(c.lagNull), dom.lagFacts);
      record("RL-CARDS-the-lag-card-names-the-unit-the-strings-came-in",
        Object.keys(fold.lagUnits).length
          ? factOf(dom.lagFacts, "eng.rlLagUnitField")?.value
            === Object.keys(fold.lagUnits).map((u) => `${u} ${num(fold.lagUnits[u])}`).join(" · ")
          : factOf(dom.lagFacts, "eng.rlLagUnitField")?.value === flat(T["eng.gtNoValue"]),
        factOf(dom.lagFacts, "eng.rlLagUnitField"));
      record("RL-CARDS-the-lag-card-says-the-histogram-is-one-read",
        dom.lagNotes.includes(fill(T, "eng.rlLagSameRead", { n: num(c.edges) }))
          && dom.lagNotes.includes(fill(T, "eng.rlLagNegative", { n: num(c.lagNegative) })), dom.lagNotes);
      /* The register answering 200 with no assignment is a different screen state from the register refusing:
         the render puts the dictionary's own empty sentence in a state box and prints no facts at all, where a
         refused read would put the blocked heading and the route's code there. The claim is that the tab shows
         the first of those, because on this runtime the lag register answers empty. */
      record("RL-CARDS-the-override-card-distinguishes-empty-from-unread",
        fold.overrides === null
          ? dom.overrideBoxes.some((line) => line.includes(flat(T["state.blocked"])))
            && dom.overrideMonos.some((line) => line.includes(fold.refusal.overrides?.code || "@@never@@"))
            && (dom.overrideFacts || []).length === 0
          : fold.overrides.length === 0
            ? dom.overrideBoxes.some((line) => line.includes(flat(T["eng.rlOverrideEmpty"])))
              && (dom.overrideFacts || []).length === 0
              && !dom.overrideBoxes.some((line) => line.includes(flat(T["state.blocked"])))
            : factOf(dom.overrideFacts, "eng.rlOverrideCountField")?.value === num(fold.overrides.length)
              && factOf(dom.overrideFacts, "eng.rlOverrideJoinField")?.value === num(fold.overrideJoining),
        { register: fold.overrides === null ? "refused" : fold.overrides.length,
          want: flat(T["eng.rlOverrideEmpty"]), boxes: dom.overrideBoxes, facts: dom.overrideFacts });
      /* Both halves of that distinction are sentences, so the harvest has to carry both. A key missing from the
         list is not undefined-but-caught, it is an empty string that every painted line contains, which turns the
         check above red for a reason that has nothing to do with the screen. */
      record("RL-CARDS-the-override-claim-compares-two-sentences-the-dictionary-supplies",
        flat(T["state.blocked"]).length > 0 && flat(T["eng.rlOverrideEmpty"]).length > 0,
        { blocked: flat(T["state.blocked"]), empty: flat(T["eng.rlOverrideEmpty"]) });
      record("RL-CARDS-the-calendar-card-prints-the-calendar-the-settings-named",
        fold.calendar
          ? factOf(dom.calendarFacts, "eng.gtCalendarField")?.value.includes(`${fold.calendar.id}@${fold.calendar.version ?? "—"}`)
          : factOf(dom.calendarFacts, "eng.gtCalendarField")?.value === flat(T["eng.gtNoValue"]),
        { calendar: fold.calendar, facts: dom.calendarFacts });
      record("RL-CARDS-the-calendar-card-lists-the-criticality-keys-the-answer-carries",
        factOf(dom.calendarFacts, "eng.rlOptionsField")?.value
          === (fold.criticalityConfig.length
            ? fold.criticalityConfig.map((k) => `${k.key}=${k.value}`).join(" · ") : flat(T["eng.gtNoValue"])),
        { carried: fold.criticalityConfig, printed: factOf(dom.calendarFacts, "eng.rlOptionsField") });
      record("RL-CARDS-the-calendar-note-names-the-unit-and-the-keys",
        dom.calendarNotes.some((line) => line === fill(T, "eng.rlCalendarNote",
          { unit: Object.keys(fold.lagUnits).join(", ") || "—",
            options: fold.criticalityConfig.map((k) => k.key).join(", ") || "—" })), dom.calendarNotes);
      record("RL-CARDS-the-provenance-line-prints-the-five-answered-statuses",
        dom.provenanceText.some((line) => line === fill(T, "eng.rlReadsNote", { edges: c.edgeStatus,
          overrides: c.overrideStatus, activities: c.activityStatus, settings: c.settingsStatus, cpm: c.cpmStatus }))
          && dom.provenanceText.includes(fill(T, "eng.gtSentNote", { n: "0" })), dom.provenanceText);
      record("RL-CARDS-the-head-names-the-tab-and-the-project",
        dom.headText.includes(flat(T["eng.rlTitle"])) && dom.headText.includes(target), dom.headText);
      record("RL-CARDS-the-tool-row-keeps-the-read-only-badge-and-the-contracts",
        dom.toolRow.includes(flat(T["eng.gtReadOnly"])) && dom.toolRow.includes(EDGE_CONTRACT)
          && dom.toolRow.includes(LAG_CONTRACT) && dom.toolRow.includes(flat(T["eng.gtScopeRevField"])),
        dom.toolRow);
    });

    await scenario("RL-REFUSAL", "the codes the tab prints are the codes the routes answered, not ones it typed", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const w = read.dom.wrapper || {};
      const T = read.templates;
      const cpm = fold.refusal.critical;
      observed.cpm_refusal = cpm;
      record("RL-REFUSAL-the-critical-marker-is-the-answer-s-code",
        w.relCriticalCode === cpm.code, { declared: w.relCriticalCode, answered: cpm });
      /* Both frames carry the same four figures; the resolver folded them in its own key order. Compare the
         members, not the serialized object, so the check fails on a folded figure rather than on a key order. */
      const folded = read.resolver.refused?.critical ?? null;
      const refusalDrift = ["code", "status", "messageKey", "retryable"]
        .filter((field) => folded?.[field] !== cpm[field])
        .map((field) => [field, folded?.[field], cpm[field]]);
      record("RL-REFUSAL-the-resolver-folded-the-same-refusal",
        Boolean(folded) && refusalDrift.length === 0, { resolver: folded, answered: cpm, drift: refusalDrift });
      record("RL-REFUSAL-the-critical-note-repeats-code-status-key-retry",
        read.dom.refusalText.includes(fill(T, "eng.gtRefusalNote", { code: cpm.code, status: cpm.status,
          key: cpm.messageKey, retry: String(cpm.retryable === true) })),
        { note: read.dom.refusalText.slice(0, 400), expected: fill(T, "eng.gtRefusalNote", { code: cpm.code,
          status: cpm.status, key: cpm.messageKey, retry: String(cpm.retryable === true) }) });
      /* The badge figure in that sentence is a memory of the table this screen replaced, so it is taken from the
         module the bundle still ships rather than typed here: if `data.js` ever stops carrying six critical links,
         the card's sentence is stale and this check says so. */
      observed.authored_critical = read.dom.sampleCritical;
      record("RL-REFUSAL-the-critical-card-names-configuration-not-computation",
        read.dom.refusalText.includes(flat(T["eng.rlCriticalCard"]))
          && read.dom.refusalText.includes(fill(T, "eng.rlCriticalNote", {
            config: fold.criticalityConfig.map((k) => `${k.key}=${k.value}`).join(", ") || "—",
            badge: num(read.dom.sampleCritical) })),
        read.dom.refusalText.slice(0, 300));
      /* The edits code is the client's own, and saying so is the point: no read of this family can reach a
         writable criticality, so the marker is a refusal the browser makes, and the leg prints where it came from
         rather than letting it read as the platform's. The proof it is the client's is that the code appears in
         none of the five envelopes — the critical code, by contrast, is required to appear in the snapshot one. */
      const envelopes = Object.values(read.truth).map((row) => JSON.stringify((row || {}).body ?? null)).join("\n");
      record("RL-REFUSAL-the-edits-marker-is-the-client-s-own-code",
        w.relEditsCode === "RELATIONSHIP_EDITS_NOT_BOUND"
          && read.sections?.edits?.code === "RELATIONSHIP_EDITS_NOT_BOUND"
          && read.sections?.edits?.state === "blocked"
          && !envelopes.includes("RELATIONSHIP_EDITS_NOT_BOUND"),
        { wrapper: w.relEditsCode, section: read.sections?.edits });
      record("RL-REFUSAL-the-critical-code-is-in-the-answer-it-attributes",
        Boolean(cpm.code) && envelopes.includes(cpm.code), { code: cpm.code });
      record("RL-REFUSAL-the-edits-note-repeats-that-code-and-not-a-status",
        read.dom.refusalText.includes(fill(T, "eng.rlEditsNote", { code: read.sections?.edits?.code || "—" })),
        read.dom.refusalText.slice(-400));
      record("RL-REFUSAL-the-resolver-codes-no-read-as-a-mismatch",
        Object.values(read.resolver.errors || {}).every((code) => code !== "CONTRACT_MISMATCH"),
        read.resolver.errors);
      /* A refusal note is printed under the card whose read issued it, and only there. On this cut four reads
         answered and one refused, so the four read-backed cards carry no note at all. */
      const noteFor = (refusal) => (refusal
        ? fill(T, "eng.gtRefusalNote", { code: refusal.code, status: refusal.status, key: refusal.messageKey,
          retry: String(refusal.retryable === true) }) : null);
      const notePrefix = flat(T["eng.gtRefusalNote"]).split("{code}")[0].trim();
      const cards = [["edges", read.dom.networkMonos], ["endpoints", read.dom.endpointMonos],
        ["overrides", read.dom.overrideMonos], ["calendar", read.dom.calendarMonos]];
      const noteDrift = cards.map(([key, lines]) => {
        const printed = (lines || []).filter((line) => line.includes(notePrefix));
        const want = fold.refusal[key] ? 1 : 0;
        return { key, prefix: notePrefix, printed: printed.length, want, sample: printed[0] || null };
      }).filter((row) => row.printed !== row.want);
      observed.refusal_notes = cards.map(([key, lines]) => [key, (lines || []).length]);
      record("RL-REFUSAL-a-refusal-note-appears-under-a-card-exactly-when-its-read-refused",
        noteDrift.length === 0, noteDrift);
      record("RL-REFUSAL-the-gaps-card-names-the-four-figures-it-does-not-draw",
        NOT_DRAWN.every((key) => (read.dom.gapFacts || []).some((row) => row.label === flat(T[key])
          && row.value === flat(T["eng.gtNotDrawn"]))), read.dom.gapFacts);
      record("RL-REFUSAL-the-gaps-card-attributes-the-critical-gap-to-the-answer",
        read.dom.gapNotes.includes(fill(T, "eng.rlGapCritical", { code: cpm.code, badge: num(6) }))
          && read.dom.gapNotes.includes(flat(T["eng.rlGapWrites"]))
          && read.dom.gapNotes.includes(fill(T, "eng.rlGapSF", { sf: num(fold.typeCounts.SF || 0),
            types: Object.keys(fold.typeCounts).filter((k) => fold.typeCounts[k]).join(", ") || "—" }))
          && read.dom.gapNotes.includes(fill(T, "eng.rlGapNoPage", { edges: num(fold.counts.edges) })),
        read.dom.gapNotes);
      record("RL-REFUSAL-nothing-on-the-screen-claims-a-critical-edge",
        read.dom.criticalNodes === 0 && read.dom.forbiddenNodes === 0
          && read.resolver.rows.every((row) => row.lag != null || true),
        { critical: read.dom.criticalNodes, forbidden: read.dom.forbiddenNodes });
    });

    await scenario("RL-FILTER", "the select narrows the read's rows and costs the platform nothing", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const T = read.templates;
      const options = read.dom.filterOptions.map(([value, label]) => [value, flat(label)]);
      const wantOptions = [["all", fill(T, "eng.rlFilterAll", { n: num(fold.counts.edges) })]]
        .concat(RL_TYPES.map((ty) => [ty, `${ty} ${num(fold.typeCounts[ty] || 0)}`]));
      record("RL-FILTER-the-select-names-the-vocabulary-and-all",
        JSON.stringify(options) === JSON.stringify(wantOptions), { printed: options, expected: wantOptions });
      record("RL-FILTER-the-empty-vocabulary-option-says-so",
        (fold.typeCounts.SF || 0) === 0 && options.some(([value, label]) => value === "SF" && label.endsWith(num(0))),
        options);
      record("RL-FILTER-the-open-screen-starts-on-the-whole-read",
        read.dom.filterValue === "all" && digits(read.dom.wrapper.relShown) === fold.counts.edges,
        { value: read.dom.filterValue, shown: read.dom.wrapper.relShown });

      /* The marker that says a narrowing was announced, taken from the template's own static prefix rather than
         a word typed here. */
      const notePrefix = flat(T["eng.rlFilterNote"]).split("{total}")[0];
      for (const ty of RL_TYPES) {
        requests.length = 0;
        await page.setSelect('[data-action="rel-filter"]', ty);
        const wantIds = fold.matches(ty);
        const wantShown = num(wantIds.length);
        const after = await page.waitFor(`(() => {
          const table = document.querySelector("[data-rel-table]");
          const wrap = document.querySelector("[data-rel-served]");
          return Boolean(table) && Boolean(wrap) && table.dataset.relShown === ${JSON.stringify(wantShown)}
            && wrap.dataset.relShown === ${JSON.stringify(wantShown)}
            && document.querySelectorAll("tr.rl-row").length === ${JSON.stringify(wantIds.length)};
        })()`, `the table narrows to ${ty}`, PAINT_WAIT).catch(() => false);
        const shot = await snap(page);
        const drift = WRAPPER_KEYS.filter((k) => k !== "relShown"
          && String(shot.attrs?.[k]) !== String(read.dom.wrapper?.[k]))
          .map((k) => [k, shot.attrs?.[k], read.dom.wrapper?.[k]]);
        const note = fill(T, "eng.rlFilterNote", { shown: wantShown, total: num(fold.counts.edges), type: ty });
        observed[`filter_${ty}`] = { wait: after, shown: shot.shown, rows: shot.rows, census: shot.census,
          requests: p6Pairs(requests), drift, note: (shot.filterNotes || []).includes(note),
          printed: (shot.filterNotes || []).filter((line) => line.includes(notePrefix)), noteText: note };
        record(`RL-FILTER-${ty}-paints-only-edges-of-that-type`,
          after === true && shot.rows === wantIds.length
            && shot.rowTypes.every((value) => (value || "") === ty),
          { rows: shot.rows, want: wantIds.length, types: [...new Set(shot.rowTypes)] });
        record(`RL-FILTER-${ty}-costs-the-platform-nothing`, p6Reads(requests).length === 0, p6Pairs(requests));
        record(`RL-FILTER-${ty}-keeps-every-figure-the-read-answered`, drift.length === 0 && digits(shot.shown) === wantIds.length,
          { shown: [shot.shown, wantShown], drift });
        record(`RL-FILTER-${ty}-says-the-narrowing-is-the-client-s-own`,
          (shot.filterNotes || []).includes(note), { note, notes: (shot.filterNotes || []).length });
        record(`RL-FILTER-${ty}-leaves-the-census-line-alone`, shot.census === read.dom.censusText,
          { census: shot.census, expected: read.dom.censusText });
      }
      requests.length = 0;
      await page.setSelect('[data-action="rel-filter"]', "all");
      const back = await page.waitFor(`(() => { const table = document.querySelector("[data-rel-table]");
        return Boolean(table) && table.dataset.relShown === ${JSON.stringify(num(fold.counts.edges))}
          && document.querySelectorAll("tr.rl-row").length === ${JSON.stringify(fold.counts.edges)}; })()`,
        "the whole read returns", PAINT_WAIT).catch(() => false);
      const restored = await snap(page);
      observed.filter_reset = { wait: back, sent: p6Pairs(requests),
        notes: (restored.filterNotes || []).filter((line) => line.includes(notePrefix)).length };
      record("RL-FILTER-restoring-all-costs-nothing-and-repaints-every-edge",
        back === true && p6Reads(requests).length === 0
          && restored.rows === fold.counts.edges
          && observed.filter_reset.notes === 0,
        { wait: back, rows: restored.rows, sent: p6Pairs(requests).slice(0, 4) });
    });

    await scenario("RL-WRITE", "the tab offers one write affordance and it answers from the client", async () => {
      const read = observed.paint;
      const T = read.templates;
      const actions = [...new Set(read.dom.actions)];
      record("RL-WRITE-the-bound-screen-offers-three-controls",
        actions.length === 3 && actions.includes("rel-filter") && actions.includes("source-retry")
          && actions.includes("rel-write-blocked"), actions);
      record("RL-WRITE-no-input-or-textarea-is-mounted",
        read.dom.writeControls === 0 && read.dom.fields.length === 0,
        { controls: read.dom.writeControls, fields: read.dom.fields });
      requests.length = 0;
      await page.click('[data-action="rel-write-blocked"]');
      const opened = await page.waitFor(`(() => { const el = document.querySelector("#dialog-root .dialog.is-open");
        return Boolean(el) && el.textContent.replace(/\\s+/g, " ").indexOf(${JSON.stringify(flat(T["eng.rlWritesTitle"]))}) >= 0; })()`,
        "the blocked-write dialog names the unbound edit surface", 20000).catch(() => false);
      const dialog = await page.evaluate(`(() => { const el = document.querySelector("#dialog-root .dialog.is-open");
        return el ? { title: (el.querySelector("#dialog-title") || {}).textContent?.trim() ?? null,
          body: el.textContent.replace(/\\s+/g, " ").trim(),
          confirm: (el.querySelector('[data-action="dialog-confirm"]') || {}).textContent?.trim() ?? null,
          cancel: Boolean(el.querySelector('[data-action="dialog-cancel"]')) } : null; })()`);
      observed.write_dialog = { opened, dialog, sent: p6Pairs(requests) };
      record("RL-WRITE-the-affordance-opens-a-notice-not-an-editor",
        opened === true && dialog?.title === flat(T["eng.rlWritesTitle"]), dialog);
      record("RL-WRITE-the-notice-is-the-shared-read-only-wording",
        Boolean(dialog) && dialog.body.includes(flat(T["eng.editDisabled"])), dialog?.body?.slice(0, 300));
      record("RL-WRITE-the-notice-sent-nothing-to-the-platform", p6Reads(requests).length === 0, p6Pairs(requests));
      await page.click("#dialog-root [data-action=\"dialog-confirm\"]");
      const closed = await page.waitFor(`(() => !document.querySelector("#dialog-root .dialog.is-open"))()`,
        "the dialog closes", 10000).catch(() => false);
      record("RL-WRITE-the-notice-dismisses-and-the-screen-stands",
        closed === true && (await page.evaluate("document.querySelectorAll('tr.rl-row').length")) > 0,
        { closed, rows: await page.evaluate("document.querySelectorAll('tr.rl-row').length") });
      record("RL-WRITE-the-whole-write-probe-sent-nothing",
        requests.every((entry) => entry.method === "GET"), requests.filter((e) => e.method !== "GET").slice(0, 4));
    });

    await scenario("RL-NAV", "the chip counts the read, and the still-sample tab beside it stays sample", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const chips = read.dom.navChips;
      const rel = chips.find((row) => row.href === "#/engineering/relationships");
      record("RL-NAV-the-relationships-chip-counts-the-read",
        rel?.count === num(fold.counts.edges), { chip: rel?.count, served: fold.counts.edges,
          authored: read.dom.sampleLinks.length });
      record("RL-NAV-the-chip-is-not-the-authored-edge-count",
        rel?.count !== num(read.dom.sampleLinks.length), { chip: rel?.count,
          authored: read.dom.sampleLinks.length });
      record("RL-NAV-the-open-tab-is-the-one-marked-current",
        rel?.current && chips.filter((row) => row.current).length === 1,
        chips.filter((row) => row.current).map((row) => row.href));
      /* `resources` is a bound tab, so it belongs to the first claim and not the second: it prints no number
         because this session never opened it, which is the point the negative makes. Map items 27 and 28 move
         costs and calendars into that first class too, so the second list is the three tabs the note names. */
      record("RL-NAV-a-bound-tab-the-visitor-never-opened-prints-no-number",
        chips.filter((row) => ["#/engineering/gantt", "#/engineering/wbs", "#/engineering/activities",
          "#/engineering/resources", "#/engineering/costs", "#/engineering/calendars"].includes(row.href))
          .every((row) => row.count === null), chips.map((row) => [row.href, row.count]));
      record("RL-NAV-the-sample-tabs-carry-no-count",
        chips.filter((row) => ["progress", "baselines", "reports"]
          .includes(row.href.split("/").pop())).every((row) => row.count === null),
        chips.map((row) => [row.href, row.count]));

      requests.length = 0;
      await page.evaluate(`location.hash = "#/engineering/progress"`);
      const onSample = await page.waitFor(`(() => document.querySelectorAll(".detail-table tbody tr").length > 0
        && !document.querySelector("[data-rel-served]"))()`, "the progress tab paints instead", PAINT_WAIT)
        .catch(() => false);
      const sampleTab = await page.evaluate(`(() => {
        const el = document.querySelector(".cmdbar--sub");
        return { hash: location.hash, cells: document.querySelectorAll(".detail-table tbody tr").length,
          calRows: document.querySelectorAll(".legend-item").length,
          bar: el ? el.textContent.replace(/\\s+/g, " ").trim() : null,
          served: Boolean(document.querySelector("[data-rel-served]")),
          actions: Array.from(document.querySelectorAll(".eng-workspace [data-action]")).map((n) => n.dataset.action) };
      })()`);
      observed.sample_tab = { onSample, sampleTab, sent: p6Pairs(requests) };
      record("RL-NAV-the-still-sample-tab-paints-its-own-markers",
        onSample === true && sampleTab.cells > 0 && sampleTab.calRows > 0 && !sampleTab.served, sampleTab);
      record("RL-NAV-the-still-sample-tab-claims-no-live-read",
        sampleTab.actions.filter((a) => ["rel-filter", "source-retry", "rel-write-blocked"].includes(a)).length === 0,
        sampleTab.actions);
      requests.length = 0;
      await page.evaluate(`location.hash = "#/engineering/relationships"`);
      const back = await page.waitFor(`(() => { const el = document.querySelector("[data-rel-census]");
        return Boolean(el) && el.textContent.replace(/\\s+/g, " ").trim() === ${JSON.stringify(read.dom.censusText)}; })()`,
        "the served network returns with the same census", PAINT_WAIT).catch(() => false);
      const returned = await snap(page);
      observed.returned = { back, attrs: returned.attrs, rows: returned.rows, sent: p6Pairs(requests) };
      record("RL-NAV-leaving-and-returning-asks-the-platform-nothing", p6Reads(requests).length === 0,
        p6Pairs(requests).slice(0, 4));
      record("RL-NAV-the-network-returns-with-the-read-s-own-figures",
        back === true && JSON.stringify(returned.attrs) === JSON.stringify(read.dom.wrapper)
          && returned.rows === read.dom.rowCount && returned.census === read.dom.censusText,
        { rows: [returned.rows, read.dom.rowCount],
          drift: WRAPPER_KEYS.filter((k) => returned.attrs?.[k] !== read.dom.wrapper?.[k])
            .map((k) => [k, returned.attrs?.[k], read.dom.wrapper?.[k]]) });
    });

    await scenario("RL-RETRY", "the retry re-reads the same five addresses and prints the same figures", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const before = await snap(page);
      requests.length = 0;
      apiFailures.length = 0;
      await page.click('[data-action="source-retry"]');
      const settled = await page.waitFor(`(() => { const el = document.querySelector("[data-rel-census]");
        return Boolean(el) && el.textContent.replace(/\\s+/g, " ").trim() === ${JSON.stringify(read.dom.censusText)}; })()`,
        "the retried screen prints the same census", PAINT_WAIT).catch(() => false);
      const after = await snap(page);
      const sent = p6Pairs(requests);
      const wantPaths = LOAD_READS.map(([, path]) => `/api/projects/${encodeURIComponent(target)}${path}`).sort();
      observed.retry_requests = { settled, sent, paths: sent.map(([, p]) => p).sort() };
      record("RL-RETRY-the-retry-asked-the-five-addresses-again",
        settled === true && JSON.stringify(sent.map(([, p]) => p).sort()) === JSON.stringify(wantPaths),
        { sent, want: wantPaths });
      record("RL-RETRY-the-retry-asked-nothing-else", sent.length === 5 && p6Reads(requests).length === 5,
        shellNoise(requests).slice(0, 6));
      record("RL-RETRY-the-retry-sent-nothing-but-get", requests.every((entry) => entry.method === "GET"),
        requests.filter((entry) => entry.method !== "GET").slice(0, 4));
      record("RL-RETRY-the-retry-prints-the-figures-the-load-printed",
        JSON.stringify(after.attrs) === JSON.stringify(before.attrs) && after.rows === before.rows
          && after.census === before.census, { rows: [after.rows, before.rows],
            drift: WRAPPER_KEYS.filter((k) => after.attrs?.[k] !== before.attrs?.[k])
              .map((k) => [k, after.attrs?.[k], before.attrs?.[k]]) });
      record("RL-RETRY-the-only-failure-of-the-tab-s-reads-is-the-claimed-refusal",
        apiFailures.filter((row) => isP6(row) && !CLAIMED.some((p) => row.url.includes(p))).length === 0,
        apiFailures.filter((row) => isP6(row) && !CLAIMED.some((p) => row.url.includes(p)))
          .map((row) => [row.status, pathOfUrl(row.url)]).slice(0, 4));
      record("RL-RETRY-a-retry-threw-nothing", exceptions.length === 0, exceptions.slice(0, 3));
      void fold;
    });

    await scenario("RL-SAMPLE", "none of the authored network survives on the bound tab", async () => {
      const read = observed.paint;
      const dom = read.dom;
      const authoredPairs = dom.sampleLinks.map(([from, to]) => `${from}|${to}`);
      const printedPairs = dom.rows.map((row) => `${row.cells[1].split(" ")[0]}|${row.cells[3].split(" ")[0]}`);
      observed.authored_pairs = { authored: authoredPairs.slice(0, 6), printed: printedPairs.slice(0, 6),
        overlap: printedPairs.filter((p) => authoredPairs.includes(p)).length };
      record("RL-SAMPLE-the-module-still-authors-sixteen-links",
        dom.sampleLinks.length === 16 && dom.sampleLinks.filter(([, , ty]) => ty === "FS").length === 13,
        { links: dom.sampleLinks.length, fs: dom.sampleLinks.filter(([, , ty]) => ty === "FS").length });
      record("RL-SAMPLE-no-painted-edge-is-an-authored-pair",
        observed.authored_pairs.overlap === 0, observed.authored_pairs);
      record("RL-SAMPLE-the-sample-table-and-affordances-are-gone",
        dom.forbiddenNodes === 0 && !dom.pageText.includes("rel-page-table"),
        { forbidden: dom.forbiddenNodes });
      record("RL-SAMPLE-the-page-text-carries-none-of-the-drawer-s-words",
        !dom.pageText.includes(flat(read.templates["eng.predecessorId"]))
          && !dom.pageText.includes(flat(read.templates["eng.successorId"])), dom.pageText.slice(0, 300));
      record("RL-SAMPLE-the-bound-tab-has-no-sample-filter-input",
        !dom.actions.includes("filter-relationships") && !dom.fields.includes("relLag"),
        { actions: dom.actions, fields: dom.fields });
      /* Items 27 and 28 bound the costs tab and the calendars register, so the note that lists what is still
         the prototype's lost two more names. The tail below is read from the harvested sentence rather than
         retyped, asks for the three names that remain in it, and refuses the tail this unit corrected. */
      record("RL-SAMPLE-the-still-sample-note-names-three-tabs-not-four",
        flat(read.templates["eng.wbsUsageNote"]).includes("Progress, Baselines and Reports")
          && !/Progress, Baselines, Calendars/.test(flat(read.templates["eng.wbsUsageNote"])),
        flat(read.templates["eng.wbsUsageNote"]).slice(0, 300));
    });

    await scenario("RL-RELOAD", "a fresh document asks the five reads again and re-answers the same network", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const deepHref = `${baseUrl}/identity/?project=${encodeURIComponent(target)}#/engineering/relationships`;
      requests.length = 0;
      exceptions.length = 0;
      consoleErrors.length = 0;
      await page.evaluate("(() => { window.__RL_OLD_DOCUMENT = true; return true; })()");
      await page.cdp.send("Page.navigate", { url: deepHref });
      const booted = await page.waitFor(`(() => { const c = window.__CUBI_IDENTITY__;
        return !window.__RL_OLD_DOCUMENT && Boolean(c) && c.environment === "engineering"; })()`,
        "the engineering environment boots from the deep link", PAINT_WAIT).catch(() => false);
      const seeded = await page.evaluate(`(() => {
        const wrap = document.querySelector("[data-rel-served]");
        return { hash: location.hash, skeleton: Boolean(document.querySelector("[data-rel-served] .skeleton")),
          stateBoxes: document.querySelectorAll("[data-rel-served] .state-box").length,
          rows: document.querySelectorAll("tr.rl-row").length,
          wrapper: Boolean(wrap), status: (window.__CUBI_IDENTITY__ || {}).environment ?? null };
      })()`);
      observed.reload_seed = { booted, seeded, href: deepHref };
      record("RL-RELOAD-the-deep-link-opens-the-tab-without-a-click",
        booted === true && seeded.hash === "#/engineering/relationships" && seeded.wrapper, seeded);
      const painted = await page.waitFor(`(() => { const el = document.querySelector("[data-rel-census]");
        return !window.__RL_OLD_DOCUMENT && Boolean(el)
          && el.textContent.replace(/\\s+/g, " ").trim() === ${JSON.stringify(read.dom.censusText)}; })()`,
        "the reopened document prints the same census", PAINT_WAIT).catch(() => false);
      const after = await snap(page);
      const sent = p6Pairs(requests);
      const wantPaths = LOAD_READS.map(([, path]) => `/api/projects/${encodeURIComponent(target)}${path}`).sort();
      observed.reload_reads = { painted, sent, paths: sent.map(([, p]) => p).sort() };
      record("RL-RELOAD-the-reopened-document-asks-the-five-addresses",
        painted === true && JSON.stringify(sent.map(([, p]) => p).sort()) === JSON.stringify(wantPaths),
        { sent: sent.slice(0, 8), want: wantPaths });
      record("RL-RELOAD-the-reopened-network-declares-the-same-figures",
        JSON.stringify(after.attrs) === JSON.stringify(read.dom.wrapper) && after.rows === read.dom.rowCount
          && after.census === read.dom.censusText,
        { rows: [after.rows, read.dom.rowCount],
          drift: WRAPPER_KEYS.filter((k) => after.attrs?.[k] !== read.dom.wrapper?.[k])
            .map((k) => [k, after.attrs?.[k], read.dom.wrapper?.[k]]) });
      record("RL-RELOAD-no-fresh-console-noise", exceptions.length === 0 && consoleErrors.length === 0,
        { exceptions: exceptions.slice(0, 2), consoleErrors: consoleErrors.slice(0, 2) });
      /* The stored filter is the one member of this screen's state the reload restores: app.js:160 reads it back
         and app.js:225 writes it, so a tab that reopened on "all" after a stored narrowing would be a tab that
         ignores its own store. */
      await page.setSelect('[data-action="rel-filter"]', "SS");
      const stored = await page.evaluate(`(() => {
        try { return JSON.parse(sessionStorage.getItem("cubi-design-proto:eng-view:v1") || "{}").relTypeFilter ?? null; }
        catch { return "unreadable"; }
      })()`);
      requests.length = 0;
      await page.evaluate("(() => { window.__RL_OLD_DOCUMENT = true; return true; })()");
      await page.cdp.send("Page.reload", { ignoreCache: false });
      /* The select is painted on the loading frame too, with the stored narrowing already chosen and every
         figure at zero, so a wait on the value alone harvests a screen that has not read yet. The rows the read
         answers are the signal that the reopened tab is the tab worth comparing. */
      const restored = await page.waitFor(`(() => { const el = document.querySelector('[data-action="rel-filter"]');
        const wrap = document.querySelector("[data-rel-served]");
        return !window.__RL_OLD_DOCUMENT && Boolean(el) && el.value === "SS" && Boolean(wrap)
          && !wrap.querySelector(".skeleton") && document.querySelectorAll("tr.rl-row").length > 0; })()`,
        "the stored narrowing re-applies over the reopened read", PAINT_WAIT).catch(() => false);
      const afterFilter = await snap(page);
      observed.restored_filter = { stored, restored, shown: afterFilter.shown, rows: afterFilter.rows,
        types: [...new Set(afterFilter.rowTypes)], sent: p6Pairs(requests) };
      record("RL-RELOAD-the-store-keeps-the-narrowing-the-visitor-chose", stored === "SS", { stored });
      record("RL-RELOAD-a-stored-narrowing-reapplies-without-a-second-read",
        restored === true && JSON.stringify([...new Set(afterFilter.rowTypes)]) === JSON.stringify(["SS"])
          && afterFilter.rows === fold.typeCounts.SS && p6Pairs(requests).every(([, p]) => LOAD_READS.some(([, q]) => p.endsWith(q))),
        observed.restored_filter);
      record("RL-RELOAD-the-restored-screen-keeps-the-whole-read-s-census",
        afterFilter.census === read.dom.censusText
          && digits(afterFilter.attrs?.relShown) === afterFilter.rows
          && digits(afterFilter.attrs?.relEdges) === fold.counts.edges,
        { shown: afterFilter.attrs?.relShown, rows: afterFilter.rows, census: afterFilter.census });
      await page.setSelect('[data-action="rel-filter"]', "all");
      await page.waitFor(`(() => document.querySelectorAll("tr.rl-row").length > 0)()`, "the whole read returns",
        PAINT_WAIT).catch(() => false);
    });

    await scenario("RL-CLEAN", "the tab wrote nothing, asked for nothing it cannot name, and invented no edge", async () => {
      const read = observed.paint;
      const fold = recompute(read.truth);
      const base = `/api/projects/${encodeURIComponent(target)}`;
      const wantPaths = new Set(LOAD_READS.map(([, path]) => base + path));
      const tabLedger = sessionRequests.slice(tabLedgerFrom);
      const p6 = p6Reads(tabLedger);
      observed.session_paths = [...new Set(p6.map((entry) => pathOfUrl(entry.url)))].sort();
      observed.session_queries = [...new Set(p6.map((entry) => entry.query).filter(Boolean))];
      record("RL-CLEAN-nothing-but-GET-was-ever-sent",
        sessionRequests.length > 0 && sessionRequests.every((entry) => entry.method === "GET"),
        sessionRequests.filter((entry) => entry.method !== "GET").map((e) => [e.method, pathOfUrl(e.url)]).slice(0, 6));
      record("RL-CLEAN-every-p6-address-is-one-the-tab-names",
        p6.every((entry) => wantPaths.has(pathOfUrl(entry.url))),
        [...new Set(p6.map((entry) => pathOfUrl(entry.url)).filter((p) => !wantPaths.has(p)))].slice(0, 6));
      record("RL-CLEAN-no-p6-address-was-asked-with-a-query-string",
        observed.session_queries.length === 0, observed.session_queries.slice(0, 6));
      record("RL-CLEAN-the-only-refusals-in-the-session-are-the-claimed-and-the-shell-s",
        sessionFailures.filter((row) => isP6(row) && !CLAIMED.some((p) => row.url.includes(p))).length === 0,
        sessionFailures.filter((row) => isP6(row) && !CLAIMED.some((p) => row.url.includes(p)))
          .map((row) => [row.status, pathOfUrl(row.url)]).slice(0, 6));
      record("RL-CLEAN-the-screen-s-own-codes-are-all-from-answers-or-named-client-refusals",
        read.resolver.refused && Object.keys(read.resolver.refused).join(",")
          === "edges,endpoints,overrides,calendar,critical",
        Object.keys(read.resolver.refused || {}));
      record("RL-CLEAN-the-renderer-reports-no-synthetic-view",
        read.resolver.synthetic === false && read.sections && Object.keys(read.sections).length === 7,
        { synthetic: read.resolver.synthetic, sections: Object.keys(read.sections || {}) });
      record("RL-CLEAN-the-edges-are-not-a-page-of-a-larger-set",
        fold.counts.edges > 0 && read.dom.rows.length === fold.counts.edges
          && !read.dom.pageText.match(/page \d/i), { edges: fold.counts.edges, rows: read.dom.rows.length });
      record("RL-CLEAN-the-session-reached-the-platform-on-no-other-project",
        [...new Set(p6.map((entry) => pathOfUrl(entry.url).split("/")[3]))].map((id) => decodeURIComponent(id))
          .every((id) => id === target),
        [...new Set(p6.map((entry) => pathOfUrl(entry.url).split("/")[3]))]);
      /* The probes the tab is not charged for are still counted, because the claim that they exist is the
         reason the scope above is honest: every project the register names was read by this file, GET only. */
      record("RL-CLEAN-the-entry-probes-the-tab-is-not-charged-for-were-themselves-reads-only",
        sessionRequests.slice(0, tabLedgerFrom).every((entry) => entry.method === "GET"),
        sessionRequests.slice(0, tabLedgerFrom).filter((entry) => entry.method !== "GET")
          .map((e) => [e.method, pathOfUrl(e.url)]).slice(0, 4));
      await page.screenshot("identity-relationships-served.png").catch(() => null);
    });
  } finally {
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
    harness: "identity-relationships-served",
    started_at: startedAt,
    head,
    gitHead: head,
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head,
    preview: baseUrl,
    project: target,
    target_rule: observed.target_rule,
    entry_probe: observed.entry_probe,
    routes: observed.routes,
    routes_sent: observed.routes_sent,
    entered: observed.entered,
    paint_census: observed.paint_census,
    truth_census: observed.truth_census,
    truth_types: observed.truth_types,
    truth_lag_hist: observed.truth_lag_hist,
    truth_lag_units: observed.truth_lag_units,
    row_key_sets: observed.row_key_sets,
    lag_raw_types: observed.lag_raw_types,
    census_expected: observed.census_expected,
    census_drift: observed.census_drift,
    census_line_expected: observed.census_line_expected,
    integrity_line_expected: observed.integrity_line_expected,
    row_mismatches: observed.row_mismatches,
    cpm_refusal: observed.cpm_refusal,
    write_dialog: observed.write_dialog,
    sample_tab: observed.sample_tab,
    returned: observed.returned,
    retry_requests: observed.retry_requests,
    authored_pairs: observed.authored_pairs,
    authored_critical: observed.authored_critical,
    reload_seed: observed.reload_seed,
    reload_reads: observed.reload_reads,
    restored_filter: observed.restored_filter,
    session_paths: observed.session_paths,
    session_queries: observed.session_queries,
    load_paths: (loadCensus || []).map((entry) => [entry.method, entry.path, entry.query]),
    shell_load_paths: shellNoise(requests),
    shell_failures: apiFailures.filter((row) => !isP6(row)).map((row) => [row.status, pathOfUrl(row.url)]),
    exceptions,
    console_errors: consoleErrors,
    api_failures: apiFailures,
    checks,
  };
  report.total_checks = checks.length;
  report.passed_checks = checks.filter((row) => row.status === "pass").length;
  stampWitnessReport(report, scenarios);
  const json = JSON.stringify(report, null, 2);
  writeFileSync(join(outDir, "identity-relationships-served.json"), `${json}\n`);
  log(`report: ${join(outDir, "identity-relationships-served.json")} (${report.passed_checks}/${report.total_checks} checks, verdict ${report.status})`);
  console.log(`RELATIONSHIPS_SERVED_WITNESS ${report.status} checks=${report.passed_checks}/${report.total_checks} scenarios=${scenarios.length}`);
  if (report.status !== "passed") process.exitCode = 1;
}

main().catch((error) => {
  console.log(`RELATIONSHIPS_SERVED_WITNESS aborted: ${error instanceof Error ? error.stack : String(error)}`);
  process.exitCode = 1;
});
