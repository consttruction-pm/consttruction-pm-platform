/**
 * Line 4, register row 84 - ADM-004d witnessed in the served workspace: the Admin Preferences
 * code separator and the five *Code tree maximum levels* ceilings are one measurement shared by
 * the form and the project service.
 *
 * What Help says, and where the corpus proves it (docs/reference/help, footer-named pages):
 *   engineering-v26 "Page 72 of 187" (ch. 14 printed p. 72):
 *     "Code Separator: The character that separates cost account and activity codes to indicate
 *      hierarchy levels. You can type a new character."
 *   engineering-v26 "Page 45 of 187" (ch. 14 printed pp. 44-45):
 *     "Activity/Resource/Project/Assignment/Role Code tree maximum levels: Specify the maximum
 *      number of levels for … codes. Valid values are 1-25." (each of the five, with its own range)
 *   administration-v26 "Page 3 of 7" (ch. 12 printed p. 6, with its Note):
 *     "If you change maximum hierarchy level settings, your change only applies when you add new
 *      elements or edit existing elements."
 * The ledger rows that carry the verdict are help-coverage-matrix.tsv:854 (printed p. 459, the
 * separator) and :857 (printed p. 460, the ceilings); both became MATCH on 2026-12-20 by ADM-004d.
 *
 * What this harness measures, as opposed to what the unit's own tests measure:
 * tests/test_p6_code_separator_v26.py (12 legs) drives the service over HTTP and
 * apps/web/src/workspace-code-dictionary.test.ts (23 legs) drives the client contract against a
 * fake host. Neither proves that the *served* build paints the separator field, the five ceilings,
 * the hierarchy sentence beside the typed value, and the refusal the product actually shows. That
 * gap is line 4's job, so this file boots the preview, types into the real controls and reads back
 * the real rows.
 *
 * Measured facts this harness depends on (D:\Temp\row84\cs-1.log, and the source it cites):
 *   - a fresh preview seeds no preferences row (preview/runtime.py:800-801 only runs
 *     administration.initialize()), so the first read answers revision 0, code_separator "" and
 *     DataLimits.defaults() - 25 for each of the five code fields (p6_data_limits.py:81-85).
 *   - only two code definitions are seeded, both subject_area "ACTIVITY"
 *     (preview/runtime.py:1352-1426), so the PROJECT dictionary this window addresses starts empty.
 *   - no demo persona is a platform owner (preview/storage.py:133-143, D-44: the role is reachable
 *     only through the token-gated private staging login), so the ceiling genuinely binds the
 *     session this witness drives - the owner exemption is proved by the server leg, not here.
 *   - the route merges data_limits over module defaults (project_lifecycle_routes.py:7871-7873),
 *     so a payload naming one field resets its tab; the client therefore sends the whole group
 *     (workspace-administration.ts:1098-1100) and scenario 02 asserts the untouched siblings.
 *
 * Run: cd apps/web && CUBI_CHROME_NO_SANDBOX=1 PYTHONPATH=../../src node e2e/code-separator-ceilings-v26.mjs
 *      (or CUBI_PREVIEW_URL=http://127.0.0.1:4193 to attach to an already-served preview)
 *
 * Output: e2e/artifacts/code-separator-ceilings/witness.json (gitignored) plus frames. Nothing from
 * the run is committed - the probe is the artifact, per the owner's 2026-12-18 directive.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  pinWorkspaceLanguage,
  waitForHttp,
} from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const PROJECT = "preview-rps-01";
const DIALOG = "project-codes";
// The artifact directory is the harness stem: .github/workflows/line5-browser-witness.yml:291-305
// derives the verdict target as "apps/web/e2e/artifacts/$base" with base = the file name minus .mjs,
// and ci-witness-verdict.mjs:39-43 refuses a missing target as no_evidence_json.
const outDir = join(artifactsDir, "code-separator-ceilings-v26");
const reportDir = join(tmpdir(), "code-separator-ceilings-v26");
mkdirSync(outDir, { recursive: true });
mkdirSync(reportDir, { recursive: true });

/** The five trees ch. 14 printed pp. 44-45 gives their own ceiling field. */
const CODE_CEILING_FIELDS = [
  "activityCodeLevels",
  "resourceCodeLevels",
  "projectCodeLevels",
  "assignmentCodeLevels",
  "roleCodeLevels",
];

/** Code definitions this witness creates, all in the PROJECT tree the window addresses. */
const REFUSED_CODE = "LINE4DEEP";
const ACCEPTED_CODE = "LINE4OK";
const NO_SEPARATOR_CODE = "LINE4NOSEP";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const codeRefusals = [];
const preferenceWrites = [];
const codeReads = [];
const codePosts = [];
const sessionWrites = [];
const otherWrites = [];
const scenarios = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, at: new Date().toISOString(), ...details, status });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  const details = (await body()) ?? {};
  record(id, name, "pass", details);
  return details;
}

async function capture(page, name) {
  const file = `code-separator-ceilings-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(file);
}

/**
 * A desktop-menu command, clicked the way a user reaches it.
 *
 * The menu items are in the document while their menu is closed but have no boxes, so a single
 * sample races the paint; the row is polled until it is visible (the row-79 helper's lesson).
 */
async function runDesktopCommand(page, menuId, command) {
  const opened = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="${menuId}"]');
    if (!trigger) return { found: false };
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return { found: true, expanded: trigger.getAttribute("aria-expanded") };
  })()`);
  assert(opened.found, `the ${menuId} menu is missing from the served shell`);
  await sleep(300);
  let clicked = false;
  for (let attempt = 0; attempt < 12 && !clicked; attempt += 1) {
    clicked = await page.evaluate(`(() => {
      const item = document.querySelector('[data-desktop-command="${command}"]');
      if (!item || item.disabled) return false;
      if (!item.getClientRects().length) return false;
      item.click();
      return true;
    })()`);
    if (!clicked) await sleep(200);
  }
  assert(clicked, `${menuId} > ${command} is missing, hidden or disabled`);
  await sleep(500);
}

async function openAdministration(page) {
  await runDesktopCommand(page, "administration", "admin.preferences");
  await page.waitFor(
    `Boolean(document.querySelector("[data-administration-page] [data-admin-tab]"))`,
    "administration tabs",
    60000,
  );
  await sleep(400);
}

async function openAdminTab(page, key) {
  await page.click(`[data-administration-page] [data-admin-tab="${key}"]`);
  await page.waitFor(
    `document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab === ${JSON.stringify(key)}`,
    `administration ${key} tab`,
    30000,
  );
  await sleep(400);
}

