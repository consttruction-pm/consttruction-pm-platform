#!/usr/bin/env node
/**
 * Browser E2E for CB-34 - the Administrator rail's single Currencies row.
 *
 * Help v26 documents one currency command: the Action Toolbar row "Currencies"
 * available on the Administrator Toolbar (docs/reference/help/engineering-v26/pages.txt:3971-3975),
 * the menu path "Admin > Currencies" (:4148-4151), the chord Alt-A, C (:2204) and the
 * Currencies dialog box with its currency table (:30247-30262). Before CB-34 the
 * Administrator family rendered that row twice: the shipped `admin.currencies` and an
 * invented `enterprise.currencies` permanently greyed on the reason "a currency
 * dictionary has no server contract", which the runtime disproves. This witness reads
 * the live rail, presses the row it keeps, and compares the table against the server.
 *
 * Proves against the real preview runtime that:
 *   - the Administrator rail exposes exactly one Currencies row, enabled, bound to
 *     `admin.currencies`, with no reason node, and no node anywhere carries the retired id;
 *   - pressing that rail row opens the Administration surface on the currencies tab with
 *     the real table (the same command the Admin menu row and the chord dispatch);
 *   - the rendered rows are the ones GET /administration/currencies answers, so the
 *     removed "no server contract" claim could not have been true;
 *   - a stored toolbar preference that still names the retired id degrades silently: the
 *     family keeps its commands, the retired id renders nowhere, and no preference/toolbar request
 *     is made for the degradation;
 *   - fa/RTL renders the same single row ("ارزها"), still enabled;
 *   - the run issues no exception, console error or 5xx, and no project-data write.
 *
 * Usage:
 *   node e2e/admin-currencies-rail-v26.mjs                 # starts its own preview on a free port
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4235 \
 *   CUBI_TESTED_CODE_SHA=<sha> \
 *   node e2e/admin-currencies-rail-v26.mjs                 # or attach to a preview already serving
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage, startManagedRuntime } from "./preview-e2e.mjs";

// WB-01's finding, applied here: this harness used to wait on a hard-coded 127.0.0.1:4235, which only exists
// when a developer started one by hand. Actions builds the bundle but sets no CUBI_PREVIEW_URL, so both
// witness runs of CB-34 on CI died at `PREVIEW_DID_NOT_START: fetch failed` - not a runner shortage, a harness
// that could not boot what it was about to measure. With no URL in the environment it now starts the same
// managed preview the other line-5 witnesses use, on a free port with its own temp database.
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-15";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "admin-currencies-rail-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `admin-currencies-rail-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const FAMILY = "administrator";
const KEEP_ID = "admin.currencies";
const RETIRED_ID = "enterprise.currencies";
const PREF_PREFIX = "cubi:workspace-toolbars:v2";
/** The unavailability phrasing the retired row used; the kept Currencies row may never carry it. */
const DENIAL = /no server contract|has no stored contract|no stored contract yet/i;
/**
 * That claim in its currencies form, which is what this unit retired: the removed reason read
 * "a currency dictionary has no server contract" / "واژه‌نامهٔ ارز قرارداد سمت سرور ندارد"
 * (apps/web/src/workspace-toolbar-registry.ts, deleted by a26bc2327). The rail-wide sweep stays
 * currencies-scoped, and the reason it needed scoping was not the one first written here. This file
 * claimed the Dictionaries family "legitimately" carried the same "no stored contract" phrasing for
 * the code dictionaries; CB-36 measured that and it was false too - p6_code_definition has a free-text
 * subject_area (declared at src/construction_pm/p6_code_repository.py:33, stored NOT NULL at :78)
 * and POST /p6/codes forwards the area the
 * client names (src/construction_pm/http/project_lifecycle_routes.py:9825), so both code rows were
 * greyed over a contract that ships, and their reasons are gone (apps/web/e2e/dictionary-codes-v26.mjs).
 * A currencies-scoped matcher is still the right instrument: it names the sentence this unit retired
 * instead of another unit's, and it cannot drift into a claim about rows it never measured.
 */
const CURRENCY_DENIAL = /currenc\w*[^.]{0,90}(has no|no)\s+(server|stored)\s+contract|(no|has no)\s+currenc\w*\s+dictionary\s+exists|ارز[^.]{0,60}قرارداد[^.]{0,40}ندارد/i;

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiWrites = [];
const scenarios = [];
const screenshots = [];

