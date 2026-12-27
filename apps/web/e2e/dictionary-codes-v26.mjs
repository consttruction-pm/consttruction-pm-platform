#!/usr/bin/env node
/**
 * Browser E2E for CB-36 - Help v26's two enterprise code dictionary windows.
 *
 * Help gives the Dictionaries toolbar a "Resource Codes" row and a "Project Codes"
 * row and says what each opens: "Opens the Resource Codes dialog box … to create,
 * edit, and delete resource codes"
 * (docs/reference/help/engineering-v26/pages.txt:3535-3543) and "Opens the Project
 * Codes dialog box … to create, edit, and delete global and project codes and
 * values" (:3564-3575). The procedure both follow is in the user guide
 * (docs/reference/help/user-guide-v26/pages.txt:3641-3650 "Create project codes",
 * :3662-3668 "Create project code values", :3706-3720 the resource rows).
 *
 * Before this unit both rail rows were greyed on the reason "a resource code
 * dictionary has no stored contract yet" and pointed at `admin.language`. The claim
 * is false against the shipped contract: `p6_code_definition.subject_area` is free
 * text (`subject_area: str` at src/construction_pm/p6_code_repository.py:33, stored
 * NOT NULL at :78, indexed at :83), POST /p6/codes
 * forwards the area and scope the client names
 * (src/construction_pm/http/project_lifecycle_routes.py:9825), and the seeded
 * activity codes already round-trip through that route on the Details tab.
 *
 * This witness boots its own preview runtime (a temp database on a free port, so no
 * other line's preview is touched), presses the rows, and compares what the windows
 * list against GET /api/projects/preview-rps-01/p6/codes:
 *   - the Dictionaries rail exposes both rows enabled, each bound to its own dialog
 *     command, with no denial reason, and the reason sensor is proved live against a
 *     row that legitimately still carries one;
 *   - Resource Codes opens, reads the dictionary, and creates a RESOURCE-area code
 *     that the server then answers with its stored area, scope kind and scope key;
 *   - the created row survives a full reload, so it is stored, not remembered;
 *   - Project Codes lists only its own area, creates its own row, and leaves the
 *     seeded activity dictionary intact;
 *   - the other window's id is refused across areas without a request, because the
 *     primary key is per code rather than per area;
 *   - a same-area duplicate, a case-only value pair and an incomplete form are each
 *     refused by name with no write;
 *   - Reload re-reads the table, and Help's Max Length / Shift Up-Down / Delete are
 *     stated as un-persistable rather than drawn as working controls;
 *   - fa/RTL renders the same contract;
 *   - the run leaves no exception, console error or 5xx, and the only dictionary
 *     writes are the two creates this witness asked for;
 *   - apps/web is clean when the browser starts, so the artifact's `gitHead` credits
 *     the commit that produced the served bundle (`appsWebStatusAtCapture`).
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<sha> node e2e/dictionary-codes-v26.mjs
 *   (set CUBI_PREVIEW_URL to attach to an already-running preview instead)
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  pinWorkspaceLanguage,
  startManagedRuntime,
  waitForHttp,
} from "./preview-e2e.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-15";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "dictionary-codes-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `dictionary-codes-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const FAMILY = "dictionaries";
const RES = "resource-codes";
const PRJ = "project-codes";
/** Deterministic ids; startManagedRuntime gives every run a fresh database. */
const RES_CODE = "CB36RESPDEPT";
const RES_VALUE = "ENG";
const PRJ_CODE = "CB36PROJTYPE";
const PRJ_VALUE = "EPC";
/** The unavailability phrasing the two rows carried before CB-36. */
const DENIAL = /no stored contract|no server contract|has no stored contract|not available yet/i;
/** A row that legitimately stays unavailable, for the reason-node sensor's control. */
const CONTROL_FAMILY = "publish";
const CONTROL_ID = "publish.pdf";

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

const repoRoot = join(import.meta.dirname, "..", "..", "..");
/**
 * The preview serves a bundle built from the working tree, so `gitHead` only attributes the answer to a
 * commit while that tree is clean. The reading is taken before the browser starts and recorded in the
 * artifact: the evidence document quotes this field instead of asserting cleanliness in prose.
 */
function appsWebWorktreeStatus() {
  return execFileSync("git", ["status", "--porcelain", "--", "apps/web"], { cwd: repoRoot })
    .toString()
    .split(/\r?\n/)
    .filter(Boolean);
}
let appsWebStatusAtCapture = [];

/** Fail fast: a red scenario stops the run so its cause is not buried under cascades. */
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
  const file = `dictionary-codes-v26/${name}.png`;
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
 * The Dictionaries rail as the browser renders it, plus one row outside the family.
 * The second half is the sensor's control: without a row this same census reads as
 * denied, "no denial found" would only prove the reason nodes were never looked at.
 */
async function railCensus(page) {
  return page.evaluate(`(() => {
    const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const read = (button) => {
      if (!button) return { found: false };
      const id = button.dataset.toolCommandId ?? "";
      return {
        found: true,
        id,
        family: button.closest("[data-tool-family]")?.dataset.toolFamily ?? null,
        label: (button.getAttribute("aria-label") ?? "").trim(),
        command: button.dataset.desktopCommand ?? null,
        window: button.dataset.desktopWindow ?? null,
        disabled: button.dataset.toolDisabled === "true" || button.getAttribute("aria-disabled") === "true",
        title: button.getAttribute("title") ?? "",
        reason: text(document.querySelector("#cp-tool-reason-" + (button.closest("[data-tool-family]")?.dataset.toolFamily ?? "") + "-" + CSS.escape(id))),
        visible: button.getClientRects().length > 0,
      };
    };
    const family = document.querySelector('[data-tool-family="${FAMILY}"]');
    const buttons = [...(family?.querySelectorAll("[data-tool-rail-button]") ?? [])].map(read);
    const denialPhrase = new RegExp(${JSON.stringify(DENIAL.source)}, "i");
    const denialNodes = [...document.querySelectorAll("[data-tool-rail-button], [id^='cp-tool-reason-']")]
      .filter((node) => denialPhrase.test((node.textContent ?? "") + " " + (node.getAttribute("title") ?? "")))
      .map((node) => (node.dataset?.toolCommandId ?? node.id) + ": " + text(node).slice(0, 90));
    return {
      familyRendered: Boolean(family),
      buttons,
      control: read(document.querySelector('[data-tool-family="${CONTROL_FAMILY}"] [data-tool-command-id="${CONTROL_ID}"]')),
      denialNodes,
      direction: document.documentElement.dir || null,
      lang: document.documentElement.lang || null,
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    };
  })()`);
}

