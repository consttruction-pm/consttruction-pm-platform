/* ==========================================================================
   CUBI prototype — Engineering workspace
   Professional scheduling surface: WBS tree, shared grid/Gantt model,
   command bar, docked details and relationship editing.
   ========================================================================== */

import { t, tr, fmtNum, fmtDate, fmtDateShort, money, pct, workingDaysBetween } from "./i18n.js";
import { project, activities, activityDetails, activityCodeSets, udfDefs, baselines, wbsNodes, calendars } from "./data.js";
import { buildRows, nodeStats, nodesById, nodePath, metaValue, rowsToActivities, hasActiveFilter, topNodes, nodeChildren } from "./eng-model.js";
import { esc, icon, statusBadge, renderResources, renderActivities, renderCosts, renderProgress, renderCalendars, renderEngReports, resBook } from "./screens-core.js";
import { RES_TYPE_LABEL, RATE_TYPES, RATE_SOURCES } from "./resources.js";
import { activitiesState, activitiesView } from "./source.js";
import { lineChart } from "./charts.js";
import { computeSchedule, logicReport, workdaysBetween } from "./cpm.js";
import { calendarBook, CAL_SCOPES } from "./calendars.js";

const ENG_TABS = [
  ["wbs", "eng.tabWbs", "layers"],
  ["activities", "eng.tabActivities", "table"],
  ["gantt", "eng.tabGantt", "gantt"],
  ["resources", "eng.tabResources", "users"],
  ["costs", "eng.tabCosts", "coins"],
  ["progress", "eng.tabProgress", "chart"],
  ["baselines", "eng.tabBaselines", "flag"],
  ["calendars", "eng.tabCalendars", "calendar"],
  ["relationships", "eng.tabRelationships", "network"],
  ["reports", "eng.tabReports", "doc"],
];

const dayMs = 86400000;
const G_START = Date.parse("2026-09-01T00:00:00Z");
const G_END = Date.parse("2027-07-31T00:00:00Z");
const G_DAYS = (G_END - G_START) / dayMs;
const G_W = 980;
const GX = (iso) => ((Date.parse(`${iso}T00:00:00Z`) - G_START) / dayMs) / G_DAYS * G_W;
const DAY_W = G_W / G_DAYS;

const meta = (state, id) => state.eng.meta[id] || {};
const nodeCode = (node) => node?.code || "";
const isDesktop = (state) => state.device === "desktop";

/* ============================== Shell ============================== */

