#!/usr/bin/env node
/**
 * WS-009 - RTL/LTR and ten-locale coverage witness (Help documents five languages; the control
 * offers ten - see the naming gap in docs/workspace/evidence/localization-rtl-v26-2026-12-14/).
 *
 * The matrix row (docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md:39)
 * is a CUBI owner requirement, not a Help claim: "All windows, menus, dialogs, context menus and
 * empty/error states" must be shown working in both directions. Help documents only the scope of the
 * setting - engineering-v26, Ch.14 "Login to Primavera P6 Professional dialog box", Advanced section,
 * printed page 97 of 187 (corpus index 618; offset 521 proven over the 186 Chapter-14 pages):
 *   "Language: Select the language in which to display data in menus, dialog boxes, and messages."
 *
 * What this witness proves, per locale and per surface:
 *   direction  - documentElement.dir / lang and the computed direction of the surface
 *   mirrored   - the same anchor flips side between the ltr baseline (en) and the rtl locale (fa)
 *   fits       - no horizontal overflow appears when the direction flips (scrollWidth vs clientWidth)
 *   translated - under "en" no Persian/Arabic codepoints leak into the rendered surfaces
 *   reachable  - a scrolled surface (the Gantt time axis) still exposes both ends in both directions
 *
 * Run through the TRK-003 preview harness on its own port and its own fresh database:
 *   node apps/web/preview-full.mjs --port 4309 --database <fresh sqlite>
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4309 node apps/web/e2e/localization-rtl-v26.mjs
 * With CUBI_PREVIEW_URL unset - which is how the CI browser-witness leg runs it - `ensurePreview` boots that preview
 * itself, on a free port against a fresh temp database, and stops it on the way out. Before HS-005 the same dispatch
 * launched Chrome at :4309, polled /preview/health against nothing, and died at PREVIEW_DID_NOT_START; the report
 * it never got to write had no `status` either, which the verdict step refuses on its own.
 * Every selector is now resolved against the served DOM; each "RESOLVED from source" comment names the
 * file:line it came from and the run that measured it. Run history and numbers:
 * docs/workspace/evidence/localization-rtl-v26-2026-12-14/ (runs 25-28, run 29 is the post-fix witness).
 */
import { mkdirSync, writeFileSync, copyFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  launchChrome,
  waitForHttp,
  artifactsDir,
  gitHead,
  pinWorkspaceLanguage,
} from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

// HS-005: no localhost default. The witness workflow starts no preview, so a default port here made a CI run
// boot Chrome, poll /preview/health against nothing, and die at PREVIEW_DID_NOT_START (runs 51093235469 and
// 51109016430 measured the same shape). With an empty target `ensurePreview` boots a managed preview on a free
// port with its own temp database; a developer who exports CUBI_PREVIEW_URL still attaches to their own server
// and nothing is booted or stopped.
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
// The planner persona is a project write role (workspace-permissions.ts:25-28, applied as
// canWrite = canWriteProject(roles) in main.ts:5782). Probe runs on the preview build showed the
// details pane renders no [data-details-form] as "admin" and four of them as "planner", so the
// witness signs in as planner and measures a surface an operator can actually reach.
const persona = process.env.CUBI_PREVIEW_PERSONA || "planner";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-14";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "localization-rtl-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `localization-rtl-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

// Declared in apps/web/src/workspace-localization.ts:16-25. The witness reads the DOM, never this
// table, for what the control offers; the table is only the expectation it compares against.
const LOCALES = [
  { locale: "en", direction: "ltr", baseline: true },
  { locale: "fa", direction: "rtl" },
  { locale: "de", direction: "ltr" },
  { locale: "zh", direction: "ltr" },
  { locale: "ar", direction: "rtl" },
  { locale: "fr", direction: "ltr" },
  { locale: "ja", direction: "ltr" },
  { locale: "ko", direction: "ltr" },
  { locale: "ru", direction: "ltr" },
  { locale: "tr", direction: "ltr" },
];
const RTL = LOCALES.filter((entry) => entry.direction === "rtl").map((entry) => entry.locale);
// Persian + Arabic blocks, minus the general-punctuation range that UI copy legitimately uses.
const NON_EN = "[\\u0590-\\u06FF\\u0750-\\u077F\\u08A0-\\u08FF\\uFB50-\\uFDFF\\uFE70-\\uFEFF]";

const scenarios = [];
const observations = [];
const screenshots = [];
// One row per clipped shot: the region it actually covers, so a reviewer can tell a surface clip from a
// full-viewport fallback without opening the PNG.
const shots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];

// Which scenario was being walked when a console entry arrived. The teardown sets this to `teardown` before it
// releases the preview, which is the only way to tell a reset this harness causes from a fault the page hit on
// its own: `attributeWitnessNoise` only absorbs an entry whose tag matches a live claim, so an error raised
// during a real scenario stays unclaimed and keeps the run red. Console entries are tagged because console
// noise is the class this harness's release produces; `exceptions` and `apiFailures` are left untagged, which
// makes them un-claimable here rather than quietly absorbable. The reason the tag exists at all is CI run
// 51136112597: twelve scenarios, twelve pass, and two `net::ERR_CONNECTION_RESET` entries, because releasing
// the preview first closes the server under a page that is still polling it. Those two belong to the harness,
// the way ADM-004l's four deliberate 400s belonged to its assertions, and an entry tagged with a scenario id
// can never be absorbed by the teardown claim - so a real console fault still reddens the walk.
let activeCapture = null;

// Six routes: the workspace re-reads `p6/calendars`, `p6/schedule/settings`, `p6/formula-columns`,
// `p6/resource-capacities`, one resource's capacity row and the calendar's exceptions on a timer. Measured on
// run 51136112597's own `preview-server.log`, each of the six was requested 42-44 times over the walk, so six
// is how many requests a release can catch in flight. A seventh reset is not this teardown's doing, and the
// claim's capacity is what keeps that arithmetic out of a filter list.
const TEARDOWN_RESET_CAPACITY = 6;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

// A witness has to measure every surface, not stop at the first broken one: run 25 aborted at L03 and
// left L04-L10 unmeasured, which cannot tell a product gap from a harness mistake. Failures are
// recorded and the shared browser state is reset before the next scenario; main() still exits 1.
let resetState = async () => {};

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  activeCapture = id;
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    try {
      await resetState();
    } catch (resetError) {
      log(`  RESET AFTER ${id} FAILED: ${String(resetError).slice(0, 120)}`);
    }
  }
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

const report = {
  // v2: L09 measures the product shell with the harness banner subtree excluded (and the excluded
  // subtree recorded on its own), and L11 carries per-table widths. v1 was runs 25-28.
  // v3: routes repaired (planner persona, real mouse row-select, codes form anchor) + L11 per-table fit
  // + L12 Gantt axis. v2 was the draft that runs 25-27 measured with those routes unproved.
  // The claim set is unchanged since run 29; what changed inside v3 is the evidence quality — run 30
  // shot per-surface clips and run 31 grows a thin-strip target to its nearest real surface so the two
  // Import/Export states stop collapsing onto the same pixels (see `shots`).
  contract: "localization-rtl.v3",
  baseUrl,
  projectId,
  gitHead: gitHead(),
  testedCodeSha,
  capturedAt: new Date().toISOString(),
  declaredLocales: LOCALES,
  rtlLocales: RTL,
  scenarios,
  observations,
  screenshots,
  shots,
  exceptions,
  consoleErrors,
  apiFailures,
  counts: {},
  servedBundle: null,
  foreignText: null,
  harnessBanner: null,
};

function writeReport() {
  writeFileSync(join(outDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`, "utf8");
  writeFileSync(join(evidenceDir, "witness-report.json"), `${JSON.stringify(report, null, 2)}\n`, "utf8");
}

