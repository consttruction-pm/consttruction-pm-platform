#!/usr/bin/env node
/**
 * Version 26 File > Page Setup acceptance (CB-29).
 *
 * Help v26 gives Page Setup a dialog of its own (docs/reference/help/engineering-v26/pages.txt
 * :33747-33756: the tabs, "Default: Click to use the default values", "Apply: Click to see your
 * selections without closing this dialog box"), and its Page tab (:33759-33783) names the controls
 * this harness follows: Orientation "Portrait … vertical layout" / "Landscape … horizontal", the
 * Scaling group ("Adjust to % normal size", "Fit to Pages) wide by tall", "Fit timescale to page(s)
 * wide: (option not available for Reports)"), and Paper size with the "Width: Displays the width of
 * the selected paper size" / "Height: …" read-outs. The Margins tab (:33101-33109) owns Top/Left/
 * Right/Bottom and "Sample: Shows how the selected margins will appear on the printed page".
 *
 * Nothing here asserts that a label exists. Every scenario ends at the effect Help promises: the
 * `@page` rule and the zoom rule the browser's print pass actually reads (the injected
 * `style[data-cubi-page-setup]` element), the numbers the read-outs display, and the contract that
 * survives a real document reload for this user and project. A fit mode is judged against the
 * surface the live page measures, so the resolved percentage is recomputed here from the paper,
 * the margins and the measured pixels rather than being taken on trust - and the same Apply is run
 * twice to prove the measurement does not feed on its own zoom.
 *
 * Usage (against a preview built from this checkout):
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4216 \
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/page-setup-v26.mjs
 */

