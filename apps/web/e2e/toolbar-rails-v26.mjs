#!/usr/bin/env node
/**
 * Version 26 dual tool-rail acceptance.
 *
 * Exercises the real customizable toolbar system in a live browser:
 * both rails, the eighteen right-rail families (the enterprise family left the Engineering
 * rail in 8235b8a / #2138), Add or Remove Buttons,
 * body-level customization menus, the Customize dialog, pointer drag and
 * drop across families, rails and the workspace dock, custom toolbars,
 * persisted preferences, per-user isolation, permissions, RTL/LTR and three
 * desktop viewports.
 *
 * Usage:
 *   node e2e/toolbar-rails-v26.mjs                     # starts its own managed preview
 *   CUBI_PREVIEW_URL=http://<host>:<port> \  # or drives a preview you already served
 *   CUBI_TESTED_CODE_SHA=<sha> \
 *   node e2e/toolbar-rails-v26.mjs
 */

import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

// Empty means "this harness brings its own preview", which is what the hosted witness job needs: it builds the
// bundle and runs the harness, and exports no CUBI_PREVIEW_URL. The old default pointed at a port that job never
// opened, so the witness died on its first probe (runs 50371504463, 50372640853).
const repoRoot = join(import.meta.dirname, "..", "..", "..");
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-14";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "toolbar-rails-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `toolbar-rails-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const checks = [];
const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
// CB-55: assigned in main() and released in its finally, so the shared boot owns the server lifetime on both
// the attach and the boot path, exactly as the witness-boot contract describes.
let witness = null;
// Harness fix: 8235b8a (#2138/#2168) removed the "enterprise" family from the
// Engineering right rail - Engineering and Enterprise are independent environments and
// the choice belongs to the Personal Workbench. The registry
// (apps/web/src/workspace-toolbar-registry.ts) has no enterprise family, so this list
// followed the committed decision instead of the pre-#2138 rail.
const RIGHT_FAMILIES = [
  "project-tools", "assign", "edit", "layout", "print", "action",
  "administrator", "bottom-layout", "top-layout", "display", "find", "dictionaries", "publish",
  "standard-reports", "tools", "activity", "critical-check", "schedule",
];
const LEFT_FAMILIES = ["navigation", "project", "planning", "resources-cost", "information", "administration"];
// CB-62b: the five right-rail families Help v26 Ch.2 closes with "By default, this toolbar is not displayed."
// (pages.txt:4106 Administrator, :4300 Dictionaries, :5039 Find, :5475 Publish, :5520 Reports). The chapter prints
// the sentence a sixth time for its Action toolbar (:4034), which is not CUBI's "action" family: Help's Action
// icons are Import / Export / Check In / Check Out under project-tools and tools, while CUBI's action family
// carries its own rail toggles (assistant, comments, notebook, record details). The registry states the same
// list as defaultVisible: false and workspace-toolbar-rails.test.ts re-measures it from the corpus, so this
// witness cannot drift from the product it drives.
const FIRST_RUN_HIDDEN = ["administrator", "dictionaries", "find", "publish", "standard-reports"];

/**
 * CB-62c: Ch.2's "Displays by default?" column is printed per button as well as per toolbar, and the registry derives
 * those readings from docs/qa/tools/v26-help-parity-audit/help-icon-first-run.mjs into
 * apps/web/src/toolbar-icon-first-run.generated.ts, which cmd() consults. This witness parses that same generated
 * table rather than copying eleven ids into itself, so the harness cannot stay green while it and the product disagree
 * about which icons a first run owes the reader. The table is the derivation's output, not its input: the sweep below
 * compares what the rail paints and what each toolbar's checklist lists against it, and a row the generator drops
 * shows up here as a button that appeared on a first run.
 */
function derivedFirstRunIcons() {
  const body = readFileSync(join(repoRoot, "apps/web/src/toolbar-icon-first-run.generated.ts"), "utf8").replace(/\r\n/g, "\n");
  const cites = [...body.matchAll(/\{ command: "([^"]+)", toolbar: "([^"]+)", menuPath: "([^"]+)", page: (\d+), line: (\d+) \}/g)]
    .map((m) => ({ command: m[1], toolbar: m[2], menuPath: m[3], page: Number(m[4]), line: Number(m[5]) }));
  assert(cites.length >= 11, `the generated first-run table names ${cites.length} icons, expected at least eleven`);
  assert(cites.length === new Set(cites.map((cite) => cite.command)).size, "the generated table names a command twice");
  return cites;
}

const ICON_FIRST_RUN = derivedFirstRunIcons();

function log(message) {
  process.stdout.write(`${message}\n`);
}

// The witness is only worth its name if the tree it drove was the tree under test, unmodified.
function appsWebWorktreeStatus() {
  return execFileSync("git", ["status", "--porcelain", "--", "apps/web"], { cwd: repoRoot })
    .toString()
    .split(/\r?\n/)
    .filter(Boolean);
}

let appsWebStatusAtCapture = [];

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(name, detail = {}) {
  const at = new Date().toISOString();
  checks.push({ name, detail, at });
  // The same observation in the shape the CI verdict gate counts. record() only ever runs after its asserts
  // pass, so these are passes; a run that throws is named by the `run` scenario the catch pushes.
  scenarios.push({ id: `rail-${String(scenarios.length + 1).padStart(2, "0")}`, name, status: "pass", at, details: detail });
  log(`  ok  ${name}`);
}

async function capture(page, name, clip = null) {
  const file = `toolbar-rails-v26/${name}.png`;
  await page.screenshot(file, clip);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setViewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await sleep(400);
}

async function setLanguage(page, locale) {
  const changed = await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    select.value = ${JSON.stringify(locale)};
    if (select.value !== ${JSON.stringify(locale)}) return false;
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `language selector did not accept ${locale}`);
  await sleep(1200);
}

async function login(page, role) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", `${role} login`, `${baseUrl}/preview/login`);
  await page.click(`button[name="role"][value="${role}"]`);
  await page.waitForSelector('[data-project-id="preview-rps-01"]', `${role} project selection`);
  await page.click('[data-project-id="preview-rps-01"]');
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", `${role} activity rows`);
  await sleep(1400);
}

async function logout(page) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector("#cubi-preview-banner button");
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "sign-out control is missing");
  // Harness fix: the preview runtime signs out with Location: /login - the product's own
  // sign-in page (src/construction_pm/preview/server.py, _logout) - so waiting for "/" was
  // an expectation from an older landing route, not a product defect. The isolation check
  // this step serves (a second user must not inherit the first user's rail) is unchanged.
  await page.waitFor(`location.pathname === "/login"`, "sign out returns to the sign-in page");
  await sleep(400);
}

async function scrollToElement(page, selector) {
  const ok = await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) return false;
    element.scrollIntoView({ block: "center", inline: "nearest" });
    return true;
  })()`);
  assert(ok, `cannot scroll to ${selector}`);
  await sleep(250);
}

async function centerOf(page, selector) {
  return page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) return null;
    const rect = element.getBoundingClientRect();
    return { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2, width: rect.width, height: rect.height, top: rect.top, bottom: rect.bottom };
  })()`);
}

async function realDrag(page, selector, targetSelector, options = {}) {
  await scrollToElement(page, selector);
  // The drop point has to be on screen as well as the grab point. A family further down a tall rail reports a
  // rectangle outside the viewport, the pointer then lands on whatever is visible at that coordinate, and the
  // product resolves the drop onto that family instead of the intended one.
  if (await page.evaluate(`Boolean(document.querySelector(${JSON.stringify(targetSelector)}))`)) {
    // Scroll the drop point in by the least amount that makes it visible, so the grab point stays where it was.
    await page.evaluate(`(() => {
      document.querySelector(${JSON.stringify(targetSelector)})?.scrollIntoView({ block: "nearest", inline: "nearest" });
    })()`);
    await sleep(200);
  }
  const start = await centerOf(page, selector);
  assert(start, `drag source not found: ${selector}`);
  const target = await centerOf(page, targetSelector);
  assert(target, `drag target not found: ${targetSelector}`);
  const grab = await page.evaluate(`(() => {
    const hit = document.elementFromPoint(${start.x}, ${start.y});
    return {
      family: hit?.closest("[data-tool-family]")?.dataset.toolFamily ?? null,
      command: hit?.closest("[data-tool-rail-button]")?.dataset.toolCommandId ?? null,
      handle: Boolean(hit?.closest("[data-tool-family-handle]")),
      tag: hit?.tagName?.toLowerCase() ?? null,
    };
  })()`);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: start.x, y: start.y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: start.x, y: start.y, button: "left", buttons: 1, clickCount: 1 });
  await sleep(60);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: start.x + 8, y: start.y + 8, button: "left", buttons: 1 });
  await sleep(80);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: target.x, y: target.y, button: "left", buttons: 1 });
  await sleep(140);
  // Read back the hit test updateDropTarget itself performs (elementFromPoint, then closest family) so a move
  // that does not land says which family the product was about to drop into.
  const hitFamily = await page.evaluate(`(() => {
    const hit = document.elementFromPoint(${target.x}, ${target.y});
    return hit?.closest("[data-tool-family]")?.dataset.toolFamily ?? null;
  })()`);
  const ghost = await page.evaluate(`document.querySelector(".cp-tool-drag-ghost")?.textContent?.trim() ?? null`);
  if (options.capture) await capture(page, options.capture);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: target.x, y: target.y, button: "left", buttons: 0, clickCount: 1 });
  await sleep(600);
  return { hitFamily, ghost, grab, start, target };
}

async function dragToPoint(page, selector, point, options = {}) {
  await scrollToElement(page, selector);
  const start = await centerOf(page, selector);
  assert(start, `drag source not found: ${selector}`);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: start.x, y: start.y, button: "none", buttons: 0 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: start.x, y: start.y, button: "left", buttons: 1, clickCount: 1 });
  await sleep(60);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: start.x + 8, y: start.y + 8, button: "left", buttons: 1 });
  await sleep(80);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: point.x, y: point.y, button: "left", buttons: 1 });
  await sleep(140);
  if (options.capture) await capture(page, options.capture);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x, y: point.y, button: "left", buttons: 0, clickCount: 1 });
  await sleep(600);
}

async function rightClick(page, selector) {
  await scrollToElement(page, selector);
  const point = await centerOf(page, selector);
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: point.x, y: point.y, button: "right", buttons: 2, clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x, y: point.y, button: "right", buttons: 0, clickCount: 1 });
  await page.waitFor(`Boolean(document.querySelector(".cp-tool-menu"))`, "toolbar context menu", 4000);
  await sleep(200);
}

/**
 * Help's icon menu belongs to the icon it was opened on, so reading "the open menu" after a gesture is
 * only sound if the menu is known to be the one this gesture produced. CUBI keeps the icon menu open
 * after a style click - that is how its checkmarks show the live style - and rightClick waits for any
 * .cp-tool-menu, so a read straight after the next right-click saw the previous icon's rows (witness
 * runs 51266875169 and 51272163320). Dismiss first, then wait for the style rows to name the icon this
 * gesture opened, and fail with the anchor that was found rather than asserting on a stale menu.
 */
async function openIconMenu(page, commandId, familyId = "layout") {
  await closeMenus(page);
  await rightClick(page, `[data-tool-family="${familyId}"] [data-tool-command-id="${commandId}"]`);
  await page.waitFor(`(() => {
    const rows = [...document.querySelectorAll('.cp-tool-menu[data-tool-menu="button"] [data-tool-menu-action="style-family"]')];
    return rows.length > 0 && rows.every((row) => row.dataset.toolCommand === ${JSON.stringify(commandId)});
  })()`, `icon menu anchored on ${commandId}`, 6000);
  await sleep(200);
}

/** The open icon menu's style rows: how many, which icon they name, their scope, and which is checked. */
async function iconMenuStyles(page) {
  return page.evaluate(`(() => {
    const rows = [...document.querySelectorAll('.cp-tool-menu[data-tool-menu="button"] [data-tool-menu-action="style-family"]')];
    return {
      count: rows.length,
      anchor: rows[0]?.dataset.toolCommand ?? null,
      scope: rows[0]?.dataset.toolMenuScope ?? null,
      checked: rows.filter((row) => row.getAttribute("aria-checked") === "true").map((row) => row.dataset.toolStyle),
    };
  })()`);
}

async function closeMenus(page) {
  await page.evaluate(`document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
  await sleep(200);
}

/**
 * CB-62c: what a pointer click on a toolbar's Add or Remove button would actually meet. The rails are narrow icon
 * strips at 1366x768 and the left rail's checklist has never been clicked by a witness before, so the geometry is
 * read before the click and quoted if the click does not land.
 */
async function addRemoveProbe(page, scope, fam) {
  const target = `${scope} [data-tool-add-remove]`;
  return page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(target)});
    if (!element) return { matches: 0, families: document.querySelectorAll(${JSON.stringify(scope)}).length };
    const rect = element.getBoundingClientRect();
    const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
    const blockers = [];
    for (let node = element.parentElement; node && node !== document.documentElement; node = node.parentElement) {
      const cs = getComputedStyle(node);
      const clipped = node.scrollHeight > node.clientHeight + 1 && /auto|scroll|hidden/.test(cs.overflowY);
      if (cs.display === "none" || cs.visibility === "hidden" || cs.opacity === "0" || clipped) {
        blockers.push({
          tag: node.tagName.toLowerCase(), cls: String(node.className).slice(0, 46), rail: node.dataset.toolRail ?? null,
          display: cs.display, visibility: cs.visibility, opacity: cs.opacity, overflowY: cs.overflowY,
          clip: clipped ? [node.clientHeight, node.scrollHeight] : null,
        });
      }
    }
    return {
      matches: document.querySelectorAll(${JSON.stringify(`${scope} [data-tool-add-remove]`)}).length,
      unscoped: document.querySelectorAll(${JSON.stringify(`[data-tool-family="${fam}"] [data-tool-add-remove]`)}).length,
      rail: element.closest("[data-tool-family]")?.dataset.toolFamilyRail ?? null,
      rect: [Math.round(rect.left), Math.round(rect.top), Math.round(rect.width), Math.round(rect.height)],
      viewport: [window.innerWidth, window.innerHeight],
      isSelf: Boolean(hit) && (hit === element || element.contains(hit)),
      hit: hit ? [hit.tagName.toLowerCase(), String(hit.className).slice(0, 38),
                  hit.closest("[data-tool-family]")?.dataset.toolFamily ?? null].join("/") : null,
      expanded: element.getAttribute("aria-expanded"),
      blockers: blockers.slice(0, 5),
    };
  })()`);
}

/**
 * Open one toolbar's Add or Remove menu and report the route that delivered it. The pointer route is the shipped
 * affordance and is always tried first; a scripted `element.click()` is attempted only after it fails, because the
 * two disagree about exactly one thing - whether something is in the way of the button - and that answer is what a
 * refusal has to carry. Neither route opening is fatal, and the refusal names the probe.
 */
async function railOfFamily(page, familyId) {
  return page.evaluate(`document.querySelector(${JSON.stringify(`[data-tool-rail] [data-tool-family="${familyId}"]`)})
    ?.dataset.toolFamilyRail ?? null`);
}

async function openFamilyMenu(page, familyId, rail = null) {
  if (!rail) {
    rail = await railOfFamily(page, familyId);
    if (!rail) throw new Error(`no painted toolbar family "${familyId}" on either rail to open`);
  }
  const scope = `[data-tool-rail="${rail}"] [data-tool-family="${familyId}"]`;
  const menu = `Boolean(document.querySelector('.cp-tool-menu[data-tool-menu="add-remove"]'))`;
  const button = `${scope} [data-tool-add-remove]`;
  await closeMenus(page);
  await scrollToElement(page, button);
  const probe = await addRemoveProbe(page, scope, familyId);
  // Clicking a point the button does not own lands on whatever is under it - in run 51508944708 that was a status-bar
  // button, which re-rendered the workspace and made the family disappear. Refuse before the click, not after.
  if (!probe.isSelf) {
    throw new Error(`Add or Remove button for ${rail}/${familyId} is not the element at its own centre :: ${JSON.stringify(probe)}`);
  }
  await page.realClick(button);
  let byPointer = false;
  for (let attempt = 0; attempt < 12 && !byPointer; attempt += 1) {
    await sleep(100);
    byPointer = await page.evaluate(menu);
  }
  if (byPointer) { await sleep(200); return "pointer"; }
  // The pointer route did not reach the product's handler. Ask the button itself, in the page, whether a click is
  // reachable at all: element.click() bubbles through the identical ancestors, so a menu from this route localises
  // the failure to hit-testing, while a second refusal means the toolbar container never saw the button.
  const scripted = await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(`${scope} [data-tool-add-remove]`)});
    if (!element) return "no-button";
    element.click();
    return "clicked";
  })()`);
  let byScript = false;
  for (let attempt = 0; attempt < 12 && !byScript; attempt += 1) {
    await sleep(100);
    byScript = await page.evaluate(menu);
  }
  if (byScript) { await sleep(200); return scripted === "clicked" ? "scripted" : scripted; }
  throw new Error(`Add or Remove menu for ${rail}/${familyId} opened by neither route :: ${JSON.stringify({ probe, scripted })}`);
}

