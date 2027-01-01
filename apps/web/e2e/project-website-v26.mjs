#!/usr/bin/env node
/**
 * PUB-001 browser witness: Tools ▸ Publish ▸ Project Web Site over `p6-project-website.v1`.
 *
 * Help v26 authority (G57535-02 Ch.10 "Publishing Project Web sites", printed pp.1-5 of 5):
 * - "Project Web Site Publisher": publish project plans in HTML format with the default template
 *   (scheme) or a saved one.
 * - "Publish projects as Web sites" (p.2-3): General (Web Site Name, Description, Publish
 *   Directory, Scheme), Topics, and Publish.
 * - "Customize a Project Website" / Save As (p.4): saving under an existing scheme name replaces
 *   it, a new name saves a separate scheme.
 * - "Delete a Project Website scheme" (p.5): delete a scheme; the built-in Default stays.
 * - "Publish projects as Web site" Reports tab (printed p. 3 of 5 step 10, controls at printed p. 129
 *   of 187): the "Include in project web site" tick and the Report Name list. The chapter's own
 *   "Publish reports on a Project Website" procedure (printed p. 3 of 5, :22872) marks that tick
 *   (:22878) and assigns the names (:22879-22880), and its step 7 (printed p. 4 of 5,
 *   :22892-22894) closes with "The reports are added to the project Web site's HTML folder.", so the leg
 *   reads them back from the served site. The preview project starts with no stored definition, which is
 *   why the leg creates and runs one through the product's own report routes rather than seeding the
 *   database: the site publishes what the project stored, so the witness has to store it the way the
 *   project does.
 * - "Customize a Project Website" (printed p. 4 of 5, :22897-22909) and the two Display Properties tabs
 *   (Splash :36581-36589, printed p. 167 of 187; Main Form :33040-33049, printed p. 97 of 187): select an
 *   element by the Item field or by a click in the sample area, set its lines, Save As. Scenario 08 does
 *   that to two elements and reads the stored map back; scenario 09 publishes the scheme and reads the
 *   element's rule out of the served page, then has the dialog refuse an out-of-range Size by name.
 *   Help opens this through an Edit Scheme button on the General tab (:31954); here the eight lines live in
 *   the publisher dialog itself, which is a shape difference the divergence note states rather than a gap.
 *
 * The unit suites prove the API client and the page state machine
 * (`project-website-api.test.ts`, `workspace-project-website.test.ts`); this file proves the
 * served part: that Tools ▸ Publish ▸ Project Web Site opens the publisher dialog on the preview
 * runtime, that Publish renders a real static site fetched back from its own route, that Edit and
 * republish rewrites the served file, that Save Scheme / Delete Scheme add and remove a scheme
 * while Default stays, and that deleting the site removes only that site. Nothing is mocked: the
 * runtime is `ensurePreview` (a temporary SQLite preview on a free port with `--reset`), the
 * session is the product's admin persona, and every asserted value is painted in the DOM or read
 * back from the route the page itself calls. The report lands in the gitignored `e2e/artifacts/`
 * tree, per the owner's 2026-12-18 directive.
 *
 * Usage:
 *   CUBI_PYTHON="<abs interpreter>" node apps/web/e2e/project-website-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4173 node apps/web/e2e/project-website-v26.mjs
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, artifactsDir, gitHead, launchChrome, pinWorkspaceLanguage, waitForHttp } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const suiteName = "project-website-v26";
const outDir = join(artifactsDir, suiteName);
mkdirSync(outDir, { recursive: true });

const PROJECT = "preview-rps-01";
const SITE_NAME = "Witness Site";
const SITE_NAME_EDITED = "Witness Site Edited";
const GRAPHICS_SITE_NAME = "Riverside Graphics Witness";
const GRAPHICS_SITE_DIRECTORY = "row79-graphics";
const REPORTS_SITE_NAME = "Riverside Reports Witness";
const REPORTS_SITE_DIRECTORY = "row86-reports";
// The definition this leg stores through the report routes, so the Reports tab has something true to
// offer: a preview database starts with no definitions of its own.
const REPORT_ID = `E2E-PW-RPT-${Date.now().toString(36).toUpperCase()}`;
const SITE_DIRECTORY = "row79-witness-site";
const SCHEME_NAME = "Witness Scheme";
// PUB-001d: the scheme whose element lines this run edits, and the site published with it so the served
// page - not the dialog - is what answers for the rule.
const ELEMENT_SCHEME_NAME = "Element Witness Scheme";
const ELEMENT_SITE_NAME = "Riverside Element Witness";
const ELEMENT_SITE_DIRECTORY = "row86-elements";
const ELEMENT_STYLE = { color: "#123456", format_color: "#abcdef", x: "3", y: "5", font: "serif", size: "22" };
// Help's Font line offers names; the published page writes a stack. This is the serif stack of the renderer's
// own table (`src/construction_pm/project_website.py:913-917`), written out here rather than imported so the
// witness cannot agree with the client about a value the server never paints.
const SERIF_STACK = "Georgia, 'Times New Roman', serif";
const ELEMENT_SAMPLE_STYLE = [
  `background:${ELEMENT_STYLE.color}`,
  `color:${ELEMENT_STYLE.format_color}`,
  `position:relative;left:${ELEMENT_STYLE.x}px;top:${ELEMENT_STYLE.y}px`,
  `font-family:${SERIF_STACK}`,
  `font-size:${ELEMENT_STYLE.size}px`,
  "font-weight:700",
].join(";");
// The eight lines, in the order Help prints them for both tabs (Splash `pages.txt:36582-36589`,
// Main Form `:33041-33049`): Item, Color, Location, Font, Size, Color, B, I.
const ELEMENT_LINE_ORDER = "item,color,location,font,size,format_color,bold,italic";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...details });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
    return details;
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `${suiteName}/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`e2e/artifacts/${file}`);
  return file;
}

async function openMenu(page, menu) {
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu=${JSON.stringify(menu)}]');
    if (!trigger) return false;
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return true;
  })()`);
  assert(opened, `menu trigger missing: ${menu}`);
  await sleep(250);
}

async function openPublisher(page) {
  await openMenu(page, "tools");
  const triggerOpened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-submenu-trigger="tools.publish"]');
    if (!trigger) return false;
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return true;
  })()`);
  assert(triggerOpened, "Tools ▸ Publish submenu trigger is missing");
  // The row this leg clicks is painted by a flyout that opens on the frame after the trigger is expanded, and
  // it is gone again by the next read. A fixed sleep lost it (3 of the 6 local runs of this unit failed here),
  // and waiting for it in a *separate* read lost it too: the wait passed and the click that followed it still
  // found nothing. Check and click therefore happen inside one read, under HS-029's rule — an explicit budget,
  // and the time spent recorded for the artifact.
  const waitingAt = Date.now();
  const clicked = await page.waitFor(`(() => {
    const item = [...document.querySelectorAll('[data-desktop-command="tools.publish.site"]')]
      .find((entry) => entry.getClientRects().length > 0);
    if (!item || item.hasAttribute("disabled")) return false;
    item.click();
    return true;
  })()`, "Tools ▸ Publish ▸ Project Web Site painted, enabled and clicked", 15000);
  const menuWaitMs = Date.now() - waitingAt;
  assert(clicked === true, "Tools ▸ Publish ▸ Project Web Site was never painted, enabled and clicked");
  await page.waitForSelector("[data-project-website-dialog]", "Project Web Site Publisher dialog", 20000);
  await page.waitFor(`(() => {
    const dialog = document.querySelector("[data-project-website-dialog]");
    return Boolean(dialog && dialog.querySelector("[data-pw-root]") && !dialog.querySelector("[data-pw-loading]"));
  })()`, "publisher listing loaded", 30000);
  await sleep(500);
  return { menuWaitMs };
}

async function dialogState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector("[data-project-website-dialog]");
    if (!dialog) return null;
    const text = (selector) => (dialog.querySelector(selector)?.textContent || "").replace(/\\s+/g, " ").trim();
    return {
      present: true,
      heading: text("[data-project-website-heading]"),
      privilege: text("[data-pw-privilege]"),
      divergence: text("[data-pw-divergence]"),
      notice: text("[data-pw-notice]"),
      noticeState: dialog.querySelector("[data-pw-notice]")?.getAttribute("data-state") ?? null,
      editing: (dialog.querySelector("[data-pw-editing]")?.getAttribute("data-pw-editing") ?? "") || null,
      empty: Boolean(dialog.querySelector("[data-pw-empty]")),
      sites: [...dialog.querySelectorAll("[data-pw-site-row]")].map((row) => ({
        id: row.getAttribute("data-pw-site-row"),
        cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").replace(/\\s+/g, " ").trim()),
        openHref: row.querySelector("[data-pw-open]")?.getAttribute("href") ?? null,
      })),
      schemes: [...dialog.querySelectorAll("[data-pw-scheme-row]")].map((row) => ({
        id: row.getAttribute("data-pw-scheme-row"),
        cells: [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").replace(/\\s+/g, " ").trim()),
        deleteDisabled: Boolean(row.querySelector("[data-pw-delete-scheme]")?.disabled),
      })),
      graphics: (() => {
        const group = dialog.querySelector("[data-pw-graphics]");
        if (!group) return null;
        const tick = group.querySelector('[data-pw-flag="include_graphics"]');
        return {
          legend: (group.querySelector("legend")?.textContent || "").replace(/\\s+/g, " ").trim(),
          legendHtml: (group.querySelector("legend")?.outerHTML || "").slice(0, 160),
          include: Boolean(tick?.checked),
          tickDisabled: Boolean(tick?.disabled),
          boxes: [...group.querySelectorAll("[data-pw-layout]")].map((box) => ({
            id: box.dataset.pwLayout,
            checked: Boolean(box.checked),
            disabled: Boolean(box.disabled),
          })),
          empty: [...group.querySelectorAll("[data-pw-graphics-empty]")].map((node) => node.dataset.pwGraphicsEmpty),
          note: (group.querySelector("[data-pw-graphics-note]")?.textContent || "").replace(/\\s+/g, " ").trim(),
        };
      })(),
      reports: (() => {
        const group = dialog.querySelector("[data-pw-reports]");
        if (!group) return null;
        const tick = group.querySelector('[data-pw-flag="include_reports"]');
        return {
          legend: (group.querySelector("legend")?.textContent || "").replace(/\\s+/g, " ").trim(),
          legendHtml: (group.querySelector("legend")?.outerHTML || "").slice(0, 160),
          include: Boolean(tick?.checked),
          tickDisabled: Boolean(tick?.disabled),
          boxes: [...group.querySelectorAll("[data-pw-report]")].map((box) => ({
            id: box.dataset.pwReport,
            checked: Boolean(box.checked),
            disabled: Boolean(box.disabled),
            stamp: (box.closest("label")?.textContent || "").replace(/\\s+/g, " ").trim(),
          })),
          empty: Boolean(group.querySelector("[data-pw-reports-empty]")),
          note: (group.querySelector("[data-pw-reports-note]")?.textContent || "").replace(/\\s+/g, " ").trim(),
        };
      })(),
      elements: (() => {
        const group = dialog.querySelector("[data-pw-elements]");
        if (!group) return null;
        const lineName = (node) => node.getAttribute("data-pw-element-line");
        return {
          state: group.getAttribute("data-state"),
          legend: (group.querySelector("legend")?.textContent || "").replace(/\\s+/g, " ").trim(),
          legendHtml: (group.querySelector("legend")?.outerHTML || "").slice(0, 160),
          unavailable: (group.querySelector("[data-pw-elements-unavailable]")?.textContent || "").replace(/\\s+/g, " ").trim(),
          selected: group.getAttribute("data-pw-selected-element") ?? null,
          lines: [...group.querySelectorAll("[data-pw-element-line]")].map(lineName),
          selectValue: group.querySelector("[data-pw-element-item]")?.value ?? null,
          items: [...group.querySelectorAll("[data-pw-element-item] option")].map((option) => ({
            value: option.value,
            label: (option.textContent || "").replace(/\\s+/g, " ").trim(),
            tab: option.parentElement?.getAttribute("label") ?? null,
          })),
          controls: [...group.querySelectorAll("[data-pw-element-field]")].map((node) => ({
            field: node.dataset.pwElementField,
            kind: node.tagName === "SELECT" ? "select" : node.type,
            answer: node.tagName === "INPUT" && node.type === "checkbox" ? node.checked : node.value,
            disabled: Boolean(node.disabled),
          })),
          limits: (group.querySelector("[data-pw-element-limits]")?.textContent || "").replace(/\\s+/g, " ").trim(),
          rule: (group.querySelector("[data-pw-element-rule]")?.textContent || "").replace(/\\s+/g, " ").trim(),
          tab: group.querySelector("[data-pw-sample]")?.getAttribute("data-tab") ?? null,
          sample: [...group.querySelectorAll("[data-pw-sample-item]")].map((button) => ({
            element: button.dataset.pwSampleItem,
            selected: button.classList.contains("is-selected"),
            style: button.getAttribute("style") ?? "",
          })),
        };
      })(),
      publishDisabled: Boolean(dialog.querySelector('[data-pw-action="publish"]')?.disabled),
      readOnly: Boolean(dialog.querySelector("[data-pw-read-only]")),
    };
  })()`);
}

/**
 * Read the dialog twice and answer only when two consecutive reads agree.
 *
 * The panel repaints the whole host on each state change, so a single read can describe a frame the
 * operator never saw; two identical reads describe a painted state. What this rule does NOT do is cure
 * the red it was first written against: run 51898904977 (`b68d3eb0d`) and run 51929978959 (`e04129086`)
 * both scored `graphics legend is "Graphic"` from settled frames, so that value is not a paint race, and
 * `labelDiagnosis` below is what has to explain it. Nothing here softens an assertion: the settled state
 * is what the following `assert` calls compare against, and an unsettled dialog answers its last read.
 *
 * Run 52028346353 (`3a6c6ae13`) settled on `observed="Graphic"` and then painted `<legend>Graphics</legend>`
 * with one text node and a served bundle carrying zero `Graphic(?!s)`, so the value and the page are both known
 * and only the distance between them is not. Three dispatches have now failed at this one assertion in this one
 * scenario, which is not what a race does: a race misses on some runs. PWRC-20 therefore keeps every read the
 * rule made - its elapsed offset, its legend, and the legend's own markup from the same evaluate - and reports
 * that timeline beside the mismatch. The trace is attached only after the last comparison, so adding it cannot
 * change what the rule decides, and scenario 01 books it even when it passes.
 */