import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";
import { execFileSync } from "node:child_process";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4216";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-13";
// An abbreviated code commit cannot be compared with the 40-character head the report carries, and a
// witness whose provenance cannot be checked is not evidence. The id is resolved here, in this
// checkout, or the run refuses to start.
function resolveCodeSha(value) {
  if (!/^[0-9a-f]{7,40}$/i.test(String(value || ""))) throw new Error(`CUBI_TESTED_CODE_SHA "${value}" is not a commit id`);
  let resolved = "";
  try {
    resolved = String(execFileSync("git", ["rev-parse", "--verify", `${value}^{commit}`], { encoding: "utf8" }).trim());
  } catch {
    throw new Error(`CUBI_TESTED_CODE_SHA "${value}" is not a commit in this checkout`);
  }
  if (!/^[0-9a-f]{40}$/.test(resolved)) throw new Error(`CUBI_TESTED_CODE_SHA "${value}" did not resolve to a commit in this checkout`);
  return resolved;
}
const testedCodeSha = resolveCodeSha(process.env.CUBI_TESTED_CODE_SHA || gitHead());
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "page-setup-v26");
const evidenceDir = join(artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence", `page-setup-v26-${evidenceDate}`);

// The whole directory belongs to this run: frames from an earlier run beside a fresh JSON would
// credit pictures to a run that never took them.
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

// Which bytes the browser was served is a fact the artifact carries. The preview serves
// apps/web/dist/web/src/*.bundle.js rather than the TypeScript, so a stale bundle is the one way
// this file could report green about code that no longer exists.
const bundleDir = join(dirname(fileURLToPath(import.meta.url)), "..", "dist", "web", "src");
const bundleFiles = readdirSync(bundleDir)
  .filter((name) => name.endsWith(".bundle.js"))
  .sort()
  .map((name) => {
    const bytes = readFileSync(join(bundleDir, name));
    return { name, bytes: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex") };
  });
const bundleFingerprint = createHash("sha256")
  .update(bundleFiles.map((entry) => `${entry.name}:${entry.sha256}`).join("\n"))
  .digest("hex")
  .slice(0, 16);

const servedBundles = [];
async function verifyServedBundles() {
  for (const entry of bundleFiles) {
    let served = null;
    try {
      const response = await fetch(`${baseUrl}/dist/web/src/${entry.name}`);
      if (response.ok) served = createHash("sha256").update(new Uint8Array(await response.arrayBuffer())).digest("hex");
    } catch {
      served = null;
    }
    servedBundles.push({ name: entry.name, diskSha256: entry.sha256, servedSha256: served, matchesDisk: served === entry.sha256 });
  }
  const drifted = servedBundles.filter((entry) => !entry.matchesDisk);
  if (drifted.length) throw new Error(`SERVED_BUNDLE_NOT_CHECKOUT: ${drifted.map((entry) => entry.name).join(", ")}`);
}

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];
let shotIndex = 0;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

/**
 * Send page code to the browser, but parse it here first. A template that builds a broken function
 * is a harness bug, and this file's own syntax cannot reveal it: `node --check` reads the template as
 * a string, and the page would report the damage as an exception far from the line that caused it -
 * or as a `null` read-out from a call that never ran. A nested backtick is the usual culprit.
 */
async function pageEval(page, source, options) {
  new Function(source);
  return page.evaluate(source, options);
}

function record(id, name, status, details = {}, obs = []) {
  scenarios.push({ id, name, status, at: new Date().toISOString(), ...(obs.length ? { observed: obs } : {}), ...details });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

// A scenario that fails halfway still has to say what the page held at that moment, otherwise the
// artifact shows an assertion string and the next run starts from a guess.
let observed = [];
function note(label, value) {
  observed.push({ [label]: value });
  log(`  note ${label}: ${JSON.stringify(value)}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  observed = [];
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details, observed);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) }, observed);
    throw error;
  }
}

async function capture(page, name) {
  shotIndex += 1;
  const file = `page-setup-v26/${String(shotIndex).padStart(2, "0")}-${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

const DIALOG = 'dialog[data-desktop-dialog="page-setup"]';
const STYLE = 'style[data-cubi-page-setup]';
const STORAGE_PREFIX = "cubi:workspace-page-setup:v1:";
/** One CSS pixel is 1/96 inch and one millimetre is 1/25.4 inch; the print pass works in px. */
const MM_TO_PX = 96 / 25.4;

/** The rule the browser's print pass reads, with the decision the page made riding on it. */
async function printRule(page) {
  return pageEval(page, `(() => {
    const elements = [...document.head.querySelectorAll(${JSON.stringify(STYLE)})];
    const style = elements[0];
    if (!style) return { present: false, count: 0, css: "" };
    return {
      present: true,
      count: elements.length,
      css: style.textContent || "",
      zoom: style.dataset.cubiPageSetupZoom ?? null,
      basis: style.dataset.cubiPageSetupBasis ?? null,
      mode: style.dataset.cubiPageSetupMode ?? null,
    };
  })()`);
}

/** What the dialog currently shows, field by field. */
async function dialogState(page) {
  return pageEval(page, `(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return { exists: false };
    const text = (selector) => (dialog.querySelector(selector)?.textContent ?? "").trim();
    const panels = [...dialog.querySelectorAll("[data-page-setup-panel]")].map((panel) => ({
      id: panel.getAttribute("data-page-setup-panel"),
      hidden: panel.hasAttribute("hidden"),
    }));
    const tabs = [...dialog.querySelectorAll("[data-page-setup-tab]")].map((tab) => ({
      id: tab.getAttribute("data-page-setup-tab"),
      selected: tab.getAttribute("aria-selected"),
    }));
    const groups = [...dialog.querySelectorAll("[data-page-setup-scaling]")].map((group) => ({
      mode: group.getAttribute("data-page-setup-scaling"),
      ariaDisabled: group.getAttribute("aria-disabled"),
      radioChecked: Boolean(group.querySelector('input[name="pageSetupScalingMode"]')?.checked),
      numberFields: [...group.querySelectorAll("input[type=number]")].map((field) => ({
        name: field.name,
        value: field.value,
        disabled: field.disabled,
        min: field.getAttribute("min"),
        max: field.getAttribute("max"),
      })),
    }));
    const sample = dialog.querySelector("[data-page-setup-sample]");
    const area = dialog.querySelector("[data-page-setup-sample-text]");
    return {
      exists: true,
      open: Boolean(dialog.open),
      title: text("h2"),
      tabField: dialog.querySelector('input[name="pageSetupTab"]')?.value ?? null,
      tabs,
      panels,
      size: dialog.querySelector('select[name="pageSetupSize"]')?.value ?? null,
      orientation: dialog.querySelector('select[name="pageSetupOrientation"]')?.value ?? null,
      margins: ["Top", "Right", "Bottom", "Left"].reduce((acc, edge) => {
        acc[edge.toLowerCase()] = dialog.querySelector('input[name="pageSetupMargin' + edge + '"]')?.value ?? null;
        return acc;
      }, {}),
      groups,
      paperWidth: text("[data-page-setup-paper-width]"),
      paperHeight: text("[data-page-setup-paper-height]"),
      scalingValue: text("[data-page-setup-scaling-value]"),
      contract: text("[data-page-setup-contract]"),
      sampleLabel: text("[data-page-setup-sample-label]"),
      sampleRatio: sample?.style.getPropertyValue("--cp-page-sample-ratio") ?? null,
      sampleInsets: area ? {
        top: area.style.top,
        right: area.style.right,
        bottom: area.style.bottom,
        left: area.style.left,
      } : null,
      applyButton: Boolean(dialog.querySelector("[data-page-setup-apply]")),
      defaultButton: Boolean(dialog.querySelector("[data-dialog-default]")),
    };
  })()`);
}

/** The stored contract, read from the browser's own storage for this user and project. */
async function storedSetup(page) {
  return pageEval(page, `(() => {
    const prefix = ${JSON.stringify(STORAGE_PREFIX)};
    const keys = Object.keys(localStorage).filter((key) => key.startsWith(prefix));
    const out = {};
    for (const key of keys) {
      try {
        out[key.slice(prefix.length)] = JSON.parse(localStorage.getItem(key));
      } catch {
        out[key.slice(prefix.length)] = "unparseable";
      }
    }
    return { keys, values: out };
  })()`);
}

/** The surface the print pass lays out, as the running page measures it. */
async function measureSurface(page) {
  return pageEval(page, `(() => {
    const surface = document.querySelector(".cp-p6 #workspace");
    if (!surface) return null;
    return { widthPx: surface.scrollWidth, heightPx: surface.scrollHeight };
  })()`);
}

async function openPageSetup(page, via = "menu") {
  const result = await pageEval(page, `(() => {
    if (${JSON.stringify(via)} === "menu") {
      const trigger = [...document.querySelectorAll('[data-desktop-menu="workspace"], [data-desktop-menu="file"]')]
        .find((element) => element.getClientRects().length > 0);
      if (!trigger) return "no File menu trigger";
      trigger.click();
      const row = [...document.querySelectorAll('[data-desktop-item="file.page-setup"]')]
        .find((element) => element.getClientRects().length > 0);
      if (!row) return "no visible File > Page Setup row";
      if (row.hasAttribute("disabled")) return "row disabled";
      row.click();
      return "clicked";
    }
    const rail = [...document.querySelectorAll('[data-tool-rail-button][data-tool-command-id="print.page-setup"]')]
      .find((element) => element.getClientRects().length > 0);
    if (!rail) return "no rail button";
    if (rail.hasAttribute("disabled")) return "rail button disabled";
    rail.click();
    return "clicked";
  })()`);
  assert(result === "clicked", `Page Setup ${via} entry: ${result}`);
  await page.waitForSelector(`${DIALOG}[open]`, "page setup dialog", 8000);
  await sleep(250);
}

async function closeDialog(page) {
  await pageEval(page, `(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (dialog?.open) dialog.querySelector('[data-dialog-cancel], [data-dialog-close]')?.click();
    return true;
  })()`);
  await sleep(200);
}

/**
 * The two hooks S9 observes through, installed on the next document so they exist before the boot
 * reads are issued. The innerHTML setter names every write that carries this dialog; fetch counts the
 * reads that resolved while it was on screen. Together they keep the scenario honest: with no read
 * landing in the window, "the dialog was not disturbed" would be true of any page at any time.
 */
const RENDER_WATCH = `(() => {
  const selector = ${JSON.stringify(DIALOG)};
  window.__cb29watch = {
    t0: performance.now(), writes: [], fetchesWhileOpen: 0, lastUrl: null,
    node: null, openedAt: null, pressDownAt: null, pointerUpAt: null,
  };
  const stamp = () => Math.round(performance.now() - window.__cb29watch.t0);
  const onScreen = () => {
    const dialog = document.querySelector(selector);
    return Boolean(dialog && dialog.open);
  };
  const descriptor = Object.getOwnPropertyDescriptor(Element.prototype, "innerHTML");
  Object.defineProperty(Element.prototype, "innerHTML", {
    configurable: true,
    get: descriptor.get,
    set(value) {
      if (typeof value === "string" && value.includes(${JSON.stringify('data-desktop-dialog="page-setup"')})) {
        const live = document.querySelector(selector);
        window.__cb29watch.writes.push({
          t: stamp(),
          openBefore: Boolean(live && live.open),
          // The write that matters is the one that would take the dialog the person is looking at out
          // of the document; a write to some other element is not a rebuild of this one.
          destroysLive: Boolean(live && live.open && this.contains(live)),
        });
      }
      descriptor.set.call(this, value);
    },
  });
  const nativeFetch = window.fetch;
  window.fetch = function (input) {
    const url = typeof input === "string" ? input : (input && (input.url || input.href)) || String(input);
    return nativeFetch.apply(this, arguments).then((response) => {
      if (onScreen()) {
        window.__cb29watch.fetchesWhileOpen += 1;
        window.__cb29watch.lastUrl = String(url).slice(0, 70);
      }
      return response;
    });
  };
  // When the pointer was ACTUALLY down. The dispatch this scenario sends is a CDP call whose page-side
  // delivery can lag the send by half a second on a booting page, so the hold window is measured from
  // the events the document received, not from the moment the harness asked for them.
  const heldTarget = (event) => {
    const dialog = event.target instanceof Element ? event.target.closest(selector) : null;
    return Boolean(dialog && dialog.open);
  };
  document.addEventListener("pointerdown", (event) => {
    if (heldTarget(event)) window.__cb29watch.pressDownAt = stamp();
  }, true);
  for (const type of ["pointerup", "pointercancel"]) {
    document.addEventListener(type, (event) => {
      if (window.__cb29watch.pressDownAt !== null && window.__cb29watch.pointerUpAt === null) {
        window.__cb29watch.pointerUpAt = stamp();
      }
    }, true);
  }
  return true;
})()`;

/** What the watch saw, plus the state a person would notice if the dialog changed under them. */
function watchRead(page, tag) {
  return pageEval(page, `(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    const held = window.__cb29watch.node;
    const cells = [...document.querySelectorAll("[data-statusbar] .cp-statusbar-cell")].map((cell) => cell.textContent.trim());
    return {
      tag: ${JSON.stringify(tag)},
      open: dialog ? Boolean(dialog.open) : null,
      sameNode: dialog === held,
      // A modal dialog is painted in the document's top layer. A node that was pulled out of the
      // document and pushed back is open but no longer modal, and the page then paints over it - so
      // what the person pressed has to be checked where it actually lives.
      modal: dialog ? dialog.matches(":modal") : null,
      pressedNodeLivesHere: Boolean(dialog && window.__cb29watch.tabNode && dialog.contains(window.__cb29watch.tabNode)),
      pressedNodeConnected: window.__cb29watch.tabNode ? window.__cb29watch.tabNode.isConnected : null,
      heldConnected: held ? held.isConnected : null,
      tabField: dialog?.querySelector('input[name="pageSetupTab"]')?.value ?? null,
      // Same shape as the dialog state the other scenarios read, so an assertion cannot silently test
      // a property an array does not have.
      panels: [...(dialog?.querySelectorAll("[data-page-setup-panel]") ?? [])].map((panel) => ({
        id: panel.getAttribute("data-page-setup-panel"),
        hidden: panel.hasAttribute("hidden"),
      })),
      typedTop: dialog?.querySelector('input[name="pageSetupMarginTop"]')?.value ?? null,
      dataDateCell: cells[1] ?? null,
      writes: window.__cb29watch.writes.length,
      // The stamps themselves, so the scenario can tell a repaint that landed during the hold from the
      // one the shell parked and replayed after the release.
      writeLog: window.__cb29watch.writes.slice(-12),
      pressDownAt: window.__cb29watch.pressDownAt,
      pointerUpAt: window.__cb29watch.pointerUpAt,
      // What the shell itself says it held back and replayed, so the scenario is not guessing from an
      // absence of writes.
      deferred: Number(document.querySelector("[data-desktop-host]")?.dataset?.desktopDeferredRenders ?? 0),
      flushed: Number(document.querySelector("[data-desktop-host]")?.dataset?.desktopFlushedRenders ?? 0),
      destructiveWrites: window.__cb29watch.writes.filter((write) => write.destroysLive).length,
      fetchesWhileOpen: window.__cb29watch.fetchesWhileOpen,
      lastUrl: window.__cb29watch.lastUrl,
      openedAt: window.__cb29watch.openedAt,
    };
  })()`);
}

/**
 * Real pointer click on a control inside the open dialog. A person scrolls a tall dialog before
 * they click a tab, so the control is brought into view first; the box is then read until it stops
 * moving, because the dialog animates open and a pointer aimed at pre-animation coordinates lands
 * wherever the control used to be; and the hit test at its settled centre is checked before the
 * click is sent, so a pointer that would land on another element names that blocker and fails
 * rather than crediting the effect to the wrong control.
 */
async function press(page, selectors) {
  // A list is tried in order, and only a candidate the page actually renders counts: document order
  // would happily return a hidden `name="pageSetupAction"` submit whose zero-sized box aims the
  // pointer at the dialog behind it.
  const fulls = (Array.isArray(selectors) ? selectors : [selectors]).map((item) => `${DIALOG} ${item}`);
  const aimed = `(() => {
    const wanted = ${JSON.stringify(fulls)};
    let hidden = 0;
    let element = null;
    let matched = "";
    for (const selector of wanted) {
      const candidate = document.querySelector(selector);
      if (!candidate) continue;
      if (!candidate.getClientRects().length) { hidden += 1; continue; }
      element = candidate;
      matched = selector;
      break;
    }
    if (!element) return { error: hidden ? "present but not rendered" : "missing", tried: wanted };
    element.scrollIntoView({ block: "start", inline: "nearest" });
    const box = element.getBoundingClientRect();
    const x = Math.round(box.left + box.width / 2);
    const y = Math.round(box.top + box.height / 2);
    const hit = document.elementFromPoint(x, y);
    const describe = (node) => {
      if (!(node instanceof Element)) return String(node);
      const attrs = ["data-desktop-menu", "data-desktop-dialog", "data-desktop-item", "role", "id"]
        .map((name) => (node.hasAttribute(name) ? "[" + name + "=" + node.getAttribute(name) + "]" : ""))
        .join("");
      return node.tagName.toLowerCase() + attrs + (node.className ? "." + String(node.className).trim().split(/\\s+/).join(".") : "");
    };
    return {
      x,
      y,
      matchedSelector: matched,
      matched: matched.slice(${DIALOG.length + 1}),
      hiddenCandidates: hidden,
      box: [Math.round(box.top), Math.round(box.left), Math.round(box.width), Math.round(box.height)],
      viewport: [window.innerWidth, window.innerHeight],
      hit: hit === element || element.contains(hit) ? "self" : describe(hit),
    };
  })()`;
  let point = null;
  let previous = null;
  for (let attempt = 0; attempt < 12; attempt += 1) {
    point = await pageEval(page, aimed);
    if (point.error) break;
    if (previous && previous.box.join() === point.box.join()) break;
    previous = point;
    await sleep(120);
  }
  note(`press ${fulls.map((item) => item.slice(DIALOG.length + 1)).join(" | ")} at`, point);
  assert(!point.error, `press target ${JSON.stringify(fulls)} is ${point.error}`);
  assert(point.hit === "self", `press ${point.matched} would land on ${point.hit}, not the control`);
  // The click is sent at the coordinate that was just hit-tested, not re-resolved from the selector:
  // re-querying could pick a different node than the one the check above approved.
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: point.x, y: point.y, button: "left", clickCount: 1 });
  await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: point.x, y: point.y, button: "left", clickCount: 1 });
  await sleep(320);
}

async function chooseRadio(page, selector) {
  const changed = await pageEval(page, `(() => {
    const input = document.querySelector(${JSON.stringify(DIALOG)}).querySelector(${JSON.stringify(selector)});
    if (!input || input.disabled) return false;
    input.checked = true;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return input.checked === true;
  })()`);
  assert(changed, `radio ${selector} is missing or disabled`);
  await sleep(220);
}

async function typeNumber(page, name, value) {
  await page.setInput(`${DIALOG} input[name="${name}"]`, String(value));
  await sleep(220);
}

/** The percent the fit mode must resolve to for this paper, these margins and these pixels. */
function expectedFitPercent({ widthMm, heightMm, margins, wide, tall, surface }) {
  const boxWidthPx = (widthMm - margins.left - margins.right) * MM_TO_PX;
  const boxHeightPx = (heightMm - margins.top - margins.bottom) * MM_TO_PX;
  const raw = Math.min((boxWidthPx * wide) / surface.widthPx, (boxHeightPx * tall) / surface.heightPx) * 100;
  const bounded = Math.min(400, Math.max(10, raw));
  return Math.round(bounded * 100) / 100;
}

async function main() {
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
  await verifyServedBundles();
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
    contract: "cubi-page-setup-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    bundleFingerprint,
    bundleFiles,
    servedBundles,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  function writeReport() {
    report.scenarios = scenarios;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "page-setup-v26.json"), json);
    writeFileSync(join(evidenceDir, "page-setup-v26.json"), json);
  }

  try {
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await pageEval(page, 'Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await pageEval(page, 'fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const plannerClicked = await pageEval(page, `(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(plannerClicked, "Planner login button is missing");
    await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
    await page.click('[data-project-id="preview-rps-01"]');
    await page.waitForSelector(".cp-p6 #workspace", "workspace surface");
    await sleep(900);

    await scenario("S1", "File > Page Setup opens the tabbed dialog with the page it will print", async () => {
      const before = await printRule(page);
      note("style elements before opening", before.count);
      await openPageSetup(page, "menu");
      const state = await dialogState(page);
      assert(state.exists && state.open, "the dialog did not open from the File menu row");
      assert(state.title.length > 0, "the dialog has no title");
      // Help :33747-33756 lists the dialog's tabs; CUBI implements Page and Margins, and the
      // surface says so rather than showing tabs it cannot honour.
      assert(JSON.stringify(state.tabs.map((tab) => tab.id)) === JSON.stringify(["page", "margins"]), `tab strip is ${JSON.stringify(state.tabs)}`);
      assert(state.tabs[0].selected === "true" && state.tabs[1].selected === "false", `aria-selected is ${JSON.stringify(state.tabs)}`);
      assert(JSON.stringify(state.panels) === JSON.stringify([{ id: "page", hidden: false }, { id: "margins", hidden: true }]), `panels are ${JSON.stringify(state.panels)}`);
      assert(state.tabField === "page", `the submitted tab field reads ${state.tabField}`);
      // "Width: Displays the width of the selected paper size" - A4 landscape reads the long side
      // as width, which only a real table turned by the orientation can say.
      assert(state.paperWidth === "297 mm", `Width read-out is ${state.paperWidth}`);
      assert(state.paperHeight === "210 mm", `Height read-out is ${state.paperHeight}`);
      assert(state.contract === "A4 landscape · 10/10/10/10 mm · 100%", `contract read-out is ${state.contract}`);
      assert(state.groups.length === 3, `scaling groups are ${state.groups.length}`);
      assert(state.applyButton && state.defaultButton, "the dialog lost Apply or Default");
      // Opening the dialog changes nothing: the page rules belong to Apply/OK, not to a click.
      const after = await printRule(page);
      assert(after.css === before.css, "opening the dialog rewrote the print rules");
      await capture(page, "s1-page-tab");
      return { tabs: state.tabs.map((tab) => tab.id), contract: state.contract, paper: [state.paperWidth, state.paperHeight] };
    });

    await scenario("S2", "the Margins tab shows the sample without touching the print rules", async () => {
      const before = await printRule(page);
      const stored = await storedSetup(page);
      await press(page, '[data-page-setup-tab="margins"]');
      const state = await dialogState(page);
      assert(JSON.stringify(state.panels) === JSON.stringify([{ id: "page", hidden: true }, { id: "margins", hidden: false }]), `panels are ${JSON.stringify(state.panels)}`);
      assert(state.tabs[0].selected === "false" && state.tabs[1].selected === "true", `aria-selected is ${JSON.stringify(state.tabs)}`);
      // CB-22's class: a named control inside a form that survives a reload. The hidden field has
      // to follow the visible panel even though nothing wrote it.
      assert(state.tabField === "margins", `the submitted tab field still reads ${state.tabField}`);
      // "Sample: Shows how the selected margins will appear on the printed page" - the drawing and
      // the numbers come from the same contract the @page rule will carry.
      assert(state.sampleRatio === "297/210", `sample ratio is ${state.sampleRatio}`);
      // Each inset is that margin over the axis it eats: top/bottom over the 210 mm height
      // (10/210 = 4.76%), left/right over the 297 mm width (10/297 = 3.37%). A sample that used the
      // same figure on both axes would be drawing a portrait sheet inside a landscape one.
      assert(
        state.sampleInsets?.top === "4.76%" && state.sampleInsets?.bottom === "4.76%"
          && state.sampleInsets?.left === "3.37%" && state.sampleInsets?.right === "3.37%",
        `sample insets are ${JSON.stringify(state.sampleInsets)}`,
      );
      assert(state.sampleLabel === "297 mm × 210 mm · 277 mm × 190 mm", `printed-area read-out is ${state.sampleLabel}`);
      const after = await printRule(page);
      const storedAfter = await storedSetup(page);
      assert(after.css === before.css, "switching tabs rewrote the print rules");
      assert(JSON.stringify(storedAfter) === JSON.stringify(stored), "switching tabs wrote the contract");
      await capture(page, "s2-margins-tab");
      return { tabField: state.tabField, sampleLabel: state.sampleLabel, insets: state.sampleInsets };
    });

    await scenario("S3", "Apply with a declared percent writes the zoom rule and keeps the dialog open", async () => {
      await press(page, '[data-page-setup-tab="page"]');
      await chooseRadio(page, 'input[name="pageSetupScalingMode"][value="percent"]');
      await typeNumber(page, "pageSetupScalingPercent", 150);
      const live = await dialogState(page);
      // Only the selected mode's number stays editable, so a stale number from another mode cannot
      // be submitted beside the one the user chose.
      assert(live.groups.find((group) => group.mode === "percent")?.numberFields[0]?.disabled === false, "the percent field is disabled while selected");
      assert(live.groups.find((group) => group.mode === "fit-pages")?.numberFields.every((field) => field.disabled), "an unselected fit mode left its fields enabled");
      assert(live.scalingValue === "150%", `the printed-size read-out is ${live.scalingValue}`);
      await press(page, "[data-page-setup-apply]");
      const stillOpen = await dialogState(page);
      assert(stillOpen.open, 'Apply closed the dialog; Help says "without closing this dialog box"');
      const rule = await printRule(page);
      assert(rule.present && rule.count === 1, `print rules are ${JSON.stringify({ present: rule.present, count: rule.count })}`);
      assert(rule.css.includes("@page { size: A4 landscape; margin: 10mm 10mm 10mm 10mm; }"), `page rule is ${rule.css}`);
      assert(rule.css.includes(".cp-p6 #workspace { zoom: 150%; }"), `zoom rule is ${rule.css}`);
      assert(rule.zoom === "150" && rule.mode === "percent" && rule.basis === "declared", `decision attributes are ${JSON.stringify([rule.zoom, rule.mode, rule.basis])}`);
      assert(stillOpen.contract === "A4 landscape · 10/10/10/10 mm · 150%", `contract read-out is ${stillOpen.contract}`);
      const stored = await storedSetup(page);
      const mine = Object.values(stored.values).find((value) => value?.scaling?.percent === 150);
      assert(mine, `no stored contract carries the applied percent: ${JSON.stringify(stored.values)}`);
      await capture(page, "s3-apply-percent");
      return { css: rule.css, zoom: rule.zoom, basis: rule.basis, storedKeys: stored.keys };
    });

    await scenario("S4", "a fit mode resolves against the measured page, twice, without compounding", async () => {
      const surfaceFirst = await measureSurface(page);
      assert(surfaceFirst && surfaceFirst.widthPx > 0 && surfaceFirst.heightPx > 0, `no measurable workspace surface: ${JSON.stringify(surfaceFirst)}`);
      note("surface measured while the page is at 150%", surfaceFirst);
      await chooseRadio(page, 'input[name="pageSetupScalingMode"][value="fit-pages"]');
      await typeNumber(page, "pageSetupFitWide", 2);
      await typeNumber(page, "pageSetupFitTall", 2);
      const live = await dialogState(page);
      assert(live.scalingValue === "fit 2x2", `the printed-size read-out is ${live.scalingValue}`);
      await press(page, "[data-page-setup-apply]");
      const first = await printRule(page);
      assert(first.mode === "fit-pages", `the rule says the mode is ${first.mode}`);
      assert(/^fit 2x2 over \d+x\d+px$/.test(first.basis ?? ""), `basis is ${first.basis}`);
      const expected = expectedFitPercent({
        widthMm: 297,
        heightMm: 210,
        margins: { top: 10, right: 10, bottom: 10, left: 10 },
        wide: 2,
        tall: 2,
        surface: surfaceFirst,
      });
      note("percent implied by paper, margins and measurement", expected);
      assert(Number(first.zoom) === expected, `resolved zoom ${first.zoom} is not the ${expected} the geometry implies`);
      assert(first.css.includes(`.cp-p6 #workspace { zoom: ${expected}%; }`), `zoom rule is ${first.css}`);
      // Re-applying the unchanged contract must land on the same number. A measurement taken from a
      // surface that already carries a zoom would drift here, and the drift would be invisible in
      // the dialog because every read-out would still look plausible.
      const surfaceSecond = await measureSurface(page);
      note("surface measured after the fit rule was applied", surfaceSecond);
      await press(page, "[data-page-setup-apply]");
      const second = await printRule(page);
      assert(second.zoom === first.zoom, `a second Apply moved the resolved zoom from ${first.zoom} to ${second.zoom}`);
      assert(second.basis === first.basis, `a second Apply changed the basis from ${first.basis} to ${second.basis}`);
      await capture(page, "s4-fit-pages");
      return { resolved: second.zoom, basis: second.basis, surfaceFirst, surfaceSecond, expected };
    });

    await scenario("S5", "the contract survives a real reload for this user and project", async () => {
      const beforeReload = await printRule(page);
      const stored = await storedSetup(page);
      await page.reload(".cp-p6 #workspace", "workspace after reload");
      await sleep(900);
      const afterReload = await printRule(page);
      assert(afterReload.present, "the reloaded document carries no print rules");
      assert(afterReload.css === beforeReload.css, `the reloaded rules differ: ${afterReload.css}`);
      assert(afterReload.zoom === beforeReload.zoom, `the reloaded zoom is ${afterReload.zoom}, was ${beforeReload.zoom}`);
      await openPageSetup(page, "rail");
      const state = await dialogState(page);
      assert(state.open, "the Print rail row no longer raises the dialog");
      assert(state.tabField === "page", `the reloaded dialog opens on tab field ${state.tabField}`);
      assert(state.panels[0].hidden === false && state.panels[1].hidden === true, `panels are ${JSON.stringify(state.panels)}`);
      const fitGroup = state.groups.find((group) => group.mode === "fit-pages");
      assert(fitGroup?.radioChecked, "the stored fit mode is not the checked radio after a reload");
      assert(fitGroup?.numberFields.find((field) => field.name === "pageSetupFitWide")?.value === "2", `wide came back as ${JSON.stringify(fitGroup?.numberFields)}`);
      assert(state.contract === `A4 landscape · 10/10/10/10 mm · fit 2x2`, `contract read-out is ${state.contract}`);
      const keys = Object.keys(stored.values);
      note("storage keys this run wrote", keys);
      assert(keys.length >= 1, "no per-user page setup was stored");
      await capture(page, "s5-after-reload");
      return { keys, zoom: afterReload.zoom, basis: afterReload.basis, contract: state.contract };
    });

    await scenario("S6", "Default returns every field to the shipped contract and drops the zoom rule", async () => {
      await press(page, "[data-dialog-default]");
      const state = await dialogState(page);
      assert(state.open, "Default closed the dialog");
      assert(state.size === "A4" && state.orientation === "landscape", `paper is ${state.size} ${state.orientation}`);
      assert(state.paperWidth === "297 mm" && state.paperHeight === "210 mm", `read-outs are ${state.paperWidth}/${state.paperHeight}`);
      assert(JSON.stringify(state.margins) === JSON.stringify({ top: "10", right: "10", bottom: "10", left: "10" }), `margins are ${JSON.stringify(state.margins)}`);
      assert(state.groups.find((group) => group.mode === "percent")?.radioChecked, "Default left the scaling mode somewhere else");
      assert(state.scalingValue === "100%", `printed-size read-out is ${state.scalingValue}`);
      assert(state.contract === "A4 landscape · 10/10/10/10 mm · 100%", `contract read-out is ${state.contract}`);
      const rule = await printRule(page);
      assert(!rule.css.includes("zoom"), `a normal-size page still carries a zoom rule: ${rule.css}`);
      assert(rule.css.includes("@page { size: A4 landscape; margin: 10mm 10mm 10mm 10mm; }"), `page rule is ${rule.css}`);
      assert(rule.zoom === "100" && rule.basis === "declared", `attributes are ${JSON.stringify([rule.zoom, rule.basis])}`);
      await capture(page, "s6-default");
      return { contract: state.contract, css: rule.css };
    });

    await scenario("S7", "the Margins numbers are the page the print pass gets", async () => {
      await press(page, '[data-page-setup-tab="margins"]');
      const state = await dialogState(page);
      assert(state.tabField === "margins", `the tab field is ${state.tabField}`);
      await typeNumber(page, "pageSetupMarginTop", 5);
      await typeNumber(page, "pageSetupMarginRight", 6);
      await typeNumber(page, "pageSetupMarginBottom", 7);
      await typeNumber(page, "pageSetupMarginLeft", 8);
      const live = await dialogState(page);
      // The sample and the printed area move with the fields, from the same values the rule uses.
      assert(live.sampleLabel === "297 mm × 210 mm · 283 mm × 198 mm", `printed-area read-out is ${live.sampleLabel}`);
      assert(live.sampleInsets?.top === "2.38%" && live.sampleInsets?.left === "2.69%", `sample insets are ${JSON.stringify(live.sampleInsets)}`);
      // OK is a real submit: it closes the dialog and leaves the document on the chosen page.
      await press(page, ['[name="pageSetupAction"][value="ok"]', ".cp-dialog-primary", "[data-dialog-ok]"]);
      await sleep(400);
      const closed = await dialogState(page);
      assert(closed.exists && !closed.open, "OK left the dialog open");
      const rule = await printRule(page);
      assert(rule.css.includes("@page { size: A4 landscape; margin: 5mm 6mm 7mm 8mm; }"), `page rule is ${rule.css}`);
      const stored = await storedSetup(page);
      const mine = Object.values(stored.values).find((value) => value?.margins?.top === 5);
      assert(mine, `the margins the page wrote are not stored: ${JSON.stringify(stored.values)}`);
      assert(mine.scaling.mode === "percent" && mine.scaling.percent === 100, `Default's scaling came back as ${JSON.stringify(mine.scaling)}`);
      await capture(page, "s7-margins-ok");
      return { css: rule.css, sampleLabel: live.sampleLabel, stored: mine };
    });

    await scenario("S8", "Cancel closes the dialog and leaves the applied page alone", async () => {
      await openPageSetup(page, "rail");
      const before = await printRule(page);
      const storedBefore = await storedSetup(page);
      const storedTopBefore = Object.values(storedBefore.values).map((value) => value?.margins?.top).filter((value) => typeof value === "number");
      assert(before.css.includes("margin: 5mm 6mm 7mm 8mm;"), `the page S7 applied is not on screen: ${before.css}`);
      await press(page, '[data-page-setup-tab="margins"]');
      await typeNumber(page, "pageSetupMarginTop", 33);
      // Cancel is Help's discard path: "Closes this dialog box without saving" (pages.txt:30296,
      // :36870 spell the same button), so the typed 33 mm must reach neither the rule nor storage.
      await press(page, "[data-dialog-cancel]");
      await sleep(400);
      const closed = await dialogState(page);
      assert(closed.exists && !closed.open, "Cancel left the dialog open");
      const after = await printRule(page);
      assert(after.css === before.css, `Cancel changed the printed page to ${after.css}`);
      assert(!after.css.includes("33mm"), `Cancel applied the discarded margin: ${after.css}`);
      const storedAfter = await storedSetup(page);
      const storedTopAfter = Object.values(storedAfter.values).map((value) => value?.margins?.top).filter((value) => typeof value === "number");
      assert(JSON.stringify(storedTopAfter) === JSON.stringify(storedTopBefore), `Cancel stored margins ${JSON.stringify(storedTopAfter)}, was ${JSON.stringify(storedTopBefore)}`);
      await capture(page, "s8-cancel-discarded");
      return { before: before.css, after: after.css, storedTop: storedTopAfter };
    });

    await scenario("S9", "a read that lands while the dialog is open does not rebuild it away, and a press held across it still clicks", async () => {
      new Function(RENDER_WATCH);
      await page.cdp.send("Network.enable");
      const installed = await page.cdp.send("Page.addScriptToEvaluateOnNewDocument", { source: RENDER_WATCH });
      // The network is slowed so the boot reads are certain to resolve after the dialog is on screen.
      // In an unslowed window the page can be idle for the whole scenario, and "nothing disturbed the
      // dialog" would then be true of any code, fixed or not.
      await page.cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 1400, downloadThroughput: -1, uploadThroughput: 500000 });
      try {
        await page.reload(".cp-p6 #workspace", "workspace after a slowed reload");
        await openPageSetup(page, "menu");
        const openedAt = await pageEval(page, `(() => {
          window.__cb29watch.node = document.querySelector(${JSON.stringify(DIALOG)});
          window.__cb29watch.openedAt = Math.round(performance.now() - window.__cb29watch.t0);
          return window.__cb29watch.openedAt;
        })()`);
        note("dialog node stamped at ms after boot", openedAt);
        await press(page, '[data-page-setup-tab="margins"]');
        await typeNumber(page, "pageSetupMarginTop", 9);
        // Press the Page tab and hold the button down through the render that the slowed read queues.
        // A rebuilt dialog answers the release with a node the press never touched, and the page sees
        // a mouse-down with no click - which is what a person reads as the button not working.
        const aim = await pageEval(page, `(() => {
          const element = document.querySelector(${JSON.stringify(`${DIALOG} [data-page-setup-tab="page"]`)});
          if (!element) return { error: "missing" };
          element.scrollIntoView({ block: "start", inline: "nearest" });
          const box = element.getBoundingClientRect();
          const x = Math.round(box.left + box.width / 2);
          const y = Math.round(box.top + box.height / 2);
          const hit = document.elementFromPoint(x, y);
          window.__cb29watch.tabNode = element;
          return {
            x, y,
            box: [Math.round(box.left), Math.round(box.top), Math.round(box.width), Math.round(box.height)],
            hit: hit === element || element.contains(hit) ? "self" : (hit?.tagName?.toLowerCase?.() ?? String(hit)),
          };
        })()`);
        note("held press aims at", aim);
        assert(!aim.error && aim.hit === "self", `held press target is ${aim.error ?? aim.hit}`);
        await pageEval(page, "(() => { window.__cb29watch.pressDownAt = null; window.__cb29watch.pointerUpAt = null; return true; })()");
        await page.cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: aim.x, y: aim.y, button: "left", clickCount: 1 });
        // Hold the button until the page says it received the press AND the shell says it parked a
        // repaint. Waiting for the park, rather than for a write, is what keeps the scenario honest: an
        // idle boot window would show no rebuild and no park alike, and would pass for the wrong reason.
        const heldState = `(() => {
          const host = document.querySelector("[data-desktop-host]");
          return [
            window.__cb29watch.pressDownAt,
            Number(host?.dataset?.desktopDeferredRenders ?? 0),
            window.__cb29watch.fetchesWhileOpen,
          ];
        })()`;
        new Function(heldState);
        let waited = 0;
        let landing = await pageEval(page, heldState);
        while (waited < 9000 && !(landing[0] !== null && Number(landing[1]) >= 1)) {
          await sleep(200);
          waited += 200;
          landing = await pageEval(page, heldState);
        }
        note("held press waited on the park", { waited, pointerDownAt: landing[0], deferred: landing[1], fetches: landing[2] });
        const during = await watchRead(page, "button still down, the read landed");
        note("state while the button is held", during);
        await page.cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: aim.x, y: aim.y, button: "left", clickCount: 1 });
        await sleep(400);
        const after = await watchRead(page, "after the release");
        note("state after the release", after);
        await capture(page, "s9-background-read-while-open");
        // The hold window is the time the document says the pointer was down. CDP delivery lags on a
        // booting page (the witness measured 628 ms between the send and the pointerdown), so a write
        // between the two belongs to the time before the press, not to the gesture.
        const down = after.pressDownAt;
        const up = after.pointerUpAt;
        assert(down !== null, `the page never received the pointer-down the harness sent: ${JSON.stringify({ aim, down, up })}`);
        assert(up !== null && up > down, `the held press has no release the page saw: ${JSON.stringify({ down, up })}`);
        const log = after.writeLog || [];
        const held = log.filter((write) => write.destroysLive && write.t >= down && write.t < up);
        const flushed = log.filter((write) => write.destroysLive && write.t >= up);
        assert(during.fetchesWhileOpen >= 1, `no background read resolved while the dialog was open (waited ${waited} ms)`);
        assert(during.deferred >= 1, `the shell parked no repaint during the ${waited} ms the button was down, so the park went untested: ${JSON.stringify(during)}`);
        assert(held.length === 0, `the shell rebuilt the dialog ${held.length} time(s) while the button was down: ${JSON.stringify(held)}`);
        assert(after.flushed >= 1, `the shell parked ${during.deferred} repaint(s) and replayed ${after.flushed}: the held render was lost`);
        assert(flushed.length >= 1, `the parked repaint never landed after the release, so the deferred render was lost: ${JSON.stringify(log)}`);
        assert(after.destructiveWrites >= 1, `no repaint of this dialog happened at all, so the carry went untested: ${JSON.stringify(log)}`);
        assert(during.pressedNodeLivesHere === true, `the repaint threw away the control being pressed (connected ${during.pressedNodeConnected})`);
        assert(during.modal === true, `the repaint left the dialog out of the top layer, so the page paints over it (modal ${during.modal})`);
        assert(during.tabField === "margins", `the repaint moved the visible tab to ${during.tabField}`);
        assert(during.typedTop === "9", `the repaint reset the typed margin to ${during.typedTop}`);
        assert(after.modal === true, `the dialog is not modal after the release (modal ${after.modal})`);
        assert(
          after.tabField === "page"
            && after.panels?.[0]?.id === "page" && after.panels[0].hidden === false
            && after.panels?.[1]?.id === "margins" && after.panels[1].hidden === true,
          `the held press did not switch the tab: ${JSON.stringify([after.tabField, after.panels])}`,
        );
        assert(after.typedTop === "9", `the margin typed before the read came back as ${after.typedTop}`);
        assert(/\d{4}-\d{2}-\d{2}/.test(after.dataDateCell ?? ""), `the read's own value never reached the page: ${after.dataDateCell}`);
        return {
          openedAt,
          writes: after.writes,
          pointerDownAt: down,
          pointerUpAt: up,
          waitedForPark: waited,
          deferredDuringHold: during.deferred,
          flushedAfterRelease: after.flushed,
          writesHeld: held.length,
          writesAfterRelease: flushed.length,
          destructiveWrites: after.destructiveWrites,
          fetchesWhileOpen: during.fetchesWhileOpen,
          lastUrl: during.lastUrl,
          sameNodeDuring: during.sameNode,
          modalDuring: during.modal,
          pressedNodeLivesHere: during.pressedNodeLivesHere,
          tabBeforeRelease: during.tabField,
          typedTopDuring: during.typedTop,
          tabAfterRelease: after.tabField,
          typedTop: after.typedTop,
          dataDateCell: after.dataDateCell,
        };
      } finally {
        await page.cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
        await page.cdp.send("Page.removeScriptToEvaluateOnNewDocument", { identifier: installed.identifier });
      }
    });

    await closeDialog(page);
    assert(exceptions.length === 0, `page threw ${exceptions.length} exception(s): ${exceptions[0] ?? ""}`);
    assert(apiFailures.length === 0, `API 5xx during the run: ${apiFailures.map((item) => item.url).join(", ")}`);
    assert(servedBundles.every((entry) => entry.matchesDisk), "a served bundle did not match this checkout");
  } finally {
    writeReport();
    log(`\nScenarios: ${report.passed} pass, ${report.failed} fail`);
    log(`bundles ${bundleFingerprint} served ${servedBundles.filter((entry) => entry.matchesDisk).length}/${servedBundles.length}`);
    if (report.failed > 0) process.exitCode = 1;
    await chrome.stop();
  }
}

if (process.env.CUBI_PAGE_SETUP_PARSE_CHECK) {
  // The page code below is built from templates, so this file's own syntax says nothing about it.
  // This mode parses the installed watch without launching a browser.
  new Function(RENDER_WATCH);
  console.log(`PARSE CHECK OK: ${RENDER_WATCH.length} chars of page code for the S9 watch`);
  process.exit(0);
}

await main();