/** The separator field, its own notice and the guard line, read from the painted nodes. */
const preferencesState = `(() => {
  const host = document.querySelector("[data-administration-page]");
  const body = host?.querySelector("[data-admin-body]");
  const form = host?.querySelector("[data-admin-preferences-form]");
  const input = host?.querySelector('input[name="admin-code-separator"]');
  const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
  return {
    activeTab: body?.dataset.adminActiveTab ?? null,
    separator: input ? {
      value: input.value,
      maxlength: input.getAttribute("maxlength"),
      size: input.getAttribute("size"),
      disabled: input.disabled,
      label: input.closest("label")?.textContent?.replace(/\\s+/g, " ").trim() ?? null,
    } : null,
    generalHint: text(host?.querySelector("[data-admin-general-hint]")),
    meta: text(form?.querySelector("[data-admin-preferences-meta]")),
    save: Boolean(form?.querySelector('button[type="submit"]')),
  };
})()`;

/** Every ceiling the Data Limits tab paints, with the range its placeholder prints. */
const dataLimitsState = `(() => {
  const host = document.querySelector("[data-administration-page]");
  const body = host?.querySelector("[data-admin-body]");
  const form = host?.querySelector("[data-admin-preferences-form]");
  const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
  const fields = [...(host?.querySelectorAll('[data-admin-limit="data-limits"]') ?? [])].map((field) => ({
    key: field.dataset.adminLimitKey,
    name: field.name,
    value: field.value,
    placeholder: field.getAttribute("placeholder"),
    disabled: field.disabled,
    outside: field.dataset.adminLimitOutside === "true",
  }));
  return {
    activeTab: body?.dataset.adminActiveTab ?? null,
    fields,
    hint: text(host?.querySelector("[data-admin-data-limits-hint]")),
    gap: text(host?.querySelector("[data-admin-data-limits-gap]")),
    meta: text(form?.querySelector("[data-admin-preferences-meta]")),
    save: Boolean(form?.querySelector('button[type="submit"]')),
  };
})()`;

