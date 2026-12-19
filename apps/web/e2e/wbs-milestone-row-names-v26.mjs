#!/usr/bin/env node
/**
 * CB-28: the WBS milestone editor names its controls per row, witnessed on the served build.
 *
 * Help v26 gives the weighted-milestones table one row per milestone and one Save for the whole list
 * (docs/reference/help/engineering-v26/pages.txt, the WBS milestone procedure), so the editor's rows are
 * the product's data, not a convenience grid. The defect class comes from CB-22's fix log: five controls
 * that share one `name` inside one <form> are not five fields to a browser that puts a form back after a
 * reload - it matches by name, so every row comes back holding one remembered value. On the served build
 * that was reproduced three times out of three before this fix: a node holding two distinct milestones
 * re-rendered after F5 as two identical rows, and the only thing standing between that grid and a
 * duplicated write was the client's duplicate-ID refusal.
 *
 * This harness therefore never asserts that the markup looks right. It types through real CDP input (a
 * native mouse focus, Backspace clears, insertText, Tab out), reloads the document the way a user does,
 * and scores what the live rows hold against what the server holds. Persistence claims are read back over
 * HTTP from the route the client wrote.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/wbs-milestone-row-names-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it in the teardown, because the CI witness job builds and
 *   serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a preview you already serve;
 *   then nothing is booted and nothing is stopped.
 */
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-13";
const outPrefix = "wbs-milestone-row-names-v26";
const outDir = join(artifactsDir, outPrefix);
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });
const evidenceDir = join(
  dirname(fileURLToPath(import.meta.url)), "..", "..", "..",
  "docs", "workspace", "evidence", `line5-milestone-row-names-v26-${evidenceDate}`,
);

const PROJECT = "preview-rps-01";
const NODE = process.env.CUBI_PROBE_NODE || "WBS-RPS-ROOT";
const WBS_PATH = `/api/projects/${PROJECT}/p6/wbs`;
const MILESTONE_FRAGMENT = `/p6/wbs/${NODE}/milestones`;
const PANEL = `.cp-wbs-window [data-wbs-detail-panel="milestones"]`;

// Same reason as CB-22: the preview serves the bundle, not the TypeScript, so a stale bundle is the one
// way this file could report green about code that no longer exists.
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

const scenarios = [];
const checks = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const writes = [];
const reloadRounds = [];
let cleanup = null;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function check(id, name, condition, detail = {}) {
  checks.push({ id, name, ok: Boolean(condition), detail });
  if (condition) log(`  PASS ${id} ${name}`);
  else {
    // The stamped verdict reads the scenario list and nothing else, so a check that disagrees with
    // Help has to appear there; otherwise the artifact says passed over a run that exits red.
    scenarios.push({ id, name, status: "fail", at: new Date().toISOString(), details: detail,
      error: `check failed: ${JSON.stringify(detail)}` });
    log(`  FAIL ${id} ${name} ${JSON.stringify(detail)}`);
  }
}

async function scenario(id, title, body) {
  log(`\n[${id}] ${title}`);
  const started = Date.now();
  const firstCheck = checks.length;
  try {
    const details = (await body()) ?? {};
    // A scenario is only "pass" when every check it recorded passed. Before this, a body could record a
    // FAIL and the scenario line still printed PASS, which is exactly the kind of claim this file exists
    // to make honest.
    const own = checks.slice(firstCheck);
    const failed = own.filter((entry) => !entry.ok).map((entry) => entry.id);
    if (failed.length) {
      scenarios.push({ id, name: title, status: "fail", at: new Date().toISOString(), durationMs: Date.now() - started, failedChecks: failed, details });
      log(`  FAIL ${id} (${failed.join(", ")})`);
      return details;
    }
    scenarios.push({ id, name: title, status: "pass", at: new Date().toISOString(), durationMs: Date.now() - started, details });
    log(`  PASS ${id}`);
    return details;
  } catch (error) {
    scenarios.push({ id, name: title, status: "fail", at: new Date().toISOString(), durationMs: Date.now() - started, error: String(error?.message ?? error) });
    throw error;
  }
}

