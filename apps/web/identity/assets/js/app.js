/* ==========================================================================
   CUBI prototype — application controller
   Hash router, state, interactions, overlays.
   Reads go to the CUBI API only through ./source.js, and only for the bound
   environments (Enterprise today); the rest still render the labelled sample.
   Nothing in this document writes to the platform: every control that would
   mutate a project is either absent or states that it is a design sample.
   ========================================================================== */

import { t, tr, fmtDate, fmtNum, money } from "./i18n.js";
import { project, activities, links, activityMeta, activityCodeSets, udfDefs, wbsNodes, baselines, calendars, resources, roles as resRoles, resourceAssignments, resourceShifts, DEMO_DATA_DATE, DEFAULT_PROJECT_CALENDAR } from "./data.js";
import { workingDaysBetween, addWorkingDays } from "./i18n.js";
import { renderWorkbench, statusBadge, esc, icon, DEMO_CAL_MONTH, weekdayName, resBook } from "./screens-core.js";
import { renderEngineering, renderActivityDrawer, cmdbarRegistry, cmdbarLabel } from "./screens-eng.js";
import { buildRows, rowsToActivities, nodesById, nodeChildren, topNodes, rebuildModel } from "./eng-model.js";
import { validateLink, LAG_LIMIT } from "./cpm.js";
import { calendarBook, CAL_SCOPES, EX_TYPES, exceptionIdOf } from "./calendars.js";
import { RES_TYPE_LABEL, RATE_TYPES, RATE_SOURCES } from "./resources.js";
import { renderEnterprise, renderScenario, renderReports, renderAssistantDrawer, renderAssistantPage, renderSettings, renderSystem } from "./screens-other.js";
import {
  MODE_LIVE, environmentDataMode, surfaceMode, enterpriseState, loadEnterprise, onModelChange,
  scenarioState, loadScenario, createReflection, previewMerge,
  reportsState, reportsView, loadReports, selectReportsPeriod, exportReport,
  assistantState, loadAssistant, askAssistant, assistantView, clearAssistantThread,
  providerState, loadProviderStatus, askProvider, setProviderMode, setProviderModel,
  workbenchState, loadWorkbench, selectPortfolioGroup,
  resourcesState, resourcesView, loadResources,
  activitiesState, activitiesView, loadActivities,
  wbsState, wbsView, loadWbs,
  identityActorState, loadIdentityActor,
} from "./source.js";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const PREF_KEY = "cubi-design-proto:v1";
const params = new URLSearchParams(location.search);

function readPrefs() {
  try { return JSON.parse(localStorage.getItem(PREF_KEY) || "{}"); } catch { return {}; }
}
function writePrefs() {
  try {
    localStorage.setItem(PREF_KEY, JSON.stringify({
      theme: state.theme, lang: state.lang, density: state.density,
      device: state.device, motion: state.settings.motion, cmdBar: state.cmdBar,
    }));
  } catch { /* storage may be unavailable on file:// — prototype still works */ }
}

const stored = readPrefs();
const prefersReduced = typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

const state = {
  lang: params.get("lang") || stored.lang || "en",
  theme: params.get("theme") || stored.theme || "light",
  density: params.get("density") || stored.density || "compact",
  device: params.get("device") || stored.device || "desktop",
  /* Command Bar customization lives with the other preferences (the product keeps it in the user's
     preference file), not in the session view state: a reload must not silently restore the bar. */
  cmdBar: { text: true, hidden: [], order: [], locked: false },
  settings: {
    motion: params.get("motion") ? params.get("motion") === "reduced" : (stored.motion ?? prefersReduced),
    focusRing: false,
    confirmWrites: true,
    compactDefault: false,
    contextAccent: true,
  },
  route: { name: "workbench", sub: null },
  eng: {
    view: "split",
    status: "all",
    criticalOnly: false,
    filter: "",
    group: "wbs",
    sort: { key: "id", dir: 1 },
    selectedId: params.get("drawer") || "A220",
    detailTab: "general",
    zoom: "month",
    scale: 1,
    columns: { wbs: true, pct: true, baseline: false, cost: true, status: true, code: true, udf: true },
    collapsed: {},
    groupCollapsed: {},
    groupLevels: ["wbs"],
    codeFilter: "all",
    barStyle: "status",
    showLinks: true,
    showLinkLabels: false,
    showNonWork: true,
    showLegend: true,
    detailsOpen: false,
    detailsWidth: 380,
    toolbars: { command: true, filter: true, view: true },
    edits: {},
    clipMarked: [],
    checked: [],
    links: links.map((l) => ({ ...l })),
    meta: JSON.parse(JSON.stringify(activityMeta)),
    customCodes: { discipline: [], phase: [] },
    relTypeFilter: "all",
    /* Which calendar list and month the Calendars page is showing (view state, Help p.161). */
    cal: { scope: "project", sel: null, month: DEMO_CAL_MONTH },
  },
  /* Which portfolio group the Enterprise screen is scoped to. The group list itself
     comes from the platform (/api/session/portfolio), never from the sample. */
  enterprise: { group: "" },
  /* Scenario Studio keeps no local view state: the reflection list, the menu gate and the
     merge readiness are the scenario service's answers, held in source.js. */
  assistant: { compact: false },
  columnsOpen: false,
};

if (stored.cmdBar && typeof stored.cmdBar === "object") {
  state.cmdBar = {
    text: stored.cmdBar.text !== false,
    hidden: Array.isArray(stored.cmdBar.hidden) ? stored.cmdBar.hidden.filter((x) => typeof x === "string") : [],
    order: Array.isArray(stored.cmdBar.order) ? stored.cmdBar.order.filter((x) => typeof x === "string") : [],
    locked: Boolean(stored.cmdBar.locked),
  };
}

const ENG_VIEW_KEY = "cubi-design-proto:eng-view:v1";
function readEngView() {
  try { return JSON.parse(sessionStorage.getItem(ENG_VIEW_KEY) || "{}"); } catch { return {}; }
}
/* The tab and mode vocabularies are declared above every reader of them, because a stored view is restored
   at module evaluation and a `const` below this point is still in its temporal dead zone there: with a
   saved Resources window in session storage, the reference threw and the identity document never booted.
   The Activities vocabulary joins it for the same reason (map item 22). */
const RES_TABS = ["details", "roles", "prices", "notes"];
const RES_GRANS = ["month", "week"];
const ACT_TABS = ["status", "dates", "gaps"];
const ACT_MODES = ["wbs", "list"];
/* The bound WBS tab (map item 23) has its own two modes — the hierarchy the answer builds, or a flat list of
   the nodes it named — and the same boot rule as the others: the stored view is restored below, so the
   vocabulary it is checked against has to be declared before that. */
const WBS_MODES = ["tree", "list"];
const storedEng = readEngView();
for (const key of ["collapsed", "groupCollapsed", "labels", "checked"]) {
  if (storedEng[key] && typeof storedEng[key] === "object" && !Array.isArray(storedEng[key]) && key !== "checked") state.eng[key] = storedEng[key];
}
for (const key of ["groupLevels", "checked"]) {
  if (Array.isArray(storedEng[key])) state.eng[key] = storedEng[key];
}
for (const key of ["group", "codeFilter", "barStyle", "detailTab", "zoom"]) {
  if (typeof storedEng[key] === "string") state.eng[key] = storedEng[key];
}
/* The docked panel restores with the activity it was showing, so a reload cannot silently swap
   the panel under the reader. A ?drawer= deep link still wins below. */
if (typeof storedEng.selectedId === "string" && activities.some((a) => a.id === storedEng.selectedId)) state.eng.selectedId = storedEng.selectedId;
if (storedEng.sort && typeof storedEng.sort.key === "string") state.eng.sort = { key: storedEng.sort.key, dir: storedEng.sort.dir === -1 ? -1 : 1 };
for (const key of ["showLinks", "showLinkLabels", "showNonWork", "showLegend", "detailsOpen", "criticalOnly"]) {
  if (typeof storedEng[key] === "boolean") state.eng[key] = storedEng[key];
}
if (Number.isFinite(storedEng.detailsWidth)) state.eng.detailsWidth = Math.max(310, Math.min(560, storedEng.detailsWidth));
if (Number.isFinite(storedEng.scale)) state.eng.scale = Math.max(0.6, Math.min(2.4, storedEng.scale));
if (storedEng.columns) state.eng.columns = { ...state.eng.columns, ...storedEng.columns };
if (storedEng.meta && typeof storedEng.meta === "object") state.eng.meta = { ...state.eng.meta, ...storedEng.meta };
if (typeof storedEng.relTypeFilter === "string") state.eng.relTypeFilter = storedEng.relTypeFilter;
if (storedEng.cal && typeof storedEng.cal === "object") {
  const sc = CAL_SCOPES.includes(storedEng.cal.scope) ? storedEng.cal.scope : "project";
  state.eng.cal = {
    scope: sc,
    sel: typeof storedEng.cal.sel === "string" && calendars.some((c) => c.id === storedEng.cal.sel) ? storedEng.cal.sel : null,
    month: /^\d{4}-\d{2}$/.test(String(storedEng.cal.month || "")) ? storedEng.cal.month : DEMO_CAL_MONTH,
  };
}
if (storedEng.res && typeof storedEng.res === "object") {
  state.eng.res = {
    mode: storedEng.res.mode === "list" ? "list" : "hierarchy",
    tab: RES_TABS.includes(storedEng.res.tab) ? storedEng.res.tab : "details",
    gran: RES_GRANS.includes(storedEng.res.gran) ? storedEng.res.gran : "month",
    /* A stored selection is kept as a string: the sample screens still check it against the shipped
       pool, and the bound Resources tab checks it against the rows the register answers — which are not
       known at boot, so dropping an id here would silently un-select a served row. */
    sel: typeof storedEng.res.sel === "string" ? storedEng.res.sel.slice(0, 60) : null,
    filter: typeof storedEng.res.filter === "string" ? storedEng.res.filter.slice(0, 60) : "",
  };
}
/* The bound Activities tab (map item 22) keeps the same kind of view state, and the same rule about a
   stored selection: the schedule read is not in at boot, so an id is carried as text and the renderer
   decides whether the answer still names it. */
if (storedEng.act && typeof storedEng.act === "object") {
  state.eng.act = {
    mode: ACT_MODES.includes(storedEng.act.mode) ? storedEng.act.mode : "wbs",
    tab: ACT_TABS.includes(storedEng.act.tab) ? storedEng.act.tab : "status",
    sel: typeof storedEng.act.sel === "string" ? storedEng.act.sel.slice(0, 60) : null,
    filter: typeof storedEng.act.filter === "string" ? storedEng.act.filter.slice(0, 60) : "",
  };
}
/* The bound WBS tab (map item 23) stores the same three things, and a stored node id is carried as text for
   the same reason as above: `/p6/wbs` has not answered at boot, so only the renderer can say whether the
   register still names that node. */
if (storedEng.wbs && typeof storedEng.wbs === "object") {
  state.eng.wbs = {
    mode: WBS_MODES.includes(storedEng.wbs.mode) ? storedEng.wbs.mode : "tree",
    sel: typeof storedEng.wbs.sel === "string" ? storedEng.wbs.sel.slice(0, 60) : null,
    filter: typeof storedEng.wbs.filter === "string" ? storedEng.wbs.filter.slice(0, 60) : "",
  };
}
if (storedEng.toolbars && typeof storedEng.toolbars === "object") {
  state.eng.toolbars = { command: storedEng.toolbars.command !== false, filter: storedEng.toolbars.filter !== false, view: storedEng.toolbars.view !== false };
}
/* state.eng.edits is deliberately not restored: a pasted cell value lives only in this
   browser session, so a reload always returns the untouched synthetic project data. */
function saveEngView() {
  try {
    sessionStorage.setItem(ENG_VIEW_KEY, JSON.stringify({
      collapsed: state.eng.collapsed, groupCollapsed: state.eng.groupCollapsed,
      groupLevels: state.eng.groupLevels, group: state.eng.group, codeFilter: state.eng.codeFilter,
      barStyle: state.eng.barStyle, detailTab: state.eng.detailTab, zoom: state.eng.zoom, scale: state.eng.scale,
      sort: state.eng.sort, showLinks: state.eng.showLinks, showLinkLabels: state.eng.showLinkLabels,
      showNonWork: state.eng.showNonWork, showLegend: state.eng.showLegend, detailsOpen: state.eng.detailsOpen,
      detailsWidth: state.eng.detailsWidth, columns: state.eng.columns, criticalOnly: state.eng.criticalOnly, meta: state.eng.meta, relTypeFilter: state.eng.relTypeFilter,
      selectedId: state.eng.selectedId,
      cal: state.eng.cal,
      res: state.eng.res,
      act: state.eng.act,
      wbs: state.eng.wbs,
      toolbars: state.eng.toolbars,
    }));
  } catch { /* session storage can be unavailable; view still works in-memory */ }
}
const overlay = { activity: params.get("drawer") || null, assistant: params.get("assistant") === "1" };
if (params.get("drawer")) { state.eng.detailsOpen = true; state.eng.selectedId = params.get("drawer"); }

/* ============================== Routing ============================== */

const SCREEN_ROUTES = {
  workbench: ["workbench", null],
  "engineering-activities": ["engineering", "activities"],
  "engineering-wbs": ["engineering", "wbs"],
  "engineering-gantt": ["engineering", "gantt"],
  "engineering-resources": ["engineering", "resources"],
  "engineering-costs": ["engineering", "costs"],
  "engineering-progress": ["engineering", "progress"],
  "engineering-baselines": ["engineering", "baselines"],
  "engineering-calendars": ["engineering", "calendars"],
  "engineering-relationships": ["engineering", "relationships"],
  "engineering-reports": ["engineering", "reports"],
  enterprise: ["enterprise", null],
  scenario: ["scenario", null],
  reports: ["reports", null],
  assistant: ["assistant", null],
  settings: ["settings", null],
  system: ["system", null],
};

let screenOverride = Boolean(params.get("screen"));