/** One dictionary window as rendered, read from the DOM rather than from client state. */
async function dialogState(page, name) {
  return page.evaluate(`(() => {
    const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const dialog = document.querySelector('dialog[data-desktop-dialog="' + ${JSON.stringify(name)} + '"]');
    if (!dialog) return { present: false };
    const fields = {};
    for (const key of ["codeId", "name", "valueId", "value", "description"]) {
      fields[key] = dialog.querySelector('input[name="' + key + '"]')?.value ?? null;
    }
    const matches = (node, pattern) => pattern.test((node.textContent ?? "") + " " + (node.getAttribute("aria-label") ?? "") + " " + (node.value ?? ""));
    const actives = [...dialog.querySelectorAll("button, [role=button], select, input")];
    return {
      present: true,
      open: dialog.open === true,
      heading: text(dialog.querySelector("h2")),
      locale: dialog.dataset.locale ?? null,
      area: dialog.querySelector('input[name="codeDictionaryArea"]')?.value ?? null,
      rows: [...dialog.querySelectorAll("[data-code-row]")].map((row) => ({
        id: row.dataset.codeRow ?? "",
        cells: [...row.querySelectorAll("td")].map((cell) => text(cell)),
        values: [...row.querySelectorAll("[data-code-value]")].map((cell) => cell.dataset.codeValue ?? ""),
      })),
      listTable: Boolean(dialog.querySelector("[data-code-dictionary-list]")),
      empty: text(dialog.querySelector("[data-code-dictionary-empty]")),
      notice: text(dialog.querySelector("[data-code-dictionary-notice]")),
      refusal: text(dialog.querySelector("[data-code-dictionary-refusal]")),
      error: text(dialog.querySelector("[data-code-dictionary-error]")),
      limits: text(dialog.querySelector("[data-code-dictionary-limits]")),
      busy: Boolean(dialog.querySelector("[data-code-dictionary-busy]")),
      fields,
      buttons: [...dialog.querySelectorAll('button[name="codeDictionaryAction"]')].map((button) => ({
        value: button.value,
        disabled: button.disabled === true,
      })),
      // Controls Help draws and this contract cannot store. Their absence is what
      // scenario 09 claims, so the window is searched for them, not assumed clean.
      maxLengthControls: actives.filter((node) => /max\\s*length/i.test((node.name ?? "") + " " + (node.textContent ?? "") + " " + (node.getAttribute("data-help-maxlength") ?? ""))).length,
      deleteControls: actives.filter((node) => /\\bdelete\\b|\\bremove\\b/i.test((node.textContent ?? "") + " " + (node.value ?? ""))).length,
      shiftControls: actives.filter((node) => /shift up|shift down/i.test((node.textContent ?? "") + " " + (node.value ?? ""))).length,
      denialText: new RegExp(${JSON.stringify(DENIAL.source)}, "i").test(dialog.textContent ?? ""),
    };
  })()`);
}