async function capture(page, name) {
  const file = `${outPrefix}/${name}.png`;
  await page.screenshot(file);
  mkdirSync(evidenceDir, { recursive: true });
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

const rowSelector = (n, role) => `${PANEL} tbody tr[data-wbs-milestone-row]:nth-of-type(${n}) [data-milestone-field="${role}"]`;

/** Live grid plus the form's own field-name inventory: the fact the defect class turns on. */
const readGrid = (page) => page.evaluate(`(() => {
  const panel = document.querySelector(${JSON.stringify(PANEL)});
  if (!panel) return { mounted: false };
  const form = panel.querySelector("[data-wbs-milestones-form]");
  const rows = [...panel.querySelectorAll("[data-wbs-milestone-row]")].map((row, index) => ({
    n: index + 1,
    token: row.dataset.milestoneToken ?? null,
    ordinal: row.querySelector("[data-milestone-ordinal]")?.textContent?.trim() ?? null,
    id: row.querySelector('[data-milestone-field="id"]')?.value ?? null,
    name: row.querySelector('[data-milestone-field="name"]')?.value ?? null,
    weight: row.querySelector('[data-milestone-field="weight"]')?.value ?? null,
    completed: row.querySelector('[data-milestone-field="completed"]')?.checked ?? null,
  }));
  const named = [...(form?.querySelectorAll("[name]") ?? [])].map((el) => el.getAttribute("name"));
  return {
    mounted: true,
    rows,
    names: named,
    distinctNames: new Set(named).size,
    roleFields: [...(form?.querySelectorAll("[data-milestone-field]") ?? [])].map((el) => el.getAttribute("data-milestone-field")),
    revision: form?.dataset.wbsRevision ?? null,
    forNode: form?.dataset.wbsMilestonesForm ?? null,
    total: panel.querySelector("[data-wbs-milestone-total]")?.textContent?.trim() ?? null,
    rollup: panel.querySelector("[data-wbs-milestone-rollup]")?.textContent?.trim() ?? null,
    error: panel.querySelector("[data-wbs-milestone-error]")?.textContent?.trim() ?? "",
  };
})()`);

async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json", "Idempotency-Key": "cb28-" + Math.random().toString(36).slice(2) },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
}

async function stored(page) {
  const response = await api(page, "GET", `${WBS_PATH}/${NODE}`);
  assert(response.status === 200, `GET ${WBS_PATH}/${NODE} returned ${response.status}`);
  return (response.body?.milestones ?? []).map((item, index) => ({
    n: index + 1,
    id: item.milestone_id,
    name: item.name,
    weight: String(item.weight),
    completed: Boolean(item.completed),
    revision: item.record_revision ?? response.body?.wbs?.record_revision ?? null,
  }));
}

/** Real editing only: native mouse focus, select-all, a real Backspace, CDP insertText, Tab out. */
// Every read is the target field's own value and every keystroke is preceded by a check that the target is
// still the focused node. The panel re-renders rows after a weight change and after a save, and a caret that
// was in a node the render replaced reports `activeElement.value === undefined` - which is a lost focus, not
// an unclearable field, and the harness has to say which.
const isFocused = (page, selector) => page.evaluate(`(() => document.activeElement === document.querySelector(${JSON.stringify(selector)}))()`);

const valueOf = (page, selector) => page.evaluate(`(() => {
  const box = document.querySelector(${JSON.stringify(selector)});
  return box ? box.value : null;
})()`);

async function focusField(page, selector, tries = 4) {
  for (let attempt = 1; attempt <= tries; attempt += 1) {
    await page.realClick(selector);
    if (await isFocused(page, selector)) return attempt;
    await sleep(260);
  }
  throw new Error(`ASSERTION_FAILED: focus never landed on ${selector}`);
}

async function typeInto(page, selector, text) {
  await focusField(page, selector);
  // The click can land the caret mid-text, and Backspace then only eats the head of it. Select first,
  // delete with a real key, and only then type - the field is cleared the way a user clears it.
  await page.evaluate("(() => document.activeElement?.select?.())()");
  for (let guard = 0; guard < 60; guard += 1) {
    if ((await valueOf(page, selector)) === "") break;
    if (!(await isFocused(page, selector))) {
      await focusField(page, selector);
      await page.evaluate("(() => document.activeElement?.select?.())()");
    }
    await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Backspace", code: "Backspace", windowsVirtualKeyCode: 8 });
    await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Backspace", code: "Backspace", windowsVirtualKeyCode: 8 });
  }
  const cleared = await valueOf(page, selector);
  if (cleared !== "") {
    throw new Error(`ASSERTION_FAILED: field at ${selector} could not be cleared, still holds ${JSON.stringify(cleared)}`);
  }
  if (text) {
    // insertText goes to whatever holds the caret, so the caret is confirmed here rather than assumed from
    // the click three keystrokes ago.
    if (!(await isFocused(page, selector))) await focusField(page, selector);
    await page.cdp.send("Input.insertText", { text });
  }
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyDown", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 });
  await sleep(220);
  return valueOf(page, selector);
}

