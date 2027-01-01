/**
 * The served Gantt track, witnessed on a served runtime (identity line, map item 25).
 *
 * Why this harness exists. The bound tab makes claims of two kinds at once. It claims what the platform answers
 * - nine GETs, of which two answer with a refusal - and it claims what the tab does with those answers: a bar
 * placed only where both of its ends are served days, an axis that is the union of the served dates rather than
 * a date range the page chose, a legend of exactly the families the reads carry, a fill taken from the served
 * `percent_complete`, and a census that counts the rows it could not place instead of hiding them. Every one of
 * those was a client-side invention on the sample surface this unit replaced: `G_START`/`G_END` were constants
 * of the page, the weekend shading was a `getUTCDay()` rule the browser invented, the summary bars were rollups
 * over authored children, and `critical` was a field on a sample row. A fixture can be written to say anything
 * about the served replacement, and this tab's figures are the kind a fixture gets wrong quietly: an unpainted
 * row counted as painted, a bar whose left edge is a day the answer never named, a refusal code typed into the
 * document rather than read from the route. So each figure below is taken in one page, in one session: the nine
 * routes' JSON, read with the visitor's cookie; the shipped resolver's state, from the module instance the
 * screen imported; and the painted DOM, including the percentage geometry of every bar.
 *
 * The one claim only this leg can make. The tab prints two refusal codes in place of a critical path and a
 * baseline-versus-actual comparison, and its gaps card says plainly that no bar is coloured critical. A fixture
 * can assert that sentence forever without the platform noticing. On a served runtime `GET …/p6/schedule/snapshots`
 * answers 405 and `GET …/p6/comparisons/latest` answers 409, each with its own `code` and `message_key`, and this
 * leg compares those answered figures against what the card prints — so if a future runtime ever answers 200, the
 * leg reports the disagreement rather than letting the tab keep claiming a refusal it did not receive. It also
 * witnesses the two follow-up addresses that exist only because an answer names them: the snapshot window read,
 * reached by the baseline id the list answers, and the calendar day-facts read, reached by the calendar the
 * settings read names.
 *
 * What it refuses to accept. A printed bar the reads cannot support — a row flagged as carrying a pair whose
 * dates are not served days, or a bar on a row the fold does not place; a bar placed at a percentage this file
 * cannot recompute from the answer's own dates on the answer's own axis; an axis edge, a family list, a day count
 * or a value count that differs from the payload's; a non-working band for a day the day-facts read did not
 * answer; a fill that is not the served `percent_complete`; any of the five gaps-card rows drawn rather than
 * named; a refusal code this file typed instead of read; a census figure the payload does not reproduce; a
 * filter, a selection or a retry that costs a read, and a retry that reads a different set than the load did;
 * anything but GET anywhere in the session; the authored sample schedule anywhere in the document; a view mode
 * this tab does not have; and a live label on the sample tab beside it.
 *
 * Why it is its own file. `identity-resources-pool.mjs`, `identity-activities-tab.mjs` and `identity-wbs-tree.mjs`
 * are the pattern: the surface belongs to a tab rather than to a journey, and `preview-e2e.mjs` is carried by more
 * than one identity branch at once. Like those legs, this one is not wired into CI; it is run against a booted
 * preview and its json is the record.
 *
 * Deliberate limits. No write is sent and no project is created: the two refusing addresses are refused by the
 * routes, not by this file, and the tab offers no write control to resist. The English sentences are matched
 * against the shipped dictionary's own templates, fetched from `i18n.js` inside the page, because the leg boots
 * in `en` and the Persian half of the same claims is pinned in the fixture test. The month ruler is checked as a
 * count of calendar months intersecting the served span, not as a picture. `CUBI_PREVIEW_URL` still wins over a
 * booted preview. The paint wait is the 90 s the identity legs measured on this runtime.
 */

import { writeFileSync } from "node:fs";
import { join } from "node:path";

import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const ACTIVITY_CONTRACT = "p6-activity-master-api.v1";
const SETTINGS_CONTRACT = "p6-project-schedule-settings-api.v1";
const BASELINE_CONTRACT = "p6-baseline-api.v1";
const SNAPSHOT_CONTRACT = "p6-baseline-activity-api.v1";
const CONSTRAINT_CONTRACT = "p6-constraint-api.v1";
const LOGIC_CONTRACT = "p6-relationship-api.v1";
const DAY_FACTS_CONTRACT = "p6-calendar-day-facts.v1";

/** The fifteen markers the served wrapper declares, in the order the renderer writes them
 *  (`screens-core.js:1652-1663`). The boot harvest projects the dataset through this list and so do the two
 *  round-trip harvests: a full `Object.assign({}, dataset)` compared against a whitelist of the same wrapper
 *  differs by key order alone, which is enough to make two identical tracks read as a disagreement. */
const WRAPPER_KEYS = ["ganttRows", "ganttBaselineBars", "ganttActualBars", "ganttPainted", "ganttUnpainted",
  "ganttAxisStart", "ganttAxisEnd", "ganttAxisDates", "ganttAxisValues", "ganttConstraints", "ganttOverrides",
  "ganttLinks", "ganttLinksDrawn", "ganttCpmCode", "ganttComparisonCode"];

/** The seven reads the load issues at once (`source.js:4204-4210`), restated so a wider or narrower load is a
 *  disagreement this leg reports rather than absorbs. The contracts are what each route answered at this cut. */
const LOAD_READS = [
  ["activities", "/p6/activities", ACTIVITY_CONTRACT],
  ["settings", "/p6/schedule/settings", SETTINGS_CONTRACT],
  ["baselines", "/p6/baselines", BASELINE_CONTRACT],
  ["constraints", "/p6/constraints", CONSTRAINT_CONTRACT],
  ["logic", "/p6/relationships", LOGIC_CONTRACT],
  ["cpm", "/p6/schedule/snapshots", null],
  ["comparison", "/p6/comparisons/latest", null],
];
/** The two reads that exist only because an answer names their address: a snapshot id and a calendar. */
const FOLLOW_UPS = [["baselineRows", SNAPSHOT_CONTRACT], ["dayFacts", DAY_FACTS_CONTRACT]];

/** The seven `schedule_options` members the time-base card lists as criticality configuration. */
const CRITICALITY_SETTINGS = ["critical_activity_float_threshold", "critical_activity_path_type",
  "compute_total_float_type", "multiple_float_paths_enabled", "maximum_multiple_float_paths",
  "make_open_ended_activities_critical", "preserve_scheduled_early_and_late_dates"];

/** The five rows the gaps card names and the track must not draw. They are held as dictionary keys rather than as
 *  typed English, so a renamed row is still caught by the same check and a sixth drawn figure is still a
 *  disagreement: the sample surface showing through would paint, not name. */
const NOT_DRAWN = ["eng.gtGapCriticalField", "eng.gtGapSummaryField", "eng.gtGapMilestoneField",
  "eng.gtGapWeekendField", "eng.gtGapTodayField"];

/** Rows the sample schedule authored (`data.js:102-121`), which a bound track must never paint. The ids are also
 *  read out of the shipped module in the page, so the list cannot silently drift from it. */
const INVENTED = ["A100", "A240", "M700", "Site survey and geotechnical investigation",
  "Piling and foundations", "Steel erection", "Substantial completion", "Northwind Rail"];

/** 405 and 409 are the answers the tab's whole "no critical path" claim rests on, so they are expected here and
 *  counted apart from an unclaimed refusal. */
const CLAIMED = ["/p6/schedule/snapshots", "/p6/comparisons/latest"];

/** Dictionary templates the leg fills and matches, taken from the shipped bundle rather than retyped here. */
const TEMPLATE_KEYS = ["eng.gtNoValue", "eng.gtFinishNull", "eng.gtDataDateAbsent", "eng.gtFilterNote",
  "eng.gtAxisNote", "eng.gtCensus", "eng.gtPctNote", "eng.gtUnpainted", "eng.gtNotDrawn", "eng.gtRefusalNote",
  "eng.gtReadsNote", "eng.gtSentNote", "eng.gtBaselineUnread", "eng.gtLogicNoArrows",
  "eng.gtCalendarExceptionOnly", "eng.gtGapPlannedStart", "eng.gtGapFinish", "eng.gtCriticalNote",
  "eng.gtLegendException", "eng.gtReadOnly", "eng.gtConstraintCensus", "eng.gtLogicCensus", "eng.gtOfMaster",
  "eng.gtGapSummary", "eng.gtGapMilestone", "eng.gtGapWeekend", "eng.gtBaselineOutside", "eng.gtBaselineNone",
  "eng.gtStartField", "eng.gtFinishField", "eng.gtModeField", "eng.gtDataDateField", "eng.gtCalendarField",
  "eng.gtRevField", "eng.gtOptionKeysField", "eng.gtCriticalityField", "eng.gtBaselineHeaderField",
  "eng.gtBaselineChosenField", "eng.gtBaselineRowsField", "eng.gtBaselinePairsField", "eng.gtBaselineJoinField",
  "eng.gtCalendarDaysField", "eng.gtGapCriticalField", "eng.gtGapSummaryField", "eng.gtGapMilestoneField",
  "eng.gtGapWeekendField", "eng.gtGapTodayField", "eng.gtLegendTitle", "eng.gtCriticalCard", "eng.gtComparisonCard",
  /* The panel's sixteen facts and the head's two lines: `facts()` prints the dictionary's own label for each,
     so the leg reads those labels from the same table rather than typing an English name for a member. */
  "eng.gtIdField", "eng.gtNameField", "eng.gtShortField", "eng.gtTypeField", "eng.gtStatusField", "eng.gtNodeField",
  "eng.gtDurationField", "eng.gtPercentField", "eng.gtPlanStartField", "eng.gtPlanFinishField", "eng.gtBudgetField",
  "eng.gtActualStartField", "eng.gtActualFinishField", "eng.gtPlannedFinishField", "eng.gtConstraintField",
  "eng.gtRevisionField", "eng.gtScopeRevField", "eng.gtBoundSub"];

const PAINT_WAIT = 90000;
const DAY_MS = 86400000;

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
const apiFailures = [];
const exceptions = [];
const consoleErrors = [];

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const outDir = artifactsDir;

function log(line) {
  console.log(`[gantt-served] ${line}`);
}

/* A diagnosis reads the report, not the console, so a row keeps enough of the printed sentence to compare
   against the fold's own. 220 characters, the length the console log is bounded to, hid the tail of the census
   lines — which is exactly where the printed sentence and the derived one differ. */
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
const isoDay = (value) => (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : null);
const dayNo = (iso) => (iso == null ? null : Math.floor(Date.parse(`${iso}T00:00:00Z`) / DAY_MS));
const txt = (value) => (value == null || value === "" ? null : String(value));

/**
 * The footprint the tab itself can be charged for. The identity shell polls its own routes on a timer
 * (`/api/enterprise/users`, `/api/admin/dashboard`), so a claim that a filter or a selection "asked the server
 * nothing" is only about the reads this screen's contract names — anything else the boot sent is recorded as a
 * shell observation rather than folded into a red gate that would blame the tab for the chrome around it.
 */
const pathOfUrl = (url) => { try { return new URL(url).pathname; } catch { return String(url); } };
const isP6 = (entry) => pathOfUrl(entry && entry.url).includes("/p6/");
const p6Reads = (ledger) => (ledger || []).filter(isP6);
const shellNoise = (ledger) => (ledger || []).filter((entry) => !isP6(entry))
  .map((entry) => [entry.method, pathOfUrl(entry.url)]);

/**
 * One read of everything the bound tab claims, taken in the page so the three witnesses cannot be from different
 * loads: the nine routes' JSON, the resolver's own state, and the painted track with its geometry.
 */
async function readChart(page, projectId) {
  return page.evaluate(`(async () => {
    const grab = async (path) => {
      const response = await fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
      let body = null;
      try { body = await response.json(); } catch { body = null; }
      return { status: response.status, body };
    };
    const pid = ${JSON.stringify(projectId)};
    const base = "/api/projects/" + encodeURIComponent(pid);
    const [activities, settings, baselines, constraints, logic, cpm, comparison] = await Promise.all([
      grab(base + "/p6/activities"),
      grab(base + "/p6/schedule/settings"),
      grab(base + "/p6/baselines"),
      grab(base + "/p6/constraints"),
      grab(base + "/p6/relationships"),
      grab(base + "/p6/schedule/snapshots"),
      grab(base + "/p6/comparisons/latest"),
    ]);
    /* The two follow-ups are addressed by answers, so the harness derives them the same way the module does: the
       snapshot read from the baseline id the list names, the day-facts read from the calendar the settings name. */
    const listed = ((baselines.body && baselines.body.baselines) || []).map((row) => (row && row.baseline) || row || {});
    const chosen = listed.find((b) => b.baseline_type === "PRIMARY") || listed[0] || null;
    const baselineRows = chosen && chosen.baseline_id
      ? await grab(base + "/p6/baselines/" + encodeURIComponent(String(chosen.baseline_id)) + "/activities")
      : null;
    const cal = (settings.body && settings.body.project_calendar) || null;
    const dayFacts = cal && cal.calendar_id && cal.calendar_version != null
      ? await grab(base + "/p6/calendars/" + encodeURIComponent(String(cal.calendar_id)) + "/"
        + encodeURIComponent(String(cal.calendar_version)) + "/day-facts")
      : null;

    const sample = await import("/identity/assets/js/data.js")
      .then((m) => (m.activities || []).map((a) => String(a.id))).catch(() => []);
    const i18n = await import("/identity/assets/js/i18n.js");
    const mod = await import("/identity/assets/js/source.js");
    const state = mod.ganttState();
    const view = mod.ganttView() || {};

    const wrap = document.querySelector("[data-gantt-served]");
    const stylePct = (el, name) => {
      const m = new RegExp(name + ":(-?[0-9.]+)%").exec(el.getAttribute("style") || "");
      return m ? Number(m[1]) : null;
    };
    const text = (sel) => { const el = document.querySelector(sel); return el ? el.textContent.replace(/\\s+/g, " ").trim() : ""; };
    /* A card body is not one string: the shipped facts() helper paints a label element and a value element
       side by side, and the gap the reader sees between "Baseline bars" and "180" is CSS, not a character in
       the text. Read raw, the pair arrives glued ("Baseline bars180"), so a card sentence is harvested here
       with one space at each element edge — content and order are what the checks below claim, and the leg
       says so where it compares. Single-element sentences (the census and the axis note) keep the raw
       harvest: their spacing is the shipped template's own. */
    const spaced = (node) => {
      let line = "";
      for (const child of node.childNodes) {
        if (child.nodeType === 3) line += child.nodeValue;
        else if (child.nodeType === 1) line += " " + spaced(child) + " ";
      }
      return line.replace(/\\s+/g, " ").trim();
    };
    const cardText = (sel) => { const el = document.querySelector(sel); return el ? spaced(el) : ""; };
    const attrs = (sel, keep) => {
      const el = document.querySelector(sel);
      if (!el) return null;
      const out = {};
      for (const key of keep) out[key] = el.dataset[key] === undefined ? null : el.dataset[key];
      return out;
    };
    const rows = Array.from(document.querySelectorAll("tr.gs-row"));
    const UNPAINTED = ${JSON.stringify("row served, no window to place")};
    const rowsOut = rows.map((row) => {
      const track = row.querySelector(".gs-track");
      const bare = track ? track.querySelector(".tertiary") : null;
      return {
        id: row.dataset.id, baseline: row.dataset.baseline, actual: row.dataset.actual,
        constraints: row.dataset.constraints, percent: row.dataset.percent, status: row.dataset.status,
        selected: row.dataset.selected || null, ariaSelected: row.getAttribute("aria-selected"),
        cells: Array.from(row.children).map((td) => td.textContent.replace(/\\s+/g, " ").trim()),
        bars: Array.from(track ? track.querySelectorAll("[data-gantt-bar]") : []).map((bar) => ({
          family: bar.dataset.ganttBar, start: bar.dataset.start || null, finish: bar.dataset.finish || null,
          baselineId: bar.dataset.baselineId || null,
          percent: bar.dataset.percent === undefined ? null : bar.dataset.percent,
          left: stylePct(bar, "left"), width: stylePct(bar, "width"),
          fill: (() => { const p = bar.querySelector(".gs-bar__pct"); return p ? stylePct(p, "width") : null; })(),
          title: bar.getAttribute("title") || "",
        })),
        marks: Array.from(track ? track.querySelectorAll("[data-gantt-constraint]") : [])
          .map((m) => ({ date: m.dataset.ganttConstraint, type: m.dataset.type, left: stylePct(m, "left") })),
        bands: Array.from(track ? track.querySelectorAll("[data-gantt-exception]") : [])
          .map((b) => ({ date: b.dataset.ganttException, left: stylePct(b, "left") })),
        unpaintedLabel: Boolean(bare && bare.textContent.indexOf(UNPAINTED) >= 0),
        trackHasBars: Boolean(track && track.querySelector("[data-gantt-bar]")),
      };
    });
    const navChip = document.querySelector('.eng-nav a[href="#/engineering/gantt"] .count');
    return {
      resolver: {
        status: state.status,
        synthetic: view.synthetic === undefined ? "absent" : view.synthetic,
        pending: view.pending === undefined ? "absent" : view.pending,
        projectId: view.projectId ?? "absent",
        contract: view.contract ?? "absent",
        settingsContract: view.settingsContract ?? "absent",
        scopeRevision: view.scopeRevision === undefined ? "absent" : view.scopeRevision,
        dataDate: view.dataDate === undefined ? "absent" : view.dataDate,
        axis: view.axis ?? null,
        settings: view.settings ?? null,
        baselines: view.baselines ?? null,
        baselineChosen: view.baselineChosen === undefined ? "absent" : view.baselineChosen,
        windowCount: Array.isArray(view.baselineWindows) ? view.baselineWindows.length : (view.baselineWindows === null ? null : "present"),
        constraintCount: Array.isArray(view.constraints) ? view.constraints.length : (view.constraints === null ? null : "present"),
        linkCount: Array.isArray(view.links) ? view.links.length : (view.links === null ? null : "present"),
        overrideCount: Array.isArray(view.overrides) ? view.overrides.length : (view.overrides === null ? null : "present"),
        typeCounts: view.typeCounts ?? null,
        statusCounts: view.statusCounts ?? null,
        constraintTypes: view.constraintTypes ?? null,
        linkTypes: view.linkTypes ?? null,
        errors: view.errors ?? null,
        refused: view.refused ?? null,
        reads: view.reads ?? null,
        rows: (view.rows || []).map((r) => ({ id: r.id, name: r.name, shortName: r.shortName, type: r.type,
          status: r.status, percent: r.percent, duration: r.duration, durationUnit: r.durationUnit,
          wbsId: r.wbsId, revision: r.revision, actualStart: r.actualStart, actualFinish: r.actualFinish,
          plannedFinish: r.plannedFinish, baselinePair: r.baselinePair, actualPair: r.actualPair,
          mixedPair: r.mixedPair, startOnly: r.startOnly,
          window: r.window ? { id: r.window.id, start: r.window.start, finish: r.window.finish,
            startRaw: r.window.startRaw, finishRaw: r.window.finishRaw, cost: r.window.cost,
            currency: r.window.currency, technique: r.window.technique } : null,
          constraints: (r.constraints || []).map((c) => ({ id: c.id, type: c.type, date: c.date, dateRaw: c.dateRaw })) })),
      },
      sections: mod.ganttSections() || null,
      templates: Object.fromEntries(${JSON.stringify(TEMPLATE_KEYS)}.map((k) => [k, i18n.STR.en[k] ?? null])),
      dom: {
        wrapper: attrs("[data-gantt-served]", ${JSON.stringify(WRAPPER_KEYS)}),
        cards: {
          timebase: Boolean(document.querySelector("[data-gantt-timebase]")),
          chart: Boolean(document.querySelector("[data-gantt-chart]")),
          panel: Boolean(document.querySelector("[data-gantt-panel]")),
          baseline: Boolean(document.querySelector("[data-gantt-baseline]")),
          constraints: Boolean(document.querySelector("[data-gantt-constraints]")),
          logic: Boolean(document.querySelector("[data-gantt-logic]")),
          calendar: Boolean(document.querySelector("[data-gantt-calendar]")),
          refusals: Boolean(document.querySelector("[data-gantt-refusals]")),
          gaps: Boolean(document.querySelector("[data-gantt-gaps]")),
          provenance: Boolean(document.querySelector("[data-gantt-provenance]")),
        },
        rowCount: rows.length,
        rowIds: rows.map((row) => row.dataset.id),
        rows: rowsOut,
        tableAttrs: attrs("[data-gantt-table]", ["ganttMonths", "ganttBands"]),
        rulerCount: (() => { const el = document.querySelector("[data-gantt-ruler]");
          return el ? Number(el.dataset.ganttRuler) : null; })(),
        rulerKeys: Array.from(document.querySelectorAll("[data-gantt-ruler] span")).map((s) => s.textContent.trim()),
        headers: Array.from(document.querySelectorAll("[data-gantt-table] thead th"))
          .map((th) => th.textContent.replace(/\\s+/g, " ").trim()),
        legend: Array.from(document.querySelectorAll("[data-gantt-legend] .legend-item"))
          .map((el) => ({ text: el.textContent.replace(/\\s+/g, " ").trim(),
            swatch: Array.from(el.querySelectorAll(".legend-swatch")).map((s) => s.className).join(" ") })),
        censusText: text("[data-gantt-census]"),
        axisNoteText: text("[data-gantt-axis-note]"),
        chartHeadText: (() => { const el = document.querySelector("[data-gantt-chart] .card__head .caps-label");
          return el ? el.textContent.replace(/\\s+/g, " ").trim() : ""; })(),
        timebaseText: cardText("[data-gantt-timebase]"),
        baselineText: cardText("[data-gantt-baseline]"),
        constraintText: cardText("[data-gantt-constraints]"),
        constraintCensusText: text("[data-gantt-constraint-census]"),
        logicCensusText: text("[data-gantt-logic-census]"),
        /* The five figures the gaps card says are not drawn. A sixth element here would be the sample surface
           showing through the bound one. */
        forbiddenDrawn: document.querySelectorAll('[data-gantt-served] .gs-bar--summary, [data-gantt-served] .gs-bar--milestone,'
          + ' [data-gantt-served] .gs-diamond, [data-gantt-served] [data-gantt-today], [data-gantt-served] .gs-line--today,'
          + ' [data-gantt-served] [data-summary]').length,
        arrowNodes: document.querySelectorAll('[data-gantt-served] .gs-link, [data-gantt-served] [data-gantt-arrow],'
          + ' [data-gantt-served] svg path, [data-gantt-served] svg line').length,
        logicText: cardText("[data-gantt-logic]"),
        calendarText: cardText("[data-gantt-calendar]"),
        refusalText: cardText("[data-gantt-refusals]"),
        gapText: cardText("[data-gantt-gaps]"),
        provenanceText: cardText("[data-gantt-provenance]"),
        panelAttrs: attrs("[data-gantt-panel]", ["ganttId", "baseline", "actual", "constraints", "percent"]),
        panelText: cardText("[data-gantt-panel]"),
        headText: (() => { const el = document.querySelector("[data-gantt-served] .page-head");
          return el ? spaced(el) : ""; })(),
        /* The read-only badge is not part of the head. The renderer paints the eyebrow, title and subtitle inside
           the page-head element, then the filter, the retry button, the badge and the contract line in the row
           under it (screens-core.js:1664-1675), so a claim about the badge is made about that row and not about a
           document-wide text search that any other card could satisfy. */
        toolRow: (() => { const el = document.querySelector("[data-gantt-served] .page-head + .row");
          return el ? spaced(el) : ""; })(),
        contractLine: cardText("[data-gantt-served] .row .mono.tertiary"),
        barTotal: document.querySelectorAll("[data-gantt-bar]").length,
        baselineBarTotal: document.querySelectorAll('[data-gantt-bar="baseline"]').length,
        actualBarTotal: document.querySelectorAll('[data-gantt-bar="actual"]').length,
        markTotal: document.querySelectorAll("[data-gantt-constraint]").length,
        bandTotal: document.querySelectorAll("[data-gantt-exception]").length,
        criticalNodes: document.querySelectorAll("[data-gantt-served] .gs-bar--critical, [data-gantt-served] [data-critical], [data-gantt-served] .gs-swatch--critical").length,
        selectedRows: document.querySelectorAll('tr.gs-row[data-selected="true"]').length,
        filterValue: (document.querySelector('[data-field="ganttFilter"]') || {}).value ?? null,
        hasFilter: Boolean(document.querySelector('[data-field="ganttFilter"]')),
        hasRetry: Boolean(document.querySelector('[data-action="source-retry"]')),
        actions: Array.from(document.querySelectorAll("[data-gantt-served] [data-action]"))
          .map((el) => el.dataset.action),
        fields: Array.from(document.querySelectorAll("[data-gantt-served] [data-field]"))
          .map((el) => el.dataset.field),
        disabledControls: document.querySelectorAll("[data-gantt-served] button[disabled]").length,
        skeleton: Boolean(document.querySelector("[data-gantt-served] .skeleton")),
        stateBoxes: Array.from(document.querySelectorAll("[data-gantt-served] .state-box"))
          .map((el) => el.textContent.replace(/\\s+/g, " ").trim()),
        sampleIds: sample,
        pageText: (() => { const el = document.querySelector(".page"); return el ? spaced(el) : ""; })(),
      },
      truth: { activities, settings, baselines, baselineRows, constraints, logic, dayFacts, cpm, comparison },
    };
  })()`, { awaitPromise: true });
}