export function renderEngineering(state, sub = "activities") {
  const L = state.lang;
  const askAi = `<button class="btn btn--sm btn--primary" type="button" data-action="open-assistant">${icon("spark", "icon-xs")}<span>${esc(t(L, "eng.askAi"))}</span></button>`;
  const view = sub === "gantt" ? "gantt" : sub === "wbs" ? "wbs" : state.eng.view;
  /* The dock and the mobile drawer both speak about a sample activity by id, so they belong to the sample
     workspace only. The bound Activities tab carries its own details card (map item 22); a second panel
     naming `A100` beside served rows would be the prototype talking over the platform. */
  const docked = sub === "gantt" && state.eng.detailsOpen && isDesktop(state);
  const mobileDetails = sub !== "activities" && state.device !== "desktop" && state.eng.detailsOpen && state.eng.selectedId;

  let body;
  if (sub === "wbs") body = renderWbsExplorer(state);
  else if (sub === "activities") body = renderActivities(state);
  else if (sub === "gantt") body = renderScheduleWorkspace(state, view);
  else if (sub === "resources") body = `<div class="eng-sub">${legacyBar(state, sub)}${renderResources(state)}</div>`;
  else if (sub === "costs") body = `<div class="eng-sub">${legacyBar(state, sub)}${renderCosts(state)}</div>`;
  else if (sub === "progress") body = `<div class="eng-sub">${legacyBar(state, sub)}${renderProgress(state)}</div>`;
  else if (sub === "calendars") body = `<div class="eng-sub">${legacyBar(state, sub)}${renderCalendars(state)}</div>`;
  else if (sub === "baselines") body = renderBaselines(state);
  else if (sub === "relationships") body = renderRelationshipsPage(state);
  else if (sub === "reports") body = `<div class="eng-sub">${legacyBar(state, sub)}${renderEngReports(state)}</div>`;
  else body = renderScheduleWorkspace(state, view);

  return `<div class="eng">
    <header class="eng-head">
      <div class="eng-head__row">
        <div>
          <div class="breadcrumb"><a href="#/workbench">${esc(t(L, "eng.breadcrumb"))}</a>${icon("chevron-right")}<a href="#/engineering/activities">${esc(t(L, "eng.projects"))}</a>${icon("chevron-right")}<span>${project.id}</span></div>
          <div class="eng-project">
            <h1>${esc(tr(L, project.name))}</h1>
            <span class="badge badge--info">${esc(t(L, "status.inControl"))}</span>
          </div>
          <div class="eng-project__meta">
            <span>${esc(t(L, "eng.contract"))}: ${project.contract}</span><span class="dot-sep"></span>
            <span>${esc(t(L, "eng.baseline"))}: ${esc(tr(L, project.baseline))}</span><span class="dot-sep"></span>
            <span>${esc(t(L, "eng.dataDate"))}: ${esc(fmtDate(L, project.dataDate))}</span><span class="dot-sep"></span>
            <span>${esc(t(L, "eng.currency"))}: EUR</span>
          </div>
        </div>
        <div class="eng-head__actions">
          <button class="layout-chip" type="button" data-action="toolbars" aria-haspopup="dialog" title="${esc(t(L, "eng.toolbarsNote"))}">${icon("layers", "icon-xs")}${esc(t(L, "eng.toolbars"))}</button>
          <button class="layout-chip" type="button" data-action="demo-toast" data-msg="layout">${icon("layers", "icon-xs")}${esc(t(L, "eng.layout"))}: ${esc(tr(L, project.layout))}${icon("chevron-down", "icon-xs")}</button>
          <button class="btn btn--ghost btn--sm" type="button" data-action="demo-toast" data-msg="share">${icon("external", "icon-xs")}<span>${esc(t(L, "eng.share"))}</span></button>
          ${askAi}
        </div>
      </div>
      <nav class="eng-nav" aria-label="Engineering workspace">
        ${ENG_TABS.map(([key, label, ic]) => {
          /* The activities chip counts what the schedule read answered, not what the sample module
             authored: while the read has not answered, the tab shows no number rather than seventeen. */
          const actCount = key !== "activities" ? null
            : activitiesState().status === "ready" ? (((activitiesView() || {}).rows) || []).length : null;
          const chip = actCount != null ? `<span class="count">${fmtNum(L, actCount)}</span>`
            : key === "activities" ? "" : key === "relationships" ? `<span class="count">${fmtNum(L, state.eng.links.length)}</span>` : "";
          const href = key === "reports" ? "#/engineering/reports" : `#/engineering/${key}`;
          return `<a href="${href}" ${sub === key ? 'aria-current="page"' : ""}>${icon(ic, "icon-xs")}${esc(t(L, label))}${chip}</a>`;
        }).join("")}
      </nav>
    </header>
    ${renderCommandBar(state, sub, view)}
    <div class="eng-workspace">
      ${docked ? `<div class="eng-dock is-open" id="eng-dock" style="--details-w:${state.eng.detailsWidth}px">
        <div class="eng-dock__main">${body}</div>
        <div class="details-resizer" data-action="details-resize" role="separator" aria-orientation="vertical" aria-label="${esc(t(L, "eng.resizeDetails"))}" tabindex="0"></div>
        ${renderDetailsPanel(state, state.eng.selectedId)}
      </div>` : body}
    </div>
    ${mobileDetails ? renderActivityDrawer(state, state.eng.selectedId) : ""}
  </div>`;
}

function legacyBar(state, sub) {
  const L = state.lang;
  const items = {
    resources: [["assign", "eng.resourcesTools", "users"], ["level", "eng.levelResources", "chart"], ["export", "common.export", "download"]],
    costs: [["accounts", "eng.costsTools", "coins"], ["export", "common.export", "download"]],
    progress: [["spotlight", "eng.progressTools", "clock"], ["export", "common.export", "download"]],
    calendars: [["add-calendar", "eng.addCalendar", "plus"], ["exceptions", "eng.calendarsTools", "calendar"]],
    reports: [["print", "common.print", "doc"], ["export", "common.export", "download"]],
  }[sub] || [];
  return `<div class="cmdbar cmdbar--sub" role="toolbar" aria-label="${esc(t(L, "eng.commandBar"))}">
    <span class="cmdbar__view">${esc(t(L, `eng.tab${sub[0].toUpperCase()}${sub.slice(1)}`))}</span>
    ${items.map(([action, key, ic]) => `<button class="cmd-btn" type="button" data-action="${action}" aria-label="${esc(t(L, key))}">${icon(ic, "icon-xs")}<span>${esc(t(L, key))}</span></button>`).join("")}
  </div>`;
}

/* ============================== Command bar ============================== */

const CMD = (state, { id, action, key, ic, pressed, disabled, title, data = "" }) => {
  const L = state.lang;
  const text = cmdBar(state).text;
  return `<button class="cmd-btn${text ? "" : " cmd-btn--icon"}" type="button" data-action="${action}" data-cmd="${id || action}" ${data} ${pressed != null ? `aria-pressed="${pressed}"` : ""} ${disabled ? "disabled" : ""} ${title ? `title="${esc(title)}"` : ""} aria-label="${esc(t(L, key))}">${icon(ic, "icon-xs")}${text ? `<span>${esc(t(L, key))}</span>` : ""}</button>`;
};

/* P6 edits its own bars through Tools ▸ Customize ▸ Toolbars: which commands sit on the bar, in
   which order, whether they carry a text label, and a lock on their position. The registry below is
   the single source for all of that — the bar renders from it and the Customize dialog edits it, so
   the two can never disagree. Choices are stored as a preference on this device, the way the
   product keeps them in the user's preference file, and a reset returns the shipped bar. */
export const cmdBar = (state) => (state.cmdBar && typeof state.cmdBar === "object" ? state.cmdBar : { text: true, hidden: [], order: [], locked: false });

export function cmdbarRegistry(state, sub, view) {
  const schedule = ["activities", "gantt", "wbs"].includes(sub);
  const edit = [
    { id: "undo", group: "common.edit", label: "eng.undo", action: "undo", ic: "history" },
    { id: "redo", group: "common.edit", label: "eng.redo", action: "redo", ic: "redo" },
    { id: "cut", group: "common.edit", label: "eng.cut", action: "cut", ic: "cut" },
    { id: "copy", group: "common.edit", label: "eng.copy", action: "copy", ic: "cite" },
    { id: "paste", group: "common.edit", label: "eng.paste", action: "paste", ic: "paste", args: (s) => ({ title: t(s.lang, "eng.pasteSession") }) },
    { id: "delete", group: "common.edit", label: "eng.delete", action: "delete", ic: "trash", args: (s) => ({ title: t(s.lang, "eng.deleteSession") }) },
  ];
  const viewGroup = schedule
    ? [
      { id: "eng-view-table", group: "eng.commandView", label: "eng.viewTable", action: "eng-view", ic: "table", args: () => ({ pressed: view === "table" || view === "wbs", data: 'data-view="table"' }) },
      { id: "eng-view-split", group: "eng.commandView", label: "eng.viewSplit", action: "eng-view", ic: "split", args: () => ({ pressed: view === "split", data: 'data-view="split"' }) },
      { id: "eng-view-gantt", group: "eng.commandView", label: "eng.viewGantt", action: "eng-view", ic: "gantt", args: () => ({ pressed: view === "gantt", data: 'data-view="gantt"' }) },
      { id: "toggle-details", group: "eng.commandView", label: (s) => (s.eng.detailsOpen ? "eng.hideDetails" : "eng.showDetails"), action: "toggle-details", ic: "panel", args: (s) => ({ pressed: s.eng.detailsOpen }) },
      { id: "toolbars", group: "eng.commandView", label: "eng.toolbars", action: "toolbars", ic: "layers" },
      { id: "customize-bar", group: "eng.commandView", label: "eng.customizeBar", action: "customize-bar", ic: "gear" },
    ]
    : [
      { id: "back-schedule", group: "eng.commandView", label: "eng.tabActivities", action: "back-schedule", ic: "table" },
      { id: "baselines", group: "eng.commandView", label: "eng.tabBaselines", action: "baselines", ic: "flag" },
      { id: "relationships", group: "eng.commandView", label: "eng.tabRelationships", action: "relationships", ic: "network" },
      { id: "toolbars", group: "eng.commandView", label: "eng.toolbars", action: "toolbars", ic: "layers" },
      { id: "customize-bar", group: "eng.commandView", label: "eng.customizeBar", action: "customize-bar", ic: "gear" },
    ];
  if (!schedule) {
    return [...edit, ...viewGroup,
      { id: "activity-codes", group: "eng.commandData", label: "eng.activityCodes", action: "activity-codes", ic: "tag" },
      { id: "udf", group: "eng.commandData", label: "eng.udf", action: "udf", ic: "grid" },
      { id: "add-activity", group: "eng.commandData", label: "eng.addActivity", action: "add-activity", ic: "plus" },
    ];
  }
  return [...edit, ...viewGroup,
    { id: "activity-codes", group: "eng.commandData", label: "eng.activityCodes", action: "activity-codes", ic: "tag" },
    { id: "udf", group: "eng.commandData", label: "eng.udf", action: "udf", ic: "grid" },
    { id: "baselines", group: "eng.commandData", label: "eng.tabBaselines", action: "baselines", ic: "flag" },
    { id: "relationships", group: "eng.commandData", label: "eng.tabRelationships", action: "relationships", ic: "network" },
    { id: "bar-styles", group: "eng.commandFormat", label: "eng.barStyles", action: "bar-styles", ic: "palette" },
    { id: "group-sort", group: "eng.commandFormat", label: "eng.groupAndSort", action: "group-sort", ic: "filter" },
    { id: "columns", group: "eng.commandFormat", label: "common.columns", action: "columns", ic: "columns" },
    { id: "filters", group: "eng.commandFormat", label: "eng.filters", action: "filters", ic: "filter" },
    { id: "expand-all", group: "eng.commandSchedule", label: "eng.expandAll", action: "expand-all", ic: "expand" },
    { id: "collapse-all", group: "eng.commandSchedule", label: "eng.collapseAll", action: "collapse-all", ic: "collapse" },
    { id: "add-activity", group: "eng.commandSchedule", label: "eng.addActivity", action: "add-activity", ic: "plus" },
    { id: "ask-ai", group: "eng.commandSchedule", label: "eng.askAi", ic: "spark", html: (s) => `<button class="btn btn--sm btn--primary cmd-add" type="button" data-action="open-assistant" data-cmd="ask-ai" aria-label="${esc(t(s.lang, "eng.askAi"))}">${icon("spark", "icon-xs")}${cmdBar(s).text ? `<span>${esc(t(s.lang, "eng.askAi"))}</span>` : ""}</button>` },
  ];
}

/* The label a command shows in the bar and in the Customize dialog — one resolver, so a command can
   never be named differently in the two places. */
export const cmdbarLabel = (state, c) => t(state.lang, typeof c.label === "function" ? c.label(state) : c.label);

function barButton(state, c) {
  if (c.html) return c.html(state);
  return CMD(state, { id: c.id, action: c.action, key: typeof c.label === "function" ? c.label(state) : c.label, ic: c.ic, ...(c.args ? c.args(state) : {}) });
}

/* Effective bar order: the saved sequence when the user has moved something, otherwise the shipped
   declaration order. Moves are materialised into the full id list so the index is always defined. */
export function cmdbarOrder(state, list) {
  const saved = Array.isArray(cmdBar(state).order) ? cmdBar(state).order : [];
  const index = (id) => { const i = saved.indexOf(id); return i < 0 ? 1e3 : i; };
  return list.filter((c) => !(cmdBar(state).hidden || []).includes(c.id))
    .slice()
    .sort((a, b) => index(a.id) - index(b.id));
}

function renderCommandBar(state, sub, view) {
  const L = state.lang;
  const tb = state.eng.toolbars || { command: true, filter: true, view: true };
  /* The filter strip narrows the authored rows by their sample status, so it belongs to the routes that
     still paint them: since map item 22 the Activities tab answers from the schedule read and shows none
     of those rows, and a chip that filters nothing is a control that lies. */
  const sampleSurface = ["gantt", "wbs"].includes(sub);
  if (!tb.command) return tb.filter && sampleSurface ? renderScheduleToolbar(state) : "";
  const list = cmdbarOrder(state, cmdbarRegistry(state, sub, view));
  const groups = [];
  for (const c of list) {
    let g = groups.find((x) => x.key === c.group);
    if (!g) { g = { key: c.group, items: [] }; groups.push(g); }
    g.items.push(c);
  }
  return `<div class="cmdbar" role="toolbar" aria-label="${esc(t(L, "eng.commandBar"))}">
    ${groups.map((g) => `<div class="cmdbar__group">
      <span class="cmdbar__label">${esc(t(L, g.key))}</span>
      ${g.items.map((c) => barButton(state, c)).join("")}
    </div>`).join("")}
  </div>
  ${sampleSurface && tb.filter ? renderScheduleToolbar(state) : ""}`;
}

function renderScheduleToolbar(state) {
  const L = state.lang;
  const s = state.eng;
  const chips = [
    ["all", "eng.filterAll"],
    ["active", "eng.filterActive"],
    ["critical", "eng.filterCritical"],
    ["complete", "eng.filterComplete"],
  ];
  return `<div class="eng-tools" role="toolbar" aria-label="${esc(t(L, "eng.filters"))}">
    <div class="search-input">
      ${icon("search", "icon-sm")}
      <label class="sr-only" for="eng-search">${esc(t(L, "common.searchActivities"))}</label>
      <input class="input" id="eng-search" data-role="eng-search" data-action="eng-search" type="search" placeholder="${esc(t(L, "common.searchActivities"))}" value="${esc(s.filter)}" autocomplete="off" />
    </div>
    <div class="toolbar__group" role="group" aria-label="${esc(t(L, "common.filter"))}">
      ${chips.map(([key, label]) => `<button class="chip" type="button" data-action="eng-status" data-status="${key}" aria-pressed="${s.status === key}">${esc(t(L, label))}</button>`).join("")}
      ${s.filter || s.status !== "all" || s.criticalOnly || s.codeFilter !== "all" ? `<button class="btn btn--ghost btn--sm" type="button" data-action="clear-filters">${icon("close", "icon-xs")}${esc(t(L, "common.clear"))}</button>` : ""}
    </div>
    <span class="eng-tools__count caps-label">${esc(t(L, "common.showing"))} ${fmtNum(L, rowsToActivities(buildRows(state).rows).length)} ${esc(t(L, "common.rows"))} ${esc(t(L, "eng.filteredFrom", { n: activities.length }))} · ${fmtNum(L, activities.length)} ${esc(t(L, "eng.tabActivities"))}</span>
    <div class="toolbar__spacer"></div>
    <label class="sr-only" for="group-by">${esc(t(L, "eng.groupBy"))}</label>
    <select class="select eng-tools__group" id="group-by" data-action="eng-group" aria-label="${esc(t(L, "eng.groupBy"))}">
      <option value="wbs" ${s.groupLevels[0] === "wbs" ? "selected" : ""}>${esc(t(L, "eng.groupBy"))}: WBS</option>
      <option value="status" ${s.groupLevels[0] === "status" ? "selected" : ""}>${esc(t(L, "eng.groupBy"))}: ${esc(t(L, "common.status"))}</option>
      <option value="discipline" ${s.groupLevels[0] === "discipline" ? "selected" : ""}>${esc(t(L, "eng.groupBy"))}: ${esc(t(L, "eng.barStyleCode"))}</option>
      <option value="none" ${s.groupLevels[0] === "none" ? "selected" : ""}>${esc(t(L, "eng.groupBy"))}: ${esc(t(L, "eng.noGrouping"))}</option>
    </select>
    <button class="btn btn--sm eng-tools__columns" type="button" data-action="columns">${icon("columns", "icon-xs")}<span>${esc(t(L, "common.columns"))}</span></button>
    <div class="segmented eng-tools__density" role="group" aria-label="${esc(t(L, "common.density"))}">
      ${["compact", "standard", "comfortable"].map((d) => `<button type="button" data-action="density" data-density="${d}" aria-pressed="${state.density === d}" title="${esc(t(L, `common.${d}`))}">${esc(t(L, `common.${d}`))}</button>`).join("")}
    </div>
    <button class="btn btn--sm btn--primary eng-tools__add" type="button" data-action="add-activity">${icon("plus", "icon-xs")}<span>${esc(t(L, "eng.addActivity"))}</span></button>
  </div>`;
}

/* ============================== WBS explorer ============================== */

function renderWbsExplorer(state) {
  const L = state.lang;
  const local = { ...state, eng: { ...state.eng, groupLevels: ["wbs"] } };
  const { rows } = buildRows(local);
  const wbsRows = rows.filter((r) => r.type === "wbs");
  /* Same card as the Activities workspace: the explorer is the WBS half of that model, so a phone
     gets the identical hierarchy card instead of an 820px table squeezed into 430px. */
  const mobile = state.device === "mobile";
  return `<div class="eng-wbs-page">
    <div class="eng-wbs-head">
      <div>
        <div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabWbs"))}</div>
        <h2 class="eng-wbs-title">${esc(t(L, "eng.wbsExplorer"))}</h2>
        <p class="eng-wbs-sub">${esc(t(L, "eng.wbsExplorerSub"))}</p>
      </div>
      <div class="row">
        <button class="btn btn--sm" type="button" data-action="expand-all">${icon("expand", "icon-xs")}${esc(t(L, "eng.expandAll"))}</button>
        <button class="btn btn--sm" type="button" data-action="collapse-all">${icon("collapse", "icon-xs")}${esc(t(L, "eng.collapseAll"))}</button>
        <button class="btn btn--sm" type="button" data-action="add-wbs">${icon("branch", "icon-xs")}${esc(t(L, "eng.addWbs"))}</button>
        <button class="btn btn--sm btn--primary" type="button" data-action="show-activities">${icon("table", "icon-xs")}${esc(t(L, "eng.tabActivities"))}</button>
      </div>
    </div>
    ${mobile
      ? `<div class="m-act-list wbs-cards">${wbsRows.map((r) => wbsCard(state, r)).join("")}</div>`
      : `<div class="dt-wrap wbs-wrap">
      <table class="dt wbs-table" aria-label="${esc(t(L, "eng.wbsExplorer"))}">
        <caption class="sr-only">${esc(t(L, "eng.demoTitle"))} — WBS</caption>
        <thead><tr>
          <th style="width:34px"></th>
          <th>${esc(t(L, "eng.wbsCode"))}</th>
          <th>${esc(t(L, "eng.wbsNode"))}</th>
          <th class="num">${esc(t(L, "common.activities"))}</th>
          <th class="num">${esc(t(L, "common.start"))}</th>
          <th class="num">${esc(t(L, "common.finish"))}</th>
          <th class="num">${esc(t(L, "common.pctComplete"))}</th>
          <th class="num">${esc(t(L, "common.cost"))}</th>
          <th>${esc(t(L, "common.status"))}</th>
        </tr></thead>
        <tbody>${wbsRows.map((r) => wbsNodeRow(state, r, false)).join("")}</tbody>
      </table>
    </div>`}
    <div class="context-note" style="margin:10px 14px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.demoData"))} · ${esc(t(L, "eng.hierarchy"))}</span></div>
  </div>`;
}

function wbsNodeRow(state, r, compact) {
  const L = state.lang;
  const node = r.node;
  const stats = r.stats;
  return `<tr class="row-wbs wbs-level-${Math.min(r.level, 2)} ${r.collapsed ? "is-collapsed" : ""}" data-action="toggle-wbs" data-node="${node.id}" data-ctx-node="${node.id}" aria-expanded="${!r.collapsed}">
    <td class="wbs-caret-cell"><button class="wbs-caret" type="button" data-action="toggle-wbs" data-node="${node.id}" aria-label="${esc(r.collapsed ? t(L, "eng.expand") : t(L, "eng.collapse"))} ${esc(tr(L, node.name))}" aria-expanded="${!r.collapsed}">${icon(r.collapsed ? "chevron-right" : "chevron-down", "icon-xs icon-directional")}</button></td>
    <td><span class="pkg-code">${esc(node.code)}</span></td>
    <td><span class="wbs-name" style="padding-inline-start:${r.level * 16}px">${esc(tr(L, node.name))}</span> <span class="badge badge--outline">${fmtNum(L, r.count)}</span></td>
    <td class="num">${fmtNum(L, stats.count)}</td>
    <td class="num">${stats.start ? esc(fmtDateShort(L, stats.start)) : "—"}</td>
    <td class="num">${stats.finish ? esc(fmtDateShort(L, stats.finish)) : "—"}</td>
    <td class="num"><span class="pct-cell"><span>${pct(L, stats.pct)}</span><span class="mini-bar"><span style="width:${stats.pct}%"></span></span></span></td>
    <td class="num">${esc(money(L, stats.cost, { compact: true }))}</td>
    <td>${statusBadge(L, stats.status)}</td>
  </tr>`;
}

/* ============================== Schedule workspace ============================== */

function sessionChip(state, L) {
  const n = Object.values(state.eng.edits || {}).reduce((sum, row) => sum + Object.keys(row).length, 0);
  if (!n) return "";
  return `<span class="session-chip" data-role="session-chip">${icon("info", "icon-xs")}<span>${esc(t(L, "eng.sessionEdits", { n }))}</span><button class="linklike" type="button" data-action="undo">${esc(t(L, "eng.undo"))}</button></span>`;
}

function renderScheduleWorkspace(state, view) {
  const L = state.lang;
  const table = state.device === "mobile" ? renderMobileRows(state) : renderGrid(state, { compact: view !== "table" });
  const gantt = renderGantt(state);
  const head = `<div class="eng-viewbar">
    <div class="segmented" role="group" aria-label="${esc(t(L, "eng.commandView"))}">
      <button type="button" data-action="eng-view" data-view="table" aria-pressed="${view === "table"}">${icon("table", "icon-xs")}${esc(t(L, "eng.viewTable"))}</button>
      <button type="button" data-action="eng-view" data-view="split" aria-pressed="${view === "split"}">${icon("split", "icon-xs")}${esc(t(L, "eng.viewSplit"))}</button>
      <button type="button" data-action="eng-view" data-view="gantt" aria-pressed="${view === "gantt"}">${icon("gantt", "icon-xs")}${esc(t(L, "eng.viewGantt"))}</button>
    </div>
    <span class="caps-label">${esc(t(L, "common.showing"))} ${fmtNum(L, rowsToActivities(buildRows(state).rows).length)} ${esc(t(L, "common.rows"))} · ${fmtNum(L, visibleLinkCount(state))} ${esc(t(L, "eng.tabRelationships"))}</span>
    ${sessionChip(state, L)}
    <div class="spacer"></div>
    ${view !== "table" ? `<span class="view-timescale"><span class="caps-label">${esc(t(L, "gantt.zoom"))}</span>
    <div class="segmented" role="group" aria-label="${esc(t(L, "gantt.zoom"))}">
      <button type="button" data-action="gantt-zoom" data-zoom="month" aria-pressed="${state.eng.zoom === "month"}">${esc(t(L, "gantt.month"))}</button>
      <button type="button" data-action="gantt-zoom" data-zoom="week" aria-pressed="${state.eng.zoom === "week"}">${esc(t(L, "gantt.week"))}</button>
    </div></span>` : ""}
    <button class="btn btn--sm" type="button" data-action="toggle-details">${icon("panel", "icon-xs")}<span>${esc(t(L, "eng.details"))}</span></button>
  </div>`;
  const bar = (state.eng.toolbars || {}).view === false ? sessionChip(state, L) : head;

  return `${bar}
    <div class="split ${view === "table" ? "split--table-only" : ""} ${view === "gantt" ? "split--gantt-only" : ""}" id="eng-split">
      <div class="split__pane split__pane--left" data-pane="left" tabindex="0" aria-label="${esc(t(L, "common.activityName"))}">${table}</div>
      <div class="split__resizer" data-action="resize-start" role="separator" aria-orientation="vertical" aria-label="Resize panes" tabindex="0"></div>
      <div class="split__pane split__pane--gantt" data-pane="gantt" tabindex="0" aria-label="Gantt chart">${gantt}${ganttLegend(state)}</div>
    </div>`;
}

function visibleLinkCount(state) {
  const { rows } = buildRows(state);
  const ids = new Set(rowsToActivities(rows).map((a) => a.id));
  return state.eng.links.filter((l) => ids.has(l.from) && ids.has(l.to)).length;
}

function sortHeader(state, key, label, extra = "") {
  const active = state.eng.sort.key === key;
  return `<th class="${extra}" data-sortable data-action="sort" data-key="${key}" aria-sort="${active ? (state.eng.sort.dir === 1 ? "ascending" : "descending") : "none"}"><span class="th-inner">${esc(label)}<span class="sort-ind" aria-hidden="true">${active ? (state.eng.sort.dir === 1 ? "▲" : "▼") : "↕"}</span></span></th>`;
}

function renderGrid(state, { compact = false } = {}) {
  const L = state.lang;
  const { rows } = buildRows(state);
  const col = state.eng.columns;
  if (!rows.length) return emptyState(state);
  const body = rows.map((r) => {
    if (r.type === "wbs") return wbsGridRow(state, r, compact);
    if (r.type === "group") return groupRow(state, r);
    return activityRow(state, r.activity, { compact, level: r.level });
  }).join("");
  return `<div class="dt-wrap">
    <table class="dt dt--eng" aria-label="${esc(t(L, "common.activityName"))}">
      <caption class="sr-only">${esc(t(L, "eng.demoTitle"))} — ${esc(t(L, "common.activityName"))}</caption>
      <thead><tr>
        <th class="cell-sel"><input type="checkbox" aria-label="${esc(t(L, "common.selectAll"))}" data-action="select-all" /></th>
        ${sortHeader(state, "id", t(L, "common.activityId"))}
        ${sortHeader(state, "name", t(L, "common.activityName"))}
        ${col.wbs && !compact ? `<th class="center">${esc(t(L, "common.wbs"))}</th>` : ""}
        ${sortHeader(state, "duration", t(L, "common.duration"), "num")}
        <th class="num">${esc(t(L, "common.start"))}</th>
        ${sortHeader(state, "finish", t(L, "common.finish"), "num")}
        ${col.pct ? sortHeader(state, "pct", t(L, "common.pctComplete"), "num") : ""}
        ${sortHeader(state, "float", t(L, "common.float"), "num")}
        ${col.baseline && !compact ? `<th class="num">${esc(t(L, "common.baseline"))}</th>` : ""}
        ${col.cost && !compact ? sortHeader(state, "cost", t(L, "common.cost"), "num") : ""}
        ${col.code && !compact ? `<th>${esc(t(L, "eng.activityCodes"))}</th>` : ""}
        ${col.udf && !compact ? `<th>UDF</th>` : ""}
        ${col.status && !compact ? `<th>${esc(t(L, "common.status"))}</th>` : ""}
        <th class="center" style="width:58px"><span class="sr-only">${esc(t(L, "common.actions"))}</span></th>
      </tr></thead>
      <tbody>${body}</tbody>
    </table>
  </div>`;
}

function wbsGridRow(state, r, compact) {
  const L = state.lang;
  const col = state.eng.columns;
  const node = r.node;
  const stats = r.stats;
  const indent = r.level * 16;
  return `<tr class="row-wbs wbs-level-${Math.min(r.level, 2)} ${r.collapsed ? "is-collapsed" : ""}" data-node="${node.id}" data-ctx-node="${node.id}" aria-expanded="${!r.collapsed}">
    <td class="cell-sel"><button class="wbs-caret" type="button" data-action="toggle-wbs" data-node="${node.id}" aria-label="${esc(r.collapsed ? t(L, "eng.expand") : t(L, "eng.collapse"))} ${esc(tr(L, node.name))}" aria-expanded="${!r.collapsed}">${icon(r.collapsed ? "chevron-right" : "chevron-down", "icon-xs icon-directional")}</button></td>
    <td><span class="pkg-code">${esc(node.code)}</span></td>
    <td class="wbs-name-cell"><span class="wbs-name" style="padding-inline-start:${indent}px">${esc(tr(L, node.name))}</span> <span class="badge badge--outline">${fmtNum(L, r.count)}/${fmtNum(L, r.total)}</span></td>
    ${col.wbs && !compact ? `<td class="tertiary">${esc(node.code.split("-")[0])}</td>` : ""}
    <td class="num">${stats.duration ? `${fmtNum(L, stats.duration)} ${L === "fa" ? "روز" : "d"}` : "—"}</td>
    <td class="num">${stats.start ? esc(fmtDateShort(L, stats.start)) : "—"}</td>
    <td class="num">${stats.finish ? esc(fmtDateShort(L, stats.finish)) : "—"}</td>
    ${col.pct ? `<td class="num"><span class="pct-cell"><span>${pct(L, stats.pct)}</span><span class="mini-bar"><span style="width:${stats.pct}%"></span></span></span></td>` : ""}
    <td class="num">—</td>
    ${col.baseline && !compact ? `<td class="num">${stats.baselineFinish ? esc(fmtDateShort(L, stats.baselineFinish)) : "—"}</td>` : ""}
    ${col.cost && !compact ? `<td class="num">${esc(money(L, stats.cost, { compact: true }))}</td>` : ""}
    ${col.code && !compact ? `<td></td>` : ""}
    ${col.udf && !compact ? `<td></td>` : ""}
    ${col.status && !compact ? `<td>${statusBadge(L, stats.status)}</td>` : ""}
    <td></td>
  </tr>`;
}

function groupRow(state, r) {
  const L = state.lang;
  return `<tr class="row-group" data-group-key="${esc(r.key)}">
    <td class="cell-sel"><button class="wbs-caret" type="button" data-action="toggle-group-band" data-group="${esc(r.key)}" aria-expanded="${!r.collapsed}" aria-label="${esc(r.collapsed ? t(L, "eng.expand") : t(L, "eng.collapse"))}">${icon(r.collapsed ? "chevron-right" : "chevron-down", "icon-xs icon-directional")}</button></td>
    <td colspan="20"><span class="group-name" style="padding-inline-start:${r.level * 16}px">${esc(tr(L, r.label))}</span> <span class="badge badge--outline">${fmtNum(L, r.count)}</span></td>
  </tr>`;
}

function activityRow(state, a, { compact = false, level = 1 } = {}) {
  const L = state.lang;
  const selected = state.eng.selectedId === a.id;
  const col = state.eng.columns;
  const m = meta(state, a.id);
  const node = nodesById.get(a.node);
  const checked = state.eng.checked.includes(a.id);
  const ed = (state.eng.edits || {})[a.id] || {};
  const edCls = (field) => (ed[field] ? " cell-edited" : "");
  const cut = (state.eng.clipMarked || []).includes(a.id) ? " is-cut" : "";
  return `<tr class="${selected ? "is-selected" : ""} ${a.critical ? "is-critical" : ""}${cut} row-activity" data-action="select-activity" data-id="${a.id}" data-ctx-activity="${a.id}" aria-selected="${selected}">
    <td class="cell-sel"><input type="checkbox" aria-label="${esc(t(L, "common.selectAll"))} ${a.id}" data-action="row-select" data-id="${a.id}" ${checked ? "checked" : ""} /></td>
    <td><span class="id">${a.id}</span></td>
    <td class="${edCls("name").trim()}" style="max-width:260px"><span class="act-name" style="padding-inline-start:${level * 16}px">
      <button type="button" class="linklike" data-action="open-details" data-id="${a.id}" data-tab="general">${esc(tr(L, a.name))}</button>
    </span></td>
    ${col.wbs && !compact ? `<td class="tertiary mono">${esc(node?.code || a.wbs)}</td>` : ""}
    <td class="num">${a.kind === "milestone" ? "0" : `${fmtNum(L, a.duration)} ${L === "fa" ? "روز" : "d"}`}</td>
    <td class="num">${esc(fmtDateShort(L, a.start))}</td>
    <td class="num">${esc(fmtDateShort(L, a.finish))}</td>
    ${col.pct ? `<td class="num${edCls("pct")}"><span class="pct-cell"><span>${pct(L, a.pct)}</span><span class="mini-bar"><span style="width:${a.pct}%"></span></span></span></td>` : ""}
    <td class="num ${a.float === 0 ? "float-zero" : ""}">${a.kind === "milestone" ? "0" : fmtNum(L, a.float)}${a.critical ? " " + icon("alert", "icon-xs") : ""}</td>
    ${col.baseline && !compact ? `<td class="num">${esc(fmtDateShort(L, a.baselineFinish))}</td>` : ""}
    ${col.cost && !compact ? `<td class="num${edCls("cost")}">${esc(money(L, a.cost, { compact: true }))}</td>` : ""}
    ${col.code && !compact ? `<td><span class="code-chip">${esc(m.discipline || "—")}</span></td>` : ""}
    ${col.udf && !compact ? `<td class="mono">${esc(m.zone || "—")}</td>` : ""}
    ${col.status && !compact ? `<td>${statusBadge(L, a.status)}</td>` : ""}
    <td class="row-actions">
      <button type="button" class="row-icon" data-action="open-details" data-id="${a.id}" data-tab="relationships" title="${esc(t(L, "eng.tabRelationships"))}" aria-label="${esc(t(L, "eng.tabRelationships"))}">${icon("network", "icon-xs")}</button>
      <button type="button" class="row-icon" data-action="context-menu" data-id="${a.id}" aria-label="${esc(t(L, "common.more"))}">${icon("more", "icon-xs")}</button>
    </td>
  </tr>`;
}

function emptyState(state) {
  const L = state.lang;
  return `<div class="dt-wrap"><div class="state-box">
    <span class="state-box__icon">${icon("search", "icon-lg")}</span>
    <h3>${esc(t(L, "common.noResults"))}</h3>
    <p>${esc(t(L, "common.noResultsDesc"))}</p>
    <button class="btn btn--sm" type="button" data-action="clear-filters">${esc(t(L, "common.clear"))}</button>
  </div></div>`;
}

/* ============================== Mobile grid ============================== */

function wbsCard(state, r) {
  const L = state.lang;
  const indent = Math.min(r.level, 3) * 12;
  return `<button class="m-wbs m-wbs--l${Math.min(r.level, 2)}" type="button" data-action="toggle-wbs" data-node="${r.node.id}" aria-expanded="${!r.collapsed}" style="margin-inline-start:${indent}px;width:calc(100% - ${indent}px)">
    <span class="m-wbs__top"><span class="m-wbs__code mono">${icon(r.collapsed ? "chevron-right" : "chevron-down", "icon-xs icon-directional")} ${esc(r.node.code)}</span><span class="m-wbs__count">${fmtNum(L, r.count)}/${fmtNum(L, r.total)}</span></span>
    <span class="m-wbs__name">${esc(tr(L, r.node.name))}</span>
    <span class="m-wbs__meta">${esc(fmtDateShort(L, r.stats.start))} → ${esc(fmtDateShort(L, r.stats.finish))} · ${pct(L, r.stats.pct)} · ${esc(money(L, r.stats.cost, { compact: true }))}</span>
  </button>`;
}

function renderMobileRows(state) {
  const L = state.lang;
  const { rows } = buildRows(state);
  if (!rows.length) return emptyState(state);
  const cards = [];
  for (const r of rows) {
    if (r.type === "wbs") {
      cards.push(wbsCard(state, r));
    } else if (r.type === "group") {
      const indent = r.level * 12;
      cards.push(`<button class="m-wbs m-wbs--group" type="button" data-action="toggle-group-band" data-group="${esc(r.key)}" aria-expanded="${!r.collapsed}" style="margin-inline-start:${indent}px;width:calc(100% - ${indent}px)">
        <span class="m-wbs__top"><span class="m-wbs__code">${esc(r.field)}</span><span class="m-wbs__count">${fmtNum(L, r.count)}</span></span>
        <span class="m-wbs__name">${esc(tr(L, r.label))}</span>
      </button>`);
    } else {
      const a = r.activity;
      const indent = Math.min(r.level, 3) * 10;
      cards.push(`<button class="m-act ${a.critical ? "m-act--critical" : ""}" type="button" data-action="open-details" data-id="${a.id}" style="margin-inline-start:${indent}px;width:calc(100% - ${indent}px)">
        <span class="m-act__top"><span class="m-act__id mono">${a.id}</span><span class="m-act__badges">${statusBadge(L, a.status)}${a.critical ? `<span class="badge badge--danger">${esc(t(L, "common.critical"))}</span>` : ""}</span></span>
        <span class="m-act__name">${esc(tr(L, a.name))}</span>
        <span class="m-act__meta">${esc(fmtDateShort(L, a.start))} → ${esc(fmtDateShort(L, a.finish))} · ${fmtNum(L, a.duration)} ${L === "fa" ? "روز" : "d"} · ${pct(L, a.pct)}</span>
      </button>`);
    }
  }
  return `<div class="m-act-list">${cards.join("")}</div>`;
}

/* ============================== Gantt ============================== */

function ganttLegend(state) {
  const L = state.lang;
  if (state.eng.showLegend === false) return "";
  return `<div class="gantt-legend" aria-label="Gantt legend">
    <span class="legend-item"><span class="legend-swatch legend-swatch--summary"></span>${esc(t(L, "eng.wbsSummaryBar"))}</span>
    <span class="legend-item"><span class="legend-swatch legend-swatch--bar"></span>${esc(t(L, "eng.activityBar"))}</span>
    <span class="legend-item"><span class="legend-swatch legend-swatch--critical"></span>${esc(t(L, "gantt.criticalPath"))}</span>
    <span class="legend-item"><span class="legend-swatch legend-swatch--baseline"></span>${esc(t(L, "gantt.baselineBar"))}</span>
    <span class="legend-item"><span class="legend-swatch legend-swatch--milestone"></span>${esc(t(L, "common.milestone"))}</span>
    <span class="legend-item"><span class="legend-swatch legend-swatch--nonwork"></span>${esc(t(L, "eng.nonWork"))}</span>
    <span class="spacer"></span>
    <span>${icon("info", "icon-xs")} ${esc(t(L, "gantt.relationships"))}: FS / SS / FF / SF</span>
  </div>`;
}

function barClass(state, a) {
  const style = state.eng.barStyle;
  if (style === "critical") return a.critical ? "bar--critical" : "bar--normal";
  if (style === "wbs" || style === "code") {
    const d = meta(state, a.id).discipline || "other";
    return `bar--code-${String(d).toLowerCase()}`;
  }
  return `bar--status-${a.status}`;
}

function renderGantt(state) {
  const L = state.lang;
  /* Month/Week pick the baseline; dragging the minor time unit multiplies it, which is how the
     Help describes expanding and contracting a timescaled layout's visible area (p.327). */
  const zoomScale = (state.eng.zoom === "week" ? 1.55 : 1) * (Number.isFinite(state.eng.scale) ? state.eng.scale : 1);
  const wide = state.eng.view === "gantt";
  const baseW = wide
    ? Math.max(980, Math.min(2200, (typeof window !== "undefined" ? window.innerWidth - 420 : 1100)))
    : G_W;
  const W = Math.round(baseW * zoomScale);
  const gx = (iso) => (GX(iso) / G_W) * baseW * zoomScale;
  const dayW = (DAY_W / G_W) * baseW * zoomScale;
  const { rows } = buildRows(state);
  const rowH = { comfortable: 44, standard: 36, compact: 29 }[state.density] || 29;

  const months = [];
  const cursor = new Date(Date.UTC(2026, 8, 1));
  const end = new Date(Date.UTC(2027, 6, 31));
  while (cursor < end) {
    const mStart = new Date(cursor);
    const next = new Date(Date.UTC(mStart.getUTCFullYear(), mStart.getUTCMonth() + 1, 1));
    const iso = mStart.toISOString().slice(0, 10);
    months.push({
      label: new Intl.DateTimeFormat(L === "fa" ? "fa-IR-u-ca-gregory" : "en-GB", { month: "short", timeZone: "UTC" }).format(mStart),
      year: mStart.getUTCFullYear(),
      left: gx(iso),
      width: gx(next.toISOString().slice(0, 10)) - gx(iso),
    });
    cursor.setUTCMonth(cursor.getUTCMonth() + 1);
  }
  const ticks = [];
  const tickStep = state.eng.zoom === "week" ? 7 : 14;
  for (let d = tickStep; d < G_DAYS; d += tickStep) {
    const date = new Date(G_START + d * dayMs);
    ticks.push({ left: (d / G_DAYS) * W, label: new Intl.DateTimeFormat(L === "fa" ? "fa-IR-u-ca-gregory" : "en-GB", { day: "numeric", timeZone: "UTC" }).format(date) });
  }

  const indexOf = new Map();
  rows.forEach((r, i) => { if (r.type === "activity") indexOf.set(r.activity.id, i); });
  const selectedIndex = indexOf.get(state.eng.selectedId) ?? -1;

  let nonwork = "";
  if (state.eng.showNonWork) {
    for (let d = 0; d < G_DAYS; d += 1) {
      const date = new Date(G_START + d * dayMs);
      const wd = date.getUTCDay();
      if (wd === 0 || wd === 6) {
        const left = (d / G_DAYS) * W;
        nonwork += `<span class="gantt__nonwork" style="left:${left}px;width:${W / G_DAYS}px"></span>`;
      }
    }
  }

  let bars = "";
  rows.forEach((r, i) => {
    const top = i * rowH;
    if (r.type === "wbs") {
      const st = r.stats;
      if (!st.start) return;
      const x = gx(st.start);
      const w = Math.max(6, gx(st.finish) + dayW - x);
      bars += `<div class="gantt-bar gantt-bar--summary gantt-bar--level-${Math.min(r.level, 2)} ${r.collapsed ? "is-collapsed-bar" : ""}" style="left:${x}px;width:${w}px;top:${top + (rowH - 7) / 2}px" title="${esc(tr(L, r.node.name))} · ${esc(fmtDate(L, st.start))} → ${esc(fmtDate(L, st.finish))} · ${pct(L, st.pct)}"></div>`;
      return;
    }
    if (r.type === "group") return;
    const a = r.activity;
    const x = gx(a.start);
    const w = Math.max(4, gx(a.finish) + dayW - x);
    const y = top;
    if (a.kind === "milestone") {
      bars += `<div class="gantt-milestone ${a.critical ? "is-critical-m" : ""}" style="left:${x - 5}px;top:${y + (rowH - 11) / 2}px" role="img" aria-label="${esc(tr(L, a.name))} ${esc(fmtDate(L, a.finish))}"></div>`;
      if (state.eng.selectedId === a.id) bars += `<div class="gantt-bar__label" style="left:${x + 9}px;top:${y + rowH / 2 - 6}px">${esc(tr(L, a.name))}</div>`;
    } else {
      const sel = state.eng.selectedId === a.id;
      bars += `<div class="gantt-bar ${barClass(state, a)} ${a.critical ? "is-critical" : ""} ${sel ? "is-selected" : ""}" style="left:${x}px;width:${w}px;top:${y + (rowH - 12) / 2}px" data-action="open-details" data-id="${a.id}" title="${esc(tr(L, a.name))} · ${a.id} · ${esc(fmtDate(L, a.start))} → ${esc(fmtDate(L, a.finish))} · ${pct(L, a.pct)}" tabindex="0" role="button" aria-label="${esc(tr(L, a.name))}">
        <span class="gantt-bar__pct" style="width:${w * a.pct / 100}px"></span>
        ${wide && sel ? `<span class="gantt-bar__label">${esc(a.id)} · ${esc(tr(L, a.name))}</span>` : ""}
      </div>`;
      bars += `<div class="gantt-baseline" style="left:${gx(a.start)}px;width:${Math.max(4, gx(a.baselineFinish) + dayW - gx(a.start))}px;top:${y + (rowH - 4) / 2 + 10}px" title="${esc(t(L, "common.baseline"))}: ${esc(fmtDate(L, a.baselineFinish))}"></div>`;
    }
  });

  let linkPaths = "";
  let linkLabels = "";
  if (state.eng.showLinks) {
    for (const lk of state.eng.links) {
      const fi = indexOf.get(lk.from); const ti = indexOf.get(lk.to);
      if (fi == null || ti == null) continue;
      const from = activities.find((x) => x.id === lk.from);
      const to = activities.find((x) => x.id === lk.to);
      if (!from || !to) continue;
      const y1 = fi * rowH + rowH / 2;
      const y2 = ti * rowH + rowH / 2;
      let x1; let x2;
      if (lk.type === "SS") { x1 = gx(from.start) - 3; x2 = gx(to.start) - 3; }
      else if (lk.type === "FF") { x1 = gx(from.finish) + dayW + 3; x2 = gx(to.finish) + dayW + 3; }
      else if (lk.type === "SF") { x1 = gx(from.start) - 3; x2 = gx(to.finish) + dayW + 3; }
      else { x1 = gx(from.finish) + dayW + 3; x2 = gx(to.start) - 3; }
      const mid = Math.max(x1 + 6, x2 - 8);
      const d = `M${x1} ${y1} H${mid} V${y2} H${x2}`;
      const kl = lk.critical ? "is-critical-link" : "";
      linkPaths += `<path class="${kl}" d="${d}" marker-end="url(#arrow${lk.critical ? "C" : ""})"><title>${esc(lk.from)} → ${esc(lk.to)} ${lk.type}${lk.lag ? (lk.lag > 0 ? "+" : "") + lk.lag : ""}</title></path>`;
      if (state.eng.showLinkLabels) {
        linkLabels += `<text class="gantt-link-label" x="${mid + 3}" y="${(y1 + y2) / 2 - 2}">${lk.type}${lk.lag ? (lk.lag > 0 ? "+" : "") + lk.lag : ""}</text>`;
      }
    }
  }

  const todayX = gx("2026-11-20");
  const totalH = rows.length * rowH;
  const gantt = `<div class="gantt" role="img" aria-label="Gantt chart" style="width:${W}px">
    <svg width="0" height="0" aria-hidden="true" style="position:absolute"><defs>
      <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0 L8 4 L0 8 z" fill="var(--cubi-gantt-link)"/></marker>
      <marker id="arrowC" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0 L8 4 L0 8 z" fill="var(--cubi-gantt-critical)"/></marker>
    </defs></svg>
    <div class="gantt__header">
      <div class="gantt__months" data-gantt-drag="pan" title="${esc(t(L, "gantt.dragPan"))}" style="grid-template-columns:${months.map((m) => `${m.width}fr`).join(" ")}">
        ${months.map((m) => `<span style="text-align:center">${esc(m.label)}${m.label === (L === "fa" ? "ژانویه" : "Jan") ? ` ${m.year}` : ""}</span>`).join("")}
      </div>
      <div class="gantt__ticks" data-gantt-drag="scale" title="${esc(t(L, "gantt.dragScale"))}" style="position:relative">${ticks.map((tk) => `<span style="position:absolute;left:${tk.left}px">${esc(tk.label)}</span>`).join("")}</div>
    </div>
    <div class="gantt__body" style="height:${totalH}px">
      ${nonwork}
      ${rows.map((r, i) => `<div class="gantt__row ${r.type === "wbs" ? "is-summary" : r.type === "group" ? "is-group" : ""} ${r.type === "activity" && state.eng.selectedId === r.activity.id ? "is-selected" : ""}" style="height:${rowH}px" ${r.type === "activity" ? `data-action="select-activity" data-id="${r.activity.id}" data-ctx-activity="${r.activity.id}"` : ""}></div>`).join("")}
      <div class="gantt__gridlines" style="grid-template-columns:${months.map((m) => `${m.width}fr`).join(" ")}">${months.map(() => "<span></span>").join("")}</div>
      <div class="gantt__today" style="left:${todayX}px"></div>
      <div class="gantt__today-label" style="left:${todayX}px">${esc(t(L, "gantt.today"))}</div>
      ${bars}
      <svg class="gantt-links" width="${W}" height="${totalH}" viewBox="0 0 ${W} ${totalH}" aria-hidden="true">${linkPaths}${linkLabels}</svg>
    </div>
  </div>`;
  if (!wide) return gantt;
  return `<div class="gantt-shell"><div class="gantt-labels" style="--row-h:${rowH}px" aria-hidden="true">
    ${rows.map((r) => r.type === "wbs"
      ? `<button class="gantt-label gantt-label--wbs l${Math.min(r.level, 2)}" type="button" data-action="toggle-wbs" data-node="${r.node.id}" style="padding-inline-start:${8 + r.level * 12}px"><span class="mono">${esc(r.node.code)}</span>${esc(tr(L, r.node.name))}</button>`
      : r.type === "group"
        ? `<div class="gantt-label gantt-label--group" style="padding-inline-start:${8 + r.level * 12}px">${esc(tr(L, r.label))}</div>`
        : `<div class="gantt-label" style="padding-inline-start:${8 + r.level * 12}px"><span class="mono">${esc(r.activity.id)}</span>${esc(tr(L, r.activity.name))}</div>`).join("")}
    </div>${gantt}</div>`;
}

/* ============================== Details ============================== */

/** Pure CPM over the current link table; unconstrained starts are anchored at the stored plan.
    Each activity is computed on the calendar assigned to it (Help p.201), and a relationship lag on
    the project calendar uses the project default calendar (Help p.296). With the shipped 5-day
    project calendar the numbers are the ones accepted in package 5. */
export function scheduleNow(eng) {
  const anchors = Object.fromEntries(activities.filter((a) => !eng.links.some((l) => l.to === a.id)).map((a) => [a.id, a.start]));
  const book = calendarBook(calendars, activities);
  return computeSchedule(activities, eng.links, {
    start: project.start, anchors, calOf: (a) => book.calFor(a), lagCal: book.projectCal(),
  });
}

function relRows(state, id, dir) {
  const L = state.lang;
  const rows = state.eng.links.filter((l) => (dir === "pred" ? l.to === id : l.from === id));
  if (!rows.length) return `<tr><td colspan="5" class="tertiary">${esc(t(L, "eng.noRelationships"))}</td></tr>`;
  return rows.map((l) => {
    const other = activities.find((a) => a.id === (dir === "pred" ? l.from : l.to));
    return `<tr class="rel-row" data-from="${l.from}" data-to="${l.to}">
      <td class="mono">${esc(dir === "pred" ? l.from : l.to)}<div class="tertiary" style="font-size:9px">${esc(tr(L, other?.name))}</div></td>
      <td><select class="select rel-select" data-action="rel-type" data-from="${l.from}" data-to="${l.to}" aria-label="${esc(t(L, "eng.type"))}">
        ${["FS", "SS", "FF", "SF"].map((ty) => `<option value="${ty}" ${l.type === ty ? "selected" : ""}>${ty}</option>`).join("")}
      </select></td>
      <td><input class="input rel-lag" type="text" inputmode="numeric" value="${l.lag}" data-action="rel-lag" data-from="${l.from}" data-to="${l.to}" aria-label="${esc(t(L, "eng.lag"))}" title="${esc(t(L, "eng.lagHint"))}" /></td>
      <td><select class="select rel-cal" data-action="rel-cal" data-from="${l.from}" data-to="${l.to}" aria-label="${esc(t(L, "eng.lagCalendar"))}">
        ${["project", "24h"].map((c) => `<option value="${c}" ${(l.cal || "project") === c ? "selected" : ""}>${esc(t(L, c === "24h" ? "eng.cal24" : "eng.calProject"))}</option>`).join("")}
      </select></td>
      <td><button class="row-icon" type="button" data-action="rel-remove" data-from="${l.from}" data-to="${l.to}" aria-label="${esc(t(L, "eng.remove"))}">${icon("trash", "icon-xs")}</button></td>
    </tr>`;
  }).join("");
}

/** Live CPM answer for the selected activity plus a logic check against its stored dates. */
function relLogic(state, a) {
  const L = state.lang;
  const sched = scheduleNow(state.eng);
  if (!sched.ok) {
    return `<div class="detail-section logic-card logic-card--bad"><div class="caps-label">${esc(t(L, "eng.logicTitle"))}</div>
      <p class="field-hint">${esc(t(L, "eng.logicCycle"))} ${esc(sched.cycle.join(" → "))}</p></div>`;
  }
  const c = sched.byId[a.id];
  const book = calendarBook(calendars, activities);
  const calOf = (row) => book.calFor(row);
  const report = logicReport(sched, activities, { calOf });
  const mine = report.conflicts.find((x) => x.id === a.id);
  const delta = workdaysBetween(c.es, a.start, calOf(a));
  const verdict = delta < 0
    ? t(L, "eng.logicConflict", { n: Math.abs(delta), date: fmtDateShort(L, c.es) })
    : delta > 0
      ? t(L, "eng.logicLater", { n: delta })
      : t(L, "eng.logicMatch");
  const cell = (label, value) => `<div class="detail-field"><div class="detail-field__label">${esc(label)}</div><div class="detail-field__value">${esc(value)}</div></div>`;
  return `<div class="detail-section logic-card${mine ? " logic-card--bad" : ""}" data-logic-for="${esc(a.id)}" data-logic-es="${esc(c.es)}" data-logic-ef="${esc(c.ef)}" data-logic-ls="${esc(c.ls)}" data-logic-lf="${esc(c.lf)}" data-logic-tf="${c.tf}" data-logic-critical="${c.critical}" data-logic-conflict="${mine ? mine.days : 0}">
    <div class="caps-label" style="display:flex;justify-content:space-between;align-items:center">
      <span>${esc(t(L, "eng.logicTitle"))}</span>
      <span class="badge ${c.critical ? "badge--danger" : "badge--neutral"}">${esc(c.critical ? t(L, "eng.critical") : t(L, "eng.nonCritical"))}</span>
    </div>
    <div class="detail-grid logic-grid">
      ${cell(t(L, "eng.earlyStart"), fmtDateShort(L, c.es))}
      ${cell(t(L, "eng.earlyFinish"), fmtDateShort(L, c.ef))}
      ${cell(t(L, "eng.lateStart"), fmtDateShort(L, c.ls))}
      ${cell(t(L, "eng.lateFinish"), fmtDateShort(L, c.lf))}
      ${cell(t(L, "eng.totalFloat"), fmtNum(L, c.tf))}
    </div>
    <p class="field-hint" data-logic-verdict="${mine ? "conflict" : delta > 0 ? "later" : "match"}">${esc(verdict)}</p>
    <p class="field-hint">${esc(t(L, "eng.logicNote", { finish: fmtDateShort(L, sched.projectFinish), n: report.conflicts.length }))}</p>
  </div>`;
}

function detailsBody(state, a, tab) {
  const L = state.lang;
  const d = activityDetails[a.id] || null;
  const node = nodesById.get(a.node);
  const path = nodePath(a.node).map((n) => n.code).join(" › ");
  if (tab === "relationships") {
    const head = (dir) => `<th>ID</th><th>${esc(t(L, "eng.type"))}</th><th>${esc(t(L, "eng.lag"))}</th><th>${esc(t(L, "eng.lagCalendar"))}</th><th></th>`;
    return `<div class="detail-section">
      <div class="context-note" style="margin-bottom:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.relEditNote"))}</span></div>
      <div class="caps-label rel-head" style="margin-bottom:6px">
        <span>${esc(t(L, "common.predecessor"))}</span>
        <button class="btn btn--sm" type="button" data-action="rel-add" data-dir="pred" data-id="${a.id}">${icon("plus", "icon-xs")}${esc(t(L, "eng.addPred"))}</button>
      </div>
      <table class="detail-table rel-table"><thead><tr>${head("pred")}</tr></thead>
        <tbody>${relRows(state, a.id, "pred")}</tbody></table>
      <div class="caps-label rel-head" style="margin:14px 0 6px">
        <span>${esc(t(L, "common.successor"))}</span>
        <button class="btn btn--sm" type="button" data-action="rel-add" data-dir="succ" data-id="${a.id}">${icon("plus", "icon-xs")}${esc(t(L, "eng.addSucc"))}</button>
      </div>
      <table class="detail-table rel-table"><thead><tr>${head("succ")}</tr></thead>
        <tbody>${relRows(state, a.id, "succ")}</tbody></table>
      <p class="field-hint">${esc(t(L, "eng.lagHint"))}</p>
    </div>
    ${relLogic(state, a)}`;
  }
  if (tab === "codes") {
    const m = meta(state, a.id);
    const sel = (field, values, label) => `<label class="field"><span class="field-label">${esc(label)}</span><select class="select" data-action="set-meta" data-id="${a.id}" data-field="${field}">
      ${values.map((v) => `<option value="${esc(v.code)}" ${m[field] === v.code ? "selected" : ""}>${esc(v.code)} — ${esc(tr(L, v.name))}</option>`).join("")}
    </select></label>`;
    const discipline = [...activityCodeSets.find((s) => s.id === "discipline").values, ...(state.eng.customCodes?.discipline || [])];
    const phase = [...activityCodeSets.find((s) => s.id === "phase").values, ...(state.eng.customCodes?.phase || [])];
    return `<div class="detail-section"><div class="detail-grid">
      ${sel("discipline", discipline, t(L, "eng.barStyleCode"))}
      ${sel("phase", phase, t(L, "eng.groupPhase"))}
      <label class="field"><span class="field-label">${esc(t(L, "eng.groupZone"))}</span><input class="input" value="${esc(m.zone || "")}" data-action="set-meta-text" data-id="${a.id}" data-field="zone" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.groupPackage"))}</span><input class="input" value="${esc(m.package || "")}" data-action="set-meta-text" data-id="${a.id}" data-field="package" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "eng.groupRisk"))}</span><select class="select" data-action="set-meta" data-id="${a.id}" data-field="risk">
        ${["Low", "Medium", "High"].map((v) => `<option ${m.risk === v ? "selected" : ""}>${v}</option>`).join("")}
      </select></label>
    </div></div>
    <div class="detail-section"><div class="context-note">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.codesDesc"))}</span></div></div>`;
  }
  if (tab === "resources") {
    /* Help p.219–224: the activity's resource list is the assignment table itself. Every column is
       read from the model — units from Units/Time × the calendar's working days, cost from the rate
       that is effective on each working day — so nothing here is a decorative fixture. */
    const book = resBook();
    const rows = book.rowsOf(a.id);
    const totals = book.totalsOf(a.id);
    const pool = book.list().filter((r) => !r.node);
    const roleOpts = book.roles();
    const field = (row, key, val, extra = "") => `<input class="input input--sm" value="${esc(val)}" data-action="res-assign-field" data-id="${esc(a.id)}" data-ref="${esc(row.ref)}" data-kind="${esc(row.kind)}" data-field-name="${key}" ${extra} />`;
    const sel = (row, key, opts, cur) => `<select class="select select--sm" data-action="res-assign-field" data-id="${esc(a.id)}" data-ref="${esc(row.ref)}" data-kind="${esc(row.kind)}" data-field-name="${key}">${opts.map((o) => `<option value="${esc(o[0])}"${String(o[0]) === String(cur) ? " selected" : ""}>${esc(o[1])}</option>`).join("")}</select>`;
    return `<div class="detail-section">
      <div class="row" style="justify-content:space-between;gap:8px;margin-bottom:6px">
        <span class="caps-label">${esc(t(L, "eng.resAssignTitle"))}</span>
        <span class="row" style="gap:6px">
          <button class="btn btn--sm btn--primary" type="button" data-action="res-assign-add" data-id="${esc(a.id)}" data-kind="resource">${icon("plus", "icon-xs")}${esc(t(L, "eng.resAssignAdd"))}</button>
          <button class="btn btn--sm" type="button" data-action="res-assign-add" data-id="${esc(a.id)}" data-kind="role">${icon("users", "icon-xs")}${esc(t(L, "eng.resAssignRole"))}</button>
        </span>
      </div>
      <div class="dt-wrap" style="max-height:220px"><table class="detail-table dt" data-act-res="${esc(a.id)}" data-act-res-rows="${rows.length}" data-act-res-cost="${Math.round(totals.cost)}"
        data-act-res-units="${esc(Object.entries(totals.byUnit).map(([k, v]) => `${v}${k}`).join(" / "))}" data-act-res-kinds="${esc(JSON.stringify(totals.byKind))}">
        <thead><tr><th>${esc(t(L, "eng.resPool"))}</th><th>${esc(t(L, "eng.resRole"))}</th><th class="num">${esc(t(L, "eng.resUnitsTime"))}</th><th class="num">${esc(t(L, "common.units"))}</th>
          <th>${esc(t(L, "eng.resRateType"))}</th><th>${esc(t(L, "eng.resRateSource"))}</th><th class="num">${esc(t(L, "common.cost"))}</th><th></th></tr></thead>
        <tbody>${rows.map((row) => {
          const o = book.any(row.ref);
          const flags = book.priceFlags(row);
          return `<tr data-act-res-row="${esc(row.kind)}:${esc(row.ref)}" data-ref="${esc(row.ref)}" data-kind="${esc(row.kind)}"
            data-role="${esc(row.kind === "role" ? row.ref : (row.role || ""))}" data-workdays="${book.workdays(a)}"
            data-units="${Math.round(book.unitsOf(row) * 10) / 10}" data-cost="${Math.round(book.costOf(row))}"
            data-rate-type="${esc(row.rateType || "standard")}" data-rate-source="${esc(row.rateSource || "resource")}"
            data-curve="${esc(row.curve || "even")}" data-unit="${esc(book.unitLabel(o))}" data-flags="${esc(flags)}">
            <td><span class="mono">${esc(row.ref)}</span><div class="tertiary" style="font-size:9.5px">${esc(o ? tr(L, o.name) : t(L, "eng.resRefMissing"))}</div></td>
            <td>${row.kind === "role" ? `<span class="mono">${esc(row.ref)}</span>` : `<span class="mono">${esc(row.role || "—")}</span>`}</td>
            <td class="num">${row.units !== undefined ? field(row, "units", row.units, 'inputmode="decimal"') : field(row, "perTime", row.perTime, 'type="number" min="0" step="0.5"')}</td>
            <td class="num">${esc(fmtNum(L, book.unitsOf(row)))} ${esc(book.unitLabel(o))}${flags ? `<sup>${esc(flags)}</sup>` : ""}</td>
            <td>${sel(row, "rateType", RATE_TYPES.map((k) => [k, t(L, `eng.resRate_${k}`)]), row.rateType || "standard")}</td>
            <td>${sel(row, "rateSource", RATE_SOURCES.map((k) => [k, t(L, `eng.resSource_${k}`)]), row.rateSource || "resource")}</td>
            <td class="num">${esc(money(L, book.costOf(row), { compact: true }))}</td>
            <td style="text-align:end"><button class="btn btn--sm" type="button" data-action="res-assign-del" data-id="${esc(a.id)}" data-ref="${esc(row.ref)}" data-kind="${esc(row.kind)}" aria-label="${esc(t(L, "eng.resAssignRemove"))}">${icon("trash", "icon-xs")}</button></td>
          </tr>`;
        }).join("") || `<tr><td colspan="8" class="tertiary">${esc(t(L, "eng.resAssignNone"))}</td></tr>`}</tbody>
      </table></div>
      <div class="row" style="gap:10px;margin-top:8px;flex-wrap:wrap;font-size:10.5px;color:var(--cubi-text-tertiary)">
        <span>${esc(t(L, "eng.resTotals"))}: ${Object.entries(totals.byUnit).map(([k, v]) => `${esc(fmtNum(L, v))} ${esc(k)}`).join(" · ") || "—"}</span>
        <span>${esc(money(L, totals.cost, { compact: true }))}</span>
        <span>${esc(t(L, "eng.resByKind"))}: ${esc(t(L, "eng.resTypeLabor"))} ${esc(money(L, totals.byKind.labor, { compact: true }))} · ${esc(t(L, "eng.resTypeNonlabor"))} ${esc(money(L, totals.byKind.nonlabor, { compact: true }))} · ${esc(t(L, "eng.resTypeMaterial"))} ${esc(money(L, totals.byKind.material, { compact: true }))}</span>
      </div>
      ${pool.length ? `<div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.resAssignNote", { n: fmtNum(L, pool.length), r: fmtNum(L, roleOpts.length) }))}</span></div>` : ""}
    </div>
    <div class="detail-section"><div class="context-note">${icon("calendar", "icon-sm")}<span>${esc(t(L, "eng.resAssignCalNote", { cal: a.calendar || book.calFor({}), wd: fmtNum(L, book.workdays(a)) }))}</span></div></div>`;
  }
  if (tab === "costs") {
    const c = d ? d.cost : { budget: a.cost, actual: Math.round(a.cost * a.pct / 100), committed: 0, forecast: a.cost };
    return `<div class="detail-section"><div class="detail-grid">
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.budget"))}</div><div class="detail-field__value strong">${esc(money(L, c.budget))}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.actual"))}</div><div class="detail-field__value">${esc(money(L, c.actual))}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.forecast"))}</div><div class="detail-field__value">${esc(money(L, c.forecast))}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.variance"))}</div><div class="detail-field__value" style="color:var(--cubi-danger)">${esc(money(L, c.budget - c.forecast))}</div></div>
      <div class="detail-field" style="grid-column:1/-1"><div class="detail-field__label">${esc(t(L, "eng.costAccounts"))}</div><div class="detail-field__value">${esc(d ? d.costAccount : "—")}</div></div>
    </div></div>`;
  }
  if (tab === "calendar") {
    /* Help p.201: the activity's Calendar field chooses which calendar its duration is computed on.
       The field writes through the session contract, and Finish follows the assigned working days. */
    const book = calendarBook(calendars, activities);
    const chosen = a.calendar || (book.defaultCal("project") || {}).id || "";
    const cal = book.of(chosen);
    const opts = CAL_SCOPES.flatMap((sc) => {
      const list = book.scoped(sc);
      if (!list.length) return [];
      return [`<optgroup label="${esc(t(L, `eng.calScope_${sc}`))}">`]
        .concat(list.map((c) => `<option value="${esc(c.id)}" ${c.id === chosen ? "selected" : ""}>${esc(tr(L, c.name))}${c.default ? ` · ${esc(t(L, "eng.calDefault"))}` : ""}</option>`))
        .concat(["</optgroup>"]);
    }).join("");
    return `<div class="detail-section"><div class="detail-grid" data-cal-assigned="${esc(chosen)}" data-cal-source="${a.calendar ? "activity" : "project-default"}" data-cal-workdays="${cal ? cal.workweek.filter(Boolean).length : 0}" data-cal-hours="${cal ? cal.hoursPerDay : 0}" data-cal-exceptions="${cal ? book.exceptions(cal.id).length : 0}" data-cal-start="${esc(a.start)}" data-cal-finish="${esc(a.finish)}" data-cal-duration="${a.duration}">
      <label class="field" style="grid-column:1/-1"><span class="field-label">${esc(t(L, "eng.tabCalendars"))}</span>
        <select class="select" data-action="cal-assign-activity" data-id="${esc(a.id)}" aria-label="${esc(t(L, "eng.tabCalendars"))}">${opts}</select></label>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "eng.workingDays"))}</div><div class="detail-field__value">${esc(fmtNum(L, cal ? cal.workweek.filter(Boolean).length : 0))} · ${esc(fmtNum(L, cal ? cal.hoursPerDay : 0))} ${esc(t(L, "eng.calPerDayShort"))}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "eng.exceptions"))}</div><div class="detail-field__value">${esc(fmtNum(L, cal ? book.exceptions(cal.id).length : 0))}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "eng.dataDate"))}</div><div class="detail-field__value">${esc(fmtDate(L, project.dataDate))}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.start"))}</div><div class="detail-field__value">${esc(fmtDate(L, a.start))}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.finish"))}</div><div class="detail-field__value">${esc(fmtDate(L, a.finish))}</div></div>
    </div></div><div class="detail-section"><div class="context-note">${icon("calendar", "icon-sm")}<span>${esc(t(L, "eng.calSessionNote"))}</span></div></div>`;
  }
  return `<div class="detail-section"><div class="detail-grid">
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.activityId"))}</div><div class="detail-field__value mono">${a.id}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.status"))}</div><div class="detail-field__value">${statusBadge(L, a.status)}</div></div>
      <label class="field" style="grid-column:1/-1"><span class="field-label">${esc(t(L, "common.activityName"))}</span>
        <input class="input" value="${esc(a.name[state.lang] || a.name.en)}" data-action="edit-activity" data-id="${a.id}" data-field="name" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "common.type"))}</span>
        <select class="select" data-action="edit-activity" data-id="${a.id}" data-field="kind">
          <option value="task" ${a.kind !== "milestone" ? "selected" : ""}>${esc(t(L, "common.task"))}</option>
          <option value="milestone" ${a.kind === "milestone" ? "selected" : ""}>${esc(t(L, "common.milestone"))}</option>
        </select></label>
      <label class="field"><span class="field-label">${esc(t(L, "common.wbs"))}</span>
        <select class="select" data-action="edit-activity" data-id="${a.id}" data-field="node">
          ${wbsNodes.map((n) => `<option value="${esc(n.id)}" ${a.node === n.id ? "selected" : ""}>${esc(n.code)} · ${esc(tr(L, n.name))}</option>`).join("")}
        </select></label>
      <label class="field"><span class="field-label">${esc(t(L, "common.start"))}</span>
        <input class="input" value="${esc(a.start)}" data-action="edit-activity" data-id="${a.id}" data-field="start" placeholder="YYYY-MM-DD" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "common.finish"))}</span>
        <input class="input" value="${esc(a.finish)}" data-action="edit-activity" data-id="${a.id}" data-field="finish" placeholder="YYYY-MM-DD" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "common.duration"))}</span>
        <input class="input" value="${a.duration}" inputmode="numeric" data-action="edit-activity" data-id="${a.id}" data-field="duration" /></label>
      <label class="field"><span class="field-label">${esc(t(L, "common.pctComplete"))}</span>
        <input class="input" value="${a.pct}" inputmode="numeric" data-action="edit-activity" data-id="${a.id}" data-field="pct" /></label>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.float"))}</div><div class="detail-field__value ${a.float === 0 ? "strong" : ""}">${fmtNum(L, a.float)} ${L === "fa" ? "روز" : "days"}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.baseline"))}</div><div class="detail-field__value">${esc(fmtDate(L, a.baselineFinish))}</div></div>
      <div class="detail-field" style="grid-column:1/-1"><div class="detail-field__label">${esc(t(L, "common.wbs"))}</div><div class="detail-field__value">${esc(path || a.wbs)} — ${esc(tr(L, node?.name))}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "eng.costAccounts"))}</div><div class="detail-field__value">${esc(d ? d.costAccount : "—")}</div></div>
      <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.owner"))}</div><div class="detail-field__value">${esc(d ? d.responsible : "—")}</div></div>
    </div></div>
    <div class="detail-section"><div class="caps-label" style="margin-bottom:6px">${esc(t(L, "common.details"))}</div>
      <p style="font-size:11.5px;color:var(--cubi-text-secondary);line-height:1.6">${esc(d ? tr(L, d.description) : "")}</p></div>
    <div class="detail-section"><div class="evidence-box">${icon("cite", "icon-sm")}<span><strong>${esc(t(L, "common.verified"))}:</strong> ${esc(t(L, "eng.demoData"))}. ${esc(t(L, "eng.calendarNote"))}</span></div></div>`;
}

function detailsTabs(state) {
  return [
    ["general", "common.general"],
    ["relationships", "common.relationships"],
    ["resources", "common.resources"],
    ["costs", "common.costs"],
    ["codes", "eng.codesTab"],
    ["calendar", "eng.calendarTab"],
  ].map(([key, label]) => `<button type="button" role="tab" id="tab-${key}" aria-selected="${state.eng.detailTab === key}" aria-controls="tabpanel" data-action="detail-tab" data-tab="${key}">${esc(t(state.lang, label))}</button>`).join("");
}

export function renderDetailsPanel(state, id) {
  const L = state.lang;
  const a = activities.find((x) => x.id === id);
  if (!a) return `<aside class="details-panel"><div class="state-box"><p>${esc(t(L, "eng.noSelection"))}</p></div></aside>`;
  const tab = state.eng.detailTab;
  return `<aside class="details-panel" id="details-panel" aria-label="${esc(t(L, "eng.details"))}">
    <div class="details-panel__head">
      <div style="flex:1;min-width:0">
        <div class="detail-hero__title"><h2>${esc(tr(L, a.name))}</h2>${statusBadge(L, a.status)}${a.critical ? `<span class="badge badge--danger">${esc(t(L, "common.critical"))}</span>` : ""}</div>
        <div class="detail-hero__meta"><span class="mono">${a.id}</span><span class="dot-sep"></span><span>${esc(tr(L, project.name))}</span></div>
      </div>
      <button class="icon-btn" type="button" data-action="toggle-details" aria-label="${esc(t(L, "eng.hideDetails"))}">${icon("close")}</button>
    </div>
    <div class="tabs detail-tabs" role="tablist" aria-label="${esc(t(L, "eng.details"))}">${detailsTabs(state)}</div>
    <div class="details-panel__body" id="tabpanel" role="tabpanel">${detailsBody(state, a, tab)}</div>
    <div class="details-panel__foot"><span class="caps-label">${icon("lock", "icon-xs")} ${esc(t(L, "common.readOnly"))}</span><button class="btn btn--sm" type="button" data-action="toggle-details">${esc(t(L, "common.close"))}</button></div>
  </aside>`;
}

export function renderActivityDrawer(state, id) {
  const L = state.lang;
  return `<div class="overlay is-visible" data-action="toggle-details"></div>
  <aside class="drawer is-open assistant-panel" role="dialog" aria-modal="true" aria-labelledby="drawer-title" style="width:min(440px,100vw)">
    <div id="drawer-title" class="details-panel__head">
      <div style="flex:1;min-width:0"><div class="detail-hero__title"><h2>${esc(tr(L, activities.find((a) => a.id === id)?.name))}</h2></div><div class="detail-hero__meta"><span class="mono">${id}</span></div></div>
      <button class="icon-btn" type="button" data-action="toggle-details" aria-label="${esc(t(L, "eng.hideDetails"))}">${icon("close")}</button>
    </div>
    <div class="tabs detail-tabs" role="tablist">${detailsTabs(state)}</div>
    <div class="details-panel__body">${detailsBody(state, activities.find((a) => a.id === id), state.eng.detailTab)}</div>
    <div class="details-panel__foot"><span class="caps-label">${icon("lock", "icon-xs")} ${esc(t(L, "common.readOnly"))}</span><button class="btn btn--sm" type="button" data-action="toggle-details">${esc(t(L, "common.close"))}</button></div>
  </aside>`;
}

/* ============================== Baselines ============================== */

function varianceClass(v) {
  return v > 0 ? "float-neg" : v < 0 ? "float-good" : "";
}

function renderBaselines(state) {
  const L = state.lang;
  const active = baselines.find((b) => b.active) || baselines[0];
  const list = activities.map((a) => {
    const v = workingDaysBetween(a.baselineFinish, a.finish);
    return { a, v };
  });
  return `<div class="eng-wbs-page">
    <div class="eng-wbs-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabBaselines"))}</div><h2 class="eng-wbs-title">${esc(t(L, "eng.baselinesTitle"))}</h2><p class="eng-wbs-sub">${esc(t(L, "eng.baselinesSub"))}</p></div>
      <div class="row">
        <span class="badge badge--info">${esc(tr(L, active.name))} · ${esc(fmtDate(L, active.date))}</span>
        <button class="btn btn--sm" type="button" data-action="set-baseline" disabled title="${esc(t(L, "eng.setBaselineBlocked"))}">${icon("flag", "icon-xs")}${esc(t(L, "eng.setBaseline"))}</button>
        <button class="btn btn--sm" type="button" data-action="export">${icon("download", "icon-xs")}${esc(t(L, "common.export"))}</button>
      </div>
    </div>
    <div class="dt-wrap">
      <table class="dt"><thead><tr><th>${esc(t(L, "common.activityId"))}</th><th>${esc(t(L, "common.activityName"))}</th><th class="num">${esc(t(L, "eng.baselineFinish"))}</th><th class="num">${esc(t(L, "eng.currentFinish"))}</th><th class="num">${esc(t(L, "eng.variance"))}</th><th>${esc(t(L, "common.status"))}</th></tr></thead>
      <tbody>${list.map(({ a, v }) => `<tr><td class="mono">${a.id}</td><td>${esc(tr(L, a.name))}</td><td class="num">${esc(fmtDate(L, a.baselineFinish))}</td><td class="num">${esc(fmtDate(L, a.finish))}</td><td class="num ${varianceClass(v)}">${v > 0 ? "+" : ""}${fmtNum(L, v)} ${L === "fa" ? "روز" : "d"}</td><td>${statusBadge(L, a.status)}</td></tr>`).join("")}</tbody></table>
    </div>
    <div class="context-note" style="margin:10px 14px">${icon("lock", "icon-sm")}<span>${esc(t(L, "eng.setBaselineBlocked"))}</span></div>
  </div>`;
}

/* ============================== Relationships ============================== */

function renderRelationshipsPage(state) {
  const L = state.lang;
  const filter = state.eng.relTypeFilter || "all";
  const list = state.eng.links.filter((l) => filter === "all" || l.type === filter);
  return `<div class="eng-wbs-page">
    <div class="eng-wbs-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabRelationships"))}</div><h2 class="eng-wbs-title">${esc(t(L, "eng.relationshipsTitle"))}</h2><p class="eng-wbs-sub">${esc(t(L, "eng.relationshipsSub"))}</p></div>
      <div class="row">
        <select class="select" data-action="rel-filter" aria-label="${esc(t(L, "eng.type"))}">
          ${["all", "FS", "SS", "FF", "SF"].map((ty) => `<option value="${ty}" ${filter === ty ? "selected" : ""}>${ty === "all" ? esc(t(L, "eng.filterAll")) : ty}</option>`).join("")}
        </select>
        <button class="btn btn--sm btn--primary" type="button" data-action="add-relationship">${icon("plus", "icon-xs")}${esc(t(L, "eng.addRelationship"))}</button>
        <button class="btn btn--sm" type="button" data-action="export">${icon("download", "icon-xs")}${esc(t(L, "common.export"))}</button>
      </div>
    </div>
    <div class="dt-wrap">
      <table class="dt rel-page-table"><thead><tr><th>${esc(t(L, "eng.predecessorId"))}</th><th>${esc(t(L, "eng.successorId"))}</th><th>${esc(t(L, "eng.type"))}</th><th class="num">${esc(t(L, "eng.lag"))}</th><th>${esc(t(L, "common.status"))}</th><th></th></tr></thead>
      <tbody>${list.map((l) => {
        const f = activities.find((a) => a.id === l.from); const to = activities.find((a) => a.id === l.to);
        return `<tr><td><span class="mono">${l.from}</span> <span class="tertiary">${esc(tr(L, f?.name))}</span></td><td><span class="mono">${l.to}</span> <span class="tertiary">${esc(tr(L, to?.name))}</span></td>
          <td><select class="select rel-select" data-action="rel-type" data-from="${l.from}" data-to="${l.to}" aria-label="${esc(t(L, "eng.type"))}">${["FS", "SS", "FF", "SF"].map((ty) => `<option ${l.type === ty ? "selected" : ""}>${ty}</option>`).join("")}</select></td>
          <td class="num"><input class="input rel-lag" type="text" inputmode="numeric" pattern="-?[0-9]{1,3}" value="${l.lag}" data-action="rel-lag" data-from="${l.from}" data-to="${l.to}" aria-label="${esc(t(L, "eng.lag"))}" /></td>
          <td>${l.critical ? `<span class="badge badge--danger">${esc(t(L, "common.critical"))}</span>` : "—"}</td>
          <td><button class="row-icon" type="button" data-action="rel-remove" data-from="${l.from}" data-to="${l.to}" aria-label="${esc(t(L, "eng.remove"))}">${icon("trash", "icon-xs")}</button></td></tr>`;
      }).join("")}</tbody></table>
    </div>
    <div class="context-note" style="margin:10px 14px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.relEditNote"))} · ${esc(t(L, "eng.lagHint"))}</span></div>
  </div>`;
}
