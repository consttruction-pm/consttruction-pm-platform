/* ==========================================================================
   CUBI prototype — core screens (Workbench, Engineering, details drawer)
   ========================================================================== */

import { t, tr, fmtNum, fmtDate, fmtDateShort, money, pct } from "./i18n.js";
import {
  project, wbs, activities, links, activityDetails, calendars,
  resources, roles as roleDefs, resourceAssignments, resourceShifts,
  DEFAULT_PROJECT_CALENDAR, DEFAULT_RESOURCE_PRICE_PER_UNIT, DEMO_DATA_DATE,
} from "./data.js";
import { calendarBook, CAL_SCOPES } from "./calendars.js";
import { resourceBook, RES_TYPE_LABEL, RATE_TYPES, PROFICIENCY_LEVELS } from "./resources.js";
import { lineChart, sparkline } from "./charts.js";
import { workbenchView, workbenchSections, workbenchAction, resourcesView, resourcesSections, activitiesView, activitiesSections, wbsView, wbsSections, ganttView, ganttSections, relationshipsView, relationshipsSections, costsView, costsSections, calendarsView, calendarsSections } from "./source.js";

/* One section frame for every data state a bound screen can be in: the read is running, it answered,
   it answered with nothing, or the platform refused it and gave a code. A refusal never silently
   degrades into a number or a sample row. All five bound environments use this one frame, which is
   why it lives here rather than in one screen's file. */
export function dataState(L, section, { emptyKey, vars = {}, skeleton = 3, compact = false, retryAction = "source-retry" } = {}) {
  if (!section || section.state === "ready") return null;
  if (section.state === "loading") {
    const row = `<span class="skeleton" style="display:block;height:${compact ? 13 : 20}px;margin-block:4px"></span>`;
    return `<div aria-busy="true">${Array.from({ length: skeleton }, () => row).join("")}</div>`;
  }
  if (section.state === "blocked") {
    const retry = section.retryable && retryAction
      ? `<button class="btn btn--sm" type="button" data-action="${esc(retryAction)}">${icon("redo", "icon-xs")}${esc(t(L, "state.retry"))}</button>`
      : "";
    return `<div class="state-box">
      <span class="state-box__icon">${icon("alert", "icon-sm")}</span>
      <h3>${esc(t(L, "state.blocked"))}</h3>
      <p class="mono">${esc(section.code || "SOURCE_UNAVAILABLE")}</p>
      ${retry}
    </div>`;
  }
  return `<div class="state-box">
    <span class="state-box__icon">${icon("info", "icon-sm")}</span>
    <p>${esc(emptyKey ? t(L, emptyKey, vars) : t(L, "common.none"))}</p>
    ${section.code ? `<p class="mono">${esc(t(L, "state.serverCode"))}: ${esc(section.code)}</p>` : ""}
  </div>`;
}

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const icon = (name, cls = "") => `<svg class="icon ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;

/** The month the Calendars page opens on: the demo Data Date's month. */
export const DEMO_CAL_MONTH = "2026-11";
const WEEKDAY_KEYS = ["eng.wd0", "eng.wd1", "eng.wd2", "eng.wd3", "eng.wd4", "eng.wd5", "eng.wd6"];
export const weekdayName = (L, dow) => t(L, WEEKDAY_KEYS[dow] || "eng.wd0");

export function statusBadge(lang, status) {
  const map = {
    complete: ["success", "dot", "common.complete"],
    active: ["info", "dot", "common.active"],
    planned: ["neutral", "", "common.planned"],
    watch: ["warning", "dot", "common.watch"],
    risk: ["danger", "dot", "common.atRisk"],
    healthy: ["success", "dot", "common.healthy"],
  };
  const [tone, dot, key] = map[status] || ["neutral", "", "common.notAvailable"];
  return `<span class="badge badge--${tone}">${dot ? '<span class="dot"></span>' : ""}${esc(t(lang, key))}</span>`;
}

export function healthBadge(lang, health) {
  const labels = { healthy: "common.healthy", watch: "common.watch", risk: "common.atRisk" };
  return `<span class="health health--${health}"><span class="dot"></span>${esc(t(lang, labels[health]))}</span>`;
}

const dayMs = 86400000;
const G_START = Date.parse("2026-09-01T00:00:00Z");
const G_END = Date.parse("2027-07-31T00:00:00Z");
const G_DAYS = (G_END - G_START) / dayMs;
const G_W = 980;
const GX = (iso) => ((Date.parse(`${iso}T00:00:00Z`) - G_START) / dayMs) / G_DAYS * G_W;
const DAY_W = G_W / G_DAYS;

/* ============================== Workbench ============================== */

/* A served boolean prints the platform's own shape: yes, no, or an em dash when the route stated
   nothing. Never a word the screen chose for the value. */
export const servedFlag = (L, value) => {
  if (value === true) return t(L, "common.yes");
  if (value === false) return t(L, "common.no");
  return "—";
};

/* A served string printed as served: the value is both the text and the title, and an absent member
   prints an em dash rather than a placeholder the screen invented. */
const servedValue = (value) => `<span class="mono" data-served="${esc(value == null ? "" : String(value))}">${esc(value == null || value === "" ? "—" : String(value))}</span>`;

/* The bound landing screen. It reads four routes that already serve the identity family — the
   project register, the session's portfolio selection, the workbench context and the risk register —
   and prints only what they answer. Each value carries the served string in `data-served`, so the
   browser witness can compare the paint with the route; where a read refused, its block shows that
   read's own server code and no row. */
export function renderWorkbench(state) {
  const L = state.lang;
  const view = workbenchView();
  const sections = workbenchSections();
  const contextFrame = dataState(L, sections.context, { emptyKey: "wb.contextEmpty", skeleton: 3 });
  const registerFrame = dataState(L, sections.register, { emptyKey: "ent.tableEmpty", skeleton: 4 });
  const portfolioFrame = dataState(L, sections.portfolio, { emptyKey: "wb.portfolioEmpty", skeleton: 2 });
  const risksFrame = dataState(L, sections.risks, { emptyKey: "wb.dueEmpty", skeleton: 3 });
  const studiosFrame = dataState(L, sections.studios, { emptyKey: "ai.studiosEmpty", skeleton: 3 });
  const portfolio = view.portfolio;
  /* The last answer this screen's one write received, if it received one. It is read from the
     resolver rather than from what was clicked, because the click is not evidence of a choice. */
  const action = workbenchAction();
  const currentGroup = portfolio
    ? portfolio.portfolios.find((group) => group.key === portfolio.current) || portfolio.portfolios[0]
    : null;
  const permissions = view.permissions || {};
  /* The Enterprise card states the selection route in one line: the current portfolio's own label
     and the two counts the route serves, or the code that read answered with when it refused. */
  const portfolioMeta = portfolio
    ? `${currentGroup ? currentGroup.label || "—" : "—"} · ${fmtNum(L, portfolio.currentProjectCount)}/${fmtNum(L, portfolio.totalProjectCount)}`
    : (view.portfolioError || "—");

  const dueRows = view.due.map((risk) => `
    <div class="wb-agenda">
      <span class="wb-agenda__time mono" title="${esc(risk.responseDueDate || "")}" data-served="${esc(risk.responseDueDate || "")}">${esc(risk.responseDueDate ? fmtDateShort(L, risk.responseDueDate) : "—")}</span>
      <div>
        <div class="wb-agenda__title truncate" title="${esc(risk.title || "")}">${esc(risk.title || "—")}</div>
        <div class="wb-agenda__meta truncate" title="${esc([risk.riskId, risk.responseOwner, risk.responseStrategy].filter(Boolean).join(" · "))}">${esc([risk.riskId, risk.responseOwner, risk.responseStrategy].filter(Boolean).join(" · ") || "—")}</div>
      </div>
      <span class="wb-agenda__tag badge badge--danger mono" data-served="${esc(risk.exposureLevel || "")}">${esc(risk.exposureLevel || "—")}</span>
    </div>`).join("");

  const registerCards = view.register.map((row) => `
    <button class="card project-card" type="button" data-action="open-live-project" data-code="${esc(row.projectId)}" data-ctx-project="${esc(row.projectId)}" title="${esc(t(L, "ent.openProject", { code: row.projectId || "" }))}">
      <span class="project-card__top">
        <span><span class="project-card__code">${esc(row.projectId || "—")}</span><span class="project-card__name" style="display:block">${esc(row.name || "—")}</span></span>
        ${statusBadge(L, row.status)}
      </span>
      <span>
        <span class="project-card__meta"><span>${esc(t(L, "ent.domain"))}</span>${servedValue(row.domain)}</span>
        <span class="project-card__meta"><span>${esc(t(L, "scn.revisionCol"))}</span>${servedValue(row.revision)}</span>
      </span>
      <span class="project-card__meta">
        <span style="display:inline-flex;align-items:center;gap:4px">${icon("calendar", "icon-xs")}${esc(t(L, "common.start"))} ${esc(fmtDateShort(L, row.startDate))}</span>
        <span>${esc(t(L, "wb.checkout"))} ${servedValue(row.checkoutState)}</span>
      </span>
    </button>`).join("");

  const studioRows = view.studios.map((studio) => {
    const capability = [studio.intent, studio.service].filter(Boolean).join(" · ");
    return `
      <div class="action-item">
        <span class="action-item__icon${studio.canExecute ? " action-item__icon--warn" : ""}">${icon(studio.canOpen ? "external" : "lock", "icon-sm")}</span>
        <span class="action-item__text"><span class="t truncate" title="${esc(studio.id || "")}">${esc(studio.id || "—")}</span><span class="s truncate" title="${esc(capability)}">${esc(capability || "—")}</span></span>
        <span class="badge badge--neutral mono" data-served="${esc(studio.status || "")}" title="${esc(studio.blockedReason || "")}">${esc(studio.status || "—")}</span>
      </div>
      ${studio.blockedReason ? `<div class="context-note">${icon("alert", "icon-sm")}<span class="truncate" title="${esc(studio.blockedReason)}">${esc(studio.blockedReason)}</span></div>` : ""}`;
  }).join("");

  const pulseCells = (portfolio ? portfolio.portfolios : []).map((group) => `
    <div class="pulse__cell" title="${esc(group.source || "")}">
      <div class="pulse__value" data-served="${esc(group.projectCount == null ? "" : String(group.projectCount))}">${esc(fmtNum(L, group.projectCount))}</div>
      <div class="pulse__label">${esc(group.label || group.key || "—")}</div>
    </div>`).join("");

  /* The switch is the selection route's own group list — served keys, served labels, and the
     route's stated provenance in the title — with the served `current` preselected. The count is
     deliberately not repeated in the option: the cell above carries that number for the same key,
     and one value painted twice is two chances to paint it wrong. No option exists that the route
     did not answer, so an unknown key cannot be chosen from this control. */
  const groupControl = portfolio ? `
    <label class="sr-only" for="wb-group">${esc(t(L, "wb.groupLabel"))}</label>
    <select class="select" id="wb-group" style="width:auto" data-action="wb-group" aria-label="${esc(t(L, "wb.groupLabel"))}" ${action && action.pending ? "disabled" : ""} title="${esc(t(L, "wb.groupHint"))}">
      ${portfolio.portfolios.map((group) => `<option value="${esc(group.key || "")}" data-served="${esc(group.key || "")}" title="${esc(group.source || "")}" ${group.key && group.key === portfolio.current ? "selected" : ""}>${esc(group.label || group.key || "—")}</option>`).join("")}
    </select>` : "";

  /* A refusal prints the code the route chose, word for word: PORTFOLIO_REQUEST_INVALID,
     PORTFOLIO_KEY_UNKNOWN, PORTFOLIO_STORE_UNAVAILABLE, or the store's own message. A success that
     came back without a re-read naming the group states nothing here either — the section frame
     below it is what says what the re-read answered. */
  const groupNote = action && !(action.ok && !action.key)
    ? `<div class="context-note" style="margin-top:8px">${icon(action.pending ? "clock" : action.ok ? "check" : "alert", "icon-sm")}<span data-served="${esc(action.code || "")}">${esc(
      action.pending
        ? t(L, "wb.groupPending")
        : action.ok
          ? t(L, "wb.groupOk", { current: action.key })
          : t(L, "wb.groupRefused", { code: action.code || "REFUSED" }),
    )}</span></div>`
    : "";

  return `<div class="page">
    <div class="wb-hero">
      <section class="card wb-hello" data-wb-section="context" aria-labelledby="wb-greeting">
        ${contextFrame || `
        <div>
          <p class="wb-hello__eyebrow">${esc(t(L, "wb.eyebrow"))} · ${esc(t(L, "common.dataDate"))} ${esc(fmtDate(L, view.dataDate))}</p>
          <h1 id="wb-greeting" data-served="${esc(view.projectName || "")}">${esc(view.projectName || view.projectId || t(L, "nav.workbench"))}</h1>
          <p class="wb-hello__sub">${esc(t(L, "wb.liveNote"))}</p>
          <div class="wb-resume">
            <span class="wb-resume__icon">${icon("gantt")}</span>
            <span class="wb-resume__text">
              <span class="t truncate" data-served="${esc(view.projectId || "")}">${esc(view.projectId || "—")}</span>
              <span class="s truncate" title="${esc([view.environment, view.contract, view.dateSystem].filter(Boolean).join(" · "))}">${esc(t(L, "ai.scopeLine", {
                project: view.projectId || "—",
                environment: view.environment || "—",
                read: servedFlag(L, permissions.canRead),
                propose: servedFlag(L, permissions.canPropose),
              }))}</span>
            </span>
            <a class="btn btn--sm" href="#/engineering/activities">${esc(t(L, "ent.openEngineering"))}${icon("arrow-right", "icon-xs icon-directional")}</a>
          </div>
        </div>
        <p class="wb-brandline">${esc(t(L, "wb.brandline"))}</p>`}
      </section>

      <section class="card wb-today" aria-labelledby="wb-today-h">
        <div class="row" style="justify-content:space-between">
          <h2 id="wb-today-h" class="card__title">${icon("flag", "icon-sm")}${esc(t(L, "wb.due"))}</h2>
          <span class="caps-label mono" title="${esc(view.risksContract || "")}">${esc(view.risksContract || "—")}</span>
        </div>
        <div class="wb-today__list" data-wb-section="risks">
          ${risksFrame || dueRows}
        </div>
        ${risksFrame || !view.due.length ? "" : `<p class="context-note">${icon("clock", "icon-sm")}<span>${esc(t(L, "wb.dueMore", { shown: view.due.length, total: view.dueCount }))}</span></p>`}
      </section>
    </div>

    <div class="wb-envs" aria-labelledby="wb-env-h">
      <span class="sr-only" id="wb-env-h">${esc(t(L, "wb.envTitle"))}</span>
      <a class="card env-card" href="#/engineering/activities">
        <span class="env-card__icon">${icon("network")}</span>
        <span>
          <h3>${esc(t(L, "wb.envEngineering"))}</h3>
          <p>${esc(t(L, "wb.envEngineeringDesc"))}</p>
          <span class="env-card__meta"><span>${esc(t(L, "ai.environment"))}</span><span>·</span><span class="mono" data-served="${esc(view.environment || "")}">${esc(view.environment || "—")}</span></span>
        </span>
      </a>
      <a class="card env-card" href="#/enterprise">
        <span class="env-card__icon env-card__icon--copper">${icon("building")}</span>
        <span>
          <h3>${esc(t(L, "wb.envEnterprise"))}</h3>
          <p>${esc(t(L, "wb.envEnterpriseDesc"))}</p>
          <span class="env-card__meta"><span>${esc(t(L, "common.portfolio"))}</span><span>·</span><span class="mono" data-served="${esc(portfolioMeta)}">${esc(portfolioMeta)}</span></span>
        </span>
      </a>
      <a class="card env-card" href="#/assistant">
        <span class="env-card__icon env-card__icon--ai">${icon("spark")}</span>
        <span>
          <h3>${esc(t(L, "wb.envAi"))}</h3>
          <p>${esc(t(L, "wb.envAiDesc"))}</p>
          <span class="env-card__meta"><span>${esc(t(L, "ai.proposeCol"))}</span><span>·</span><span class="mono" data-served="${esc(String(permissions.canPropose ?? ""))}">${esc(servedFlag(L, permissions.canPropose))}</span><span>·</span><span class="mono" data-served="${esc(String(view.reads.studios))}">${esc(fmtNum(L, view.reads.studios))}</span></span>
        </span>
      </a>
    </div>

    <div class="wb-grid">
      <section class="card">
        <div class="card__head">
          <h2 class="card__title">${icon("pin", "icon-sm")}${esc(t(L, "wb.register"))} · ${esc(fmtNum(L, view.registerCount))}</h2>
          <span class="caps-label">${esc(t(L, "wb.registerSub"))}</span>
        </div>
        <div class="card__body" data-wb-section="register">
          ${registerFrame || `<div class="project-grid">${registerCards}</div>
          <p class="context-note">${icon("layers", "icon-sm")}<span>${esc(t(L, "wb.registerMore", { count: view.registerCount, shown: view.register.length }))}</span></p>`}
        </div>
      </section>

      <div class="stack">
        <section class="card">
          <div class="card__head">
            <h2 class="card__title">${icon("network", "icon-sm")}${esc(t(L, "ai.studios"))}</h2>
            <span class="caps-label">${esc(t(L, "ai.studiosSub", { contract: view.contract || "—" }))}</span>
          </div>
          <div class="card__body" style="padding-block:6px" data-wb-section="studios">
            <div class="action-list">${studiosFrame || studioRows}</div>
          </div>
        </section>

        <section class="card">
          <div class="card__head">
            <h2 class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "wb.pulse"))}</h2>
            <span class="caps-label mono" title="${esc(portfolio ? portfolio.contract || "" : view.portfolioError || "")}">${esc(portfolio ? portfolio.contract || "—" : view.portfolioError || "—")}</span>
          </div>
          <div class="card__body" data-wb-section="portfolio">
            ${portfolioFrame || `<div class="pulse">${pulseCells}</div>
            <p class="context-note">${icon("layers", "icon-sm")}<span>${esc(t(L, "wb.pulseNote", {
              current: portfolio.current || "—",
              persisted: servedFlag(L, portfolio.persisted),
              shown: fmtNum(L, portfolio.currentProjectCount),
              total: fmtNum(L, portfolio.totalProjectCount),
            }))}</span></p>
            ${groupControl}`}
            ${groupNote}
          </div>
        </section>
      </div>
    </div>
  </div>`;
}

/* ============================== Engineering ============================== */

const ENG_TABS = [
  ["wbs", "eng.tabWbs", "layers"],
  ["activities", "eng.tabActivities", "table"],
  ["gantt", "eng.tabGantt", "gantt"],
  ["resources", "eng.tabResources", "users"],
  ["costs", "eng.tabCosts", "coins"],
  ["progress", "eng.tabProgress", "chart"],
  ["calendars", "eng.tabCalendars", "calendar"],
  ["reports", "eng.tabReports", "doc"],
];

export function renderEngineering(state, sub = "activities") {
  const L = state.lang;
  const askAi = `<button class="btn btn--sm btn--primary" type="button" data-action="open-assistant">${icon("spark", "icon-xs")}<span>${esc(t(L, "eng.askAi"))}</span></button>`;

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
          <button class="layout-chip" type="button" data-action="demo-toast" data-msg="layout">${icon("layers", "icon-xs")}${esc(t(L, "eng.layout"))}: ${esc(tr(L, project.layout))}${icon("chevron-down", "icon-xs")}</button>
          <button class="btn btn--ghost btn--sm" type="button" data-action="demo-toast" data-msg="share">${icon("external", "icon-xs")}<span>${esc(t(L, "eng.share"))}</span></button>
          ${askAi}
        </div>
      </div>
      <nav class="eng-nav" aria-label="Engineering workspace">
        ${ENG_TABS.map(([key, label, ic]) => `<a href="#/engineering/${key}" ${sub === key || (key === "reports" && sub === "report") ? 'aria-current="page"' : ""}>${icon(ic, "icon-xs")}${esc(t(L, label))}${key === "activities" ? '<span class="count">17</span>' : ""}</a>`).join("")}
      </nav>
    </header>
    ${renderEngToolbar(state, sub)}
    <div class="workspace">
      ${renderEngContent(state, sub)}
    </div>
  </div>`;
}

function renderEngToolbar(state, sub) {
  const L = state.lang;
  if (sub === "resources" || sub === "costs" || sub === "progress" || sub === "calendars") return "";
  const showTableTools = sub === "wbs" || sub === "activities" || sub === "gantt";
  if (!showTableTools) return "";
  const s = state.eng;
  const chips = [
    ["all", "eng.filterAll"],
    ["active", "eng.filterActive"],
    ["critical", "eng.filterCritical"],
    ["complete", "eng.filterComplete"],
  ];
  return `<div class="toolbar" role="toolbar" aria-label="Activity tools">
    <div class="search-input">
      ${icon("search", "icon-sm")}
      <label class="sr-only" for="eng-search">${esc(t(L, "common.searchActivities"))}</label>
      <input class="input" id="eng-search" data-role="eng-search" data-action="eng-search" type="search" placeholder="${esc(t(L, "common.searchActivities"))}" value="${esc(s.filter)}" autocomplete="off" />
    </div>
    <div class="toolbar__group" role="group" aria-label="${esc(t(L, "common.filter"))}">
      ${chips.map(([key, label]) => `<button class="chip" type="button" data-action="eng-status" data-status="${key}" aria-pressed="${s.status === key}">${esc(t(L, label))}</button>`).join("")}
      ${s.filter || s.status !== "all" || s.criticalOnly ? `<button class="btn btn--ghost btn--sm" type="button" data-action="clear-filters">${icon("close", "icon-xs")}${esc(t(L, "common.clear"))}</button>` : ""}
    </div>
    <div class="toolbar__spacer"></div>
    <label class="sr-only" for="group-by">${esc(t(L, "eng.groupBy"))}</label>
    <select class="select" id="group-by" data-action="eng-group" style="height:var(--cubi-control-h-sm);width:auto;font-size:11px" aria-label="${esc(t(L, "eng.groupBy"))}">
      <option value="wbs" ${s.group === "wbs" ? "selected" : ""}>${esc(t(L, "eng.groupBy"))}: WBS</option>
      <option value="none" ${s.group === "none" ? "selected" : ""}>${esc(t(L, "eng.groupBy"))}: —</option>
    </select>
    <button class="btn btn--sm" type="button" data-action="columns">${icon("columns", "icon-xs")}<span>${esc(t(L, "common.columns"))}</span></button>
    <div class="segmented" role="group" aria-label="${esc(t(L, "common.density"))}">
      ${["compact", "standard", "comfortable"].map((d) => `<button type="button" data-action="density" data-density="${d}" aria-pressed="${state.density === d}" title="${esc(t(L, `common.${d}`))}">${esc(t(L, `common.${d}`))}</button>`).join("")}
    </div>
    <button class="btn btn--sm btn--primary" type="button" data-action="add-activity">${icon("plus", "icon-xs")}<span>${esc(t(L, "eng.addActivity"))}</span></button>
  </div>`;
}

function renderEngContent(state, sub) {
  if (sub === "resources") return renderResources(state);
  if (sub === "costs") return renderCosts(state);
  if (sub === "progress") return renderProgress(state);
  if (sub === "calendars") return renderCalendars(state);
  if (sub === "reports") return renderEngReports(state);
  return renderScheduleWorkspace(state, sub);
}