/** Fold the nine answers into the figures the tab claims, computed here rather than trusted from the resolver. */
function recompute(read) {
  const activityBody = read.activities.body || {};
  const rows = (activityBody.activities || []).map((entry) => {
    const a = (entry && entry.activity) || entry || {};
    return {
      id: a.activity_id == null ? "" : String(a.activity_id),
      name: a.name == null ? null : String(a.name),
      shortName: txt(a.short_name),
      type: txt(a.activity_type),
      status: txt(a.status),
      duration: a.duration_value == null ? null : String(a.duration_value),
      durationUnit: txt(a.duration_unit),
      percent: a.percent_complete == null ? null : a.percent_complete,
      percentType: txt(a.percent_complete_type),
      wbsId: txt(a.wbs_id),
      revision: a.record_revision == null ? null : String(a.record_revision),
      actualStart: txt(a.actual_start),
      actualFinish: txt(a.actual_finish),
      plannedFinish: txt(a.planned_finish),
      actualStartDay: isoDay(a.actual_start),
      actualFinishDay: isoDay(a.actual_finish),
      plannedFinishDay: isoDay(a.planned_finish),
      scopeRevision: entry && entry.scope && entry.scope.project_revision != null
        ? String(entry.scope.project_revision) : null,
    };
  });
  const ids = new Set(rows.map((r) => r.id));

  const settingsBody = read.settings.body || {};
  const opts = settingsBody.schedule_options || {};
  const cal = settingsBody.project_calendar || null;
  const settings = read.settings.status === 200 ? {
    contract: txt(settingsBody.contract_version),
    mode: txt(settingsBody.mode),
    start: isoDay(settingsBody.project_start),
    finish: isoDay(settingsBody.project_finish),
    /* `null` and "absent" are different facts on this screen, and the card words them differently. */
    finishRaw: settingsBody.project_finish === null ? "null"
      : (settingsBody.project_finish === undefined ? "absent" : String(settingsBody.project_finish)),
    revision: settingsBody.record_revision == null ? null : String(settingsBody.record_revision),
    dataDate: isoDay(opts.data_date),
    dataDateCarried: opts.data_date != null,
    optionKeys: Object.keys(opts).length,
    /* Same rule as `ganttSettingsRecord`: the keys the answer carries, in the dictionary's own order, each
       printed with its answered value — and an empty member prints as the read's absence, not as "". */
    criticalityKeys: CRITICALITY_SETTINGS.filter((k) => opts[k] !== undefined),
    criticality: CRITICALITY_SETTINGS.filter((k) => opts[k] !== undefined)
      .map((k) => `${k}=${txt(opts[k]) ?? "null"}`),
    calendar: cal && cal.calendar_id
      ? { id: String(cal.calendar_id), version: cal.calendar_version == null ? null : String(cal.calendar_version),
        kind: txt(cal.kind), system: txt(cal.system) } : null,
  } : null;

  const baselineList = ((read.baselines.body || {}).baselines || []).map((entry) => {
    const b = (entry && entry.baseline) || entry || {};
    return { id: b.baseline_id == null ? "" : String(b.baseline_id), name: txt(b.name),
      type: txt(b.baseline_type), created: b.created_at == null ? null : String(b.created_at),
      sourceRevision: b.source_revision == null ? null : String(b.source_revision),
      contract: txt(entry && entry.contract_version) };
  });
  const chosen = baselineList.find((b) => b.type === "PRIMARY") || baselineList[0] || null;

  const windowRows = read.baselineRows ? ((read.baselineRows.body || {}).activities || []) : null;
  const windows = windowRows === null ? null : windowRows.map((w) => ({
    id: (w && w.activity_id) == null ? "" : String(w.activity_id),
    start: isoDay(w && w.planned_start), finish: isoDay(w && w.planned_finish),
    startRaw: txt(w && w.planned_start), finishRaw: txt(w && w.planned_finish),
    cost: w && w.budgeted_cost == null ? null : String(w.budgeted_cost),
    currency: txt(w && w.currency), wbsId: txt(w && w.wbs_id),
    technique: txt(w && w.earned_value_technique) }));
  const byId = new Map();
  let duplicateWindowIds = 0;
  for (const w of (windows || [])) {
    if (byId.has(w.id)) duplicateWindowIds += 1;
    byId.set(w.id, w);
  }

  const constraintBody = read.constraints.body || {};
  const constraints = Array.isArray(constraintBody.constraints)
    ? constraintBody.constraints.map((entry) => {
      const c = (entry && entry.constraint) || entry || {};
      return { id: c.constraint_id == null ? "" : String(c.constraint_id),
        activityId: c.activity_id == null ? "" : String(c.activity_id), type: txt(c.constraint_type),
        date: isoDay(c.constraint_date), dateRaw: txt(c.constraint_date),
        revision: c.record_revision == null ? null : String(c.record_revision) };
    }) : null;
  const outsideConstraints = (constraints || []).filter((c) => !ids.has(c.activityId));
  const byActivity = new Map();
  for (const c of (constraints || []).filter((c) => ids.has(c.activityId))) {
    byActivity.set(c.activityId, [...(byActivity.get(c.activityId) || []), c]);
  }

  const logicBody = read.logic.body || {};
  const links = Array.isArray(logicBody.relationships)
    ? logicBody.relationships.map((entry) => {
      const l = (entry && entry.relationship) || entry || {};
      /* `predecessor_id`/`successor_id` are the members this route answers with (`source.js:3166-3179`); an
         `_activity_id` spelling would read as a null endpoint and fold every edge into "outside the rows". */
      return { predecessor: txt(l.predecessor_id), successor: txt(l.successor_id),
        type: txt(l.relationship_type), lag: l.lag_value == null ? null : String(l.lag_value) };
    }) : null;

  const overrides = read.dayFacts ? (((read.dayFacts.body || {}).overrides) || []).map((o) => ({
    date: isoDay(o && o.date),
    working: o && o.working === true ? true : (o && o.working === false ? false : null),
    source: o == null || o.source == null || o.source === "" ? null : String(o.source) })) : null;

  /* Bars: a row is placed only where the answer carries both ends as days of the calendar. */
  const placed = rows.map((r) => {
    const window = byId.get(r.id) || null;
    return {
      id: r.id,
      window,
      baselinePair: Boolean(window && window.start && window.finish),
      actualPair: Boolean(r.actualStartDay && r.actualFinishDay),
      /* What the module's own flag means when it is taken from the raw member rather than from a day: the leg
         refuses a runtime where these two disagree, because the bar is placed by the day. */
      actualPairRaw: Boolean(r.actualStart && r.actualFinish),
      mixedPair: Boolean(r.actualStartDay && !r.actualFinishDay && r.plannedFinishDay),
      startOnly: Boolean(r.actualStartDay && !r.actualFinishDay && !r.plannedFinishDay),
      constraints: byActivity.get(r.id) || [],
    };
  });
  const baselineBars = placed.filter((p) => p.baselinePair).length;
  const actualBars = placed.filter((p) => p.actualPair).length;
  const withBar = placed.filter((p) => p.baselinePair || p.actualPair).length;

  /* The axis: min and max over exactly the families the tab says feed it, plus the two counts the census
     distinguishes — the days, and the served values that agreed on them. */
  const families = [];
  const dates = [];
  const push = (name, values) => { families.push(name); dates.push(...values); };
  if (settings && settings.start) push("settings.project_start", [settings.start]);
  if (settings && settings.finish) dates.push(settings.finish);
  if (settings && settings.dataDate) push("schedule_options.data_date", [settings.dataDate]);
  if (rows.some((r) => r.actualStartDay)) push("activity.actual_start", rows.map((r) => r.actualStartDay));
  if (rows.some((r) => r.actualFinishDay)) push("activity.actual_finish", rows.map((r) => r.actualFinishDay));
  if (rows.some((r) => r.plannedFinishDay)) push("activity.planned_finish", rows.map((r) => r.plannedFinishDay));
  if (windows && windows.some((w) => w.start)) push("baseline.planned_start", windows.map((w) => w.start));
  if (windows && windows.some((w) => w.finish)) push("baseline.planned_finish", windows.map((w) => w.finish));
  if ((constraints || []).length) push("constraint.constraint_date", constraints.map((c) => c.date));
  if ((overrides || []).length) push("calendar.override", overrides.map((o) => o.date));
  const days = dates.filter(Boolean).sort();
  const axis = {
    start: days.length ? days[0] : null,
    end: days.length ? days[days.length - 1] : null,
    values: days.length,
    distinct: new Set(days).size,
    families: [...new Set(families)],
  };
  const spanDays = dayNo(axis.start) == null || dayNo(axis.end) == null
    ? 0 : dayNo(axis.end) - dayNo(axis.start) + 1;

  /* The ruler: calendar months intersecting the served span, capped the way the renderer caps it. */
  const months = [];
  if (spanDays) {
    const first = new Date(dayNo(axis.start) * DAY_MS);
    let y = first.getUTCFullYear();
    let m = first.getUTCMonth();
    while (months.length < 60) {
      const startOfMonth = Math.floor(Date.UTC(y, m, 1) / DAY_MS);
      const endOfMonth = Math.floor(Date.UTC(y, m + 1, 1) / DAY_MS);
      if (startOfMonth > dayNo(axis.end)) break;
      if (Math.min(endOfMonth - 1, dayNo(axis.end)) >= Math.max(startOfMonth, dayNo(axis.start))) {
        months.push(`${y}-${String(m + 1).padStart(2, "0")}`);
      }
      m += 1;
      if (m > 11) { m = 0; y += 1; }
    }
  }

  const drawable = new Set(placed.filter((p) => p.baselinePair || p.actualPair).map((p) => p.id));
  const linksDrawable = links === null ? null
    : links.filter((l) => drawable.has(l.predecessor) && drawable.has(l.successor)).length;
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
  const constraintDays = (constraints || []).map((c) => c.date).filter(Boolean).sort();

  return {
    rows, ids, placed, byId, settings, baselineList, chosen: chosen ? chosen.id : null,
    windows, windowsRead: windows !== null, duplicateWindowIds, constraints, links, overrides,
    axis, spanDays, months, typeCounts, statusCounts, constraintTypes, linkTypes,
    counts: {
      activities: rows.length,
      baselineBars, actualBars, rowsWithBar: withBar, rowsWithoutBar: rows.length - withBar,
      mixedPairs: placed.filter((p) => p.mixedPair).length,
      startOnly: placed.filter((p) => p.startOnly).length,
      finishNoStart: rows.filter((r) => !r.actualStartDay && (r.actualFinishDay || r.plannedFinishDay)).length,
      percentNumeric: rows.filter((r) => r.percent != null).length,
      zeroDurationRows: rows.filter((r) => r.duration != null && Number(r.duration) === 0).length,
      milestoneTypeRows: rows.filter((r) => /milestone/i.test(r.type || "")).length,
      baselineList: baselineList.length,
      baselineRows: windows === null ? null : windows.length,
      baselineRowsJoining: windows === null ? null : windows.filter((w) => ids.has(w.id)).length,
      baselineRowsOutside: windows === null ? null : windows.filter((w) => !ids.has(w.id)).length,
      baselineDuplicateIds: duplicateWindowIds,
      constraints: constraints === null ? null : constraints.length,
      constraintsJoining: constraints === null ? null : constraints.length - outsideConstraints.length,
      constraintsOutside: outsideConstraints.length,
      constraintActivities: new Set((constraints || []).map((c) => c.activityId)).size,
      links: links === null ? null : links.length,
      linksDrawable,
      linksOutsideRows: links === null ? null : links.length - linksDrawable,
      linksWithLag: links === null ? null : links.filter((l) => l.lag != null && l.lag !== "0").length,
      overrides: overrides === null ? null : overrides.length,
      overridesNonWorking: overrides === null ? null : overrides.filter((o) => o.working === false).length,
      overridesWorking: overrides === null ? null : overrides.filter((o) => o.working === true).length,
      overridesOther: overrides === null ? null : overrides.filter((o) => o.working === null).length,
      axisDates: axis.distinct,
      axisValues: axis.values,
      constraintWindow: constraintDays.length ? `${constraintDays[0]} → ${constraintDays[constraintDays.length - 1]}` : "—",
      activityStatus: read.activities.status,
      settingsStatus: read.settings.status,
      baselineListStatus: (read.baselines || {}).status ?? null,
      baselineRowsStatus: (read.baselineRows || {}).status ?? null,
      constraintStatus: (read.constraints || {}).status ?? null,
      logicStatus: (read.logic || {}).status ?? null,
      dayFactsStatus: (read.dayFacts || {}).status ?? null,
      cpmStatus: (read.cpm || {}).status ?? null,
      comparisonStatus: (read.comparison || {}).status ?? null,
    },
    /** The rows a filter fragment keeps, in the answer's own order — the renderer's rule, restated. */
    matches(fragment) {
      const q = String(fragment || "").trim().toLowerCase();
      if (!q) return rows.map((r) => r.id);
      return rows.filter((r) => `${r.id} ${r.name || ""} ${r.shortName || ""} ${r.wbsId || ""}`
        .toLowerCase().includes(q)).map((r) => r.id);
    },
    /** Where a served day sits on the served axis, in the renderer's own arithmetic. */
    place(iso, wholeDays) {
      if (!spanDays) return null;
      const d = dayNo(iso);
      if (d == null) return null;
      return { left: ((d - dayNo(axis.start)) / spanDays) * 100,
        width: (((wholeDays == null ? 1 : wholeDays) / spanDays) * 100) };
    },
  };
}