function routeFromHash() {
  const screen = screenOverride ? params.get("screen") : null;
  if (screen && SCREEN_ROUTES[screen]) {
    const [name, sub] = SCREEN_ROUTES[screen];
    return { name, sub };
  }
  const raw = location.hash.replace(/^#\/?/, "");
  const parts = raw.split("/").filter(Boolean);
  if (!parts.length) return { name: "workbench", sub: null };
  const [head, sub] = parts;
  if (head === "engineering") return { name: "engineering", sub: sub || "activities" };
  if (["workbench", "enterprise", "scenario", "reports", "assistant", "settings", "system"].includes(head)) return { name: head, sub: null };
  return { name: "workbench", sub: null };
}

/* The Gantt route is the sample schedule workspace, and its own view switcher can be reached from a bound
   tab (map item 22): the switcher sets this flag so arriving on `#/engineering/gantt` keeps the view the
   visitor just chose instead of snapping it back to bars. */
let keepEngView = false;
function syncViewForRoute() {
  if (state.route.name !== "engineering") return;
  if (state.route.sub === "gantt") {
    if (keepEngView) { keepEngView = false; } else state.eng.view = "gantt";
  } else if (state.route.sub === "wbs") state.eng.view = "table";
  else if (state.route.sub === "activities" && !state.eng.view) state.eng.view = "split";
}

function navigateTo(hash) {
  screenOverride = false;
  if (location.hash === hash) { state.route = routeFromHash(); syncViewForRoute(); render(); return; }
  location.hash = hash;
}

function contextFor(route) {
  if (!state.settings.contextAccent) return "engineering";
  if (route.name === "enterprise") return "enterprise";
  if (route.name === "scenario") return "scenario";
  if (route.name === "assistant") return "ai";
  return "engineering";
}

/* ============================== Render ============================== */

let restoreFocus = false;

function applyShell() {
  const root = document.documentElement;
  root.lang = state.lang;
  root.dir = state.lang === "fa" ? "rtl" : "ltr";
  root.dataset.theme = state.theme;
  root.dataset.density = state.density;
  root.dataset.context = contextFor(state.route);
  root.dataset.motion = state.settings.motion ? "reduced" : "full";
  root.dataset.focusRing = state.settings.focusRing ? "always" : "auto";
  document.body.dataset.device = state.device;

  const themeBtn = $("#theme-toggle");
  if (themeBtn) {
    const next = state.theme === "light" ? "dark" : "light";
    themeBtn.setAttribute("aria-label", state.lang === "fa"
      ? `تغییر به پوستهٔ ${next === "dark" ? "تیره" : "روشن"}`
      : `Switch to ${next} theme`);
    themeBtn.title = state.theme === "light" ? t(state.lang, "common.dark") : t(state.lang, "common.light");
  }
  const langSel = $("#lang-select");
  if (langSel) langSel.value = state.lang;
  const ctxSel = $("#context-select");
  if (ctxSel) {
    const map = { workbench: "workbench", engineering: "engineering", enterprise: "enterprise", scenario: "scenario", reports: "reports", assistant: "ai" };
    ctxSel.value = map[state.route.name] || "workbench";
  }
  $$("[data-device-btn]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.deviceBtn === state.device)));

  /* The status line must describe the environment the visitor is actually in. A
     bound screen reads the platform, so it is not labelled synthetic; the carried
     project id comes from the real workspace key rather than the sample module.
     Engineering is the environment bound one tab deep: the route's sub-tab is part of the question, so the
     Resources, Activities and WBS tabs read live while the other seven stay on the sample (map items 21,
     22 and 23). */
  const liveEnvironment = surfaceMode(state.route.name, state.route.sub) === MODE_LIVE;
  const bridgeCtx = typeof window !== "undefined" ? window.__CUBI_IDENTITY__ : null;
  const meta = $("#statusbar-meta");
  if (meta) {
    const themeName = state.theme === "light" ? `Titanium Light · ${t(state.lang, "common.light")}` : `Deep Navy · ${t(state.lang, "common.dark")}`;
    const dir = state.lang === "fa" ? "FA-RTL" : "EN-LTR";
    const subject = liveEnvironment && bridgeCtx && bridgeCtx.projectId ? bridgeCtx.projectId : project.id;
    meta.textContent = `${subject} · ${themeName} · ${t(state.lang, `common.${state.density}`)} · ${dir} · ${t(state.lang, `common.${state.device}`)} · build proto-1.0`;
  }
  const demo = $(".statusbar__demo");
  if (demo) {
    demo.innerHTML = `<span class="statusbar__dot" aria-hidden="true"></span> ${esc(t(state.lang, liveEnvironment ? "status.live" : "status.demo"))}`;
    demo.title = t(state.lang, liveEnvironment ? "status.liveHint" : "status.demoHint");
  }
}

function screenHtml() {
  switch (state.route.name) {
    case "workbench": return renderWorkbench(state);
    case "engineering": return renderEngineering(state, state.route.sub);
    case "enterprise": return renderEnterprise(state);
    case "scenario": return renderScenario(state);
    case "reports": return renderReports(state);
    case "assistant": return renderAssistantPage(state);
    case "settings": return renderSettings(state);
    case "system": return renderSystem(state);
    default: return renderWorkbench(state);
  }
}

function render() {
  applyShell();
  const view = $("#view");
  view.innerHTML = screenHtml();
  updateNav();
  renderOverlays();
  afterRender();
  if (state.route.name === "engineering") saveEngView();
}

function updateNav() {
  const key = state.route.name === "assistant" ? "ai" : state.route.name;
  $$(".rail__item").forEach((a) => {
    if (a.dataset.nav === key) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
}

function afterRender() {
  bindSplit();
  bindDetailsResize();
  bindGanttTimescaleDrag();
  if (restoreFocus) {
    const input = $('[data-role="eng-search"]') || $('[data-field="resFilter"]') || $('[data-field="actFilter"]') || $('[data-field="wbsFilter"]');
    if (input) {
      input.focus();
      const len = input.value.length;
      try { input.setSelectionRange(len, len); } catch { /* type=search */ }
    }
    restoreFocus = false;
  }
}

function renderOverlays() {
  const drawerRoot = $("#drawer-root");
  if (overlay.assistant) {
    drawerRoot.innerHTML = renderAssistantDrawer(state);
  } else {
    drawerRoot.innerHTML = "";
  }
}

/* ============================== Split pane behaviour ============================== */

let splitCleanup = null;
function bindSplit() {
  if (splitCleanup) { splitCleanup(); splitCleanup = null; }
  const split = $("#eng-split");
  if (!split) return;
  const left = $('[data-pane="left"]', split);
  const right = $('[data-pane="gantt"]', split);
  const resizer = $(".split__resizer", split);
  if (!left || !right) return;

  let syncing = false;
  const onLeft = () => { if (syncing) return; syncing = true; right.scrollTop = left.scrollTop; syncing = false; };
  const onRight = () => { if (syncing) return; syncing = true; left.scrollTop = right.scrollTop; syncing = false; };
  left.addEventListener("scroll", onLeft, { passive: true });
  right.addEventListener("scroll", onRight, { passive: true });

  let dragging = false;
  const onDown = (e) => {
    if (!resizer) return;
    dragging = true;
    resizer.classList.add("is-dragging");
    try { resizer.setPointerCapture?.(e.pointerId); } catch { /* synthetic or released pointer */ }
    e.preventDefault();
  };
  const onMove = (e) => {
    if (!dragging) return;
    const rect = split.getBoundingClientRect();
    const raw = document.documentElement.dir === "rtl"
      ? ((rect.right - e.clientX) / rect.width) * 100
      : ((e.clientX - rect.left) / rect.width) * 100;
    const pct = Math.min(78, Math.max(26, raw));
    split.style.gridTemplateColumns = `${pct}% 5px minmax(0,1fr)`;
  };
  const onUp = () => { dragging = false; resizer?.classList.remove("is-dragging"); };
  resizer?.addEventListener("pointerdown", onDown);
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);

  const onKey = (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const current = parseFloat(split.style.gridTemplateColumns) || 54;
    const next = Math.min(78, Math.max(26, current + (e.key === "ArrowRight" ? 3 : -3)));
    split.style.gridTemplateColumns = `${next}% 5px minmax(0,1fr)`;
    e.preventDefault();
  };
  resizer?.addEventListener("keydown", onKey);

  splitCleanup = () => {
    left.removeEventListener("scroll", onLeft);
    right.removeEventListener("scroll", onRight);
    resizer?.removeEventListener("pointerdown", onDown);
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    resizer?.removeEventListener("keydown", onKey);
  };
}

let detailsCleanup = null;
function bindDetailsResize() {
  if (detailsCleanup) { detailsCleanup(); detailsCleanup = null; }
  const dock = $("#eng-dock");
  const handle = dock ? $(".details-resizer", dock) : null;
  if (!dock || !handle) return;
  const clamp = (w) => Math.round(Math.max(310, Math.min(560, w)));
  const apply = (w) => {
    state.eng.detailsWidth = clamp(w);
    dock.style.setProperty("--details-w", `${state.eng.detailsWidth}px`);
  };
  let dragging = false;
  let startX = 0;
  let startW = state.eng.detailsWidth;
  const rtl = () => document.documentElement.dir === "rtl";
  const onDown = (e) => {
    dragging = true;
    startX = e.clientX;
    startW = state.eng.detailsWidth;
    handle.classList.add("is-dragging");
    try { handle.setPointerCapture?.(e.pointerId); } catch { /* synthetic or released pointer: window listeners still drive the drag */ }
    e.preventDefault();
  };
  const onMove = (e) => {
    if (!dragging) return;
    const delta = rtl() ? startX - e.clientX : e.clientX - startX;
    apply(startW + delta);
  };
  const onUp = () => {
    if (!dragging) return;
    dragging = false;
    handle.classList.remove("is-dragging");
    saveEngView();
  };
  const onKey = (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const step = e.key === "ArrowRight" ? 20 : -20;
    apply(state.eng.detailsWidth + (rtl() ? -step : step));
    saveEngView();
    e.preventDefault();
  };
  handle.addEventListener("pointerdown", onDown);
  window.addEventListener("pointermove", onMove);
  window.addEventListener("pointerup", onUp);
  handle.addEventListener("keydown", onKey);
  detailsCleanup = () => {
    handle.removeEventListener("pointerdown", onDown);
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerup", onUp);
    handle.removeEventListener("keydown", onKey);
  };
}

/* ============================== Dialogs, menus, toasts ============================== */

/* Timescale drag, the way P6 documents it (Help p.327): grab the minor time unit row and drag it
   right to expand the visible area, left to contract it; grab the major time unit row to move the
   visible timeperiod. The scale multiplier is session view state; the pan is plain scrolling.
   The state lives outside the binder because a scale change re-renders the chart, and afterRender
   re-binds the handlers in the middle of the drag. */
let ganttDrag = null;
let ganttDragCleanup = null;
function bindGanttTimescaleDrag() {
  if (ganttDragCleanup) { ganttDragCleanup(); ganttDragCleanup = null; }
  const ticks = $('[data-gantt-drag="scale"]');
  const months = $('[data-gantt-drag="pan"]');
  const pane = $(".split__pane--gantt");
  if (!ticks && !months) return;
  const clampScale = (s) => Math.round(Math.max(0.6, Math.min(2.4, s)) * 1000) / 1000;
  const down = (kind, el) => (e) => {
    ganttDrag = { kind, startX: e.clientX, startScale: state.eng.scale, startScroll: pane ? pane.scrollLeft : 0 };
    el.classList.add("is-gantt-dragging");
    /* Capture is best-effort: a synthetic or already-released pointer has no active pointer id, and
       a drag that cannot capture still tracks fine through the window listeners. */
    try { el.setPointerCapture?.(e.pointerId); } catch { /* no active pointer */ }
    e.preventDefault();
  };
  const move = (e) => {
    if (!ganttDrag) return;
    const dx = e.clientX - ganttDrag.startX;
    if (ganttDrag.kind === "scale") {
      const next = clampScale(ganttDrag.startScale + dx / 400);
      if (next === state.eng.scale) return;
      state.eng.scale = next;
      render();
    } else if (pane) {
      pane.scrollLeft = Math.max(0, ganttDrag.startScroll - dx);
    }
  };
  const up = () => {
    if (!ganttDrag) return;
    document.querySelectorAll(".is-gantt-dragging").forEach((n) => n.classList.remove("is-gantt-dragging"));
    if (ganttDrag.kind === "scale") saveEngView();
    ganttDrag = null;
  };
  const onScaleDown = ticks ? down("scale", ticks) : null;
  const onPanDown = months ? down("pan", months) : null;
  if (ticks) ticks.addEventListener("pointerdown", onScaleDown);
  if (months) months.addEventListener("pointerdown", onPanDown);
  window.addEventListener("pointermove", move);
  window.addEventListener("pointerup", up);
  ganttDragCleanup = () => {
    ticks.removeEventListener("pointerdown", onScaleDown);
    months.removeEventListener("pointerdown", onPanDown);
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", up);
  };
}

let dialogState = null;

function openDialog({ title, subtitle, body, iconName = "info", tone = "", confirmLabel = t(state.lang, "common.confirm"), cancelLabel = t(state.lang, "common.cancel"), onConfirm, autofocus = "cancel", wide = false, hideCancel = false, focus = null }) {
  closeMenu();
  dialogState = { onConfirm };
  const root = $("#dialog-root");
  root.innerHTML = `<div class="overlay is-visible" data-action="dialog-cancel"></div>
    <div class="dialog ${wide ? "dialog--wide" : ""} is-open" role="dialog" aria-modal="true" aria-labelledby="dialog-title">
      <div class="dialog__head">
        <span class="dialog__icon ${tone}">${icon(iconName)}</span>
        <div style="flex:1">
          <h2 id="dialog-title">${esc(title)}</h2>
          ${subtitle ? `<p class="sub">${esc(subtitle)}</p>` : ""}
        </div>
        <button class="icon-btn" type="button" data-action="dialog-cancel" aria-label="${esc(t(state.lang, "common.close"))}">${icon("close", "icon-sm")}</button>
      </div>
      <div class="dialog__body">${body}</div>
      <div class="dialog__foot">
        ${hideCancel ? "" : `<button class="btn btn--sm" type="button" data-action="dialog-cancel" data-autofocus="${autofocus === "cancel"}">${esc(cancelLabel)}</button>`}
        <button class="btn btn--sm btn--primary" type="button" data-action="dialog-confirm" data-autofocus="${autofocus === "confirm" || hideCancel}">${esc(confirmLabel)}</button>
      </div>
    </div>`;
  /* A dialog that rebuilds itself after each action (the Command Bar customizer) passes `focus` so the
     control the user just used keeps focus instead of jumping to the footer button. */
  const focusTarget = (focus ? $(focus, root) : null) || $(`[data-autofocus="true"]`, root) || $("button", root);
  setTimeout(() => focusTarget?.focus(), 20);
}

function closeDialog() {
  dialogState = null;
  $("#dialog-root").innerHTML = "";
}

let menuState = null;
function openMenu(x, y, items, meta = {}) {
  closeMenu();
  menuState = { items, meta };
  const root = $("#menu-root");
  const html = items.map((it, i) => {
    if (it.sep) return '<div class="menu__sep"></div>';
    if (it.labelOnly) return `<div class="menu__label">${esc(it.labelOnly)}</div>`;
    return `<button type="button" class="menu__item" data-menu-index="${i}" ${it.disabled ? "disabled" : ""} ${it.title ? `title="${esc(it.title)}"` : ""}>
      ${it.icon ? icon(it.icon, "icon-sm") : ""}<span>${esc(it.label)}</span>${it.kbd ? `<span class="menu__shortcut">${esc(it.kbd)}</span>` : ""}</button>`;
  }).join("");
  root.innerHTML = `<div class="menu" role="menu" style="left:${x}px;top:${y}px">${html}</div>`;
  const menu = $(".menu", root);
  const rect = menu.getBoundingClientRect();
  menu.style.left = `${Math.min(x, window.innerWidth - rect.width - 8)}px`;
  menu.style.top = `${Math.min(y, window.innerHeight - rect.height - 8)}px`;
  setTimeout(() => menu.querySelector("button:not(:disabled)")?.focus(), 10);
  document.addEventListener("click", onDocClickCloseMenu, true);
  document.addEventListener("keydown", onMenuKey);
}
function onDocClickCloseMenu(e) {
  if (!e.target.closest(".menu") && !e.target.closest("[data-action='context-menu']")) closeMenu();
}
function onMenuKey(e) {
  if (e.key === "Escape") { closeMenu(); }
}
function closeMenu() {
  menuState = null;
  $("#menu-root").innerHTML = "";
  document.removeEventListener("click", onDocClickCloseMenu, true);
  document.removeEventListener("keydown", onMenuKey);
}

function toast(title, msg, tone = "success") {
  const root = $("#toast-root");
  const el = document.createElement("div");
  el.className = `toast toast--${tone}`;
  el.innerHTML = `${icon(tone === "warning" ? "alert" : tone === "info" ? "info" : "check")}<div><div class="toast__title">${esc(title)}</div>${msg ? `<div class="toast__msg">${esc(msg)}</div>` : ""}</div>`;
  root.appendChild(el);
  setTimeout(() => { el.style.opacity = "0"; el.style.transition = "opacity .2s"; setTimeout(() => el.remove(), 220); }, 4200);
}

function toastFor(code) {
  const L = state.lang;
  const map = {
    schedule: [t(L, "wb.today"), t(L, "common.demoOnly")],
    layout: [t(L, "eng.layout"), t(L, "common.demoOnly")],
    share: [t(L, "eng.share"), L === "fa" ? "در محصول واقعی پیوند اشتراک ساخته می‌شود؛ اینجا چیزی ارسال نشد." : "A share link would be created in the product; nothing was sent here."],
    export: [t(L, "common.export"), t(L, "rep.exportNote")],
    filter: [t(L, "common.filter"), L === "fa" ? "فیلترهای پیشرفته در این نمونه خلاصه شده‌اند." : "Advanced filters are simplified in this demo."],
    locked: [t(L, "common.readOnly"), t(L, "eng.editDisabled")],
    readonly: [t(L, "common.readOnly"), t(L, "eng.editDisabled")],
    preference: [t(L, "sys.toastTitle"), t(L, "sys.toastMsg")],
    copied: [t(L, "eng.copyId"), L === "fa" ? "شناسه در حافظه کپی شد." : "Activity ID copied to the clipboard."],
    density: [t(L, "common.density"), t(L, "common.demoOnly")],
    language: [t(L, "common.language"), t(L, "common.demoOnly")],
    motion: [t(L, "set.reducedMotion"), t(L, "set.saved")],
    help: [t(L, "common.details"), t(L, "login.note")],
  };
  const [title, msg] = map[code] || [t(L, "common.details"), t(L, "common.demoOnly")];
  toast(title, msg, code === "locked" || code === "readonly" ? "warning" : "success");
}

/* ============================== Command palette ============================== */

const PALETTE_ITEMS = [
  ["workbench", "nav.workbench", "#/workbench", "home"],
  ["engineering", "nav.engineering", "#/engineering/activities", "network"],
  ["wbs", "eng.tabWbs", "#/engineering/wbs", "layers"],
  ["gantt", "eng.tabGantt", "#/engineering/gantt", "gantt"],
  ["resources", "eng.tabResources", "#/engineering/resources", "users"],
  ["costs", "eng.tabCosts", "#/engineering/costs", "coins"],
  ["progress", "eng.tabProgress", "#/engineering/progress", "chart"],
  ["baselines", "eng.tabBaselines", "#/engineering/baselines", "flag"],
  ["calendars", "eng.tabCalendars", "#/engineering/calendars", "calendar"],
  ["relationships", "eng.tabRelationships", "#/engineering/relationships", "network"],
  ["reports", "nav.reports", "#/reports", "doc"],
  ["enterprise", "nav.enterprise", "#/enterprise", "building"],
  ["scenario", "nav.scenario", "#/scenario", "branch"],
  ["ai", "nav.ai", "#/assistant", "spark"],
  ["settings", "nav.settings", "#/settings", "gear"],
  ["system", "nav.system", "#/system", "grid"],
];

function openPalette() {
  const L = state.lang;
  const items = PALETTE_ITEMS.map(([, key, href, ic]) => `<button type="button" class="menu__item" data-palette-href="${href}" data-search="${esc(t(L, key).toLowerCase())} ${esc(ic)}">${icon(ic, "icon-sm")}<span>${esc(t(L, key))}</span><span class="menu__shortcut">${esc(href.replace("#/", ""))}</span></button>`).join("");
  const acts = activities.map((a) => `<button type="button" class="menu__item" data-palette-activity="${a.id}" data-search="${esc(`${a.id} ${a.name.en} ${a.name.fa}`.toLowerCase())}">${icon("table", "icon-sm")}<span>${esc(a.id)} — ${esc(a.name[L] || a.name.en)}</span></button>`).join("");
  openDialog({
    title: t(L, "common.searchPlaceholder"),
    body: `<label class="sr-only" for="palette-input">${esc(t(L, "common.search"))}</label>
      <input class="input" id="palette-input" data-role="palette-input" placeholder="${esc(t(L, "common.searchPlaceholder"))}" autocomplete="off" data-autofocus="true" />
      <div style="margin-top:10px;max-height:340px;overflow:auto" id="palette-list">
        <div class="menu__label">${esc(t(L, "wb.envTitle"))}</div>${items}
        <div class="menu__label">${esc(t(L, "eng.tabActivities"))}</div>${acts}
      </div>`,
    confirmLabel: t(L, "common.close"),
    cancelLabel: t(L, "common.cancel"),
    iconName: "search",
    onConfirm: closeDialog,
  });
  setTimeout(() => $("#palette-input")?.focus(), 30);
}

/* ============================== Activity helpers ============================== */

function selectActivity(id, { open = true, tab } = {}) {
  state.eng.selectedId = id;
  if (open) state.eng.detailsOpen = true;
  if (tab) state.eng.detailTab = tab;
  render();
  if (open && state.device === "desktop") setTimeout(() => $('#details-panel [data-action="toggle-details"]')?.focus(), 30);
}

function openActivity(id, tab) {
  overlay.assistant = false;
  state.eng.selectedId = id;
  state.eng.detailsOpen = true;
  if (tab) state.eng.detailTab = tab;
  render();
  setTimeout(() => $('#details-panel [data-action="toggle-details"], .drawer [data-action="toggle-details"]')?.focus(), 30);
}

function closeDetails() {
  state.eng.detailsOpen = false;
  overlay.activity = null;
  render();
}

function closeDrawers() {
  overlay.activity = null;
  overlay.assistant = false;
  render();
}

/* Undo/redo for Engineering state — view keys and the session project data (activities, links,
   per-activity meta). Data edits are session-only: a reload returns the shipped project (D-33). */
let engUndo = [];
let engRedo = [];
const ENG_SNAPSHOT_KEYS = ["collapsed", "groupCollapsed", "groupLevels", "group", "sort", "filter", "status", "criticalOnly", "codeFilter", "barStyle", "detailsOpen", "detailsWidth", "selectedId", "columns", "showLinks", "showLinkLabels", "showNonWork", "showLegend", "toolbars", "edits", "clipMarked"];
function dataSnapshot() {
  return {
    acts: activities.map((a) => ({ ...a, name: { ...a.name } })),
    nodes: wbsNodes.map((n) => ({ ...n, name: { ...n.name } })),
    links: state.eng.links.map((l) => ({ ...l })),
    meta: JSON.parse(JSON.stringify(state.eng.meta || {})),
    cals: calendars.map((c) => ({ ...c, name: { ...c.name }, workweek: [...c.workweek], exceptions: (c.exceptions || []).map((x) => ({ ...x, name: x.name ? { ...x.name } : x.name })) })),
    /* The resource pool and its assignment table are project data too, so Undo has to cover them
       on the same session-only contract as activities, WBS and calendars (D-42/D-43). */
    resPool: resources.map((r) => ({
      ...r, name: { ...r.name }, note: { ...(r.note || {}) }, parent: r.parent || null,
      roles: (r.roles || []).map((x) => ({ ...x })),
      rates: (r.rates || []).map((x) => ({ from: x.from, price: { ...x.price } })),
      limits: (r.limits || []).map((x) => ({ ...x })),
    })),
    resRows: resourceAssignments.map((x) => ({ ...x })),
  };
}
function restoreData(d) {
  activities.length = 0;
  for (const a of d.acts) activities.push(a);
  if (d.nodes) {
    wbsNodes.length = 0;
    for (const n of d.nodes) wbsNodes.push(n);
  }
  if (d.cals) {
    calendars.length = 0;
    for (const c of d.cals) calendars.push(c);
  }
  if (d.resPool) {
    resources.length = 0;
    for (const r of d.resPool) resources.push(r);
  }
  if (d.resRows) {
    resourceAssignments.length = 0;
    for (const x of d.resRows) resourceAssignments.push(x);
  }
  state.eng.links = d.links.map((l) => ({ ...l }));
  state.eng.meta = JSON.parse(JSON.stringify(d.meta));
  rebuildModel();
}
function pushUndo() {
  const snap = {};
  for (const k of ENG_SNAPSHOT_KEYS) snap[k] = JSON.parse(JSON.stringify(state.eng[k] ?? null));
  snap.data = dataSnapshot();
  engUndo.push(snap);
  if (engUndo.length > 40) engUndo.shift();
  engRedo = [];
  return snap;
}
function undoEng() {
  const snap = engUndo.pop();
  if (!snap) { toast(t(state.lang, "eng.undo"), t(state.lang, "eng.undoEmpty"), "info"); return; }
  engRedo.push({ keys: Object.fromEntries(ENG_SNAPSHOT_KEYS.map((k) => [k, JSON.parse(JSON.stringify(state.eng[k] ?? null))])), data: dataSnapshot() });
  for (const [k, v] of Object.entries(snap)) if (k !== "data" && v !== null) state.eng[k] = v;
  if (snap.data) restoreData(snap.data);
  if (snap.rows) restoreRows(snap.rows);
  saveEngView();
  render();
  toast(t(state.lang, "eng.undo"), t(state.lang, "eng.undoDone"), "success");
}
function redoEng() {
  const snap = engRedo.pop();
  if (!snap) { toast(t(state.lang, "eng.redo"), t(state.lang, "eng.redoEmpty"), "info"); return; }
  engUndo.push({ ...snap.keys, data: dataSnapshot() });
  for (const [k, v] of Object.entries(snap.keys)) if (v !== null) state.eng[k] = v;
  restoreData(snap.data);
  saveEngView();
  render();
  toast(t(state.lang, "eng.redo"), t(state.lang, "eng.redoDone"), "success");
}
function selectedEditIds() {
  if (state.eng.checked.length) return [...state.eng.checked];
  return state.eng.selectedId ? [state.eng.selectedId] : [];
}
/* Cell block the clipboard can carry. Durations and dates are produced by the
   product scheduler, so the prototype copies values it can honestly show. */
const CLIP_FIELDS = ["name", "pct", "cost"];
let engClipboard = null;

function actById(id) { return activities.find((x) => x.id === id) || null; }
function clipValue(a, field) { return field === "name" ? { ...a.name } : a[field]; }
function snapshotRows(ids) {
  const map = {};
  for (const id of ids) { const a = actById(id); if (a) map[id] = { name: { ...a.name }, pct: a.pct, cost: a.cost, status: a.status }; }
  return map;
}
function restoreRows(map) {
  for (const [id, vals] of Object.entries(map || {})) {
    const a = actById(id);
    if (a) { a.name = { ...vals.name }; a.pct = vals.pct; a.cost = vals.cost; a.status = vals.status; }
  }
}
function markEdited(id, fields) {
  const cur = state.eng.edits[id] || {};
  for (const f of fields) cur[f] = true;
  state.eng.edits[id] = cur;
}
function editedCellCount() {
  return Object.values(state.eng.edits).reduce((n, row) => n + Object.keys(row).length, 0);
}

function copySelection(mode = "copy", kind = "cells") {
  const L = state.lang;
  const ids = selectedEditIds();
  if (!ids.length) { toast(t(L, "eng.copy"), t(L, "eng.clipboardEmpty"), "warning"); return; }
  const rows = ids.map(actById).filter(Boolean);
  if (!rows.length) { toast(t(L, "eng.copy"), t(L, "eng.clipboardEmpty"), "warning"); return; }
  const lines = rows.map((a) => [a.id, a.name.en, a.pct, a.cost].join("\t")).join("\n");
  if (kind === "rows") {
    /* Whole activities on the clipboard (Help p.208-209): Paste duplicates them, or moves them when the
       clipboard came from Cut. The row payload carries the fields that define an activity, not a cell block. */
    engClipboard = {
      mode, kind: "rows", sourceIds: rows.map((a) => a.id), fields: [], text: lines,
      rows: rows.map((a) => ({ name: { ...a.name }, node: a.node, kind: a.kind, duration: a.duration, start: a.start })),
    };
    copyText(lines, true);
    if (mode === "cut") { pushUndo(); state.eng.clipMarked = rows.map((a) => a.id); render(); }
    toast(t(L, mode === "cut" ? "eng.cut" : "eng.copy"), t(L, mode === "cut" ? "eng.cutActivities" : "eng.copiedActivities", { n: rows.length }), "success");
    return;
  }
  const block = rows.map((a) => CLIP_FIELDS.map((f) => clipValue(a, f)));
  engClipboard = { mode, kind: "cells", sourceIds: rows.map((a) => a.id), block, fields: [...CLIP_FIELDS], text: lines };
  copyText(lines, true);
  if (mode === "cut") { pushUndo(); state.eng.clipMarked = rows.map((a) => a.id); render(); }
  toast(t(L, mode === "cut" ? "eng.cut" : "eng.copy"), t(L, mode === "cut" ? "eng.cutRows" : "eng.copiedRows", { n: rows.length }), "success");
}

function pasteClipboard() {
  const L = state.lang;
  if (!engClipboard) { toast(t(L, "eng.paste"), t(L, "eng.clipboardEmpty"), "warning"); return; }
  const ids = selectedEditIds();
  if (!ids.length) { toast(t(L, "eng.paste"), t(L, "eng.pasteNoTarget"), "warning"); return; }
  const moving = engClipboard.mode === "cut";
  const rowsKind = engClipboard.kind === "rows";
  openDialog({
    title: t(L, "eng.paste"),
    subtitle: t(L, "common.sessionOnly"),
    iconName: "paste",
    body: rowsKind
      ? `<p>${esc(t(L, "eng.pasteRowsBody", { n: engClipboard.rows.length, mode: t(L, moving ? "eng.cut" : "eng.copy") }))}</p>
        ${moving ? `<p class="secondary">${esc(t(L, "eng.pasteRowsMoveNote"))}</p>` : ""}
        <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.pasteSessionNote"))}</span></div>`
      : `<p>${esc(t(L, "eng.pasteSessionBody", { rows: ids.length, cols: engClipboard.fields.length, from: engClipboard.sourceIds.length }))}</p>
        ${moving ? `<p class="secondary">${esc(t(L, "eng.pasteMoves"))}</p>` : ""}
        <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.pasteSessionNote"))}</span></div>`,
    confirmLabel: t(L, "eng.paste"),
    autofocus: "confirm",
    onConfirm: () => { applyPaste(ids); closeDialog(); },
  });
}

/* Paste of whole activities (Help p.208-209). Copy then Paste adds a duplicate of every copied activity
   under the target's WBS element with a fresh ID; Cut then Paste moves the activities to that element
   instead. Nothing is written outside the session and both paths are undoable. */
function pasteActivityRows(targetIds) {
  const L = state.lang;
  const moving = engClipboard.mode === "cut";
  const target = actById(targetIds[targetIds.length - 1]);
  const node = target ? target.node : null;
  const code = target && nodesById.get(node) ? nodesById.get(node).code : "";
  let created = 0, moved = 0;
  pushUndo();
  engClipboard.rows.forEach((src, i) => {
    if (moving) {
      const a = actById(engClipboard.sourceIds[i]);
      if (!a) return;
      const to = node || a.node;
      if (a.node !== to) { a.node = to; a.wbs = to; }
      moved += 1;
      return;
    }
    const model = actById(engClipboard.sourceIds[i]);
    if (!model) return;
    const copy = {
      ...model, id: nextActivityId(), name: { ...src.name }, pct: 0, status: "planned",
      critical: false, float: 0, node: node || src.node, kind: src.kind, duration: src.duration, start: src.start,
    };
    copy.wbs = copy.node;
    copy.finish = finishOf(copy);
    copy.baselineFinish = copy.finish;
    activities.push(copy);
    created += 1;
  });
  if (moving) {
    state.eng.clipMarked = [];
    engClipboard = { ...engClipboard, mode: "copy" };
  }
  rebuildModel();
  render();
  if (created) toast(t(L, "eng.paste"), t(L, "eng.pasteRowsDone", { n: created }), "success");
  else if (moved) toast(t(L, "eng.paste"), t(L, "eng.pasteRowsMoved", { n: moved, code }), "success");
  else toast(t(L, "eng.paste"), t(L, "eng.pasteRowsNoMove"), "warning");
}

function applyPaste(targetIds) {
  if (!engClipboard) return;
  if (engClipboard.kind === "rows") return pasteActivityRows(targetIds);
  const before = snapshotRows([...targetIds, ...(engClipboard.mode === "cut" ? engClipboard.sourceIds : [])]);
  const snap = pushUndo();
  snap.rows = before;
  targetIds.forEach((id, i) => {
    const a = actById(id);
    const row = engClipboard.block[i % engClipboard.block.length];
    if (!a || !row) return;
    engClipboard.fields.forEach((f, j) => {
      if (f === "name") a.name = { ...row[j] };
      else a[f] = row[j];
      markEdited(id, [f]);
    });
    a.status = statusFromPct(a);
  });
  if (engClipboard.mode === "cut") {
    for (const id of engClipboard.sourceIds) {
      /* Cut then Paste is a move: every source row keeps nothing behind except on the rows that
         are also the targets (that case is already covered by targetIds.includes(id)). */
      const a = actById(id);
      if (!a || targetIds.includes(id)) continue;
      a.pct = 0; a.cost = 0; a.status = statusFromPct(a);
      markEdited(id, ["pct", "cost"]);
    }
    state.eng.clipMarked = [];
    engClipboard = { ...engClipboard, mode: "copy" };
  }
  render();
  const n = targetIds.length * engClipboard.fields.length;
  toast(t(state.lang, "eng.paste"), t(state.lang, "eng.pasteDone", { n }), "success");
}

function statusFromPct(a) {
  if (a.pct >= 100) return "complete";
  if (!a.pct) return a.status === "watch" ? "watch" : "planned";
  return "active";
}

function deleteSelection() {
  const L = state.lang;
  const ids = selectedEditIds();
  if (!ids.length) { toast(t(L, "eng.delete"), t(L, "eng.clipboardEmpty"), "warning"); return; }
  openDialog({
    title: t(L, "eng.delete"),
    subtitle: t(L, "common.sessionOnly"),
    iconName: "trash",
    tone: "dialog__icon--warning",
    body: `<p>${esc(t(L, "eng.deleteSessionBody", { n: ids.length }))}</p>
      <div class="context-note" style="margin-top:10px">${icon("lock", "icon-sm")}<span>${esc(t(L, "eng.deleteSessionNote"))}</span></div>`,
    confirmLabel: t(L, "eng.delete"),
    autofocus: "confirm",
    onConfirm: () => {
      const before = snapshotRows(ids);
      const snap = pushUndo();
      snap.rows = before;
      for (const id of ids) {
        const a = actById(id);
        if (!a) continue;
        a.pct = 0; a.cost = 0; a.status = statusFromPct(a);
        markEdited(id, ["pct", "cost"]);
      }
      closeDialog();
      render();
      toast(t(L, "eng.delete"), t(L, "eng.deleteDone", { n: ids.length }), "info");
    },
  });
}

function toolbarsDialog() {
  const L = state.lang;
  const s = state.eng.toolbars;
  openDialog({
    title: t(L, "eng.toolbars"),
    subtitle: t(L, "eng.toolbarsNote"),
    iconName: "layers",
    body: `<div class="stack">
      <label class="check"><input type="checkbox" data-field="tbCommand" ${s.command ? "checked" : ""} />${esc(t(L, "eng.toolbarCommand"))}</label>
      <label class="check"><input type="checkbox" data-field="tbFilter" ${s.filter ? "checked" : ""} />${esc(t(L, "eng.toolbarFilter"))}</label>
      <label class="check"><input type="checkbox" data-field="tbView" ${s.view ? "checked" : ""} />${esc(t(L, "eng.toolbarView"))}</label>
    </div>
    <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.toolbarsSessionNote"))}</span></div>`,
    confirmLabel: t(L, "common.apply"),
    autofocus: "confirm",
    onConfirm: (data) => {
      pushUndo();
      state.eng.toolbars = { command: Boolean(data.tbCommand), filter: Boolean(data.tbFilter), view: Boolean(data.tbView) };
      saveEngView();
      render();
    },
  });
}

function toggleToolbar(which) {
  pushUndo();
  state.eng.toolbars[which] = !state.eng.toolbars[which];
  saveEngView();
  render();
}

/* Tools ▸ Customize ▸ Toolbars, for the Engineering Command Bar (Help p.47–51): add a command to the
   bar, take one off, move it inside its group, lock the positions, or return to the shipped bar.
   The registry in screens-eng.js is the only source, so the dialog can never list a command the bar
   does not draw. Choices are preferences — the product keeps them in the user's preference file — so
   they survive a reload and are not part of the view Undo stack. */
let barSel = null;

const barSeqAll = () => {
  const sub = state.route.sub || "activities";
  const view = sub === "gantt" ? "gantt" : sub === "wbs" ? "wbs" : state.eng.view;
  return cmdbarRegistry(state, sub, view);
};
function barSeq() {
  const saved = Array.isArray(state.cmdBar.order) ? state.cmdBar.order : [];
  const idx = (id) => { const i = saved.indexOf(id); return i < 0 ? 1e3 : i; };
  return barSeqAll().slice().sort((a, b) => idx(a.id) - idx(b.id));
}
function barWrite() { writePrefs(); render(); }
function barMaterialize() {
  const saved = Array.isArray(state.cmdBar.order) ? state.cmdBar.order : [];
  const seq = barSeq().map((c) => c.id);
  state.cmdBar.order = [...seq, ...saved.filter((id) => !seq.includes(id))];
}
function barShow(id, show) {
  if (!id) return toast(t(state.lang, "eng.customizeBar"), t(state.lang, "eng.barPickFirst"), "warning");
  const hidden = new Set(state.cmdBar.hidden);
  if (show) hidden.delete(id); else hidden.add(id);
  /* One Engineering-wide preference, not one per sub-page: a command taken off the bar stays off
     when the user walks to Baselines and back, so the list is kept as a set rather than trimmed to
     the commands the current page happens to draw. */
  state.cmdBar.hidden = Array.from(hidden);
  barSel = { id, where: show ? "on" : "off" };
  barWrite();
  customizeBarDialog(`[data-action="bar-${show ? "add" : "remove"}"]`);
}
function barMove(id, dir) {
  if (!id) return toast(t(state.lang, "eng.customizeBar"), t(state.lang, "eng.barPickFirst"), "warning");
  if (state.cmdBar.locked) return toast(t(state.lang, "eng.customizeBar"), t(state.lang, "eng.barLocked"), "warning");
  const seq = barSeq().filter((c) => !state.cmdBar.hidden.includes(c.id));
  const i = seq.findIndex((c) => c.id === id);
  if (i < 0) return;
  let j = i + dir;
  while (j >= 0 && j < seq.length && seq[j].group !== seq[i].group) j += dir;
  if (j < 0 || j >= seq.length) return toast(t(state.lang, "eng.customizeBar"), t(state.lang, "eng.barEdge", { group: t(state.lang, seq[i].group) }), "info");
  barMaterialize();
  const a = state.cmdBar.order.indexOf(seq[i].id), b = state.cmdBar.order.indexOf(seq[j].id);
  [state.cmdBar.order[a], state.cmdBar.order[b]] = [state.cmdBar.order[b], state.cmdBar.order[a]];
  barWrite();
  customizeBarDialog(`[data-action="bar-move"][data-dir="${dir}"]`);
}
function barReset() {
  state.cmdBar = { text: true, hidden: [], order: [], locked: false };
  barSel = null;
  writePrefs();
  render();
  customizeBarDialog("[data-action=\"bar-reset\"]");
  toast(t(state.lang, "eng.barReset"), t(state.lang, "eng.barResetDone"), "info");
}

function customizeBarDialog(focus = null) {
  const L = state.lang;
  const seq = barSeq();
  const onBar = seq.filter((c) => !state.cmdBar.hidden.includes(c.id));
  const offBar = seq.filter((c) => state.cmdBar.hidden.includes(c.id));
  const picked = (c, where) => Boolean(barSel && barSel.id === c.id && barSel.where === where);
  const item = (c, where) => `<button type="button" class="bar-item${picked(c, where) ? " is-sel" : ""}" data-action="bar-pick" data-cmd="${c.id}" data-where="${where}" aria-pressed="${picked(c, where)}">${icon(c.ic || "tool", "icon-xs")}<span>${esc(cmdbarLabel(state, c))}</span></button>`;
  const list = (items, where) => `<div class="bar-list" data-bar-list="${where}" role="group" aria-label="${esc(t(L, where === "on" ? "eng.barOnBar" : "eng.barCommands"))}">${items.length ? items.map((c) => item(c, where)).join("") : `<span class="bar-empty">${esc(t(L, "eng.barEmpty"))}</span>`}</div>`;
  const selOn = barSel && barSel.where === "on" ? barSel.id : null;
  const selOff = barSel && barSel.where === "off" ? barSel.id : null;
  const why = state.cmdBar.locked ? t(L, "eng.barLocked") : "";
  /* Only a disabled button carries a reason; an enabled one must not ship an empty title attribute. */
  const ttl = (v) => (v ? ` title="${esc(v)}"` : "");
  openDialog({
    title: t(L, "eng.customizeBar"),
    subtitle: t(L, "eng.customizeBarNote"),
    iconName: "gear",
    wide: true,
    focus,
    body: `<div class="bar-cols">
      <div class="bar-col"><span class="caps-label">${esc(t(L, "eng.barCommands"))}</span>${list(offBar, "off")}</div>
      <div class="bar-col"><span class="caps-label">${esc(t(L, "eng.barOnBar"))} · ${onBar.length}</span>${list(onBar, "on")}</div>
      <div class="bar-actions stack">
        <button class="btn btn--sm" type="button" data-action="bar-add" ${selOff ? "" : "disabled"}${ttl(selOff ? "" : t(L, "eng.barPickFirst"))}>${esc(t(L, "eng.barAdd"))}</button>
        <button class="btn btn--sm" type="button" data-action="bar-remove" ${selOn ? "" : "disabled"}${ttl(selOn ? "" : t(L, "eng.barPickFirst"))}>${esc(t(L, "eng.barRemove"))}</button>
        <button class="btn btn--sm" type="button" data-action="bar-move" data-dir="-1" ${selOn && !state.cmdBar.locked ? "" : "disabled"}${ttl(state.cmdBar.locked ? why : selOn ? "" : t(L, "eng.barPickFirst"))}>${esc(t(L, "eng.barMoveUp"))}</button>
        <button class="btn btn--sm" type="button" data-action="bar-move" data-dir="1" ${selOn && !state.cmdBar.locked ? "" : "disabled"}${ttl(state.cmdBar.locked ? why : selOn ? "" : t(L, "eng.barPickFirst"))}>${esc(t(L, "eng.barMoveDown"))}</button>
        <button class="btn btn--sm" type="button" data-action="bar-reset">${esc(t(L, "eng.barReset"))}</button>
      </div>
    </div>
    <div class="stack" style="margin-top:12px">
      <label class="check"><input type="checkbox" data-action="bar-text" data-field="barText" ${state.cmdBar.text ? "checked" : ""} />${esc(t(L, "eng.barTextLabels"))}</label>
      <label class="check"><input type="checkbox" data-action="bar-lock" data-field="barLock" ${state.cmdBar.locked ? "checked" : ""} />${esc(t(L, "eng.barLock"))}</label>
    </div>
    <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.barPrefNote"))}</span></div>`,
    confirmLabel: t(L, "common.apply"),
    onConfirm: (data) => {
      state.cmdBar.text = Boolean(data.barText);
      state.cmdBar.locked = Boolean(data.barLock);
      barWrite();
    },
  });
}

function shownActivities() {
  return rowsToActivities(buildRows(state).rows);
}

function focusDetailsToggle() {
  if (state.device !== "desktop") return;
  setTimeout(() => $('#details-panel [data-action="toggle-details"]')?.focus(), 30);
}

function toggleWbsBranch(id, force) {
  pushUndo();
  const next = typeof force === "boolean" ? force : !state.eng.collapsed[id];
  if (next) state.eng.collapsed[id] = true;
  else delete state.eng.collapsed[id];
  render();
}

function setAllBranches(collapsedAll) {
  pushUndo();
  if (collapsedAll) {
    const map = {};
    for (const n of wbsNodes) if ((nodeChildren.get(n.id) || []).length) map[n.id] = true;
    state.eng.collapsed = map;
  } else {
    state.eng.collapsed = {};
  }
  state.eng.groupCollapsed = {};
  render();
}

function ensureDetailsSelection() {
  const list = shownActivities();
  if (!list.some((a) => a.id === state.eng.selectedId)) {
    state.eng.selectedId = list[0]?.id || activities[0]?.id || null;
  }
}

function blockedWrite(titleKey = "common.readOnly") {
  const L = state.lang;
  openDialog({
    title: t(L, titleKey),
    iconName: "lock",
    tone: "dialog__icon--warning",
    hideCancel: true,
    body: `<p>${esc(t(L, "eng.editDisabled"))}</p>
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.pasteBlocked"))}</span></div>`,
    confirmLabel: t(L, "common.close"),
    onConfirm: closeDialog,
  });
}

function demoFeature(featureKey) {
  const L = state.lang;
  openDialog({
    title: t(L, featureKey),
    subtitle: t(L, "common.demoOnly"),
    iconName: "info",
    body: `<p>${esc(t(L, "eng.editDisabled"))}</p>
      <div class="permission-line" style="margin-top:10px">${icon("lock", "icon-xs")}${esc(t(L, "eng.calendarNote"))}</div>`,
    confirmLabel: t(L, "common.close"),
    onConfirm: closeDialog,
  });
}

/* ---------------- Relationship editing ---------------- */

function addRelationship(from, to, type, lag, cal = "project") {
  const L = state.lang;
  const check = validateLink(state.eng.links, { from, to, type, lag, cal });
  if (!check.ok) {
    const key = { self: "eng.relSelf", duplicate: "eng.relDuplicate", cycle: "eng.relCycle", lag: "eng.lagInvalid", type: "eng.relTypeInvalid", calendar: "eng.calInvalid", invalid: "eng.relInvalid" }[check.error] || "eng.relInvalid";
    return t(L, key);
  }
  pushUndo();
  state.eng.links.push({ from, to, type, lag: Number(lag), cal: cal === "24h" ? "24h" : "project", critical: false });
  render();
  toast(t(L, "eng.addRelationship"), t(L, "eng.relAdded"));
  return null;
}

function lagValue(raw) {
  const text = String(raw ?? "").trim();
  if (!/^-?\d{1,3}$/.test(text)) return null;
  const n = Number.parseInt(text, 10);
  return Math.abs(n) <= LAG_LIMIT ? n : null;
}

function addRelationshipDialog(dir = null, id = null) {
  const L = state.lang;
  const fixedFrom = dir === "succ" ? id : null;
  const fixedTo = dir === "pred" ? id : null;
  const picks = activities.filter((a) => a.id !== id);
  const options = picks.map((a) => `<option value="${a.id}">${a.id} — ${esc(tr(L, a.name))}</option>`).join("");
  const picker = (field, label, fixed) => (fixed
    ? `<label class="field"><span class="field-label">${esc(label)}</span><input class="input" value="${esc(fixed)}" readonly /></label>`
    : `<label class="field"><span class="field-label">${esc(label)}</span><select class="select" data-field="${field}">${options}</select></label>`);
  openDialog({
    title: t(L, "eng.addRelationship"),
    subtitle: dir === "pred" ? t(L, "eng.addPredHint") : dir === "succ" ? t(L, "eng.addSuccHint") : t(L, "eng.relEditNote"),
    iconName: "network",
    body: `<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
      ${picker("from", t(L, "common.predecessor"), fixedFrom)}
      ${picker("to", t(L, "common.successor"), fixedTo)}
      <label class="field"><span class="field-label">${esc(t(L, "eng.type"))}</span>
        <select class="select" data-field="type"><option>FS</option><option>SS</option><option>FF</option><option>SF</option></select></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.lag"))}</span>
        <input class="input" type="text" inputmode="numeric" value="0" data-field="lag" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.lagCalendar"))}</span>
        <select class="select" data-field="cal"><option value="project">${esc(t(L, "eng.calProject"))}</option><option value="24h">${esc(t(L, "eng.cal24"))}</option></select></label>
    </div>
    <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.lagHint"))} ${esc(t(L, "eng.relEditNote"))}</span></div>`,
    confirmLabel: t(L, "common.confirm"),
    autofocus: "confirm",
    onConfirm: (data) => {
      const lag = lagValue(data.lag);
      if (lag === null) {
        toast(t(L, "eng.addRelationship"), t(L, "eng.lagInvalid"), "warning");
        return;
      }
      const from = fixedFrom || data.from;
      const to = fixedTo || data.to;
      const error = addRelationship(from, to, data.type || "FS", lag, data.cal);
      if (error) toast(t(L, "eng.addRelationship"), error, "warning");
    },
  });
}

function removeRelationship(from, to) {
  pushUndo();
  state.eng.links = state.eng.links.filter((l) => !(l.from === from && l.to === to));
  render();
  toast(t(state.lang, "eng.remove"), t(state.lang, "eng.relRemoved"), "info");
}

function updateRelationship(from, to, patch) {
  const l = state.eng.links.find((x) => x.from === from && x.to === to);
  if (!l) return;
  pushUndo();
  Object.assign(l, patch);
  render();
}

/* ---------------- Dialogs: filters, grouping, bars, codes, UDF ---------------- */

function filtersDialog() {
  const L = state.lang;
  const disciplines = activityCodeSets.find((s) => s.id === "discipline")?.values || [];
  openDialog({
    title: t(L, "eng.filtersTitle"),
    subtitle: t(L, "eng.filtersDesc"),
    iconName: "filter",
    body: `<div class="stack">
      <label class="field"><span class="field-label">${esc(t(L, "common.status"))}</span>
        <select class="select" data-field="status">
          ${["all", "planned", "active", "complete", "critical"].map((s) => `<option value="${s}" ${state.eng.status === s ? "selected" : ""}>${esc(s === "all" ? t(L, "eng.filterAll") : t(L, `common.${s}`) || s)}</option>`).join("")}
        </select></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.codeFilter"))}</span>
        <select class="select" data-field="codeFilter">
          <option value="all" ${state.eng.codeFilter === "all" ? "selected" : ""}>${esc(t(L, "eng.allCodes"))}</option>
          ${disciplines.map((v) => `<option value="${esc(v.code)}" ${state.eng.codeFilter === v.code ? "selected" : ""}>${esc(v.code)} — ${esc(tr(L, v.name))}</option>`).join("")}
        </select></label>
      <label class="check"><input type="checkbox" data-field="criticalOnly" ${state.eng.criticalOnly ? "checked" : ""} />${esc(t(L, "eng.filterCritical"))}</label>
    </div>`,
    confirmLabel: t(L, "eng.applyFilters"),
    autofocus: "confirm",
    onConfirm: (data) => {
      pushUndo();
      state.eng.status = data.status || "all";
      state.eng.codeFilter = data.codeFilter || "all";
      state.eng.criticalOnly = Boolean(data.criticalOnly);
      render();
    },
  });
}

function groupSortDialog() {
  const L = state.lang;
  const fields = [
    ["wbs", "eng.groupByWbs"],
    ["status", "common.status"],
    ["discipline", "eng.barStyleCode"],
    ["phase", "eng.groupPhase"],
    ["critical", "eng.filterCritical"],
    ["none", "eng.noGrouping"],
  ];
  const current = [...state.eng.groupLevels];
  const level = (i) => `<label class="field"><span class="field-label">${esc(t(L, "eng.level", { n: i + 1 }))}</span>
    <select class="select" data-field="level${i}">
      ${fields.map(([k, key]) => `<option value="${k}" ${(current[i] || "none") === k ? "selected" : ""}>${esc(t(L, key))}</option>`).join("")}
    </select></label>`;
  const sortKeys = ["id", "name", "duration", "start", "finish", "pct", "float", "cost", "code"];
  openDialog({
    title: t(L, "eng.groupAndSort"),
    subtitle: t(L, "eng.filtersDesc"),
    iconName: "filter",
    wide: true,
    body: `<div class="detail-grid">
      ${level(0)}${level(1)}${level(2)}
      <label class="field"><span class="field-label">${esc(t(L, "eng.sortBy"))}</span>
        <select class="select" data-field="sortKey">
          ${sortKeys.map((k) => `<option value="${k}" ${state.eng.sort.key === k ? "selected" : ""}>${esc(k === "id" ? t(L, "common.activityId") : k === "name" ? t(L, "common.activityName") : t(L, `common.${k}`) || k)}</option>`).join("")}
        </select></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.sortDirection"))}</span>
        <select class="select" data-field="sortDir">
          <option value="1" ${state.eng.sort.dir === 1 ? "selected" : ""}>${esc(t(L, "eng.ascending"))}</option>
          <option value="-1" ${state.eng.sort.dir === -1 ? "selected" : ""}>${esc(t(L, "eng.descending"))}</option>
        </select></label>
    </div>
    <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.groupLevels"))}: ${esc(t(L, "eng.returnWbs"))}</span></div>`,
    confirmLabel: t(L, "eng.applyFilters"),
    autofocus: "confirm",
    onConfirm: (data) => {
      pushUndo();
      const levels = [data.level0, data.level1, data.level2].filter((x, i) => x && x !== "none" && [data.level0, data.level1, data.level2].indexOf(x) === i);
      state.eng.groupLevels = levels.length ? levels : ["wbs"];
      state.eng.sort = { key: data.sortKey || "id", dir: data.sortDir === "-1" ? -1 : 1 };
      state.eng.groupCollapsed = {};
      render();
    },
  });
}

function barStylesDialog() {
  const L = state.lang;
  const radios = [["status", "eng.barStyleStatus"], ["critical", "eng.barStyleCritical"], ["code", "eng.barStyleCode"]];
  openDialog({
    title: t(L, "eng.barStyles"),
    subtitle: t(L, "eng.barStyleNote"),
    iconName: "palette",
    body: `<div class="stack">
      ${radios.map(([v, key]) => `<label class="check"><input type="radio" name="barstyle" value="${v}" data-field="barStyle" ${state.eng.barStyle === v ? "checked" : ""} />${esc(t(L, key))}</label>`).join("")}
      <hr class="divider" />
      <label class="check"><input type="checkbox" data-field="showLinks" ${state.eng.showLinks ? "checked" : ""} />${esc(t(L, "eng.showLinks"))}</label>
      <label class="check"><input type="checkbox" data-field="showLinkLabels" ${state.eng.showLinkLabels ? "checked" : ""} />${esc(t(L, "eng.showLinkLabels"))}</label>
      <label class="check"><input type="checkbox" data-field="showNonWork" ${state.eng.showNonWork ? "checked" : ""} />${esc(t(L, "eng.nonWork"))}</label>
      <label class="check"><input type="checkbox" data-field="showLegend" ${state.eng.showLegend !== false ? "checked" : ""} />${esc(t(L, "eng.showLegend"))}</label>
    </div>`,
    confirmLabel: t(L, "eng.applyFilters"),
    autofocus: "confirm",
    onConfirm: (data) => {
      pushUndo();
      state.eng.barStyle = data.barStyle || "status";
      state.eng.showLinks = Boolean(data.showLinks);
      state.eng.showLinkLabels = Boolean(data.showLinkLabels);
      state.eng.showNonWork = Boolean(data.showNonWork);
      state.eng.showLegend = Boolean(data.showLegend);
      render();
    },
  });
}

function activityCodesDialog() {
  const L = state.lang;
  const sets = activityCodeSets.map((s) => `<div class="detail-section">
    <div class="caps-label" style="margin-bottom:6px">${esc(tr(L, s.name))}</div>
    <div class="row row--wrap">${s.values.concat(state.eng.customCodes[s.id] || []).map((v) => `<span class="code-chip" title="${esc(tr(L, v.name))}">${esc(v.code)} · ${esc(tr(L, v.name))}</span>`).join("")}</div>
  </div>`).join("");
  openDialog({
    title: t(L, "eng.codesTitle"),
    subtitle: t(L, "eng.codesDesc"),
    iconName: "tag",
    wide: true,
    body: `${sets}
      <div class="detail-section">
        <div class="caps-label" style="margin-bottom:6px">${esc(L === "fa" ? "افزودن مقدار (نشستی)" : "Add a value (session only)")}</div>
        <div style="display:grid;grid-template-columns:1fr 1fr 1.4fr;gap:8px">
          <select class="select" data-field="codeSet" aria-label="${esc(t(L, "eng.codeSet"))}">
            ${activityCodeSets.map((s) => `<option value="${s.id}">${esc(tr(L, s.name))}</option>`).join("")}
          </select>
          <input class="input" data-field="codeValue" placeholder="CODE" aria-label="${esc(t(L, "eng.codeValues"))}" />
          <input class="input" data-field="codeName" placeholder="${esc(t(L, "common.name"))}" aria-label="${esc(t(L, "common.name"))}" />
        </div>
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.codesDesc"))}</span></div>
      </div>`,
    confirmLabel: t(L, "common.add"),
    autofocus: "confirm",
    onConfirm: (data) => {
      const code = (data.codeValue || "").trim();
      if (!code) { toast(t(L, "eng.activityCodes"), t(L, "common.demoOnly"), "info"); return; }
      state.eng.customCodes[data.codeSet] = [...(state.eng.customCodes[data.codeSet] || []), { code, name: { en: data.codeName || code, fa: data.codeName || code } }];
      render();
      toast(t(L, "eng.activityCodes"), `${code} · ${t(L, "common.demoOnly")}`);
    },
  });
}

function udfDialog() {
  const L = state.lang;
  openDialog({
    title: t(L, "eng.udfTitle"),
    subtitle: t(L, "eng.udfDesc"),
    iconName: "grid",
    body: `<div class="dt-wrap" style="max-height:220px"><table class="dt" style="min-width:0"><thead><tr><th>${esc(t(L, "common.name"))}</th><th>${esc(t(L, "eng.udfType"))}</th></tr></thead>
      <tbody>${udfDefs.map((u) => `<tr><td>${esc(tr(L, u.name))}<div class="tertiary mono" style="font-size:10px">${esc(u.id)}</div></td><td>${esc(u.type)}</td></tr>`).join("")}</tbody></table></div>
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.codesDesc"))}</span></div>`,
    confirmLabel: t(L, "common.close"),
    onConfirm: closeDialog,
  });
}

function readDialogFields() {
  const root = $("#dialog-root");
  const out = {};
  $$("[data-field]", root).forEach((el) => {
    if (el.type === "radio" && !el.checked) return;
    out[el.dataset.field] = el.type === "checkbox" ? el.checked : el.value;
  });
  return out;
}

function openAssistant() {
  overlay.assistant = true;
  overlay.activity = null;
  state.assistant.compact = state.settings.compactDefault;
  /* The drawer is the same bound environment as the page, so opening it reads the workbench context
     once; a sentence is what asks anything else. */
  if (assistantState().status === "idle") loadAssistant();
  render();
  setTimeout(() => $('[data-action="close-assistant"]')?.focus(), 30);
}

function columnDialog() {
  const L = state.lang;
  const cols = [
    ["wbs", "common.wbs"],
    ["pct", "common.pctComplete"],
    ["baseline", "common.baseline"],
    ["cost", "common.cost"],
    ["status", "common.status"],
  ];
  openDialog({
    title: t(L, "eng.columnsTitle"),
    subtitle: t(L, "eng.columnsDesc"),
    iconName: "columns",
    body: `<div class="stack">${cols.map(([key, label]) => `<label class="check"><input type="checkbox" data-action="toggle-column" data-col="${key}" ${state.eng.columns[key] ? "checked" : ""} />${esc(t(L, label))}</label>`).join("")}</div>`,
    confirmLabel: t(L, "common.close"),
    onConfirm: closeDialog,
  });
}

/* ---------------- Activity authoring (session-only CRUD) ---------------- */

function nextActivityId() {
  const nums = activities.map((a) => Number((a.id.match(/^A(\d+)$/) || [])[1])).filter(Number.isFinite);
  return "A" + String(Math.max(0, ...nums, 600) + 10).padStart(3, "0");
}

/** Validate one or more edited fields; returns { error } or { patch, finishFrom } . */
function activityPatch(fields, editingId) {
  const L = state.lang;
  const patch = {};
  if ("id" in fields) {
    const id = String(fields.id || "").trim().toUpperCase();
    if (!/^[A-Z]\d{2,3}$/.test(id)) return { error: t(L, "eng.badActivityId") };
    if (activities.some((a) => a.id === id && a.id !== editingId)) return { error: t(L, "eng.duplicateActivityId") };
    patch.id = id;
  }
  if ("name" in fields) {
    const name = String(fields.name || "").trim();
    if (!name) return { error: t(L, "eng.badActivityName") };
    patch.name = { en: name, fa: name };
  }
  if ("duration" in fields) {
    const n = Number(fields.duration);
    if (!Number.isInteger(n) || n < 0 || n > 999) return { error: t(L, "eng.badDuration") };
    patch.duration = n;
  }
  if ("pct" in fields) {
    const n = Number(fields.pct);
    if (!Number.isInteger(n) || n < 0 || n > 100) return { error: t(L, "eng.badPct") };
    patch.pct = n;
  }
  if ("start" in fields) {
    const s = String(fields.start || "").trim();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(s) || Number.isNaN(Date.parse(`${s}T00:00:00Z`))) return { error: t(L, "eng.badDate") };
    patch.start = s;
  }
  if ("finish" in fields) {
    const f = String(fields.finish || "").trim();
    if (!/^\d{4}-\d{2}-\d{2}$/.test(f) || Number.isNaN(Date.parse(f + "T00:00:00Z"))) return { error: t(L, "eng.badDate") };
    const startIso = patch.start || (editingId ? activities.find((x) => x.id === editingId)?.start : null);
    if (startIso && f < startIso) return { error: t(L, "eng.finishBeforeStart") };
    patch.finish = f;
  }
  if ("node" in fields) {
    if (!nodesById.has(fields.node)) return { error: t(L, "eng.badNode") };
    patch.node = fields.node;
    patch.wbs = fields.node;
  }
  if ("kind" in fields) {
    if (!["task", "milestone"].includes(fields.kind)) return { error: t(L, "eng.badKind") };
    patch.kind = fields.kind;
    if (fields.kind === "milestone") patch.duration = 0;
  }
  return { patch };
}

function finishOf(a) {
  return a.duration ? addWorkingDays(a.start, a.duration - 1) : a.start;
}

function addActivity(fields) {
  const L = state.lang;
  const check = activityPatch({ ...fields, id: fields.id || nextActivityId() }, null);
  if (check.error) return check.error;
  const p = check.patch;
  pushUndo();
  const a = {
    id: p.id, wbs: p.node || "W6", name: p.name, duration: p.duration ?? 0, pct: p.pct ?? 0,
    start: p.start, finish: "2026-09-21", baselineFinish: "2026-09-21", float: 0, cost: 0,
    status: (p.pct || 0) >= 100 ? "complete" : (p.pct || 0) > 0 ? "active" : "planned",
    critical: false, kind: p.kind || "task",
  };
  a.node = p.node || "W6";
  a.finish = finishOf(a);
  a.baselineFinish = a.finish;
  activities.push(a);
  rebuildModel();
  render();
  toast(t(L, "eng.activityEditor"), t(L, "eng.activityAdded", { id: a.id }));
  return null;
}

function editActivity(id, fields) {
  const L = state.lang;
  const a = activities.find((x) => x.id === id);
  if (!a) return t(L, "eng.activityMissing");
  const check = activityPatch(fields, id);
  if (check.error) return check.error;
  pushUndo();
  Object.assign(a, check.patch);
  if (check.patch.finish) {
    if (a.start > check.patch.finish) { a.start = check.patch.finish; }
    a.finish = check.patch.finish;
    a.duration = Math.max(1, workingDaysBetween(a.start, a.finish) + 1);
    a.baselineFinish = a.finish;
  } else if ("duration" in check.patch || "start" in check.patch || "kind" in check.patch) {
    a.finish = finishOf(a);
    a.baselineFinish = a.finish;
  }
  if (check.patch.pct !== undefined) {
    a.status = a.pct >= 100 ? "complete" : a.pct > 0 ? "active" : "planned";
  }
  if (check.patch.id && state.eng.selectedId === id) state.eng.selectedId = check.patch.id;
  rebuildModel();
  render();
  toast(t(L, "eng.activityEditor"), t(L, "eng.activitySaved"));
  return null;
}

function deleteActivity(id) {
  const L = state.lang;
  const a = activities.find((x) => x.id === id);
  if (!a) return;
  const n = state.eng.links.filter((l) => l.from === id || l.to === id).length;
  openDialog({
    title: t(L, "eng.deleteActivity"),
    subtitle: `${a.id} — ${tr(L, a.name)}`,
    tone: "danger",
    iconName: "trash",
    body: `<p>${esc(t(L, "eng.deleteActivityNote", { n }))}</p>
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.sessionOnly"))}</span></div>`,
    confirmLabel: t(L, "common.delete"),
    autofocus: "cancel",
    onConfirm: () => {
      pushUndo();
      const at = activities.findIndex((x) => x.id === id);
      activities.splice(at, 1);
      state.eng.links = state.eng.links.filter((l) => l.from !== id && l.to !== id);
      if (state.eng.selectedId === id) state.eng.selectedId = activities[Math.min(at, activities.length - 1)]?.id || null;
      rebuildModel();
      render();
      toast(t(L, "eng.deleteActivity"), t(L, "eng.activityDeleted", { id }));
    },
  });
}

function duplicateActivity(id) {
  const L = state.lang;
  const src = activities.find((x) => x.id === id);
  if (!src) return;
  pushUndo();
  const copy = {
    ...src, id: nextActivityId(),
    name: { en: `${src.name.en} (copy)`, fa: `${src.name.fa} (کپی)` },
    pct: 0, status: "planned", critical: false, float: 0,
    start: src.start, finish: src.finish, baselineFinish: src.baselineFinish,
  };
  activities.push(copy);
  state.eng.selectedId = copy.id;
  rebuildModel();
  render();
  toast(t(L, "eng.duplicateActivity"), t(L, "eng.activityAdded", { id: copy.id }));
}

/* ---- WBS element authoring (Help p.190-194: add, edit and delete a WBS element) ----
   The hierarchy is project data, so element edits follow the same session-only contract as
   activity edits: they rebuild the indexes that the grid, the Gantt and the roll-ups read, they
   are undoable, and a reload returns the shipped WBS. Deletion follows the reference product and
   refuses an element that still has subordinate elements or assigned activities. */
function nextWbsId() {
  let max = 0;
  for (const n of wbsNodes) { const m = /^W(\d+)/.exec(n.id); if (m) max = Math.max(max, Number(m[1])); }
  return `W${max + 1}`;
}

function nextWbsCode(parentId) {
  const parent = nodesById.get(parentId);
  const prefix = parent ? String(parent.code).replace(/-?\d+\s*$/, "") : "";
  const nums = wbsNodes
    .filter((n) => prefix && n.code.startsWith(prefix))
    .map((n) => Number(String(n.code).match(/(\d+)\s*$/)?.[1] || 0));
  const value = (nums.length ? Math.max(...nums) : 0) + 10;
  return `${prefix || "WBS"}-${value}`;
}

function isUnderNode(id, ancestorId) {
  let cur = nodesById.get(id);
  while (cur) { if (cur.id === ancestorId) return true; cur = cur.parent ? nodesById.get(cur.parent) : null; }
  return false;
}

function wbsPatch(fields, editingId) {
  const L = state.lang;
  const patch = {};
  const code = String(fields.code || "").trim();
  if (!code || code.length > 40) return { error: t(L, "eng.badWbsCode") };
  if (wbsNodes.some((n) => n.code === code && n.id !== editingId)) return { error: t(L, "eng.duplicateWbsCode") };
  patch.code = code;
  const name = String(fields.name || "").trim();
  if (!name) return { error: t(L, "eng.badWbsName") };
  patch.name = { en: name, fa: name };
  if ("parent" in fields) {
    const p = fields.parent || "";
    if (p && !nodesById.has(p)) return { error: t(L, "eng.badWbsParent") };
    if (editingId && p && (p === editingId || isUnderNode(p, editingId))) return { error: t(L, "eng.wbsCycle") };
    patch.parent = p || null;
  }
  return { patch };
}

function addWbsNode(fields) {
  const L = state.lang;
  const check = wbsPatch(fields, null);
  if (check.error) return check.error;
  const id = String(fields.id || "").trim() || nextWbsId();
  if (nodesById.has(id)) return t(L, "eng.duplicateWbsCode");
  pushUndo();
  const node = { id, parent: check.patch.parent || null, code: check.patch.code, name: check.patch.name };
  wbsNodes.push(node);
  rebuildModel();
  render();
  toast(t(L, "eng.wbsEditor"), t(L, "eng.wbsAdded", { code: node.code }));
  return null;
}

function editWbsNode(id, fields) {
  const L = state.lang;
  const node = nodesById.get(id);
  if (!node) return t(L, "eng.wbsMissing");
  const check = wbsPatch(fields, id);
  if (check.error) return check.error;
  const before = node.parent;
  pushUndo();
  Object.assign(node, check.patch);
  rebuildModel();
  if (before !== node.parent && state.eng.collapsed) delete state.eng.collapsed[id];
  render();
  toast(t(L, "eng.wbsEditor"), t(L, "eng.wbsSaved"));
  return null;
}

function deleteWbsNode(id) {
  const L = state.lang;
  const node = nodesById.get(id);
  if (!node) return;
  const kids = (nodeChildren.get(id) || []).length;
  const assigned = activities.filter((a) => a.node === id).length;
  if (kids || assigned) {
    toast(t(L, "eng.deleteWbs"), t(L, kids ? "eng.wbsHasChildren" : "eng.wbsHasActivities", { n: kids || assigned }), "warning");
    return;
  }
  openDialog({
    title: t(L, "eng.deleteWbs"),
    subtitle: `${node.code} — ${tr(L, node.name)}`,
    tone: "danger",
    iconName: "trash",
    body: `<p>${esc(t(L, "eng.deleteWbsNote"))}</p>
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.sessionOnly"))}</span></div>`,
    confirmLabel: t(L, "common.delete"),
    autofocus: "cancel",
    onConfirm: () => {
      pushUndo();
      const at = wbsNodes.findIndex((n) => n.id === id);
      if (at !== -1) wbsNodes.splice(at, 1);
      if (state.eng.collapsed) delete state.eng.collapsed[id];
      rebuildModel();
      render();
      toast(t(L, "eng.deleteWbs"), t(L, "eng.wbsDeleted", { code: node.code }));
    },
  });
}

function wbsDialog(node, parentId) {
  const L = state.lang;
  const editing = Boolean(node);
  const options = [`<option value="">${esc(t(L, "eng.wbsNoParent"))}</option>`]
    .concat(wbsNodes.filter((n) => !editing || n.id !== node.id)
      .map((n) => `<option value="${esc(n.id)}" ${((editing ? node.parent : parentId) || "") === n.id ? "selected" : ""}>${esc(n.code)} · ${esc(tr(L, n.name))}</option>`))
    .join("");
  openDialog({
    title: t(L, editing ? "eng.editWbs" : "eng.addWbs"),
    subtitle: `${project.id} · ${t(L, "eng.sessionOnlyShort")}`,
    iconName: editing ? "tool" : "branch",
    body: `
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
        <label class="field" style="grid-column:1/-1"><span class="field-label">${esc(t(L, "common.name"))}</span><input class="input" value="${esc(editing ? tr(L, node.name) : "")}" data-field="name" placeholder="${esc(t(L, "eng.wbsNameHint"))}" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "eng.wbsCode"))}</span><input class="input" value="${esc(editing ? node.code : nextWbsCode(parentId))}" data-field="code" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "eng.wbsParent"))}</span><select class="select" data-field="parent">${options}</select></label>
      </div>
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.sessionOnly"))}</span></div>`,
    confirmLabel: t(L, "common.save"),
    onConfirm: (data) => {
      const error = editing ? editWbsNode(node.id, data) : addWbsNode(data);
      if (error) toast(t(L, editing ? "eng.editWbs" : "eng.addWbs"), error, "warning");
    },
    autofocus: "confirm",
  });
}

function addActivityDialog() {
  const L = state.lang;
  const nodes = wbsNodes.map((n) => `<option value="${esc(n.id)}" ${n.id === "W6" ? "selected" : ""}>${esc(n.code)} · ${esc(tr(L, n.name))}</option>`).join("");
  openDialog({
    title: t(L, "eng.activityEditor"),
    subtitle: `${project.id} · ${t(L, "eng.sessionOnlyShort")}`,
    iconName: "plus",
    body: `
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
        <label class="field"><span class="field-label">${esc(t(L, "common.activityId"))}</span><input class="input" value="${esc(nextActivityId())}" data-field="id" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "common.type"))}</span><select class="select" data-field="kind"><option value="task">${esc(t(L, "common.task"))}</option><option value="milestone">${esc(t(L, "common.milestone"))}</option></select></label>
        <label class="field" style="grid-column:1/-1"><span class="field-label">${esc(t(L, "common.activityName"))}</span><input class="input" value="" data-field="name" placeholder="${esc(t(L, "eng.activityNameHint"))}" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "common.duration"))}</span><input class="input" value="10" inputmode="numeric" data-field="duration" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "common.start"))}</span><input class="input" value="${esc(project.dataDate)}" data-field="start" placeholder="YYYY-MM-DD" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "common.pctComplete"))}</span><input class="input" value="0" inputmode="numeric" data-field="pct" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "common.wbs"))}</span><select class="select" data-field="node">${nodes}</select></label>
      </div>
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.sessionOnly"))}</span></div>`,
    confirmLabel: t(L, "common.save"),
    onConfirm: (data) => {
      const error = addActivity(data);
      if (error) toast(t(L, "eng.activityEditor"), error, "warning");
    },
    autofocus: "confirm",
  });
}

function activityMenu(x, y, id) {
  const L = state.lang;
  openMenu(x, y, [
    { action: "open", label: t(L, "eng.openDetails"), icon: "external", kbd: "↵" },
    { action: "relationships", label: t(L, "eng.tabRelationships"), icon: "network" },
    { action: "codes", label: t(L, "eng.codesTab"), icon: "tag" },
    { sep: true },
    { action: "cut", label: t(L, "eng.cut"), icon: "cut", title: t(L, "eng.cutActivitiesHint") },
    { action: "copy", label: t(L, "eng.copy"), icon: "cite", title: t(L, "eng.copyActivitiesHint") },
    { action: "paste", label: t(L, "eng.paste"), icon: "paste", disabled: !engClipboard, title: engClipboard ? t(L, "eng.pasteActivitiesHint") : t(L, "eng.clipboardEmpty") },
    { action: "duplicate", label: t(L, "eng.duplicateActivity"), icon: "copy" },
    { action: "copyid", label: t(L, "eng.copyId"), icon: "cite" },
    { sep: true },
    { action: "baseline", label: t(L, "eng.setBaseline"), icon: "flag" },
    { action: "delete-activity", label: t(L, "eng.deleteActivity"), icon: "trash" },
  ], { type: "activity", id });
}

function nodeMenu(x, y, id) {
  const L = state.lang;
  const node = nodesById.get(id);
  const collapsedNow = Boolean(state.eng.collapsed[id]);
  openMenu(x, y, [
    { action: "toggle", label: collapsedNow ? t(L, "eng.expand") : t(L, "eng.collapse"), icon: collapsedNow ? "expand" : "collapse" },
    { action: "expandAll", label: t(L, "eng.expandAll"), icon: "expand" },
    { action: "collapseAll", label: t(L, "eng.collapseAll"), icon: "collapse" },
    { sep: true },
    { action: "activities", label: t(L, "eng.tabActivities"), icon: "table" },
    { labelOnly: node ? node.code : "" },
    { sep: true },
    { action: "wbs-add", label: t(L, "eng.addWbsChild"), icon: "branch" },
    { action: "wbs-edit", label: t(L, "eng.editWbs"), icon: "tool" },
    { action: "wbs-delete", label: t(L, "eng.deleteWbs"), icon: "trash" },
  ], { type: "node", id });
}

/* ---------------- Calendars (Help v26 p.159–170) ----------------
   The Calendars window lists the three scopes on one surface, exactly as Help does
   ("Choose Enterprise, Calendars, then choose Project/Global/Resource"), and every figure on it —
   working days, hours per day/week/month, inherited exceptions, assignments — comes from
   calendars.js rather than from a fixture. Authoring follows the session write contract (D-42):
   one Undo step per action, a reload returns the shipped calendars. */

const CAL_YEAR_MIN = 2026;
const CAL_YEAR_MAX = 2028;
const CAL_ERROR_KEYS = {
  name: "eng.calErrName", hours: "eng.calErrHours", base: "eng.calErrBase",
  duplicate: "eng.calErrDuplicate", noworkday: "eng.calErrNoWorkday", date: "eng.calErrDate",
};
const calBook = () => calendarBook(calendars, activities, resources);

/* ---- Resources window (Help v26 p.170–186) -------------------------------- */
/* RES_TABS and RES_GRANS are declared above the stored-view restore, which reads them. */
const RES_ERROR_KEYS = {
  resId: "eng.resErrId", name: "eng.resErrName", duplicate: "eng.resErrDuplicate",
  type: "eng.resErrType", max: "eng.resErrMax", uom: "eng.resErrUom", perTimeUnit: "eng.resErrPerTimeUnit",
  parent: "eng.resErrParent", rateDate: "eng.resErrRateDate", ratePrice: "eng.resErrRatePrice",
  role: "eng.resErrRole", proficiency: "eng.resErrProficiency", primary: "eng.resErrPrimary",
  limit: "eng.resErrLimit", empty: "eng.resErrId",
};
const resErrorKey = (code) => RES_ERROR_KEYS[code] || "eng.resErrId";
/** Where a refused save puts the caret, so the user lands on the field Help asks them to correct. */
const RES_ERROR_FIELDS = {
  resId: '[data-field="resId"]', duplicate: '[data-field="resId"]', name: '[data-field="resName"]',
  type: '[data-field="resType"]', parent: '[data-field="resParent"]', max: '[data-field="resMax"]',
  uom: '[data-field="resUom"]', perTimeUnit: '[data-field="resPerTime"]',
  rateDate: '[data-field="resNewRateFrom"]', ratePrice: '[data-field^="resRate-"]',
};

function resView() {
  return state.eng.res || (state.eng.res = { mode: "hierarchy", tab: "details", sel: null, gran: "month", filter: "" });
}

/** The selected resource: the explicit pick, else the first leaf so the window is never empty. */
function resSelected() {
  const book = resBook();
  const view = resView();
  const rows = book.view(view.mode, view.filter || "");
  return (view.sel && book.of(view.sel)) || rows.find((x) => !x.res.node)?.res || rows[0]?.res || null;
}

function resSet(patch) {
  Object.assign(resView(), patch);
  saveEngView();
  render();
}

function resSelectRow(id) {
  /* One click handler serves both the prototype screens and the bound Resources tab, so a selection is
     accepted when either the sample book or the rows the register answered carry that id. An id in
     neither is dropped rather than remembered. */
  const served = (resourcesView() || {}).rows || [];
  if (!resBook().of(id) && !served.some((r) => r.id === id)) return;
  resSet({ sel: id });
}

/* ---- The bound Activities tab (map item 22) --------------------------------
   The screen keeps its own view state: the schedule read answers ids this browser has never seen, so a
   selection is a string that the renderer re-checks against the answer on every paint. */
function actView() {
  return state.eng.act || (state.eng.act = { mode: "wbs", tab: "status", sel: null, filter: "" });
}

function actSet(patch) {
  Object.assign(actView(), patch);
  saveEngView();
  render();
}

function actSelectRow(id) {
  const rows = ((activitiesView() || {}).rows) || [];
  if (!rows.some((r) => r.id === id)) return;
  actSet({ sel: id });
}

/* The bound WBS tab (map item 23) keeps its own window state, and the selection is checked against the
   nodes the read answered: a node the register did not list cannot be selected, so a stale stored id simply
   falls back to the first served node in the renderer. */
function wbsUi() {
  return state.eng.wbs || (state.eng.wbs = { mode: "tree", sel: null, filter: "" });
}

function wbsSet(patch) {
  Object.assign(wbsUi(), patch);
  saveEngView();
  render();
}

function wbsSelectNode(id) {
  const nodes = ((wbsView() || {}).nodes) || [];
  if (!nodes.some((n) => n.id === id)) return;
  wbsSet({ sel: id });
}

/** Command-bar and toolbar jump: open the activity's Details on its Resources tab (p.172, p.219). */
function resGotoActivity(id, ref) {
  const L = state.lang;
  if (!actById(id)) { toast(t(L, "eng.resActivities"), t(L, "eng.activityMissing"), "warning"); return; }
  const view = resView();
  if (ref) view.sel = ref;
  saveEngView();
  /* The sample details panel now lives on the Gantt route: since map item 22, `#/engineering/activities`
     is the bound schedule and shows no authored activity, so a jump to a sample row goes to the sample
     workspace instead of landing on a screen that refuses to name it. */
  navigateTo("#/engineering/gantt");
  state.eng.detailTab = "resources";
  openActivity(id);
}

/* Draft-based Add/Modify dialog, like the calendar one: an invalid resource never reaches the pool. */
let resDraft = null;

function resDraftBook() {
  if (!resDraft) return resBook();
  const pool = resDraft.mode === "edit"
    ? resources.map((r) => (r.id === resDraft.res.id ? resDraft.res : r))
    : resources.filter((r) => r.id !== resDraft.res.id).concat([resDraft.res]);
  return resBook({ resources: pool });
}

function resDialog(mode, id = null) {
  const L = state.lang;
  const src = mode === "edit" ? (resBook().of(id) || resSelected()) : null;
  if (mode === "edit" && !src) { toast(t(L, "eng.resModify"), t(L, "eng.resMissing"), "warning"); return; }
  resDraft = {
    mode,
    res: src ? JSON.parse(JSON.stringify(src)) : {
      id: resBook().nextResourceId(), node: false, active: true, type: "labor",
      name: { en: "", fa: "" }, parent: null, maxPerTime: 8, perTimeUnit: "h/d", uom: "",
      calendar: "", shift: "", roles: [], rates: [], limits: [], note: { en: "", fa: "" },
    },
  };
  resDialogRender(mode === "add" ? '[data-field="resName"]' : null);
}

function resDialogBody() {
  const L = state.lang;
  const d = resDraft;
  if (!d) return "";
  const r = d.res;
  const calOpts = calendars.filter((c) => c.scope === "resource" || c.scope === "project");
  const roll = d.mode === "edit" ? resBook().rollup(r.id) : { units: 0, cost: 0, assignments: 0, activities: [] };
  const parents = resources.filter((x) => x.node && x.id !== r.id);
  return `<div class="res-dialog-grid">
      <label class="field"><span class="field-label">${esc(t(L, "eng.resIdField"))}</span>
        <input class="input mono" data-field="resId" value="${esc(r.id)}" ${d.mode === "edit" ? "readonly" : ""} /></label>
      <label class="field"><span class="field-label">${esc(t(L, "common.name"))}</span>
        <input class="input" data-field="resName" value="${esc(r.name?.en || "")}" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "common.type"))}</span>
        <select class="select" data-field="resType">${["labor", "nonlabor", "material"].map((ty) => `<option value="${ty}"${r.type === ty ? " selected" : ""}>${esc(t(L, RES_TYPE_LABEL[ty]))}</option>`).join("")}</select></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.resParent"))}</span>
        <select class="select" data-field="resParent"><option value="">${esc(t(L, "eng.resTop"))}</option>
        ${parents.map((p) => `<option value="${esc(p.id)}"${r.parent === p.id ? " selected" : ""}>${esc(p.id)} · ${esc(tr(L, p.name))}</option>`).join("")}</select></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.resMaxTime"))}</span>
        <input class="input" type="number" min="0" step="0.5" data-field="resMax" value="${esc(r.maxPerTime)}" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.resTimeUnit"))}</span>
        <select class="select" data-field="resPerTime">${["h/d", "d/d", "h/w", "h/m"].map((u) => `<option value="${u}"${(r.perTimeUnit || "h/d") === u ? " selected" : ""}>${esc(u)}</option>`).join("")}</select></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.resUom"))}</span>
        <input class="input" data-field="resUom" value="${esc(r.uom || "")}" placeholder="${esc(t(L, "eng.resUomHint"))}" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.resCalendar"))}</span>
        <select class="select" data-field="resCalendar"><option value="">${esc(t(L, "eng.resProjectCal"))}</option>
        ${calOpts.map((c) => `<option value="${esc(c.id)}"${r.calendar === c.id ? " selected" : ""}>${esc(tr(L, c.name))}${c.scope === "resource" && c.shared === false ? ` (${esc(t(L, "eng.calPersonal"))})` : ""}</option>`).join("")}</select></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.resShift"))}</span>
        <select class="select" data-field="resShift"><option value="">${esc(t(L, "common.none"))}</option>
        ${resourceShifts.map((s) => `<option value="${esc(s.id)}"${r.shift === s.id ? " selected" : ""}>${esc(tr(L, s.name))}</option>`).join("")}</select></label>
      <label class="field"><span class="field-label">${esc(t(L, "common.status"))}</span>
        <select class="select" data-field="resActive"><option value="1"${r.active !== false ? " selected" : ""}>${esc(t(L, "common.active"))}</option><option value="0"${r.active === false ? " selected" : ""}>${esc(t(L, "eng.resInactive"))}</option></select></label>
    </div>
    <div class="res-dialog-rates" style="margin-top:12px">
      <div class="caps-label">${esc(t(L, "eng.resRates"))}</div>
      <div class="dt-wrap" style="max-height:150px"><table class="dt">
        <thead><tr><th>${esc(t(L, "eng.resEffectiveDate"))}</th><th class="num">${esc(t(L, "eng.resRate_standard"))}</th><th class="num">${esc(t(L, "eng.resRate_overtime"))}</th><th class="num">${esc(t(L, "eng.resRate_contract"))}</th><th></th></tr></thead>
        <tbody>${(r.rates || []).map((x, i) => `<tr data-res-rate-row="${i}"><td><input class="input input--sm mono" type="date" data-field="resRateFrom-${i}" value="${esc(x.from)}" /></td>
          ${RATE_TYPES.map((k) => `<td class="num"><input class="input input--sm" type="number" step="0.5" data-field="resRate-${k}-${i}" value="${esc((x.price || {})[k] ?? 0)}" /></td>`).join("")}
          <td style="text-align:end"><button class="btn btn--sm" type="button" data-action="res-rate-del" data-i="${i}" aria-label="${esc(t(L, "common.delete"))}">${icon("trash", "icon-xs")}</button></td></tr>`).join("")
          || `<tr><td colspan="5" class="tertiary">${esc(t(L, "eng.resNoRates"))}</td></tr>`}</tbody>
      </table></div>
      <div class="row" style="gap:6px;margin-top:8px">
        <label class="field"><span class="field-label">${esc(t(L, "eng.resEffectiveDate"))}</span><input class="input input--sm mono" type="date" data-field="resNewRateFrom" value="${esc(DEMO_DATA_DATE)}" /></label>
        <button class="btn btn--sm" type="button" data-action="res-rate-add">${icon("plus", "icon-xs")}${esc(t(L, "eng.resRateAdd"))}</button>
        <span class="spacer"></span>
        <span class="tertiary" style="font-size:10px">${esc(t(L, "eng.resRatesDialogNote"))}</span>
      </div>
    </div>
    ${d.mode === "edit" ? `<div class="context-note" style="margin-top:12px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.resDraftImpact", { n: fmtNum(L, roll.assignments), a: fmtNum(L, roll.activities.length), units: fmtNum(L, roll.units), cost: money(L, roll.cost, { compact: true }) }))}</span></div>` : ""}`;
}