/** The Completed column is a checkbox, so the harness clicks it when it disagrees - both directions. */
// `page.evaluate` serialises whatever the expression *is*, so an uncalled arrow comes back as `{}` rather
// than throwing. The reader is one function so both reads in this helper hold the same shape.
const readCompleted = (page, index) => page.evaluate(`(() => {
  const row = document.querySelectorAll(${JSON.stringify(`${PANEL} tbody tr[data-wbs-milestone-row]`)})[${index}];
  const box = row?.querySelector('[data-milestone-field="completed"]');
  return box ? box.checked : null;
})()`);

async function setCompleted(page, index, want) {
  const row = index + 1;
  const is = await readCompleted(page, index);
  assert(is !== null, `no completed box on row ${row}`);
  if (is === Boolean(want)) return { clicked: false, before: is, after: is };
  let after = is;
  for (let attempt = 1; attempt <= 3 && after !== Boolean(want); attempt += 1) {
    await page.realClick(rowSelector(row, "completed"));
    await sleep(200);
    after = await readCompleted(page, index);
    if (after !== Boolean(want)) await sleep(260);
  }
  assert(after === Boolean(want), `row ${row} checkbox click did not take: ${is} -> ${after}`);
  return { clicked: true, before: is, after };
}

/**
 * A Save ends in `refreshWorkspaceAfterWbsMutation` (apps/web/src/main.ts:5874), which re-renders the panel
 * from the server's records. Text typed while that refresh is in flight is overwritten by it: measured on
 * S7, where row 1 went back to its stored name and weight while its typed ID happened to match the record.
 * So the grid is edited only after it stops changing, and every typed value is read back from its own row
 * before the next field is touched.
 */
async function stableGrid(page, label) {
  const shape = (grid) => JSON.stringify(grid.rows.map((row) => [row.token, row.id, row.name, row.weight, row.completed]));
  let previous = await readGrid(page);
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    await sleep(450);
    const current = await readGrid(page);
    if (shape(current) === shape(previous)) return current;
    previous = current;
  }
  throw new Error(`ASSERTION_FAILED: the milestone grid kept re-rendering during ${label}`);
}

async function typeIntoRow(page, index, role, text) {
  const row = index + 1;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    await typeInto(page, rowSelector(row, role), text);
    const held = await valueOf(page, rowSelector(row, role));
    if (held === text) return { attempt, held };
    if (attempt === 3) throw new Error(`ASSERTION_FAILED: row ${row} ${role} holds ${JSON.stringify(held)} after three typed edits, wanted ${JSON.stringify(text)}`);
    await sleep(400);
  }
  return { attempt: 0, held: null };
}

const clickPanel = (page, selector) => page.evaluate(`(() => {
  const button = document.querySelector(${JSON.stringify(`${PANEL} ${selector}`)});
  if (!button) return false;
  button.click();
  return true;
})()`);

async function saveGrid(page) {
  const before = writes.length;
  await page.evaluate(`(() => { document.querySelector('${PANEL} [data-wbs-milestones-form]').requestSubmit(); })()`);
  await sleep(1500);
  return writes.slice(before).map((entry) => ({ ...entry, scenario: currentScenario }));
}

let currentScenario = "setup";

async function openMilestones(page) {
  await page.evaluate(`(() => { document.querySelector("[data-context-menu-portal]")?.remove(); })()`);
  const navigated = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="wbs"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(navigated, "WBS navigation button is missing after the reload");
  await page.waitForSelector(".cp-wbs-window [data-wbs-table]", "WBS table", 25000);
  await page.evaluate(`(() => {
    const node = document.querySelector('.cp-wbs-window .cp-wbs-row[data-wbs-id=${JSON.stringify(NODE)}] .cp-wbs-node');
    if (!node) throw new Error("WBS row for ${NODE} is missing");
    node.click();
  })()`);
  await page.waitFor(`document.querySelector('.cp-wbs-window [data-wbs-detail-panel="general"]')?.textContent?.includes(${JSON.stringify(NODE)}) === true`, `${NODE} details`, 20000);
  await page.evaluate(`(() => { document.querySelector('.cp-wbs-window [data-wbs-detail-tab="milestones"]').click(); })()`);
  await page.waitFor(`document.querySelector(${JSON.stringify(PANEL)})?.hidden === false`, "milestones panel", 15000);
  await sleep(400);
}