async function capture(page, name, clip = null) {
  const file = `localization-rtl-v26/${name}.png`;
  await page.screenshot(file, clip);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

/**
 * Clip a screenshot to one element's own box, clamped to the viewport. Full-viewport shots of the same
 * window prove nothing about the surface they are named after (run 29's L12-gantt-*.png came out
 * byte-identical to L08-grid-*.png), so the surfaces that are not the whole page are shot as their box.
 * Three tiers, learned from runs 30-32:
 *  - own box >=120x40 (run 30's proven floor): shoot the target itself. The context menu (244 wide,
 *    244x474 in run 33's own-box record) IS its surface, so growing it to a tool column would show a
 *    menu nobody asked about.
 *  - smaller than that and a descendant reaches >=260x110 without leaving the panel: grow to that
 *    ancestor. This is the L06/L07 case - a 348x31 empty-state paragraph and a 348x20 error line are
 *    fragments of a panel, and clipped alone they fell back to the viewport and collided
 *    (md5 33a329045cfed6990bac5542f05028dd on both in run 30).
 *  - neither: full-viewport capture, recorded as `viewport-fallback` in report.shots so the fallback is
 *    visible in the evidence rather than silent.
 */
async function captureBox(page, name, selector) {
  const clip = await page.evaluate(`(() => {
    const vis = (n) => Boolean(n) && n.getClientRects().length > 0 && n.getBoundingClientRect().width > 0;
    const el = [...document.querySelectorAll('${selector}')].filter(vis)[0];
    if (!el) return null;
    const box = (n) => n.getBoundingClientRect();
    const own = box(el);
    const desc = (n) => n.parentElement && n.parentElement !== document.body
      && n.parentElement !== document.documentElement;
    let node = el, grew = 0;
    while (!(own.width >= 120 && own.height >= 40) && !(box(node).width >= 260 && box(node).height >= 110) && desc(node)) {
      node = node.parentElement;
      grew += 1;
    }
    const r = box(node);
    const usable = (own.width >= 120 && own.height >= 40) || (r.width >= 260 && r.height >= 110);
    if (!usable) return { fallback: true, tag: el.tagName.toLowerCase(), cls: (el.className || "").toString().slice(0, 60) };
    const x = Math.max(0, Math.round(r.left));
    const y = Math.max(0, Math.round(r.top));
    return {
      x, y, width: Math.min(Math.round(r.width), 1366 - x), height: Math.min(Math.round(r.height), 768 - y),
      tag: node.tagName.toLowerCase(), cls: (node.className || "").toString().slice(0, 60), grew,
      decision: grew === 0 ? "own-box" : "grown-to-ancestor",
    };
  })()`);
  if (!clip) return capture(page, name);
  if (clip.fallback) {
    shots.push({ name, selector, region: `${clip.tag}.${clip.cls}`, decision: "viewport-fallback" });
    return capture(page, name);
  }
  const { tag, cls, grew, decision, ...rect } = clip;
  shots.push({ name, selector, region: `${tag}.${cls}`, decision, grew, ...rect });
  return capture(page, name, rect);
}

async function viewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await sleep(400);
}

async function loginAs(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector("form.persona"))');
  if (!hasPersonas) {
    const status = await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((r) => r.status)`,
      { awaitPromise: true },
    );
    assert([0, 200, 302, 303].includes(status), `unexpected sign-out status ${status}`);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form.persona", "personas after sign-out");
  }
  const personaSelector = 'form.persona button[name="role"][value="' + persona + '"]';
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(personaSelector)});
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${persona} persona card is missing`);
  await page.waitForSelector(`[data-project-id="${projectId}"]`, "project selection", 25000);
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
  await sleep(1000);
}

/** Root state plus the direction the browser finally resolved for the body. */
async function readRoot(page) {
  return page.evaluate(`(() => ({
    htmlLang: document.documentElement.getAttribute("lang"),
    htmlDir: document.documentElement.getAttribute("dir"),
    bodyDirection: getComputedStyle(document.body).direction,
    selectValue: document.querySelector("[data-workspace-language]")?.value ?? null,
    stored: (() => { try { return localStorage.getItem("cubi:workspace-locale"); } catch { return "storage-blocked"; } })(),
  }))()`);
}

/**
 * One surface, four measurements. `anchors` are the visible nodes the mirror check follows;
 * overflow is measured on the surface root, not on the document, because a single wide panel is
 * what the operator sees.
 */
async function readSurface(page, surface, rootSelector, anchorSelectors) {
  return page.evaluate(`(() => {
    // Every window pane keeps its node in the DOM and is shown by [hidden] or display:none, so the
    // first document match can be an invisible copy; measuring one proves nothing about what the
    // operator sees. Pick the first instance that actually has layout boxes, then fall back.
    const visible = (node) => Boolean(node) && node.getClientRects().length > 0 && node.getBoundingClientRect().width > 0;
    const all = [...document.querySelectorAll(${JSON.stringify(rootSelector)})];
    const root = all.find(visible) ?? all[0] ?? null;
    if (!root) return { surface: ${JSON.stringify(surface)}, present: false, instances: 0 };
    if (!visible(root)) {
      return { surface: ${JSON.stringify(surface)}, present: false, invisible: true,
               instances: all.length, rect: { width: 0 } };
    }
    const style = getComputedStyle(root);
    const rect = root.getBoundingClientRect();
    return {
      surface: ${JSON.stringify(surface)},
      present: true,
      instances: all.length,
      direction: style.direction,
      unicodeBidi: style.unicodeBidi,
      textAlign: style.textAlign,
      paddingInlineStart: style.paddingInlineStart,
      paddingInlineEnd: style.paddingInlineEnd,
      rect: { left: Math.round(rect.left), right: Math.round(rect.right), width: Math.round(rect.width) },
      overflowX: root.scrollWidth - root.clientWidth,
      anchors: ${JSON.stringify(anchorSelectors)}.map((selector) => {
        const inside = [...root.querySelectorAll(selector)];
        const outside = [...document.querySelectorAll(selector)];
        const node = inside.find(visible) ?? inside[0] ?? outside.find(visible) ?? outside[0] ?? null;
        if (!node) return { selector, present: false };
        const r = node.getBoundingClientRect();
        const s = getComputedStyle(node);
        return {
          selector,
          present: true,
          direction: s.direction,
          left: Math.round(r.left),
          right: Math.round(r.right),
          width: Math.round(r.width),
          height: Math.round(r.height),
          fromInlineStart: Math.round(s.direction === "rtl" ? innerWidth - r.right : r.left),
          text: (node.textContent ?? "").trim().slice(0, 40),
        };
      }),
    };
  })()`);
}

/** Collect non-Latin-script text under a root, so an English pin can be proven clean or not. */
async function readForeignText(page, rootSelector, limit = 12, skipSelector = null) {
  return page.evaluate(`(() => {
    const root = document.querySelector(${JSON.stringify(rootSelector)}) ?? document.body;
    const pattern = new RegExp(${JSON.stringify(NON_EN)});
    const hits = [];
    let skipped = 0;
    for (const node of root.querySelectorAll("*")) {
      if (!node.getClientRects().length) continue;
      if (${JSON.stringify(skipSelector)} && node.closest(${JSON.stringify(skipSelector)})) { skipped += 1; continue; }
      const own = [...node.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(" ").trim();
      if (own && pattern.test(own)) {
        hits.push({ tag: node.tagName.toLowerCase(), cls: node.className?.toString().slice(0, 60) ?? "", text: own.slice(0, 60) });
        if (hits.length >= ${limit}) break;
      }
    }
    return { pattern: ${JSON.stringify(NON_EN)}, hits, total: hits.length, skipped };
  })()`);
}

async function closeOpenDialogs(page) {
  await page.evaluate(`(() => {
    for (const dialog of document.querySelectorAll("dialog[open]")) {
      const close = dialog.querySelector('button[formmethod="dialog"], [data-dialog-cancel], [data-close]');
      if (close) close.click(); else dialog.close();
    }
    document.querySelectorAll("[data-desktop-popup]").forEach((node) => { node.hidden = true; });
    return true;
  })()`);
  await sleep(400);
}

