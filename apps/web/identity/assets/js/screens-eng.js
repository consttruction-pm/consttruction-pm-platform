/* ==========================================================================
   CUBI prototype — Engineering workspace
   Professional scheduling surface: WBS tree, shared grid/Gantt model,
   command bar, docked details and relationship editing.
   ========================================================================== */

import { t, tr, fmtNum, fmtDate, fmtDateShort, money, pct, workingDaysBetween } from "./i18n.js";
import { project, activities, activityDetails, activityCodeSets, udfDefs, baselines, wbsNodes, calendars } from "./data.js";
import { buildRows, nodeStats, nodesById, nodePath, metaValue, rowsToActivities, hasActiveFilter, topNodes, nodeChildren } from "./eng-model.js";
import { esc, icon, statusBadge, renderResources, renderActivities, renderWbs, renderGanttServed, renderCosts, renderProgress, renderCalendars, renderEngReports, resBook } from "./screens-core.js";
import { RES_TYPE_LABEL, RATE_TYPES, RATE_SOURCES } from "./resources.js";
import { activitiesState, activitiesView, wbsState, wbsView, ganttState, ganttView } from "./source.js";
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


const meta = (state, id) => state.eng.meta[id] || {};

/* ============================== Shell ============================== */

export function renderEngineering(state, sub = "activities") {
  const L = state.lang;
  const askAi = `<button class="btn btn--sm btn--primary" type="button" data-action="open-assistant">${icon("spark", "icon-xs")}<span>${esc(t(L, "eng.askAi"))}</span></button>`;
  /* Three of these tabs are the platform's own screens now: activities and wbs (map items 22, 23) and the
     Gantt track (map item 25), and Resources binds the register inside the same environment (map item 21).
     Every bound screen carries its own details card, so the sample dock — which spoke about an authored
     activity by its invented id — is not mounted on a bound route; on the Gantt tab it would have put a
     prototype panel naming `A100` beside served bars. */
  const boundDetails = ["activities", "wbs", "gantt"].includes(sub);
  const mobileDetails = !boundDetails && state.device !== "desktop" && state.eng.detailsOpen && state.eng.selectedId;

  let body;
  /* Each bound tab returns its own `.page`, so none is wrapped in `eng-sub`: the sample shell's width rule
     would fight the bound screen's own grid. */
  if (sub === "wbs") body = renderWbs(state);
  else if (sub === "activities") body = renderActivities(state);
  else if (sub === "gantt") body = renderGanttServed(state);
  else if (sub === "resources") body = `<div class="eng-sub">${legacyBar(state, sub)}${renderResources(state)}</div>`;
  else if (sub === "costs") body = `<div class="eng-sub">${legacyBar(state, sub)}${renderCosts(state)}</div>`;
  else if (sub === "progress") body = `<div class="eng-sub">${legacyBar(state, sub)}${renderProgress(state)}</div>`;
  else if (sub === "calendars") body = `<div class="eng-sub">${legacyBar(state, sub)}${renderCalendars(state)}</div>`;
  else if (sub === "baselines") body = renderBaselines(state);
  else if (sub === "relationships") body = renderRelationshipsPage(state);
  else if (sub === "reports") body = `<div class="eng-sub">${legacyBar(state, sub)}${renderEngReports(state)}</div>`;
  else body = renderUnknownSurface(state, sub);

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
          /* A bound tab counts what its own read answered, not what the sample module authored: while the
             read has not answered, the tab shows no number rather than seventeen activities or a
             hand-authored hierarchy. The three counts come from three different reads, so they are taken from
             the three states (`activitiesState`, `wbsState`, `ganttState`) rather than from a shared figure,
             and the Gantt count is the activity master's rows, not the bars — a row with no served window is
             still a served row, and the track says so in its own census. */
          const boundCount = key === "activities" && activitiesState().status === "ready"
            ? (((activitiesView() || {}).rows) || []).length
            : key === "wbs" && wbsState().status === "ready"
              ? (((wbsView() || {}).nodes) || []).length
              : key === "gantt" && ganttState().status === "ready"
                ? (((ganttView() || {}).rows) || []).length
                : null;
          const chip = boundCount != null ? `<span class="count">${fmtNum(L, boundCount)}</span>`
            : key === "activities" || key === "wbs" || key === "gantt" ? "" : key === "relationships" ? `<span class="count">${fmtNum(L, state.eng.links.length)}</span>` : "";
          const href = key === "reports" ? "#/engineering/reports" : `#/engineering/${key}`;
          return `<a href="${href}" ${sub === key ? 'aria-current="page"' : ""}>${icon(ic, "icon-xs")}${esc(t(L, label))}${chip}</a>`;
        }).join("")}
      </nav>
    </header>
    ${renderCommandBar(state)}
    <div class="eng-workspace">${body}</div>
    ${mobileDetails ? renderActivityDrawer(state, state.eng.selectedId) : ""}
  </div>`;
}

/* A hash that names no tab of this workspace — `#/engineering/summary` typed by hand — used to be answered
   with the sample schedule workspace, i.e. the prototype's grid and bars under the real project's name and a
   live status chip. Map item 25 bound the tab that surface imitated, so nothing left on it has a read behind
   it: the route now states plainly that it is the prototype and lists the tabs a visitor can reach. It is
   deliberately not a `.page`, which is the class a bound screen owns. */
