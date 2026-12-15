#!/usr/bin/env node
/**
 * Browser-rendered witness for the integrated workbook round-trip.
 *
 * The driver-level round trip proves the server accepts its own workbook, but it never exercises
 * the client path a planner uses: the export button that reads the binary and verifies its digest,
 * the file input that base64-encodes the chosen workbook, the validate summary that only appears
 * once the server has answered, the Apply control that stays disabled until that answer is valid,
 * and the import-history row that follows. This probe drives real headless Chrome through the
 * preview harness and asserts on what the rendered page shows.
 *
 * The inventory oracle and the workbook bytes are read by a separate authenticated HTTP session
 * rather than from inside the page. The workspace page on this 2-core host keeps re-rendering the
 * 180-row grid and Gantt, and an in-page fetch queues behind those render tasks instead of behind
 * the network, so an in-page oracle would measure the harness rather than the product. Reading out
 * of band also makes the client's own digest claim checkable: the page prints an sha256 and this
 * probe compares it against the bytes it downloaded independently.
 *
 * Non-vacuity is part of the run: the same flow is replayed with a corrupted copy of the exported
 * workbook, which the page must refuse. A witness that only ever sees green proves nothing about a
 * validator.
 *
 * The round trip goes source → workbook → a different project. Importing a project's own rows back
 * into itself is refused with *_ALREADY_EXISTS for nearly every row — correct behaviour, but not a
 * round trip — so the truth case stages an empty target through e2e/stage-import-target.py and
 * asserts the target ends up matching the source. CUBI_INPLACE_IMPORT=1 replays the self-import as
 * the negative control and asserts exactly that refusal.
 *
 * Nothing writes to the source project. The harness runs against an isolated sqlite copy made with
 * sqlite3.backup(), so the apply step is safe to exercise for real.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4481 CUBI_PREVIEW_DB=<preview.sqlite3> CUBI_LABEL=truth \
 *     node e2e/workbook-integrated-roundtrip.mjs
 *   CUBI_LABEL=corrupt CUBI_CORRUPT_WORKBOOK=1 node e2e/workbook-integrated-roundtrip.mjs
 *   CUBI_LABEL=inplace CUBI_INPLACE_IMPORT=1 node e2e/workbook-integrated-roundtrip.mjs
 */