function filteredActivities(state) {
  const s = state.eng;
  const q = s.filter.trim().toLowerCase();
  return activities.filter((a) => {
    if (s.status === "active" && a.status !== "active") return false;
    if (s.status === "complete" && a.status !== "complete") return false;
    if ((s.status === "critical" || s.criticalOnly) && !a.critical) return false;
    if (q) {
      const hay = `${a.id} ${_en(a.name)} ${a.name.fa}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  }).sort((a, b) => {
    const key = s.sort.key;
    const dir = s.sort.dir;
    let av; let bv;
    switch (key) {
      case "name": av = _en(a.name).toLowerCase(); bv = _en(b.name).toLowerCase(); break;
      case "duration": av = a.duration; bv = b.duration; break;
      case "start": av = a.start; bv = b.start; break;
      case "finish": av = a.finish; bv = b.finish; break;
      case "pct": av = a.pct; bv = b.pct; break;
      case "float": av = a.float; bv = b.float; break;
      case "cost": av = a.cost; bv = b.cost; break;
      default: av = a.id; bv = b.id;
    }
    if (av < bv) return -1 * dir;
    if (av > bv) return 1 * dir;
    return a.id.localeCompare(b.id);
  });
}

const _en = (v) => (v && typeof v === "object" ? v.en : v);

function visibleRows(state) {
  const list = filteredActivities(state);
  if (state.eng.group !== "wbs") return { rows: list, groups: null };
  const groups = [];
  for (const w of wbs) {
    const items = list.filter((a) => a.wbs === w.id);
    if (items.length) groups.push({ wbs: w, items });
  }
  return { rows: list, groups };
}

function sortHeader(state, key, label, extra = "") {
  const active = state.eng.sort.key === key;
  return `<th class="${extra}" data-sortable data-action="sort" data-key="${key}" aria-sort="${active ? (state.eng.sort.dir === 1 ? "ascending" : "descending") : "none"}"><span class="th-inner">${esc(label)}<span class="sort-ind" aria-hidden="true">${active ? (state.eng.sort.dir === 1 ? "▲" : "▼") : "↕"}</span></span></th>`;
}

function activityRow(state, a, { compact = false, indent = false } = {}) {
  const L = state.lang;
  const selected = state.eng.selectedId === a.id;
  const col = state.eng.columns;
  return `<tr class="${selected ? "is-selected" : ""} ${a.critical ? "is-critical" : ""}" data-action="select-activity" data-id="${a.id}" data-ctx-activity="${a.id}" aria-selected="${selected}">
    <td class="cell-sel"><input type="checkbox" aria-label="${esc(t(L, "common.selectAll"))} ${a.id}" data-action="row-select" data-id="${a.id}" ${selected ? "checked" : ""} /></td>
    <td><span class="id">${a.id}</span></td>
    <td style="max-width:240px">
      <span class="act-name">${indent ? '<span class="wbs-indent">↳</span>' : ""}
        <button type="button" class="btn--ghost" style="border:0;background:none;padding:0;font:inherit;color:inherit;cursor:pointer;text-align:start;overflow:hidden;text-overflow:ellipsis" data-action="open-details" data-id="${a.id}">${esc(tr(L, a.name))}</button>
      </span>
    </td>
    ${col.wbs && !compact ? `<td class="tertiary">${a.wbs}</td>` : ""}
    <td class="num">${a.kind === "milestone" ? "0" : `${fmtNum(L, a.duration)} ${L === "fa" ? "روز" : "d"}`}</td>
    <td class="num">${esc(fmtDateShort(L, a.start))}</td>
    <td class="num">${esc(fmtDateShort(L, a.finish))}</td>
    ${col.pct ? `<td class="num"><span class="pct-cell"><span>${pct(L, a.pct)}</span><span class="mini-bar"><span style="width:${a.pct}%"></span></span></span></td>` : ""}
    <td class="num ${a.float === 0 ? "float-zero" : ""}">${a.kind === "milestone" ? "0" : fmtNum(L, a.float)}${a.critical ? " " + icon("alert", "icon-xs") : ""}</td>
    ${col.baseline && !compact ? `<td class="num">${esc(fmtDateShort(L, a.baselineFinish))}</td>` : ""}
    ${col.cost && !compact ? `<td class="num">${esc(money(L, a.cost, { compact: true }))}</td>` : ""}
    ${col.status && !compact ? `<td>${statusBadge(L, a.status)}</td>` : ""}
    <td class="row-actions"><button type="button" aria-label="${esc(t(L, "common.more"))}" data-action="context-menu" data-id="${a.id}">${icon("more", "icon-xs")}</button></td>
  </tr>`;
}

function summaryRow(state, w, count, compact = false) {
  const L = state.lang;
  const col = state.eng.columns;
  return `<tr class="is-summary" data-action="toggle-group" data-wbs="${w.id}">
    <td class="cell-sel"></td>
    <td><span class="pkg-code">${w.code}</span></td>
    <td><span class="wbs-name">${esc(tr(L, w.name))}</span> <span class="badge badge--outline" style="margin-inline-start:6px">${count}</span></td>
    ${col.wbs && !compact ? "<td></td>" : ""}
    <td class="num">—</td>
    <td class="num">${esc(fmtDateShort(L, w.start))}</td>
    <td class="num">${esc(fmtDateShort(L, w.finish))}</td>
    ${col.pct ? `<td class="num">${pct(L, w.pct)}</td>` : ""}
    <td class="num">—</td>
    ${col.baseline && !compact ? "<td></td>" : ""}
    ${col.cost && !compact ? `<td class="num">${esc(money(L, w.cost, { compact: true }))}</td>` : ""}
    ${col.status && !compact ? "<td></td>" : ""}
    <td></td>
  </tr>`;
}

function renderMobileActivityList(state) {
  const L = state.lang;
  const { rows, groups } = visibleRows(state);
  if (!rows.length) {
    return `<div class="state-box">
      <span class="state-box__icon">${icon("search", "icon-lg")}</span>
      <h3>${esc(t(L, "common.noResults"))}</h3>
      <p>${esc(t(L, "common.noResultsDesc"))}</p>
      <button class="btn btn--sm" type="button" data-action="clear-filters">${esc(t(L, "common.clear"))}</button>
    </div>`;
  }

  const card = (a) => `<button class="m-act ${a.critical ? "m-act--critical" : ""}" type="button" data-action="open-details" data-id="${a.id}">
    <span class="m-act__top">
      <span class="m-act__id mono">${a.id}</span>
      <span class="m-act__badges">${statusBadge(L, a.status)}${a.critical ? `<span class="badge badge--danger">${esc(t(L, "common.critical"))}</span>` : ""}</span>
    </span>
    <span class="m-act__name">${esc(tr(L, a.name))}</span>
    <span class="m-act__meta">${esc(fmtDateShort(L, a.start))} → ${esc(fmtDateShort(L, a.finish))} · ${a.kind === "milestone" ? esc(t(L, "common.milestone")) : `${fmtNum(L, a.duration)} ${L === "fa" ? "روز" : "d"}`} · ${esc(t(L, "common.float"))} ${fmtNum(L, a.float)}</span>
    <span class="m-act__progress"><span class="progress"><span style="width:${a.pct}%"></span></span><span>${pct(L, a.pct)}</span></span>
  </button>`;

  const body = groups
    ? groups.map((g) => `<div class="m-act-group"><div class="m-act-group__head"><span class="mono">${g.wbs.code}</span><span>${esc(tr(L, g.wbs.name))}</span><span class="badge badge--outline">${g.items.length}</span></div>${g.items.map(card).join("")}</div>`).join("")
    : rows.map(card).join("");

  return `<div class="m-act-list">${body}</div>`;
}

function renderActivityTable(state, opts = {}) {
  if (state.device === "mobile") return renderMobileActivityList(state);
  return renderActivityTableBody(state, opts);
}

function renderActivityTableBody(state, { compact = false, withToolbar = true } = {}) {
  const L = state.lang;
  const { rows, groups } = visibleRows(state);
  const col = state.eng.columns;
  const bodyRows = groups
    ? groups.map((g) => summaryRow(state, g.wbs, g.items.length, compact) + g.items.map((a) => activityRow(state, a, { compact, indent: true })).join("")).join("")
    : rows.map((a) => activityRow(state, a, { compact })).join("");

  if (!rows.length) {
    return `<div class="dt-wrap"><div class="state-box">
      <span class="state-box__icon">${icon("search", "icon-lg")}</span>
      <h3>${esc(t(L, "common.noResults"))}</h3>
      <p>${esc(t(L, "common.noResultsDesc"))}</p>
      <button class="btn btn--sm" type="button" data-action="clear-filters">${esc(t(L, "common.clear"))}</button>
    </div></div>`;
  }

  return `<div class="dt-wrap" ${withToolbar ? "" : 'style="border:1px solid var(--cubi-border-subtle);border-radius:8px"'}>
    <table class="dt" aria-label="${esc(t(L, "common.activityName"))}">
      <caption class="sr-only">${esc(t(L, "eng.demoTitle"))} — ${esc(t(L, "common.activityName"))}</caption>
      <thead>
        <tr>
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
          ${col.status && !compact ? `<th>${esc(t(L, "common.status"))}</th>` : ""}
          <th class="center" style="width:34px"><span class="sr-only">${esc(t(L, "common.actions"))}</span></th>
        </tr>
      </thead>
      <tbody>${bodyRows}</tbody>
    </table>
  </div>`;
}

function ganttRows(state) {
  const { groups } = visibleRows(state);
  if (!groups) return filteredActivities(state).map((a) => ({ type: "activity", a }));
  const out = [];
  for (const g of groups) {
    out.push({ type: "summary", w: g.wbs, count: g.items.length });
    for (const a of g.items) out.push({ type: "activity", a });
  }
  return out;
}

function renderGantt(state) {
  const L = state.lang;
  const zoomScale = state.eng.zoom === "week" ? 1.55 : 1;
  const wide = state.eng.view === "gantt";
  const baseW = wide
    ? Math.max(980, Math.min(2200, (typeof window !== "undefined" ? window.innerWidth - 140 : 1100)))
    : G_W;
  const W = Math.round(baseW * zoomScale);
  const gx = (iso) => (GX(iso) / G_W) * baseW * zoomScale;
  const dayW = (DAY_W / G_W) * baseW * zoomScale;
  const rows = ganttRows(state);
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

  const rowH = { comfortable: 44, standard: 36, compact: 29 }[state.density] || 29;
  const indexOf = new Map();
  rows.forEach((r, i) => { if (r.type === "activity") indexOf.set(r.a.id, i); });

  let bars = "";
  rows.forEach((r, i) => {
    const top = i * rowH;
    if (r.type === "summary") {
      const x = gx(r.w.start);
      const w = Math.max(6, gx(r.w.finish) + dayW - x);
      bars += `<div class="gantt-bar gantt-bar--summary" style="left:${x}px;width:${w}px;top:${top + (rowH - 7) / 2}px" title="${esc(tr(L, r.w.name))}"></div>`;
      return;
    }
    const a = r.a;
    const x = gx(a.start);
    const w = Math.max(4, gx(a.finish) + dayW - x);
    const y = top;
    if (a.kind === "milestone") {
      bars += `<div class="gantt-milestone ${a.critical ? "is-critical-m" : ""}" style="left:${x - 5}px;top:${y + (rowH - 11) / 2}px" role="img" aria-label="${esc(tr(L, a.name))} ${esc(fmtDate(L, a.finish))}"></div>`;
      if (state.eng.selectedId === a.id) bars += `<div class="gantt-bar__label" style="left:${x + 9}px;top:${y + rowH / 2 - 6}px">${esc(tr(L, a.name))}</div>`;
    } else {
      const classes = `gantt-bar ${a.critical ? "gantt-bar--critical" : ""} ${state.eng.selectedId === a.id ? "is-selected" : ""}`;
      const pctW = (w * a.pct) / 100;
      bars += `<div class="${classes}" style="left:${x}px;width:${w}px;top:${y + (rowH - 12) / 2}px" data-action="open-details" data-id="${a.id}" title="${esc(tr(L, a.name))} · ${a.id} · ${esc(fmtDate(L, a.start))} → ${esc(fmtDate(L, a.finish))} · ${pct(L, a.pct)}" tabindex="0" role="button" aria-label="${esc(tr(L, a.name))}">
        <span class="gantt-bar__pct" style="width:${pctW}px"></span>
        ${wide || state.eng.selectedId === a.id ? `<span class="gantt-bar__label">${esc(a.id)} · ${esc(tr(L, a.name))}</span>` : ""}
      </div>`;
      bars += `<div class="gantt-baseline" style="left:${gx(a.start)}px;width:${Math.max(4, gx(a.baselineFinish) + dayW - gx(a.start))}px;top:${y + (rowH - 4) / 2 + 10}px" title="${esc(t(L, "common.baseline"))}: ${esc(fmtDate(L, a.baselineFinish))}"></div>`;
    }
  });

  let linkPaths = "";
  for (const lk of links) {
    const from = activities.find((x) => x.id === lk.from);
    const to = activities.find((x) => x.id === lk.to);
    const fi = indexOf.get(lk.from); const ti = indexOf.get(lk.to);
    if (!from || !to || fi == null || ti == null) continue;
    const y1 = fi * rowH + rowH / 2;
    const y2 = ti * rowH + rowH / 2;
    let x1; let x2;
    if (lk.type === "SS") { x1 = gx(from.start); x2 = gx(to.start); } else { x1 = gx(from.finish) + dayW; x2 = gx(to.start); }
    const mid = Math.max(x1 + 6, x2 - 8);
    const d = `M${x1} ${y1} H${mid} V${y2} H${x2}`;
    linkPaths += `<path class="${lk.critical ? "is-critical-link" : ""}" d="${d}" marker-end="url(#arrow${lk.critical ? "C" : ""})"/>`;
  }

  const todayX = gx("2026-11-20");
  const totalH = rows.length * rowH;

  return `<div class="gantt" role="img" aria-label="Gantt chart" style="width:${W}px">
    <svg width="0" height="0" aria-hidden="true" style="position:absolute"><defs>
      <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0 L8 4 L0 8 z" fill="var(--cubi-gantt-link)"/></marker>
      <marker id="arrowC" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0 L8 4 L0 8 z" fill="var(--cubi-gantt-critical)"/></marker>
    </defs></svg>
    <div class="gantt__header">
      <div class="gantt__months" style="grid-template-columns:${months.map((m) => `${m.width}fr`).join(" ")}">
        ${months.map((m) => `<span style="text-align:center">${esc(m.label)}${m.label === (L === "fa" ? "ژانویه" : "Jan") ? ` ${m.year}` : ""}</span>`).join("")}
      </div>
      <div class="gantt__ticks" style="position:relative">
        ${ticks.map((tk) => `<span style="position:absolute;left:${tk.left}px">${esc(tk.label)}</span>`).join("")}
      </div>
    </div>
    <div class="gantt__body" style="height:${totalH}px">
      ${rows.map((r, i) => `<div class="gantt__row ${r.type === "summary" ? "is-summary" : ""} ${r.type === "activity" && state.eng.selectedId === r.a.id ? "is-selected" : ""}" style="height:${rowH}px" ${r.type === "activity" ? `data-action="select-activity" data-id="${r.a.id}" data-ctx-activity="${r.a.id}"` : ""}></div>`).join("")}
      <div class="gantt__gridlines" style="grid-template-columns:${months.map((m) => `${m.width}fr`).join(" ")}">${months.map(() => "<span></span>").join("")}</div>
      <div class="gantt__today" style="left:${todayX}px"></div>
      <div class="gantt__today-label" style="left:${todayX}px">${esc(t(L, "gantt.today"))}</div>
      ${bars}
      <svg class="gantt-links" width="${W}" height="${totalH}" viewBox="0 0 ${W} ${totalH}" aria-hidden="true">${linkPaths}</svg>
    </div>
  </div>`;
}

function renderScheduleWorkspace(state, sub) {
  const L = state.lang;
  const view = state.eng.view;

  const table = renderActivityTable(state, { compact: view !== "table" || state.device === "mobile" });
  const gantt = renderGantt(state);

  const head = `<div class="row row--wrap" style="padding:6px 12px;border-bottom:1px solid var(--cubi-border-subtle);background:var(--cubi-bg-surface);gap:10px">
    <div class="segmented" role="group" aria-label="${esc(t(L, "common.columns"))}">
      <button type="button" data-action="eng-view" data-view="table" aria-pressed="${view === "table" || (state.device === "mobile" && view === "split")}">${icon("table", "icon-xs")}${esc(t(L, "eng.viewTable"))}</button>
      <button type="button" data-action="eng-view" data-view="split" aria-pressed="${view === "split"}">${icon("split", "icon-xs")}${esc(t(L, "eng.viewSplit"))}</button>
      <button type="button" data-action="eng-view" data-view="gantt" aria-pressed="${view === "gantt"}">${icon("gantt", "icon-xs")}${esc(t(L, "eng.viewGantt"))}</button>
    </div>
    <span class="caps-label" style="margin-inline-start:4px">${esc(t(L, "common.showing"))} ${fmtNum(L, filteredActivities(state).length)} ${esc(t(L, "common.rows"))} ${esc(t(L, "eng.filteredFrom", { n: activities.length }))}</span>
    <div class="spacer"></div>
    ${view !== "table" ? `<span class="view-timescale"><span class="caps-label">${esc(t(L, "gantt.zoom"))}</span>
    <div class="segmented" role="group" aria-label="${esc(t(L, "gantt.zoom"))}">
      <button type="button" data-action="gantt-zoom" data-zoom="month" aria-pressed="${state.eng.zoom === "month"}">${esc(t(L, "gantt.month"))}</button>
      <button type="button" data-action="gantt-zoom" data-zoom="week" aria-pressed="${state.eng.zoom === "week"}">${esc(t(L, "gantt.week"))}</button>
    </div></span>` : ""}
    <button class="btn btn--sm" type="button" data-action="demo-toast" data-msg="filter">${icon("filter", "icon-xs")}<span>${esc(t(L, "common.filter"))}</span></button>
  </div>`;

  const legend = `<div class="gantt-legend" aria-label="Gantt legend">
    <span class="legend-item"><span class="legend-swatch legend-swatch--bar"></span>${esc(t(L, "common.activityName"))}</span>
    <span class="legend-item"><span class="legend-swatch legend-swatch--critical"></span>${esc(t(L, "gantt.criticalPath"))}</span>
    <span class="legend-item"><span class="legend-swatch legend-swatch--baseline"></span>${esc(t(L, "gantt.baselineBar"))}</span>
    <span class="legend-item"><span class="legend-swatch legend-swatch--milestone"></span>${esc(t(L, "common.milestone"))}</span>
    <span class="legend-item"><span class="legend-swatch legend-swatch--float"></span>${esc(t(L, "gantt.float"))}</span>
    <span class="spacer"></span>
    <span>${icon("info", "icon-xs")} ${esc(t(L, "gantt.relationships"))}: FS / SS</span>
  </div>`;

  return `${head}
    <div class="split ${view === "table" ? "split--table-only" : ""} ${view === "gantt" ? "split--gantt-only" : ""}" id="eng-split">
      <div class="split__pane split__pane--left" data-pane="left" tabindex="0" aria-label="${esc(t(L, "common.activityName"))}">${table}</div>
      <div class="split__resizer" data-action="resize-start" role="separator" aria-orientation="vertical" aria-label="Resize panes" tabindex="0"></div>
      <div class="split__pane split__pane--gantt" data-pane="gantt" tabindex="0" aria-label="Gantt chart">${gantt}${legend}</div>
    </div>`;
}

/* ============================== Details drawer ============================== */

export function renderActivityDrawer(state, id) {
  const L = state.lang;
  const a = activities.find((x) => x.id === id);
  if (!a) return "";
  const d = activityDetails[id] || null;
  const tab = state.eng.detailTab;
  const tabs = [
    ["general", "common.general"],
    ["relationships", "common.relationships"],
    ["resources", "common.resources"],
    ["costs", "common.costs"],
  ];

  let body = "";
  if (tab === "general") {
    body = `
      <div class="detail-section">
        <div class="detail-grid">
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.activityId"))}</div><div class="detail-field__value mono">${a.id}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.status"))}</div><div class="detail-field__value">${statusBadge(L, a.status)}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.type"))}</div><div class="detail-field__value">${esc(d ? d.type : "Task")}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.wbs"))}</div><div class="detail-field__value">${esc(wbs.find((w) => w.id === a.wbs)?.code || a.wbs)} — ${esc(tr(L, wbs.find((w) => w.id === a.wbs)?.name))}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.start"))}</div><div class="detail-field__value">${esc(fmtDate(L, a.start))}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.finish"))}</div><div class="detail-field__value">${esc(fmtDate(L, a.finish))}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.duration"))}</div><div class="detail-field__value">${fmtNum(L, a.duration)} ${L === "fa" ? "روز" : "days"}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.float"))}</div><div class="detail-field__value ${a.float === 0 ? "strong" : ""}">${fmtNum(L, a.float)} ${L === "fa" ? "روز" : "days"}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.baseline"))}</div><div class="detail-field__value">${esc(fmtDate(L, a.baselineFinish))}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.pctComplete"))}</div><div class="detail-field__value">${pct(L, a.pct)}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "eng.costAccounts"))}</div><div class="detail-field__value">${esc(d ? d.costAccount : "—")}</div></div>
          <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.owner"))}</div><div class="detail-field__value">${esc(d ? d.responsible : "—")}</div></div>
        </div>
      </div>
      <div class="detail-section">
        <div class="caps-label" style="margin-bottom:6px">${esc(t(L, "common.details"))}</div>
        <p style="font-size:11.5px;color:var(--cubi-text-secondary);line-height:1.6">${esc(d ? tr(L, d.description) : "")}</p>
      </div>
      <div class="detail-section">
        <div class="evidence-box">${icon("cite", "icon-sm")}<span><strong>${esc(t(L, "common.verified"))}:</strong> ${esc(t(L, "eng.demoData"))}. ${esc(t(L, "eng.calendarNote"))}</span></div>
      </div>`;
  } else if (tab === "relationships") {
    const preds = d ? d.predecessors : [];
    const succs = d ? d.successors : [];
    const fmtRel = (r) => `<tr><td class="mono">${r.id}</td><td>${r.type}</td><td class="num">${r.lag}</td><td>${r.critical ? `<span class="badge badge--danger">${esc(t(L, "common.critical"))}</span>` : "—"}</td><td class="num">${esc(fmtDateShort(L, activities.find((x) => x.id === r.id)?.finish))}</td></tr>`;
    body = `
      <div class="detail-section">
        <div class="caps-label" style="margin-bottom:6px">${esc(t(L, "common.predecessor"))}</div>
        <table class="detail-table"><thead><tr><th>ID</th><th>${esc(t(L, "common.type"))}</th><th class="num">${esc(t(L, "common.lag"))}</th><th>${esc(t(L, "common.status"))}</th><th class="num">${esc(t(L, "common.finish"))}</th></tr></thead>
        <tbody>${preds.length ? preds.map(fmtRel).join("") : `<tr><td colspan="5" class="tertiary">${esc(t(L, "common.notAvailable"))}</td></tr>`}</tbody></table>
        <div class="caps-label" style="margin:14px 0 6px">${esc(t(L, "common.successor"))}</div>
        <table class="detail-table"><thead><tr><th>ID</th><th>${esc(t(L, "common.type"))}</th><th class="num">${esc(t(L, "common.lag"))}</th><th>${esc(t(L, "common.status"))}</th><th class="num">${esc(t(L, "common.finish"))}</th></tr></thead>
        <tbody>${succs.length ? succs.map(fmtRel).join("") : `<tr><td colspan="5" class="tertiary">${esc(t(L, "common.notAvailable"))}</td></tr>`}</tbody></table>
      </div>
      <div class="detail-section">
        <button class="btn btn--sm" type="button" data-action="demo-toast" data-msg="locked" aria-disabled="true" style="pointer-events:none;opacity:.55">${icon("plus", "icon-xs")}${esc(t(L, "eng.addSuccessor"))}</button>
        <p class="field-hint" style="margin-top:6px">${esc(t(L, "eng.editDisabled"))}</p>
      </div>`;
  } else if (tab === "resources") {
    const res = d ? d.resources : [];
    body = `<div class="detail-section">
      <table class="detail-table"><thead><tr><th>${esc(t(L, "common.name"))}</th><th class="num">${esc(t(L, "common.units"))}</th><th class="num">${esc(t(L, "common.rate"))}</th><th class="num">${esc(t(L, "common.cost"))}</th></tr></thead>
      <tbody>${res.map((r) => `<tr><td>${esc(tr(L, r.name))}<div class="tertiary" style="font-size:9.5px">${pct(L, r.pct)} ${esc(t(L, "common.complete"))}</div></td><td class="num">${r.units}</td><td class="num">${esc(r.rate)}</td><td class="num">${esc(money(L, r.cost, { compact: true }))}</td></tr>`).join("")}</tbody></table>
    </div>
    <div class="detail-section"><div class="context-note">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.calendarNote"))}</span></div></div>`;
  } else {
    const c = d ? d.cost : { budget: a.cost, actual: Math.round(a.cost * a.pct / 100), committed: 0, forecast: a.cost };
    body = `<div class="detail-section">
      <div class="detail-grid">
        <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.budget"))}</div><div class="detail-field__value strong">${esc(money(L, c.budget))}</div></div>
        <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.actual"))}</div><div class="detail-field__value">${esc(money(L, c.actual))}</div></div>
        <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.forecast"))}</div><div class="detail-field__value">${esc(money(L, c.forecast))}</div></div>
        <div class="detail-field"><div class="detail-field__label">${esc(t(L, "common.variance"))}</div><div class="detail-field__value" style="color:var(--cubi-danger)">${esc(money(L, c.budget - c.forecast))}</div></div>
      </div>
      <div style="margin-top:12px">
        <div class="row" style="justify-content:space-between;font-size:10.5px"><span>${esc(t(L, "common.actual"))}</span><span>${esc(money(L, c.actual, { compact: true }))} / ${esc(money(L, c.budget, { compact: true }))}</span></div>
        <div class="progress" style="margin-top:4px"><span style="width:${(c.actual / c.budget) * 100}%"></span></div>
      </div>
    </div>`;
  }

  return `<div class="overlay is-visible" data-action="close-drawer"></div>
  <aside class="drawer is-open" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
    <div class="drawer__head">
      <div style="flex:1;min-width:0">
        <div class="detail-hero__title"><h2 id="drawer-title">${esc(tr(L, a.name))}</h2>${statusBadge(L, a.status)}${a.critical ? `<span class="badge badge--danger">${esc(t(L, "common.critical"))}</span>` : ""}</div>
        <div class="detail-hero__meta"><span class="mono">${a.id}</span><span class="dot-sep"></span><span>${esc(tr(L, project.name))}</span><span class="dot-sep"></span><span>${esc(t(L, "eng.detailsTitle"))}</span></div>
      </div>
      <button class="icon-btn" type="button" data-action="close-drawer" aria-label="${esc(t(L, "common.close"))}">${icon("close")}</button>
    </div>
    <div class="tabs detail-tabs" role="tablist">
      ${tabs.map(([key, label]) => `<button type="button" role="tab" id="tab-${key}" aria-selected="${tab === key}" aria-controls="tabpanel" data-action="detail-tab" data-tab="${key}">${esc(t(L, label))}</button>`).join("")}
    </div>
    <div class="drawer__body" id="tabpanel" role="tabpanel" aria-labelledby="tab-${tab}">${body}</div>
    <div class="drawer__foot">
      <span class="caps-label" style="display:flex;align-items:center;gap:5px">${icon("lock", "icon-xs")}${esc(t(L, "common.readOnly"))}</span>
      <div class="spacer"></div>
      <button class="btn btn--sm" type="button" data-action="close-drawer">${esc(t(L, "common.close"))}</button>
      <button class="btn btn--sm btn--primary" type="button" data-action="demo-toast" data-msg="readonly">${icon("edit", "icon-xs")}${esc(t(L, "common.edit"))}</button>
    </div>
  </aside>`;
}

/* ============================== Resources / costs / progress / calendars ============================== */

/** The resource pool for the screens: one book, built from the shipped (or session-edited) data. */
export const resBook = (patch = {}) => resourceBook({
  resources, roles: roleDefs, assignments: resourceAssignments, activities, calendars,
  defaultCalendar: DEFAULT_PROJECT_CALENDAR, dataDate: DEMO_DATA_DATE,
  defaultPrice: DEFAULT_RESOURCE_PRICE_PER_UNIT, ...patch,
});

/** "Choose Enterprise, Resources" (Help p.171) — bound to the resource register (map item 21).
 *
 *  Every row here is a row the platform answered. The Units and Cost columns are sums this screen takes
 *  over the assignment read and say so in their headers; the roll-up, the dated rates, the proficiency and
 *  the notes the prototype used to print are either absent or named as absent; and the demand curve card
 *  paints the code the spread route answered with its own refusal. No branch of this function reads the
 *  sample pool, which is why `resBook()` above stays exported only for the Engineering screens that are
 *  still prototype. */