/** Field edits are mirrored into the draft before the dialog is redrawn or saved. The dialog
    collects its fields before it closes, so commitResDraft passes them in rather than re-reading. */
function resDraftSync(input = null) {
  const f = input || readDialogFields();
  const d = resDraft;
  if (!d) return;
  const r = d.res;
  if (f.resId !== undefined) r.id = String(f.resId).trim().toUpperCase();
  if (f.resName !== undefined) r.name = { ...r.name, en: f.resName, fa: r.name?.fa && f.resName === r.name.en ? r.name.fa : f.resName };
  if (f.resType !== undefined) r.type = f.resType;
  if (f.resParent !== undefined) r.parent = f.resParent || null;
  if (f.resMax !== undefined && f.resMax !== "") r.maxPerTime = Number(f.resMax);
  if (f.resPerTime !== undefined) r.perTimeUnit = r.type === "material" ? "" : f.resPerTime;
  if (f.resUom !== undefined) r.uom = String(f.resUom).trim();
  if (f.resCalendar !== undefined) r.calendar = f.resCalendar || "";
  if (f.resShift !== undefined) r.shift = f.resShift || "";
  if (f.resActive !== undefined) r.active = f.resActive !== "0";
  (r.rates || []).forEach((x, i) => {
    if (f[`resRateFrom-${i}`] !== undefined) x.from = String(f[`resRateFrom-${i}`]);
    x.price = { ...(x.price || {}) };
    RATE_TYPES.forEach((k) => { if (f[`resRate-${k}-${i}`] !== undefined) x.price[k] = Number(f[`resRate-${k}-${i}`]); });
  });
}

