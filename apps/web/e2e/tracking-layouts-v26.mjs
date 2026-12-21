#!/usr/bin/env node
/**
 * TRK-002 / TRK-001 — the Tracking Layouts register proven in the real preview.
 *
 * Help v26 words the route as "Choose Enterprise, Tracking, then choose View, Layout, Open"
 * (`docs/reference/help/engineering-v26/pages.txt`, `\f` chunk index 372, whose footer prints
 * "Page 2 of 31"; chapter 8 starts at index 371, so index n carries "Page {n-370} of 31"). The
 * three availability rows this suite shares across are the next page's words — "available to All
 * Users, the Current User, or Another User. If you select Another User, click in the User field,
 * then select the user" (index 373, printed "Page 3 of 31") — and Save As, Export, Import and
 * Delete are on that same page, all of them working inside that one dialog. Until this branch the
 * register served routes with no surface that could call them, which is why TRK-001's lifecycle was
 * recorded BLOCKED_EXTERNAL.
 *
 * This harness drives the mounted window in headless Chrome against the local full-stack
 * preview (demo data only — never a production deployment, and no production setting is
 * consulted or changed) and asserts, in the browser and on the wire at the same time:
 *   S1 the shell reaches the frame from Help's View menu row and the Layout rail, and the
 *      frame carries the shared modal-register scope Help's dense table rules need;
 *   S2 Create writes a row through POST and the register re-reads it from the server;
 *   S3 a column and a timescale persist, Open restores the stored document, and the Revisions
 *      tab lists the append-only history;
 *   S4 "Apply availability" calls POST /share across all three Help rows, and the stored value
 *      and its User field survive a re-open;
 *   S5 Save As retargets the frame onto the copy, and Delete removes it with a revision guard;
 *   S6 Export hands back a cubi-tracking-layout.v1 document carrying no identity fields, and
 *      Import turns that same text into a new layout owned by the importer;
 *   S7 a read-only account opens the register, is told why the verbs are unavailable, and can
 *      still read and export what is shared with it;
 *   S8 the administrator deletes what the witness created and no register call failed.
 *
 * Usage (against an already-running preview, started from this tree):
 *   node preview-full.mjs --port 4299 &
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4299 node e2e/tracking-layouts-v26.mjs
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const projectId = process.env.CUBI_PREVIEW_PROJECT || "preview-rps-01";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "tracking-layouts-v26");
mkdirSync(outDir, { recursive: true });

// The register refuses a reused name (`TRACKING_LAYOUT_NAME_TAKEN`, case-insensitive per project),
// and a witness that crashes mid-run leaves its row behind, so the name carries seconds plus a
// random tail: a rerun a minute later must not collide with the run it is fixing.
const stamp = `${new Date().toISOString().replace(/[-:.TZ]/g, "").slice(0, 14)}-${Math.floor(Math.random() * 900 + 100)}`;
const LAYOUT_NAME = `v26 witness ${stamp}`;
const COPY_NAME = `${LAYOUT_NAME} copy`;
const IMPORTED_NAME = `v26 imported ${stamp}`;
// The preview's read-only persona (preview/storage.py DEMO_USERS). S7 signs in as this account,
// so S4 can prove the "Another User" row shares with an id that really exists.
const VIEWER_USER = "preview-viewer";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiCalls = [];
// The window asks before it destroys anything (`globalThis.confirm`, and Help's printed p.3 delete
// step is "Click Yes" with no undo). In headless Chrome an unanswered dialog freezes the renderer
// -- run 10 died that way on
// S5 -- so the witness accepts the prompt and records it: the deletes below are proven through the
// confirmation, not around it.
const dialogs = [];
const scenarios = [];
const screenshots = [];

const DIALOG = "dialog[data-trkl-dialog]";
const ROUTE_MARK = "/p6/tracking-layouts";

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
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `tracking-layouts-v26/${name}.png`;
  await page.screenshot(file);
  screenshots.push(`${name}.png`);
  return file;
}

/** Register requests the browser actually sent, optionally narrowed by a path suffix. */
function apiRequests(suffix = "", method = "") {
  return apiCalls.filter(
    (entry) =>
      entry.kind === "request" &&
      entry.url.includes(ROUTE_MARK) &&
      (suffix === "" || entry.url.endsWith(suffix)) &&
      (method === "" || entry.method === method),
  );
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
  await sleep(900);
}

/**
 * The window keeps its busy notice up across every request. Waiting for it to clear,
 * instead of napping, is what makes the reads below deterministic on a loaded host.
 */
