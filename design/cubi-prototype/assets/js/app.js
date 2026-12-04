/* ==========================================================================
   CUBI prototype — application controller
   Hash router, state, interactions, overlays. No network, no writes.
   ========================================================================== */

import { t, fmtDate, fmtNum, money } from "./i18n.js";
import { project, activities } from "./data.js";
import { renderWorkbench, renderEngineering, renderActivityDrawer, statusBadge, esc, icon } from "./screens-core.js";
import { renderEnterprise, renderScenario, renderReports, renderAssistantDrawer, renderAssistantPage, renderSettings, renderSystem } from "./screens-other.js";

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
      device: state.device, motion: state.settings.motion,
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
    columns: { wbs: true, pct: true, baseline: false, cost: true, status: true },
  },
  scenario: { assumptions: { crew2: true, overtime: true, resequence: true, buffer: false } },
  assistant: { compact: false, asked: null },
  columnsOpen: false,
};

const overlay = { activity: params.get("drawer") || null, assistant: params.get("assistant") === "1" };

/* ============================== Routing ============================== */

const SCREEN_ROUTES = {
  workbench: ["workbench", null],
  "engineering-activities": ["engineering", "activities"],
  "engineering-wbs": ["engineering", "wbs"],
  "engineering-gantt": ["engineering", "gantt"],
  "engineering-resources": ["engineering", "resources"],
  "engineering-costs": ["engineering", "costs"],
  "engineering-progress": ["engineering", "progress"],
  "engineering-calendars": ["engineering", "calendars"],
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

function syncViewForRoute() {
  if (state.route.name !== "engineering") return;
  if (state.route.sub === "gantt") state.eng.view = "gantt";
  else if (state.route.sub === "wbs") state.eng.view = "table";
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

  const meta = $("#statusbar-meta");
  if (meta) {
    const themeName = state.theme === "light" ? `Titanium Light · ${t(state.lang, "common.light")}` : `Deep Navy · ${t(state.lang, "common.dark")}`;
    const dir = state.lang === "fa" ? "FA-RTL" : "EN-LTR";
    meta.textContent = `${project.id} · ${themeName} · ${t(state.lang, `common.${state.density}`)} · ${dir} · ${t(state.lang, `common.${state.device}`)} · build proto-1.0`;
  }
  const demo = $(".statusbar__demo");
  if (demo) demo.innerHTML = `<span class="statusbar__dot" aria-hidden="true"></span> ${esc(t(state.lang, "status.demo"))}`;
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
  if (restoreFocus) {
    const input = $('[data-role="eng-search"]');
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
  if (overlay.activity) {
    drawerRoot.innerHTML = renderActivityDrawer(state, overlay.activity);
  } else if (overlay.assistant) {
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
    resizer.setPointerCapture?.(e.pointerId);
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

/* ============================== Dialogs, menus, toasts ============================== */

let dialogState = null;

function openDialog({ title, subtitle, body, iconName = "info", tone = "", confirmLabel = t(state.lang, "common.confirm"), cancelLabel = t(state.lang, "common.cancel"), onConfirm, autofocus = "cancel", wide = false, hideCancel = false }) {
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
  const focusTarget = $(`[data-autofocus="true"]`, root) || $("button", root);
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
    period: [t(L, "common.period"), L === "fa" ? "دورهٔ نمایشی اکتبر ۲۰۲۶ ثابت است." : "The demo keeps the October 2026 period."],
    template: [t(L, "rep.template"), t(L, "common.demoOnly")],
    filter: [t(L, "common.filter"), L === "fa" ? "فیلترهای پیشرفته در این نمونه خلاصه شده‌اند." : "Advanced filters are simplified in this demo."],
    attach: [t(L, "ai.attach"), L === "fa" ? "پیوست فایل متصل نیست." : "File attachments are not connected."],
    thread: [t(L, "ai.newThread"), L === "fa" ? "مدیریت گفت‌وگو نمایشی است." : "Thread management is illustrative."],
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
  ["calendars", "eng.tabCalendars", "#/engineering/calendars", "calendar"],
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

function selectActivity(id, { open = false } = {}) {
  state.eng.selectedId = id;
  if (open) overlay.activity = id;
  render();
  if (open) setTimeout(() => $(".drawer .icon-btn")?.focus(), 30);
}

function openActivity(id) {
  overlay.activity = id;
  overlay.assistant = false;
  state.eng.selectedId = id;
  render();
  setTimeout(() => $('.drawer [data-action="close-drawer"]')?.focus(), 30);
}

function closeDrawers() {
  overlay.activity = null;
  overlay.assistant = false;
  render();
}

function openAssistant() {
  overlay.assistant = true;
  overlay.activity = null;
  state.assistant.compact = state.settings.compactDefault;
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

function addActivityDialog() {
  const L = state.lang;
  openDialog({
    title: t(L, "eng.activityEditor"),
    subtitle: `${project.id} · ${t(L, "common.demoOnly")}`,
    iconName: "plus",
    body: `
      <div class="context-note" style="margin-bottom:12px">${icon("lock", "icon-sm")}<span>${esc(t(L, "eng.editDisabled"))}</span></div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
        <label class="field"><span class="field-label">${esc(t(L, "common.activityId"))}</span><input class="input" value="A620" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "common.type"))}</span><select class="select"><option>Task dependent</option><option>Resource dependent</option><option>${esc(t(L, "common.milestone"))}</option></select></label>
        <label class="field" style="grid-column:1/-1"><span class="field-label">${esc(t(L, "common.activityName"))}</span><input class="input" value="Platform screen doors — installation" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "common.duration"))}</span><input class="input" value="12" inputmode="numeric" /></label>
        <label class="field"><span class="field-label">${esc(t(L, "eng.tabCalendars"))}</span><select class="select"><option>5-Day Workweek (demo)</option></select></label>
        <label class="field"><span class="field-label">${esc(t(L, "common.wbs"))}</span><select class="select"><option>SY-600 · Systems and commissioning</option></select></label>
        <label class="field"><span class="field-label">${esc(t(L, "common.predecessor"))}</span><select class="select"><option>A610 — FS +0</option></select></label>
      </div>
      <div class="permission-line">${icon("info", "icon-xs")}${esc(t(L, "eng.calendarNote"))}</div>`,
    confirmLabel: t(L, "common.save"),
    onConfirm: () => { closeDialog(); toast(t(L, "common.readOnly"), t(L, "eng.editDisabled"), "warning"); },
    autofocus: "confirm",
  });
}

function activityMenu(x, y, id) {
  const L = state.lang;
  openMenu(x, y, [
    { label: t(L, "eng.openDetails"), icon: "external", kbd: "↵" },
    { sep: true },
    { label: t(L, "eng.addSuccessor"), icon: "plus", disabled: true, title: t(L, "eng.editDisabled") },
    { label: t(L, "eng.assignResource"), icon: "users", disabled: true, title: t(L, "eng.editDisabled") },
    { label: t(L, "eng.copyId"), icon: "cite" },
    { label: t(L, "eng.setBaseline"), icon: "flag", disabled: true, title: t(L, "eng.deleteBlocked") },
    { sep: true },
    { label: t(L, "common.delete"), icon: "close", disabled: true, title: t(L, "eng.deleteBlocked") },
    { labelOnly: t(L, "eng.deleteBlocked") },
  ], { type: "activity", id });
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
      if (item.label.includes(t(state.lang, "eng.openDetails"))) openActivity(meta.id);
      else if (item.label.includes(t(state.lang, "eng.copyId"))) copyText(meta.id);
      else toastFor("locked");
    }
    return;
  }
  const paletteHref = e.target.closest("[data-palette-href]");
  if (paletteHref) { closeDialog(); navigateTo(paletteHref.dataset.paletteHref); return; }
  const paletteActivity = e.target.closest("[data-palette-activity]");
  if (paletteActivity) { closeDialog(); openActivity(paletteActivity.dataset.paletteActivity); return; }

  const el = e.target.closest("[data-action]");
  if (!el) return;
  const action = el.dataset.action;

  switch (action) {
    case "dialog-cancel": closeDialog(); break;
    case "dialog-confirm": {
      const fn = dialogState?.onConfirm;
      closeDialog();
      if (fn) fn();
      break;
    }
    case "close-drawer":
    case "close-assistant": closeDrawers(); break;
    case "open-details": e.stopPropagation(); openActivity(el.dataset.id); break;
    case "open-assistant": openAssistant(); break;
    case "open-assistant-page": overlay.assistant = false; navigateTo("#/assistant"); break;
    case "ai-compact": state.assistant.compact = !state.assistant.compact; render(); break;
    case "ai-review": {
      const L = state.lang;
      openDialog({
        title: t(L, "ai.actionTitle"),
        body: `<p>${esc(t(L, "ai.actionBody"))}</p>
          <ul class="consequence-list">
            <li>${icon("check")}<span>${esc(t(L, "ai.proposalBody"))}</span></li>
            <li>${icon("lock")}<span>${esc(t(L, "scn.applyDemo"))}</span></li>
          </ul>
          <div class="permission-line">${icon("lock", "icon-xs")}${esc(t(L, "ai.permission"))}</div>`,
        iconName: "branch",
        confirmLabel: t(L, "ai.actionConfirm"),
        onConfirm: () => {
          overlay.assistant = false;
          navigateTo("#/scenario");
          toast(t(L, "scn.simulation"), t(L, "ai.actionDone"), "info");
        },
      });
      break;
    }
    case "ai-dismiss": {
      const card = el.closest(".action-proposal");
      if (card) card.style.display = "none";
      toast(t(state.lang, "ai.dismiss"), t(state.lang, "common.demoOnly"), "info");
      break;
    }
    case "apply-scenario": {
      const L = state.lang;
      openDialog({
        title: t(L, "scn.applyTitle"),
        subtitle: `${t(L, "scn.scenario")} · ${t(L, "scn.simulation")}`,
        iconName: "alert",
        tone: "dialog__icon--warning",
        body: `<p>${esc(t(L, "scn.applyBody"))}</p>
          <ul class="consequence-list">
            <li>${icon("flag")}<span>${esc(t(L, "scn.applyConsequences"))}</span></li>
            <li>${icon("history")}<span>${esc(t(L, "scn.applyConsequences2"))}</span></li>
            <li>${icon("lock")}<span>${esc(t(L, "scn.applyDemo"))}</span></li>
          </ul>
          <div class="permission-line">${icon("lock", "icon-xs")}${esc(t(L, "scn.permission"))}</div>`,
        confirmLabel: t(L, "common.confirm"),
        onConfirm: () => toast(t(L, "scn.simulation"), t(L, "scn.applied"), "warning"),
      });
      break;
    }
    case "reset-scenario":
      state.scenario.assumptions = { crew2: true, overtime: true, resequence: true, buffer: false };
      render();
      toast(t(state.lang, "common.reset"), t(state.lang, "common.demoOnly"), "info");
      break;
    case "columns": columnDialog(); break;
    case "add-activity": addActivityDialog(); break;
    case "select-activity":
      selectActivity(el.dataset.id);
      break;
    case "row-select":
      selectActivity(el.dataset.id);
      break;
    case "select-all": {
      const checked = el.checked;
      $$('input[data-action="row-select"]').forEach((cb) => { cb.checked = checked; });
      break;
    }
    case "eng-status": state.eng.status = el.dataset.status; state.eng.criticalOnly = false; render(); break;
    case "toggle-critical": state.eng.criticalOnly = !state.eng.criticalOnly; if (state.eng.criticalOnly) state.eng.status = "all"; render(); break;
    case "sort": {
      const key = el.dataset.key;
      if (state.eng.sort.key === key) state.eng.sort.dir *= -1;
      else state.eng.sort = { key, dir: 1 };
      render();
      break;
    }
    case "eng-view": state.eng.view = el.dataset.view; render(); break;
    case "gantt-zoom":
      state.eng.zoom = el.dataset.zoom;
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
      renderOverlays();
      setTimeout(() => $(`[data-tab="${state.eng.detailTab}"]`)?.focus(), 10);
      break;
    case "open-project": {
      const code = el.dataset.code;
      if (code === "PRJ-2401") navigateTo("#/engineering/activities");
      else toast(t(state.lang, "common.project"), t(state.lang, "ent.onlyDemo"), "info");
      break;
    }
    case "open-reports": navigateTo("#/reports"); break;
    case "open-resources": navigateTo("#/engineering/resources"); break;
    case "ai-prompt": {
      state.assistant.asked = el.dataset.prompt;
      render();
      setTimeout(() => { const th = $("#ai-thread"); if (th) th.scrollTop = 0; }, 30);
      break;
    }
    case "print": window.print(); break;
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
    state.eng.group = el.value;
    render();
  } else if (el.matches('[data-action="assumption"]')) {
    state.scenario.assumptions[el.dataset.id] = el.checked;
    render();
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
  state.assistant.asked = value;
  input.value = "";
  render();
  setTimeout(() => { const th = $("#ai-thread"); if (th) th.scrollTop = 0; }, 30);
});

document.addEventListener("contextmenu", (e) => {
  const row = e.target.closest("[data-ctx-activity]");
  if (row) {
    e.preventDefault();
    const id = row.dataset.ctxActivity;
    state.eng.selectedId = id;
    render();
    activityMenu(e.clientX, e.clientY, id);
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
    if (overlay.activity || overlay.assistant) { closeDrawers(); return; }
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
$("#user-chip")?.addEventListener("click", () => {
  const L = state.lang;
  openDialog({
    title: "Sara Ahmadi",
    subtitle: "Project Controls Lead · CUBI EMEA",
    iconName: "user",
    body: `<div class="stack" style="gap:8px">
      <div class="row" style="justify-content:space-between"><span>${esc(t(L, "common.project"))}</span><strong>${esc(project.id)}</strong></div>
      <div class="row" style="justify-content:space-between"><span>${esc(t(L, "common.role") || "Role")}</span><strong>${esc(t(L, "ai.role"))}</strong></div>
      <hr class="divider" />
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

function copyText(text) {
  const done = () => toastFor("copied");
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

state.route = routeFromHash();
syncViewForRoute();

if (params.get("drawer")) {
  const id = params.get("drawer");
  state.eng.selectedId = id;
  overlay.activity = id;
}

window.addEventListener("hashchange", () => {
  screenOverride = false;
  state.route = routeFromHash();
  syncViewForRoute();
  closeDialog();
  closeMenu();
  render();
});

if (!location.hash && !params.get("screen")) {
  history.replaceState(null, "", "#/workbench");
}

render();