async function openMenuPopup(page, key) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-desktop-menu="${key}"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${key} menu button is missing`);
  // RESOLVED from source: workspace-desktop-shell.ts:1853 renders the popup for the menu with
  // [data-desktop-popup="${key}"] and keeps it in the DOM, revealing it by removing [hidden].
  await page.waitForSelector(`[data-desktop-popup="${key}"]:not([hidden])`, `${key} menu popup`, 20000);
  await sleep(400);
}

/**
 * Walk the given top-level menus (menus are active-window-aware, so which ones exist varies) and
 * expand the first fly-out that really exists behind a user click. Returns the measurement plus the
 * menu key it came from; throws only if no listed menu exposes a submenu at all.
 *
 * RESOLVED from source: workspace-desktop-shell.ts:1834/1840 render each trigger and its fly-out, and
 * toggleSubmenu (2465-2498) writes popup.style.left/top in window coordinates, flipping sides when
 * getComputedStyle(trigger).direction === "rtl". So the stylesheet's .cp-menubar-submenu-popup
 * { left: 0 } (styles.css:3595) is only the pre-JS default: whether a fly-out really mirrors is
 * decided by that inline placement, and this measurement separates the two claims.
 */
async function openFirstFlyout(page, menuKeys) {
  const tried = [];
  for (const key of menuKeys) {
    const found = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll('[data-desktop-menu="${key}"]')]
        .find((node) => node.getClientRects().length > 0);
      if (!button) return "menu absent";
      button.click();
      const popup = document.querySelector('[data-desktop-popup="${key}"]:not([hidden])');
      if (!popup) return "popup not open";
      const trigger = [...popup.querySelectorAll("[data-desktop-submenu-trigger]")]
        .find((node) => node.getClientRects().length > 0);
      if (!trigger) return "no submenu";
      trigger.click();
      return trigger.getAttribute("data-desktop-submenu-trigger");
    })()`).catch(() => "evaluate failed");
    if (typeof found !== "string" || found.startsWith("menu absent") || found === "popup not open"
        || found === "no submenu" || found === "evaluate failed") {
      tried.push(`${key}:${typeof found === "string" ? found : "unexpected"}`);
      await closeOpenDialogs(page);
      continue;
    }
    await page.waitForSelector(`[data-desktop-submenu-popup="${found}"]:not([hidden])`, "submenu fly-out", 20000);
    await sleep(400);
    const measure = await page.evaluate(`(() => {
      const trigger = document.querySelector('[data-desktop-submenu-trigger="${found}"]');
      const popup = document.querySelector('[data-desktop-submenu-popup="${found}"]');
      const t = trigger.getBoundingClientRect();
      const r = popup.getBoundingClientRect();
      const s = getComputedStyle(popup);
      const row = popup.querySelector("[data-desktop-item], [data-desktop-submenu-trigger]")?.getBoundingClientRect();
      return {
        menu: "${key}",
        id: "${found}",
        direction: s.direction,
        inlineLeft: popup.style.left || null,
        inlineTop: popup.style.top || null,
        cssLeft: s.left,
        fly: { left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width) },
        trigger: { left: Math.round(t.left), right: Math.round(t.right) },
        offsetFromTriggerRight: Math.round(r.left - t.right),
        offsetToTriggerLeft: Math.round(t.left - r.right),
        firstRowFromInlineStart: row
          ? Math.round(s.direction === "rtl" ? innerWidth - row.right : row.left)
          : null,
        insideViewport: r.left >= 0 && r.right <= innerWidth,
        label: (popup.getAttribute("aria-label") ?? "").slice(0, 40),
      };
    })()`);
    return measure;
  }
  throw new Error(`ASSERTION_FAILED: no fly-out reachable from ${JSON.stringify(menuKeys)} (${tried.join(", ")})`);
}

/**
 * Select a real activity row so the docked Activity Details panel renders its forms.
 * RESOLVED from source: workspace-view.ts:1726 routes mouse selection through
 * activitySelectionRequest(container, event, "#cp-activity-grid tbody tr[data-activity-id]", …), and
 * renderActivityDetails receives selectedActivityId (workspace-activity-details.ts:364, 891). With no
 * selection the panel paints its empty state, which is what L06 measures. There is no Activity
 * Details *dialog* — that was run 25's mistake, and it is why L04/L07/L09 timed out.
 */
async function selectActivityRow(page) {
  const target = await page.evaluate(`(() => {
    const visible = (node) => node.getClientRects().length > 0 && node.getBoundingClientRect().width > 0;
    const grid = [...document.querySelectorAll("#cp-activity-grid")].find(visible);
    const row = grid && [...grid.querySelectorAll("tbody tr[data-activity-id]")].find(visible);
    if (!row) return { ok: false, reason: "no visible activity row in the visible grid" };
    const cell = row.querySelector("td") ?? row;
    const box = cell.getBoundingClientRect();
    return {
      ok: true, id: row.dataset.activityId,
      x: Math.round(box.left + Math.min(24, box.width / 2)), y: Math.round(box.top + box.height / 2),
    };
  })()`);
  assert(target.ok, `cannot locate an activity row to select: ${JSON.stringify(target)}`);
  // A real pointer click, which is how the selection listener is reached (workspace-view.ts:1726).
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: target.x, y: target.y, button: "left", clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: target.x, y: target.y, button: "left", clickCount: 1 });
  await page.waitForSelector("[data-detail-tab]", "activity details tabs", 20000);
  await sleep(700);
  return target;
}

/**
 * Open the details tab that really renders an editor for the selected activity.
 * RESOLVED from source and confirmed by probe 4 on the served build: only the active tab has content in
 * the DOM (workspace-activity-details.ts:1904-1910), and for a planner the tabs that render a
 * [data-details-form] are resources, codes, expenses and issues. The Status tab's suspend/constraint
 * forms stay behind a records read (:860 and the constraintsNotice ?? markup at :959), so "codes" is the
 * shortest route to the editor Help documents for activity codes.
 */
async function openDetailsForm(page) {
  const picked = await page.evaluate(`(() => {
    const visible = (node) => node.getClientRects().length > 0;
    const tab = [...document.querySelectorAll('[data-detail-tab="codes"]')].find(visible);
    if (!tab) {
      return { ok: false, tabs: [...document.querySelectorAll("[data-detail-tab]")].map((b) => b.getAttribute("data-detail-tab")) };
    }
    tab.click();
    return { ok: true, label: (tab.textContent || "").trim().slice(0, 20) };
  })()`);
  assert(picked.ok, `the Codes tab is not reachable in the details pane: ${JSON.stringify(picked)}`);
  await page.waitForSelector('[data-details-form="code-definition"]', "activity details code form", 20000);
  await sleep(400);
  return picked;
}

/**
 * Open the shell's Keyboard Shortcuts dialog through its menu row.
 * RESOLVED from source: workspace-desktop-shell.ts:1641 renders item help.shortcuts with
 * command "help.shortcuts", and :2858 turns that command into openDialog(host, "shortcuts");
 * :2175 renders the frame as <dialog class="cp-desktop-dialog" data-desktop-dialog="shortcuts">.
 */
async function openShortcutsDialog(page) {
  await openMenuPopup(page, "help");
  const clicked = await page.evaluate(`(() => {
    const item = document.querySelector('[data-desktop-item="help.shortcuts"]');
    if (!item) return "menu item missing";
    if (item.disabled) return "menu item disabled";
    item.click();
    return true;
  })()`);
  assert(clicked === true, `Help > Keyboard shortcuts could not be activated: ${JSON.stringify(clicked)}`);
  await page.waitForSelector('dialog[open][data-desktop-dialog="shortcuts"]', "shortcuts dialog", 20000);
  await sleep(450);
}

/**
 * Open the Import / Export window from its menu row.
 * RESOLVED from source: workspace-desktop-shell.ts:1058 declares item file.interchange with command
 * project.interchange; main.ts:3062 turns that command into activateWindow("project") with
 * pendingDesktopFocusSelector "#cp-interchange". The panel's empty state is <p class="cp-empty"
 * role="status"> (p6-interchange-panel.ts:194) and its forms are data-interchange-export-form /
 * data-interchange-import-form (:190, :205).
 */