async function clickMenuItem(page, action, dataset = {}) {
  const clicked = await page.evaluate(`(() => {
    const menu = document.querySelector(".cp-tool-menu");
    if (!menu) return false;
    const item = menu.querySelector(${JSON.stringify(`[data-tool-menu-action="${action}"]`)});
    const candidates = [...menu.querySelectorAll('[data-tool-menu-action="${action}"]')];
    const match = candidates.find((candidate) => Object.entries(${JSON.stringify(dataset)}).every(([key, value]) => candidate.dataset[key] === value));
    const target = match ?? item;
    if (!target || target.disabled) return false;
    target.click();
    return true;
  })()`);
  assert(clicked, `menu action ${action} ${JSON.stringify(dataset)} is missing or disabled`);
  await sleep(450);
}

async function familyVisible(page, familyId) {
  return page.evaluate(`Boolean(document.querySelector('[data-tool-rail] [data-tool-family="${familyId}"], [data-toolbar-dock] [data-tool-family="${familyId}"]'))`);
}

// The right rail's family order, so a drop that rearranged toolbars instead of buttons is visible in the log.
async function railOrder(page) {
  return page.evaluate(`[...document.querySelectorAll('[data-tool-rail="right"] [data-tool-family]')].map((family) => family.dataset.toolFamily)`);
}

// What the rail actually paints for two families, plus the checked state of a command in the destination's
// own Add or Remove checklist. The checklist is the product's view of membership; the rendered buttons are the
// user's view of visibility, and a move that lands as hidden is a different defect from a move that never ran.
async function railSnapshot(page, familyId) {
  const buttons = await page.evaluate(`(() => {
    const family = document.querySelector('[data-tool-rail="right"] [data-tool-family="${familyId}"]');
    return family ? [...family.querySelectorAll("[data-tool-rail-button]")].map((button) => button.dataset.toolCommandId) : null;
  })()`);
  return { familyId, buttons };
}

async function checklistChecked(page, familyId, commandId, rail = null) {
  await openFamilyMenu(page, familyId, rail);
  const checked = await page.evaluate(`(() => {
    const item = [...document.querySelectorAll('.cp-tool-menu [data-tool-menu-action="toggle-button"]')]
      .find((candidate) => candidate.dataset.toolFamily === "${familyId}" && candidate.dataset.toolCommand === "${commandId}");
    return item ? { found: true, checked: item.getAttribute("aria-checked") } : { found: false };
  })()`);
  await closeMenus(page);
  return checked;
}

async function buttonVisible(page, familyId, commandId) {
  return page.evaluate(`Boolean(document.querySelector('[data-tool-family="${familyId}"] [data-tool-command-id="${commandId}"]'))`);
}

/**
 * CB-62c: Help v26 Ch.2 prints a "Displays by default?" column per button, and the registry now reads that column
 * inside cmd() (apps/web/src/toolbar-icon-first-run.generated.ts), so eleven icons stay off the rail even after their
 * toolbar has been shown back. A witness that needs one of them takes the route the chapter gives a user - the
 * toolbar's own Add or Remove Buttons checklist - instead of seeding `cubi:workspace-toolbars:v2:<user>` with a
 * preference it does not own. The row's aria-checked is read first so an already-shown icon is not toggled off.
 */
async function revealRailIcon(page, familyId, commandId, rail = null) {
  if (await buttonVisible(page, familyId, commandId)) return "already-shown";
  const state = await checklistChecked(page, familyId, commandId, rail);
  assert(state.found, `${commandId} is listed in neither state in the ${familyId} Add or Remove checklist`);
  if (state.checked === "true") return "checklist-said-shown";
  await openFamilyMenu(page, familyId, rail);
  await clickMenuItem(page, "toggle-button", { toolCommand: commandId, toolFamily: familyId });
  await closeMenus(page);
  const shown = await buttonVisible(page, familyId, commandId);
  assert(shown, `${commandId} did not reach the ${familyId} rail from its own Add or Remove checklist`);
  return "revealed-through-the-checklist";
}

async function railsMeasure(page) {
  return page.evaluate(`(() => {
    const rect = (element) => {
      if (!element) return null;
      const r = element.getBoundingClientRect();
      return { left: +r.left.toFixed(1), top: +r.top.toFixed(1), right: +r.right.toFixed(1), bottom: +r.bottom.toFixed(1), width: +r.width.toFixed(1), height: +r.height.toFixed(1) };
    };
    const rightFamilies = [...document.querySelectorAll('[data-tool-rail="right"] [data-tool-family]')];
    const leftFamilies = [...document.querySelectorAll('[data-tool-rail="left"] [data-tool-family]')];
    return {
      viewport: { width: window.innerWidth, height: window.innerHeight },
      dir: document.querySelector(".cp-p6-workspace")?.getAttribute("dir") ?? null,
      pageOverflow: document.documentElement.scrollWidth > window.innerWidth + 1,
      left: { rect: rect(document.querySelector('[data-tool-rail="left"]')), families: leftFamilies.map((family) => family.dataset.toolFamily), addRemove: leftFamilies.filter((family) => family.querySelector("[data-tool-add-remove]")).length },
      right: { rect: rect(document.querySelector('[data-tool-rail="right"]')), families: rightFamilies.map((family) => family.dataset.toolFamily), addRemove: rightFamilies.filter((family) => family.querySelector("[data-tool-add-remove]")).length },
      dock: { rect: rect(document.querySelector("[data-toolbar-dock]")), families: [...document.querySelectorAll("[data-toolbar-dock] [data-tool-family]")].map((family) => family.dataset.toolFamily) },
      offscreenFamilies: rightFamilies.filter((family) => {
        const r = family.getBoundingClientRect();
        return r.bottom < 0 || r.top > window.innerHeight;
      }).length,
      focusableButtons: [...document.querySelectorAll("[data-tool-rail-button]")].filter((button) => button.tabIndex >= 0).length,
      buttonCount: document.querySelectorAll("[data-tool-rail-button]").length,
    };
  })()`);
}

async function openCustomize(page) {
  await closeMenus(page);
  await scrollToElement(page, '[data-tool-rail="right"] [data-tool-rail-menu]');
  await page.realClick('[data-tool-rail="right"] [data-tool-rail-menu]');
  await page.waitFor(`Boolean(document.querySelector(".cp-tool-menu"))`, "rail customization menu", 4000);
  await clickMenuItem(page, "open-customize");
  await page.waitForSelector("dialog[data-tool-customize-dialog]", "Customize dialog", 5000);
  await sleep(300);
}

// The five absent toolbars stay listed in Customize Toolbars, unchecked, and checking a row is one of the two
// shipped ways back onto the rail: the dialog (Help's own multi-toolbar procedure, pages.txt:2347-2348) and,
// since CB-64, the View > Toolbars flyout, which the end of this harness drives. Each read is a
// fresh query because the dialog rebuilds its body on every apply.
//
// Callers other than the first-run scenario may arrive with the toolbar already on the rail - an earlier
// scenario showed it and the choice is stored per user - so an already-checked row is accepted only when the
// rail agrees with the dialog. Run 51182415229 pressed the row on the strength of a precondition that only the
// first run can promise, and died asking `administrator` to be unchecked long after it had been shown.
async function showHiddenFamilies(page, familyIds) {
  await openCustomize(page);
  for (const familyId of familyIds) {
    const row = `[data-tool-customize-family="${familyId}"] .cp-tool-customize-check`;
    await scrollToElement(page, `[data-tool-customize-family="${familyId}"]`);
    const checked = await page.evaluate(`document.querySelector(${JSON.stringify(row)})?.getAttribute("aria-checked") ?? null`);
    if (checked === "true") {
      assert(await familyVisible(page, familyId), `${familyId} is checked in Customize Toolbars but absent from the rail`);
      continue;
    }
    assert(checked === "false", `${familyId} is listed in neither state in Customize Toolbars: ${checked}`);
    await page.realClick(row);
    await sleep(350);
    assert(await familyVisible(page, familyId), `${familyId} never reached the rail from Customize Toolbars`);
  }
  await page.evaluate(`document.querySelector("dialog[data-tool-customize-dialog] [data-tool-customize-close]").click()`);
  await sleep(300);
}