export function renderResources(state) {
  const L = state.lang;
  const view = resourcesView();
  const sections = resourcesSections() || {};
  const ui = state.eng.res || (state.eng.res = { mode: "hierarchy", tab: "details", sel: null, gran: "month", filter: "" });
  const rows = (view && view.rows) || [];
  const ids = new Set(rows.map((r) => r.id));
  const q = (ui.filter || "").trim().toLowerCase();
  const matched = q
    ? rows.filter((r) => `${r.id} ${r.name || ""}`.toLowerCase().includes(q))
    : rows;

  /* The hierarchy is the register's own `parent_resource_id` chain, walked from the rows that no other row
     names as their parent. A row naming a parent the pool does not list is still shown, flat, and counted:
     the disagreement belongs to the answer, so the screen states it rather than repairing it. */
  const poolOrder = () => {
    if (ui.mode !== "hierarchy" || q) return matched.map((r) => ({ row: r, depth: 0, stray: Boolean(r.parent && !ids.has(r.parent)) }));
    const kids = new Map();
    const tops = [];
    for (const r of matched) {
      if (r.parent && ids.has(r.parent)) kids.set(r.parent, [...(kids.get(r.parent) || []), r]);
      else tops.push(r);
    }
    const out = [];
    const walked = new Set();
    const walk = (r, depth) => {
      if (walked.has(r.id)) return;
      walked.add(r.id);
      out.push({ row: r, depth, stray: Boolean(r.parent && !ids.has(r.parent)) });
      for (const c of kids.get(r.id) || []) walk(c, depth + 1);
    };
    for (const r of tops) walk(r, 0);
    for (const r of matched) if (!walked.has(r.id)) out.push({ row: r, depth: 0, stray: true });
    return out;
  };
  const ordered = poolOrder();
  const strays = ordered.filter((x) => x.stray).length;
  const sel = rows.find((r) => r.id === ui.sel) || rows[0] || null;
  const selId = sel ? sel.id : "";
  const rollupReady = (sections.assignments || {}).state === "ready";
  const na = `<span class="tertiary">${esc(t(L, "eng.resServedNoValue"))}</span>`;
  const unitOf = (r) => (r && r.unit ? ` ${esc(r.unit)}` : "");

  const cell = (value) => (value == null ? na : value);
  const numCell = (value, unit = "") => (value == null ? `<span class="tertiary">—</span>` : `${esc(fmtNum(L, value))}${unit}`);

  const rowFor = ({ row: r, depth, stray }) => `<tr class="res-row${sel && r.id === sel.id ? " is-selected" : ""}" data-res data-id="${esc(r.id)}" data-depth="${depth}" data-active="${r.active}"${sel && r.id === sel.id ? ' data-selected="true"' : ""}
    style="cursor:pointer">
    <td class="mono" style="padding-inline-start:${8 + depth * 14}px">${icon(depth ? "file" : "grid", "icon-xs")} ${esc(r.id)}</td>
    <td>${cell(r.name == null ? null : esc(r.name))}${stray ? ` <span class="tertiary" style="font-size:10px">${esc(t(L, "eng.resParentAbsent", { parent: r.parent }))}</span>` : ""}</td>
    <td><span class="badge badge--neutral mono">${esc(r.type || "—")}</span></td>
    <td class="num">${numCell(r.unitsPerTime == null ? null : Number(r.unitsPerTime), unitOf(r))}</td>
    <td class="num">${rollupReady ? numCell(r.units) : `<span class="tertiary">—</span>`}</td>
    <td class="num">${rollupReady ? numCell(r.plannedCost) : `<span class="tertiary">—</span>`}</td>
    <td>${r.calendar ? `<span class="mono">${esc(r.calendar)}</span>` : `<span class="tertiary">${esc(t(L, "eng.resNoCalId"))}</span>`}</td>
    <td>${r.active === false ? `<span class="badge badge--neutral">${esc(t(L, "eng.resInactive"))}</span>` : `<span class="badge badge--success"><span class="dot"></span>${esc(t(L, "common.active"))}</span>`}</td>
  </tr>`;

  /* Details: the fields the pool row carried, then the roll-up this screen computed from the assignment
     rows that name this id. The counts under each figure are how many rows the sum actually used. */
  const tabDetails = sel ? `<div class="res-grid">
      <div class="res-facts">
        ${[
          ["eng.resIdField", `<span class="mono">${esc(sel.id)}</span>`],
          ["common.name", cell(sel.name == null ? null : esc(sel.name))],
          ["common.type", `<span class="mono">${esc(sel.type || "—")}</span>`],
          ["eng.resParent", sel.parent
            ? (ids.has(sel.parent)
              ? `<a href="#" data-action="res-select" data-id="${esc(sel.parent)}" class="mono">${esc(sel.parent)}</a>`
              : `<span class="mono">${esc(sel.parent)}</span> <span class="tertiary" style="font-size:10px">${esc(t(L, "eng.resParentAbsentShort"))}</span>`)
            : `<span class="tertiary">${esc(t(L, "eng.resTop"))}</span>`],
          ["eng.resChildCount", esc(fmtNum(L, sel.children || 0))],
          ["eng.resCalendar", sel.calendar ? `<span class="mono">${esc(sel.calendar)}</span>` : `<span class="tertiary">${esc(t(L, "eng.resNoCalId"))}</span>`],
          ["eng.resMaxTime", numCell(sel.unitsPerTime == null ? null : Number(sel.unitsPerTime), unitOf(sel))],
          ["eng.resUom", cell(sel.unit == null ? null : `<span class="mono">${esc(sel.unit)}</span>`)],
          ["eng.resEmail", cell(sel.email == null ? null : `<span class="mono">${esc(sel.email)}</span>`)],
          ["common.status", sel.active === false ? esc(t(L, "eng.resInactive")) : esc(t(L, "common.active"))],
          ["eng.resRevision", cell(sel.revision == null ? null : `<span class="mono">${esc(sel.revision)}</span>`)],
        ].map(([k, v]) => `<div class="res-fact"><span class="caps-label">${esc(t(L, k))}</span><span>${v}</span></div>`).join("")}
      </div>
      <div class="res-acts">
        <div class="card__head"><h3 class="card__title">${icon("users", "icon-sm")}${esc(t(L, "eng.resAssignmentsField"))}</h3>
          <span class="caps-label">${esc(fmtNum(L, sel.assignments))}</span></div>
        <div class="card__body" style="padding-top:0">
          <div class="res-facts">
            ${[
              ["eng.resActivitiesField", esc(fmtNum(L, (sel.activities || []).length))],
              ["eng.resRoleIdsField", esc(fmtNum(L, (sel.roleIds || []).length))],
              ["eng.resTotalUnits", `${numCell(sel.units)} <span class="tertiary" style="font-size:10px">${esc(t(L, "eng.resComputedNote", { n: fmtNum(L, sel.unitsAnswered || 0), of: fmtNum(L, sel.assignments) }))}</span>`],
              ["eng.resColCostCalc", numCell(sel.plannedCost)],
            ].map(([k, v]) => `<div class="res-fact"><span class="caps-label">${esc(t(L, k))}</span><span>${v}</span></div>`).join("")}
          </div>
          <div class="dt-wrap" style="max-height:190px;margin-top:8px"><table class="dt">
            <thead><tr><th>${esc(t(L, "common.activityId"))}</th><th>${esc(t(L, "eng.resRoleIdsField"))}</th></tr></thead>
            <tbody>${(sel.activities || []).length || (sel.roleIds || []).length
              ? `<tr><td class="mono">${(sel.activities || []).map(esc).join(", ") || "—"}</td>
                  <td class="mono">${(sel.roleIds || []).map(esc).join(", ") || "—"}</td></tr>`
              : `<tr><td colspan="2" class="tertiary">${esc(t(L, "eng.resNoAssignments"))}</td></tr>`}</tbody>
          </table></div>
        </div>
      </div>
    </div>` : "";

  /* Roles: the role ids the assignment read names for this resource. Proficiency and the primary-role
     mark are not fields of that answer, so this table has two columns where the prototype had four. */
  const tabRoles = sel ? `<div class="dt-wrap" style="max-height:none"><table class="dt">
      <thead><tr><th>${esc(t(L, "eng.resRole"))}</th><th class="num">${esc(t(L, "eng.resAssignmentsField"))}</th></tr></thead>
      <tbody>${(sel.roleIds || []).map((id) => `<tr data-res-role="${esc(id)}"><td><span class="mono">${esc(id)}</span></td>
        <td class="num">${esc(fmtNum(L, sel.assignments))}</td></tr>`).join("")
        || `<tr><td colspan="2" class="tertiary">${esc(t(L, "eng.resNoRoles"))}</td></tr>`}</tbody>
    </table></div>
    <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.resNotRead", { route: "/p6/resources" }))}</span></div>` : "";

  const notReadNote = (key) => `<div class="card__body">
      <div class="context-note">${icon("info", "icon-sm")}<span>${esc(t(L, key))}</span></div>
      <p class="mono tertiary" style="font-size:10px;margin-top:8px">${esc(t(L, "eng.resNotRead", { route: "—" }))}</p>
    </div>`;

  const tabPrices = sel ? `<div class="ent-grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr)">
      <div class="card"><div class="card__head"><h3 class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "eng.resLimits"))}</h3></div>${notReadNote("eng.resLimitsAbsent")}</div>
      <div class="card"><div class="card__head"><h3 class="card__title">${icon("coins", "icon-sm")}${esc(t(L, "eng.resRates"))}</h3></div>${notReadNote("eng.resRatesAbsent")}</div>
    </div>` : "";

  const tabNotes = sel ? `<div class="card__body"><div class="context-note">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.resNotesAbsent"))}</span></div></div>` : "";

  const tabs = [["details", "eng.tabDetailsShort"], ["roles", "eng.resTabRoles"], ["prices", "eng.resTabPrices"], ["notes", "eng.resTabNotes"]];
  const carriedList = Object.entries((view && view.carried && view.carried.carried) || {})
    .map(([k, n]) => `${k} ${n}/${((view && view.carried) || {}).of || 0}`).join(" · ");

  return `<div class="page" style="max-width:none;padding:14px 16px">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabResources"))}</div><h1 class="page-head__title">${esc(t(L, "eng.resTitle"))}</h1>
        <p class="page-head__sub">${esc(t(L, "eng.resBoundSub", { project: view && view.projectId ? view.projectId : "—" }))}</p></div>
      <div class="page-head__actions"><span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.resHelpRef"))}</span></div>
    </div>
    <div class="row" style="gap:6px;margin:0 0 10px;flex-wrap:wrap">
      <span class="seg" role="group" aria-label="${esc(t(L, "eng.resViewMode"))}">
        ${["hierarchy", "list"].map((m) => `<button class="btn btn--sm res-mode${ui.mode === m ? " is-active" : ""}" type="button" data-action="res-mode" data-mode="${m}" aria-pressed="${ui.mode === m}">${esc(t(L, `eng.resView_${m}`))}</button>`).join("")}
      </span>
      <input class="input res-filter" type="search" data-field="resFilter" value="${esc(ui.filter || "")}" placeholder="${esc(t(L, "eng.resFilter"))}" aria-label="${esc(t(L, "eng.resFilter"))}" style="width:180px" />
      <button class="btn btn--sm" type="button" data-action="source-retry">${icon("redo", "icon-xs")}${esc(t(L, "state.retry"))}</button>
      <span class="spacer"></span>
      <span class="badge badge--neutral">${esc(t(L, "eng.resReadOnly"))}</span>
      <button class="btn btn--sm" type="button" disabled title="${esc(t(L, "eng.resWritesLocked"))}">${icon("plus", "icon-xs")}${esc(t(L, "eng.resAdd"))}</button>
      <button class="btn btn--sm" type="button" disabled title="${esc(t(L, "eng.resWritesLocked"))}">${icon("edit", "icon-xs")}${esc(t(L, "eng.resModify"))}</button>
      <button class="btn btn--sm" type="button" disabled title="${esc(t(L, "eng.resWritesLocked"))}">${icon("trash", "icon-xs")}${esc(t(L, "eng.resDelete"))}</button>
    </div>
    <div class="card">
      <div class="card__head"><h2 class="card__title">${icon("users", "icon-sm")}${esc(t(L, "eng.resPool"))}</h2>
        <span class="caps-label">${[
          esc(fmtNum(L, rows.length)),
          view && view.contract ? esc(view.contract) : esc(t(L, "eng.resNoContract")),
          view && view.projectId ? `${esc(t(L, "eng.resProjectLabel"))} ${esc(view.projectId)}` : "",
          view && view.revision != null ? `${esc(t(L, "eng.resRevision"))} ${esc(String(view.revision))}` : "",
        ].filter(Boolean).join(" · ")}</span></div>
      ${dataState(L, sections.pool, { emptyKey: "eng.resPoolEmptyServed", skeleton: 5 }) || `<div class="dt-wrap" style="max-height:300px"><table class="dt res-list">
        <thead><tr><th>${esc(t(L, "eng.resIdField"))}</th><th>${esc(t(L, "common.name"))}</th><th>${esc(t(L, "common.type"))}</th>
          <th class="num">${esc(t(L, "eng.resMaxTime"))}</th><th class="num">${esc(t(L, "eng.resColUnitsCalc"))}</th>
          <th class="num">${esc(t(L, "eng.resColCostCalc"))}</th><th>${esc(t(L, "eng.resColCalId"))}</th><th>${esc(t(L, "common.status"))}</th></tr></thead>
        <tbody>${ordered.map(rowFor).join("")}</tbody>
      </table></div>`}
      ${!rollupReady && rows.length ? dataState(L, sections.assignments, { emptyKey: "eng.resNoAssignments", compact: true }) : ""}
    </div>
    ${sel ? `<div class="card" style="margin-top:12px" data-res-panel data-res-id="${esc(selId)}" data-active="${sel.active}" data-type="${esc(sel.type || "")}"
        data-max="${sel.unitsPerTime == null ? "" : esc(sel.unitsPerTime)}" data-units="${sel.units == null ? "" : esc(sel.units)}"
        data-cost="${sel.plannedCost == null ? "" : esc(sel.plannedCost)}" data-calendar="${esc(sel.calendar || "")}"
        data-assignments="${sel.assignments}" data-revision="${esc(sel.revision || "")}">
      <div class="card__head"><h2 class="card__title">${icon("file", "icon-sm")}${esc(sel.name == null ? sel.id : sel.name)}</h2>
        <span class="mono tertiary" style="font-size:10px">${esc(selId)}</span></div>
      <div class="tabs res-tabs" role="tablist">${tabs.map(([key, label]) => `<button type="button" role="tab" class="res-tab" data-action="res-tab" data-tab="${key}" aria-selected="${ui.tab === key}">${esc(t(L, label))}</button>`).join("")}</div>
      <div class="card__body">${ui.tab === "roles" ? tabRoles : ui.tab === "prices" ? tabPrices : ui.tab === "notes" ? tabNotes : tabDetails}</div>
    </div>` : ""}
    <div class="card" style="margin-top:12px" data-res-usage>
      <div class="card__head"><h2 class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "eng.resCurve"))}</h2>
        <span class="caps-label">${esc(t(L, "eng.resUsageNote", { route: "/p6/resource-spreads", status: (view && view.reads && view.reads.usageStatus) || "—" }))}</span></div>
      <div class="card__body">
        ${dataState(L, sections.usage, { emptyKey: "eng.resUsageEmpty", skeleton: 2 })}
        ${view && view.usageMessageKey ? `<p class="mono tertiary" style="font-size:10px;margin-top:8px">${esc(t(L, "eng.resUsageMessage", { key: view.usageMessageKey }))}</p>` : ""}
      </div>
    </div>
    <div class="context-note" style="margin-top:12px" data-res-provenance>
      ${icon("info", "icon-sm")}<span>${esc(t(L, "eng.resReadsNote", {
        pool: fmtNum(L, (view && view.reads && view.reads.pool) || 0),
        assign: fmtNum(L, (view && view.reads && view.reads.assignments) || 0),
        status: (view && view.reads && view.reads.usageStatus) || "—",
      }))}${view && view.reads && view.reads.assignmentsWithoutPoolRow ? ` · ${esc(t(L, "eng.resOutsidePool", { n: fmtNum(L, view.reads.assignmentsWithoutPoolRow) }))}` : ""}${strays ? ` · ${esc(t(L, "eng.resOrphanNote", { n: fmtNum(L, strays) }))}` : ""}</span>
      ${carriedList ? `<span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.resCarriedNote", { list: carriedList }))}</span>` : ""}
    </div>
    <div class="context-note" style="margin-top:8px">${icon("alert", "icon-sm")}<span>${esc(t(L, "eng.resOpenNote"))}</span></div>
  </div>`;
}

/** "Engineering ▸ Activities" (Help v26 p.150–168) — bound to the activity master (map item 22).
 *
 *  Every row here is a row the platform answered, and the WBS column is the node read's own code rather
 *  than the sample's "1". The float, the EUR cost and the baseline dates the prototype printed are gone,
 *  because `p6_activity_master_api.py:55-91` answers no such member; the relationship arrows are gone too,
 *  because this runtime composes no read for them — which is what the two refusal cards below the table
 *  say in the server's own codes rather than in this document's. No branch of this function reads
 *  `data.js`, so the seventeen authored activities stay reachable only from the prototype screens. */
export function renderActivities(state) {
  const L = state.lang;
  const view = activitiesView();
  const sections = activitiesSections() || {};
  const ui = state.eng.act || (state.eng.act = { mode: "wbs", tab: "status", sel: null, filter: "" });
  const rows = (view && view.rows) || [];
  const nodes = (view && view.nodes) || [];
  const reads = (view && view.reads) || {};
  const refused = (view && view.refused) || {};
  const nodeIds = new Set(nodes.map((n) => n.id));
  const joined = (r) => Boolean(r.wbsId) && nodeIds.has(r.wbsId);
  const q = (ui.filter || "").trim().toLowerCase();
  const matched = q
    ? rows.filter((r) => `${r.id} ${r.name || ""} ${r.wbsId || ""} ${r.wbsCode || ""}`.toLowerCase().includes(q))
    : rows;

  /* The grouping is the node read's own tree, walked in the order that read answered it. A node heads the
     table only when the schedule named rows for it or for a branch below it — an empty branch is the
     register's shape, not a row to invent — and a row whose node the read did not list is still shown, at
     the end, with its id and the disagreement named beside it. */
  const bucket = new Map();
  const kids = new Map();
  for (const r of matched) {
    const key = joined(r) ? r.wbsId : "";
    bucket.set(key, [...(bucket.get(key) || []), r]);
  }
  for (const n of nodes) {
    const parent = n.parent && nodeIds.has(n.parent) ? n.parent : "";
    kids.set(parent, [...(kids.get(parent) || []), n]);
  }
  const holds = (node) => (bucket.get(node.id) || []).length > 0 || (kids.get(node.id) || []).some(holds);
  const ordered = [];
  if (ui.mode === "wbs" && !q) {
    const seen = new Set();
    const walk = (node, depth) => {
      if (seen.has(node.id) || !holds(node)) return;
      seen.add(node.id);
      ordered.push({ node, depth });
      for (const r of bucket.get(node.id) || []) ordered.push({ row: r, depth: depth + 1, stray: false });
      for (const child of kids.get(node.id) || []) walk(child, depth + 1);
    };
    for (const n of nodes) if (!n.parent || !nodeIds.has(n.parent)) walk(n, 0);
    for (const r of matched) if (!joined(r)) ordered.push({ row: r, depth: 0, stray: Boolean(r.nodeMissing) });
  } else {
    for (const r of matched) ordered.push({ row: r, depth: 0, stray: Boolean(r.nodeMissing) });
  }
  const strays = ordered.filter((entry) => entry.row && entry.stray).length;
  const sel = rows.find((r) => r.id === ui.sel) || rows[0] || null;
  const na = `<span class="tertiary">${esc(t(L, "eng.actNoValue"))}</span>`;
  const cell = (value) => (value == null || value === "" ? na : `<span class="mono">${esc(value)}</span>`);
  const numberCell = (value) => (value == null ? na : `<span class="mono">${esc(value)}</span>`);
  const wbsCell = (r) => {
    if (joined(r)) return `<span class="mono">${esc(r.wbsCode || r.wbsId)}</span> <span class="tertiary" style="font-size:10px">${esc(r.wbsName || "")}</span>`;
    if (r.wbsId) {
      return `<span class="mono">${esc(r.wbsId)}</span> <span class="tertiary" style="font-size:10px">${esc(t(L, "eng.actNodeAbsent"))}</span>`;
    }
    return `<span class="tertiary">${esc(t(L, "eng.actNoNodeNamed"))}</span>`;
  };

  const rowFor = ({ row: r, depth, stray }) => `<tr class="act-row${sel && r.id === sel.id ? " is-selected" : ""}" data-act data-id="${esc(r.id)}" data-depth="${depth}" data-status="${esc(r.status || "")}"${sel && r.id === sel.id ? ' data-selected="true"' : ""} aria-selected="${Boolean(sel && r.id === sel.id)}"
    style="cursor:pointer">
    <td class="mono" style="padding-inline-start:${8 + depth * 14}px">${icon("file", "icon-xs")} ${esc(r.id)}</td>
    <td>${r.name == null ? na : esc(r.name)}${stray ? "" : ""}</td>
    <td>${wbsCell(r)}</td>
    <td><span class="badge badge--neutral mono">${esc(r.type || "—")}</span></td>
    <td><span class="badge badge--neutral mono">${esc(r.status || "—")}</span>${r.statusCode ? ` <span class="mono tertiary" style="font-size:10px">${esc(r.statusCode)}</span>` : ""}</td>
    <td class="num">${numberCell(r.duration)}${r.durationUnit ? ` <span class="tertiary" style="font-size:10px">${esc(r.durationUnit)}</span>` : ""}</td>
    <td class="num">${numberCell(r.remaining)}</td>
    <td class="num">${numberCell(r.percent)}</td>
    <td>${cell(r.resource)}</td>
    <td>${cell(r.costAccount)}</td>
    <td>${cell(r.plannedFinish)}</td>
    <td>${cell(r.actualFinish)}</td>
    <td class="num">${cell(r.revision)}</td>
  </tr>`;
  const headFor = ({ node, depth }) => `<tr class="act-group" data-act-node="${esc(node.id)}" data-depth="${depth}">
    <td colspan="13" style="padding-inline-start:${8 + depth * 14}px">${icon("grid", "icon-xs")}
      <span class="mono">${esc(node.code || node.id)}</span>
      <span class="tertiary">${esc(node.name == null ? "" : node.name)}</span>
      <span class="mono tertiary" style="font-size:10px">${esc(node.id)}</span></td></tr>`;

  /* Details: the members this row's answer carried, each either the served value or named as absent. The
     arithmetic columns of the prototype (float, cost, baseline drift) have no cell here at all. */
  const facts = (pairs) => `<div class="res-facts">${pairs.map(([key, value]) => `<div class="res-fact"><span class="caps-label">${esc(t(L, key))}</span><span>${value}</span></div>`).join("")}</div>`;
  const tabStatus = sel ? facts([
    ["eng.actIdField", `<span class="mono">${esc(sel.id)}</span>`],
    ["eng.actTypeField", `<span class="mono">${esc(sel.type || "—")}</span>`],
    ["eng.actStatusField", `<span class="mono">${esc(sel.status || "—")}</span>`],
    ["eng.actStatusCodeField", sel.statusCode ? `<span class="mono">${esc(sel.statusCode)}</span>` : `<span class="tertiary">${esc(t(L, "eng.actNotCarried"))}</span>`],
    ["eng.actDurationField", `${numberCell(sel.duration)}${sel.durationUnit ? ` <span class="mono">${esc(sel.durationUnit)}</span>` : ""}`],
    ["eng.actDurationTypeField", sel.durationType ? `<span class="mono">${esc(sel.durationType)}</span>` : `<span class="tertiary">${esc(t(L, "eng.actNotCarried"))}</span>`],
    ["eng.actRemainingField", numberCell(sel.remaining)],
    ["eng.actOriginalField", sel.original == null ? `<span class="tertiary">${esc(t(L, "eng.actNotCarried"))}</span>` : numberCell(sel.original)],
    ["eng.actPercentField", `${numberCell(sel.percent)}${sel.percentType ? ` <span class="mono tertiary" style="font-size:10px">${esc(sel.percentType)}</span>` : ""}`],
    ["eng.actLevelingField", sel.leveling ? `<span class="mono">${esc(sel.leveling)}</span>` : `<span class="tertiary">${esc(t(L, "eng.actNotCarried"))}</span>`],
    ["eng.actResourceField", sel.resource ? `<span class="mono">${esc(sel.resource)}</span>` : `<span class="tertiary">${esc(t(L, "eng.actNotCarried"))}</span>`],
    ["eng.actCostAccountField", sel.costAccount ? `<span class="mono">${esc(sel.costAccount)}</span>` : `<span class="tertiary">${esc(t(L, "eng.actNotCarried"))}</span>`],
    ["eng.actShortNameField", sel.shortName ? `<span class="mono">${esc(sel.shortName)}</span>` : `<span class="tertiary">${esc(t(L, "eng.actNotCarried"))}</span>`],
    ["eng.actRevisionField", sel.revision ? `<span class="mono">${esc(sel.revision)}</span>` : `<span class="tertiary">${esc(t(L, "eng.actNotCarried"))}</span>`],
  ]) : "";
  const dateFacts = sel ? facts([
    ["eng.actActualStartField", cell(sel.actualStart)],
    ["eng.actActualFinishField", cell(sel.actualFinish)],
    ["eng.actRemainingStartField", cell(sel.remainingStart)],
    ["eng.actPlannedFinishField", cell(sel.plannedFinish)],
    ["eng.actExpectedFinishField", cell(sel.expectedFinish)],
    ["eng.actSuspendField", cell(sel.suspendDate)],
    ["eng.actResumeField", cell(sel.resumeDate)],
  ]) : "";
  const tabGaps = sel ? `<div class="card__body">
      ${facts([
        ["eng.actFloatField", `<span class="tertiary">${esc(t(L, "eng.actNotAnsweredField"))}</span>`],
        ["eng.actCostField", `<span class="tertiary">${esc(t(L, "eng.actNotAnsweredField"))}</span>`],
        ["eng.actBaselineFinishField", `<span class="tertiary">${esc(t(L, "eng.actNotAnsweredField"))}</span>`],
      ])}
      <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.actGapLogic"))}</span></div>
      <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.actGapDates"))}</span></div>
    </div>` : "";

  const counts = Object.entries((view && view.statusCounts) || {})
    .map(([status, n]) => `${status} ${fmtNum(L, n)}`).join(" · ");
  const carriedList = Object.entries((view && view.carried && view.carried.carried) || {})
    .map(([key, n]) => `${key} ${n}/${((view && view.carried) || {}).of || 0}`).join(" · ");
  const refusalNote = (refusal) => `<p class="mono tertiary" style="font-size:10px;margin-top:8px">${esc(t(L, "eng.actRefusalNote", {
    code: refusal && refusal.code ? refusal.code : "—",
    status: refusal && refusal.status != null ? refusal.status : "—",
    key: refusal && refusal.messageKey ? refusal.messageKey : "—",
    retry: refusal ? String(refusal.retryable === true) : "—",
  }))}</p>`;
  const refusalCard = (key, cardKey, route) => {
    const section = sections[key] || {};
    return `<div class="card" style="margin-top:12px" data-act-${key}>
      <div class="card__head"><h2 class="card__title">${icon("layers", "icon-sm")}${esc(t(L, cardKey))}</h2>
        <span class="caps-label">${esc(route)}</span></div>
      <div class="card__body">
        ${dataState(L, section, { emptyKey: "eng.actRefusalEmpty", skeleton: 1 })}
        ${refusalNote(refused[key] || null)}
      </div>
    </div>`;
  };

  /* Logic is a served read on this runtime, so the card prints the edges the route answered for the activity
     under selection: the other end, the type, the lag as the decimal string that arrived, the edge id, its
     own revision. Nothing here draws an arrow or infers a dependency the read did not state, and an end the
     schedule did not answer is named beside the id rather than dropped. The refusal wording is reachable only
     when the relationship read itself was refused, and then it shows the code the route gave. */
  const links = (view && view.links) || [];
  const linkTypes = (view && view.linkTypes) || {};
  const myLinks = sel ? links.filter((l) => l.predecessor === sel.id || l.successor === sel.id) : [];
  const linkRow = (l, dir) => {
    const other = dir === "in" ? l.predecessor : l.successor;
    const missing = dir === "in" ? l.predMissing : l.succMissing;
    return `<tr class="act-link" data-act-link="${esc(l.id)}" data-dir="${dir}" data-type="${esc(l.type || "")}"
      data-end="${esc(other || "")}" data-missing="${missing ? "true" : "false"}">
      <td class="mono">${esc(t(L, dir === "in" ? "eng.actLinkBefore" : "eng.actLinkAfter"))}</td>
      <td class="mono">${esc(other || "—")}${missing ? ` <span class="tertiary" style="font-size:10px">${esc(t(L, "eng.actLinkEndAbsent"))}</span>` : ""}</td>
      <td><span class="badge badge--neutral mono">${esc(l.type || "—")}</span></td>
      <td class="mono">${l.lag == null ? na : esc(l.lag)}${l.lagUnit ? ` <span class="tertiary" style="font-size:10px">${esc(l.lagUnit)}</span>` : ""}</td>
      <td class="mono">${esc(l.id)}</td>
      <td class="num">${esc(l.revision == null ? "—" : l.revision)}</td>
    </tr>`;
  };
  const logicCard = () => {
    const section = sections.logic || {};
    const refusal = refused.logic || null;
    const types = Object.keys(linkTypes).sort().map((k) => `${k} ${fmtNum(L, linkTypes[k])}`).join(" · ");
    return `<div class="card" style="margin-top:12px" data-act-logic data-act-links="${myLinks.length}"
        data-act-logic-status="${esc(String(reads.logicStatus == null ? "" : reads.logicStatus))}"
        data-act-edges="${esc(Object.keys(linkTypes).sort().join(","))}">
      <div class="card__head"><h2 class="card__title">${icon("network", "icon-sm")}${esc(t(L, "eng.actLogicCard"))}</h2>
        <span class="caps-label">/p6/relationships${view && view.linkContract ? ` · ${esc(view.linkContract)}` : ""}</span></div>
      <div class="card__body">
        ${dataState(L, section, { emptyKey: "eng.actLogicEmpty", skeleton: 1 }) || `<div class="dt-wrap" style="max-height:220px"><table class="dt act-links">
          <thead><tr><th>${esc(t(L, "eng.actLinkDir"))}</th><th>${esc(t(L, "eng.actLinkEnd"))}</th>
            <th>${esc(t(L, "eng.actLinkType"))}</th><th>${esc(t(L, "eng.actLinkLag"))}</th>
            <th>${esc(t(L, "eng.actLinkId"))}</th><th class="num">${esc(t(L, "eng.actRevisionCol"))}</th></tr></thead>
          <tbody>${sel ? myLinks.map((l) => `${l.successor === sel.id ? linkRow(l, "in") : ""}${l.predecessor === sel.id ? linkRow(l, "out") : ""}`).join("")
            || `<tr><td colspan="6" class="tertiary">${esc(t(L, "eng.actLogicNoneForActivity", { id: sel.id }))}</td></tr>` : ""}</tbody>
        </table></div>`}
        <p class="mono tertiary" style="font-size:10px;margin-top:8px" data-act-logic-census>${esc(t(L, "eng.actLogicCensus", {
          n: fmtNum(L, reads.links || 0),
          types: types || "—",
          lag: fmtNum(L, reads.linksWithLag || 0),
          noLag: fmtNum(L, reads.linksWithoutLag || 0),
          dangling: fmtNum(L, reads.linksWithoutActivity || 0),
        }))}</p>
        ${refusal ? refusalNote(refusal) : `<p class="mono tertiary" style="font-size:10px;margin-top:6px" data-act-logic-note>${esc(t(L, "eng.actLogicNote", {
          status: reads.logicStatus == null ? "—" : reads.logicStatus,
          rows: fmtNum(L, reads.links || 0),
          shown: fmtNum(L, myLinks.length),
          activity: sel ? sel.id : "—",
        }))}</p>`}
      </div>
    </div>`;
  };

  return `<div class="page" style="max-width:none;padding:14px 16px">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabActivities"))}</div><h1 class="page-head__title">${esc(t(L, "eng.actTitle"))}</h1>
        <p class="page-head__sub">${esc(t(L, "eng.actBoundSub", { project: view && view.projectId ? view.projectId : "—" }))}</p></div>
      <div class="page-head__actions"><span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.actHelpRef"))}</span></div>
    </div>
    <div class="row" style="gap:6px;margin:0 0 10px;flex-wrap:wrap">
      <span class="seg" role="group" aria-label="${esc(t(L, "eng.actViewMode"))}">
        ${["wbs", "list"].map((m) => `<button class="btn btn--sm act-mode${ui.mode === m ? " is-active" : ""}" type="button" data-action="act-mode" data-mode="${m}" aria-pressed="${ui.mode === m}">${esc(t(L, `eng.actView_${m}`))}</button>`).join("")}
      </span>
      <input class="input act-filter" type="search" data-field="actFilter" value="${esc(ui.filter || "")}" placeholder="${esc(t(L, "eng.actFilter"))}" aria-label="${esc(t(L, "eng.actFilter"))}" style="width:180px" />
      <button class="btn btn--sm" type="button" data-action="source-retry">${icon("redo", "icon-xs")}${esc(t(L, "state.retry"))}</button>
      <span class="spacer"></span>
      <span class="badge badge--neutral">${esc(t(L, "eng.actReadOnly"))}</span>
      <button class="btn btn--sm" type="button" disabled title="${esc(t(L, "eng.actWritesLocked"))}">${icon("plus", "icon-xs")}${esc(t(L, "eng.actInsert"))}</button>
      <button class="btn btn--sm" type="button" disabled title="${esc(t(L, "eng.actWritesLocked"))}">${icon("edit", "icon-xs")}${esc(t(L, "eng.actSplit"))}</button>
      <button class="btn btn--sm" type="button" disabled title="${esc(t(L, "eng.actWritesLocked"))}">${icon("trash", "icon-xs")}${esc(t(L, "eng.actDelete"))}</button>
    </div>
    <div class="card">
      <div class="card__head"><h2 class="card__title">${icon("table", "icon-sm")}${esc(t(L, "eng.actSchedule"))}</h2>
        <span class="caps-label">${[
          `${fmtNum(L, rows.length)}/${fmtNum(L, reads.activities || 0)}`,
          view && view.contract ? esc(view.contract) : esc(t(L, "eng.actNoContract")),
          view && view.projectId ? `${esc(t(L, "eng.actProjectLabel"))} ${esc(view.projectId)}` : "",
          view && view.revision != null ? `${esc(t(L, "eng.actRevisionField"))} ${esc(String(view.revision))}` : "",
        ].filter(Boolean).join(" · ")}</span></div>
      ${dataState(L, sections.activities, { emptyKey: "eng.actScheduleEmpty", skeleton: 5 }) || `<div class="dt-wrap" style="max-height:320px"><table class="dt act-list">
        <thead><tr><th>${esc(t(L, "eng.actIdField"))}</th><th>${esc(t(L, "common.name"))}</th><th>${esc(t(L, "eng.actWbsColumn"))}</th>
          <th>${esc(t(L, "eng.actTypeField"))}</th><th>${esc(t(L, "eng.actStatusField"))}</th>
          <th class="num">${esc(t(L, "eng.actDurationColumn"))}</th><th class="num">${esc(t(L, "eng.actRemainingCol"))}</th>
          <th class="num">${esc(t(L, "eng.actPercentCol"))}</th><th>${esc(t(L, "eng.actResourceCol"))}</th>
          <th>${esc(t(L, "eng.actCostAccountCol"))}</th><th>${esc(t(L, "eng.actPlannedFinishCol"))}</th>
          <th>${esc(t(L, "eng.actActualFinishCol"))}</th><th class="num">${esc(t(L, "eng.actRevisionCol"))}</th></tr></thead>
        <tbody>${ordered.map((entry) => (entry.row ? rowFor(entry) : headFor(entry))).join("")}</tbody>
      </table></div>`}
      ${!nodes.length && rows.length ? dataState(L, sections.wbs, { emptyKey: "eng.actNodesEmpty", compact: true }) : ""}
    </div>
    ${sel ? `<div class="card" style="margin-top:12px" data-act-panel data-act-id="${esc(sel.id)}" data-status="${esc(sel.status || "")}" data-wbs="${esc(sel.wbsId || "")}"
        data-duration="${sel.duration == null ? "" : esc(sel.duration)}" data-percent="${sel.percent == null ? "" : esc(sel.percent)}"
        data-resource="${esc(sel.resource || "")}" data-revision="${esc(sel.revision || "")}">
      <div class="card__head"><h2 class="card__title">${icon("file", "icon-sm")}${esc(sel.name == null ? sel.id : sel.name)}</h2>
        <span class="mono tertiary" style="font-size:10px">${esc(sel.id)}</span></div>
      <div class="tabs act-tabs" role="tablist">${[["status", "eng.actTabStatus"], ["dates", "eng.actTabDates"], ["gaps", "eng.actTabGaps"]]
        .map(([key, label]) => `<button type="button" role="tab" class="act-tab" data-action="act-tab" data-tab="${key}" aria-selected="${ui.tab === key}">${esc(t(L, label))}</button>`).join("")}</div>
      <div class="card__body">${ui.tab === "dates" ? `${dateFacts}<div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.actNoPlannedStart"))}</span></div>`
        : ui.tab === "gaps" ? tabGaps : tabStatus}</div>
    </div>` : ""}
    ${logicCard()}
    ${refusalCard("layout", "eng.actLayoutCard", "/p6/layouts")}
    <div class="context-note" style="margin-top:12px" data-act-provenance>
      ${icon("info", "icon-sm")}<span>${esc(t(L, "eng.actReadsNote", {
        activities: fmtNum(L, reads.activities || 0),
        wbs: fmtNum(L, reads.wbs || 0),
        logic: reads.logicStatus == null ? "—" : reads.logicStatus,
        layout: reads.layoutStatus == null ? "—" : reads.layoutStatus,
      }))}${reads.activitiesWithoutWbsNode ? ` · ${esc(t(L, "eng.actOutsideNodes", { n: fmtNum(L, reads.activitiesWithoutWbsNode) }))}` : ""}${strays ? ` · ${esc(t(L, "eng.actStrayNote", { n: fmtNum(L, strays) }))}` : ""}</span>
      ${counts ? `<span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.actCounts", { list: counts }))}</span>` : ""}
      ${carriedList ? `<span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.actCarriedNote", { list: carriedList }))}</span>` : ""}
    </div>
    <div class="context-note" style="margin-top:8px" data-act-open>
      ${icon("alert", "icon-sm")}<span>${esc(t(L, "eng.actGapUsage"))}</span>
    </div>
  </div>`;
}

/* ============================== Engineering · WBS tab, bound (map item 23) ==============================

   The hierarchy is `GET …/p6/wbs`: one row per served node, ordered by the answer's own parent links,
   printed with the code the platform spelled (Persian digits included), the status it named, and the
   percentage it chose to compute. The sample explorer beside this tab drew start, finish, % complete and
   cost for every node out of `eng-model.js nodeStats`; the read answers none of those four, so this screen
   has no column for them and a gap card that says so. Activity counts are the schedule read's, folded onto
   the served `wbs_id`s, and the rollup beside each node is this screen's arithmetic — labelled as such. */
const WBS_SCHEDULE_ROUTE = "/p6/activities";
const WBS_SCHEDULE_CONTRACT = "p6-activity-master-api.v1";

export function renderWbs(state) {
  const L = state.lang;
  const view = wbsView();
  const sections = wbsSections() || {};
  const ui = state.eng.wbs || (state.eng.wbs = { mode: "tree", sel: null, filter: "" });
  const rows = (view && view.rows) || [];
  const nodes = (view && view.nodes) || [];
  const reads = (view && view.reads) || {};
  const na = `<span class="tertiary">${esc(t(L, "eng.wbsNoValue"))}</span>`;
  const mono = (value) => (value == null || value === "" ? na : `<span class="mono">${esc(value)}</span>`);
  const numCell = (value) => (value == null ? na : `<span class="mono">${esc(fmtNum(L, value))}</span>`);
  /* A percentage is printed only when the answer carried one. `_dto` returns null for every node whose
     technique is not `milestones`, and printing that null as `0%` would be this document claiming a
     completion the platform declined to compute. */
  const percentCell = (node) => (node.percent == null
    ? na
    : `<span class="mono">${esc(node.percent)}</span>${node.technique ? ` <span class="mono tertiary" style="font-size:10px">${esc(node.technique)}</span>` : ""}`);
  const milestoneCell = (node) => (node.milestoneRows == null
    ? `<span class="tertiary">${esc(t(L, "eng.wbsMemberAbsent"))}</span>`
    : `<span class="mono">${esc(fmtNum(L, node.milestoneRows))}</span>`);

  const q = (ui.filter || "").trim().toLowerCase();
  const matched = q
    ? rows.filter((entry) => `${entry.node.id} ${entry.node.code || ""} ${entry.node.name || ""}`.toLowerCase().includes(q))
    : rows;
  const sel = nodes.find((n) => n.id === ui.sel) || (rows[0] && rows[0].node) || null;
  const dupCodes = (reads.duplicateCodeExamples || []).join(", ");

  const rowFor = ({ node, depth, detached }) => `<tr class="wbs-row${sel && node.id === sel.id ? " is-selected" : ""}" data-wbs data-id="${esc(node.id)}" data-depth="${depth}"
      data-parent-kind="${esc(node.parentKind || "")}" data-status="${esc(node.status || "")}"${detached ? ' data-detached="true"' : ""}${node.parentMissing ? ' data-orphan="true"' : ""}
      ${sel && node.id === sel.id ? ' data-selected="true"' : ""} aria-selected="${Boolean(sel && node.id === sel.id)}" style="cursor:pointer">
    <td style="padding-inline-start:${8 + (ui.mode === "list" ? 0 : depth * 14)}px">${icon(node.parentKind === "project" ? "grid" : "branch", "icon-xs")} <span class="pkg-code">${node.code == null ? "" : esc(node.code)}</span>${detached ? ` <span class="tertiary" style="font-size:10px">${esc(t(L, "eng.wbsDetachedTag"))}</span>` : ""}${node.parentMissing ? ` <span class="tertiary" style="font-size:10px">${esc(t(L, "eng.wbsOrphanTag"))}</span>` : ""}</td>
    <td>${node.name == null ? na : esc(node.name)}</td>
    <td class="mono tertiary" style="font-size:10px">${esc(node.id)}</td>
    <td class="num">${node.activityCount == null ? `<span class="tertiary">${esc(t(L, "eng.wbsCountsUnavailable"))}</span>` : `<span class="badge badge--outline">${fmtNum(L, node.activityCount)}</span>`}</td>
    <td class="num">${numCell(depth)}</td>
    <td class="mono" style="font-size:10px">${node.parent ? esc(node.parent) : `<span class="tertiary">${esc(t(L, "eng.wbsNoParent"))}</span>`}</td>
    <td class="num">${mono(node.sequence)}</td>
    <td class="num">${mono(node.revision)}</td>
    <td><span class="badge badge--neutral mono">${esc(node.status || "—")}</span></td>
    <td class="num">${percentCell(node)}</td>
    <td class="num">${milestoneCell(node)}</td>
  </tr>`;

  const facts = (pairs) => `<div class="res-facts">${pairs.map(([key, value]) => `<div class="res-fact"><span class="caps-label">${esc(t(L, key))}</span><span>${value}</span></div>`).join("")}</div>`;
  const detailFacts = sel ? facts([
    ["eng.wbsCodeField", sel.code == null ? na : `<span class="mono">${esc(sel.code)}</span>`],
    ["eng.wbsIdField", `<span class="mono">${esc(sel.id)}</span>`],
    ["eng.wbsParentField", sel.parent ? `<span class="mono">${esc(sel.parent)}</span>` : `<span class="tertiary">${esc(t(L, "eng.wbsNoParent"))}</span>`],
    ["eng.wbsParentKindField", `<span class="mono">${esc(sel.parentKind || "—")}</span>`],
    ["eng.wbsStatusField", `<span class="mono">${esc(sel.status || "—")}</span>`],
    ["eng.wbsSequenceField", mono(sel.sequence)],
    ["eng.wbsRevisionField", mono(sel.revision)],
    ["eng.wbsScopeRevisionField", mono(sel.scopeRevision)],
    ["eng.wbsTechField", `<span class="mono">${esc(sel.technique || "—")}</span>`],
    ["eng.wbsPercentField", percentCell(sel)],
    ["eng.wbsMilestoneField", milestoneCell(sel)],
    ["eng.wbsActivitiesField", sel.activityCount == null ? `<span class="tertiary">${esc(t(L, "eng.wbsCountsUnavailable"))}</span>` : `<span class="mono">${esc(fmtNum(L, sel.activityCount))}</span>`],
  ]) : "";

  const statusTally = Object.entries((view && view.statuses) || {}).map(([k, n]) => `${k} ${fmtNum(L, n)}`).join(" · ");
  const techniqueTally = Object.entries((view && view.techniques) || {}).map(([k, n]) => `${k} ${fmtNum(L, n)}`).join(" · ");
  const scheduleRefusal = (view && view.refused && view.refused.activities) || null;
  const refusalNote = (refusal) => `<p class="mono tertiary" style="font-size:10px;margin-top:8px">${esc(t(L, "eng.wbsRefusalNote", {
    code: refusal && refusal.code ? refusal.code : "—",
    status: refusal && refusal.status != null ? refusal.status : "—",
    key: refusal && refusal.messageKey ? refusal.messageKey : "—",
    retry: refusal ? String(refusal.retryable === true) : "—",
  }))}</p>`;

  return `<div class="page" style="max-width:none;padding:14px 16px">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabWbs"))}</div><h1 class="page-head__title">${esc(t(L, "eng.wbsTitle"))}</h1>
        <p class="page-head__sub">${esc(t(L, "eng.wbsBoundSub", { project: view && view.projectId ? view.projectId : "—" }))}</p></div>
      <div class="page-head__actions"><span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.wbsHelpRef"))}</span></div>
    </div>
    <div class="row" style="gap:6px;margin:0 0 10px;flex-wrap:wrap">
      <span class="seg" role="group" aria-label="${esc(t(L, "eng.wbsViewMode"))}">
        ${["tree", "list"].map((m) => `<button class="btn btn--sm wbs-mode${ui.mode === m ? " is-active" : ""}" type="button" data-action="wbs-mode" data-mode="${m}" aria-pressed="${ui.mode === m}">${esc(t(L, `eng.wbsView_${m}`))}</button>`).join("")}
      </span>
      <input class="input wbs-filter" type="search" data-field="wbsFilter" value="${esc(ui.filter || "")}" placeholder="${esc(t(L, "eng.wbsFilter"))}" aria-label="${esc(t(L, "eng.wbsFilter"))}" style="width:180px" />
      <button class="btn btn--sm" type="button" data-action="source-retry">${icon("redo", "icon-xs")}${esc(t(L, "state.retry"))}</button>
      <span class="spacer"></span>
      <span class="badge badge--neutral">${esc(t(L, "eng.wbsReadOnly"))}</span>
      <button class="btn btn--sm" type="button" disabled title="${esc(t(L, "eng.wbsWritesLocked"))}">${icon("plus", "icon-xs")}${esc(t(L, "eng.wbsAdd"))}</button>
      <button class="btn btn--sm" type="button" disabled title="${esc(t(L, "eng.wbsWritesLocked"))}">${icon("edit", "icon-xs")}${esc(t(L, "eng.wbsEdit"))}</button>
      <button class="btn btn--sm" type="button" disabled title="${esc(t(L, "eng.wbsWritesLocked"))}">${icon("trash", "icon-xs")}${esc(t(L, "eng.wbsDelete"))}</button>
    </div>
    <div class="card">
      <div class="card__head"><h2 class="card__title">${icon("layers", "icon-sm")}${esc(t(L, "eng.wbsHierarchy"))}</h2>
        <span class="caps-label">${[
          `${fmtNum(L, matched.length)}/${fmtNum(L, reads.nodes || 0)}`,
          view && view.contract ? esc(view.contract) : esc(t(L, "eng.wbsNoContract")),
          view && view.projectId ? `${esc(t(L, "eng.wbsProjectLabel"))} ${esc(view.projectId)}` : "",
          view && view.scopeRevision != null ? `${esc(t(L, "eng.wbsScopeRevisionField"))} ${esc(String(view.scopeRevision))}` : "",
        ].filter(Boolean).join(" · ")}</span></div>
      ${dataState(L, sections.wbs, { emptyKey: "eng.wbsTreeEmpty", skeleton: 5 }) || `<div class="dt-wrap" style="max-height:360px"><table class="dt wbs-tree" data-wbs-tree data-wbs-mode="${esc(ui.mode)}"
          data-wbs-nodes="${esc(String(reads.nodes == null ? "" : reads.nodes))}" data-wbs-roots="${esc(String(reads.roots == null ? "" : reads.roots))}"
          data-wbs-depth="${esc(String(reads.maxDepth == null ? "" : reads.maxDepth))}">
        <thead><tr><th>${esc(t(L, "eng.wbsCodeCol"))}</th><th>${esc(t(L, "eng.wbsNodeCol"))}</th><th>${esc(t(L, "eng.wbsIdCol"))}</th>
          <th class="num">${esc(t(L, "eng.wbsActivitiesCol"))}</th><th class="num">${esc(t(L, "eng.wbsDepthCol"))}</th>
          <th>${esc(t(L, "eng.wbsParentCol"))}</th><th class="num">${esc(t(L, "eng.wbsSeqCol"))}</th>
          <th class="num">${esc(t(L, "eng.wbsRevCol"))}</th><th>${esc(t(L, "common.status"))}</th>
          <th class="num">${esc(t(L, "eng.wbsPercentCol"))}</th><th class="num">${esc(t(L, "eng.wbsMilestoneCol"))}</th></tr></thead>
        <tbody>${matched.map(rowFor).join("")}</tbody>
      </table></div>`}
      <p class="mono tertiary" style="font-size:10px;margin:8px 14px 12px" data-wbs-shape>${esc(t(L, "eng.wbsShapeNote", {
        rows: fmtNum(L, reads.rows == null ? 0 : reads.rows),
        roots: fmtNum(L, reads.roots || 0),
        byLink: fmtNum(L, reads.rootsByParentKind || 0),
        depth: fmtNum(L, reads.maxDepth || 0),
        detached: fmtNum(L, reads.detachedNodes || 0),
        orphans: fmtNum(L, reads.parentMissing || 0),
      }))}${reads.detachedNodes ? ` · ${esc(t(L, "eng.wbsDetachedNote", { n: fmtNum(L, reads.detachedNodes) }))}` : ""}${reads.parentMissing ? ` · ${esc(t(L, "eng.wbsOrphanNote", { n: fmtNum(L, reads.parentMissing) }))}` : ""}</p>
    </div>
    ${sel ? `<div class="card" style="margin-top:12px" data-wbs-panel data-wbs-id="${esc(sel.id)}" data-status="${esc(sel.status || "")}"
        data-percent="${sel.percent == null ? "" : esc(sel.percent)}" data-technique="${esc(sel.technique || "")}"
        data-milestones="${sel.milestoneRows == null ? "" : esc(sel.milestoneRows)}" data-activities="${sel.activityCount == null ? "" : esc(sel.activityCount)}">
      <div class="card__head"><h2 class="card__title">${icon("branch", "icon-sm")}${esc(sel.name == null ? sel.id : sel.name)}</h2>
        <span class="mono tertiary" style="font-size:10px">${esc(sel.id)}</span></div>
      <div class="card__body">${detailFacts}</div>
    </div>` : ""}
    <div class="card" style="margin-top:12px" data-wbs-counts data-wbs-answered="${view && view.countsAnswered ? "true" : "false"}">
      <div class="card__head"><h2 class="card__title">${icon("table", "icon-sm")}${esc(t(L, "eng.wbsCountsCard"))}</h2>
        <span class="caps-label">${esc(WBS_SCHEDULE_ROUTE)} · ${esc(WBS_SCHEDULE_CONTRACT)}</span></div>
      <div class="card__body">
        ${dataState(L, sections.activities, { emptyKey: "eng.wbsCountsEmpty", skeleton: 2, compact: true }) || `<p class="mono tertiary" style="font-size:11px" data-wbs-count-census>${esc(t(L, "eng.wbsCountCensus", {
          activities: fmtNum(L, reads.activities || 0),
          carrying: fmtNum(L, reads.activitiesCarryingNode || 0),
          nodesWith: fmtNum(L, reads.nodesWithActivities || 0),
          nodesWithout: fmtNum(L, reads.nodesWithoutActivities || 0),
          outside: fmtNum(L, reads.activitiesWithoutNode || 0),
          total: fmtNum(L, reads.nodes || 0),
        }))}</p>`}
        ${scheduleRefusal ? refusalNote(scheduleRefusal) : `<p class="mono tertiary" style="font-size:10px;margin-top:6px">${esc(t(L, "eng.wbsCountHere", {
          nodes: fmtNum(L, nodes.filter((n) => (n.activityCount || 0) > 0).length),
        }))}</p>`}
        ${statusTally || techniqueTally ? `<p class="mono tertiary" style="font-size:10px;margin-top:6px" data-wbs-tally>${esc(t(L, "eng.wbsTallyNote", {
          statuses: statusTally || "—", techniques: techniqueTally || "—",
        }))}</p>` : ""}
      </div>
    </div>
    <div class="card" style="margin-top:12px" data-wbs-gaps>
      <div class="card__head"><h2 class="card__title">${icon("alert", "icon-sm")}${esc(t(L, "eng.wbsGapsCard"))}</h2></div>
      <div class="card__body">
        ${facts([
          ["eng.wbsStartDateField", `<span class="tertiary">${esc(t(L, "eng.wbsNotAnswered"))}</span>`],
          ["eng.wbsFinishDateField", `<span class="tertiary">${esc(t(L, "eng.wbsNotAnswered"))}</span>`],
          ["eng.wbsCostField", `<span class="tertiary">${esc(t(L, "eng.wbsNotAnswered"))}</span>`],
          ["eng.wbsRollupField", `<span class="tertiary">${esc(t(L, "eng.wbsNotAnswered"))}</span>`],
        ])}
        <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.wbsGapDates"))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.wbsGapPercent", {
          carried: fmtNum(L, reads.percentCarried || 0), total: fmtNum(L, reads.nodes || 0),
        }))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.wbsGapMilestones", {
          rows: fmtNum(L, reads.milestoneRows || 0), nodes: fmtNum(L, reads.milestoneNodes || 0),
          route: "GET …/p6/wbs/:wbs_id/milestones",
        }))}</span></div>
      </div>
    </div>
    <div class="card" style="margin-top:12px" data-wbs-writes>
      <div class="card__head"><h2 class="card__title">${icon("lock", "icon-sm")}${esc(t(L, "eng.wbsWritesCard"))}</h2>
        <span class="caps-label">${esc(t(L, "eng.wbsWritesReadsOnly"))}</span></div>
      <div class="card__body">
        <p class="mono tertiary" style="font-size:11px">${esc(t(L, "eng.wbsWritesRoute", { route: (view && view.writes && view.writes.route) || "—" }))}</p>
        <p class="mono tertiary" style="font-size:10px;margin-top:6px">${esc(t(L, "eng.wbsWritesSent", { n: view && view.writes && view.writes.attempted ? "?" : "0" }))}</p>
      </div>
    </div>
    <div class="context-note" style="margin-top:12px" data-wbs-provenance>
      ${icon("info", "icon-sm")}<span>${esc(t(L, "eng.wbsReadsNote", {
        nodes: fmtNum(L, reads.nodes || 0),
        activities: reads.activities == null ? "—" : fmtNum(L, reads.activities),
        nodesStatus: reads.nodesReadStatus == null ? "—" : reads.nodesReadStatus,
        scheduleStatus: reads.scheduleStatus == null ? "—" : reads.scheduleStatus,
      }))}${dupCodes ? ` · ${esc(t(L, "eng.wbsDupCodes", { n: fmtNum(L, reads.duplicateCodeValues || 0), list: dupCodes }))}` : ""}${reads.duplicateIds ? ` · ${esc(t(L, "eng.wbsDupIds", { n: fmtNum(L, reads.duplicateIds) }))}` : ""}</span>
      ${q ? `<span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.wbsFilterNote", { shown: fmtNum(L, matched.length), total: fmtNum(L, reads.nodes || 0) }))}</span>` : ""}
      ${reads.milestonesCarried === false && reads.nodes ? `<span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.wbsMemberAbsent"))}</span>` : ""}
    </div>
    <div class="context-note" style="margin-top:8px" data-wbs-open>
      ${icon("alert", "icon-sm")}<span>${esc(t(L, "eng.wbsUsageNote"))}</span>
    </div>
  </div>`;
}

/* The bound Gantt tab (map item 25). Every bar is a window the platform answered: the stored plan pair
   from `…/p6/baselines/{id}/activities`, or the `actual_start`/`actual_finish` pair from the activity
   master. The sample chart this screen replaces drew its whole geometry from authored numbers — a fixed
   `2026-09-01..2027-07-31` track, Saturday/Sunday shading from `getUTCDay()`, summary bars from an
   `eng-model.js` rollup, a `critical` field on the sample row, and a "today" line from the browser clock
   (`screens-eng.js:494-619` at the cut this unit replaced). None of those five stand here: `settings`
   answers a `project_start` and a null `project_finish`, the master answers no planned start, the WBS read
   answers no dates on any node, and no GET on this runtime answers a computed CPM result — so the axis is
   the union of served dates, the only shaded days are the ones `day-facts` returned, and the two claims the
   tab used to make with no read behind them are printed as the codes the routes answered. */
const GT_DAY_MS = 86400000;
const GT_SETTINGS_ROUTE_CONTRACT = "p6-project-schedule-settings-api.v1";
const gtDay = (iso) => (iso == null ? null : Math.floor(Date.parse(`${iso}T00:00:00Z`) / GT_DAY_MS));

export function renderGanttServed(state) {
  const L = state.lang;
  const view = ganttView();
  const sections = ganttSections() || {};
  const ui = state.eng.gantt || (state.eng.gantt = { sel: null, filter: "" });
  const rows = (view && view.rows) || [];
  const reads = (view && view.reads) || {};
  const axis = (view && view.axis) || { start: null, end: null, dates: 0, families: [] };
  const settings = (view && view.settings) || null;
  const na = `<span class="tertiary">${esc(t(L, "eng.gtNoValue"))}</span>`;
  const day = (value) => (value == null ? na : `<span class="mono">${esc(value)}</span>`);
  const mono = (value) => (value == null || value === "" ? na : `<span class="mono">${esc(value)}</span>`);

  /* Geometry only: a date becomes a percentage along the served span. No bar here is placed by a date this
     screen computed, and the axis ends are min/max over the answered dates, stated in the caption below. */
  const spanStart = gtDay(axis.start);
  const spanDays = spanStart == null || gtDay(axis.end) == null ? 0 : gtDay(axis.end) - spanStart + 1;
  const place = (iso, wholeDays) => {
    const d = gtDay(iso);
    if (d == null || !spanDays) return null;
    return { left: ((d - spanStart) / spanDays) * 100, width: ((wholeDays == null ? 1 : wholeDays) / spanDays) * 100 };
  };

  const q = (ui.filter || "").trim().toLowerCase();
  const matched = q
    ? rows.filter((r) => `${r.id} ${r.name || ""} ${r.shortName || ""} ${r.wbsId || ""}`.toLowerCase().includes(q))
    : rows;
  const sel = rows.find((r) => r.id === ui.sel) || (matched[0] && matched[0].id ? rows.find((r) => r.id === matched[0].id) : null) || null;

  /* Month ruler over the served span. Ticks are calendar divisions of the axis, not data: nothing is drawn
     at a month the reads never reached, and the count is printed so a reader can see the ruler was bounded
     rather than assumed. */
  const months = [];
  if (spanDays) {
    const first = new Date(spanStart * GT_DAY_MS);
    let y = first.getUTCFullYear();
    let m = first.getUTCMonth();
    while (months.length < 60) {
      const startOfMonth = Math.floor(Date.UTC(y, m, 1) / GT_DAY_MS);
      const endOfMonth = Math.floor(Date.UTC(y, m + 1, 1) / GT_DAY_MS);
      const lo = Math.max(startOfMonth, spanStart);
      const hi = Math.min(endOfMonth - 1, gtDay(axis.end));
      if (hi >= lo) {
        months.push({
          key: `${y}-${String(m + 1).padStart(2, "0")}`,
          left: ((lo - spanStart) / spanDays) * 100,
          width: ((hi - lo + 1) / spanDays) * 100,
        });
      }
      m += 1;
      if (m > 11) { m = 0; y += 1; }
      if (startOfMonth > gtDay(axis.end)) break;
    }
  }

  const overrides = (view && view.overrides) || [];
  const exceptionBands = overrides.filter((o) => o.date && o.working === false && place(o.date));

  const trackFor = (r) => {
    if (!spanDays) return `<span class="tertiary" style="font-size:10px">${esc(t(L, "eng.gtNoAxis"))}</span>`;
    const parts = [];
    for (const band of exceptionBands) {
      const at = place(band.date);
      parts.push(`<span class="gs-band" style="left:${at.left}%;width:${Math.max(at.width, 0.6)}%" title="${esc(band.date)}" data-gantt-exception="${esc(band.date)}"></span>`);
    }
    if (r.baselinePair && r.window) {
      const at = place(r.window.start, gtDay(r.window.finish) - gtDay(r.window.start) + 1);
      parts.push(`<span class="gs-bar gs-bar--plan" style="left:${at.left}%;width:${Math.max(at.width, 0.4)}%"
        title="${esc(t(L, "eng.gtBarBaseline", { start: r.window.start, finish: r.window.finish, id: r.window.id }))}"
        data-gantt-bar="baseline" data-start="${esc(r.window.start)}" data-finish="${esc(r.window.finish)}" data-baseline-id="${esc(r.window.id)}"></span>`);
    }
    if (r.actualPair) {
      const at = place(r.actualStart, gtDay(r.actualFinish) - gtDay(r.actualStart) + 1);
      const fill = r.percent == null ? 0 : Math.max(0, Math.min(100, Number(r.percent)));
      parts.push(`<span class="gs-bar gs-bar--actual" style="left:${at.left}%;width:${Math.max(at.width, 0.4)}%"
        title="${esc(t(L, "eng.gtBarActual", { start: r.actualStart, finish: r.actualFinish, percent: String(r.percent) }))}"
        data-gantt-bar="actual" data-start="${esc(r.actualStart)}" data-finish="${esc(r.actualFinish)}" data-percent="${esc(String(r.percent))}">
        <span class="gs-bar__pct" style="width:${fill}%"></span></span>`);
    }
    for (const c of r.constraints) {
      if (!c.date || !place(c.date)) continue;
      const at = place(c.date);
      parts.push(`<span class="gs-mark" style="left:${at.left}%" title="${esc(t(L, "eng.gtConstraintMarker", { type: c.type || "—", date: c.date }))}"
        data-gantt-constraint="${esc(c.date)}" data-type="${esc(c.type || "")}"></span>`);
    }
    if (!parts.length) return `<span class="tertiary" style="font-size:10px">${esc(t(L, "eng.gtUnpainted"))}</span>`;
    return parts.join("");
  };

  const rowFor = (r) => `<tr class="gs-row${sel && r.id === sel.id ? " is-selected" : ""}" data-gantt-row data-id="${esc(r.id)}"
      data-baseline="${r.baselinePair ? "true" : "false"}" data-actual="${r.actualPair ? "true" : "false"}"
      data-constraints="${r.constraints.length}" data-percent="${r.percent == null ? "" : esc(String(r.percent))}"
      data-status="${esc(r.status || "")}"${sel && r.id === sel.id ? ' data-selected="true"' : ""}
      aria-selected="${Boolean(sel && r.id === sel.id)}" style="cursor:pointer">
    <td class="mono" style="font-size:10px">${esc(r.id)}</td>
    <td>${r.name == null ? na : esc(r.name)}</td>
    <td><span class="badge badge--neutral mono">${esc(r.status || "—")}</span></td>
    <td class="num">${r.percent == null ? na : `<span class="mono">${esc(String(r.percent))}</span>`}</td>
    <td class="gs-track">${trackFor(r)}</td>
    <td class="mono" style="font-size:10px;white-space:nowrap">${r.window && r.window.start && r.window.finish
      ? `${esc(r.window.start)} → ${esc(r.window.finish)}` : na}</td>
    <td class="mono" style="font-size:10px;white-space:nowrap">${r.actualPair
      ? `${esc(r.actualStart)} → ${esc(r.actualFinish)}` : na}</td>
    <td class="num">${mono(r.plannedFinish)}</td>
    <td class="mono" style="font-size:10px;white-space:nowrap">${r.constraints.length
      ? r.constraints.map((c) => esc(c.dateRaw || "—")).join(", ") : na}</td>
  </tr>`;

  const facts = (pairs) => `<div class="res-facts">${pairs.map(([key, value]) => `<div class="res-fact"><span class="caps-label">${esc(t(L, key))}</span><span>${value}</span></div>`).join("")}</div>`;
  const refusalNote = (refusal) => `<p class="mono tertiary" style="font-size:10px;margin-top:8px">${esc(t(L, "eng.gtRefusalNote", {
    code: refusal && refusal.code ? refusal.code : "—",
    status: refusal && refusal.status != null ? refusal.status : "—",
    key: refusal && refusal.messageKey ? refusal.messageKey : "—",
    retry: refusal ? String(refusal.retryable === true) : "—",
  }))}</p>`;
  const refusedOf = (key) => (view && view.refused && view.refused[key]) || null;

  const detailFacts = sel ? facts([
    ["eng.gtIdField", `<span class="mono">${esc(sel.id)}</span>`],
    ["eng.gtNameField", sel.name == null ? na : `<span>${esc(sel.name)}</span>`],
    ["eng.gtShortField", mono(sel.shortName)],
    ["eng.gtTypeField", `<span class="mono">${esc(sel.type || "—")}</span>`],
    ["eng.gtStatusField", `<span class="mono">${esc(sel.status || "—")}</span>`],
    ["eng.gtNodeField", sel.wbsId ? `<span class="mono">${esc(sel.wbsId)}</span>` : na],
    ["eng.gtDurationField", sel.duration == null ? na : `<span class="mono">${esc(sel.duration)}${sel.durationUnit ? ` ${esc(sel.durationUnit)}` : ""}</span>`],
    ["eng.gtPercentField", sel.percent == null ? na : `<span class="mono">${esc(String(sel.percent))}</span>${sel.percentType ? ` <span class="mono tertiary" style="font-size:10px">${esc(sel.percentType)}</span>` : ""}`],
    ["eng.gtPlanStartField", sel.window ? day(sel.window.start) : na],
    ["eng.gtPlanFinishField", sel.window ? day(sel.window.finish) : na],
    ["eng.gtBudgetField", sel.window && sel.window.cost != null
      ? `<span class="mono">${esc(sel.window.cost)}${sel.window.currency ? ` ${esc(sel.window.currency)}` : ""}</span>` : na],
    ["eng.gtActualStartField", day(sel.actualStart)],
    ["eng.gtActualFinishField", day(sel.actualFinish)],
    ["eng.gtPlannedFinishField", day(sel.plannedFinish)],
    ["eng.gtConstraintField", sel.constraints.length
      ? `<span class="mono">${sel.constraints.map((c) => `${esc(c.type || "—")} ${esc(c.dateRaw || "—")}`).join(" · ")}</span>` : na],
    ["eng.gtRevisionField", mono(sel.revision)],
  ]) : "";

  return `<div class="page" style="max-width:none;padding:14px 16px" data-gantt-served
      data-gantt-rows="${fmtNum(L, reads.activities || 0)}" data-gantt-baseline-bars="${fmtNum(L, reads.baselineBars || 0)}"
      data-gantt-actual-bars="${fmtNum(L, reads.actualBars || 0)}" data-gantt-painted="${fmtNum(L, reads.rowsWithBar || 0)}"
      data-gantt-unpainted="${fmtNum(L, reads.rowsWithoutBar || 0)}" data-gantt-axis-start="${esc(axis.start || "")}"
      data-gantt-axis-end="${esc(axis.end || "")}" data-gantt-axis-dates="${fmtNum(L, reads.axisDates || 0)}"
      data-gantt-axis-values="${fmtNum(L, reads.axisValues || 0)}"
      data-gantt-constraints="${reads.constraints == null ? "" : fmtNum(L, reads.constraints)}"
      data-gantt-overrides="${reads.overrides == null ? "" : fmtNum(L, reads.overrides)}"
      data-gantt-links="${reads.links == null ? "" : fmtNum(L, reads.links)}"
      data-gantt-links-drawn="${reads.linksDrawable == null ? "" : fmtNum(L, reads.linksDrawable)}"
      data-gantt-cpm-code="${esc((refusedOf("cpm") || {}).code || "")}"
      data-gantt-comparison-code="${esc((refusedOf("comparison") || {}).code || "")}">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabGantt"))}</div><h1 class="page-head__title">${esc(t(L, "eng.gtTitle"))}</h1>
        <p class="page-head__sub">${esc(t(L, "eng.gtBoundSub", { project: view && view.projectId ? view.projectId : "—" }))}</p></div>
      <div class="page-head__actions"><span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.gtHelpRef"))}</span></div>
    </div>
    <div class="row" style="gap:6px;margin:0 0 10px;flex-wrap:wrap">
      <input class="input gs-filter" type="search" data-field="ganttFilter" value="${esc(ui.filter || "")}" placeholder="${esc(t(L, "eng.gtFilter"))}" aria-label="${esc(t(L, "eng.gtFilter"))}" style="width:200px" />
      <button class="btn btn--sm" type="button" data-action="source-retry">${icon("redo", "icon-xs")}${esc(t(L, "state.retry"))}</button>
      <span class="spacer"></span>
      <span class="badge badge--neutral">${esc(t(L, "eng.gtReadOnly"))}</span>
      <span class="mono tertiary" style="font-size:10px">${esc(view && view.contract ? view.contract : t(L, "eng.gtNoContract"))}${view && view.settingsContract ? ` · ${esc(view.settingsContract)}` : ""}${view && view.scopeRevision != null ? ` · ${esc(t(L, "eng.gtScopeRevField"))} ${esc(String(view.scopeRevision))}` : ""}</span>
    </div>

    <div class="card" data-gantt-timebase>
      <div class="card__head"><h2 class="card__title">${icon("calendar", "icon-sm")}${esc(t(L, "eng.gtTimebaseCard"))}</h2>
        <span class="caps-label">GET …/p6/schedule/settings · ${esc(GT_SETTINGS_ROUTE_CONTRACT)}</span></div>
      <div class="card__body">
        ${dataState(L, sections.timebase, { emptyKey: "eng.gtTimebaseEmpty", skeleton: 2, compact: true }) || facts([
          ["eng.gtStartField", settings ? day(settings.projectStart) : na],
          ["eng.gtFinishField", settings && settings.projectFinish ? day(settings.projectFinish)
            : `<span class="tertiary">${esc(t(L, settings && settings.projectFinishCarried === false ? "eng.gtFinishNull" : "eng.gtNoValue"))}</span>`],
          ["eng.gtModeField", settings ? mono(settings.mode) : na],
          ["eng.gtDataDateField", settings ? (settings.dataDate ? day(settings.dataDate) : `<span class="tertiary">${esc(t(L, "eng.gtDataDateAbsent"))}</span>`) : na],
          ["eng.gtCalendarField", settings && settings.calendar
            ? `<span class="mono">${esc(settings.calendar.id)}@${esc(settings.calendar.version || "—")}</span> <span class="mono tertiary" style="font-size:10px">${esc(settings.calendar.kind || "—")} · ${esc(settings.calendar.system || "—")}</span>` : na],
          ["eng.gtRevField", settings ? mono(settings.recordRevision) : na],
          ["eng.gtOptionKeysField", settings ? `<span class="mono">${fmtNum(L, settings.scheduleOptionKeys)}</span>` : na],
          ["eng.gtCriticalityField", settings && settings.criticalityConfig && settings.criticalityConfig.length
            ? `<span class="mono tertiary" style="font-size:10px">${settings.criticalityConfig.map((c) => `${esc(c.key)}=${esc(c.value)}`).join(" · ")}</span>` : na],
        ])}
        <p class="mono tertiary" style="font-size:10px;margin-top:8px" data-gantt-axis-note>${esc(t(L, "eng.gtAxisNote", {
          start: axis.start || "—", end: axis.end || "—", dates: fmtNum(L, reads.axisDates || 0),
          families: (axis.families || []).join(" + ") || "—",
        }))}</p>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-gantt-chart>
      <div class="card__head"><h2 class="card__title">${icon("gantt", "icon-sm")}${esc(t(L, "eng.gtChartCard"))}</h2>
        <span class="caps-label">${fmtNum(L, matched.length)}/${fmtNum(L, reads.activities || 0)} · ${esc(t(L, "eng.gtBarsLabel"))} ${fmtNum(L, reads.baselineBars || 0)} + ${fmtNum(L, reads.actualBars || 0)}</span></div>
      ${dataState(L, sections.bars, { emptyKey: "eng.gtChartEmpty", skeleton: 5 }) || `<div class="gs-ruler" aria-hidden="true" data-gantt-ruler="${months.length}">
          ${months.map((mo) => `<span style="left:${mo.left}%;width:${mo.width}%">${esc(mo.key)}</span>`).join("")}
        </div>
        <div class="dt-wrap" style="max-height:480px"><table class="dt gs-table" data-gantt-table
            data-gantt-months="${months.length}" data-gantt-bands="${exceptionBands.length}">
          <thead><tr><th>${esc(t(L, "eng.gtColId"))}</th><th>${esc(t(L, "eng.gtColName"))}</th>
            <th>${esc(t(L, "common.status"))}</th><th class="num">${esc(t(L, "eng.gtColPercent"))}</th>
            <th style="min-width:280px">${esc(t(L, "eng.gtColTrack"))}</th>
            <th>${esc(t(L, "eng.gtColBaseline"))}</th><th>${esc(t(L, "eng.gtColActual"))}</th>
            <th class="num">${esc(t(L, "eng.gtColPlannedFinish"))}</th>
            <th>${esc(t(L, "eng.gtColConstraint"))}</th></tr></thead>
          <tbody>${matched.map(rowFor).join("")}</tbody>
        </table></div>`}
      <div class="gantt-legend" data-gantt-legend>
        <span class="caps-label">${esc(t(L, "eng.gtLegendTitle"))}</span>
        <span class="legend-item"><span class="legend-swatch gs-swatch--plan"></span>${esc(t(L, "eng.gtLegendBaseline"))}</span>
        <span class="legend-item"><span class="legend-swatch gs-swatch--actual"></span>${esc(t(L, "eng.gtLegendActual"))}</span>
        <span class="legend-item"><span class="legend-swatch gs-swatch--mark"></span>${esc(t(L, "eng.gtLegendConstraint"))}</span>
        <span class="legend-item"><span class="legend-swatch gs-swatch--band"></span>${esc(t(L, "eng.gtLegendException", { n: fmtNum(L, reads.overridesNonWorking == null ? 0 : reads.overridesNonWorking) }))}</span>
      </div>
      <p class="mono tertiary" style="font-size:10px;margin:8px 14px 12px" data-gantt-census>${esc(t(L, "eng.gtCensus", {
        rows: fmtNum(L, reads.activities || 0),
        baseline: fmtNum(L, reads.baselineBars || 0),
        actual: fmtNum(L, reads.actualBars || 0),
        unpainted: fmtNum(L, reads.rowsWithoutBar || 0),
        mixed: fmtNum(L, reads.mixedPairs || 0),
        startOnly: fmtNum(L, reads.startOnly || 0),
        finishNoStart: fmtNum(L, reads.finishNoStart || 0),
      }))}</p>
      <p class="mono tertiary" style="font-size:10px;margin:0 14px 12px">${esc(t(L, "eng.gtPctNote", {
        numeric: fmtNum(L, reads.percentNumeric || 0), total: fmtNum(L, reads.activities || 0),
      }))}</p>
    </div>

    ${sel ? `<div class="card" style="margin-top:12px" data-gantt-panel data-gantt-id="${esc(sel.id)}"
        data-baseline="${sel.baselinePair ? "true" : "false"}" data-actual="${sel.actualPair ? "true" : "false"}"
        data-constraints="${sel.constraints.length}" data-percent="${sel.percent == null ? "" : esc(String(sel.percent))}">
      <div class="card__head"><h2 class="card__title">${icon("file", "icon-sm")}${esc(sel.name == null ? sel.id : sel.name)}</h2>
        <span class="mono tertiary" style="font-size:10px">${esc(sel.id)}</span></div>
      <div class="card__body">${detailFacts}</div>
    </div>` : ""}

    <div class="card" style="margin-top:12px" data-gantt-baseline>
      <div class="card__head"><h2 class="card__title">${icon("layers", "icon-sm")}${esc(t(L, "eng.gtBaselineCard"))}</h2>
        <span class="caps-label">GET …/p6/baselines → …/p6/baselines/{id}/activities</span></div>
      <div class="card__body">
        ${dataState(L, sections.baseline, { emptyKey: "eng.gtBaselineEmpty", skeleton: 2, compact: true }) || facts([
          ["eng.gtBaselineHeaderField", view && view.baselines && view.baselines.length
            ? view.baselines.map((b) => `<span class="mono">${esc(b.id)}</span> <span class="mono tertiary" style="font-size:10px">${esc(b.type || "—")} · ${esc(b.created || "—")}${b.sourceRevision != null ? ` · rev ${esc(b.sourceRevision)}` : ""}</span>`).join("<br>")
            : `<span class="tertiary">${esc(t(L, "eng.gtBaselineNone"))}</span>`],
          ["eng.gtBaselineChosenField", view && view.baselineChosen ? `<span class="mono">${esc(view.baselineChosen)}</span>` : na],
          ["eng.gtBaselineRowsField", reads.baselineRows == null ? `<span class="tertiary">${esc(t(L, "eng.gtBaselineUnread"))}</span>` : `<span class="mono">${fmtNum(L, reads.baselineRows)}</span>`],
          ["eng.gtBaselinePairsField", `<span class="mono">${fmtNum(L, reads.baselineBars || 0)}</span>`],
          ["eng.gtBaselineJoinField", reads.baselineRowsJoining == null ? na : `<span class="mono">${fmtNum(L, reads.baselineRowsJoining)}</span> ${esc(t(L, "eng.gtOfMaster", { n: fmtNum(L, reads.activities || 0) }))}${reads.baselineRowsOutside ? ` · ${esc(t(L, "eng.gtBaselineOutside", { n: fmtNum(L, reads.baselineRowsOutside) }))}` : ""}${reads.baselineDuplicateIds ? ` · ${esc(t(L, "eng.gtBaselineDup", { n: fmtNum(L, reads.baselineDuplicateIds) }))}` : ""}`],
        ])}
        ${refusedOf("baseline") || refusedOf("baselineRows") ? refusalNote(refusedOf("baseline") || refusedOf("baselineRows")) : ""}
        ${(view && view.baselines || []).length > 1 ? `<div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.gtBaselineMany", { n: fmtNum(L, view.baselines.length) }))}</span></div>` : ""}
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-gantt-constraints>
      <div class="card__head"><h2 class="card__title">${icon("alert", "icon-sm")}${esc(t(L, "eng.gtConstraintCard"))}</h2>
        <span class="caps-label">GET …/p6/constraints · p6-constraint-api.v1</span></div>
      <div class="card__body">
        ${dataState(L, sections.constraints, { emptyKey: "eng.gtConstraintEmpty", skeleton: 2, compact: true }) || `<p class="mono tertiary" style="font-size:11px" data-gantt-constraint-census>${esc(t(L, "eng.gtConstraintCensus", {
          rows: fmtNum(L, reads.constraints || 0),
          joining: fmtNum(L, reads.constraintsJoining || 0),
          outside: fmtNum(L, reads.constraintsOutside || 0),
          activities: fmtNum(L, reads.constraintActivities || 0),
          total: fmtNum(L, reads.activities || 0),
          types: Object.entries((view && view.constraintTypes) || {}).map(([k, n]) => `${k} ${fmtNum(L, n)}`).join(" · ") || "—",
          window: axis.start && (view && view.constraints || []).length
            ? `${esc(servedSpanFirst(view.constraints))}` : "—",
        }))}</p>`}
        ${refusedOf("constraints") ? refusalNote(refusedOf("constraints")) : ""}
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-gantt-logic>
      <div class="card__head"><h2 class="card__title">${icon("branch", "icon-sm")}${esc(t(L, "eng.gtLogicCard"))}</h2>
        <span class="caps-label">GET …/p6/relationships · p6-relationship-api.v1</span></div>
      <div class="card__body">
        ${dataState(L, sections.logic, { emptyKey: "eng.gtLogicEmpty", skeleton: 2, compact: true }) || `<p class="mono tertiary" style="font-size:11px" data-gantt-logic-census>${esc(t(L, "eng.gtLogicCensus", {
          edges: fmtNum(L, reads.links || 0),
          drawn: fmtNum(L, reads.linksDrawable || 0),
          outside: fmtNum(L, reads.linksOutsideRows || 0),
          lag: fmtNum(L, reads.linksWithLag || 0),
          types: Object.entries((view && view.linkTypes) || {}).map(([k, n]) => `${k} ${fmtNum(L, n)}`).join(" · ") || "—",
        }))}</p>`}
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.gtLogicNoArrows"))}</span></div>
        ${refusedOf("logic") ? refusalNote(refusedOf("logic")) : ""}
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-gantt-calendar>
      <div class="card__head"><h2 class="card__title">${icon("clock", "icon-sm")}${esc(t(L, "eng.gtCalendarCard"))}</h2>
        <span class="caps-label">GET …/p6/calendars/{id}/{version}/day-facts · p6-calendar-day-facts.v1</span></div>
      <div class="card__body">
        ${dataState(L, sections.calendar, { emptyKey: "eng.gtCalendarEmpty", skeleton: 2, compact: true }) || facts([
          ["eng.gtCalendarDaysField", `<span class="mono">${(overrides.length ? overrides : []).map((o) => `${esc(o.date || "—")} ${o.working === false ? "off" : (o.working === true ? "on" : "—")} ${esc(o.source || "")}`).join(" · ") || "—"}</span>`],
        ])}
        ${refusedOf("calendar") ? refusalNote(refusedOf("calendar")) : ""}
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.gtCalendarExceptionOnly", {
          off: fmtNum(L, reads.overridesNonWorking == null ? 0 : reads.overridesNonWorking),
          on: fmtNum(L, reads.overridesWorking == null ? 0 : reads.overridesWorking),
          other: fmtNum(L, reads.overridesOther == null ? 0 : reads.overridesOther),
        }))}</span></div>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-gantt-refusals>
      <div class="card__head"><h2 class="card__title">${icon("lock", "icon-sm")}${esc(t(L, "eng.gtRefusalsCard"))}</h2>
        <span class="caps-label">${esc(t(L, "eng.gtReadOnly"))}</span></div>
      <div class="card__body">
        <p class="mono" style="font-size:11px">${esc(t(L, "eng.gtCriticalCard"))}</p>
        <p class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.gtCriticalNote", { config: (settings && settings.criticalityConfig || []).map((c) => c.key).join(", ") || "—" }))}</p>
        ${refusalNote(refusedOf("cpm"))}
        <p class="mono" style="font-size:11px;margin-top:10px">${esc(t(L, "eng.gtComparisonCard"))}</p>
        ${refusalNote(refusedOf("comparison"))}
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-gantt-gaps>
      <div class="card__head"><h2 class="card__title">${icon("alert", "icon-sm")}${esc(t(L, "eng.gtGapsCard"))}</h2></div>
      <div class="card__body">
        ${facts([
          ["eng.gtGapCriticalField", `<span class="tertiary">${esc(t(L, "eng.gtNotDrawn"))}</span>`],
          ["eng.gtGapSummaryField", `<span class="tertiary">${esc(t(L, "eng.gtNotDrawn"))}</span>`],
          ["eng.gtGapMilestoneField", `<span class="tertiary">${esc(t(L, "eng.gtNotDrawn"))}</span>`],
          ["eng.gtGapWeekendField", `<span class="tertiary">${esc(t(L, "eng.gtNotDrawn"))}</span>`],
          ["eng.gtGapTodayField", `<span class="tertiary">${esc(t(L, "eng.gtNotDrawn"))}</span>`],
        ])}
        <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.gtGapPlannedStart", {
          startOnly: fmtNum(L, reads.startOnly || 0), mixed: fmtNum(L, reads.mixedPairs || 0),
          finishNoStart: fmtNum(L, reads.finishNoStart || 0),
        }))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.gtGapSummary", {
          rows: fmtNum(L, reads.activities || 0),
        }))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.gtGapMilestone", {
          types: Object.entries((view && view.typeCounts) || {}).map(([k, n]) => `${k} ${fmtNum(L, n)}`).join(" · ") || "—",
          zero: fmtNum(L, reads.zeroDurationRows || 0),
        }))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.gtGapWeekend", {
          system: settings && settings.calendar ? (settings.calendar.system || "—") : "—",
          kind: settings && settings.calendar ? (settings.calendar.kind || "—") : "—",
        }))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.gtGapFinish", {
          end: axis.end || "—",
        }))}</span></div>
      </div>
    </div>

    <div class="context-note" style="margin-top:12px" data-gantt-provenance>
      ${icon("info", "icon-sm")}<span>${esc(t(L, "eng.gtReadsNote", {
        activities: reads.activityStatus == null ? "—" : reads.activityStatus,
        settings: reads.settingsStatus == null ? "—" : reads.settingsStatus,
        baselines: reads.baselineListStatus == null ? "—" : reads.baselineListStatus,
        baselineRows: reads.baselineRowsStatus == null ? "—" : reads.baselineRowsStatus,
        constraints: reads.constraintStatus == null ? "—" : reads.constraintStatus,
        logic: reads.logicStatus == null ? "—" : reads.logicStatus,
        dayFacts: reads.dayFactsStatus == null ? "—" : reads.dayFactsStatus,
        cpm: reads.cpmStatus == null ? "—" : reads.cpmStatus,
        comparison: reads.comparisonStatus == null ? "—" : reads.comparisonStatus,
      }))}</span>
      ${q ? `<span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.gtFilterNote", { shown: fmtNum(L, matched.length), total: fmtNum(L, reads.activities || 0) }))}</span>` : ""}
      <span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.gtSentNote", { n: "0" }))}</span>
    </div>
  </div>`;
}

/** The constraint window as the read answered it: first and last served date, in the answer's own order. */
function servedSpanFirst(constraints) {
  const days = constraints.map((c) => c.date).filter(Boolean).sort();
  return days.length ? `${days[0]} → ${days[days.length - 1]}` : "—";
}

export function renderCosts(state) {
  const L = state.lang;
  const kpis = [
    ["BAC", "€ 21.9M"], ["EV", "€ 7.58M"], ["AC", "€ 7.72M"], ["EAC", "€ 22.28M"], ["VAC", "−€ 0.34M"],
  ];
  return `<div class="page" style="max-width:none;padding:14px 16px">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabCosts"))}</div><h1 class="page-head__title">${esc(t(L, "eng.costTitle"))}</h1><p class="page-head__sub">${esc(t(L, "eng.costSub"))}</p></div>
      <div class="page-head__actions"><span class="badge badge--warning">${esc(t(L, "common.estimate"))}</span></div>
    </div>
    <div class="kpi-grid" style="grid-template-columns:repeat(5,minmax(0,1fr))">
      ${kpis.map(([k, v], i) => `<div class="card kpi"><div class="kpi__label">${k}</div><div class="kpi__value" style="font-size:19px;${i === 4 ? "color:var(--cubi-danger)" : ""}">${v}</div><div class="kpi__delta">${i === 2 ? esc(t(L, "common.actual")) : i === 3 ? esc(t(L, "common.forecast")) : esc(t(L, "common.budget"))}</div></div>`).join("")}
    </div>
    <div class="ent-grid" style="grid-template-columns:minmax(0,1.4fr) minmax(300px,1fr)">
      <div class="card"><div class="card__head"><h2 class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "eng.costAccounts"))}</h2></div>
        <div class="dt-wrap" style="max-height:none"><table class="dt"><thead><tr><th>WBS</th><th>${esc(t(L, "common.name"))}</th><th class="num">${esc(t(L, "common.budget"))}</th><th class="num">${esc(t(L, "common.actual"))}</th><th class="num">${esc(t(L, "common.forecast"))}</th><th class="num">${esc(t(L, "common.variance"))}</th></tr></thead>
        <tbody>${wbs.map((w, i) => {
          const actual = [148, 3068, 3696, 806, 0, 0][i] * 1000;
          const forecast = [164, 6260, 6000, 3216, 2720, 3920][i] * 1000;
          const va = w.cost - forecast;
          return `<tr><td class="mono">${w.code}</td><td>${esc(tr(L, w.name))}</td><td class="num">${esc(money(L, w.cost, { compact: true }))}</td><td class="num">${esc(money(L, actual, { compact: true }))}</td><td class="num">${esc(money(L, forecast, { compact: true }))}</td><td class="num ${va < 0 ? "float-neg" : ""}">${esc(money(L, va, { compact: true }))}</td></tr>`;
        }).join("")}</tbody></table></div>
      </div>
      <div class="stack">
        <div class="card"><div class="card__head"><h2 class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "eng.cpi"))} / ${esc(t(L, "eng.spi"))}</h2></div>
          <div class="card__body">
            <div class="row" style="justify-content:space-between;font-size:11.5px"><span>CPI</span><strong>0.98</strong></div><div class="progress progress--warning" style="margin:5px 0 12px"><span style="width:98%"></span></div>
            <div class="row" style="justify-content:space-between;font-size:11.5px"><span>SPI</span><strong>0.96</strong></div><div class="progress progress--warning" style="margin-top:5px"><span style="width:96%"></span></div>
          </div>
        </div>
        <div class="card"><div class="card__head"><h2 class="card__title">${esc(t(L, "common.forecast"))}</h2></div><div class="card__body" style="font-size:11px;color:var(--cubi-text-secondary);line-height:1.6">${esc(t(L, "rep.footnote2"))}</div></div>
      </div>
    </div>
  </div>`;
}

export function renderProgress(state) {
  const L = state.lang;
  return `<div class="page" style="max-width:none;padding:14px 16px">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabProgress"))}</div><h1 class="page-head__title">${esc(t(L, "eng.progressTitle"))}</h1><p class="page-head__sub">${esc(t(L, "eng.progressSub"))}</p></div>
      <div class="page-head__actions"><span class="badge badge--info">CPI 0.98</span><span class="badge badge--warning">SPI 0.96</span></div>
    </div>
    <div class="card"><div class="card__body">
      <div class="row" style="justify-content:space-between;margin-bottom:4px"><span class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "rep.curve"))}</span>
        <div class="row" style="font-size:10px;color:var(--cubi-text-tertiary)">
          <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-planned)"></span>${esc(t(L, "common.planned"))}</span>
          <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-actual)"></span>${esc(t(L, "common.actual"))}</span>
          <span class="legend-item"><span class="legend-swatch" style="background:var(--cubi-chart-forecast)"></span>${esc(t(L, "common.forecast"))}</span>
        </div></div>
      ${lineChart({ labels: ["Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun"], series: [
        { name: "Planned", data: [6, 13, 21, 29, 37, 45, 53, 61, 70, 79], color: "var(--cubi-chart-planned)", dashed: true, dots: false },
        { name: "Actual", data: [5, 11, 18, null, null, null, null, null, null, null], color: "var(--cubi-chart-actual)" },
        { name: "Forecast", data: [5, 11, 18, 26, 34, 43, 52, 62, 74, 88], color: "var(--cubi-chart-forecast)", dashed: true, dots: false },
      ], yMax: 100, unit: "%", width: 980, height: 250, title: "S-curve" })}
    </div></div>
    <div class="row row--wrap" style="margin-top:12px;gap:12px;align-items:stretch">
      <div class="card" style="flex:1;min-width:300px"><div class="card__head"><h2 class="card__title">${icon("flag", "icon-sm")}${esc(t(L, "eng.milestones"))}</h2></div>
        <div class="card__body"><table class="detail-table"><thead><tr><th>${esc(t(L, "common.name"))}</th><th>${esc(t(L, "rep.forecastDate"))}</th><th>${esc(t(L, "rep.varianceCol"))}</th></tr></thead>
        <tbody>
          <tr><td>Guideway foundations complete</td><td>${esc(fmtDate(L, "2026-12-11"))}</td><td><span class="badge badge--warning">+5 wd</span></td></tr>
          <tr><td>Steel erection complete</td><td>${esc(fmtDate(L, "2027-03-05"))}</td><td><span class="badge badge--warning">+2 wd</span></td></tr>
          <tr><td>Signalling integration complete</td><td>${esc(fmtDate(L, "2027-04-30"))}</td><td><span class="badge badge--neutral">+2 wd</span></td></tr>
          <tr><td>Substantial completion</td><td>${esc(fmtDate(L, "2027-06-30"))}</td><td><span class="badge badge--success">0 wd</span></td></tr>
        </tbody></table></div>
      </div>
      <div class="card" style="flex:1;min-width:300px"><div class="card__head"><h2 class="card__title">${icon("alert", "icon-sm")}${esc(t(L, "common.critical"))}</h2></div>
        <div class="card__body"><div class="risk-list">
          ${activities.filter((a) => a.critical).slice(0, 5).map((a) => `<div class="risk-item"><span class="risk-item__score">0</span><div class="risk-item__body"><div class="t">${esc(tr(L, a.name))}</div><div class="s mono">${a.id} · ${esc(fmtDate(L, a.finish))}</div></div></div>`).join("")}
        </div></div>
      </div>
    </div>
  </div>`;
}

export function renderCalendars(state) {
  const L = state.lang;
  const book = calendarBook(calendars, activities, resources);
  const view = state.eng.cal || (state.eng.cal = { scope: "project", sel: null, month: DEMO_CAL_MONTH });
  const scoped = book.scoped(view.scope);
  const sel = scoped.find((c) => c.id === view.sel) || book.defaultCal(view.scope) || scoped[0] || null;
  const monthFirst = `${view.month}-01`;
  const year = Number(view.month.slice(0, 4));
  const monthIdx = Number(view.month.slice(5, 7)) - 1;
  const daysInMonth = new Date(Date.UTC(year, monthIdx + 1, 0)).getUTCDate();
  const weekStartMon = L !== "fa";
  const firstDow = new Date(Date.UTC(year, monthIdx, 1)).getUTCDay();
  const offset = weekStartMon ? (firstDow + 6) % 7 : firstDow;
  const weekdays = weekStartMon
    ? (L === "fa" ? ["د", "س", "چ", "پ", "ج", "ش", "ی"] : ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"])
    : (L === "fa" ? ["ش", "ی", "د", "س", "چ", "پ", "ج"] : ["Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"]);
  /* Column label → JS weekday index, so the bulk edit works in both week orders. */
  const dowOfColumn = weekdays.map((_, i) => (weekStartMon ? (i + 1) % 7 : i));
  const monthLabel = new Intl.DateTimeFormat(L === "fa" ? "fa-IR-u-ca-gregory" : "en-GB", { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(Date.UTC(year, monthIdx, 1)));

  const exOf = sel ? book.exceptions(sel.id) : [];
  const exIds = new Set(exOf.filter((x) => !x.inherited).map((x) => x.id));
  let monthWorkdays = 0;
  let monthHours = 0;
  let cells = "";
  for (let i = 0; i < offset; i += 1) cells += `<div class="cal-cell cal-cell--pad"></div>`;
  for (let d = 1; d <= daysInMonth; d += 1) {
    const iso = `${view.month}-${String(d).padStart(2, "0")}`;
    const st = sel ? book.dayState(sel.id, iso) : { work: false, hours: 0, source: "none" };
    if (st.work) { monthWorkdays += 1; monthHours += st.hours; }
    const isDataDate = iso === project.dataDate;
    const label = st.source === "exception" ? (st.work ? t(L, "eng.calExWork") : t(L, "eng.calExNonwork")) : "";
    cells += `<div class="cal-cell" data-cal-day data-date="${iso}" data-work="${st.work}" data-source="${esc(st.source)}"
      style="min-height:46px;border:1px solid var(--cubi-border-subtle);border-radius:4px;padding:3px 5px;background:${st.work ? "var(--cubi-bg-surface)" : "var(--cubi-bg-sunken)"};${isDataDate ? "outline:2px solid var(--cubi-copper);outline-offset:-1px" : ""}">
      <span style="font-size:10px;font-variant-numeric:tabular-nums;color:${isDataDate ? "var(--cubi-copper-text)" : "var(--cubi-text-secondary)"};font-weight:${isDataDate ? 700 : 500}">${fmtNum(L, d)}</span>
      ${isDataDate ? `<div style="font-size:8px;color:var(--cubi-copper-text);font-weight:700">${esc(t(L, "eng.dataDate"))}</div>` : ""}
      ${label ? `<div style="font-size:8px;color:var(--cubi-danger);font-weight:600">${esc(label)}</div>` : ""}
    </div>`;
  }

  const rowFor = (c) => {
    const assigned = book.assignmentsOf(c.id).length;
    /* p.169 — in the Resource scope the calendar is assigned to resources, so the count that the row
       shows has to be the one the Delete dialog moves. */
    const resUsed = c.scope === "resource" ? book.assignedResources(c.id).length : 0;
    const assignedShown = assigned + resUsed;
    return `<tr class="cal-row${sel && c.id === sel.id ? " is-selected" : ""}" data-cal data-id="${c.id}" data-scope="${c.scope}"${c.scope === "resource" ? ` data-shared="${c.shared !== false}"` : ""}${sel && c.id === sel.id ? ' data-selected="true"' : ""}>
      <td><span class="row" style="gap:5px;align-items:center">${icon("calendar", "icon-xs")}<span class="strong">${esc(tr(L, c.name))}</span></span>${c.scope === "resource" ? `<div class="tertiary" style="font-size:9.5px">${esc(t(L, c.shared === false ? "eng.calPersonal" : "eng.calShared"))}</div>` : ""}</td>
      <td>${c.default ? `<span class="badge badge--success">${esc(t(L, "eng.calDefault"))}</span>` : `<span class="tertiary">—</span>`}</td>
      <td class="num">${fmtNum(L, c.workweek.filter(Boolean).length)}</td>
      <td class="num">${esc(fmtNum(L, c.hoursPerDay))}</td>
      <td>${c.base && book.of(c.base) ? esc(tr(L, book.of(c.base).name)) : `<span class="tertiary">${esc(t(L, "eng.calBaseNone"))}</span>`}</td>
      <td class="num">${assignedShown ? esc(fmtNum(L, assignedShown)) : `<span class="tertiary">—</span>`}</td>
      <td><div class="row" style="gap:2px;justify-content:flex-end">
        <button class="row-icon" type="button" data-action="cal-modify" data-id="${c.id}" aria-label="${esc(t(L, "common.edit"))}" title="${esc(t(L, "eng.calModifyHint"))}">${icon("edit", "icon-xs")}</button>
        <button class="row-icon" type="button" data-action="cal-delete" data-id="${c.id}" aria-label="${esc(t(L, "common.delete"))}">${icon("trash", "icon-xs")}</button>
      </div></td>
    </tr>`;
  };

  const weekChips = sel ? sel.workweek.map((on, dow) => `<button class="btn btn--sm cal-col${on ? "" : " is-off"}" type="button" data-action="cal-col" data-dow="${dow}" title="${esc(t(L, "eng.calColHint"))}">
      <span class="caps-label">${esc(weekdays[dowOfColumn.findIndex((x) => x === dow)] || "")}</span> ${on ? "✓" : "×"}</button>`).join("") : "";

  const hp = sel ? { day: book.hoursPer(sel.id, "day"), week: book.hoursPer(sel.id, "week", project.dataDate), month: book.hoursPer(sel.id, "month", monthFirst) } : { day: { day: 0 }, week: { hours: 0, days: 0 }, month: { hours: 0, days: 0 } };
  const assignedList = sel ? book.assignmentsOf(sel.id) : [];
  const assignedRes = sel ? book.assignedResources(sel.id) : [];
  const impact = sel ? book.reschedule(sel.id) : [];

  return `<div class="page" style="max-width:none;padding:14px 16px">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabCalendars"))}</div><h1 class="page-head__title">${esc(t(L, "eng.calendarsTitle"))}</h1><p class="page-head__sub">${esc(t(L, "eng.calendarsSub"))}</p></div>
      <div class="page-head__actions"><span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.calHelpRef"))}</span></div>
    </div>
    <div class="tabs cal-tabs" role="tablist" aria-label="${esc(t(L, "eng.calScopes"))}">
      ${CAL_SCOPES.map((sc) => `<button type="button" role="tab" class="cal-tab" data-action="cal-scope" data-scope="${sc}" aria-selected="${view.scope === sc}">${esc(t(L, `eng.calScope_${sc}`))}</button>`).join("")}
    </div>
    <div class="row" style="gap:6px;margin:10px 0 0">
      <button class="btn btn--sm btn--primary" type="button" data-action="cal-add">${icon("plus", "icon-xs")}${esc(t(L, "eng.calAdd"))}</button>
      <button class="btn btn--sm" type="button" data-action="cal-modify"${sel ? "" : " disabled"}>${icon("edit", "icon-xs")}${esc(t(L, "eng.calModify"))}</button>
      <button class="btn btn--sm" type="button" data-action="cal-delete"${sel ? "" : " disabled"}>${icon("trash", "icon-xs")}${esc(t(L, "eng.calDelete"))}</button>
      <span class="spacer"></span>
      <button class="btn btn--sm" type="button" data-action="undo">${icon("undo", "icon-xs")}${esc(t(L, "eng.undo"))}</button>
    </div>
    <div class="card" style="margin-top:10px">
      <div class="card__head"><h2 class="card__title">${icon("calendar", "icon-sm")}${esc(t(L, `eng.calScope_${view.scope}`))}</h2><span class="caps-label">${esc(fmtNum(L, scoped.length))}</span></div>
      <div class="dt-wrap" style="max-height:none"><table class="dt cal-list">
        <thead><tr><th>${esc(t(L, "common.name"))}</th><th>${esc(t(L, "eng.calDefault"))}</th><th class="num">${esc(t(L, "eng.workingDays"))}</th><th class="num">${esc(t(L, "eng.calHoursDay"))}</th><th>${esc(t(L, "eng.calInherits"))}</th><th class="num">${esc(t(L, "eng.calAssigned"))}</th><th></th></tr></thead>
        <tbody>${scoped.map(rowFor).join("")}</tbody>
      </table></div>
    </div>
    <div class="ent-grid" style="grid-template-columns:minmax(0,1fr) 340px;margin-top:12px"
      data-cal-stats${sel ? ` data-cal-id="${sel.id}" data-cal-scope="${sel.scope}"` : ""}
      data-month="${view.month}" data-month-workdays="${monthWorkdays}" data-month-hours="${Math.round(monthHours * 10) / 10}"
      data-hours-day="${hp.day.day ?? 0}" data-hours-week="${Math.round((hp.week.hours || 0) * 10) / 10}" data-hours-month="${Math.round(hp.month.hours || 0)}"
      data-base="${sel ? esc(sel.base || "") : ""}" data-default="${sel ? Boolean(sel.default) : false}"
      data-exceptions="${exOf.length}" data-exceptions-inherited="${exOf.filter((x) => x.inherited).length}"
      data-workweek="${sel ? sel.workweek.map((on) => (on ? 1 : 0)).join("") : ""}"
      data-assignments="${assignedList.map((a) => a.id).join(",")}" data-assigned-resources="${assignedRes.map((r) => r.id).join(",")}" data-impact="${impact.length}">
      <div class="card">
        <div class="card__head">
          <h2 class="card__title">${icon("calendar", "icon-sm")}${esc(monthLabel)}</h2>
          <div class="row" style="gap:4px">
            <button class="icon-btn" type="button" data-action="cal-month" data-dir="-1" aria-label="${esc(t(L, "eng.calPrevMonth"))}"><span style="display:inline-block;transform:scaleX(-1)">${icon("chevron-right", "icon-sm")}</span></button>
            <button class="icon-btn" type="button" data-action="cal-month" data-dir="1" aria-label="${esc(t(L, "eng.calNextMonth"))}">${icon("chevron-right", "icon-sm")}</button>
            ${sel ? `<span class="caps-label">${esc(fmtNum(L, sel.workweek.filter(Boolean).length))} ${esc(t(L, "eng.workingDays"))}</span>` : ""}
          </div>
        </div>
        <div class="card__body">
          ${sel ? `<div class="row row--wrap" style="gap:4px;margin-bottom:8px">${weekChips}</div>` : ""}
          <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:4px;margin-bottom:4px">${weekdays.map((w, i) => `<button class="cal-colhead" type="button" data-action="cal-col" data-dow="${dowOfColumn[i]}" title="${esc(t(L, "eng.calColHint"))}" style="text-align:center;font-size:9px;font-weight:700;color:var(--cubi-text-tertiary);text-transform:uppercase;background:none;border:0;cursor:pointer">${w}</button>`).join("")}</div>
          <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:4px">${cells}</div>
        </div>
      </div>
      <div class="stack">
        ${sel ? `<div class="card"><div class="card__head"><h2 class="card__title">${esc(t(L, "eng.calDetail"))}</h2>${sel.default ? `<span class="badge badge--success">${esc(t(L, "eng.calDefault"))}</span>` : ""}</div>
          <div class="card__body" style="font-size:11.5px">
            <div class="strong">${esc(tr(L, sel.name))}</div>
            <p class="muted" style="font-size:10.5px;margin-top:3px">${esc(t(L, "eng.workingDays"))}: ${esc(sel.workweek.map((on, d) => on ? weekdayName(L, d) : "").filter(Boolean).join(" · ") || t(L, "eng.calNoWorkday"))} · ${esc(fmtNum(L, sel.hoursPerDay))} h${sel.shift ? ` (${sel.shift.start}–${sel.shift.end})` : ""}</p>
            <div class="row" style="justify-content:space-between;margin-top:6px;font-size:10.5px"><span class="tertiary">${esc(t(L, "eng.calHoursPeriod"))}</span><span class="mono">${esc(fmtNum(L, hp.day.day))} / ${esc(t(L, "eng.calPerDayShort"))}</span></div>
            <div class="row" style="justify-content:space-between;font-size:10.5px"><span class="tertiary"></span><span class="mono">${esc(fmtNum(L, Math.round(hp.week.hours * 10) / 10))} / ${esc(t(L, "eng.calPerWeekShort"))}</span></div>
            <div class="row" style="justify-content:space-between;font-size:10.5px"><span class="tertiary"></span><span class="mono">${esc(fmtNum(L, hp.month.hours))} / ${esc(t(L, "eng.calPerMonthShort"))}</span></div>
            <hr class="divider" style="margin:9px 0" />
            <div class="row" style="justify-content:space-between;font-size:10.5px"><span class="tertiary">${esc(t(L, "eng.calInherits"))}</span><span>${sel.base && book.of(sel.base) ? esc(tr(L, book.of(sel.base).name)) : `<span class="tertiary">${esc(t(L, "eng.calBaseNone"))}</span>`}</span></div>
            <div class="row" style="justify-content:space-between;font-size:10.5px;margin-top:4px"><span class="tertiary">${esc(t(L, "eng.calAssigned"))}</span><span>${assignedList.length + assignedRes.length ? esc(fmtNum(L, assignedList.length + assignedRes.length)) : `<span class="tertiary">${esc(t(L, "eng.calNoneAssigned"))}</span>`}</span></div>
          </div></div>` : ""}
        <div class="card"><div class="card__head"><h2 class="card__title">${esc(t(L, "eng.exceptions"))}</h2><span class="caps-label">${esc(fmtNum(L, exOf.length))}</span></div>
          <div class="card__body" style="font-size:11px">
            ${exOf.length ? exOf.map((x) => `<div class="row" style="justify-content:space-between;padding:4px 0">
              <span>${esc(fmtDate(L, x.from))}${x.to !== x.from ? ` – ${esc(fmtDate(L, x.to))}` : ""}<div class="tertiary" style="font-size:9.5px">${esc(x.name ? tr(L, x.name) : t(L, "eng.calException"))}${x.inherited ? ` · ${esc(t(L, "eng.calInherited"))}` : ""}</div></span>
              <span class="badge ${x.type === "nonwork" ? "badge--neutral" : "badge--info"}">${esc(t(L, x.type === "nonwork" ? "eng.calExNonwork" : x.type === "work" ? "eng.calExWork" : "eng.calExCustom"))}</span>
            </div>`).join("") : `<p class="tertiary" style="font-size:10.5px;margin:0">${esc(t(L, "eng.calNoExceptions"))}</p>`}
          </div></div>
        ${assignedList.length ? `<div class="card"><div class="card__head"><h2 class="card__title">${esc(t(L, "eng.calAssignments"))}</h2></div>
          <div class="dt-wrap" style="max-height:none"><table class="dt"><thead><tr><th>ID</th><th>${esc(t(L, "common.name"))}</th><th class="num">${esc(t(L, "eng.calDurField"))}</th><th>${esc(t(L, "common.finish"))}</th></tr></thead>
          <tbody>${assignedList.slice(0, 8).map((a) => `<tr><td><span class="mono">${esc(a.id)}</span></td><td>${esc(tr(L, a.name))}</td><td class="num">${esc(fmtNum(L, a.duration))}</td><td>${esc(fmtDate(L, a.finish))}</td></tr>`).join("")}</tbody></table></div>
          ${assignedList.length > 8 ? `<div class="card__body tertiary" style="font-size:10px">${esc(t(L, "eng.calMoreAssigned", { n: fmtNum(L, assignedList.length) }))}</div>` : ""}</div>` : ""}
        ${assignedRes.length ? `<div class="card"><div class="card__head"><h2 class="card__title">${esc(t(L, "eng.calAssignedResources"))}</h2><span class="caps-label">${esc(fmtNum(L, assignedRes.length))}</span></div>
          <div class="dt-wrap" style="max-height:none"><table class="dt"><thead><tr><th>ID</th><th>${esc(t(L, "common.name"))}</th><th>${esc(t(L, "common.type"))}</th><th class="num">${esc(t(L, "eng.resMaxTime"))}</th></tr></thead>
          <tbody>${assignedRes.slice(0, 8).map((r) => `<tr data-cal-res-row="${esc(r.id)}"><td><button class="linklike mono" type="button" data-action="cal-goto-resource" data-id="${esc(r.id)}">${esc(r.id)}</button></td><td>${esc(tr(L, r.name))}</td><td>${esc(t(L, RES_TYPE_LABEL[r.type] || "eng.resTypeLabor"))}</td><td class="num">${esc(fmtNum(L, r.maxPerTime ?? 0))}</td></tr>`).join("")}</tbody></table></div>
          ${assignedRes.length > 8 ? `<div class="card__body tertiary" style="font-size:10px">${esc(t(L, "eng.calMoreAssigned", { n: fmtNum(L, assignedRes.length) }))}</div>` : ""}</div>` : ""}
        ${impact.length ? `<div class="context-note" data-cal-impact="${impact.length}" data-cal-impact-ids="${esc(impact.map((x) => x.id).join(","))}">${icon("alert", "icon-sm")}<span>${esc(t(L, "eng.calImpactNote", { n: fmtNum(L, impact.length) }))}</span></div>` : ""}
        <div class="context-note">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.calSessionNote"))}</span></div>
      </div>
    </div>
  </div>`;
}

export function renderEngReports(state) {
  const L = state.lang;
  return `<div class="page" style="max-width:none;padding:14px 16px">
    <div class="page-head"><div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabReports"))}</div><h1 class="page-head__title">${esc(t(L, "rep.title"))}</h1><p class="page-head__sub">${esc(t(L, "rep.sub"))}</p></div>
    <div class="page-head__actions"><a class="btn btn--sm btn--primary" href="#/reports">${icon("doc", "icon-xs")}${esc(t(L, "common.open"))} ${esc(t(L, "rep.reportTitle"))}</a></div></div>
    <div class="card"><div class="card__body" style="display:flex;gap:14px;align-items:center;flex-wrap:wrap">
      <span class="state-box__icon">${icon("doc", "icon-lg")}</span>
      <div style="flex:1;min-width:240px"><div class="strong">${esc(t(L, "rep.reportTitle"))} — ${esc(t(L, "rep.periodOpt"))}</div><div class="tertiary" style="font-size:11px;margin-top:2px">R03 · ${esc(t(L, "rep.draft"))} · ${esc(fmtDate(L, project.dataDate))}</div></div>
      <a class="btn btn--sm" href="#/reports">${esc(t(L, "common.open"))}${icon("chevron-right", "icon-xs icon-directional")}</a>
    </div></div>
  </div>`;
}
/* The bound Relationships tab (map item 26). Every row is one edge the platform answered: the two ends, the
   type, the lag as the route's own decimal string with the unit that string came in, and the record revision.
   The screen this replaces drew `state.eng.links` - the sixteen rows authored at `data.js:204-221`, which
   answer FS x13 and SS x3 and carry a `critical` literal on six of them - and offered a per-row type select
   naming all four codes, an integer lag input with no unit beside it, and add/remove affordances that rewrote
   that array in the page (`screens-eng.js:528-558` at the cut this unit replaced). Measured on the booted
   preview at `cfa616e391e06e91d7dbdb4ca9a6f93702c0d9b9` across the five projects the register lists, with 40
   GETs and zero non-GET, the same family answers 735 edges (238 on each reference project, 15 and 6 on the
   preview ones): FS, SS and FF only, `working-day` as the unit on every row, lag from `0` to `1` with nothing
   negative, both ends of every edge present in the activity master, no self-loop, no repeated triple and no
   cycle, a lag-calendar that answers 200 with zero assignments on all five projects, and no computed
   criticality - `.../p6/schedule/snapshots` answers 405. So the table below prints the served network, and the
   invented criticality, the unitless lag and the four write affordances give way to what the reads answered. */
export function renderRelationshipsServed(state) {
  const L = state.lang;
  const view = relationshipsView();
  const sections = relationshipsSections() || {};
  const rows = (view && view.rows) || [];
  const census = (view && view.census) || {};
  const reads = (view && view.reads) || {};
  const typeCounts = (view && view.typeCounts) || {};
  const lagHist = (view && view.lagHist) || {};
  const lagUnitCounts = (view && view.lagUnitCounts) || {};
  const overrides = view ? view.overrides : null;
  const overrideOptions = (view && view.overrideOptions) || {};
  const criticalityConfig = (view && view.criticalityConfig) || [];
  const na = `<span class="tertiary">${esc(t(L, "eng.gtNoValue"))}</span>`;
  const mono = (value) => (value == null || value === "" ? na : `<span class="mono">${esc(value)}</span>`);
  const facts = (pairs) => `<div class="res-facts">${pairs.map(([key, value]) => `<div class="res-fact"><span class="caps-label">${esc(t(L, key))}</span><span>${value}</span></div>`).join("")}</div>`;
  const refusalNote = (refusal) => `<p class="mono tertiary" style="font-size:10px;margin-top:8px">${esc(t(L, "eng.gtRefusalNote", {
    code: refusal && refusal.code ? refusal.code : "—",
    status: refusal && refusal.status != null ? refusal.status : "—",
    key: refusal && refusal.messageKey ? refusal.messageKey : "—",
    retry: refusal ? String(refusal.retryable === true) : "—",
  }))}</p>`;
  const refusedOf = (key) => (view && view.refused && view.refused[key]) || null;

  /* The filter is the client's own narrowing of a complete read. Measured: `?predecessor_id=` and
     `?page_size=1` both still answered all 238 edges, so the route filters nothing and no request is made
     when this select changes — the count beside each option is the read's, not a page's. */
  /* The four types the sample screen's selects offered. Measured, the read answered FS, SS and FF and never
     once answered SF on any of the five projects, while the authored network itself carries only FS and SS —
     so a zero beside an option here is a fact about the read, not a page that has not loaded. The list stays
     in this screen instead of coming from the read because the select has to name the option the platform
     did not answer for the filter to be honest about it. */
  const RL_TYPES = ["FS", "SS", "FF", "SF"];
  const filter = state.eng.relTypeFilter || "all";
  const matched = filter === "all" ? rows : rows.filter((r) => (r.type || "") === filter);
  const unitList = Object.keys(lagUnitCounts);

  const rowFor = (r) => {
    const join = r.predMissing && r.succMissing ? "neither" : r.predMissing ? "pred" : r.succMissing ? "succ" : "both";
    return `<tr class="rl-row" data-rel-row data-id="${esc(r.id)}" data-type="${esc(r.type || "")}"
        data-lag="${esc(r.lag == null ? "" : r.lag)}" data-lag-unit="${esc(r.lagUnit || "")}"
        data-join="${join}" data-rev="${esc(r.revision == null ? "" : r.revision)}">
      <td class="mono" style="font-size:10px">${esc(r.id)}</td>
      <td class="mono" style="font-size:10px">${esc(r.predecessor || "—")}${r.predMissing
        ? ` <span class="badge badge--warning">${esc(t(L, "eng.rlEndAbsent"))}</span>` : ""}</td>
      <td>${r.predName == null ? na : esc(r.predName)}</td>
      <td class="mono" style="font-size:10px">${esc(r.successor || "—")}${r.succMissing
        ? ` <span class="badge badge--warning">${esc(t(L, "eng.rlEndAbsent"))}</span>` : ""}</td>
      <td>${r.succName == null ? na : esc(r.succName)}</td>
      <td><span class="badge badge--neutral mono">${esc(r.type || "—")}</span></td>
      <td class="num"><span class="mono">${esc(r.lag == null ? "—" : r.lag)}</span>${r.lagUnit
        ? ` <span class="mono tertiary" style="font-size:10px">${esc(r.lagUnit)}</span>` : ""}</td>
      <td class="num">${mono(r.revision)}</td>
    </tr>`;
  };

  return `<div class="page" style="max-width:none;padding:14px 16px" data-rel-served
      data-rel-edges="${fmtNum(L, census.edges || 0)}" data-rel-painted="${fmtNum(L, census.painted || 0)}"
      data-rel-unpainted="${fmtNum(L, census.unpainted || 0)}" data-rel-shown="${fmtNum(L, matched.length)}"
      data-rel-activities="${fmtNum(L, census.activities || 0)}" data-rel-endpoints="${fmtNum(L, census.edgeEndpoints || 0)}"
      data-rel-missing-pred="${fmtNum(L, census.missingPred || 0)}" data-rel-missing-succ="${fmtNum(L, census.missingSucc || 0)}"
      data-rel-distinct-ids="${fmtNum(L, census.distinctIds || 0)}" data-rel-dup-ids="${fmtNum(L, census.dupIds || 0)}"
      data-rel-dup-triples="${fmtNum(L, census.dupTriples || 0)}" data-rel-dup-pairs="${fmtNum(L, census.dupPairs || 0)}"
      data-rel-self-loops="${fmtNum(L, census.selfLoops || 0)}" data-rel-cyclic="${census.cyclic ? "true" : "false"}"
      data-rel-lag-zero="${fmtNum(L, census.lagZero || 0)}" data-rel-lag-nonzero="${fmtNum(L, census.lagNonZero || 0)}"
      data-rel-lag-null="${fmtNum(L, census.lagNull || 0)}" data-rel-lag-negative="${fmtNum(L, census.lagNegative || 0)}"
      data-rel-lag-distinct="${fmtNum(L, census.lagDistinct || 0)}" data-rel-lag-min="${esc(census.lagMin == null ? "" : census.lagMin)}"
      data-rel-lag-max="${esc(census.lagMax == null ? "" : census.lagMax)}" data-rel-lag-units="${esc(unitList.join("+"))}"
      data-rel-overrides="${census.overrides == null ? "" : fmtNum(L, census.overrides)}"
      data-rel-sf="${fmtNum(L, typeCounts.SF == null ? 0 : typeCounts.SF)}"
      data-rel-critical-code="${esc((refusedOf("critical") || {}).code || (sections.critical || {}).code || "")}"
      data-rel-edits-code="${esc((sections.edits || {}).code || "")}"
      data-rel-contract="${esc((view && view.contract) || "")}" data-rel-lag-contract="${esc((view && view.lagContract) || "")}"
      data-rev-distinct="${fmtNum(L, census.revDistinct || 0)}">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabRelationships"))}</div>
        <h1 class="page-head__title">${esc(t(L, "eng.rlTitle"))}</h1>
        <p class="page-head__sub">${esc(t(L, "eng.rlBoundSub", { project: view && view.projectId ? view.projectId : "—" }))}</p></div>
      <div class="page-head__actions"><span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.rlHelpRef"))}</span></div>
    </div>
    <div class="row" style="gap:6px;margin:0 0 10px;flex-wrap:wrap">
      <select class="select rl-filter" data-action="rel-filter" aria-label="${esc(t(L, "eng.rlFilterLabel"))}" style="width:190px">
        ${["all"].concat(RL_TYPES).map((ty) => `<option value="${ty}" ${filter === ty ? "selected" : ""}>${ty === "all"
          ? esc(t(L, "eng.rlFilterAll", { n: fmtNum(L, census.edges || 0) }))
          : `${ty} ${fmtNum(L, typeCounts[ty] == null ? 0 : typeCounts[ty])}`}</option>`).join("")}
      </select>
      <button class="btn btn--sm" type="button" data-action="source-retry">${icon("redo", "icon-xs")}${esc(t(L, "state.retry"))}</button>
      <button class="btn btn--sm" type="button" data-action="rel-write-blocked">${icon("plus", "icon-xs")}${esc(t(L, "eng.addRelationship"))}</button>
      <span class="spacer"></span>
      <span class="badge badge--neutral">${esc(t(L, "eng.gtReadOnly"))}</span>
      <span class="mono tertiary" style="font-size:10px">${esc(view && view.contract ? view.contract : t(L, "eng.gtNoContract"))}${view && view.lagContract ? ` · ${esc(view.lagContract)}` : ""}${view && view.scopeRevision != null ? ` · ${esc(t(L, "eng.gtScopeRevField"))} ${esc(String(view.scopeRevision))}` : ""}</span>
    </div>

    <div class="card" data-rel-network>
      <div class="card__head"><h2 class="card__title">${icon("network", "icon-sm")}${esc(t(L, "eng.rlNetworkCard"))}</h2>
        <span class="caps-label">GET …/p6/relationships · ${esc((view && view.contract) || t(L, "eng.gtNoContract"))}</span></div>
      ${dataState(L, sections.edges, { emptyKey: "eng.rlNetworkEmpty", skeleton: 5 }) || `<div class="dt-wrap" style="max-height:460px">
        <table class="dt rl-table" data-rel-table data-rel-shown="${fmtNum(L, matched.length)}">
          <thead><tr><th>${esc(t(L, "eng.rlColId"))}</th><th>${esc(t(L, "eng.rlColPred"))}</th><th>${esc(t(L, "eng.rlColPredName"))}</th>
            <th>${esc(t(L, "eng.rlColSucc"))}</th><th>${esc(t(L, "eng.rlColSuccName"))}</th>
            <th>${esc(t(L, "eng.type"))}</th><th class="num">${esc(t(L, "eng.rlColLag"))}</th>
            <th class="num">${esc(t(L, "eng.gtRevField"))}</th></tr></thead>
          <tbody>${matched.map(rowFor).join("")}</tbody>
        </table></div>`}
      <p class="mono tertiary" style="font-size:10px;margin:8px 14px 4px" data-rel-census>${esc(t(L, "eng.rlCensus", {
        edges: fmtNum(L, census.edges || 0),
        ids: fmtNum(L, census.distinctIds || 0),
        activities: fmtNum(L, census.activities || 0),
        pred: fmtNum(L, census.distinctPred || 0),
        succ: fmtNum(L, census.distinctSucc || 0),
        endpoints: fmtNum(L, census.edgeEndpoints || 0),
        painted: fmtNum(L, census.painted || 0),
      }))}</p>
      <p class="mono tertiary" style="font-size:10px;margin:0 14px 12px" data-rel-integrity>${esc(t(L, "eng.rlIntegrity", {
        selfLoops: fmtNum(L, census.selfLoops || 0),
        dupTriples: fmtNum(L, census.dupTriples || 0),
        dupPairs: fmtNum(L, census.dupPairs || 0),
        dupIds: fmtNum(L, census.dupIds || 0),
        cyclic: census.cyclic ? t(L, "eng.rlCyclicYes") : t(L, "eng.rlCyclicNo"),
        rev: fmtNum(L, census.revDistinct || 0),
      }))}</p>
      ${filter !== "all" ? `<p class="mono tertiary" style="font-size:10px;margin:0 14px 12px">${esc(t(L, "eng.rlFilterNote", {
        shown: fmtNum(L, matched.length), total: fmtNum(L, census.edges || 0), type: filter,
      }))}</p>` : ""}
      ${refusedOf("edges") ? refusalNote(refusedOf("edges")) : ""}
    </div>

    <div class="card" style="margin-top:12px" data-rel-endpoints>
      <div class="card__head"><h2 class="card__title">${icon("table", "icon-sm")}${esc(t(L, "eng.rlEndpointsCard"))}</h2>
        <span class="caps-label">GET …/p6/activities · ${esc((view && view.activityContract) || t(L, "eng.gtNoContract"))}</span></div>
      <div class="card__body">
        ${dataState(L, sections.endpoints, { emptyKey: "eng.rlEndpointsEmpty", skeleton: 2, compact: true }) || facts([
          ["eng.rlMasterField", `<span class="mono">${fmtNum(L, census.activities || 0)}</span> ${esc(t(L, "eng.rlRowsWord"))}`],
          ["eng.rlJoinedField", `<span class="mono">${fmtNum(L, census.painted || 0)}</span> ${esc(t(L, "eng.rlOfEdges", { n: fmtNum(L, census.edges || 0) }))}`],
          ["eng.rlAbsentField", census.missingPred || census.missingSucc
            ? `<span class="mono">${fmtNum(L, census.missingPred || 0)} ${esc(t(L, "eng.rlPredWord"))} · ${fmtNum(L, census.missingSucc || 0)} ${esc(t(L, "eng.rlSuccWord"))}</span>`
            : `<span class="tertiary">${esc(t(L, "eng.rlNoneAbsent"))}</span>`],
          ["eng.rlFanField", `<span class="mono">${fmtNum(L, census.distinctPred || 0)} → ${fmtNum(L, census.distinctSucc || 0)}</span>`],
        ])}
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.rlEndpointsNote", {
          endpoints: fmtNum(L, census.edgeEndpoints || 0), activities: fmtNum(L, census.activities || 0),
        }))}</span></div>
        ${refusedOf("endpoints") ? refusalNote(refusedOf("endpoints")) : ""}
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-rel-lag>
      <div class="card__head"><h2 class="card__title">${icon("clock", "icon-sm")}${esc(t(L, "eng.rlLagCard"))}</h2>
        <span class="caps-label">GET …/p6/relationships · lag_value, lag_unit</span></div>
      <div class="card__body">
        ${dataState(L, sections.lag, { emptyKey: "eng.rlLagEmpty", skeleton: 2, compact: true }) || facts([
          ["eng.rlLagHistField", Object.keys(lagHist).length
            ? `<span class="mono">${Object.entries(lagHist).map(([k, n]) => `${esc(k)}×${fmtNum(L, n)}`).join(" · ")}</span>`
            : na],
          ["eng.rlLagZeroField", `<span class="mono">${fmtNum(L, census.lagZero || 0)}</span>`],
          ["eng.rlLagNonZeroField", `<span class="mono">${fmtNum(L, census.lagNonZero || 0)}</span>`],
          ["eng.rlLagNullField", `<span class="mono">${fmtNum(L, census.lagNull || 0)}</span>`],
          ["eng.rlLagExtentField", census.lagMin == null ? na : `<span class="mono">${esc(census.lagMin)} … ${esc(census.lagMax)}</span>`],
          ["eng.rlLagUnitField", unitList.length ? `<span class="mono">${unitList.map((u) => `${esc(u)} ${fmtNum(L, lagUnitCounts[u])}`).join(" · ")}</span>` : na],
        ])}
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.rlLagSameRead", { n: fmtNum(L, census.edges || 0) }))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.rlLagNegative", { n: fmtNum(L, census.lagNegative || 0) }))}</span></div>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-rel-overrides>
      <div class="card__head"><h2 class="card__title">${icon("layers", "icon-sm")}${esc(t(L, "eng.rlOverrideCard"))}</h2>
        <span class="caps-label">GET …/p6/relationships/lag-calendar · ${esc((view && view.lagContract) || t(L, "eng.gtNoContract"))}</span></div>
      <div class="card__body">
        ${dataState(L, sections.overrides, { emptyKey: "eng.rlOverrideEmpty", skeleton: 2, compact: true }) || facts([
          ["eng.rlOverrideCountField", overrides == null ? na : `<span class="mono">${fmtNum(L, overrides.length)}</span>`],
          ["eng.rlOverrideJoinField", view && view.overrideJoining == null ? na : `<span class="mono">${fmtNum(L, view.overrideJoining)}</span>`],
          ["eng.rlOverrideOptionsField", Object.keys(overrideOptions).length
            ? `<span class="mono">${Object.entries(overrideOptions).map(([k, n]) => `${esc(k)} ${fmtNum(L, n)}`).join(" · ")}</span>`
            : na],
        ])}
        ${refusedOf("overrides") ? refusalNote(refusedOf("overrides")) : ""}
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-rel-calendar>
      <div class="card__head"><h2 class="card__title">${icon("calendar", "icon-sm")}${esc(t(L, "eng.rlCalendarCard"))}</h2>
        <span class="caps-label">GET …/p6/schedule/settings · ${esc((view && view.settingsContract) || t(L, "eng.gtNoContract"))}</span></div>
      <div class="card__body">
        ${dataState(L, sections.calendar, { emptyKey: "eng.rlCalendarEmpty", skeleton: 2, compact: true }) || facts([
          ["eng.gtCalendarField", view && view.calendar
            ? `<span class="mono">${esc(view.calendar.id)}@${esc(view.calendar.version || "—")}</span> <span class="mono tertiary" style="font-size:10px">${esc(view.calendar.kind || "—")} · ${esc(view.calendar.system || "—")}</span>` : na],
          ["eng.gtDataDateField", view && view.dataDate ? mono(view.dataDate) : na],
          ["eng.rlOptionsField", criticalityConfig.length
            ? `<span class="mono">${criticalityConfig.map((c) => `${esc(c.key)}=${esc(c.value)}`).join(" · ")}</span>`
            : na],
        ])}
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.rlCalendarNote", {
          unit: unitList.length ? unitList.join(", ") : "—",
          options: criticalityConfig.map((c) => c.key).join(", ") || "—",
        }))}</span></div>
        ${refusedOf("calendar") ? refusalNote(refusedOf("calendar")) : ""}
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-rel-refusals>
      <div class="card__head"><h2 class="card__title">${icon("lock", "icon-sm")}${esc(t(L, "eng.rlRefusalsCard"))}</h2>
        <span class="caps-label">${esc(t(L, "eng.gtReadOnly"))}</span></div>
      <div class="card__body">
        <p class="mono" style="font-size:11px">${esc(t(L, "eng.rlCriticalCard"))}</p>
        <p class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.rlCriticalNote", {
          config: criticalityConfig.map((c) => `${c.key}=${c.value}`).join(", ") || "—",
          badge: fmtNum(L, 6),
        }))}</p>
        ${refusalNote(refusedOf("critical"))}
        <p class="mono" style="font-size:11px;margin-top:10px">${esc(t(L, "eng.rlEditsCard"))}</p>
        <p class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.rlEditsNote", {
          code: (sections.edits || {}).code || "—",
        }))}</p>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-rel-gaps>
      <div class="card__head"><h2 class="card__title">${icon("alert", "icon-sm")}${esc(t(L, "eng.rlGapsCard"))}</h2></div>
      <div class="card__body">
        ${facts([
          ["eng.rlGapCriticalField", `<span class="tertiary">${esc(t(L, "eng.gtNotDrawn"))}</span>`],
          ["eng.rlGapWritesField", `<span class="tertiary">${esc(t(L, "eng.gtNotDrawn"))}</span>`],
          ["eng.rlGapOverrideField", `<span class="tertiary">${esc(t(L, "eng.gtNotDrawn"))}</span>`],
          ["eng.rlGapPageField", `<span class="tertiary">${esc(t(L, "eng.gtNotDrawn"))}</span>`],
        ])}
        <div class="context-note" style="margin-top:10px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.rlGapCritical", {
          code: (refusedOf("critical") || {}).code || "—",
          badge: fmtNum(L, 6),
        }))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.rlGapWrites"))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.rlGapSF", {
          sf: fmtNum(L, typeCounts.SF == null ? 0 : typeCounts.SF),
          types: Object.keys(typeCounts).filter((k) => typeCounts[k]).join(", ") || "—",
        }))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.rlGapNoPage", {
          edges: fmtNum(L, census.edges || 0),
        }))}</span></div>
      </div>
    </div>

    <div class="context-note" style="margin-top:12px" data-rel-provenance>
      ${icon("info", "icon-sm")}<span>${esc(t(L, "eng.rlReadsNote", {
        edges: reads.edgeStatus == null ? "—" : reads.edgeStatus,
        overrides: reads.lagRegStatus == null ? "—" : reads.lagRegStatus,
        activities: reads.activityStatus == null ? "—" : reads.activityStatus,
        settings: reads.settingsStatus == null ? "—" : reads.settingsStatus,
        cpm: reads.cpmStatus == null ? "—" : reads.cpmStatus,
      }))}</span>
      <span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.gtSentNote", { n: "0" }))}</span>
    </div>
  </div>`;
}

/* The bound Costs tab (map item 27). Every figure below is one the earned-value read model answered, printed as
   the served decimal string rather than re-formatted: the read gives `cost_performance_index` to thirty places,
   and the number this screen would have to round to print it is the number the page used to invent. The screen it
   replaces (`renderCosts`, kept above at its own coordinates for this document to cite) drew five chips from
   literals, a table whose Actual and Forecast columns came from two arrays typed into the markup, a variance
   subtracted on the client, and CPI/SPI constants of `0.98` and `0.96`. Measured against it: the eight cost
   accounts carry no amount field at all, the 233 expense rows carry four and name no WBS element, the 180
   activity actuals are booked in exactly one period, and the period series answers `period_earned_value_available`
   false with three stated limitations. The tab now prints those reads and says what each one does not answer. */
export function renderCostsServed(state) {
  const L = state.lang;
  const view = costsView();
  const sections = costsSections() || {};
  const snap = (view && view.snapshot) || {};
  const census = (view && view.census) || {};
  const reads = (view && view.reads) || {};
  const rollups = (view && view.rollups) || [];
  const accounts = (view && view.accounts) || [];
  const expenses = (view && view.expenses) || [];
  const actuals = (view && view.actuals) || [];
  const financialPeriods = (view && view.financialPeriods) || [];
  const series = (view && view.series) || [];
  const limitations = (view && view.limitations) || [];
  const totals = (view && view.seriesTotals) || null;
  const categories = (view && view.categories) || {};
  const na = `<span class="tertiary">${esc(t(L, "eng.gtNoValue"))}</span>`;
  const mono = (value) => (value == null || value === "" ? na : `<span class="mono">${esc(value)}</span>`);
  const facts = (pairs) => `<div class="res-facts">${pairs.map(([key, value]) => `<div class="res-fact"><span class="caps-label">${esc(t(L, key))}</span><span>${value}</span></div>`).join("")}</div>`;
  /* A served figure, labelled with the read model's own member name instead of the page's abbreviation. The
     label is deliberately not translated: it is the field a planner reads back out of the API. */
  const chip = (field, value, tone) => `<div class="card kpi" data-cost-figure="${esc(field)}"><div class="kpi__label mono">${esc(field)}</div><div class="kpi__value mono" style="font-size:13px;word-break:break-all${tone ? `;color:var(--cubi-${tone})` : ""}">${value == null ? "—" : esc(value)}</div></div>`;
  const shown = (n) => fmtNum(L, n);
  const limitList = limitations.length
    ? limitations.map((x) => `<li class="mono" style="font-size:10.5px">${esc(x)}</li>`).join("")
    : `<li class="tertiary">${esc(t(L, "eng.csNoLimitations"))}</li>`;
  /* The envelope answers a second money family beside the rollups, and the rollup card has to say which table it
     is: eight adjustment rows arrived, the measured first one naming no WBS element at all, so the columns below
     are the rollups and the adjustments are stated instead of folded into them. */
  const adjustNote = `<div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.csAdjustNote", { rows: shown(census.adjustments || 0), unattributed: shown(census.adjustmentsUnattributed || 0) }))}</span></div>`;

  const rollupRow = (r) => `<tr data-cost-rollup-row>
      <td class="mono" style="font-size:10px">${esc(r.wbsId || "—")}</td>
      <td class="num">${mono(r.activityCount)}</td>
      <td class="num">${mono(r.plannedValue)}</td>
      <td class="num">${mono(r.earnedValue)}</td>
      <td class="num">${mono(r.actualCost)}</td>
      <td class="num">${mono(r.budgetAtCompletion)}</td>
      <td class="mono" style="font-size:10px">${esc(r.currency || "—")}</td>
    </tr>`;
  const accountRow = (a) => `<tr data-cost-account-row>
      <td class="mono" style="font-size:10px">${esc(a.accountId || "—")}</td>
      <td>${a.name == null ? na : esc(a.name)}</td>
      <td class="mono" style="font-size:10px">${a.parentAccountId == null ? `<span class="tertiary">${esc(t(L, "eng.csNoParent"))}</span>` : esc(a.parentAccountId)}</td>
      <td class="mono" style="font-size:10px">${a.description == null ? na : esc(a.description)}</td>
      <td class="num">${a.hasAmount ? mono("amount") : `<span class="badge badge--neutral">${esc(t(L, "eng.csNoAmount"))}</span>`}</td>
    </tr>`;
  const expenseRow = (e) => `<tr data-cost-expense-row>
      <td class="mono" style="font-size:10px">${esc(e.expenseId || "—")}</td>
      <td class="mono" style="font-size:10px">${esc(e.category || "—")}</td>
      <td class="mono" style="font-size:10px">${e.activityId == null ? na : esc(e.activityId)}</td>
      <td class="mono" style="font-size:10px">${e.wbsId == null ? `<span class="badge badge--warning">${esc(t(L, "eng.csNoWbs"))}</span>` : esc(e.wbsId)}</td>
      <td class="num">${mono(e.plannedCost)}</td>
      <td class="num">${mono(e.actualCost)}</td>
      <td class="num">${mono(e.remainingCost)}</td>
      <td class="num">${mono(e.atCompletionCost)}</td>
      <td class="mono" style="font-size:10px">${esc(e.currency || "—")}</td>
    </tr>`;
  const actualRow = (a) => `<tr data-cost-actual-row>
      <td class="mono" style="font-size:10px">${esc(a.activityId || "—")}</td>
      <td class="mono" style="font-size:10px">${esc(a.periodId || "—")}</td>
      <td class="num">${mono(a.actualUnits)}</td>
      <td class="mono" style="font-size:10px">${esc(a.unit || "—")}</td>
      <td class="num">${mono(a.actualCost)}</td>
      <td class="mono" style="font-size:10px">${esc(a.currency || "—")}</td>
    </tr>`;
  const periodRow = (p) => `<tr data-cost-period-row>
      <td class="mono" style="font-size:10px">${esc(p.periodId || "—")}</td>
      <td class="mono" style="font-size:10px">${esc(p.startDate || "—")}</td>
      <td class="mono" style="font-size:10px">${esc(p.endDate || "—")}</td>
      <td><span class="badge ${p.status === "OPEN" ? "badge--warning" : "badge--neutral"} mono">${esc(p.status || "—")}</span></td>
    </tr>`;
  const seriesRow = (r) => `<tr data-cost-series-row>
      <td class="mono" style="font-size:10px">${esc(r.periodId || "—")}</td>
      <td><span class="badge ${r.status === "OPEN" ? "badge--warning" : "badge--neutral"} mono">${esc(r.status || "—")}</span></td>
      <td class="num">${mono(r.periodPlannedValue)}</td>
      <td class="num">${mono(r.plannedValue)}</td>
      <td class="num">${mono(r.periodActualCost)}</td>
      <td class="num">${mono(r.cumulativeActualCost)}</td>
      <td class="num">${mono(r.actualActivityCount)}</td>
    </tr>`;

  return `<div class="page" style="max-width:none;padding:14px 16px" data-cost-served
      data-cost-accounts="${shown(census.accounts || 0)}" data-cost-accounts-amount="${shown(census.accountsWithAmount || 0)}"
      data-cost-rollups="${shown(census.rollups || 0)}" data-cost-rollup-rows="${shown(rollups.length)}"
      data-cost-adjustments="${shown(census.adjustments || 0)}" data-cost-adjust-unattributed="${shown(census.adjustmentsUnattributed || 0)}"
      data-cost-expenses="${shown(census.expenses || 0)}" data-cost-expense-planned="${shown(census.expensePlanned || 0)}"
      data-cost-expense-actual="${shown(census.expenseActual || 0)}" data-cost-expense-remaining="${shown(census.expenseRemaining || 0)}"
      data-cost-expense-eac="${shown(census.expenseAtCompletion || 0)}" data-cost-expense-wbs="${shown(census.expenseWbs || 0)}"
      data-cost-expense-activity="${shown(census.expenseActivity || 0)}" data-cost-expense-dated="${shown(census.expenseDated || 0)}"
      data-cost-expense-derived="${shown(census.expenseDerived || 0)}"
      data-cost-actuals="${shown(census.actuals || 0)}" data-cost-actuals-priced="${shown(census.actualsPriced || 0)}"
      data-cost-actual-periods="${shown(census.actualsPeriods || 0)}" data-cost-actual-activities="${shown(census.actualsActivities || 0)}"
      data-cost-periods="${shown(census.periods || 0)}" data-cost-periods-open="${shown(census.periodsOpen || 0)}"
      data-cost-series="${shown(census.series || 0)}"
      data-cost-pveva="${view && view.periodEarnedValueAvailable == null ? "" : String(view.periodEarnedValueAvailable)}"
      data-cost-limitations="${fmtNum(L, limitations.length)}"
      data-cost-bac="${esc(snap.budgetAtCompletion == null ? "" : snap.budgetAtCompletion)}"
      data-cost-ev="${esc(snap.earnedValue == null ? "" : snap.earnedValue)}"
      data-cost-ac="${esc(snap.actualCost == null ? "" : snap.actualCost)}"
      data-cost-eac="${esc(snap.estimateAtCompletion == null ? "" : snap.estimateAtCompletion)}"
      data-cost-vac="${esc(snap.varianceAtCompletion == null ? "" : snap.varianceAtCompletion)}"
      data-cost-cpi="${esc(snap.cpi == null ? "" : snap.cpi)}" data-cost-spi="${esc(snap.spi == null ? "" : snap.spi)}"
      data-cost-currency="${esc((view && view.currency) || "")}" data-cost-data-date="${esc((view && view.dataDate) || "")}"
      data-cost-baseline="${esc((view && view.baselineId) || "")}" data-cost-baseline-count="${shown((view && view.baselineCount) || 0)}"
      data-cost-requests="${fmtNum(L, 8)}"
      data-cost-evm-sent="${esc((view && view.evmSent) ? Object.keys(view.evmSent).sort().join("+") : "")}"
      data-cost-evm-echo="${esc(view && view.evmBaselineId && view.baselineId && view.evmDataDate && view.dataDate
        ? String(view.evmBaselineId === view.baselineId && view.evmDataDate === view.dataDate) : "")}"
      data-cost-evm-code="${esc((view && view.evmCode) || "")}" data-cost-series-code="${esc((view && view.seriesCode) || "")}"
      data-cost-edits-code="${esc((sections.edits || {}).code || "")}"
      data-cost-contract="${esc((view && view.evmContract) || "")}" data-cost-series-contract="${esc((view && view.seriesContract) || "")}"
      data-cost-account-contract="${esc((view && view.accountContract) || "")}" data-cost-expense-contract="${esc((view && view.expenseContract) || "")}"
      data-cost-actual-contract="${esc((view && view.actualContract) || "")}" data-cost-period-contract="${esc((view && view.periodContract) || "")}"
      data-cost-scope-rev="${esc(view && view.scopeRevision == null ? "" : String(view.scopeRevision))}">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabCosts"))}</div>
        <h1 class="page-head__title">${esc(t(L, "eng.costTitle"))}</h1>
        <p class="page-head__sub">${esc(t(L, "eng.csBoundSub", { project: view && view.projectId ? view.projectId : "—" }))}</p></div>
      <div class="page-head__actions"><span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.csHelpRef"))}</span></div>
    </div>
    <div class="row" style="gap:6px;margin:0 0 10px;flex-wrap:wrap">
      <button class="btn btn--sm" type="button" data-action="source-retry">${icon("redo", "icon-xs")}${esc(t(L, "state.retry"))}</button>
      <button class="btn btn--sm" type="button" data-action="cost-write-blocked">${icon("coins", "icon-xs")}${esc(t(L, "eng.costsTools"))}</button>
      <button class="btn btn--sm" type="button" data-action="export">${icon("download", "icon-xs")}${esc(t(L, "common.export"))}</button>
      <span class="spacer"></span>
      <span class="badge badge--neutral">${esc(t(L, "eng.gtReadOnly"))}</span>
      <span class="mono tertiary" style="font-size:10px">${esc((view && view.evmContract) || t(L, "eng.gtNoContract"))}${view && view.scopeRevision != null ? ` · ${esc(t(L, "eng.gtScopeRevField"))} ${esc(String(view.scopeRevision))}` : ""}</span>
    </div>

    <div class="kpi-grid" style="grid-template-columns:repeat(6,minmax(0,1fr))" data-cost-kpis>
      ${[
        chip("budget_at_completion", snap.budgetAtCompletion),
        chip("planned_value", snap.plannedValue),
        chip("earned_value", snap.earnedValue),
        chip("actual_cost", snap.actualCost),
        chip("estimate_at_completion", snap.estimateAtCompletion),
        chip("variance_at_completion", snap.varianceAtCompletion, snap.varianceAtCompletion != null && String(snap.varianceAtCompletion).startsWith("-") ? "danger" : null),
      ].join("")}
    </div>
    <div class="row" style="gap:6px;margin:8px 0 0;flex-wrap:wrap">
      <span class="badge badge--neutral mono">${esc(t(L, "eng.cpi"))}: ${esc(snap.cpi == null ? "—" : snap.cpi)}</span>
      <span class="badge badge--neutral mono">${esc(t(L, "eng.spi"))}: ${esc(snap.spi == null ? "—" : snap.spi)}</span>
      <span class="badge badge--neutral mono">${esc(t(L, "eng.eac"))}: ${esc(snap.estimateToComplete == null ? "—" : snap.estimateToComplete)} ${esc(t(L, "eng.csEtcMethod"))} ${esc(snap.etcMethod == null ? "—" : snap.etcMethod)}</span>
      <span class="badge badge--neutral mono">${esc(t(L, "eng.csCostVariance"))}: ${esc(snap.costVariance == null ? "—" : snap.costVariance)}</span>
      <span class="badge badge--neutral mono">${esc(t(L, "eng.csScheduleVariance"))}: ${esc(snap.scheduleVariance == null ? "—" : snap.scheduleVariance)}</span>
      <span class="badge badge--neutral mono">${esc(t(L, "eng.csPerformanceFactor"))}: ${esc(snap.performanceFactor == null ? "—" : snap.performanceFactor)}</span>
    </div>
    <div class="card" style="margin-top:12px" data-cost-inputs>
      <div class="card__head"><h2 class="card__title">${icon("coins", "icon-sm")}${esc(t(L, "eng.csInputsCard"))}</h2>
        <span class="caps-label">POST …/p6/earned-value · ${esc((view && view.evmContract) || t(L, "eng.gtNoContract"))}</span></div>
      <div class="card__body">
        ${facts([
          ["eng.csBaselineField", view && view.baselineId ? `<span class="mono">${esc(view.baselineId)}</span>${view.baselineType ? ` <span class="mono tertiary" style="font-size:10px">${esc(view.baselineType)}</span>` : ""}` : na],
          ["eng.gtDataDateField", view && view.dataDate ? mono(view.dataDate) : na],
          ["eng.csCurrencyField", view && view.currency ? mono(view.currency) : (view && view.currencies && view.currencies.length
            ? `<span class="mono">${esc(view.currencies.join(", "))}</span>` : na)],
          ["eng.csPvMethodField", view && view.pvMethod ? `<span class="mono">${esc(view.pvMethod)}</span>` : na],
          ["eng.csModeField", view && view.calculationMode ? `<span class="mono">${esc(view.calculationMode)}</span>` : na],
        ])}
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.csInputsNote", {
          baseline: (view && view.baselineId) || "—",
          date: (view && view.dataDate) || "—",
          currency: (view && view.currency) || (view && view.currencies ? view.currencies.join(", ") : "") || "—",
          code: (view && view.evmCode) || "—",
        }))}</span></div>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-cost-precision>
      <div class="card__body">
        <div class="context-note">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.csPrecisionNote", {
          cpi: snap.cpi == null ? "—" : snap.cpi,
          spi: snap.spi == null ? "—" : snap.spi,
        }))}</span></div>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-cost-rollups>
      <div class="card__head"><h2 class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "eng.csRollupCard"))}</h2>
        <span class="caps-label">POST …/p6/earned-value · wbs_rollups · ${shown(census.rollups || 0)}</span></div>
      <div class="card__body">${dataState(L, sections.rollups, { emptyKey: "eng.csRollupEmpty", skeleton: 2, compact: true }) || `<div class="dt-wrap" style="max-height:340px"><table class="dt"><thead><tr>
          <th>WBS</th><th class="num">${esc(t(L, "eng.csActivityCount"))}</th><th class="num">planned_value</th><th class="num">earned_value</th>
          <th class="num">actual_cost</th><th class="num">budget_at_completion</th><th>${esc(t(L, "eng.csCurrencyField"))}</th>
        </tr></thead><tbody>${rollups.map(rollupRow).join("")}</tbody></table></div>${adjustNote}`}</div>
    </div>

    <div class="card" style="margin-top:12px" data-cost-accounts>
      <div class="card__head"><h2 class="card__title">${icon("layers", "icon-sm")}${esc(t(L, "eng.costAccounts"))}</h2>
        <span class="caps-label">GET …/p6/cost-accounts · ${esc((view && view.accountContract) || t(L, "eng.gtNoContract"))}</span></div>
      <div class="card__body">
        ${dataState(L, sections.accounts, { emptyKey: "eng.csAccountEmpty", skeleton: 2, compact: true }) || `<div class="dt-wrap" style="max-height:300px"><table class="dt"><thead><tr>
            <th>${esc(t(L, "eng.csAccountField"))}</th><th>${esc(t(L, "common.name"))}</th><th>${esc(t(L, "eng.csParentField"))}</th>
            <th>${esc(t(L, "eng.csDescriptionField"))}</th><th class="num">${esc(t(L, "eng.csAmountField"))}</th>
          </tr></thead><tbody>${accounts.map(accountRow).join("")}</tbody></table></div>`}
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.csNoAmountNote", {
          accounts: shown(census.accounts || 0),
          withAmount: shown(census.accountsWithAmount || 0),
          roots: shown(census.accountRoots || 0),
        }))}</span></div>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-cost-expenses>
      <div class="card__head"><h2 class="card__title">${icon("table", "icon-sm")}${esc(t(L, "eng.csExpenseCard"))}</h2>
        <span class="caps-label">GET …/p6/expenses · ${esc((view && view.expenseContract) || t(L, "eng.gtNoContract"))}</span></div>
      <div class="card__body">
        ${dataState(L, sections.expenses, { emptyKey: "eng.csExpenseEmpty", skeleton: 2, compact: true }) || `<div class="dt-wrap" style="max-height:260px"><table class="dt"><thead><tr>
            <th>${esc(t(L, "eng.csExpenseField"))}</th><th>${esc(t(L, "eng.csCategoryField"))}</th><th>activity_id</th><th>wbs_id</th>
            <th class="num">planned_cost</th><th class="num">actual_cost</th><th class="num">remaining_cost</th>
            <th class="num">at_completion_cost</th><th>${esc(t(L, "eng.csCurrencyField"))}</th>
          </tr></thead><tbody>${expenses.slice(0, 6).map(expenseRow).join("")}</tbody></table></div>`}
        ${facts([
          ["eng.csPopulatedField", `<span class="mono">${esc(t(L, "eng.csExpenseField"))}: ${shown(census.expensePlanned || 0)} / ${shown(census.expenseActual || 0)} / ${shown(census.expenseRemaining || 0)} / ${shown(census.expenseAtCompletion || 0)}</span>`],
          ["eng.csJoinField", `<span class="mono">wbs_id ${shown(census.expenseWbs || 0)} · activity_id ${shown(census.expenseActivity || 0)} · expense_date ${shown(census.expenseDated || 0)}</span>`],
          ["eng.csCategoryCountField", Object.keys(categories).length
            ? `<span class="mono">${Object.entries(categories).slice(0, 5).map(([k, n]) => `${esc(k)} ${fmtNum(L, n)}`).join(" · ")}</span>` : na],
        ])}
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.csShownNote", {
          shown: fmtNum(L, Math.min(expenses.length, 6)), total: shown(census.expenses || 0),
        }))}</span></div>
        <div class="context-note" style="margin-top:6px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.csNoWbsNote", {
          expenses: shown(census.expenses || 0), wbs: shown(census.expenseWbs || 0), derived: shown(census.expenseDerived || 0),
        }))}</span></div>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-cost-actuals>
      <div class="card__head"><h2 class="card__title">${icon("clock", "icon-sm")}${esc(t(L, "eng.csActualCard"))}</h2>
        <span class="caps-label">GET …/p6/activity-period-actuals · ${esc((view && view.actualContract) || t(L, "eng.gtNoContract"))}</span></div>
      <div class="card__body">
        ${dataState(L, sections.actuals, { emptyKey: "eng.csActualEmpty", skeleton: 2, compact: true }) || `<div class="dt-wrap" style="max-height:240px"><table class="dt"><thead><tr>
            <th>activity_id</th><th>period_id</th><th class="num">actual_units</th><th>unit</th><th class="num">actual_cost</th><th>${esc(t(L, "eng.csCurrencyField"))}</th>
          </tr></thead><tbody>${actuals.slice(0, 6).map(actualRow).join("")}</tbody></table></div>`}
        ${facts([
          ["eng.csActualPricedField", `<span class="mono">${shown(census.actualsPriced || 0)} / ${shown(census.actuals || 0)}</span>`],
          ["eng.csActualPeriodField", view && view.actualPeriodIds && view.actualPeriodIds.length
            ? `<span class="mono">${esc(view.actualPeriodIds.join(", "))}</span>` : na],
          ["eng.csActualUnitField", view && view.actualUnits && view.actualUnits.length
            ? `<span class="mono">${esc(view.actualUnits.join(", "))}</span>` : na],
        ])}
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.csActualOnePeriod", {
          actuals: shown(census.actuals || 0),
          periods: shown(census.actualsPeriods || 0),
          activities: shown(census.actualsActivities || 0),
          list: view && view.actualPeriodIds && view.actualPeriodIds.length ? view.actualPeriodIds.join(", ") : "—",
          open: shown(census.periodsOpen || 0),
        }))}</span></div>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-cost-periods>
      <div class="card__head"><h2 class="card__title">${icon("calendar", "icon-sm")}${esc(t(L, "eng.csPeriodCard"))}</h2>
        <span class="caps-label">GET …/p6/financial-periods · ${esc((view && view.periodContract) || t(L, "eng.gtNoContract"))}</span></div>
      <div class="card__body">
        ${dataState(L, sections.periods, { emptyKey: "eng.csPeriodEmpty", skeleton: 2, compact: true }) || `<div class="dt-wrap" style="max-height:260px"><table class="dt"><thead><tr>
            <th>period_id</th><th>start_date</th><th>end_date</th><th>status</th>
          </tr></thead><tbody>${financialPeriods.map(periodRow).join("")}</tbody></table></div>`}
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.csPeriodNote", {
          periods: shown(census.periods || 0),
          closed: shown(census.periodsClosed || 0),
          open: shown(census.periodsOpen || 0),
        }))}</span></div>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-cost-series>
      <div class="card__head"><h2 class="card__title">${icon("chart", "icon-sm")}${esc(t(L, "eng.csSeriesCard"))}</h2>
        <span class="caps-label">POST …/p6/earned-value/periods · ${esc((view && view.seriesContract) || t(L, "eng.gtNoContract"))}</span></div>
      <div class="card__body">
        ${dataState(L, sections.series, { emptyKey: "eng.csSeriesEmpty", skeleton: 2, compact: true }) || `<div class="dt-wrap" style="max-height:300px"><table class="dt"><thead><tr>
            <th>period_id</th><th>status</th><th class="num">period_planned_value</th><th class="num">planned_value</th>
            <th class="num">period_actual_cost</th><th class="num">cumulative_actual_cost</th><th class="num">actual_activity_count</th>
          </tr></thead><tbody>${series.map(seriesRow).join("")}</tbody></table></div>`}
        ${totals ? facts([
          ["eng.csTotalsField", `<span class="mono">${Object.keys(totals).map((k) => `${esc(k)} ${esc(String(totals[k]))}`).join(" · ")}</span>`],
        ]) : ""}
        <ul style="margin:8px 0 0;padding-left:16px">${limitList}</ul>
        <div class="context-note" style="margin-top:8px">${icon("info", "icon-sm")}<span>${esc(t(L, "eng.csSeriesNote", {
          flag: view && view.periodEarnedValueAvailable == null ? "—" : String(view.periodEarnedValueAvailable),
          unassigned: view && view.unassignedPeriodActuals == null ? "—" : fmtNum(L, view.unassignedPeriodActuals),
          rows: shown(census.series || 0),
          code: (view && view.seriesCode) || "—",
        }))}</span></div>
      </div>
    </div>

    <div class="card" style="margin-top:12px" data-cost-refusals>
      <div class="card__head"><h2 class="card__title">${icon("lock", "icon-sm")}${esc(t(L, "eng.csEditsCard"))}</h2>
        <span class="caps-label">${esc(t(L, "eng.gtReadOnly"))}</span></div>
      <div class="card__body">
        <p class="mono" style="font-size:11px">${esc(t(L, "eng.csEditsNote", { code: (sections.edits || {}).code || "—" }))}</p>
        <p class="mono tertiary" style="font-size:10px;margin-top:6px">${esc(t(L, "eng.csCurveNote"))}</p>
        <p class="mono tertiary" style="font-size:10px;margin-top:6px">${esc(t(L, "eng.csHeaderCurrencyNote", {
          served: (view && view.currency) || "—",
        }))}</p>
      </div>
    </div>

    <div class="context-note" style="margin-top:12px" data-cost-provenance>
      ${icon("info", "icon-sm")}<span>${esc(t(L, "eng.csReadsNote", {
        accounts: reads.accounts == null ? "—" : reads.accounts,
        expenses: reads.expenses == null ? "—" : reads.expenses,
        periods: reads.periods == null ? "—" : reads.periods,
        actuals: reads.actuals == null ? "—" : reads.actuals,
        baselines: reads.baselines == null ? "—" : reads.baselines,
        context: reads.context == null ? "—" : reads.context,
        evm: reads.evm == null ? "—" : reads.evm,
        series: reads.series == null ? "—" : reads.series,
      }))}</span>
      <span class="mono tertiary" style="font-size:10px">${esc(t(L, "eng.csSentNote", { get: fmtNum(L, 6), post: fmtNum(L, 2) }))}</span>
    </div>
  </div>`;
}
/* The Engineering calendars tab as the platform answers it (mission unit 2). One page, four reads: the
   catalog, and - per calendar the catalog names - its stored snapshot, its usages and its day facts. Field
   labels are the read model's own member names on purpose: a planner reads them back out of the API, so
   translating them would print a name the answer never sent. A refused follow-up prints the route's own code
   beside its calendar instead of an invented figure. */