async function waitIdle(page, timeoutMs = 45000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const busy = await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(DIALOG)});
      if (!dialog) return false;
      return [...dialog.querySelectorAll("[role='status']")].some((node) =>
        (node.textContent || "").includes("Reading the register"));
    })()`);
    if (!busy) return true;
    await sleep(250);
  }
  throw new Error("the register never finished a request");
}

/**
 * Open the register the way the operator does: `via` is "menu" (Help's View > Layout > Open
 * row) or "rail" (the Layout rail button), so both entries are covered by one helper.
 */
async function openRegister(page, via = "menu") {
  const result = await page.evaluate(`(() => {
    if (${JSON.stringify(via)} === "menu") {
      const trigger = [...document.querySelectorAll('[data-desktop-menu="view"]')]
        .find((element) => element.getClientRects().length > 0);
      if (!trigger) return "no View trigger";
      trigger.click();
      const row = [...document.querySelectorAll('[data-desktop-item="view.tracking-layouts"]')]
        .find((element) => element.getClientRects().length > 0);
      if (!row) return "no visible View row";
      if (row.hasAttribute("disabled")) return "View row disabled";
      row.click();
      return "clicked";
    }
    const rail = [...document.querySelectorAll('[data-tool-rail-button][data-tool-command-id="view.tracking-layouts"]')]
      .find((element) => element.getClientRects().length > 0);
    if (!rail) return "no rail button";
    if (rail.hasAttribute("disabled")) return "rail button disabled";
    rail.click();
    return "clicked";
  })()`);
  assert(result === "clicked", `Tracking Layouts ${via} entry: ${result}`);
  await page.waitForSelector(`${DIALOG}[open]`, "tracking layout dialog", 15000);
  // The first render is the loading state; the register's markup only exists once the list
  // read lands, and every assertion below reads that markup.
  await page.waitForSelector(`${DIALOG} [data-trkl-block="new"]`, "tracking layout create row", 20000);
  await waitIdle(page);
}

async function registerState(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return { present: false, open: false, rows: [], actions: {} };
    const text = (selector) => dialog.querySelector(selector)?.textContent?.trim() ?? "";
    const rows = [...dialog.querySelectorAll("[data-trkl-layout]")].map((row) => ({
      id: row.getAttribute("data-trkl-layout"),
      name: row.querySelector("td strong")?.textContent?.trim() ?? "",
      availability: row.children[3]?.textContent?.trim() ?? "",
      revision: Number(row.children[4]?.textContent?.trim() ?? -1),
      owner: row.children[5]?.textContent?.trim() ?? "",
    }));
    const enabled = (selector) => {
      const button = dialog.querySelector(selector);
      return Boolean(button) && !button.disabled;
    };
    const cell = (name) => dialog.querySelector('[data-trkl-cell="' + name + '"]');
    const value = (name) => cell(name)?.value ?? null;
    const identity = dialog.querySelector('[data-trkl-block="identity"]');
    // A read-only account is shown a permanent explanation in the same notice slot, so the state
    // notice is the element that is not that paragraph. Run 14 proved the difference: S7 clicked
    // Open, the register answered with "Opened ...", and the first data-trkl-notice match kept
    // returning the read-only paragraph, which made a successful open look like a missing notice.
    // (No backticks in this comment: it sits inside the page.evaluate template literal.)
    const noticeNode = (root) => [...root.querySelectorAll("[data-trkl-notice]")]
      .find((node) => node.getAttribute("data-trkl-notice") !== "readonly") ?? null;
    return {
      present: true,
      open: Boolean(dialog.open),
      classes: dialog.className,
      dir: dialog.getAttribute("dir") ?? "",
      heading: text(".cp-register-toolbar strong"),
      tab: [...dialog.querySelectorAll("[data-trkl-tab]")].find((tab) => tab.getAttribute("aria-selected") === "true")?.getAttribute("data-trkl-tab") ?? "",
      tabs: [...dialog.querySelectorAll("[data-trkl-tab]")].map((tab) => tab.getAttribute("data-trkl-tab")),
      disabledTabs: [...dialog.querySelectorAll("[data-trkl-tab]")].filter((tab) => tab.disabled).map((tab) => tab.getAttribute("data-trkl-tab")),
      notice: noticeNode(dialog)?.textContent?.trim() ?? "",
      noticeKind: noticeNode(dialog)?.getAttribute("data-trkl-notice") ?? "",
      readonlyNotice: text('[data-trkl-notice="readonly"]'),
      rows,
      emptyMessage: text(".cp-calendar-empty"),
      name: value("name"),
      identityText: identity?.textContent?.trim() ?? "",
      availability: dialog.querySelector('[data-trkl-cell="available-to"]:checked')?.value ?? null,
      availabilityLabels: [...dialog.querySelectorAll('[data-trkl-cell="available-to"]')].map((radio) => ({
        value: radio.value,
        label: radio.closest("label")?.textContent?.trim() ?? "",
        disabled: radio.disabled,
      })),
      topColumnCells: [...dialog.querySelectorAll('[data-trkl-pane="top"] td:nth-child(2)')].map((node) => node.textContent?.trim() ?? ""),
      timeMajor: value("time-major"),
      visibilityExpand: value("visibility-expand"),
      groupStandard: value("group-standard"),
      addColumnOptions: [...dialog.querySelectorAll('[data-trkl-cell="add-column-top"] option')].map((option) => option.value).filter(Boolean),
      importText: value("import-text"),
      importDisabled: Boolean(cell("import-text")?.disabled),
      revisionRows: [...dialog.querySelectorAll("tr[data-trkl-revision]")].map((row) => Number(row.getAttribute("data-trkl-revision"))),
      actions: {
        create: enabled('[data-trkl-action="create"]'),
        save: enabled('[data-trkl-action="save"]'),
        saveAs: enabled('[data-trkl-action="save-as"]'),
        share: enabled('[data-trkl-action="share"]'),
        deleteCurrent: enabled('[data-trkl-action="delete-current"]'),
        exportCurrent: enabled('[data-trkl-action="export-current"]'),
        import: enabled('[data-trkl-action="import"]'),
        reload: enabled('[data-trkl-action="reload"]'),
      },
      writeControlsPresent: Boolean(dialog.querySelector('[data-trkl-action="save"]')),
    };
  })()`);
}