const log = (message) => process.stdout.write(`${message}\n`);

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`[${id}] ${name}`);
  try {
    const details = await body();
    record(id, name, "pass", details ?? {});
  } catch (error) {
    record(id, name, "fail", { error: error instanceof Error ? error.message : String(error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `admin-currencies-rail-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setViewport(page, width, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
  await sleep(400);
}

/**
 * The Administrator rail as the browser renders it.
 *
 * Labels come from `aria-label` because the shipped family style is "icon", where
 * renderButton emits no `.cp-tool-label` span (apps/web/src/workspace-toolbar-view.ts:105),
 * so a label read only from the text node would be empty for every row.
 */
async function railCensus(page) {
  return page.evaluate(`(() => {
    const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const family = document.querySelector('[data-tool-family="${FAMILY}"]');
    const buttons = [...(family?.querySelectorAll("[data-tool-rail-button]") ?? [])].map((button) => {
      const id = button.dataset.toolCommandId ?? "";
      return {
        id,
        label: (button.getAttribute("aria-label") ?? "").trim(),
        textLabel: text(button.querySelector(".cp-tool-label")),
        command: button.dataset.desktopCommand ?? null,
        window: button.dataset.desktopWindow ?? null,
        disabled: button.dataset.toolDisabled === "true" || button.getAttribute("aria-disabled") === "true",
        title: button.getAttribute("title") ?? "",
        reason: text(document.querySelector("#cp-tool-reason-${FAMILY}-" + CSS.escape(id))),
        visible: button.getClientRects().length > 0,
      };
    });
    const currencyRows = buttons.filter((row) => /^currencies$/i.test(row.label) || row.label.includes("ارز"));
    // Both patterns are Node-module constants, so they cross into the page as source text only; a
    // bare identifier here is a ReferenceError inside the page, not a harness error.
    const currencyDenial = new RegExp(${JSON.stringify(CURRENCY_DENIAL.source)}, ${JSON.stringify(CURRENCY_DENIAL.flags)});
    const retired = [...document.querySelectorAll(
      '[data-tool-command-id="${RETIRED_ID}"], [data-desktop-command="${RETIRED_ID}"], [data-desktop-item="${RETIRED_ID}"]',
    )].map((node) => node.tagName + " " + JSON.stringify(node.dataset ?? {}));
    const denialNodes = [...document.querySelectorAll("[data-tool-rail-button], .cp-tool-menu, [data-desktop-dialog]")]
      .filter((node) => currencyDenial.test(node.textContent ?? "") || currencyDenial.test(node.getAttribute("title") ?? ""))
      .map((node) => node.tagName + " " + (node.textContent ?? "").trim().slice(0, 90));
    return {
      familyRendered: Boolean(family),
      buttons,
      buttonIds: buttons.map((row) => row.id),
      currencyRows,
      retired,
      denialNodes,
      // The product writes RTL on <html> (apps/web/src/main.ts:975 sets documentElement.dir from the
      // workspace locale), so reading the attribute off [data-desktop-shell] returned null for a reason that
      // proved nothing. Both the document flag and the direction the rail itself computes are recorded.
      direction: document.documentElement.dir || null,
      railDirection: family
        ? getComputedStyle(family).direction
        : null,
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    };
  })()`);
}

/** The Administration surface as rendered, read from the DOM rather than client state. */
async function administrationState(page) {
  return page.evaluate(`(() => {
    const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const page = document.querySelector("[data-administration-page]");
    const body = page?.querySelector("[data-admin-body]");
    const activeTab = [...document.querySelectorAll("[data-window-tab]")]
      .filter((tab) => tab.getAttribute("aria-selected") === "true")
      .map((tab) => tab.dataset.windowTab ?? "");
    const closeControl = document.querySelector('[data-window-close="administration"]');
    return {
      rendered: Boolean(page),
      adminTab: body?.dataset.adminActiveTab ?? null,
      tabs: [...(page?.querySelectorAll("[data-administration-tab]") ?? [])].map((tab) => text(tab) || tab.dataset.administrationTab),
      activeWindowTabs: activeTab,
      closeControl: closeControl ? text(closeControl) || closeControl.getAttribute("aria-label") : null,
      heading: text(page?.querySelector(":scope > .cp-register-toolbar strong")),
      currencyError: text(page?.querySelector("[data-admin-currency-error]")),
      currencyRows: [...(page?.querySelectorAll("[data-admin-currency-row]") ?? [])].map((row) => ({
        id: row.dataset.currency ?? "",
        base: row.dataset.base === "1",
        cells: [...row.querySelectorAll("td")].map((cell) => text(cell)),
      })),
      editControls: page?.querySelectorAll("[data-admin-currency-edit]").length ?? 0,
    };
  })()`);
}

async function clickRailRow(page, selector) {
  await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    element?.scrollIntoView({ block: "center", inline: "nearest" });
    return true;
  })()`);
  await sleep(250);
  await page.realClick(selector);
}

/**
 * Scroll the kept rail row into its own scroller and report what owns its press point.
 *
 * `realClick` dispatches mouse events at the centre of `getBoundingClientRect()` without checking
 * the hit test (apps/web/e2e/preview-e2e.mjs:2190-2213), so a row that has a valid rect but sits
 * outside its scroller's visible area - or under another layer - is pressed at a point the row does
 * not own, and the press belongs to whatever is painted there. This probe makes that state visible
 * instead of guessing at it, which is what runs 5, 6 and 7 needed.
 */
async function probeRailRow(page) {
  return page.evaluate(`(() => {
    const button = document.querySelector('[data-tool-family="${FAMILY}"] [data-tool-command-id="${KEEP_ID}"]');
    if (!button) return { present: false };
    button.scrollIntoView({ block: "center", inline: "nearest" });
    const rect = button.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    const hit = document.elementFromPoint(cx, cy);
    const describe = (node) => (node
      ? node.tagName + (node.id ? "#" + node.id : "") + (node.dataset?.toolCommandId ? "#" + node.dataset.toolCommandId : "")
        + (typeof node.className === "string" && node.className ? "." + node.className.trim().split(/\\s+/)[0] : "")
      : null);
    let scroller = null;
    for (let current = button.parentElement; current; current = current.parentElement) {
      const style = getComputedStyle(current);
      if (current.scrollHeight > current.clientHeight + 1 && /(auto|scroll)/.test(style.overflowY)) {
        scroller = {
          node: describe(current),
          scrollTop: Math.round(current.scrollTop),
          scrollHeight: current.scrollHeight,
          clientHeight: current.clientHeight,
        };
        break;
      }
    }
    return {
      present: true,
      rect: { x: Math.round(rect.left), y: Math.round(rect.top), w: Math.round(rect.width), h: Math.round(rect.height) },
      viewport: { w: innerWidth, h: innerHeight },
      hit: describe(hit),
      ownsPoint: hit === button || button.contains(hit),
      scroller,
      rail: (() => {
        const strip = button.closest("[data-tool-rail]");
        const r = strip?.getBoundingClientRect() ?? null;
        return r ? { side: strip.dataset.toolRail ?? null, x: Math.round(r.left), w: Math.round(r.width), h: Math.round(r.height) } : null;
      })(),
    };
  })()`);
}

/**
 * Record every click the document sees, so a press that does nothing can be told apart from a press
 * that never reached the row. Page-side instrument, read back after the press; it is a witness
 * sensor, not product state, and it issues no request.
 */
async function armClickSensor(page) {
  await page.evaluate(`(() => {
    window.__cb34Clicks = [];
    document.addEventListener("click", (event) => {
      const row = event.target?.closest?.("[data-tool-rail-button]");
      window.__cb34Clicks.push({
        trusted: event.isTrusted,
        onRow: row?.dataset.toolCommandId ?? null,
        prevented: event.defaultPrevented,
        target: event.target?.tagName ?? null,
      });
      return true;
    }, true);
    return true;
  })()`);
}

async function readClickSensor(page) {
  return page.evaluate(`(() => ({ clicks: window.__cb34Clicks ?? null }))()`);
}

/**
 * Make the app write its own toolbar preference document.
 *
 * `cubi:workspace-toolbars:v2:<userId>` only exists after a customisation (readToolbarConfig falls
 * back to defaultToolbarConfig otherwise), and its key carries the session user id that the page
 * keeps in module scope - so the witness cannot name the key itself without inventing an identity.
 * It uses the product instead: the rail's own Customize button, then that menu's visibility row for
 * this family, off and back on, which reaches writeToolbarConfig through applyConfig ->
 * onToolbarConfigChange (apps/web/src/workspace-toolbar-view.ts:616, apps/web/src/main.ts:5763).
 *
 * The Customize button is *not* inside a family: railHtml renders it as a sibling of the families in
 * the rail's own `.cp-tool-rail-scroll` (workspace-toolbar-view.ts:156-158), so the anchor is
 * resolved from the family's containing scroll and tagged for the click. A run-8 lesson: the earlier
 * `[data-tool-family=…] [data-tool-rail-menu]` selector could never match.
 */
async function persistToolbarPreference(page) {
  const anchor = await page.evaluate(`(() => {
    const family = document.querySelector('[data-tool-family="${FAMILY}"]');
    const scroll = family?.closest(".cp-tool-rail-scroll") ?? null;
    const menu = scroll?.querySelector("[data-tool-rail-menu]") ?? null;
    if (!menu) return { found: false, railScroll: Boolean(scroll) };
    document.querySelectorAll("[data-cb34-rail-menu]").forEach((node) => node.removeAttribute("data-cb34-rail-menu"));
    menu.setAttribute("data-cb34-rail-menu", "1");
    return {
      found: true,
      railScroll: true,
      side: menu.closest("[data-tool-rail]")?.dataset.toolRail ?? null,
      label: menu.getAttribute("aria-label") ?? "",
      locked: menu.querySelector("svg")?.dataset.cpIcon ?? null,
    };
  })()`);
  assert(anchor.found, `the rail Customize button is not reachable from the ${FAMILY} family: ${JSON.stringify(anchor)}`);
  const toggle = `[data-tool-menu-action="toggle-family"][data-tool-family="${FAMILY}"]`;
  await clickRailRow(page, "[data-cb34-rail-menu]");
  await page.waitFor(`Boolean(document.querySelector(${JSON.stringify(toggle)}))`, "rail visibility menu row");
  await page.realClick(toggle);
  await sleep(450);
  const hidden = await page.evaluate(`(() => ({
    keys: Object.keys(localStorage).filter((key) => key.startsWith(${JSON.stringify(PREF_PREFIX)})),
    familyRendered: Boolean(document.querySelector('[data-tool-family="${FAMILY}"]')),
    menuStillOpen: Boolean(document.querySelector(${JSON.stringify(toggle)})),
  }))()`);
  await page.realClick(toggle);
  await sleep(450);
  const restored = await page.evaluate(`(() => ({
    familyRendered: Boolean(document.querySelector('[data-tool-family="${FAMILY}"] [data-tool-command-id="${KEEP_ID}"]')),
  }))()`);
  return { ...hidden, anchor, restored: restored.familyRendered };
}

/**
 * CB-62b: Help v26 Ch.2 closes the Administrator Toolbar section with "By default, this toolbar is not
 * displayed." (pages.txt:4106), and the registry now honours that (workspace-toolbar-registry.ts), so the family
 * this witness measures is off the rail when a workspace first opens. The harness takes the path the chapter
 * gives a user rather than seeding a preference key it does not own: the rail's Customize dialog lists every
 * toolbar with its visibility checkmark (workspace-toolbar-view.ts:760-761), and checking the row writes through
 * the same applyConfig path the menu does.
 */
async function showFamilyOnRail(page, familyId) {
  await page.evaluate(`(() => { document.querySelectorAll(".cp-tool-menu").forEach((menu) => menu.remove()); return true; })()`);
  const menuButton = await page.evaluate(`(() => {
    const menu = document.querySelector('[data-tool-rail="right"] [data-tool-rail-menu]');
    menu?.scrollIntoView({ block: "center", inline: "nearest" });
    return Boolean(menu);
  })()`);
  assert(menuButton, "the right rail exposes no Customize button");
  await page.realClick('[data-tool-rail="right"] [data-tool-rail-menu]');
  await page.waitFor(`Boolean(document.querySelector('[data-tool-menu-action="open-customize"]'))`, "rail customization menu", 5000);
  await clickRailRow(page, '[data-tool-menu-action="open-customize"]');
  await page.waitForSelector("dialog[data-tool-customize-dialog]", "Customize dialog", 6000);
  const row = `[data-tool-customize-family="${familyId}"] .cp-tool-customize-check`;
  const checked = await page.evaluate(`document.querySelector(${JSON.stringify(row)})?.getAttribute("aria-checked") ?? null`);
  assert(checked === "false", `${familyId} is not listed unchecked in Customize Toolbars: ${checked}`);
  await page.realClick(row);
  await page.waitFor(`Boolean(document.querySelector('[data-tool-family="${familyId}"]'))`, `${familyId} toolbar back on the rail`, 6000);
  await page.evaluate(`document.querySelector("dialog[data-tool-customize-dialog] [data-tool-customize-close]").click()`);
  await sleep(400);
}

/**
 * CB-62c: Ch.2's "Displays by default?" column is printed per button as well as per toolbar, and the Action Toolbar
 * table reads "No" for Currencies (pages.txt:4148), so showing the Administrator family is only half of what a
 * first-run workspace withholds. This walks the other half the way the chapter does - the toolbar's own Add or Remove
 * Buttons checklist, whose rows are `toggle-button` menuitems carrying `aria-checked`
 * (apps/web/src/workspace-toolbar-view.ts:339-353) - instead of writing a `cubi:workspace-toolbars:v2:<user>` key
 * this witness does not own. The row's state is read before it is pressed so a button the product already shows is
 * never toggled off, and the return value says which of the two happened.
 */
async function showButtonOnRail(page, familyId, commandId) {
  const clearMenus = `(() => { document.querySelectorAll(".cp-tool-menu").forEach((menu) => menu.remove()); return true; })()`;
  await page.evaluate(clearMenus);
  const trigger = await page.evaluate(`(() => {
    const button = document.querySelector('[data-tool-family="${familyId}"] [data-tool-add-remove]');
    button?.scrollIntoView({ block: "center", inline: "nearest" });
    return Boolean(button);
  })()`);
  assert(trigger, `the ${familyId} toolbar exposes no Add or Remove Buttons control`);
  await page.realClick(`[data-tool-family="${familyId}"] [data-tool-add-remove]`);
  await page.waitFor(`Boolean(document.querySelector('.cp-tool-menu[data-tool-menu="add-remove"]'))`,
    `${familyId} Add or Remove Buttons menu`, 5000);
  const row = `[data-tool-menu-action="toggle-button"][data-tool-family="${familyId}"][data-tool-command="${commandId}"]`;
  const listed = await page.evaluate(`document.querySelector(${JSON.stringify(row)})?.getAttribute("aria-checked") ?? null`);
  assert(listed !== null, `${commandId} is listed in neither state in the ${familyId} Add or Remove checklist`);
  if (listed === "true") {
    await page.evaluate(clearMenus);
    return { listed: "shown", pressed: false };
  }
  // Pressing the row re-renders the menu open (workspace-toolbar-view.ts:656-664), so the dismissal is deliberate.
  await clickRailRow(page, row);
  await page.waitFor(`Boolean(document.querySelector('[data-tool-family="${familyId}"] [data-tool-command-id="${commandId}"]'))`,
    `${commandId} back on the ${familyId} rail`, 6000);
  await page.evaluate(clearMenus);
  await sleep(300);
  return { listed: "hidden", pressed: true };
}

async function main() {
  let runtime = null;
  if (!baseUrl) {
    runtime = await startManagedRuntime();
    baseUrl = runtime.baseUrl;
  }
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  log(`preview: ${baseUrl}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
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
  page.cdp.on("Network.requestWillBeSent", (params) => {
    if (params.request.method === "GET" || params.request.method === "OPTIONS") return;
    if (!params.request.url.includes("/api/")) return;
    apiWrites.push({ method: params.request.method, url: params.request.url });
  });

  const report = {
    contract: "cubi-admin-currencies-rail-v26.v2",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    helpTopics: [
      "docs/reference/help/engineering-v26/pages.txt:3971-3975 (Action Toolbar - Administrator)",
      "docs/reference/help/engineering-v26/pages.txt:4148-4151 (Admin > Currencies)",
      "docs/reference/help/engineering-v26/pages.txt:2204 (Alt-A, C)",
      "docs/reference/help/engineering-v26/pages.txt:30247-30262 (Currencies dialog box)",
    ],
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    interactionWrites: apiWrites,
  };

  function writeReport() {
    report.scenarios = scenarios;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "admin-currencies-rail-v26.json"), json);
    writeFileSync(join(evidenceDir, "admin-currencies-rail-v26.json"), json);
  }

  try {
    await setViewport(page, 1440, 900);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    await sleep(700);
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    // The rail row is adminOnly (workspace-toolbar-registry.ts:378), so the witness runs as
    // the Administrator persona rather than the Planner used by the shortcut catalogue.
    const adminClicked = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll('button[name="role"][value="admin"]')][0]
        ?? [...document.querySelectorAll("form button")].find((item) => /^admin/i.test((item.textContent || "").trim()));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "Administrator login control is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await sleep(1500);
    await pinWorkspaceLanguage(page, "en");
    // CB-62b: Chapter 2 keeps the Administrator toolbar off a first-run rail, so show it before the rail census.
    await showFamilyOnRail(page, FAMILY);
    // CB-62c: the same chapter hides this one icon per button (pages.txt:4148), so the census below runs against the
    // rail a reader of Ch.2 would actually have built - toolbar shown, then the icon added back through its checklist.
    const railReveal = await showButtonOnRail(page, FAMILY, KEEP_ID);

    let census = null;

    await scenario("01", "the Administrator rail keeps exactly one enabled Currencies row bound to the shipped command", async () => {
      census = await railCensus(page);
      assert(census.familyRendered, `the ${FAMILY} family is not rendered on the rail`);
      assert(census.buttons.length >= 4, `${FAMILY} rail has ${census.buttons.length} rows`);
      assert(census.currencyRows.length === 1, `rail renders ${census.currencyRows.length} Currencies rows: ${JSON.stringify(census.currencyRows)}`);
      const row = census.currencyRows[0];
      assert(row.id === KEEP_ID, `the Currencies row is ${row.id}, not ${KEEP_ID}`);
      assert(row.command === KEEP_ID, `${KEEP_ID} carries data-desktop-command ${JSON.stringify(row.command)}`);
      assert(!row.disabled, `${KEEP_ID} renders disabled: reason ${JSON.stringify(row.reason)} title ${JSON.stringify(row.title)}`);
      assert(!row.reason, `${KEEP_ID} still states a denial reason: ${row.reason}`);
      assert(!DENIAL.test(row.title), `${KEEP_ID} tooltip denies a shipped dictionary: ${row.title}`);
      assert(row.visible, `${KEEP_ID} has no client rect`);
      assert(census.retired.length === 0, `the retired id renders in ${census.retired.length} nodes: ${JSON.stringify(census.retired)}`);
      assert(census.denialNodes.length === 0, `a currency denial survives: ${JSON.stringify(census.denialNodes)}`);
      assert(census.overflow <= 0, `the rail overflows the viewport by ${census.overflow}px`);
      // CB-62c: the checklist row had to read "not displayed" for this reveal to be worth witnessing. A default that
      // came back shown would mean Help's per-button column never reached cmd(), and the rail would be lying about
      // the first run this file now claims to walk.
      assert(railReveal.listed === "hidden", `${KEEP_ID} was listed "${railReveal.listed}" in the ${FAMILY} checklist, not hidden`);
      await capture(page, "01-administrator-rail-en");
      return {
        buttonCount: census.buttons.length,
        buttonIds: census.buttonIds,
        currenciesRow: row,
        retiredNodes: census.retired.length,
        denialNodes: census.denialNodes.length,
        firstRunChecklist: railReveal.listed,
        revealedThroughChecklist: railReveal.pressed,
        helpCite: { page: 46, line: 4148 },
      };
    });

    let adminState = null;
    let writesBeforeClick = 0;

    await scenario("02", "pressing that rail row opens Help's Currencies table in the Administration window", async () => {
      writesBeforeClick = apiWrites.length;
      // The rail row is replaced wholesale by each renderApp pass, so a press that lands while the
      // workspace is still settling is swallowed. Settle on the row owning the point it will be
      // pressed at - after scrolling it into its own rail, because a row with a valid rect outside
      // its scroller is not the element under that rect (the hit test returns the icon span inside
      // the button, so the predicate is containment, not identity).
      let geo = null;
      for (let attempt = 0; attempt < 20; attempt += 1) {
        geo = await probeRailRow(page);
        if (geo.ownsPoint) break;
        await sleep(400);
      }
      assert(geo.present, "the kept rail row is not in the DOM at press time");
      assert(geo.ownsPoint, `the rail row never owned its own press point: ${JSON.stringify(geo)}`);
      await armClickSensor(page);
      const railSelector = `[data-tool-family="${FAMILY}"] [data-tool-command-id="${KEEP_ID}"]`;
      const currenciesTab = `document.querySelector('[data-administration-page] [data-admin-body]')?.dataset.adminActiveTab === "currencies"`;
      let opened = false;
      let clickAttempts = 0;
      let stuck = null;
      let clickLog = null;
      for (let attempt = 0; attempt < 2; attempt += 1) {
        clickAttempts = attempt + 1;
        await clickRailRow(page, railSelector);
        try {
          await page.waitFor(currenciesTab, "administration window on the currencies tab", 12000);
          opened = true;
          break;
        } catch (error) {
          // Record what the press actually hit and what the document saw before trying again, so a
          // swallowed click is a measurement and not a silently retried flake.
          stuck = {
            error: error.message,
            geometry: await probeRailRow(page),
            sensor: await readClickSensor(page),
            ...(await page.evaluate(`(() => {
              const button = document.querySelector('[data-tool-family="${FAMILY}"] [data-tool-command-id="${KEEP_ID}"]');
              const rect = button?.getBoundingClientRect() ?? null;
              const hit = rect ? document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2) : null;
              const describe = (node) => (node ? node.tagName + (node.dataset?.toolCommandId ? "#" + node.dataset.toolCommandId : "") + (node.dataset?.toolRailButton !== undefined ? "[rail]" : "") + (node.className ? "." + String(node.className).split(" ")[0] : "") : null);
              return {
                buttonRect: rect ? { w: Math.round(rect.width), h: Math.round(rect.height), x: Math.round(rect.left), y: Math.round(rect.top) } : null,
                hitTarget: describe(hit),
                hitIsButton: Boolean(button) && (hit === button || button.contains(hit)),
                windowTabs: [...document.querySelectorAll("[data-window-tab]")].map((tab) => (tab.dataset.windowTab ?? "") + (tab.getAttribute("aria-selected") === "true" ? "*" : "")),
                administrationRendered: Boolean(document.querySelector("[data-administration-page]")),
                adminActiveTab: document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab ?? null,
              };
            })()`)),
          };
          await sleep(800);
        }
      }
      clickLog = await readClickSensor(page);
      assert(opened, `pressing the rail row did not open the currencies tab after ${clickAttempts} attempt(s): ${JSON.stringify(stuck)}`);
      adminState = await administrationState(page);
      assert(adminState.rendered, "the Administration page never rendered");
      assert(adminState.adminTab === "currencies", `landed on ${adminState.adminTab} instead of the currency table`);
      assert(adminState.activeWindowTabs.includes("administration"), `active window tabs: ${JSON.stringify(adminState.activeWindowTabs)}`);
      assert(!adminState.currencyError, `currency table reported ${adminState.currencyError}`);
      assert(adminState.currencyRows.length >= 1, `currency table rows ${JSON.stringify(adminState.currencyRows)}`);
      assert(adminState.currencyRows.filter((row) => row.base).length === 1, `base currency flagged on ${JSON.stringify(adminState.currencyRows.map((row) => row.id))}`);
      assert(adminState.closeControl, "the administration window exposes no close control");
      await capture(page, "02-currencies-table-from-rail");
      return {
        heading: adminState.heading,
        adminTab: adminState.adminTab,
        tabs: adminState.tabs,
        rows: adminState.currencyRows.map((row) => row.id),
        baseRow: adminState.currencyRows.find((row) => row.base)?.id ?? null,
        editControls: adminState.editControls,
        clickAttempts,
        rowGeometry: geo,
        pressClicks: clickLog?.clicks ?? null,
        firstPressStuck: stuck,
        clickWrites: apiWrites.slice(writesBeforeClick),
      };
    });

    await scenario("03", "the rail table is the dictionary GET /administration/currencies answers", async () => {
      const source = await page.evaluate(`(async () => {
        const response = await fetch(${JSON.stringify(`/api/projects/${PROJECT}/administration/currencies`)}, { credentials: "same-origin" });
        const body = await response.json().catch(() => null);
        return {
          status: response.status,
          contract: body?.contract_version ?? null,
          rows: Array.isArray(body?.currencies)
            ? body.currencies.map((row) => ({ id: row.currency_id ?? "", base: row.is_base === true }))
            : null,
        };
      })()`, { awaitPromise: true });
      assert(source.status === 200, `currency endpoint answered ${source.status}`);
      assert(Array.isArray(source.rows) && source.rows.length >= 1, `currency endpoint rows ${JSON.stringify(source)}`);
      const domRows = adminState.currencyRows.map((row) => row.id);
      const apiRows = source.rows.map((row) => row.id);
      assert(JSON.stringify(domRows) === JSON.stringify(apiRows), `rail table ${JSON.stringify(domRows)} != server ${JSON.stringify(apiRows)}`);
      assert(
        source.rows.find((row) => row.base)?.id === adminState.currencyRows.find((row) => row.base)?.id,
        `base currency disagrees: server ${JSON.stringify(source.rows.find((row) => row.base))} dom ${JSON.stringify(adminState.currencyRows.find((row) => row.base))}`,
      );
      return {
        endpointStatus: source.status,
        contractVersion: source.contract,
        serverRows: apiRows,
        domRows,
        serverBase: source.rows.find((row) => row.base)?.id ?? null,
      };
    });

    await scenario("04", "a stored preference naming the retired id degrades without losing the family", async () => {
      // The document has to be the app's own before it can be poisoned: write it through the rail
      // menu, then plant the retired id in the family the product just stored.
      const persist = await persistToolbarPreference(page);
      assert(persist.restored, "the rail menu did not bring the family back after the second toggle");
      const seeded = await page.evaluate(`(() => {
        const keys = Object.keys(localStorage).filter((key) => key.startsWith(${JSON.stringify(PREF_PREFIX)}));
        if (keys.length !== 1) return { keys, ok: false, reason: "expected exactly one toolbar preference key" };
        const key = keys[0];
        const raw = localStorage.getItem(key);
        const doc = raw ? JSON.parse(raw) : null;
        if (!doc || typeof doc !== "object" || !doc.workspaces) return { keys, ok: false, reason: "no stored toolbar document" };
        const workspace = doc.workspaces["project:${PROJECT}"];
        if (!workspace || !Array.isArray(workspace.families)) return { keys, ok: false, reason: "no stored workspace for ${PROJECT}" };
        const family = workspace.families.find((item) => item.id === "${FAMILY}");
        if (!family || !Array.isArray(family.buttons)) return { keys, ok: false, reason: "no stored ${FAMILY} family" };
        const before = family.buttons.map((button) => button.id);
        // The retired id is planted first so a preference that still honoured it would put a
        // second Currencies row at the head of the family instead of dropping it.
        family.buttons = [{ id: "${RETIRED_ID}", visible: true }, ...family.buttons];
        localStorage.setItem(key, JSON.stringify(doc));
        return { keys, ok: true, key, before, planted: "${RETIRED_ID}", stored: JSON.parse(localStorage.getItem(key)).workspaces["project:${PROJECT}"].families.find((f) => f.id === "${FAMILY}").buttons.map((b) => b.id) };
      })()`);
      assert(seeded.ok, `cannot seed the toolbar preference: ${seeded.reason} keys ${JSON.stringify(seeded.keys)} persist ${JSON.stringify(persist)}`);
      assert(seeded.stored.includes(RETIRED_ID), "the planted id is not in the stored document after the write");
      const writesBeforeReload = apiWrites.length;
      await page.reload(`[data-tool-family="${FAMILY}"] [data-tool-command-id="${KEEP_ID}"]`, "rail after the reload");
      await sleep(900);
      const after = await railCensus(page);
      assert(after.currencyRows.length === 1, `after the stale preference the rail has ${after.currencyRows.length} Currencies rows`);
      assert(after.currencyRows[0].id === KEEP_ID, `the surviving row after the stale preference is ${after.currencyRows[0].id}`);
      assert(!after.buttonIds.includes(RETIRED_ID), `the stale id rendered: ${JSON.stringify(after.buttonIds)}`);
      assert(after.retired.length === 0, `the stale id renders in ${after.retired.length} nodes`);
      assert(after.buttons.length >= census.buttons.length, `the family lost rows: ${after.buttons.length} after vs ${census.buttons.length} before`);
      const cleaned = await page.evaluate(`(() => {
        const key = Object.keys(localStorage).find((item) => item.startsWith(${JSON.stringify(PREF_PREFIX)}));
        const doc = JSON.parse(localStorage.getItem(key));
        const family = doc.workspaces["project:${PROJECT}"].families.find((item) => item.id === "${FAMILY}");
        return { stored: family.buttons.map((button) => button.id) };
      })()`);
      await capture(page, "04-stale-preference-rail-en");
      const reloadWrites = apiWrites.slice(writesBeforeReload);
      // A reload of the workspace re-opens the project, so "issued no request" was never the claim.
      // The claim is that degrading the stale preference costs no server round-trip: it is dropped
      // in normalizeButton, and no toolbar/preference endpoint is consulted (apps/web/src/
      // workspace-toolbar-config.ts has no server mirror, unlike activity layouts).
      const preferenceWrites = reloadWrites.filter((item) => /toolbar|preference|customization|workspace-config/i.test(item.url));
      assert(preferenceWrites.length === 0, `the stale preference cost a server call: ${JSON.stringify(preferenceWrites)}`);
      return {
        preferenceKeyShape: seeded.key.replace(/:[^:]*$/, ":<local-user>"),
        preferenceWrittenByUi: persist.keys.length,
        beforeIds: seeded.before,
        planted: seeded.planted,
        afterButtonIds: after.buttonIds,
        afterCurrencies: after.currencyRows,
        storedIdsAfterLoad: cleaned.stored,
        railMenuAnchor: persist.anchor ?? null,
        reloadWrites,
        preferenceWrites: preferenceWrites.length,
      };
    });

    await scenario("05", "fa/RTL renders the same single enabled Currencies row", async () => {
      await pinWorkspaceLanguage(page, "fa");
      await sleep(700);
      const fa = await railCensus(page);
      assert(fa.familyRendered, `the ${FAMILY} family is missing in fa`);
      assert(fa.currencyRows.length === 1, `fa rail has ${fa.currencyRows.length} Currencies rows: ${JSON.stringify(fa.currencyRows.map((row) => row.label))}`);
      assert(fa.currencyRows[0].label === "ارزها", `fa label is ${JSON.stringify(fa.currencyRows[0].label)}`);
      assert(fa.currencyRows[0].id === KEEP_ID, `fa row id is ${fa.currencyRows[0].id}`);
      assert(!fa.currencyRows[0].disabled, "the fa row is greyed while the dictionary is served");
      assert(fa.retired.length === 0, `the retired id renders in fa: ${JSON.stringify(fa.retired)}`);
      assert(fa.denialNodes.length === 0, `a currency denial survives in fa: ${JSON.stringify(fa.denialNodes)}`);
      assert(fa.overflow <= 0, `fa rail overflows by ${fa.overflow}px`);
      await capture(page, "05-administrator-rail-fa");
      await pinWorkspaceLanguage(page, "en");
      await sleep(500);
      return {
        label: fa.currencyRows[0].label,
        direction: fa.direction,
        railDirection: fa.railDirection,
        overflow: fa.overflow,
        disabled: fa.currencyRows[0].disabled,
        buttonCount: fa.buttons.length,
        retiredNodes: fa.retired.length,
      };
    });

    await scenario("06", "the run issues no exception, console error, 5xx or project-data write", async () => {
      const projectWrites = apiWrites.filter((entry) => /\/activities|\/global-change|\/layout-revisions|\/dissolve|\/workbook/.test(entry.url));
      const unexpected = apiWrites.filter((entry) => /\/administration\/currencies/.test(entry.url));
      assert(exceptions.length === 0, `exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
      assert(apiFailures.length === 0, `api failures: ${JSON.stringify(apiFailures.slice(0, 3))}`);
      assert(projectWrites.length === 0, `project-data writes: ${JSON.stringify(projectWrites)}`);
      assert(unexpected.length === 0, `the currency dictionary was written by this witness: ${JSON.stringify(unexpected)}`);
      return { writes: apiWrites, writeCount: apiWrites.length };
    });

    report.status = "passed";
  } catch (error) {
    report.status = "failed";
    report.failure = { message: error instanceof Error ? error.message : String(error), stack: error instanceof Error ? error.stack : null };
    log(`\nFAIL ${report.failure.message}`);
    try {
      await capture(page, "99-failure");
    } catch {}
  } finally {
    writeReport();
    // The exit code follows the recorded scenario results, not the last log line: an earlier
    // run of this family of harnesses wrote "all passed" and still exited non-zero on a late
    // rejection, so the handler below records that rejection instead of hiding it.
    process.exitCode = report.failed || report.status === "failed" ? 1 : 0;
    log(`\nAdmin currencies rail suite: ${scenarios.filter((s) => s.status === "pass").length}/${scenarios.length} passed`);
    log(`Evidence: ${join(evidenceDir, "admin-currencies-rail-v26.json")}`);
    try { page?.cdp?.close(); chrome?.cdp?.close(); await chrome?.stop?.(); }
    catch (cleanupError) { log(`cleanup: ${cleanupError && cleanupError.message ? cleanupError.message : cleanupError}`); }
    // WB-02's teardown, for the preview this harness had to start for itself.
    try { if (runtime) await runtime.stop(); }
    catch (cleanupError) { log(`preview cleanup: ${cleanupError && cleanupError.message ? cleanupError.message : cleanupError}`); }
  }
}

process.on("unhandledRejection", (reason) => {
  log(`LATE_REJECTION: ${reason instanceof Error ? reason.stack ?? reason.message : String(reason)}`);
  process.exitCode = 1;
});

main().catch((error) => {
  log(`\nE2E FAILED: ${error instanceof Error ? error.stack ?? error.message : String(error)}`);
  process.exitCode = 1;
});
