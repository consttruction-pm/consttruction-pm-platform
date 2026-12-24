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
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/page-setup-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it as the first thing the finally does, because the CI
 *   witness job builds and serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a
 *   preview you already serve; then nothing is booted and nothing is stopped. The print pass needs a
 *   real browser, so this harness is witnessed on the hosted runner rather than against a port.
 */

import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";
import { execFileSync } from "node:child_process";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead, pinWorkspaceLanguage } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";
import { pdfSheetTexts, tokenSheetCounts } from "./pdf-text.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
// CB-67: the default moved to this unit's own date. The harness wrote its artifact and PDFs into
// `page-setup-v26-2026-12-13`, which is the folder CB-29's v1 witness is committed in - so any run of the current
// contract silently overwrote another unit's evidence with a document of a different shape. `CUBI_EVIDENCE_DATE`
// still overrides it; the default no longer has to be set for a run to be safe.
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-24";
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
// Every PDF the band scenarios print, collected here so the report can carry the same files the run
// measured. A witness that counts text on a sheet is only reviewable if the sheet itself is kept.
const printedDocs = [];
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

// The bundles carry the code; styles.css carries the print rules this unit is judged on (`@page`,
// the band rules, and the box the flow band hangs from). S14's first red run failed inside a CSS
// rule the bundles never see, so the stylesheet's served bytes are hashed too: a run green about
// stale CSS is not evidence.
const cssDiskBytes = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "styles.css"));
const servedCss = {
  name: "styles.css",
  bytes: cssDiskBytes.length,
  diskSha256: createHash("sha256").update(cssDiskBytes).digest("hex"),
  servedSha256: null,
  matchesDisk: false,
};