/** Drive a control the way the browser would: set the value, then fire both events. */
async function setCell(page, cell, value) {
  const done = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(DIALOG)} + ' [data-trkl-cell="${cell}"]');
    if (!input || input.disabled) return false;
    input.value = ${JSON.stringify(String(value))};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(done, `cell ${cell} is missing or disabled`);
  await waitIdle(page);
}

async function pickAvailability(page, value) {
  const done = await page.evaluate(`(() => {
    const radio = document.querySelector(${JSON.stringify(DIALOG)} + ' [data-trkl-cell="available-to"][value="${value}"]');
    if (!radio || radio.disabled) return false;
    radio.checked = true;
    radio.dispatchEvent(new Event("input", { bubbles: true }));
    radio.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(done, `availability ${value} is missing or disabled`);
  await waitIdle(page);
}

/** Click a control inside the frame by its full selector, e.g. [data-trkl-action="save"]. */
async function click(page, innerSelector) {
  const done = await page.evaluate(`(() => {
    const button = document.querySelector(${JSON.stringify(DIALOG)} + ' ${innerSelector}');
    if (!button) return "missing";
    if (button.disabled) return "disabled";
    button.click();
    return "clicked";
  })()`);
  assert(done === "clicked", `${innerSelector}: ${done}`);
  await waitIdle(page);
}

async function switchTab(page, tab) {
  await click(page, `[data-trkl-tab="${tab}"]`);
}

async function clickRow(page, action, layoutId) {
  await click(page, `[data-trkl-layout="${layoutId}"] [data-trkl-action="${action}"]`);
}

async function rowNamed(page, name) {
  const state = await registerState(page);
  return state.rows.find((row) => row.name === name) ?? null;
}

async function waitForRow(page, name, timeoutMs = 25000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const row = await rowNamed(page, name);
    if (row) return row;
    await sleep(400);
  }
  const seen = (await registerState(page)).rows.map((row) => row.name);
  throw new Error(`row "${name}" never appeared (list: ${seen.join(" | ")})`);
}

async function waitForRowsGone(page, name, timeoutMs = 25000) {
  const deadline = Date.now() + timeoutMs;
  let rows = (await registerState(page)).rows;
  while (Date.now() < deadline) {
    rows = (await registerState(page)).rows;
    if (!rows.some((row) => row.name === name)) return rows;
    await sleep(400);
  }
  throw new Error(`row "${name}" never disappeared`);
}

async function waitForNotice(page, substring, timeoutMs = 25000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const state = await registerState(page);
    if (state.notice.includes(substring)) return state.notice;
    await sleep(400);
  }
  throw new Error(`notice "${substring}" never appeared (last: "${(await registerState(page)).notice}")`);
}

/** Wait until the frame is really gone; a request still in flight can re-render it. */
async function closeRegister(page) {
  for (let attempt = 0; attempt < 40; attempt += 1) {
    const state = await registerState(page);
    if (!state.present || !state.open) return true;
    await page.evaluate(`(() => {
      const dialog = document.querySelector(${JSON.stringify(DIALOG)});
      const button = dialog?.querySelector('[data-trkl-action="close-dialog"]');
      if (button) button.click(); else dialog?.close();
    })()`);
    await sleep(200);
  }
  return false;
}

/** Read the register straight from the API, so a UI claim is checked against storage. */
async function serverList(page) {
  const result = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/tracking-layouts`)}, {
      credentials: "same-origin",
      headers: { accept: "application/json" },
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
  assert(result.status === 200, `direct register read returned ${result.status}`);
  return result.body?.layouts ?? [];
}

/**
 * The stored document for one layout, read straight from the register.
 *
 * `as_entry()` (tracking_layout.py) is deliberately the row form: `layout_id`, `name`, `kind`,
 * `available_to`, `revision`, `owner`, `created_by`. `shared_user_id` only exists in the full
 * document, so a claim about who a layout was shared with has to be checked against `GET /{id}`.
 */