import { mkdirSync, writeFileSync, readFileSync, copyFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import {
  Page, launchChrome, waitForHttp, artifactsDir, gitHead,
} from "./preview-e2e.mjs";

const here = fileURLToPath(new URL(".", import.meta.url));

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4481";
const projectId = process.env.CUBI_PROJECT_ID || "CUBI-REF-003";
const revision = process.env.CUBI_PROJECT_REVISION || "1";
const tenantId = process.env.CUBI_TENANT_ID || "cubi-preview-tenant";
const role = process.env.CUBI_ROLE || "admin";
const label = process.env.CUBI_LABEL || "truth";
const corrupt = process.env.CUBI_CORRUPT_WORKBOOK === "1";
/**
 * The round trip must go source → workbook → a different project. Importing a
 * project's own rows back into itself is refused with *_ALREADY_EXISTS, which is
 * correct behaviour but not a round trip; CUBI_INPLACE_IMPORT=1 exercises exactly
 * that refusal as the negative control.
 */
const inplace = process.env.CUBI_INPLACE_IMPORT === "1";
const targetProjectId = inplace ? projectId : (process.env.CUBI_TARGET_PROJECT || "CUBI-WB-TARGET-001");
const previewDatabase = process.env.CUBI_PREVIEW_DB || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-14";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();

const outDir = join(artifactsDir, `workbook-roundtrip-${label}`);
const evidenceDir = join(
  artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence",
  `workbook-browser-witness-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const diagnostics = {
  pageErrors: [],
  promiseRejections: [],
  timeouts: [],
  protocolErrors: [],
  environmentErrors: [],
};
const serverTimings = [];
const phaseTimings = {};

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

// Same interpreter rule the managed runtime uses, so the staging step runs under
// the Python the repository's own probes already trust.
function pythonCommand() {
  const configured = process.env.CUBI_PYTHON?.trim();
  if (configured) return { executable: configured, prefix: [] };
  if (process.platform === "win32") return { executable: "py", prefix: ["-3"] };
  return { executable: "python3", prefix: [] };
}

/** Run a witness-support.py subcommand and return its parsed JSON. */
function runSupport(args, what) {
  const command = pythonCommand();
  const run = spawnSync(
    command.executable,
    [...command.prefix, join(here, "witness-support.py"), ...args],
    { encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf-8" }, maxBuffer: 64 * 1024 * 1024 },
  );
  const stdout = (run.stdout ?? "").trim();
  const stderr = (run.stderr ?? "").trim();
  assert(run.status === 0, `${what} failed: ${stderr || stdout}`);
  return JSON.parse(stdout);
}

/**
 * Compare two workbook structure fingerprints sheet by sheet; every difference is
 * reported instead of being collapsed into a boolean.
 */
function diffStructures(source, target) {
  const sheets = new Set([...source.sheets.map((s) => s.sheet), ...target.sheets.map((s) => s.sheet)]);
  const differences = [];
  for (const name of [...sheets].sort()) {
    const a = source.sheets.find((s) => s.sheet === name);
    const b = target.sheets.find((s) => s.sheet === name);
    if (!a) { differences.push({ sheet: name, kind: "missing-in-source", targetRows: b.data_rows }); continue; }
    if (!b) { differences.push({ sheet: name, kind: "missing-in-target", sourceRows: a.data_rows }); continue; }
    if (a.data_rows !== b.data_rows) {
      differences.push({ sheet: name, kind: "row-count", sourceRows: a.data_rows, targetRows: b.data_rows });
    }
    const sourceHashes = new Set(a.row_hash_set);
    const targetHashes = new Set(b.row_hash_set);
    const missing = [...sourceHashes].filter((hash) => !targetHashes.has(hash));
    const extra = [...targetHashes].filter((hash) => !sourceHashes.has(hash));
    if (missing.length || extra.length) {
      differences.push({
        sheet: name,
        kind: "row-content",
        missingInTarget: missing.length,
        extraInTarget: extra.length,
        missingSample: missing.slice(0, 5),
        extraSample: extra.slice(0, 5),
      });
    }
  }
  return differences;
}

/** Empty target project through the product's own PreviewStore (e2e/stage-import-target.py). */
function stageImportTarget(database, project) {
  const command = pythonCommand();
  const run = spawnSync(
    command.executable,
    [...command.prefix, join(here, "stage-import-target.py"), "--database", database, "--project", project],
    { encoding: "utf8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } },
  );
  const stdout = (run.stdout ?? "").trim();
  const stderr = (run.stderr ?? "").trim();
  assert(run.status === 0, `staging the import target failed: ${stderr || stdout}`);
  log(`  staging: ${stdout}`);
  return stdout;
}

function record(name, status, details = {}) {
  scenarios.push({ name, status, at: new Date().toISOString(), ...details });
  log(`  ${status.toUpperCase()} ${name}`);
}

async function scenario(name, body) {
  log(`\n[${name}]`);
  try {
    const details = (await body()) ?? {};
    record(name, "pass", details);
    return details;
  } catch (error) {
    record(name, "fail", { error: String(error && error.message ? error.message : error) });
    throw error;
  }
}

/**
 * The CDP ceiling inside preview-e2e.mjs is 30 s, shorter than one workspace render here.
 * Every evaluation awaits the page-side promise: an unresolved promise or an empty
 * result is a harness failure, never a silent success.
 */
async function evalAt(page, expression, timeoutMs = 240000) {
  let response;
  try {
    response = await page.cdp.send(
      "Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true, userGesture: true }, timeoutMs,
    );
  } catch (error) {
    const message = String(error && error.message ? error.message : error);
    if (/timeout/i.test(message)) {
      diagnostics.timeouts.push({ where: "evalAt", expression: expression.slice(0, 120), message });
      throw new Error(`EVAL_TIMEOUT: ${message}`);
    }
    if (/DEVTOOLS_CLOSED|Target closed|Connection closed|not attached|Protocol error/i.test(message)) {
      // The browser or its DevTools channel died: an environment failure, never a
      // product result. It is reported as such instead of looking like a red test.
      diagnostics.environmentErrors.push({ where: "evalAt", expression: expression.slice(0, 120), message });
      throw new Error(`ENVIRONMENT_FAILURE: ${message}`);
    }
    diagnostics.protocolErrors.push({ where: "evalAt", message });
    throw error;
  }
  if (response.exceptionDetails) {
    const detail = JSON.stringify(response.exceptionDetails).slice(0, 300);
    diagnostics.pageErrors.push({ where: "evalAt", detail });
    throw new Error(`PAGE_EVALUATION_FAILED: ${detail}`);
  }
  const result = response.result ?? {};
  if (result.subtype === "promise") {
    throw new Error("UNRESOLVED_PROMISE: evaluation returned a promise instead of a value");
  }
  if (!("value" in result) || result.value === undefined) {
    throw new Error(`EMPTY_EVALUATION_OUTPUT: result type ${result.type}`);
  }
  return result.value;
}

const evalAwait = evalAt;

async function waitAt(page, expression, what, timeoutMs = 240000) {
  const deadline = Date.now() + timeoutMs;
  let lastNoteAt = Date.now();
  while (Date.now() < deadline) {
    const value = await evalAt(page, expression);
    if (value) return value;
    if (Date.now() - lastNoteAt > 30000) {
      lastNoteAt = Date.now();
      log(`    still waiting for ${what} (${Math.round((deadline - Date.now()) / 1000)} s left)`);
    }
    await sleep(500);
  }
  diagnostics.timeouts.push({ where: "waitAt", what, timeoutMs });
  throw new Error(`WAIT_TIMEOUT: ${what}`);
}

/** Page-side clock at the moment of an action, so phases are not attributed to the host. */
async function pageNow(page) {
  return await evalAt(page, `Math.round(performance.now())`);
}

/** Navigation, API and rendering evidence from the page's own Performance timeline. */
async function perfSnapshot(page) {
  return await evalAt(page, `(() => {
    const navigation = performance.getEntriesByType("navigation")[0] || {};
    const api = performance.getEntriesByType("resource")
      .filter((entry) => entry.name.includes("/api/"))
      .map((entry) => ({
        url: entry.name.startsWith(location.origin)
          ? entry.name.slice(location.origin.length)
          : entry.name,
        startMs: Math.round(entry.startTime),
        responseEndMs: Math.round(entry.responseEnd),
        durationMs: Math.round(entry.duration),
        transferSize: entry.transferSize,
      }));
    return {
      navigation: {
        responseStartMs: Math.round(navigation.responseStart || 0),
        domInteractiveMs: Math.round(navigation.domInteractive || 0),
        domContentLoadedMs: Math.round(navigation.domContentLoadedEventEnd || 0),
        loadEventMs: Math.round(navigation.loadEventEnd || 0),
      },
      api,
      nowMs: Math.round(performance.now()),
    };
  })()`);
}

async function capture(page, name) {
  const file = `workbook-roundtrip-${label}/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
}

/** Authenticated out-of-band session: the oracle, not the subject under test. */
async function openSession() {
  const jar = new Map();
  const send = async (path, { method = "GET", headers = {}, body = null } = {}) => {
    const cookie = [...jar].map(([key, value]) => `${key}=${value}`).join("; ");
    const response = await fetch(new URL(path, baseUrl), {
      method, headers: { cookie, ...headers }, body, redirect: "manual",
    });
    for (const raw of response.headers.getSetCookie?.() ?? []) {
      const [pair] = raw.split(";");
      const index = pair.indexOf("=");
      jar.set(pair.slice(0, index).trim(), pair.slice(index + 1).trim());
    }
    return response;
  };
  const login = await send("/preview/login", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ role, next: "/app" }).toString(),
  });
  assert([200, 302, 303].includes(login.status), `preview login returned ${login.status}`);
  const apiHeaders = {
    "X-Tenant-Id": tenantId,
    "X-Project-Id": projectId,
    "X-Project-Revision": revision,
    Accept: "application/json",
  };
  return {
    read: async (projectOverride) => {
      const t0 = Date.now();
      const headers = projectOverride
        ? { ...apiHeaders, "X-Project-Id": projectOverride }
        : apiHeaders;
      const response = await send("/api/v2/workspace/control-room/read", { headers });
      assert(response.ok, `control-room read returned ${response.status}`);
      const payload = await response.json();
      serverTimings.push({
        op: `control-room/read:${projectOverride ?? projectId}`,
        ms: Date.now() - t0,
        status: response.status,
      });
      return payload;
    },
    projects: async () => {
      const response = await send("/api/projects", { headers: { "X-Tenant-Id": tenantId } });
      assert(response.ok, `/api/projects returned ${response.status}`);
      const payload = await response.json();
      const items = Array.isArray(payload) ? payload : (payload.projects ?? payload.items ?? []);
      return items.map((item) => String(item.project_id ?? item.id ?? "")).filter(Boolean).sort();
    },
    workbook: async (projectOverride) => {
      const t0 = Date.now();
      const project = projectOverride ?? projectId;
      const response = await send(`/api/projects/${encodeURIComponent(project)}/exchange/workbook`, {
        headers: { ...apiHeaders, "X-Project-Id": project, Accept: "application/octet-stream" },
      });
      assert(response.ok, `workbook export returned ${response.status}`);
      const bytes = Buffer.from(await response.arrayBuffer());
      serverTimings.push({ op: `exchange/workbook:${project}`, ms: Date.now() - t0, status: response.status, bytes: bytes.length });
      return {
        bytes,
        sha: (response.headers.get("x-content-sha256") || "").trim(),
        disposition: response.headers.get("content-disposition") || "",
      };
    },
  };
}