function renderUnknownSurface(state, sub) {
  const L = state.lang;
  const tabs = ENG_TABS.map(([key, labelKey]) => `<a href="#/engineering/${key}">${esc(t(L, labelKey))}</a>`).join('<span class="dot-sep"></span>');
  return `<div class="eng-sub">
    <div class="card" data-unbound-surface>
      <div class="card__head"><h2 class="card__title">${icon("alert", "icon-sm")}${esc(t(L, "eng.noSuchSurface"))}</h2>
        <span class="badge badge--neutral">${esc(t(L, "status.demo"))}</span></div>
      <p class="mono tertiary" style="font-size:11px">${esc(t(L, "eng.noSuchSurfaceNote", { sub: String(sub || "") }))}</p>
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${tabs}</span></div>
    </div>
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

/* One list for every Engineering tab. The registry used to branch on whether the route still painted the
   sample schedule workspace, and half of the schedule branch only ever acted on authored rows: the three
   view-mode buttons switched between panes no route mounts, `toggle-details` opened the sample dock, and
   the format group (bar styles, group and sort, columns, filters, expand/collapse) edited a grid and bars
   that map items 22, 23 and 25 each replaced with served ones. Dropping them here lets app.js drop their
   handlers too, so the bar can never offer a command with nothing behind it. What remains is the
   platform's own set: the clipboard commands, the tabs that have a read of their own, the toolbar editor,
   and Ask AI. A saved order that names a retired id simply loses it — `cmdbarOrder` filters by this list. */
export function cmdbarRegistry(state) {
  return [
    { id: "undo", group: "common.edit", label: "eng.undo", action: "undo", ic: "history" },
    { id: "redo", group: "common.edit", label: "eng.redo", action: "redo", ic: "redo" },
    { id: "cut", group: "common.edit", label: "eng.cut", action: "cut", ic: "cut" },
    { id: "copy", group: "common.edit", label: "eng.copy", action: "copy", ic: "cite" },
    { id: "paste", group: "common.edit", label: "eng.paste", action: "paste", ic: "paste", args: (s) => ({ title: t(s.lang, "eng.pasteSession") }) },
    { id: "delete", group: "common.edit", label: "eng.delete", action: "delete", ic: "trash", args: (s) => ({ title: t(s.lang, "eng.deleteSession") }) },
    { id: "back-schedule", group: "eng.commandView", label: "eng.tabActivities", action: "back-schedule", ic: "table" },
    { id: "baselines", group: "eng.commandView", label: "eng.tabBaselines", action: "baselines", ic: "flag" },
    { id: "relationships", group: "eng.commandView", label: "eng.tabRelationships", action: "relationships", ic: "network" },
    { id: "toolbars", group: "eng.commandView", label: "eng.toolbars", action: "toolbars", ic: "layers" },
    { id: "customize-bar", group: "eng.commandView", label: "eng.customizeBar", action: "customize-bar", ic: "gear" },
    { id: "activity-codes", group: "eng.commandData", label: "eng.activityCodes", action: "activity-codes", ic: "tag" },
    { id: "udf", group: "eng.commandData", label: "eng.udf", action: "udf", ic: "grid" },
    { id: "add-activity", group: "eng.commandData", label: "eng.addActivity", action: "add-activity", ic: "plus" },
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

function renderCommandBar(state) {
  const L = state.lang;
  const tb = state.eng.toolbars || { command: true, filter: true, view: true };
  /* The filter strip narrowed the authored rows by their sample status, so it belonged to the routes that
     still painted them: since map item 22 the Activities tab answers from the schedule read and shows none of
     those rows, since map item 23 neither does the WBS tab, and map item 25 deleted the strip along with the
     sample grid it filtered — no route renders it now, so `toolbars.filter` has nothing left to hide. */
  if (!tb.command) return "";
  const list = cmdbarOrder(state, cmdbarRegistry(state));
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
  </div>`;
}

/* ============================== WBS tab: bound (map item 23) ==============================

   The sample explorer that lived here drew four columns the platform never answers - start, finish, cost
   and a percentage rolled up from the authored rows by eng-model nodeStats - over a hierarchy built by
   splitting the code string on a dot. The bound tab (screens-core.js renderWbs) prints the served parent
   links, the served code, the served status, and the counts this screen folded from the schedule read,
   and it has no date, cost or rollup column at all. It is deleted rather than left unreachable: a second
   WBS table one function away is a table a later reader can mistake for the live one. Its mobile twin
   `wbsCard` outlived it by one unit: it drew the same four invented values for the sample grid on the Gantt
   tab, and map item 25 deleted that grid, so it is gone with it.
*/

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