async function serverDocument(page, layoutId) {
  const result = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/tracking-layouts/`)} + ${JSON.stringify(layoutId)}, {
      credentials: "same-origin",
      headers: { accept: "application/json" },
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
  assert(result.status === 200, `direct layout document read returned ${result.status}`);
  return result.body?.layout ?? null;
}

/** The stored history straight from the register, newest first, as the route returns it. */
async function serverRevisions(page, layoutId) {
  const result = await page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(`/api/projects/${projectId}/p6/tracking-layouts/`)} + ${JSON.stringify(layoutId)} + "/revisions", {
      credentials: "same-origin",
      headers: { accept: "application/json" },
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
  assert(result.status === 200, `direct revisions read returned ${result.status}`);
  return (result.body?.revisions ?? []).map((item) => item.revision);
}

async function loginAs(page, role) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  // The preview hands an already-signed-in browser a session page instead of the persona cards, which is
  // exactly where run 13 died: S6 leaves the browser signed in as admin, so S7's switch to the read-only
  // persona found no card to click. Sign out first when the cards are not there, the way the sibling
  // suites switch persona (e2e/activity-multi-select-v26.mjs:93).
  const hasPersonas = await page.evaluate('Boolean(document.querySelector("form.persona"))');
  if (!hasPersonas) {
    const logoutStatus = await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
      { awaitPromise: true },
    );
    assert([0, 200, 302, 303].includes(logoutStatus), `unexpected sign-out status ${logoutStatus}`);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form.persona", "persona cards after sign-out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('form.persona button[name="role"][value="${role}"]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${role} persona card is missing`);
  await page.waitForSelector(`[data-project-id="${projectId}"]`, `${role} project selection`, 25000);
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 40000);
  await sleep(1200);
}