async function main() {
  // CB-55: one boot for both shapes. ensurePreview attaches when CUBI_PREVIEW_URL names a preview and otherwise
  // starts a managed runtime with its own temp database, which is what line5-browser-witness.yml requires - it
  // exports neither a URL nor a server. The previous startManagedRuntime call here could not describe the attach
  // path; this helper hands the finally one `stop()` on either path.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  evidence.base_url = baseUrl;
  // Capture-time git state is evidence metadata, not a precondition: outside a checkout (the shape probe's
  // scratch tree, an exported tarball) the old call threw here, before the try below, and the finally that
  // releases the runtime never ran. The row records the fact instead of losing the whole run over it.
  try {
    appsWebStatusAtCapture = appsWebWorktreeStatus();
  } catch {
    appsWebStatusAtCapture = ["(git status unavailable at capture)"];
  }

  let chrome = null;
  let page = null;
  try {
    const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
    if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

    chrome = await launchChrome();
    page = new Page(chrome.cdp);
    await page.initialize();
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const url = params.response?.url ?? "";
      if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
    });

    await setViewport(page, 1366, 768);
    await login(page, "admin");
    await setLanguage(page, "en");

    // ---------------------------------------------------------------- rails
    let measure = await railsMeasure(page);
    const painted = RIGHT_FAMILIES.length - FIRST_RUN_HIDDEN.length;
    assert(measure.right.families.length === painted, `a first-run right rail renders ${measure.right.families.length} families, expected ${painted}`);
    assert(JSON.stringify(measure.right.families) === JSON.stringify(RIGHT_FAMILIES.filter((id) => !FIRST_RUN_HIDDEN.includes(id))), `first-run right family order is ${measure.right.families.join(",")}`);
    assert(measure.left.families.length === 6, `left rail renders ${measure.left.families.length} families`);
    assert(measure.right.addRemove === painted && measure.left.addRemove === 6, "every painted family must end with an Add or Remove control");
    assert(measure.focusableButtons === measure.buttonCount, "every toolbar button is keyboard focusable");
    assert(!measure.pageOverflow, "the workspace must not overflow horizontally");
    await capture(page, "rails-first-run-1366x768-en");
    record("a first-run workspace paints the thirteen toolbars Ch.2 displays and none of the five it hides", {
      painted: measure.right.families.length,
      absent: FIRST_RUN_HIDDEN,
      left: measure.left.families.length,
    });

    // CB-62c: the same chapter's column is per button, so a toolbar that Ch.2 shows can still owe the reader an empty
    // slot. Both directions are measured - the rail against the generated table, and each painted toolbar's own
    // checklist against the rail - because a default that only exists in the DOM, or only in the checklist, is the
    // defect this unit would rather meet here than in a reader's workspace.
    const absentAtFirstRun = await page.evaluate(`(() => {
      const wanted = ${JSON.stringify(ICON_FIRST_RUN.map((icon) => icon.command))};
      return Object.fromEntries(wanted.map((command) => [command,
        document.querySelectorAll('[data-tool-rail-button][data-tool-command-id="' + command + '"]').length]));
    })()`);
    assert(Object.values(absentAtFirstRun).every((count) => count === 0),
      `icons Help hides per button are on the first-run rail: ${JSON.stringify(absentAtFirstRun)}`);
    const paintedFamilies = await page.evaluate(`[...document.querySelectorAll("[data-tool-rail] [data-tool-family]")]
      .map((family) => ({ familyId: family.dataset.toolFamily, rail: family.dataset.toolFamilyRail }))`);
    // Right rail first: every pre-existing step of this harness clicks that shape, so a failure that is about the run
    // rather than about the left rail is caught on the first iteration instead of being blamed on the sixth.
    const sweepOrder = [...paintedFamilies.filter((family) => family.rail === "right"),
                        ...paintedFamilies.filter((family) => family.rail !== "right")];
    const checklists = {};
    const delivery = {};
    for (const { familyId, rail } of sweepOrder) {
      delivery[familyId] = await openFamilyMenu(page, familyId, rail);
      checklists[familyId] = await page.evaluate(`(() => {
        const rows = [...document.querySelectorAll('.cp-tool-menu[data-tool-menu="add-remove"] [data-tool-menu-action="toggle-button"]')]
          .filter((row) => row.dataset.toolFamily === ${JSON.stringify(familyId)});
        return {
          listed: rows.map((row) => row.dataset.toolCommand),
          unchecked: rows.filter((row) => row.getAttribute("aria-checked") === "false").map((row) => row.dataset.toolCommand),
        };
      })()`);
      await closeMenus(page);
    }
    const derivedIds = new Set(ICON_FIRST_RUN.map((icon) => icon.command));
    // One button's default is typed, not derived: top.usage-spreadsheet is off because the registry says so, and the
    // derivation has nothing to say about it (apps/web/src/workspace-toolbar-registry.ts).
    const typedDefaults = new Set(["top.usage-spreadsheet"]);
    const allListed = new Set(Object.values(checklists).flatMap((entry) => entry.listed));
    const allUnchecked = new Set(Object.values(checklists).flatMap((entry) => entry.unchecked));
    const unexpected = [...allUnchecked].filter((id) => !derivedIds.has(id) && !typedDefaults.has(id));
    const notHidden = [...derivedIds].filter((id) => allListed.has(id) && !allUnchecked.has(id));
    assert(unexpected.length === 0, `a checklist hides an icon Help does not: ${JSON.stringify(unexpected)}`);
    assert(notHidden.length === 0, `Help's No never reached the checklist: ${JSON.stringify(notHidden)}`);
    record("every painted toolbar's checklist agrees with the derived first-run icon set", {
      families: paintedFamilies.length,
      rails: Object.fromEntries(paintedFamilies.map((family) => [family.familyId, family.rail])),
      delivery,
      rails: Object.fromEntries(paintedFamilies.map((family) => [family.familyId, family.rail])),
      delivery,
      derived: derivedIds.size,
      onTheRail: Object.keys(absentAtFirstRun).length,
      unchecked: [...allUnchecked].sort(),
      typedDefaults: [...typedDefaults],
      inPaintedFamilies: [...derivedIds].filter((id) => allListed.has(id)),
      behindHiddenToolbars: [...derivedIds].filter((id) => !allListed.has(id)),
    });

    // And the way back the chapter gives a reader: the toolbar's own checklist puts the icon on the rail, and the
    // Reset Toolbar row at the foot of that same menu takes it off again, because the default it returns to is No.
    const familyRail = Object.fromEntries(paintedFamilies.map((family) => [family.familyId, family.rail]));
    const hiddenTarget = [...derivedIds].filter((id) => allUnchecked.has(id))
      .flatMap((command) => Object.entries(checklists).filter(([, entry]) => entry.unchecked.includes(command))
        .map(([familyId]) => ({ command, familyId, rail: familyRail[familyId] ?? "right" })))[0];
    assert(hiddenTarget, "no derived first-run icon belongs to a toolbar this rail paints");
    await openFamilyMenu(page, hiddenTarget.familyId, hiddenTarget.rail);
    await clickMenuItem(page, "toggle-button", { toolCommand: hiddenTarget.command, toolFamily: hiddenTarget.familyId });
    const revealed = await buttonVisible(page, hiddenTarget.familyId, hiddenTarget.command);
    assert(revealed, `${hiddenTarget.command} did not reach the rail from its own checklist row`);
    await clickMenuItem(page, "reset-family", { toolFamily: hiddenTarget.familyId });
    const railAfterReset = await buttonVisible(page, hiddenTarget.familyId, hiddenTarget.command);
    const resetChecklist = await checklistChecked(page, hiddenTarget.familyId, hiddenTarget.command, hiddenTarget.rail);
    await closeMenus(page);
    assert(!railAfterReset, `Reset Toolbar left ${hiddenTarget.command} painted on the rail`);
    assert(resetChecklist.checked === "false", `Reset Toolbar left the checklist reading ${resetChecklist.checked}`);
    record("the checklist reveals a Help-hidden icon and Reset Toolbar returns it to Help's No", {
      command: hiddenTarget.command, family: hiddenTarget.familyId, revealed, railAfterReset,
      checklistAfterReset: resetChecklist.checked,
      help: ICON_FIRST_RUN.find((icon) => icon.command === hiddenTarget.command),
    });

    // The rest of the walk covers every family, so the five have to come back the way a user brings them back.
    await showHiddenFamilies(page, FIRST_RUN_HIDDEN);
    measure = await railsMeasure(page);
    assert(measure.right.families.length === 18, `Customize Toolbars restored ${measure.right.families.length} right families`);
    record("Customize Toolbars shows the five hidden toolbars back onto the rail", { painted: measure.right.families.length, shown: FIRST_RUN_HIDDEN });

    assert(JSON.stringify(measure.right.families) === JSON.stringify(RIGHT_FAMILIES), `right family order is ${measure.right.families.join(",")}`);
    assert(measure.right.addRemove === 18 && measure.left.addRemove === 6, "every family must end with an Add or Remove control");
    assert(measure.buttonCount > 40, `both rails expose real commands (${measure.buttonCount})`);
    await capture(page, "rails-both-1366x768-en");
    record("both independent rails render with the eighteen right families and an Add or Remove control per family", measure.right);

    // Every family can be hidden and restored from the Customize dialog.
    await openCustomize(page);
    const allFamilies = [...LEFT_FAMILIES, ...RIGHT_FAMILIES];
    for (const familyId of allFamilies) {
      await scrollToElement(page, `[data-tool-customize-family="${familyId}"]`);
      await page.realClick(`[data-tool-customize-family="${familyId}"] .cp-tool-customize-check`);
      await sleep(350);
      assert(!(await familyVisible(page, familyId)), `${familyId} did not hide`);
      await page.realClick(`[data-tool-customize-family="${familyId}"] .cp-tool-customize-check`);
      await sleep(350);
      assert(await familyVisible(page, familyId), `${familyId} did not return`);
    }
    assert((await page.evaluate(`document.querySelectorAll("dialog[data-tool-customize-dialog]").length`)) === 1, "customizing must keep one dialog open");
    await capture(page, "customize-dialog-1366x768-en");
    await page.evaluate(`document.querySelector("dialog[data-tool-customize-dialog] [data-tool-customize-close]").click()`);
    await sleep(300);
    record("every left and right family hides and restores independently without closing the Customize dialog", { families: allFamilies.length });

    // Add, remove and multi-select inside one Add or Remove menu.
    await openFamilyMenu(page, "schedule");
    await capture(page, "add-remove-menu-1366x768-en");
    const scheduleCommands = await page.evaluate(`[...document.querySelectorAll('.cp-tool-menu [data-tool-command]')].map((item) => item.dataset.toolCommand)`);
    assert(scheduleCommands.length >= 2, "the schedule family must offer its registered commands");
    const first = scheduleCommands[0];
    const second = scheduleCommands[1];
    await page.evaluate(`document.querySelector('.cp-tool-menu [data-tool-command="${first}"]').click()`);
    await sleep(300);
    assert(!(await buttonVisible(page, "schedule", first)), `${first} did not hide`);
    // A second change in the same open menu.
    assert(await page.evaluate(`Boolean(document.querySelector('.cp-tool-menu'))`), "the Add or Remove menu closed after one change");
    await page.evaluate(`document.querySelector('.cp-tool-menu [data-tool-command="${second}"]').click()`);
    await sleep(300);
    assert(!(await buttonVisible(page, "schedule", second)), `${second} did not hide`);
    record("Add or Remove toggles multiple buttons in one open menu with immediate updates", { first, second });

    // Reset this toolbar only.
    await clickMenuItem(page, "reset-family", { toolFamily: "schedule" });
    assert(await buttonVisible(page, "schedule", first), "Reset Toolbar did not restore the first button");
    assert(await buttonVisible(page, "schedule", second), "Reset Toolbar did not restore the second button");
    record("Reset Toolbar restores one family without touching the others", { family: "schedule" });
    await closeMenus(page);

    // Add a button back to a family whose buttons were all removed.
    await openFamilyMenu(page, "print");
    const printRows = await page.evaluate(`(() => [...document.querySelectorAll('.cp-tool-menu [data-tool-command]')]
      .map((item) => ({ command: item.dataset.toolCommand, checked: item.getAttribute("aria-checked") === "true" })))()`);
    const printCommands = printRows.map((row) => row.command);
    assert(printCommands.length >= 2, "the print toolbar must offer its registered commands");
    // CB-62c: two of this family's icons start off the rail because Help's per-button column says so, so emptying it
    // means clicking the rows that are ON. A blanket sweep of every listed row would add the hidden ones back and the
    // family would never be empty - which is the difference between this step proving the product and proving itself.
    for (const row of printRows.filter((entry) => entry.checked)) {
      await page.evaluate(`document.querySelector('.cp-tool-menu [data-tool-command="${row.command}"]')?.click()`);
      await sleep(180);
    }
    assert(await page.evaluate(`Boolean(document.querySelector('[data-tool-family="print"] [data-tool-family-empty]'))`), "an emptied family must stay visible and explain it is empty");
    const toAdd = printRows.find((row) => !row.checked) ?? printRows[0];
    await page.evaluate(`document.querySelector('.cp-tool-menu [data-tool-command="${toAdd.command}"]').click()`);
    await sleep(300);
    assert(await buttonVisible(page, "print", toAdd.command), "a button cannot be added back to an empty family");
    await capture(page, "empty-family-restored-1366x768-en");
    await clickMenuItem(page, "reset-family", { toolFamily: "print" });
    await closeMenus(page);
    record("an empty toolbar stays restorable and its first button can be added from the same menu", {
      family: "print", listed: printCommands, offWhenOpened: printRows.filter((row) => !row.checked).map((row) => row.command),
      addedBack: toAdd.command,
    });

    // -------------------------------------------------- right-click surfaces
    await rightClick(page, '[data-tool-rail="right"] .cp-tool-family[data-tool-family="layout"] .cp-tool-family-head');
    assert(await page.evaluate(`document.querySelector(".cp-tool-menu")?.dataset.toolMenu !== "add-remove"`), "right-click must open a customization menu, not the Add or Remove checklist");
    await capture(page, "right-click-toolbar-1366x768-en");
    await closeMenus(page);

    await rightClick(page, '[data-tool-family="layout"] [data-tool-command-id="layout.open"]');
    const iconMenu = await page.evaluate(`(() => {
      const menu = document.querySelector(".cp-tool-menu");
      if (!menu) return null;
      return {
        kind: menu.dataset.toolMenu,
        actions: [...menu.querySelectorAll("[data-tool-menu-action]")].map((item) => item.dataset.toolMenuAction),
      };
    })()`);
    assert(iconMenu?.kind === "button", `icon context menu kind is ${iconMenu?.kind}`);
    assert(iconMenu.actions.includes("move-button") && iconMenu.actions.includes("rename-custom") === false, "icon menu is missing move actions");
    assert(iconMenu.actions.includes("style-family"), "icon menu is missing style choices");
    assert(iconMenu.actions.includes("toggle-separator"), "icon menu is missing Begin a Group");
    await capture(page, "right-click-icon-1366x768-en");
    await page.evaluate(`document.querySelector('.cp-tool-menu [data-tool-menu-action="hide-button"]').click()`);
    await sleep(400);
    assert(!(await buttonVisible(page, "layout", "layout.open")), "right-click Hide Button did not remove the command");
    await openFamilyMenu(page, "layout");
    await clickMenuItem(page, "reset-family", { toolFamily: "layout" });
    await closeMenus(page);
    assert(await buttonVisible(page, "layout", "layout.open"), "Reset Toolbar did not restore the hidden icon");
    record("right-clicking a toolbar and an icon opens distinct real customization menus", iconMenu);
    record("the icon menu hides a command and Reset Toolbar restores it");

    // ------------------------------------------------------------- dragging
    // A taller viewport keeps both ends of a long rail visible while the
    // pointer drag is exercised; the required desktop cells are captured below.
    await setViewport(page, 1366, 1400);
    const beforeOrder = await page.evaluate(`[...document.querySelectorAll('[data-tool-family="layout"] [data-tool-rail-button]')].map((button) => button.dataset.toolCommandId)`);
    assert(beforeOrder.length >= 2, "layout family needs two buttons for a reorder test");
    await realDrag(page, '[data-tool-family="layout"] [data-tool-command-id="layout.open"]', '[data-tool-family="layout"] [data-tool-command-id="layout.columns"]');
    const afterOrder = await page.evaluate(`[...document.querySelectorAll('[data-tool-family="layout"] [data-tool-rail-button]')].map((button) => button.dataset.toolCommandId)`);
    assert(afterOrder[0] !== beforeOrder[0] || afterOrder[1] !== beforeOrder[1], "pointer drag did not reorder buttons inside the family");
    assert(JSON.stringify([...afterOrder].sort()) === JSON.stringify([...beforeOrder].sort()), "reordering must not drop or duplicate commands");
    record("pointer drag reorders icons inside a family", { before: beforeOrder.slice(0, 3), after: afterOrder.slice(0, 3) });

    // Move a command between two right-rail families.
    //
    // Every family that is a legal drop target for a command already shows that command, because defaultFamilyState
    // seeds each registry pair visible (workspace-toolbar-config.ts:80, and the same membership rule moveButton
    // guards at :382). A cross-family drag therefore has to be witnessed against a destination that had it hidden:
    // the destination checklist turns it off, and the drag must bring it back while the source loses its visible
    // copy. That is the rule at workspace-toolbar-config.ts:371 - the destination entry is replaced with a visible
    // copy and the source keeps a hidden one so Add or Remove still lists it.
    await scrollToElement(page, '[data-tool-family="tools"]');
    await openFamilyMenu(page, "critical-check");
    await clickMenuItem(page, "toggle-button", { toolCommand: "tools.schedule", toolFamily: "critical-check" });
    await closeMenus(page);
    assert(!(await buttonVisible(page, "critical-check", "tools.schedule")), "the destination command was still visible before the drag");
    assert(await buttonVisible(page, "tools", "tools.schedule"), "the source command is missing before the drag");
    const toolsBefore = await railSnapshot(page, "tools");
    const criticalBefore = await railSnapshot(page, "critical-check");
    const orderBefore = await railOrder(page);
    const moved = await realDrag(
      page,
      '[data-tool-rail="right"] [data-tool-family="tools"] [data-tool-command-id="tools.schedule"]',
      '[data-tool-rail="right"] [data-tool-family="critical-check"] [data-tool-rail-button]'
    );
    const toolsAfter = await railSnapshot(page, "tools");
    const criticalAfter = await railSnapshot(page, "critical-check");
    const orderAfter = await railOrder(page);
    const describe = () => JSON.stringify({
      ghost: moved?.ghost ?? null,
      grab: moved?.grab ?? null,
      hitFamily: moved?.hitFamily ?? null,
      orderBefore, orderAfter,
      toolsBefore: toolsBefore.buttons, toolsAfter: toolsAfter.buttons,
      criticalBefore: criticalBefore.buttons, criticalAfter: criticalAfter.buttons,
    });
    assert(moved?.grab?.command === "tools.schedule", `the press was not on the Tools schedule button on ${describe()}`);
    assert(moved?.hitFamily === "critical-check", `the drag was released over ${JSON.stringify(moved?.hitFamily)}, not Critical Check`);
    const movedTargetCount = await page.evaluate(`document.querySelectorAll('[data-tool-rail="right"] [data-tool-family="critical-check"] [data-tool-command-id="tools.schedule"]').length`);
    // The checklist is only worth opening when the rail disagrees with it, so a green run leaves no menu behind.
    const checked = movedTargetCount === 1 ? { notNeeded: true } : await checklistChecked(page, "critical-check", "tools.schedule");
    assert(movedTargetCount === 1, `the command appears ${movedTargetCount} times in Critical Check; the checklist reports ${JSON.stringify(checked)} on ${describe()}`);
    assert(!(await buttonVisible(page, "tools", "tools.schedule")), `the command was duplicated in its source family on ${describe()}`);
    await capture(page, "moved-between-families-1366x768-en");
    record("pointer drag moves a button between two toolbar families without duplication", {
      ghost: moved?.ghost ?? null, hitFamily: moved?.hitFamily ?? null, grab: moved?.grab ?? null,
      toolsBefore: toolsBefore.buttons.length, toolsAfter: toolsAfter.buttons.length,
      criticalBefore: criticalBefore.buttons.length, criticalAfter: criticalAfter.buttons.length,
    });

    // Move a command between the left and right rails, against the same hidden-in-the-destination premise.
    await scrollToElement(page, '[data-tool-family="planning"]');
    const railsBefore = await page.evaluate(`({
      from: document.querySelector('[data-tool-family="planning"]')?.closest("[data-tool-rail]")?.dataset.toolRail ?? null,
      to: document.querySelector('[data-tool-family="activity"]')?.closest("[data-tool-rail]")?.dataset.toolRail ?? null,
    })`);
    assert(railsBefore.from && railsBefore.to && railsBefore.from !== railsBefore.to, `the pair is not a cross-rail move: ${JSON.stringify(railsBefore)}`);
    await openFamilyMenu(page, "activity");
    await clickMenuItem(page, "toggle-button", { toolCommand: "planning.add-activity", toolFamily: "activity" });
    await closeMenus(page);
    assert(!(await buttonVisible(page, "activity", "planning.add-activity")), "the destination command was still visible before the drag");
    const crossed = await realDrag(
      page,
      `[data-tool-rail="${railsBefore.from}"] [data-tool-family="planning"] [data-tool-command-id="planning.add-activity"]`,
      `[data-tool-rail="${railsBefore.to}"] [data-tool-family="activity"] [data-tool-rail-button]`
    );
    assert(crossed?.hitFamily === "activity", `the drag was released over ${JSON.stringify(crossed?.hitFamily)}, not Activity`);
    const crossedInto = await page.evaluate(`document.querySelectorAll('[data-tool-rail="${railsBefore.to}"] [data-tool-family="activity"] [data-tool-command-id="planning.add-activity"]').length`);
    assert(crossedInto === 1, `the command appears ${crossedInto} times in Activity (ghost ${JSON.stringify(crossed?.ghost ?? null)}, released over ${JSON.stringify(crossed?.hitFamily ?? null)})`);
    assert(!(await buttonVisible(page, "planning", "planning.add-activity")), "the command stayed on the left rail");
    record("pointer drag moves a command between the left and right rails", {
      from: railsBefore.from, to: railsBefore.to, hitFamily: crossed?.hitFamily,
    });

    // Drag a whole family out of the rail and dock it above the workspace.
    const dockPoint = await page.evaluate(`(() => {
      const primary = document.querySelector(".cp-p6-primary").getBoundingClientRect();
      return { x: primary.left + primary.width / 2, y: primary.top + 18 };
    })()`);
    await dragToPoint(page, '[data-tool-family="print"] [data-tool-family-handle]', dockPoint, { capture: "drag-out-1366x768-en" });
    assert(await page.evaluate(`Boolean(document.querySelector('[data-toolbar-dock] [data-tool-family="print"]'))`), "the toolbar did not dock above the workspace");
    assert(await page.evaluate(`getComputedStyle(document.querySelector("[data-toolbar-dock]")).display !== "none"`), "the dock is not visible after dropping");
    await capture(page, "docked-1366x768-en");
    record("a complete toolbar can be dragged out of the rail and docked above the workspace");

    // Re-dock the floating toolbar back on the right rail.
    const railPoint = await page.evaluate(`(() => {
      const rail = document.querySelector('[data-tool-rail="right"]').getBoundingClientRect();
      return { x: rail.left + rail.width / 2, y: rail.top + rail.height * 0.7 };
    })()`);
    await dragToPoint(page, '[data-toolbar-dock] [data-tool-family="print"] [data-tool-family-handle]', railPoint);
    assert(await page.evaluate(`Boolean(document.querySelector('[data-tool-rail="right"] [data-tool-family="print"]'))`), "the toolbar did not return to the right rail");
    assert(await page.evaluate(`!document.querySelector("[data-toolbar-dock] [data-tool-family]")`), "the dock was not emptied");
    record("a docked toolbar re-docks to a rail and the dock stays recoverable");

    // Reorder whole toolbar rows inside the right rail.
    const railOrderBefore = await page.evaluate(`[...document.querySelectorAll('[data-tool-rail="right"] [data-tool-family]')].map((family) => family.dataset.toolFamily)`);
    await realDrag(page, '[data-tool-family="layout"] [data-tool-family-handle]', '[data-tool-family="edit"]');
    const railOrderAfter = await page.evaluate(`[...document.querySelectorAll('[data-tool-rail="right"] [data-tool-family]')].map((family) => family.dataset.toolFamily)`);
    assert(JSON.stringify(railOrderAfter) !== JSON.stringify(railOrderBefore), "the toolbar row did not move inside the rail");
    assert(JSON.stringify([...railOrderAfter].sort()) === JSON.stringify([...railOrderBefore].sort()), "reordering toolbar rows must not drop a family");
    await capture(page, "family-reordered-1366x768-en");
    record("pointer drag reorders whole toolbar rows inside a rail", { before: railOrderBefore.slice(0, 5), after: railOrderAfter.slice(0, 5) });

    await setViewport(page, 1366, 768);
    // ------------------------------------------------------------- keyboard
    await scrollToElement(page, '[data-tool-family="layout"] [data-tool-command-id="layout.open"]');
    const keyboardBefore = await page.evaluate(`[...document.querySelectorAll('[data-tool-family="layout"] [data-tool-rail-button]')].map((button) => button.dataset.toolCommandId)`);
    const keyboardMoved = await page.evaluate(`(() => {
      const button = document.querySelector('[data-tool-family="layout"] [data-tool-command-id="layout.open"]');
      if (!button) return false;
      button.focus();
      button.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", altKey: true, bubbles: true }));
      return true;
    })()`);
    assert(keyboardMoved, "the layout button could not be focused");
    await sleep(400);
    const keyboardAfter = await page.evaluate(`[...document.querySelectorAll('[data-tool-family="layout"] [data-tool-rail-button]')].map((button) => button.dataset.toolCommandId)`);
    assert(JSON.stringify(keyboardAfter) !== JSON.stringify(keyboardBefore), "Alt+ArrowDown did not reorder the focused button");
    assert(JSON.stringify([...keyboardAfter].sort()) === JSON.stringify([...keyboardBefore].sort()), "keyboard reordering must not drop or duplicate commands");
    record("keyboard Alt+Arrow reorders the focused toolbar button");

    // Reset everything before the persistence and custom-toolbar journeys.
    await closeMenus(page);
    await openCustomize(page);
    await page.evaluate(`document.querySelector('[data-tool-menu-action="reset-all"]').click()`);
    await sleep(600);
    await page.evaluate(`document.querySelector("dialog[data-tool-customize-dialog] [data-tool-customize-close]").click()`);
    await sleep(300);
    assert(await page.evaluate(`document.querySelectorAll('[data-tool-rail="right"] [data-tool-family]').length === ${painted}`), "Reset All did not return the rail to Ch.2's first run");
    record("Reset All Toolbars restores every predefined family and layout");

    // -------------------------------------------------------- custom toolbar
    await closeMenus(page);
    await scrollToElement(page, '[data-tool-rail="right"] [data-tool-rail-menu]');
    await page.realClick('[data-tool-rail="right"] [data-tool-rail-menu]');
    await page.waitFor(`Boolean(document.querySelector(".cp-tool-menu"))`, "rail menu before custom toolbar");
    await clickMenuItem(page, "create-custom");
    await page.waitForSelector("dialog[data-tool-customize-dialog] #cp-tool-custom-name", "custom toolbar name field", 5000);
    await page.evaluate(`(() => {
      const input = document.querySelector("#cp-tool-custom-name");
      input.value = "QA checks";
      input.form.requestSubmit();
      return true;
    })()`);
    await page.waitFor(`Boolean(document.querySelector('[data-toolbar-dock] [data-tool-family^="custom:"]'))`, "created custom toolbar", 5000);
    await sleep(500);
    const customId = await page.evaluate(`document.querySelector('[data-toolbar-dock] [data-tool-family]')?.dataset.toolFamily ?? null`);
    assert(customId?.startsWith("custom:"), `custom toolbar id is ${customId}`);
    // Its Add or Remove menu opens with every registered command.
    await page.waitFor(`Boolean(document.querySelector('.cp-tool-menu[data-tool-menu="add-remove"]'))`, "custom toolbar Add or Remove menu", 5000);
    const customCommands = await page.evaluate(`[...document.querySelectorAll('.cp-tool-menu [data-tool-command]')].map((item) => item.dataset.toolCommand)`);
    assert(customCommands.length > 20, `custom toolbar lists only ${customCommands.length} commands`);
    await page.evaluate(`document.querySelector('.cp-tool-menu [data-tool-command="layout.open"]').click()`);
    await sleep(300);
    await page.evaluate(`document.querySelector('.cp-tool-menu [data-tool-command="print.print"]').click()`);
    await sleep(400);
    await closeMenus(page);
    assert(await buttonVisible(page, customId, "layout.open"), "custom toolbar did not keep the selected command");
    await capture(page, "custom-toolbar-1366x768-en");
    record("a custom toolbar is created by name and accepts commands from the shared registry", { customId, commands: customCommands.length });

    // Rename through the rail customization menu (native prompt is answered by
    // the test so the real rename action runs unchanged).
    await page.evaluate(`window.prompt = () => "Renamed checks"`);
    await closeMenus(page);
    await scrollToElement(page, '[data-tool-rail="right"] [data-tool-rail-menu]');
    await page.realClick('[data-tool-rail="right"] [data-tool-rail-menu]');
    await page.waitFor(`Boolean(document.querySelector(".cp-tool-menu"))`, "rail menu before rename", 4000);
    await page.evaluate(`(() => {
      const menu = document.querySelector(".cp-tool-menu");
      const rename = [...menu.querySelectorAll('[data-tool-menu-action="rename-custom"]')].find((item) => item.dataset.toolFamily === ${JSON.stringify(customId)});
      if (!rename) return false;
      rename.click();
      return true;
    })()`);
    await sleep(800);
    const renamed = await page.evaluate(`document.querySelector('[data-toolbar-dock] [data-tool-family="${customId}"] .cp-tool-family-name')?.textContent ?? null`);
    assert(renamed === "Renamed checks", `custom toolbar name is ${renamed}`);
    record("a custom toolbar can be renamed", { name: renamed });

    // ---------------------------------------------------------- persistence
    const expected = await page.evaluate(`(() => {
      const dock = document.querySelector('[data-toolbar-dock] [data-tool-family]');
      const nav = document.querySelector('[data-tool-rail="left"]');
      return {
        customId: dock?.dataset.toolFamily ?? null,
        customName: dock?.querySelector(".cp-tool-family-name")?.textContent ?? null,
        customButtons: [...(dock?.querySelectorAll("[data-tool-rail-button]") ?? [])].map((button) => button.dataset.toolCommandId),
        leftFamilies: [...document.querySelectorAll('[data-tool-rail="left"] [data-tool-family]')].map((family) => family.dataset.toolFamily),
        rightCount: document.querySelectorAll('[data-tool-rail="right"] [data-tool-family]').length,
        navWidth: nav?.getBoundingClientRect().width ?? 0,
      };
    })()`);
    await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload with custom toolbar");
    await sleep(1200);
    const afterReload = await page.evaluate(`(() => {
      const dock = document.querySelector('[data-toolbar-dock] [data-tool-family]');
      return {
        customId: dock?.dataset.toolFamily ?? null,
        customName: dock?.querySelector(".cp-tool-family-name")?.textContent ?? null,
        customButtons: [...(dock?.querySelectorAll("[data-tool-rail-button]") ?? [])].map((button) => button.dataset.toolCommandId),
        leftFamilies: [...document.querySelectorAll('[data-tool-rail="left"] [data-tool-family]')].map((family) => family.dataset.toolFamily),
        rightCount: document.querySelectorAll('[data-tool-rail="right"] [data-tool-family]').length,
      };
    })()`);
    assert(afterReload.customId === expected.customId, "the custom toolbar did not survive reload");
    assert(afterReload.customName === expected.customName, "the custom toolbar name did not survive reload");
    assert(JSON.stringify(afterReload.customButtons) === JSON.stringify(expected.customButtons), "custom toolbar buttons did not survive reload");
    assert(afterReload.rightCount === expected.rightCount, "right-rail family count changed after reload");
    assert(JSON.stringify(afterReload.leftFamilies) === JSON.stringify(expected.leftFamilies), "left rail arrangement changed after reload");
    await capture(page, "after-reload-1366x768-en");
    record("every toolbar customization survives a full reload", { expected, afterReload });
    // ------------------------------------------------------------------ reset vs custom
    //
    // Help p.18 (pages.txt:2293-2295) draws the line the reset has to honour: "When you
    // reset toolbars, only P6 Professional toolbars are reset, not custom ones." The
    // reset-all record above proves the predefined half; this one takes the custom half,
    // driven entirely through the Customize dialog that ships both rows - the per-family
    // Show toolbar checkbox (workspace-toolbar-view.ts:757) and Reset All Toolbars (:794).
    // The toolbar is hidden first, everything is reset, the dialog is read again, and only
    // then is the toolbar shown, because the dock is where a custom toolbar's own buttons
    // can actually be counted. Every state claim is taken from a fresh query: the checkbox
    // row is rebuilt by renderCustomizeDialog on each apply, so a handle kept across a
    // click would report the value it had before the click.
    const dockCustom = '[data-toolbar-dock] [data-tool-family^="custom:"]';
    const toggleSel = `dialog[data-tool-customize-dialog] [data-tool-menu-action="toggle-family"][data-tool-family="${customId}"]`;
    const heldButtons = () => page.evaluate(`(() => {
      const family = document.querySelector('[data-toolbar-dock] [data-tool-family^="custom:"]');
      if (!family) return null;
      return [...family.querySelectorAll("[data-tool-rail-button]")].map((button) => button.dataset.toolCommandId);
    })()`);
    const checkCustom = () => page.evaluate(`(() => document.querySelector(${JSON.stringify(toggleSel)})?.getAttribute("aria-checked") ?? null)()`);
    const toggleCustom = () => page.evaluate(`(() => {
      const row = document.querySelector(${JSON.stringify(toggleSel)});
      if (!row) return false;
      row.click();
      return true;
    })()`);
    const heldBefore = await heldButtons();
    assert(JSON.stringify(heldBefore) === JSON.stringify(expected.customButtons), `the custom toolbar lost buttons before the reset: ${JSON.stringify(heldBefore)}`);
    await closeMenus(page);
    await openCustomize(page);
    assert(await toggleCustom(), "the Customize dialog offers no Show toolbar row for the custom toolbar");
    await sleep(500);
    assert(await checkCustom() === "false", "the dialog does not report the custom toolbar as hidden");
    assert(await page.evaluate(`document.querySelector('${dockCustom}') === null`), "hiding the custom toolbar left it on the dock");
    await page.evaluate(`document.querySelector('dialog[data-tool-customize-dialog] [data-tool-menu-action="reset-all"]').click()`);
    await sleep(700);
    const rightAfterReset = await page.evaluate(`document.querySelectorAll('[data-tool-rail="right"] [data-tool-family]').length`);
    const stayedHidden = await page.evaluate(`(() => {
      const dock = document.querySelector('${dockCustom}');
      const row = document.querySelector(${JSON.stringify(toggleSel)});
      return { onDock: Boolean(dock), checked: row?.getAttribute("aria-checked") ?? null };
    })()`);
    assert(await toggleCustom(), "the Show toolbar row stopped answering for the custom toolbar after Reset All");
    await sleep(600);
    const heldAfter = await heldButtons();
    await page.evaluate(`document.querySelector('dialog[data-tool-customize-dialog] [data-tool-customize-close]').click()`);
    await sleep(300);
    // Three claims, one per clause of Help's sentence: the predefined families came back,
    // the reset left the custom toolbar's own content alone, and the hidden state - the
    // user's choice rather than a P6 Professional setting - survived with it.
    assert(rightAfterReset === painted, `Reset All did not return the rail to Ch.2's first run of ${painted} right families: ${rightAfterReset}`);
    assert(stayedHidden.checked === "false" && !stayedHidden.onDock, `Reset All displayed a hidden custom toolbar: ${JSON.stringify(stayedHidden)}`);
    assert(JSON.stringify(heldAfter) === JSON.stringify(heldBefore), `Reset All changed what the custom toolbar holds: ${JSON.stringify({ heldBefore, heldAfter })}`);
    record("Reset All Toolbars restores the predefined toolbars and leaves a hidden custom toolbar alone", {
      heldBefore,
      heldAfter,
      rightAfterReset,
      stayedHidden,
    });

    // CB-62b: the same reset took the five Ch.2 toolbars off the rail again, which is the second half of "factory
    // defaults". Showing them a second time proves the path is repeatable, then the walk continues on eighteen.
    await showHiddenFamilies(page, FIRST_RUN_HIDDEN);
    const repainted = await page.evaluate(`document.querySelectorAll('[data-tool-rail="right"] [data-tool-family]').length`);
    assert(repainted === 18, `the five toolbars did not come back after Reset All: ${repainted}`);
    record("Reset All returns the five Ch.2 toolbars to absent and Customize Toolbars shows them again", { rightAfterReset, repainted });

    // Delete the custom toolbar from the rail context menu.
    await scrollToElement(page, '[data-tool-rail="right"] [data-tool-rail-menu]');
    await page.realClick('[data-tool-rail="right"] [data-tool-rail-menu]');
    await page.waitFor(`Boolean(document.querySelector(".cp-tool-menu"))`, "rail menu before delete", 4000);
    const deleted = await page.evaluate(`(() => {
      const menu = document.querySelector(".cp-tool-menu");
      const target = [...menu.querySelectorAll('[data-tool-menu-action="delete-custom"]')].find((item) => item.dataset.toolFamily === ${JSON.stringify(customId)});
      if (!target) return false;
      target.click();
      return true;
    })()`);
    assert(deleted, "the rail menu does not offer Delete Custom Toolbar");
    await sleep(600);
    assert(await page.evaluate(`!document.querySelector('[data-toolbar-dock] [data-tool-family^="custom:"]')`), "the custom toolbar was not deleted");
    await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload after custom toolbar delete");
    await sleep(1000);
    assert(await page.evaluate(`!document.querySelector('[data-toolbar-dock] [data-tool-family^="custom:"]')`), "the deleted custom toolbar returned after reload");
    record("a custom toolbar can be deleted and stays deleted after reload", { customId });

    // ------------------------------------------------------- user isolation
    await logout(page);
    await login(page, "planner");
    await setLanguage(page, "en");
    const plannerState = await page.evaluate(`(() => ({
      customInDock: Boolean(document.querySelector('[data-toolbar-dock] [data-tool-family^="custom:"]')),
      rightCount: document.querySelectorAll('[data-tool-rail="right"] [data-tool-family]').length,
      printVisible: Boolean(document.querySelector('[data-tool-family="print"]')),
    }))()`);
    assert(!plannerState.customInDock, "another user inherited a custom toolbar");
    assert(plannerState.printVisible, "another user did not receive the default toolbars");
    // CB-62b: a second user gets Chapter 2's own first run, not the first user's shown rail - per-user isolation
    // covers the five toolbars Help hides as much as it covers custom toolbars.
    assert(plannerState.rightCount === painted, `another user sees ${plannerState.rightCount} right families, expected Ch.2's first run of ${painted}`);
    record("toolbar configuration is isolated per user", plannerState);

    // Viewer permission restrictions.
    await logout(page);
    await login(page, "viewer");
    await setLanguage(page, "en");
    // CB-62b: the viewer's rail starts at Ch.2's first run, which leaves the Administrator toolbar off screen, so
    // the witness shows it the way Help's own chapter describes before it can open the family's menu.
    await showHiddenFamilies(page, ["administrator"]);
    await openFamilyMenu(page, "administrator");
    const viewerAdmin = await page.evaluate(`(() => {
      const item = document.querySelector('.cp-tool-menu [data-tool-command="admin.permissions"]');
      return item ? { disabled: item.disabled, aria: item.getAttribute("aria-disabled") } : null;
    })()`);
    assert(viewerAdmin?.disabled === true, "a viewer can use an administrator-only command from Add or Remove");
    await closeMenus(page);
    const viewerButton = await page.evaluate(`(() => {
      const button = document.querySelector('[data-tool-family="administrator"] [data-tool-command-id="admin.permissions"]');
      return button ? { ariaDisabled: button.getAttribute("aria-disabled"), hasTarget: button.hasAttribute("data-desktop-window") || button.hasAttribute("data-desktop-command") } : null;
    })()`);
    assert(viewerButton?.ariaDisabled === "true", "the administrator button is not marked disabled for a viewer");
    assert(viewerButton?.hasTarget === false, "a disabled administrator button keeps an executable target");
    record("permissions disable administrator commands in the menu and on the rail", { viewerAdmin, viewerButton });

    // ---------------------------------------- chapter 2: commands reach real surfaces
    // The Chapter 2 toolbar audit (docs/qa/CUBI_V26_TOOLBAR_PARITY_2026-12-02.md) found two
    // rail commands disabled with a reason the product contradicts:
    //   * project.baselines said "Baseline management is not available in this workspace
    //     yet" while the Cost page lists stored baselines and captures a new one through
    //     POST /p6/baselines/capture (apps/web/src/workspace-cost.ts).
    //   * enterprise.security said the same while the Administration page renders the
    //     Permission Matrix from the policy the API enforces.
    // Both are re-wired to those canonical surfaces; the checks below are runtime evidence,
    // not code review, and they keep the fix from regressing into a decorative button.
    await logout(page);
    await login(page, "admin");
    await setLanguage(page, "en");
    // A rail icon that names a window must activate it. The rails render outside
    // the desktop host, so this only works if the workspace view delegates
    // [data-desktop-window] and main.ts routes it to activateWindow; the earlier
    // Chapter 2 sweep found the attribute rendered but no router reading it.
    const navButton = await page.evaluate(`(() => {
      const button = document.querySelector('[data-tool-family="navigation"] [data-tool-command-id="nav.resources"]');
      return button ? { disabled: button.getAttribute("data-tool-disabled") === "true", window: button.dataset.desktopWindow ?? null } : null;
    })()`);
    assert(navButton?.window === "resources", `the Resources rail icon targets ${navButton?.window}`);
    await scrollToElement(page, '[data-tool-family="navigation"] [data-tool-command-id="nav.resources"]');
    await page.realClick('[data-tool-family="navigation"] [data-tool-command-id="nav.resources"]');
    await page.waitFor(
      `document.querySelector(".cp-p6-workspace")?.dataset.activeMenu === "resources"`,
      "the Resources rail icon activates the Resources window",
      12000,
    );
    // The register page mounts itself from the resource API; the mount flag is
    // the product's own "this window is live" marker, so the check waits for it
    // instead of for a row count that depends on the project's data volume.
    const resourcesWindow = await page.waitFor(`(() => {
      const panel = document.querySelector("[data-resources-page]");
      if (panel?.dataset.resourcesMounted !== "true") return null;
      return {
        mounted: true,
        rows: panel.querySelectorAll("[data-resource-id]").length,
        actions: panel.querySelectorAll("[data-resource-action]").length,
      };
    })()`, "the Resources window mounts its register page", 20000);
    assert(resourcesWindow.actions > 0, "the Resources window mounted without its register controls");
    await capture(page, "rails-navigation-window");
    record("a rail icon that names a window activates that window", { window: "resources", ...resourcesWindow });
    await scrollToElement(page, '[data-tool-family="navigation"] [data-tool-command-id="nav.activities"]');
    await page.realClick('[data-tool-family="navigation"] [data-tool-command-id="nav.activities"]');
    await page.waitFor(`document.querySelector(".cp-p6-workspace")?.dataset.activeMenu === "schedule"`, "the Activities rail icon returns to the Activities window", 12000);

    const baselineButton = await page.evaluate(`(() => {
      const button = document.querySelector('[data-tool-family="project-tools"] [data-tool-command-id="project.baselines"]');
      if (!button) return null;
      return {
        disabled: button.getAttribute("data-tool-disabled") === "true",
        window: button.dataset.desktopWindow ?? null,
        title: button.getAttribute("title"),
      };
    })()`);
    assert(baselineButton, "Help's Baselines command is missing from the Project Tools rail");
    assert(baselineButton.disabled === false, `the Baselines rail button is still disabled: ${baselineButton.title}`);
    assert(baselineButton.window === "cost", `the Baselines rail button targets ${baselineButton.window}, not the canonical Cost page`);
    await scrollToElement(page, '[data-tool-family="project-tools"] [data-tool-command-id="project.baselines"]');
    await page.realClick('[data-tool-family="project-tools"] [data-tool-command-id="project.baselines"]');
    await page.waitFor(`document.querySelector(".cp-p6-workspace")?.dataset.activeMenu === "cost"`, "Baselines activates the Cost window", 12000);
    await page.waitFor(`Boolean(document.querySelector("[data-cost-capture-action]"))`, "the Cost page exposes its baseline capture control", 10000);
    const baselineSurface = await page.evaluate(`(() => {
      const capture = document.querySelector('[data-cost-capture-action="new"]');
      const section = document.querySelector('[data-cost-section="earned-value"]');
      return {
        hasSection: Boolean(section),
        captureLabel: capture ? capture.textContent.trim() : null,
        baselineReadModel: Boolean(section?.querySelector("[data-cost-evm-form]")),
      };
    })()`);
    assert(baselineSurface.hasSection, "the Cost window renders no baseline section");
    assert(baselineSurface.captureLabel, "a writer on the Cost window gets no Capture baseline control");
    await capture(page, "rails-baseline-command");
    record("the Baselines rail command reaches the stored-baseline and capture surface", baselineSurface);

    // CB-62b: this writer also starts at Ch.2's first run. All five toolbars are shown here because the RTL and
    // viewport walks below count eighteen right families, the shape the ledger and matrix cite.
    await showHiddenFamilies(page, FIRST_RUN_HIDDEN);
    // CB-62c: showing the toolbar is only half of Ch.2's first run. Help's per-button column says the Security
    // Profiles icon is not displayed by default either (pages.txt:4116, Action Toolbar section), so it has to come
    // back through that toolbar's own checklist before this walk may click it - and the route it took is recorded.
    const securityRoute = await revealRailIcon(page, "administrator", "enterprise.security");
    record("an icon Help hides per button returns through its toolbar's Add or Remove checklist", {
      command: "enterprise.security", toolbar: "administrator", route: securityRoute, help: { page: 46, line: 4116 },
    });
    // CB-62c: this icon reached the rail through its toolbar's checklist, so the rail was re-rendered one step
    // before the walk clicks it. Click it the way the checklist is clicked - the icon itself scrolled, and a click
    // refused while something else is the element at its centre - and read the tab with the window's own states
    // recorded, because the Administration strip is absent while its reads are in flight (workspace-administration.ts
    // :7465) and a blind timeout cannot tell a slow preview from a command that landed on the wrong tab.
    const securityButton = '[data-tool-family="administrator"] [data-tool-command-id="enterprise.security"]';
    const beforeClick = await page.evaluate(`(() => {
      const element = document.querySelector(${JSON.stringify(securityButton)});
      if (!element) return { found: false };
      element.scrollIntoView({ block: "center", inline: "nearest" });
      const rect = element.getBoundingClientRect();
      const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
      return {
        found: true, ariaDisabled: element.getAttribute("aria-disabled"), target: element.dataset.toolTarget ?? null,
        rect: [Math.round(rect.left), Math.round(rect.top), Math.round(rect.width), Math.round(rect.height)],
        hit: hit ? hit.tagName.toLowerCase() + "[" + (hit.dataset.toolCommandId ?? hit.dataset.toolFamily ?? hit.className?.toString().slice(0, 28) ?? "") + "]" : null,
        isSelf: Boolean(hit) && (hit === element || element.contains(hit)),
        activeMenu: document.querySelector(".cp-p6-workspace")?.dataset.activeMenu ?? null,
      };
    })()`);
    await sleep(250);
    assert(beforeClick.found, "the revealed Security Profiles icon is not on the document to click");
    assert(beforeClick.isSelf, `the Security Profiles icon is not the element at its own centre on ${describe()} :: ${JSON.stringify(beforeClick)}`);
    assert(beforeClick.activeMenu !== "administration", "the Administration window was already active before the click, so this step would prove nothing");
    await page.realClick(securityButton);
    await page.waitFor(`document.querySelector(".cp-p6-workspace")?.dataset.activeMenu === "administration"`, "Security Profiles opens Administration", 12000);
    const adminTrace = [];
    let matrixSurface = null;
    const matrixStarted = Date.now();
    for (let poll = 0; poll < 96 && !matrixSurface; poll += 1) {
      const seen = await page.evaluate(`(() => {
        const host = document.querySelector("[data-administration-page]");
        return {
          tabs: [...document.querySelectorAll("[data-admin-tab]")].map((tab) => tab.dataset.adminTab + ":" + tab.getAttribute("aria-selected")),
          mirror: host?.dataset.adminTab ?? null,
          reading: Boolean(host?.querySelector(".cp-calendar-empty[role=status]")),
          alarm: host?.querySelector(".cp-calendar-empty[role=alert]")?.textContent?.trim() ?? null,
        };
      })()`);
      if (!adminTrace.length || JSON.stringify(adminTrace[adminTrace.length - 1]) !== JSON.stringify(seen)) adminTrace.push(seen);
      if (seen.tabs.some((tab) => tab === "matrix:true")) {
        matrixSurface = {
          selected: true, table: await page.evaluate(`Boolean(document.querySelector("[data-admin-matrix]"))`),
          ms: Date.now() - matrixStarted, states: adminTrace.length,
        };
      } else {
        await sleep(250);
      }
    }
    assert(matrixSurface?.selected === true, `Security Profiles did not land on the Permission Matrix tab; the window showed ${JSON.stringify(adminTrace)}`);
    assert(matrixSurface?.table === true, `the Permission Matrix tab shows no generated matrix table on ${JSON.stringify(adminTrace)}`);
    await capture(page, "rails-security-matrix");
    record("the Security Profiles rail command opens the permission matrix it documents", matrixSurface);

    // --------------------------------------------------------------- RTL/fa
    await setLanguage(page, "fa");
    measure = await railsMeasure(page);
    assert(measure.dir === "rtl", `Persian workspace direction is ${measure.dir}`);
    assert(measure.right.families.length === 18, "the right rail loses families in RTL");
    assert(!measure.pageOverflow, "RTL workspace overflows horizontally");
    await scrollToElement(page, '[data-tool-family="schedule"]');
    await page.realClick('[data-tool-family="schedule"] [data-tool-add-remove]');
    await page.waitFor(`Boolean(document.querySelector(".cp-tool-menu"))`, "RTL Add or Remove menu", 4000);
    assert(await page.evaluate(`document.querySelector(".cp-tool-menu").getAttribute("dir") === "rtl"`), "the toolbar menu does not mirror in RTL");
    const menuInside = await page.evaluate(`(() => {
      const rect = document.querySelector(".cp-tool-menu").getBoundingClientRect();
      return rect.left >= -1 && rect.right <= window.innerWidth + 1 && rect.top >= -1 && rect.bottom <= window.innerHeight + 1;
    })()`);
    assert(menuInside, "the RTL toolbar menu escapes the viewport");
    await capture(page, "rails-1366x768-fa");
    await closeMenus(page);
    record("Persian RTL mirrors the rail controls and keeps every menu inside the viewport");

    // ---------------------------------------------------------- viewports
    for (const [width, height] of [[1280, 720], [1366, 768], [1920, 1080]]) {
      await setViewport(page, width, height);
      await page.waitFor(`window.innerWidth === ${width}`, `${width} viewport`);
      const cell = await railsMeasure(page);
      assert(cell.right.families.length === 18, `${width}x${height}: right rail has ${cell.right.families.length} families`);
      assert(cell.left.families.length === 6, `${width}x${height}: left rail has ${cell.left.families.length} families`);
      assert(!cell.pageOverflow, `${width}x${height}: page overflows horizontally`);
      assert(cell.right.rect.width >= 30, `${width}x${height}: right rail is ${cell.right.rect.width}px wide`);
      assert(cell.left.rect.width >= 34, `${width}x${height}: left rail is ${cell.left.rect.width}px wide`);
      await capture(page, `rails-${width}x${height}-fa`);
    }
    record("both rails keep all families with no page overflow at 1280x720, 1366x768 and 1920x1080");

    // Return to English for the final reload proof.
    await setViewport(page, 1366, 768);
    await setLanguage(page, "en");
    await capture(page, "final-rails-1366x768-en");

    // CB-43 layer 1. Help's Ch.2 Tools toolbar table (engineering-v26 pages.txt:5916-5926, whose page footer sits at
    // :5969 = printed p.77 of 93) lists a Store Period Performance button reading "Opens the Store Period Performance
    // dialog box." The command, its Alt-T, O chord (pages.txt:2183, bound at workspace-desktop-shell.ts:1006) and the
    // Tools menu row (:1702) shipped before this unit; the rail button was the missing half. Clicking it has to run the
    // dispatch the menu row runs (apps/web/src/main.ts:4109), which activates the Progress window and parks the caret
    // in the Stored Period Performance section - the DOCUMENTED DIVERGENCE from Help's dialog box, asserted here as
    // observed behaviour rather than described in a comment.
    await scrollToElement(page, '[data-tool-family="tools"] [data-tool-command-id="tools.period-performance"]');
    const periodButton = await page.evaluate(`(() => {
      const button = document.querySelector('[data-tool-family="tools"] [data-tool-command-id="tools.period-performance"]');
      if (!button) return null;
      return {
        command: button.dataset.desktopCommand ?? null,
        disabled: button.getAttribute("data-tool-disabled") === "true",
        title: button.getAttribute("title") ?? "",
        label: button.getAttribute("aria-label") ?? "",
      };
    })()`);
    assert(periodButton, "the Tools rail has no Store Period Performance button");
    assert(periodButton.command === "tools.period-performance", `the rail button dispatches ${periodButton.command}, not the shipped command`);
    assert(periodButton.disabled === false, "the Store Period Performance button is disabled while a project is open");
    assert(periodButton.label === "Store Period Performance", `the button's accessible name is not Help's leaf: ${periodButton.label}`);
    assert(/store period performance/i.test(periodButton.title), `the button carries no tooltip naming the command: ${periodButton.title}`);
    await page.evaluate(`(() => {
      window.__cb43FocusLog = [];
      const note = (type) => {
        const active = document.activeElement;
        window.__cb43FocusLog.push({
          type,
          at: Math.round(performance.now()),
          tag: active?.tagName?.toLowerCase() ?? null,
          name: active?.getAttribute?.("name") ?? null,
          inPeriod: Boolean(active?.closest?.("[data-progress-period-actuals]")),
        });
      };
      document.addEventListener("focusin", () => note("focusin"), true);
      document.addEventListener("focusout", () => note("focusout"), true);
    })()`);
    await page.realClick('[data-tool-family="tools"] [data-tool-command-id="tools.period-performance"]');
    await page.waitFor(
      `document.querySelector(".cp-p6-workspace")?.dataset.activeMenu === "progress"`,
      "the Store Period Performance button activates the Progress window",
      12000,
    );
    const periodSection = await page.waitFor(`(() => {
      const section = document.querySelector("[data-progress-period-actuals]");
      if (!section) return null;
      return { controls: section.querySelectorAll("select, input, button").length };
    })()`, "the Progress window renders the Stored Period Performance section", 20000);
    assert(periodSection.controls > 0, "the Stored Period Performance section mounted without any control to focus");
    // focusWhenReady (main.ts:1101) retries every 25ms after the render that consumed the pending selector, so the
    // caret legitimately arrives after the section does. Wait for it, then wait again so a repaint that drops it
    // cannot pass as a park. The focusin/focusout log distinguishes "never reached" from "reached, then lost".
    const focusSample = () => page.evaluate(`(() => {
      const section = document.querySelector("[data-progress-period-actuals]");
      const describe = (node) => node && node.tagName ? {
        tag: node.tagName.toLowerCase(),
        name: node.getAttribute("name") ?? null,
        command: node.getAttribute("data-desktop-command") ?? null,
        disabled: node.disabled === true,
        inPeriodSection: Boolean(section && section.contains(node)),
        painted: node.getClientRects().length > 0,
      } : null;
      return {
        focusedInside: Boolean(section && document.activeElement && section.contains(document.activeElement)),
        active: describe(document.activeElement),
        firstControl: describe(section?.querySelector("select, input, button") ?? null),
      };
    })()`);
    let focusArrived = null;
    const focusDeadline = Date.now() + 6000;
    while (Date.now() < focusDeadline) {
      focusArrived = await focusSample();
      if (focusArrived.focusedInside) break;
      await sleep(200);
    }
    const focusLog = await page.evaluate(`window.__cb43FocusLog ?? []`);
    assert(focusArrived.focusedInside, `the command activated the window but never parked the caret in the period form (main.ts:4116): ${JSON.stringify({ sample: focusArrived, events: focusLog.slice(-12) })}`);
    await sleep(1500);
    const focusSettled = await focusSample();
    const focusLogSettled = await page.evaluate(`window.__cb43FocusLog ?? []`);
    assert(focusSettled.focusedInside, `the caret reached the period form and the window repaint dropped it: ${JSON.stringify({ sample: focusSettled, events: focusLogSettled.slice(-12) })}`);
    await capture(page, "cb43-store-period-performance-button");
    record("the Tools rail's Store Period Performance button activates the shipped period command", {
      command: periodButton.command,
      activeMenu: "progress",
      ...periodSection,
      focusedInside: focusSettled.focusedInside,
      focusedOn: focusSettled.active,
      firstControl: focusSettled.firstControl,
      focusEvents: focusLogSettled.map((event) => `${event.type} ${event.at}ms ${event.tag ?? "-"}${event.name ? `[${event.name}]` : ""}${event.inPeriod ? " in-period" : ""}`).slice(-12),
    });
    // Leave the workspace on Activities, the window the sections around this one expect.
    await scrollToElement(page, '[data-tool-family="navigation"] [data-tool-command-id="nav.activities"]');
    await page.realClick('[data-tool-family="navigation"] [data-tool-command-id="nav.activities"]');
    await page.waitFor(
      `document.querySelector(".cp-p6-workspace")?.dataset.activeMenu === "schedule"`,
      "returning to Activities after the Store Period Performance check",
      12000,
    );

    // ---------------------------------------- CB-61: Help p.50's icon customization, for real
    //
    // "Customize a toolbar icon" (pages.txt:2485-2518) renames an icon, begins a group in front of it and
    // picks its style. Until now every one of those claims sat in `workspace-toolbar-rails.test.ts` only;
    // the rail menu is now driven in the browser, and the family is reset at the end so the artifact leaves
    // the workspace as it found it.
    await setViewport(page, 1366, 1400);
    await scrollToElement(page, '[data-tool-family="layout"] [data-tool-command-id="layout.columns"]');
    await rightClick(page, '[data-tool-family="layout"] [data-tool-command-id="layout.columns"]');
    const iconSurface = await page.evaluate(`(() => {
      const menu = document.querySelector('.cp-tool-menu[data-tool-menu="button"]');
      if (!menu) return null;
      const row = (action, style) => [...menu.querySelectorAll('[data-tool-menu-action="' + action + '"]')]
        .find((item) => !style || item.dataset.toolStyle === style);
      const input = menu.querySelector("[data-tool-rename-input]");
      return {
        menuKind: menu.dataset.toolMenu,
        renameInput: Boolean(input),
        maxLength: input?.getAttribute("maxlength") ?? null,
        currentName: input?.value ?? null,
        styles: ["icon", "text", "both"].map((style) => Boolean(row("style-family", style))),
        groupRow: row("toggle-separator")?.getAttribute("aria-checked") ?? null,
        resetRename: Boolean(row("reset-rename")),
      };
    })()`);
    assert(iconSurface?.menuKind === "button", `the icon menu did not open: ${JSON.stringify(iconSurface)}`);
    assert(iconSurface.renameInput && iconSurface.maxLength === "80", `the Name field is missing or unbounded: ${JSON.stringify(iconSurface)}`);
    assert(iconSurface.styles.every(Boolean) && iconSurface.groupRow === "false" && iconSurface.resetRename, `the icon menu is incomplete: ${JSON.stringify(iconSurface)}`);

    const railName = () => page.evaluate(`document.querySelector('[data-tool-family="layout"] [data-tool-command-id="layout.columns"]')?.getAttribute("aria-label") ?? null`);
    // CB-63 takes a second icon's paint too, so the reader is parameterised; the default keeps every
    // earlier call reading the witnessed Columns button.
    const railPaint = (commandId = "layout.columns") => page.evaluate(`(() => {
      const button = document.querySelector('[data-tool-family="layout"] [data-tool-command-id="${commandId}"]');
      if (!button) return null;
      const family = button.closest("[data-tool-family]");
      return {
        style: button.dataset.toolStyle ?? null,
        labelShown: Boolean(button.querySelector(".cp-tool-label")),
        grip: Boolean(button.querySelector("[data-tool-grip]")),
        separators: [...family.querySelectorAll(".cp-tool-separator")].length,
        order: [...family.querySelectorAll("[data-tool-rail-button]")].map((item) => item.dataset.toolCommandId),
      };
    })()`);
    const beforePaint = await railPaint();
    assert(beforePaint && beforePaint.grip && beforePaint.separators >= 0, "the layout rail is not rendering the witnessed button");
    // CB-61 kept its diagnosis short now that the cause is named. Four runs (51065409183, 51067752697,
    // 51076587924, 51079893608) and then 51092705228 reported the same pair of facts: the rename is written to
    // storage, and the painted label never moves. Run 51092705228 added the missing half - the storage write
    // lands 53ms before a row-and-details patch, with no page error, and the rail node still carries this
    // stamp - which is the incremental branch in src/workspace-view.ts: a render that carries a selection
    // change rebuilds the rows and the details pane and never rebuilds a rail. The guard and its two unit
    // rows are in workspace-toolbar-rails.test.ts; what is left here is the stamp, so a stale paint is named
    // as the same node the harness read rather than a duplicate of it.
    await page.evaluate(`(() => {
      const witnessed = document.querySelector('[data-tool-family="layout"] [data-tool-command-id="layout.columns"]');
      if (witnessed) witnessed.__cb61 = "pre";
      return true;
    })()`);

    await scrollToElement(page, '.cp-tool-menu[data-tool-menu="button"] [data-tool-focus-key="rename-apply"]');
    await page.evaluate(`(() => {
      const input = document.querySelector('.cp-tool-menu[data-tool-menu="button"] [data-tool-rename-input]');
      input.value = "Witnessed Columns";
      return true;
    })()`);
    // Help p.50's own gesture: type the name, then press Apply. realClick is a trusted CDP click, which is what
    // a type=submit button needs for its activation behaviour - neither element.click() nor form.requestSubmit()
    // reached renameButton: runs 51063788131 and 51065409183 both left the rail label at "Columns" with no page
    // exception and no console error, so the menu's submit listener (workspace-toolbar-view.ts:572) bailed.
    await page.realClick('.cp-tool-menu[data-tool-menu="button"] [data-tool-focus-key="rename-apply"]');
    await sleep(600);
    let railLabelNow = await railName();
    let stalled = null;
    if (railLabelNow !== "Witnessed Columns") {
      // Run 51065409183 and 51067752697 both said the same thing: the typed name reaches storage
      // (storedLabel) and the menu's own focus lands on rename-apply, so renameButton ran, while the
      // rail button still carried the registry label. The remaining split is between a repaint that
      // waits for the popover to go away and a second copy of the button answering the query, so the
      // probe now counts the copies and names the menu's mount instead of only saying it is open.
      stalled = await page.evaluate(`(() => {
        const menu = document.querySelector('.cp-tool-menu[data-tool-menu="button"]');
        const first = document.querySelector('[data-tool-family="layout"] [data-tool-command-id="layout.columns"]');
        const docs = Object.keys(localStorage).filter((key) => /toolbar/i.test(key)).map((key) => {
          try { return JSON.parse(localStorage.getItem(key) ?? "null"); } catch { return null; }
        });
        const stored = docs.find((doc) => doc && doc.workspaces);
        const workspace = stored ? Object.values(stored.workspaces)[0] : null;
        const layouts = (workspace?.families ?? []).filter((family) => family.id === "layout");
        return {
          menuStillOpen: Boolean(menu),
          inputValue: menu?.querySelector("[data-tool-rename-input]")?.value ?? null,
          storedColumnLabels: layouts.map((family) => family.buttons?.find((item) => item.id === "layout.columns")?.label ?? null),
          firstLabel: first?.getAttribute("aria-label") ?? null,
          firstIsRailButton: first?.hasAttribute("data-tool-rail-button") ?? null,
          firstIsStampedNode: first?.__cb61 === "pre",
          // Every copy of the button in the document, with the surface it belongs to, so a stale duplicate
          // ahead of the rail in document order cannot be mistaken for the rail itself.
          copies: [...document.querySelectorAll('[data-tool-command-id="layout.columns"]')].map((el) => ({
            railButton: el.hasAttribute("data-tool-rail-button"),
            rail: el.closest("[data-tool-rail]")?.getAttribute("data-tool-rail") ?? null,
            dialog: Boolean(el.closest("dialog")),
            menu: Boolean(el.closest(".cp-tool-menu")),
            host: el.closest("[data-desktop-host]") ? "desktop" : el.closest("#workspace") ? "workspace" : "other",
            label: el.getAttribute("aria-label"),
            stamped: el.__cb61 === "pre",
          })),
          familyCopies: document.querySelectorAll('[data-tool-family="layout"]').length,
          dialogs: document.querySelectorAll("dialog").length,
          openDialogs: document.querySelectorAll("dialog[open]").length,
          rails: document.querySelectorAll("[data-tool-rail]").length,
        };
      })()`);
      // Help p.50's own gesture is: type the name, press Apply, leave the menu. The rename is claimed
      // from the rail once the popover is dismissed, which is also when a paint deferred behind an
      // open menu would land; the record below keeps which of the two reads first showed it.
      await closeMenus(page);
      await sleep(450);
      railLabelNow = await railName();
      assert(railLabelNow === "Witnessed Columns", `the rename did not reach the rail: ${railLabelNow} ${JSON.stringify(stalled)}`);
    }
    record("the icon menu's Name field renames the rail button it was opened on", {
      maxLength: iconSurface.maxLength,
      from: iconSurface.currentName,
      // Null means the very first read, taken with the menu still open, already showed the new name.
      neededTheMenuDismissed: Boolean(stalled),
      railCopiesWhileOpen: stalled?.railCopies ?? null,
      storedLabelWhileOpen: stalled?.storedLabel ?? null,
      to: await railName(),
    });

    // Begin a Group in front of the same icon, then a style this toolbar does not already carry, then
    // Help's per-icon reset.
    await openIconMenu(page, "layout.columns");
    await clickMenuItem(page, "toggle-separator", { toolCommand: "layout.columns", toolFamily: "layout" });
    const grouped = await railPaint();
    assert(grouped.separators === beforePaint.separators + 1, `Begin a Group did not add a separator: ${JSON.stringify({ beforePaint, grouped })}`);
    // CB-63b: an untouched icon reports the toolbar default resolved through buttonDisplayStyle, and that
    // default is a property of the served document, not a constant this file may name. Read it from the
    // neighbour's own menu before anything is styled, and derive both applied styles from it.
    await openIconMenu(page, "layout.save");
    const neighbourBefore = await iconMenuStyles(page);
    const styleOrder = ["icon", "text", "both"];
    const iconDefault = neighbourBefore.checked.join();
    assert(neighbourBefore.anchor === "layout.save" && neighbourBefore.scope === "button"
      && neighbourBefore.count === 3 && neighbourBefore.checked.length === 1
      && styleOrder.includes(iconDefault),
      `the neighbour's style rows are not one anchored default: ${JSON.stringify(neighbourBefore)}`);
    assert(beforePaint.style === iconDefault, `Columns does not start on the toolbar default the neighbour reports: ${JSON.stringify({ beforePaint, iconDefault })}`);
    const altStyle = styleOrder.find((style) => style !== iconDefault);
    const otherStyle = styleOrder.find((style) => style !== iconDefault && style !== altStyle);
    await openIconMenu(page, "layout.columns");
    await clickMenuItem(page, "style-family", { toolStyle: altStyle, toolFamily: "layout", toolCommand: "layout.columns" });
    const styled = await railPaint("layout.columns");
    assert(styled.style === altStyle && styled.labelShown === (altStyle !== "icon"), `the ${altStyle} style did not reach the button: ${JSON.stringify({ styled, iconDefault })}`);
    // CB-63: Help's three style rows belong to the icon the menu was opened on (pages.txt:2506-2510), so
    // the icon beside Columns still reports the toolbar default - in its own menu and on the rail - and
    // styling it must not reach back into Columns. This is the granularity CUBI did not have before.
    await openIconMenu(page, "layout.save");
    const neighbourMenu = await iconMenuStyles(page);
    assert(neighbourMenu.anchor === "layout.save", `the style rows do not name the icon the menu was opened on: ${JSON.stringify(neighbourMenu)}`);
    assert(neighbourMenu.scope === "button", `the style rows do not declare the scope Help gives them: ${JSON.stringify(neighbourMenu)}`);
    assert(neighbourMenu.checked.join() === iconDefault, `styling Columns reached the icon beside it: ${JSON.stringify({ iconDefault, neighbourMenu })}`);
    await clickMenuItem(page, "style-family", { toolStyle: otherStyle, toolFamily: "layout", toolCommand: "layout.save" });
    const neighbourStyled = await railPaint("layout.save");
    const columnsStill = await railPaint("layout.columns");
    assert(neighbourStyled.style === otherStyle && neighbourStyled.labelShown === (otherStyle !== "icon"), `the neighbour never took its own style: ${JSON.stringify({ neighbourStyled, otherStyle })}`);
    assert(columnsStill.style === altStyle, `styling the neighbour rewrote Columns: ${JSON.stringify({ columnsStill, altStyle })}`);
    await openIconMenu(page, "layout.columns");
    const groupState = await page.evaluate(`(() => {
      const menu = document.querySelector('.cp-tool-menu[data-tool-menu="button"]');
      const group = menu?.querySelector('[data-tool-menu-action="toggle-separator"][data-tool-command="layout.columns"]');
      const styles = ["icon", "text", "both"].map((style) => {
        const row = [...(menu?.querySelectorAll('[data-tool-menu-action="style-family"]') ?? [])]
          .find((item) => item.dataset.toolStyle === style);
        return [style, row?.getAttribute("aria-checked") ?? null];
      });
      return { group: group?.getAttribute("aria-checked") ?? null, styles };
    })()`);
    await closeMenus(page);
    await capture(page, "cb61-icon-style-and-group");
    assert(groupState.group === "true", `the icon menu does not report its own group state: ${JSON.stringify(groupState)}`);
    assert(groupState.styles.filter(([, checked]) => checked === "true").map(([style]) => style).join() === altStyle, `the style rows do not report the live style: ${JSON.stringify({ groupState, altStyle })}`);
    record("Begin a Group and the style choices change both the rail and the menu's own checkmarks", {
      separators: grouped.separators,
      toolbarDefault: iconDefault,
      applied: { columns: altStyle, save: otherStyle },
      style: styled.style,
      labelShown: styled.labelShown,
      groupChecked: groupState.group,
      styles: groupState.styles,
    });

    // CB-63: two icons of one toolbar now carry two different styles on top of a rename and a group. That
    // is a state the family-scoped model could not hold, so the reload that writes the preference has to
    // bring it back icon by icon.
    await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload after two per-icon styles");
    const reloadedColumns = await railPaint("layout.columns");
    const reloadedSave = await railPaint("layout.save");
    const reloadedName = await railName();
    assert(reloadedColumns.style === altStyle && reloadedSave.style === otherStyle,
      `the per-icon styles did not survive the reload: ${JSON.stringify({ reloadedColumns, reloadedSave, altStyle, otherStyle })}`);
    assert(reloadedName === "Witnessed Columns", `the rename did not survive the reload: ${reloadedName}`);
    record("two icons of one toolbar keep two different styles across the reload that stores them", {
      toolbarDefault: iconDefault,
      columns: reloadedColumns.style,
      save: reloadedSave.style,
      labelShown: { columns: reloadedColumns.labelShown, save: reloadedSave.labelShown },
      name: reloadedName,
      separators: reloadedColumns.separators,
    });

    // Help's Reset on the icon menu returns the selected icon to its default settings (pages.txt:2517),
    // which after CB-63 means its name, its style and its group; Reset Toolbar is the row that restores the
    // whole toolbar (pages.txt:2377) and is witnessed on the neighbour the per-icon Reset left styled. Both
    // rows are real product rows on the rail menu, the surface Help documents for a single icon.
    await openIconMenu(page, "layout.columns");
    await clickMenuItem(page, "reset-rename", { toolCommand: "layout.columns", toolFamily: "layout" });
    const restoredName = await railName();
    const iconRestored = await railPaint("layout.columns");
    const neighbourKept = await railPaint("layout.save");
    assert(restoredName !== "Witnessed Columns" && Boolean(restoredName), `Reset did not restore the registry label: ${restoredName}`);
    assert(iconRestored.style === iconDefault && iconRestored.labelShown === (iconDefault !== "icon"),
      `the icon menu's Reset did not return the icon to its toolbar default: ${JSON.stringify({ iconRestored, iconDefault })}`);
    assert(iconRestored.separators === beforePaint.separators,
      `the icon menu's Reset left the group behind: ${JSON.stringify({ iconRestored, beforePaint })}`);
    assert(neighbourKept.style === otherStyle,
      `Reset on one icon reached the icon beside it: ${JSON.stringify({ neighbourKept, otherStyle })}`);
    record("the icon menu's Reset restores that icon's name, style and group and nothing else", {
      toolbarDefault: iconDefault,
      name: restoredName,
      style: iconRestored.style,
      labelShown: iconRestored.labelShown,
      separators: iconRestored.separators,
      neighbourStyle: neighbourKept.style,
    });
    await openIconMenu(page, "layout.columns");
    await clickMenuItem(page, "reset-family", { toolFamily: "layout" });
    const restored = await railPaint("layout.save");
    assert(restored.separators === beforePaint.separators && restored.style === beforePaint.style,
      `Reset Toolbar left the neighbour's style or the group behind: ${JSON.stringify({ restored, beforePaint })}`);
    record("Reset Toolbar still restores the whole toolbar, including an icon the per-icon Reset never touched", {
      separators: restored.separators,
      style: restored.style,
      labelShown: restored.labelShown,
    });

    // ------------------------------------------ CB-61: Help p.49's View-menu lock, for real
    //
    // "To lock all toolbars in their current positions, choose View, Lock All Toolbars. A checkmark next to
    // Lock All Toolbars indicates that all toolbars are currently locked" (pages.txt:2436-2437), the same
    // command unlocks them again (pages.txt:2452), and a locked toolbar loses its move affordances
    // (pages.txt:2453-2455). None of the 28 earlier observations had ever put a locked rail under a pointer.
    const lockRow = () => page.evaluate(`(() => {
      const row = document.querySelector('[data-desktop-popup="view"] [data-desktop-item="view.lock-all-toolbars"]');
      if (!row) return null;
      return {
        label: (row.querySelector(".cp-menubar-item-label")?.textContent ?? "").trim(),
        checked: row.getAttribute("aria-checked") === "true",
        glyph: (row.querySelector(".cp-menubar-item-check")?.textContent ?? "").trim(),
        icon: row.querySelector("[data-cp-icon]")?.getAttribute("data-cp-icon") ?? "",
        command: row.getAttribute("data-desktop-command") ?? "",
      };
    })()`);
    const openViewMenu = async () => {
      await closeMenus(page);
      const opened = await page.evaluate(`(() => {
        const trigger = [...document.querySelectorAll('[data-desktop-menu="view"]')].find((element) => element.getClientRects().length > 0);
        if (!trigger) return false;
        const isOpen = () => {
          const popup = document.querySelector('[data-desktop-popup="view"]');
          return Boolean(popup && !popup.hidden && popup.getClientRects().length > 0);
        };
        if (!isOpen()) trigger.click();
        return isOpen();
      })()`);
      assert(opened, "the View menu popup would not open");
      await sleep(220);
    };
    const affordances = () => page.evaluate(`({
      grips: document.querySelectorAll("[data-tool-rail] [data-tool-grip]").length,
      handles: document.querySelectorAll("[data-tool-rail] [data-tool-family-handle]").length,
      addRemove: document.querySelectorAll("[data-tool-rail] [data-tool-add-remove]").length,
      families: document.querySelectorAll("[data-tool-rail] [data-tool-family]").length,
    })`);

    await openViewMenu();
    const freeRow = await lockRow();
    assert(freeRow && freeRow.command === "view.lock-all-toolbars", `View has no lock row: ${JSON.stringify(freeRow)}`);
    assert(freeRow.label === "Lock All Toolbars" && !freeRow.checked && freeRow.glyph === "", `the lock row does not start as Help describes it: ${JSON.stringify(freeRow)}`);
    const freeAffordances = await affordances();
    assert(freeAffordances.grips > 0 && freeAffordances.handles > 0, `the unlocked rails paint no move affordances: ${JSON.stringify(freeAffordances)}`);

    await page.evaluate(`document.querySelector('[data-desktop-popup="view"] [data-desktop-item="view.lock-all-toolbars"]').click()`);
    await sleep(600);
    const heldAffordances = await affordances();
    assert(heldAffordances.grips === 0 && heldAffordances.handles === 0, `a locked rail still paints move affordances: ${JSON.stringify(heldAffordances)}`);
    assert(heldAffordances.addRemove === freeAffordances.addRemove && heldAffordances.families === freeAffordances.families, `locking removed more than the grips: ${JSON.stringify({ freeAffordances, heldAffordances })}`);

    await openViewMenu();
    const heldRow = await lockRow();
    assert(heldRow.checked && heldRow.glyph === "\u2713", `the checkmark Help p.49 promises is missing while locked: ${JSON.stringify(heldRow)}`);
    await capture(page, "cb61-view-lock-checkmark");
    await closeMenus(page);

    // Every drag path is refused: a button reorder, a family reorder, and the keyboard chord.
    const frozenOrder = await railOrder(page);
    const frozenLayout = await page.evaluate(`[...document.querySelectorAll('[data-tool-family="layout"] [data-tool-rail-button]')].map((button) => button.dataset.toolCommandId)`);
    await realDrag(page, '[data-tool-family="layout"] [data-tool-command-id="layout.open"]', '[data-tool-family="layout"] [data-tool-command-id="layout.columns"]');
    await sleep(300);
    const stillLayout = await page.evaluate(`[...document.querySelectorAll('[data-tool-family="layout"] [data-tool-rail-button]')].map((button) => button.dataset.toolCommandId)`);
    assert(JSON.stringify(stillLayout) === JSON.stringify(frozenLayout), `a locked rail accepted a button drag: ${JSON.stringify({ frozenLayout, stillLayout })}`);
    // A locked family keeps its head but exposes no grabbable handle at all (the affordances() probe
    // above counts them across both rails), so the family gesture can only be attempted on the head.
    // The identical drag on the real handle after the unlock below is what makes this refusal mean
    // something: without it, "nothing moved" could be a drag that was never able to move anything.
    const lockedHandles = await page.evaluate(`document.querySelectorAll('[data-tool-family="edit"] [data-tool-family-handle]').length`);
    assert(lockedHandles === 0, `the locked edit family still exposes a move handle: ${lockedHandles}`);
    await realDrag(page, '[data-tool-family="edit"] .cp-tool-family-head', '[data-tool-family="assign"]');
    await sleep(300);
    assert(JSON.stringify(await railOrder(page)) === JSON.stringify(frozenOrder), "a locked rail accepted a family drag");
    await scrollToElement(page, '[data-tool-family="layout"] [data-tool-rail-button]');
    const keyboardHeld = await page.evaluate(`(() => {
      const button = document.querySelector('[data-tool-family="layout"] [data-tool-rail-button]');
      if (!button) return false;
      button.focus();
      button.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", altKey: true, bubbles: true }));
      return true;
    })()`);
    assert(keyboardHeld, "the locked rail exposed no button to focus");
    await sleep(400);
    assert(JSON.stringify(await page.evaluate(`[...document.querySelectorAll('[data-tool-family="layout"] [data-tool-rail-button]')].map((button) => button.dataset.toolCommandId)`)) === JSON.stringify(frozenLayout), "a locked rail accepted the Alt+Arrow keyboard reorder");

    // The rail menu says the same thing in its own voice while the flag is set. Right-clicking a family
    // head opens that menu: menuContent falls through to railContent for kind "family".
    await rightClick(page, '[data-tool-family="layout"] .cp-tool-family-head');
    const railLockRow = await page.evaluate(`(() => {
      const row = document.querySelector('.cp-tool-menu [data-tool-menu-action="toggle-lock"]');
      return row ? { label: (row.querySelector(".cp-tool-menu-label")?.textContent ?? "").trim(), checked: row.getAttribute("aria-checked") } : null;
    })()`);
    await closeMenus(page);
    assert(railLockRow && /Unlock/i.test(railLockRow.label) && railLockRow.checked === "true", `the rail menu does not report the lock it shares: ${JSON.stringify(railLockRow)}`);
    record("View, Lock All Toolbars freezes every rail drag and takes the grips away", {
      row: freeRow,
      lockedRow: heldRow,
      affordances: { free: freeAffordances, locked: heldAffordances },
      railMenu: railLockRow,
      buttonDragRefused: true,
      familyDragRefused: true,
      keyboardRefused: true,
    });

    await openViewMenu();
    await page.evaluate(`document.querySelector('[data-desktop-popup="view"] [data-desktop-item="view.lock-all-toolbars"]').click()`);
    await sleep(600);
    const released = await affordances();
    assert(released.grips === freeAffordances.grips && released.handles === freeAffordances.handles, `unlocking did not restore the affordances: ${JSON.stringify({ free: freeAffordances, released })}`);
    await openViewMenu();
    const releasedRow = await lockRow();
    await closeMenus(page);
    assert(!releasedRow.checked && releasedRow.glyph === "", `the checkmark survived the unlock: ${JSON.stringify(releasedRow)}`);
    const afterUnlock = await page.evaluate(`[...document.querySelectorAll('[data-tool-family="layout"] [data-tool-rail-button]')].map((button) => button.dataset.toolCommandId)`);
    await realDrag(page, '[data-tool-family="layout"] [data-tool-command-id="layout.open"]', '[data-tool-family="layout"] [data-tool-command-id="layout.columns"]');
    await sleep(300);
    const afterUnlockDrag = await page.evaluate(`[...document.querySelectorAll('[data-tool-family="layout"] [data-tool-rail-button]')].map((button) => button.dataset.toolCommandId)`);
    assert(JSON.stringify(afterUnlockDrag) !== JSON.stringify(afterUnlock), "the rail stayed frozen after Help's unlock");
    assert(JSON.stringify([...afterUnlockDrag].sort()) === JSON.stringify([...afterUnlock].sort()), "the recovered drag dropped or duplicated a command");
    const familyBefore = await railOrder(page);
    await realDrag(page, '[data-tool-family="layout"] [data-tool-family-handle]', '[data-tool-family="edit"]');
    await sleep(400);
    const familyAfter = await railOrder(page);
    assert(JSON.stringify(familyAfter) !== JSON.stringify(familyBefore), "the unlocked family handle drags nowhere, so the locked refusal proved nothing");
    assert(JSON.stringify([...familyAfter].sort()) === JSON.stringify([...familyBefore].sort()), "the family reorder dropped or duplicated a family");
    record("the family handle moves a whole family once the flag is clear", {
      before: familyBefore.slice(0, 4),
      after: familyAfter.slice(0, 4),
    });

    record("the same View row unlocks the rails and the pointer drag works again", {
      released,
      releasedRow,
      before: afterUnlock.slice(0, 3),
      after: afterUnlockDrag.slice(0, 3),
    });

    // ------------------------------------------ CB-64: View > Toolbars, the entrance Help actually prints
    //
    // "To show or hide a toolbar: 1. On the menu bar, click View. 2. Point to Toolbars. 3. Select the toolbar
    // you want to show or hide. A checkmark next to the toolbar name indicates that it is currently displayed.
    // After selecting the toolbar you want to show or hide, the menu closes" (pages.txt:2341-2345), and the
    // multi-toolbar procedure runs through "View, Toolbars, Customize" (pages.txt:2347-2348). Every one of the
    // 38 observations above reaches the same state through the rail menu or the Customize dialog; none of them
    // could follow those steps, because the View menu carried only CUBI's eleven command-strip rows. This block
    // drives the documented entrance and reads the visibility flag from three surfaces that are written
    // independently: the menu markup, the Customize dialog, the painted rails - plus the stored document.
    const flyoutState = () => page.evaluate(`(() => {
      const sub = document.querySelector('[data-desktop-submenu-popup="view.toolbars"]');
      if (!sub) return null;
      const trigger = document.querySelector('[data-desktop-submenu-trigger="view.toolbars"]');
      const iconOf = (row) => row.querySelector("[data-cp-icon]")?.getAttribute("data-cp-icon") ?? "";
      return {
        hidden: sub.hidden,
        trigger: trigger ? {
          expanded: trigger.getAttribute("aria-expanded"),
          label: (trigger.querySelector(".cp-menubar-item-label")?.textContent ?? "").trim(),
          icon: iconOf(trigger),
        } : null,
        order: [...sub.children].map((child) => child.getAttribute("data-desktop-item")
          ?? (child.matches('[role="separator"]') ? "separator" : child.className)),
        rows: [...sub.querySelectorAll("[data-desktop-item]")].map((row) => ({
          id: row.getAttribute("data-desktop-item") ?? "",
          command: row.getAttribute("data-desktop-command") ?? "",
          label: (row.querySelector(".cp-menubar-item-label")?.textContent ?? "").trim(),
          checked: row.getAttribute("aria-checked") === "true",
          glyph: (row.querySelector(".cp-menubar-item-check")?.textContent ?? "").trim(),
          icon: iconOf(row),
        })),
      };
    })()`);
    const openToolbarFlyout = async () => {
      await openViewMenu();
      const opened = await page.evaluate(`(() => {
        const sub = document.querySelector('[data-desktop-submenu-popup="view.toolbars"]');
        const trigger = document.querySelector('[data-desktop-submenu-trigger="view.toolbars"]');
        if (!sub || !trigger) return false;
        if (sub.hidden) trigger.click();
        return !sub.hidden;
      })()`);
      assert(opened, "the View > Toolbars flyout does not open");
      await sleep(250);
    };
    // The document the rails paint, read straight out of storage: `toolbarWorkspaceKey` keys it by project, and
    // the witness has only ever had preview-rps-01 open under this user.
    const railDocument = () => page.evaluate(`(() => {
      // toolbarConfigStorageKey appends the user id, so the rails read "cubi:workspace-toolbars:v2:<user>";
      // the bare v2 key is only the legacy migration source. Scan for whichever key actually holds a document.
      const keys = Object.keys(localStorage).filter((key) => key.indexOf("cubi:workspace-toolbars:v2") === 0);
      const parsed = keys.map((key) => { try { return JSON.parse(localStorage.getItem(key) ?? "null"); } catch { return null; } });
      const held = parsed.filter((doc) => doc && doc.workspaces && Object.keys(doc.workspaces).length);
      if (!held.length) return { keys, ids: [], families: null };
      const workspaces = Object.assign({}, ...held.map((doc) => doc.workspaces));
      const ids = Object.keys(workspaces);
      const chosen = workspaces["project:preview-rps-01"] ?? (ids.length === 1 ? workspaces[ids[0]] : null);
      return {
        keys, ids,
        families: chosen ? (chosen.families ?? []).map((family) => ({
          id: family.id, rail: family.rail ?? null, visible: family.visible !== false,
          custom: Boolean(family.custom), name: family.name ?? null,
        })) : null,
      };
    })()`);
    const railFamilySets = () => page.evaluate(`(() => {
      const ids = (selector) => [...document.querySelectorAll(selector)].map((el) => el.dataset.toolFamily);
      return {
        left: ids('[data-tool-rail="left"] [data-tool-family]'),
        right: ids('[data-tool-rail="right"] [data-tool-family]'),
        dock: ids('[data-toolbar-dock] [data-tool-family]'),
      };
    })()`);
    const railOf = (lists, familyId) => ["left", "right", "dock"].find((rail) => lists[rail].includes(familyId)) ?? null;
    const allPainted = (lists) => [...lists.left, ...lists.right, ...lists.dock];
    // The rail menu's own dialog, which CB-64 does not duplicate: opened through the rail, closed again.
    const customizeRows = async () => {
      await openCustomize(page);
      const rows = await page.evaluate(`[...document.querySelectorAll("dialog[data-tool-customize-dialog] [data-tool-customize-family]")].map((row) => ({
        id: row.getAttribute("data-tool-customize-family") ?? "",
        checked: row.querySelector(".cp-tool-customize-check")?.getAttribute("aria-checked") ?? null,
        name: (row.querySelector(".cp-tool-customize-name")?.textContent ?? "").replace(/\\s*custom\\s*$/, "").trim(),
      }))`);
      await page.evaluate(`document.querySelector("dialog[data-tool-customize-dialog] [data-tool-customize-close]").click()`);
      await sleep(300);
      return rows;
    };

    await openToolbarFlyout();
    const flyout = await flyoutState();
    await capture(page, "cb64-view-toolbars-flyout");
    const doc = await railDocument();
    assert(flyout && !flyout.hidden, "the View > Toolbars flyout is not in the rendered shell");
    assert(doc.families, `the rail document cannot be read: ${JSON.stringify({ keys: doc.keys, ids: doc.ids })}`);
    const familyRows = flyout.rows.filter((row) => row.id.startsWith("view.rail-toolbar-"));
    const otherRows = flyout.rows.filter((row) => !row.id.startsWith("view.rail-toolbar-")).map((row) => row.id);
    assert(JSON.stringify(otherRows) === JSON.stringify(["view.toolbars-customize"]), `the flyout carries rows that are neither a toolbar nor its Customize entry: ${JSON.stringify(otherRows)}`);
    assert(familyRows.length === doc.families.length, `the flyout lists ${familyRows.length} toolbars while the rail document holds ${doc.families.length}`);
    assert(JSON.stringify(familyRows.map((row) => row.id.slice("view.rail-toolbar-".length))) === JSON.stringify(doc.families.map((family) => family.id)), "the flyout rows are not the rail document's families in the document's own order");
    assert(familyRows.every((row) => row.command === row.id), `a toolbar row runs something other than its own toggle: ${JSON.stringify(familyRows.filter((row) => row.command !== row.id))}`);
    assert(familyRows.every((row) => row.icon && row.label), `a toolbar row reaches the menu without a name or a glyph: ${JSON.stringify(familyRows.filter((row) => !row.icon || !row.label))}`);
    record("View > Toolbars lists the rail document's own toolbars, in document order, one command each", {
      toolbars: familyRows.length,
      left: doc.families.filter((family) => LEFT_FAMILIES.includes(family.id)).length,
      custom: doc.families.filter((family) => family.custom).map((family) => family.id),
      unticked: familyRows.filter((row) => !row.checked).map((row) => row.id.slice("view.rail-toolbar-".length)),
      trigger: flyout.trigger,
      sample: familyRows.slice(0, 3).map((row) => `${row.id}=${row.checked}`),
    });

    // Three surfaces, one flag. A checkmark that only the menu believes is the exact defect the eleven legacy
    // rows used to create, so this is the observation CB-64 exists to make.
    const dialogRows = await customizeRows();
    const railSets = await railFamilySets();
    const onRail = new Set(allPainted(railSets));
    const dialogMap = new Map(dialogRows.map((row) => [row.id, row]));
    const disagreements = [];
    for (const family of doc.families) {
      const row = familyRows.find((candidate) => candidate.id === `view.rail-toolbar-${family.id}`);
      const rail = railOf(railSets, family.id);
      if (row?.checked !== family.visible || dialogMap.get(family.id)?.checked !== String(family.visible) || onRail.has(family.id) !== family.visible) {
        disagreements.push({ id: family.id, document: family.visible, menu: row?.checked ?? null, dialog: dialogMap.get(family.id)?.checked ?? null, rail });
      }
    }
    assert(disagreements.length === 0, `the menu, the Customize dialog and the rails disagree about visibility: ${JSON.stringify(disagreements.slice(0, 6))}`);
    const nameGaps = doc.families
      .map((family) => ({
        id: family.id,
        menu: familyRows.find((row) => row.id === `view.rail-toolbar-${family.id}`)?.label ?? null,
        dialog: dialogMap.get(family.id)?.name ?? null,
      }))
      .filter((pair) => !pair.menu || pair.menu !== pair.dialog);
    assert(nameGaps.length === 0, `the flyout does not name a toolbar the way the toolbar names itself: ${JSON.stringify(nameGaps)}`);
    record("the flyout's checkmarks and names are the rails' state and the Customize dialog's ticks, for every toolbar", {
      toolbars: doc.families.length,
      painted: { left: railSets.left.length, right: railSets.right.length, dock: railSets.dock.length },
      unticked: doc.families.filter((family) => !family.visible).map((family) => family.id),
      named: familyRows.slice(0, 4).map((row) => row.label),
    });

    // Step 3 of Help's procedure, taken on the menu rather than on the rail.
    const target = doc.families.find((family) => family.visible && !family.custom && family.rail === "right");
    assert(target, "the rail document offers no right-rail toolbar for the flyout to hide");
    const targetRow = `view.rail-toolbar-${target.id}`;
    const targetRail = railOf(railSets, target.id);
    assert(targetRail, `${target.id} is in the rail document but painted on no rail`);
    await openToolbarFlyout();
    const tickedBefore = (await flyoutState())?.rows.find((row) => row.id === targetRow);
    assert(tickedBefore?.checked === true, `the flyout does not tick ${target.id} while the rail paints it: ${JSON.stringify(tickedBefore)}`);
    const picked = await page.evaluate(`(() => {
      const row = document.querySelector('[data-desktop-submenu-popup="view.toolbars"] [data-desktop-item="${targetRow}"]');
      if (!row) return { found: false };
      row.click();
      const open = (selector) => { const el = document.querySelector(selector); return Boolean(el && !el.hidden && el.getClientRects().length > 0); };
      return {
        found: true,
        view: open('[data-desktop-popup="view"]'),
        sub: open('[data-desktop-submenu-popup="view.toolbars"]'),
      };
    })()`);
    assert(picked.found, "the toolbar row left the flyout before it could be clicked");
    assert(!picked.view && !picked.sub, `pages.txt:2345 says the menu closes after the pick: ${JSON.stringify(picked)}`);
    await sleep(700);
    const hiddenPaint = await railFamilySets();
    const hiddenDoc = await railDocument();
    assert(railOf(hiddenPaint, target.id) === null, `${target.id} is still painted on the ${railOf(hiddenPaint, target.id)} rail after the flyout hid it`);
    assert(hiddenDoc.families?.find((family) => family.id === target.id)?.visible === false, `${target.id} is off the rail while the document still says it is displayed`);
    for (const rail of ["left", "right", "dock"]) {
      const delta = hiddenPaint[rail].length - railSets[rail].length;
      assert(delta === (rail === targetRail ? -1 : 0), `hiding ${target.id} moved the ${rail} rail by ${delta}: ${JSON.stringify({ before: railSets, after: hiddenPaint })}`);
    }
    record("picking a toolbar in the flyout takes it off its rail, closes the menu and writes the document", {
      toolbar: target.id,
      rail: targetRail,
      tickBefore: tickedBefore?.checked ?? null,
      menusAfterPick: picked,
      railCounts: { before: [railSets.left.length, railSets.right.length, railSets.dock.length], after: [hiddenPaint.left.length, hiddenPaint.right.length, hiddenPaint.dock.length] },
    });

    // The pick is a stored preference, not a transient repaint: a reload must show the same toolbar missing and
    // the same row unticked, and the row must then put it back.
    await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "reload after the View-menu toolbar hide");
    await sleep(1400);
    const reloadedPaint = await railFamilySets();
    assert(!allPainted(reloadedPaint).includes(target.id), `${target.id} reappeared on the rail across a reload that should have kept it hidden`);
    await openToolbarFlyout();
    const reloadedRow = (await flyoutState())?.rows.find((row) => row.id === targetRow);
    const reloadShot = await capture(page, "cb64-toolbar-hidden-after-reload");
    await closeMenus(page);
    assert(reloadedRow && !reloadedRow.checked && reloadedRow.glyph === "", `the flyout still ticks ${target.id} after the reload proved it hidden: ${JSON.stringify(reloadedRow)}`);
    record("the hidden toolbar stays hidden across a reload and the checkmark follows it", {
      toolbar: target.id,
      row: reloadedRow,
      painted: allPainted(reloadedPaint).length,
      shot: reloadShot,
    });

    await openToolbarFlyout();
    const restoredPick = await page.evaluate(`(() => {
      const row = document.querySelector('[data-desktop-submenu-popup="view.toolbars"] [data-desktop-item="${targetRow}"]');
      if (!row) return false;
      row.click();
      return true;
    })()`);
    assert(restoredPick, "the toolbar row disappeared from the flyout after the reload");
    await sleep(800);
    const backPaint = await railFamilySets();
    assert(railOf(backPaint, target.id) === targetRail, `${target.id} did not come back to the ${targetRail} rail: ${JSON.stringify(backPaint)}`);
    assert((await railDocument()).families?.find((family) => family.id === target.id)?.visible === true, `${target.id} is painted again while the document still hides it`);
    const backRows = await customizeRows();
    assert(backRows.find((row) => row.id === target.id)?.checked === "true", `the Customize dialog does not see ${target.id} back on the rail: ${JSON.stringify(backRows.find((row) => row.id === target.id))}`);
    record("the same flyout row puts the toolbar back on its rail, and the dialog's tick follows", {
      toolbar: target.id,
      rail: railOf(backPaint, target.id),
      dialogTick: backRows.find((row) => row.id === target.id)?.checked ?? null,
      unticked: backRows.filter((row) => row.checked === "false").map((row) => row.id),
    });

    // "To show or hide multiple toolbars: 1. On the menu bar, click View. 2. Point to Toolbars. 3. Click
    // Customize" - the row has to reach the dialog the rails already own, with the rows it already has.
    await openToolbarFlyout();
    const beforeCustomize = await flyoutState();
    const customizeRow = beforeCustomize?.rows.find((row) => row.id === "view.toolbars-customize");
    assert(customizeRow?.command === "view.toolbars-customize" && !customizeRow.checked && customizeRow.icon === "settings", `the Customize row is not the plain settings row Help p.47 prints: ${JSON.stringify(customizeRow)}`);
    const separatorAt = beforeCustomize.order.indexOf("separator");
    const customizeAt = beforeCustomize.order.indexOf("view.toolbars-customize");
    assert(separatorAt >= 0 && customizeAt === separatorAt + 1 && beforeCustomize.order.slice(0, separatorAt).every((entry) => String(entry).startsWith("view.rail-toolbar-")), `Customize is not the row Help separates under the toolbars: ${JSON.stringify(beforeCustomize.order)}`);
    await page.evaluate(`document.querySelector('[data-desktop-submenu-popup="view.toolbars"] [data-desktop-item="view.toolbars-customize"]').click()`);
    await page.waitForSelector("dialog[data-tool-customize-dialog]", "Customize dialog opened from the View menu", 6000);
    await sleep(500);
    const viaMenu = await page.evaluate(`(() => {
      const dialog = document.querySelector("dialog[data-tool-customize-dialog]");
      return {
        open: Boolean(dialog?.hasAttribute("open")),
        rows: [...(dialog?.querySelectorAll("[data-tool-customize-family]") ?? [])].map((row) => row.dataset.toolCustomizeFamily + "=" + (row.querySelector(".cp-tool-customize-check")?.getAttribute("aria-checked") ?? "missing")),
      };
    })()`);
    const menusOverDialog = await page.evaluate(`(() => {
      const open = (selector) => { const el = document.querySelector(selector); return Boolean(el && !el.hidden && el.getClientRects().length > 0); };
      return { view: open('[data-desktop-popup="view"]'), sub: open('[data-desktop-submenu-popup="view.toolbars"]') };
    })()`);
    const menuShot = await capture(page, "cb64-customize-from-view-menu");
    await page.evaluate(`document.querySelector("dialog[data-tool-customize-dialog] [data-tool-customize-close]").click()`);
    await sleep(400);
    assert(viaMenu.open, "View > Toolbars > Customize opened a dialog that is not showing");
    assert(!menusOverDialog.view && !menusOverDialog.sub, `the menus stayed open over the dialog: ${JSON.stringify(menusOverDialog)}`);
    assert(JSON.stringify(viaMenu.rows) === JSON.stringify(backRows.map((row) => `${row.id}=${row.checked}`)), `View > Toolbars > Customize opens a different list from the rail menu's dialog: ${JSON.stringify({ viaMenu: viaMenu.rows, viaRail: backRows.map((row) => `${row.id}=${row.checked}`) })}`);
    record("View > Toolbars > Customize opens the rail dialog itself, with the same rows and the same ticks", {
      rows: viaMenu.rows.length,
      separatorBeforeCustomize: beforeCustomize.order.slice(separatorAt - 1, separatorAt + 2),
      menusOverDialog,
      shot: menuShot,
    });

    // "To reset all toolbars and menus, choose View, Reset All Toolbars" (pages.txt:2296). The row has to run
    // the same reset as the rail menu, which means Ch.2's first-run split coming back and the custom toolbar
    // of Help p.18 staying where it is.
    const dirty = doc.families.find((family) => family.visible && !family.custom && family.rail === "right" && family.id !== target.id);
    assert(dirty, "no second right-rail toolbar to hide before the reset");
    await openToolbarFlyout();
    const dirtyPick = await page.evaluate(`(() => {
      const row = document.querySelector('[data-desktop-submenu-popup="view.toolbars"] [data-desktop-item="view.rail-toolbar-${dirty.id}"]');
      if (!row) return false;
      row.click();
      return true;
    })()`);
    assert(dirtyPick, `the flyout has no row for ${dirty.id}`);
    await sleep(800);
    const beforeReset = await railFamilySets();
    assert(!allPainted(beforeReset).includes(dirty.id), `${dirty.id} was never hidden, so the reset would witness nothing`);
    const customBefore = beforeReset.dock.filter((id) => id.startsWith("custom:"));
    await openViewMenu();
    const resetRow = await page.evaluate(`(() => {
      const row = document.querySelector('[data-desktop-popup="view"] [data-desktop-item="view.reset-all-toolbars"]');
      if (!row) return null;
      const out = {
        label: (row.querySelector(".cp-menubar-item-label")?.textContent ?? "").trim(),
        checked: row.getAttribute("aria-checked") === "true",
        glyph: (row.querySelector(".cp-menubar-item-check")?.textContent ?? "").trim(),
        icon: row.querySelector("[data-cp-icon]")?.getAttribute("data-cp-icon") ?? "",
        command: row.getAttribute("data-desktop-command") ?? "",
      };
      row.click();
      return out;
    })()`);
    assert(resetRow && resetRow.command === "view.reset-all-toolbars" && !resetRow.checked && resetRow.glyph === "" && resetRow.icon === "undo", `View > Reset All Toolbars is not the plain action row pages.txt:2296 prints: ${JSON.stringify(resetRow)}`);
    await sleep(1100);
    const afterReset = await railFamilySets();
    const resetDoc = await railDocument();
    const hiddenAfter = (resetDoc.families ?? []).filter((family) => !family.visible).map((family) => family.id);
    assert(JSON.stringify([...hiddenAfter].sort()) === JSON.stringify([...FIRST_RUN_HIDDEN].sort()), `the View reset did not restore Ch.2's first-run split: ${JSON.stringify({ hiddenAfter, expected: FIRST_RUN_HIDDEN })}`);
    assert(afterReset.right.length === RIGHT_FAMILIES.length - FIRST_RUN_HIDDEN.length && afterReset.left.length === LEFT_FAMILIES.length, `the View reset repainted a different number of toolbars: ${JSON.stringify(afterReset)}`);
    const customAfter = afterReset.dock.filter((id) => id.startsWith("custom:"));
    assert(JSON.stringify(customAfter) === JSON.stringify(customBefore) && afterReset.dock.length === beforeReset.dock.length, `the View reset touched the custom toolbar: ${JSON.stringify({ customBefore, customAfter, dock: afterReset.dock })}`);
    await openToolbarFlyout();
    const resetFlyout = await flyoutState();
    const resetShot = await capture(page, "cb64-reset-all-toolbars-from-view");
    await closeMenus(page);
    const resetUnticked = resetFlyout.rows
      .filter((row) => row.id.startsWith("view.rail-toolbar-") && !row.checked)
      .map((row) => row.id.slice("view.rail-toolbar-".length));
    assert(JSON.stringify([...resetUnticked].sort()) === JSON.stringify([...FIRST_RUN_HIDDEN].sort()), `after the View reset the flyout still ticks a toolbar Ch.2 leaves off, or hides one it shows: ${JSON.stringify(resetUnticked)}`);
    record("View > Reset All Toolbars restores Ch.2's first-run split and leaves the custom toolbar alone", {
      toolbar: dirty.id,
      hidden: hiddenAfter,
      railCounts: { left: afterReset.left.length, right: afterReset.right.length, dock: afterReset.dock.length },
      custom: customAfter,
      row: resetRow,
      shot: resetShot,
    });

    // The eleven legacy rows stay what they always were - CUBI's own command strip - and touching one of them
    // must not disturb a single rail toolbar. This is the boundary CB-64 chose not to blur.
    const stripProbe = () => page.evaluate(`(() => ({
      groups: [...document.querySelectorAll(".cp-toolbar [data-toolbar-group]")].map((el) => el.dataset.toolbarGroup),
      rows: [...document.querySelectorAll('[data-desktop-popup="view"] [data-desktop-item^="view.toolbar-"]')].map((row) => ({
        id: row.getAttribute("data-desktop-item") ?? "",
        label: (row.querySelector(".cp-menubar-item-label")?.textContent ?? "").trim(),
        checked: row.getAttribute("aria-checked") === "true",
        icon: row.querySelector("[data-cp-icon]")?.getAttribute("data-cp-icon") ?? "",
      })),
    }))()`);
    const stripBefore = await stripProbe();
    assert(stripBefore.groups.length > 0, "the desktop command strip is not painted, so its View rows govern nothing");
    const legacyRows = stripBefore.rows.filter((row) => !row.id.startsWith("view.toolbars"));
    assert(legacyRows.length === 11, `the View menu carries ${legacyRows.length} command-strip rows instead of the eleven CUBI ships`);
    assert(legacyRows.every((row) => row.label.startsWith("Main Toolbar: ") || row.label.startsWith("نوار ابزار اصلی: ")), `a command-strip row does not say which surface it governs: ${JSON.stringify(legacyRows.filter((row) => !/^Main Toolbar: |^نوار ابزار اصلی: /.test(row.label)).map((row) => row.label))}`);
    const overlapWithFlyout = legacyRows.map((row) => row.id).filter((id) => familyRows.some((row) => row.id === id));
    assert(overlapWithFlyout.length === 0, `one id governs two surfaces: ${JSON.stringify(overlapWithFlyout)}`);
    const stripPick = legacyRows.find((row) => row.checked && stripBefore.groups.includes(row.id.slice("view.toolbar-".length)) && row.icon);
    assert(stripPick, `no command-strip row both paints a group and carries a glyph: ${JSON.stringify({ groups: stripBefore.groups, rows: legacyRows.map((row) => [row.id, row.checked, row.icon]) })}`);
    const stripGroup = stripPick.id.slice("view.toolbar-".length);
    const stripPaintBefore = await railFamilySets();
    const stripClick = async () => page.evaluate(`(() => {
      const row = document.querySelector('[data-desktop-popup="view"] [data-desktop-item="${stripPick.id}"]');
      if (!row) return false;
      row.click();
      return true;
    })()`);
    await closeMenus(page);
    await openViewMenu();
    assert(await stripClick(), "the command-strip row disappeared from the View menu");
    await sleep(800);
    const stripAfter = await stripProbe();
    assert(!stripAfter.groups.includes(stripGroup) && stripAfter.groups.length === stripBefore.groups.length - 1, `hiding ${stripGroup} changed the strip differently: ${JSON.stringify({ before: stripBefore.groups, after: stripAfter.groups })}`);
    assert(JSON.stringify(await railFamilySets()) === JSON.stringify(stripPaintBefore), `a command-strip row moved rail toolbars: ${JSON.stringify({ strip: stripGroup, before: stripPaintBefore })}`);
    await openViewMenu();
    assert(await stripClick(), "the command-strip row disappeared while hidden");
    await sleep(800);
    const stripRestored = await stripProbe();
    await closeMenus(page);
    assert(stripRestored.groups.includes(stripGroup) && JSON.stringify([...stripRestored.groups].sort()) === JSON.stringify([...stripBefore.groups].sort()), `the command-strip row did not give its group back: ${JSON.stringify({ before: stripBefore.groups, after: stripRestored.groups })}`);
    record("CUBI's own command-strip rows name their surface and leave every rail toolbar alone", {
      rows: legacyRows.length,
      pick: { id: stripPick.id, label: stripPick.label, icon: stripPick.icon },
      groups: { before: stripBefore.groups.length, hidden: stripAfter.groups.length, restored: stripRestored.groups.length },
      railToolbars: allPainted(stripPaintBefore).length,
    });

    if (exceptions.length > 0) throw new Error(`UNCAUGHT_PAGE_EXCEPTIONS: ${JSON.stringify(exceptions.slice(0, 5))}`);
    if (apiFailures.length > 0) throw new Error(`API_5XX_RESPONSES: ${JSON.stringify(apiFailures.slice(0, 5))}`);
    record("no uncaught browser exceptions or API 5xx responses", { consoleErrorCount: consoleErrors.length });
  } finally {
    // Release the runtime first (witness-boot's contract), and keep every teardown step null-safe. The previous
    // shape called chrome.cdp.close() unconditionally: a throw before launchChrome left `chrome` null, this line
    // then threw, and the stop below it never ran - the booted server survived the job. The CB-55 shape probe
    // caught that in boot mode as boot=1/0 without a browser anywhere in the walk.
    if (witness) await witness.stop();
    try { page?.cdp.close(); } catch { /* already gone */ }
    try { chrome?.cdp?.close(); } catch { /* already gone */ }
    await chrome?.stop?.();
  }
}