async function settledDialogState(page, { attempts = 10, gapMs = 200 } = {}) {
  const trace = [];
  const stamp = (read, ms) =>
    trace.push({
      ms,
      graphics: read?.graphics?.legend ?? null,
      graphicsHtml: read?.graphics?.legendHtml ?? null,
      reports: read?.reports?.legend ?? null,
    });
  let previous = await dialogState(page);
  stamp(previous, 0);
  for (let step = 0; step < attempts; step += 1) {
    await sleep(gapMs);
    const next = await dialogState(page);
    stamp(next, (step + 1) * gapMs);
    if (JSON.stringify(next) === JSON.stringify(previous)) {
      next.trace = trace;
      return next;
    }
    previous = next;
  }
  previous.trace = trace;
  return previous;
}

/**
 * What the page actually holds when a visible label disagrees with the shipped source.
 *
 * `apps/web/src/workspace-project-website.ts:388` paints `<legend>Graphics</legend>`, and no tracked file
 * and no commit in this repository's history carries a singular "Graphic" literal — yet two CI dispatches
 * on two different heads read exactly that. Nothing in the tree explains the value, so the witness reports
 * the page instead of guessing at it: the group's markup, the legend's child nodes, every legend in the
 * dialog, and the served bundle counted for both spellings. Called only from the red path, so a green run
 * never pays the fetch, and the assertion it accompanies stays exactly as hard as it was.
 */