async function main() {
  /* CI runs this harness with CUBI_PREVIEW_URL unset and never starts a server of its own, so the
     target has to be resolved through the shared boot helper: attach when the environment names a
     preview, otherwise boot a managed one on a free port with its own temp database. */
  const witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);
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
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (url.includes(ROUTE_MARK)) {
      apiCalls.push({ kind: "request", method: params.request.method, url: url.replace(baseUrl, ""), at: Date.now() });
    }
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes(ROUTE_MARK)) {
      apiCalls.push({ kind: "response", status: params.response.status, url: url.replace(baseUrl, ""), at: Date.now() });
    }
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });
  page.cdp.on("Page.javascriptDialogOpening", async (params) => {
    dialogs.push(params.message ?? "confirm");
    await page.cdp.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => undefined);
  });

  const report = {
    contract: "p6-tracking-layout.v1",
    exchangeFormat: "cubi-tracking-layout.v1",
    baseUrl,
    projectId,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    apiCalls,
    dialogs,
  };

  function writeReport() {
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "tracking-layouts-v26.json"), JSON.stringify(report, null, 2));
  }

  const created = { layoutId: null, copyId: null, importedId: null };
  let exitCode = 0;

  try {
    await loginAs(page, "admin");
    // The assertions read the English catalogue; a shared preview profile can keep another
    // locale from an earlier run.
    await setLanguage(page, "en");

    await scenario("S1", "Help's View > Layout > Open row and the Layout rail both reach the register", async () => {
      await openRegister(page, "menu");
      const state = await registerState(page);
      assert(state.open, "the frame did not open modally");
      assert(state.classes.includes("cp-modal-register"), `frame lacks the shared modal scope: ${state.classes}`);
      assert(state.classes.includes("cp-desktop-dialog"), `frame lacks the dialog chrome: ${state.classes}`);
      assert(state.dir === "ltr", `frame direction is ${state.dir}`);
      assert(state.heading === "Tracking Layouts", `heading is ${state.heading}`);
      assert(state.tabs.join(",") === "open,design,revisions", `tabs are ${state.tabs.join(",")}`);
      assert(state.tab === "open", `entry tab is ${state.tab}`);
      assert(state.disabledTabs.join(",") === "design,revisions", `tabs enabled with nothing open: ${state.disabledTabs.join(",")}`);
      assert(apiRequests().length > 0, "opening the register performed no read");
      assert(state.actions.create === false, "New must start disabled with no name typed");
      await capture(page, "s1-register-open");
      assert(await closeRegister(page), "the frame did not close");

      await openRegister(page, "rail");
      const rail = await registerState(page);
      assert(rail.open, "the rail entry did not open the frame");
      assert(rail.name === null, "the design tab is reachable before a layout is open");
      await closeRegister(page);
      return { heading: state.heading, tabs: state.tabs, reads: apiRequests().length };
    });

    await scenario("S2", "Create writes the layout through POST and the server lists it back", async () => {
      await openRegister(page, "rail");
      await setCell(page, "new-name", LAYOUT_NAME);
      await click(page, '[data-trkl-action="create"]');
      const notice = await waitForNotice(page, "Created");
      assert(notice.includes(LAYOUT_NAME), `notice does not name the layout: ${notice}`);
      const state = await registerState(page);
      assert(state.tab === "design", `create must land on the Layout tab, saw ${state.tab}`);
      assert(state.name === LAYOUT_NAME, `draft name is ${state.name}`);
      const posts = apiRequests("", "POST");
      assert(posts.length === 1, `expected one POST, saw ${posts.length}`);
      const stored = (await serverList(page)).find((item) => item.name === LAYOUT_NAME);
      assert(stored, "the created layout is absent from the server's own list");
      created.layoutId = stored.layout_id;
      // The register's own default, from the contract tuple both sides mirror: a new layout
      // belongs to its author until someone shares it (Help p.3 offers the three rows).
      assert(stored.available_to === "current-user", `default availability is ${stored.available_to}`);
      assert((await registerState(page)).availability === "current-user", "the frame did not read back its default");
      // The list only renders on the Open tab; the frame is on Layout because create must land
      // there. Read the row where it is drawn, then go back to the draft for S3.
      await switchTab(page, "open");
      const uiRow = await waitForRow(page, LAYOUT_NAME);
      assert(uiRow.id === created.layoutId, `the UI row names ${uiRow.id}, not ${created.layoutId}`);
      assert(uiRow.revision === stored.revision, `UI revision ${uiRow.revision} vs server ${stored.revision}`);
      await switchTab(page, "design");
      await capture(page, "s2-created");
      return { layoutId: created.layoutId, revision: stored.revision, availability: stored.available_to, notice };
    });

    await scenario("S3", "A column and the timescale persist, Open restores them, and Revisions records the writes", async () => {
      const before = await registerState(page);
      const candidate = before.addColumnOptions[0];
      assert(candidate, "the add-column picker offered no registry field");
      await setCell(page, "add-column-top", candidate);
      await click(page, '[data-trkl-action="column-add"][data-trkl-pane="top"]');
      const increments = await page.evaluate(`(() => {
        const select = document.querySelector(${JSON.stringify(DIALOG)} + ' [data-trkl-cell="time-major"]');
        return select ? [...select.options].map((option) => option.value) : [];
      })()`);
      assert(increments.length > 1, "the timescale picker is empty");
      const wanted = increments.includes("week") ? "week" : increments[1];
      await setCell(page, "time-major", wanted);
      await click(page, '[data-trkl-action="save"]');
      const savedNotice = await waitForNotice(page, "Layout saved as revision");
      const editing = await registerState(page);
      assert(editing.topColumnCells.includes(candidate), `added column is missing: ${editing.topColumnCells.join(",")}`);
      assert(editing.timeMajor === wanted, `timescale major is ${editing.timeMajor}`);

      // Re-open from the register list: the document must come back from the server, not memory.
      await switchTab(page, "open");
      await clickRow(page, "open", created.layoutId);
      const openedNotice = await waitForNotice(page, "Opened");
      const reopened = await registerState(page);
      assert(reopened.tab === "design", `open did not switch to the Layout tab (${reopened.tab})`);
      assert(reopened.name === LAYOUT_NAME, `reopened name is ${reopened.name}`);
      assert(reopened.topColumnCells.includes(candidate), "the stored column did not survive the round trip");
      assert(reopened.timeMajor === wanted, "the stored timescale did not survive the round trip");
      assert(/Revision \d+/.test(reopened.identityText), `identity block omits the revision: ${reopened.identityText}`);
      await capture(page, "s3-reopened");

      // The tab renders its loading state first, so the history is polled rather than read once.
      await switchTab(page, "revisions");
      let revisions = await registerState(page);
      for (let waited = 0; waited < 20000 && revisions.revisionRows.length < 2; waited += 400) {
        await sleep(400);
        revisions = await registerState(page);
      }
      const history = await serverRevisions(page, created.layoutId);
      assert(history.length >= 2, `the register itself holds ${history.length} revisions: ${history.join(",")}`);
      assert(
        revisions.revisionRows.join(",") === history.join(","),
        `the tab renders ${revisions.revisionRows.join(",")}, the register stores ${history.join(",")}`,
      );
      await capture(page, "s3-revisions");
      await switchTab(page, "design");
      return {
        column: candidate,
        timeMajor: wanted,
        savedNotice,
        openedNotice,
        revisionRows: revisions.revisionRows,
        serverRevisions: history,
        identityText: reopened.identityText.match(/Revision \d+/)?.[0] ?? "",
      };
    });

    await scenario("S4", "Apply availability calls POST /share across Help's three rows", async () => {
      // The share is checked twice on purpose: the list row (`as_entry`) proves the audience moved
      // where the operator sees it, and the full document (`as_document`) proves the named user was
      // stored, because `as_entry()` carries no `shared_user_id` by design.
      const choices = (await registerState(page)).availabilityLabels;
      // Help p.3 names the three rows; the frame renders them in the contract's tuple order.
      assert(
        choices.map((choice) => choice.value).join(",") === "current-user,all-users,another-user",
        `availability rows are ${choices.map((choice) => choice.value).join(",")}`,
      );
      assert(choices.every((choice) => !choice.disabled), "availability must be editable for a writer");
      // The frame is told which account is signed in, so "Current User" names it instead of
      // leaving the operator to guess which row means them.
      const currentRow = choices.find((choice) => choice.value === "current-user");
      assert(/Current User \(\S/.test(currentRow.label), `the Current User row is generic: ${currentRow.label}`);

      // Share to everyone.
      await pickAvailability(page, "all-users");
      assert((await registerState(page)).availability === "all-users", "the radio did not move the draft");
      await click(page, '[data-trkl-action="share"]');
      const allNotice = await waitForNotice(page, "Availability is now All Users");
      assert(apiRequests("/share", "POST").length === 1, "the first share never reached the wire as POST /share");
      assert(
        (await serverList(page)).find((item) => item.layout_id === created.layoutId)?.available_to === "all-users",
        "the server did not store all-users",
      );

      // Help: "If you select Another User, click in the User field, then select the user." The
      // directory behind that field is `/api/projects/<id>/administration/users`, which the preview
      // serves empty for this project (`{"users": []}`), so the window degrades to its documented
      // id field. Either shape has to store what the operator named, which is what the assertions
      // below check; the picker branch is proven in workspace-tracking-layouts.test.ts.
      await pickAvailability(page, "another-user");
      const userControl = await page.evaluate(`(() => {
        const control = document.querySelector(${JSON.stringify(DIALOG)} + ' [data-trkl-cell="shared-user"]');
        return control ? { tag: control.tagName, disabled: control.disabled, options: [...(control.options ?? [])].map((option) => option.value) } : null;
      })()`);
      assert(userControl, "the User field is missing once Another User is chosen");
      assert(!userControl.disabled, "the User field must be editable for a writer");
      assert(["INPUT", "SELECT"].includes(userControl.tag), `the User field is a ${userControl.tag}`);
      if (userControl.tag === "SELECT") {
        assert(userControl.options.includes(VIEWER_USER), `the directory omits ${VIEWER_USER}`);
      } else {
        const degraded = await registerState(page);
        assert(
          degraded.identityText.includes("user directory was not readable"),
          "the id fallback renders without saying why",
        );
      }
      await setCell(page, "shared-user", VIEWER_USER);
      await click(page, '[data-trkl-action="share"]');
      const otherNotice = await waitForNotice(page, "Availability is now Another User");
      const storedRow = (await serverList(page)).find((item) => item.layout_id === created.layoutId);
      const shared = await serverDocument(page, created.layoutId);
      assert(storedRow?.available_to === "another-user", `the list row says ${storedRow?.available_to}`);
      assert(shared?.available_to === "another-user", `the document says ${shared?.available_to}`);
      assert(shared?.shared_user_id === VIEWER_USER, `the server shared with ${shared?.shared_user_id}`);
      assert(apiRequests("/share", "POST").length === 2, "the second share never reached the wire");
      await capture(page, "s4-another-user");

      // Re-open the document from the register list: the frame must read the stored availability
      // and user off the server rather than keep the radio the browser last rendered.
      await switchTab(page, "open");
      await clickRow(page, "open", created.layoutId);
      await waitForNotice(page, "Opened");
      const reopened = await registerState(page);
      assert(reopened.availability === "another-user", "reopening reads back a different availability");
      assert(reopened.name === LAYOUT_NAME, "reopening loaded a different document");
      assert(
        (await page.evaluate(`(() => document.querySelector(${JSON.stringify(DIALOG)} + ' [data-trkl-cell="shared-user"]')?.value ?? null)()`)) === VIEWER_USER,
        "reopening lost the stored User field",
      );

      // Restrict it to the author, then share it to All Users again: that is the state S6 exports
      // and S7 reads as a second account, so the walk ends where the register's default is not.
      await pickAvailability(page, "current-user");
      await click(page, '[data-trkl-action="share"]');
      await waitForNotice(page, "Availability is now Current User");
      assert(
        (await serverList(page)).find((item) => item.layout_id === created.layoutId)?.available_to === "current-user",
        "the server did not store current-user",
      );
      await pickAvailability(page, "all-users");
      await click(page, '[data-trkl-action="share"]');
      await waitForNotice(page, "Availability is now All Users");
      assert(apiRequests("/share", "POST").length === 4, "a share never reached the wire");
      await capture(page, "s4-availability");
      return {
        shares: apiRequests("/share", "POST").length,
        allNotice,
        otherNotice,
        currentRowLabel: currentRow.label,
        storedSharedUser: shared.shared_user_id,
        userField: userControl,
      };
    });

    await scenario("S5", "Save As edits the copy, and Delete removes it with its revision guard", async () => {
      await click(page, '[data-trkl-action="save-as"]');
      const notice = await waitForNotice(page, "Saved as");
      assert(notice.includes("copy"), `save-as notice is ${notice}`);
      const editing = await registerState(page);
      assert(editing.name === COPY_NAME, `the frame edits ${editing.name}, not the copy`);
      assert(apiRequests("", "POST").length >= 2, "Save As never POSTed a new document");

      await switchTab(page, "open");
      const copyRow = await waitForRow(page, COPY_NAME);
      created.copyId = copyRow.id;
      assert(created.copyId !== created.layoutId, "the copy reused the original id");
      assert(copyRow.revision === 0, `copy revision is ${copyRow.revision}`);
      const rowsBefore = (await registerState(page)).rows.length;
      const originalRow = (await registerState(page)).rows.find((row) => row.id === created.layoutId);
      assert(originalRow, "Save As lost the original from the list");
      await clickRow(page, "delete", created.copyId);
      await waitForNotice(page, "Layout deleted");
      assert(dialogs.length >= 1, "the delete reached the register without a confirmation prompt");
      assert(
        dialogs.some((message) => message.includes(COPY_NAME)),
        `the prompt did not name the layout it was about to destroy: ${dialogs.join(" | ")}`,
      );
      const rowsAfter = await waitForRowsGone(page, COPY_NAME);
      assert(rowsAfter.length === rowsBefore - 1, `list went ${rowsBefore} -> ${rowsAfter.length}`);
      const deletes = apiRequests("", "DELETE");
      assert(deletes.length >= 1, "no DELETE reached the register");
      assert(
        deletes.some((entry) => entry.url.includes(`/${created.copyId}`)),
        `DELETE did not name the copy: ${deletes.map((entry) => entry.url).join(", ")}`,
      );
      assert(!(await serverList(page)).some((item) => item.layout_id === created.copyId), "the server still lists the deleted copy");
      await clickRow(page, "open", created.layoutId);
      await waitForNotice(page, "Opened");
      await capture(page, "s5-copy-deleted");
      return { copyId: created.copyId, rowsBefore, rowsAfter: rowsAfter.length, deletes: deletes.length };
    });

    await scenario("S6", "Export yields a cubi-tracking-layout.v1 document that Import turns into a layout", async () => {
      await click(page, '[data-trkl-action="export-current"]');
      await waitForNotice(page, "Exported the layout document");
      // The pasted-document field belongs to the Open tab's import block; the export fills it
      // from the design tab, so the text is read where it is rendered.
      await switchTab(page, "open");
      const state = await registerState(page);
      const exchange = JSON.parse(state.importText);
      assert(exchange.format === "cubi-tracking-layout.v1", `export format is ${exchange.format}`);
      assert(exchange.name === LAYOUT_NAME, `export name is ${exchange.name}`);
      // `to_exchange_document` (src/construction_pm/tracking_layout.py:771) is `{format, name,
      // layout}`: the panes live under `layout`, which is the shape the server's own reader
      // (`layout_from_exchange_document`) requires. Asserting them at the envelope was the harness
      // guessing, not the contract.
      const doc = exchange.layout ?? {};
      assert(Array.isArray(doc.top?.columns) && doc.top.columns.length >= 1, "export lost the top pane columns");
      assert(doc.timescale?.major, "export lost the timescale");
      assert(doc.available_to === "all-users", `export carried ${doc.available_to}`);
      // Portability, stated the way the server states it: no tenant, project, owner or timestamp
      // crosses the file boundary in either the envelope or the document. The document's own
      // identity pair is carried and then re-assigned -- the import assertions below prove the
      // register gave the new layout a fresh id at revision 0.
      for (const key of ["tenant_id", "project_id", "owner_user_id", "created_by", "created_at", "updated_at", "updated_by"]) {
        assert(!(key in exchange) && !(key in doc), `the portable document leaked identity field ${key}`);
      }

      // The portable text is the import input: no id, no revision, only the document.
      exchange.name = IMPORTED_NAME;
      await page.evaluate(`(() => {
        const area = document.querySelector(${JSON.stringify(DIALOG)} + ' [data-trkl-cell="import-text"]');
        area.value = ${JSON.stringify(JSON.stringify(exchange, null, 2))};
        area.dispatchEvent(new Event("input", { bubbles: true }));
        area.dispatchEvent(new Event("change", { bubbles: true }));
        return true;
      })()`);
      await waitIdle(page);
      await click(page, '[data-trkl-action="import"]');
      const notice = await waitForNotice(page, "Imported");
      // The import selects the layout it created, so the frame is on the Design tab; the register's
      // rows are only rendered on Open (run 12 read an empty list here and blamed the register).
      await switchTab(page, "open");
      const importedRow = await waitForRow(page, IMPORTED_NAME);
      created.importedId = importedRow.id;
      assert(apiRequests("/import", "POST").length === 1, "no POST /import reached the register");
      assert(notice.includes("owned by you"), `import notice is ${notice}`);
      const stored = (await serverList(page)).find((item) => item.layout_id === created.importedId);
      assert(stored?.available_to === "all-users", `imported availability is ${stored?.available_to}`);
      await capture(page, "s6-imported");
      return {
        format: exchange.format,
        exportedKeys: Object.keys(exchange).sort(),
        importedId: created.importedId,
        topColumns: doc.top.columns.length,
        notice,
      };
    });

    await scenario("S7", "A read-only account opens the register, is told why, and can still read and export", async () => {
      await closeRegister(page);
      await loginAs(page, "viewer");
      await setLanguage(page, "en");
      await openRegister(page, "rail");
      const state = await registerState(page);
      assert(state.readonlyNotice.length > 0, "the register gives a read-only account no explanation");
      assert(state.actions.reload, "Refresh must stay available: reading is not a write");
      assert(!state.actions.create, "New must be disabled for a read-only account");
      assert(state.importDisabled, "the import field must be disabled for a read-only account");
      const sharedLayout = state.rows.find((row) => row.id === created.layoutId) ?? null;
      assert(sharedLayout, `the shared layout is not visible to a read-only account (${state.rows.map((row) => row.name).join(", ")})`);
      assert(sharedLayout.availability.includes("All Users"), `availability cell reads ${sharedLayout.availability}`);
      await clickRow(page, "open", created.layoutId);
      await waitForNotice(page, "Opened");
      const opened = await registerState(page);
      assert(opened.name === LAYOUT_NAME, `read-only open shows ${opened.name}`);
      assert(!opened.writeControlsPresent, "Save/Save As/Apply availability must not be offered to a read-only account");
      assert(!opened.actions.deleteCurrent, "Delete must be disabled for a read-only account");
      assert(opened.actions.exportCurrent, "Export must stay available for a read-only account");
      assert(opened.availabilityLabels.every((choice) => choice.disabled), "availability must not be editable");
      await click(page, '[data-trkl-action="export-current"]');
      await waitForNotice(page, "Exported the layout document");
      await capture(page, "s7-read-only");
      assert(await closeRegister(page), "the read-only frame did not close");
      return { rows: state.rows.length, notice: state.readonlyNotice, availability: sharedLayout.availability };
    });

    await scenario("S8", "The administrator deletes what the witness created and no register call failed", async () => {
      await loginAs(page, "admin");
      await setLanguage(page, "en");
      await openRegister(page, "rail");
      for (const id of [created.importedId, created.layoutId]) {
        if (!id) continue;
        const present = (await registerState(page)).rows.some((row) => row.id === id);
        if (!present) continue;
        await clickRow(page, "delete", id);
        await waitForNotice(page, "Layout deleted");
      }
      const ids = (await serverList(page)).map((item) => item.layout_id);
      assert(!ids.includes(created.layoutId), "the witness layout survived cleanup");
      assert(!ids.includes(created.importedId), "the imported layout survived cleanup");
      await closeRegister(page);
      const responses = apiCalls.filter((entry) => entry.kind === "response");
      const bad = responses.filter((entry) => entry.status >= 400);
      assert(bad.length === 0, `register calls failed: ${JSON.stringify(bad.slice(0, 5))}`);
      return {
        deleted: [created.importedId, created.layoutId].filter(Boolean),
        registerReads: responses.length,
        methods: apiCalls.filter((entry) => entry.kind === "request").reduce((acc, entry) => {
          acc[entry.method] = (acc[entry.method] ?? 0) + 1;
          return acc;
        }, {}),
      };
    });

    assert(exceptions.length === 0, `page exceptions: ${exceptions.slice(0, 3).join(" | ")}`);
    assert(consoleErrors.length === 0, `console errors: ${consoleErrors.slice(0, 3).join(" | ")}`);
    assert(apiFailures.length === 0, `API 5xx: ${JSON.stringify(apiFailures.slice(0, 3))}`);
    report.counts = {
      scenarios: scenarios.length,
      passed: scenarios.filter((entry) => entry.status === "pass").length,
      apiCalls: apiCalls.length,
      exceptions: exceptions.length,
      consoleErrors: consoleErrors.length,
      apiFailures: apiFailures.length,
    };
    writeReport();
    log(`\nOK ${report.counts.passed}/${report.counts.scenarios} scenarios, ${report.counts.apiCalls} register calls`);
    log(`Artifacts: ${outDir}`);
  } catch (error) {
    writeReport();
    log(`\nFAILED ${String(error && error.stack ? error.stack : error)}`);
    log(`Artifacts: ${outDir}`);
    try {
      await capture(page, "failure");
    } catch {
      /* the failure screenshot is best-effort */
    }
    exitCode = 1;
  } finally {
    if (witness) await witness.stop();
    await chrome.stop().catch(() => {});
  }
  process.exit(exitCode);
}

main().catch((error) => {
  log(`FATAL ${String(error && error.stack ? error.stack : error)}`);
  process.exit(1);
});