/** The stored row as the server answers it, read on the page's own session. */
async function readPreferencesRow(page) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${PROJECT}/administration/preferences");
    const body = await response.json().catch(() => null);
    return {
      status: response.status,
      contract: body?.contract_version ?? null,
      revision: body?.revision ?? null,
      updatedBy: body?.updated_by ?? null,
      separator: body?.code_separator ?? null,
      dataLimits: body?.data_limits ?? null,
    };
  })()`, { awaitPromise: true });
}

/**
 * Submit whichever Administration tab is showing and return the notices it painted.
 *
 * Measured on this host (row 83, D:\\Temp\\row83\\tp-submit-2.log): the save paints its notice and
 * the next repaint replaces the whole window, so an observer armed before the submit is the
 * observation. Waiting on the node races the remount and loses.
 */
async function saveAdminPreferences(page) {
  const armed = await page.evaluate(`(() => {
    const root = document.querySelector("[data-administration-page]");
    if (!root) return false;
    window.__csNotices = [];
    const read = () => {
      const node = document.querySelector("[data-admin-notice]");
      const text = (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
      if (text && window.__csNotices[window.__csNotices.length - 1] !== text) window.__csNotices.push(text);
    };
    read();
    window.__csObserver = new MutationObserver(read);
    window.__csObserver.observe(document.body, { childList: true, subtree: true });
    return true;
  })()`);
  assert(armed, "the Administration window is missing");
  const submitted = await page.evaluate(`(() => {
    const form = document.querySelector('[data-administration-page] [data-admin-preferences-form]');
    if (!form) return false;
    form.requestSubmit();
    return true;
  })()`);
  assert(submitted, "the shown tab's preferences form is missing");
  await page.waitFor(
    `/saved|not saved/i.test((window.__csNotices ?? []).join(" | "))`,
    "preferences save notice",
    20000,
  );
  await page.waitFor(`(() => {
    const body = document.querySelector('[data-administration-page] [data-admin-body]');
    return Boolean(body) && Boolean(body.querySelector('[data-admin-preferences-form]'));
  })()`, "remounted preferences form", 30000);
  await sleep(1500);
  return page.evaluate(`(() => {
    window.__csObserver?.disconnect();
    return {
      notices: window.__csNotices ?? [],
      activeTab: document.querySelector('[data-administration-page] [data-admin-body]')?.dataset.adminActiveTab ?? null,
    };
  })()`);
}

/** Scroll a rail row into its own scroller and report whether it owns its press point. */
async function probeRailRow(page, commandId) {
  return page.evaluate(`(() => {
    const button = document.querySelector('[data-tool-command-id="' + ${JSON.stringify(commandId)} + '"]');
    if (!button) return { present: false };
    button.scrollIntoView({ block: "center", inline: "nearest" });
    const rect = button.getBoundingClientRect();
    const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
    return {
      present: true,
      ownsPoint: hit === button || button.contains(hit),
      family: button.closest("[data-tool-family]")?.dataset.toolFamily ?? null,
      disabled: button.dataset.toolDisabled === "true",
      rect: { x: Math.round(rect.left), y: Math.round(rect.top), w: Math.round(rect.width), h: Math.round(rect.height) },
    };
  })()`);
}

/**
 * Press the Project Codes rail row and wait for its window to be open *and read*.
 *
 * The rail row is replaced wholesale by every renderApp pass, so a press that lands while the
 * workspace is still settling belongs to a node the next render throws away. The press is retried
 * and every attempt recorded (dictionary-codes-v26.mjs:341-374 learned this on a real reload).
 */
async function openCodeDictionaryWindow(page) {
  const commandId = "dict.project-codes";
  const isOpen = `(() => { const d = document.querySelector('dialog[data-desktop-dialog="${DIALOG}"]'); return Boolean(d && d.open); })()`;
  const attempts = [];
  let opened = false;
  for (let attempt = 0; attempt < 4 && !opened; attempt += 1) {
    let geo = null;
    for (let settle = 0; settle < 20; settle += 1) {
      geo = await probeRailRow(page, commandId);
      if (geo.ownsPoint) break;
      await sleep(300);
    }
    assert(geo.present, `the rail row ${commandId} is not in the DOM at press time`);
    assert(geo.ownsPoint, `the rail row ${commandId} never owned its own press point: ${JSON.stringify(geo)}`);
    await page.realClick(`[data-tool-command-id="${commandId}"]`);
    try {
      await page.waitFor(isOpen, `${DIALOG} window open`, 6000);
      opened = true;
    } catch {
      opened = false;
    }
    attempts.push({ attempt: attempt + 1, row: geo, windowOpen: opened });
    if (!opened) await sleep(700);
  }
  assert(opened, `the Project Codes window never opened: ${JSON.stringify(attempts)}`);
  await page.waitFor(`(() => {
    const d = document.querySelector('dialog[data-desktop-dialog="${DIALOG}"]');
    return Boolean(d?.querySelector("[data-code-dictionary-hierarchy]"));
  })()`, "dictionary notes painted", 20000);
  // main.ts:5029-5044 paints the window once with busy=true *before* loadCodeDictionary resolves,
  // and that first paint carries the "has not been read yet" sentence. Measured on the third run
  // leg (D:\Temp\row84\cs-1-run.log): 600 ms was not enough on a cold boot, so the settled read is
  // waited for rather than slept through - otherwise the scenario would judge a half-painted window.
  await page.waitFor(`(() => {
    const d = document.querySelector('dialog[data-desktop-dialog="${DIALOG}"]');
    if (!d) return false;
    if (d.querySelector("[data-code-dictionary-busy]")) return false;
    if (d.querySelector("[data-code-dictionary-error]")) return true;
    if (d.querySelector("[data-code-dictionary-list]")) return true;
    const empty = d.querySelector("[data-code-dictionary-empty]");
    return Boolean(empty) && !/has not been read/.test(empty.textContent ?? "");
  })()`, "dictionary read settled", 40000);
  await sleep(600);
  return { commandId, attempts };
}

async function closeCodeDictionaryWindow(page) {
  const open = await page.evaluate(`(() => Boolean(document.querySelector('dialog[data-desktop-dialog="${DIALOG}"]')?.open))()`);
  if (!open) return false;
  await page.realClick(`dialog[data-desktop-dialog="${DIALOG}"] button[data-dialog-cancel]`);
  await page.waitFor(`(() => { const d = document.querySelector('dialog[data-desktop-dialog="${DIALOG}"]'); return !d || !d.open; })()`,
    `${DIALOG} window closed`, 10000);
  return true;
}

/** Everything the dictionary window paints: list, notes, refusal, draft, and the two buttons. */
async function dictionaryState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector('dialog[data-desktop-dialog="${DIALOG}"]');
    if (!dialog) return null;
    const text = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const field = (name) => {
      const input = dialog.querySelector('[name="' + name + '"]');
      return input ? { value: input.value, disabled: input.disabled } : null;
    };
    return {
      open: Boolean(dialog.open),
      title: text(dialog.querySelector("h2")),
      rows: [...dialog.querySelectorAll("[data-code-row]")].map((row) => ({
        codeId: row.dataset.codeRow,
        // workspace-dialogs.ts:3085-3089 renders each cell as the stored value plus " — description"
        // when one exists, so the text and the data-code-value id are read separately.
        values: [...row.querySelectorAll("[data-code-value]")].map((cell) => cell.textContent.trim()),
        valueIds: [...row.querySelectorAll("[data-code-value]")].map((cell) => cell.dataset.codeValue ?? ""),
      })),
      empty: text(dialog.querySelector("[data-code-dictionary-empty]")),
      hierarchy: text(dialog.querySelector("[data-code-dictionary-hierarchy]")),
      limits: text(dialog.querySelector("[data-code-dictionary-limits]")),
      refusal: text(dialog.querySelector("[data-code-dictionary-refusal]")),
      error: text(dialog.querySelector("[data-code-dictionary-error]")),
      notice: text(dialog.querySelector("[data-code-dictionary-notice]")),
      busy: Boolean(dialog.querySelector("[data-code-dictionary-busy]")),
      fields: {
        area: field("codeDictionaryArea"),
        codeId: field("codeId"),
        name: field("name"),
        valueId: field("valueId"),
        value: field("value"),
        description: field("description"),
      },
      createDisabled: dialog.querySelector('button[name="codeDictionaryAction"][value="create"]')?.disabled ?? null,
      maxLengthFields: [...dialog.querySelectorAll('input[name="maxLength"], select[name="maxLength"]')].length,
      shiftButtons: [...dialog.querySelectorAll('button[name="codeDictionaryAction"][value="shiftUp"], button[name="codeDictionaryAction"][value="shiftDown"]')].length,
      deleteButtons: [...dialog.querySelectorAll('button[name="codeDictionaryAction"][value="delete"]')].length,
    };
  })()`);
}

/** Type the whole create-form draft; the pressed button decides the action. */
async function fillCodeDraft(page, draft) {
  const typed = [];
  for (const [name, value] of Object.entries(draft)) {
    const selector = `dialog[data-desktop-dialog="${DIALOG}"] [name="${name}"]`;
    await page.setInput(selector, value);
    typed.push(`${name}=${value}`);
  }
  await sleep(400);
  return typed;
}

async function pressCodeAction(page, action) {
  const pressed = await page.evaluate(`(() => {
    const dialog = document.querySelector('dialog[data-desktop-dialog="${DIALOG}"]');
    const form = dialog?.querySelector("form");
    const button = dialog?.querySelector('button[name="codeDictionaryAction"][value="' + ${JSON.stringify(action)} + '"]');
    if (!form || !button || button.disabled) return false;
    form.requestSubmit(button);
    return true;
  })()`);
  assert(pressed, `the dictionary's ${action} control is missing or disabled`);
  await sleep(1200);
}

/**
 * Replay the dictionary's own POST body past the client's guard.
 *
 * The envelope is the one the app just sent - only the code id and the value change - so the
 * answer is the project service's judgement on the same measurement, not a hand-built payload.
 */
async function replayCodePost(page, template, over) {
  return page.evaluate(`(async () => {
    const base = ${JSON.stringify(template)};
    const body = { ...base, code_id: ${JSON.stringify(over.codeId)}, name: ${JSON.stringify(over.name)},
      values: base.values.map((item, index) => index === 0
        ? { ...item, value_id: ${JSON.stringify(over.valueId)}, value: ${JSON.stringify(over.value)} }
        : item) };
    const response = await fetch("/api/projects/${PROJECT}/p6/codes", {
      method: "POST",
      credentials: "same-origin",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
    });
    const text = await response.text();
    let json = null;
    try { json = JSON.parse(text); } catch { json = null; }
    return { status: response.status, code: json?.code ?? null, details: json?.details ?? null, keys: json ? Object.keys(json) : [], body: text.slice(0, 200) };
  })()`, { awaitPromise: true });
}