function resDialogRender(focus = null) {
  const L = state.lang;
  if (!resDraft) return;
  openDialog({
    wide: true,
    title: t(L, resDraft.mode === "add" ? "eng.resAddTitle" : "eng.resModifyTitle"),
    subtitle: `${t(L, "eng.resPool")} · ${resDraft.res.id} · ${t(L, "eng.sessionOnlyShort")}`,
    iconName: resDraft.mode === "add" ? "plus" : "edit",
    confirmLabel: t(L, "common.save"),
    focus,
    body: resDialogBody(),
    onConfirm: commitResDraft,
  });
}

function addResDraftRate() {
  const L = state.lang;
  if (!resDraft) return;
  resDraftSync();
  const f = readDialogFields();
  const iso = String(f.resNewRateFrom || "");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
    toast(t(L, "eng.resRateAdd"), t(L, "eng.resErrRateDate"), "warning");
    resDialogRender('[data-field="resNewRateFrom"]');
    return;
  }
  const rates = resDraft.res.rates || (resDraft.res.rates = []);
  if (rates.some((x) => x.from === iso)) {
    toast(t(L, "eng.resRateAdd"), t(L, "eng.resErrRateDateDuplicate"), "warning");
    resDialogRender('[data-field="resNewRateFrom"]');
    return;
  }
  const last = rates[rates.length - 1];
  rates.push({ from: iso, price: { standard: last?.price?.standard ?? 0, overtime: last?.price?.overtime ?? 0, contract: last?.price?.contract ?? 0 } });
  rates.sort((a, b) => (a.from < b.from ? -1 : 1));
  resDialogRender(`[data-action="res-rate-add"]`);
}