async function labelDiagnosis(page, groupAttribute) {
  const painted = await page.evaluate(`(() => {
    const dialog = document.querySelector("[data-project-website-dialog]");
    const groups = [...(dialog ? dialog.querySelectorAll("[${groupAttribute}]") : [])];
    const legend = groups.length ? groups[0].querySelector("legend") : null;
    return {
      groups: groups.length,
      legendOuter: legend ? legend.outerHTML.slice(0, 240) : null,
      legendNodes: legend
        ? [...legend.childNodes].map((node) => node.nodeType + ":" + JSON.stringify(node.nodeValue ?? node.nodeName))
        : [],
      legends: [...(dialog ? dialog.querySelectorAll("legend") : [])].map((node) => node.textContent),
      groupHead: groups.length ? groups[0].outerHTML.slice(0, 320) : null,
      scripts: [...document.scripts].map((tag) => tag.getAttribute("src") ?? "").filter(Boolean),
    };
  })()`);
  const served = await page.evaluate(`(async () => {
    const tag = [...document.scripts].find((item) => (item.src || "").includes("main.bundle"));
    if (!tag) return { reason: "the page carries no main.bundle script tag" };
    const response = await fetch(tag.src);
    const text = await response.text();
    return {
      status: response.status,
      url: tag.src,
      bytes: text.length,
      graphicsPlural: text.split("Graphics").length - 1,
      graphicSingular: (text.match(/Graphic(?!s)/g) || []).length,
    };
  })()`, { awaitPromise: true });
  return { painted, served };
}

async function assertLegend(page, groupAttribute, observed, expected, label, sameReadHtml = null, trace = null) {
  if (observed === expected) return;
  const why = await labelDiagnosis(page, groupAttribute);
  assert(
    false,
    `${label} is ${JSON.stringify(observed)}, not ${JSON.stringify(expected)}; the same read held ` +
      `${JSON.stringify(sameReadHtml)}; settle reads ${JSON.stringify(trace)}; painted ${JSON.stringify(why)}`,
  );
}

/** What the sample area paints for one item, from a dialog read (`dialogState().elements.sample`). */
function sampleStyleOf(state, element) {
  return state?.elements?.sample?.find((row) => row.element === element)?.style;
}

async function waitForNotice(page, predicate, label, timeoutMs = 20000, settleGapMs = 250) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await dialogState(page);
    // PWRC-20's settle rule, applied to the notice rather than to a caption. The product writes the notice
    // before it re-reads the register (`workspace-project-website.ts:800-814` sets `state.notice`, then
    // awaits `load()`), and a refresh keeps the old rows on screen because the loading paragraph only paints
    // while nothing has ever loaded (`:221-223`). So a poll can answer "Published" over the pre-publish
    // listing — which on a fresh database is no rows at all. A state is only returned once two reads
    // `settleGapMs` apart are identical, and a state that never settles is a TIMEOUT, not a silent retry.
    if (last?.notice && predicate(last)) {
      const settled = JSON.stringify(last);
      const started = Date.now();
      await sleep(settleGapMs);
      const again = await dialogState(page);
      if (JSON.stringify(again) === settled) {
        again.noticeSettledAfterMs = Date.now() - started;
        return again;
      }
      last = again;
    }
    await sleep(300);
  }
  throw new Error(`TIMEOUT waiting for ${label}; notice=${JSON.stringify(last?.notice)} state=${last?.noticeState}`);
}

async function setTextField(page, selector, value) {
  await page.setInput(selector, value);
  await sleep(350);
}

async function clickAction(page, selector) {
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(selector)});
    if (!button || button.disabled) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${selector} is missing or disabled`);
  await sleep(400);
}

/**
 * Click one item inside the Display Properties sample area — "Item: Select the item you want to customize, or
 * click the item in the sample area" (printed p. 167 of 187, ``pages.txt:36582``).
 *
 * The item is found by walking `[data-pw-sample-item]` and comparing the dataset, not by a literal
 * `[data-pw-sample-item="splash-text"]` selector: those ids are the publisher's inventory
 * (`src/construction_pm/project_website.py:104-112`), never a string the web sources write, so a literal pair
 * would be a value no source can resolve. The red message names what the sample actually offered, which is the
 * difference between "the item is gone" and "the click missed".
 */
async function clickSampleItem(page, element) {
  const result = await page.evaluate(`(() => {
    const dialog = document.querySelector("[data-project-website-dialog]");
    if (!dialog) return { clicked: false, reason: "no dialog", offered: [] };
    const rows = [...dialog.querySelectorAll("[data-pw-sample-item]")];
    const button = rows.find((row) => row.dataset.pwSampleItem === ${JSON.stringify(element)});
    if (!button) return { clicked: false, reason: "not offered", offered: rows.map((row) => row.dataset.pwSampleItem) };
    if (button.disabled) return { clicked: false, reason: "disabled", offered: rows.map((row) => row.dataset.pwSampleItem) };
    button.click();
    return { clicked: true, reason: null, offered: rows.map((row) => row.dataset.pwSampleItem) };
  })()`);
  assert(result.clicked, `the sample area: ${result.reason} for ${JSON.stringify(element)}, offered ${JSON.stringify(result.offered)}`);
  await sleep(400);
}

async function fetchResource(page, url) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(url)});
    const text = await response.text();
    return {
      status: response.status,
      contentType: response.headers.get("content-type") ?? "",
      bytes: text.length,
      text: text.slice(0, 200000),
    };
  })()`, { awaitPromise: true });
}

/** A same-origin call the product's own routes answer, shaped as the report harness's helper is. */
async function apiCall(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json", "Idempotency-Key": "e2e-website-" + Math.random().toString(36).slice(2) },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
}

async function listing(page) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${PROJECT}/p6/project-websites`)});
    const body = await response.json().catch(() => null);
    return { status: response.status, body };
  })()`, { awaitPromise: true });
}