/** The dictionary as the project service stores it, read through the canonical route. */
async function serverCodes(page) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${PROJECT}/p6/codes", { credentials: "same-origin" });
    const body = response.status === 200 ? await response.json().catch(() => null) : null;
    return {
      status: response.status,
      contract: body?.contract_version ?? null,
      codes: Array.isArray(body?.codes)
        ? body.codes.map((entry) => ({
          id: entry?.code?.code_id ?? "",
          name: entry?.code?.name ?? "",
          area: entry?.code?.subject_area ?? "",
          scopeKind: entry?.code?.scope_kind ?? "",
          scopeKey: entry?.code?.scope_key ?? "",
          tenant: entry?.scope?.tenant_id ?? "",
          values: (entry?.code?.values ?? []).map((item) => item.value_id ?? ""),
        }))
        : null,
    };
  })()`, { awaitPromise: true });
}

/** Scroll the rail row into its own scroller and report whether it owns its press point. */
async function probeRailRow(page, commandId) {
  return page.evaluate(`(() => {
    const button = document.querySelector('[data-tool-family="${FAMILY}"] [data-tool-command-id="' + ${JSON.stringify(commandId)} + '"]');
    if (!button) return { present: false };
    button.scrollIntoView({ block: "center", inline: "nearest" });
    const rect = button.getBoundingClientRect();
    const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
    return {
      present: true,
      ownsPoint: hit === button || button.contains(hit),
      hit: hit ? hit.tagName + "." + (hit.className ?? "").toString().slice(0, 40) : null,
      rect: { x: Math.round(rect.left), y: Math.round(rect.top), w: Math.round(rect.width), h: Math.round(rect.height) },
      modalOpen: [...document.querySelectorAll("dialog[open]")].map((node) => node.dataset.desktopDialog ?? ""),
    };
  })()`);
}

/**
 * Close a dictionary window through its own footer control. A modal dialog blocks
 * pointer input everywhere outside itself, so the next window's rail row could not be
 * pressed while this one stayed open - and `close` here is the product's own path.
 */
async function closeDictionaryWindow(page, name) {
  const open = await page.evaluate(`(() => {
    const dialog = document.querySelector('dialog[data-desktop-dialog="' + ${JSON.stringify(name)} + '"]');
    return Boolean(dialog?.open);
  })()`);
  if (!open) return false;
  await page.realClick(`dialog[data-desktop-dialog="${name}"] button[data-dialog-cancel]`);
  await page.waitFor(`(() => { const d = document.querySelector('dialog[data-desktop-dialog="' + ${JSON.stringify(name)} + '"]'); return !d || !d.open; })()`, `${name} window closed`, 8000);
  return true;
}

/**
 * Record every click the document sees on a rail row, so a press that did nothing can be
 * told apart from a press that never reached the row. Page-side instrument only: it issues
 * no request and changes no product state.
 */
async function armClickSensor(page) {
  return page.evaluate(`(() => {
    window.__cb36Clicks = [];
    if (!window.__cb36Armed) {
      document.addEventListener("click", (event) => {
        const row = event.target?.closest?.("[data-tool-rail-button]");
        (window.__cb36Clicks ??= []).push({
          trusted: event.isTrusted,
          onRow: row?.dataset.toolCommandId ?? null,
          prevented: event.defaultPrevented,
          at: Date.now(),
        });
        return true;
      }, true);
      window.__cb36Armed = true;
    }
    window.__cb36Clicks.length = 0;
    return true;
  })()`);
}

function readClickSensor(page) {
  return page.evaluate(`(() => (window.__cb36Clicks ?? null))()`);
}

/**
 * Press a Dictionaries rail row and wait for its window to be open *and read*, so a
 * later assertion is about the stored table and not about a dialog still in flight.
 *
 * The press is retried, and each attempt is recorded, because the rail row is replaced
 * wholesale by every renderApp pass: a press that lands while the workspace is still
 * settling belongs to a node the next render throws away, which is a repaint race in the
 * harness's timing, not a command the product refused. Run 1 measured exactly that after
 * the full-reload scenario. A row the product genuinely cannot open still fails, and the
 * attempt list says whether the press reached the row and what the document held open.
 */
async function openDictionaryWindow(page, commandId, name) {
  const selector = `[data-tool-family="${FAMILY}"] [data-tool-command-id="${commandId}"]`;
  const isOpen = `(() => { const d = document.querySelector('dialog[data-desktop-dialog="' + ${JSON.stringify(name)} + '"]'); return Boolean(d && d.open); })()`;
  const attempts = [];
  let opened = false;
  for (let attempt = 0; attempt < 3 && !opened; attempt += 1) {
    let geo = null;
    for (let settle = 0; settle < 20; settle += 1) {
      geo = await probeRailRow(page, commandId);
      if (geo.ownsPoint) break;
      await sleep(300);
    }
    assert(geo.present, `the rail row ${commandId} is not in the DOM at press time`);
    assert(geo.ownsPoint, `the rail row ${commandId} never owned its own press point: ${JSON.stringify(geo)}`);
    await armClickSensor(page);
    await page.evaluate(`(() => { const b = document.querySelector(${JSON.stringify(selector)}); b?.scrollIntoView({ block: "center", inline: "nearest" }); return true; })()`);
    await sleep(200);
    await page.realClick(selector);
    try {
      await page.waitFor(isOpen, `${name} window open`, 5000);
      opened = true;
    } catch {
      opened = false;
    }
    attempts.push({
      attempt: attempt + 1,
      pressedAt: geo.rect,
      clicks: await readClickSensor(page),
      windowOpen: opened,
      openDialogs: await page.evaluate(`(() => [...document.querySelectorAll("dialog[open]")].map((d) => d.dataset.desktopDialog ?? "?"))()`),
      rowState: await page.evaluate(`(() => { const b = document.querySelector(${JSON.stringify(selector)}); return b ? { disabled: b.dataset.toolDisabled === "true", command: b.dataset.desktopCommand ?? null } : null; })()`),
    });
    if (!opened) await sleep(700);
  }
  assert(opened, `three real presses on ${commandId} never opened the ${name} window: ${JSON.stringify(attempts)}`);
  const settled = `(() => {
    const d = document.querySelector('dialog[data-desktop-dialog="' + ${JSON.stringify(name)} + '"]');
    if (!d) return false;
    if (d.querySelector("[data-code-dictionary-busy]")) return false;
    if (d.querySelector("[data-code-dictionary-error]")) return true;
    if (d.querySelectorAll("[data-code-row]").length) return true;
    const empty = d.querySelector("[data-code-dictionary-empty]")?.textContent ?? "";
    // "has not been read" is the unread sentence; anything else means the read landed.
    return !/has not been read/.test(empty);
  })()`;
  await page.waitFor(settled, `${name} dictionary read settled`, 20000);
  return { attempts };
}

/**
 * The press census the report carries. A green run where every window opened on the
 * first press is a different statement from a green run that needed a retry, and the
 * reader cannot tell them apart unless the artifact says so - the retry loop above is
 * otherwise invisible on success. `clicks` is what the capture-phase sensor saw reach
 * the document for that press, so `clicks: 0, windowOpen: false` names a press that
 * never landed on the row rather than a product refusal.
 */
function attemptCensus(opened) {
  return opened.attempts.map((attempt) => ({
    attempt: attempt.attempt,
    clicks: attempt.clicks.length,
    windowOpen: attempt.windowOpen,
    openDialogs: attempt.openDialogs,
  }));
}

/**
 * Type into a field with real key events, falling back to a value set only if the
 * keystroke path did not produce the text - and recording which one was used, so the
 * evidence never claims a typed entry it did not make. The field is emptied first
 * because a refusal deliberately leaves the operator's text in place.
 */
async function typeInto(page, dialogSelector, fieldName, value) {
  const selector = `${dialogSelector} input[name="${fieldName}"]`;
  await page.settle(selector);
  await page.setInput(selector, "");
  await page.evaluate(`(() => { const el = document.querySelector(${JSON.stringify(selector)}); el?.focus(); return true; })()`);
  for (const char of value) {
    const letter = /^[A-Za-z]$/.test(char);
    const digit = /^[0-9]$/.test(char);
    const code = letter ? `Key${char.toUpperCase()}` : digit ? `Digit${char}` : "Space";
    const vk = letter ? char.toUpperCase().charCodeAt(0) : digit ? Number(char) : 32;
    await page.cdp.send("Input.dispatchKeyEvent", {
      type: "keyDown", key: char, code, text: char, unmodifiedText: char,
      windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk,
    });
    await page.cdp.send("Input.dispatchKeyEvent", {
      type: "keyUp", key: char, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk,
    });
    await sleep(15);
  }
  await sleep(120);
  const typed = await page.evaluate(`(() => document.querySelector(${JSON.stringify(selector)})?.value ?? null)()`);
  if (typed === value) return { field: fieldName, method: "key-events", value: typed };
  await page.setInput(selector, value);
  const set = await page.evaluate(`(() => document.querySelector(${JSON.stringify(selector)})?.value ?? null)()`);
  assert(set === value, `field ${fieldName} holds ${JSON.stringify(set)} after typing ${JSON.stringify(value)}`);
  return { field: fieldName, method: "value-set-fallback", typed, value: set };
}

/** Press the window's own Add control and wait for it to answer. */
async function submitCreate(page, name) {
  const selector = `dialog[data-desktop-dialog="${name}"] button[name="codeDictionaryAction"][value="create"]`;
  const point = await page.evaluate(`(() => {
    const b = document.querySelector(${JSON.stringify(selector)});
    if (!b) return null;
    const r = b.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return { ownsPoint: hit === b || b.contains(hit), disabled: b.disabled === true, rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) } };
  })()`);
  assert(point, "the Add control is not in the window");
  assert(!point.disabled, "the Add control is disabled at submit time (the window is still busy)");
  assert(point.ownsPoint, `the Add control does not own its press point: ${JSON.stringify(point)}`);
  await page.realClick(selector);
  await page.waitFor(`(() => {
    const d = document.querySelector('dialog[data-desktop-dialog="' + ${JSON.stringify(name)} + '"]');
    if (!d) return false;
    if (d.querySelector("[data-code-dictionary-busy]")) return false;
    return Boolean(d.querySelector("[data-code-dictionary-notice],[data-code-dictionary-refusal],[data-code-dictionary-error]"));
  })()`, `${name} window answered the submit`, 20000);
}

function dictionaryWrites(list) {
  return list.filter((entry) => /\/p6\/codes/.test(entry.url));
}

/**
 * CB-62b: Help v26 Ch.2 closes the Dictionaries (:4300) and Publish (:5475) toolbar sections with "By default,
 * this toolbar is not displayed.", and the registry now honours that (workspace-toolbar-registry.ts), so both the
 * family under test and its control family are off a first-run rail. The harness shows them through the product's
 * own Customize dialog (workspace-toolbar-view.ts:760-761), the path the chapter describes, rather than writing a
 * preference key it does not own.
 */
async function showFamiliesOnRail(page, familyIds) {
  await page.evaluate(`(() => { document.querySelectorAll(".cp-tool-menu").forEach((menu) => menu.remove()); return true; })()`);
  const menuButton = await page.evaluate(`(() => {
    const menu = document.querySelector('[data-tool-rail="right"] [data-tool-rail-menu]');
    menu?.scrollIntoView({ block: "center", inline: "nearest" });
    return Boolean(menu);
  })()`);
  assert(menuButton, "the right rail exposes no Customize button");
  await page.realClick('[data-tool-rail="right"] [data-tool-rail-menu]');
  await page.waitFor(`Boolean(document.querySelector('[data-tool-menu-action="open-customize"]'))`, "rail customization menu", 5000);
  await page.evaluate(`(() => { const b = document.querySelector('[data-tool-menu-action="open-customize"]'); b?.scrollIntoView({ block: "center" }); return true; })()`);
  await page.realClick('[data-tool-menu-action="open-customize"]');
  await page.waitForSelector("dialog[data-tool-customize-dialog]", "Customize dialog", 6000);
  for (const familyId of familyIds) {
    const row = `[data-tool-customize-family="${familyId}"] .cp-tool-customize-check`;
    await page.evaluate(`(() => { document.querySelector(${JSON.stringify(`[data-tool-customize-family="${familyId}"]`)})?.scrollIntoView({ block: "center" }); return true; })()`);
    const checked = await page.evaluate(`document.querySelector(${JSON.stringify(row)})?.getAttribute("aria-checked") ?? null`);
    assert(checked === "false", `${familyId} is not listed unchecked in Customize Toolbars: ${checked}`);
    await page.realClick(row);
    await page.waitFor(`Boolean(document.querySelector('[data-tool-family="${familyId}"]'))`, `${familyId} toolbar back on the rail`, 6000);
  }
  await page.evaluate(`document.querySelector("dialog[data-tool-customize-dialog] [data-tool-customize-close]").click()`);
  await sleep(400);
}

async function main() {
  appsWebStatusAtCapture = appsWebWorktreeStatus();
  assert(
    appsWebStatusAtCapture.length === 0,
    `apps/web is dirty at capture, so no commit could be credited with this answer: ${appsWebStatusAtCapture.join(" | ")}`,
  );
  let runtime = null;
  if (!baseUrl) {
    runtime = await startManagedRuntime();
    baseUrl = runtime.baseUrl;
  } else {
    const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
    assert(health.status === "ok" || health.status === 200, `preview health ${health.status}`);
  }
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
    contract: "cubi-dictionary-codes-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    appsWebStatusAtCapture,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    helpTopics: [
      "docs/reference/help/engineering-v26/pages.txt:3535-3543 (Dictionaries toolbar - Resource Codes)",
      "docs/reference/help/engineering-v26/pages.txt:3564-3575 (Dictionaries toolbar - Project Codes)",
      "docs/reference/help/user-guide-v26/pages.txt:3641-3650 (Create project codes)",
      "docs/reference/help/user-guide-v26/pages.txt:3662-3668 (Create project code values)",
      "docs/reference/help/user-guide-v26/pages.txt:3706-3720 (Create resource codes and values)",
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
    report.dictionaryWrites = dictionaryWrites(apiWrites);
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "dictionary-codes-v26.json"), json);
    writeFileSync(join(evidenceDir, "dictionary-codes-v26.json"), json);
  }

  const resDialog = `dialog[data-desktop-dialog="${RES}"]`;
  const prjDialog = `dialog[data-desktop-dialog="${PRJ}"]`;
  let census = null;
  let typing = [];

  try {
    await setViewport(page, 1440, 900);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    await sleep(700);
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    // Help puts both dictionaries under Enterprise, and the Administrator persona is
    // the one every other enterprise rail witness signs in as.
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
    // CB-62b: Chapter 2 keeps both toolbars off a first-run rail, so show them before the rail census.
    await showFamiliesOnRail(page, [FAMILY, CONTROL_FAMILY]);

    await scenario("01", "the Dictionaries rail enables both code windows and binds each to its own command", async () => {
      census = await railCensus(page);
      assert(census.familyRendered, "the Dictionaries family is not rendered on the rail");
      const wanted = [[RES, "Resource Codes"], [PRJ, "Project Codes"]];
      const rows = {};
      for (const [name, label] of wanted) {
        const row = census.buttons.find((item) => item.id === `dict.${name}`);
        assert(row, `no dict.${name} row: ${JSON.stringify(census.buttons.map((item) => item.id))}`);
        assert(!row.disabled, `${label} is still greyed: reason ${JSON.stringify(row.reason)} title ${JSON.stringify(row.title)}`);
        assert(row.command === `dialog.${name}`, `${label} carries data-desktop-command ${JSON.stringify(row.command)}`);
        assert(!row.window, `${label} still targets a window instead of its dialog: ${JSON.stringify(row.window)}`);
        assert(!row.reason, `${label} still states a denial reason: ${row.reason}`);
        assert(!DENIAL.test(row.title), `${label} tooltip denies a shipped dictionary: ${row.title}`);
        assert(row.visible, `${label} has no client rect`);
        rows[name] = row;
      }
      // Sensor control: a rail row that legitimately stays unavailable is read as
      // unavailable by this same census, so "no denial" above is not a blind pass.
      assert(census.control.found, `the ${CONTROL_ID} control row is not rendered: ${JSON.stringify(census.control)}`);
      assert(census.control.disabled && census.control.reason, `the control row is not a live denial: ${JSON.stringify(census.control)}`);
      assert(census.denialNodes.every((node) => !/dict\.(resource|project)-codes/.test(node)), `a code row still carries a denial node: ${JSON.stringify(census.denialNodes)}`);
      await capture(page, "01-dictionaries-rail-en");
      return { railRows: census.buttons, denialSensor: census.control, denialNodes: census.denialNodes, overflow: census.overflow };
    });

    await scenario("02", "Resource Codes opens on the read dictionary, empty because no resource-area code exists", async () => {
      const before = await serverCodes(page);
      assert(before.status === 200, `dictionary read answered ${before.status}`);
      const seeded = (before.codes ?? []).filter((code) => /^resource$/i.test(code.area));
      const opened = await openDictionaryWindow(page, "dict.resource-codes", RES);
      const state = await dialogState(page, RES);
      assert(state.open, "the window is not open");
      assert(state.area === "RESOURCE", `hidden area is ${JSON.stringify(state.area)}`);
      assert(!state.error, `window reported ${JSON.stringify(state.error)}`);
      assert(state.listTable === seeded.length > 0, `table presence disagrees with the server: rows ${seeded.length} table ${state.listTable}`);
      // The empty sentence is the read-and-empty one, not the "not read yet" one, and
      // the listing equals the server's resource-area rows either way.
      if (seeded.length === 0) {
        assert(/No resource codes are stored in this project/.test(state.empty), `empty state reads: ${JSON.stringify(state.empty)}`);
        assert(state.rows.length === 0, `the window lists rows the server does not: ${JSON.stringify(state.rows.map((row) => row.id))}`);
      } else {
        assert(JSON.stringify(state.rows.map((row) => row.id)) === JSON.stringify(seeded.map((code) => code.id)), "the first listing disagrees with the server read");
      }
      assert(state.buttons.length === 2 && state.buttons.every((button) => !button.disabled), `create controls are not usable: ${JSON.stringify(state.buttons)}`);
      await capture(page, "02-resource-codes-opened");
      return { serverAreaRows: seeded.map((code) => code.id), domRows: state.rows.map((row) => row.id), empty: state.empty, openAttempts: attemptCensus(opened) };
    });

    await scenario("03", "typing a code and pressing Add stores a RESOURCE-area row the server then answers", async () => {
      const writesBefore = apiWrites.length;
      typing = [
        await typeInto(page, resDialog, "codeId", RES_CODE),
        await typeInto(page, resDialog, "name", "Responsible Department"),
        await typeInto(page, resDialog, "valueId", RES_VALUE),
        await typeInto(page, resDialog, "value", "Engineering"),
        await typeInto(page, resDialog, "description", "Engineering department"),
      ];
      await submitCreate(page, RES);
      const state = await dialogState(page, RES);
      assert(!state.error, `create reported ${JSON.stringify(state.error)}`);
      assert(!state.refusal, `create was refused: ${state.refusal}`);
      assert(state.notice, `no stored notice: ${JSON.stringify({ rows: state.rows.map((row) => row.id) })}`);
      assert(state.rows.some((row) => row.id === RES_CODE), `window lists ${JSON.stringify(state.rows.map((row) => row.id))}`);
      const row = state.rows.find((item) => item.id === RES_CODE);
      assert(row.cells.some((cell) => /^RESOURCE \/ GLOBAL$/.test(cell)), `scope cell is ${JSON.stringify(row.cells)}`);
      assert(row.values.includes(RES_VALUE), `value cells are ${JSON.stringify(row)}`);
      const server = await serverCodes(page);
      const stored = (server.codes ?? []).find((code) => code.id === RES_CODE);
      assert(stored, `the service does not answer the created code: ${JSON.stringify(server.codes?.map((code) => code.id))}`);
      assert(/^resource$/i.test(stored.area), `server stores subject_area ${JSON.stringify(stored.area)}`);
      assert(stored.scopeKind === "GLOBAL", `server stores scope_kind ${JSON.stringify(stored.scopeKind)}`);
      assert(stored.scopeKey === stored.tenant, `enterprise scope_key ${JSON.stringify(stored.scopeKey)} is not the tenant ${JSON.stringify(stored.tenant)}`);
      assert(stored.values.includes(RES_VALUE), `server values ${JSON.stringify(stored.values)}`);
      // The form is the operator's next step: a stored row must not stay typed in it.
      assert(Object.values(state.fields).every((value) => value === ""), `the create form still holds the stored row: ${JSON.stringify(state.fields)}`);
      const newWrites = dictionaryWrites(apiWrites.slice(writesBefore));
      assert(newWrites.length === 1 && newWrites[0].method === "POST", `create issued ${JSON.stringify(newWrites)}`);
      await capture(page, "03-resource-code-stored");
      return { typed: typing, domRow: row, stored, writes: newWrites };
    });

    await scenario("04", "the stored row survives a full reload of the application", async () => {
      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "workspace after reload");
      await sleep(1200);
      await pinWorkspaceLanguage(page, "en");
      const opened = await openDictionaryWindow(page, "dict.resource-codes", RES);
      const state = await dialogState(page, RES);
      assert(state.open, "the window did not reopen after the reload");
      assert(state.rows.some((row) => row.id === RES_CODE), `after reload the window lists ${JSON.stringify(state.rows?.map((row) => row.id))}`);
      // Reopening reads the table; it does not reprint the confirmation of the submit
      // that happened before the window was closed.
      assert(!state.notice, `the reopened window still claims a store: ${state.notice}`);
      assert(!state.refusal, `the reopened window still shows the old refusal: ${state.refusal}`);
      const server = await serverCodes(page);
      assert((server.codes ?? []).some((code) => code.id === RES_CODE), "the project service lost the row across the reload");
      await capture(page, "04-resource-code-after-reload");
      return { domRows: state.rows.map((row) => row.id), serverRows: (server.codes ?? []).map((code) => code.id), openAttempts: attemptCensus(opened) };
    });

    await scenario("05", "Project Codes lists its own area only and stores its own row", async () => {
      await closeDictionaryWindow(page, RES);
      const opened = await openDictionaryWindow(page, "dict.project-codes", PRJ);
      const state = await dialogState(page, PRJ);
      assert(state.area === "PROJECT", `hidden area is ${JSON.stringify(state.area)}`);
      assert(!state.rows.some((row) => row.id === RES_CODE), `the project window lists the resource row: ${JSON.stringify(state.rows.map((row) => row.id))}`);
      const serverBefore = await serverCodes(page);
      const activityBefore = (serverBefore.codes ?? []).filter((code) => /^activity$/i.test(code.area)).map((code) => code.id);
      assert(activityBefore.length >= 1, `the seeded activity dictionary is missing: ${JSON.stringify(serverBefore.codes?.map((code) => [code.id, code.area]))}`);
      assert(!state.rows.some((row) => activityBefore.includes(row.id)), "activity-area codes leaked into the project window");
      const writesBefore = apiWrites.length;
      await typeInto(page, prjDialog, "codeId", PRJ_CODE);
      await typeInto(page, prjDialog, "name", "Project Type");
      await typeInto(page, prjDialog, "valueId", PRJ_VALUE);
      await typeInto(page, prjDialog, "value", "EPC");
      await submitCreate(page, PRJ);
      const after = await dialogState(page, PRJ);
      assert(!after.error && !after.refusal, `project create answered ${JSON.stringify({ error: after.error, refusal: after.refusal })}`);
      assert(after.rows.some((row) => row.id === PRJ_CODE), `project window lists ${JSON.stringify(after.rows.map((row) => row.id))}`);
      assert(!after.rows.some((row) => row.id === RES_CODE), "the resource row appeared in the project window after the write");
      const server = await serverCodes(page);
      const stored = (server.codes ?? []).find((code) => code.id === PRJ_CODE);
      assert(stored && /^project$/i.test(stored.area), `server area for ${PRJ_CODE}: ${JSON.stringify(stored)}`);
      const activityAfter = (server.codes ?? []).filter((code) => /^activity$/i.test(code.area)).map((code) => code.id);
      assert(JSON.stringify(activityAfter) === JSON.stringify(activityBefore), `the activity dictionary changed: ${JSON.stringify([activityBefore, activityAfter])}`);
      const newWrites = dictionaryWrites(apiWrites.slice(writesBefore));
      assert(newWrites.length === 1, `project create issued ${JSON.stringify(newWrites)}`);
      await capture(page, "05-project-code-stored");
      return { domRows: after.rows.map((row) => row.id), stored, activityRows: activityAfter, writes: newWrites, openAttempts: attemptCensus(opened) };
    });

    await scenario("06", "the other window's id is refused across areas without a request", async () => {
      await closeDictionaryWindow(page, PRJ);
      const opened = await openDictionaryWindow(page, "dict.resource-codes", RES);
      const writesBefore = apiWrites.length;
      await typeInto(page, resDialog, "codeId", PRJ_CODE);
      await typeInto(page, resDialog, "name", "Second attempt");
      await typeInto(page, resDialog, "valueId", "SEC");
      await typeInto(page, resDialog, "value", "Secondary");
      await submitCreate(page, RES);
      const state = await dialogState(page, RES);
      assert(state.refusal, `no refusal rendered: ${JSON.stringify({ notice: state.notice, error: state.error })}`);
      assert(/another subject area/i.test(state.refusal), `refusal says: ${state.refusal}`);
      assert(!state.notice, "the window also claimed a store");
      assert(state.fields.codeId === PRJ_CODE, "the typed id was thrown away instead of left for correction");
      assert(dictionaryWrites(apiWrites.slice(writesBefore)).length === 0, `a refused create still wrote: ${JSON.stringify(apiWrites.slice(writesBefore))}`);
      const server = await serverCodes(page);
      const stillAlone = (server.codes ?? []).filter((code) => code.id === PRJ_CODE);
      assert(stillAlone.length === 1 && /^project$/i.test(stillAlone[0].area), `the duplicate changed the stored row: ${JSON.stringify(stillAlone)}`);
      await capture(page, "06-cross-area-refusal");
      return { refusal: state.refusal, fields: state.fields, writes: dictionaryWrites(apiWrites.slice(writesBefore)), kept: stillAlone, openAttempts: attemptCensus(opened) };
    });

    await scenario("07", "a same-area duplicate and a case-only value pair are refused by name", async () => {
      const writesBefore = apiWrites.length;
      await typeInto(page, resDialog, "codeId", RES_CODE);
      await submitCreate(page, RES);
      const duplicate = await dialogState(page, RES);
      assert(duplicate.refusal && /already stores a code with that id/i.test(duplicate.refusal), `same-area refusal says: ${JSON.stringify(duplicate.refusal)}`);
      // A value id that differs from its value only by case would store two spellings
      // of one thing, because the service keys by value_id and prints value.
      await typeInto(page, resDialog, "codeId", "CB36CASE");
      await typeInto(page, resDialog, "name", "Case probe");
      await typeInto(page, resDialog, "valueId", "eng");
      await typeInto(page, resDialog, "value", "ENG");
      await submitCreate(page, RES);
      const caseOnly = await dialogState(page, RES);
      assert(caseOnly.refusal && /letter case/i.test(caseOnly.refusal), `case-only refusal says: ${JSON.stringify(caseOnly.refusal)}`);
      assert(dictionaryWrites(apiWrites.slice(writesBefore)).length === 0, `refused submits still wrote: ${JSON.stringify(dictionaryWrites(apiWrites.slice(writesBefore)))}`);
      const server = await serverCodes(page);
      assert(!(server.codes ?? []).some((code) => code.id === "CB36CASE"), "the refused case probe reached the dictionary");
      await capture(page, "07-duplicate-and-case-refusals");
      return { duplicate: duplicate.refusal, caseOnly: caseOnly.refusal, writes: dictionaryWrites(apiWrites.slice(writesBefore)) };
    });

    await scenario("08", "an incomplete form says which field it needs and stores nothing", async () => {
      const writesBefore = apiWrites.length;
      await typeInto(page, resDialog, "codeId", "CB36BLANK");
      await typeInto(page, resDialog, "name", "Blank probe");
      await typeInto(page, resDialog, "valueId", "");
      await typeInto(page, resDialog, "value", "");
      await submitCreate(page, RES);
      const state = await dialogState(page, RES);
      assert(state.refusal && /every required field/i.test(state.refusal), `incomplete refusal says: ${JSON.stringify(state.refusal)}`);
      const newWrites = dictionaryWrites(apiWrites.slice(writesBefore));
      assert(newWrites.length === 0, `an incomplete form still wrote: ${JSON.stringify(newWrites)}`);
      const server = await serverCodes(page);
      assert(!(server.codes ?? []).some((code) => code.id === "CB36BLANK"), "the refused row reached the dictionary");
      await capture(page, "08-incomplete-refusal");
      return { refusal: state.refusal, fields: state.fields, writes: newWrites };
    });

    await scenario("09", "Reload re-reads the table, and Help's un-persistable controls are named instead of drawn", async () => {
      const before = await dialogState(page, RES);
      await page.realClick(`dialog[data-desktop-dialog="${RES}"] button[name="codeDictionaryAction"][value="reload"]`);
      await page.waitFor(`(() => { const d = document.querySelector('dialog[data-desktop-dialog="${RES}"]'); return Boolean(d) && !d.querySelector("[data-code-dictionary-busy]"); })()`, "reload settled", 20000);
      const after = await dialogState(page, RES);
      assert(!after.error, `reload reported ${JSON.stringify(after.error)}`);
      const server = await serverCodes(page);
      const expected = (server.codes ?? []).filter((code) => /^resource$/i.test(code.area)).map((code) => code.id).sort();
      assert(JSON.stringify(after.rows.map((row) => row.id).sort()) === JSON.stringify(expected), `window ${JSON.stringify(after.rows.map((row) => row.id))} != server ${JSON.stringify(expected)}`);
      assert(after.rows.map((row) => row.id).join() === before.rows.map((row) => row.id).join(), "reload changed the listing content rather than re-reading it");
      // The honest-statement control: the window names the controls this contract
      // cannot persist and draws none of them.
      assert(after.limits && /Max Length/i.test(after.limits) && /Shift Up\/Down/i.test(after.limits) && /Delete/i.test(after.limits), `limits note missing: ${JSON.stringify(after.limits.slice(0, 120))}`);
      assert(after.maxLengthControls === 0 && after.deleteControls === 0 && after.shiftControls === 0,
        `the window drew un-persistable controls: ${JSON.stringify({ maxLengthControls: after.maxLengthControls, deleteControls: after.deleteControls, shiftControls: after.shiftControls })}`);
      await capture(page, "09-reload-and-honest-limits");
      return { rows: after.rows.map((row) => row.id), serverRows: expected, limits: after.limits.slice(0, 200), controls: { maxLengthControls: after.maxLengthControls, deleteControls: after.deleteControls, shiftControls: after.shiftControls } };
    });

    await scenario("10", "fa/RTL renders the same dictionary contract in Persian", async () => {
      await closeDictionaryWindow(page, RES);
      await pinWorkspaceLanguage(page, "fa");
      await sleep(600);
      const faCensus = await railCensus(page);
      const resource = faCensus.buttons.find((row) => row.id === "dict.resource-codes");
      assert(resource && !resource.disabled, `fa rail greyed the row again: ${JSON.stringify(resource)}`);
      assert(/کدهای منابع/.test(resource.label + " " + resource.title), `fa row label is ${JSON.stringify(resource)}`);
      const opened = await openDictionaryWindow(page, "dict.resource-codes", RES);
      const state = await dialogState(page, RES);
      assert(state.open, "the fa window did not open");
      assert(state.locale === "fa", `dialog locale attribute is ${JSON.stringify(state.locale)}`);
      assert(/کدهای منابع/.test(state.heading), `fa heading: ${state.heading}`);
      assert(state.rows.some((row) => row.id === RES_CODE), `fa window lists ${JSON.stringify(state.rows.map((row) => row.id))}`);
      assert(state.area === "RESOURCE", "the fa window addresses a different area");
      assert(state.listTable && state.empty === "", `fa window rendered no table: ${JSON.stringify({ listTable: state.listTable, empty: state.empty })}`);
      assert(!state.denialText, "the fa window carries an unavailability sentence");
      assert(faCensus.lang === "fa", `document lang is ${JSON.stringify(faCensus.lang)}`);
      await capture(page, "10-resource-codes-fa-rtl");
      return { heading: state.heading, rows: state.rows.map((row) => row.id), lang: faCensus.lang, direction: faCensus.direction, notice: state.notice.slice(0, 80), openAttempts: attemptCensus(opened) };
    });

    await scenario("11", "the run leaves no exception, console error or 5xx, and writes only the two creates", async () => {
      await pinWorkspaceLanguage(page, "en");
      const codeWrites = dictionaryWrites(apiWrites);
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions.slice(0, 4))}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 4))}`);
      assert(apiFailures.length === 0, `5xx responses: ${JSON.stringify(apiFailures.slice(0, 4))}`);
      assert(codeWrites.length === 2 && codeWrites.every((entry) => entry.method === "POST"), `dictionary writes beyond the two creates: ${JSON.stringify(codeWrites)}`);
      const server = await serverCodes(page);
      const areas = (server.codes ?? []).map((code) => `${code.id}:${code.area.toLowerCase()}`).sort();
      assert(areas.filter((entry) => entry.endsWith(":resource")).length === 1, `resource-area rows: ${JSON.stringify(areas)}`);
      assert(areas.filter((entry) => entry.endsWith(":project")).length === 1, `project-area rows: ${JSON.stringify(areas)}`);
      assert(areas.filter((entry) => entry.endsWith(":activity")).length >= 1, `the seeded activity dictionary disappeared: ${JSON.stringify(areas)}`);
      return {
        dictionaryWrites: codeWrites,
        dictionaryRows: areas,
        writeCensus: apiWrites.length,
        otherWrites: apiWrites.filter((entry) => !/\/p6\/codes/.test(entry.url)),
        typed: typing,
      };
    });

    report.status = "passed";
  } finally {
    report.finishedAt = new Date().toISOString();
    report.status = scenarios.some((entry) => entry.status === "fail") ? "failed" : report.status ?? "failed";
    writeReport();
    log(`\nEvidence: ${join(evidenceDir, "dictionary-codes-v26.json")}`);
    log(`status ${report.status} passed ${report.passed} failed ${report.failed} dictionaryWrites ${dictionaryWrites(apiWrites).length} allWrites ${apiWrites.length} exceptions ${exceptions.length} consoleErrors ${consoleErrors.length} 5xx ${apiFailures.length}`);
    await page.cdp.close?.();
    chrome.child?.kill?.();
    if (runtime) await runtime.stop();
  }

  return report;
}

main()
  .then((result) => {
    if (result && result.status !== "passed") process.exitCode = 1;
  })
  .catch((error) => {
    log(`HARNESS ERROR: ${error instanceof Error ? error.stack ?? error.message : String(error)}`);
    const json = JSON.stringify({
      contract: "cubi-dictionary-codes-v26.v1",
      status: "harness-error",
      error: error instanceof Error ? error.message : String(error),
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      appsWebStatusAtCapture,
      scenarios,
      exceptions,
      consoleErrors,
      apiFailures,
      apiWrites,
    }, null, 2);
    writeFileSync(join(outDir, "dictionary-codes-v26.json"), json);
    writeFileSync(join(evidenceDir, "dictionary-codes-v26.json"), json);
    process.exitCode = 1;
  });