function removeResDraftRate(i) {
  if (!resDraft) return;
  resDraftSync();
  resDraft.res.rates = (resDraft.res.rates || []).filter((_, idx) => idx !== Number(i));
  resDialogRender('[data-action="res-rate-add"]');
}

function commitResDraft(data) {
  const L = state.lang;
  const d = resDraft;
  if (!d) return;
  resDraftSync(data);
  const r = d.res;
  if (r.type === "material") { r.perTimeUnit = ""; }
  const book = resDraftBook();
  const check = book.validateResource(r, { id: d.mode === "edit" ? r.id : null });
  if (!check.ok) {
    // Same contract as the calendar dialog: the draft survives, the dialog stays open on the
    // offending field, and the pool is untouched — a refused Add/Modify is not a half-write.
    toast(t(L, d.mode === "add" ? "eng.resAdd" : "eng.resModify"), t(L, resErrorKey(check.error)), "warning");
    resDialogRender(RES_ERROR_FIELDS[check.error] || '[data-field="resId"]');
    return false;
  }
  pushUndo();
  r.limits = [{ from: (r.limits || [])[0]?.from || r.rates?.[0]?.from || "2026-09-01", max: Number(r.maxPerTime || 0) }];
  const at = resources.findIndex((x) => x.id === r.id);
  if (at === -1) resources.push(r); else resources[at] = r;
  resDraft = null;
  resSet({ sel: r.id, mode: resView().mode });
  toast(t(L, d.mode === "add" ? "eng.resAdd" : "eng.resModify"), t(L, d.mode === "add" ? "eng.resCreated" : "eng.resSaved", { id: r.id }), "success");
  return true;
}

/** p.176 — deleting reports the assignments and cost that move to the parent or leave the project. */
function resDeleteDialog(id) {
  const L = state.lang;
  const book = resBook();
  const res = book.of(id) || resSelected();
  if (!res) { toast(t(L, "eng.resDelete"), t(L, "eng.resMissing"), "warning"); return; }
  const impact = book.wouldDelete(res.id);
  const children = book.list().filter((r) => r.parent === res.id);
  openDialog({
    title: t(L, "eng.resDeleteTitle"),
    subtitle: `${res.id} · ${tr(L, res.name)} · ${t(L, "eng.sessionOnlyShort")}`,
    tone: "danger",
    iconName: "trash",
    autofocus: "cancel",
    body: `<p>${esc(t(L, impact.assignments ? "eng.resDeleteBody" : "eng.resDeleteEmpty", { id: res.id, n: fmtNum(L, impact.assignments), cost: money(L, impact.cost, { compact: true }), a: fmtNum(L, impact.activities.length) }))}</p>
      ${impact.assignments ? `<ul class="res-impact" data-res-impact>
        ${impact.activities.map((a) => `<li class="mono">${esc(a)}</li>`).join("")}</ul>
        <label class="field" style="margin-top:10px"><span class="field-label">${esc(t(L, "eng.resDeleteMode"))}</span>
        <select class="select" data-field="resDeleteMode">
          <option value="assignments">${esc(t(L, "eng.resDeleteKeepActs"))}</option>
          <option value="detach">${esc(t(L, res.parent ? "eng.resDeleteToParent" : "eng.resDeleteToRoot", { parent: res.parent || "—" }))}</option>
        </select></label>` : ""}
      ${children.length ? `<div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.resDeleteChildren", { n: fmtNum(L, children.length), list: children.map((c) => c.id).join(", ") }))}</span></div>` : ""}
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.resSessionNote"))}</span></div>`,
    confirmLabel: t(L, "eng.resDelete"),
    onConfirm: (data) => deleteResource(res.id, data?.resDeleteMode || "assignments"),
  });
}

function deleteResource(id, mode) {
  const L = state.lang;
  const book = resBook();
  const res = book.of(id);
  if (!res) { toast(t(L, "eng.resDelete"), t(L, "eng.resMissing"), "warning"); return; }
  pushUndo();
  const at = resources.findIndex((r) => r.id === id);
  if (at !== -1) resources.splice(at, 1);
  if (mode === "detach") {
    for (const child of resources) if (child.parent === id) child.parent = res.parent || null;
  }
  let removed = 0;
  if (mode === "detach" && res.parent) {
    /* Keep the work in the schedule by handing the rows to the parent resource (p.176). */
    for (const row of resourceAssignments) if (row.ref === id) { row.ref = res.parent; removed += 1; }
  } else {
    for (let i = resourceAssignments.length - 1; i >= 0; i -= 1) {
      if (resourceAssignments[i].ref === id) { resourceAssignments.splice(i, 1); removed += 1; }
    }
  }
  resDraft = null;
  resSet({ sel: res.parent || null });
  toast(t(L, "eng.resDelete"), t(L, "eng.resDeleted", { id, n: fmtNum(L, removed) }), "success");
}