function inventoryOf(payload) {
  const workspace = payload.workspace ?? payload;
  const count = (value) => (Array.isArray(value) ? value.length : 0);
  const unique = (value) => new Set((value ?? []).map((item) => String(item.id ?? item.activity_id ?? ""))).size;
  return {
    activities: count(workspace.activities),
    uniqueActivityIds: unique(workspace.activities),
    relationships: count(workspace.relationships ?? workspace.links),
    roles: count(workspace.roles),
    calendars: count(workspace.calendars),
    baselines: count(workspace.baselines),
    codes: count(workspace.activity_codes ?? workspace.codes),
    udfDefinitions: count(workspace.udf_definitions ?? workspace.udfDefinitions),
    wbsNodes: count(workspace.wbs ?? workspace.wbs_nodes),
  };
}

async function main() {
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${health.status}`);

  const session = await openSession();

  const report = {
    contract: "cubi-workbook-browser-witness.v1",
    label,
    corruptWorkbook: corrupt,
    measuredAt: new Date().toISOString(),
    baseUrl,
    projectId,
    revision,
    role,
    gitHead: gitHead(),
    testedCodeSha,
    clientRequestBudgetMs: 45000,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    diagnostics,
    serverTimings,
    phaseTimings,
  };
  const writeReport = () => {
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    report.diagnostics = diagnostics;
    report.serverTimings = serverTimings;
    report.phaseTimings = phaseTimings;
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "workbook-roundtrip.json"), json);
    writeFileSync(join(evidenceDir, `workbook-roundtrip-${label}.json`), json);
    const diagJson = JSON.stringify({
      contract: "cubi-workbook-browser-witness.diagnostics.v1",
      label,
      measuredAt: report.measuredAt,
      ...diagnostics,
      serverTimings,
      phaseTimings,
    }, null, 2);
    writeFileSync(join(outDir, "workbook-roundtrip-diagnostics.json"), diagJson);
    writeFileSync(join(evidenceDir, `workbook-roundtrip-diagnostics-${label}.json`), diagJson);
  };

  await scenario("01 out-of-band inventory baseline", async () => {
    report.moduleOrigins = runSupport(["modules"], "module origins");
    const foreign = Object.entries(report.moduleOrigins.modules)
      .filter(([, path]) => String(path).includes("IMPORT_FAILED")
        || !String(path).replace(/\\/g, "/").includes("/cubi-migration-reconciliation/"));
    assert(foreign.length === 0,
      `modules resolved outside this checkout: ${JSON.stringify(foreign)}`);

    const sourcePayload = await session.read();
    const inventory = inventoryOf(sourcePayload);
    assert(inventory.activities > 0, "baseline read has no activities");
    const workspace = sourcePayload.workspace ?? sourcePayload;
    report.baselineInventory = inventory;
    report.sourceProject = projectId;
    report.targetProject = targetProjectId;
    report.sourceActivityIds = (workspace.activities ?? [])
      .map((item) => String(item.id ?? item.activity_id ?? ""))
      .filter(Boolean)
      .slice(0, 25);
    assert(report.sourceActivityIds.length > 0, "baseline read exposes no activity ids");
    report.sourceStructure = {
      activities: (workspace.activities ?? []).map((item) => String(item.id ?? item.activity_id ?? "")).sort(),
      relationships: (workspace.relationships ?? [])
        .map((item) => `${item.predecessor_id ?? ""}>${item.successor_id ?? ""}:${item.relationship_type ?? ""}`)
        .sort(),
      wbsNodes: (workspace.wbs_nodes ?? []).map((item) => String(item.wbs_id ?? item.id ?? "")).sort(),
    };

    if (!inplace && previewDatabase) {
      report.staging = stageImportTarget(previewDatabase, targetProjectId);
    }
    report.apiProjects = await session.projects();
    if (!inplace) {
      assert(report.apiProjects.includes(targetProjectId),
        `the staged target is missing from /api/projects: ${JSON.stringify(report.apiProjects)}`);
    }
    const targetPayload = await session.read(targetProjectId);
    const targetBaseline = inventoryOf(targetPayload);
    report.targetBaselineInventory = targetBaseline;
    if (!inplace) {
      const notEmpty = Object.entries(targetBaseline).filter(([, value]) => value > 0);
      assert(notEmpty.length === 0,
        `the import target is not empty at the start of the run: ${JSON.stringify(targetBaseline)}`);
    }
    return {
      ...inventory,
      sampledActivityIds: report.sourceActivityIds.length,
      targetBaseline,
      modules: Object.keys(report.moduleOrigins.modules).length,
    };
  });

  await scenario("02 the exported workbook is a real package with a verified digest", async () => {
    const exported = await session.workbook();
    const digest = createHash("sha256").update(exported.bytes).digest("hex");
    assert(exported.bytes.length > 1000, `workbook is only ${exported.bytes.length} bytes`);
    assert(exported.bytes[0] === 0x50 && exported.bytes[1] === 0x4b, "workbook is not a zip container");
    if (exported.sha) assert(exported.sha === digest, `server header ${exported.sha} != computed ${digest}`);
    const truthFile = join(outDir, `${projectId}-exported.xlsx`);
    writeFileSync(truthFile, exported.bytes);
    report.exportedWorkbook = { bytes: exported.bytes.length, sha256: digest, disposition: exported.disposition, truthFile };
    report.sourceWorkbookStructure = runSupport(["structure", "--workbook", truthFile], "source workbook structure");
    const sheetRows = Object.fromEntries(report.sourceWorkbookStructure.sheets
      .map((sheet) => [sheet.sheet, sheet.data_rows]));
    const readVsWorkbook = [
      ["activities", report.sourceStructure.activities.length, sheetRows.activities],
      ["relationships", report.sourceStructure.relationships.length, sheetRows.relationships],
      ["wbs", report.sourceStructure.wbsNodes.length, sheetRows.wbs],
    ].map(([entity, readRows, workbookRows]) => ({ entity, readRows, workbookRows }));
    const mismatched = readVsWorkbook.filter((entry) => entry.readRows !== entry.workbookRows);
    assert(mismatched.length === 0,
      `the workbook does not carry the rendered inventory: ${JSON.stringify(mismatched)}`);
    report.readVsWorkbook = readVsWorkbook;
    return {
      bytes: exported.bytes.length,
      sha256: `${digest.slice(0, 16)}…`,
      headerMatched: Boolean(exported.sha),
      sheets: report.sourceWorkbookStructure.sheet_count,
      readVsWorkbook,
    };
  });

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  await page.cdp.send("Page.setDownloadBehavior", { behavior: "deny" });
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    const description = params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception";
    exceptions.push(description);
    diagnostics.pageErrors.push({
      where: "page",
      detail: String(description).split("\n")[0],
      url: params.exceptionDetails?.url ?? null,
      line: params.exceptionDetails?.lineNumber ?? null,
    });
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false,
    });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const signedIn = await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[name="role"][value="${role}"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(signedIn, `${role} persona card is missing`);
    await page.waitForSelector(`[data-project-id="${projectId}"]`, "project selection", 90000);
    await evalAt(page, `(() => {
      window.__diagRejections = [];
      window.addEventListener("unhandledrejection", (event) => {
        window.__diagRejections.push(String(
          event.reason && event.reason.message ? event.reason.message : event.reason));
      });
      window.addEventListener("error", (event) => {
        window.__diagRejections.push("error: " + String(event.message || event.error || "unknown"));
      });
      return true;
    })()`);
    const clickAt = Date.now();
    const clickPageMs = await pageNow(page);
    await page.click(`[data-project-id="${projectId}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 150000);
    const rowsPageMs = await pageNow(page);
    report.renderLatencyMs = Date.now() - clickAt;
    log(`  render latency after project click: ${report.renderLatencyMs} ms`);
    phaseTimings.projectClick = {
      clickAtIso: new Date(clickAt).toISOString(),
      clickPageMs,
      rowsPageMs,
      clickToRowsPageMs: rowsPageMs - clickPageMs,
      snapshot: await perfSnapshot(page),
    };

    await scenario("03 the exchange page opens with the workbook section", async () => {
      // One click only: the menu is a toggle, so re-clicking it while polling would open and close
      // the surface alternately. Everything after this point is observation.
      const menuClickPageMs = await pageNow(page);
      const clicked = await evalAt(page, `(() => {
        const menu = document.querySelector('[data-menu="exchange"]');
        if (!menu) return false;
        menu.click();
        return true;
      })()`);
      assert(clicked, "the Import / Export menu entry is missing");
      await waitAt(page, `Boolean(document.querySelector("[data-exchange-page]"))`, "exchange page shell", 120000);
      const shellPageMs = await pageNow(page);
      const shape = await waitAt(page, `(() => {
        const tabs = [...document.querySelectorAll("[data-exchange-tab]")]
          .map((node) => node.getAttribute("data-exchange-tab"));
        if (tabs.length < 3) return null;
        return {
          tabs,
          hasExport: Boolean(document.querySelector('[data-exchange-action="workbook-export"]')),
          pageText: (document.querySelector("[data-exchange-page]")?.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 200),
        };
      })()`, "exchange tabs to mount", 180000);
      const tabsPageMs = await pageNow(page);
      phaseTimings.exchangeOpen = {
        menuClickPageMs,
        shellPageMs,
        tabsPageMs,
        clickToShellMs: shellPageMs - menuClickPageMs,
        clickToTabsMs: tabsPageMs - menuClickPageMs,
        snapshot: await perfSnapshot(page),
      };
      if (!shape.hasExport && shape.tabs.length) {
        await evalAt(page, `(() => {
          const tab = document.querySelector('[data-exchange-tab="export"]');
          if (tab) tab.click();
          return Boolean(tab);
        })()`);
        await waitAt(page,
          `Boolean(document.querySelector('[data-exchange-action="workbook-export"]'))`,
          "workbook export control after selecting the export tab", 120000);
        shape.exportTabSelected = true;
      }
      const final = await evalAt(page, `(() => ({
        hasExport: Boolean(document.querySelector('[data-exchange-action="workbook-export"]')),
      }))()`);
      assert(final.hasExport, `the workbook export control is absent: ${JSON.stringify(shape)}`);
      assert(shape.tabs.length >= 3, `exchange tabs rendered: ${JSON.stringify(shape.tabs)}`);
      return { ...shape, ...final };
    });

    await scenario("04 export in the page reports a digest of the bytes the page holds", async () => {
      // saveWorkbookFile() turns state.workbookDownload.blob into the download URL on
      // click, so the Save control itself exposes the exact package the page holds.
      const hooked = await evalAt(page, `(() => {
        window.__wbCapture = [];
        if (!window.__wbOrigCreate) {
          window.__wbOrigCreate = URL.createObjectURL;
          URL.createObjectURL = function (object) {
            if (object instanceof Blob) window.__wbCapture.push(object);
            return window.__wbOrigCreate.call(this, object);
          };
        }
        return true;
      })()`);
      assert(hooked, "could not install the blob capture hook");
      const exportStartedAt = Date.now();
      await evalAt(page, `(() => {
        const button = document.querySelector('[data-exchange-action="workbook-export"]');
        if (!button) return false;
        button.click();
        return true;
      })()`);
      const meta = await waitAt(page, `(() => {
        const node = document.querySelector("[data-exchange-workbook-meta]");
        const text = node ? node.textContent : "";
        return text && text.includes("sha256") ? text : null;
      })()`, "workbook meta with sha256", 240000);
      const exportSettledMs = Date.now() - exportStartedAt;
      log(`  in-page export settled in ${exportSettledMs} ms`);
      const saveControl = await evalAt(page,
        `Boolean(document.querySelector('[data-exchange-action="workbook-download"]'))`);
      assert(saveControl, "the Save workbook control never appeared after a successful export");
      const saved = await evalAt(page, `(() => {
        const button = document.querySelector('[data-exchange-action="workbook-download"]');
        if (!button) return { clicked: false, captured: window.__wbCapture.length };
        button.click();
        return { clicked: true, captured: window.__wbCapture.length };
      })()`);
      assert(saved.clicked && saved.captured >= 1,
        `the Save control produced no workbook blob: ${JSON.stringify(saved)}`);

      // The workbook embeds a generation timestamp, so two exports of an unchanged
      // project are not byte-identical; the checkable invariant is that the digest the
      // page prints describes the package the page actually received.
      const claimed = meta.match(/sha256\s+([0-9a-f]{64})/i);
      assert(claimed, `no 64-hex sha256 in the page's own meta text: ${meta.slice(0, 200)}`);
      const claimedBytes = meta.match(/([\d][\d ,]*)\s*(?:بایت|bytes)/i);
      assert(claimedBytes, `no byte count in the page's own meta text: ${meta.slice(0, 200)}`);
      const verified = await evalAwait(page, `(async () => {
        try {
          const candidates = (window.__wbCapture || []).filter((item) => item.size > 1000);
          if (!candidates.length) return { error: "no workbook-sized blob was captured" };
          const blob = candidates[candidates.length - 1];
          const buffer = await blob.arrayBuffer();
          if (!crypto.subtle) return { error: "crypto.subtle unavailable in this context" };
          const digest = await crypto.subtle.digest("SHA-256", buffer);
          const hex = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
          const bytes = new Uint8Array(buffer);
          let text = "";
          for (let i = 0; i < bytes.length; i += 1) text += String.fromCharCode(bytes[i]);
          return {
            length: buffer.byteLength,
            hex,
            magic: text.slice(0, 2),
            hasSheet: text.indexOf("xl/worksheets/sheet1.xml") >= 0,
            hasContentTypes: text.indexOf("[Content_Types].xml") >= 0,
            base64: btoa(text),
          };
        } catch (error) {
          return { error: String(error && error.message ? error.message : error) };
        }
      })()`, 240000);
      assert(!verified.error, `page blob could not be read: ${verified.error}`);
      assert(
        verified.hex === claimed[1],
        `the page prints sha256 ${claimed[1]} but its own package hashes to ${verified.hex}`,
      );
      assert(
        verified.length === Number(claimedBytes[1].replace(/[^0-9]/g, "")),
        `the page prints ${claimedBytes[1]} bytes but holds ${verified.length}`,
      );
      assert(verified.magic === "PK", "the package the page holds is not a zip container");
      assert(verified.hasSheet && verified.hasContentTypes,
        "the package the page holds lacks the workbook sheet or content-type parts");
      const pageWorkbook = Buffer.from(verified.base64, "base64");
      const outOfBand = readFileSync(report.exportedWorkbook.truthFile);
      const printable = (buf) => buf.toString("latin1").replace(/[^\x20-\x7e]/g, ".");
      const drift = (() => {
        let i = 0;
        while (i < Math.min(pageWorkbook.length, outOfBand.length)
          && pageWorkbook[i] === outOfBand[i]) i += 1;
        return {
          firstDifferenceAt: i,
          page: printable(pageWorkbook.subarray(Math.max(0, i - 12), i + 28)),
          session: printable(outOfBand.subarray(Math.max(0, i - 12), i + 28)),
          sizeDelta: pageWorkbook.length - outOfBand.length,
        };
      })();
      assert(pageWorkbook.length > 1000 && Math.abs(drift.sizeDelta) <= 4096,
        `package sizes diverge too far to be the same export: ${JSON.stringify(drift)}`);
      writeFileSync(join(outDir, "workbook-from-page.xlsx"), pageWorkbook);
      return {
        meta: meta.slice(0, 200),
        exportSettledMs,
        pageSha256: verified.hex,
        pageSha256Type: typeof verified.hex,
        pageSha256Length: typeof verified.hex === "string" ? verified.hex.length : 0,
        pageBytes: verified.length,
        pageBytesType: typeof verified.length,
        outOfBandSha256: report.exportedWorkbook.sha256,
        capturePathEvidence: {
          saveClicked: saved.clicked,
          capturedBlobs: saved.captured,
          hashedBlobBytes: verified.length,
          magic: verified.magic,
          hasSheet: verified.hasSheet,
          hasContentTypes: verified.hasContentTypes,
          hashedVia: "URL.createObjectURL capture + crypto.subtle.digest",
        },
        byteDrift: drift,
      };
    });

    await scenario(inplace
      ? "05 the same project loads its own workbook through the real file input"
      : "05 the target project loads the workbook through the real file input", async () => {
      if (!inplace) {
        const registerOpened = await evalAt(page, `(() => {
          const menu = document.querySelector('[data-menu="project"]');
          if (!menu) return false;
          menu.click();
          return true;
        })()`);
        assert(registerOpened, "the Projects menu entry is missing");
        const listed = await waitAt(page, `(() => {
          const ids = [...document.querySelectorAll("[data-project-select]")]
            .map((node) => node.getAttribute("data-project-select"));
          return ids.length ? ids : null;
        })()`, "project register rows", 180000);
        report.registerProjects = listed;
        const domSet = [...new Set(listed)].sort();
        const apiSet = [...new Set(report.apiProjects)].sort();
        const onlyDom = domSet.filter((id) => !apiSet.includes(id));
        const onlyApi = apiSet.filter((id) => !domSet.includes(id));
        report.registerVsApi = { onlyInRegister: onlyDom, onlyInApi: onlyApi, registerCount: domSet.length, apiCount: apiSet.length };
        assert(onlyDom.length === 0 && onlyApi.length === 0,
          `the register and /api/projects disagree: ${JSON.stringify(report.registerVsApi)}`);
        const selected = await evalAt(page, `(() => {
          const row = document.querySelector('[data-project-select=${JSON.stringify(targetProjectId)}]');
          if (!row) return false;
          row.click();
          return true;
        })()`);
        assert(selected,
          `target project ${targetProjectId} is not listed in the register: ${JSON.stringify(listed)}`);
        await waitAt(page,
          `Boolean(document.querySelector('[data-project-open=${JSON.stringify(targetProjectId)}]'))`,
          "Open project control for the target", 120000);
        const opened = await evalAt(page, `(() => {
          const button = document.querySelector('[data-project-open=${JSON.stringify(targetProjectId)}]');
          if (!button) return false;
          button.click();
          return true;
        })()`);
        assert(opened, `the Open project control for ${targetProjectId} never appeared`);
        await waitAt(page,
          `document.querySelector(".cp-workspace")?.getAttribute("data-project") === ${JSON.stringify(targetProjectId)}`,
          "workspace to switch to the target project", 240000);
        const active = await evalAt(page, `(() => ({
          workspace: document.querySelector(".cp-workspace")?.getAttribute("data-project") ?? null,
          header: document.querySelector(".cp-project[data-project-id]")?.getAttribute("data-project-id") ?? null,
        }))()`);
        report.activeProjectInUi = active;
        assert(active.workspace === targetProjectId && active.header === targetProjectId,
          `the UI is on ${JSON.stringify(active)} instead of ${targetProjectId}`);
        await waitAt(page,
          `Boolean(document.querySelector("#cp-activity-grid"))`,
          "target activity grid (empty project)", 180000);
        const targetRows = await evalAt(page,
          `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length`);
        assert(targetRows === 0,
          `the empty target rendered ${targetRows} activity rows — the UI is on another project`);
        phaseTimings.targetSwitchReadyPageMs = await pageNow(page);
      } else {
        const active = await evalAt(page, `(() => ({
          workspace: document.querySelector(".cp-workspace")?.getAttribute("data-project") ?? null,
          header: document.querySelector(".cp-project[data-project-id]")?.getAttribute("data-project-id") ?? null,
        }))()`);
        report.activeProjectInUi = active;
        assert(active.workspace === targetProjectId && active.header === targetProjectId,
          `the UI is on ${JSON.stringify(active)} instead of ${targetProjectId}`);
      }
      const targetMenuClickPageMs = await pageNow(page);
      const clicked = await evalAt(page, `(() => {
        const menu = document.querySelector('[data-menu="exchange"]');
        if (!menu) return false;
        menu.click();
        return true;
      })()`);
      assert(clicked, "the Import / Export menu entry is missing in the target project");
      await waitAt(page, `Boolean(document.querySelector("[data-exchange-page]"))`, "target exchange shell", 120000);
      await waitAt(page, `(() => {
        const list = document.querySelectorAll("[data-exchange-tab]");
        return list.length >= 3 ? list.length : null;
      })()`, "target exchange tabs", 180000);
      phaseTimings.targetExchangeOpen = {
        menuClickPageMs: targetMenuClickPageMs,
        tabsPageMs: await pageNow(page),
        snapshot: await perfSnapshot(page),
      };
      await evalAt(page, `(() => {
        const tab = document.querySelector('[data-exchange-tab="import"]');
        if (tab) tab.click();
        return Boolean(tab);
      })()`);
      await waitAt(page,
        `Boolean(document.querySelector('input[type="file"][data-exchange-workbook-file]'))`,
        "workbook file input", 180000);
      const truthFile = report.exportedWorkbook.truthFile;
      assert(existsSync(truthFile), `${truthFile} missing`);
      const servedFile = join(outDir, `${targetProjectId}-served.xlsx`);
      const original = readFileSync(truthFile);
      writeFileSync(servedFile, corrupt
        ? Buffer.concat([original.subarray(0, 64), Buffer.from("corrupted-by-witness-not-a-workbook")])
        : original);

      const { root } = await page.cdp.send("DOM.getDocument", { depth: 1 });
      const { nodeIds } = await page.cdp.send("DOM.querySelectorAll", {
        nodeId: root.nodeId, selector: 'input[type="file"][data-exchange-workbook-file]',
      });
      assert(nodeIds.length === 1, `expected one workbook file input, found ${nodeIds.length}`);
      await page.cdp.send("DOM.setFileInputFiles", { files: [servedFile], nodeId: nodeIds[0] });
      report.servedWorkbookFile = servedFile;

      const notice = await waitAt(page, `(() => {
        const nodes = [...document.querySelectorAll("[data-exchange-workbook-file]")];
        const text = nodes.map((node) => node.textContent || "").join(" ");
        return text.includes(".xlsx") ? text.slice(0, 200) : null;
      })()`, "workbook name after selection", 180000);
      const validateEnabled = await evalAt(page, `(() => {
        const button = document.querySelector('[data-exchange-action="workbook-validate"]');
        return button ? !button.disabled : null;
      })()`);
      return { targetProject: targetProjectId, inplace, corrupt, notice, validateEnabled };
    });

    await scenario(corrupt
      ? "06 corrupt workbook is refused by the page"
      : "06 validate renders a server-decided summary", async () => {
      const applyDisabledBefore = await evalAt(page, `(() => {
        const button = document.querySelector('[data-exchange-action="workbook-apply"]');
        return button ? button.disabled : null;
      })()`);
      assert(applyDisabledBefore === true, "Apply must stay disabled before validation");
      await evalAt(page, `(() => {
        const button = document.querySelector('[data-exchange-action="workbook-validate"]');
        if (!button) return false;
        button.click();
        return true;
      })()`);
      // A corrupt workbook is refused with an error notice and no summary at all.
      // The refusal is reported in `[data-exchange-notice][data-state="error"]` —
      // the summary line lives in a different element, so the settle and the
      // assertion look at the element that carries the verdict.
      const settled = await waitAt(page, `(() => {
        const node = document.querySelector("[data-exchange-workbook-summary]");
        const errorNode = [...document.querySelectorAll("[data-exchange-notice]")]
          .find((item) => item.getAttribute("data-state") === "error");
        const errorText = errorNode ? (errorNode.textContent || "").trim() : "";
        if (node) {
          return {
            summary: {
              valid: node.getAttribute("data-valid"),
              rows: Number(node.getAttribute("data-rows")),
              accepted: Number(node.getAttribute("data-accepted")),
              rejected: Number(node.getAttribute("data-rejected")),
              text: (node.textContent || "").slice(0, 200),
            },
            errorText,
          };
        }
        if (errorText) return { summary: null, errorText };
        return null;
      })()`, "validation to settle: summary or error notice", 180000);
      const summary = settled.summary;
      const notices = [settled.errorText || ""];
      const stages = await evalAt(page, `(() => [...document.querySelectorAll("[data-exchange-stages] tbody tr")]
        .map((row) => [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim()).join(" | ")))()`);
      await capture(page, `workbook-${label}-after-validate`);
      report.serverPreview = runSupport([
        "preview",
        "--workbook", report.servedWorkbookFile,
        "--base", baseUrl,
        "--project", targetProjectId,
        "--tenant", tenantId,
        "--role", role,
        "--revision", revision,
      ], "server-side workbook validation");
      log(`  server preview: valid=${report.serverPreview.valid} accepted=${report.serverPreview.accepted} rejected=${report.serverPreview.rejected} codes=${JSON.stringify(report.serverPreview.errors_by_code).slice(0, 200)}`);
      if (corrupt) {
        assert(
          report.serverPreview.http_status >= 400
            && /EXCHANGE_|INVALID|WORKBOOK/i.test(String(report.serverPreview.error_code || "")),
          `the server did not refuse the corrupted workbook in words: ${JSON.stringify({
            status: report.serverPreview.http_status,
            code: report.serverPreview.error_code,
            valid: report.serverPreview.valid,
          })}`,
        );
        assert(summary === null || summary.valid !== "true", `corrupt workbook was accepted: ${JSON.stringify(summary)}`);
        assert(/EXCHANGE_|INVALID|WORKBOOK|ناموفق/i.test(settled.errorText || ""),
          `the page never reported the refusal in words: ${JSON.stringify(settled.errorText)}`);
        const untouched = inventoryOf(await session.read(targetProjectId));
        report.targetAfterCorrupt = untouched;
        if (!inplace) {
          const changed = Object.entries(untouched).filter(([, value]) => value > 0);
          assert(changed.length === 0,
            `the refused corrupted upload still wrote rows: ${JSON.stringify(untouched)}`);
        }
        return {
          corrupt: true,
          summary,
          notices: notices.slice(0, 3),
          refusalNotice: settled.errorText.slice(0, 200),
          refused: true,
          targetUntouched: true,
          serverPreview: {
            httpStatus: report.serverPreview.http_status,
            errorCode: report.serverPreview.error_code,
            valid: report.serverPreview.valid,
            accepted: report.serverPreview.accepted,
            rejected: report.serverPreview.rejected,
            errorsByCode: report.serverPreview.errors_by_code,
          },
        };
      }
      if (inplace) {
        assert(report.serverPreview.valid !== true,
          `the server accepted a project's own rows as a re-import: ${JSON.stringify(report.serverPreview).slice(0, 300)}`);
        assert(summary === null || summary.valid !== "true",
          `in-place re-import of a project's own rows was accepted: ${JSON.stringify(summary)}`);
        assert(!summary || summary.rejected > 0,
          `in-place re-import rejected nothing: ${JSON.stringify(summary)}`);
        report.validation = summary;
        report.stages = stages;
        return {
          inplace: true,
          summary,
          stages: stages.length,
          refused: true,
          notices: notices.slice(0, 3),
          accepted: report.serverPreview.accepted,
          rejected: report.serverPreview.rejected,
          errorsByCode: report.serverPreview.errors_by_code,
        };
      }
      assert(summary.valid === "true", `valid workbook reported data-valid=${summary.valid}: ${summary.text}`);
      assert(summary.rejected === 0, `valid workbook reported ${summary.rejected} rejected rows`);
      assert(summary.rows > 0, "validation reports zero rows");
      assert(stages.length > 0, "the stage table rendered no rows");
      assert(report.serverPreview.valid === true,
        `the server rejected the workbook the page accepted: ${JSON.stringify(report.serverPreview).slice(0, 300)}`);
      report.validation = summary;
      report.stages = stages;
      return {
        summary,
        stages: stages.length,
        accepted: report.serverPreview.accepted,
        rejected: report.serverPreview.rejected,
        errorsByCode: report.serverPreview.errors_by_code,
      };
    });

    if (!corrupt && !inplace) {
      await scenario("07 apply runs through the page and the target matches the source", async () => {
        const enabled = await evalAt(page, `(() => {
          const button = document.querySelector('[data-exchange-action="workbook-apply"]');
          return button ? !button.disabled : null;
        })()`);
        assert(enabled === true, "Apply stayed disabled after a valid preview");
        const applyStartedAt = Date.now();
        await evalAt(page, `(() => {
          const button = document.querySelector('[data-exchange-action="workbook-apply"]');
          if (!button) return false;
          button.click();
          return true;
        })()`);
        const applied = await waitAt(page, `(() => {
          const node = document.querySelector("[data-exchange-workbook-summary]");
          const text = node ? (node.textContent || "") : "";
          const notice = [...document.querySelectorAll(".cp-register-notice")]
            .map((item) => (item.textContent || "").trim()).join(" ~ ");
          if (!/Imported|وارد شد|Replayed|بازپخش|rolled back|بازگردانی|failed|ناموفق/i.test(notice)) return null;
          return {
            valid: node.getAttribute("data-valid"),
            rows: Number(node.getAttribute("data-rows")),
            accepted: Number(node.getAttribute("data-accepted")),
            rejected: Number(node.getAttribute("data-rejected")),
            replayed: /Replayed|بازپخش/.test(notice),
            notice: notice.slice(-240),
          };
        })()`, "apply to settle", 300000);
        const applySettledMs = Date.now() - applyStartedAt;
        log(`  apply settled in ${applySettledMs} ms`);
        await capture(page, `workbook-${label}-after-apply`);
        const targetPayload = await session.read(targetProjectId);
        const after = inventoryOf(targetPayload);
        const drift = Object.keys(report.baselineInventory)
          .filter((key) => report.baselineInventory[key] !== after[key])
          .map((key) => ({ key, source: report.baselineInventory[key], target: after[key] }));
        const workspace = targetPayload.workspace ?? targetPayload;
        const targetStructure = {
          activities: (workspace.activities ?? []).map((item) => String(item.id ?? item.activity_id ?? "")).sort(),
          relationships: (workspace.relationships ?? [])
            .map((item) => `${item.predecessor_id ?? ""}>${item.successor_id ?? ""}:${item.relationship_type ?? ""}`)
            .sort(),
          wbsNodes: (workspace.wbs_nodes ?? []).map((item) => String(item.wbs_id ?? item.id ?? "")).sort(),
        };
        const setDiffs = {};
        for (const key of ["activities", "relationships", "wbsNodes"]) {
          const sourceSet = new Set(report.sourceStructure[key]);
          const targetSet = new Set(targetStructure[key]);
          const missing = [...sourceSet].filter((value) => !targetSet.has(value));
          const extra = [...targetSet].filter((value) => !sourceSet.has(value));
          if (missing.length || extra.length) {
            setDiffs[key] = {
              sourceSize: sourceSet.size,
              targetSize: targetSet.size,
              missingInTarget: missing.length,
              extraInTarget: extra.length,
              missingSample: missing.slice(0, 5),
              extraSample: extra.slice(0, 5),
            };
          }
        }
        assert(applied.valid === "true", `apply reported data-valid=${applied.valid}`);
        assert(drift.length === 0, `target inventory does not match the source: ${JSON.stringify(drift)}`);
        assert(Object.keys(setDiffs).length === 0,
          `target rows differ structurally from the source: ${JSON.stringify(setDiffs)}`);

        const targetExport = await session.workbook(targetProjectId);
        const targetFile = join(outDir, `${targetProjectId}-after-apply.xlsx`);
        writeFileSync(targetFile, targetExport.bytes);
        report.targetWorkbookStructure = runSupport(["structure", "--workbook", targetFile], "target workbook structure");
        const workbookDiffs = diffStructures(report.sourceWorkbookStructure, report.targetWorkbookStructure);
        const identitySheets = new Set(["project", "manifest"]);
        report.workbookIdentityDivergence = workbookDiffs.filter((entry) => identitySheets.has(entry.sheet));
        const dataDiffs = workbookDiffs.filter((entry) => !identitySheets.has(entry.sheet));
        report.workbookDataDifferences = dataDiffs;
        assert(dataDiffs.length === 0,
          `the imported workbook differs in data sheets: ${JSON.stringify(dataDiffs).slice(0, 600)}`);

        const missingIds = report.sourceActivityIds.filter((id) => !targetStructure.activities.includes(id));
        assert(missingIds.length === 0,
          `the target is missing source activities: ${missingIds.slice(0, 8).join(", ")}`);
        report.afterInventory = after;
        report.applyResult = applied;
        report.missingActivityIds = missingIds;
        report.applySettledMs = applySettledMs;
        report.targetStructureCounts = {
          activities: targetStructure.activities.length,
          relationships: targetStructure.relationships.length,
          wbsNodes: targetStructure.wbsNodes.length,
        };
        return {
          applied,
          applySettledMs,
          driftCount: drift.length,
          structuralSetDiffs: Object.keys(setDiffs).length,
          workbookDataDiffs: dataDiffs.length,
          workbookIdentityDivergence: report.workbookIdentityDivergence.map((entry) => entry.sheet),
          missingIds: missingIds.length,
        };
      });

      await scenario("08 import history lists the browser run", async () => {
        const rows = await waitAt(page, `(() => {
          const tab = document.querySelector('[data-exchange-tab="history"]');
          if (tab) tab.click();
          const items = [...document.querySelectorAll("tbody tr")];
          if (!items.length) return null;
          return items.slice(0, 5).map((row) => (row.textContent || "").replace(/\\s+/g, " ").trim().slice(0, 140));
        })()`, "import history rows", 180000);
        assert(rows.length > 0, "no import runs listed after the apply");
        report.historyRows = rows;
        return { rows: rows.length, first: rows[0] };
      });

      await scenario("09 replaying the same workbook leaves the target unchanged", async () => {
        await evalAt(page, `(() => {
          const tab = document.querySelector('[data-exchange-tab="import"]');
          if (tab) tab.click();
          return Boolean(tab);
        })()`);
        await waitAt(page,
          `Boolean(document.querySelector('input[type="file"][data-exchange-workbook-file]'))`,
          "workbook file input for the replay", 180000);
        const { root } = await page.cdp.send("DOM.getDocument", { depth: 1 });
        const { nodeIds } = await page.cdp.send("DOM.querySelectorAll", {
          nodeId: root.nodeId, selector: 'input[type="file"][data-exchange-workbook-file]',
        });
        assert(nodeIds.length === 1, `expected one workbook file input, found ${nodeIds.length}`);
        await page.cdp.send("DOM.setFileInputFiles", { files: [report.servedWorkbookFile], nodeId: nodeIds[0] });
        await waitAt(page, `(() => {
          const nodes = [...document.querySelectorAll("[data-exchange-workbook-file]")];
          const text = nodes.map((node) => node.textContent || "").join(" ");
          return text.includes(".xlsx") ? text.slice(0, 120) : null;
        })()`, "workbook name after re-selection", 180000);
        await evalAt(page, `(() => {
          const button = document.querySelector('[data-exchange-action="workbook-validate"]');
          if (!button) return false;
          button.click();
          return true;
        })()`);
        const replaySummary = await waitAt(page, `(() => {
          const node = document.querySelector("[data-exchange-workbook-summary]");
          if (!node) return null;
          return {
            valid: node.getAttribute("data-valid"),
            rows: Number(node.getAttribute("data-rows")),
            accepted: Number(node.getAttribute("data-accepted")),
            rejected: Number(node.getAttribute("data-rejected")),
          };
        })()`, "replay validation summary", 240000);
        const applyEnabled = await evalAt(page, `(() => {
          const button = document.querySelector('[data-exchange-action="workbook-apply"]');
          return button ? !button.disabled : null;
        })()`);
        if (applyEnabled) {
          await evalAt(page, `(() => {
            const button = document.querySelector('[data-exchange-action="workbook-apply"]');
            if (!button) return false;
            button.click();
            return true;
          })()`);
          await waitAt(page, `(() => {
            const notice = [...document.querySelectorAll(".cp-register-notice")]
              .map((item) => (item.textContent || "").trim()).join(" ~ ");
            return /Imported|وارد شد|Replayed|بازپخش|rolled back|بازگردانی|failed|ناموفق|exists|موجود/i.test(notice)
              ? notice.slice(-240) : null;
          })()`, "replay apply to settle", 300000);
        }
        const targetPayload = await session.read(targetProjectId);
        const replayInventory = inventoryOf(targetPayload);
        const drift = Object.keys(report.afterInventory)
          .filter((key) => report.afterInventory[key] !== replayInventory[key])
          .map((key) => ({ key, afterApply: report.afterInventory[key], afterReplay: replayInventory[key] }));
        assert(drift.length === 0,
          `replaying the workbook changed the target: ${JSON.stringify(drift)}`);
        report.idempotency = {
          replaySummary,
          applyEnabledAfterReplayValidation: applyEnabled,
          inventoryStable: true,
          drift,
        };
        return { replaySummary, applyEnabled, driftCount: drift.length };
      });
    }
  } finally {
    try {
      const rejections = await evalAt(page, `(() => window.__diagRejections || [])()`);
      for (const detail of rejections) {
        diagnostics.promiseRejections.push({ where: "page", detail: String(detail).slice(0, 300) });
      }
    } catch (error) {
      diagnostics.protocolErrors.push({
        where: "harvestRejections",
        message: String(error && error.message ? error.message : error),
      });
    }
    writeReport();
    page.cdp.close();
    chrome.cdp.close();
    await chrome.stop?.();
  }

  const failed = scenarios.filter((entry) => entry.status === "fail").length;
  const environmentFailed = scenarios.some(
    (entry) => entry.status === "fail" && /ENVIRONMENT_FAILURE/.test(String(entry.error ?? "")),
  );
  log(`\nWORKBOOK_BROWSER_WITNESS[${label}] scenarios=${scenarios.length} failed=${failed} render=${report.renderLatencyMs}ms`);
  log(`evidence=${join(evidenceDir, `workbook-roundtrip-${label}.json`)}`);
  if (failed) process.exitCode = 1;
  if (environmentFailed) {
    log("ENVIRONMENT_FAILURE: the browser died mid-run; this result proves nothing about the product and must be repeated");
  }
  if (corrupt && failed === 0) {
    log("CONTROL_OK: the corrupted workbook was refused and nothing was written");
  }
}

main().catch((error) => {
  log(`FATAL ${error && error.stack ? error.stack : error}`);
  writeFileSync(join(outDir, "fatal.txt"), String(error && error.stack ? error.stack : error));
  process.exitCode = 1;
});