export function renderCalendarsServed(state) {
  const L = state.lang;
  const view = calendarsView();
  const sections = calendarsSections() || {};
  const rows = (view && view.rows) || [];
  const reads = (view && view.reads) || {};
  const na = `<span class="tertiary">${esc(t(L, "eng.resServedNoValue"))}</span>`;
  const cell = (value) => (value == null ? na : `<span class="mono">${esc(String(value))}</span>`);
  const member = (name) => `<span class="caps-label mono">${esc(name)}</span>`;
  const fact = (name, value) => `<div class="res-fact">${member(name)}<span>${value}</span></div>`;
  const sel = rows.find((r) => r.id === state.eng.calServedSel) || rows[0] || null;
  const refusal = (err) => (err && err.code ? `<span class="mono" style="color:var(--cubi-error)">${esc(err.code)}</span>` : na);

  const catalogRows = rows.map((r) => `<tr data-cal-row="${esc(r.id)}" data-cal-version="${esc(r.version)}"${sel && sel.id === r.id ? ' class="is-selected"' : ""}>
    <td>${esc(r.name || "")}</td>
    <td class="mono">${esc(r.id)}</td>
    <td class="mono">${esc(r.version)}</td>
    <td class="mono">${esc(r.kind || "")}</td>
    <td class="mono">${esc(r.calendarType || "")}</td>
    <td class="mono">${r.baseId ? esc(r.baseId) + (r.baseVersion ? " / " + esc(r.baseVersion) : "") : esc(t(L, "eng.calBaseNone"))}</td>
    <td>${r.schedulable === false ? `<span class="badge badge--warning">${esc(t(L, "eng.calServedUnschedulable"))}</span>` : `<span class="badge badge--info">schedulable</span>`}</td>
    <td class="num mono">${r.usageTotal == null ? na : esc(r.usageTotal)}</td>
    <td class="num mono">${esc(String(r.overrides.length))}</td>
  </tr>`).join("");

  const snapMembers = sel && sel.snapshot && typeof sel.snapshot === "object" ? Object.entries(sel.snapshot) : [];
  const usageCounts = sel && sel.usageCounts ? Object.entries(sel.usageCounts) : [];
  const usageRows = (sel ? sel.usages : []).slice(0, 50).map((u) => `<tr>
    <td class="mono">${esc(u && u.kind != null ? String(u.kind) : "")}</td>
    <td class="mono">${esc(u && u.reference_id != null ? String(u.reference_id) : "")}</td>
    <td class="mono" style="font-size:10.5px">${esc(JSON.stringify((u && u.details) || {}).slice(0, 120))}</td>
  </tr>`).join("");
  const overrideRows = (sel ? sel.overrides : []).map((o) => `<tr>
    <td class="mono">${esc(o.date || "")}</td>
    <td>${o.working === false ? `<span class="badge badge--warning">working=false</span>` : `<span class="badge badge--info">working=true</span>`}</td>
    <td class="mono">${esc(o.source || "")}</td>
  </tr>`).join("");

  return `<div class="page" style="max-width:none;padding:14px 16px">
    <div class="page-head">
      <div><div class="caps-label page-head__eyebrow">${esc(t(L, "eng.tabCalendars"))}</div>
        <h1 class="page-head__title">${esc(t(L, "eng.calendarsTitle"))}</h1>
        <p class="page-head__sub">${esc(t(L, "eng.calServedSub"))}</p></div>
      <div class="page-head__actions">
        <span class="badge badge--info mono">${esc((view && view.contract) || "-")}</span>
        <span class="badge badge--info">${esc(t(L, "eng.calServedCatalog"))}: ${esc(String(rows.length))}</span>
      </div>
    </div>
    <div class="card">
      <div class="card__head"><h2 class="card__title">${esc(t(L, "eng.calServedCatalog"))}</h2>
        <span class="caps-label mono">GET /p6/calendars</span></div>
      <div class="dt-wrap"><table class="dt" data-cal-catalog>
        <thead><tr><th>${esc(t(L, "common.name"))}</th><th>calendar_id</th><th>calendar_version</th><th>kind</th><th>calendar_type</th><th>base_calendar_id / base_calendar_version</th><th>schedulable</th><th class="num">total</th><th class="num">overrides</th></tr></thead>
        <tbody>${catalogRows || `<tr><td colspan="9">${na}</td></tr>`}</tbody>
      </table></div>
    </div>
    ${sel ? `<div class="ent-grid" style="grid-template-columns:minmax(0,1fr) minmax(0,1fr);margin-top:12px" data-cal-detail="${esc(sel.id)}">
      <div class="card">
        <div class="card__head"><h2 class="card__title">${esc(t(L, "eng.calDetail"))}: ${esc(sel.name || sel.id)}</h2>
          <span class="caps-label mono">GET /p6/calendars/${esc(sel.id)}/${esc(sel.version)}/snapshot</span></div>
        <div class="card__body">
          <div class="res-facts">
            ${fact("calendar_id", cell(sel.id))}
            ${fact("calendar_version", cell(sel.version))}
            ${fact("kind", cell(sel.kind))}
            ${fact("calendar_type", cell(sel.calendarType))}
            ${fact("name", cell(sel.name))}
            ${fact("record_revision", cell(sel.recordRevision))}
            ${fact("base_calendar_id", cell(sel.baseId))}
            ${fact("base_calendar_version", cell(sel.baseVersion))}
            ${fact("schedulable", sel.schedulable == null ? na : `<span class="mono">${esc(String(sel.schedulable))}</span>`)}
          </div>
          <h3 class="card__title" style="margin-top:10px">${esc(t(L, "eng.calServedSnapshot"))}</h3>
          ${sel.snapshotError ? `<p class="tertiary">${esc(t(L, "eng.calServedRefused"))} ${refusal(sel.snapshotError)}</p>` : ""}
          <div class="res-facts">${snapMembers.map(([k, v]) => fact(k, `<span class="mono" style="font-size:10.5px;word-break:break-all">${esc(JSON.stringify(v))}</span>`)).join("") || (sel.snapshotError ? "" : `<div class="res-fact">${na}</div>`)}</div>
        </div>
      </div>
      <div class="card">
        <div class="card__head"><h2 class="card__title">${esc(t(L, "eng.calServedUses"))}</h2>
          <span class="caps-label mono">GET /p6/calendars/${esc(sel.id)}/${esc(sel.version)}/uses</span></div>
        <div class="card__body">
          ${sel.usageError ? `<p class="tertiary">${esc(t(L, "eng.calServedRefused"))} ${refusal(sel.usageError)}</p>` : `
          <div class="res-facts">
            ${fact("total", cell(sel.usageTotal))}
            ${usageCounts.map(([k, v]) => fact("counts." + k, cell(v))).join("")}
          </div>
          <div class="dt-wrap" style="margin-top:8px"><table class="dt" data-cal-uses>
            <thead><tr><th>kind</th><th>reference_id</th><th>details</th></tr></thead>
            <tbody>${usageRows || `<tr><td colspan="3">${na}</td></tr>`}</tbody>
          </table></div>`}
        </div>
      </div>
      <div class="card" style="grid-column:1/-1">
        <div class="card__head"><h2 class="card__title">${esc(t(L, "eng.calServedOverrides"))}</h2>
          <span class="caps-label mono">GET /p6/calendars/${esc(sel.id)}/${esc(sel.version)}/day-facts</span></div>
        <div class="card__body">
          ${sel.factsError ? `<p class="tertiary">${esc(t(L, "eng.calServedRefused"))} ${refusal(sel.factsError)}</p>` : `
          <div class="dt-wrap"><table class="dt" data-cal-overrides>
            <thead><tr><th>date</th><th>working</th><th>source</th></tr></thead>
            <tbody>${overrideRows || `<tr><td colspan="3">${na}</td></tr>`}</tbody>
          </table></div>`}
        </div>
      </div>
    </div>` : ""}
    <div class="card" style="margin-top:12px">
      <div class="card__head"><h2 class="card__title">${esc(t(L, "eng.calServedReads"))}</h2>
        <span class="caps-label mono">${esc(t(L, "eng.calServedReadsNote"))}</span></div>
      <div class="card__body"><div class="res-facts">
        ${fact("catalog", cell(reads.catalog))}
        ${fact("snapshots", cell(reads.snapshots))}
        ${fact("snapshot_errors", cell(reads.snapshotErrors))}
        ${fact("usages", cell(reads.usages))}
        ${fact("usage_errors", cell(reads.usageErrors))}
        ${fact("day_facts", cell(reads.facts))}
        ${fact("day_fact_errors", cell(reads.factsErrors))}
        ${fact("write_requests", `<span class="mono">0</span>`)}
      </div></div>
    </div>
  </div>`;
}