/* ---- Activity ↔ Resource assignment (Help p.219–224) ---------------------------------- */

const RES_CURVES = ["even", "front", "back", "bell", "flat"];
const RES_ASSIGN_ERRORS = {
  resRef: "eng.resRefMissing", duplicate: "eng.resAssignDuplicate",
  perTime: "eng.resErrMax", units: "eng.resErrMax",
};
const RES_ASSIGN_FIELDS = {
  resRef: '[data-field="raRef"]', duplicate: '[data-field="raRef"]',
  perTime: '[data-field="raPerTime"]', units: '[data-field="raUnits"]',
  "eng.resRateNoResource": '[data-field="raRateSource"]',
  "eng.resRateNoRole": '[data-field="raRateSource"]',
  "eng.resRefMissing": '[data-field="raRef"]',
};
/** One draft per dialog, same contract as the calendar dialog: a refusal leaves the dialog open. */
let resAssign = null;

const resRowOf = (activityId, ref, kind) =>
  resourceAssignments.find((x) => x.activity === activityId && x.ref === ref && (!kind || x.kind === kind)) || null;

function resAssignDialog(id, kind = "resource") {
  const L = state.lang;
  const a = actById(id);
  if (!a) { toast(t(L, "eng.resAssignAdd"), t(L, "eng.activityMissing"), "warning"); return; }
  const book = resBook();
  const pool = kind === "role" ? book.roles() : book.list().filter((r) => !r.node && r.active !== false);
  if (!pool.length) { toast(t(L, kind === "role" ? "eng.resAssignRole" : "eng.resAssignAdd"), t(L, "eng.resPoolEmpty"), "warning"); return; }
  const used = new Set(book.rowsOf(id).filter((x) => x.kind === kind).map((x) => x.ref));
  const pool2 = pool.filter((r) => !used.has(r.id));
  const first = pool2[0] || pool[0];
  resAssign = {
    activity: id,
    kind,
    refs: pool.map((r) => r.id),
    roles: book.roles().map((r) => r.id),
    row: {
      activity: id, kind, ref: first.id, ...(first.type === "material" ? { units: 0 } : { perTime: 8 }),
      rateType: "standard", rateSource: kind === "role" ? "role" : "resource",
      role: kind === "role" ? (book.roles()[0]?.id || "") : "", curve: "even",
    },
  };
  resAssignRender('[data-field="raRef"]');
}

function resAssignBody() {
  const L = state.lang;
  const d = resAssign;
  if (!d) return "";
  const r = d.row;
  const book = resBook();
  const chosen = book.any(r.ref) || {};
  const isMaterial = chosen.type === "material";
  const opt = (list, cur, label) => list.map((v) => `<option value="${esc(v)}"${v === cur ? " selected" : ""}>${esc(label ? label(v) : v)}</option>`).join("");
  return `<div class="res-dialog-grid">
      <label class="field"><span class="field-label">${esc(t(L, d.kind === "role" ? "eng.resRole" : "eng.resPool"))}</span>
        <select class="select" data-field="raRef">${opt(d.kind === "role" ? d.roles : d.refs, r.ref)}</select></label>
      ${d.kind === "resource" ? `<label class="field"><span class="field-label">${esc(t(L, "eng.resRole"))}</span>
        <select class="select" data-field="raRole"><option value="">${esc(t(L, "common.none"))}</option>${opt(d.roles, r.role)}</select></label>` : ""}
      <label class="field"><span class="field-label">${esc(t(L, isMaterial ? "common.units" : "eng.resUnitsTime"))}</span>
        <input class="input" type="number" min="0" step="${isMaterial ? 1 : 0.5}" data-field="${isMaterial ? "raUnits" : "raPerTime"}" value="${esc(isMaterial ? (r.units || 0) : (r.perTime ?? 8))}" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.resRateType"))}</span>
        <select class="select" data-field="raRateType">${opt(RATE_TYPES, r.rateType, (k) => t(L, `eng.resRate_${k}`))}</select></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.resRateSource"))}</span>
        <select class="select" data-field="raRateSource">${opt(RATE_SOURCES, r.rateSource, (k) => t(L, `eng.resSource_${k}`))}</select></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.resCurveField"))}</span>
        <select class="select" data-field="raCurve">${opt(RES_CURVES, r.curve, (k) => t(L, `eng.resCurve_${k}`))}</select></label>
    </div>
    <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.resAssignDialogNote", { id: d.activity, session: t(L, "eng.sessionOnlyShort") }))}</span></div>`;
}

function resAssignRender(focus = null) {
  const L = state.lang;
  if (!resAssign) return;
  openDialog({
    wide: true,
    title: t(L, resAssign.kind === "role" ? "eng.resAssignRoleTitle" : "eng.resAssignAddTitle"),
    subtitle: `${resAssign.activity} · ${t(L, "eng.resPool")}`,
    iconName: resAssign.kind === "role" ? "users" : "plus",
    confirmLabel: t(L, "common.assign"),
    focus,
    body: resAssignBody(),
    onConfirm: commitResAssign,
  });
}

function resAssignSync(f) {
  const d = resAssign;
  if (!d) return;
  const book = resBook();
  const prev = book.any(d.row.ref) || {};
  if (f.raRef !== undefined) d.row.ref = String(f.raRef).trim();
  if (f.raRole !== undefined) d.row.role = f.raRole;
  if (f.raRateType !== undefined) d.row.rateType = f.raRateType;
  if (f.raRateSource !== undefined) d.row.rateSource = f.raRateSource;
  if (f.raCurve !== undefined) d.row.curve = f.raCurve;
  const now = book.any(d.row.ref) || {};
  if (f.raPerTime !== undefined && (now.type !== "material" || d.row.kind === "role")) d.row.perTime = Number(f.raPerTime);
  if (f.raUnits !== undefined && now.type === "material") d.row.units = Number(f.raUnits);
  if (prev.type === "material" && now.type !== "material") { delete d.row.units; if (d.row.perTime === undefined) d.row.perTime = 8; }
  if (prev.type !== "material" && now.type === "material") { delete d.row.perTime; d.row.units = d.row.units || 0; }
  if (d.row.kind === "role") { d.row.role = d.row.ref; delete d.row.units; if (d.row.perTime === undefined) d.row.perTime = 8; }
}

function commitResAssign(data) {
  const L = state.lang;
  const d = resAssign;
  if (!d) return false;
  resAssignSync(data || readDialogFields());
  const book = resBook();
  const isMaterial = (book.any(d.row.ref) || {}).type === "material" && d.row.kind !== "role";
  const amount = isMaterial ? d.row.units : d.row.perTime;
  let error = "";
  if (!book.any(d.row.ref)) error = "resRef";
  else if (!(Number(amount) > 0)) error = isMaterial ? "units" : "perTime";
  else if (resRowOf(d.activity, d.row.ref, d.row.kind)) error = "duplicate";
  if (!error) {
    const check = book.validateRow({ ...d.row, activity: d.activity });
    if (!check.ok) error = check.message;
  }
  if (error) {
    toast(t(L, d.kind === "role" ? "eng.resAssignRole" : "eng.resAssignAdd"),
      t(L, error.startsWith("eng.") ? error : (RES_ASSIGN_ERRORS[error] || "eng.resAssignInvalid")), "warning");
    resAssignRender(RES_ASSIGN_FIELDS[error] || '[data-field="raRef"]');
    return false;
  }
  pushUndo();
  const row = { activity: d.activity, kind: d.row.kind, ref: d.row.ref, ...(isMaterial ? { units: Number(d.row.units) } : { perTime: Number(d.row.perTime) }), rateType: d.row.rateType, rateSource: d.row.rateSource, role: d.row.kind === "role" ? d.row.ref : (d.row.role || ""), curve: d.row.curve };
  resourceAssignments.push(row);
  const added = resBook().rowsOf(d.activity).length;
  resAssign = null;
  toast(t(L, row.kind === "role" ? "eng.resAssignRole" : "eng.resAssignAdd"), t(L, "eng.resAssignSaved", { id: row.ref, act: d.activity, n: fmtNum(L, added) }), "success");
  render();
  return true;
}

/** p.222 — the rate source is checked against the rows the activity actually has. */
function updateResAssignRow(el) {
  const L = state.lang;
  const { id, ref, kind } = el.dataset;
  const key = el.dataset.fieldName;
  const row = resRowOf(id, ref, kind);
  if (!row) { render(); toast(t(L, "eng.resAssignAdd"), t(L, "eng.resAssignMissingRow"), "warning"); return; }
  const next = { ...row, [key]: key === "perTime" || key === "units" ? Number(el.value) : el.value };
  const book = resBook();
  const check = book.validateRow(next);
  if (!check.ok) {
    render();
    toast(t(L, "eng.resAssignAdd"), t(L, check.message), "warning");
    return;
  }
  if ((key === "perTime" || key === "units") && !(next[key] > 0)) {
    render();
    toast(t(L, "eng.resAssignAdd"), t(L, "eng.resErrMax"), "warning");
    return;
  }
  pushUndo();
  Object.assign(row, { [key]: next[key] });
  render();
  toast(t(L, "eng.resAssignAdd"), t(L, "eng.resAssignFieldSaved", { ref, field: t(L, `eng.resField_${key}`) }), "info");
}

function resRemoveDialog(id, ref, kind) {
  const L = state.lang;
  const row = resRowOf(id, ref, kind);
  if (!row) { toast(t(L, "eng.resAssignRemove"), t(L, "eng.resAssignMissingRow"), "warning"); return; }
  const book = resBook();
  const kept = book.rowsOf(id).filter((x) => !(x.ref === ref && x.kind === kind));
  openDialog({
    title: t(L, "eng.resAssignRemoveTitle"),
    subtitle: `${id} · ${ref} · ${t(L, "eng.sessionOnlyShort")}`,
    tone: "danger", iconName: "trash", autofocus: "cancel",
    confirmLabel: t(L, "eng.resAssignRemove"),
    body: `<p>${esc(t(L, "eng.resAssignRemoveBody", { ref, act: id, units: fmtNum(L, Math.round(book.unitsOf(row) * 10) / 10), unit: book.unitLabel(book.any(ref)), cost: money(L, book.costOf(row), { compact: true }) }))}</p>
      <ul class="res-impact" data-res-impact>${kept.map((x) => `<li class="mono">${esc(x.ref)}</li>`).join("") || `<li>${esc(t(L, "eng.resAssignNone"))}</li>`}</ul>
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.resAssignRemoveNote", { n: fmtNum(L, kept.length) }))}</span></div>`,
    onConfirm: () => {
      pushUndo();
      const at = resourceAssignments.indexOf(row);
      if (at !== -1) resourceAssignments.splice(at, 1);
      toast(t(L, "eng.resAssignRemove"), t(L, "eng.resAssignRemoved", { ref, act: id }), "success");
      render();
    },
  });
}

/* -------------------------------------------------------------------------- */

const calView = () => (state.eng.cal || (state.eng.cal = { scope: "project", sel: null, month: DEMO_CAL_MONTH }));
const calScopeLabel = (sc) => t(state.lang, `eng.calScope_${sc}`);
const calErrorKey = (code) => CAL_ERROR_KEYS[code] || "eng.calErrName";

function calSelected() {
  const book = calBook();
  const view = calView();
  const scoped = book.scoped(view.scope);
  return scoped.find((c) => c.id === view.sel) || book.defaultCal(view.scope) || scoped[0] || null;
}

function calSetScope(scope) {
  if (!CAL_SCOPES.includes(scope)) return;
  const view = calView();
  view.scope = scope;
  view.sel = null;
  saveEngView();
  render();
}

function calSelectRow(id) {
  const cal = calBook().of(id);
  if (!cal) return;
  const view = calView();
  view.scope = cal.scope;
  view.sel = cal.id;
  saveEngView();
  render();
}

/** Month navigation on the calendar grid; kept inside the demo's planning window. */
function calShiftMonth(dir) {
  const view = calView();
  const d = new Date(`${view.month}-01T00:00:00Z`);
  d.setUTCMonth(d.getUTCMonth() + (dir > 0 ? 1 : -1));
  const next = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
  const y = Number(next.slice(0, 4));
  if (y < CAL_YEAR_MIN || y > CAL_YEAR_MAX) return;
  view.month = next;
  saveEngView();
  render();
}

function calGotoActivity(id) {
  const L = state.lang;
  if (!actById(id)) { toast(t(L, "eng.calAssignments"), t(L, "eng.activityMissing"), "warning"); return; }
  navigateTo("#/engineering/gantt");
  openActivity(id);
}

/** p.169 — the resource side of the same link: a resource that names this calendar opens in the
    Resources window, where its Calendar field is the assignment itself. */
function calGotoResource(id) {
  const L = state.lang;
  if (!resources.find((r) => r.id === id)) { toast(t(L, "eng.calAssignments"), t(L, "eng.resRefMissing"), "warning"); return; }
  navigateTo("#/engineering/resources");
  resSet({ sel: id, filter: "" });
}

/** Re-derive one activity's stored finish from the calendar now assigned to it. A completed
    activity keeps its actual finish (D-39: progress is not recomputed by a calendar edit). */
function calApplyDates(a) {
  if (!a || a.status === "complete") return false;
  const next = calBook().finish(calBook().forActivity(a), a.start, a.duration);
  if (!next || next === a.finish) return false;
  a.finish = next;
  markEdited(a.id, ["finish"]);
  return true;
}

/** Help p.163: changing a calendar affects the activities assigned to it. */
function calRescheduleAssigned(cal) {
  let moved = 0;
  for (const a of calBook().assignmentsOf(cal.id)) if (calApplyDates(a)) moved += 1;
  return moved;
}

/** Clicking a weekday label switches that weekday for the whole calendar (Help p.162–163). */
function calToggleColumn(dow) {
  const L = state.lang;
  const cal = calSelected();
  if (!cal || !Number.isInteger(dow) || dow < 0 || dow > 6) return;
  const next = [...cal.workweek];
  next[dow] = !next[dow];
  if (!next.some(Boolean)) { toast(t(L, "eng.calWorkweek"), t(L, "eng.calErrNoWorkday"), "warning"); return; }
  pushUndo();
  cal.workweek = next;
  const moved = calRescheduleAssigned(cal);
  rebuildModel();
  render();
  toast(t(L, "eng.calWorkweek"),
    `${weekdayName(L, dow)}: ${t(L, next[dow] ? "eng.calExWork" : "eng.calExNonwork")}${moved ? ` · ${t(L, "eng.calRecomputed", { n: fmtNum(L, moved) })}` : ""}`,
    "success");
}

function assignActivityCalendar(id, ref) {
  const L = state.lang;
  const a = actById(id);
  if (!a) { toast(t(L, "eng.calAssignActivity"), t(L, "eng.activityMissing"), "warning"); return; }
  const book = calBook();
  const cal = ref ? book.of(ref) : null;
  if (ref && !cal) {
    render();
    toast(t(L, "eng.calAssignActivity"), t(L, "eng.calCalendarMissing"), "warning");
    return;
  }
  pushUndo();
  a.calendar = cal ? cal.id : null;
  const moved = calApplyDates(a);
  rebuildModel();
  render();
  toast(t(L, "eng.calAssignActivity"), `${t(L, "eng.calAssignedOk", { id })}${moved ? ` ${t(L, "eng.calRecomputed", { n: fmtNum(L, 1) })}` : ""}`, "success");
}

/* Draft-based Add/Modify dialog: workweek toggles and the exception editor mutate a draft so an
   invalid calendar can never reach the model, and the preview figures are computed on the draft. */
let calDraft = null;

function calDraftBook() {
  if (!calDraft) return calBook();
  return calendarBook(calendars.filter((c) => c.id !== calDraft.cal.id).concat([calDraft.cal]), activities);
}

/** Keep the typed fields in the draft before the dialog is rebuilt or committed. */
function calDraftSync() {
  const root = $("#dialog-root");
  if (!root || !calDraft) return;
  const f = readDialogFields();
  if (f.calName !== undefined) calDraft.cal.name = { ...calDraft.cal.name, en: f.calName };
  if (f.calHours !== undefined && f.calHours !== "") calDraft.cal.hoursPerDay = Number(f.calHours);
  if (f.calBase !== undefined) calDraft.cal.base = f.calBase;
  if (f.calDefault !== undefined) calDraft.cal.default = Boolean(f.calDefault);
  if (f.calShared !== undefined) calDraft.cal.shared = Boolean(f.calShared);
}

function calDialog(mode, id) {
  const L = state.lang;
  const book = calBook();
  if (mode === "edit") {
    const src = book.of(id) || calSelected();
    if (!src) { toast(t(L, "eng.calModify"), t(L, "eng.calCalendarMissing"), "warning"); return; }
    calDraft = { mode, cal: JSON.parse(JSON.stringify(src)) };
    calDialogRender();
    return;
  }
  const scope = calView().scope;
  calDraft = {
    mode: "add",
    cal: {
      id: book.nextId(scope), scope, default: false, base: "",
      name: { en: "", fa: "" }, workweek: [false, true, true, true, true, true, false],
      hoursPerDay: 8, exceptions: [],
      ...(scope === "resource" ? { shared: true } : {}),
    },
  };
  calDialogRender('[data-field="calName"]');
}

function calDialogRender(focus = null) {
  const L = state.lang;
  const d = calDraft;
  if (!d) return;
  const cal = d.cal;
  const book = calDraftBook();
  const globals = book.scoped("global").filter((g) => g.id !== cal.id);
  const baseOptions = [`<option value="">${esc(t(L, "eng.calBaseNone"))}</option>`]
    .concat(globals.map((g) => `<option value="${esc(g.id)}" ${cal.base === g.id ? "selected" : ""}>${esc(tr(L, g.name))}</option>`)).join("");
  const chips = cal.workweek.map((on, dow) => `<button type="button" class="btn btn--sm cal-col${on ? "" : " is-off"}" data-action="cal-draft-day" data-dow="${dow}" title="${esc(t(L, "eng.calColHint"))}">
      <span class="caps-label">${esc(weekdayName(L, dow))}</span> ${on ? "✓" : "×"}</button>`).join("");
  const exRows = book.exceptions(cal.id).map((x) => `<div class="row" style="justify-content:space-between;padding:4px 0">
      <span>${esc(fmtDate(L, x.from))}${x.to !== x.from ? ` – ${esc(fmtDate(L, x.to))}` : ""}<div class="tertiary" style="font-size:9.5px">${esc(x.name ? tr(L, x.name) : t(L, "eng.calException"))}${x.inherited ? ` · ${esc(t(L, "eng.calInherited"))}` : ""}</div></span>
      <span class="row" style="gap:6px"><span class="badge ${x.type === "nonwork" ? "badge--neutral" : "badge--info"}">${esc(t(L, x.type === "nonwork" ? "eng.calExNonwork" : x.type === "work" ? "eng.calExWork" : "eng.calExCustom"))}</span>
        ${x.inherited ? "" : `<button class="btn btn--sm" type="button" data-action="cal-ex-del" data-ex="${esc(x.id)}">${esc(t(L, "eng.calExRemove"))}</button>`}</span></div>`).join("");
  const monthFirst = `${calView().month}-01`;
  const hp = { day: book.hoursPer(cal.id, "day").day, week: book.hoursPer(cal.id, "week", project.dataDate), month: book.hoursPer(cal.id, "month", monthFirst) };
  openDialog({
    title: t(L, d.mode === "add" ? "eng.calNewTitle" : "eng.calEditTitle", { scope: calScopeLabel(cal.scope) }),
    subtitle: `${calScopeLabel(cal.scope)} · ${cal.id} · ${t(L, "eng.sessionOnlyShort")}`,
    iconName: "calendar",
    wide: true,
    focus,
    body: `
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
        <label class="field" style="grid-column:1/-1"><span class="field-label">${esc(t(L, "eng.calName"))}</span><input class="input" data-field="calName" value="${esc(cal.name?.en || "")}" placeholder="${esc(t(L, "eng.calName"))}" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "eng.calHoursDay"))}</span><input class="input" type="number" min="0" max="24" step="0.5" data-field="calHours" value="${esc(cal.hoursPerDay)}" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "eng.calInherits"))}</span><select class="select" data-field="calBase">${baseOptions}</select></label>
        ${cal.scope === "global" ? `<label class="check" style="align-self:end"><input type="checkbox" data-field="calDefault" ${cal.default ? "checked" : ""} />${esc(t(L, "eng.calDefault"))}</label>` : ""}
        ${cal.scope === "resource" ? `<label class="check" style="align-self:end"><input type="checkbox" data-field="calShared" ${cal.shared === false ? "" : "checked"} />${esc(t(L, "eng.calShared"))}</label>` : ""}
      </div>
      <div class="caps-label" style="margin-top:12px">${esc(t(L, "eng.calWorkweek"))}</div>
      <div class="row row--wrap" style="gap:4px;margin-top:5px">${chips}</div>
      <div class="row row--wrap" style="gap:12px;margin-top:9px;font-size:10.5px">
        <span class="tertiary">${esc(t(L, "eng.calHoursPeriod"))}</span>
        <span class="mono">${esc(fmtNum(L, hp.day))} / ${esc(t(L, "eng.calPerDayShort"))}</span>
        <span class="mono">${esc(fmtNum(L, Math.round((hp.week.hours || 0) * 10) / 10))} / ${esc(t(L, "eng.calPerWeekShort"))}</span>
        <span class="mono">${esc(fmtNum(L, hp.month.hours || 0))} / ${esc(t(L, "eng.calPerMonthShort"))}</span>
      </div>
      <div class="caps-label" style="margin-top:14px">${esc(t(L, "eng.exceptions"))}</div>
      <div style="margin-top:4px">${exRows || `<p class="tertiary" style="font-size:10.5px;margin:2px 0">${esc(t(L, "eng.calNoExceptions"))}</p>`}</div>
      <div class="row row--wrap" style="gap:6px;align-items:flex-end;margin-top:6px">
        <label class="field"><span class="field-label">${esc(t(L, "eng.calExDate"))}</span><input class="input" type="date" data-field="calExDate" value="${esc(calView().month)}-15" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "eng.calExType"))}</span><select class="select" data-field="calExType">
          ${EX_TYPES.map((ty) => `<option value="${ty}">${esc(t(L, ty === "nonwork" ? "eng.calExNonwork" : ty === "work" ? "eng.calExWork" : "eng.calExCustom"))}</option>`).join("")}</select></label>
        <label class="field"><span class="field-label">${esc(t(L, "eng.calExHours"))}</span><input class="input" type="number" min="0" max="24" step="0.5" data-field="calExHours" value="8" /></label>
        <button class="btn btn--sm" type="button" data-action="cal-ex-add">${icon("plus", "icon-xs")}${esc(t(L, "eng.calExAdd"))}</button>
      </div>
      <div class="context-note" style="margin-top:12px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.calDropHint"))}</span></div>`,
    confirmLabel: t(L, "common.save"),
    onConfirm: commitCalDraft,
  });
}