const evidence = {
  test: "toolbar-rails-v26",
  base_url: baseUrl,
  tested_code_sha: testedCodeSha,
  // ci-witness-verdict.mjs compares these two heads and judges the scenario list, not a bare check log. Both
  // are written into the artifact itself (clause 4), not only read from the environment that produced it.
  gitHead: gitHead(),
  testedCodeSha,
  evidence_date: evidenceDate,
  started_at: new Date().toISOString(),
  checks,
  screenshots,
  exceptions,
  consoleErrors,
  apiFailures,
};

let failure = null;
try {
  await main();
} catch (error) {
  failure = error;
  // A crash is a named failing scenario, not only a prose line: the stamp reads the scenario list, so an
  // aborted run that recorded nothing here would publish "passed" over a walk that never finished.
  scenarios.push({ id: "rail-run", name: "the rail walk reaches its teardown without throwing",
    status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
  log(`\nE2E FAILED: ${error instanceof Error ? error.message : String(error)}`);
  if (error instanceof Error && error.stack) log(error.stack);
} finally {
  evidence.finished_at = new Date().toISOString();
  // The two heads and the scenario list are declared in the literal above; the stamp derives status / passed /
  // failed from those records - the ones record() already made, plus the failing `rail-run` record when the walk
  // threw - so a pass counter cannot outstate the browser.
  evidence.capturedAt = evidence.finished_at;
  evidence.appsWebStatusAtCapture = appsWebStatusAtCapture;
  evidence.failure = failure ? { message: failure.message, stack: failure.stack ?? null } : null;
  stampWitnessReport(evidence, scenarios);
  writeFileSync(join(evidenceDir, "evidence.json"), JSON.stringify(evidence, null, 2));
  writeFileSync(join(outDir, "evidence.json"), JSON.stringify(evidence, null, 2));
  log(`\nEvidence: ${join(evidenceDir, "evidence.json")}`);
  log(`Checks: ${checks.length}; screenshots: ${screenshots.length}`);
  if (failure) process.exitCode = 1;
}