/** Back to the shell after a document reload, which can land on the launcher while its cards load. */
async function reenterShell(page) {
  await page.waitFor(
    `Boolean(document.querySelector('[data-menu="wbs"]') || document.querySelector('[data-project-id=${JSON.stringify(PROJECT)}'))`,
    "shell or launcher after reload",
    40000,
  );
  const card = await page.evaluate(`(() => {
    const element = document.querySelector('[data-project-id=${JSON.stringify(PROJECT)}]');
    if (!element || document.querySelector('[data-menu="wbs"]')) return false;
    element.click();
    return true;
  })()`);
  if (card) await page.waitForSelector('#cp-activity-grid tbody tr[data-activity-id]', "activity rows after re-entry", 40000);
  await sleep(900);
  return { usedProjectCard: card };
}

/** Fill the live grid from a list and save it, through the same input path a user has. */
async function setGrid(page, items) {
  const grid = await readGrid(page);
  for (let index = grid.rows.length; index < items.length; index += 1) {
    assert(await clickPanel(page, "[data-wbs-milestone-add]"), "add-milestone button is missing");
    await sleep(220);
  }
  const after = await readGrid(page);
  for (let index = after.rows.length - 1; index >= items.length; index -= 1) {
    await page.evaluate(`(() => {
      const rows = document.querySelectorAll('${PANEL} tbody tr[data-wbs-milestone-row]');
      rows[${index}]?.querySelector("[data-wbs-milestone-remove]")?.click();
    })()`);
    await sleep(220);
  }
  for (let index = 0; index < items.length; index += 1) {
    const item = items[index];
    await typeIntoRow(page, index, "id", item.id);
    await typeIntoRow(page, index, "name", item.name);
    await typeIntoRow(page, index, "weight", String(item.weight));
    await setCompleted(page, index, item.completed);
  }
  const posted = await saveGrid(page);
  const gridAfter = await stableGrid(page, "seed");
  assert(gridAfter.rows.length === items.length, `the grid holds ${gridAfter.rows.length} rows, wanted ${items.length}`);
  assert(gridAfter.rows.every((row, index) => row.id === items[index].id && row.name === items[index].name),
    `the grid drifted back off the seeded values: ${JSON.stringify(gridAfter.rows.map((row) => [row.id, row.name]))}`);
  return { posted, grid: gridAfter };
}

async function verifyServedBundles(page) {
  const served = [];
  for (const entry of bundleFiles) {
    let servedSha = null;
    try {
      const response = await fetch(`${baseUrl}/dist/web/src/${entry.name}`);
      if (response.ok) servedSha = createHash("sha256").update(new Uint8Array(await response.arrayBuffer())).digest("hex");
    } catch {
      servedSha = null;
    }
    served.push({ name: entry.name, diskSha256: entry.sha256, servedSha256: servedSha, matchesDisk: servedSha === entry.sha256 });
  }
  const drifted = served.filter((entry) => !entry.matchesDisk);
  if (drifted.length) throw new Error(`SERVED_BUNDLE_NOT_CHECKOUT: ${drifted.map((entry) => entry.name).join(", ")}`);
  return served;
}