function commitCalDraft(data) {
  const L = state.lang;
  const d = calDraft;
  if (!d) return;
  const cal = { ...d.cal, ...data };
  const name = String(data.calName ?? d.cal.name?.en ?? "").trim();
  cal.name = { en: name, fa: d.cal.name?.fa && name === d.cal.name.en ? d.cal.name.fa : name };
  cal.hoursPerDay = data.calHours === "" || data.calHours === undefined ? d.cal.hoursPerDay : Number(data.calHours);
  cal.base = data.calBase === undefined ? d.cal.base : data.calBase;
  if (d.cal.scope === "global") cal.default = Boolean(data.calDefault);
  if (d.cal.scope === "resource") cal.shared = data.calShared === undefined ? d.cal.shared !== false : Boolean(data.calShared);
  delete cal.calName; delete cal.calHours; delete cal.calBase; delete cal.calDefault; delete cal.calShared;
  delete cal.calExDate; delete cal.calExType; delete cal.calExHours;
  const check = calBook().validate(cal, { id: d.mode === "edit" ? cal.id : null });
  if (!check.ok) {
    calDraft = { ...d, cal };
    toast(t(L, d.mode === "add" ? "eng.calAdd" : "eng.calModify"), t(L, calErrorKey(check.error)), "warning");
    calDialogRender(`[data-field="${check.error === "hours" ? "calHours" : check.error === "base" ? "calBase" : "calName"}"]`);
    return;
  }
  pushUndo();
  if (cal.default) for (const other of calendars) if (other !== cal && other.scope === cal.scope) other.default = false;
  const at = calendars.findIndex((c) => c.id === cal.id);
  if (at === -1) calendars.push(cal); else calendars[at] = cal;
  const moved = calRescheduleAssigned(cal);
  state.eng.cal = { ...calView(), scope: cal.scope, sel: cal.id };
  calDraft = null;
  saveEngView();
  rebuildModel();
  render();
  toast(t(L, d.mode === "add" ? "eng.calAdd" : "eng.calModify"),
    `${t(L, d.mode === "add" ? "eng.calCreated" : "eng.calSaved")}${moved ? ` ${t(L, "eng.calRecomputed", { n: fmtNum(L, moved) })}` : ""}`, "success");
}

function addCalDraftException() {
  const L = state.lang;
  if (!calDraft) return;
  calDraftSync();
  const f = readDialogFields();
  const iso = String(f.calExDate || "");
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso) || Number.isNaN(Date.parse(iso))) {
    toast(t(L, "eng.calExAdd"), t(L, "eng.calErrDate"), "warning");
    calDialogRender('[data-field="calExDate"]');
    return;
  }
  const type = EX_TYPES.includes(f.calExType) ? f.calExType : "nonwork";
  const hours = Number(f.calExHours);
  if (type === "custom" && !(Number.isFinite(hours) && hours > 0 && hours <= 24)) {
    toast(t(L, "eng.calExAdd"), t(L, "eng.calErrHours"), "warning");
    calDialogRender('[data-field="calExHours"]');
    return;
  }
  const ex = { id: exceptionIdOf(calDraft.cal), from: iso, to: iso, type };
  if (type === "custom") ex.hours = hours;
  calDraft.cal.exceptions = (calDraft.cal.exceptions || []).filter((x) => x.from !== iso || x.to !== iso).concat([ex]);
  calDialogRender('[data-action="cal-ex-add"]');
}

function removeCalDraftException(id) {
  if (!calDraft) return;
  calDraftSync();
  calDraft.cal.exceptions = (calDraft.cal.exceptions || []).filter((x) => x.id !== id);
  calDialogRender('[data-action="cal-ex-add"]');
}

/** Help p.163/165/169: deleting offers to move the assignments to a calendar you select. */
function calDeleteDialog(id) {
  const L = state.lang;
  const book = calBook();
  const cal = book.of(id) || calSelected();
  if (!cal) { toast(t(L, "eng.calDelete"), t(L, "eng.calCalendarMissing"), "warning"); return; }
  const assigned = book.assignmentsOf(cal.id);
  const usedBy = book.assignedResources(cal.id);
  const total = assigned.length + usedBy.length;
  const targets = book.scoped(cal.scope).filter((c) => c.id !== cal.id);
  openDialog({
    title: t(L, "eng.calDeleteTitle"),
    subtitle: `${tr(L, cal.name)} · ${calScopeLabel(cal.scope)} · ${t(L, "eng.sessionOnlyShort")}`,
    tone: "danger",
    iconName: "trash",
    autofocus: "cancel",
    body: `<p>${esc(t(L, "eng.calDeleteBody", { cal: tr(L, cal.name), n: fmtNum(L, total) }))}</p>
      ${usedBy.length ? `<div class="row row--wrap" style="gap:4px;margin-top:8px"><span class="caps-label">${esc(t(L, "eng.calDeleteUsedBy"))}</span>${usedBy.map((r) => `<span class="badge">${esc(r.id)}</span>`).join("")}</div>` : ""}
      ${total ? `<label class="field" style="margin-top:10px"><span class="field-label">${esc(t(L, "eng.calMoveTo"))}</span>
        <select class="select" data-field="calMoveTo"><option value="">${esc(t(L, "eng.calMoveDrop"))}</option>
        ${targets.map((c) => `<option value="${esc(c.id)}">${esc(tr(L, c.name))}</option>`).join("")}</select></label>` : ""}
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.calSessionNote"))}</span></div>`,
    confirmLabel: t(L, "eng.calDelete"),
    onConfirm: (data) => deleteCalendar(cal.id, data?.calMoveTo || ""),
  });
}

function deleteCalendar(id, moveTo) {
  const L = state.lang;
  const book = calBook();
  const cal = book.of(id);
  if (!cal) { toast(t(L, "eng.calDelete"), t(L, "eng.calCalendarMissing"), "warning"); return; }
  const target = moveTo ? book.of(moveTo) : null;
  if (moveTo && !target) { toast(t(L, "eng.calDelete"), t(L, "eng.calCalendarMissing"), "warning"); return; }
  pushUndo();
  const assigned = book.assignmentsOf(id);
  const usedBy = book.assignedResources(id);
  const total = assigned.length + usedBy.length;
  const at = calendars.findIndex((c) => c.id === id);
  if (at !== -1) calendars.splice(at, 1);
  let moved = 0;
  for (const a of assigned) {
    a.calendar = target ? target.id : null;
    if (calApplyDates(a)) moved += 1;
  }
  /* p.169 — a resource calendar assigned to resources moves those links too, otherwise the delete
     would leave the pool pointing at a record that no longer exists. */
  for (const r of usedBy) r.calendar = target ? target.id : null;
  state.eng.cal = { ...calView(), scope: cal.scope, sel: target ? target.id : null };
  saveEngView();
  rebuildModel();
  render();
  const note = !total ? "" : target
    ? ` ${t(L, "eng.calMoved", { n: fmtNum(L, total), cal: tr(L, target.name) })}`
    : ` ${t(L, "eng.calCleared", { n: fmtNum(L, total) })}`;
  toast(t(L, "eng.calDelete"),
    `${t(L, "eng.calDeleted")}${moved ? ` ${t(L, "eng.calRecomputed", { n: fmtNum(L, moved) })}` : ""}${note}`, "success");
}

/* ============================== Event wiring ============================== */

document.addEventListener("click", (e) => {
  const deviceBtn = e.target.closest("[data-device-btn]");
  if (deviceBtn) {
    state.device = deviceBtn.dataset.deviceBtn;
    writePrefs();
    render();
    return;
  }
  const menuIndex = e.target.closest("[data-menu-index]");
  if (menuIndex && menuState) {
    const item = menuState.items[Number(menuIndex.dataset.menuIndex)];
    const meta = menuState.meta;
    closeMenu();
    if (!item || item.disabled) return;
    if (meta.type === "activity") {
      if (item.action === "open") openActivity(meta.id);
      else if (item.action === "relationships") openActivity(meta.id, "relationships");
      else if (item.action === "codes") openActivity(meta.id, "codes");
      else if (item.action === "copyid") copyText(meta.id);
      else if (item.action === "copy" || item.action === "cut") {
        state.eng.checked = [meta.id];
        copySelection(item.action, "rows");
      } else if (item.action === "paste") {
        state.eng.checked = [meta.id];
        pasteClipboard();
      } else if (item.action === "delete") {
        state.eng.checked = [meta.id];
        deleteSelection();
      } else if (item.action === "delete-activity") deleteActivity(meta.id);
      else if (item.action === "duplicate") duplicateActivity(meta.id);
      else if (item.action === "baseline") blockedWrite("eng.setBaseline");
    } else if (meta.type === "node") {
      if (item.action === "toggle") toggleWbsBranch(meta.id);
      else if (item.action === "expandAll") setAllBranches(false);
      else if (item.action === "collapseAll") setAllBranches(true);
      else if (item.action === "activities") navigateTo("#/engineering/gantt");
      else if (item.action === "wbs-add") wbsDialog(null, meta.id);
      else if (item.action === "wbs-edit") wbsDialog(nodesById.get(meta.id));
      else if (item.action === "wbs-delete") deleteWbsNode(meta.id);
    }
    return;
  }
  const paletteHref = e.target.closest("[data-palette-href]");
  if (paletteHref) { closeDialog(); navigateTo(paletteHref.dataset.paletteHref); return; }
  const paletteActivity = e.target.closest("[data-palette-activity]");
  if (paletteActivity) { closeDialog(); openActivity(paletteActivity.dataset.paletteActivity); return; }

  const el = e.target.closest("[data-action]");
  /* Four tables select a row by clicking anywhere in it, and none of their rows carry a data-action of
     its own, so the whole-row hit is resolved here: a calendar row, then the three bound platform tables
     whose rows are marked `data-res` (map item 21), `data-act` (map item 22) and `data-wbs` (map item 23).
     A row button that does carry its own data-action wins, because `el` is set before this runs. */
  if (!el) {
    const calRow = e.target.closest("[data-cal]");
    if (calRow) { calSelectRow(calRow.dataset.id); return; }
    const resRow = e.target.closest("tr[data-res]");
    if (resRow) resSelectRow(resRow.dataset.id);
    else {
      const actRow = e.target.closest("tr[data-act]");
      if (actRow) actSelectRow(actRow.dataset.id);
      else {
        const wbsRow = e.target.closest("tr[data-wbs]");
        if (wbsRow) wbsSelectNode(wbsRow.dataset.id);
      }
    }
    return;
  }
  const action = el.dataset.action;

  switch (action) {
    case "dialog-cancel": closeDialog(); break;
    case "dialog-confirm": {
      const fn = dialogState?.onConfirm;
      const data = readDialogFields();
      closeDialog();
      if (fn) fn(data);
      break;
    }
    case "close-drawer":
    case "close-assistant": closeDrawers(); break;
    case "open-details": e.stopPropagation(); openActivity(el.dataset.id, el.dataset.tab); break;
    case "toggle-wbs": toggleWbsBranch(el.dataset.node); break;
    case "toggle-group-band": {
      pushUndo();
      const key = el.dataset.group;
      if (state.eng.groupCollapsed[key]) delete state.eng.groupCollapsed[key];
      else state.eng.groupCollapsed[key] = true;
      render();
      break;
    }
    case "expand-all": setAllBranches(false); break;
    case "collapse-all": setAllBranches(true); break;
    /* Both of these ask for the authored activity grid, which since map item 22 lives on the Gantt route;
       the Activities tab itself is the bound schedule and answers only with rows the platform served. */
    case "show-activities": navigateTo("#/engineering/gantt"); break;
    case "back-schedule": state.eng.view = "split"; navigateTo("#/engineering/gantt"); break;
    case "toggle-details": {
      state.eng.detailsOpen = !state.eng.detailsOpen;
      if (state.eng.detailsOpen) ensureDetailsSelection();
      /* The dock is the sample activity's details panel, and it is only mounted on the Gantt route;
         pressing the command from a bound tab therefore goes to the workspace it speaks about rather
         than toggling state that paints nothing (map item 22). */
      if (state.eng.detailsOpen && state.route.name === "engineering" && state.route.sub !== "gantt") {
        navigateTo("#/engineering/gantt");
        break;
      }
      render();
      if (state.eng.detailsOpen) focusDetailsToggle();
      break;
    }
    case "undo": undoEng(); break;
    case "redo": redoEng(); break;
    case "cut": copySelection("cut"); break;
    case "copy": copySelection("copy"); break;
    case "paste": pasteClipboard(); break;
    case "delete": deleteSelection(); break;
    case "toolbars": toolbarsDialog(); break;
    case "customize-bar": barSel = null; customizeBarDialog(); break;
    case "bar-pick": barSel = { id: el.dataset.cmd, where: el.dataset.where }; customizeBarDialog(`[data-cmd="${el.dataset.cmd}"][data-where="${el.dataset.where}"]`); break;
    case "bar-add": barShow(barSel && barSel.id, true); break;
    case "bar-remove": barShow(barSel && barSel.id, false); break;
    case "bar-move": barMove(barSel && barSel.id, Number(el.dataset.dir)); break;
    case "bar-reset": barReset(); break;
    case "toggle-toolbar": toggleToolbar(el.dataset.bar); break;
    case "activity-codes": activityCodesDialog(); break;
    case "udf": udfDialog(); break;
    case "bar-styles": barStylesDialog(); break;
    case "group-sort": groupSortDialog(); break;
    case "filters": filtersDialog(); break;
    case "add-relationship": addRelationshipDialog(); break;
    case "rel-add": addRelationshipDialog(el.dataset.dir, el.dataset.id); break;
    case "baselines": navigateTo("#/engineering/baselines"); break;
    case "relationships": navigateTo("#/engineering/relationships"); break;
    /* Calendars window: scope tabs, selection, month grid, authoring (Help p.159–170). */
    case "cal-scope": calSetScope(el.dataset.scope); break;
    case "cal-select": calSelectRow(el.dataset.id); break;
    case "cal-month": calShiftMonth(Number(el.dataset.dir)); break;
    case "cal-col": calToggleColumn(Number(el.dataset.dow)); break;
    case "cal-add": calDialog("add"); break;
    case "cal-modify": calDialog("edit", el.dataset.id); break;
    case "cal-delete": calDeleteDialog(el.dataset.id); break;
    case "cal-draft-day": {
      if (!calDraft) break;
      calDraftSync();
      const dow = Number(el.dataset.dow);
      calDraft.cal.workweek[dow] = !calDraft.cal.workweek[dow];
      calDialogRender(`[data-action="cal-draft-day"][data-dow="${dow}"]`);
      break;
    }
    case "cal-ex-add": addCalDraftException(); break;
    case "cal-ex-del": removeCalDraftException(el.dataset.ex); break;
    case "cal-goto-activity": calGotoActivity(el.dataset.id); break;
    case "cal-goto-resource": calGotoResource(el.dataset.id); break;
    /* Resources window: pool view, tabs, demand curve, authoring (Help p.170–186). */
    case "res-select": resSelectRow(el.dataset.id); break;
    case "res-mode": if (["hierarchy", "list"].includes(el.dataset.mode)) resSet({ mode: el.dataset.mode }); break;
    case "res-tab": if (RES_TABS.includes(el.dataset.tab)) resSet({ tab: el.dataset.tab }); break;
    /* Bound Activities tab: grouping, details tab. Selection is handled with the whole-row hit above. */
    case "act-mode": if (ACT_MODES.includes(el.dataset.mode)) actSet({ mode: el.dataset.mode }); break;
    case "act-tab": if (ACT_TABS.includes(el.dataset.tab)) actSet({ tab: el.dataset.tab }); break;
    /* Bound WBS tab: hierarchy or flat list. Node selection rides the whole-row hit above. */
    case "wbs-mode": if (WBS_MODES.includes(el.dataset.mode)) wbsSet({ mode: el.dataset.mode }); break;
    case "res-gran": if (RES_GRANS.includes(el.dataset.gran)) resSet({ gran: el.dataset.gran }); break;
    case "res-add": resDialog("add"); break;
    case "res-modify": resDialog("edit", el.dataset.id); break;
    case "res-delete": resDeleteDialog(el.dataset.id); break;
    case "res-rate-add": addResDraftRate(); break;
    case "res-rate-del": removeResDraftRate(Number(el.dataset.i)); break;
    case "res-goto-activity": resGotoActivity(el.dataset.id, el.dataset.ref); break;
    case "res-assign-add": resAssignDialog(el.dataset.id, el.dataset.kind || "resource"); break;
    case "res-assign-del": resRemoveDialog(el.dataset.id, el.dataset.ref, el.dataset.kind); break;
    case "set-baseline": blockedWrite("eng.setBaseline"); break;
    case "rel-remove": removeRelationship(el.dataset.from, el.dataset.to); break;
    case "assign":
    case "level":
    case "accounts":
    case "spotlight": demoFeature({ assign: "eng.resourcesTools", level: "eng.levelResources", accounts: "eng.costsTools", spotlight: "eng.progressTools" }[action]); break;
    /* The calendar commands open the Calendars window itself (Help p.161: Enterprise → Calendars). */
    case "add-calendar": navigateTo("#/engineering/calendars"); calDialog("add"); break;
    case "exceptions": navigateTo("#/engineering/calendars"); break;
    case "open-assistant": openAssistant(); break;
    case "open-assistant-page": overlay.assistant = false; navigateTo("#/assistant"); break;
    case "ai-compact": state.assistant.compact = !state.assistant.compact; render(); break;
    /* The authored "review scenario" / "dismiss" pair is gone: the prototype's proposal card was
       written copy, and a real proposal is decided through the platform's own approval routes,
       which this environment does not reach. */
    case "scenario-refresh":
      /* A re-read, not a recalculation: the screen repaints from whatever the
         scenario service answers now. */
      loadScenario({ force: true });
      break;
    case "scenario-create": {
      const L = state.lang;
      const field = $("#scn-reflection-name");
      const name = field ? String(field.value || "").trim() : "";
      if (!name) {
        /* Nothing is posted and no name is invented: the field carries the error. */
        if (field) {
          field.classList.add("input--error");
          field.focus();
        }
        break;
      }
      field.classList.remove("input--error");
      createReflection(name).then((result) => {
        /* A created reflection changes the list, the link state and the merge gate, so
           the whole environment is read again instead of being patched locally. A
           refusal keeps the answered code on screen and re-reads nothing. */
        if (result.ok) loadScenario({ force: true });
        else toast(t(L, "scn.createCard"), t(L, "scn.actionRefused", { code: result.error.code }), "warning");
      });
      break;
    }
    case "scenario-preview":
      previewMerge().then((result) => {
        if (!result.ok) {
          toast(t(state.lang, "scn.mergeCard"), t(state.lang, "scn.actionRefused", { code: result.error.code }), "warning");
        }
      });
      break;
    case "rep-refresh":
      /* A report is re-measured, never recomputed: the read model is asked again for the
         period that is selected, and the document repaints from whatever it answers. */
      loadReports({ force: true });
      break;
    case "rep-export": {
      /* The control is only reachable when the register states a definition, so what runs is
         the platform's own report run and what shows is its answer, refusal included. */
      const L = state.lang;
      const definition = reportsView().definitions[0];
      const catalogue = reportsView().catalogue;
      const format = catalogue && catalogue.formats.length ? catalogue.formats[0] : null;
      exportReport(definition ? definition.report_id || definition.id || null : null, format).then((result) => {
        if (!result.ok) {
          toast(t(L, "rep.definitionCard"), t(L, "rep.actionRefused", { code: result.error.code }), "warning");
        }
      });
      break;
    }
    case "rep-print":
      /* The browser's own sheet is the only output this screen claims: no report definition
         answers on this register, so nothing is generated in the page. */
      window.print();
      break;
    case "columns": columnDialog(); break;
    case "add-activity": addActivityDialog(); break;
    case "add-wbs": wbsDialog(null, null); break;
    case "select-activity":
      selectActivity(el.dataset.id);
      break;
    case "row-select": {
      e.stopPropagation();
      const id = el.dataset.id;
      state.eng.checked = el.checked
        ? [...new Set([...state.eng.checked, id])]
        : state.eng.checked.filter((x) => x !== id);
      render();
      break;
    }
    case "select-all": {
      const visible = shownActivities().map((a) => a.id);
      state.eng.checked = el.checked ? visible : [];
      $$('input[data-action="row-select"]').forEach((cb) => { cb.checked = el.checked; });
      break;
    }
    case "eng-status":
      pushUndo();
      state.eng.status = el.dataset.status;
      state.eng.criticalOnly = false;
      render();
      break;
    case "toggle-critical":
      pushUndo();
      state.eng.criticalOnly = !state.eng.criticalOnly;
      if (state.eng.criticalOnly) state.eng.status = "all";
      render();
      break;
    case "sort": {
      pushUndo();
      const key = el.dataset.key;
      if (state.eng.sort.key === key) state.eng.sort.dir *= -1;
      else state.eng.sort = { key, dir: 1 };
      render();
      break;
    }
    case "eng-view": {
      pushUndo();
      state.eng.view = el.dataset.view;
      /* The authored table and bars live on the Gantt route now that the Activities tab is the bound
         schedule (map item 22), so a view switch pulls the visitor onto that route from any other
         Engineering tab and repaints in place once they are on it. */
      if (state.route.name === "engineering" && state.route.sub !== "gantt") {
        keepEngView = true;
        navigateTo("#/engineering/gantt");
      } else {
        render();
      }
      break;
    }
    case "gantt-zoom":
      /* The segmented control picks the baseline scale, so it also clears any drag multiplier —
         the keyboard-reachable way back from a dragged timescale. */
      state.eng.zoom = el.dataset.zoom;
      state.eng.scale = 1;
      render();
      toast(t(state.lang, "gantt.zoom"), el.dataset.zoom === "week" ? (state.lang === "fa" ? "نمای هفتگی در محصول، روزها را نشان می‌دهد." : "Week zoom shows daily ticks in the product.") : (state.lang === "fa" ? "نمای ماهانه" : "Month timescale"), "info");
      break;
    case "density":
      state.density = el.dataset.density;
      writePrefs();
      render();
      toast(t(state.lang, "common.density"), t(state.lang, `common.${state.density}`));
      break;
    case "clear-filters":
      state.eng.filter = ""; state.eng.status = "all"; state.eng.criticalOnly = false; render();
      break;
    case "set-theme":
      state.theme = el.dataset.value;
      writePrefs();
      render();
      break;
    case "set-lang":
      state.lang = el.dataset.value;
      writePrefs();
      closeDialog();
      render();
      break;
    case "detail-tab":
      state.eng.detailTab = el.dataset.tab;
      render();
      setTimeout(() => $(`#details-panel [data-tab="${state.eng.detailTab}"], .drawer [data-tab="${state.eng.detailTab}"]`)?.focus(), 10);
      break;
    case "open-project": {
      const code = el.dataset.code;
      if (code === "PRJ-2401") navigateTo("#/engineering/activities");
      else toast(t(state.lang, "common.project"), t(state.lang, "ent.onlyDemo"), "info");
      break;
    }
    /* A real register row opens that project in the live workspace. The identity
       document writes no product preference: the project travels in the address,
       which is the form the workspace reads at bootstrap, and the bridge owns the
       only copy of that address shape. */
    case "open-live-project": {
      const code = el.dataset.code;
      const ctx = typeof window !== "undefined" ? window.__CUBI_IDENTITY__ : null;
      const href = ctx && typeof ctx.projectHref === "function"
        ? ctx.projectHref(code)
        : `/app?view=live&project=${encodeURIComponent(code)}`;
      window.location.assign(href);
      break;
    }
    case "source-retry":
      /* The frame that refused belongs to the environment on screen, so the retry
         re-reads that environment and nothing else. */
      if (state.route.name === "scenario") loadScenario({ force: true });
      else if (state.route.name === "reports") loadReports({ force: true });
      else if (state.route.name === "assistant") loadAssistant({ force: true });
      else if (state.route.name === "workbench") loadWorkbench({ force: true });
      else if (state.route.name === "engineering" && state.route.sub === "resources") loadResources({ force: true });
      else if (state.route.name === "engineering" && state.route.sub === "activities") loadActivities({ force: true });
      else if (state.route.name === "engineering" && state.route.sub === "wbs") loadWbs({ force: true });
      else loadEnterprise({ force: true });
      /* The provider card is its own read on the assistant screen; a retry re-asks the status
         route so a gateway that was refused, and a gateway merely offline, print their own truth. */
      if (state.route.name === "assistant") loadProviderStatus({ force: true });
      break;
    case "open-reports": navigateTo("#/reports"); break;
    case "open-resources": navigateTo("#/engineering/resources"); break;
    case "ai-question": {
      /* The words on this button are a served option of a served question, so the screen hands
         them to the composer and lets the visitor send them; nothing is submitted here. */
      const input = $('[data-role="ai-input"]');
      if (input) { input.value = el.dataset.text || ""; input.focus(); }
      break;
    }
    case "ai-retry": {
      /* Only the turn route refused, so only the turn is asked again — and it is asked with the
         sentence the visitor last sent, which the resolver still holds. */
      const view = assistantView();
      const last = view && view.asked;
      if (last) askAssistant(last, { lang: state.lang });
      else loadAssistant({ force: true });
      break;
    }
    case "ai-clear": clearAssistantThread(); break;
    case "provider-mode": setProviderMode(el.dataset.mode); break;
    case "provider-reload": loadProviderStatus({ force: true }); break;
    case "export": toastFor("export"); break;
    case "demo-toast": toastFor(el.dataset.msg || "preference"); break;
    case "demo-dialog": {
      const L = state.lang;
      openDialog({
        title: t(L, "sys.demoDialogTitle"),
        body: `<p>${esc(t(L, "sys.demoDialogBody"))}</p>
          <ul class="consequence-list">
            <li>${icon("check")}<span>${esc(t(L, "rep.footnote2"))}</span></li>
            <li>${icon("lock")}<span>${esc(t(L, "common.demoOnly"))}</span></li>
          </ul>`,
        iconName: "alert",
        tone: "dialog__icon--warning",
        confirmLabel: t(L, "common.confirm"),
        onConfirm: () => toast(t(L, "common.readOnly"), t(L, "common.demoOnly"), "warning"),
      });
      break;
    }
    case "demo-menu": {
      const r = el.getBoundingClientRect();
      openMenu(r.left, r.bottom + 4, [
        { label: t(state.lang, "eng.openDetails"), icon: "external" },
        { label: t(state.lang, "eng.addSuccessor"), icon: "plus", disabled: true, title: t(state.lang, "eng.editDisabled") },
        { sep: true },
        { label: t(state.lang, "common.delete"), icon: "close", disabled: true, title: t(state.lang, "eng.deleteBlocked") },
      ]);
      break;
    }
    case "context-menu": {
      const r = el.getBoundingClientRect();
      selectActivity(el.dataset.id);
      activityMenu(r.left, r.bottom + 4, el.dataset.id);
      break;
    }
    case "resize-start": break;
    case "toggle-column": {
      state.eng.columns[el.dataset.col] = el.checked;
      render();
      break;
    }
    case "toggle-setting": {
      const key = el.dataset.setting;
      if (key === "motion") state.settings.motion = el.checked;
      else state.settings[key] = el.checked;
      if (key === "motion") writePrefs();
      render();
      break;
    }
    case "scroll-to": {
      const target = document.getElementById(el.dataset.target);
      target?.scrollIntoView({ behavior: state.settings.motion ? "auto" : "smooth", block: "start" });
      break;
    }
    default: break;
  }
});