async function readStoredCodes(page) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${PROJECT}/p6/codes", { credentials: "same-origin" });
    const body = await response.json().catch(() => null);
    return {
      status: response.status,
      codes: (body?.codes ?? []).map((entry) => ({
        codeId: entry?.code?.code_id ?? "",
        area: entry?.code?.subject_area ?? "",
        scopeKind: entry?.code?.scope_kind ?? "",
        values: (entry?.code?.values ?? []).map((item) => item.value ?? ""),
      })),
    };
  })()`, { awaitPromise: true });
}

async function main() {
  let witness = null;
  let chrome = null;
  let threw = null;
  let report = null;
  const root = baseUrl?.replace(/\/$/, "") ?? null;

  try {
    witness = await ensurePreview(root, log);
    const origin = witness.baseUrl;
    await waitForHttp(`${origin}/preview/health`, 20000);

    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
    });
    page.cdp.on("Network.requestWillBeSent", (params) => {
      const target = params.request?.url ?? "";
      const method = params.request?.method ?? "";
      if (!target.includes("/api/")) return;
      if (target.includes(`/api/projects/${PROJECT}/administration/preferences`)) {
        preferenceWrites.push({ method, url: target });
      } else if (method === "GET" && target.includes(`/api/projects/${PROJECT}/p6/codes`)) {
        codeReads.push({ method, url: target });
      } else if (method === "POST" && target.includes(`/api/projects/${PROJECT}/p6/codes`)) {
        codePosts.push({ method, url: target, body: params.request?.postData ?? null });
      } else if (["POST", "PUT", "PATCH", "DELETE"].includes(method)
        && /\/api\/projects\/[^/]+\/(open|close)$/.test(target)) {
        sessionWrites.push({ method, url: target });
      } else if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
        otherWrites.push({ method, url: target });
      }
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const target = params.response?.url ?? "";
      if (!target.includes("/api/")) return;
      if (params.response.status === 400 && target.includes(`/api/projects/${PROJECT}/p6/codes`)) {
        // The witness's own bypass leg aims one value past the ceiling on purpose.
        codeRefusals.push({ status: params.response.status, url: target });
        return;
      }
      if (params.response.status >= 400) apiFailures.push({ status: params.response.status, url: target });
    });

    report = {
      contract: "cubi-code-separator-ceilings-v26.v1",
      baseUrl: origin,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      row: "help-coverage-matrix - 12 Administration / Change the global code separator + Define maximum hierarchy levels (P6 Professional Only), printed pp. 459 and 460",
      clauses: [
        "the General tab paints the separator field with its own range-free one-character guard and the Data Limits tab paints all thirteen ceilings, the five code trees at 1-25",
        "the separator and one ceiling reach the same stored row, and the untouched siblings keep their defaults",
        "the Project Codes window measures the typed value by the stored separator beside the stored ceiling, naming the page that defines the field",
        "a value one level deeper than the ceiling is refused in the form without a request",
        "a value at the ceiling is stored and read back, and the project service refuses the same depth the client's guard was bypassed for",
        "blanking the separator returns every value to level 1 on both sides, and the witness wrote only its own preferences row and its own code rows",
      ],
      project: PROJECT,
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      codeRefusals,
      preferenceWrites,
      codeReads,
      codePosts,
      sessionWrites,
      otherWrites,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await page.navigate(`${origin}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    const adminClicked = await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "the admin persona login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project chooser", 60000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
    await sleep(1200);
    // Every label asserted below is the client's English half; the workspace starts in Persian.
    await pinWorkspaceLanguage(page, "en");
    await page.waitFor(`Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`, "repainted grid", 60000);
    await sleep(1500);

    const rowBefore = await readPreferencesRow(page);
    assert(rowBefore.status === 200, `preferences read failed: ${rowBefore.status}`);

    await scenario("01", "the General tab paints the separator and the Data Limits tab paints the five ceilings, and reading writes nothing", async () => {
      await openAdministration(page);
      await openAdminTab(page, "preferences");
      const general = await page.evaluate(preferencesState);
      assert(general.activeTab === "preferences", `active tab: ${general.activeTab}`);
      assert(general.save === true, "the admin persona has no Save control");
      assert(general.separator !== null, "the separator field is not painted");
      assert(general.separator.value === "", `a fresh preview should hold no separator: ${JSON.stringify(general.separator)}`);
      assert(general.separator.maxlength === "1", `the field should take one character: ${JSON.stringify(general.separator)}`);
      assert(/Code separator/i.test(general.separator.label ?? ""), `field label: ${general.separator.label}`);
      assert(/ch\. 14 printed p\. 72/.test(general.generalHint), "the tab does not name the page that defines the field");
      assert(/while this field is blank a code value is one level and no code-tree ceiling binds it/.test(general.generalHint),
        `blank-separator clause: ${general.generalHint.slice(0, 240)}`);
      assert(/^Revision \d+$/.test(general.meta), `meta: ${general.meta}`);
      await capture(page, "01-general-tab-separator");

      await openAdminTab(page, "data-limits");
      const limits = await page.evaluate(dataLimitsState);
      assert(limits.activeTab === "data-limits", `active tab: ${limits.activeTab}`);
      assert(limits.fields.length === 13, `field count: ${limits.fields.map((f) => f.key).join(",")}`);
      const ceilings = limits.fields.filter((field) => CODE_CEILING_FIELDS.includes(field.key));
      assert(JSON.stringify(ceilings.map((f) => f.key)) === JSON.stringify(CODE_CEILING_FIELDS),
        `the five code trees are painted in their printed order: ${JSON.stringify(ceilings.map((f) => f.key))}`);
      for (const field of ceilings) {
        assert(field.placeholder === "1-25", `${field.key} placeholder: ${field.placeholder}`);
        assert(field.value === "25", `${field.key} should hold the default 25 on a fresh preview: ${JSON.stringify(field)}`);
        assert(field.disabled === false && field.outside === false, `${field.key} state: ${JSON.stringify(field)}`);
      }
      assert(/pp\. 44-45 print each ceiling in the field's own sentence/.test(limits.hint), `hint: ${limits.hint.slice(0, 200)}`);
      assert(/the five \*Code tree maximum levels\* fields measure the levels the General tab's code separator produces/.test(limits.gap),
        `gap notice: ${limits.gap.slice(0, 260)}`);
      const puts = preferenceWrites.filter((entry) => entry.method === "PUT").length;
      assert(puts === 0, `reading the tabs wrote the preferences row: ${JSON.stringify(preferenceWrites)}`);
      await capture(page, "01-data-limits-tab-ceilings");
      return {
        separatorField: `${general.separator.value || "(blank)"} maxlength=${general.separator.maxlength}`,
        meta: general.meta,
        ceilings: ceilings.map((field) => `${field.key}=${field.value} range=${field.placeholder}`),
        fieldCount: limits.fields.length,
        storedContract: rowBefore.contract,
        storedRevision: rowBefore.revision,
        storedSeparator: rowBefore.separator,
        storedCodeCeilings: CODE_CEILING_FIELDS.map((key) => {
          // The DTO spells the fields the way the column does, not the way the client drafts them.
          const snake = key.replace(/([A-Z])/g, "_$1").toLowerCase();
          return `${key}=${rowBefore.dataLimits?.[snake] ?? "(unset)"}`;
        }),
      };
    });

    await scenario("02", "the separator and one ceiling reach the same stored row and leave their siblings alone", async () => {
      await openAdminTab(page, "preferences");
      await page.setInput('[data-administration-page] input[name="admin-code-separator"]', ".");
      await sleep(400);
      const separatorSaved = await saveAdminPreferences(page);
      assert(separatorSaved.notices.some((text) => /Preferences saved/i.test(text)), `no saved notice: ${JSON.stringify(separatorSaved.notices)}`);
      const afterSeparator = await readPreferencesRow(page);
      assert(afterSeparator.separator === ".", `stored separator: ${JSON.stringify(afterSeparator.separator)}`);
      assert(afterSeparator.revision === rowBefore.revision + 1, `revision moved ${rowBefore.revision} -> ${afterSeparator.revision}`);

      await openAdminTab(page, "data-limits");
      await page.setInput('[data-administration-page] input[data-admin-limit-key="projectCodeLevels"]', "2");
      await sleep(400);
      const ceilingSaved = await saveAdminPreferences(page);
      assert(ceilingSaved.notices.some((text) => /Preferences saved/i.test(text)), `no saved notice: ${JSON.stringify(ceilingSaved.notices)}`);
      const stored = await readPreferencesRow(page);
      assert(stored.dataLimits?.project_code_levels === 2, `project ceiling: ${JSON.stringify(stored.dataLimits)}`);
      // The route merges the group over its defaults, so the whole tab has to travel; these two
      // siblings prove the client sent it rather than one field.
      assert(stored.dataLimits?.activity_code_levels === 25, `activity ceiling moved: ${stored.dataLimits?.activity_code_levels}`);
      assert(stored.dataLimits?.role_code_levels === 25, `role ceiling moved: ${stored.dataLimits?.role_code_levels}`);
      assert(stored.dataLimits?.eps_wbs_levels === 50, `EPS/WBS ceiling moved: ${stored.dataLimits?.eps_wbs_levels}`);
      assert(stored.separator === "." && stored.revision === rowBefore.revision + 2,
        `row after two saves: ${JSON.stringify({ separator: stored.separator, revision: stored.revision })}`);
      await openAdminTab(page, "data-limits");
      const repainted = await page.evaluate(dataLimitsState);
      const projectField = repainted.fields.find((field) => field.key === "projectCodeLevels");
      assert(projectField?.value === "2", `the tab repaints the stored ceiling: ${JSON.stringify(projectField)}`);
      // Measured: the ceiling tab's own footer prints the revision alone, while the General tab
      // appends the writer (workspace-administration.ts `limitFormTail` vs `renderPreferences`),
      // so the author is read from the row rather than from this tab.
      assert(/^Revision \d+$/.test(repainted.meta), `limits-tab meta: ${repainted.meta}`);
      assert(stored.updatedBy === "preview-admin", `stored writer: ${JSON.stringify(stored.updatedBy)}`);
      await capture(page, "02-stored-separator-and-ceiling");
      return {
        separator: stored.separator,
        revisionBefore: rowBefore.revision,
        revisionAfter: stored.revision,
        updatedBy: stored.updatedBy,
        projectCeiling: stored.dataLimits?.project_code_levels,
        untouchedSiblings: ["activity_code_levels", "role_code_levels", "eps_wbs_levels"].map(
          (key) => `${key}=${stored.dataLimits?.[key]}`,
        ),
        paintedMeta: repainted.meta,
      };
    });

    await scenario("03", "the Project Codes window measures the empty draft by the stored separator beside the stored ceiling", async () => {
      const opened = await openCodeDictionaryWindow(page);
      const state = await dictionaryState(page);
      assert(state !== null && state.open, "the window is not open");
      assert(/Project Codes/i.test(state.title), `title: ${state.title}`);
      assert(state.fields.area?.value === "PROJECT", `subject area the window addresses: ${JSON.stringify(state.fields.area)}`);
      assert(/is what gives a value its levels \(Help p\. 72\)/.test(state.hierarchy),
        `level-1 sentence: ${state.hierarchy.slice(0, 240)}`);
      assert(/this one is level 1, and the Data Limits tab allows 2 levels for this code tree/.test(state.hierarchy),
        `ceiling named: ${state.hierarchy.slice(0, 240)}`);
      assert(/POST \/p6\/codes/.test(state.limits), `limits notice: ${state.limits.slice(0, 200)}`);
      assert(state.maxLengthFields === 0 && state.shiftButtons === 0 && state.deleteButtons === 0,
        `the window drew controls nothing stores: ${JSON.stringify({ max: state.maxLengthFields, shift: state.shiftButtons, del: state.deleteButtons })}`);
      const storedCodes = await readStoredCodes(page);
      assert(storedCodes.status === 200, `codes read: ${storedCodes.status}`);
      const projectCodes = storedCodes.codes.filter((entry) => entry.area.toUpperCase() === "PROJECT");
      assert(projectCodes.length === 0, `the seed holds no PROJECT code: ${JSON.stringify(projectCodes)}`);
      assert(/No project codes are stored in this project's dictionary yet/.test(state.empty),
        `empty sentence: ${state.empty.slice(0, 200)}`);
      assert(state.refusal === "" && state.error === "", `a read should not show a refusal: ${JSON.stringify({ refusal: state.refusal, error: state.error })}`);
      await capture(page, "03-project-codes-window");
      return {
        railFamily: opened.attempts[0]?.row?.family ?? null,
        presses: opened.attempts.map((entry) => `${entry.attempt}:${entry.windowOpen ? "open" : "retry"}`),
        subjectArea: state.fields.area.value,
        hierarchy: state.hierarchy.slice(0, 220),
        limits: state.limits.slice(0, 120),
        emptyList: state.empty.slice(0, 90),
        storedCodeRows: storedCodes.codes.map((entry) => `${entry.codeId}/${entry.area}`),
        dictionaryReads: codeReads.length,
        codePosts: codePosts.length,
      };
    });

    await scenario("04", "a value one level deeper than the ceiling is refused in the form and nothing is sent", async () => {
      const typed = await fillCodeDraft(page, {
        codeId: REFUSED_CODE,
        name: "Line 4 bypass control",
        valueId: "DEEP",
        value: "A.B.C",
        description: "three levels against a ceiling of two",
      });
      const measured = await dictionaryState(page);
      // The note speaks of the state draft, and main.ts writes that draft only when the form is
      // submitted (5070 on a refusal, 5080 on an accepted write), so typing alone leaves the
      // level-1 sentence in place while the field already holds "A.B.C". Recorded, so the branch-2
      // wording below cannot be mistaken for a live keystroke counter.
      assert(/this one is level 1/.test(measured.hierarchy), `pre-submit note: ${measured.hierarchy.slice(0, 240)}`);
      assert(measured.fields.value?.value === "A.B.C", `the field lost the typing: ${JSON.stringify(measured.fields.value)}`);
      const postsBefore = codePosts.length;
      await pressCodeAction(page, "create");
      await page.waitFor(`(() => {
        const d = document.querySelector('dialog[data-desktop-dialog="${DIALOG}"]');
        return Boolean(d?.querySelector("[data-code-dictionary-refusal]"));
      })()`, "the guard's refusal painted", 15000);
      const refused = await dictionaryState(page);
      assert(/splits this value into 3 levels \(Help p\. 72\)/.test(refused.hierarchy),
        `measured depth: ${refused.hierarchy.slice(0, 240)}`);
      assert(/The Data Limits tab allows 2 levels for this code tree, so a value one level deeper is refused by the project service/.test(refused.hierarchy),
        `ceiling clause: ${refused.hierarchy.slice(0, 260)}`);
      assert(/every session but the platform owner's, which no ceiling binds/.test(refused.hierarchy),
        `owner clause: ${refused.hierarchy.slice(0, 300)}`);
      assert(refused.refusal !== "", "no refusal was painted");
      assert(/code separator segments pass the level the Data Limits tab allows this code tree/.test(refused.refusal),
        `refusal text: ${refused.refusal.slice(0, 220)}`);
      assert(refused.error === "", `a guard refusal is not an API error: ${refused.error}`);
      assert(codePosts.length === postsBefore, `the client sent the refused value anyway: ${JSON.stringify(codePosts.slice(postsBefore))}`);
      assert(refused.open, "the window closed on its own refusal");
      assert(refused.fields.value?.value === "A.B.C", `the draft lost what was typed: ${JSON.stringify(refused.fields.value)}`);
      assert(!refused.rows.some((row) => row.codeId === REFUSED_CODE), `the refused row is listed: ${JSON.stringify(refused.rows)}`);
      assert(refused.notice === "", `a refusal cannot claim a stored row: ${refused.notice.slice(0, 160)}`);
      const storedCodes = await readStoredCodes(page);
      assert(!storedCodes.codes.some((entry) => entry.codeId === REFUSED_CODE),
        "a refusal left something in the table");
      await capture(page, "04-refused-in-form");
      return {
        typed,
        preSubmitNote: measured.hierarchy.slice(0, 200),
        preSubmitFieldValue: measured.fields.value?.value,
        hierarchy: refused.hierarchy.slice(0, 220),
        refusal: refused.refusal.slice(0, 200),
        codePostsSent: 0,
        draftKept: refused.fields.value?.value,
        windowStillOpen: refused.open,
        listedRows: refused.rows.map((row) => row.codeId),
      };
    });

    await scenario("05", "a value at the ceiling passes the client's guard and is stored, and the service refuses the same depth past it", async () => {
      // Leg A: the ceiling must not refuse depth 2. The form is filled at "A.B" with the Name left
      // blank, so validateNewCode (workspace-code-dictionary.ts:192) stops on the empty field before
      // it ever reaches the depth test at :208-219. The refusal therefore stores the draft
      // (main.ts:5070) and the hierarchy note settles on the two-level wording - the only stable
      // paint of that branch, because an accepted write resets the draft at :5105 before it returns.
      await page.setInput(`dialog[data-desktop-dialog="${DIALOG}"] [name="codeId"]`, ACCEPTED_CODE);
      await page.setInput(`dialog[data-desktop-dialog="${DIALOG}"] [name="valueId"]`, "OK");
      await page.setInput(`dialog[data-desktop-dialog="${DIALOG}"] [name="value"]`, "A.B");
      await page.setInput(`dialog[data-desktop-dialog="${DIALOG}"] [name="name"]`, "");
      const stale = await dictionaryState(page);
      assert(/splits this value into 3 levels/.test(stale.hierarchy),
        `the note moved before any submit: ${stale.hierarchy.slice(0, 220)}`);
      assert(stale.refusal !== "", "the earlier refusal vanished before any submit");
      const blankNamePosts = codePosts.length;
      await pressCodeAction(page, "create");
      await page.waitFor(`(() => {
        const d = document.querySelector('dialog[data-desktop-dialog="${DIALOG}"]');
        return Boolean(d?.querySelector("[data-code-dictionary-refusal]"));
      })()`, "blank-name refusal painted", 15000);
      const atCeiling = await dictionaryState(page);
      assert(/splits this value into 2 levels \(Help p\. 72\)/.test(atCeiling.hierarchy),
        `depth 2 wording: ${atCeiling.hierarchy.slice(0, 220)}`);
      assert(/The Data Limits tab allows 2 levels for this code tree/.test(atCeiling.hierarchy),
        `depth 2 ceiling clause: ${atCeiling.hierarchy.slice(0, 260)}`);
      assert(/Fill every required field before storing the code/.test(atCeiling.refusal),
        `blank-name refusal: ${atCeiling.refusal.slice(0, 200)}`);
      assert(!/code separator segments pass the level/.test(atCeiling.refusal),
        `the depth guard fired at the ceiling: ${atCeiling.refusal.slice(0, 200)}`);
      assert(codePosts.length === blankNamePosts, `an incomplete draft was sent anyway: ${JSON.stringify(codePosts.slice(blankNamePosts))}`);
      assert(!atCeiling.rows.some((row) => row.codeId === ACCEPTED_CODE), `the incomplete draft created a row: ${JSON.stringify(atCeiling.rows)}`);
      await capture(page, "05a-depth-two-passes-the-guard");

      // Leg B: the same draft with a Name is accepted, and the row is listed only once the read
      // that follows the write returns it (main.ts:5099-5112).
      await page.setInput(`dialog[data-desktop-dialog="${DIALOG}"] [name="name"]`, "Line 4 ceiling value");
      await page.setInput(`dialog[data-desktop-dialog="${DIALOG}"] [name="description"]`, "two levels inside a ceiling of two");
      const postsBeforeAccepted = codePosts.length;
      await pressCodeAction(page, "create");
      // The accepted path paints busy, waits for createCodeDefinition, then re-reads the dictionary
      // before it reports anything (main.ts:5080-5113), so the notice is a two-request round trip.
      // The leg-3 run sampled 1,200 ms after the submit and saw nothing painted yet.
      await page.waitFor(`(() => {
        const d = document.querySelector('dialog[data-desktop-dialog="${DIALOG}"]');
        if (!d) return false;
        if (d.querySelector("[data-code-dictionary-busy]")) return false;
        return Boolean(d.querySelector("[data-code-dictionary-notice]") || d.querySelector("[data-code-dictionary-error]"));
      })()`, "the write reported back", 40000);
      const stored = await dictionaryState(page);
      const posts = codePosts.filter((entry) => entry.body?.includes(ACCEPTED_CODE));
      assert(posts.length === 1, `expected one accepted POST: ${JSON.stringify(codePosts.map((e) => e.body?.slice(0, 40)))}`);
      assert(codePosts.length === postsBeforeAccepted + 1, "the accepted write did not go out");
      assert(/code LINE4OK/i.test(stored.notice), `stored notice: ${stored.notice.slice(0, 200)}`);
      assert(/this one is level 1/.test(stored.hierarchy),
        `the accepted path keeps the draft it stored: ${stored.hierarchy.slice(0, 220)}`);
      assert(/and the Data Limits tab allows 2 levels for this code tree\./.test(stored.hierarchy),
        `the ceiling line after the write: ${stored.hierarchy.slice(0, 260)}`);
      const listed = stored.rows.find((row) => row.codeId === ACCEPTED_CODE);
      assert(listed !== undefined, `the new row is not listed: ${JSON.stringify(stored.rows)}`);
      assert(JSON.stringify(listed.valueIds) === JSON.stringify(["OK"]), `listed value ids: ${JSON.stringify(listed.valueIds)}`);
      assert(/^A\.B( — .*)?$/.test(listed.values[0] ?? ""), `listed cell: ${JSON.stringify(listed.values)}`);
      assert(listed.values.length === 1, `the draft stored more than one value: ${JSON.stringify(listed.values)}`);
      assert(stored.refusal === "" && stored.error === "", `a write should not paint a fault: ${JSON.stringify({ refusal: stored.refusal, error: stored.error })}`);

      // Bypass leg: the same body the app sent, aimed one level deeper.
      const template = JSON.parse(posts[0].body);
      const bypass = await replayCodePost(page, template, {
        codeId: REFUSED_CODE,
        name: "Line 4 bypass control",
        valueId: "DEEP",
        value: "A.B.C",
      });
      assert(bypass.status === 400, `bypass status: ${JSON.stringify(bypass)}`);
      assert(bypass.code === "PROJECT_CODE_LEVEL_LIMIT_REACHED", `bypass code: ${JSON.stringify(bypass)}`);
      assert(JSON.stringify(bypass.details) === JSON.stringify({ kind: "project_code_levels", limit: 2, value: 3 }),
        `bypass details: ${JSON.stringify(bypass.details)}`);
      const afterBypass = await readStoredCodes(page);
      assert(!afterBypass.codes.some((entry) => entry.codeId === REFUSED_CODE),
        "the refused write changed the table");
      const kept = afterBypass.codes.find((entry) => entry.codeId === ACCEPTED_CODE);
      assert(JSON.stringify(kept?.values) === JSON.stringify(["A.B"]), `the accepted row moved: ${JSON.stringify(kept)}`);
      await capture(page, "05-stored-and-server-refused");
      return {
        acceptedValue: "A.B",
        noteBeforeSubmit: stale.hierarchy.slice(0, 150),
        depthTwoNote: atCeiling.hierarchy.slice(0, 200),
        blankNameRefusal: atCeiling.refusal.slice(0, 120),
        blankNamePosts: 0,
        noteAfterAcceptedWrite: stored.hierarchy.slice(0, 150),
        postedPayload: posts[0].body?.slice(0, 240),
        notice: stored.notice.slice(0, 140),
        listedValues: listed.values,
        bypassStatus: bypass.status,
        bypassCode: bypass.code,
        bypassDetails: bypass.details,
        envelopeKeys: bypass.keys,
        tableAfterRefusal: afterBypass.codes.map((entry) => `${entry.codeId}:${entry.values.join(",")}`),
      };
    });

    await scenario("06", "blanking the separator returns every value to one level on both sides, and only the witness's own rows moved", async () => {
      // The window the previous scenarios refused and filled is still modal, and an open dialog
      // covers the rail with its backdrop: the leg-6 probe saw dict.project-codes present, enabled,
      // 34x34 at (1404, 491) and never owning its own press point for six seconds. Close it first so
      // the reopen is a real second visit, which is also what resets draft, notice and refusal
      // (dictionaryReadResult, workspace-code-dictionary.ts:112-123).
      const closed = await closeCodeDictionaryWindow(page);
      assert(closed, "the Project Codes window was not open to close at the start of the last scenario");
      await openAdministration(page);
      await openAdminTab(page, "preferences");
      await page.setInput('[data-administration-page] input[name="admin-code-separator"]', "");
      await sleep(400);
      const blanked = await saveAdminPreferences(page);
      assert(blanked.notices.some((text) => /Preferences saved/i.test(text)), `no saved notice: ${JSON.stringify(blanked.notices)}`);
      const row = await readPreferencesRow(page);
      assert(row.separator === "", `separator after blanking: ${JSON.stringify(row.separator)}`);
      assert(row.dataLimits?.project_code_levels === 2, `the ceiling should survive its own tab: ${JSON.stringify(row.dataLimits)}`);

      const reopened = await openCodeDictionaryWindow(page);
      const state = await dictionaryState(page);
      assert(/No code separator is stored on the General tab of Admin Preferences/.test(state.hierarchy),
        `blank-separator sentence: ${state.hierarchy.slice(0, 240)}`);
      assert(/every value here is one hierarchy level and no code-tree ceiling binds it/.test(state.hierarchy),
        `blank-separator claim: ${state.hierarchy.slice(0, 240)}`);
      assert(/pp\. 44-45/.test(state.hierarchy), `the ceilings keep their own printed pages: ${state.hierarchy.slice(0, 260)}`);
      const listedRow = state.rows.find((row2) => row2.codeId === ACCEPTED_CODE);
      assert(listedRow !== undefined, `the stored row vanished from the reopened window: ${JSON.stringify(state.rows)}`);
      assert(JSON.stringify(listedRow.valueIds) === JSON.stringify(["OK"]), `reopened value ids: ${JSON.stringify(listedRow.valueIds)}`);
      assert(/^A\.B( — .*)?$/.test(listedRow.values[0] ?? ""),
        `the stored value is listed as it is stored: ${JSON.stringify(state.rows)}`);
      await capture(page, "06-blank-separator");

      // The same three-segment value the ceiling refused now reaches level 1, because nothing
      // splits it: p6_general_settings.py:419-436 counts one segment with no separator stored.
      const template = JSON.parse(codePosts.find((entry) => entry.body?.includes(ACCEPTED_CODE)).body);
      const levelOne = await replayCodePost(page, template, {
        codeId: NO_SEPARATOR_CODE,
        name: "Line 4 blank-separator control",
        valueId: "NOSEP",
        value: "X.Y.Z",
      });
      assert(levelOne.status === 200, `an unset separator should bind no ceiling: ${JSON.stringify(levelOne)}`);
      const codes = await readStoredCodes(page);
      const created = codes.codes.find((entry) => entry.codeId === NO_SEPARATOR_CODE);
      assert(JSON.stringify(created?.values) === JSON.stringify(["X.Y.Z"]), `created row: ${JSON.stringify(created)}`);
      assert(codes.codes.some((entry) => entry.codeId === REFUSED_CODE) === false,
        "the refused definition appeared after all");

      const puts = preferenceWrites.filter((entry) => entry.method === "PUT").length;
      const gets = preferenceWrites.filter((entry) => entry.method === "GET").length;
      assert(puts === 3, `expected three preferences writes, saw ${puts}: ${JSON.stringify(preferenceWrites)}`);
      assert(gets >= 4, `the row was read back only ${gets} times`);
      assert(codePosts.length === 3, `expected three code POSTs: ${JSON.stringify(codePosts.map((e) => e.body?.slice(0, 40)))}`);
      assert(codeReads.length >= 2, `the dictionary never re-read the table: ${codeReads.length}`);
      assert(otherWrites.length === 0, `something else was written: ${JSON.stringify(otherWrites)}`);
      assert(sessionWrites.every((entry) => entry.method === "POST" && /\/(open|close)$/.test(entry.url)),
        `unexpected session writes: ${JSON.stringify(sessionWrites)}`);
      assert(sessionWrites.length >= 1, "the workspace never opened the project");
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions)}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors)}`);
      assert(apiFailures.length === 0, `API failures: ${JSON.stringify(apiFailures)}`);
      assert(codeRefusals.length === 1, `the bypass refusal was not the only 400: ${JSON.stringify(codeRefusals)}`);
      await capture(page, "06-table-after-the-witness");
      return {
        separatorAfterBlank: row.separator,
        hierarchyAfterBlank: state.hierarchy.slice(0, 220),
        levelOneStatus: levelOne.status,
        storedCodes: codes.codes.map((entry) => `${entry.codeId}:${entry.values.join(",")}`),
        preferencesPuts: puts,
        preferencesReads: gets,
        codePosts: codePosts.length,
        codeReads: codeReads.length,
        expectedRefusals: codeRefusals.map((entry) => `${entry.status} api/projects/${PROJECT}/p6/codes`),
        otherWrites: 0,
        sessionWrites: sessionWrites.map((entry) => `${entry.method} ${entry.url.replace(/^.*\/api\//, "api/")}`),
        exceptions: 0,
        consoleErrors: 0,
        apiFailures: 0,
        reopenedPresses: reopened.attempts.length,
      };
    });
  } catch (error) {
    threw = error;
  } finally {
    // Release before the write, the way CB-58 pins it: a preview stopped after the artifact is serialised can
    // keep the runner's port while the stamp certifies only the survivors. The release is caught here rather
    // than left to throw, because the artifact is the more valuable half of a red run.
    let releaseFailure = null;
    try {
      if (chrome?.stop) await chrome.stop();
      if (witness?.stop) await witness.stop();
    } catch (error) {
      releaseFailure = error;
    }
    if (report) {
      // A leg that threw never records itself, and stampWitnessReport (witness-boot.mjs:161-177)
      // would then certify the surviving three as `status=passed scenarios=3`. The CI verdict step
      // (.github/workflows/line5-browser-witness.yml:291-305) reads that as GREEN, so an aborted run
      // is recorded as its missing legs failing instead - the contract is six named scenarios.
      for (const id of ["01", "02", "03", "04", "05", "06"]) {
        if (scenarios.some((entry) => entry.id === id)) continue;
        scenarios.push({
          id,
          name: `${id} did not complete`,
          at: new Date().toISOString(),
          status: "failed",
          reason: String(threw?.message ?? threw ?? "the run stopped before this scenario").slice(0, 300),
        });
      }
      report.scenarios = scenarios;
      report.screenshots = screenshots;
      report.apiFailures = apiFailures;
      report.codeRefusals = codeRefusals;
      report.exceptions = exceptions;
      report.consoleErrors = consoleErrors;
      report.preferenceWrites = preferenceWrites;
      report.codeReads = codeReads;
      report.codePosts = codePosts;
      report.sessionWrites = sessionWrites;
      report.otherWrites = otherWrites;
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
    }
    if (releaseFailure) log(`release: ${String(releaseFailure?.message ?? releaseFailure)}`);
  }
  if (threw) {
    log(`FAILED: ${threw?.stack ?? threw}`);
    process.exit(1);
  }
  log(`${report.passed}/${scenarios.length} scenarios passed`);
  process.exit(0);
}

await main();