const sameRows = (left, right) =>
  left.length === right.length && left.every((row, index) => {
    const other = right[index];
    return row.id === other.id && row.name === other.name && String(row.weight) === String(other.weight)
      && Boolean(row.completed) === Boolean(other.completed);
  });

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health).slice(0, 120)}`);
  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  const served = await verifyServedBundles(page);

  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const url = params.request?.url ?? "";
    if (url.includes("/api/") && params.request.method !== "GET") {
      let ids = null;
      try {
        const payload = JSON.parse(params.request.postData ?? "{}");
        ids = Array.isArray(payload?.milestones) ? payload.milestones.map((item) => item.milestone_id ?? item.id ?? null) : null;
      } catch {
        ids = null;
      }
      writes.push({ method: params.request.method, url: url.replace(baseUrl, ""), at: new Date().toISOString(), scenario: currentScenario, postedIds: ids });
    }
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 400) {
      apiFailures.push({ status: params.response.status, url: url.replace(baseUrl, ""), scenario: currentScenario });
    }
  });
  page.cdp.on("Page.javascriptDialogOpening", (params) => {
    page.cdp.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => undefined);
  });

  const report = {
    contract: "cubi-wbs-milestone-row-names.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    project: PROJECT,
    wbsNode: NODE,
    bundle: { fingerprint: bundleFingerprint, files: bundleFiles, served },
    scenarios,
    checks,
    screenshots,
    reloadRounds,
    writes,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  function writeReport() {
    report.checks = checks;
    report.scenarios = scenarios;
    report.writes = writes;
    report.reloadRounds = reloadRounds;
    report.cleanup = cleanup;
    report.passed = checks.filter((entry) => entry.ok).length;
    report.failed = checks.filter((entry) => !entry.ok).length;
    report.scenarioPass = scenarios.filter((entry) => entry.status === "pass").length;
    report.scenarioFail = scenarios.filter((entry) => entry.status === "fail").length;
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "wbs-milestone-row-names-v26.json"), JSON.stringify(report, null, 2));
    // Same shape as the WBS-002 evidence: the committed contract is what the renderer turns into
    // summary.md, so the run has to leave it beside the screenshots it captured.
    mkdirSync(evidenceDir, { recursive: true });
    writeFileSync(join(evidenceDir, "contract.json"), `${JSON.stringify(report, null, 2)}\n`);
  }

  try {
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    if (!(await page.evaluate('Boolean(document.querySelector(".persona"))'))) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const clicked = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Project administrator"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(clicked, "Project administrator login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 40000);
    await sleep(1200);
    await page.evaluate(`(() => {
      const select = document.querySelector("[data-workspace-language]");
      if (!select) return;
      select.value = "en";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
    await sleep(800);
    await openMilestones(page);

    // A grid whose rows already carry the same values cannot show a collapse, so the run starts from a
    // list with three different ids, names and weights and restores whatever it found afterwards.
    const original = await stored(page);
    report.startState = { stored: original };
    const SEED = [
      { id: "CB28-A", name: "Design freeze", weight: 3, completed: true },
      { id: "CB28-B", name: "Long-span delivery", weight: 5, completed: false },
      { id: "CB28-C", name: "Handover to operations", weight: 2, completed: false },
    ];
    currentScenario = "setup";
    const seeded = await setGrid(page, SEED);
    report.seed = { posted: seeded.posted, grid: seeded.grid, storedAfter: await stored(page) };

    currentScenario = "S1";
    await scenario("S1", "the grid renders one row per stored milestone, each control named for its row", async () => {
      const record = await stored(page);
      const grid = await readGrid(page);
      check(
        "s1-rows-match-record",
        "every row holds its own stored milestone, in order",
        sameRows(grid.rows, record) && grid.rows.length === 3,
        { grid: grid.rows, record },
      );
      check(
        "s1-names-unique",
        "no two controls inside the milestone form share a name",
        grid.names.length === grid.distinctNames && grid.names.length === 12,
        { names: grid.names, distinct: grid.distinctNames },
      );
      check(
        "s1-role-fields",
        "each row exposes the four roles the readers select by",
        grid.roleFields.join(",") === ["id", "name", "weight", "completed", "id", "name", "weight", "completed", "id", "name", "weight", "completed"].join(","),
        { roleFields: grid.roleFields },
      );
      check("s1-form-identity", "the form belongs to the node it claims", grid.forNode === NODE, { forNode: grid.forNode, revision: grid.revision });
      await capture(page, "s1-grid");
      return { rows: grid.rows, names: grid.names, total: grid.total, rollup: grid.rollup, revision: grid.revision };
    });

    currentScenario = "S2";
    await scenario("S2", "typing into one row changes that row alone, and the roll-up follows the live grid", async () => {
      const before = await stableGrid(page, "S2");
      await typeIntoRow(page, 0, "name", "Edited first only");
      const after = await readGrid(page);
      check(
        "s2-single-row-edit",
        "row 1 holds the typed text and rows 2-3 are byte-identical to before",
        after.rows[0].name === "Edited first only"
          && after.rows[1].name === before.rows[1].name && after.rows[1].id === before.rows[1].id && after.rows[1].weight === before.rows[1].weight
          && after.rows[2].name === before.rows[2].name && after.rows[2].id === before.rows[2].id && after.rows[2].weight === before.rows[2].weight,
        { before: before.rows, after: after.rows },
      );
      check("s2-no-unsubmitted-write", "editing the grid sent no write", writes.length === 0 || writes.every((entry) => entry.scenario === "setup"), { writes: writes.length });
      await typeIntoRow(page, 0, "weight", "11");
      const typed = await readGrid(page);
      check(
        "s2-rollup-follows",
        "the total the panel prints is the sum of the weights the rows hold",
        typed.total === String(Math.round(typed.rows.reduce((sum, row) => sum + Number(row.weight), 0) * 100) / 100),
        { total: typed.total, weights: typed.rows.map((row) => row.weight), rollup: typed.rollup },
      );
      return { before: before.rows, after: typed.rows, total: typed.total, rollup: typed.rollup };
    });

    currentScenario = "S3";
    await scenario("S3", "Add appends a blank row rather than a copy of a row the user typed in", async () => {
      const before = await readGrid(page);
      assert(await clickPanel(page, "[data-wbs-milestone-add]"), "add-milestone button is missing");
      await sleep(400);
      const after = await readGrid(page);
      const added = after.rows[after.rows.length - 1];
      check("s3-row-count", "one Add adds exactly one row", after.rows.length === before.rows.length + 1, { before: before.rows.length, after: after.rows.length });
      check(
        "s3-new-row-blank",
        "the new row arrives empty with the product's default weight, not holding a typed row's values",
        added.id === "" && added.name === "" && added.weight === "1" && added.completed === false,
        { added, typedRows: before.rows.map((row) => ({ id: row.id, name: row.name, weight: row.weight })) },
      );
      check(
        "s3-new-name-unused",
        "the new row names its controls with a token no live row uses",
        after.rows.slice(0, -1).every((row) => row.token !== added.token),
        { tokens: after.rows.map((row) => row.token) },
      );
      check("s3-ordinal", "the ordinal column counts the new row", added.ordinal === String(after.rows.length), { ordinals: after.rows.map((row) => row.ordinal) });
      await capture(page, "s3-after-add");
      return { rows: after.rows, names: after.names, distinctNames: after.distinctNames };
    });

    currentScenario = "S4";
    await scenario("S4", "Remove renumbers the column and never frees a name for a later row to inherit", async () => {
      const withBlank = await readGrid(page);
      const highestBefore = Math.max(...withBlank.rows.map((row) => Number(row.token)));
      await page.evaluate(`(() => {
        document.querySelector('${PANEL} tbody tr[data-wbs-milestone-row]:nth-of-type(1) [data-wbs-milestone-remove]').click();
      })()`);
      await sleep(400);
      const cut = await readGrid(page);
      check(
        "s4-ordinals-contiguous",
        "after removing the first row the ordinals read 1, 2, 3 instead of the old counts",
        cut.rows.map((row) => row.ordinal).join(",") === cut.rows.map((_, index) => String(index + 1)).join(","),
        { ordinals: cut.rows.map((row) => row.ordinal), ids: cut.rows.map((row) => row.id) },
      );
      assert(await clickPanel(page, "[data-wbs-milestone-add]"), "add-milestone button is missing");
      await sleep(400);
      const again = await readGrid(page);
      const newest = again.rows[again.rows.length - 1];
      check(
        "s4-token-monotonic",
        "the row added after a removal gets a token higher than every token the form has used",
        Number(newest.token) > highestBefore,
        { highestBefore, newest: newest.token, tokens: again.rows.map((row) => row.token) },
      );
      check(
        "s4-names-still-unique",
        "the form still holds no repeated name after add and remove",
        again.names.length === again.distinctNames,
        { names: again.names, distinct: again.distinctNames },
      );
      return { ordinals: cut.rows.map((row) => row.ordinal), tokens: again.rows.map((row) => row.token), names: again.names };
    });

    currentScenario = "S5";
    await scenario("S5", "a browser reload re-renders each row from its own stored record (the CB-22 class, three rounds)", async () => {
      const record = await stored(page);
      assert(record.length >= 3, `the witness node holds ${record.length} milestones; three are needed to tell a collapse from a coincidence`);
      const collapsedRounds = [];
      for (let round = 1; round <= 3; round += 1) {
        await page.reload(".cp-wbs-window [data-wbs-table]", `reload round ${round}`);
        const reentered = await reenterShell(page);
        await openMilestones(page);
        const grid = await readGrid(page);
        const distinct = new Set(grid.rows.map((row) => row.id)).size;
        reloadRounds.push({
          round,
          reentered,
          server: record.map((item) => ({ id: item.id, name: item.name, weight: item.weight })),
          dom: grid.rows.map((row) => ({ id: row.id, name: row.name, weight: row.weight, token: row.token })),
          distinctDomIds: distinct,
          rowCount: grid.rows.length,
          matchesRecord: sameRows(grid.rows, record),
          namesUnique: grid.names.length === grid.distinctNames,
        });
        if (grid.rows.length > 1 && distinct !== grid.rows.length) collapsedRounds.push(round);
        log(`  round ${round}: ${distinct} distinct ids over ${grid.rows.length} rows, matchesRecord=${sameRows(grid.rows, record)}`);
        if (round === 1) await capture(page, "s5-after-reload");
      }
      check(
        "s5-no-reload-collapse",
        "after every reload each row holds its own milestone - no row carries another row's values",
        collapsedRounds.length === 0 && reloadRounds.every((entry) => entry.matchesRecord && entry.namesUnique),
        { collapsedRounds, rounds: reloadRounds.map((entry) => ({ round: entry.round, distinctDomIds: entry.distinctDomIds, rowCount: entry.rowCount })) },
      );
      check(
        "s5-typed-edit-not-resurrected",
        "the reload shows the stored list rather than the grid the user had left unsaved",
        reloadRounds.every((entry) => entry.dom.every((row) => !/Edited first only/.test(row.name ?? ""))),
        { lastRound: reloadRounds[reloadRounds.length - 1]?.dom },
      );
      return { rounds: reloadRounds, collapsedRounds };
    });

    currentScenario = "S6";
    await scenario("S6", "saving the grid straight after a reload writes the rows it showed, one record each", async () => {
      const recordBefore = await stored(page);
      const gridBefore = await readGrid(page);
      assert(sameRows(gridBefore.rows, recordBefore), `the grid did not match the record before the save: ${JSON.stringify(gridBefore.rows)}`);
      const posted = await saveGrid(page);
      const recordAfter = await stored(page);
      check("s6-one-write", "one Save is one accepted milestone write", posted.length === 1 && posted[0].method !== "GET", { posted });
      check(
        "s6-ids-survive",
        "the stored list still holds one distinct milestone per row - the reload did not seed a duplicate",
        new Set(recordAfter.map((item) => item.id)).size === recordAfter.length && recordAfter.length === recordBefore.length,
        { before: recordBefore.map((item) => item.id), after: recordAfter.map((item) => item.id) },
      );
      check(
        "s6-payload-equals-grid",
        "what the server holds after the save is what the rows showed before it",
        sameRows(recordAfter.map((item) => ({ ...item, weight: String(item.weight) })), gridBefore.rows),
        { grid: gridBefore.rows, record: recordAfter },
      );
      check("s6-no-refusal", "the editor raised no duplicate-ID refusal", gridBefore.error === "" && apiFailures.every((entry) => entry.scenario !== "S6"), { error: gridBefore.error, failures: apiFailures.filter((entry) => entry.scenario === "S6") });
      return { posted, before: recordBefore, after: recordAfter };
    });

    currentScenario = "S7";
    await scenario("S7", "per-row edits reach the server per row, in both directions", async () => {
      const wanted = [
        { id: "CB28-A", name: "Design freeze moved", weight: 4, completed: false },
        { id: "CB28-D", name: "Third-party test", weight: 6, completed: true },
        { id: "CB28-C", name: "Handover to operations", weight: 2, completed: false },
      ];
      const before = await stableGrid(page, "S7");
      const typedCells = [];
      for (let index = 0; index < before.rows.length; index += 1) {
        typedCells.push(await typeIntoRow(page, index, "id", wanted[index].id));
        typedCells.push(await typeIntoRow(page, index, "name", wanted[index].name));
        typedCells.push(await typeIntoRow(page, index, "weight", String(wanted[index].weight)));
        await setCompleted(page, index, wanted[index].completed);
      }
      const typed = await readGrid(page);
      const posted = await saveGrid(page);
      const record = await stored(page);
      check(
        "s7-grid-holds-own-values",
        "each row kept the value typed into it and no other row",
        typed.rows.every((row, index) => row.id === wanted[index].id && row.name === wanted[index].name
          && String(row.weight) === String(wanted[index].weight) && Boolean(row.completed) === wanted[index].completed),
        { typed: typed.rows.map((row) => ({ id: row.id, name: row.name, weight: row.weight })) },
      );
      check(
        "s7-server-per-row",
        "the stored records are the rows, in order, with their own weights",
        sameRows(record, wanted.map((item) => ({ ...item, weight: String(item.weight) }))),
        { record, wanted },
      );
      check("s7-posted-payload", "the write the page issued carried three distinct ids", posted.length === 1 && new Set(posted[0].postedIds ?? []).size === 3, { posted });
      await capture(page, "s7-per-row");
      return { typed: typed.rows, record, posted, typedCells };
    });

    currentScenario = "S8";
    await scenario("S8", "a Persian grid keeps the same per-row identity", async () => {
      await page.evaluate(`(() => {
        const select = document.querySelector("[data-workspace-language]");
        if (!select) return;
        select.value = "fa";
        select.dispatchEvent(new Event("change", { bubbles: true }));
      })()`);
      await page.waitFor(`document.documentElement.lang === "fa"`, "fa language", 15000);
      await sleep(900);
      await openMilestones(page);
      const record = await stored(page);
      const grid = await readGrid(page);
      check(
        "s8-fa-rows-match-record",
        "the right-to-left render holds each milestone in its own row",
        sameRows(grid.rows, record) && grid.names.length === grid.distinctNames,
        { rows: grid.rows, names: grid.names, distinct: grid.distinctNames },
      );
      await capture(page, "s8-fa-grid");
      return { rows: grid.rows, names: grid.names, dir: await page.evaluate('document.documentElement.dir') };
    });
  } catch (error) {
    report.error = String(error?.message ?? error);
    // The crash has to reach the list the verdict is computed from, or an aborted run writes a
    // passing artifact: this catch sits in main while the stamp lives in writeReport, which is why
    // the same-shape rule from batch 8 could not see it.
    scenarios.push({ id: "wbs-milestone-row-names-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: String(error && error.message ? error.message : error) });
    log(`\nFAILED: ${report.error}`);
  } finally {
    // The preview is this harness's own process and temp database, and CI will not clean them up.
    // Released before the stamp and the write, so a hung server cannot hold the job open.
    if (witness) await witness.stop();
    currentScenario = "cleanup";
    try {
      const original = report.startState?.stored ?? [];
      await openMilestones(page);
      if (original.length) {
        await setGrid(page, original.map((item) => ({ id: item.id, name: item.name, weight: Number(item.weight), completed: item.completed })));
      } else {
        const grid = await readGrid(page);
        for (let index = grid.rows.length - 1; index >= 0; index -= 1) {
          await page.evaluate(`(() => {
            const rows = document.querySelectorAll('${PANEL} tbody tr[data-wbs-milestone-row]');
            rows[${index}]?.querySelector("[data-wbs-milestone-remove]")?.click();
          })()`);
          await sleep(200);
        }
        await saveGrid(page);
      }
      cleanup = { restoredTo: await stored(page), wanted: original.map((item) => item.id) };
      log(`cleanup: ${JSON.stringify(cleanup.restoredTo.map((item) => item.id))}`);
    } catch (error) {
      cleanup = { error: String(error?.message ?? error) };
      log(`cleanup FAILED: ${cleanup.error}`);
    }
    report.finishedAt = new Date().toISOString();
    writeReport();
    await chrome.cdp.send("Browser.close").catch(() => undefined);
  }

  const failed = checks.filter((entry) => !entry.ok);
  log(`\n${checks.length - failed.length} of ${checks.length} CB-28 checks passed, ${report.error ? "run errored: " + report.error : "run clean"}`);
  if (failed.length || report.error) process.exitCode = 1;
  writeReport();
  log(`artifact: ${join(outDir, "wbs-milestone-row-names-v26.json")}`);
}

main().catch((error) => {
  log(`UNHANDLED: ${error?.stack ?? error}`);
  process.exitCode = 1;
});