const servedBundles = [];
async function verifyServedBundles() {
  try {
    const response = await fetch(`${baseUrl}/styles.css`);
    if (response.ok) servedCss.servedSha256 = createHash("sha256").update(new Uint8Array(await response.arrayBuffer())).digest("hex");
  } catch {
    servedCss.servedSha256 = null;
  }
  servedCss.matchesDisk = servedCss.servedSha256 === servedCss.diskSha256;
  if (!servedCss.matchesDisk) throw new Error(`SERVED_CSS_NOT_CHECKOUT: styles.css served ${servedCss.servedSha256} disk ${servedCss.diskSha256}`);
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
      // Which side the page itself believes has a band, as the writer recorded it.
      header: style.dataset.cubiPageSetupHeader ?? null,
      footer: style.dataset.cubiPageSetupFooter ?? null,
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

/**
 * CB-62c: Help v26 Ch.2 prints "No" for the Page Setup row under its own "Displays by default?" column
 * (pages.txt:5310), and `cmd()` now derives that column (apps/web/src/toolbar-icon-first-run.generated.ts), so the
 * Print toolbar sits on the rail while this icon does not. The rail scenarios take the route the chapter gives a
 * user - that toolbar's Add or Remove Buttons checklist, whose rows are `toggle-button` menuitems carrying
 * `aria-checked` (workspace-toolbar-view.ts:339-353) - and the press goes through the product's own handler, which is
 * what writes the preference. Nothing here seeds a `cubi:workspace-toolbars:v2:<user>` key by hand.
 *
 * Called before every rail entry, so it is idempotent: the first call is the one that measures the default, and it
 * has to read "false" or the column never reached the registry.
 */
let railRevealMeasured = false;
async function ensureRailButton(page, familyId, commandId) {
  const state = await pageEval(page, `(() => {
    const painted = Boolean(document.querySelector('[data-tool-rail-button][data-tool-command-id="${commandId}"]'));
    if (painted) return { painted: true, listed: null };
    const trigger = document.querySelector('[data-tool-family="${familyId}"] [data-tool-add-remove]');
    if (!trigger) return { painted: false, error: "no Add or Remove control for ${familyId}" };
    trigger.click();
    const row = [...document.querySelectorAll('.cp-tool-menu [data-tool-menu-action="toggle-button"]')]
      .find((item) => item.dataset.toolFamily === "${familyId}" && item.dataset.toolCommand === "${commandId}");
    if (!row) return { painted: false, error: "the ${familyId} checklist lists no ${commandId} row" };
    const listed = row.getAttribute("aria-checked");
    if (listed === "false") row.click();
    document.querySelectorAll(".cp-tool-menu").forEach((menu) => menu.remove());
    return { painted: Boolean(document.querySelector('[data-tool-rail-button][data-tool-command-id="${commandId}"]')), listed };
  })()`);
  if (!railRevealMeasured) {
    railRevealMeasured = true;
    assert(state.painted || state.listed === "false", `the ${commandId} rail entry is unmeasurable: ${JSON.stringify(state)}`);
    assert(state.listed === "false", `${commandId} was listed "${state.listed}" in the ${familyId} checklist, not Help's No`);
    note("rail icon revealed through its toolbar's checklist (CB-62c, pages.txt:5310)", { command: commandId, toolbar: familyId, ...state });
  }
  assert(state.painted, `${commandId} never reached the ${familyId} rail from its own checklist: ${JSON.stringify(state)}`);
  return state;
}

async function openPageSetup(page, via = "menu") {
  if (via === "rail") await ensureRailButton(page, "print", "print.page-setup");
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
      // The other way a parked repaint is resolved: a newer render lands before the release's flush
      // timer and paints this state, so the held one is moot rather than lost. Read together with the
      // flush counter, the two cover every repaint the shell said it held back.
      superseded: Number(document.querySelector("[data-desktop-host]")?.dataset?.desktopSupersededRenders ?? 0),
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

/**
 * Choose an option of a dialog select. The value is set and both events are dispatched because the
 * dialog syncs on "input" while the submit path reads on "change"; a scenario that fired only one of
 * them would leave the read-outs behind the control and the assertion would be about the harness.
 */
async function chooseSelect(page, name, value) {
  const done = await pageEval(page, `(() => {
    const select = document.querySelector(${JSON.stringify(DIALOG)}).querySelector('select[name="${name}"]');
    if (!select) return "missing";
    if (select.disabled) return "disabled";
    if (![...select.options].some((option) => option.value === ${JSON.stringify(String(value))})) return "no such option";
    select.value = ${JSON.stringify(String(value))};
    select.dispatchEvent(new Event("input", { bubbles: true }));
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return "set";
  })()`);
  assert(done === "set", `select ${name} = ${value}: ${done}`);
  await sleep(220);
}

/** Tick or untick a dialog checkbox through the same two events a person's click produces. */
async function tickCheckbox(page, name, want) {
  const done = await pageEval(page, `(() => {
    const box = [...document.querySelector(${JSON.stringify(DIALOG)}).querySelectorAll('input[name="${name}"]')]
      .find((input) => input.type === "checkbox");
    if (!box) return "missing";
    if (box.disabled) return "disabled";
    box.checked = ${JSON.stringify(Boolean(want))};
    box.dispatchEvent(new Event("input", { bubbles: true }));
    box.dispatchEvent(new Event("change", { bubbles: true }));
    return box.checked === ${JSON.stringify(Boolean(want))} ? "set" : "did not take";
  })()`);
  assert(done === "set", `checkbox ${name} -> ${want}: ${done}`);
  await sleep(220);
}

/**
 * The Header/Footer tab as the running dialog holds it. Read from the controls rather than from the
 * model so that a scenario can say the tab the user edited is the tab that was applied.
 */
async function bandForm(page, kind) {
  const side = kind === "header" ? "Header" : "Footer";
  return pageEval(page, `(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    const panel = dialog.querySelector('[data-page-setup-panel="${kind}"]');
    const select = (name) => dialog.querySelector('select[name="pageSetup${side}' + name + '"]');
    const sections = select("Sections");
    const include = select("IncludeOn");
    const height = select("HeightIn");
    const hiddenInput = dialog.querySelector('input[type=hidden][name="pageSetup${side}Dividers"]');
    const checkbox = [...dialog.querySelectorAll('input[name="pageSetup${side}Dividers"]')].find((i) => i.type === "checkbox");
    const rows = [...panel.querySelectorAll('[data-page-setup-band-section]')].map((row) => ({
      count: row.getAttribute("data-page-setup-band-section"),
      hidden: row.hasAttribute("hidden"),
      disabled: Boolean(row.querySelector("select")?.disabled),
      value: row.querySelector("select")?.value ?? null,
    }));
    const strip = dialog.querySelector('[data-page-setup-sample-band="${kind}"]');
    return {
      panelHidden: panel ? panel.hasAttribute("hidden") : null,
      sections: sections?.value ?? null,
      includeOn: include?.value ?? null,
      includeOnOptions: include ? [...include.options].map((option) => option.value) : [],
      heightIn: height?.value ?? null,
      heightOptions: height ? [...height.options].map((option) => option.value) : [],
      dividers: checkbox?.checked ?? null,
      dividersHiddenValue: hiddenInput?.value ?? null,
      subjects: select("Subject1") ? [...panel.querySelectorAll("[data-page-setup-band-subject]")].map((node) => node.value) : [],
      subjectOptions: [...(select("Subject1")?.options ?? [])].map((option) => option.value),
      rows,
      readout: dialog.querySelector('[data-page-setup-band-readout="${kind}"]')?.textContent?.trim() ?? null,
      subjectsOut: dialog.querySelector('[data-page-setup-band-subjects="${kind}"]')?.textContent?.trim() ?? null,
      sampleStrip: strip ? {
        hidden: strip.hasAttribute("hidden"),
        top: strip.style.top || null,
        bottom: strip.style.bottom || null,
        height: strip.style.height || null,
        placement: strip.getAttribute("data-page-setup-band-placement") ?? null,
        overlaps: strip.getAttribute("data-page-setup-band-overlaps") ?? null,
      } : null,
    };
  })()`);
}

/**
 * The Options tab (CB-31, Help :33649-33682) as the running dialog holds it. Availability is read
 * from the controls themselves: an unavailable checkbox is disabled on BOTH of its inputs and its
 * row carries `data-page-setup-print-unavailable`, so a scenario can say the view - not the harness
 * - made the choice unavailable.
 */
async function optionsForm(page) {
  return pageEval(page, `(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    const panel = dialog.querySelector('[data-page-setup-panel="options"]');
    const kind = (side) => {
      const node = dialog.querySelector('select[name="pageSetupTimescale' + side + 'Kind"]');
      return {
        value: node?.value ?? null,
        disabled: Boolean(node?.disabled),
        options: node ? [...node.options].map((option) => option.value) : [],
        date: dialog.querySelector('input[name="pageSetupTimescale' + side + 'Date"]')?.value ?? null,
        dateDisabled: Boolean(dialog.querySelector('input[name="pageSetupTimescale' + side + 'Date"]')?.disabled),
      };
    };
    const box = (name) => {
      const input = [...dialog.querySelectorAll('input[name="' + name + '"]')].find((node) => node.type === "checkbox");
      const hidden = [...dialog.querySelectorAll('input[name="' + name + '"]')].find((node) => node.type === "hidden");
      return input ? {
        checked: input.checked,
        disabled: input.disabled,
        hiddenDisabled: Boolean(hidden?.disabled),
        hiddenValue: hidden?.value ?? null,
        unavailable: Boolean(input.closest("[data-page-setup-print-unavailable]")),
        // Judged on the element the dialog emits, not on its English wording: the preview page runs in
        // Persian, where t(locale, en, fa) renders the note in Persian and a text match would report a
        // shipped control as missing. The text is still read, so an empty span cannot pass.
        note: (() => {
          const span = input.closest("label")?.querySelector(".cp-dialog-availability-note");
          return Boolean(span && span.textContent.trim().length > 0);
        })(),
        noteText: input.closest("label")?.querySelector(".cp-dialog-availability-note")?.textContent?.trim() ?? null,
      } : null;
    };
    return {
      panelHidden: panel ? panel.hasAttribute("hidden") : null,
      start: kind("Start"),
      finish: kind("Finish"),
      activityTable: box("pageSetupPrintActivityTable"),
      allColumns: box("pageSetupPrintAllColumns"),
      gridLines: box("pageSetupPrintGridLines"),
      ganttChart: box("pageSetupPrintGanttChart"),
      profile: box("pageSetupPrintProfile"),
      spreadsheet: box("pageSetupPrintSpreadsheet"),
      traceLogic: box("pageSetupPrintTraceLogic"),
      breakGroups: box("pageSetupBreakPageEveryGroup"),
    };
  })()`);
}

/**
 * The Options tab's one-line read-out, together with the words the shipped markup carries in
 * data-* attributes. A scenario compares the line to those attributes rather than to an English
 * literal: the preview page renders through t(locale, en, fa), so the wording belongs to the locale
 * while the composition belongs to the contract (workspace-dialogs.ts, pageSetupOptionsReadout and
 * the live re-assembly in the dialog's change handler, which reads the same attributes).
 */
async function optionsReadout(page) {
  return pageEval(page, `(() => {
    const node = document.querySelector(${JSON.stringify(DIALOG + " [data-page-setup-options-readout]")});
    if (!node) return null;
    const words = {};
    for (const name of ["fullText", "onText", "offText", "movedNone", "breaksOn", "breaksOff"]) {
      words[name] = node.dataset[name] ?? null;
    }
    return { text: node.textContent.trim(), ...words };
  })()`);
}

/**
 * One printable token per group the table breaks for, chosen from the group's own rows before the
 * sheet exists. A group label cannot be the token: the WBS column carries the author's screen width
 * into print, so a long name reaches the paper as an ellipsis ("…side Pump Station Upgrade"), and the
 * root group's band row holds nothing else that the rest of the table does not also hold. So the
 * token is searched among the group's cells, and a cell qualifies only when the layout the print pass
 * consumes paints it whole (nothing in the row is clipped), its text appears nowhere outside this
 * group, it carries no Persian glyphs (the extracted runs are bidi-reordered), and it is not inside a
 * print band, which repeats on every sheet by design. The scenario says which group had no candidate
 * rather than assuming one.
 */
async function groupPrintTokens(page) {
  return pageEval(page, `(() => {
    const grid = document.querySelector("#cp-activity-grid");
    if (!grid) return { error: "no activity grid in the document" };
    const rows = [...grid.querySelectorAll("tbody tr")];
    const bandText = [...document.querySelectorAll("[data-cubi-print-band]")].map((node) => (node.textContent ?? "")).join(" | ");
    const groups = [];
    let current = null;
    for (const row of rows) {
      // The group boundary is the band row, not the print marker: the marker is what this scenario is
      // being tested, so the segments cannot be cut with it. cp-p6-wbs-band sits on the row in both
      // states (workspace-view.ts:5695, :5776); run 9 cut on the marker alone and met zero groups once
      // the mark was off, which is exactly the state the control print has to be in.
      if (row.classList.contains("cp-p6-wbs-band") || row.hasAttribute("data-print-group-break")) {
        current = { label: (row.querySelector(".cp-p6-wbs-name")?.textContent ?? "").trim(), cells: [], marked: row.hasAttribute("data-print-group-break") };
        groups.push(current);
      }
      if (!current) continue;
      for (const cell of row.querySelectorAll("th, td")) {
        const text = (cell.textContent ?? "").replace(/\\s+/g, " ").trim();
        if (!text) continue;
        const clipped = [cell, ...cell.querySelectorAll("*")].some((node) => node.scrollWidth - node.clientWidth > 1);
        current.cells.push({ text, clipped });
      }
    }
    const every = groups.flatMap((group) => group.cells.map((cell) => cell.text));
    const picks = groups.map((group) => {
      const here = group.cells.filter((cell) => cell.text).map((cell) => cell.text);
      const candidates = group.cells.filter((cell) =>
        !cell.clipped
        && cell.text.length >= 6
        && !/[\\u0600-\\u06FF\\u200E\\u200F]/.test(cell.text)
        && !bandText.includes(cell.text)
        && every.filter((text) => text === cell.text).length === here.filter((text) => text === cell.text).length
      );
      candidates.sort((a, b) => b.text.length - a.text.length || (a.text < b.text ? -1 : 1));
      const seen = [];
      for (const cell of candidates) if (!seen.includes(cell.text) && seen.length < 8) seen.push(cell.text);
      return { label: group.label, candidates: seen, considered: candidates.length, marked: group.marked };
    });
    return { groups: picks, rows: rows.length, carriers: groups.length, marked: groups.filter((group) => group.marked).length };
  })()`);
}

/**
 * Which of the DOM's candidate strings the paper actually carries once, from a real print.
 *
 * A cell that is not clipped on screen can still reach the sheet ellipsized: the printed table is A4
 * landscape wide, not the 1424 px viewport wide, and emulating print media does not change the viewport
 * the layout was computed against. Run 8 measured both halves of this - the root band and
 * "Commissioning and handover" were picked from unclipped cells and appeared on no sheet of the PDF at
 * all, while the paper carried their clipped forms ("−1side Pump Station Upgrade…",
 * "−6mmissioning and handover…"). So a token is only a token if the paper says so, and "exactly one
 * sheet" is the test: a string on every sheet is page furniture, a string on none is clipped away.
 *
 * Run 7 found the other half of that sentence. One sheet is not one drawing: on a control whose whole board
 * collapses onto a single sheet, every token that appears at all appears on exactly one sheet, including a
 * token that the sheet draws twice. "Commissioning" was credited to "MEP works" on such a control, and on the
 * marked print it was found on the next group's sheet too, inside the clipped band "−6Commissioning and hando…".
 * The sheet map then reported a page break that was never missing. So a candidate has to be drawn once in the
 * document as well, which is what `tokenHits` measures and `countOnPaper` counts.
 */
function paperTokens(candidatesByGroup, sheetsHolding, tokenHits = {}) {
  const picked = [];
  const dropped = [];
  for (const entry of candidatesByGroup) {
    const once = (token) => (sheetsHolding[token] ?? []).length === 1 && Number(tokenHits[token] ?? 0) === 1;
    const hit = (entry.candidates ?? []).find(once);
    if (hit) picked.push({ label: entry.label, token: hit, sheets: (sheetsHolding[hit] ?? []).length, hits: Number(tokenHits[hit] ?? 0) });
    else dropped.push({ label: entry.label, candidates: entry.candidates ?? [], onPaper: (entry.candidates ?? []).map((token) => (sheetsHolding[token] ?? []).length),
      onPaperHits: (entry.candidates ?? []).map((token) => Number(tokenHits[token] ?? 0)) });
  }
  return { picked, dropped };
}

/**
 * The Gantt sight-lines layer as the live document holds it.
 */
async function sightLayer(page) {
  return pageEval(page, `(() => {
    const layer = document.querySelector("#cp-gantt .cp-gantt-sight-lines");
    return { present: Boolean(layer), lines: layer ? layer.querySelectorAll(".cp-gantt-sight-line").length : 0 };
  })()`);
}

/**
 * Move the "Major horizontal line above every summary" preference through the Bars dialog, which is
 * the surface the app puts it on, and report the value the dialog held beforehand so the caller can
 * put it back.
 *
 * This exists because sight lines are off in DEFAULT_GANTT (workspace-presentation.ts:479): a preview
 * database that has been re-seeded renders no .cp-gantt-sight-lines element at all, and a scenario that
 * then claims "the grid mark took the sight lines off the paper" would be asserting about nothing. Run 5
 * showed exactly that - the layer was "missing", not "none". So S16 creates the layer first, measures it,
 * and restores the preference afterwards.
 */
async function setSightLines(page, want) {
  const opened = await pageEval(page, `(() => {
    const button = [...document.querySelectorAll('[data-desktop-command="dialog.bars"]')]
      .find((node) => node.getClientRects().length > 0 && !node.disabled);
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(opened, "the Bars dialog command is not rendered, so the sight-line preference is unreachable");
  await page.waitForSelector('dialog[data-desktop-dialog="bars"][open]', "bars dialog", 8000);
  await sleep(200);
  const outcome = await pageEval(page, `(() => {
    const dialog = document.querySelector('dialog[data-desktop-dialog="bars"]');
    const form = dialog.querySelector('[data-dialog-form="bars"]');
    const box = form?.querySelector('[name="gantt.sightLines.beforeSummaries"]');
    if (!box) return { error: "the Bars dialog carries no sight-line checkbox" };
    const was = box.checked;
    if (was === ${JSON.stringify(Boolean(want))}) {
      dialog.querySelector("[data-dialog-cancel]")?.click();
      return { was, changed: false };
    }
    box.checked = ${JSON.stringify(Boolean(want))};
    form.querySelector("[data-dialog-ok]").click();
    return { was, changed: true };
  })()`);
  assert(!outcome.error, `setSightLines: ${outcome.error}`);
  await page.waitFor(`!document.querySelector('dialog[data-desktop-dialog="bars"]')?.open`, "bars dialog closed", 8000);
  await sleep(outcome.changed ? 700 : 200);
  return outcome;
}

/**
 * Print the live document to a real PDF and say which sheets carry each token.
 *
 * This is the measurement the Header and Footer tabs are judged on. "Include on: All Pages" and
 * "Include on: First Page" cannot be told apart by any rule the page exposes on screen - both write a
 * band with the same height and the same text - so the witness asks the print pass itself. The PDF is
 * kept in the run's artifact directory and identified in the report by its digest; the text of each
 * sheet is recovered by `e2e/pdf-text.mjs`, because Chrome writes glyph codes rather than characters.
 */
/**
 * A matcher for a DOM token as it can reach the sheet. Chrome's PDF text layer can carry a separator
 * glyph as an unmapped glyph id instead of its codepoint: run 12's band print read 2026-U+E068-12-U+E068-
 * 14 where run 11's byte-identical scenario read 2026-12-14, so a strict search can report a band that
 * is plainly on the paper as absent. The tolerant form keeps every alphanumeric group of the token in
 * order and allows at most three unmapped characters where the token has a separator, so it contains the
 * strict match and nothing wider - and every scenario still prints a control without the thing under
 * test, whose tolerant count has to be zero, which is what proves the form is not simply picking up the
 * layout's own digits.
 */
function paperTokenRegExp(token) {
  const groups = token.split(/[^0-9A-Za-z]+/).filter(Boolean);
  if (groups.length < 2) return null;
  // A two-character group can be made by accident; the tolerance is only for tokens whose own
  // digits could not line up by chance. Shorter tokens keep the strict search above it.
  if (groups.join("").length < 6) return null;
  return new RegExp(groups.join("[^0-9A-Za-z]{0,3}"));
}

/**
 * The Latin words of a cell value that can stand as the column's own token on paper. Run 13 needed
 * this: the type cell's full string reached no sheet, while its word "Dependent" sits on every row of
 * the marked print and on none of the unmarked one. A word is a weaker token than a value, so it is
 * only allowed when one column offers it (see the exclusivity count in S18) and the caller still has
 * to show the unmarked print does not carry it.
 */
function paperWords(values) {
  const words = [];
  for (const value of values) {
    for (const word of value.split(/[^0-9A-Za-z]+/)) {
      if (word.length < 6) continue;
      if (!words.includes(word)) words.push(word);
    }
  }
  return words;
}

/** True when a sheet's extracted text carries the token, mapped or unmapped. */
function onPaper(text, token) {
  if (text.includes(token)) return true;
  const re = paperTokenRegExp(token);
  return re !== null && re.test(text);
}

/**
 * How many times one sheet's extracted text *draws* the token, on the same two matchers `onPaper` allows.
 * "Is it on this sheet" is the question a band's placement is judged on; "is it drawn once in this document"
 * is the question a group's token has to answer before its sheet can stand for the group, because a clipped
 * band can carry another group's name as a substring and read as that group's own row.
 */
function countOnPaper(text, token) {
  const literal = token.length ? text.split(token).length - 1 : 0;
  if (literal > 0) return literal;
  const re = paperTokenRegExp(token);
  if (!re) return 0;
  return (text.match(new RegExp(re.source, "g")) ?? []).length;
}

/**
 * CB-67's two probes. `setWindowHeight` re-emulates the viewport the preview laid out in, which is the only
 * way to ask a print pass whether it is reading the paper or the window; `reClipPrintChain` puts the shipped
 * screen geometry back over the eight boxes the print pass now releases, so the same document can be printed
 * with the release and against it. Both are torn down inside the scenario that uses them, because a stale
 * override or a stale `<style>` would silently rewrite every later scenario's geometry.
 */
const CB67_CLIP_CHAIN = ["#workspace .cp-p6-workspace", "#workspace .cp-p6-shell", "#workspace .cp-p6-body",
  "#workspace .cp-main", "#workspace .cp-p6-primary", "#workspace .cp-p6-split", "#workspace #cp-activity-grid",
  "#workspace .cp-table-wrap"];

async function setWindowHeight(page, height) {
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height, deviceScaleFactor: 1, mobile: false });
  await sleep(400);
  const px = Number(await pageEval(page, `(() => window.innerHeight)()`));
  assert(px === height, `the leg asked for a ${height}px window and the page laid out at ${px}px, so the window is not the variable under witness`);
  return px;
}

async function clearWindowOverride(page) {
  await page.cdp.send("Emulation.clearDeviceMetricsOverride");
  await sleep(400);
}

async function reClipPrintChain(page, height) {
  // Pixels, not `vh`, and not scoped to `@media print`: inside the print pass a viewport unit resolves against the
  // paper, so a stamp measured at 100vh clipped both windows to one page height and the two clipped prints agreed at
  // 2 sheets - the plant refusing rather than lying. The geometry CB-67 removed was a window-sized pixel height, so
  // that is what goes back, and the window it is read from is verified rather than assumed.
  const script = height === null
    ? `(() => { document.querySelectorAll("[data-cb67-reclip]").forEach((n) => n.remove());
        return [document.querySelectorAll("[data-cb67-reclip]").length, window.innerHeight, 0].join(" "); })()`
    : `(() => {
        document.querySelectorAll("[data-cb67-reclip]").forEach((n) => n.remove());
        const style = document.createElement("style");
        style.setAttribute("data-cb67-reclip", "");
        style.textContent = "${CB67_CLIP_CHAIN.join(", ")} { overflow: hidden !important; max-height: " + window.innerHeight + "px !important; height: " + window.innerHeight + "px !important; }";
        document.head.appendChild(style);
        const box = document.querySelector("#workspace .cp-table-wrap");
        return [document.querySelectorAll("[data-cb67-reclip]").length, window.innerHeight,
          box && getComputedStyle(box).maxHeight === window.innerHeight + "px" ? 1 : 0].join(" ");
      })()`;
  const [nodes, px, applied] = String(await pageEval(page, script)).split(" ").map(Number);
  assert(nodes === (height === null ? 0 : 1), `the re-clip stamp reads ${nodes} nodes, so the control print does not measure what the leg says it does`);
  assert(px > 0, `the page reports a ${px}px window, so there is no viewport height to state the clip in`);
  if (height !== null) {
    assert(px === height, `the leg asked for a ${height}px window and the page laid out at ${px}px, so the two-window comparison compares nothing`);
    assert(applied === 1, `the stamp is in the document but .cp-table-wrap does not report a ${px}px max-height, so the clip is not being witnessed`);
  }
  return px;
}
/**
 * CB-67b: CB-67's release named eight boxes, and the run it landed on still printed one sheet - the served
 * stylesheet carried the rule (styles.css blob 1b4f9d56c9, sha256 875e113729cdac05..., byte-identical to
 * main) and the printed text stopped mid-token with 7 of the fixture's 10 activity ids on paper. A printed
 * document is as long as the longest thing the render puts between the sheet and the rows, so a list of
 * names is only ever as good as the list. Under `@media print` this walks from the table's own box to the
 * root and reports every ancestor: the artifact then names the box that holds the page instead of leaving
 * the next run to infer a clip from a sheet count.
 */
async function printChainAudit(page) {
  const script = `(() => {
    const table = document.querySelector("#workspace .cp-table-wrap") || document.querySelector("#cp-activity-grid");
    if (!table) return JSON.stringify({ error: "the printed board has no #workspace .cp-table-wrap" });
    const chain = [];
    for (let node = table; node; node = node.parentElement) {
      const cs = getComputedStyle(node);
      chain.push({
        box: (node.tagName.toLowerCase() + (node.id ? "#" + node.id : "") +
          (typeof node.className === "string" && node.className.trim()
            ? "." + node.className.trim().split(/\\s+/).join(".") : "")).slice(0, 96),
        overflowY: cs.overflowY, height: cs.height, maxHeight: cs.maxHeight, minHeight: cs.minHeight,
        client: node.clientHeight, scroll: node.scrollHeight, held: node.scrollHeight - node.clientHeight,
        stamp: (node.getAttribute("style") || "").slice(0, 48) || null,
      });
      if (node === document.documentElement) break;
    }
    return JSON.stringify({
      window: [window.innerWidth, window.innerHeight], media: matchMedia("print").matches, chain,
      holds: chain.filter((n) => n.held > 2 && ["hidden", "scroll", "auto", "clip"].includes(n.overflowY)),
      viewportPinned: chain.filter((n) => /vh$/.test(n.height) || /vh$/.test(n.maxHeight)),
    });
  })()`;
  const audit = JSON.parse(String(await pageEval(page, script)));
  assert(!audit.error, audit.error || "the audit reported neither an error nor a chain");
  assert(audit.chain.length > 2, `the walk reached ${audit.chain.length} box(es), so it is not the chain the sheet paginates`);
  assert(audit.media === true, "the audit ran without @media print, so it measures the screen geometry CB-67 released");
  return audit;
}

/** The rows the board holds, read from the grid the print pass paginates. */
async function gridActivityIds(page) {
  const out = String(await pageEval(page, `(() => [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
    .map((row) => row.getAttribute("data-activity-id")).join(","))()`));
  return out ? out.split(",") : [];
}

/**
 * The token that is on paper only if the board's last row got there: that row's own finish date, which the
 * print pass paints as digits in a column the names get truncated in. A sheet count can be agreed by two
 * different truncations, and the cells print WBS codes rather than the rows' `data-activity-id` values, so
 * the completeness probe has to be something the layout cannot cut and the extractor cannot scramble.
 */
async function lastRowToken(page) {
  const out = String(await pageEval(page, `(() => {
    const rows = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")];
    const last = rows[rows.length - 1];
    if (!last) return "";
    const dates = (last.textContent || "").match(/[0-9]{4}-[0-9]{2}-[0-9]{2}/g) || [];
    if (dates.length) return dates[dates.length - 1];
    const wide = [...last.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim()).find((text) => text.length > 6);
    return wide ? wide.slice(0, 4) : "";
  })()`));
  assert(out.length >= 4, `the board's last row yields no printable token, so completeness cannot be read off the sheets: ${JSON.stringify(out)}`);
  return out;
}

/**
 * CB-67b: how many sheets the print pass would cut, without keeping the document. S13 is a repetition claim,
 * so it needs a document longer than one sheet - and the shipped page is not one. The leg therefore borrows the
 * dialog's own Margins control to shorten the sheet until the paper has to paginate, and this probe is how it
 * knows when it got there. The PDFs the run commits still come from printSheets, which is where the band counts
 * and the row completeness are measured.
 */
async function probeSheetCount(page) {
  const pdf = await page.cdp.send("Page.printToPDF", { printBackground: true, preferCSSPageSize: true });
  const { sheets, unreadableStreams } = pdfSheetTexts(Buffer.from(pdf.data, "base64"));
  assert(unreadableStreams === 0, `the probe left ${unreadableStreams} content stream(s) unreadable, so a sheet count cannot be taken from it`);
  return sheets.length;
}

/**
 * The height the print pass has to fit, measured at the width the sheet gives it rather than the width the
 * screen happens to have. The dialog names its own paper and margins, so the leg narrows its window to the
 * printed content box and reads the flow under `@media print`. This is not a number this file picked out of
 * the air and it is not the claim either: it only says where to start shortening the sheet, and
 * probeSheetCount is what decides whether the paper really paginates.
 */
async function printFlowMm(page) {
  const state = await dialogState(page);
  const paper = [state.paperWidth, state.paperHeight].map((label) => Number(String(label).match(/[\d.]+/)?.[0] ?? NaN));
  assert(paper.every((mm) => mm > 0), `the dialog names the page ${JSON.stringify([state.paperWidth, state.paperHeight])}, so the sheet has no measurable height`);
  const insets = ["top", "right", "bottom", "left"].map((edge) => Number(state.margins?.[edge]));
  assert(insets.every((mm) => Number.isFinite(mm)), `the margin fields read ${JSON.stringify(state.margins)}`);
  const contentPx = Math.round((paper[0] - insets[1] - insets[3]) * MM_TO_PX);
  assert(contentPx > 200, `the printed content box is ${contentPx}px wide, so a flow read at that width measures nothing`);
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: contentPx, height: 600, deviceScaleFactor: 1, mobile: false });
  await sleep(400);
  await emulatePrintMedia(page, true);
  const raw = String(await pageEval(page, `(() => {
    const box = document.querySelector("#workspace .cp-table-wrap") || document.querySelector("#cp-activity-grid");
    const bottom = box ? Math.round(box.getBoundingClientRect().bottom + (document.documentElement.scrollTop || window.scrollY || 0)) : 0;
    return [document.documentElement.scrollHeight, bottom, window.innerWidth, matchMedia("print").matches ? 1 : 0].join(" ");
  })()`));
  await emulatePrintMedia(page, false);
  await clearWindowOverride(page);
  const [docScroll, boxBottom, wide, printing] = raw.split(" ").map(Number);
  assert(printing === 1, "the flow was read without @media print, so it is the screen's height and not the sheet's");
  assert(Math.abs(wide - contentPx) <= 24, `the leg asked for a ${contentPx}px window to measure the printed width and the page laid out at ${wide}px`);
  const px = Math.max(docScroll, boxBottom);
  assert(px > 100, `the printed flow measures ${px}px (document ${docScroll}, table bottom ${boxBottom}), so there is nothing here to paginate`);
  return { px, docScroll, boxBottom, mm: Math.round((px / MM_TO_PX) * 10) / 10, contentPx, paperMm: paper, insetsMm: insets };
}

/**
 * CB-67b: a band counted across sheets has to be counted on a sheet the leg made. Both band scenarios need a
 * printed document of at least two sheets - "repeats on every sheet" and "exactly one sheet, the first" are
 * only claims against a document that paginates - and the pinned-English board prints one sheet, which is what
 * made CB-67's >= 2 read the browser language instead of the stylesheet (run 51545018759). Help's Margins tab
 * owns Top/Bottom (`pages.txt:33101-33109`) and S7 proved those numbers are the page the print pass gets, so
 * the leg shortens the sheet through that control, derives the first ask from the measured flow rather than
 * from a number this file picked, and confirms with probeSheetCount that the paper really paginates. The pair
 * is returned by handBackSheet, which asserts the rule comes back byte for byte.
 */
async function lengthenSheet(page, { label = "CB-67b sheet-lengthening leg", minSheets = 2, maxSteps = 4, keep = null } = {}) {
  assert(keep === null || keep === "top" || keep === "bottom", `CB-67b: asked to keep the ${JSON.stringify(keep)} edge, which is not an edge the Margins tab has`);
  const ruleBefore = await printRule(page);
  const marginsBefore = (await dialogState(page)).margins;
  await press(page, '[data-page-setup-tab="margins"]');
  const flow = await printFlowMm(page);
  const paperMm = flow.paperMm[1];
  // Ask for a sheet that holds little more than half the board, so the pagination is not a rounding
  // accident at the boundary between one sheet and two. The fields are bounded (`max="60"`), hence the clamp.
  // `keep` is the edge the band being counted lives in: a flow band pulled up into its own margin box does not
  // print at all once that margin is pushed to 37 mm, so the sheet is shortened from the opposite edge and the
  // band keeps the geometry the earlier scenarios proved.
  const fixed = keep === "top" ? Number(marginsBefore.top) : keep === "bottom" ? Number(marginsBefore.bottom) : null;
  let inset = Number.isFinite(fixed)
    ? Math.max(25, Math.min(60, Math.ceil(paperMm - fixed - 0.6 * flow.mm)))
    : Math.max(25, Math.min(60, Math.ceil((paperMm - 0.6 * flow.mm) / 2)));
  const steps = [];
  for (let attempt = 0; attempt < maxSteps; attempt += 1) {
    await typeNumber(page, "pageSetupMarginTop", keep === "top" ? Number(marginsBefore.top) : inset);
    await typeNumber(page, "pageSetupMarginBottom", keep === "bottom" ? Number(marginsBefore.bottom) : inset);
    await press(page, "[data-page-setup-apply]");
    // The rule is what the print pass reads, so the pair that landed is read off it rather than trusted
    // from the field: a clamp in the dialog would otherwise move the geometry the probe then answers for.
    const appliedText = (await printRule(page)).css;
    const applied = (appliedText.match(/margin:\s*([\d.]+)mm\s+([\d.]+)mm\s+([\d.]+)mm\s+([\d.]+)mm/) || []).slice(1).map(Number);
    assert(applied.length === 4, `CB-67b: the page rule carries no four-value margin box to read the borrowed sheet off: ${appliedText}`);
    const contentMm = Math.round((paperMm - applied[0] - applied[2]) * 10) / 10;
    const sheets = await probeSheetCount(page);
    steps.push({ askedMm: inset, appliedMm: applied, contentMm, flowMm: flow.mm, sheets, kept: keep });
    if (sheets >= minSheets) break;
    inset = Math.min(60, inset + 10);
  }
  note(label, { flowPx: flow.px, docScrollPx: flow.docScroll, tableBottomPx: flow.boxBottom,
    measureWidthPx: flow.contentPx, paperMm: flow.paperMm, shippedMarginsMm: flow.insetsMm, kept: keep, steps });
  const deepest = steps[steps.length - 1];
  assert(deepest.sheets >= minSheets, `CB-67b: shortening the sheet to ${JSON.stringify(deepest.appliedMm)}mm still printed ${deepest.sheets} sheet(s) of a ${flow.mm}mm flow on a ${paperMm}mm page (${JSON.stringify(steps.map((step) => [step.askedMm, step.sheets]))}), so a band cannot be counted across sheets on this document and the leg says so instead of accepting the count`);
  assert(deepest.contentMm > 0 && deepest.contentMm < flow.mm, `CB-67b: the page applied ${JSON.stringify(deepest.appliedMm)}mm, which leaves ${deepest.contentMm}mm of sheet against a ${flow.mm}mm flow - the pagination the probe reported does not follow from the geometry it was given`);
  return { ruleBefore, marginsBefore, flow, steps, deepest, appliedMm: deepest.appliedMm };
}

/**
 * The borrow goes back. Every scenario after a lengthened print states its geometry against the page it found
 * - S14 asserts a band pulled up "through the 12 mm top margin by 12 - 6 = 6 mm", which is only true of the
 * margins S10 applied - so the rule has to come back byte for byte, and the sheet count the shipped page gives
 * is recorded rather than asserted: a fixture tall enough to paginate on its own would not make this leg wrong.
 */
async function handBackSheet(page, borrow) {
  await press(page, '[data-page-setup-tab="margins"]');
  await typeNumber(page, "pageSetupMarginTop", Number(borrow.marginsBefore.top));
  await typeNumber(page, "pageSetupMarginBottom", Number(borrow.marginsBefore.bottom));
  await press(page, "[data-page-setup-apply]");
  const handedBack = await printRule(page);
  assert(handedBack.css === borrow.ruleBefore.css, `CB-67b: putting the ${borrow.marginsBefore.top}/${borrow.marginsBefore.bottom}mm margins back left the page rule ${handedBack.css} instead of ${borrow.ruleBefore.css}, so this scenario handed the next ones a different document than it took`);
  return { css: handedBack.css, marginsMm: [borrow.marginsBefore.top, borrow.marginsBefore.bottom],
    sheetsOnShippedPage: await probeSheetCount(page) };
}

async function printSheets(page, name, tokens, minSheets = 2) {
  const pdf = await page.cdp.send("Page.printToPDF", { printBackground: true, preferCSSPageSize: true });
  const bytes = Buffer.from(pdf.data, "base64");
  const file = join(outDir, `${name}.pdf`);
  writeFileSync(file, bytes);
  const { sheets, unreadableStreams } = pdfSheetTexts(bytes);
  assert(unreadableStreams === 0, `${name}: ${unreadableStreams} content stream(s) could not be read, so absence proves nothing`);
  assert(sheets.length >= minSheets, `${name}: the printed document has ${sheets.length} sheet(s); fewer than ${minSheets} cannot distinguish a repeated band from a single one`);
  const strictCounts = tokenSheetCounts(sheets, tokens);
  const counts = {};
  const paperMatchers = {};
  const sheetsHolding = {};
  const tokenHits = {};
  // The index must be the sheet's own: map first, filter after. Taking it after filter() reports the
  // post-filter index, which is 0 for any single match - run 8's Footer print read "sheet 0" for a band
  // the raw PDF put on the last sheet, and the same shape in the band-placement probe misread its fix.
  for (const token of tokens) {
    // The index must be the sheet's own: map first, filter after.
    sheetsHolding[token] = sheets
      .map((sheet, index) => (onPaper(sheet.text, token) ? index : -1))
      .filter((index) => index >= 0);
    counts[token] = sheetsHolding[token].length;
    paperMatchers[token] = paperTokenRegExp(token)?.source ?? token;
    tokenHits[token] = sheets.reduce((total, sheet) => total + countOnPaper(sheet.text, token), 0);
  }
  printedDocs.push({ name, file, sha256: createHash("sha256").update(bytes).digest("hex"), bytes: bytes.length, sheetCount: sheets.length });
  return {
    name,
    pdf: `${name}.pdf`,
    sha256: createHash("sha256").update(bytes).digest("hex"),
    bytes: bytes.length,
    sheetCount: sheets.length,
    counts,
    strictCounts,
    sheetTexts: sheets.map((sheet) => sheet.text),
    sheetsHolding,
    tokenHits,
    paperMatchers,
  };
}

/**
 * Ask the browser to lay the document out as it would for the sheet, which is the only way a
 * `@media print` geometry can be measured on a screen. Returning to "" afterwards matters: every other
 * scenario reads the on-screen page.
 */
async function emulatePrintMedia(page, on) {
  await page.cdp.send("Emulation.setEmulatedMedia", { media: on ? "print" : "" });
  await sleep(250);
}

/**
 * The bands the print pass will actually paint, read from the live document. They are body children by
 * design (the shell rewrites its own host), so this reads `document.body` rather than the shell and
 * also proves the placement: a header that is not the first body child would paint under the content.
 */
async function bandNodes(page) {
  return pageEval(page, `(() => {
    const nodes = [...document.body.children].filter((node) => node.hasAttribute("data-cubi-print-band"));
    return {
      bodyChildren: [...document.body.children].map((node) => node.tagName.toLowerCase() + (node.dataset?.cubiPrintBand ? ":" + node.dataset.cubiPrintBand : "")),
      bands: nodes.map((node) => {
        const style = getComputedStyle(node);
        const rect = node.getBoundingClientRect();
        const sections = [...node.querySelectorAll(".cp-print-band-section")].map((section) => ({
          subject: section.getAttribute("data-cubi-print-subject"),
          text: section.textContent ?? "",
          borderStart: Number.parseFloat(getComputedStyle(section).borderInlineStartWidth) || 0,
          widthPx: Math.round(section.getBoundingClientRect().width),
        }));
        return {
          kind: node.getAttribute("data-cubi-print-band"),
          flow: node.getAttribute("data-cubi-print-flow"),
          sections: node.getAttribute("data-cubi-print-sections"),
          dividers: node.getAttribute("data-cubi-print-dividers"),
          heightIn: node.getAttribute("data-cubi-print-height-in"),
          offsetMm: node.getAttribute("data-cubi-print-offset-mm"),
          dir: node.getAttribute("dir"),
          isFirstBodyChild: document.body.firstElementChild === node,
          isLastBodyChild: document.body.lastElementChild === node,
          display: style.display,
          position: style.position,
          topMm: Math.round(Number.parseFloat(style.top || "0") / ${MM_TO_PX} * 10) / 10,
          bottomMm: Math.round(Number.parseFloat(style.bottom || "0") / ${MM_TO_PX} * 10) / 10,
          marginTopMm: Math.round(Number.parseFloat(style.marginTop || "0") / ${MM_TO_PX} * 10) / 10,
          heightPx: Math.round(rect.height),
          leftMm: Math.round(rect.left / ${MM_TO_PX} * 10) / 10,
          widthPx: Math.round(rect.width),
          sectionTexts: sections,
        };
      }),
    };
  })()`);
}

/**
 * What the band is supposed to carry, taken from the page rather than from the harness. A header that
 * prints a project name has to print *this* project's name, and the only honest source for that is the
 * surface the shell itself paints its state on: the title-bar session text and the status cells.
 */
async function bandSources(page) {
  return pageEval(page, `(() => {
    const cells = [...document.querySelectorAll(".cp-statusbar-cell")].map((cell) => {
      const parts = [...cell.querySelectorAll("span")].map((span) => (span.textContent ?? "").trim());
      return { key: parts[0] ?? "", value: parts[1] ?? "" };
    });
    return {
      title: (document.querySelector("[data-titlebar-session]")?.textContent ?? "").trim(),
      cells,
      documentDir: document.documentElement.getAttribute("dir"),
    };
  })()`);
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
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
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
    // v3 = v2's S1-S14 (CB-29/30 paper, margins and bands) plus CB-31's Options tab (S15-S19).
    contract: "cubi-page-setup-v26.v5",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    bundleFingerprint,
    bundleFiles,
    servedBundles,
    servedCss,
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
    // A printed sheet is evidence only if a reviewer can open the same file the run searched. The copy
    // is best-effort: a failure here is reported, but it must not replace the run's own verdict.
    report.printedPdfFiles = [];
    for (const doc of printedDocs) {
      try {
        copyFileSync(doc.file, join(evidenceDir, `${doc.name}.pdf`));
        report.printedPdfFiles.push({ ...doc, file: `${doc.name}.pdf` });
      } catch (error) {
        log(`PDF copy failed for ${doc.name}: ${error?.message ?? error}`);
      }
    }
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
    // CB-67b: every scenario below reads captions, and S13 reads a printed sheet. The preview takes its
    // language from the browser, so this harness reached the workspace in Persian on a fa-locale machine
    // (`... ﺖﯿﻟﺎﻌﻓ لوﺪﺟ ...` on the sheet) and in English on the runner (run 51545018759), and the two do not
    // paginate alike - that is how CB-67's release answered 2 sheets at every window locally and 1 sheet on
    // CI. `pinWorkspaceLanguage` drives the control and waits for the document's own lang attribute, so the
    // sheet geometry this unit witnesses is the geometry of one named locale on any machine.
    report.locale = await pinWorkspaceLanguage(page, "en");

    await scenario("S1", "File > Page Setup opens the tabbed dialog with the page it will print", async () => {
      const before = await printRule(page);
      note("style elements before opening", before.count);
      // CB-67b: the locale every sheet below is measured in, in the scenario that opens the dialog.
      note("locale the print legs measure", report.locale);
      await openPageSetup(page, "menu");
      const state = await dialogState(page);
      assert(state.exists && state.open, "the dialog did not open from the File menu row");
      assert(state.title.length > 0, "the dialog has no title");
      // Help :33747-33756 lists the dialog's tabs; CB-31 ships the Options tab Help names
      // (:33753 marks it "not available for Reports" - the report surface drops it, the layout
      // surface carries it).
      assert(JSON.stringify(state.tabs.map((tab) => tab.id)) === JSON.stringify(["page", "margins", "header", "footer", "options"]), `tab strip is ${JSON.stringify(state.tabs)}`);
      assert(state.tabs[0].selected === "true" && state.tabs.slice(1).every((tab) => tab.selected === "false"), `aria-selected is ${JSON.stringify(state.tabs)}`);
      assert(
        JSON.stringify(state.panels) === JSON.stringify([
          { id: "page", hidden: false }, { id: "margins", hidden: true }, { id: "header", hidden: true }, { id: "footer", hidden: true }, { id: "options", hidden: true },
        ]),
        `panels are ${JSON.stringify(state.panels)}`,
      );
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
      assert(
        JSON.stringify(state.panels) === JSON.stringify([
          { id: "page", hidden: true }, { id: "margins", hidden: false }, { id: "header", hidden: true }, { id: "footer", hidden: true }, { id: "options", hidden: true },
        ]),
        `panels are ${JSON.stringify(state.panels)}`,
      );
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
        // The value the background read brought is what the replayed render must show. Its arrival is not
        // tied to the release: two runs of this same build put the date in the status bar 400 ms after
        // the release in one case and later in the other, because the read is still in flight while the
        // gesture finishes. So the witness waits on the read rather than on a fixed sleep, up to a bound,
        // and records the wait it needed - an absent value after the bound still fails.
        let after = await watchRead(page, "after the release");
        let dataDateWaited = 0;
        while (dataDateWaited < 12000 && !/\d{4}-\d{2}-\d{2}/.test(after.dataDateCell ?? "")) {
          await sleep(300);
          dataDateWaited += 300;
          after = await watchRead(page, `after the release, +${dataDateWaited} ms`);
        }
        note("state after the release", after);
        note("how the parked repaint was resolved", {
          deferredAfterRelease: after.deferred,
          replayedByFlushTimer: after.flushed,
          overtakenByNewerRender: after.superseded,
        });
        note("waited for the read's value to reach the status bar", { dataDateWaited, cell: after.dataDateCell });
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
        // The held repaint has to be accounted for, and there are exactly two ways it can be: the
        // release's flush timer replayed it, or a newer render painted over it - usually the click that
        // same release produces, which Chrome dispatches ahead of a 0 ms timer. Run 2 of this witness
        // measured that order (pointer-up 39609, the tab's render 39731, flush 0) and run 9 the other
        // (pointer-up 21167, flush 21202, click render 21779); both leave the person the same page, so
        // the scenario judges the accounting, not which task won. Neither counter means the park was
        // dropped with nothing landing, which is the failure this scenario exists to catch.
        assert(
          after.flushed + after.superseded >= 1,
          `the shell parked ${during.deferred} repaint(s) and resolved none: flushed ${after.flushed}, superseded ${after.superseded}, writes after the release ${JSON.stringify(log.filter((write) => write.t >= up))}`,
        );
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
          supersededAfterRelease: after.superseded,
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
          dataDateWaitedMs: dataDateWaited,
        };
      } finally {
        await page.cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
        await page.cdp.send("Page.removeScriptToEvaluateOnNewDocument", { identifier: installed.identifier });
      }
    });

    // -------------------------------------------------------------------------
    // CB-30: the Header and Footer tabs (Help :32468-32474 and :31594-31600). Both tabs carry the same
    // five controls - "Divide into section(s)", "Include on", "Height … in inches", "Define Header"
    // per section and "Show Section Divider Lines" - and the distance of the band from the paper edge
    // belongs to the Margins tab ("Header:", :33105, "Footer:", :33124). Nothing below stops at a
    // control: each scenario ends at the rule the print pass reads, the node it paints, or the sheets
    // a real PDF carries.
    // -------------------------------------------------------------------------

    const BAND_HEIGHT_OPTIONS = ["0.25", "0.5", "0.75", "1", "1.25", "1.5", "1.75", "2"];
    const BAND_SUBJECTS = ["none", "project-name", "project-id", "layout-name", "data-date", "baseline-name", "user-name", "printed-date"];
    let bandDateToken = "";

    await scenario("S10", "the Header tab's controls and the Margins tab's distance write one printed band", async () => {
      // A band subject prints the project record the shell reads at boot, and that read can still be in
      // flight when the dialog opens: two runs measured the status bar holding its empty placeholder here
      // and the date arriving seconds later. Authoring a band on top of a placeholder would prove
      // nothing, so the scenario waits for the value with a bound and records the wait it needed. The
      // wait lives inside S10 rather than before it because a note recorded outside a scenario belongs
      // to no scenario record at all.
      let sourcesReady = await bandSources(page);
      let waitedForSources = 0;
      while (waitedForSources < 15000 && !sourcesReady.cells.some((cell) => /^\d{4}-\d{2}-\d{2}$/.test(cell.value))) {
        await sleep(300);
        waitedForSources += 300;
        sourcesReady = await bandSources(page);
      }
      note("status cells before the band scenarios", { waitedForSources, cells: sourcesReady.cells.map((cell) => [cell.key, cell.value]) });
      await press(page, '[data-page-setup-tab="margins"]');
      await typeNumber(page, "pageSetupMarginTop", 12);
      await typeNumber(page, "pageSetupMarginLeft", 14);
      await typeNumber(page, "pageSetupMarginRight", 16);
      await typeNumber(page, "pageSetupMarginBottom", 9);
      // The two band distances are Margins-tab fields in Help, not Header-tab fields.
      await typeNumber(page, "pageSetupHeaderOffsetMm", 6);
      await typeNumber(page, "pageSetupFooterOffsetMm", 4);
      const fields = await dialogState(page);
      assert(
        JSON.stringify(fields.margins) === JSON.stringify({ top: "12", right: "16", bottom: "9", left: "14" }),
        `the four page-edge fields read ${JSON.stringify(fields.margins)}`,
      );

      await press(page, '[data-page-setup-tab="header"]');
      const opened = await bandForm(page, "header");
      note("header tab as it opens", { readout: opened.readout, include: opened.includeOnOptions, rows: opened.rows.map((row) => [row.count, row.hidden, row.disabled]) });
      assert(opened.panelHidden === false, "the Header panel is still hidden after its tab was pressed");
      assert(opened.sections === "1" && opened.includeOn === "all-pages" && opened.heightIn === "0.5", `start values are ${JSON.stringify([opened.sections, opened.includeOn, opened.heightIn])}`);
      assert(JSON.stringify(opened.includeOnOptions) === JSON.stringify(["all-pages", "first-page"]), `Header "Include on" offers ${JSON.stringify(opened.includeOnOptions)}`);
      assert(JSON.stringify(opened.heightOptions) === JSON.stringify(BAND_HEIGHT_OPTIONS), `Height offers ${JSON.stringify(opened.heightOptions)}`);
      assert(JSON.stringify(opened.subjectOptions) === JSON.stringify(BAND_SUBJECTS), `Define Header offers ${JSON.stringify(opened.subjectOptions)}`);
      assert(opened.readout === "prints nothing", `an untouched band reads "${opened.readout}"`);
      assert(opened.sampleStrip?.hidden === true, "the sample draws a band nobody authored");
      assert(JSON.stringify(opened.rows.map((row) => [row.count, row.hidden, row.disabled])) === JSON.stringify([["1", false, false], ["2", true, true], ["3", true, true]]), `section rows are ${JSON.stringify(opened.rows)}`);
      assert(opened.dividers === false && opened.dividersHiddenValue === "off", `the divider row is ${JSON.stringify([opened.dividers, opened.dividersHiddenValue])}`);

      await chooseSelect(page, "pageSetupHeaderSections", 3);
      const revealed = await bandForm(page, "header");
      assert(revealed.rows.every((row) => row.hidden === false && row.disabled === false), `raising the count did not reveal every section: ${JSON.stringify(revealed.rows)}`);
      await chooseSelect(page, "pageSetupHeaderSubject1", "project-name");
      await chooseSelect(page, "pageSetupHeaderSubject2", "data-date");
      await chooseSelect(page, "pageSetupHeaderSubject3", "none");
      await chooseSelect(page, "pageSetupHeaderHeightIn", "0.75");
      await tickCheckbox(page, "pageSetupHeaderDividers", true);
      const authored = await bandForm(page, "header");
      note("header tab after authoring", { readout: authored.readout, subjects: authored.subjectsOut, strip: authored.sampleStrip });
      // Help's Height is in inches and its margin is in millimetres, so the read-out has to convert:
      // 6 mm + 0.75 in = 25.05 mm, which is past the 12 mm top margin and must say so. The read-out
      // rounds the span to one decimal, and 6 + 0.75 x 25.4 lands on 25.049999999999998 in binary
      // floating point, so what it prints is "6–25" rather than "6–25.1"; the sample strip below is
      // measured from the same rounded geometry (19 mm of 210 = 9.05 %), which is the check that the
      // two surfaces report one number rather than two.
      assert(
        authored.readout.includes("3 sections") && authored.readout.includes("2 printed") && authored.readout.includes("every page")
          && authored.readout.includes('0.75"') && authored.readout.includes("6–25 mm from the top edge")
          && authored.readout.includes("crosses the top margin at 12 mm"),
        `the band reads "${authored.readout}"`,
      );
      assert(
        authored.sampleStrip?.hidden === false && authored.sampleStrip.top === "2.86%" && authored.sampleStrip.height === "9.05%"
          && authored.sampleStrip.placement === "repeat" && authored.sampleStrip.overlaps === "true",
        `the sample strip is ${JSON.stringify(authored.sampleStrip)}`,
      );

      await press(page, "[data-page-setup-apply]");
      const rule = await printRule(page);
      note("applied rules", rule.css);
      assert(rule.css.includes("@page { size: A4 landscape; margin: 12mm 16mm 9mm 14mm; }"), `page rule is ${rule.css}`);
      assert(
        rule.css.includes('[data-cubi-print-band="header"] { display: flex; position: fixed; top: 6mm; left: 14mm; right: 16mm; height: 0.75in; }'),
        `header band rule is ${rule.css}`,
      );
      // A footer distance with nothing in the band is not a band: the Margins tab alone cannot print a
      // strip, which is what keeps "Header:" a distance rather than a hidden switch.
      assert(!rule.css.includes('data-cubi-print-band="footer"'), `an empty footer wrote a rule: ${rule.css}`);
      assert(rule.header === "on" && rule.footer === "off", `the writer stamped ${JSON.stringify([rule.header, rule.footer])}`);

      const sources = await bandSources(page);
      note("the page's own values", sources);
      await emulatePrintMedia(page, true);
      const printed = await bandNodes(page);
      await emulatePrintMedia(page, false);
      const onScreen = await bandNodes(page);
      const header = printed.bands.find((band) => band.kind === "header");
      assert(header, `no header band in the body: ${JSON.stringify(printed.bodyChildren)}`);
      assert(header.position === "fixed" && header.display === "flex", `the band computes to ${JSON.stringify([header.position, header.display])}`);
      assert(header.topMm === 6 && Math.abs(header.leftMm - 14) <= 0.6, `the band sits at ${JSON.stringify([header.topMm, header.leftMm])}`);
      assert(header.heightPx === Math.round(0.75 * 96), `0.75 in prints as ${header.heightPx}px`);
      assert(
        header.sections === "3" && header.dividers === "on" && header.heightIn === "0.75" && header.offsetMm === "6" && header.flow === "fixed",
        `band attributes are ${JSON.stringify([header.sections, header.dividers, header.heightIn, header.offsetMm, header.flow])}`,
      );
      assert(header.isFirstBodyChild === true, `a header that is not the first body child prints under the content: ${JSON.stringify(printed.bodyChildren)}`);
      assert(header.dir === sources.documentDir, `the band copies the document direction as ${JSON.stringify([header.dir, sources.documentDir])}`);
      assert(header.sectionTexts.length === 3, `the node has ${header.sectionTexts.length} sections`);
      // The subject areas resolve to what the running project actually is, not to a placeholder.
      assert(
        header.sectionTexts[0].subject === "project-name" && header.sectionTexts[0].text === sources.title && sources.title.length > 0,
        `project-name prints ${JSON.stringify([header.sectionTexts[0].text, sources.title])}`,
      );
      assert(/^\d{4}-\d{2}-\d{2}$/.test(header.sectionTexts[1].text), `data-date prints "${header.sectionTexts[1].text}"`);
      assert(header.sectionTexts[2].subject === "none" && header.sectionTexts[2].text === "", `an empty section reads ${JSON.stringify(header.sectionTexts[2])}`);
      assert(onScreen.bands.find((band) => band.kind === "header")?.display === "none", "the band is visible in the screen layout, not only on the sheet");

      const stored = await storedSetup(page);
      const applied = Object.values(stored.values).find((value) => value?.header);
      assert(applied, `no stored contract carries a header band: ${JSON.stringify(stored.keys)}`);
      assert(
        applied.header.sections === 3 && applied.header.includeOn === "all-pages" && applied.header.heightIn === 0.75 && applied.header.dividerLines === true
          && applied.header.offsetMm === 6 && JSON.stringify(applied.header.subjects) === JSON.stringify(["project-name", "data-date", "none"]),
        `the stored band is ${JSON.stringify(applied.header)}`,
      );
      assert(applied.footer && (applied.footer.subjects ?? []).every((subject) => subject === "none") && applied.footer.offsetMm === 4, `the footer record is ${JSON.stringify(applied.footer)}`);
      await capture(page, "s10-header-band-applied");
      return { readout: authored.readout, rule: rule.css.slice(0, 400), sectionTexts: header.sectionTexts.map((section) => section.text), storedHeader: applied.header };
    });

    await scenario("S11", "lowering the section count takes the extra sections off the printed band", async () => {
      await chooseSelect(page, "pageSetupHeaderSections", 2);
      const form = await bandForm(page, "header");
      note("sections back to two", form.rows.map((row) => [row.count, row.hidden, row.disabled]));
      assert(form.rows[2].hidden === true && form.rows[2].disabled === true, `the third section row stayed live: ${JSON.stringify(form.rows[2])}`);
      // The hidden select keeps its last choice on screen, which is the point of disabling it: the
      // printed band must not.
      await chooseSelect(page, "pageSetupHeaderSubject2", "user-name");
      await press(page, "[data-page-setup-apply]");
      const rule = await printRule(page);
      const nodes = await bandNodes(page);
      const header = nodes.bands.find((band) => band.kind === "header");
      assert(header?.sections === "2", `the band node says ${header?.sections} sections`);
      assert(header.sectionTexts.length === 2, `the node carries ${header.sectionTexts.length} section nodes`);
      const stored = await storedSetup(page);
      const applied = Object.values(stored.values).find((value) => value?.header);
      assert(applied.header.sections === 2 && applied.header.subjects.length === 2, `the stored band is ${JSON.stringify(applied.header)}`);
      assert(JSON.stringify(applied.header.subjects) === JSON.stringify(["project-name", "user-name"]), `subjects are ${JSON.stringify(applied.header.subjects)}`);
      await chooseSelect(page, "pageSetupHeaderSections", 3);
      await chooseSelect(page, "pageSetupHeaderSubject3", "data-date");
      await press(page, "[data-page-setup-apply]");
      const grown = (await bandNodes(page)).bands.find((band) => band.kind === "header");
      assert(grown.sections === "3" && grown.sectionTexts.length === 3, `raising the count again gave ${JSON.stringify([grown.sections, grown.sectionTexts.length])}`);
      assert(grown.sectionTexts[2].subject === "data-date" && /^\d{4}-\d{2}-\d{2}$/.test(grown.sectionTexts[2].text), `the revealed section prints ${JSON.stringify(grown.sectionTexts[2])}`);
      await capture(page, "s11-section-count");
      return { twoSections: applied.header.subjects, threeSections: grown.sectionTexts.map((section) => [section.subject, section.text]), css: rule.css.includes("left: 14mm") };
    });

    await scenario("S12", "Show Section Divider Lines draws the rule between sections and nothing else", async () => {
      // The divider rule lives in `@media print` (styles.css:11128, re-pointed on 2026-12-14: WS-009
      // adds 19 lines at 3754 and an earlier unit had already moved this one), so only a print-media
      // layout can measure it - but the dialog's own chrome lives in `.cp-desktop-host`, which print
      // media hides (styles.css:3815), so a control pressed while the emulation is on is
      // "present but not rendered".
      // Each measurement brackets its own emulation and the presses happen back in the screen layout.
      await emulatePrintMedia(page, true);
      const withDividers = (await bandNodes(page)).bands.find((band) => band.kind === "header");
      await emulatePrintMedia(page, false);
      const widths = withDividers.sectionTexts.map((section) => section.widthPx);
      note("three sections across the band", { widths, bandWidth: withDividers.widthPx, borders: withDividers.sectionTexts.map((section) => section.borderStart) });
      // "Divide into section(s)" is only a claim if the sections are real columns of the printed strip.
      assert(widths.every((width) => Math.abs(width - Math.round(withDividers.widthPx / 3)) <= 2), `sections are ${JSON.stringify(widths)} of ${withDividers.widthPx}px`);
      assert(withDividers.sectionTexts[0].borderStart === 0, "the first section carries a rule on its leading edge");
      assert(withDividers.sectionTexts[1].borderStart > 0 && withDividers.sectionTexts[2].borderStart > 0, `divider widths are ${JSON.stringify(withDividers.sectionTexts.map((section) => section.borderStart))}`);
      await tickCheckbox(page, "pageSetupHeaderDividers", false);
      await press(page, "[data-page-setup-apply]");
      await emulatePrintMedia(page, true);
      const cleared = (await bandNodes(page)).bands.find((band) => band.kind === "header");
      await emulatePrintMedia(page, false);
      note("dividers off", { attribute: cleared.dividers, borders: cleared.sectionTexts.map((section) => section.borderStart) });
      assert(cleared.dividers === "off", `the node still reads ${cleared.dividers}`);
      assert(cleared.sectionTexts.every((section) => section.borderStart === 0), `turning the box off left rules of ${JSON.stringify(cleared.sectionTexts.map((section) => section.borderStart))}`);
      assert(cleared.sectionTexts.map((section) => section.text).join("|") === withDividers.sectionTexts.map((section) => section.text).join("|"), "the same text did not survive turning the rules off");
      await tickCheckbox(page, "pageSetupHeaderDividers", true);
      await press(page, "[data-page-setup-apply]");
      const back = await bandNodes(page);
      assert(back.bands.find((band) => band.kind === "header")?.dividers === "on", "the dividers did not come back on");
      await capture(page, "s12-divider-lines");
      return { widths, bordersOn: withDividers.sectionTexts.map((section) => section.borderStart), bordersOff: cleared.sectionTexts.map((section) => section.borderStart) };
    });

    await scenario("S13", "Include on All Pages repeats the band on every sheet of the printed document", async () => {
      // The token has to be text only the band carries. A project name, a Data Date or a user id all
      // appear inside the layout that is being printed, so counting them across sheets would measure
      // the table rather than the header. "Printed date" is the one subject area the page generates at
      // print time and the demo data does not contain, and the control print below proves it.
      await chooseSelect(page, "pageSetupHeaderSections", 1);
      await chooseSelect(page, "pageSetupHeaderSubject1", "printed-date");
      await chooseSelect(page, "pageSetupHeaderIncludeOn", "all-pages");
      await press(page, "[data-page-setup-apply]");
      await emulatePrintMedia(page, true);
      const header = (await bandNodes(page)).bands.find((band) => band.kind === "header");
      await emulatePrintMedia(page, false);
      bandDateToken = (header?.sectionTexts[0]?.text ?? "").trim();
      assert(/^\d{4}-\d{2}-\d{2}$/.test(bandDateToken), `the printed-date section reads "${bandDateToken}"`);
      note("token the printed sheets are searched for", bandDateToken);

      // CB-67b: the document has to be longer than one sheet, and this leg has to make it so rather than hope
      // the fixture is tall enough. On the page the earlier scenarios left (12/14/16/9 mm margins, so a 189 mm
      // content box) the pinned-English board printed one sheet on the runner (run 51545018759) and one in the
      // local witness, and two only when the browser spoke Persian - so the >= 2 below was measuring the
      // language, which is how this leg came to pass locally and fail on CI for the same stylesheet. Help's
      // Margins tab owns Top/Bottom (`pages.txt:33101-33109`) and S7 already proved "the Margins numbers are
      // the page the print pass gets", so the leg shortens the sheet through that control, derived from the
      // measured flow and verified against the paper, and hands the page back before it returns.
      const borrow = await lengthenSheet(page);
      const { ruleBefore, marginsBefore, flow, steps, deepest } = borrow;
      const borrowed = borrow.appliedMm;

      // Control: the same document with the band cleared. If the token appeared here it would belong to
      // the layout rather than to the header, and the count below would prove nothing.
      await chooseSelect(page, "pageSetupHeaderSubject1", "none");
      await press(page, "[data-page-setup-apply]");
      const clearedNodes = await bandNodes(page);
      assert(clearedNodes.bands.length === 0, `clearing every section left ${JSON.stringify(clearedNodes.bodyChildren)}`);
      //
      // The control print may be one sheet: absence is absence on one sheet or on ten, and a minimum here
      // would only measure the paper again. The ≥2 requirement that gives this scenario its power sits on
      // the repeated print, and CB-67 is what makes that requirement mean anything - see the two-window
      // measurement below, which is the difference between a sheet count the paper produced and one the
      // runner's 1440x757 window happened to allow.
      // CB-67b: the control is printed on the shortened page too, so "absent" is measured across more than one
      // sheet - an absence on a single sheet would be true of a band the paper never reached.
      const control = await printSheets(page, "cb30-bands-cleared", [bandDateToken], 2);
      note("control print", { sheets: control.sheetCount, holding: control.counts, strict: control.strictCounts,
        matcher: control.paperMatchers[bandDateToken], marginsMm: borrowed });
      assert(control.counts[bandDateToken] === 0, `the band text is on ${control.counts[bandDateToken]} sheet(s) with no band at all, so the token is not band-borne`);

      await chooseSelect(page, "pageSetupHeaderSubject1", "printed-date");
      await press(page, "[data-page-setup-apply]");
      // CB-67b: the chain is read before anything is asserted, and every print below is taken with a minimum
      // of one sheet, because the run that failed stopped inside printSheets and recorded nothing but the
      // sheet count. Measuring first means an artifact from a red leg still names the box and the rows.
      await emulatePrintMedia(page, true);
      const audit = await printChainAudit(page);
      const rows = await gridActivityIds(page);
      const lastToken = await lastRowToken(page);
      await emulatePrintMedia(page, false);
      note("print chain under @media print", { window: audit.window, holds: audit.holds,
        viewportPinned: audit.viewportPinned, boxes: audit.chain.length });
      note("activity rows the board holds", rows);
      const repeated = await printSheets(page, "cb30-header-all-pages", [bandDateToken], 1);
      note("all-pages print", { sheets: repeated.sheetCount, holding: repeated.sheetsHolding[bandDateToken],
        sha: repeated.sha256.slice(0, 12), rows: rows.length, lastToken, marginsMm: borrowed,
        contentMm: deepest.contentMm, lastRowOnPaper: repeated.sheetTexts.join("\n").includes(lastToken) });

      // CB-67: the count above has to come from the paper. Until the print pass released the scroller chain
      // for an unmarked print, every box between the sheet and the table's rows held a viewport-sized,
      // `overflow: hidden` height, so the document was as long as the runner's window and CI's 1440x757
      // answered one sheet where a taller local window answered two. Printing the same applied state at two
      // window heights is what tells the two apart: a released layout reports the same sheet count at both,
      // and the band is on every sheet of each.
      // The window this harness's CI runner boots at is 1440x757 (run 51545018759), and the window it was
      // witnessed at locally is 1424x805 - the two disagreed, so the runner's own height is now one of the
      // heights printed at rather than a fact only the failure knows.
      const ciPx = await setWindowHeight(page, 757);
      const ciWindow = await printSheets(page, "cb30-header-all-pages-ci-window", [bandDateToken], 1);
      await setWindowHeight(page, 1400);
      const tall = await printSheets(page, "cb30-header-all-pages-tall-window", [bandDateToken], 1);
      await setWindowHeight(page, 600);
      const short = await printSheets(page, "cb30-header-all-pages-short-window", [bandDateToken], 1);
      await clearWindowOverride(page);
      note("window-independence", { ci: ciWindow.sheetCount, tall: tall.sheetCount, short: short.sheetCount,
        released: repeated.sheetCount, ciPx, rows: rows.length, lastToken,
        lastRowOnPaper: Object.fromEntries([["boot", repeated], ["ci", ciWindow], ["tall", tall], ["short", short]]
          .map(([label, print]) => [label, print.sheetTexts.join("\n").includes(lastToken)])) });
      // CB-67b: what the failing run could not say. A release that leaves a box holding the page shows here
      // as a box, and as the rows it never let onto paper, rather than as a number that is merely too small.
      assert(audit.holds.length === 0, `CB-67b: under @media print ${audit.holds.map((n) => `${n.box} is ${n.overflowY} at ${n.client}/${n.scroll}px`).join("; ")}, so a box between the sheet and the rows still holds the printed page`);
      // CB-67b: the requirement stays, and it is now something the leg produced. The page was shortened through
      // the dialog's own Margins tab and the probe confirmed the paper paginates, so one sheet here means the
      // release regressed or the fixture shrank, not that the browser happened to be reading English.
      assert(repeated.sheetCount >= 2, `cb30-header-all-pages: on the borrowed ${JSON.stringify(borrowed)}mm page (${deepest.contentMm}mm of sheet against a ${flow.mm}mm flow the probe printed as ${deepest.sheets} sheet(s)) the band document still came back as ${repeated.sheetCount} sheet(s), so fewer than 2 cannot distinguish a repeated band from a single one`);
      for (const [label, print] of [["boot", repeated], ["ci", ciWindow], ["tall", tall], ["short", short]]) {
        assert(print.sheetTexts.join("\n").includes(lastToken), `CB-67b: the ${label}-window print carries ${print.sheetCount} sheet(s) and none of them holds the board's last row (${JSON.stringify(lastToken)}), so the document stops short of the rows it was given`);
      }
      assert(tall.sheetCount === short.sheetCount, `the printed document is ${tall.sheetCount} sheets at a 1400px window and ${short.sheetCount} at 600px, so the sheet count still measures the viewport`);
      assert(tall.sheetCount === repeated.sheetCount, `the sheet count moved from ${repeated.sheetCount} to ${tall.sheetCount} when only the window moved`);
      assert(ciWindow.sheetCount === tall.sheetCount, `the sheet count is ${ciWindow.sheetCount} at the ${ciPx}px window the CI runner boots at and ${tall.sheetCount} at 1400px, so the paper is not what decides it`);
      for (const [label, print] of [["ci", ciWindow], ["tall", tall], ["short", short]]) {
        assert(print.counts[bandDateToken] === print.sheetCount, `${label} window: the band is on ${print.counts[bandDateToken]} of ${print.sheetCount} sheets`);
        assert(JSON.stringify(print.sheetsHolding[bandDateToken]) === JSON.stringify(print.sheetsHolding[bandDateToken].map((_, index) => index)), `${label} window: the band skipped a sheet: ${JSON.stringify(print.sheetsHolding)}`);
      }

      // The plant, and the reason this leg is not a number that happens to agree: put the clip back the way
      // the screen keeps it and the same document must stop paginating on the paper and start paginating on
      // the window again. If the two clipped prints agree with each other, nothing in the stylesheet was
      // under witness and the leg says so instead of passing.
      const clipTallPx = await setWindowHeight(page, 1400);
      await reClipPrintChain(page, clipTallPx);
      const clippedTall = await printSheets(page, "cb30-reclipped-tall-window", [bandDateToken], 1);
      const clipShortPx = await setWindowHeight(page, 600);
      await reClipPrintChain(page, clipShortPx);
      const clippedShort = await printSheets(page, "cb30-reclipped-short-window", [bandDateToken], 1);
      await reClipPrintChain(page, null);
      await clearWindowOverride(page);
      note("re-clipped control", { tall: clippedTall.sheetCount, short: clippedShort.sheetCount,
        windows: [clipTallPx, clipShortPx], released: [repeated.sheetCount, tall.sheetCount, short.sheetCount],
        marginsMm: borrowed, lastRowOnPaper: { tall: clippedTall.sheetTexts.join("\n").includes(lastToken),
          short: clippedShort.sheetTexts.join("\n").includes(lastToken) } });
      assert(clippedTall.sheetCount !== clippedShort.sheetCount, `the re-clip left the sheet count at ${clippedTall.sheetCount} for a ${clipTallPx}px and a ${clipShortPx}px window, so this leg proved nothing about the release`);
      // CB-67b: the shape of this falsification moved with the page. On the shipped geometry the clip could only
      // shorten the document, because the released print ran past the window; on a deliberately shortened sheet
      // a 1400px clip lengthens it (the forced box heights are taller than the board) and a 600px clip holds it
      // to two. What neither can do is agree: put the release back and the paper stops deciding, so the plant is
      // read as the count returning to the window - here, one of the two clipped prints leaving the released
      // number behind, and the two clipped prints disagreeing with each other. Which rows the clip lost is
      // recorded above rather than demanded, because the leg shortens the sheet, not the board.
      assert(clippedShort.sheetCount < clippedTall.sheetCount, `CB-67b: with the clip stamped back the ${clipShortPx}px window printed ${clippedShort.sheetCount} sheet(s) and the ${clipTallPx}px window ${clippedTall.sheetCount}, so the clip does not put the viewport back in charge and CB-67's release was never what the released count came from`);
      assert(clippedShort.sheetCount !== short.sheetCount || clippedTall.sheetCount !== tall.sheetCount, `CB-67b: stamping the clip back left the same counts the released page gave (${clippedShort.sheetCount}/${clippedTall.sheetCount} sheets against the released ${short.sheetCount}/${tall.sheetCount}), so nothing in the stylesheet was under witness and the repetition above measures the margin instead of the release`);
      assert(repeated.counts[bandDateToken] === repeated.sheetCount, `the band is on ${repeated.counts[bandDateToken]} of ${repeated.sheetCount} sheets`);
      assert(JSON.stringify(repeated.sheetsHolding[bandDateToken]) === JSON.stringify(repeated.sheetsHolding[bandDateToken].map((_, index) => index)), `the band skipped a sheet: ${JSON.stringify(repeated.sheetsHolding)}`);
      // The borrow is returned. Every scenario after this one states its geometry against the page S10 applied
      // - S14 asserts a band pulled up "through the 12 mm top margin by 12 - 6 = 6 mm" - so the rule has to come
      // back byte for byte, and the sheet count the shipped page gives is recorded rather than asserted: a
      // fixture tall enough to paginate on its own would not make this leg wrong.
      const back = await handBackSheet(page, borrow);
      note("page handed back", { marginsMm: back.marginsMm, sheetsOnShippedPage: back.sheetsOnShippedPage,
        rule: back.css.slice(0, 96) });
      await capture(page, "s13-repeat-every-sheet");
      // v4's addition to the record: the two-window measurement, the two re-clipped prints, and the window
      // heights the page actually laid out at. The summary instrument reads these off the artifact and off the
      // committed PDFs, so a run cannot publish the old claim without the measurement that now backs it.
      // v5's additions to the record: the language the sheets were measured in, the released chain itself, the
      // borrowed page that makes >= 2 a produced condition, and the row whose presence says the paper is whole.
      return { token: bandDateToken, control, repeated, tall, short, ciWindow, clippedTall, clippedShort,
        rows: rows.length, lastToken, windowPx: [clipTallPx, clipShortPx], locale: report.locale?.lang ?? null,
        holds: audit.holds.map((node) => node.box), flowMm: flow.mm, borrowedMm: borrowed, steps,
        handedBackMm: [Number(marginsBefore.top), Number(marginsBefore.bottom)] };
    });

    await scenario("S14", "a single-page band prints on exactly one sheet, the Header on the first and the Footer on the last", async () => {
      await chooseSelect(page, "pageSetupHeaderIncludeOn", "first-page");
      const form = await bandForm(page, "header");
      assert(form.includeOn === "first-page", `Include on reads ${form.includeOn}`);
      assert(JSON.stringify(form.includeOnOptions) === JSON.stringify(["all-pages", "first-page"]), `the Header tab offers ${JSON.stringify(form.includeOnOptions)}`);
      await press(page, "[data-page-setup-apply]");
      const rule = await printRule(page);
      // In the flow rather than fixed, pulled up through the 12 mm top margin by 12 - 6 = 6 mm.
      assert(
        rule.css.includes('[data-cubi-print-band="header"] { display: flex; position: static; margin-top: -6mm; height: 0.75in; }'),
        `a first-page band rule is ${rule.css}`,
      );
      await emulatePrintMedia(page, true);
      const flowNode = (await bandNodes(page)).bands.find((band) => band.kind === "header");
      await emulatePrintMedia(page, false);
      assert(flowNode.flow === "flow" && flowNode.position === "static" && flowNode.marginTopMm === -6, `the flow band is ${JSON.stringify([flowNode.flow, flowNode.position, flowNode.marginTopMm])}`);
      // CB-67b: run 5 died here. The rule and the node geometry above are stated against the shipped page, and
      // the shipped page - English pinned, 12/16/9/14 mm, the whole 14-row board - prints one sheet, so this
      // print was asking a one-sheet document which of its sheets carried the band. The same borrow S13 uses is
      // taken here, and returned before the Footer rule is written, because that rule reads "-5 mm" off the
      // shipped 9 mm bottom margin. The print asks for one sheet and the assert names the page it was taken on,
      // so a red leg still reports which geometry it measured instead of stopping inside printSheets.
      // The Header band lives at the top of the sheet, so the top margin stays where S10 left it and the whole
      // reduction goes to the bottom edge: shortening the sheet from the band's own edge puts the flow variant
      // above the content box and off the paper entirely, which run 6 measured as a count of zero sheets.
      const headBorrow = await lengthenSheet(page, { label: "CB-67b sheet-lengthening leg (S14 Header)", keep: "top" });
      const first = await printSheets(page, "cb30-header-first-page", [bandDateToken], 1);
      note("first-page print", { sheets: first.sheetCount, holding: first.sheetsHolding[bandDateToken],
        marginsMm: headBorrow.appliedMm, contentMm: headBorrow.deepest.contentMm, flowMm: headBorrow.flow.mm });
      assert(first.sheetCount >= 2, `CB-67b: on the borrowed ${JSON.stringify(headBorrow.appliedMm)}mm page (${headBorrow.deepest.contentMm}mm of sheet under a ${headBorrow.flow.mm}mm flow the probe printed as ${headBorrow.deepest.sheets} sheet(s)) the header document came back as ${first.sheetCount} sheet(s), so "exactly one sheet" has nothing to be one of`);
      assert(first.counts[bandDateToken] === 1, `a first-page band printed on ${first.counts[bandDateToken]} sheets`);
      assert(first.sheetsHolding[bandDateToken][0] === 0, `the first-page band landed on sheet ${JSON.stringify(first.sheetsHolding)}`);
      const headBack = await handBackSheet(page, headBorrow);
      note("page handed back (S14 Header)", { marginsMm: headBack.marginsMm,
        sheetsOnShippedPage: headBack.sheetsOnShippedPage, rule: headBack.css.slice(0, 96) });

      // The Footer tab hangs from the other edge and names the other single page (Help's own Footer
      // entry, :31594-31600, keeps the same five controls). The header is cleared first: with both
      // bands carrying the token, a count of one sheet could not be attributed to either of them.
      await chooseSelect(page, "pageSetupHeaderSubject1", "none");
      await press(page, "[data-page-setup-apply]");
      assert((await printRule(page)).header === "off", "clearing the header sections left it stamped on");
      await press(page, '[data-page-setup-tab="footer"]');
      const footerForm = await bandForm(page, "footer");
      assert(footerForm.panelHidden === false, "the Footer panel did not become visible");
      assert(JSON.stringify(footerForm.includeOnOptions) === JSON.stringify(["all-pages", "last-page"]), `the Footer tab offers ${JSON.stringify(footerForm.includeOnOptions)}`);
      await chooseSelect(page, "pageSetupFooterSections", 2);
      await chooseSelect(page, "pageSetupFooterSubject1", "printed-date");
      await chooseSelect(page, "pageSetupFooterSubject2", "data-date");
      await chooseSelect(page, "pageSetupFooterIncludeOn", "last-page");
      await chooseSelect(page, "pageSetupFooterHeightIn", "0.5");
      await tickCheckbox(page, "pageSetupFooterDividers", true);
      const authored = await bandForm(page, "footer");
      note("footer tab after authoring", { readout: authored.readout, strip: authored.sampleStrip });
      // The footer distance is the Margins tab's 4 mm and its height 0.5 in = 12.7 mm, so the band runs
      // 4-16.7 mm from the bottom of a 210 mm sheet: 92.05% down, 6.05% tall.
      assert(authored.readout.includes("bottom edge") && authored.readout.includes("4–16.7 mm"), `the footer reads "${authored.readout}"`);
      assert(
        authored.sampleStrip?.hidden === false && authored.sampleStrip.bottom === "92.05%" && authored.sampleStrip.height === "6.05%"
          && authored.sampleStrip.placement === "flow",
        `the footer strip is ${JSON.stringify(authored.sampleStrip)}`,
      );
      await press(page, "[data-page-setup-apply]");
      const both = await printRule(page);
      assert(
        both.css.includes('[data-cubi-print-band="footer"] { display: flex; position: static; margin-bottom: -5mm; height: 0.5in; }'),
        `a last-page footer rule is ${both.css}`,
      );
      assert(both.footer === "on" && both.header === "off", `the writer stamped ${JSON.stringify([both.header, both.footer])}`);
      const nodes = await bandNodes(page);
      const footer = nodes.bands.find((band) => band.kind === "footer");
      assert(footer.isLastBodyChild === true, `a footer that is not the last body child cannot land on the last sheet: ${JSON.stringify(nodes.bodyChildren)}`);
      assert(footer.offsetMm === "4" && footer.dividers === "on" && footer.heightIn === "0.5", `footer attributes are ${JSON.stringify([footer.offsetMm, footer.dividers, footer.heightIn])}`);
      // CB-67b: the footer half is measured on a borrowed page for the same reason, and the page goes back
      // before the tabs are cleared so S15 onward read the document S10 left them.
      // The Footer band hangs from the bottom edge, so this half is shortened from the top instead.
      const footBorrow = await lengthenSheet(page, { label: "CB-67b sheet-lengthening leg (S14 Footer)", keep: "bottom" });
      const last = await printSheets(page, "cb30-footer-last-page", [bandDateToken], 1);
      note("last-page print", { sheets: last.sheetCount, holding: last.sheetsHolding[bandDateToken],
        marginsMm: footBorrow.appliedMm, contentMm: footBorrow.deepest.contentMm, flowMm: footBorrow.flow.mm });
      assert(last.sheetCount >= 2, `CB-67b: on the borrowed ${JSON.stringify(footBorrow.appliedMm)}mm page (${footBorrow.deepest.contentMm}mm of sheet under a ${footBorrow.flow.mm}mm flow the probe printed as ${footBorrow.deepest.sheets} sheet(s)) the footer document came back as ${last.sheetCount} sheet(s), so a band on its only sheet cannot be called the last one`);
      assert(last.counts[bandDateToken] === 1, `a last-page footer printed on ${last.counts[bandDateToken]} sheets`);
      assert(last.sheetsHolding[bandDateToken][0] === last.sheetCount - 1, `the footer band landed on sheet ${JSON.stringify(last.sheetsHolding)} of ${last.sheetCount}`);
      const footBack = await handBackSheet(page, footBorrow);
      note("page handed back (S14 Footer)", { marginsMm: footBack.marginsMm,
        sheetsOnShippedPage: footBack.sheetsOnShippedPage, rule: footBack.css.slice(0, 96) });

      // Clearing the tabs takes the bands off the paper as well, which is the other half of "a control
      // with a print effect": nothing may stay printed.
      await chooseSelect(page, "pageSetupFooterSubject1", "none");
      await chooseSelect(page, "pageSetupFooterSubject2", "none");
      await press(page, "[data-page-setup-apply]");
      const cleared = await printRule(page);
      assert(!cleared.css.includes("cp-print-band") && !cleared.css.includes("data-cubi-print-band"), `a cleared band still writes ${cleared.css}`);
      assert(cleared.header === "off" && cleared.footer === "off", `the cleared stamps are ${JSON.stringify([cleared.header, cleared.footer])}`);
      assert((await bandNodes(page)).bands.length === 0, "the cleared bands are still in the document");
      const stored = await storedSetup(page);
      const record = Object.values(stored.values).find((value) => value?.margins?.top === 12);
      const empty = (band) => !band || (band.subjects ?? []).every((subject) => subject === "none");
      assert(empty(record?.header) && empty(record?.footer), `the stored bands are ${JSON.stringify([record?.header, record?.footer])}`);
      await capture(page, "s14-single-sheet-bands");
      // v5's additions to the record: each half states the page its sheets were counted on, so the summary can
      // refuse a run where "one sheet of one" was published as "the first sheet" and "the last".
      return { first, last, clearedCss: cleared.css, storedRecord: record,
        borrowedMm: [headBorrow.appliedMm, footBorrow.appliedMm],
        flowMm: [headBorrow.flow.mm, footBorrow.flow.mm],
        steps: [headBorrow.steps, footBorrow.steps],
        handedBackMm: [headBack.marginsMm, footBack.marginsMm],
        sheetsOnShippedPage: [headBack.sheetsOnShippedPage, footBack.sheetsOnShippedPage] };
    });

    await scenario("S15", "the Options tab carries Help's controls and the availability map follows the current view", async () => {
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      const form = await optionsForm(page);
      assert(form.panelHidden === false, "the Options panel stayed hidden");
      // Help :33650-33651 offers "the type of date or a custom date"; CUBI offers four kinds and
      // the charter records the naming as DOCUMENTED DIVERGENCE 1.
      for (const side of ["start", "finish"]) {
        const kinds = [...form[side].options].sort();
        assert(JSON.stringify(kinds) === JSON.stringify(["", "custom", "data-date", "project-finish", "project-start"]), `${side} kinds are ${JSON.stringify(form[side].options)}`);
      }
      // The current view is table + Gantt on top with the details pane below: the table trio and
      // the Gantt Chart are available (:33661-33664); Profile (:33665-33666), Spreadsheet
      // (:33667-33670) and Trace Logic (:33674-33675) wait for panes this view does not carry -
      // disabled on BOTH inputs so the hidden "off" cannot write the stored choice away.
      const expected = {
        activityTable: true, allColumns: true, gridLines: true, ganttChart: true,
        profile: false, spreadsheet: false, traceLogic: false,
      };
      for (const [key, available] of Object.entries(expected)) {
        const box = form[key];
        assert(box.disabled === !available, `${key} disabled is ${box.disabled}, expected ${!available}`);
        assert(box.hiddenDisabled === !available, `${key} hidden input disabled is ${box.hiddenDisabled}`);
        assert(box.hiddenValue === "off", `${key} hidden pair is ${box.hiddenValue}`);
        assert(box.unavailable === !available, `${key} row marker is ${box.unavailable}`);
        assert(box.note === !available, `${key} availability note is ${box.note}`);
      }
      // The tab opens on what it will print: the shipped marks (:33661-33677), All Columns clear.
      assert(form.activityTable.checked && form.gridLines.checked && form.ganttChart.checked && !form.allColumns.checked,
        `shipped marks are ${JSON.stringify([form.activityTable.checked, form.gridLines.checked, form.ganttChart.checked, form.allColumns.checked])}`);
      assert(!form.breakGroups.checked, "Break Page Every Group opens on its shipped (cleared) mark");
      assert(form.start.value === "" && form.finish.value === "", "an untouched record does not read as the full timescale");
      assert(form.start.dateDisabled && form.finish.dateDisabled, "a custom date is selectable before its kind is chosen");
      const readout = await optionsReadout(page);
      // An untouched record prints the whole timescale, with the shipped marks and no group breaks.
      // The line is a composition (start → finish · marks · breaks), so it is checked as one, built
      // from the element's own contract words: locale-free, and it pins the shape rather than
      // demanding that the read-out be a single phrase.
      assert(readout, "the Options read-out element is missing");
      const untouched = `${readout.fullText} → ${readout.fullText} · ${readout.movedNone} · ${readout.breaksOff}`;
      assert([readout.fullText, readout.movedNone, readout.breaksOff].every(Boolean) && readout.text === untouched,
        `the read-out is ${JSON.stringify(readout)}, expected ${JSON.stringify(untouched)}`);
      note("options controls as they open", {
        kinds: form.start.options,
        available: Object.keys(expected).filter((key) => expected[key]),
        unavailable: Object.keys(expected).filter((key) => !expected[key]),
        marks: Object.fromEntries(Object.keys(expected).map((key) => [key, form[key].checked])),
        breakGroups: form.breakGroups.checked,
        readout: readout.text,
        readoutWords: { full: readout.fullText, movedNone: readout.movedNone, breaksOff: readout.breaksOff },
        availabilityNote: form.profile.noteText,
      });
      await capture(page, "s15-options-tab");
      return { kinds: form.start.options, readout: readout.text };
    });

    await scenario("S16", "clearing Grid Lines takes the grid and the cell rules off the printed page", async () => {
      // Give the print rule something to act on: the sight-lines layer only exists while the Gantt
      // sight-line preference is on, and that preference ships off.
      const prior = await setSightLines(page, true);
      let lit = { present: false, lines: 0 };
      for (let attempt = 0; attempt < 12 && !lit.lines; attempt += 1) {
        await sleep(300);
        lit = await sightLayer(page);
      }
      assert(lit.present && lit.lines > 0, `the Bars dialog's sight-line pref rendered ${JSON.stringify(lit)}`);
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      assert((await optionsForm(page)).gridLines.checked, "Grid Lines is not on its shipped mark");
      await tickCheckbox(page, "pageSetupPrintGridLines", false);
      // The read-out follows the control before anything is applied: the changed mark is named with
      // the element's own on/off word, and the "shipped marks" phrase is gone. This is the live
      // re-assembly path in the dialog's change handler, which the server-rendered line never exercises.
      const afterClear = await optionsReadout(page);
      assert(afterClear && afterClear.text !== `${afterClear.fullText} → ${afterClear.fullText} · ${afterClear.movedNone} · ${afterClear.breaksOff}`
        && afterClear.text.includes(": " + afterClear.offText) && !afterClear.text.includes(afterClear.movedNone ?? "\u0000")
        && afterClear.text.endsWith(afterClear.breaksOff ?? "\u0000"),
        `the read-out after clearing Grid Lines is ${JSON.stringify(afterClear)}`);
      await press(page, "[data-page-setup-apply]");
      await closeDialog(page);
      const stamp = await pageEval(page, `document.querySelector("#workspace")?.getAttribute("data-cubi-print-grid") ?? null`);
      assert(stamp === "off", `the root stamp is ${stamp}`);
      // The printed geometry is judged the way the print pass itself reads it: the same computed
      // styles the sheet is laid out from, under emulated print media.
      await emulatePrintMedia(page, true);
      const paper = await pageEval(page, `(() => {
        const grid = document.querySelector(".cp-gantt-grid");
        const sight = document.querySelector(".cp-gantt-sight-lines");
        const th = document.querySelector("#cp-activity-grid thead th:not(.cp-print-only-column)");
        const td = document.querySelector("#cp-activity-grid tbody td");
        return {
          grid: grid ? getComputedStyle(grid).display : "missing",
          sight: sight ? getComputedStyle(sight).display : "missing",
          thRule: th ? getComputedStyle(th).borderBottomColor : "missing",
          tdRule: td ? getComputedStyle(td).borderBottomColor : "missing",
        };
      })()`);
      await emulatePrintMedia(page, false);
      assert(paper.grid === "none" && paper.sight === "none", `the printed grid layers are ${JSON.stringify(paper)}`);
      note("grid lines cleared, printed layout", {
        stamp, ...paper, sightLinesLit: lit.lines, sightLinesPrior: prior.was, readoutAfterClear: afterClear.text,
      });
      for (const key of ["thRule", "tdRule"]) {
        assert(paper[key] === "rgba(0, 0, 0, 0)" || paper[key] === "transparent", `the printed ${key} is ${paper[key]}`);
      }
      // Restoring the mark restores the print: nothing may stay off.
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      await tickCheckbox(page, "pageSetupPrintGridLines", true);
      // Back to the shipped composition: the read-out tracks the form in both directions, so a line
      // that only ever moved one way would show the display drifting from what Apply would store.
      const restoredReadout = await optionsReadout(page);
      assert(restoredReadout && restoredReadout.text === `${restoredReadout.fullText} → ${restoredReadout.fullText} · ${restoredReadout.movedNone} · ${restoredReadout.breaksOff}`,
        `the read-out after restoring Grid Lines is ${JSON.stringify(restoredReadout)}`);
      await press(page, "[data-page-setup-apply]");
      await closeDialog(page);
      assert((await pageEval(page, `!document.querySelector("#workspace")?.hasAttribute("data-cubi-print-grid")`)) === true, "the cleared stamp outlived the restored mark");
      // Put the environment back the way S16 found it: the precondition was the scenario's own doing,
      // and a witness may not leave a Gantt preference flipped.
      if (prior.changed) {
        await setSightLines(page, prior.was);
        let dim = await sightLayer(page);
        for (let attempt = 0; attempt < 12 && dim.present; attempt += 1) {
          await sleep(300);
          dim = await sightLayer(page);
        }
        assert(!dim.present, `the restored sight-line preference still renders ${JSON.stringify(dim)}`);
      }
      await capture(page, "s16-grid-lines");
      return { paper, sightLinesLit: lit.lines };
    });

    await scenario("S17", "Break Page Every Group starts a new sheet each time the group changes", async () => {
      // Help :33680-33681: the mark starts a new page each time the group changes in the printed
      // layout. The claim is read off two real PDFs of the same document that differ by one mark, so a
      // group has to be locatable on paper - that is what the token machinery below is for. The Gantt
      // Chart mark (:33667-33670) is cleared for both prints, because both panes paint the same group
      // labels and a label that appears in two panes cannot say which sheet a group's rows landed on.
      // With the board off the paper the activity table is the only thing left that can fragment, so the
      // sheet map is the claim, and the mark is put back after.
      const labels = await pageEval(page, `[...document.querySelectorAll("#cp-activity-grid .cp-p6-wbs-name")].map((node) => node.textContent.trim()).filter(Boolean)`);
      assert(labels.length >= 2, `the workspace shows ${labels.length} group name(s); a one-group print cannot prove a per-group break`);
      assert(new Set(labels).size === labels.length, `group names are not unique text tokens: ${JSON.stringify(labels)}`);
      // The control comes first: the Gantt Chart mark cleared and Break Page Every Group left at its
      // shipped off state. Its paper then decides which group names are usable, rather than the screen,
      // because a cell that is not clipped in a 1424 px viewport is still clipped on an A4 landscape
      // sheet - run 8 picked "Riverside Pump Station Upgrade" and "Commissioning and handover" from
      // unclipped cells and met neither on any sheet, while the sheet carried "−1side Pump Station
      // Upgrade…" and "−6mmissioning and handover…". Choosing tokens off the control also keeps the
      // choice independent of the claim: no token is selected because it made the marked print look right.
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      await tickCheckbox(page, "pageSetupPrintGanttChart", false);
      await tickCheckbox(page, "pageSetupBreakPageEveryGroup", false);
      await press(page, "[data-page-setup-apply]");
      await closeDialog(page);
      const unstamped = await pageEval(page, `(() => ({
        stamp: document.querySelector("#workspace")?.hasAttribute("data-cubi-print-break-groups") ?? null,
        gantt: document.querySelector("#cp-gantt")?.getAttribute("data-print-include") ?? null,
      }))()`);
      assert(unstamped.stamp === false, `the group-break stamp is present with the mark off: ${JSON.stringify(unstamped)}`);
      assert(unstamped.gantt === "off", `the cleared Gantt Chart mark did not reach the pane: ${JSON.stringify(unstamped)}`);
      // Candidates are read under print media so their clipped flag is measured in the medium that
      // matters, even though the paper has the last word.
      await emulatePrintMedia(page, true);
      const tokens = await groupPrintTokens(page);
      await emulatePrintMedia(page, false);
      const candidateTokens = [...new Set((tokens.groups ?? []).flatMap((entry) => entry.candidates ?? []))];
      assert(candidateTokens.length > 0, `no group cell offered a printable candidate: ${JSON.stringify(tokens.groups)}`);
      const flowed = await printSheets(page, "cb31-break-clear", candidateTokens, 1);
      const { picked, dropped } = paperTokens(tokens.groups ?? [], flowed.sheetsHolding, flowed.tokenHits);
      note("group-break candidates as the control paper takes them", {
        considered: candidateTokens.length,
        picked: picked.map((entry) => `${entry.label}=${entry.token}`),
        dropped: dropped.map((entry) => ({ label: entry.label, onPaper: (entry.candidates ?? []).map((token) => (flowed.sheetsHolding[token] ?? []).length) })),
      });
      // At most one group may end up with nothing unique on the paper: the root band, whose only text is
      // the project name the WBS column clips. More than that and the sheet map is not evidence.
      assert(picked.length >= labels.length - 1, `only ${picked.length} of ${labels.length} groups have a token the control paper carries once: ${JSON.stringify(dropped)}`);
      // Now the mark, and the carriers recorded with it: the rows carrying the break, the computed
      // break-before, and the scroller chain that is the reason runs 6 and 7 printed 2 sheets while both
      // of those were already correct.
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      await tickCheckbox(page, "pageSetupBreakPageEveryGroup", true);
      await press(page, "[data-page-setup-apply]");
      await closeDialog(page);
      const stamped = await pageEval(page, `(() => ({
        stamp: document.querySelector("#workspace")?.hasAttribute("data-cubi-print-break-groups") ?? null,
        gantt: document.querySelector("#cp-gantt")?.getAttribute("data-print-include") ?? null,
      }))()`);
      assert(stamped.stamp === true, `the group-break stamp is missing from the workspace root: ${JSON.stringify(stamped)}`);
      assert(stamped.gantt === "off", `the Gantt Chart mark moved while only the group-break mark was touched: ${JSON.stringify(stamped)}`);
      await emulatePrintMedia(page, true);
      const carriers = await pageEval(page, `(() => {
        const root = document.querySelector("#workspace");
        const rows = [...root.querySelectorAll("[data-print-group-break='first']")];
        const style = rows[0] ? getComputedStyle(rows[0]) : null;
        const visible = rows.filter((row) => row.getClientRects().length > 0);
        const box = (selector) => {
          const node = document.querySelector(selector);
          if (!node) return null;
          const computed = getComputedStyle(node);
          return computed.overflow + " h" + computed.height + "/" + node.scrollHeight;
        };
        return {
          stamp: root.hasAttribute("data-cubi-print-break-groups"),
          rows: rows.length,
          visibleRows: visible.length,
          inTable: rows.filter((row) => row.closest("#cp-activity-grid")).length,
          inGantt: rows.filter((row) => row.closest("#cp-gantt")).length,
          breakBefore: style ? (style.breakBefore || style.pageBreakBefore) : null,
          tableRows: document.querySelectorAll("#cp-activity-grid tbody tr").length,
          wrap: box(".cp-p6 .cp-table-wrap"),
          split: box(".cp-p6 .cp-p6-split"),
          pane: box("#cp-activity-grid"),
        };
      })()`);
      await emulatePrintMedia(page, false);
      note("group-break carriers as the print pass finds them", carriers);
      assert(carriers.inTable >= 2 && carriers.stamp === true, `the break did not reach the table's rows: ${JSON.stringify(carriers)}`);
      const broken = await printSheets(page, "cb31-break-groups", candidateTokens);
      const held = picked.map((entry) => broken.sheetsHolding[entry.token] ?? []);
      const flowHeld = picked.map((entry) => flowed.sheetsHolding[entry.token] ?? []);
      // The sheet map only names a group if the token is drawn once, on the control and on the marked print
      // alike. `paperTokens` already demanded it of the control; demanding it of the marked print here is
      // what stops a token that a page break happens to have duplicated from reading as a kept-together group.
      const controlHits = picked.map((entry) => Number(flowed.tokenHits?.[entry.token] ?? 0));
      const markedHits = picked.map((entry) => Number(broken.tokenHits?.[entry.token] ?? 0));
      for (let i = 0; i < picked.length; i += 1) {
        assert(controlHits[i] === 1 && markedHits[i] === 1, `group "${picked[i].label}" is credited with the token ${JSON.stringify(picked[i].token)}, which the control paper draws ${controlHits[i]} time(s) and the marked paper ${markedHits[i]} - a token drawn more than once cannot say which row its sheet holds`);
      }
      note("group-break print", {
        sheets: broken.sheetCount,
        holding: Object.fromEntries(picked.map((entry, index) => [entry.label, { token: entry.token, sheets: held[index] }])),
        draws: Object.fromEntries(picked.map((entry, index) => [entry.token, [controlHits[index], markedHits[index]]])),
        untokened: dropped.map((entry) => entry.label),
      });
      note("group-break print with the mark cleared", {
        sheets: flowed.sheetCount,
        holding: Object.fromEntries(picked.map((entry, index) => [entry.label, flowHeld[index]])),
      });
      for (let i = 0; i < picked.length; i += 1) {
        assert(held[i].length === 1, `group "${picked[i].label}" (token ${JSON.stringify(picked[i].token)}) printed on sheets ${JSON.stringify(held[i])}`);
      }
      for (let i = 1; i < picked.length; i += 1) {
        assert(held[i][0] > held[i - 1][0], `group sheets are out of order: ${JSON.stringify(held.map((entry) => entry[0]))} on carriers ${JSON.stringify(carriers)}`);
      }
      assert(new Set(held.map((entry) => entry[0])).size === held.length, `two groups shared a sheet: ${JSON.stringify(held)}`);
      assert(broken.sheetCount >= carriers.inTable, `${broken.sheetCount} sheet(s) cannot hold ${carriers.inTable} group break(s) in the table`);
      // The control is the same document with one mark missing, so the sheets it does not start are what
      // make the break the cause rather than the content.
      assert(
        new Set(flowHeld.map((entry) => entry.join("+"))).size < flowHeld.length || flowHeld.some((entry) => entry.length !== 1),
        `the print without the mark already kept every group alone on a sheet (${JSON.stringify(flowHeld)}); the sheets would not be the mark's doing`,
      );
      assert(flowed.sheetCount < broken.sheetCount, `the mark changed nothing: ${flowed.sheetCount} sheets without it, ${broken.sheetCount} with it`);
      // Clearing the mark clears the stamp.
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      await tickCheckbox(page, "pageSetupBreakPageEveryGroup", false);
      await press(page, "[data-page-setup-apply]");
      await closeDialog(page);
      assert((await pageEval(page, `!document.querySelector("#workspace")?.hasAttribute("data-cubi-print-break-groups")`)) === true, "the stamp outlived the cleared mark");
      // Back to the shipped marks for the scenarios that follow: the board prints again.
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      await tickCheckbox(page, "pageSetupPrintGanttChart", true);
      await press(page, "[data-page-setup-apply]");
      await closeDialog(page);
      assert((await pageEval(page, `document.querySelector("#cp-gantt")?.getAttribute("data-print-include")`)) === null, "the Gantt pane stayed out of the print after the mark returned");
      await capture(page, "s17-break-groups");
      return { labels, sheets: broken.sheetCount, controlSheets: flowed.sheetCount, tokens: picked.map((entry) => entry.token), held: held.map((entry) => entry[0]),
        draws: picked.map((entry, index) => [entry.token, controlHits[index], markedHits[index]]), dropped: dropped.map((entry) => entry.label) };
    });

    await scenario("S18", "All Columns prints the registry columns the layout does not carry", async () => {
      // Help :33662: the mark prints every field the registry holds, including the ones this layout has
      // no column for. The unmarked paper is printed first, and the claim rides on cell *values* rather
      // than headers, because a header label cannot be read off a sheet at all: RTL text reaches the PDF
      // in Arabic presentation forms, so the recovered codepoints are not the DOM's and every Persian
      // header search comes back empty - run 10 failed here on the Actual Finish column, whose
      // Persian header sits on the page and on no sheet at all. Values carry the claim instead:
      // a Latin or numeric value the unmarked print does not carry can only have arrived through a
      // print-only column, which is the stronger of the two claims: language-independent and causal.
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      await tickCheckbox(page, "pageSetupPrintAllColumns", false);
      await press(page, "[data-page-setup-apply]");
      await closeDialog(page);
      assert((await pageEval(page, `document.querySelectorAll("#cp-activity-grid .cp-print-only-column").length`)) === 0, "print-only cells are already in the DOM with the mark off");
      const control = await printSheets(page, "cb31-all-columns-off", [], 1);
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      await tickCheckbox(page, "pageSetupPrintAllColumns", true);
      await press(page, "[data-page-setup-apply]");
      await closeDialog(page);
      const info = await pageEval(page, `(() => {
        const label = (node) => (node.textContent ?? "").replace(/\s+/g, " ").trim();
        const headers = [...document.querySelectorAll("#cp-activity-grid thead th.cp-print-only-column .cp-p6-column-label")]
          .map((node) => label(node).replace("ƒx", "").trim()).filter(Boolean);
        const ids = [...new Set([...document.querySelectorAll("#cp-activity-grid thead th.cp-print-only-column")]
          .map((node) => node.getAttribute("data-column-id") ?? ""))].filter(Boolean);
        const cells = [...document.querySelectorAll("#cp-activity-grid tbody .cp-print-only-column")];
        const byColumn = [];
        for (const id of ids) {
          const values = [];
          for (const cell of cells) {
            if (cell.getAttribute("data-column-id") !== id) continue;
            const text = label(cell);
            if (!/^[0-9A-Za-z][0-9A-Za-z .,:\/-]{5,}$/.test(text)) continue;
            if (!values.includes(text)) values.push(text);
          }
          byColumn.push({ id, values: values.slice(0, 3), cells: cells.filter((cell) => cell.getAttribute("data-column-id") === id).length });
        }
        const diag = ids.map((id) => {
          const mine = cells.filter((node) => node.getAttribute("data-column-id") === id);
          if (!mine.length) return { id, absent: true };
          // The first node of a column is the row the grid leaves empty (run 14: every column's first
          // cell read no text at all, box 0), which says nothing about a token that comes from the
          // populated rows. Sample the first cell that carries text and say how many were empty.
          const cell = mine.find((node) => (node.textContent ?? "").trim() !== "") || mine[0];
          const raw = cell.textContent ?? "";
          const cs = getComputedStyle(cell);
          const row = cell.closest("tr");
          return {
            id,
            empty: mine.filter((node) => (node.textContent ?? "").trim() === "").length,
            of: mine.length,
            row: row ? (row.dataset.activityId ?? "?") + "/" + (row.dataset.activityKind ?? "?") : "no row",
            codes: [...raw].slice(0, 20).map((ch) => ch.codePointAt(0).toString(16).toUpperCase()),
            html: cell.outerHTML.slice(0, 150),
            clip: {
              overflow: cs.overflow, ellipsis: cs.textOverflow, wrap: cs.whiteSpace,
              box: Math.round(cell.getBoundingClientRect().width), scroll: cell.scrollWidth, client: cell.clientWidth,
            },
          };
        });
        return { headers, ids, cells: cells.length, byColumn, diag };
      })()`);
      assert(info.headers.length > 0, "no print-only column headers appeared although the layout cannot hold every registry field");
      // The cells exist in the DOM but the screen table shows exactly the chosen columns.
      const screenDisplay = await pageEval(page, `(() => {
        const cell = document.querySelector("#cp-activity-grid thead th.cp-print-only-column");
        return cell ? getComputedStyle(cell).display : "missing";
      })()`);
      assert(screenDisplay === "none", `a print-only header cell displays ${screenDisplay} on screen`);
      // Recorded before any judgement: the cell's own codepoints, markup and clip state, so a token that
      // never lands on paper can be attributed to the DOM, the layout or the text layer instead of argued.
      note("column cell forms", info.diag);
      const wanted = [];
      for (const entry of info.byColumn) {
        const fresh = [];
        for (const value of entry.values) {
          if (control.sheetTexts.some((text) => onPaper(text, value))) continue;
          if (fresh.includes(value)) continue;
          fresh.push(value);
        }
        // Words the unmarked paper does not carry either; the value form is still tried first.
        if (fresh.length) {
          const words = paperWords(fresh).filter((word) => !control.sheetTexts.some((text) => text.includes(word)));
          wanted.push({ id: entry.id, values: fresh.slice(0, 3), words });
        }
      }
      assert(wanted.length >= 3, `only ${wanted.length} print-only column(s) offer a value the unmarked paper lacks: ${JSON.stringify(info.byColumn)}`);
      // A word two columns offer cannot say which of them the sheet placement came from, so only a word
      // unique among the columns wanting one may carry a claim.
      const wordOffers = {};
      for (const entry of wanted) for (const word of entry.words) wordOffers[word] = (wordOffers[word] ?? 0) + 1;
      for (const entry of wanted) entry.words = entry.words.filter((word) => wordOffers[word] === 1).slice(0, 2);
      const valueTokens = wanted.map((entry) => entry.values).flat();
      const wordTokens = wanted.map((entry) => entry.words).flat();
      const tokens = [...valueTokens, ...wordTokens];
      // The rule under test is a print-media rule, so the geometry the sheet was laid out with is
      // recorded beside the judgement instead of being assumed from the screen: the printed table is
      // wider than its 666 px scroll window, and only a release of that window carries the columns
      // past it. Round 11 failed here on activity.late_finish.
      await emulatePrintMedia(page, true);
      const layout = await pageEval(page, `(() => {
        const grid = document.querySelector("#cp-activity-grid");
        const wrap = grid.querySelector(".cp-table-wrap");
        const table = grid.querySelector("table");
        return {
          gridOverflow: getComputedStyle(grid).overflowX,
          wrapOverflow: getComputedStyle(wrap).overflowX,
          wrapClient: wrap.clientWidth,
          wrapScroll: wrap.scrollWidth,
          tableWidth: Math.round(table.getBoundingClientRect().width),
          tableRule: getComputedStyle(table).width,
          tableLayout: getComputedStyle(table).tableLayout,
        };
      })()`);
      await emulatePrintMedia(page, false);
      const printed = await printSheets(page, "cb31-all-columns-on", tokens);
      const reached = [];
      const missing = [];
      let valuesReached = 0;
      let wordReached = 0;
      const forms = {};
      for (const entry of wanted) {
        const hits = entry.values.filter((value) => (printed.sheetsHolding[value] ?? []).length >= 1);
        valuesReached += hits.length;
        if (hits.length) {
          reached.push(entry.id);
          forms[entry.id] = `value ${hits[0]}`;
          continue;
        }
        // No full value landed; a word unique to this column, absent from the unmarked print and present
        // on the marked one still shows the column reached the sheet, only not with all of its text.
        const wordHits = entry.words.filter((word) => (printed.sheetsHolding[word] ?? []).length >= 1);
        if (wordHits.length) {
          wordReached += 1;
          reached.push(entry.id);
          forms[entry.id] = `word ${wordHits[0]}`;
          continue;
        }
        missing.push({ id: entry.id, values: entry.values, words: entry.words });
      }
      // Every column the mark adds must answer on paper, not one token from the set: 6 of 8 columns
      // reaching the sheet is a table that still loses its right-hand fields, which is the defect.
      assert(missing.length === 0, `${missing.length} of ${wanted.length} print-only column(s) reach no sheet with the mark on: ${JSON.stringify(missing)} at ${JSON.stringify(layout)}`);
      note("all-columns", {
        headerCount: info.headers.length,
        headers: info.headers,
        ids: info.ids,
        cells: info.cells,
        tokens,
        columns: wanted.map((entry) => `${entry.id}=${entry.values.join("|")}`),
        sheets: printed.sheetCount,
        controlSheets: control.sheetCount,
        reached: reached.length,
        of: wanted.length,
        valuesReached,
        valuesOf: valueTokens.length,
        wordReached,
        forms,
        layout,
      });
      await capture(page, "s18-all-columns");
      return { headerCount: info.headers.length, reached: reached.length, of: wanted.length, valuesReached, valuesOf: valueTokens.length, wordReached, forms, tokens, sheets: printed.sheetCount, controlSheets: control.sheetCount, layout };
    });

    await scenario("S19", "the Timescale window bounds the printed timescale and never the rows", async () => {
      // Help :33654-33658: Start and Finish bound the printed date range. The window is judged on
      // the layout the print pass consumes - the twin boards swap by media and the bars, ticks and
      // links of the printed board are recomputed against the window - because bar geometry is
      // percentages on paper, not text (S17/S18 carry the sheet-level token evidence).
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      await chooseSelect(page, "pageSetupTimescaleStartKind", "custom");
      await typeNumber(page, "pageSetupTimescaleStartDate", "2026-10-05");
      await chooseSelect(page, "pageSetupTimescaleFinishKind", "custom");
      await typeNumber(page, "pageSetupTimescaleFinishDate", "2026-10-23");
      await press(page, "[data-page-setup-apply]");
      await closeDialog(page);
      const twin = await pageEval(page, `(() => {
        const wrapper = document.querySelector(".cp-gantt-print-window.has-print-window");
        if (!wrapper) return { wrapper: false };
        const rows = (root) => [...root.querySelectorAll("[data-gantt-activity-id]")].map((node) => node.getAttribute("data-gantt-activity-id")).sort();
        const geometry = (root) => [...root.querySelectorAll("[data-gantt-activity-id]")].map((node) => {
          const bar = node.querySelector("[data-gantt-bar-kind]");
          return node.getAttribute("data-gantt-activity-id") + ":" + (bar ? bar.getAttribute("style") : "");
        });
        const screen = wrapper.querySelector(".cp-gantt-screen-layer");
        const print = wrapper.querySelector(".cp-gantt-print-layer");
        const screenGeometry = geometry(screen);
        const printGeometry = geometry(print);
        return {
          wrapper: true,
          screenRows: rows(screen),
          printRows: rows(print),
          differing: screenGeometry.filter((entry, index) => entry !== printGeometry[index]).length,
        };
      })()`);
      assert(twin.wrapper, "the windowed workspace did not render the twin boards");
      // NO row filtering (:33650-33651 "window data or layouts"): the printed board keeps every row.
      assert(JSON.stringify(twin.screenRows) === JSON.stringify(twin.printRows), "the two boards carry different rows");
      assert(twin.screenRows.length >= 2, `the board carries ${twin.screenRows.length} row(s); one row cannot show a window`);
      assert(twin.differing > 0, "no bar geometry changed between the boards, so the window did not reach the printed scale");
      await emulatePrintMedia(page, true);
      const swap = await pageEval(page, `(() => ({
        screen: getComputedStyle(document.querySelector(".cp-gantt-screen-layer")).display,
        print: getComputedStyle(document.querySelector(".cp-gantt-print-layer")).display,
        toolbar: getComputedStyle(document.querySelector(".cp-gantt-print-layer .cp-gantt-toolbar")).display,
      }))()`);
      await emulatePrintMedia(page, false);
      assert(swap.screen === "none", `the screen board prints at display ${swap.screen}`);
      assert(swap.print !== "none", `the printed board is display ${swap.print}`);
      assert(swap.toolbar === "none", `the printed board's controls print at display ${swap.toolbar}`);
      note("windowed twin", {
        rows: twin.screenRows.length,
        barsWithDifferentGeometry: twin.differing,
        printedLayerDisplay: swap.print,
        screenLayerDisplay: swap.screen,
        printedToolbarDisplay: swap.toolbar,
      });
      // Clearing the bounds returns the DOM to exactly one board.
      await openPageSetup(page);
      await press(page, '[data-page-setup-tab="options"]');
      await chooseSelect(page, "pageSetupTimescaleStartKind", "");
      await chooseSelect(page, "pageSetupTimescaleFinishKind", "");
      await press(page, "[data-page-setup-apply]");
      await closeDialog(page);
      assert((await pageEval(page, `!document.querySelector(".cp-gantt-print-window")`)) === true, "the twin boards outlived the cleared window");
      await capture(page, "s19-timescale-window");
      return { rows: twin.screenRows.length, differing: twin.differing };
    });

    await closeDialog(page);
    assert(exceptions.length === 0, `page threw ${exceptions.length} exception(s): ${exceptions[0] ?? ""}`);
    assert(apiFailures.length === 0, `API 5xx during the run: ${apiFailures.map((item) => item.url).join(", ")}`);
    assert(servedBundles.every((entry) => entry.matchesDisk), "a served bundle did not match this checkout");
  } finally {
    if (witness) await witness.stop();
    stampWitnessReport(report, scenarios);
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