async function openInterchangePanel(page) {
  await openMenuPopup(page, "workspace");
  const opened = await page.evaluate(`(() => {
    const item = document.querySelector('[data-desktop-item="file.interchange"]');
    if (!item) return "menu item missing";
    if (item.disabled) return "menu item disabled";
    item.click();
    return true;
  })()`);
  assert(opened === true, `Workspace > Import / Export… could not be activated: ${JSON.stringify(opened)}`);
  await page.waitForSelector("#cp-interchange", "interchange panel", 20000);
  await sleep(700);
}

/**
 * Return to the Activities window through the toolbar row that opens it, so a scenario that changed
 * the active window cannot leave the next one measuring a hidden grid.
 * RESOLVED from source: workspace-desktop-shell.ts:1738 declares toolbar.activities-window with
 * window: "schedule", and renderToolbarButton emits data-desktop-window for such items; the grid
 * section carries data-workspace-menu="schedule" (workspace-view.ts).
 */
async function openActivitiesWindow(page) {
  const clicked = await page.evaluate(`(() => {
    const rows = [...document.querySelectorAll("[data-desktop-window='schedule']")];
    const row = rows.find((node) => node.getClientRects().length > 0) ?? rows[0];
    if (!row) return { ok: false, rows: rows.length };
    row.click();
    return { ok: true, rows: rows.length };
  })()`);
  assert(clicked.ok, `no [data-desktop-window="schedule"] control exists: ${JSON.stringify(clicked)}`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity grid rows", 20000);
  await sleep(600);
}

async function openContextMenu(page) {
  const box = await page.evaluate(`(() => {
    const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id] td");
    if (!row) return null;
    const r = row.getBoundingClientRect();
    return { x: Math.round(r.left + 20), y: Math.round(r.top + r.height / 2) };
  })()`);
  assert(box, "no activity row cell to right-click");
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: box.x, y: box.y, button: "right", clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: box.x, y: box.y, button: "right", clickCount: 1 });
  // RESOLVED by measurement (run 28, L05): workspace-context-menu.ts:341 gives the node BOTH classes
  // ("cp-context-menu cp-context-menu-portal"), so the wait below matches and SURFACE_ROOTS.context
  // reads the same box (run 28: instances=1, computed direction rtl under fa); the items match
  // [data-activity-menu-command] (first item "Activity Details", 238x22 measured box).
  await page.waitForSelector("[data-context-menu], .cp-context-menu, [data-desktop-submenu-popup]", "context menu", 15000);
  await sleep(400);
  return box;
}

/** Width of every table inside the open shortcuts dialog, plus the frame's own horizontal scroll. */
async function readDialogTables(page) {
  return page.evaluate(`(() => {
    const d = document.querySelector('dialog[open].cp-desktop-dialog[data-desktop-dialog="shortcuts"]');
    if (!d) return { present: false };
    return {
      present: true,
      direction: getComputedStyle(d).direction,
      dialogWidth: Math.round(d.getBoundingClientRect().width),
      contentWidth: d.clientWidth,
      scrollDelta: d.scrollWidth - d.clientWidth,
      tables: [...d.querySelectorAll("table")].map((t) => ({
        heading: (t.previousElementSibling?.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 24),
        width: Math.round(t.getBoundingClientRect().width),
        scrollDelta: t.scrollWidth - t.clientWidth,
      })),
    };
  })()`);
}

/**
 * The Gantt time axis: which box actually scrolls, and which end of the timeline the operator sees at
 * each scroll position. RESOLVED from source: workspace-view.ts:6160 renders <div class="cp-gantt-board"
 * style="--cp-gantt-content-width:Npx"> with <div class="cp-gantt-chart"> INSIDE it, styles.css:6257 gives
 * the board overflow:hidden and styles.css:6278 gives the chart overflow:auto - so the chart is the
 * scroller and the board can never be (probe 5 measured the board and wrongly concluded "no scroll").
 * Every tick is absolutely positioned from the timeline start (workspace-view.ts:6064 style="left:N%"),
 * so under rtl the wider-than-frame content anchors to the inline-start edge (the right) and Chrome's
 * scrollLeft 0 leaves the newest end in view; scrollLeft must go negative to reach the oldest one.
 */
async function readGanttAxis(page) {
  return page.evaluate(`(() => {
    const vis = (n) => Boolean(n) && n.getClientRects().length > 0 && n.getBoundingClientRect().width > 0;
    const board = [...document.querySelectorAll('#cp-gantt .cp-gantt-board, .cp-gantt-board')].filter(vis)[0] ?? null;
    if (!board) return { present: false, boards: document.querySelectorAll('.cp-gantt-board').length };
    const chart = board.querySelector('.cp-gantt-chart');
    const bcs = getComputedStyle(board);
    const ticks = chart ? [...chart.querySelectorAll('.cp-gantt-axis-tick')].filter(vis) : [];
    const bars = chart ? [...chart.querySelectorAll('.cp-gantt-bar')].filter(vis) : [];
    const snapshot = (name) => {
      if (!chart) return { name, chart: false };
      const clip = chart.getBoundingClientRect();
      const inside = (n) => { const r = n.getBoundingClientRect(); return r.right > clip.left && r.left < clip.right; };
      const first = ticks[0] ?? null;
      const last = ticks[ticks.length - 1] ?? null;
      return {
        name, chart: true,
        scrollLeft: Math.round(chart.scrollLeft),
        fromEnd: Math.round(chart.scrollWidth - chart.clientWidth - chart.scrollLeft),
        ticksOutside: ticks.filter((n) => !inside(n)).length,
        barsOutside: bars.filter((n) => !inside(n)).length,
        firstInside: first ? inside(first) : null,
        lastInside: last ? inside(last) : null,
        firstText: first ? (first.textContent || '').replace(/\\s+/g, " ").trim().slice(0, 12) : null,
        lastText: last ? (last.textContent || '').replace(/\\s+/g, " ").trim().slice(0, 12) : null,
        firstLeft: first ? Math.round(first.getBoundingClientRect().left) : null,
        lastLeft: last ? Math.round(last.getBoundingClientRect().left) : null,
      };
    };
    const positions = [snapshot('load')];
    if (chart && chart.scrollWidth - chart.clientWidth > 0) {
      chart.scrollLeft = 99999; positions.push(snapshot('max'));
      chart.scrollLeft = -99999; positions.push(snapshot('min'));
      chart.scrollLeft = 0; positions.push(snapshot('restored'));
    }
    return {
      present: true,
      direction: bcs.direction,
      board: {
        overflowX: bcs.overflowX, delta: board.scrollWidth - board.clientWidth, clientWidth: board.clientWidth,
        contentWidthVar: bcs.getPropertyValue('--cp-gantt-content-width').trim(),
      },
      chart: chart
        ? { overflowX: getComputedStyle(chart).overflowX, direction: getComputedStyle(chart).direction,
            clientWidth: chart.clientWidth, scrollWidth: chart.scrollWidth,
            delta: chart.scrollWidth - chart.clientWidth }
        : null,
      ticks: ticks.length, bars: bars.length,
      tickTexts: ticks.slice(0, 4).map((n) => (n.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 12)),
      positions,
    };
  })()`);
}