document.addEventListener("change", (e) => {
  const el = e.target;
  if (el.matches('[data-action="eng-group"]')) {
    pushUndo();
    state.eng.group = el.value;
    state.eng.groupLevels = el.value === "none" ? ["none"] : [el.value];
    state.eng.groupCollapsed = {};
    render();
  } else if (el.matches('[data-action="rel-type"]')) {
    updateRelationship(el.dataset.from, el.dataset.to, { type: el.value });
    toast(t(state.lang, "eng.tabRelationships"), t(state.lang, "eng.relUpdated"), "info");
  } else if (el.matches('[data-action="rel-lag"]')) {
    const lag = lagValue(el.value);
    if (lag === null) {
      /* Reject rather than clamp: the stored value is re-rendered so the field cannot keep an
         out-of-range number that the logic never received. */
      render();
      toast(t(state.lang, "eng.tabRelationships"), t(state.lang, "eng.lagInvalid"), "warning");
    } else {
      updateRelationship(el.dataset.from, el.dataset.to, { lag });
      toast(t(state.lang, "eng.tabRelationships"), t(state.lang, "eng.relUpdated"), "info");
    }
  } else if (el.matches('[data-action="rel-cal"]')) {
    updateRelationship(el.dataset.from, el.dataset.to, { cal: el.value === "24h" ? "24h" : "project" });
    toast(t(state.lang, "eng.tabRelationships"), t(state.lang, "eng.relUpdated"), "info");
  } else if (el.matches('[data-action="cal-assign-activity"]')) {
    assignActivityCalendar(el.dataset.id, el.value);
  } else if (el.matches('[data-action="res-assign-field"]')) {
    updateResAssignRow(el);
  } else if (el.matches('[data-field="resNote"]')) {
    /* p.177 — Enter comments about resources: the note is stored on the resource in the language
       being edited, on the same session-only write contract as the rest of the pool. */
    const res = resources.find((r) => r.id === (el.dataset.resId || resView().sel));
    if (!res) { render(); toast(t(state.lang, "eng.resModify"), t(state.lang, "eng.resMissing"), "warning"); return; }
    pushUndo();
    res.note = { ...(res.note || {}), [state.lang]: el.value };
    render();
    toast(t(state.lang, "eng.resNotes"), t(state.lang, "eng.resNoteSaved", { id: res.id }), "success");
  } else if (el.matches('[data-action="edit-activity"]')) {
    const err = editActivity(el.dataset.id, { [el.dataset.field]: el.value });
    if (err) { render(); toast(t(state.lang, "eng.activityEditor"), err, "warning"); }
  } else if (el.matches('[data-action="rel-filter"]')) {
    state.eng.relTypeFilter = el.value;
    render();
  } else if (el.matches('[data-action="set-meta"]')) {
    pushUndo();
    state.eng.meta[el.dataset.id] = { ...(state.eng.meta[el.dataset.id] || {}), [el.dataset.field]: el.value };
    render();
  } else if (el.matches('[data-action="set-meta-text"]')) {
    pushUndo();
    state.eng.meta[el.dataset.id] = { ...(state.eng.meta[el.dataset.id] || {}), [el.dataset.field]: el.value.trim() };
    render();
  } else if (el.matches('[data-action="rep-period"]')) {
    /* Choosing a period is a new measurement, not a filter: the read model states earned
       value only at the date it is given, so the screen asks it again. */
    selectReportsPeriod(el.value || null);
  } else if (el.matches('[data-action="wb-group"]')) {
    /* The one write this environment offers, and it is the route the pulse already reads: the
       resolver posts the key, then re-asks every read, because a group changes what the register
       answers rather than only what is filtered out of a list the page already holds. */
    selectPortfolioGroup(el.value || null);
  } else if (el.matches('[data-action="provider-model"]')) {
    /* The choice travels with the next sentence; the route remembers it then. */
    setProviderModel(el.value || "");
  } else if (el.matches('[data-action="ent-group"]')) {
    /* Pure re-scope: the group and its rows are what the platform already answered,
       so switching it issues no new read and no write. */
    state.enterprise.group = el.value;
    render();
  } else if (el.matches('[data-action="bar-text"]') || el.matches('[data-action="bar-lock"]')) {
    /* The customiser applies every choice as it is made, so these two ticks are not batched until
       Apply: the dialog rebuilds itself on Add/Remove/Move, and a batched value would vanish with it. */
    if (el.matches('[data-action="bar-text"]')) state.cmdBar.text = el.checked; else state.cmdBar.locked = el.checked;
    barWrite();
    customizeBarDialog(`[data-action="${el.dataset.action}"]`);
  } else if (el.matches("#lang-select")) {
    state.lang = el.value;
    writePrefs();
    render();
  } else if (el.matches("#context-select")) {
    const map = { workbench: "#/workbench", engineering: "#/engineering/activities", enterprise: "#/enterprise", scenario: "#/scenario", reports: "#/reports", ai: "#/assistant" };
    navigateTo(map[el.value] || "#/workbench");
  } else if (el.matches("#theme-toggle")) {
    // handled as button
  }
});

document.addEventListener("input", (e) => {
  const el = e.target;
  if (el.matches('[data-role="eng-search"]')) {
    state.eng.filter = el.value;
    restoreFocus = true;
    render();
  } else if (el.matches('[data-field="resFilter"]')) {
    /* Pool filter (Help p.172): match on ID or name, hierarchy kept around the hits. */
    resView().filter = el.value;
    saveEngView();
    restoreFocus = true;
    render();
  } else if (el.matches('[data-field="actFilter"]')) {
    /* Schedule filter (map item 22): narrows the rows the read answered, and asks the server nothing. */
    actView().filter = el.value;
    saveEngView();
    restoreFocus = true;
    render();
  } else if (el.matches('[data-field="wbsFilter"]')) {
    /* Hierarchy filter (map item 23): narrows the nodes the read answered, in the order it answered them,
       and asks the server nothing. */
    wbsUi().filter = el.value;
    saveEngView();
    restoreFocus = true;
    render();
  } else if (el.matches("#palette-input")) {
    const q = el.value.trim().toLowerCase();
    $$("#palette-list [data-search]").forEach((item) => {
      item.style.display = !q || item.dataset.search.includes(q) ? "" : "none";
    });
  }
});

document.addEventListener("submit", (e) => {
  const form = e.target.closest('[data-action="ai-submit"]');
  if (!form) return;
  e.preventDefault();
  const input = $('[data-role="ai-input"]');
  const value = input?.value.trim();
  if (!value) { input?.focus(); return; }
  input.value = "";
  /* The sentence goes to the two routes that answer sentences; the repaint comes from the
     resolver's own publish, so the screen never shows an answer it has not received. */
  askAssistant(value, { lang: state.lang });
  setTimeout(() => { const th = $("#ai-thread"); if (th) th.scrollTop = 0; }, 30);
});

/* The model composer submits to the provider gateway alone — the native assistant keeps its own
   composer above, and one sentence is never sent to two intelligence channels at once. */
document.addEventListener("submit", (e) => {
  const form = e.target.closest('[data-action="provider-submit"]');
  if (!form) return;
  e.preventDefault();
  const input = $('[data-role="provider-input"]');
  const value = input?.value.trim();
  if (!value) { input?.focus(); return; }
  input.value = "";
  askProvider(value, { lang: state.lang });
});

document.addEventListener("contextmenu", (e) => {
  const row = e.target.closest("[data-ctx-activity]");
  if (row) {
    e.preventDefault();
    const id = row.dataset.ctxActivity;
    state.eng.selectedId = id;
    render();
    activityMenu(e.clientX, e.clientY, id);
    return;
  }
  const wbs = e.target.closest("[data-ctx-node]");
  if (wbs) {
    e.preventDefault();
    nodeMenu(e.clientX, e.clientY, wbs.dataset.ctxNode);
  }
});

document.addEventListener("keydown", (e) => {
  const tag = document.activeElement?.tagName;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    openPalette();
    return;
  }
  if (e.key === "Escape") {
    if (dialogState) { closeDialog(); return; }
    if (menuState) { closeMenu(); return; }
    if (overlay.assistant) { closeDrawers(); return; }
    if (state.route.name === "engineering" && state.eng.detailsOpen && state.device !== "desktop") { closeDetails(); return; }
  }
  if (state.route.name === "engineering" && !dialogState && !menuState && !["INPUT", "TEXTAREA", "SELECT"].includes(tag)) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && e.shiftKey) { e.preventDefault(); redoEng(); return; }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") { e.preventDefault(); undoEng(); return; }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") { e.preventDefault(); redoEng(); return; }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "c") { e.preventDefault(); copySelection("copy"); return; }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "x") { e.preventDefault(); copySelection("cut"); return; }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "v") { e.preventDefault(); pasteClipboard(); return; }
    if (e.key === "Delete") { e.preventDefault(); deleteSelection(); return; }
  }
  if (e.key === "Tab" && dialogState) {
    const focusables = $$('.dialog button, .dialog input, .dialog select, .dialog textarea').filter((el) => !el.disabled);
    if (!focusables.length) return;
    const first = focusables[0]; const last = focusables[focusables.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
  if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(tag)) {
    const search = $('[data-role="eng-search"]');
    if (search) { e.preventDefault(); search.focus(); }
  }
});

/* ============================== Topbar controls ============================== */

$("#theme-toggle")?.addEventListener("click", () => {
  state.theme = state.theme === "light" ? "dark" : "light";
  writePrefs();
  render();
});
$("#assistant-launch")?.addEventListener("click", openAssistant);
$("#search-trigger")?.addEventListener("click", openPalette);
/* The chip is the shell's own surface, so it carries no identity in the static document: the
   `data-actor` slots are painted from the actor the platform named, and a refusal paints the
   route's own code rather than a person. The dialog below reads the same object, so the chip and
   the sheet it opens can never disagree about who is signed in. */
function actorValue(value) {
  return value == null || value === "" ? "—" : String(value);
}

function paintActorChip() {
  const chip = $("#user-chip");
  if (!chip) return null;
  const actor = identityActorState();
  const name = chip.querySelector('[data-actor="name"]');
  const role = chip.querySelector('[data-actor="role"]');
  const initials = chip.querySelector('[data-actor="initials"]');
  if (name) name.textContent = actor.displayName || "";
  if (role) role.textContent = actor.roles.length ? actor.roles.join(" · ") : (actor.code || "");
  if (initials) initials.textContent = actor.initials || "";
  chip.dataset.actorStatus = actor.status;
  if (actor.status === "ready" && actor.displayName) chip.setAttribute("aria-label", actor.displayName);
  return actor;
}

$("#user-chip")?.addEventListener("click", () => {
  const L = state.lang;
  const actor = identityActorState();
  const roles = actor.roles.length ? actor.roles.join(" · ") : t(L, "common.none");
  const nameRoute = actor.nameSource === "enterprise-users" ? "/api/enterprise/users" : "/api/session";
  openDialog({
    title: actor.displayName || t(L, "common.account"),
    subtitle: actor.status === "blocked" ? actor.code : roles,
    iconName: "user",
    body: `<div class="stack" style="gap:8px">
      <div class="row" style="justify-content:space-between"><span>${esc(t(L, "common.account"))}</span><strong>${esc(actorValue(actor.userId))}</strong></div>
      <div class="row" style="justify-content:space-between"><span>${esc(t(L, "common.tenant"))}</span><strong>${esc(actorValue(actor.tenantId))}</strong></div>
      <div class="row" style="justify-content:space-between"><span>${esc(t(L, "common.roles"))}</span><strong>${esc(roles)}</strong></div>
      <hr class="divider" />
      <p class="field-hint">${esc(t(L, "common.identityNote"))} ${esc(nameRoute)}</p>
      <p class="field-hint">${esc(t(L, "login.note"))}</p>
      <button class="btn btn--sm" type="button" disabled>${esc(t(L, "common.locked"))}</button>
    </div>`,
    confirmLabel: t(L, "common.close"),
    onConfirm: closeDialog,
  });
});
$("#mobile-menu")?.addEventListener("click", () => {
  const L = state.lang;
  const moreViews = ["wbs", "gantt", "resources", "costs", "progress", "calendars", "settings", "system"];
  const links = PALETTE_ITEMS.filter(([id]) => moreViews.includes(id))
    .map(([, key, href, ic]) => `<a class="menu__item" href="${href}" style="text-decoration:none">${icon(ic, "icon-sm")}<span>${esc(t(L, key))}</span></a>`).join("");
  openDialog({
    title: t(L, "common.more"),
    iconName: "grid",
    hideCancel: true,
    body: `<div class="stack">
      <div class="caps-label">${esc(t(L, "common.language"))}</div>
      <div class="row" style="gap:6px" role="group" aria-label="${esc(t(L, "common.language"))}">
        <button class="btn btn--sm ${state.lang === "en" ? "btn--primary" : ""}" type="button" data-action="set-lang" data-value="en" aria-pressed="${state.lang === "en"}">English</button>
        <button class="btn btn--sm ${state.lang === "fa" ? "btn--primary" : ""}" type="button" data-action="set-lang" data-value="fa" aria-pressed="${state.lang === "fa"}">فارسی</button>
      </div>
      <div class="caps-label" style="margin-top:10px">${esc(t(L, "common.moreViews"))}</div>
      ${links}
    </div>`,
    confirmLabel: t(L, "common.close"),
    onConfirm: closeDialog,
  });
});

function copyText(text, silent = false) {
  const done = () => { if (!silent) toastFor("copied"); };
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(fallback);
  } else fallback();
  function fallback() {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch { /* noop */ }
    ta.remove();
    done();
  }
}

/* ============================== Boot ============================== */

/* Every bound environment reads the platform with the visitor's own session, so a load
   starts when its screen is entered rather than at document boot: entering the workbench
   spends only the register, portfolio, context and risk reads that screen prints, and
   opening any other environment spends nothing for the screens it did not enter.
   One load per environment per document; the retry and re-read buttons force a fresh one. */
function ensureEnvironmentData() {
  const name = state.route.name;
  if (name === "enterprise" && enterpriseState().status === "idle") loadEnterprise();
  if (name === "scenario" && scenarioState().status === "idle") loadScenario();
  if (name === "reports" && reportsState().status === "idle") loadReports();
  if (name === "assistant" && assistantState().status === "idle") loadAssistant();
  if (name === "assistant" && providerState().status === "idle") loadProviderStatus();
  if (name === "workbench" && workbenchState().status === "idle") loadWorkbench();
  /* The Engineering environment is sample; its Resources, Activities and WBS tabs are the three bound
     surfaces inside it (map items 21, 22 and 23), so a read starts when one of those tabs is entered and no
     other Engineering tab spends a request. The Activities tab spends four GETs on the schedule family and
     the WBS tab two on the hierarchy and its activity counts. */
  if (name === "engineering" && state.route.sub === "resources" && resourcesState().status === "idle") loadResources();
  if (name === "engineering" && state.route.sub === "activities" && activitiesState().status === "idle") loadActivities();
  if (name === "engineering" && state.route.sub === "wbs" && wbsState().status === "idle") loadWbs();
}

state.route = routeFromHash();
syncViewForRoute();

if (params.get("drawer")) {
  const id = params.get("drawer");
  state.eng.selectedId = id;
  overlay.activity = id;
}

/* Every dataset change repaints: a skeleton becomes the answered table, and a
   refusal becomes the server's own code. No timer or polling is involved. */
onModelChange(() => render());

window.addEventListener("hashchange", () => {
  screenOverride = false;
  state.route = routeFromHash();
  syncViewForRoute();
  closeDialog();
  closeMenu();
  ensureEnvironmentData();
  render();
});

if (!location.hash && !params.get("screen")) {
  history.replaceState(null, "", "#/workbench");
}

ensureEnvironmentData();
render();

/* The chip is the shell's surface rather than a screen's, so its read runs at document boot —
   before any environment is entered — and paints the slots the static markup leaves empty. */
loadIdentityActor().then(paintActorChip);