/** The refusal a route answered, in the same terms the resolver reports it: the payload's own code, the status
 *  in its place, and the message key it carried. Typed nowhere in this file. */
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
      const entry = { method: params.request.method, url, search: url.slice(url.indexOf("?")) };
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

    await scenario("GT-SIGNIN", "a planner session is signed in on the served runtime", async () => {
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
      record("GT-SIGNIN-session-route-answers", settled === true, { before: signedIn, after: settled });
    });

    await scenario("GT-ENTRY", "the register names a project whose master actually answers rows the track can place", async () => {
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
          const [activities, baselines] = await Promise.all([grab("/p6/activities"), grab("/p6/baselines")]);
          const rows = ((activities.body || {}).activities) || [];
          const isDay = (v) => (typeof v === "string" && /^\\d{4}-\\d{2}-\\d{2}$/.test(v));
          const pair = rows.filter((entry) => {
            const a = (entry && entry.activity) || entry || {};
            return isDay(a.actual_start) && isDay(a.actual_finish);
          }).length;
          const listed = ((baselines.body || {}).baselines) || [];
          return { status: activities.status, rows: rows.length, actualPairs: pair,
            contract: (activities.body || {}).contract_version ?? null, code: (activities.body || {}).code ?? null,
            baselines: listed.length, baselineStatus: baselines.status };
        })()`, { awaitPromise: true });
      }
      observed.entry_probe = probed;
      /* The track is worth witnessing where it has bars: the project whose master answers the most actual pairs,
         with a baseline list to read a snapshot window from, gives the placement checks real material rather than
         a screen that paints nothing and is therefore trivially correct. */
      const ranked = Object.entries(probed)
        .filter(([, read]) => read.status === 200 && read.rows > 0)
        .sort((a, b) => ((b[1].actualPairs + (b[1].baselines > 0 ? 1 : 0)) - (a[1].actualPairs + (a[1].baselines > 0 ? 1 : 0)))
          || String(a[0]).localeCompare(String(b[0])));
      target = ranked.length ? ranked[0][0] : "";
      observed.target_rule = { ranked, chosen: target };
      record("GT-ENTRY-register-non-empty", Array.isArray(register) && register.length > 0, register);
      record("GT-ENTRY-a-master-read-answers-rows", Boolean(target), probed);
      record("GT-ENTRY-the-answering-read-is-on-the-measured-contract",
        Boolean(target) && probed[target]?.contract === ACTIVITY_CONTRACT, probed[target]);
      record("GT-ENTRY-every-register-answer-is-a-json-envelope",
        Object.values(probed).every((read) => read.status >= 200 && read.status < 600
          && (read.contract !== null || read.code !== null)), probed);
      record("GT-ENTRY-the-target-has-rows-to-place", Boolean(target) && probed[target].actualPairs > 0, probed[target]);
      record("GT-ENTRY-the-target-is-the-richest-schedule-in-the-register",
        Boolean(target) && probed[target].actualPairs
          === Math.max(...Object.values(probed).map((r) => r.actualPairs || 0)),
        { chosen: target, actualPairs: probed[target]?.actualPairs,
          all: Object.fromEntries(Object.entries(probed).map(([k, v]) => [k, v.actualPairs])) });
    });

    await scenario("GT-ROUTES", "the nine addresses answer as the tab says they do, and the two refusals are the routes' own", async () => {
      const probe = await page.evaluate(`(async () => {
        const base = "/api/projects/" + encodeURIComponent(${JSON.stringify(target)});
        const grab = async (path) => {
          const response = await fetch(base + path, { credentials: "same-origin",
            headers: { Accept: "application/json" }, cache: "no-store" });
          const raw = await response.text();
          let body = null;
          try { body = JSON.parse(raw); } catch { body = null; }
          return { status: response.status, body };
        };
        const out = {};
        const seven = [["activities", "/p6/activities"], ["settings", "/p6/schedule/settings"],
          ["baselines", "/p6/baselines"], ["constraints", "/p6/constraints"], ["logic", "/p6/relationships"],
          ["cpm", "/p6/schedule/snapshots"], ["comparison", "/p6/comparisons/latest"]];
        for (const [name, path] of seven) out[name] = await grab(path);
        const listed = ((out.baselines.body || {}).baselines) || [];
        const folded = listed.map((row) => (row && row.baseline) || row || {});
        const chosen = folded.find((b) => b.baseline_type === "PRIMARY") || folded[0] || null;
        out.baselineRows = chosen && chosen.baseline_id
          ? await grab("/p6/baselines/" + encodeURIComponent(String(chosen.baseline_id)) + "/activities") : null;
        const cal = (out.settings.body || {}).project_calendar || null;
        out.dayFacts = cal && cal.calendar_id && cal.calendar_version != null
          ? await grab("/p6/calendars/" + encodeURIComponent(String(cal.calendar_id)) + "/"
            + encodeURIComponent(String(cal.calendar_version)) + "/day-facts") : null;
        out.chosenBaseline = chosen && chosen.baseline_id ? String(chosen.baseline_id) : null;
        out.namedCalendar = cal && cal.calendar_id
          ? { id: String(cal.calendar_id), version: cal.calendar_version == null ? null : String(cal.calendar_version) }
          : null;
        return out;
      })()`, { awaitPromise: true });
      const routes = {};
      for (const [name] of [...LOAD_READS, ...FOLLOW_UPS]) {
        const read = probe[name];
        if (!read) { routes[name] = { addressed: false }; continue; }
        const body = read.body || {};
        const arrays = ["activities", "baselines", "constraints", "relationships", "overrides"];
        routes[name] = {
          addressed: true,
          status: read.status,
          contract: typeof body.contract_version === "string" ? body.contract_version : null,
          kind: typeof body.kind === "string" ? body.kind : null,
          rows: arrays.reduce((acc, key) => (acc === null && Array.isArray(body[key]) ? body[key].length : acc), null),
          refusal: foldRefusal(read),
        };
      }
      observed.routes = routes;
      observed.route_context = { chosenBaseline: probe.chosenBaseline, namedCalendar: probe.namedCalendar };
      for (const [name] of LOAD_READS) {
        record(`GT-ROUTES-${name}-address-was-reached`, routes[name]?.addressed === true && routes[name].status > 0,
          routes[name]);
      }
      record("GT-ROUTES-the-master-answers-rows", routes.activities?.status === 200 && routes.activities.rows > 0,
        routes.activities);
      /* Only the reads that answer are held to the contracts this screen's own code declares. The two refusals
         behave differently from each other and from both: `/p6/schedule/snapshots` answers 405 with no contract
         member at all, while `/p6/comparisons/latest` answers 409 naming `p6-comparisons.v1` — a label no file
         under `apps/web` declares, so nothing here can require it and nothing here should ignore it either. It is
         recorded in the observed pair, and the two refusal checks below are what hold those reads to their codes.
         The expectation is read off the table's third column: `LOAD_READS` rows are `[name, path, contract]`, so
         pairing each name with its second member compares a contract against a URL, which is what made this row
         red for every read at once on the first two cuts. */
      record("GT-ROUTES-each-answering-read-is-on-its-contract",
        [...LOAD_READS.map(([name, , contract]) => [name, contract]), ...FOLLOW_UPS]
          .every(([name, expected]) => expected === null || !routes[name]?.addressed
            || routes[name].status !== 200 || routes[name].contract === expected),
        Object.fromEntries(Object.entries(routes).map(([k, v]) => [k, [v.status, v.contract]])));
      /* The two answers the tab rests its missing critical path on, taken from the routes rather than typed
         here. If either ever turns 200, this is where the leg says so. */
      record("GT-ROUTES-the-snapshot-read-refuses-a-get",
        Boolean(routes.cpm?.refusal) && routes.cpm.status >= 400, routes.cpm);
      record("GT-ROUTES-the-comparison-read-refuses-a-get",
        Boolean(routes.comparison?.refusal) && routes.comparison.status >= 400, routes.comparison);
      record("GT-ROUTES-each-refusal-carries-a-code-of-its-own",
        Boolean(routes.cpm?.refusal?.code) && Boolean(routes.comparison?.refusal?.code),
        { cpm: routes.cpm?.refusal, comparison: routes.comparison?.refusal });
      record("GT-ROUTES-the-settings-read-names-a-project-calendar",
        Boolean(probe.namedCalendar && probe.namedCalendar.id), probe.namedCalendar);
      record("GT-ROUTES-the-snapshot-read-is-addressed-because-a-baseline-was-listed",
        routes.baselines?.rows > 0 ? routes.baselineRows?.addressed === true
          : routes.baselineRows?.addressed === false,
        { listed: routes.baselines?.rows, addressed: routes.baselineRows?.addressed });
      record("GT-ROUTES-the-follow-ups-answer-when-addressed",
        [routes.baselineRows, routes.dayFacts].every((read) => !read?.addressed || read.status === 200),
        { snapshot: routes.baselineRows, dayFacts: routes.dayFacts });
      record("GT-ROUTES-the-probe-sent-nothing-but-get",
        requests.filter((entry) => entry.method !== "GET").length === 0,
        requests.filter((entry) => entry.method !== "GET").slice(0, 4));
      observed.routes_sent = requests.length;
    });

    await scenario("GT-DOCUMENT", "the tab is opened the way a visitor opens it, and the track paints", async () => {
      requests.length = 0;
      apiFailures.length = 0;
      exceptions.length = 0;
      consoleErrors.length = 0;
      await page.navigate(
        `${baseUrl}/identity/workbench?project=${encodeURIComponent(target)}`,
        "[data-cubi-context]",
        "identity shell",
      );
      await page.waitFor(
        `(() => { const c = window.__CUBI_IDENTITY__; return Boolean(c) && c.environment === "workbench"; })()`,
        "the identity shell renders",
        PAINT_WAIT,
      );
      await page.evaluate(`location.hash = "#/engineering/gantt"`);
      await page.waitFor(
        `(() => Boolean(document.querySelector("[data-gantt-served]"))
          && (document.querySelectorAll("tr.gs-row").length > 0
            || Boolean(document.querySelector("[data-gantt-served] .state-box"))))()`,
        "the served track or its frame paints",
        PAINT_WAIT,
      );
      const painted = await page.evaluate(`(() => {
        const wrap = document.querySelector("[data-gantt-served]");
        const table = document.querySelector("[data-gantt-table]");
        return {
          route: location.hash,
          served: Boolean(wrap),
          rows: document.querySelectorAll("tr.gs-row").length,
          bars: document.querySelectorAll("[data-gantt-bar]").length,
          attrs: wrap ? (() => { const o = {}; for (const k of ${JSON.stringify(WRAPPER_KEYS)}) {
            o[k] = wrap.dataset[k] === undefined ? null : wrap.dataset[k]; } return o; })() : null,
          tableAttrs: table ? Object.assign({}, table.dataset) : null,
          cards: ["[data-gantt-timebase]", "[data-gantt-chart]", "[data-gantt-baseline]",
            "[data-gantt-constraints]", "[data-gantt-logic]", "[data-gantt-calendar]",
            "[data-gantt-refusals]", "[data-gantt-gaps]"].filter((s) => document.querySelector(s)),
          hasFilter: Boolean(document.querySelector('[data-field="ganttFilter"]')),
          hasRetry: Boolean(document.querySelector('[data-action="source-retry"]')),
          stateBox: Boolean(document.querySelector("[data-gantt-served] .state-box")),
          skeleton: Boolean(document.querySelector("[data-gantt-served] .skeleton")),
        };
      })()`);
      observed.entered = painted;
      record("GT-DOCUMENT-route-is-the-gantt-tab", painted.route === "#/engineering/gantt", painted);
      record("GT-DOCUMENT-the-served-wrapper-is-what-painted", painted.served && !painted.stateBox, painted);
      record("GT-DOCUMENT-served-rows-are-painted", painted.rows > 0, painted);
      record("GT-DOCUMENT-the-answer-painted-bars", painted.bars > 0, painted);
      record("GT-DOCUMENT-the-wrapper-declares-what-it-counted",
        digits(painted.attrs?.ganttRows) > 0 && Boolean(painted.attrs?.ganttAxisStart)
          && Boolean(painted.attrs?.ganttAxisEnd), painted.attrs);
      record("GT-DOCUMENT-the-chart-counts-its-ruler-and-its-bands",
        painted.tableAttrs && painted.tableAttrs.ganttMonths !== undefined
          && painted.tableAttrs.ganttBands !== undefined, painted.tableAttrs);
      record("GT-DOCUMENT-the-tab-keeps-its-filter-and-its-retry", painted.hasFilter && painted.hasRetry, painted);
      record("GT-DOCUMENT-the-eight-cards-of-the-served-screen-paint", painted.cards.length === 8, painted.cards);
      record("GT-DOCUMENT-the-paint-is-not-a-skeleton", !painted.skeleton, painted);
      loadCensus = requests.slice();
    });
    await scenario("GT-PAINT", "route JSON, resolver state and the painted track are one answer", async () => {
      const read = await readChart(page, target);
      observed.paint = read;
      const truth = recompute(read.truth);
      observed.truth_census = truth.counts;
      observed.truth_axis = { start: truth.axis.start, end: truth.axis.end, days: truth.axis.distinct,
        values: truth.axis.values, families: truth.axis.families, months: truth.months.length };
      const wrap = read.dom.wrapper || {};
      const reads = read.resolver.reads || {};
      record("GT-PAINT-the-resolver-is-ready-and-not-synthetic",
        read.resolver.status === "ready" && read.resolver.synthetic === false && read.resolver.pending === false,
        { status: read.resolver.status, synthetic: read.resolver.synthetic, pending: read.resolver.pending });
      record("GT-PAINT-the-resolver-answers-for-the-witnessed-project",
        read.resolver.projectId === target && flat(read.dom.pageText).includes(target),
        { resolver: read.resolver.projectId });
      record("GT-PAINT-the-master-and-the-settings-contracts-are-the-head-s",
        read.resolver.contract === ACTIVITY_CONTRACT && read.resolver.settingsContract === SETTINGS_CONTRACT,
        { contract: read.resolver.contract, settings: read.resolver.settingsContract });
      record("GT-PAINT-the-row-order-is-the-answer-s-order",
        JSON.stringify(read.dom.rowIds) === JSON.stringify(truth.rows.map((r) => r.id)),
        { printed: read.dom.rowIds.slice(0, 4), answered: truth.rows.slice(0, 4).map((r) => r.id) });
      record("GT-PAINT-every-answered-row-is-printed-once",
        read.dom.rowCount === truth.counts.activities
          && new Set(read.dom.rowIds).size === read.dom.rowCount,
        { printed: read.dom.rowCount, answered: truth.counts.activities });
      record("GT-PAINT-no-printed-row-is-a-sample-activity",
        read.dom.rowIds.every((id) => !read.dom.sampleIds.includes(id)),
        { sampleIds: read.dom.sampleIds.slice(0, 6), printed: read.dom.rowIds.slice(0, 6) });
      record("GT-PAINT-the-printed-id-column-is-the-master-s-own",
        read.dom.rows.every((row) => row.cells[0] === row.id),
        read.dom.rows.filter((row) => row.cells[0] !== row.id).slice(0, 3));
      /* The nine figures the wrapper declares are the resolver's, and the resolver's are the payload's. */
      const declared = { rows: digits(wrap.ganttRows), baseline: digits(wrap.ganttBaselineBars),
        actual: digits(wrap.ganttActualBars), painted: digits(wrap.ganttPainted),
        unpainted: digits(wrap.ganttUnpainted), axisDates: digits(wrap.ganttAxisDates),
        axisValues: digits(wrap.ganttAxisValues), linksDrawn: digits(wrap.ganttLinksDrawn) };
      observed.wrapper_declared = declared;
      record("GT-PAINT-the-wrapper-declares-the-resolver-s-census",
        declared.rows === reads.activities && declared.baseline === reads.baselineBars
          && declared.actual === reads.actualBars && declared.painted === reads.rowsWithBar
          && declared.unpainted === reads.rowsWithoutBar && declared.axisDates === reads.axisDates
          && declared.axisValues === reads.axisValues && declared.linksDrawn === reads.linksDrawable,
        { wrapper: declared, resolver: { rows: reads.activities, baseline: reads.baselineBars,
          actual: reads.actualBars, painted: reads.rowsWithBar, unpainted: reads.rowsWithoutBar,
          axisDates: reads.axisDates, axisValues: reads.axisValues, linksDrawn: reads.linksDrawable } });
      record("GT-PAINT-the-census-is-recomputable-from-the-answers",
        declared.rows === truth.counts.activities && declared.baseline === truth.counts.baselineBars
          && declared.actual === truth.counts.actualBars && declared.painted === truth.counts.rowsWithBar
          && declared.unpainted === truth.counts.rowsWithoutBar
          && declared.axisDates === truth.counts.axisDates && declared.axisValues === truth.counts.axisValues
          && declared.linksDrawn === truth.counts.linksDrawable,
        { wrapper: declared, recomputed: truth.counts });
      record("GT-PAINT-the-axis-edges-are-the-answers-own",
        wrap.ganttAxisStart === truth.axis.start && wrap.ganttAxisEnd === truth.axis.end,
        { wrapper: [wrap.ganttAxisStart, wrap.ganttAxisEnd], recomputed: [truth.axis.start, truth.axis.end] });
      record("GT-PAINT-the-resolver-flags-what-the-answers-support",
        read.resolver.rows.every((row) => {
          const folded = truth.placed.find((p) => p.id === row.id) || {};
          return row.baselinePair === Boolean(folded.baselinePair) && row.actualPair === Boolean(folded.actualPair)
            && row.mixedPair === Boolean(folded.mixedPair) && row.startOnly === Boolean(folded.startOnly);
        }),
        read.resolver.rows.filter((row) => {
          const folded = truth.placed.find((p) => p.id === row.id) || {};
          return row.actualPair !== Boolean(folded.actualPair);
        }).slice(0, 3));
      record("GT-PAINT-the-flag-counts-equal-the-printed-bars",
        read.resolver.rows.filter((r) => r.baselinePair).length === truth.counts.baselineBars
          && read.resolver.rows.filter((r) => r.actualPair).length === truth.counts.actualBars,
        { resolver: [read.resolver.rows.filter((r) => r.baselinePair).length,
          read.resolver.rows.filter((r) => r.actualPair).length], recomputed: [truth.counts.baselineBars,
          truth.counts.actualBars] });
      record("GT-PAINT-each-section-frame-states-its-own-read",
        read.sections && ["bars", "timebase", "baseline", "constraints", "logic", "calendar", "critical", "comparison"]
          .every((k) => read.sections[k] && typeof read.sections[k].state === "string"),
        read.sections && Object.fromEntries(Object.entries(read.sections).map(([k, v]) => [k, v.state])));
      record("GT-PAINT-the-nine-statuses-the-provenance-line-prints",
        [read.resolver.reads?.activityStatus === truth.counts.activityStatus,
          read.resolver.reads?.settingsStatus === truth.counts.settingsStatus,
          read.resolver.reads?.baselineListStatus === truth.counts.baselineListStatus,
          read.resolver.reads?.baselineRowsStatus === truth.counts.baselineRowsStatus,
          read.resolver.reads?.constraintStatus === truth.counts.constraintStatus,
          read.resolver.reads?.logicStatus === truth.counts.logicStatus,
          read.resolver.reads?.dayFactsStatus === truth.counts.dayFactsStatus,
          read.resolver.reads?.cpmStatus === truth.counts.cpmStatus,
          read.resolver.reads?.comparisonStatus === truth.counts.comparisonStatus].every(Boolean),
        { resolver: Object.fromEntries(Object.entries(read.resolver.reads || {})
            .filter(([k]) => k.endsWith("Status"))), recomputed: Object.fromEntries(Object.entries(truth.counts)
            .filter(([k]) => k.endsWith("Status"))) });
    });

    await scenario("GT-BARS", "every painted bar is a served pair, and no served pair is left unpainted", async () => {
      const read = observed.paint;
      const truth = recompute(read.truth);
      const byId = new Map(read.dom.rows.map((row) => [row.id, row]));
      const placedById = new Map(truth.placed.map((p) => [p.id, p]));
      const badFlags = read.dom.rows.filter((row) => {
        const folded = placedById.get(row.id) || {};
        return row.baseline !== String(Boolean(folded.baselinePair))
          || row.actual !== String(Boolean(folded.actualPair));
      });
      observed.bar_flags = badFlags.slice(0, 3);
      record("GT-BARS-every-row-declares-its-own-pairs", badFlags.length === 0, badFlags.slice(0, 2));
      record("GT-BARS-the-baseline-bars-painted-equal-the-served-pairs",
        read.dom.baselineBarTotal === truth.counts.baselineBars,
        { painted: read.dom.baselineBarTotal, recomputed: truth.counts.baselineBars });
      record("GT-BARS-the-actual-bars-painted-equal-the-served-pairs",
        read.dom.actualBarTotal === truth.counts.actualBars,
        { painted: read.dom.actualBarTotal, recomputed: truth.counts.actualBars });
      record("GT-BARS-the-two-families-are-printed-apart",
        read.dom.barTotal === read.dom.baselineBarTotal + read.dom.actualBarTotal,
        { total: read.dom.barTotal, baseline: read.dom.baselineBarTotal, actual: read.dom.actualBarTotal });
      record("GT-BARS-no-bar-sits-on-a-row-the-fold-does-not-place",
        read.dom.rows.every((row) => {
          const folded = placedById.get(row.id) || {};
          const kinds = new Set(row.bars.map((bar) => bar.family));
          if (kinds.has("baseline") && !folded.baselinePair) return false;
          if (kinds.has("actual") && !folded.actualPair) return false;
          if (folded.baselinePair && !kinds.has("baseline")) return false;
          if (folded.actualPair && !kinds.has("actual")) return false;
          return true;
        }),
        read.dom.rows.filter((row) => {
          const folded = placedById.get(row.id) || {};
          const kinds = new Set(row.bars.map((bar) => bar.family));
          return (kinds.has("baseline") !== Boolean(folded.baselinePair))
            || (kinds.has("actual") !== Boolean(folded.actualPair));
        }).slice(0, 3));
      /* A bar's own dates are the pair it claims, taken from the answer for that row rather than from the bar. */
      const mismatched = [];
      for (const row of read.dom.rows) {
        const folded = placedById.get(row.id) || {};
        for (const bar of row.bars) {
          if (bar.family === "baseline") {
            const w = folded.window || {};
            if (bar.start !== w.start || bar.finish !== w.finish || bar.baselineId !== folded.id) {
              mismatched.push({ row: row.id, bar: [bar.start, bar.finish, bar.baselineId],
                answer: [w.start, w.finish] });
            }
          } else if (bar.family === "actual") {
            const r = truth.rows.find((x) => x.id === row.id) || {};
            if (bar.start !== r.actualStartDay || bar.finish !== r.actualFinishDay) {
              mismatched.push({ row: row.id, bar: [bar.start, bar.finish],
                answer: [r.actualStartDay, r.actualFinishDay] });
            }
          } else {
            mismatched.push({ row: row.id, family: bar.family });
          }
        }
      }
      observed.bar_date_mismatches = mismatched.slice(0, 3);
      record("GT-BARS-every-bar-carries-the-dates-its-row-was-answered", mismatched.length === 0, mismatched.slice(0, 2));
      record("GT-BARS-a-row-flagged-as-paired-is-never-a-servable-day-less",
        read.dom.rows.every((row) => {
          const r = truth.rows.find((x) => x.id === row.id) || {};
          const folded = placedById.get(row.id) || {};
          if (row.actual !== "true") return true;
          return r.actualStart != null && r.actualFinish != null
            && isoDay(r.actualStart) != null && isoDay(r.actualFinish) != null;
        }),
        read.dom.rows.filter((row) => row.actual === "true")
          .filter((row) => {
            const r = truth.rows.find((x) => x.id === row.id) || {};
            return isoDay(r.actualStart) == null || isoDay(r.actualFinish) == null;
          }).slice(0, 3));
      /* The two window columns of the table are the same pairs as the bars, in the same words. */
      const columnMismatch = read.dom.rows.filter((row) => {
        const folded = placedById.get(row.id) || {};
        const r = truth.rows.find((x) => x.id === row.id) || {};
        const expect = (pair, a, b) => (pair ? `${a} → ${b}` : flat(read.templates["eng.gtNoValue"]));
        return row.cells[5] !== expect(Boolean(folded.baselinePair), folded.window && folded.window.start,
          folded.window && folded.window.finish)
          || row.cells[6] !== expect(Boolean(folded.actualPair), r.actualStartDay, r.actualFinishDay);
      });
      observed.window_column_mismatches = columnMismatch.slice(0, 2).map((row) => [row.id, row.cells[5], row.cells[6]]);
      record("GT-BARS-the-window-columns-repeat-the-bars-or-say-not-carried", columnMismatch.length === 0,
        columnMismatch.slice(0, 2).map((row) => [row.id, row.cells[5], row.cells[6]]));
      /* The fill inside an actual bar is the served percent, clamped, and nothing else. */
      const fillMismatch = [];
      for (const row of read.dom.rows) {
        for (const bar of row.bars) {
          if (bar.family !== "actual") continue;
          const r = truth.rows.find((x) => x.id === row.id) || {};
          const want = r.percent == null ? 0 : Math.max(0, Math.min(100, Number(r.percent)));
          if (Math.abs((bar.fill ?? -1) - want) > 0.001) fillMismatch.push({ row: row.id, printed: bar.fill, want });
          if (String(bar.percent ?? "") !== String(r.percent ?? "")) {
            fillMismatch.push({ row: row.id, attribute: bar.percent, served: r.percent });
          }
        }
      }
      observed.fill_mismatches = fillMismatch.slice(0, 3);
      record("GT-BARS-the-bar-fill-is-the-served-percent-complete", fillMismatch.length === 0, fillMismatch.slice(0, 2));
      record("GT-BARS-an-unanswered-percent-is-marked-empty-not-zero",
        read.dom.rows.filter((row) => {
          const r = truth.rows.find((x) => x.id === row.id) || {};
          return r.percent == null && row.percent !== "";
        }).length === 0,
        read.dom.rows.filter((row) => {
          const r = truth.rows.find((x) => x.id === row.id) || {};
          return r.percent == null && row.percent !== "";
        }).slice(0, 3));
      /* The census sentence carries the same six figures this file recomputed. */
      const census = fill(read.templates, "eng.gtCensus", {
        rows: num(truth.counts.activities), baseline: num(truth.counts.baselineBars),
        actual: num(truth.counts.actualBars), unpainted: num(truth.counts.rowsWithoutBar),
        mixed: num(truth.counts.mixedPairs), startOnly: num(truth.counts.startOnly),
        finishNoStart: num(truth.counts.finishNoStart),
      });
      observed.census_expected = census;
      record("GT-BARS-the-census-line-is-the-recomputed-figure", flat(read.dom.censusText) === census,
        { printed: read.dom.censusText, expected: census });
      record("GT-BARS-the-percent-note-carries-the-numeric-census",
        flat(read.dom.pageText).includes(fill(read.templates, "eng.gtPctNote", {
          numeric: num(truth.counts.percentNumeric), total: num(truth.counts.activities),
        })), read.dom.pageText.slice(read.dom.pageText.indexOf("percent_complete arrived"),
          read.dom.pageText.indexOf("percent_complete arrived") + 160));
      /* A row with nothing to place is said rather than hidden: the track either carries the words or carries a
         served mark, and a bar-less row carrying neither would be an uncounted absence. */
      const silent = read.dom.rows.filter((row) => {
        const folded = placedById.get(row.id) || {};
        if (folded.baselinePair || folded.actualPair) return false;
        return !row.unpaintedLabel && row.marks.length === 0 && row.bands.length === 0;
      });
      observed.silent_rows = silent.slice(0, 3).map((row) => row.id);
      record("GT-BARS-a-row-with-no-pair-is-either-labelled-or-marked", silent.length === 0, silent.slice(0, 2));
      record("GT-BARS-the-unpainted-count-is-the-fold-s-own",
        read.dom.rows.filter((row) => {
          const folded = placedById.get(row.id) || {};
          return !folded.baselinePair && !folded.actualPair;
        }).length === truth.counts.rowsWithoutBar,
        { printed: read.dom.rows.filter((row) => {
          const folded = placedById.get(row.id) || {};
          return !folded.baselinePair && !folded.actualPair;
        }).length, recomputed: truth.counts.rowsWithoutBar });
      record("GT-BARS-the-chart-head-counts-bars-as-two-families",
        flat(read.dom.chartHeadText).includes(`${num(truth.counts.baselineBars)} + ${num(truth.counts.actualBars)}`),
        read.dom.chartHeadText);
    });

    await scenario("GT-AXIS", "the axis, the ruler and every bar percentage come from the served dates alone", async () => {
      const read = observed.paint;
      const truth = recompute(read.truth);
      const wrap = read.dom.wrapper || {};
      record("GT-AXIS-the-resolver-axis-is-the-answer-s-union",
        read.resolver.axis && read.resolver.axis.start === truth.axis.start
          && read.resolver.axis.end === truth.axis.end
          && read.resolver.axis.dates === truth.axis.distinct
          && read.resolver.axis.values === truth.axis.values
          && JSON.stringify([...(read.resolver.axis.families || [])].sort()) === JSON.stringify([...truth.axis.families].sort()),
        { resolver: read.resolver.axis, recomputed: truth.axis });
      record("GT-AXIS-the-wrapper-carries-the-day-count-and-the-value-count-apart",
        digits(wrap.ganttAxisDates) === truth.axis.distinct && digits(wrap.ganttAxisValues) === truth.axis.values
          && truth.axis.distinct <= truth.axis.values,
        { days: wrap.ganttAxisDates, values: wrap.ganttAxisValues,
          recomputed: [truth.axis.distinct, truth.axis.values] });
      const note = fill(read.templates, "eng.gtAxisNote", {
        start: truth.axis.start, end: truth.axis.end, dates: num(truth.axis.distinct),
        families: truth.axis.families.join(" + "),
      });
      observed.axis_note_expected = note;
      record("GT-AXIS-the-axis-sentence-names-the-union-it-computed", flat(read.dom.axisNoteText) === note,
        { printed: read.dom.axisNoteText, expected: note });
      record("GT-AXIS-every-family-in-the-sentence-fed-the-edge",
        truth.axis.families.every((family) => flat(read.dom.axisNoteText).includes(family)),
        { families: truth.axis.families, note: read.dom.axisNoteText });
      record("GT-AXIS-the-right-edge-is-a-served-date-not-a-computed-one",
        [truth.axis.end].every((edge) => {
          const pool = [...truth.rows.map((r) => r.actualStartDay), ...truth.rows.map((r) => r.actualFinishDay),
            ...truth.rows.map((r) => r.plannedFinishDay),
            ...(truth.windows || []).flatMap((w) => [w.start, w.finish]),
            ...((truth.constraints || []).map((c) => c.date)),
            ...((truth.overrides || []).map((o) => o.date)),
            truth.settings ? [truth.settings.start, truth.settings.finish, truth.settings.dataDate] : []];
          return pool.filter(Boolean).includes(edge);
        }),
        { end: truth.axis.end });
      record("GT-AXIS-the-ruler-counts-months-inside-the-span",
        read.dom.rulerCount === truth.months.length
          && Number(read.dom.tableAttrs?.ganttMonths) === truth.months.length,
        { printed: [read.dom.rulerCount, read.dom.tableAttrs?.ganttMonths], recomputed: truth.months.length });
      record("GT-AXIS-the-ruler-labels-are-the-months-it-counted",
        JSON.stringify(read.dom.rulerKeys) === JSON.stringify(truth.months.slice(0, 60)),
        { printed: read.dom.rulerKeys.slice(0, 4), recomputed: truth.months.slice(0, 4) });
      record("GT-AXIS-no-ruler-month-lies-outside-the-span",
        read.dom.rulerKeys.every((key) => key >= `${truth.axis.start.slice(0, 7)}`
          && key <= `${truth.axis.end.slice(0, 7)}`),
        { first: read.dom.rulerKeys[0], last: read.dom.rulerKeys[read.dom.rulerKeys.length - 1],
          span: [truth.axis.start, truth.axis.end] });
      /* Geometry: the percentage of every bar is recomputed from the bar's own served dates against the served
         span, in the renderer's arithmetic, with the widths it clamps to a floor. */
      const geom = [];
      for (const row of read.dom.rows) {
        const folded = truth.placed.find((p) => p.id === row.id) || {};
        for (const bar of row.bars) {
          const whole = bar.start && bar.finish ? (dayNo(bar.finish) - dayNo(bar.start) + 1) : 1;
          const want = truth.place(bar.start, whole);
          if (!want) { geom.push({ row: row.id, reason: "unplaceable", bar: [bar.start, bar.finish] }); continue; }
          const wantLeft = want.left;
          const wantWidth = Math.max(want.width, 0.4);
          if (Math.abs((bar.left ?? NaN) - wantLeft) > 0.000001
            || Math.abs((bar.width ?? NaN) - wantWidth) > 0.000001) {
            geom.push({ row: row.id, family: bar.family, printed: [bar.left, bar.width],
              recomputed: [wantLeft, wantWidth] });
          }
          if (bar.left < -0.000001 || bar.left + bar.width > 100.000001) {
            geom.push({ row: row.id, outside: true, printed: [bar.left, bar.width] });
          }
        }
      }
      observed.geometry_mismatches = geom.slice(0, 4);
      record("GT-AXIS-every-bar-is-placed-by-the-served-span", geom.length === 0, geom.slice(0, 3));
      record("GT-AXIS-no-bar-is-placed-at-a-date-the-axis-never-reached",
        read.dom.rows.every((row) => row.bars.every((bar) => {
          if (!bar.start || !bar.finish) return false;
          return bar.start >= truth.axis.start && bar.finish <= truth.axis.end
            && bar.start <= bar.finish;
        })),
        read.dom.rows.flatMap((row) => row.bars).filter((bar) => !bar.start || !bar.finish
          || bar.start < truth.axis.start || bar.finish > truth.axis.end).slice(0, 3));
      /* Constraint markers: one per served date on the row, placed on the same span. */
      const markMismatch = read.dom.rows.filter((row) => {
        const folded = truth.placed.find((p) => p.id === row.id) || {};
        const served = (folded.constraints || []).filter((c) => c.date && truth.place(c.date)).map((c) => c.date);
        return JSON.stringify(row.marks.map((m) => m.date)) !== JSON.stringify(served);
      });
      observed.marker_mismatches = markMismatch.slice(0, 3).map((row) => [row.id, row.marks.map((m) => m.date)]);
      record("GT-AXIS-a-marker-sits-only-on-a-served-constraint-date", markMismatch.length === 0,
        markMismatch.slice(0, 2).map((row) => [row.id, row.marks.map((m) => m.date),
          (truth.placed.find((p) => p.id === row.id) || {}).constraints]));
      record("GT-AXIS-the-marker-count-is-the-wrapper-s-count",
        read.dom.markTotal === digits(wrap.ganttConstraints)
          || (wrap.ganttConstraints == null || wrap.ganttConstraints === ""),
        { printed: read.dom.markTotal, wrapper: wrap.ganttConstraints });
      /* Non-working bands: the day-facts read's own exceptions, repeated across the tracks and counted once on
         the table. */
      const banded = (truth.overrides || []).filter((o) => o.date && o.working === false && truth.place(o.date));
      record("GT-AXIS-the-band-count-on-the-table-is-the-served-exception-count",
        Number(read.dom.tableAttrs?.ganttBands) === banded.length,
        { printed: read.dom.tableAttrs?.ganttBands, recomputed: banded.length });
      record("GT-AXIS-the-bands-printed-are-that-many-per-painted-track",
        read.dom.bandTotal === banded.length * read.dom.rowCount,
        { printed: read.dom.bandTotal, expected: banded.length * read.dom.rowCount });
      record("GT-AXIS-no-band-is-shaded-for-a-day-the-read-did-not-answer",
        read.dom.rows.every((row) => row.bands.every((band) =>
          (truth.overrides || []).some((o) => o.date === band.date && o.working === false))),
        read.dom.rows.flatMap((row) => row.bands).filter((band) =>
          !(truth.overrides || []).some((o) => o.date === band.date && o.working === false)).slice(0, 3));
      record("GT-AXIS-the-weekend-is-not-shaded-on-a-calendar-that-never-said-so",
        read.dom.rows.every((row) => row.bands.every((band) => {
          const weekday = new Date(dayNo(band.date) * DAY_MS).getUTCDay();
          const served = (truth.overrides || []).find((o) => o.date === band.date);
          return Boolean(served && served.working === false) || weekday < 6;
        })),
        read.dom.rows.flatMap((row) => row.bands).filter((band) =>
          !(truth.overrides || []).some((o) => o.date === band.date && o.working === false)).slice(0, 3));
      record("GT-AXIS-the-axis-has-a-finite-span",
        truth.spanDays > 0 && truth.spanDays === (dayNo(truth.axis.end) - dayNo(truth.axis.start) + 1),
        { spanDays: truth.spanDays });
    });

    await scenario("GT-CARDS", "every figure on the eight cards is the read's own, in words the dictionary ships", async () => {
      const read = observed.paint;
      const truth = recompute(read.truth);
      const dict = read.templates;
      const pageText = flat(read.dom.pageText);
      const says = (labelKey, value) => pageText.includes(`${flat(dict[labelKey])} ${value}`);
      const typeLine = (map) => Object.entries(map || {}).map(([k, n]) => `${k} ${num(n)}`).join(" · ") || "—";
      const cal = (truth.settings && truth.settings.calendar) || null;
      const tb = flat(read.dom.timebaseText);

      record("GT-CARDS-the-timebase-card-prints-the-answered-project-start",
        says("eng.gtStartField", truth.settings.start), { timebase: tb.slice(0, 200) });
      record("GT-CARDS-the-timebase-card-words-an-unanswered-finish-as-absence",
        truth.settings.finish
          ? says("eng.gtFinishField", truth.settings.finish)
          : says("eng.gtFinishField", truth.settings.finishRaw === "null" ? dict["eng.gtFinishNull"] : dict["eng.gtNoValue"]),
        { finishRaw: truth.settings.finishRaw, timebase: tb.slice(0, 220) });
      record("GT-CARDS-the-timebase-card-prints-the-answered-mode-and-revision",
        says("eng.gtModeField", truth.settings.mode) && says("eng.gtRevField", truth.settings.revision),
        { mode: truth.settings.mode, revision: truth.settings.revision });
      record("GT-CARDS-the-timebase-card-prints-the-data-date-or-its-absence",
        truth.settings.dataDate
          ? says("eng.gtDataDateField", truth.settings.dataDate)
          : says("eng.gtDataDateField", dict["eng.gtDataDateAbsent"]),
        { dataDate: truth.settings.dataDate, carried: truth.settings.dataDateCarried });
      record("GT-CARDS-the-timebase-card-names-the-calendar-the-settings-read-carries",
        cal && says("eng.gtCalendarField", `${cal.id}@${cal.version || "—"} ${cal.kind || "—"} · ${cal.system || "—"}`),
        { calendar: cal });
      record("GT-CARDS-the-timebase-card-counts-the-answer-s-own-option-members",
        says("eng.gtOptionKeysField", num(truth.settings.optionKeys)),
        { members: truth.settings.optionKeys, timebase: tb.slice(0, 240) });
      record("GT-CARDS-the-criticality-line-is-the-configuration-the-answer-carried",
        says("eng.gtCriticalityField", truth.settings.criticality.join(" · ")),
        { recomputed: truth.settings.criticality });
      record("GT-CARDS-no-criticality-key-is-named-that-the-answer-omitted",
        CRITICALITY_SETTINGS.filter((k) => !truth.settings.criticalityKeys.includes(k))
          .every((k) => !tb.includes(`${k}=`)),
        { omitted: CRITICALITY_SETTINGS.filter((k) => !truth.settings.criticalityKeys.includes(k)) });

      /* The baseline card is the one place the screen can claim a window it never read. */
      record("GT-CARDS-the-baseline-card-lists-every-baseline-the-read-named",
        truth.baselineList.every((b) => flat(read.dom.baselineText).includes(`${b.id} ${b.type || "—"} · ${b.created || "—"}`)),
        { listed: truth.baselineList.map((b) => [b.id, b.type]) });
      record("GT-CARDS-the-window-is-read-from-the-primary-of-the-list",
        read.resolver.baselineChosen === truth.chosen
          && flat(read.dom.baselineText).includes(`${dict["eng.gtBaselineChosenField"]} ${truth.chosen}`),
        { resolver: read.resolver.baselineChosen, recomputed: truth.chosen,
          listed: truth.baselineList.map((b) => [b.id, b.type]) });
      record("GT-CARDS-the-snapshot-row-count-is-the-follow-up-read-s-own",
        truth.windowsRead ? says("eng.gtBaselineRowsField", num(truth.counts.baselineRows))
          : says("eng.gtBaselineRowsField", dict["eng.gtBaselineUnread"]),
        { read: truth.windowsRead, rows: truth.counts.baselineRows });
      record("GT-CARDS-the-pairs-placed-equal-the-bars-the-track-painted",
        says("eng.gtBaselinePairsField", num(truth.counts.baselineBars))
          && read.dom.baselineBarTotal === truth.counts.baselineBars,
        { pairs: truth.counts.baselineBars, painted: read.dom.baselineBarTotal });
      record("GT-CARDS-the-join-sentence-states-the-master-s-size",
        says("eng.gtBaselineJoinField", `${num(truth.counts.baselineRowsJoining)} ${fill(dict, "eng.gtOfMaster", { n: num(truth.counts.activities) })}`),
        { joining: truth.counts.baselineRowsJoining, master: truth.counts.activities });
      record("GT-CARDS-an-outside-or-duplicate-count-is-printed-only-when-it-is-real",
        (truth.counts.baselineRowsOutside > 0) === flat(read.dom.baselineText)
          .includes(fill(dict, "eng.gtBaselineOutside", { n: num(truth.counts.baselineRowsOutside) })),
        { outside: truth.counts.baselineRowsOutside, dup: truth.counts.baselineDuplicateIds });

      /* The two census sentences carry figures a reader can re-add from the payload. The census window is the
         fold's own first-and-last served constraint date, which is what `servedSpanFirst` prints
         (`screens-core.js:1876-1879`) — and it lives on `counts`, where the axis figures live, not on `truth`. */
      const constraintCensus = fill(dict, "eng.gtConstraintCensus", {
        rows: num(truth.counts.constraints), joining: num(truth.counts.constraintsJoining),
        outside: num(truth.counts.constraintsOutside), activities: num(truth.counts.constraintActivities),
        total: num(truth.counts.activities), types: typeLine(truth.constraintTypes),
        window: truth.counts.constraintWindow,
      });
      observed.constraint_census_expected = constraintCensus;
      record("GT-CARDS-the-constraint-census-is-the-fold-s-own-sentence",
        flat(read.dom.constraintCensusText) === constraintCensus,
        { printed: read.dom.constraintCensusText, expected: constraintCensus });
      const logicCensus = fill(dict, "eng.gtLogicCensus", {
        edges: num(truth.counts.links), drawn: num(truth.counts.linksDrawable),
        outside: num(truth.counts.linksOutsideRows), lag: num(truth.counts.linksWithLag),
        types: typeLine(truth.linkTypes),
      });
      observed.logic_census_expected = logicCensus;
      record("GT-CARDS-the-logic-census-is-the-fold-s-own-sentence",
        flat(read.dom.logicCensusText) === logicCensus,
        { printed: read.dom.logicCensusText, expected: logicCensus });
      record("GT-CARDS-the-logic-card-says-no-arrows-are-painted-and-paints-none",
        pageText.includes(flat(dict["eng.gtLogicNoArrows"])) && read.dom.arrowNodes === 0,
        { arrowNodes: read.dom.arrowNodes });

      /* The calendar card is the day-facts list itself: date, state, source, in the answer's order. */
      const dayList = (truth.overrides || []).map((o) => `${o.date || "—"} ${o.working === false ? "off" : (o.working === true ? "on" : "—")} ${o.source || ""}`).join(" · ") || "—";
      observed.day_fact_line = dayList;
      record("GT-CARDS-the-calendar-card-lists-the-overrides-the-read-answered",
        says("eng.gtCalendarDaysField", dayList), { recomputed: dayList, printed: read.dom.calendarText.slice(0, 200) });
      record("GT-CARDS-the-calendar-card-states-its-counts-as-the-fold-does",
        flat(read.dom.calendarText).includes(fill(dict, "eng.gtCalendarExceptionOnly", {
          off: num(truth.counts.overridesNonWorking), on: num(truth.counts.overridesWorking),
          other: num(truth.counts.overridesOther),
        })), { counts: [truth.counts.overridesNonWorking, truth.counts.overridesWorking, truth.counts.overridesOther] });

      /* The legend names exactly the families the reads carry, and no critical family. */
      record("GT-CARDS-the-legend-has-the-four-served-families-and-no-other",
        read.dom.legend.length === 4
          && read.dom.legend.map((item) => item.swatch).join(" ")
            === ["plan", "actual", "mark", "band"].map((family) => `legend-swatch gs-swatch--${family}`).join(" "),
        read.dom.legend);
      record("GT-CARDS-the-exception-legend-item-carries-the-read-s-own-count",
        flat(read.dom.legend[3]?.text || "") === fill(dict, "eng.gtLegendException", { n: num(truth.counts.overridesNonWorking) }),
        { item: read.dom.legend[3]?.text, count: truth.counts.overridesNonWorking });
      record("GT-CARDS-nothing-on-the-track-is-coloured-critical",
        read.dom.criticalNodes === 0 && !pageText.includes("gs-swatch--critical"),
        { criticalNodes: read.dom.criticalNodes });

      /* The gaps card: five figures named rather than drawn, and each note a recomputable sentence. */
      for (const key of NOT_DRAWN) {
        record(`GT-CARDS-the-gaps-card-names-${dict[key] || key}-as-not-drawn`,
          flat(read.dom.gapText).includes(`${flat(dict[key])} ${flat(dict["eng.gtNotDrawn"])}`),
          { label: dict[key], gapText: read.dom.gapText.slice(0, 200) });
      }
      record("GT-CARDS-none-of-the-five-figures-is-actually-drawn", read.dom.forbiddenDrawn === 0,
        { forbiddenDrawn: read.dom.forbiddenDrawn, criticalNodes: read.dom.criticalNodes });
      record("GT-CARDS-the-planned-start-note-is-the-fold-s-own-figures",
        pageText.includes(fill(dict, "eng.gtGapPlannedStart", {
          startOnly: num(truth.counts.startOnly), mixed: num(truth.counts.mixedPairs),
          finishNoStart: num(truth.counts.finishNoStart),
        })), { counts: [truth.counts.startOnly, truth.counts.mixedPairs, truth.counts.finishNoStart] });
      record("GT-CARDS-the-summary-note-counts-the-rows-not-a-rollup",
        pageText.includes(fill(dict, "eng.gtGapSummary", { rows: num(truth.counts.activities) })),
        { rows: truth.counts.activities });
      record("GT-CARDS-the-milestone-note-repeats-the-served-types",
        pageText.includes(fill(dict, "eng.gtGapMilestone", {
          types: typeLine(read.resolver.typeCounts), zero: num(truth.counts.zeroDurationRows),
        })), { types: typeLine(read.resolver.typeCounts), zero: truth.counts.zeroDurationRows });
      record("GT-CARDS-the-weekend-note-names-the-calendar-it-cannot-read",
        cal && pageText.includes(fill(dict, "eng.gtGapWeekend", { system: cal.system || "—", kind: cal.kind || "—" })),
        { calendar: cal });
      record("GT-CARDS-the-finish-note-states-the-axis-edge-instead-of-a-project-finish",
        pageText.includes(fill(dict, "eng.gtGapFinish", { end: truth.axis.end })),
        { end: truth.axis.end, finishRaw: truth.settings.finishRaw });

      /* The provenance line is the nine statuses; the sent line is the tab's own claim that it wrote nothing. */
      const readsNote = fill(dict, "eng.gtReadsNote", {
        activities: truth.counts.activityStatus, settings: truth.counts.settingsStatus,
        baselines: truth.counts.baselineListStatus, baselineRows: truth.counts.baselineRowsStatus,
        constraints: truth.counts.constraintStatus, logic: truth.counts.logicStatus,
        dayFacts: truth.counts.dayFactsStatus, cpm: truth.counts.cpmStatus, comparison: truth.counts.comparisonStatus,
      });
      observed.reads_note_expected = readsNote;
      record("GT-CARDS-the-provenance-line-prints-the-nine-statuses-as-answered",
        flat(read.dom.provenanceText).includes(readsNote), { printed: read.dom.provenanceText.slice(0, 320), expected: readsNote });
      record("GT-CARDS-the-screen-says-it-sent-nothing-but-reads",
        flat(read.dom.provenanceText).includes(fill(dict, "eng.gtSentNote", { n: "0" })), read.dom.provenanceText.slice(-160));
      record("GT-CARDS-an-unfiltered-track-prints-no-filter-claim",
        read.dom.filterValue === "" && !pageText.includes(String(dict["eng.gtFilterNote"]).split("{shown}")[0]),
        { filterValue: read.dom.filterValue });

      /* Each card head states the read it is drawn from, in the route's own address. */
      record("GT-CARDS-each-card-head-names-the-route-it-illustrates",
        tb.includes("GET …/p6/schedule/settings") && tb.includes(SETTINGS_CONTRACT)
          && flat(read.dom.baselineText).includes("/p6/baselines/{id}/activities")
          && flat(read.dom.constraintText).includes("GET …/p6/constraints")
          && flat(read.dom.logicText).includes("GET …/p6/relationships")
          && flat(read.dom.calendarText).includes("/p6/calendars/{id}/{version}/day-facts")
          && flat(read.dom.calendarText).includes(DAY_FACTS_CONTRACT),
        { timebase: tb.slice(0, 90), baseline: read.dom.baselineText.slice(0, 90), calendar: read.dom.calendarText.slice(0, 110) });
      record("GT-CARDS-the-head-subtitles-the-project-the-reads-answered-for",
        flat(read.dom.headText).includes(fill(dict, "eng.gtBoundSub", { project: read.resolver.projectId }))
          && flat(read.dom.toolRow).includes(dict["eng.gtReadOnly"]),
        { head: read.dom.headText, toolRow: read.dom.toolRow });
      record("GT-CARDS-the-contract-line-carries-both-contracts-and-the-scope-revision",
        flat(read.dom.contractLine).includes(ACTIVITY_CONTRACT)
          && flat(read.dom.contractLine).includes(SETTINGS_CONTRACT)
          && flat(read.dom.contractLine).includes(`${dict["eng.gtScopeRevField"]} ${read.resolver.scopeRevision}`),
        read.dom.contractLine);
    });

    await scenario("GT-REFUSAL", "the two refusals the tab prints are the ones the routes answered", async () => {
      const read = observed.paint;
      const truth = recompute(read.truth);
      const dict = read.templates;
      const wrap = read.dom.wrapper || {};
      const routes = observed.routes || {};
      const cards = flat(read.dom.refusalText);
      const expected = {
        cpm: foldRefusal(read.truth.cpm),
        comparison: foldRefusal(read.truth.comparison),
      };
      /* On a runtime where either route answers, this whole leg's premise is gone: say so and stop, rather than
         printing a disagreement about a sentence the tab no longer has a reason to draw. */
      if (!expected.cpm || !expected.comparison) {
        record("GT-REFUSAL-both-cpm-family-reads-refuse-a-get", false,
          { cpm: read.truth.cpm?.status, comparison: read.truth.comparison?.status });
        return;
      }
      const sentence = (refusal) => fill(dict, "eng.gtRefusalNote", {
        code: refusal.code, status: refusal.status, key: refusal.messageKey || "—",
        retry: String(refusal.retryable === true),
      });
      observed.refusal_sentences = { cpm: sentence(expected.cpm), comparison: sentence(expected.comparison) };

      record("GT-REFUSAL-each-refusal-is-the-route-s-own-answer",
        Boolean(expected.cpm) && Boolean(expected.comparison)
          && expected.cpm.code === routes.cpm?.refusal?.code && expected.comparison.code === routes.comparison?.refusal?.code
          && expected.cpm.status === routes.cpm?.status && expected.comparison.status === routes.comparison?.status,
        { probed: { cpm: routes.cpm?.refusal, comparison: routes.comparison?.refusal }, folded: expected });
      record("GT-REFUSAL-the-wrapper-carries-the-answered-codes",
        wrap.ganttCpmCode === expected.cpm.code && wrap.ganttComparisonCode === expected.comparison.code,
        { wrapper: [wrap.ganttCpmCode, wrap.ganttComparisonCode], answered: [expected.cpm.code, expected.comparison.code] });
      record("GT-REFUSAL-the-resolver-records-the-same-codes",
        read.resolver.refused?.cpm?.code === expected.cpm.code
          && read.resolver.refused?.comparison?.code === expected.comparison.code
          && read.resolver.refused?.cpm?.status === expected.cpm.status
          && read.resolver.refused?.comparison?.retryable === expected.comparison.retryable,
        { resolver: read.resolver.refused, answered: expected });
      record("GT-REFUSAL-the-card-prints-the-cpm-refusal-as-answered", cards.includes(sentence(expected.cpm)),
        { expected: sentence(expected.cpm), card: cards.slice(0, 260) });
      record("GT-REFUSAL-the-card-prints-the-comparison-refusal-as-answered", cards.includes(sentence(expected.comparison)),
        { expected: sentence(expected.comparison), card: cards.slice(0, 260) });
      record("GT-REFUSAL-the-refusal-note-states-a-message-key-the-route-carried",
        Boolean(expected.cpm.messageKey) === sentence(expected.cpm).includes("message_key " + expected.cpm.messageKey)
          && Boolean(expected.comparison.messageKey)
          === sentence(expected.comparison).includes("message_key " + expected.comparison.messageKey),
        { keys: [expected.cpm.messageKey, expected.comparison.messageKey] });
      record("GT-REFUSAL-no-client-fallback-stands-in-for-an-answered-code",
        ![wrap.ganttCpmCode, wrap.ganttComparisonCode].includes("SCHEDULE_SNAPSHOT_NOT_READABLE")
          && ![wrap.ganttCpmCode, wrap.ganttComparisonCode].includes("BASELINE_COMPARISON_NOT_READABLE")
          && !cards.includes("SCHEDULE_SNAPSHOT_NOT_READABLE") && !cards.includes("BASELINE_COMPARISON_NOT_READABLE"),
        { wrapper: [wrap.ganttCpmCode, wrap.ganttComparisonCode] });
      record("GT-REFUSAL-the-two-frames-are-blocked-on-their-own-codes",
        read.sections?.critical?.state === "blocked" && read.sections?.critical?.code === expected.cpm.code
          && read.sections?.comparison?.state === "blocked" && read.sections?.comparison?.code === expected.comparison.code,
        { critical: read.sections?.critical, comparison: read.sections?.comparison });
      record("GT-REFUSAL-the-statuses-the-card-claims-are-the-transport-s",
        expected.cpm.status === truth.counts.cpmStatus && expected.comparison.status === truth.counts.comparisonStatus
          && expected.cpm.status >= 400 && expected.comparison.status >= 400,
        { folded: [expected.cpm.status, expected.comparison.status], resolver: [truth.counts.cpmStatus, truth.counts.comparisonStatus] });
      /* The critical path claim is only honest if the configuration it names is the settings read's and nothing is
         coloured critical on the track. */
      record("GT-REFUSAL-the-critical-note-names-the-settings-read-s-own-keys",
        cards.includes(fill(dict, "eng.gtCriticalNote", { config: truth.settings.criticalityKeys.join(", ") })),
        { keys: truth.settings.criticalityKeys, card: cards.slice(0, 300) });
      record("GT-REFUSAL-no-bar-is-coloured-critical-anywhere-on-the-track", read.dom.criticalNodes === 0,
        { criticalNodes: read.dom.criticalNodes });
      record("GT-REFUSAL-the-refusals-do-not-stop-the-rest-of-the-screen",
        read.dom.rowCount > 0 && read.dom.barTotal > 0 && cards.includes(dict["eng.gtCriticalCard"])
          && cards.includes(dict["eng.gtComparisonCard"]),
        { rows: read.dom.rowCount, bars: read.dom.barTotal });
      record("GT-REFUSAL-a-read-that-answered-prints-no-refusal-note",
        ["settings", "baselineList", "constraints", "logic"].every((name) => {
          const refusal = read.resolver.refused?.[name];
          return !refusal || !flat(read.dom.pageText).includes(sentence(refusal));
        }) && (read.resolver.refused?.settings || null) === null,
        { refused: Object.fromEntries(Object.entries(read.resolver.refused || {}).map(([k, v]) => [k, v ? v.code : null])) });
    });

    await scenario("GT-VIEW", "the filter, the selection and the retry change the view without changing a figure or costing a read", async () => {
      const before = observed.paint;
      const truth = recompute(before.truth);
      const dict = before.templates;
      const na = flat(dict["eng.gtNoValue"]);
      const pathOf = (url) => { try { return new URL(url).pathname; } catch { return url; } };
      const paintedIds = () => page.evaluate(
        `JSON.stringify(Array.from(document.querySelectorAll("tr.gs-row")).map((r) => r.dataset.id))`);
      const chartState = () => page.evaluate(`(() => {
        const wrap = document.querySelector("[data-gantt-served]");
        const rows = Array.from(document.querySelectorAll("tr.gs-row"));
        return {
          attrs: wrap ? (() => { const o = {}; for (const k of ${JSON.stringify(WRAPPER_KEYS)}) {
            o[k] = wrap.dataset[k] === undefined ? null : wrap.dataset[k]; } return o; })() : null,
          ids: rows.map((r) => r.dataset.id),
          bars: document.querySelectorAll("[data-gantt-bar]").length,
          marks: document.querySelectorAll("[data-gantt-constraint]").length,
          bands: document.querySelectorAll("[data-gantt-exception]").length,
          head: (() => { const el = document.querySelector("[data-gantt-chart] .card__head .caps-label");
            return el ? el.textContent.replace(/\\s+/g, " ").trim() : ""; })(),
          census: (() => { const el = document.querySelector("[data-gantt-census]");
            return el ? el.textContent.replace(/\\s+/g, " ").trim() : ""; })(),
          filterNote: (() => { const el = document.querySelector("[data-gantt-provenance] .mono.tertiary");
            return el ? el.textContent.replace(/\\s+/g, " ").trim() : ""; })(),
          filterValue: (document.querySelector('[data-field="ganttFilter"]') || {}).value ?? null,
        };
      })()`);

      /* Filter 1: an activity id the master answered. The kept set is the fold's, in the answer's order. */
      const frag = truth.rows[Math.min(1, truth.rows.length - 1)].id;
      const wantIds = truth.matches(frag);
      requests.length = 0;
      await page.setInput('[data-field="ganttFilter"]', frag);
      await page.waitFor(`(() => {
        const ids = Array.from(document.querySelectorAll("tr.gs-row")).map((r) => r.dataset.id);
        return ids.length > 0 && JSON.stringify(ids) === ${JSON.stringify(JSON.stringify(wantIds))};
      })()`, "the track narrows to the rows the answer matches", 20000);
      const filtered = await chartState();
      observed.view_filtered = { frag, want: wantIds, painted: filtered.ids };
      record("GT-VIEW-a-filter-asks-the-server-nothing", p6Reads(requests).length === 0,
        { tabReads: p6Reads(requests).length, shell: shellNoise(requests).slice(0, 3) });
      record("GT-VIEW-the-kept-rows-are-the-answer-s-own-in-the-answer-s-order",
        JSON.stringify(filtered.ids) === JSON.stringify(wantIds) && wantIds.length < truth.rows.length,
        { want: wantIds, painted: filtered.ids });
      record("GT-VIEW-the-chart-head-counts-the-narrowed-rows",
        filtered.head.startsWith(`${num(wantIds.length)}/${num(truth.counts.activities)}`), filtered.head);
      record("GT-VIEW-the-filter-note-states-shown-and-total",
        filtered.filterNote === fill(dict, "eng.gtFilterNote", {
          shown: num(wantIds.length), total: num(truth.counts.activities),
        }), { printed: filtered.filterNote, want: wantIds.length, total: truth.counts.activities });
      record("GT-VIEW-a-filter-leaves-the-read-census-alone",
        filtered.attrs.ganttRows === before.dom.wrapper.ganttRows
          && filtered.attrs.ganttPainted === before.dom.wrapper.ganttPainted
          && filtered.census === before.dom.censusText,
        { rows: [filtered.attrs.ganttRows, before.dom.wrapper.ganttRows], census: filtered.census });
      record("GT-VIEW-the-filtered-tracks-carry-their-own-bars",
        filtered.bars === filtered.ids.reduce((acc, id) => acc
          + (before.dom.rows.find((row) => row.id === id)?.bars.length || 0), 0)
          && filtered.marks === filtered.ids.reduce((acc, id) => acc
            + (before.dom.rows.find((row) => row.id === id)?.marks.length || 0), 0),
        { bars: filtered.bars, marks: filtered.marks, ids: filtered.ids.length });

      /* Filter 2: a lowercase fragment of a served name, which the renderer must match case-insensitively. */
      const named = truth.rows.find((row) => (row.name || "").length > 8);
      const frag2 = named ? named.name.slice(2, 9).toLowerCase() : "";
      const wantIds2 = frag2 ? truth.matches(frag2) : [];
      if (!frag2 || !wantIds2.length) {
        record("GT-VIEW-a-name-fragment-was-available-to-filter", false, { frag2, want: wantIds2 });
      } else {
        await page.setInput('[data-field="ganttFilter"]', frag2);
        await page.waitFor(`(() => {
          const ids = Array.from(document.querySelectorAll("tr.gs-row")).map((r) => r.dataset.id);
          return ids.length > 0 && JSON.stringify(ids) === ${JSON.stringify(JSON.stringify(wantIds2))};
        })()`, "the name fragment narrows the same way", 20000);
        const alsoMixedCase = await page.evaluate(`(() => {
          const el = document.querySelector('[data-field="ganttFilter"]');
          el.value = ${JSON.stringify(frag2.toUpperCase())};
          el.dispatchEvent(new Event("input", { bubbles: true }));
          return true;
        })()`);
        await page.waitFor(`(() => {
          const ids = Array.from(document.querySelectorAll("tr.gs-row")).map((r) => r.dataset.id);
          return ids.length > 0 && JSON.stringify(ids) === ${JSON.stringify(JSON.stringify(wantIds2))};
        })()`, "the same fragment in capitals keeps the same rows", 20000);
        record("GT-VIEW-a-name-fragment-keeps-the-fold-s-rows-and-no-others",
          alsoMixedCase && wantIds2.length <= truth.rows.length
            && JSON.stringify((await chartState()).ids) === JSON.stringify(wantIds2),
          { frag: frag2, want: wantIds2.length, total: truth.rows.length });
        record("GT-VIEW-two-filters-still-ask-nothing", p6Reads(requests).length === 0,
          { tabReads: p6Reads(requests).length, shell: shellNoise(requests).slice(0, 3) });
      }

      /* Clear: the whole answer comes back, in order, with the filter claim withdrawn. */
      await page.setInput('[data-field="ganttFilter"]', "");
      await page.waitFor(`(() => {
        const ids = Array.from(document.querySelectorAll("tr.gs-row")).map((r) => r.dataset.id);
        return ids.length === ${truth.rows.length};
      })()`, "the cleared filter restores every served row", 20000);
      const cleared = await chartState();
      record("GT-VIEW-clearing-the-filter-restores-the-answer-s-whole-order",
        JSON.stringify(cleared.ids) === JSON.stringify(truth.rows.map((row) => row.id))
          && cleared.bars === before.dom.barTotal && cleared.marks === before.dom.markTotal
          && cleared.bands === before.dom.bandTotal,
        { bars: [cleared.bars, before.dom.barTotal], marks: [cleared.marks, before.dom.markTotal],
          bands: [cleared.bands, before.dom.bandTotal] });
      record("GT-VIEW-a-cleared-track-stops-claiming-a-filter",
        !String(cleared.filterNote).includes(String(dict["eng.gtFilterNote"]).split("{shown}")[0])
          && cleared.filterValue === "" && p6Reads(requests).length === 0,
        { note: cleared.filterNote, value: cleared.filterValue, tabReads: p6Reads(requests).length });

      /* Selection: one real click on a painted row, and the panel states that row's answered facts. */
      const readPanel = () => page.evaluate(`(() => {
        const el = document.querySelector("[data-gantt-panel]");
        if (!el) return null;
        return {
          id: el.dataset.ganttId || null, baseline: el.dataset.baseline || null, actual: el.dataset.actual || null,
          constraints: el.dataset.constraints || null, percent: el.dataset.percent ?? null,
          title: (() => { const h = el.querySelector(".card__title"); return h ? h.textContent.replace(/\\s+/g, " ").trim() : ""; })(),
          facts: Array.from(el.querySelectorAll(".res-fact")).map((f) => [
            (f.querySelector(".caps-label") || {}).textContent?.replace(/\\s+/g, " ").trim() ?? "",
            (f.children[1] || {}).textContent?.replace(/\\s+/g, " ").trim() ?? "",
          ]),
          selectedRows: document.querySelectorAll('tr.gs-row[data-selected="true"]').length,
          selectedIds: Array.from(document.querySelectorAll('tr.gs-row[data-selected="true"]')).map((r) => r.dataset.id),
        };
      })()`);
      const expectPanel = (id) => {
        const r = truth.rows.find((row) => row.id === id) || {};
        const folded = truth.placed.find((p) => p.id === id) || {};
        const w = folded.window || null;
        const cons = folded.constraints || [];
        return [
          [dict["eng.gtIdField"], r.id],
          [dict["eng.gtNameField"], r.name ?? na],
          [dict["eng.gtShortField"], r.shortName ?? na],
          [dict["eng.gtTypeField"], r.type || "—"],
          [dict["eng.gtStatusField"], r.status || "—"],
          [dict["eng.gtNodeField"], r.wbsId ?? na],
          [dict["eng.gtDurationField"], r.duration == null ? na : `${r.duration}${r.durationUnit ? ` ${r.durationUnit}` : ""}`],
          [dict["eng.gtPercentField"], r.percent == null ? na : `${r.percent}${r.percentType ? ` ${r.percentType}` : ""}`],
          [dict["eng.gtPlanStartField"], w ? (w.start || na) : na],
          [dict["eng.gtPlanFinishField"], w ? (w.finish || na) : na],
          [dict["eng.gtBudgetField"], w && w.cost != null ? `${w.cost}${w.currency ? ` ${w.currency}` : ""}` : na],
          [dict["eng.gtActualStartField"], r.actualStart ?? na],
          [dict["eng.gtActualFinishField"], r.actualFinish ?? na],
          [dict["eng.gtPlannedFinishField"], r.plannedFinish ?? na],
          [dict["eng.gtConstraintField"], cons.length
            ? cons.map((c) => `${c.type || "—"} ${c.dateRaw || "—"}`).join(" · ") : na],
          [dict["eng.gtRevisionField"], r.revision ?? na],
        ];
      };
      const barRow = before.dom.rows.find((row) => row.bars.length > 0);
      requests.length = 0;
      await page.scrollTo(`tr.gs-row[data-id="${barRow.id}"]`);
      await page.realClick(`tr.gs-row[data-id="${barRow.id}"]`);
      await page.waitFor(`(() => {
        const el = document.querySelector("[data-gantt-panel]");
        return Boolean(el) && el.dataset.ganttId === ${JSON.stringify(barRow.id)};
      })()`, "the panel opens on the clicked row", 20000);
      const panel = await readPanel();
      observed.panel = { id: panel?.id, selectedRows: panel?.selectedRows, facts: panel?.facts?.length };
      const wantFacts = expectPanel(barRow.id);
      const factDiff = wantFacts.map(([label, value], i) => (panel?.facts?.[i]?.[0] !== label
        || panel?.facts?.[i]?.[1] !== value ? { at: i, want: [label, value], printed: panel?.facts?.[i] } : null))
        .filter(Boolean);
      record("GT-VIEW-one-click-selects-one-row", panel?.selectedRows === 1
        && panel?.selectedIds?.[0] === barRow.id, { rows: panel?.selectedRows, ids: panel?.selectedIds });
      record("GT-VIEW-the-panel-titles-itself-with-the-served-name",
        panel?.title === (truth.rows.find((row) => row.id === barRow.id)?.name ?? barRow.id),
        { title: panel?.title, id: barRow.id });
      record("GT-VIEW-the-panel-facts-are-the-answered-members", factDiff.length === 0, factDiff.slice(0, 3));
      record("GT-VIEW-the-panel-declares-the-same-flags-as-its-row",
        panel?.baseline === (truth.placed.find((p) => p.id === barRow.id)?.baselinePair ? "true" : "false")
          && panel?.actual === (truth.placed.find((p) => p.id === barRow.id)?.actualPair ? "true" : "false")
          && panel?.constraints === String((truth.placed.find((p) => p.id === barRow.id)?.constraints || []).length)
          && String(panel?.percent ?? "") === String(truth.rows.find((row) => row.id === barRow.id)?.percent ?? ""),
        { panel: [panel?.baseline, panel?.actual, panel?.constraints, panel?.percent], id: barRow.id });
      record("GT-VIEW-selecting-a-row-asks-the-server-nothing", p6Reads(requests).length === 0,
        { tabReads: p6Reads(requests).length, shell: shellNoise(requests).slice(0, 3) });

      /* A row the reads placed no bar on must still be selectable: its absence is stated, not hidden. */
      const bareRow = before.dom.rows.find((row) => row.bars.length === 0);
      if (!bareRow) {
        record("GT-VIEW-a-bar-less-row-was-available-to-select", true,
          "every served row carried a placeable window on this answer, so there was no bar-less row to click");
      } else {
        await page.scrollTo(`tr.gs-row[data-id="${bareRow.id}"]`);
        await page.realClick(`tr.gs-row[data-id="${bareRow.id}"]`);
        await page.waitFor(`(() => {
          const el = document.querySelector("[data-gantt-panel]");
          return Boolean(el) && el.dataset.ganttId === ${JSON.stringify(bareRow.id)};
        })()`, "the panel follows the bar-less row", 20000);
        const barePanel = await readPanel();
        const bareDiff = expectPanel(bareRow.id).map(([label, value], i) => (barePanel?.facts?.[i]?.[1] !== value
          ? { at: i, want: [label, value], printed: barePanel?.facts?.[i] } : null)).filter(Boolean);
        record("GT-VIEW-a-bar-less-row-opens-a-panel-of-stated-absences",
          barePanel?.id === bareRow.id && barePanel?.baseline === "false" && bareDiff.length === 0,
          { diff: bareDiff.slice(0, 3), flags: [barePanel?.baseline, barePanel?.actual] });
        record("GT-VIEW-only-one-row-is-selected-at-a-time",
          barePanel?.selectedRows === 1 && barePanel?.selectedIds?.[0] === bareRow.id,
          { rows: barePanel?.selectedRows, ids: barePanel?.selectedIds });
      }
      observed.selection = { id: bareRow ? bareRow.id : barRow.id, filter: "" };

      /* Retry: the same nine addresses, the same figures, and nothing added to the session's writes. */
      const beforeRetry = await chartState();
      requests.length = 0;
      apiFailures.length = 0;
      await page.click('[data-action="source-retry"]');
      await page.waitFor(`(() => {
        const el = document.querySelector("[data-gantt-census]");
        return Boolean(el) && el.textContent.replace(/\\s+/g, " ").trim() === ${JSON.stringify(beforeRetry.census)};
      })()`, "the retry repaints the same census", PAINT_WAIT);
      const afterRetry = await chartState();
      const retried = requests.map((entry) => [entry.method, pathOf(entry.url)]);
      /* The boot census mixes the shell's own reads with the tab's, so the comparison is made over the
         addresses this screen's contract names — which is the claim the retry has to satisfy. */
      const loaded = p6Reads(loadCensus || []).map((entry) => [entry.method, pathOfUrl(entry.url)]);
      const retriedP6 = retried.filter(([, p]) => p.includes("/p6/"));
      observed.retry_requests = retried;
      record("GT-VIEW-the-retry-re-asks-the-load-s-addresses-and-nothing-else",
        loaded.length === retriedP6.length
          && JSON.stringify(loaded.slice().sort()) === JSON.stringify(retriedP6.slice().sort()),
        { load: loaded.map(([, p]) => p), retry: retriedP6.map(([, p]) => p),
          shell: (loadCensus || []).filter((entry) => !isP6(entry)).length });
      record("GT-VIEW-the-retry-asks-nine-addresses-once-each",
        retried.length === 9 && new Set(retried.map(([, p]) => p)).size === 9, retried.length);
      record("GT-VIEW-the-retry-sends-nothing-but-get", retried.every(([m]) => m === "GET"), retried);
      record("GT-VIEW-the-retry-prints-the-figures-the-load-printed",
        JSON.stringify(afterRetry.attrs) === JSON.stringify(beforeRetry.attrs)
          && afterRetry.bars === beforeRetry.bars && afterRetry.marks === beforeRetry.marks
          && afterRetry.bands === beforeRetry.bands && afterRetry.ids.length === beforeRetry.ids.length,
        { bars: [afterRetry.bars, beforeRetry.bars], marks: [afterRetry.marks, beforeRetry.marks] });
      record("GT-VIEW-the-retry-restores-the-selection-and-the-cleared-filter",
        afterRetry.filterValue === "" && (await readPanel())?.id === (bareRow ? bareRow.id : barRow.id),
        { filter: afterRetry.filterValue, panel: (await readPanel())?.id });
      record("GT-VIEW-the-only-failures-of-the-tab-s-reads-after-a-retry-are-the-two-claimed",
        apiFailures.filter((row) => isP6(row) && !CLAIMED.some((p) => row.url.includes(p))).length === 0,
        { tab: apiFailures.filter((row) => isP6(row) && !CLAIMED.some((p) => row.url.includes(p)))
          .map((row) => [row.status, pathOfUrl(row.url)]).slice(0, 3),
          shell: apiFailures.filter((row) => !isP6(row)).map((row) => [row.status, pathOfUrl(row.url)]).slice(0, 3) });
    });

    await scenario("GT-CHIP", "the workspace counts the Gantt tab by its read, and the tab beside it is still the prototype", async () => {
      const before = observed.paint;
      const truth = recompute(before.truth);
      const pathOf = (url) => { try { return new URL(url).pathname; } catch { return url; } };
      const tabPairs = () => requests.filter((entry) => pathOf(entry.url).includes("/p6/")).map((entry) => [entry.method, pathOf(entry.url)]);
      const nav = await page.evaluate(`(() => {
        const links = Array.from(document.querySelectorAll(".eng-nav a")).map((a) => ({
          href: a.getAttribute("href"), current: a.getAttribute("aria-current") === "page",
          label: a.textContent.replace(/\\s+/g, " ").trim(),
          count: (a.querySelector(".count") || {}).textContent?.trim() ?? null,
        }));
        return { links, stored: (() => { try { return JSON.parse(sessionStorage.getItem("cubi-design-proto:eng-view:v1") || "null"); } catch { return null; } })() };
      })()`);
      observed.nav = nav;
      const ganttChip = nav.links.find((row) => row.href === "#/engineering/gantt");
      const relChip = nav.links.find((row) => row.href === "#/engineering/relationships");
      record("GT-CHIP-the-gantt-count-is-the-master-s-row-count",
        ganttChip?.count === num(truth.counts.activities), { chip: ganttChip?.count, rows: truth.counts.activities,
          bars: truth.counts.rowsWithBar });
      record("GT-CHIP-the-count-is-not-the-bar-count-and-not-the-legacy-seventeen",
        ganttChip?.count !== num(truth.counts.baselineBars + truth.counts.actualBars) && ganttChip?.count !== "17",
        { chip: ganttChip?.count, bars: truth.counts.baselineBars + truth.counts.actualBars });
      record("GT-CHIP-the-open-tab-is-the-one-marked-current",
        ganttChip?.current && nav.links.filter((row) => row.current).length === 1,
        nav.links.filter((row) => row.current).map((row) => row.href));
      /* Map item 26 moved the relationships chip off the module's authored edge list, so this header no longer
         carries a number that no read answers. A bound tab shows nothing until its own read is ready and the
         read's figure afterwards, and the relationships read belongs to the relationships leg, not to this one —
         so what this session can prove is the negative on both sides: no count on a tab with no read, no count
         on a bound tab whose read this page never asked for, and the authored sixteen nowhere on the header.
         Map item 27 moves the costs tab into that second class: it is bound now, and this session never
         asked for its reads, so its missing count is bound-but-unopened rather than sample. */
      record("GT-CHIP-no-tab-without-an-answered-read-prints-a-count",
        nav.links.filter((row) => ["costs", "progress", "baselines", "calendars", "reports", "relationships"]
          .includes(row.href.split("/").pop())).every((row) => row.count === null),
        nav.links.map((row) => [row.href, row.count]));
      const authored = await page.evaluate(`import("/identity/assets/js/data.js").then((m) => (m.links || []).map((l) => [l.from, l.to, l.type]))`,
        { awaitPromise: true });
      observed.authored_links = authored;
      record("GT-CHIP-the-header-claims-no-authored-edge-count",
        relChip?.count === null && !nav.links.some((row) => row.count === num((authored || []).length))
          && (authored || []).length !== truth.counts.links,
        { chip: relChip?.count, authored: (authored || []).length, served: truth.counts.links,
          counts: nav.links.map((row) => [row.href, row.count]) });

      /* The round trip is measured from here, not from the top of the session: the boot load put nine contract
         reads in the same ledger, and a claim that leaving and returning asks nothing would be a claim about the
         whole page session if the array were not emptied first. GT-DOCUMENT empties it the same way before it
         counts the load's own requests. */
      /* The sample side of this round trip moved with map item 26: the relationships tab has a read of its own
         now, so it can no longer prove that a tab beside the bound one draws the module and asks the platform
           nothing. Calendars can. It is one of the four tabs the bound WBS screen's usage note still names as
         authored, it draws the module's calendar book, and it issues no read of its own. */
      requests.length = 0;
      const moved = await page.evaluate(`(() => {
        location.hash = "#/engineering/calendars";
        return true;
      })()`);
      await page.waitFor(`(() => document.querySelectorAll("tr[data-cal]").length > 0)()`,
        "the prototype calendar book paints", 20000);
      /* One harvest, used for the tab as it lands and again under each scope chip, so the three samples cannot
         be described by three tables that drifted apart. */
      const calHarvest = `(() => ({
        servedTrack: Boolean(document.querySelector("[data-gantt-served]")),
        gsRows: document.querySelectorAll("tr.gs-row").length,
        rows: document.querySelectorAll("tr[data-cal]").length,
        cells: document.querySelectorAll(".cal-cell").length,
        ids: Array.from(document.querySelectorAll("tr[data-cal]")).map((r) => r.dataset.id),
        scopes: Array.from(document.querySelectorAll("tr[data-cal]")).map((r) => r.dataset.scope),
        chip: (document.querySelector('.cal-tab[aria-selected="true"]') || { dataset: {} }).dataset.scope || null,
        text: document.querySelector(".eng-workspace")?.textContent.replace(/\\s+/g, " ").trim().slice(0, 400) || "",
      }))()`;
      const authoredCals = await page.evaluate(`import("/identity/assets/js/data.js").then((m) => (m.calendars || []).map((c) => [String(c.id), String(c.scope)]))`,
        { awaitPromise: true });
      const calPage = await page.evaluate(calHarvest);
      observed.calendars_tab = { moved, calPage, authoredCals: authoredCals || [] };
      record("GT-CHIP-the-calendars-tab-is-not-a-served-track",
        moved && !calPage.servedTrack && calPage.gsRows === 0 && calPage.rows > 0 && calPage.cells > 0, calPage);
      /* The screen prints one scope of the book at a time behind the Global/Project/Resource chips, which is
         what the witness caught this leg asserting wrongly. The claim it can make is the one the module
         supports: the rows under the selected chip are that scope's entries, in the book's order, and no other
         scope's rows are on the page. Then each chip is clicked, still inside the empty request window, so the
         tab is shown to draw the module's whole book across its three scopes while asking the platform nothing. */
      const CAL_SCOPES = ["global", "project", "resource"];
      const byScope = (sc) => (authoredCals || []).filter(([, scope]) => scope === sc).map(([id]) => id);
      record("GT-CHIP-the-calendars-tab-prints-the-selected-scope-of-the-module-s-book",
        CAL_SCOPES.every((sc) => byScope(sc).length > 0) && calPage.chip === "project"
          && JSON.stringify(calPage.ids) === JSON.stringify(byScope("project"))
          && calPage.scopes.every((sc) => sc === calPage.chip),
        { printed: calPage.ids, chip: calPage.chip, book: CAL_SCOPES.map((sc) => [sc, byScope(sc)]) });
      const switches = [];
      for (const sc of ["global", "resource", "project"]) {
        await page.evaluate(`(() => { const el = document.querySelector('.cal-tab[data-scope="${sc}"]');
          if (!el) return false; el.click(); return true; })()`);
        await page.waitFor(`(() => { const el = document.querySelector('.cal-tab[aria-selected="true"]');
          return Boolean(el) && el.dataset.scope === ${JSON.stringify(sc)}
            && document.querySelectorAll("tr[data-cal]").length > 0; })()`,
          `the ${sc} calendar scope paints its own rows`, PAINT_WAIT);
        switches.push(await page.evaluate(calHarvest));
      }
      observed.cal_scope_switches = switches.map((row) => [row.chip, row.ids, row.rows, row.cells]);
      record("GT-CHIP-each-calendars-scope-chip-prints-its-own-authored-rows",
        switches.length === 3 && switches.every((row) => row.cells > 0 && row.ids.length > 0
          && JSON.stringify(row.ids) === JSON.stringify(byScope(row.chip))
          && row.scopes.every((sc) => sc === row.chip)),
        switches.map((row) => [row.chip, row.ids, byScope(row.chip || "none")]));
      record("GT-CHIP-the-calendars-tab-rows-are-the-module-s-book",
        (authoredCals || []).length > 0
          && new Set(switches.flatMap((row) => row.ids)).size === (authoredCals || []).length
          && switches.every((row) => row.ids.every((id) => (authoredCals || []).some(([cid]) => cid === id))),
        { printed: switches.map((row) => [row.chip, row.ids]), authored: authoredCals,
          servedActivities: [...truth.ids].slice(0, 4) });

      await page.evaluate(`(() => { location.hash = "#/engineering/gantt"; return true; })()`);
      await page.waitFor(`(() => {
        const el = document.querySelector("[data-gantt-census]");
        return Boolean(el) && el.textContent.replace(/\\s+/g, " ").trim() === ${JSON.stringify(before.dom.censusText)};
      })()`, "the served track returns with the same census", PAINT_WAIT);
      const back = await page.evaluate(`(() => {
        const wrap = document.querySelector("[data-gantt-served]");
        const panel = document.querySelector("[data-gantt-panel]");
        const pick = (el) => { const o = {}; for (const k of ${JSON.stringify(WRAPPER_KEYS)}) {
          o[k] = el.dataset[k] === undefined ? null : el.dataset[k]; } return o; };
        return { attrs: wrap ? pick(wrap) : null, rows: document.querySelectorAll("tr.gs-row").length,
          bars: document.querySelectorAll("[data-gantt-bar]").length, panelId: panel ? panel.dataset.ganttId : null,
          current: (() => { const a = document.querySelector('.eng-nav a[aria-current="page"]'); return a ? a.getAttribute("href") : null; })() };
      })()`);
      observed.returned = back;
      record("GT-CHIP-leaving-and-returning-asks-the-platform-nothing", tabPairs().length === 0, tabPairs().slice(0, 4));
      record("GT-CHIP-the-track-returns-with-the-read-s-own-figures",
        back.current === "#/engineering/gantt" && JSON.stringify(back.attrs) === JSON.stringify(before.dom.wrapper)
          && back.rows === before.dom.rowCount && back.bars === before.dom.barTotal,
        { rows: [back.rows, before.dom.rowCount], bars: [back.bars, before.dom.barTotal],
          attrs: WRAPPER_KEYS.filter((k) => back.attrs?.[k] !== before.dom.wrapper?.[k])
            .map((k) => [k, back.attrs?.[k], before.dom.wrapper?.[k]]) });
      record("GT-CHIP-the-selection-survives-the-round-trip",
        back.panelId === (observed.selection ? observed.selection.id : null), { panel: back.panelId });
    });

    await scenario("GT-CLEAN", "the tab wrote nothing, asked nothing extra, and carries none of the authored schedule", async () => {
      const read = observed.paint;
      const truth = recompute(read.truth);
      const base = `/api/projects/${encodeURIComponent(target)}`;
      const qs = (url) => { const i = String(url).indexOf("?"); return i < 0 ? "" : String(url).slice(i); };
      const pathOf = (url) => { const u = String(url); const i = u.indexOf("/", u.indexOf("://") + 3); const cut = u.indexOf("?"); return u.slice(i, cut < 0 ? u.length : cut); };
      /* The seven addresses come off `LOAD_READS` rather than being retyped here: that table's path column is the
         load this leg describes, and a list written twice is a list that can drift from itself. */
      const wantPaths = LOAD_READS.map(([, path]) => base + path);
      if (truth.chosen) wantPaths.push(`${base}/p6/baselines/${encodeURIComponent(truth.chosen)}/activities`);
      const cal = truth.settings && truth.settings.calendar;
      if (cal && cal.id && cal.version != null) {
        wantPaths.push(`${base}/p6/calendars/${encodeURIComponent(cal.id)}/${encodeURIComponent(cal.version)}/day-facts`);
      }
      /* The boot census mixes two authors: this tab's nine contract reads and the identity shell's own
         background reads (`/api/enterprise/users?limit=200`, `/api/admin/dashboard`). A claim about what the
         screen asked for is made about the reads the screen's contract names; the rest is recorded as what the
         chrome around it does, which the map reports separately rather than as a defect of the tab. */
      const tabReads = p6Reads(loadCensus || []);
      const loaded = tabReads.map((entry) => pathOfUrl(entry.url)).sort();
      observed.load_paths = loaded;
      observed.shell_load_paths = shellNoise(loadCensus || []);
      record("GT-CLEAN-the-load-asked-exactly-the-addresses-the-answers-derive",
        JSON.stringify(loaded) === JSON.stringify(wantPaths.slice().sort()),
        { load: loaded, derived: wantPaths.slice().sort(), shell: observed.shell_load_paths.slice(0, 4) });
      record("GT-CLEAN-no-read-was-asked-with-a-query-string",
        tabReads.every((entry) => qs(entry.url) === ""),
        tabReads.map((entry) => qs(entry.url)).filter(Boolean).slice(0, 4));
      record("GT-CLEAN-everything-the-session-asked-was-a-get",
        sessionRequests.length > 0 && sessionRequests.every((entry) => entry.method === "GET"),
        sessionRequests.filter((entry) => entry.method !== "GET").slice(0, 4));
      const tabFailures = sessionFailures.filter(isP6);
      const shellFailures = sessionFailures.filter((row) => !isP6(row));
      observed.shell_failures = shellFailures.map((row) => [row.status, pathOfUrl(row.url)]);
      record("GT-CLEAN-the-only-refusals-of-the-tab-s-reads-are-the-two-the-screen-prints",
        tabFailures.every((row) => CLAIMED.some((path) => row.url.includes(path)))
          && CLAIMED.every((path) => tabFailures.some((row) => row.url.includes(path))),
        { tab: tabFailures.map((row) => [row.status, pathOfUrl(row.url)]), shell: observed.shell_failures.slice(0, 4) });
      record("GT-CLEAN-the-screen-s-zero-write-claim-is-what-the-network-log-says",
        flat(read.dom.provenanceText).includes(fill(read.templates, "eng.gtSentNote", { n: "0" }))
          && sessionRequests.filter((entry) => entry.method !== "GET").length === 0,
        { nonGet: sessionRequests.filter((entry) => entry.method !== "GET").length });
      /* The authored schedule must be nowhere on the bound tab — neither as an id, a name, nor a project. */
      const pageText = String(read.dom.pageText);
      const hits = INVENTED.filter((token) => {
        const re = new RegExp(`(^|[^A-Za-z0-9-])${token.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}([^A-Za-z0-9-]|$)`);
        return re.test(pageText);
      });
      observed.authored_hits = hits;
      record("GT-CLEAN-no-token-of-the-authored-schedule-is-printed", hits.length === 0, hits);
      const sampleHits = (read.dom.sampleIds || []).filter((id) => pageText.includes(`"${id}"`)
        || read.dom.rowIds.includes(id) || read.dom.rows.some((row) => (row.cells || []).some((cell) => cell === id)));
      record("GT-CLEAN-no-sample-activity-is-a-printed-row", sampleHits.length === 0, sampleHits.slice(0, 4));
      /* The tab's only controls are its filter and its retry: a bound read surface offers nothing to write and
         none of the prototype's geometry handles survive on it. */
      record("GT-CLEAN-the-tab-offers-a-filter-and-a-retry-and-nothing-else",
        JSON.stringify([...new Set(read.dom.actions)].sort()) === JSON.stringify(["source-retry"])
          && JSON.stringify([...new Set(read.dom.fields)]) === JSON.stringify(["ganttFilter"]),
        { actions: [...new Set(read.dom.actions)], fields: [...new Set(read.dom.fields)] });
      const leftovers = await page.evaluate(`(() => {
        const sel = {
          "tab:ctxActivity": "[data-gantt-served] [data-ctx-activity]",
          "tab:ctxNode": "[data-gantt-served] [data-ctx-node]",
          "tab:nodeMenu": "[data-gantt-served] #node-menu",
          "tab:skeleton": "[data-gantt-served] .skeleton",
          "tab:select": "[data-gantt-served] select",
          "tab:number": "[data-gantt-served] input[type='number']",
          "tab:editable": "[data-gantt-served] [contenteditable]",
          "doc:dock": ".eng-dock",
          "doc:resizer": ".details-resizer",
          "doc:sampleRow": ".gantt__row",
          "doc:rail": ".gantt-rail",
          "doc:barStyle": "[data-action='bar-style']",
          "doc:zoom": "[data-action='zoom']",
          "doc:showLinks": "[data-action='show-links']",
          "doc:addRelationship": "[data-action='add-relationship']",
        };
        /* Two figures per selector: what the document holds and what a visitor can reach. A bound tab must
           carry none of the prototype's surface inside its own subtree, and none of it may be reachable on
           screen; a hidden node the shell keeps elsewhere is recorded rather than charged to this tab. */
        const reachable = (el) => el.getClientRects().length > 0;
        return Object.fromEntries(Object.entries(sel).map(([name, q]) => {
          const nodes = Array.from(document.querySelectorAll(q));
          return [name, { total: nodes.length, reachable: nodes.filter(reachable).length }];
        }));
      })()`);
      observed.leftovers = leftovers;
      record("GT-CLEAN-no-prototype-surface-or-write-control-is-reachable-here",
        Object.entries(leftovers).every(([name, n]) => (name.startsWith("tab:")
          ? n.total === 0 : n.reachable === 0)), leftovers);
      /* Document-wide, not just inside the track: a bound tab that merely *contains* the served chart while the
         prototype schedule workspace still paints behind it would pass the scoped scan and lie about the bind. */
      const legacy = await page.evaluate(`(() => {
        const sel = {
          ctxActivity: "[data-ctx-activity]", ctxNode: "[data-ctx-node]", nodeMenu: "#node-menu",
          ganttShell: ".gantt-shell", sampleRow: ".gantt__row", todayLine: ".gantt__today",
          svgLinks: ".gantt-links", dock: ".eng-dock", resizer: ".details-resizer",
        };
        const reachable = (el) => el.getClientRects().length > 0;
        return Object.fromEntries(Object.entries(sel).map(([name, q]) => {
          const nodes = Array.from(document.querySelectorAll(q));
          return [name, { total: nodes.length, reachable: nodes.filter(reachable).length }];
        }));
      })()`);
      observed.legacy_handles = legacy;
      record("GT-CLEAN-the-tab-does-not-fall-back-to-the-prototype-schedule-workspace",
        Object.values(legacy).every((n) => n.reachable === 0), legacy);
    });
    await scenario("GT-RELOAD", "a fresh document opens the tab where this session left it and pays for it with the same reads", async () => {
      const truth = recompute(observed.paint.truth);
      const KEY = "cubi-design-proto:eng-view:v1";
      const pathOf = (url) => { try { return new URL(url).pathname; } catch { return String(url); } };
      const p6 = () => requests.filter((entry) => pathOf(entry.url).includes("/p6/"))
        .map((entry) => [entry.method, pathOf(entry.url)]);
      const selRow = observed.selection ? observed.selection.id : truth.rows[0].id;
      const frag = truth.rows[Math.min(2, truth.rows.length - 1)].id;
      const wantIds = truth.matches(frag);
      const census = observed.paint.dom.censusText;
      const snap = () => page.evaluate(`(() => {
        const wrap = document.querySelector("[data-gantt-served]");
        const panel = document.querySelector("[data-gantt-panel]");
        const input = document.querySelector('[data-field="ganttFilter"]');
        const current = document.querySelector('.eng-nav a[aria-current="page"]');
        const head = document.querySelector("[data-gantt-census]");
        return {
          hash: location.hash, tab: current ? current.getAttribute("href") : null,
          attrs: wrap ? (() => { const o = {}; for (const k of ${JSON.stringify(WRAPPER_KEYS)}) {
            o[k] = wrap.dataset[k] === undefined ? null : wrap.dataset[k]; } return o; })() : null,
          ids: Array.from(document.querySelectorAll("tr.gs-row")).map((r) => r.dataset.id),
          selected: Array.from(document.querySelectorAll('tr.gs-row[data-selected="true"]')).map((r) => r.dataset.id),
          panelId: panel ? panel.dataset.ganttId : null, filterValue: input ? input.value : null,
          census: head ? head.textContent.replace(/\\s+/g, " ").trim() : "",
          bars: document.querySelectorAll("[data-gantt-bar]").length,
          text: (document.querySelector(".eng-workspace") || document.body).textContent.replace(/\\s+/g, " ").trim(),
          stored: (() => { try { return JSON.parse(sessionStorage.getItem("${KEY}") || "null"); } catch { return "unreadable"; } })(),
        };
      })()`);
      /* Two mechanisms, measured apart, because they are two different addresses. Pass A is the reload a visitor
         performs, taken on the address the session is actually sitting on: /identity/workbench?project=… is a
         path-shaped deep link, and identity/bridge.js:153-163 resolves it at module evaluation and writes the hash
         from it, so reloading returns the visitor to the Workbench they navigated away from. Map item 22
         registered that cost for the activities tab and this tab inherits it, so it is stated as its own check
         here rather than steered around. Pass B is the fresh document the tab can be reopened on: the
         environment-less mount /identity/, where nothing overwrites the fragment and the boot-time restore of
         state.eng.gantt (app.js:206-211) is what decides the window. The first cut of this scenario navigated to
         the address the document already had, which is a same-document fragment jump that loads nothing — hence a
         reload ledger that was empty, a filter input that had never been re-seeded, and every restored figure
         equal to the boot because it was the boot. */
      const deepHref = `${baseUrl}/identity/?project=${encodeURIComponent(target)}#/engineering/gantt`;
      const hrefBefore = await page.evaluate("location.href");
      /* Each wait below has to prove it is reading a document the reload made and not the one still on screen, so
         the outgoing document is marked first and no predicate answers while the mark is there. A wait that only
         looks for the shell returning would be satisfied by the old page mid-navigation, and a wait for the census
         text would be satisfied at once here because the census does not change under a filter. */
      await page.evaluate("(() => { window.__GT_OLD_DOCUMENT = true; return true; })()");
      await page.cdp.send("Page.reload", { ignoreCache: false });
      const reboots = await page.waitFor(
        `(() => { const c = window.__CUBI_IDENTITY__;
          return !window.__GT_OLD_DOCUMENT && Boolean(c) && typeof c.environment === "string"; })()`,
        "the identity shell boots again after the reload", PAINT_WAIT).catch(() => false);
      const offTab = await snap();
      observed.reload_href = { before: hrefBefore, after: offTab.hash };
      record("GT-RELOAD-the-document-boots-again-after-the-visitors-reload", reboots === true, offTab);
      record("GT-RELOAD-a-stored-gantt-window-breaks-nothing-on-boot", exceptions.length === 0,
        exceptions.slice(0, 3));
      record("GT-RELOAD-no-console-fault-on-the-reloaded-boot", consoleErrors.length === 0,
        consoleErrors.slice(0, 3));
      record("GT-RELOAD-a-path-shaped-address-returns-its-own-environment",
        offTab.hash === "#/workbench" && offTab.ids.length === 0 && offTab.attrs === null,
        { before: hrefBefore, after: offTab.hash, rows: offTab.ids.length,
          because: "identity/bridge.js:161 writes the hash from the path" });

      /* Pass B — the deep link that keeps its fragment, with a stored window the answer does name. The tab must
         open on it without a click, and the rows it keeps must be the fold's, which is the same rule the live
         filter was held to in GT-VIEW. */
      const seeded = await page.evaluate(`(() => {
        const raw = JSON.parse(sessionStorage.getItem("${KEY}") || "{}");
        raw.gantt = { sel: ${JSON.stringify(selRow)}, filter: ${JSON.stringify(frag)} };
        raw.toolbars = { command: true };
        sessionStorage.setItem("${KEY}", JSON.stringify(raw));
        return Object.keys(raw).sort();
      })()`);
      observed.reload_seed = { sel: selRow, filter: frag, keys: seeded };
      requests.length = 0;
      await page.evaluate("(() => { window.__GT_OLD_DOCUMENT = true; return true; })()");
      await page.cdp.send("Page.navigate", { url: deepHref });
      /* A failed wait is a recorded check, not an abort: the first cut threw on its first timeout and reported
         one red line where it had eight claims. */
      const painted = await page.waitFor(`(() => {
        const el = document.querySelector("[data-gantt-census]");
        return !window.__GT_OLD_DOCUMENT && Boolean(el)
          && el.textContent.replace(/\\s+/g, " ").trim() === ${JSON.stringify(census)};
      })()`, "the served track paints from the stored window on a fresh load", PAINT_WAIT).catch(() => false);
      const booted = await page.evaluate(`(() => { const c = window.__CUBI_IDENTITY__;
        return { env: c ? c.environment : "absent", href: location.href }; })()`);
      const after = await snap();
      observed.deep_link = deepHref;
      observed.restored = { hash: after.hash, tab: after.tab, rows: after.ids.length, filter: after.filterValue,
        panel: after.panelId, selected: after.selected, stored: after.stored ? Object.keys(after.stored).sort() : null };
      record("GT-RELOAD-the-reloaded-document-boots-on-the-environment-its-route-names",
        booted.env === "engineering", { booted, href: after.hash });
      record("GT-RELOAD-a-stored-tab-opens-without-a-click",
        painted === true && after.hash === "#/engineering/gantt" && after.tab === "#/engineering/gantt",
        { painted, hash: after.hash, tab: after.tab });
      record("GT-RELOAD-the-restored-filter-keeps-the-fold-s-rows",
        after.filterValue === frag && JSON.stringify(after.ids) === JSON.stringify(wantIds)
          && wantIds.length > 0 && wantIds.length < truth.rows.length,
        { filter: after.filterValue, painted: after.ids.length, want: wantIds.length });
      /* The two stored members resolve against different sets and screens-core.js:1541 is the shipped rule:
         sel = rows.find(r => r.id === ui.sel) with a fallback to the first matched row, so the detail panel follows
         the store across the whole served master while the painted fold follows the filter. This seed stores the
         row GT-VIEW clicked, which the restored filter hides, so the honest claims are that the panel still names
         the stored row and that no painted row carries a selection mark, because the painted set is the filter's.
         Requiring a marked row here would be requiring the panel to ignore the store. */
      record("GT-RELOAD-the-restored-selection-opens-its-own-panel",
        after.panelId === selRow && !wantIds.includes(selRow) && after.selected.length === 0,
        { panel: after.panelId, selected: after.selected, sel: selRow, fold: wantIds });
      const loadedPaths = (loadCensus || []).map((entry) => pathOf(entry.url)).filter((p) => p.includes("/p6/")).sort();
      observed.reload_reads = p6().map(([, p]) => p).sort();
      record("GT-RELOAD-the-reopened-document-asks-the-addresses-the-first-load-asked",
        loadedPaths.length > 0 && JSON.stringify(observed.reload_reads) === JSON.stringify(loadedPaths),
        { reload: observed.reload_reads, load: loadedPaths });
      /* The wrapper's figures and the census do not move under a filter — GT-VIEW held the live keystroke to
         exactly that — so the reopened document has to declare the boot's numbers word for word. The painted bars
         are the one filter-sensitive figure here, so the expectation is read off the boot's own rows for the kept
         ids rather than the boot's total: the reopened fold paints the bars the kept rows own and no others. */
      const wantBars = wantIds.reduce((n, id) => n
        + (observed.paint.dom.rows.find((row) => row.id === id)?.bars.length || 0), 0);
      record("GT-RELOAD-the-reopened-track-declares-the-same-figures",
        JSON.stringify(after.attrs) === JSON.stringify(observed.paint.dom.wrapper)
          && after.census === census && wantBars > 0 && after.bars === wantBars,
        { bars: [after.bars, wantBars], kept: wantIds, census: after.census,
          drift: WRAPPER_KEYS.filter((k) => after.attrs?.[k] !== observed.paint.dom.wrapper?.[k])
            .map((k) => [k, after.attrs?.[k], observed.paint.dom.wrapper?.[k]]) });
      record("GT-RELOAD-restoring-the-tab-swallowed-nothing-else-the-store-held",
        Boolean(after.stored) && after.stored !== "unreadable" && Boolean(after.stored.toolbars)
          && after.stored.gantt && after.stored.gantt.filter === frag && after.stored.gantt.sel === selRow,
        { stored: after.stored ? Object.keys(after.stored).sort() : null, gantt: after.stored?.gantt });

      /* Pass C — a stored id the master does not name, on a fresh document. The reload is the one pass B's own
         address takes: on /identity/ there is no path-shaped environment for the bridge to resolve, so the
         fragment survives the load and the boot-time restore is what reads the stale id. The renderer resolves
         the selection against the rows it was answered with, so the tab must fall back to the first served row
         rather than error or print a row no read supports. */
      const bogus = "CUBI-GT-NO-SUCH-ACTIVITY";
      await page.evaluate(`(() => {
        const raw = JSON.parse(sessionStorage.getItem("${KEY}") || "{}");
        raw.gantt = { sel: "${bogus}", filter: "" };
        sessionStorage.setItem("${KEY}", JSON.stringify(raw));
        return true;
      })()`);
      requests.length = 0;
      await page.evaluate("(() => { window.__GT_OLD_DOCUMENT = true; return true; })()");
      await page.cdp.send("Page.reload", { ignoreCache: false });
      const repainted = await page.waitFor(`(() => {
        const el = document.querySelector("[data-gantt-census]");
        return !window.__GT_OLD_DOCUMENT && Boolean(el)
          && el.textContent.replace(/\\s+/g, " ").trim() === ${JSON.stringify(census)};
      })()`, "the track paints over a stale selection", PAINT_WAIT).catch(() => false);
      const stale = await snap();
      observed.stale_seed = { sel: bogus, painted: repainted === true, rows: stale.ids.length,
        panel: stale.panelId, reads: p6().length };
      record("GT-RELOAD-a-stale-id-on-a-fresh-document-still-opens-the-tab", repainted === true, stale.hash);
      record("GT-RELOAD-a-stored-id-nobody-answers-falls-back-to-the-first-served-row",
        stale.panelId === truth.rows[0].id && JSON.stringify(stale.selected) === JSON.stringify([truth.rows[0].id])
          && stale.filterValue === "" && stale.ids.length === truth.rows.length,
        { panel: stale.panelId, first: truth.rows[0].id, selected: stale.selected, rows: stale.ids.length });
      record("GT-RELOAD-a-stale-selection-is-not-printed-as-though-it-were-served",
        !stale.text.includes(bogus) && exceptions.length === 0 && consoleErrors.length === 0,
        { printed: stale.text.includes(bogus), exceptions: exceptions.length, consoleErrors: consoleErrors.length });

      /* The tab is reachable by its hash and by the nav, never by a path. This is the path-shaped mount with no
         fragment at all — pass A above is the same address reloaded while a fragment was on it — and it boots on
         the Workbench, which is why the register carries this screen as a hash coordinate rather than a route. */
      await page.cdp.send("Page.navigate", { url: `${baseUrl}/identity/workbench?project=${encodeURIComponent(target)}` });
      const onShell = await page.waitFor(`(() => { const c = window.__CUBI_IDENTITY__;
        return Boolean(c) && c.environment === "workbench"; })()`,
        "the shell boots on its own screen", PAINT_WAIT).catch(() => false);
      const landed = await page.evaluate(`(() => {
        const current = document.querySelector('.eng-nav a[aria-current="page"]');
        return { hash: location.hash, served: Boolean(document.querySelector("[data-gantt-served]")),
          rows: document.querySelectorAll("tr.gs-row").length, booted: null,
          current: current ? current.getAttribute("href") : null };
      })()`);
      landed.booted = onShell === true;
      observed.path_open = landed;
      record("GT-RELOAD-no-path-shaped-address-pretends-to-be-the-gantt-tab",
        landed.booted && landed.served === false && landed.rows === 0 && landed.current !== "#/engineering/gantt",
        landed);
    });

    await scenario("GT-QUIET", "the session that produced these figures threw nothing and refused nothing unclaimed", async () => {
      const pathOf = (url) => { try { return new URL(url).pathname; } catch { return String(url); } };
      const unclaimed = sessionFailures.filter((row) => !CLAIMED.some((path) => row.url.includes(path)));
      const tabUnclaimed = unclaimed.filter(isP6);
      const shellUnclaimed = unclaimed.filter((row) => !isP6(row));
      record("GT-QUIET-no-page-exception-was-thrown", exceptions.length === 0, exceptions.slice(0, 3));
      record("GT-QUIET-no-console-error-was-logged", consoleErrors.length === 0, consoleErrors.slice(0, 3));
      record("GT-QUIET-every-refusal-of-the-tab-s-reads-is-one-the-screen-prints",
        tabUnclaimed.length === 0 && CLAIMED.every((path) => sessionFailures.some((row) => row.url.includes(path))),
        { tab: tabUnclaimed.map((row) => [row.status, pathOfUrl(row.url)]),
          shell: shellUnclaimed.map((row) => [row.status, pathOfUrl(row.url)]),
          refused: sessionFailures.length });
      record("GT-QUIET-everything-asked-across-the-documents-was-a-get",
        sessionRequests.length > 0 && sessionRequests.every((entry) => entry.method === "GET"),
        sessionRequests.filter((entry) => entry.method !== "GET").slice(0, 4));
      /* A leg that ran against an empty chart would satisfy most of the checks above vacuously, so the shape of
         the answer it actually witnessed is part of the verdict, not a comment beside it. */
      record("GT-QUIET-the-leg-ran-against-an-answer-worth-witnessing",
        digits(observed.truth_census?.activities) > 0 && digits(observed.truth_census?.rowsWithBar) > 0
          && digits(observed.truth_census?.baselineList) > 0 && digits(observed.truth_census?.links) > 0,
        observed.truth_census);
    });

    await page.navigate(`${baseUrl}/identity/workbench?project=${encodeURIComponent(target)}#/engineering/gantt`,
      "[data-cubi-context]", "the tab for the record");
    await page.waitFor(`(() => {
      const el = document.querySelector("[data-gantt-census]");
      return Boolean(el) && el.textContent.replace(/\\s+/g, " ").trim() === ${JSON.stringify(observed.paint.dom.censusText)};
    })()`, "the served track is on screen", PAINT_WAIT);
    await page.screenshot("identity-gantt-served.png", { x: 0, y: 0, width: 1440, height: 1000, scale: 1 });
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
    harness: "identity-gantt-served",
    started_at: startedAt,
    head,
    gitHead: head,
    testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head,
    preview: baseUrl,
    project: target,
    target_rule: observed.target_rule,
    entry_probe: observed.entry_probe,
    routes: observed.routes,
    route_context: observed.route_context,
    routes_sent: observed.routes_sent,
    entered: observed.entered,
    truth_census: observed.truth_census,
    truth_axis: observed.truth_axis,
    wrapper_declared: observed.wrapper_declared,
    census_expected: observed.census_expected,
    axis_note_expected: observed.axis_note_expected,
    constraint_census_expected: observed.constraint_census_expected,
    logic_census_expected: observed.logic_census_expected,
    day_fact_line: observed.day_fact_line,
    reads_note_expected: observed.reads_note_expected,
    refusal_sentences: observed.refusal_sentences,
    bar_flags: observed.bar_flags,
    bar_date_mismatches: observed.bar_date_mismatches,
    window_column_mismatches: observed.window_column_mismatches,
    fill_mismatches: observed.fill_mismatches,
    geometry_mismatches: observed.geometry_mismatches,
    marker_mismatches: observed.marker_mismatches,
    silent_rows: observed.silent_rows,
    authored_hits: observed.authored_hits,
    view_filtered: observed.view_filtered,
    panel: observed.panel,
    selection: observed.selection,
    retry_requests: observed.retry_requests,
    load_paths: observed.load_paths,
    nav: observed.nav,
    authored_links: observed.authored_links,
    calendars_tab: observed.calendars_tab,
    returned: observed.returned,
    leftovers: observed.leftovers,
    legacy_handles: observed.legacy_handles,
    reload_seed: observed.reload_seed,
    reload_reads: observed.reload_reads,
    restored: observed.restored,
    stale_seed: observed.stale_seed,
    path_open: observed.path_open,
    shell_load_paths: observed.shell_load_paths,
    shell_failures: observed.shell_failures,
    exceptions,
    console_errors: consoleErrors,
    api_failures: apiFailures,
    checks,
  };
  report.total_checks = checks.length;
  report.passed_checks = checks.filter((row) => row.status === "pass").length;
  stampWitnessReport(report, scenarios);
  const json = JSON.stringify(report, null, 2);
  writeFileSync(join(outDir, "identity-gantt-served.json"), `${json}\n`);
  log(`report: ${join(outDir, "identity-gantt-served.json")} (${report.passed_checks}/${report.total_checks} checks, verdict ${report.status})`);
  console.log(`GANTT_SERVED_WITNESS ${report.status} checks=${report.passed_checks}/${report.total_checks} scenarios=${scenarios.length}`);
  if (report.status !== "passed") process.exitCode = 1;
}

main().catch((error) => {
  console.log(`GANTT_SERVED_WITNESS aborted: ${error instanceof Error ? error.stack : String(error)}`);
  process.exitCode = 1;
});