// Every root below is a node the source really renders (see the header note); nothing is a guess.
const SURFACE_ROOTS = {
  menubar: ".cp-menubar",
  nav: ".cp-menubar-popup:not([hidden])",
  grid: "#cp-activity-grid",
  details: "#cp-details",
  dialog: "dialog[open].cp-desktop-dialog",
  context: ".cp-context-menu-portal",
  empty: ".cp-empty",
  // RESOLVED from source: the reachable error surface is the Import / Export panel. An empty payload
  // makes p6-interchange-panel.ts:445-448 write labels.error into p[data-interchange-import-status]
  // and renderError() into <div role="alert" class="cp-interchange-error"> (:178). The details form's
  // own slot is <span class="cp-detail-form-message" data-details-form-message role="status">
  // (workspace-activity-details.ts:503, 802, 879, 1080, 1093, 1412; filled at :2281);
  // .cp-dialog-error belongs to the schedule-check / report-wizard / leveling dialogs
  // (workspace-dialogs.ts:1350, 1875, 2172, 2365). :not(:empty) keeps a cleared slot from counting.
  error: ".cp-interchange-error, [data-details-form-message]:not(:empty), [data-interchange-import-status]:not(:empty), .cp-dialog-error",
};
const ANCHORS = {
  menubar: [".cp-menubar-trigger"],
  nav: ["[data-desktop-item]", "[data-desktop-submenu-trigger]"],
  grid: ["thead th[data-column-id]", "tbody tr[data-activity-id] td[data-column-id]"],
  details: ["[data-details-form]", "[data-details-refresh]", ".cp-detail-tab.is-active",
            ".cp-detail-form-field", ".cp-detail-label"],
  dialog: ["dialog[open] h2, dialog[open] legend, dialog[open] [data-desktop-dialog]", "dialog[open] button[formmethod=\"dialog\"], dialog[open] [data-dialog-cancel]"],
  context: ["[data-activity-menu-command], .cp-context-menu button"],
  empty: [".cp-empty"],
  error: [".cp-interchange-error, [data-interchange-import-status], .cp-dialog-error, [data-details-form-message], [data-details-unauthorized]"],
};