async function main() {
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health)}`);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });

  const report = {
    contract: "cubi-project-website-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  let threw = null;
  let siteId = null;
  let siteHref = null;
  let schemeId = null;
  let elementSchemeId = null;
  let elementSchemeRevision = null;
  let plainPages = 0;
  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(300);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    const adminClicked = await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "admin persona login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project chooser", 60000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 60000);
    // The publisher's wording is asserted in English below; the workspace default locale is the
    // user's stored choice, so the driver pins it through the control a user would use.
    await pinWorkspaceLanguage(page, "en");
    await sleep(2500);

    await scenario("01", "Tools ▸ Publish ▸ Project Web Site opens the publisher dialog on p6-project-website.v1 with the Default scheme protected", async () => {
      const openedMenu = await openPublisher(page);
      const state = await settledDialogState(page);
      assert(state?.present, "the publisher dialog did not open");
      assert(state.heading === "Project Web Site Publisher", `dialog heading is ${JSON.stringify(state.heading)}`);
      assert(state.privilege === "p6-project-website.v1 · project.publish_project_website", `privilege line is ${JSON.stringify(state.privilege)}`);
      // The note may still disclose what is NOT built, but it may not claim a tab this dialog paints:
      // printed p. 3 of 5 makes Graphics (step 9) and Reports (step 10) part of the procedure, and printed
      // p. 4 of 5 (``pages.txt:22897-22909``) is the element dialog, so all three of those exist here.
      assert(!state.divergence.includes("Graphics and Reports"), `divergence note still claims the Graphics gap: ${JSON.stringify(state.divergence)}`);
      assert(!state.divergence.includes("Reports tab and per-element scheme editing are not built"), `divergence note still claims the Reports gap: ${JSON.stringify(state.divergence)}`);
      // PUB-001d built the last one: printed p. 4 of 5 steps 2-7 (``pages.txt:22897-22909``) are the element
      // dialog, and the note may no longer disclose a gap the dialog paints controls for. What it must still
      // say is the shape Help does not have: Location moves the element's own box, it does not add a graphic.
      assert(!state.divergence.includes("per-element scheme editing is not built"), `divergence note still claims the element gap: ${JSON.stringify(state.divergence)}`);
      assert(state.divergence.includes("edits a scheme element by element"), `divergence note is ${JSON.stringify(state.divergence)}`);
      const openedGraphics = state.graphics;
      assert(openedGraphics, "the publisher dialog carries no Graphics group");
      await assertLegend(
        page,
        "data-pw-graphics",
        openedGraphics.legend,
        "Graphics",
        "graphics legend",
        openedGraphics.legendHtml,
        state.trace,
      );
      assert(openedGraphics.include === false, "the Graphics tab arrived switched on");
      assert(openedGraphics.boxes.length > 0, `no layout was offered to assign: ${JSON.stringify(openedGraphics)}`);
      assert(openedGraphics.boxes.every((box) => box.disabled), "layout boxes are live before the tab is switched on");
      const openedReports = state.reports;
      assert(openedReports, "the publisher dialog carries no Reports group");
      await assertLegend(
        page,
        "data-pw-reports",
        openedReports.legend,
        "Reports",
        "reports legend",
        openedReports.legendHtml,
        state.trace,
      );
      assert(openedReports.include === false, "the Reports tab arrived switched on");
      // Help printed p. 3 of 5 step 10 is the assignment; the preview project has nothing stored yet, so
      // the tab says so rather than painting a box the operator could tick and the site could not fill.
      assert(openedReports.boxes.length === 0 && openedReports.empty, `the Reports tab arrived pre-filled: ${JSON.stringify(openedReports)}`);
      assert(state.readOnly === false, "the admin persona is refused the publisher privilege");
      assert(state.publishDisabled === false, "Publish is disabled for the admin persona");
      // The Display Properties section is the third panel this dialog owes the chapter, so its arrival is
      // booked here. The legend is compared to the markup from the same read (PWRC-20's rule) but not through
      // `assertLegend`: that leg's served-bundle counts are the Graphics spellings and would say nothing about
      // this caption. `labelDiagnosis` belongs to line 3's next witness, not to this unit.
      const openedElements = state.elements;
      assert(openedElements, "the publisher dialog carries no Display Properties section");
      assert(
        openedElements.legend === "Display Properties",
        `Display Properties legend is ${JSON.stringify(openedElements.legend)}, not "Display Properties"; ` +
          `the same read held ${JSON.stringify(openedElements.legendHtml)}; settle reads ${JSON.stringify(state.trace)}`,
      );
      assert(
        openedElements.state === "ready",
        `the element panel states ${JSON.stringify(openedElements.state)}: ${JSON.stringify(openedElements.unavailable)}`,
      );
      assert(
        openedElements.lines.join(",") === ELEMENT_LINE_ORDER,
        `the eight lines are ${JSON.stringify(openedElements.lines)}, not Help's printed order ${ELEMENT_LINE_ORDER}`,
      );
      assert(
        openedElements.items.length === 7,
        `the Item field offers ${JSON.stringify(openedElements.items.map((item) => item.value))}`,
      );
      assert(
        openedElements.controls.every((row) => !row.disabled),
        `the element controls are dead on arrival: ${JSON.stringify(openedElements.controls)}`,
      );
      const defaultScheme = state.schemes.find((scheme) => scheme.id === "default");
      assert(defaultScheme, `no Default scheme is listed: ${JSON.stringify(state.schemes.map((s) => s.id))}`);
      assert(defaultScheme.deleteDisabled, "the built-in Default scheme's Delete button is enabled");
      await capture(page, "01-publisher-dialog");
      return {
        heading: state.heading,
        privilege: state.privilege,
        schemes: state.schemes.map((s) => s.id),
        menuWaitMs: openedMenu.menuWaitMs,
        graphicsOffered: openedGraphics.boxes.length,
        reportsOffered: openedReports.boxes.length,
        reportsEmpty: openedReports.empty,
        elementsOffered: openedElements.items.length,
        elementLines: openedElements.lines,
        legendReads: state.trace,
      };
    });

    await scenario("02", "Publish renders a static site that is listed and fetched back from its own route", async () => {
      const before = await dialogState(page);
      await setTextField(page, '[data-pw-field="name"]', SITE_NAME);
      await setTextField(page, '[data-pw-field="description"]', "Row 79 preview publisher witness");
      await setTextField(page, '[data-pw-field="directory"]', SITE_DIRECTORY);
      const draft = await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-project-website-dialog]");
        const checkboxes = [...dialog.querySelectorAll("[data-pw-topic]")].map((box) => ({ value: box.dataset.pwTopic, checked: box.checked }));
        return {
          name: dialog.querySelector('[data-pw-field="name"]')?.value,
          description: dialog.querySelector('[data-pw-field="description"]')?.value,
          directory: dialog.querySelector('[data-pw-field="directory"]')?.value,
          scheme: dialog.querySelector('[data-pw-field="scheme_id"]')?.value,
          topics: checkboxes,
        };
      })()`);
      assert(draft.name === SITE_NAME && draft.directory === SITE_DIRECTORY, `draft fields ${JSON.stringify(draft)}`);
      assert(draft.topics.some((topic) => topic.value === "general" && topic.checked), `default Topics are ${JSON.stringify(draft.topics)}`);
      await clickAction(page, '[data-pw-action="publish"]');
      const afterPublish = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.startsWith("Published") && state.notice.includes(" pages)"), "publish notice");
      const site = afterPublish.sites.find((row) => row.cells[0] === SITE_NAME);
      assert(site, `published site is not listed: ${JSON.stringify(afterPublish.sites)}`);
      assert(site.cells[1] === SITE_DIRECTORY, `directory cell is ${JSON.stringify(site.cells[1])}`);
      const pages = Number(site.cells[5]);
      assert(Number.isFinite(pages) && pages > 0, `page count cell is ${JSON.stringify(site.cells[5])}`);
      assert(afterPublish.sites.length === before.sites.length + 1, `site count ${before.sites.length} -> ${afterPublish.sites.length}`);
      assert(site.openHref && site.openHref.includes(`/p6/project-websites/`) && site.openHref.endsWith(`/files/index.html`),
        `Open link is ${JSON.stringify(site.openHref)}`);
      siteId = site.id;
      // PWRC-22: the plain file set is measured here so scenarios 06 and 07 can compare a graphics-
      // free republish against a number this run produced. The literals they used before ("> 8",
      // "=== 8") were never a measurement. Run 51871587624 had printed 21 plain pages on e1c1cac1e
      // hours before b68d3eb0d wrote them, and every dispatch that carried them stopped at
      // scenario 01 on the legend read PWRC-21 repaired, so CI never reached the comparison.
      plainPages = pages;
      siteHref = site.openHref;
      const file = await fetchResource(page, siteHref);
      assert(file.status === 200, `published index.html answered ${file.status}`);
      assert(file.contentType.includes("text/html"), `published index.html content-type is ${JSON.stringify(file.contentType)}`);
      assert(file.text.includes(SITE_NAME), "published index.html does not carry the site name");
      const readBack = await listing(page);
      assert(readBack.status === 200 && Array.isArray(readBack.body?.websites), `listing answered ${readBack.status}`);
      const record = readBack.body.websites.find((entry) => entry.website_id === siteId);
      assert(record && record.revision >= 1 && record.page_count === pages, `listing record is ${JSON.stringify(record)}`);
      await capture(page, "02-site-published");
      return { siteId, directory: SITE_DIRECTORY, pages, bytes: file.bytes, revision: record.revision };
    });

    await scenario("03", "Edit republishes in place and the served file carries the edited name", async () => {
      assert(siteId, "no site was published");
      await clickAction(page, `[data-pw-edit-site="${siteId}"]`);
      await sleep(500);
      const editing = await dialogState(page);
      assert(editing.editing === siteId, `editing state is ${JSON.stringify(editing.editing)}`);
      await setTextField(page, '[data-pw-field="name"]', SITE_NAME_EDITED);
      await clickAction(page, '[data-pw-action="save-edit"]');
      const saved = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.includes("and re-rendered its files"), "site edit notice");
      const row = saved.sites.find((entry) => entry.id === siteId);
      assert(row && row.cells[0] === SITE_NAME_EDITED, `edited row is ${JSON.stringify(row)}`);
      const file = await fetchResource(page, siteHref);
      assert(file.status === 200 && file.text.includes(SITE_NAME_EDITED), `edited site file does not carry the new name (status ${file.status})`);
      assert(saved.editing === null, "the dialog stayed in editing state after Save changes and republish");
      const readBack = await listing(page);
      const record = readBack.body?.websites?.find((entry) => entry.website_id === siteId);
      assert(record && record.revision >= 2 && record.name === SITE_NAME_EDITED, `edited record is ${JSON.stringify(record)}`);
      await capture(page, "03-site-edited");
      return { revision: record.revision, name: record.name };
    });

    await scenario("04", "Save Scheme adds a named scheme and Delete Scheme removes only that scheme", async () => {
      const before = await dialogState(page);
      await clickAction(page, '[data-pw-action="new-scheme"]');
      await sleep(400);
      await setTextField(page, '[data-pw-scheme-field="name"]', SCHEME_NAME);
      await setTextField(page, '[data-pw-scheme-field="splash_text"]', "Witness splash");
      await setTextField(page, '[data-pw-scheme-field="accent_color"]', "#1a2b3c");
      await setTextField(page, '[data-pw-scheme-field="background_color"]', "#f4f5f6");
      await page.setSelect('[data-pw-scheme-field="font_family"]', "serif");
      await sleep(400);
      await clickAction(page, '[data-pw-action="save-scheme"]');
      const saved = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.startsWith("Saved scheme"), "scheme create notice");
      const scheme = saved.schemes.find((row) => row.cells[0] === SCHEME_NAME);
      assert(scheme, `saved scheme is not listed: ${JSON.stringify(saved.schemes.map((s) => s.cells[0]))}`);
      assert(saved.schemes.length === before.schemes.length + 1, `scheme count ${before.schemes.length} -> ${saved.schemes.length}`);
      assert(scheme.cells[2] === "#1a2b3c" && scheme.cells[3] === "#f4f5f6" && scheme.cells[4] === "serif",
        `saved scheme cells are ${JSON.stringify(scheme.cells)}`);
      assert(!scheme.deleteDisabled, "the saved scheme's Delete button is disabled");
      schemeId = scheme.id;
      await clickAction(page, `[data-pw-delete-scheme="${schemeId}"]`);
      const deleted = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.startsWith("Deleted scheme"), "scheme delete notice");
      assert(!deleted.schemes.some((row) => row.id === schemeId), `deleted scheme ${schemeId} is still listed`);
      const defaultScheme = deleted.schemes.find((row) => row.id === "default");
      assert(defaultScheme && defaultScheme.deleteDisabled, "Default scheme lost its delete protection");
      await capture(page, "04-scheme-lifecycle");
      return { created: schemeId, remaining: deleted.schemes.map((row) => row.id) };
    });

    await scenario("05", "Delete removes only that published site and its files", async () => {
      assert(siteId, "no site was published");
      const before = await dialogState(page);
      await clickAction(page, `[data-pw-delete-site="${siteId}"]`);
      const deleted = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.includes("and only its files"), "site delete notice");
      assert(!deleted.sites.some((row) => row.id === siteId), `deleted site ${siteId} is still listed`);
      assert(deleted.sites.length === before.sites.length - 1, `site count ${before.sites.length} -> ${deleted.sites.length}`);
      const file = await fetchResource(page, siteHref);
      assert(file.status >= 400, `deleted site file still answers ${file.status}`);
      const readBack = await listing(page);
      assert(readBack.status === 200 && !(readBack.body?.websites ?? []).some((entry) => entry.website_id === siteId),
        "the listing still carries the deleted site");
      if ((readBack.body?.websites ?? []).length === 0) {
        const fresh = await dialogState(page);
        assert(fresh.empty, "the empty-sites sentence is not painted after deleting the last site");
      }
      await capture(page, "05-site-deleted");
      return { remainingWebsites: (readBack.body?.websites ?? []).length, deletedFileStatus: file.status };
    });


    await scenario("06", "Graphics tab assigns the project's layouts and the site serves their report pages", async () => {
      const before = await dialogState(page);
      assert(before.graphics, "the publisher dialog carries no Graphics group");
      await clickAction(page, '[data-pw-flag="include_graphics"]');
      const switched = await dialogState(page);
      assert(switched.graphics.include === true, "the Include in project web site tick did not stick");
      const offered = switched.graphics.boxes.filter((box) => !box.disabled);
      assert(offered.length > 0, `the boxes stayed disabled after the tick: ${JSON.stringify(switched.graphics.boxes)}`);
      const chosen = offered.slice(0, 2).map((box) => box.id);
      for (const layoutId of chosen) await clickAction(page, `[data-pw-layout="${layoutId}"]`);
      const assigned = await dialogState(page);
      const checked = assigned.graphics.boxes.filter((box) => box.checked).map((box) => box.id).sort();
      assert(checked.join(",") === [...chosen].sort().join(","), `assigned boxes are ${JSON.stringify(assigned.graphics.boxes)}`);

      await setTextField(page, '[data-pw-field="name"]', GRAPHICS_SITE_NAME);
      await setTextField(page, '[data-pw-field="directory"]', GRAPHICS_SITE_DIRECTORY);
      await clickAction(page, '[data-pw-action="publish"]');
      const notice = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.startsWith("Published") && state.notice.includes(" pages)"), "graphics publish notice");
      const row = notice.sites.find((entry) => entry.cells[0] === GRAPHICS_SITE_NAME);
      assert(row, `the graphics site is not listed: ${JSON.stringify(notice.sites)}`);
      const pages = Number(row.cells[5]);
      assert(plainPages > 0, "scenario 02 never measured the plain page set");
      assert(Number.isFinite(pages) && pages > plainPages, `a graphics site published ${row.cells[5]} pages, not more than the plain set of ${plainPages}`);
      assert(row.openHref, "the graphics site has no Open link");

      const group = await fetchResource(page, row.openHref.replace("index.html", "graphics/index.html"));
      assert(group.status === 200, `graphics/index.html answered ${group.status}`);
      assert(group.text.includes("graphical reports"), `graphics index is ${JSON.stringify(group.text.slice(0, 400))}`);
      const report = await fetchResource(page, row.openHref.replace("index.html", "graphics/1.html"));
      assert(report.status === 200, `graphics/1.html answered ${report.status}`);
      assert(report.text.includes("layout over"), `the report page carries no layout provenance: ${JSON.stringify(report.text.slice(0, 400))}`);
      const index = await fetchResource(page, row.openHref);
      assert(index.status === 200 && index.text.includes('href="graphics/index.html"'), "the site index does not reach the Graphics group");

      const readBack = await listing(page);
      const record = readBack.body?.websites?.find((entry) => entry.website_id === row.id);
      assert(record?.include_graphics === true, `the stored row is ${JSON.stringify(record?.include_graphics)}`);
      assert([...(record?.activity_layouts ?? []), ...(record?.tracking_layouts ?? [])].sort().join(",") === checked.join(","),
        `the stored assignment is ${JSON.stringify([record?.activity_layouts, record?.tracking_layouts])}`);

      // Un-marking the printed checkbox (p. 85) puts the boxes away again, and a republish without them
      // returns the site to the plain file set rather than refusing the click.
      await clickAction(page, `[data-pw-edit-site="${row.id}"]`);
      await sleep(500);
      const editing = await dialogState(page);
      assert(editing.graphics.include === true && editing.graphics.boxes.filter((box) => box.checked).length === checked.length,
        `Edit did not restore the stored assignment: ${JSON.stringify(editing.graphics)}`);
      await clickAction(page, '[data-pw-flag="include_graphics"]');
      const cleared = await dialogState(page);
      assert(cleared.graphics.include === false && cleared.graphics.boxes.every((box) => box.disabled && !box.checked),
        `clearing the tick left the assignment live: ${JSON.stringify(cleared.graphics)}`);
      await clickAction(page, '[data-pw-action="save-edit"]');
      const saved = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.includes("and re-rendered its files"), "graphics-off republish notice");
      const savedRow = saved.sites.find((entry) => entry.id === row.id);
      assert(savedRow && Number(savedRow.cells[5]) === plainPages, `the graphics-free republish served ${savedRow?.cells[5]} pages, not the plain set of ${plainPages} this run measured`);
      const gone = await fetchResource(page, row.openHref.replace("index.html", "graphics/index.html"));
      assert(gone.status === 404, `the removed graphics index still answers ${gone.status}`);
      await capture(page, "06-graphics-tab");
      return {
        layoutsOffered: switched.graphics.boxes.length,
        assigned: checked,
        pagesWithGraphics: pages,
        pagesWithoutGraphics: Number(savedRow.cells[5]),
        graphicsIndexAfterRemoval: gone.status,
      };
    });

    await scenario("07", "Reports tab assigns the project's reports and the site serves their pages", async () => {
      // The preview project holds no report definition, and the site publishes what the project stored,
      // so the leg stores it the way the project does: the product's own report routes.
      const created = await apiCall(page, "POST", `/api/projects/${PROJECT}/reports`, {
        report_id: REPORT_ID,
        name: "E2E Website Report",
        description: "Definition the publisher witness stores through the report routes.",
        subject: "activities",
        columns: ["activity_id", "name", "status", "percent_complete"],
      });
      assert([200, 201].includes(created.status), `report definition create answered ${created.status}: ${JSON.stringify(created.body).slice(0, 300)}`);
      const ran = await apiCall(page, "POST", `/api/projects/${PROJECT}/reports/${encodeURIComponent(REPORT_ID)}/run`, {});
      assert(ran.status === 200, `report run answered ${ran.status}: ${JSON.stringify(ran.body).slice(0, 300)}`);
      const rows = Number(ran.body?.row_count ?? 0);
      assert(rows > 0, `the stored run answered no rows: ${JSON.stringify(ran.body).slice(0, 300)}`);
      const runId = String(ran.body?.run_id ?? "");
      assert(runId.length > 0, `the stored run has no id: ${JSON.stringify(ran.body).slice(0, 300)}`);

      await clickAction(page, '[data-pw-action="reload"]');
      const before = await settledDialogState(page);
      assert(before.reports, "the publisher dialog carries no Reports group after the reload");
      const offered = before.reports.boxes.find((box) => box.id === REPORT_ID);
      assert(offered, `the stored report is not offered: ${JSON.stringify(before.reports.boxes)}`);
      await assertLegend(
        page,
        "data-pw-reports",
        before.reports.legend,
        "Reports",
        "reports legend",
        before.reports.legendHtml,
        before.trace,
      );
      assert(before.reports.include === false, "the reload switched the Reports tab on");
      assert(before.reports.boxes.every((box) => box.disabled), "report boxes are live before the tab is switched on");
      // The tab stamps the run state it read, so the stamp has to be the deployment's fact: a report
      // with a stored run may not print "never run".
      assert(offered.stamp.includes(`${rows} row(s)`), `the tab stamps ${JSON.stringify(offered.stamp)} for a run of ${rows} rows`);

      await clickAction(page, '[data-pw-flag="include_reports"]');
      const switched = await settledDialogState(page);
      assert(switched.reports.include === true, "the Reports Include in project web site tick did not stick");
      assert(switched.reports.boxes.some((box) => !box.disabled), "the report boxes stayed disabled after the tick");
      await clickAction(page, `[data-pw-report="${REPORT_ID}"]`);
      const assigned = await settledDialogState(page);
      assert(assigned.reports.boxes.filter((box) => box.checked).map((box) => box.id).join(",") === REPORT_ID,
        `assigned reports are ${JSON.stringify(assigned.reports.boxes)}`);

      await setTextField(page, '[data-pw-field="name"]', REPORTS_SITE_NAME);
      await setTextField(page, '[data-pw-field="directory"]', REPORTS_SITE_DIRECTORY);
      await clickAction(page, '[data-pw-action="publish"]');
      const notice = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.startsWith("Published") && state.notice.includes(" pages)"), "reports publish notice");
      const row = notice.sites.find((entry) => entry.cells[0] === REPORTS_SITE_NAME);
      assert(row, `the reports site is not listed: ${JSON.stringify(notice.sites)}`);
      const pages = Number(row.cells[5]);
      assert(plainPages > 0, "scenario 02 never measured the plain page set");
      assert(pages > plainPages, `a reports site published ${row.cells[5]} pages, not more than the plain set of ${plainPages}`);
      assert(row.openHref, "the reports site has no Open link");

      const group = await fetchResource(page, row.openHref.replace("index.html", "reports/index.html"));
      assert(group.status === 200, `reports/index.html answered ${group.status}`);
      assert(group.text.includes("Reports assigned to this Web site"), `reports index is ${JSON.stringify(group.text.slice(0, 400))}`);
      assert(group.text.includes(`${rows} stored row(s)`), `the reports index omits the stored row count: ${JSON.stringify(group.text.slice(0, 900))}`);
      const reportPage = await fetchResource(page, row.openHref.replace("index.html", "reports/1.html"));
      assert(reportPage.status === 200, `reports/1.html answered ${reportPage.status}`);
      assert(reportPage.text.includes("All reports"), `the report page carries no provenance: ${JSON.stringify(reportPage.text.slice(0, 400))}`);
      assert(reportPage.text.includes(`run ${runId}`), `the report page does not name the run it published: ${JSON.stringify(reportPage.text.slice(0, 900))}`);
      assert(reportPage.text.includes("<table"), "the assigned report published without its stored rows");
      const index = await fetchResource(page, row.openHref);
      assert(index.status === 200 && index.text.includes('href="reports/index.html"'), "the site index does not reach the Reports group");

      const readBack = await listing(page);
      const record = readBack.body?.websites?.find((entry) => entry.website_id === row.id);
      assert(record?.include_reports === true, `the stored row is ${JSON.stringify(record?.include_reports)}`);
      assert((record?.report_ids ?? []).join(",") === REPORT_ID, `the stored assignment is ${JSON.stringify(record?.report_ids)}`);

      // Un-marking printed p. 129's checkbox clears the assignment, and a republish without it returns
      // the site to the plain file set rather than refusing the click.
      await clickAction(page, `[data-pw-edit-site="${row.id}"]`);
      await sleep(500);
      const editing = await settledDialogState(page);
      assert(editing.reports.include === true && editing.reports.boxes.filter((box) => box.checked).length === 1,
        `Edit did not restore the stored assignment: ${JSON.stringify(editing.reports)}`);
      await clickAction(page, '[data-pw-flag="include_reports"]');
      const cleared = await settledDialogState(page);
      assert(cleared.reports.include === false && cleared.reports.boxes.every((box) => box.disabled && !box.checked),
        `clearing the tick left the assignment live: ${JSON.stringify(cleared.reports)}`);
      await clickAction(page, '[data-pw-action="save-edit"]');
      const saved = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.includes("and re-rendered its files"), "reports-off republish notice");
      const savedRow = saved.sites.find((entry) => entry.id === row.id);
      assert(savedRow && Number(savedRow.cells[5]) === plainPages, `the reports-free republish served ${savedRow?.cells[5]} pages, not the plain set of ${plainPages} this run measured`);
      const gone = await fetchResource(page, row.openHref.replace("index.html", "reports/index.html"));
      assert(gone.status === 404, `the removed reports index still answers ${gone.status}`);
      await capture(page, "07-reports-tab");
      return {
        storedRows: rows,
        runId,
        reportsOffered: switched.reports.boxes.length,
        assigned: [REPORT_ID],
        pagesWithReports: pages,
        pagesWithoutReports: Number(savedRow.cells[5]),
        reportsIndexAfterRemoval: gone.status,
      };
    });

    await scenario("08", "Display Properties edits one scheme element at a time and Save As keeps those lines on that element", async () => {
      // Help's procedure, printed p. 4 of 5: "Click the General tab, then click Edit Scheme" (:22899), "Click a
      // splash screen element to select it, or choose an element from the item selector … then customize it in
      // the fields at the top of the dialog box" (:22901-22902), "Click Save As to save the modified scheme"
      // (:22906). This product carries the eight lines inside the publisher dialog instead of behind an Edit
      // Scheme button, which the divergence note states; what this leg proves is the behaviour per element.
      await clickAction(page, '[data-pw-action="new-scheme"]');
      await setTextField(page, '[data-pw-scheme-field="name"]', ELEMENT_SCHEME_NAME);
      await setTextField(page, '[data-pw-scheme-field="splash_text"]', "Element witness splash");
      const fresh = await settledDialogState(page);
      assert(fresh.elements?.state === "ready", `a new scheme lost the element panel: ${JSON.stringify(fresh.elements)}`);
      assert(
        fresh.elements.controls.every((row) => row.answer === "" || row.answer === false),
        `a new scheme opens with the previous scheme's lines: ${JSON.stringify(fresh.elements.controls)}`,
      );
      await page.setSelect('[data-pw-element-item]', "site-name");
      await sleep(350);
      const picked = await settledDialogState(page);
      assert(picked.elements.selected === "site-name", `the Item field left the selection at ${JSON.stringify(picked.elements.selected)}`);
      assert(picked.elements.tab === "splash", `site-name is filed under ${JSON.stringify(picked.elements.tab)}`);
      assert(
        picked.elements.sample.every((row) => row.style === ""),
        `an untouched item already paints a rule: ${JSON.stringify(picked.elements.sample)}`,
      );
      await setTextField(page, '[data-pw-element-field="color"]', ELEMENT_STYLE.color);
      await setTextField(page, '[data-pw-element-field="format_color"]', ELEMENT_STYLE.format_color);
      await setTextField(page, '[data-pw-element-field="x"]', ELEMENT_STYLE.x);
      await setTextField(page, '[data-pw-element-field="y"]', ELEMENT_STYLE.y);
      await page.setSelect('[data-pw-element-field="font"]', ELEMENT_STYLE.font);
      await setTextField(page, '[data-pw-element-field="size"]', ELEMENT_STYLE.size);
      await clickAction(page, '[data-pw-element-field="bold"]');
      await sleep(350);
      const typed = await settledDialogState(page);
      const answerOf = (field) => typed.elements.controls.find((row) => row.field === field)?.answer;
      assert(
        JSON.stringify(typed.elements.controls.map((row) => row.field)) ===
          JSON.stringify(["color", "x", "y", "font", "size", "format_color", "bold", "italic"]),
        `the eight lines are painted in a different order than Help prints them: ${JSON.stringify(typed.elements.controls.map((row) => row.field))}`,
      );
      for (const field of ["color", "format_color", "x", "y", "font", "size"]) {
        assert(field in ELEMENT_STYLE, `${field} is not a key of this run's ELEMENT_STYLE fixture, so the comparison below could only fail by luck`);
        assert(answerOf(field) === ELEMENT_STYLE[field], `${field} answers ${JSON.stringify(answerOf(field))}, not ${JSON.stringify(ELEMENT_STYLE[field])}`);
      }
      assert(answerOf("bold") === true, `B is ${JSON.stringify(answerOf("bold"))}`);
      assert(answerOf("italic") === false, `I is ${JSON.stringify(answerOf("italic"))}`);
      // The sample area is where the two Color lines become visible: "Color: Specify a color for the selected
      // item" (pages.txt:36583) is the published item's background and "Color: Format the selected item"
      // (:36587) is its text. A preview that painted the first as letters would show the operator a change the
      // site never makes, so the exact declaration list is what has to appear here.
      const paintedSiteName = sampleStyleOf(typed, "site-name");
      assert(
        paintedSiteName === ELEMENT_SAMPLE_STYLE,
        `the sample paints ${JSON.stringify(paintedSiteName)}, not ${JSON.stringify(ELEMENT_SAMPLE_STYLE)}`,
      );
      assert(
        typed.elements.sample.filter((row) => row.element !== "site-name").every((row) => row.style === ""),
        `the edit leaked to a sibling item: ${JSON.stringify(typed.elements.sample)}`,
      );
      assert(
        typed.elements.sample.find((row) => row.element === "site-name")?.selected === true,
        `the edited item lost its selection: ${JSON.stringify(typed.elements.sample)}`,
      );
      // Help's second way to choose the Item: "or click the item in the sample area" (:36582). Clicking a
      // splash item must move the eight lines and bring its own (empty) values, not keep typing into site-name.
      await clickSampleItem(page, "splash-text");
      await sleep(350);
      const clicked = await settledDialogState(page);
      assert(
        clicked.elements.selected === "splash-text" && clicked.elements.selectValue === "splash-text",
        `a sample-area click left the Item field at ${JSON.stringify(clicked.elements.selectValue)}`,
      );
      assert(
        clicked.elements.controls.every((row) => row.answer === "" || row.answer === false),
        `the second item opened holding the first item's lines: ${JSON.stringify(clicked.elements.controls)}`,
      );
      // The Main Form tab's items are the same eight lines (pages.txt:33041-33049); only one line is set here,
      // so the stored rule must carry that line and nothing else.
      await page.setSelect('[data-pw-element-item]', "page-heading");
      await sleep(350);
      const moved = await settledDialogState(page);
      assert(moved.elements.tab === "main", `page-heading is filed under ${JSON.stringify(moved.elements.tab)}`);
      assert(
        moved.elements.sample.every((row) => row.style === ""),
        `the main-tab sample is not blank before editing: ${JSON.stringify(moved.elements.sample)}`,
      );
      await setTextField(page, '[data-pw-element-field="color"]', "#0f1f2f");
      await sleep(350);
      const second = await settledDialogState(page);
      assert(
        sampleStyleOf(second, "page-heading") === "background:#0f1f2f",
        `page-heading paints ${JSON.stringify(sampleStyleOf(second, "page-heading"))}`,
      );
      // The sample area holds only the selected item's tab, so item isolation is checked per tab: nothing
      // typed for the heading may show on the navigation, the table heading or the body text beside it.
      assert(
        second.elements.sample.filter((row) => row.element !== "page-heading").every((row) => row.style === ""),
        `one item's line leaked onto its tab: ${JSON.stringify(second.elements.sample)}`,
      );
      assert(
        second.elements.limits.includes("Size 6–96"),
        `the panel does not state the range it enforces: ${JSON.stringify(second.elements.limits)}`,
      );
      await clickAction(page, '[data-pw-action="save-scheme"]');
      const saved = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.startsWith("Saved scheme"), "element scheme create notice");
      const row = saved.schemes.find((entry) => entry.cells[0] === ELEMENT_SCHEME_NAME);
      assert(row, `the element scheme is not listed: ${JSON.stringify(saved.schemes.map((s) => s.cells[0]))}`);
      elementSchemeId = row.id;
      // Read the bytes the server kept, not the panel's copy of them: a line the operator left blank has to be
      // stored as untouched rather than as an empty style the published page would then apply.
      const readBack = await listing(page);
      const stored = (readBack.body?.schemes ?? []).find((entry) => entry.scheme_id === elementSchemeId);
      assert(stored, `the listing omits scheme ${JSON.stringify(elementSchemeId)}`);
      elementSchemeRevision = stored.revision;
      assert(
        JSON.stringify(stored.elements?.["site-name"]) ===
          JSON.stringify({ color: ELEMENT_STYLE.color, format_color: ELEMENT_STYLE.format_color, x: 3, y: 5, font: ELEMENT_STYLE.font, size: 22, bold: true, italic: null }),
        `the stored site-name style is ${JSON.stringify(stored.elements?.["site-name"])}`,
      );
      assert(
        JSON.stringify(stored.elements?.["page-heading"]) ===
          JSON.stringify({ color: "#0f1f2f", format_color: null, x: null, y: null, font: null, size: null, bold: null, italic: null }),
        `the stored page-heading style is ${JSON.stringify(stored.elements?.["page-heading"])}`,
      );
      assert(!Object.keys(stored.elements ?? {}).includes("splash-text"), `an item nobody typed into was stored: ${JSON.stringify(Object.keys(stored.elements ?? {}))}`);
      // And the lines come back from the server: blank the panel, Load the scheme, and the eight answers are
      // what was kept — Help's "Scheme: Lists the project Web site schemes you defined" (pages.txt:37553).
      await clickAction(page, '[data-pw-action="new-scheme"]');
      await clickAction(page, `[data-pw-edit-scheme="${elementSchemeId}"]`);
      await sleep(400);
      await page.setSelect('[data-pw-element-item]', "site-name");
      await sleep(350);
      const reloaded = await settledDialogState(page);
      assert(reloaded.elements.selected === "site-name", `Load left the Item field at ${JSON.stringify(reloaded.elements.selected)}`);
      const keptAnswers = (state) => {
        const found = {};
        for (const row2 of state.elements.controls) found[row2.field] = row2.answer;
        return found;
      };
      assert(
        JSON.stringify(keptAnswers(reloaded)) ===
          JSON.stringify({ color: ELEMENT_STYLE.color, x: ELEMENT_STYLE.x, y: ELEMENT_STYLE.y, font: ELEMENT_STYLE.font, size: ELEMENT_STYLE.size, format_color: ELEMENT_STYLE.format_color, bold: true, italic: false }),
        `Load did not return the eight stored lines: ${JSON.stringify(keptAnswers(reloaded))}`,
      );
      assert(
        sampleStyleOf(reloaded, "site-name") === ELEMENT_SAMPLE_STYLE,
        `Load painted ${JSON.stringify(sampleStyleOf(reloaded, "site-name"))} for site-name, not ${JSON.stringify(ELEMENT_SAMPLE_STYLE)}`,
      );
      // The second item is on the other tab; selecting it has to show its own single line and nothing of the
      // splash item's, because Load carries the whole map rather than the last edited row.
      await page.setSelect('[data-pw-element-item]', "page-heading");
      await sleep(350);
      const other = await settledDialogState(page);
      assert(
        JSON.stringify(keptAnswers(other)) ===
          JSON.stringify({ color: "#0f1f2f", x: "", y: "", font: "", size: "", format_color: "", bold: false, italic: false }),
        `the second item came back holding the first item's lines: ${JSON.stringify(keptAnswers(other))}`,
      );
      await capture(page, "08-element-lines");
      return {
        schemeId: elementSchemeId,
        revision: elementSchemeRevision,
        storedElements: Object.keys(stored.elements ?? {}).sort(),
        sampleStyle: sampleStyleOf(reloaded, "site-name"),
        lines: typed.elements.controls.map((row2) => row2.field),
        refusalFreeOf: keptAnswers(other).color,
      };
    });

    await scenario("09", "The scheme's Scheme field republishes with the element rule, and an out-of-range Size is refused by name", async () => {
      assert(elementSchemeId, "scenario 08 stored no element scheme");
      // "Scheme: The project Web site's scheme" (pages.txt:31953, General tab of the publisher) — choosing it
      // here is what carries the element edits into the served page.
      await page.setSelect('[data-pw-field="scheme_id"]', elementSchemeId);
      await sleep(400);
      const chosen = await settledDialogState(page);
      // Choosing the scheme in the General tab's Scheme field is what carries the element map into the site, so
      // the panel has to answer with the stored lines rather than with the item that happened to be on screen.
      assert(chosen.elements.selected === "page-heading", `the Item field moved to ${JSON.stringify(chosen.elements.selected)}`);
      assert(
        chosen.elements.controls.find((row) => row.field === "color").answer === "#0f1f2f",
        `selecting the scheme lost the heading's line: ${JSON.stringify(chosen.elements.controls)}`,
      );
      await page.setSelect('[data-pw-element-item]', "site-name");
      await sleep(350);
      const splash = await settledDialogState(page);
      assert(
        sampleStyleOf(splash, "site-name") === ELEMENT_SAMPLE_STYLE,
        `selecting the scheme painted ${JSON.stringify(sampleStyleOf(splash, "site-name"))}`,
      );
      await setTextField(page, '[data-pw-field="name"]', ELEMENT_SITE_NAME);
      await setTextField(page, '[data-pw-field="description"]', "Element scheme witness site");
      await setTextField(page, '[data-pw-field="directory"]', ELEMENT_SITE_DIRECTORY);
      await clickAction(page, '[data-pw-action="publish"]');
      const notice = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.startsWith("Published") && state.notice.includes(" pages)"), "element scheme publish notice");
      const site = notice.sites.find((entry) => entry.cells[0] === ELEMENT_SITE_NAME);
      assert(site, `the element site is not listed: ${JSON.stringify(notice.sites.map((s) => s.cells[0]))}`);
      assert(site.cells[2] === ELEMENT_SCHEME_NAME, `the listed scheme cell is ${JSON.stringify(site.cells[2])}`);
      const file = await fetchResource(page, site.openHref);
      assert(file.status === 200, `the element site answered ${file.status}`);
      // The renderer writes one marked rule per customized element, onto the selector it paints
      // (src/construction_pm/project_website.py:924-941 with ELEMENT_SELECTORS at :120-128), so what the dialog
      // edited is what the served page has to carry — including which of the two Color lines became background.
      const rule = `/* scheme-element site-name */ header.splash h1{${ELEMENT_SAMPLE_STYLE}}`;
      assert(file.text.includes(rule), `the served page lacks ${JSON.stringify(rule)}: ${JSON.stringify(file.text.slice(0, 600))}`);
      assert(
        file.text.includes("/* scheme-element page-heading */ main h2{background:#0f1f2f}"),
        "the served page carries no page-heading rule",
      );
      assert(!file.text.includes("/* scheme-element splash-text */"), "the served page styles an element nobody edited");
      const styleBlock = file.text.slice(file.text.indexOf("<style"), file.text.indexOf("</style>"));
      // `_scheme_element_rules` is appended after the page's own stylesheet (`project_website.py:924-941`, whose
      // docstring makes that ordering the point), and the base rule for this very selector is
      // `header.splash h1{margin:0 0 4px;font-size:1.6rem}` at :982 — equal specificity, so order decides.
      const baseRule = styleBlock.indexOf("header.splash h1{margin:0 0 4px;font-size:1.6rem}");
      const ownRule = styleBlock.indexOf("/* scheme-element site-name */");
      assert(baseRule >= 0 && ownRule > baseRule, `the element rule (index ${ownRule}) is not after the page's own (index ${baseRule})`);
      // The refusal leg: the panel states Size 6-96, so 500 has to come back named rather than clamped, the
      // bytes already stored have to survive it, and the line must stay as typed rather than be rewritten.
      await page.setSelect('[data-pw-element-item]', "site-name");
      await sleep(350);
      await setTextField(page, '[data-pw-element-field="size"]', "500");
      await clickAction(page, '[data-pw-action="save-scheme"]');
      const refused = await waitForNotice(page, (state) => state.noticeState === "error" && state.notice.includes("point size"), "size refusal notice");
      const stillTyped = await settledDialogState(page);
      assert(
        stillTyped.elements.controls.find((row) => row.field === "size").answer === "500",
        `the refusal rewrote the operator's line to ${JSON.stringify(stillTyped.elements.controls.find((row) => row.field === "size").answer)}`,
      );
      const afterRefusal = await listing(page);
      const kept = (afterRefusal.body?.schemes ?? []).find((entry) => entry.scheme_id === elementSchemeId);
      assert(kept?.revision === elementSchemeRevision, `the refused write moved the revision ${elementSchemeRevision} -> ${kept?.revision}`);
      assert(kept?.elements?.["site-name"]?.size === 22, `the refused write stored size ${JSON.stringify(kept?.elements?.["site-name"]?.size)}`);
      // The same save with a legal size goes through, so the refusal is about the value and not about the field.
      await setTextField(page, '[data-pw-element-field="size"]', "24");
      await clickAction(page, '[data-pw-action="save-scheme"]');
      const resaved = await waitForNotice(page, (state) => state.noticeState === "ok" && state.notice.startsWith("Replaced scheme"), "repaired size notice");
      const repaired = (resaved.schemes.find((entry) => entry.cells[0] === ELEMENT_SCHEME_NAME) ?? {});
      assert(repaired.id === elementSchemeId, `the repaired save is not the same scheme: ${JSON.stringify(repaired)}`);
      // The panel's own sentence names the revision it wrote. Take that number off the notice rather than assuming a
      // step, so the leg that follows compares two measurements of the same write.
      const announced = Number((resaved.notice.match(/\(revision (\d+)\)/) ?? [])[1]);
      assert(Number.isFinite(announced), `the replace notice carries no revision to compare against: ${JSON.stringify(resaved.notice)}`);
      const finalRead = await listing(page);
      const finalScheme = (finalRead.body?.schemes ?? []).find((entry) => entry.scheme_id === elementSchemeId);
      assert(announced === finalScheme?.revision, `the notice announced revision ${announced}, the listing kept ${JSON.stringify(finalScheme?.revision)}`);
      assert(finalScheme?.revision === elementSchemeRevision + 1, `the accepted save kept revision ${JSON.stringify(finalScheme?.revision)}`);
      assert(finalScheme?.elements?.["site-name"]?.size === 24, `the accepted size is ${JSON.stringify(finalScheme?.elements?.["site-name"]?.size)}`);
      await capture(page, "09-element-rule");
      return {
        schemeId: elementSchemeId,
        siteId: site.id,
        pages: Number(site.cells[5]),
        rule,
        refusal: refused.notice,
        refusedRevision: kept?.revision,
        acceptedRevision: finalScheme?.revision,
      };
    });

    await scenario("10", "Close dismisses the dialog and the run recorded no page or server faults", async () => {
      await clickAction(page, '[data-pw-action="close-dialog"]');
      await sleep(600);
      const gone = await page.evaluate(`Boolean(document.querySelector("[data-project-website-dialog]"))`);
      assert(!gone, "Close left the publisher dialog in the document");
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions)}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors)}`);
      assert(apiFailures.length === 0, `API 5xx: ${JSON.stringify(apiFailures)}`);
      return { dialogClosed: true, exceptions: 0, consoleErrors: 0, apiFailures: 0 };
    });
  } catch (error) {
    threw = error;
  } finally {
    report.scenarios = scenarios;
    report.screenshots = screenshots;
    report.apiFailures = apiFailures;
    report.exceptions = exceptions;
    report.consoleErrors = consoleErrors;
    stampWitnessReport(report, scenarios);
    report.finishedAt = new Date().toISOString();
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "witness.json"), json);
    log(`\nreport: ${join(outDir, "witness.json")}`);
    if (chrome?.stop) await chrome.stop();
    if (witness?.stop) await witness.stop();
  }
  if (threw) {
    log(`FAILED: ${threw}`);
    process.exit(1);
  }
  log(`${report.passed}/${scenarios.length} scenarios passed`);
  process.exit(0);
}

await main();