async function main() {
  // The boot comes first: Chrome against a port nobody is listening on is the failure HS-003 booked this file for.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  report.baseUrl = baseUrl;
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await waitForHttp(`${baseUrl}/preview/health`, 30000);
  await viewport(page, 1366, 768);

  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.text ?? String(params.exceptionDetails?.exception?.description ?? "unknown"));
  });
  page.cdp.on("Log.entryAdded", (params) => {
    if (params.entry.level === "error") {
      consoleErrors.push({ scenario: activeCapture, text: `${params.entry.source}: ${params.entry.text.slice(0, 200)}` });
    }
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url: url.replace(baseUrl, "") });
  });

  let servedBundle = null;
  try {
    await page.navigate(`${baseUrl}/app?view=live`, null, "first load").catch(() => {});
    await loginAs(page);
    await pinWorkspaceLanguage(page, "en");

    // Used by scenario() when an assertion fails mid-flow, so one broken surface cannot hide the rest.
    resetState = async () => {
      await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
      await closeOpenDialogs(page);
      await openActivitiesWindow(page);
      await pinWorkspaceLanguage(page, "en");
    };

    servedBundle = await page.evaluate(`(async () => {
      const script = document.querySelector('script[src*="main.bundle"]');
      if (!script) return null;
      const requested = new URL(script.getAttribute("src"), location.href).href;
      const response = await fetch(requested);
      const buffer = await response.arrayBuffer();
      const digest = await crypto.subtle.digest("SHA-256", buffer);
      return {
        src: script.getAttribute("src"),
        url: response.url,
        status: response.status,
        bytes: buffer.byteLength,
        sha256: [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join(""),
      };
    })()`, { awaitPromise: true });
    assert(servedBundle?.sha256 && servedBundle.status === 200, `the served bundle is not identified: ${JSON.stringify(servedBundle)}`);

    // L01 - the control offers every registered locale and carries its declared direction.
    await scenario("L01", "language control inventory and per-option dir", async () => {
      const control = await page.evaluate(`(() => {
        const select = document.querySelector("select[data-workspace-language]") ?? document.querySelector("[data-workspace-language]");
        if (!select) return null;
        return {
          tag: select.tagName.toLowerCase(),
          value: select.value,
          options: [...select.options].map((option) => ({
            value: option.value,
            dir: option.getAttribute("dir") ?? option.dir ?? null,
            label: option.textContent.trim(),
          })),
        };
      })()`);
      assert(control, "no language control in the workspace shell");
      const values = control.options.map((option) => option.value);
      for (const entry of LOCALES) {
        assert(values.includes(entry.locale), `${entry.locale} is not offered by the control: ${values.join(",")}`);
      }
      const rtlOffered = control.options.filter((option) => option.dir === "rtl").map((option) => option.value);
      const expectedRtl = RTL.filter((locale) => values.includes(locale));
      assert(
        !rtlOffered.length || expectedRtl.every((locale) => rtlOffered.includes(locale)),
        `options marked rtl but not declared rtl: ${rtlOffered.join(",")} vs ${expectedRtl.join(",")}`,
      );
      report.control = control;
      return { options: control.options.length, rtlMarked: rtlOffered, dirAttrSeen: control.options.some((o) => o.dir) };
    });

    // L02 - root direction for all ten locales, one pin at a time.
    await scenario("L02", "documentElement dir/lang follows every locale", async () => {
      const rows = [];
      for (const entry of LOCALES) {
        const state = await pinWorkspaceLanguage(page, entry.locale);
        const root = await readRoot(page);
        rows.push({ locale: entry.locale, expected: entry.direction, ...root, fromHelper: state?.dir ?? null });
        assert(root.htmlLang === entry.locale, `${entry.locale}: html lang stayed ${root.htmlLang}`);
        assert(root.htmlDir === entry.direction, `${entry.locale}: html dir is ${root.htmlDir}, declared ${entry.direction}`);
        assert(root.bodyDirection === entry.direction, `${entry.locale}: computed body direction ${root.bodyDirection}`);
        assert(root.selectValue === entry.locale, `${entry.locale}: control reports ${root.selectValue}`);
      }
      observations.push({ scenario: "L02", rows });
      await pinWorkspaceLanguage(page, "en");
      return { locales: rows.length, rtl: rows.filter((r) => r.expected === "rtl").map((r) => r.locale) };
    });

    // L03 - the navigation menu popup and its submenu fly-out mirror.
    await scenario("L03", "navigation menu and submenu fly-out mirror between en and fa", async () => {
      const sides = {};
      for (const locale of ["en", "fa"]) {
        await pinWorkspaceLanguage(page, locale);
        await openMenuPopup(page, "project");
        const popup = await readSurface(page, `nav-${locale}`, SURFACE_ROOTS.nav, ANCHORS.nav);
        const fly = await openFirstFlyout(page, ["project", "edit", "tools", "workspace", "view"]);
        await capture(page, `L03-nav-${locale}`);
        sides[locale] = { popup, fly };
        await closeOpenDialogs(page);
      }
      await pinWorkspaceLanguage(page, "en");
      const left = sides.en.popup;
      const right = sides.fa.popup;
      assert(left.present && right.present, "the menu popup was not present on both sides");
      assert(right.direction === "rtl", `menu popup computed direction under fa is ${right.direction}`);
      assert(right.overflowX <= 0, `menu popup overflows horizontally in rtl by ${right.overflowX}px`);
      // The fly-out must open on the trigger's inline-end side: right of the row in ltr, left of it
      // in rtl. A non-mirrored fly-out overlaps its own menu column in one of the two directions.
      const enFly = sides.en.fly;
      const faFly = sides.fa.fly;
      assert(enFly.direction === "ltr" && faFly.direction === "rtl",
        `fly-out computed direction en=${enFly.direction} fa=${faFly.direction}`);
      assert(enFly.offsetFromTriggerRight >= -1,
        `ltr fly-out does not start right of its trigger: ${JSON.stringify(enFly)}`);
      assert(faFly.offsetToTriggerLeft >= -1,
        `rtl fly-out does not end left of its trigger: ${JSON.stringify(faFly)}`);
      assert(enFly.insideViewport && faFly.insideViewport,
        `fly-out leaves the viewport: en=${JSON.stringify(enFly.fly)} fa=${JSON.stringify(faFly.fly)}`);
      observations.push({ scenario: "L03", ...sides });
      return {
        enPopup: left.rect,
        faPopup: right.rect,
        anchors: right.anchors.length,
        flyEn: { id: enFly.id, inlineLeft: enFly.inlineLeft, fly: enFly.fly, trigger: enFly.trigger },
        flyFa: { id: faFly.id, inlineLeft: faFly.inlineLeft, fly: faFly.fly, trigger: faFly.trigger },
        mirrored: enFly.offsetFromTriggerRight >= -1 && faFly.offsetToTriggerLeft >= -1,
      };
    });

    // L04 - the docked Activity Details panel mirrors: labels, fields, actions.
    await scenario("L04", "activity details panel mirrors between en and fa", async () => {
      const sides = {};
      for (const locale of ["en", "fa"]) {
        await pinWorkspaceLanguage(page, locale);
        await selectActivityRow(page);
        await openDetailsForm(page);
        sides[locale] = await readSurface(page, `details-${locale}`, SURFACE_ROOTS.details, ANCHORS.details);
        await capture(page, `L04-details-${locale}`);
        await closeOpenDialogs(page);
      }
      // Measurements land in the report before the assertions run, so a red surface still shows the
      // numbers the operator saw instead of only the first complaint.
      observations.push({ scenario: "L04", ...sides });
      assert(sides.en.present && sides.fa.present, "the activity details panel was not visible on both sides");
      assert(sides.fa.direction === "rtl", `details computed direction under fa is ${sides.fa.direction}`);
      assert(sides.fa.overflowX <= 0, `details overflows horizontally in rtl by ${sides.fa.overflowX}px`);
      // Named by selector, not "first visible anchor": the anchor list now carries the tab strip and
      // the reload control too, and mirroring must be judged on the editor itself.
      const formEn = sides.en.anchors.find((a) => a.selector === "[data-details-form]" && a.present && a.width > 0);
      const formFa = sides.fa.anchors.find((a) => a.selector === "[data-details-form]" && a.present && a.width > 0);
      assert(formEn && formFa, "no visible [data-details-form] on both sides");
      // The form must actually move to the inline-start side, not just inherit a rtl direction flag.
      assert(formFa.fromInlineStart !== formEn.fromInlineStart || Math.abs(formEn.left - formFa.left) > 4,
        `details form did not mirror (en left=${formEn.left}, fa left=${formFa.left})`);
      return {
        en: sides.en.rect,
        fa: sides.fa.rect,
        anchorPairs: [formEn?.selector ?? null, formFa?.selector ?? null],
        form: { en: { left: formEn.left, width: formEn.width }, fa: { left: formFa.left, width: formFa.width } },
      };
    });

    // L05 - a right-click context menu mirrors.
    await scenario("L05", "activity context menu mirrors between en and fa", async () => {
      const sides = {};
      for (const locale of ["en", "fa"]) {
        await pinWorkspaceLanguage(page, locale);
        await openContextMenu(page);
        sides[locale] = await readSurface(page, `context-${locale}`, SURFACE_ROOTS.context, ANCHORS.context);
        await captureBox(page, `L05-context-${locale}`, SURFACE_ROOTS.context);
        await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27 });
        await sleep(300);
      }
      assert(sides.en.present && sides.fa.present, "the context menu did not appear on one side");
      assert(sides.fa.direction === "rtl", `context menu direction under fa is ${sides.fa.direction}`);
      observations.push({ scenario: "L05", ...sides });
      return { en: sides.en.rect, fa: sides.fa.rect };
    });

    // L06 - empty state under rtl.
    await scenario("L06", "empty state renders rtl and fits", async () => {
      await pinWorkspaceLanguage(page, "fa");
      // Reached through a real operator route, not a DOM insertion: the Workspace menu item
      // "Import / Export…" (id file.interchange, workspace-desktop-shell.ts:1058) dispatches command
      // "project.interchange", which main.ts:3062 turns into activateWindow("project") with
      // pendingDesktopFocusSelector "#cp-interchange". Until something has been exported the panel
      // paints <p class="cp-empty" role="status"> (p6-interchange-panel.ts:194). A surface that
      // cannot be reached must fail this scenario rather than skip it.
      await openInterchangePanel(page);
      const present = await page.evaluate(`(() => {
        const node = [...document.querySelectorAll("#cp-interchange .cp-empty, .cp-empty")]
          .find((n) => n.getClientRects().length > 0);
        return node ? { inPanel: Boolean(node.closest("#cp-interchange")), text: node.textContent.trim().slice(0, 40) } : null;
      })()`);
      assert(present, "no visible .cp-empty state reachable from Workspace > Import / Export…");
      const surface = await readSurface(page, "empty", SURFACE_ROOTS.empty, ANCHORS.empty);
      await captureBox(page, "L06-empty-fa", SURFACE_ROOTS.empty);
      assert(surface.direction === "rtl", `empty state direction under fa is ${surface.direction}`);
      assert(surface.overflowX <= 0, `empty state overflows in rtl by ${surface.overflowX}px`);
      await openActivitiesWindow(page);
      await pinWorkspaceLanguage(page, "en");
      observations.push({ scenario: "L06", surface });
      return { direction: surface.direction, text: surface.anchors[0]?.text ?? null };
    });

    // L07 - the reachable error state (empty Import payload) renders rtl, fits, and stays readable.
    await scenario("L07", "validation error renders rtl and fits", async () => {
      await pinWorkspaceLanguage(page, "fa");
      await openInterchangePanel(page);
      const raised = await page.evaluate(`(() => {
        const form = document.querySelector("[data-interchange-import-form]");
        const input = form?.querySelector("[data-interchange-input]");
        const button = form?.querySelector('button[type="submit"]');
        if (!form || !input || !button) return { ok: false, reason: "import form/textarea/submit missing" };
        // Empty payload is the documented client-side rejection: p6-interchange-panel.ts:445-448.
        input.value = "";
        form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
        return { ok: true, submitLabel: (button.textContent ?? "").trim().slice(0, 24) };
      })()`);
      await sleep(700);
      assert(raised.ok, `the invalid-submit step could not run: ${JSON.stringify(raised)}`);
      const surface = await readSurface(page, "error", SURFACE_ROOTS.error, ANCHORS.error);
      // Direct measurement for styles.css:2642 (.cp-interchange-panel textarea { text-align: left }).
      const textarea = await page.evaluate(`(() => {
        const node = document.querySelector("[data-interchange-input]");
        if (!node) return null;
        const s = getComputedStyle(node);
        const r = node.getBoundingClientRect();
        return { direction: s.direction, textAlign: s.textAlign, caretShape: s.caretShape ?? null,
                 width: Math.round(r.width), placeholder: (node.getAttribute("placeholder") ?? "").slice(0, 40) };
      })()`);
      await captureBox(page, "L07-error-fa", SURFACE_ROOTS.error);
      await closeOpenDialogs(page);
      await openActivitiesWindow(page);
      await pinWorkspaceLanguage(page, "en");
      assert(surface.present, "no error node appeared after an empty import submit");
      assert(surface.direction === "rtl", `error state direction under fa is ${surface.direction}`);
      assert(surface.overflowX <= 0, `error state overflows in rtl by ${surface.overflowX}px`);
      const text = surface.anchors.map((a) => a.text).filter(Boolean).join(" | ");
      assert(/[؀-ۿ]/.test(text), `the error state renders no Persian copy under fa: ${JSON.stringify(text)}`);
      observations.push({ scenario: "L07", surface, textarea, raised });
      return { text: text.slice(0, 80), direction: surface.direction, textarea };
    });

    // L08 - the grid itself: the first column moves to the inline-start side in rtl.
    await scenario("L08", "activity grid column order follows the direction", async () => {
      const sides = {};
      for (const locale of ["en", "fa"]) {
        await pinWorkspaceLanguage(page, locale);
        sides[locale] = await readSurface(page, `grid-${locale}`, SURFACE_ROOTS.grid, ANCHORS.grid);
        await capture(page, `L08-grid-${locale}`);
      }
      const enHeader = sides.en.anchors.find((a) => a.present && a.width > 0);
      const faHeader = sides.fa.anchors.find((a) => a.present && a.width > 0);
      assert(enHeader && faHeader, "no visible grid header cell with a measured box on both sides");
      assert(sides.fa.direction === "rtl", `grid direction under fa is ${sides.fa.direction}`);
      // Mirror means two things at once: the column really moves on screen, and it keeps hugging the
      // inline-start edge, so its distance from that edge is the same in both directions.
      assert(Math.abs(faHeader.left - enHeader.left) > 4,
        `the first column did not move when the direction flipped (en left=${enHeader.left}, fa left=${faHeader.left})`);
      assert(Math.abs(faHeader.fromInlineStart - enHeader.fromInlineStart) <= 4,
        `the first column is ${faHeader.fromInlineStart}px from the rtl inline start but ${enHeader.fromInlineStart}px from the ltr one`);
      assert(sides.fa.overflowX <= 0, `grid overflows horizontally in rtl by ${sides.fa.overflowX}px`);
      await pinWorkspaceLanguage(page, "en");
      observations.push({ scenario: "L08", ...sides });
      return { en: enHeader, fa: faHeader };
    });

    // L09 - under the English pin nothing renders in Persian or Arabic.
    await scenario("L09", "no Persian/Arabic leakage under the en pin", async () => {
      await pinWorkspaceLanguage(page, "en");
      const surfaces = {};
      // RESOLVED from source: the preview server appends a safety banner of its own
      // (src/construction_pm/preview/server.py:922-958) that states "LOCAL PREVIEW · DEMO DATA ·
      // NOT PRODUCTION" in English and, in the same bar, "پیش‌نمایش محلی — دادهٔ نمایشی — محیط تولید
      // نیست" inside <span class="fa" style="direction: rtl; unicode-bidi: isolate">. The two lines
      // are deliberate and always visible whatever the workspace locale is; Help v26 documents no
      // such banner, and the string exists nowhere in apps/web. Run 28 failed the leakage claim on
      // exactly that span, so the claim is measured on the product shell with the harness banner
      // subtree skipped - and the skipped subtree is scanned and recorded on its own, so the report
      // shows what was taken out instead of hiding it, plus a positive check that the Persian line
      // is itself direction-isolated.
      surfaces.previewBanner = await readForeignText(page, "#cubi-preview-banner");
      surfaces.shell = await readForeignText(page, "body", 12, "#cubi-preview-banner");
      surfaces.grid = await readForeignText(page, SURFACE_ROOTS.grid);
      await openMenuPopup(page, "project");
      surfaces.nav = await readForeignText(page, SURFACE_ROOTS.nav);
      await closeOpenDialogs(page);
      await selectActivityRow(page);
      await openDetailsForm(page);
      surfaces.details = await readForeignText(page, SURFACE_ROOTS.details);
      await openShortcutsDialog(page);
      surfaces.dialog = await readForeignText(page, SURFACE_ROOTS.dialog);
      await closeOpenDialogs(page);
      const banner = await page.evaluate(`(() => {
        const span = document.querySelector('#cubi-preview-banner span.fa');
        if (!span) return { present: false };
        const s = getComputedStyle(span);
        return { present: true, direction: s.direction, unicodeBidi: s.unicodeBidi,
                 text: (span.textContent || "").trim().slice(0, 60) };
      })()`);
      const offenders = Object.entries(surfaces)
        .filter(([name]) => name !== "previewBanner")
        .flatMap(([name, scan]) => scan.hits.map((hit) => ({ surface: name, ...hit })));
      report.foreignText = surfaces;
      report.harnessBanner = banner;
      assert(banner.present && banner.direction === "rtl" && banner.unicodeBidi === "isolate",
        `the preview banner is not isolated as documented: ${JSON.stringify(banner)}`);
      assert(surfaces.shell.skipped > 0, "the shell scan skipped nothing, so the banner exclusion is inert");
      assert(!offenders.length, `${offenders.length} element(s) render Persian/Arabic copy under the en pin: ${JSON.stringify(offenders.slice(0, 4))}`);
      return { scanned: Object.keys(surfaces).length, offenders: 0, skippedShellNodes: surfaces.shell.skipped, banner: banner.text };
    });

    // L11 - a real shell dialog mirrors: heading, rows, close control (Help: Keyboard shortcuts).
    await scenario("L11", "shell dialog (Keyboard shortcuts) mirrors between en and fa", async () => {
      const sides = {};
      const tables = [];
      for (const locale of ["en", "fa"]) {
        await pinWorkspaceLanguage(page, locale);
        await openShortcutsDialog(page);
        sides[locale] = await readSurface(page, `dialog-${locale}`, SURFACE_ROOTS.dialog, ANCHORS.dialog);
        // The fit claim is measured per table, because the horizontal scroll of the frame is what the
        // operator loses; run 28 records the pre-fix widths and run 29 the post-fix ones.
        tables.push({ locale, ...(await readDialogTables(page)) });
        await captureBox(page, `L11-dialog-${locale}`, 'dialog[open].cp-desktop-dialog[data-desktop-dialog="shortcuts"]');
        await closeOpenDialogs(page);
      }
      await pinWorkspaceLanguage(page, "en");
      observations.push({ scenario: "L11", ...sides, tables });
      assert(sides.en.present && sides.fa.present, "the shortcuts dialog did not open on both sides");
      assert(sides.fa.direction === "rtl", `dialog computed direction under fa is ${sides.fa.direction}`);
      assert(sides.en.direction === "ltr", `dialog computed direction under en is ${sides.en.direction}`);
      // Both directions are judged, not only rtl: run 27 checked the rtl side and passed an
      // English frame that scrolled 337px sideways, which is the same operator-visible defect.
      assert(sides.en.overflowX <= 0, `dialog overflows horizontally in ltr by ${sides.en.overflowX}px`);
      assert(sides.fa.overflowX <= 0, `dialog overflows horizontally in rtl by ${sides.fa.overflowX}px`);
      for (const side of tables) {
        assert(side.present, `no shortcuts dialog measured for ${side.locale}`);
        // The dialog's own scroll is exactly the widest table minus its content box (run 28:
        // 855 - 518 = 337 in ltr, 844 - 518 = 326 in rtl), so the per-table width is the cause and
        // the frame's scrollDelta is what the operator loses. Both are asserted, not one.
        const wide = (side.tables ?? []).filter((t) => t.width > side.contentWidth);
        assert(!wide.length, `${side.locale}: ${wide.length} table(s) are wider than the dialog's `
          + `${side.contentWidth}px content box: `
          + JSON.stringify(wide.map((t) => `${t.heading}=${t.width}px`)));
        assert(side.scrollDelta <= 0, `${side.locale}: the dialog scrolls ${side.scrollDelta}px sideways`);
      }
      const headingFa = sides.fa.anchors.find((a) => a.present && a.width > 0);
      const headingEn = sides.en.anchors.find((a) => a.present && a.width > 0);
      assert(headingEn && headingFa, "the dialog heading/legend anchor has no measured box on both sides");
      assert(/[؀-ۿ]/.test(headingFa.text ?? ""),
        `the dialog heading is not translated under fa: ${JSON.stringify(headingFa.text)}`);
      assert(Math.abs(headingFa.fromInlineStart - headingEn.fromInlineStart) <= 8,
        `dialog heading sits ${headingFa.fromInlineStart}px from rtl inline start vs ${headingEn.fromInlineStart}px in ltr`);
      return {
        en: sides.en.rect, fa: sides.fa.rect, heading: headingFa.text,
        fit: tables.map((t) => ({ locale: t.locale, dialogWidth: t.dialogWidth, contentWidth: t.contentWidth,
                                  scrollDelta: t.scrollDelta, widths: (t.tables ?? []).map((x) => x.width) })),
      };
    });

    // L12 - the Gantt time axis is translated and every end stays reachable, on both sides.
    await scenario("L12", "Gantt time axis translates and stays fully reachable in both directions", async () => {
      const sides = {};
      for (const locale of ["en", "fa"]) {
        await pinWorkspaceLanguage(page, locale);
        await page.waitForSelector("#cp-gantt .cp-gantt-board", "gantt-board", 15000);
        await sleep(700);
        sides[locale] = await readGanttAxis(page);
        await captureBox(page, `L12-gantt-${locale}`, "#cp-gantt .cp-gantt-board");
        // Shot 2 proves the claim visually: scroll to the end that the load position hides (rtl needs a
        // negative scrollLeft, probe 6) and show the tick that was outside the frame coming into it.
        const hidden = sides[locale].positions[0];
        const reveal = hidden.firstInside ? 99999 : -99999;
        const moved = await page.evaluate(`(() => {
          const vis = (n) => Boolean(n) && n.getClientRects().length > 0;
          const board = [...document.querySelectorAll('#cp-gantt .cp-gantt-board')].filter(vis)[0];
          const chart = board && board.querySelector('.cp-gantt-chart');
          if (!chart) return null;
          chart.scrollLeft = ${reveal};
          const clip = chart.getBoundingClientRect();
          const ticks = [...chart.querySelectorAll('.cp-gantt-axis-tick')].filter(vis);
          const inside = (n) => { const r = n.getBoundingClientRect(); return r.right > clip.left && r.left < clip.right; };
          return {
            scrollLeft: Math.round(chart.scrollLeft),
            shown: ticks.filter(inside).map((n) => (n.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 10)),
            hidden: ticks.filter((n) => !inside(n)).map((n) => (n.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 10)),
          };
        })()`);
        sides[locale].reveal = { to: reveal, ...(moved ?? {}) };
        await sleep(250);
        await captureBox(page, `L12-gantt-${locale}-revealed`, "#cp-gantt .cp-gantt-board");
        await page.evaluate(`(() => {
          const b = document.querySelector('#cp-gantt .cp-gantt-board .cp-gantt-chart');
          if (b) b.scrollLeft = 0;
        })()`);
      }
      await pinWorkspaceLanguage(page, "en");
      observations.push({ scenario: "L12", ...sides });
      assert(sides.en.present && sides.fa.present,
        `no visible Gantt board on the default Activities layout: en=${JSON.stringify(sides.en)} fa=${JSON.stringify(sides.fa)}`);
      assert(sides.en.direction === "ltr" && sides.fa.direction === "rtl",
        `board direction en=${sides.en.direction} fa=${sides.fa.direction}`);
      const openingEnd = (s) => {
        const l = s.positions[0];
        if (l.firstInside && !l.lastInside) return "oldest";
        if (l.lastInside && !l.firstInside) return "newest";
        return l.firstInside && l.lastInside ? "both" : "neither";
      };
      for (const locale of ["en", "fa"]) {
        const s = sides[locale];
        assert(s.ticks > 0 && s.bars > 0, `${locale}: the axis measured ${s.ticks} tick(s) and ${s.bars} bar(s)`);
        assert(s.chart, `${locale}: the board has no .cp-gantt-chart scroll box while it overflows by ${s.board.delta}px`);
        assert(s.chart.delta <= 0 || /auto|scroll/.test(s.chart.overflowX),
          `${locale}: the axis overflows by ${s.chart.delta}px but the chart's overflow-x is ${s.chart.overflowX}`);
        // The reveal shot must have actually brought the hidden end into the frame; otherwise the
        // image is decoration and the reachability claim rests on scroll geometry alone.
        const hiddenEnd = s.positions[0].firstInside ? s.positions[0].lastText : s.positions[0].firstText;
        assert(Array.isArray(s.reveal.shown) && s.reveal.shown.includes(hiddenEnd),
          `${locale}: scrolling to ${s.reveal.to} did not bring "${hiddenEnd}" into the frame ` +
          `(shown ${JSON.stringify(s.reveal.shown)}, still out ${JSON.stringify(s.reveal.hidden)})`);
        const reach = (key) => s.positions.some((p) => p[key] === true);
        assert(reach("firstInside") && reach("lastInside"),
          `${locale}: no scroll position shows both ends of the axis (${s.ticks} ticks): ${JSON.stringify(s.positions)}`);
        // Recorded DIVERGENCE, asserted so a future mirroring is caught rather than silently shipped:
        // Help v26 says nothing about right-to-left (0 hits in all six corpora), and CUBI keeps the
        // chronology left-to-right in rtl; only the scroll origin and the frame position flip.
        const l = s.positions[0];
        assert(l.firstLeft < l.lastLeft,
          `${locale}: the axis mirrors its chronology (oldest tick left=${l.firstLeft}, newest left=${l.lastLeft})`);
      }
      const persian = /[؀-ۿ]/;
      assert(sides.en.tickTexts.length > 0 && sides.en.tickTexts.every((t) => /^[\x20-\x7e]+$/.test(t)),
        `en timescale labels are not latin: ${JSON.stringify(sides.en.tickTexts)}`);
      assert(sides.fa.tickTexts.length > 0 && sides.fa.tickTexts.every((t) => persian.test(t)),
        `fa timescale labels are not translated: ${JSON.stringify(sides.fa.tickTexts)}`);
      return {
        en: { chart: sides.en.chart, board: sides.en.board, opening: openingEnd(sides.en), labels: sides.en.tickTexts },
        fa: { chart: sides.fa.chart, board: sides.fa.board, opening: openingEnd(sides.fa), labels: sides.fa.tickTexts },
        reveal: { en: sides.en.reveal, fa: sides.fa.reveal },
      };
    });

    await scenario("L10", "served bundle identity and report integrity", async () => {
      assert(servedBundle?.sha256, "no served bundle measurement");
      assert(/^[0-9a-f]{64}$/.test(servedBundle.sha256), `malformed bundle digest ${servedBundle.sha256}`);
      assert(servedBundle.bytes > 0, "served bundle has no bytes");
      return { bytes: servedBundle.bytes, sha256: servedBundle.sha256.slice(0, 16), src: servedBundle.src };
    });
  } finally {
    // Released before anything is serialised, first in the teardown: `witness-boot.mjs`'s contract, pinned by
    // line 5's guard (`witness-boot.test.mjs:344`), which refuses a seventh late releaser.
    // Tagged first, so anything the release itself provokes is filed under `teardown` and not under the
    // scenario that happened to finish last. This line is not a teardown step; the release is still the first
    // thing the teardown does.
    activeCapture = "teardown";
    if (witness?.stop) await witness.stop();
    // Attributed, not dropped: a reset under the `teardown` tag is this release, and the artifact keeps
    // `rawConsoleErrors` / `claimedConsoleErrors` beside the judged field.
    attributeWitnessNoise(report, "consoleErrors", [{
      scenario: "teardown", token: "ERR_CONNECTION_RESET", count: TEARDOWN_RESET_CAPACITY,
      reason: "the preview is released before the report is serialised, so a poll the page still holds is reset by this harness's own teardown",
    }]);

    report.servedBundle = servedBundle;
    report.counts = {
      scenarios: scenarios.length,
      passed: scenarios.filter((s) => s.status === "pass").length,
      failed: scenarios.filter((s) => s.status === "fail").length,
      locales: LOCALES.length,
      rtlLocales: RTL.length,
      observations: observations.length,
      screenshots: screenshots.length,
      exceptions: exceptions.length,
      consoleErrors: report.consoleErrors.length,
      apiFailures: apiFailures.length,
    };
    // The gate reads `status`; a report that never says what happened is indistinguishable from a run that never
    // reached its report step, which is the other half of why this harness could not be witnessed.
    stampWitnessReport(report, scenarios);
    // The counters the log echoes and the arrays the gate judges are now written from one source, so pin that they
    // stay that way: run 51139261638 published `consoleErrors: 2` beside an empty judged array, went GREEN on the
    // instrument, and exited 1 on its own echo, because the attribution ran below this block instead of above it.
    for (const field of ["exceptions", "consoleErrors", "apiFailures"]) {
      if (report.counts[field] !== report[field].length) {
        throw new Error(`report.counts.${field}=${report.counts[field]} disagrees with the published ${field}[${report[field].length}]`);
      }
    }
    report.finishedAt = new Date().toISOString();
    writeReport();
    log(`\nREPORT ${JSON.stringify(report.counts)} status=${report.status}`);
    page.cdp.close();
    chrome.cdp.close();
    await chrome.stop();
  }

  const failed = report.counts.failed;
  if (failed || report.counts.exceptions || report.counts.consoleErrors || report.counts.apiFailures) {
    log(`WITNESS NOT CLEAN: ${failed} failed scenario(s), ${report.counts.exceptions} exception(s), ${report.counts.consoleErrors} console error(s), ${report.counts.apiFailures} api failure(s)`);
    process.exitCode = 1;
  } else {
    log("WITNESS CLEAN");
  }
}

await main();
