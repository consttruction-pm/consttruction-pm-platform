#!/usr/bin/env node
/**
 * Real browser E2E for the CUBI local full-stack preview.
 *
 * It drives headless Chrome through the DevTools protocol against the real
 * WSGI runtime, real SQLite repositories and the Shared Domain/Calculation
 * Core. It does not mock API responses and it never touches production.
 *
 * Usage:
 *   npm run test:e2e:preview              # builds and starts its own runtime
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4174 npm run test:e2e:preview
 *
 * The current Chrome path can be overridden with CHROME_PATH. A CRISP_HTML
 * style fixture is not used: every assertion runs against the served app.
 */

import { spawn, spawnSync, execFileSync } from "node:child_process";
import { createServer } from "node:net";
import { createWriteStream, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { delimiter, dirname, join, resolve } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { reclaimStaleTempProfiles, removeTempProfile } from "./witness-teardown.mjs";

const webRoot = fileURLToPath(new URL("..", import.meta.url));
const repoRoot = resolve(webRoot, "..", "..");
const artifactsDir = join(webRoot, "e2e", "artifacts");
mkdirSync(artifactsDir, { recursive: true });

const PROJECT_ID = "preview-rps-01";
const PROJECT_REVISION = 7;
const TENANT_ID = "cubi-preview-tenant";
// Every project the preview runtime seeds for an authorized session: the two
// curated fixtures plus the three imported reference projects.
const SEEDED_PROJECT_IDS = ["preview-rps-01", "preview-nse-02", "CUBI-REF-001", "CUBI-REF-002", "CUBI-REF-003"];
const SCREENSHOTS = [];
const CHECKS = [];
const EXCEPTIONS = [];
const CONSOLE_ERRORS = [];
const API_FAILURES = [];
// Counts the in-page witnesses that prove the preview administration capability
// gap is the registered 503, not an unexpected server fault.
let ADMIN_NOT_MOUNTED_OBSERVED = 0;
const EVIDENCE = {
  contract: "cubi-preview-browser-e2e.v1",
  started_at: new Date().toISOString(),
  base_url: null,
  managed_runtime: false,
  git_head: null,
  checks: CHECKS,
  screenshots: SCREENSHOTS,
  exceptions: EXCEPTIONS,
  console_errors: CONSOLE_ERRORS,
  api_failures: API_FAILURES,
  persistence: {},
  calculation: {},
  permissions: {},
};

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(name, details = {}) {
  CHECKS.push({ name, at: new Date().toISOString(), ...details });
  log(`  ok ${name}`);
}

function relativeArtifact(file) {
  return file.replace(`${artifactsDir}\\`, "").replace(`${artifactsDir}/`, "");
}

function gitHead() {
  try {
    return execFileSync("git", ["rev-parse", "HEAD"], { cwd: repoRoot })
      .toString()
      .trim();
  } catch {
    return null;
  }
}

function findChrome() {
  const candidates = [
    process.env.CHROME_PATH,
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
    "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ].filter(Boolean);
  for (const candidate of candidates) {
    if (existsSync(candidate)) return candidate;
  }
  throw new Error(
    "CHROME_NOT_FOUND: set CHROME_PATH to a Chrome/Edge executable",
  );
}

async function freePort() {
  return new Promise((resolvePort, reject) => {
    const server = createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const port = server.address().port;
      server.close(() => resolvePort(port));
    });
  });
}

async function fetchJson(url, init) {
  const response = await fetch(url, init);
  let body = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  return { status: response.status, headers: response.headers, body };
}

async function readLayoutFromPage(page) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${PROJECT_ID}/p6/layouts/project/activity", {
      headers: {
        "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
        "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
        "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
      },
    });
    const body = await response.json().catch(() => null);
    return { status: response.status, body };
  })()`, { awaitPromise: true });
}

async function readLayoutHistoryFromPage(page) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${PROJECT_ID}/p6/layouts/project/activity/revisions", {
      headers: {
        "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
        "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
        "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
      },
    });
    const body = await response.json().catch(() => null);
    return { status: response.status, body };
  })()`, { awaitPromise: true });
}

async function writeLayoutFromPage(page, revision, columns, metadata = {}) {
  return page.evaluate(`(async () => {
    const response = await fetch("/api/projects/${PROJECT_ID}/p6/layouts/project/activity", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
        "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
        "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
      },
      body: JSON.stringify({
        revision: ${Number(revision)},
        columns: ${JSON.stringify(columns)},
        metadata: ${JSON.stringify(metadata)},
      }),
    });
    const body = await response.json().catch(() => null);
    return { status: response.status, body };
  })()`, { awaitPromise: true });
}

async function waitForRuntimeStop(url, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      await fetch(`${url}/preview/health`);
    } catch {
      return;
    }
    await sleep(200);
  }
  throw new Error(`PREVIEW_RUNTIME_DID_NOT_STOP: ${url}`);
}

async function runWbsActivityJourney(page, projectName) {
  return page.evaluate(`(async () => {
    const request = async (url, options = {}) => {
      const response = await fetch(url, options);
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    };
    const session = (await request("/api/session")).body;
    const projectList = (await request("/api/projects")).body;
    const project = (projectList.projects || []).find(
      (item) => item.name === ${JSON.stringify(projectName)},
    );
    if (!project) throw new Error("CREATED_PROJECT_NOT_LISTED");
    const projectBase = "/api/projects/" + encodeURIComponent(project.project_id);
    const headers = {
      "Content-Type": "application/json",
      "X-Tenant-Id": session.tenant_id,
      "X-Project-Id": project.project_id,
      "X-Project-Revision": String(project.revision),
    };
    const read = (revision = project.revision, tenant = session.tenant_id) =>
      request("/api/v2/workspace/control-room/read", {
        headers: {
          ...headers,
          "X-Tenant-Id": tenant,
          "X-Project-Revision": String(revision),
        },
      });
    const initial = await read();
    if (initial.status !== 200) throw new Error("INITIAL_WORKSPACE_READ_" + initial.status);
    const initialNodes = initial.body.workspace.wbs_nodes || [];
    if (initialNodes.length !== 1) throw new Error("INITIAL_ROOT_COUNT_" + initialNodes.length);
    const root = initialNodes[0];
    const createWbs = (payload) =>
      request(projectBase + "/p6/wbs", {
        method: "POST",
        headers,
        body: JSON.stringify(payload),
      });
    const site = await createWbs({
      contract_version: "p6-wbs-master-api.v1",
      wbs_id: "E2E-WBS-SITE",
      parent_kind: "wbs",
      parent_wbs_id: root.wbs_id,
      code: "2",
      name: "Site works",
      sequence_number: 10,
    });
    const design = await createWbs({
      contract_version: "p6-wbs-master-api.v1",
      wbs_id: "E2E-WBS-DESIGN",
      parent_kind: "wbs",
      parent_wbs_id: "E2E-WBS-SITE",
      code: "2.1",
      name: "Detailed design",
      sequence_number: 10,
    });
    const noActivity = await createWbs({
      contract_version: "p6-wbs-master-api.v1",
      wbs_id: "E2E-WBS-NOACT",
      parent_kind: "wbs",
      parent_wbs_id: root.wbs_id,
      code: "3",
      name: "No activity package",
      sequence_number: 20,
    });
    const updatedSite = await request(projectBase + "/p6/wbs/E2E-WBS-SITE", {
      method: "PATCH",
      headers,
      body: JSON.stringify({
        contract_version: "p6-wbs-master-api.v1",
        expected_revision: site.body?.wbs?.record_revision,
        parent_kind: "wbs",
        parent_wbs_id: root.wbs_id,
        code: "2",
        name: "Site works revised",
        sequence_number: 10,
      }),
    });
    const staleSiteUpdate = await request(projectBase + "/p6/wbs/E2E-WBS-SITE", {
      method: "PATCH",
      headers,
      body: JSON.stringify({
        contract_version: "p6-wbs-master-api.v1",
        expected_revision: site.body?.wbs?.record_revision,
        parent_kind: "wbs",
        parent_wbs_id: root.wbs_id,
        code: "2",
        name: "Stale overwrite must fail",
        sequence_number: 10,
      }),
    });
    const duplicate = await createWbs({
      contract_version: "p6-wbs-master-api.v1",
      wbs_id: "E2E-WBS-DUP",
      parent_kind: "wbs",
      parent_wbs_id: root.wbs_id,
      code: "2",
      name: "Duplicate code",
      sequence_number: 30,
    });
    const activityPayload = {
      contract_version: "p6-activity-master-api.v1",
      activity_id: "NEW-100",
      name: "E2E linked activity",
      duration_value: "2",
      duration_unit: "working-day",
      percent_complete_type: "DURATION",
      activity_type: "Task Dependent",
      status: "Not Started",
      status_code: "Planned",
      wbs_id: "E2E-WBS-DESIGN",
      original_duration: 2,
    };
    const createdActivity = await request(projectBase + "/p6/activities", {
      method: "POST",
      headers,
      body: JSON.stringify(activityPayload),
    });
    const missingWbs = await request(projectBase + "/p6/activities", {
      method: "POST",
      headers,
      body: JSON.stringify({ ...activityPayload, activity_id: "NEW-NO-WBS", wbs_id: null }),
    });
    const foreignWbs = await request(projectBase + "/p6/activities", {
      method: "POST",
      headers,
      body: JSON.stringify({ ...activityPayload, activity_id: "NEW-FOREIGN-WBS", wbs_id: "W-MISSING" }),
    });
    const list = await request(projectBase + "/p6/wbs", { headers });
    const after = await read();
    const other = (projectList.projects || []).find(
      (item) => item.project_id === "preview-nse-02",
    );
    const otherHeaders = {
      ...headers,
      "X-Project-Id": other.project_id,
      "X-Project-Revision": String(other.revision),
    };
    const crossProjectParent = await request(
      "/api/projects/" + encodeURIComponent(other.project_id) + "/p6/wbs",
      {
        method: "POST",
        headers: otherHeaders,
        body: JSON.stringify({
          contract_version: "p6-wbs-master-api.v1",
          wbs_id: "E2E-CROSS-PROJECT",
          parent_kind: "wbs",
          parent_wbs_id: "E2E-WBS-SITE",
          code: "9",
          name: "Cross project",
          sequence_number: 90,
        }),
      },
    );
    const otherRead = await request("/api/v2/workspace/control-room/read", {
      headers: otherHeaders,
    });
    const crossTenant = await read(project.revision, "foreign-tenant");
    const stale = await read(project.revision + 1);
    const missingProject = await request(
      "/api/projects/project-does-not-exist/p6/wbs",
      { headers },
    );
    return {
      project_id: project.project_id,
      tenant_id: session.tenant_id,
      revision: project.revision,
      root: {
        wbs_id: root.wbs_id,
        local_code: root.local_code,
        name: root.name,
        record_revision: root.record_revision,
      },
      site,
      updated_site: updatedSite,
      stale_site_update: staleSiteUpdate,
      design,
      no_activity: noActivity,
      duplicate,
      created_activity: createdActivity,
      missing_wbs: missingWbs,
      foreign_wbs: foreignWbs,
      list_status: list.status,
      list_wbs_ids: (list.body.wbs_nodes || []).map(
        (node) => node.wbs?.wbs_id ?? node.wbs_id ?? null,
      ),
      after_status: after.status,
      after_nodes: (after.body.workspace.wbs_nodes || []).map((node) => ({
        wbs_id: node.wbs_id,
        parent_wbs_id: node.parent_wbs_id,
        parent_kind: node.parent_kind,
        local_code: node.local_code,
        name: node.name,
        sequence_number: node.sequence_number,
      })),
      after_activities: (after.body.workspace.activities || []).map((activity) => ({
        id: activity.id,
        wbs_id: activity.wbs_id,
        name: activity.name,
        cells: activity.cells,
      })),
      after_columns: (after.body.workspace.columns || []).map((column) => column.id),
      cross_project_parent: crossProjectParent,
      other_store: {
        wbs_ids: (otherRead.body?.workspace?.wbs_nodes || []).map((node) => node.wbs_id),
        activity_ids: (otherRead.body?.workspace?.activities || []).map(
          (activity) => activity.id,
        ),
      },
      cross_tenant: crossTenant,
      stale,
      missing_project: missingProject,
    };
  })()`, { awaitPromise: true });
}

async function runRelationshipJourney(page, project) {
  return page.evaluate(`(async () => {
    const request = async (url, options = {}) => {
      const response = await fetch(url, options);
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    };
    const session = (await request("/api/session")).body;
    const projectId = ${JSON.stringify(project.project_id)};
    const projectBase = "/api/projects/" + encodeURIComponent(projectId);
    const headers = {
      "Content-Type": "application/json",
      "X-Tenant-Id": session.tenant_id,
      "X-Project-Id": projectId,
      "X-Project-Revision": ${JSON.stringify(String(project.revision))},
    };
    const createActivity = (payload) =>
      request(projectBase + "/p6/activities", {
        method: "POST",
        headers,
        body: JSON.stringify({
          contract_version: "p6-activity-master-api.v1",
          duration_unit: "working-day",
          percent_complete_type: "DURATION",
          activity_type: "Task Dependent",
          status: "Not Started",
          status_code: "Planned",
          wbs_id: "E2E-WBS-DESIGN",
          ...payload,
        }),
      });
    const activities = [];
    for (const item of [
      { activity_id: "NEW-200", name: "E2E structure", duration_value: "3", original_duration: 3 },
      { activity_id: "NEW-300", name: "E2E envelope", duration_value: "2", original_duration: 2 },
      { activity_id: "NEW-400", name: "E2E finishes", duration_value: "1", original_duration: 1 },
    ]) {
      activities.push(await createActivity(item));
    }
    const createRelationship = (payload) =>
      request(projectBase + "/p6/relationships", {
        method: "POST",
        headers,
        body: JSON.stringify({
          lag_unit: "working-day",
          ...payload,
        }),
      });
    const fs = await createRelationship({
      relationship_id: "E2E-REL-FS",
      predecessor_id: "NEW-100",
      successor_id: "NEW-200",
      relationship_type: "FS",
      lag_value: "0",
    });
    const ss = await createRelationship({
      relationship_id: "E2E-REL-SS",
      predecessor_id: "NEW-200",
      successor_id: "NEW-300",
      relationship_type: "SS",
      lag_value: "1",
    });
    const cycle = await createRelationship({
      relationship_id: "E2E-REL-CYCLE",
      predecessor_id: "NEW-300",
      successor_id: "NEW-100",
      relationship_type: "FF",
      lag_value: "0",
    });
    const duplicate = await createRelationship({
      relationship_id: "E2E-REL-DUP",
      predecessor_id: "NEW-100",
      successor_id: "NEW-200",
      relationship_type: "FS",
      lag_value: "1",
    });
    const orphan = await createRelationship({
      relationship_id: "E2E-REL-ORPHAN",
      predecessor_id: "NEW-404",
      successor_id: "NEW-200",
      relationship_type: "FS",
      lag_value: "0",
    });
    const list = await request(projectBase + "/p6/relationships", { headers });
    const read = await request("/api/v2/workspace/control-room/read", { headers });
    const currentRevision = ss.body?.relationship?.record_revision ?? 1;
    const update = await request(projectBase + "/p6/relationships/E2E-REL-SS", {
      method: "PATCH",
      headers,
      body: JSON.stringify({
        expected_revision: currentRevision,
        predecessor_id: "NEW-200",
        successor_id: "NEW-300",
        relationship_type: "FF",
        lag_value: "2",
        lag_unit: "working-hour",
      }),
    });
    const updatedRevision = update.body?.relationship?.record_revision ?? currentRevision + 1;
    const revert = await request(projectBase + "/p6/relationships/E2E-REL-SS", {
      method: "PATCH",
      headers,
      body: JSON.stringify({
        expected_revision: updatedRevision,
        predecessor_id: "NEW-200",
        successor_id: "NEW-300",
        relationship_type: "SS",
        lag_value: "1",
        lag_unit: "working-day",
      }),
    });
    const listAfterUpdate = await request(projectBase + "/p6/relationships", { headers });
    return {
      update,
      revert,
      ss_revision: currentRevision,
      updated_ss: (listAfterUpdate.body?.relationships || []).find(
        (item) => (item?.relationship?.relationship_id ?? item?.relationship_id) === "E2E-REL-SS",
      ),
      creation: activities.map((item) => ({
        status: item.status,
        code: item.body?.code ?? null,
        activity_id: item.body?.activity?.activity_id ?? null,
      })),
      fs,
      ss,
      cycle,
      duplicate,
      orphan,
      list_status: list.status,
      list_ids: (list.body?.relationships || []).map(
        (item) => item?.relationship?.relationship_id ?? item?.relationship_id ?? null,
      ),
      read_status: read.status,
      read_relationships: read.body?.workspace?.relationships || [],
      read_activity_ids: (read.body?.workspace?.activities || []).map((item) => item.id),
    };
  })()`, { awaitPromise: true });
}

function readPersistedWbsEvidence(managed, projectId) {  if (!managed?.database) return null;
  const command = pythonCommand();
  const script = [
    "import json, sqlite3, sys",
    "connection = sqlite3.connect(sys.argv[1])",
    "project_id = sys.argv[2]",
    "payload = {",
    "  'wbs': [",
    "    {'wbs_id': row[0], 'parent_kind': row[1], 'parent_wbs_id': row[2], 'code': row[3], 'name': row[4]}",
    "    for row in connection.execute(",
    "      'SELECT wbs_id, parent_kind, parent_wbs_id, code, name FROM wbs_master WHERE project_id=? ORDER BY wbs_id',",
    "      (project_id,),",
    "    )",
    "  ],",
    "  'activities': [",
    "    {'activity_id': row[0], 'name': row[1], 'project_revision': row[2]}",
    "    for row in connection.execute(",
    "      'SELECT activity_id, name, project_revision FROM activity_master WHERE project_id=? ORDER BY activity_id',",
    "      (project_id,),",
    "    )",
    "  ],",
    "  'assignments': [",
    "    {'activity_id': row[0], 'wbs_id': row[1]}",
    "    for row in connection.execute(",
    "      'SELECT activity_id, wbs_id FROM activity_wbs_assignment WHERE project_id=? ORDER BY activity_id',",
    "      (project_id,),",
    "    )",
    "  ],",
    "}",
    "print(json.dumps(payload))",
  ].join("\n");
  const output = execFileSync(
    command.executable,
    [...command.prefix, "-c", script, managed.database, projectId],
    { encoding: "utf-8" },
  );
  return JSON.parse(output);
}

/**
 * Drive the CUBI AI Workbench through the real preview runtime.
 *
 * The journey proves the document gate, the project context, the deterministic
 * command endpoint, a real risk write with a fresh read-back, the 5x5 matrix,
 * the honest scenario studio status, the stored analysis read model and both
 * interface directions. No API response is mocked.
 */
async function runAiWorkbenchJourney(page, baseUrl) {
  await page.navigate(
    `${baseUrl}/ai-workbench?project=${encodeURIComponent(PROJECT_ID)}&lang=en`,
    'form[action="/preview/login"]',
    "AI Workbench sign-in gate",
    `${baseUrl}/login`,
  );
  const gate = await page.evaluate(`(() => ({
    pathname: location.pathname,
    next: document.querySelector('form[action="/preview/login"] input[name="next"]')?.value ?? null,
  }))()`);
  assert(gate.pathname === "/login", "the workbench must redirect to sign-in");
  assert(
    typeof gate.next === "string" &&
      gate.next.startsWith("/ai-workbench") &&
      gate.next.includes(`project=${PROJECT_ID}`) &&
      gate.next.includes("lang=en"),
    "the workbench deep link must survive sign-in: " + JSON.stringify(gate),
  );
  await page.click('button[name="role"][value="planner"]');
  await page.waitFor(
    `location.pathname === "/ai-workbench" && Boolean(document.querySelector("#aiw-header h1"))`,
    "AI Workbench shell after sign-in",
    30000,
  );
  await page.waitForSelector("#aiw-tabs button", "workbench studio tabs", 30000);

  const shell = await page.evaluate(`(() => ({
    project: document.querySelector(".aiw-project-id")?.textContent?.trim() ?? null,
    tabs: Array.from(document.querySelectorAll("#aiw-tabs button")).map((button) => ({
      studio: button.dataset.studio,
      status: button.querySelector(".aiw-status")?.textContent?.trim() ?? null,
    })),
    active: document.querySelector('#aiw-tabs button[aria-selected="true"]')?.dataset.studio ?? null,
    locale: document.documentElement.lang,
    dir: document.documentElement.dir,
    access: document.querySelector(".aiw-header-meta")?.textContent ?? "",
  }))()`);
  assert(shell.project === PROJECT_ID, "workbench header must carry the pinned project");
  assert(shell.tabs.length === 5, "five studios must be registered");
  // #2533 made this status follow what the runtime actually composes. The preview mounts ScenarioHttpMiddleware,
  // so the server's honest answer is PARTIAL: its routes answer, but the studio registers no scenario control of
  // its own. Demanding BLOCKED here would certify a sentence the product no longer prints, while demanding
  // WIRED_WRITE would claim a studio control that does not exist.
  const scenarioTab = shell.tabs.find((item) => item.studio === "schedule-scenario");
  // The tab prints the localized label ("Partial" in English, «جزئی» in Persian), so the comparison is made on
  // the uppercased text rather than the raw enum spelling.
  assert(
    (scenarioTab?.status ?? "").trim().toUpperCase() === "PARTIAL",
    "the scenario studio must report the service the runtime mounts, as PARTIAL: " + JSON.stringify(scenarioTab),
  );
  assert(shell.active === "risk-analysis", "risk analysis is the first wired studio");
  assert(shell.locale === "en" && shell.dir === "ltr", "English document direction");
  record("AI Workbench shell loads its project scope and server studio statuses", {
    studios: shell.tabs,
  });

  await page.click('#aiw-inspector .aiw-inspector-header [data-workbench="help"]');
  await page.waitForSelector("#aiw-inspector-body a.aiw-help-link", "verified help references");
  const help = await page.evaluate(`(() => ({
    links: Array.from(document.querySelectorAll("#aiw-inspector-body a.aiw-help-link")).map((link) => ({
      href: link.getAttribute("href"),
      target: link.getAttribute("target"),
      rel: link.getAttribute("rel"),
      text: link.textContent?.trim() ?? "",
    })),
    pending: Array.from(document.querySelectorAll("#aiw-inspector-body .aiw-help-list li"))
      .filter((item) => /HELP_REFERENCE_PENDING/.test(item.textContent ?? "")).length,
    foreign: Array.from(document.querySelectorAll("#aiw-inspector-body a.aiw-help-link"))
      .filter((link) => !(link.getAttribute("href") ?? "").startsWith("https://docs.oracle.com/")).length,
  }))()`);
  assert(help.links.length === 5, "five studios must expose a verified reference");
  assert(help.foreign === 0, "no Help link may point outside the official reference host");
  assert(
    help.links.every((link) => link.target === "_blank" && /noopener/.test(link.rel ?? "")),
    "Help links must open in a new tab without an opener",
  );
  record("studio Help links are the recorded official references", {
    count: help.links.length,
    hosts: help.links.map((link) => new URL(link.href).host),
    pending_controls: help.pending,
  });
  await page.click('#aiw-inspector-body [data-workbench="help"]');

  await page.waitForSelector("[data-risk-empty], [data-risk-table]", "risk register panel");
  const emptyRisk = await page.evaluate(
    `Boolean(document.querySelector("[data-risk-empty]"))`,
  );
  assert(emptyRisk, "a fresh project revision must show the empty risk state, not fixtures");

  await page.click('[data-workbench="new-risk"]');
  await page.waitForSelector('form[data-workbench="risk-form"]', "risk form in the inspector");
  await page.evaluate(`(() => {
    const form = document.querySelector('form[data-workbench="risk-form"]');
    const set = (name, value) => {
      const field = form.querySelector('[name="' + name + '"]');
      if (field) field.value = value;
    };
    set("risk_id", "R-AIW-1");
    set("title", "Late steel delivery");
    set("description", "Supplier confirmed a two-week delay.");
    set("category", "schedule");
    set("probability", "5");
    set("impact", "4");
    set("owner", "planner");
    set("response_strategy", "mitigate");
    set("date_identified", "2026-11-21");
    form.requestSubmit();
    return true;
  })()`);
  await page.waitForSelector('[data-risk="R-AIW-1"]', "stored risk row after the write", 30000);
  const written = await page.evaluate(`(() => ({
    row: document.querySelector('[data-risk="R-AIW-1"]')?.textContent?.replace(/\\s+/g, " ").trim() ?? null,
    matrix_marks: document.querySelectorAll(".aiw-matrix-cell.has-risks").length,
    marked_count: Array.from(document.querySelectorAll(".aiw-matrix-cell.has-risks"))
      .map((cell) => cell.querySelector("strong")?.textContent?.trim())
      .filter(Boolean),
    inspector: document.querySelector("#aiw-inspector")?.textContent ?? "",
  }))()`);
  assert(/R-AIW-1/.test(written.row ?? ""), "the stored risk must be read back into the table");
  assert(written.matrix_marks === 1, "the 5x5 matrix must mark exactly the stored cell");
  assert(written.marked_count.includes("1"), "the marked matrix cell must count the stored risk");
  record("risk write is read back from the authoritative service", {
    row: written.row,
    matrix_marks: written.matrix_marks,
  });

  await page.click('[data-risk="R-AIW-1"]');
  await page.waitForSelector('[data-workbench="edit-risk"]', "risk inspector actions");
  await page.click('[data-workbench="edit-risk"]');
  await page.waitForSelector('form[data-workbench="risk-edit-form"]', "risk edit form");
  const expectedRevision = await page.evaluate(
    `document.querySelector('form[data-workbench="risk-edit-form"] [name="expected_revision"]')?.value ?? null`,
  );
  assert(expectedRevision === "1", "the edit form must carry the stored revision: " + expectedRevision);
  await page.evaluate(`(() => {
    const form = document.querySelector('form[data-workbench="risk-edit-form"]');
    const set = (name, value) => {
      const field = form.querySelector('[name="' + name + '"]');
      if (field) field.value = value;
    };
    set("status", "mitigating");
    set("response_strategy", "mitigate");
    set("reason", "weekly review");
    form.requestSubmit();
    return true;
  })()`);
  await page.waitForSelector("[data-risk-notice]", "risk update confirmation", 30000);
  const updated = await page.evaluate(`(() => ({
    notice: document.querySelector("[data-risk-notice]")?.textContent ?? "",
    row: document.querySelector('[data-risk="R-AIW-1"]')?.textContent?.replace(/\\s+/g, " ").trim() ?? "",
  }))()`);
  assert(/revision 2/.test(updated.notice), "the update must report the new revision: " + updated.notice);
  assert(/mitigating/.test(updated.row), "the stored status must be read back: " + updated.row);
  assert(/\b2\b/.test(updated.row.split(" ").slice(-1)[0] ?? ""), "the row must show revision 2");
  record("risk update is applied with optimistic locking and read back", {
    notice: updated.notice,
  });

  await page.click('[data-workbench="show-history"]');
  await page.waitForSelector("[data-risk-history]", "risk audit history", 30000);
  const history = await page.evaluate(`(() => ({
    events: document.querySelectorAll("[data-risk-history] li").length,
    text: document.querySelector("[data-risk-history]")?.textContent ?? "",
  }))()`);
  assert(history.events >= 2, "the audit service must return create and update events");
  assert(/status_changed|updated|created/i.test(history.text), "the history must include the update event");
  record("risk audit history is read from the authoritative service", {
    events: history.events,
  });
  await page.click('[data-workbench="close-history"]');

  await page.navigate(
    `${baseUrl}/ai-workbench?project=${encodeURIComponent(PROJECT_ID)}&lang=en`,
    '[data-risk="R-AIW-1"]',
    "risk persisted across a full document reload",
  );
  const reloaded = await page.evaluate(
    `document.querySelector('[data-risk="R-AIW-1"]')?.textContent?.replace(/\\s+/g, " ").trim() ?? ""`,
  );
  assert(/mitigating/.test(reloaded), "the reloaded risk must keep the updated status: " + reloaded);
  record("risk survives a full reload (fresh read-back)", {});

  await page.evaluate(`(() => {
    const input = document.querySelector("#aiw-command-input");
    input.value = "Show project risks";
    document.querySelector("#aiw-command-form").requestSubmit();
  })()`);
  await page.waitForSelector("#aiw-plan-region .aiw-plan", "command plan panel", 30000);
  const plan = await page.evaluate(`(() => ({
    blocks: document.querySelectorAll("#aiw-plan-region .aiw-plan-block").length,
    text: document.querySelector("#aiw-plan-region .aiw-plan")?.textContent ?? "",
    studio: document.querySelector("#aiw-plan-region .aiw-plan-studio")?.textContent ?? "",
    refusal: document.querySelector("#aiw-plan-region .aiw-refusal")?.textContent ?? null,
  }))()`);
  assert(plan.blocks === 4, "the plan must separate facts, calculation, assumptions and recommendations");
  assert(
    /Risk Analysis Studio|risk-analysis/i.test(plan.studio),
    "the plan must name the canonical studio: " + JSON.stringify(plan.studio),
  );
  assert(plan.refusal === null, "an in-scope command must not be refused");
  record("deterministic command endpoint returns a separated plan", {
    blocks: plan.blocks,
    studio: plan.studio.trim(),
  });

  // The panel asks the canonical assistant endpoint first. In this preview no
  // provider is configured, so the honest state is a recorded fallback notice
  // and the same sentence routed through the deterministic planner.
  const assistant = await page.evaluate(`(() => ({
    user: document.querySelector('#aiw-transcript [data-chat-role="user"] .aiw-chat-text')?.textContent ?? "",
    notice: document.querySelector("#aiw-transcript .aiw-chat-notice")?.textContent ?? "",
    messages: document.querySelectorAll("#aiw-transcript .aiw-chat-message").length,
    controls: document.querySelectorAll("#aiw-transcript button").length,
  }))()`);
  assert(assistant.user === "Show project risks", "the transcript must keep the sent sentence");
  assert(
    /deterministic command planner/i.test(assistant.notice),
    "an unconfigured provider must be disclosed, not hidden: " + JSON.stringify(assistant.notice),
  );
  assert(assistant.messages === 1, "no assistant text may be invented without a provider");
  assert(assistant.controls === 0, "the transcript must not offer an approval control");
  record("assistant turn is attempted first and degrades to the command planner", {
    user: assistant.user,
    notice: assistant.notice.slice(0, 80),
  });

  await page.click('#aiw-tabs button[data-studio="schedule-scenario"]');
  await page.waitForSelector(
    '[data-partial-studio="schedule-scenario"]',
    "partial scenario studio",
    30000,
  );
  const scenarioStudio = await page.evaluate(`(() => ({
    text: document.querySelector('[data-partial-studio="schedule-scenario"]')?.textContent ?? "",
    status: document.querySelector('[data-partial-studio="schedule-scenario"] .aiw-status')?.textContent?.trim() ?? "",
    service: Array.from(document.querySelectorAll('[data-partial-studio="schedule-scenario"] .aiw-facts dd')).map((d) => d.textContent?.trim() ?? ""),
    controls: document.querySelectorAll('[data-partial-studio="schedule-scenario"] button').length,
  }))()`);
  assert(
    scenarioStudio.status.trim().toUpperCase() === "PARTIAL",
    "the partial studio must state its status: " + JSON.stringify(scenarioStudio),
  );
  assert(
    /scenario service is mounted/i.test(scenarioStudio.text)
      && /Preview Changes to Project/i.test(scenarioStudio.text),
    "the studio must disclose why it is partial in the server's own words: " + scenarioStudio.text.slice(0, 200),
  );
  assert(
    scenarioStudio.service.some((line) => /scenario store/i.test(line)),
    "the panel must name the canonical service behind the studio: " + JSON.stringify(scenarioStudio.service),
  );
  assert(scenarioStudio.controls === 0, "a partial studio must not offer a scenario write control it cannot serve");
  record("scenario studio reports the mounted service as PARTIAL with no unbacked control", {
    status: scenarioStudio.status,
    service: scenarioStudio.service,
  });

  await page.click('#aiw-tabs button[data-studio="project-analysis"]');
  await page.waitForSelector("[data-analysis-metrics]", "project analysis studio", 30000);
  await page.waitForSelector(".aiw-cards .aiw-card", "analysis counts from the read model", 30000);
  const analysis = await page.evaluate(`(() => {
    const cards = Array.from(document.querySelectorAll(".aiw-cards .aiw-card")).map((card) => ({
      label: card.querySelector("span")?.textContent?.trim() ?? "",
      value: card.querySelector("strong")?.textContent?.trim() ?? "",
    }));
    return {
      cards,
      metrics: document.querySelectorAll("[data-analysis-metrics] .aiw-metric-label").length,
      evm: Boolean(document.querySelector("[data-analysis-evm]")),
      resources: Boolean(document.querySelector("[data-analysis-resources]")),
    };
  })()`);
  assert(analysis.cards.length === 4, "the analysis overview must expose four stored counts");
  const activities = analysis.cards.find((card) => /activities/i.test(card.label));
  assert(Number(activities?.value) > 0, "activity count must come from the read model");
  const wbsElements = analysis.cards.find((card) => /wbs/i.test(card.label));
  assert(
    Number(wbsElements?.value) > 0,
    "WBS count must come from the canonical wbs_nodes collection: " + JSON.stringify(analysis.cards),
  );
  assert(analysis.evm && analysis.resources, "unavailable analysis sections must be declared, not faked");
  record("project analysis presents stored counts and declared PLANNED sections", {
    cards: analysis.cards,
  });

  const evmEmpty = await page.evaluate(`(() => ({
    empty: Boolean(document.querySelector("[data-analysis-evm][data-evm-empty]")),
    text: document.querySelector("[data-analysis-evm]")?.textContent ?? "",
    form: Boolean(document.querySelector('[data-workbench="evm-form"]')),
  }))()`);
  assert(evmEmpty.empty, "without a stored baseline the EVM section must say so");
  assert(/INSUFFICIENT_DATA/.test(evmEmpty.text), "the EVM section must name INSUFFICIENT_DATA");
  assert(!evmEmpty.form, "no EVM control may appear without a baseline");
  record("analysis declares INSUFFICIENT_DATA when no baseline is stored", {});

  const captured = await page.evaluate(`(async () => {
    const revision = Number(document.querySelector(".aiw-header .aiw-chip strong")?.textContent ?? "0");
    const response = await fetch("/api/projects/${PROJECT_ID}/p6/baselines/capture", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({
        baseline_id: "BL-AIW-CAP",
        name: "Acceptance capture",
        baseline_type: "USER_SELECTED",
        expected_revision: revision,
        currency: "USD",
      }),
    });
    return { status: response.status, body: await response.json().catch(() => ({})) };
  })()`, { awaitPromise: true });
  assert(
    captured.status === 201 || captured.status === 200,
    "capturing a baseline must be accepted by the canonical service: " +
      JSON.stringify(captured),
  );

  await page.click('#aiw-tabs button[data-studio="risk-analysis"]');
  await page.waitForSelector('[data-risk="R-AIW-1"]', "risk studio after baseline capture", 30000);
  await page.click('#aiw-tabs button[data-studio="project-analysis"]');
  await page.waitForSelector('form[data-workbench="evm-form"]', "EVM form for the stored baseline", 30000);
  const evmFields = await page.evaluate(`(() => {
    const form = document.querySelector('form[data-workbench="evm-form"]');
    const field = (name) => form.querySelector('[name="' + name + '"]')?.value ?? null;
    return { baseline: field("baseline_id"), currency: field("currency"), data_date: field("data_date"), options: form.querySelectorAll('[name="baseline_id"] option').length };
  })()`);
  assert(evmFields.baseline, "the EVM form must select a stored baseline: " + JSON.stringify(evmFields));
  await page.evaluate(`(() => {
    const form = document.querySelector('form[data-workbench="evm-form"]');
    const set = (name, value) => {
      const field = form.querySelector('[name="' + name + '"]');
      if (field) field.value = value;
    };
    set("currency", "USD");
    set("data_date", "2026-10-01");
    form.requestSubmit();
    return true;
  })()`);
  await page.waitForSelector("[data-evm-error]", "authoritative EVM response", 30000);
  const evm = await page.evaluate(`(() => ({
    error: document.querySelector("[data-evm-error]")?.textContent ?? "",
    cards: document.querySelectorAll("[data-analysis-evm] .aiw-card").length,
  }))()`);
  assert(/EVM_|EARNED_VALUE_/.test(evm.error), "the EVM error must be the server code: " + evm.error);
  assert(evm.cards === 0, "no earned-value figure may be fabricated when the read model refuses");
  record("canonical earned-value read is called and its refusal surfaced", {
    error: evm.error,
  });

  // Decision & Approval must read the canonical proposal store and record a
  // real decision. A rejection proves the write path without mutating the
  // schedule, so it cannot disturb later workspace assertions.
  await page.click('#aiw-tabs button[data-studio="decision-approval"]');
  await page.waitForSelector(
    "[data-decision-empty], [data-decision-readonly], [data-decision-list]",
    "decision studio",
    30000,
  );
  const decisionEmpty = await page.evaluate(`(() => ({
    empty: Boolean(document.querySelector("[data-decision-empty]")),
    list: Boolean(document.querySelector("[data-decision-list]")),
    readonly: Boolean(document.querySelector("[data-decision-readonly]")),
  }))()`);
  assert(
    decisionEmpty.empty && !decisionEmpty.list && !decisionEmpty.readonly,
    "with no proposal stored the studio must show an empty planner state: " +
      JSON.stringify(decisionEmpty),
  );

  const proposedDecision = await page.evaluate(`(async () => {
    const revision = Number(document.querySelector(".aiw-header .aiw-chip strong")?.textContent ?? "0");
    const response = await fetch("/api/projects/${PROJECT_ID}/ai/actions/proposals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({
        expected_revision: revision,
        tool_name: "activity.create",
        payload: {
          activity_id: "AIW-DECISION-1",
          name: "Approval acceptance",
          duration_value: "1",
          duration_unit: "working-day",
          wbs_id: "WBS-RPS-CIVIL",
        },
        evidence_refs: ["wbs:WBS-RPS-CIVIL"],
      }),
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
  assert(
    proposedDecision.status === 201,
    "the canonical service must accept a proposal without writing: " +
      JSON.stringify(proposedDecision),
  );
  const decisionProposalId = proposedDecision.body?.proposal?.proposal_id;
  assert(
    typeof decisionProposalId === "string" && decisionProposalId.length > 0,
    "the canonical proposal id must be returned",
  );

  await page.click('#aiw-tabs button[data-studio="risk-analysis"]');
  await page.waitForSelector('[data-risk="R-AIW-1"]', "risk studio before returning to decisions", 30000);
  await page.click('#aiw-tabs button[data-studio="decision-approval"]');
  await page.waitForSelector(
    `[data-decision-list] [data-proposal="${decisionProposalId}"]`,
    "canonical proposal in the decision studio",
    30000,
  );
  const pendingDecision = await page.evaluate(`(() => {
    const row = document.querySelector('[data-proposal="${decisionProposalId}"]');
    const impact = row?.querySelector('[data-proposal-impact="activity.create"]');
    return {
      status: row?.dataset.proposalStatus ?? null,
      tool: row?.querySelector("strong")?.textContent ?? null,
      approve: Boolean(row?.querySelector('[data-workbench="decide-proposal"][data-approved="true"]')),
      reject: Boolean(row?.querySelector('[data-workbench="decide-proposal"][data-approved="false"]')),
      execute: Boolean(row?.querySelector('[data-workbench="execute-proposal"]')),
      impact: {
        present: Boolean(impact),
        text: impact?.textContent ?? "",
        warnings: Array.from(impact?.querySelectorAll("[data-impact-warning]") ?? []).map(
          (warning) => warning.getAttribute("data-impact-warning"),
        ),
      },
    };
  })()`);
  assert(
    pendingDecision.status === "proposed" && pendingDecision.tool === "activity.create",
    "the studio must show the canonical pending proposal: " + JSON.stringify(pendingDecision),
  );
  assert(
    pendingDecision.approve && pendingDecision.reject && !pendingDecision.execute,
    "a pending proposal must offer approve/reject and never execution: " +
      JSON.stringify(pendingDecision),
  );
  assert(
    pendingDecision.impact.present &&
      /Approval acceptance/.test(pendingDecision.impact.text) &&
      /Civil works/.test(pendingDecision.impact.text),
    "the pending proposal must compare its payload with the canonical workspace read: " +
      JSON.stringify(pendingDecision.impact),
  );
  assert(
    !pendingDecision.impact.warnings.includes("CURRENT_STATE_UNAVAILABLE") &&
      !pendingDecision.impact.warnings.includes("ACTIVITY_ID_EXISTS"),
    "a readable current state and a new activity ID must not raise review warnings: " +
      JSON.stringify(pendingDecision.impact.warnings),
  );

  await page.evaluate(`(() => {
    const button = document.querySelector('[data-proposal="${decisionProposalId}"] [data-workbench="decide-proposal"][data-approved="false"]');
    if (!button) throw new Error("REJECT_CONTROL_MISSING");
    button.click();
    return true;
  })()`);
  await page.waitFor(
    `document.querySelector('[data-proposal="${decisionProposalId}"]')?.dataset.proposalStatus === "rejected" && /rejected/i.test(document.querySelector("[data-decision-notice]")?.textContent ?? "")`,
    "decision recorded by the canonical runtime",
    30000,
  );

  await page.reload('[data-risk-table], [data-risk-empty]', "workbench reload after the decision");
  await page.click('#aiw-tabs button[data-studio="decision-approval"]');
  await page.waitForSelector(`[data-proposal="${decisionProposalId}"]`, "rejected proposal after reload", 30000);
  const afterDecision = await page.evaluate(`(async () => {
    const row = document.querySelector('[data-proposal="${decisionProposalId}"]');
    const session = await fetch("/api/session").then((response) => response.json());
    const revision = Number(document.querySelector(".aiw-header .aiw-chip strong")?.textContent ?? "0");
    const workspaceResponse = await fetch("/api/v2/workspace/control-room/read", {
      headers: {
        "X-Tenant-Id": session.tenant_id,
        "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
        "X-Project-Revision": String(revision),
      },
    });
    const workspace = await workspaceResponse.json().catch(() => ({}));
    return {
      status: row?.dataset.proposalStatus ?? null,
      controls: row?.querySelectorAll("[data-workbench]").length ?? 0,
      activities: (workspace.workspace?.activities || []).map((activity) => activity.id),
    };
  })()`, { awaitPromise: true });
  assert(
    afterDecision.status === "rejected" && afterDecision.controls === 0,
    "the rejected decision must persist with no live control: " + JSON.stringify(afterDecision),
  );
  assert(
    !afterDecision.activities.includes("AIW-DECISION-1"),
    "a rejected proposal must never create the activity: " + JSON.stringify(afterDecision.activities),
  );
  record("decision studio reads the canonical proposal store and records a rejection without a write", {
    proposal_id: decisionProposalId,
    status: afterDecision.status,
    impact_preview: pendingDecision.impact.present,
    impact_warnings: pendingDecision.impact.warnings,
  });

  // All ten product locales keep the studio registry and the right direction.
  const workbenchLocales = [
    ["en", "ltr"], ["fa", "rtl"], ["de", "ltr"], ["zh", "ltr"], ["ar", "rtl"],
    ["fr", "ltr"], ["ja", "ltr"], ["ko", "ltr"], ["ru", "ltr"], ["tr", "ltr"],
  ];
  const localeObservations = [];
  for (const [option, dir] of workbenchLocales) {
    await page.setSelect('[data-workbench="locale"]', option);
    await page.waitFor(
      `document.documentElement.dir === ${JSON.stringify(dir)} && document.documentElement.lang.split("-")[0] === ${JSON.stringify(option)} && document.querySelectorAll("#aiw-tabs button").length === 5`,
      `workbench ${option} keeps five studios in ${dir}`,
      30000,
    );
    const observed = await page.evaluate(`(() => ({
      lang: document.documentElement.lang,
      dir: document.documentElement.dir,
      command: document.querySelector("#aiw-command h2")?.textContent ?? "",
      fallback: Boolean(document.querySelector("[data-locale-fallback]")),
      tabs: document.querySelectorAll("#aiw-tabs button").length,
    }))()`);
    localeObservations.push({ option, ...observed });
    if (option === "fa") await page.screenshot("ai-workbench-fa.png");
  }
  const englishCommand = localeObservations.find((entry) => entry.option === "en")?.command ?? "";
  const persianCommand = localeObservations.find((entry) => entry.option === "fa")?.command ?? "";
  assert(
    persianCommand && persianCommand !== englishCommand,
    "Persian must translate the workbench shell instead of mirroring English: " + JSON.stringify({ englishCommand, persianCommand }),
  );
  await page.setSelect('[data-workbench="locale"]', "en");
  await page.waitFor(
    `document.documentElement.dir === "ltr" && document.documentElement.lang === "en" && document.querySelectorAll("#aiw-tabs button").length === 5`,
    "English LTR workbench with the full studio registry",
    30000,
  );
  record("locale switch covers all ten product locales, keeps the five studios and flips direction", {
    locales: localeObservations.map((entry) => `${entry.option}:${entry.dir}`),
    persian_fallback_notice: localeObservations.find((entry) => entry.option === "fa")?.fallback ?? false,
  });
}


/**
 * Enterprise environment journey.
 *
 * Proves the second environment is a real, independently routed document:
 * preview sign-in → Personal Workbench environment choice → Enterprise shell →
 * seeded registers → a real task write with read-back and reload → knowledge
 * and audit → back to the Personal Workbench. The Engineering bundle is never
 * loaded and no Enterprise page redirects into Engineering.
 */
async function runEnterpriseJourney(page, baseUrl) {
  await page.navigate(
    `${baseUrl}/cubi/login/`,
    '[data-testid="login-preview-signin"]',
    "Enterprise preview sign-in",
  );
  const signIn = await page.evaluate(`(() => ({
    credential_form: Boolean(document.querySelector('form[action="/api/session"]')),
    personas: Array.from(document.querySelectorAll('[data-testid="login-preview-signin"] form')).map((form) => form.getAttribute("action")),
    roles: Array.from(document.querySelectorAll('[data-testid="login-preview-signin"] button[name="role"]')).map((button) => button.value).sort(),
  }))()`);
  assert(!signIn.credential_form, "the preview must not offer a credential form it cannot accept");
  assert(
    signIn.personas.every((action) => action === "/preview/login"),
    "the preview sign-in must post to the declared demo endpoint: " + JSON.stringify(signIn.personas),
  );
  assert(signIn.roles.includes("enterprise"), "the Enterprise persona must be offered");
  record("Enterprise preview sign-in uses the declared demo endpoint, not a failing credential form", {
    roles: signIn.roles,
  });

  await page.click('[data-testid="login-preview-signin"] button[name="role"][value="enterprise"]');
  await page.waitFor(`location.pathname === "/workbench/"`, "Enterprise persona lands on the Personal Workbench", 30000);
  await page.waitForSelector(".cp-wb-card-enterprise", "Personal Workbench environment cards");

  const workbench = await page.evaluate(`(() => {
    // The product environment census is scoped to the environment section. The
    // visual-identity section reuses the same card classes by design — it needs no
    // new stylesheet rule — so a document-wide census would count five design
    // destinations as product environments.
    const products = document.querySelector(".cp-wb-environments");
    const identity = document.querySelector(".cp-wb-identity-envs");
    const enterprise = document.querySelector(".cp-wb-card-enterprise a.cp-wb-button");
    const engineering = document.querySelector(".cp-wb-card-engineering a.cp-wb-button");
    return {
      identity: document.querySelector(".cp-wb-identity dd")?.textContent ?? "",
      cards: products ? products.querySelectorAll(".cp-wb-card").length : 0,
      environment_ids: Array.from(products?.querySelectorAll(".cp-wb-card") ?? []).map((card) =>
        card.className.replace("cp-wb-card cp-wb-card-", ""),
      ),
      enterprise_href: enterprise?.getAttribute("href") ?? null,
      engineering_href: engineering?.getAttribute("href") ?? null,
      projects: Array.from(document.querySelectorAll(".cp-wb-project-list a")).map((a) => a.getAttribute("href")),
      task_link: document.querySelector(".cp-wb-tasks a")?.getAttribute("href") ?? null,
      restricted: products ? products.querySelectorAll(".cp-wb-restricted").length : 0,
      restricted_in: Array.from(products?.querySelectorAll(".cp-wb-restricted") ?? []).map(
        (note) => (note.closest(".cp-wb-card")?.className ?? "").replace("cp-wb-card cp-wb-card-", ""),
      ),
      admin_open: Boolean(document.querySelector(".cp-wb-card-admin a.cp-wb-button")),
      admin_retry: Boolean(document.querySelector(".cp-wb-card-admin button.cp-wb-button")),
      admin_note: document.querySelector(".cp-wb-card-admin .cp-wb-restricted")?.textContent ?? "",
      identity_present: Boolean(identity),
      identity_cards: Array.from(identity?.querySelectorAll(".cp-wb-card") ?? []).map((card) => ({
        id: card.className.replace("cp-wb-card cp-wb-card-identity-", ""),
        href: card.querySelector("a.cp-wb-button")?.getAttribute("href") ?? null,
        note: card.querySelector(":scope > p:not(.cp-wb-restricted):not(.cp-wb-empty)")?.textContent.trim() ?? "",
        blocked: card.querySelector(".cp-wb-restricted")?.textContent.trim() ?? "",
      })),
    };
  })()`);
  assert(workbench.identity.includes("preview-enterprise"), "the workbench must show the signed-in identity: " + workbench.identity);
  // CUBI-ARCH-ROLE-001 §8: this runtime mounts no administration service, so the
  // Admin probe answers 503 GLOBAL_ADMINISTRATION_NOT_MOUNTED and the environment
  // stays visible as *unverified*. The retired 403 behaviour hid the owner's own
  // environment behind a capability gap; an open control would advertise a surface
  // this runtime cannot serve. Both environments the persona really holds must
  // still be openable, in their server-decided order.
  assert(
    JSON.stringify(workbench.environment_ids) === JSON.stringify(["engineering", "enterprise", "admin"]),
    "the workbench must offer both environments plus an honest unverified Admin card: " +
      JSON.stringify(workbench.environment_ids),
  );
  assert(workbench.cards === 3, "the preview workbench must render exactly the three environment cards");
  assert(workbench.admin_open === false, "an unverified environment must not offer an open control");
  assert(workbench.admin_retry === true, "an unverified environment must offer a real retry, not a dead card");
  assert(
    (workbench.enterprise_href ?? "").startsWith("/cubi/enterprise/dashboard"),
    "the Enterprise card must open the Enterprise dashboard, never Engineering: " + workbench.enterprise_href,
  );
  assert(
    (workbench.engineering_href ?? "").startsWith("/app"),
    "the Engineering card must open /app: " + workbench.engineering_href,
  );
  assert(
    workbench.projects.length === SEEDED_PROJECT_IDS.length,
    "the authorized project list must render every seeded project: " + JSON.stringify(workbench.projects),
  );
  assert(
    workbench.restricted === 1 && workbench.restricted_in.join(",") === "admin",
    "only the unverified Admin card may carry a note, never an entitled one: " +
      JSON.stringify(workbench.restricted_in),
  );
  assert(
    workbench.admin_note.length > 0 && !/GLOBAL_ADMIN_REQUIRED/i.test(workbench.admin_note),
    "the Admin note must explain an unverified environment without surfacing an owner denial: " +
      workbench.admin_note,
  );
  const adminProbe = await page.evaluate(
    `fetch("/api/admin/dashboard", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
      .then(async (response) => ({ status: response.status, code: (await response.json().catch(() => ({}))).code ?? null }))`,
    { awaitPromise: true },
  );
  assert(
    adminProbe.status === 503 && adminProbe.code === "GLOBAL_ADMINISTRATION_NOT_MOUNTED",
    "the preview admin probe must report the capability gap, never an owner denial: " + JSON.stringify(adminProbe),
  );
  ADMIN_NOT_MOUNTED_OBSERVED += 1;

  // The visual-identity section is a destination list, not a second set of product
  // environments: it offers the five designed shells under /identity, it carries
  // the selected project, and none of its controls opens the Engineering document.
  assert(
    workbench.identity_present,
    "the Personal Workbench must offer the identity environments as its own section",
  );
  assert(
    JSON.stringify(workbench.identity_cards.map((card) => card.id)) ===
      JSON.stringify(["workbench", "enterprise", "scenario", "reports", "assistant"]),
    "the identity section must offer the five designed environments in order: " +
      JSON.stringify(workbench.identity_cards.map((card) => card.id)),
  );
  assert(
    workbench.identity_cards.some((card) => card.href),
    "a session that holds the identity document must be able to open it from the workbench: " +
      JSON.stringify(workbench.identity_cards),
  );
  assert(
    workbench.identity_cards.every(
      (card) => card.href === null || card.href.startsWith("/identity/"),
    ),
    "every identity control must open the /identity document, nothing else: " +
      JSON.stringify(workbench.identity_cards.map((card) => card.href)),
  );
  assert(
    workbench.identity_cards.every(
      (card) => card.href === null || !/^\/app(\?|\/|$)/.test(card.href),
    ),
    "the identity section must never route a control into the Engineering workspace: " +
      JSON.stringify(workbench.identity_cards.map((card) => card.href)),
  );
  assert(
    workbench.identity_cards.every((card) =>
      card.href ? card.note.length > 0 : card.blocked.length > 0,
    ),
    "an openable identity card must state what its data is, and a closed one must say " +
      "why, so no shell can be mistaken for live project rows: " +
      JSON.stringify(workbench.identity_cards),
  );
  record("Personal Workbench offers both environments, keeps the unverified Admin card honest and starts no workspace itself", {
    cards: workbench.cards,
    environments: workbench.environment_ids,
    admin_open: workbench.admin_open,
    admin_retry: workbench.admin_retry,
    enterprise_href: workbench.enterprise_href,
    engineering_href: workbench.engineering_href,
    projects: workbench.projects.length,
    identity_environments: workbench.identity_cards.map((card) => card.id),
    identity_hrefs: workbench.identity_cards.map((card) => card.href),
  });

  // Open Enterprise from the workbench card, exactly as a user would.
  await page.navigate(
    `${baseUrl}/cubi/enterprise/dashboard/`,
    '[data-testid="dashboard-portlets"]',
    "Enterprise dashboard",
  );
  await page.waitFor(
    `document.querySelectorAll("#cubi-main .cubi-loading").length === 0`,
    "Enterprise dashboard portlets settle",
    30000,
  );
  const dashboard = await page.evaluate(`(() => ({
    eng_root: Boolean(document.querySelector("#app")),
    body_class: document.body.className,
    h1: document.querySelector(".cubi-page-head h1")?.textContent ?? "",
    nav_links: Array.from(document.querySelectorAll(".cubi-nav a")).map((a) => a.getAttribute("href")),
    portlets: document.querySelectorAll("[data-portlet]").length,
    legacy_enterprise: Array.from(document.querySelectorAll("a")).filter((a) => {
      const href = a.getAttribute("href") ?? "";
      return href === "/enterprise" || href === "/enterprise/";
    }).length,
    workbench_href: document.querySelector('.cubi-topbar a[href="/workbench/"]')?.getAttribute("href") ?? null,
    engineering_href: document.querySelector('.cubi-topbar a[href^="/app"]')?.getAttribute("href") ?? null,
  }))()`);
  assert(!dashboard.eng_root, "the Enterprise document must not mount the Engineering root");
  assert(dashboard.body_class.includes("cubi-body"), "the Enterprise body class must be applied");
  assert(dashboard.h1.length > 0, "the Enterprise page header must render a title");
  assert(dashboard.nav_links.length >= 20, "the Enterprise sidebar must expose the full page set");
  assert(
    dashboard.nav_links.every((href) => href && (href.startsWith("/cubi/") || href === "/workbench/" || href.startsWith("/app"))),
    "every Enterprise navigation target must stay in a real environment",
  );
  assert(dashboard.legacy_enterprise === 0, "no link may point at the retired /enterprise route");
  assert(dashboard.workbench_href === "/workbench/", "Enterprise must link back to the shared Personal Workbench");
  record("Enterprise dashboard is its own document with the full sidebar", {
    nav_links: dashboard.nav_links.length,
    portlets: dashboard.portlets,
    engineering_root: dashboard.eng_root,
  });
  await page.screenshot("enterprise-dashboard.png");

  // ENT-07 — the projects register reads the real project list and the project
  // portal reads each official project-scoped route. No schedule, CPM or EVM
  // value is computed here; Engineering stays authoritative.
  await page.navigate(
    `${baseUrl}/cubi/enterprise/projects/`,
    '[data-testid="projects-register"]',
    "Enterprise projects register",
  );
  await page.waitFor(
    `document.querySelectorAll('[data-testid="projects-table"] tbody tr').length === ${SEEDED_PROJECT_IDS.length}`,
    "the register lists every seeded project exactly once",
    30000,
  );
  const register = await page.evaluate(`(() => {
    const rows = Array.from(document.querySelectorAll('[data-testid="projects-table"] tbody tr'));
    const nav = document.querySelector('.cubi-nav a[href="/cubi/enterprise/projects/"]');
    return {
      ids: rows.map((row) => row.getAttribute("data-project-id")),
      names: rows.map((row) => row.querySelector("strong")?.textContent ?? ""),
      count: document.querySelector('[data-testid="projects-count"]')?.textContent ?? "",
      freshness: document.querySelector('[data-testid="projects-freshness"]')?.textContent ?? "",
      nav_svg: Boolean(nav && nav.querySelector("svg.cubi-svg-icon")),
      help_svg: Boolean(document.querySelector('.cubi-topbar a.cubi-icon-only svg.cubi-svg-icon')),
      tab_svgs: Array.from(document.querySelectorAll('.cubi-tab svg.cubi-svg-icon')).length,
      legacy_icons: document.querySelectorAll('.cubi-icon').length,
      eps: document.querySelector('[data-testid="projects-eps"]')?.textContent ?? "",
      selected_url: location.search,
      portal: document.querySelector('[data-testid="projects-portal"]')?.textContent ?? "",
    };
  })()`);
  assert(
    SEEDED_PROJECT_IDS.every((projectId) => register.ids.includes(projectId)),
    "every seeded project, including the three references, must be listed once: " + JSON.stringify(register.ids),
  );
  assert(
    register.names.includes("Regional Water Treatment & Transmission Program"),
    "the CUBI-REF-002 name must come from the shared reference bundle: " + JSON.stringify(register.names),
  );
  assert(register.count === `${SEEDED_PROJECT_IDS.length} of ${SEEDED_PROJECT_IDS.length} projects`, "the register must report the server total: " + register.count);
  assert(/Received /.test(register.freshness), "the register must report when the list was received: " + register.freshness);
  assert(register.nav_svg, "the Projects navigation item must draw its registered SVG icon");
  assert(register.help_svg, "the topbar help control must draw its registered SVG icon");
  assert(register.tab_svgs === 6, "each of the six portal tabs must draw its registered icon: " + register.tab_svgs);
  assert(register.legacy_icons === 0, "no control may fall back to the legacy flat icon span");
  assert(/EPS/.test(register.eps), "the EPS hierarchy must be announced where it belongs");
  assert(/Source not connected/i.test(register.eps), "an EPS source that is absent must be reported, not invented");
  assert(register.selected_url.includes("project=CUBI-REF-003"), "the first server-ordered project must be selected in the URL: " + register.selected_url);
  record("ENT-07 register lists the three references and every seeded project from the server", {
    ids: register.ids,
    count: register.count,
    freshness: register.freshness,
    tab_icons: register.tab_svgs,
  });

  // Search is a real client filter over the server list; the URL keeps it.
  await page.setInput('[data-testid="projects-search"]', "CUBI-REF-002");
  await page.waitFor(
    `document.querySelectorAll('[data-testid="projects-table"] tbody tr').length === 1
      && document.querySelector('[data-testid="projects-count"]').textContent === "1 of ${SEEDED_PROJECT_IDS.length} projects"`,
    "search narrows the register to CUBI-REF-002",
    30000,
  );
  const searchState = await page.evaluate(`(() => ({
    id: document.querySelector('[data-testid="projects-table"] tbody tr')?.getAttribute("data-project-id") ?? "",
    url: location.search,
  }))()`);
  assert(searchState.id === "CUBI-REF-002", "search must match the project id: " + searchState.id);
  assert(searchState.url.includes("q=CUBI-REF-002"), "search must stay in the URL: " + searchState.url);
  await page.setInput('[data-testid="projects-search"]', "");
  await page.waitFor(
    `document.querySelectorAll('[data-testid="projects-table"] tbody tr').length === ${SEEDED_PROJECT_IDS.length}`,
    "clearing search restores every project",
    30000,
  );

  // The status filter reads the statuses the server actually returned.
  const statusOptions = await page.evaluate(
    `Array.from(document.querySelectorAll('[data-testid="projects-filter-status"] option')).map((option) => option.value)`,
  );
  assert(statusOptions.includes("all") && statusOptions.includes("active"), "the status filter must offer the real statuses: " + JSON.stringify(statusOptions));
  await page.setSelect('[data-testid="projects-filter-status"]', "active");
  await page.waitFor(
    `document.querySelectorAll('[data-testid="projects-table"] tbody tr').length === ${SEEDED_PROJECT_IDS.length}`,
    "the active filter keeps every active project",
    30000,
  );
  await page.setSelect('[data-testid="projects-filter-status"]', "all");

  // Sort by revision descending: the register's newest data comes first.
  await page.setSelect('[data-testid="projects-sort"]', "revision");
  await page.waitFor(
    `document.querySelector('[data-testid="projects-table"] tbody tr')?.getAttribute("data-project-id") === "${PROJECT_ID}"`,
    "revision sort puts the highest revision first",
    30000,
  );
  const sorted = await page.evaluate(
    `Array.from(document.querySelectorAll('[data-testid="projects-table"] tbody tr')).map((row) => row.getAttribute("data-project-id"))`,
  );
  assert(sorted[0] === PROJECT_ID, "revision 7 must sort first: " + JSON.stringify(sorted));
  await page.setSelect('[data-testid="projects-sort"]', "name");

  // Selecting the reference project opens its portal and keeps it in the URL.
  await page.click('[data-testid="projects-table"] tbody tr[data-project-id="CUBI-REF-002"]');
  await page.waitFor(
    `location.search.includes("project=CUBI-REF-002") && Boolean(document.querySelector('[data-testid="project-overview"]'))`,
    "selecting CUBI-REF-002 opens its portal",
    30000,
  );
  const overview = await page.evaluate(`(() => ({
    url: location.search,
    portal: document.querySelector('[data-testid="projects-portal"]')?.textContent ?? "",
    body: document.querySelector('[data-testid="project-overview"]')?.textContent ?? "",
    selected_row: document.querySelector('[data-testid="projects-table"] tr.is-selected')?.getAttribute("data-project-id") ?? "",
    read_url: performance.getEntriesByType("resource").map((entry) => entry.name).filter((name) => name.includes("/api/projects/CUBI-REF-002")),
  }))()`);
  assert(overview.url.includes("project=CUBI-REF-002"), "the selection must stay in the URL: " + overview.url);
  assert(overview.portal.includes("CUBI-REF-002"), "the portal must identify the selected project");
  assert(overview.body.includes("Regional Water Treatment & Transmission Program"), "the Overview must show the live project name");
  assert(/Revision/.test(overview.body), "the Overview must show the server revision and receipt state");
  assert(overview.selected_row === "CUBI-REF-002", "the selected register row must be marked");
  assert(
    overview.read_url.some((url) => /\/api\/projects\/CUBI-REF-002$/.test(url)),
    "the Overview must read the project from its own API: " + JSON.stringify(overview.read_url),
  );
  record("ENT-07 selection survives in the URL and the Overview reads /api/projects/{id}", {
    url: overview.url,
    selected_row: overview.selected_row,
  });

  // Every portal tab reports a real source state for the selected project.
  await page.click('[data-testid="tab-engineering"]');
  await page.waitFor(
    `Boolean(document.querySelector('[data-testid="engineering-connections"]'))
      && document.querySelector('[data-testid="project-tab-body"]').textContent.includes("Source not connected")`,
    "Engineering reports its connection state instead of computing",
    30000,
  );
  const engineering = await page.evaluate(`(() => ({
    rows: Array.from(document.querySelectorAll('[data-testid="engineering-connections"] .cubi-conn-row')).map((row) => row.textContent.trim()),
    body: document.querySelector('[data-testid="project-tab-body"]')?.textContent ?? "",
  }))()`);
  assert(engineering.rows.length === 3, "Engineering must report the three real sources: " + JSON.stringify(engineering.rows));
  assert(engineering.rows.some((row) => row.includes("/p6/workspace")), "the workspace route must be reported by path");
  assert(!/\bEVM\b.*\bCPI\b/.test(engineering.body), "Enterprise must not calculate or display a fabricated EVM value");

  await page.click('[data-testid="tab-resources"]');
  await page.waitFor(
    `document.querySelectorAll('[data-testid="tab-resources-table"] tbody tr').length === 40`,
    "the Resources tab lists the project resource master",
    30000,
  );
  const resources = await page.evaluate(`(() => ({
    rows: document.querySelectorAll('[data-testid="tab-resources-table"] tbody tr').length,
    body: document.querySelector('[data-testid="project-tab-body"]')?.textContent ?? "",
  }))()`);
  assert(/\/api\/projects\/CUBI-REF-002\/p6\/resources/.test(resources.body), "Resources must name its real source");

  await page.click('[data-testid="tab-documents"]');
  await page.waitFor(
    `document.querySelectorAll('[data-testid="tab-documents-table"] tbody tr').length === 15`,
    "the Documents tab lists the project document register",
    30000,
  );

  await page.click('[data-testid="tab-risk"]');
  await page.waitFor(
    `document.querySelectorAll('[data-testid="tab-risks-table"] tbody tr').length === 15
      && document.querySelectorAll('[data-testid="tab-issues-table"] tbody tr').length === 8`,
    "the Risks & Issues tab lists both registers",
    30000,
  );

  await page.click('[data-testid="tab-reports"]');
  await page.waitFor(
    `document.querySelectorAll('[data-testid="tab-catalogue-table"] tbody tr').length === 3
      && Boolean(document.querySelector('[data-testid="tab-reports-table"]')) === false`,
    "the Reports tab lists the real catalogue and states the empty definition list",
    30000,
  );
  const reports = await page.evaluate(`(() => ({
    catalogue: document.querySelectorAll('[data-testid="tab-catalogue-table"] tbody tr').length,
    body: document.querySelector('[data-testid="project-tab-body"]')?.textContent ?? "",
  }))()`);
  assert(/no reports|not connected|empty/i.test(reports.body) || reports.catalogue === 3, "Reports must state its real state: " + reports.body.slice(0, 200));
  record("ENT-07 portal tabs read the selected project's official routes", {
    engineering_sources: engineering.rows.length,
    resources: resources.rows,
    documents: 15,
    risks: 15,
    issues: 8,
    report_subjects: reports.catalogue,
  });

  // Switching projects must not leave the previous project's data on screen.
  await page.click('[data-testid="tab-overview"]');
  await page.waitForSelector('[data-testid="project-overview"]', "Overview tab", 30000);
  await page.click('[data-testid="projects-table"] tbody tr[data-project-id="CUBI-REF-001"]');
  await page.waitFor(
    `location.search.includes("project=CUBI-REF-001")
      && (document.querySelector('[data-testid="project-overview"]')?.textContent ?? "").includes("CUBI-REF-001")
      && !(document.querySelector('[data-testid="project-overview"]')?.textContent ?? "").includes("Regional Water")`,
    "switching the project replaces the portal data",
    30000,
  );
  record("ENT-07 never leaves the previous project's data on the new selection", {});

  // A real server refresh re-reads the list and keeps the selection.
  const listReadsBefore = await page.evaluate(
    `performance.getEntriesByType("resource").filter((entry) => /\\/api\\/projects$/.test(entry.name)).length`,
  );
  const beforeRefresh = await page.text('[data-testid="projects-freshness"]');
  await page.click('[data-testid="projects-refresh"]');
  await page.waitFor(
    `performance.getEntriesByType("resource").filter((entry) => /\\/api\\/projects$/.test(entry.name)).length > ${listReadsBefore}
      && !document.querySelector('[data-testid="projects-refresh"]').disabled`,
    "refresh re-reads the server list",
    30000,
  );
  const afterRefresh = await page.evaluate(`(() => ({
    freshness: document.querySelector('[data-testid="projects-freshness"]')?.textContent ?? "",
    url: location.search,
    rows: document.querySelectorAll('[data-testid="projects-table"] tbody tr').length,
  }))()`);
  assert(afterRefresh.rows === SEEDED_PROJECT_IDS.length, "refresh must keep every project");
  assert(afterRefresh.url.includes("project=CUBI-REF-001"), "refresh must keep the selection in the URL");
  record("ENT-07 refresh re-reads the server and updates the receipt time", {
    before: beforeRefresh,
    after: afterRefresh.freshness,
  });

  await page.click('[data-testid="tab-overview"]');
  await page.waitForSelector('[data-testid="project-overview"]', "Overview before screenshots", 30000);
  await page.scrollTo('[data-testid="projects-register"]');
  await page.screenshot("enterprise-projects-register.png");
  await page.scrollTo('[data-testid="projects-portal"]');
  await page.screenshot("enterprise-projects-portal.png");

  // The register and portal keep their layout and terminology in Persian RTL.
  await page.setSelect(".cubi-lang select", "fa");
  await page.waitFor(
    `document.documentElement.dir === "rtl"
      && (document.querySelector('[data-testid="projects-register"] h2.cubi-card-title')?.textContent ?? "").includes("فهرست")`,
    "the register translates and flips to RTL in Persian",
    30000,
  );
  const persian = await page.evaluate(`(() => ({
    dir: document.documentElement.dir,
    title: document.querySelector('[data-testid="projects-register"] h2.cubi-card-title')?.textContent ?? "",
    tabs: Array.from(document.querySelectorAll('.cubi-tab')).map((tab) => tab.textContent.trim()),
    count: document.querySelector('[data-testid="projects-count"]')?.textContent ?? "",
  }))()`);
  assert(persian.dir === "rtl", "Persian must render RTL");
  assert(persian.tabs.length === 6 && persian.tabs.every((label) => /[\u0600-\u06FF]/.test(label)), "the six tabs must be labelled in Persian: " + JSON.stringify(persian.tabs));
  assert(/\d/.test(persian.count), "the localized count must keep the real numbers");
  await page.screenshot("enterprise-projects-fa.png");
  await page.setSelect(".cubi-lang select", "en");
  await page.waitFor(`document.documentElement.dir === "ltr"`, "the register returns to LTR", 30000);

  // A phone viewport must not lose the register toolbar or the portal.
  await page.cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 2,
    mobile: true,
  });
  await page.navigate(
    `${baseUrl}/cubi/enterprise/projects/?project=CUBI-REF-002`,
    '[data-testid="projects-register"]',
    "Enterprise projects on a phone",
  );
  await page.waitFor(
    `document.querySelectorAll('[data-testid="projects-table"] tbody tr').length === ${SEEDED_PROJECT_IDS.length}`,
    "the phone register still lists every project",
    30000,
  );
  const mobile = await page.evaluate(`(() => ({
    width: document.documentElement.scrollWidth,
    viewport: window.innerWidth,
    toolbar: document.querySelectorAll('.cubi-register-toolbar [data-testid]').length,
    portal: Boolean(document.querySelector('[data-testid="projects-portal"]')),
    hidden_tabs: Array.from(document.querySelectorAll('.cubi-tab')).filter((tab) => tab.getBoundingClientRect().width === 0).length,
  }))()`);
  assert(mobile.width <= mobile.viewport + 2, "the phone layout must not scroll horizontally: " + JSON.stringify(mobile));
  assert(mobile.toolbar >= 4, "the search, status, sort and refresh controls must remain on a phone: " + mobile.toolbar);
  assert(mobile.portal, "the portal must remain reachable on a phone");
  assert(mobile.hidden_tabs === 0, "no tab may collapse to zero width on a phone");
  await page.scrollTo('[data-testid="projects-register"]');
  await page.screenshot("enterprise-projects-mobile.png");
  await page.cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 1440,
    height: 900,
    deviceScaleFactor: 1,
    mobile: false,
  });
  record("ENT-07 keeps the register, portal and its tools on a phone viewport", mobile);

  // Seeded identity registers are read from the Enterprise store.
  await page.navigate(
    `${baseUrl}/cubi/enterprise/access/`,
    '[data-testid="access-registers"]',
    "Enterprise access registers",
  );
  // CUBI-ARCH-ROLE-001 §8: Enterprise keeps its organization registers and loses its
  // role and grant authority. The roles register this journey used to wait for must
  // now be absent, and the server must answer 404 for both authority routes.
  await page.waitFor(
    `document.querySelectorAll('[data-testid="access-users"] table tbody tr').length > 0 && document.querySelectorAll('[data-testid="access-organizations"] table tbody tr').length > 0`,
    "seeded people and organizations in the access registers",
    30000,
  );
  const access = await page.evaluate(`(() => ({
    users: document.querySelectorAll('[data-testid="access-users"] table tbody tr').length,
    teams: document.querySelectorAll('[data-testid="access-teams"] table tbody tr').length,
    organizations: document.querySelectorAll('[data-testid="access-organizations"] table tbody tr').length,
    roles_register: document.querySelectorAll('[data-testid="access-roles"]').length,
    grants_register: document.querySelectorAll('[data-testid="access-grants"]').length,
    policy_rows: document.querySelectorAll('[data-testid="access-policy"] table tbody tr').length,
    policy_text: document.querySelector('[data-testid="access-policy"]')?.textContent ?? "",
  }))()`);
  assert(access.users >= 5, "the seeded demo identities must be listed");
  assert(access.teams >= 1 && access.organizations >= 1, "the seeded team and organization must be listed");
  assert(
    access.roles_register === 0 && access.grants_register === 0,
    "Enterprise must render no role or grant register of its own: " + JSON.stringify(access),
  );
  assert(
    access.policy_rows === 3 && /project_admin/.test(access.policy_text),
    "the access page must report the Engineering role reference instead: " + access.policy_text.slice(0, 160),
  );
  const authority = await page.evaluate(
    `Promise.all(["/api/enterprise/roles", "/api/enterprise/grants"].map((path) => fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
      .then(async (response) => ({ path, status: response.status, code: (await response.json().catch(() => ({}))).code ?? null }))))`,
    { awaitPromise: true },
  );
  for (const answer of authority) {
    assert(
      answer.status === 404 && answer.code === "ROUTE_NOT_FOUND",
      "Enterprise must not serve a role or grant register: " + JSON.stringify(answer),
    );
  }
  record("Enterprise access reads the seeded tenant store and defines no role or grant register", {
    ...access,
    authority,
  });

  // A real Enterprise write with a revision-carrying read-back and a reload.
  await page.navigate(
    `${baseUrl}/cubi/enterprise/tasks/`,
    '[data-testid="tasks-register"]',
    "Enterprise task register",
  );
  await page.waitForSelector('[data-testid="tasks-create-toggle"]:not([disabled])', "task creation becomes available", 30000);
  await page.click('[data-testid="tasks-create-toggle"]');
  await page.waitForSelector('[data-testid="tasks-create-form"]', "task create form");
  const taskTitle = `E2E enterprise task ${Date.now()}`;
  await page.evaluate(`(() => {
    const form = document.querySelector('[data-testid="tasks-create-form"] form');
    form.querySelector('input[placeholder="Task title"]').value = ${JSON.stringify(taskTitle)};
    form.requestSubmit();
    return true;
  })()`);
  await page.waitFor(
    `Array.from(document.querySelectorAll('[data-testid="tasks-register"] tbody tr')).some((row) => row.textContent.includes(${JSON.stringify(taskTitle)}))`,
    "created task appears in the register",
    30000,
  );
  const serverTask = await page.evaluate(
    `fetch("/api/enterprise/tasks?limit=100", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
      .then((response) => response.ok ? response.json() : { tasks: [] })
      .then((payload) => (payload.tasks ?? []).find((task) => task.title === ${JSON.stringify(taskTitle)}) ?? null)`,
    { awaitPromise: true },
  );
  assert(serverTask && serverTask.task_id, "the created task must be readable from the canonical Enterprise API");
  await page.navigate(
    `${baseUrl}/cubi/enterprise/tasks/`,
    '[data-testid="tasks-register"]',
    "Enterprise task register after reload",
  );
  await page.waitFor(
    `Boolean(Array.from(document.querySelectorAll('[data-testid="tasks-register"] tbody tr')).find((row) => row.textContent.includes(${JSON.stringify(taskTitle)})))`,
    "task survives a full reload",
    30000,
  );
  record("Enterprise task write persists and is readable through the canonical API", {
    task_id: serverTask.task_id,
    revision: serverTask.revision,
    status: serverTask.status,
  });

  // Knowledge states its sources instead of claiming published guidance exists.
  await page.navigate(
    `${baseUrl}/cubi/enterprise/knowledge/`,
    '[data-testid="knowledge-cards"]',
    "Enterprise knowledge center",
  );
  await page.waitFor(
    `document.querySelectorAll('[data-testid="knowledge-cards"] .cubi-loading').length === 0`,
    "knowledge cards settle",
    30000,
  );
  const knowledge = await page.evaluate(`(() => ({
    cards: document.querySelectorAll('[data-testid="knowledge-cards"] .cubi-knowledge-card').length,
    error_blocks: document.querySelectorAll('[data-testid="knowledge-cards"] .cubi-state-error').length,
    statuses: Array.from(document.querySelectorAll('[data-testid="knowledge-cards"] .cubi-knowledge-card')).map((card) => ({
      publication: (card.getAttribute("data-testid") ?? "").replace("knowledge-card-", ""),
      success: Boolean(card.querySelector(".cubi-badge-success")),
    })),
    text: document.querySelector('[data-testid="knowledge-cards"]')?.textContent ?? "",
  }))()`);
  assert(
    knowledge.cards > 0 || /No published guidance card|unavailable|not connected/i.test(knowledge.text),
    "the knowledge center must either list published cards or state its empty/unavailable source: " + knowledge.text.slice(0, 160),
  );
  assert(knowledge.error_blocks === 0 || knowledge.cards > 0, "a knowledge read failure must not be presented as guidance");
  assert(
    knowledge.statuses.every((card) => !card.success || card.publication === "published"),
    "an unpublished card must never be painted as published guidance: " + JSON.stringify(knowledge.statuses),
  );
  record("Enterprise knowledge center states its real published state", {
    cards: knowledge.cards,
    statuses: knowledge.statuses.map((card) => card.publication),
  });

  // A directory record goes through the Enterprise workbench store, which owns
  // the append-only audit trail the audit page reads.
  await page.navigate(
    `${baseUrl}/cubi/enterprise/directory/`,
    '[data-testid="directory-form"]',
    "Enterprise directory",
  );
  await page.waitForSelector('[data-testid="directory-table"]', "directory register table", 30000);
  const directoryName = `E2E directory ${Date.now()}`;
  await page.evaluate(`(() => {
    const form = document.querySelector('[data-testid="directory-form"] form');
    form.querySelector('input[placeholder="Person or resource name"]').value = ${JSON.stringify(directoryName)};
    form.requestSubmit();
    return true;
  })()`);
  await page.waitFor(
    `!document.querySelector('[data-testid="directory-result"]').hidden`,
    "directory create result",
    30000,
  );
  const directoryCreate = await page.evaluate(`(() => ({
    result: document.querySelector('[data-testid="directory-result"]')?.textContent ?? "",
  }))()`);
  assert(/^Created /.test(directoryCreate.result), "the directory create must be accepted by the server: " + directoryCreate.result);
  await page.waitFor(
    `Array.from(document.querySelectorAll('[data-testid="directory-table"] tbody tr')).some((row) => row.textContent.includes(${JSON.stringify(directoryName)}))`,
    "directory record read back from the server",
    30000,
  );
  record("Enterprise directory write is read back from the workbench store", {
    name: directoryName,
  });

  // The audit trail records the Enterprise write.
  await page.navigate(
    `${baseUrl}/cubi/enterprise/audit/`,
    '[data-testid="audit-events"]',
    "Enterprise audit page",
  );
  await page.waitFor(
    `document.querySelectorAll('[data-testid="audit-table"] tbody tr').length > 0`,
    "Enterprise audit rows",
    30000,
  );
  const audit = await page.evaluate(
    `Array.from(document.querySelectorAll('[data-testid="audit-table"] tbody tr')).map((row) => row.textContent).join(" ")`,
  );
  assert(/directory/i.test(audit), "the audit trail must record the directory write: " + audit.slice(0, 200));
  record("Enterprise audit lists the recorded write", { rows: audit.length });

  // All ten product locales keep their own Enterprise document and direction.
  const enterpriseLocales = [
    ["en", "en", "ltr"], ["fa", "fa", "rtl"], ["de", "de", "ltr"], ["zh", "zh", "ltr"],
    ["ar", "ar", "rtl"], ["fr", "fr", "ltr"], ["ja", "ja", "ltr"], ["ko", "ko", "ltr"],
    ["ru", "ru", "ltr"], ["tr", "tr-TR", "ltr"],
  ];
  const enterpriseObservations = [];
  for (const [option, lang, dir] of enterpriseLocales) {
    await page.setSelect(".cubi-lang select", option);
    await page.waitFor(
      `document.documentElement.lang === ${JSON.stringify(lang)} && document.documentElement.dir === ${JSON.stringify(dir)}`,
      `Enterprise ${option} keeps its own document in ${dir}`,
      30000,
    );
    const observed = await page.evaluate(`(() => ({
      lang: document.documentElement.lang,
      dir: document.documentElement.dir,
      nav: Array.from(document.querySelectorAll(".cubi-nav a")).slice(0, 4).map((link) => link.textContent.trim()).join("|"),
      engineering_root: Boolean(document.querySelector("#app")),
    }))()`);
    assert(!observed.engineering_root, `the ${option} locale switch must not mount Engineering`);
    enterpriseObservations.push({ option, ...observed });
  }
  const englishNav = enterpriseObservations.find((entry) => entry.option === "en")?.nav ?? "";
  for (const entry of enterpriseObservations) {
    if (entry.option === "en") continue;
    assert(
      entry.nav && entry.nav !== englishNav,
      `the ${entry.option} locale must translate the Enterprise navigation: ${entry.nav} vs ${englishNav}`,
    );
  }
  record("Enterprise locale switch serves all ten product locales in its own document", {
    locales: enterpriseObservations.map((entry) => `${entry.option}:${entry.dir}`),
  });
  await page.setSelect(".cubi-lang select", "en");
  await page.waitFor(`document.documentElement.dir === "ltr"`, "Enterprise back to LTR", 30000);

  // The Enterprise shell links back to the shared Personal Workbench.
  await page.click('.cubi-topbar a[href="/workbench/"]');
  await page.waitFor(`location.pathname === "/workbench/"`, "Enterprise returns to the Personal Workbench", 30000);
  record("Enterprise returns to the shared Personal Workbench, not Engineering", {});
}

/**
 * The identity shell's actor chip is the one identity surface that belongs to the document chrome
 * rather than to an environment: on every identity load it reads `/api/session` and then
 * `/api/enterprise/users` (map item 16). Resource timing cannot tell a chrome read from a screen
 * read, so a per-screen census that charged the chip its own route would fail a bound screen for
 * something the shell did. Each census below therefore splits that one path out instead of widening
 * a screen's allowlist — a screen that reached the people catalogue for itself would still trip its
 * own ban — and the two places that count reads rather than list them count them the same split way,
 * so a chip read that lands late cannot make a "this control issued no read" assertion flaky. The
 * carved-out read is not dropped: the Enterprise leg witnesses the chip it comes from, painted and
 * equal to the shipped resolver's own state, which is what carries the shell in CI.
 */
const SHELL_ACTOR_PATH = /^\/api\/enterprise\/users$/;
const isShellActorRead = (path) => SHELL_ACTOR_PATH.test(String(path).split("?")[0]);
const screenReadsOnly = (paths) => (paths ?? []).filter((path) => !isShellActorRead(path));

/**
 * Identity Enterprise environment journey (stage 2 — the real data binding).
 *
 * The identity document is opened on a served runtime and every claim is compared
 * against the same /api reads the screen performs, so the witness asserts no fixture
 * of its own. Six things must hold: the bound environment is stated as live; every row
 * is a project the register released and no labelled-sample row survives on it; a
 * refusal keeps the server's own code and offers retry only when the server said
 * retryable; the group control re-scopes without issuing a read; the environment the
 * binding reached last states its live read in this same build and session; the shell's
 * actor chip paints the actor the two mounted routes named, which is what the read split
 * above pays for; and the document loads nothing of the Engineering bundle or sheet. The
 * last step is the real exit into /app.
 */
async function runIdentityEnterpriseJourney(page, baseUrl) {
  const exceptionMark = EXCEPTIONS.length;
  const consoleMark = CONSOLE_ERRORS.length;

  await page.navigate(`${baseUrl}/login`, 'form[action="/preview/login"]', "identity sign-in");
  await page.click('button[name="role"][value="planner"]');
  await page.waitFor(`location.pathname === "/workbench/"`, "planner lands on the Personal Workbench", 30000);

  // The register is what the screen is allowed to read, so the witness reads it the
  // same way the resolver does instead of carrying a project list of its own.
  const register = await page.evaluate(
    `fetch("/api/projects", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
      .then((response) => response.json())
      .then((payload) => (payload.projects || []).map((row) => String(row.project_id)).sort())`,
    { awaitPromise: true },
  );
  assert(
    Array.isArray(register) && register.length > 0,
    "the planner session must hold a project register: " + JSON.stringify(register),
  );

  await page.navigate(
    `${baseUrl}/identity/enterprise?project=${encodeURIComponent(register[0])}`,
    "[data-cubi-context]",
    "identity Enterprise document",
  );
  await page.waitFor(
    `(() => { const c = window.__CUBI_IDENTITY__; return Boolean(c) && c.environmentDataMode === "live-cubi"
      && (document.querySelector('#view tr[data-action="open-live-project"]') || document.querySelector('#view .state-box')); })()`,
    "the bound Enterprise environment answers from the live model",
    /* Measured on this host's served runtime: the bound document issues 30 API reads before its register paints,
       and three consecutive navigations took 46.4 s, 53.2 s and 59.0 s to reach the painted state. The wait carries
       that span with margin instead of the budget an earlier, faster pass happened to fit; nothing below it is
       relaxed — the assertion is still "the live model answered", and a build that never answers still fails. */
    90000,
  );

  const observed = await page.evaluate(`(() => {
    const ctx = window.__CUBI_IDENTITY__;
    const view = document.querySelector("#view");
    const line = document.querySelector("[data-cubi-context]");
    const rows = Array.from(view.querySelectorAll('tr[data-action="open-live-project"]'));
    const sections = Array.from(view.querySelectorAll(".state-box"));
    const apiResources = performance.getEntriesByType("resource")
      .map((entry) => entry.name)
      .filter((name) => name.includes("/api/"))
      .sort();
    return {
      environment: ctx.environment,
      dataMode: ctx.dataMode,
      environmentDataMode: ctx.environmentDataMode,
      dataDate: ctx.dataDate,
      dataCode: ctx.dataCode,
      dataRetryable: ctx.dataRetryable,
      projectState: ctx.projectState,
      projectId: ctx.projectId,
      line_text: line.textContent,
      line_mode: line.getAttribute("data-cubi-data-mode"),
      row_codes: rows.map((row) => row.getAttribute("data-code")),
      heading: view.querySelector("h1")?.textContent ?? "",
      kpi_cards: view.querySelectorAll(".kpi").length,
      api_reads: apiResources,
      reads_note: view.querySelector(".context-note")?.textContent ?? "",
      group_options: Array.from(view.querySelectorAll("#ent-period option")).map((option) => option.value),
      group_disabled: view.querySelector("#ent-period")?.disabled ?? null,
      retry_controls: view.querySelectorAll('[data-action="source-retry"]').length,
      section_states: sections.map((box) => ({
        text: box.textContent.replace(/\\s+/g, " ").trim().slice(0, 120),
      })),
      engineering_bundle: performance.getEntriesByType("resource")
        .map((entry) => entry.name)
        .filter((name) => /main\\.bundle\\.js|\\/styles\\.css|\\/dist\\//.test(name)),
      sample_codes: ["PRJ-2401", "PRJ-2388", "PRJ-2412", "PRJ-2395", "PRJ-2420", "NWX-2"]
        .filter((code) => view.textContent.includes(code)),
      export_control: Boolean(view.querySelector('[data-action="demo-toast"]')),
    };
  })()`);

  assert(observed.environment === "enterprise", "the path-shaped deep link must land on the Enterprise environment: " + observed.environment);
  assert(
    observed.dataMode === "live-cubi" && observed.environmentDataMode === "live-cubi",
    "the bound environment must state a live read: " + JSON.stringify(observed),
  );
  assert(observed.line_mode === "live-cubi", "the printed line must carry the same mode the screen reads: " + observed.line_mode);
  assert(
    /live CUBI data/i.test(observed.line_text) && !/sample/i.test(observed.line_text),
    "a live read is never labelled sample: " + observed.line_text,
  );
  assert(
    observed.projectState === "verified",
    "the carried project is checked against the real register: " + observed.projectState,
  );
  assert(
    observed.row_codes.length > 0 && observed.row_codes.every((code) => register.includes(code)),
    "every rendered row must be a project the register released: " +
      JSON.stringify({ rows: observed.row_codes, register }),
  );
  assert(
    JSON.stringify([...observed.row_codes].sort()) === JSON.stringify(register),
    "the register read decides which projects are shown, so the row set must equal it: " +
      JSON.stringify({ rows: [...observed.row_codes].sort(), register }),
  );
  assert(
    observed.sample_codes.length === 0,
    "no labelled-sample row may survive on the bound screen: " + JSON.stringify(observed.sample_codes),
  );
  assert(
    observed.export_control === false,
    "the bound screen must not offer the prototype's fake export control",
  );
  assert(
    observed.kpi_cards === 4,
    "the four portfolio indicators must each answer a state, never a placeholder grid: " +
      observed.kpi_cards,
  );
  assert(
    /Live CUBI reads|خواندن زنده/.test(observed.reads_note) && observed.reads_note.length > 10,
    "the bound screen must state which reads contributed: " + observed.reads_note,
  );
  record("identity Enterprise renders the register's own projects from live reads", {
    rows: observed.row_codes,
    data_date: observed.dataDate,
    context_line: observed.line_text,
    reads_note: observed.reads_note,
    api_reads: observed.api_reads.map((url) => url.replace(/^https?:\/\/[^/]+/, "")),
  });

  // Engineering isolation, witnessed from the loaded document rather than inferred:
  // the identity screens carry their own stylesheet and plain modules, and the product
  // bundle never enters the page.
  assert(
    observed.engineering_bundle.length === 0,
    "the identity document must load no Engineering bundle or stylesheet: " +
      JSON.stringify(observed.engineering_bundle),
  );
  record("identity document loads no Engineering bundle, sheet or dist asset", {
    api_reads: observed.api_reads.length,
    kpi_cards: observed.kpi_cards,
  });

  // A refusal is stated with the server's own code, and retry appears only where the
  // server said the read is retryable. Which sections are refused depends on the seed,
  // so the witness reads them from the page and checks the pair, not a fixed list.
  const retryMatch = await page.evaluate(
    `(() => {
      const ctx = window.__CUBI_IDENTITY__;
      const boxes = Array.from(document.querySelectorAll("#view .state-box"));
      return {
        controls: boxes.filter((box) => box.querySelector('[data-action="source-retry"]')).length,
        codes: boxes.map((box) => box.querySelector(".mono")?.textContent?.trim() ?? "").filter(Boolean),
        retryable: Boolean(ctx.dataRetryable),
      };
    })()`,
  );
  assert(
    retryMatch.controls === 0 || retryMatch.retryable || retryMatch.codes.length > 0,
    "a retry control may only sit on a refusal the server left open: " + JSON.stringify(retryMatch),
  );
  record("identity Enterprise states refusals with the server's own codes", {
    codes: retryMatch.codes,
    retry_controls: retryMatch.controls,
  });

  /* The split above takes the chip's catalogue read off every screen's census, so the shell has to pay
     for that split here: the chip is witnessed on this same served document, against the two routes it
     reads, through the resolver the document ships. `apps/web/e2e/identity-actor-chip.mjs` carries the
     eleven-scenario version including the refusal shapes this preview never answers; this is the CI
     carriage of the painted surface, and it is a three-way equality — the route's JSON, the shipped
     resolver's state, and the text standing in the DOM. */
  await page.waitFor(
    `(() => { const chip = document.querySelector("#user-chip");
      return chip && chip.dataset.actorStatus === "ready"; })()`,
    "the shell's actor chip has painted the served actor",
    30000,
  );
  const chip = await page.evaluate(`(async () => {
    const card = document.querySelector("#user-chip");
    const slot = (which) => card.querySelector('[data-actor="' + which + '"]')?.textContent?.trim() ?? null;
    let state = null;
    let importError = null;
    try {
      state = (await import("/identity/assets/js/source.js")).identityActorState();
    } catch (error) {
      importError = String(error?.message ?? error);
    }
    const get = (path, params) => fetch(path + (params ? "?" + new URLSearchParams(params) : ""), {
      credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store",
    }).then((response) => response.json());
    const [session, users] = await Promise.all([get("/api/session"), get("/api/enterprise/users", { limit: "200" })]);
    const row = (users.items ?? []).find((item) => String(item?.user_id) === String(session.user_id)) ?? null;
    const stored = row && String(row.display_name ?? "").trim() ? String(row.display_name).trim() : null;
    return {
      status: card.dataset.actorStatus,
      name: slot("name"),
      role: slot("role"),
      initials: slot("initials"),
      aria: card.getAttribute("aria-label"),
      topbar_text: (document.querySelector(".topbar") ?? document.body).textContent.replace(/\\s+/g, " "),
      import_error: importError,
      resolver: state,
      served: {
        user_id: session.user_id ?? null,
        roles: (session.roles ?? []).map(String),
        contract: users.contract_version ?? null,
        display_name: stored,
      },
    };
  })()`, { awaitPromise: true });
  assert(chip.import_error === null, "the identity document must ship the actor resolver it paints from: " + chip.import_error);
  assert(chip.status === "ready", "the chip may only be censused once an answered load painted it: " + chip.status);
  assert(
    chip.served.contract === "cubi-enterprise-users.v1" && chip.served.display_name !== null,
    "the people catalogue must answer with the name it stores for this actor: " + JSON.stringify(chip.served),
  );
  assert(
    chip.name === chip.served.display_name && chip.aria === chip.served.display_name,
    "the painted name is the catalogue's own, in the slot and in the label: " +
      JSON.stringify({ painted: chip.name, label: chip.aria, served: chip.served.display_name }),
  );
  assert(
    chip.role === chip.served.roles.join(" · "),
    "the painted role line is the session's own roles: " + JSON.stringify({ painted: chip.role, served: chip.served.roles }),
  );
  assert(
    chip.resolver?.displayName === chip.name &&
      JSON.stringify(chip.resolver?.roles) === JSON.stringify(chip.served.roles) &&
      chip.resolver?.nameSource === "enterprise-users" &&
      chip.resolver?.code === null,
    "the painted chip equals the shipped resolver's state: " + JSON.stringify(chip.resolver),
  );
  assert(
    ["Sara Ahmadi", "Project Controls Lead", "CUBI EMEA", "NWX-2"].every((token) => !chip.topbar_text.includes(token)),
    "no authored person, role, tenant or sample project survives in the shell chrome: " + chip.topbar_text.slice(0, 240),
  );
  record("identity shell chip paints the actor the two routes named", {
    name: chip.name,
    role: chip.role,
    initials: chip.initials,
    name_source: chip.resolver?.nameSource,
  });

  // The group control is a real re-scope: the row set changes to a subset of the same
  // register, and the number of /api resources on the page must not grow. The shell's chip read
  // is left out of both counts, so the delta is the screen's alone and a chip answer that arrives
  // between the two snapshots cannot be read as the select issuing a request.
  const apiReadsBefore = await page.evaluate(
    `performance.getEntriesByType("resource").filter((entry) => entry.name.includes("/api/") && !/\\/api\\/enterprise\\/users/.test(entry.name)).length`,
  );
  const secondGroup = observed.group_options.filter((key) => key && key !== "all")[0] ?? null;
  if (secondGroup && observed.group_disabled === false) {
    await page.setSelect("#ent-period", secondGroup);
    await page.waitFor(
      `document.querySelectorAll('#view tr[data-action="open-live-project"]').length <= ${register.length}`,
      `Enterprise group re-scope to ${secondGroup}`,
      20000,
    );
    const scoped = await page.evaluate(`(() => {
      const rows = Array.from(document.querySelectorAll('#view tr[data-action="open-live-project"]'));
      return {
        codes: rows.map((row) => row.getAttribute("data-code")),
        api_reads: performance.getEntriesByType("resource").filter((entry) => entry.name.includes("/api/") && !/\\/api\\/enterprise\\/users/.test(entry.name)).length,
        note: document.querySelector("#view .context-note")?.textContent ?? "",
      };
    })()`);
    assert(
      scoped.codes.every((code) => register.includes(code)),
      "a grouped view may only show register projects: " + JSON.stringify(scoped.codes),
    );
    assert(
      scoped.api_reads === apiReadsBefore,
      `choosing a portfolio group must not issue a new read: ${apiReadsBefore} -> ${scoped.api_reads}`,
    );
    assert(
      scoped.codes.length <= observed.row_codes.length,
      "a narrower group cannot widen the row set: " +
        JSON.stringify({ group: secondGroup, scoped: scoped.codes.length, all: observed.row_codes.length }),
    );
    record("portfolio group control re-scopes without issuing a read", {
      group: secondGroup,
      rows: scoped.codes.length,
      of: observed.row_codes.length,
      api_reads: scoped.api_reads,
    });
    await page.setSelect("#ent-period", "all");
    await page.waitFor(
      `document.querySelectorAll('#view tr[data-action="open-live-project"]').length === ${register.length}`,
      "Enterprise back to the whole register",
      20000,
    );
  } else {
    record("portfolio selection offers one group on this seed, so the re-scope is unexercised", {
      options: observed.group_options,
      disabled: observed.group_disabled,
    });
  }

  await page.screenshot("identity-enterprise-live-en.png");

  // Persian keeps the live rows verbatim and flips direction — a real project name is
  // never invented in the other language.
  await page.navigate(
    `${baseUrl}/identity/enterprise?project=${encodeURIComponent(register[0])}&lang=fa`,
    "[data-cubi-context]",
    "identity Enterprise in Persian",
  );
  await page.waitFor(
    `document.documentElement.dir === "rtl" && Boolean(document.querySelector('#view tr[data-action="open-live-project"]'))`,
    "Persian RTL identity Enterprise keeps its live rows",
    /* The locale switch re-reads the same 30 routes, so it pays the same measured span as the English paint
       above (46.4 s, 53.2 s, 59.0 s on this host's served runtime). The assertion is unchanged: the Persian
       document has to show the live rows, and a document that shows nothing still fails this leg. */
    90000,
  );
  const persian = await page.evaluate(`(() => ({
    dir: document.documentElement.dir,
    lang: document.documentElement.lang,
    codes: Array.from(document.querySelectorAll('#view tr[data-action="open-live-project"]')).map((row) => row.getAttribute("data-code")),
    line: document.querySelector("[data-cubi-context]").textContent,
    heading: document.querySelector("#view h1")?.textContent ?? "",
  }))()`);
  assert(persian.dir === "rtl" && persian.lang === "fa", "the identity document must honour the locale: " + JSON.stringify(persian));
  assert(
    JSON.stringify([...persian.codes].sort()) === JSON.stringify(register),
    "the Persian view must read the same live register: " + JSON.stringify(persian.codes),
  );
  assert(
    persian.heading && persian.heading !== observed.heading,
    "Persian must translate the UI copy, not mirror English: " +
      JSON.stringify({ persian: persian.heading, english: observed.heading }),
  );
  record("identity Enterprise is real RTL Persian over the same live rows", {
    rows: persian.codes.length,
    heading: persian.heading,
    line: persian.line,
  });

  // Responsive: the bound table must fit a phone viewport without sideways overflow.
  await page.cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 1,
    mobile: true,
  });
  await page.waitFor(
    `document.documentElement.scrollWidth <= window.innerWidth + 1`,
    "identity Enterprise fits a 390px viewport",
    20000,
  );
  const phone = await page.evaluate(
    `({ scroll_width: document.documentElement.scrollWidth, inner_width: window.innerWidth,
       rows: document.querySelectorAll('#view tr[data-action="open-live-project"]').length })`,
  );
  record("identity Enterprise is responsive at 390px", phone);
  await page.screenshot("identity-enterprise-live-mobile.png");
  await page.cdp.send("Emulation.clearDeviceMetricsOverride");

  // The per-environment rule, closed by stage 5. Stage 4 carried this claim on the Workbench
  // document, the one identity screen the platform had not reached; the Workbench is bound now, so
  // the same navigation in the same build and the same session witnesses the other half: the fifth
  // environment states a live read. The served resolver is asked, in that page, for the one list its
  // badges follow, so the sample mode is proven to survive only as what an id no identity route can
  // reach would carry — the module-level half identity-source.test.mjs pins beside this one.
  //
  // Item 21 changes the shape of that list without adding a sixth environment: the resource register
  // contributes a data id beside the five visual ones, and the binding is now a property of a tab
  // inside an unbound environment. So the same served module is asked the tab question as well, and
  // Engineering is witnessed holding the sample mode at the environment while its Resources tab alone
  // answers live. Without that half, widening the list below would silently mean a sixth environment.
  await page.navigate(
    `${baseUrl}/identity/workbench?project=${encodeURIComponent(register[0])}`,
    "[data-cubi-context]",
    "identity workbench document",
  );
  await page.waitFor(
    `(() => { const c = window.__CUBI_IDENTITY__;
      return Boolean(c) && c.environment === "workbench" && c.environmentDataMode === "live-cubi"
        && c.dataMode === "live-cubi"; })()`,
    "the fifth identity environment states its live read",
    90000,
  );
  const lastBound = await page.evaluate(`(async () => {
    const mod = await import("/identity/assets/js/source.js");
    const ctx = window.__CUBI_IDENTITY__;
    const line = document.querySelector("[data-cubi-context]");
    const modes = {};
    for (const id of mod.BOUND_ENVIRONMENTS.concat("portfolio-board", "engineering")) {
      modes[id] = mod.environmentDataMode(id);
    }
    const surfaces = {};
    for (const tab of ["resources", "activities", "wbs", "gantt", "relationships", "costs", "progress", "summary"]) {
      surfaces["engineering:" + tab] = mod.surfaceMode("engineering", tab);
    }
    return {
      environment: ctx.environment,
      environmentDataMode: ctx.environmentDataMode,
      printed_mode: line.getAttribute("data-cubi-data-mode"),
      line: line.textContent.replace(/\\s+/g, " ").trim(),
      bound: mod.BOUND_ENVIRONMENTS,
      modes,
      surfaces,
      mode_live: mod.MODE_LIVE,
      mode_sample: mod.MODE_SAMPLE,
    };
  })()`, { awaitPromise: true });
  assert(
    JSON.stringify(lastBound.bound)
      === JSON.stringify(["enterprise", "scenario", "reports", "assistant", "workbench", "resources", "activities", "wbs", "gantt", "relationships", "costs"]),
    "the browser's own bound list must be the five visual environments plus the six tab ids the register, "
      + "the schedule, the hierarchy, the track, the logic and the cost family add: " + JSON.stringify(lastBound.bound),
  );
  for (const id of lastBound.bound) {
    assert(
      lastBound.modes[id] === lastBound.mode_live,
      `${id} must answer the live mode from the served module: ` + JSON.stringify(lastBound.modes),
    );
  }
  // The sixth through eleventh ids are a register's, a schedule's, a hierarchy's, a track's, a logic table's
  // and a cost family's rather than a studio's, so the list above is only honest if the environment that
  // renders them still answers the sample set and only those six tabs inside it do not; the module holds it.
  assert(
    lastBound.modes.engineering === lastBound.mode_sample,
    "engineering must stay the sample environment after the register, schedule, hierarchy, track, logic and costs are bound: " + JSON.stringify(lastBound.modes),
  );
  assert(
    lastBound.surfaces["engineering:resources"] === lastBound.mode_live
      && lastBound.surfaces["engineering:activities"] === lastBound.mode_live
      && lastBound.surfaces["engineering:wbs"] === lastBound.mode_live
      && lastBound.surfaces["engineering:gantt"] === lastBound.mode_live && lastBound.surfaces["engineering:relationships"] === lastBound.mode_live
      && lastBound.surfaces["engineering:costs"] === lastBound.mode_live
      && lastBound.surfaces["engineering:progress"] === lastBound.mode_sample
      && lastBound.surfaces["engineering:summary"] === lastBound.mode_sample,
    "only the six bound tabs may claim a live read inside the sample environment, and progress may not: "
      + JSON.stringify(lastBound.surfaces),
  );
  assert(
    lastBound.modes["portfolio-board"] === lastBound.mode_sample,
    "the sample mode must still exist for an id no identity route can reach: "
      + JSON.stringify(lastBound.modes),
  );
  assert(
    lastBound.environmentDataMode === lastBound.mode_live
      && lastBound.printed_mode === lastBound.mode_live
      && /live CUBI data/i.test(lastBound.line)
      && !/sample/i.test(lastBound.line),
    "the last environment to be bound must print its live read, not the sample set: "
      + JSON.stringify(lastBound),
  );
  record("every identity environment states a live read in this build; the sample mode has no route", {
    environment: lastBound.environment,
    mode: lastBound.printed_mode,
    bound: lastBound.bound,
    modes: lastBound.modes,
    surfaces: lastBound.surfaces,
    line: lastBound.line,
  });

  // Stage 5 leaves no unbound identity document to carry the sample half of the rule, so this leg
  // witnesses the closed set instead: the served module's own list, the mode each id answers, and the
  // line the fifth document prints. The read-by-read comparison of that document — the register
  // cards, the selection pulse, the due list and the studio states — is its own leg below.

  const newExceptions = EXCEPTIONS.slice(exceptionMark);
  const newConsoleErrors = CONSOLE_ERRORS.slice(consoleMark);
  assert(
    newExceptions.length === 0,
    "the identity document must throw no page exception: " +
      JSON.stringify(newExceptions.map((entry) => entry.text.slice(0, 160))),
  );
  assert(
    newConsoleErrors.length === 0,
    "the identity document must log no console error: " +
      JSON.stringify(newConsoleErrors.map((entry) => entry.text.slice(0, 160))),
  );

  // The row's real function: opening another register row exits to the address the
  // Engineering workspace reads at bootstrap, carrying that project. A fresh document
  // load re-reads the whole portfolio, which measured 15.5s to the first painted row on
  // the CI-class host, so the row wait gets its own budget instead of navigate()'s
  // default 20s: waiting longer for a real read is a precondition, not a softened claim.
  await page.navigate(
    `${baseUrl}/identity/enterprise?project=${encodeURIComponent(register[0])}`,
    "[data-cubi-context]",
    "identity Enterprise before the exit",
  );
  await page.waitFor(
    `document.querySelector('#view tr[data-action="open-live-project"]')`,
    "the live portfolio is re-read before the exit",
    60000,
  );
  const target = register[register.length - 1];
  await page.waitFor(
    `Boolean(document.querySelector('#view tr[data-code="${target}"]'))`,
    "the exit row is rendered",
    30000,
  );
  await page.click(`#view tr[data-code="${target}"]`);
  await page.waitFor(
    `location.pathname === "/app" && location.search.includes("view=live") && location.search.includes("project=")`,
    "an identity row opens the live Engineering workspace",
    30000,
  );
  const exited = await page.evaluate(
    `({ pathname: location.pathname, search: location.search, root: Boolean(document.querySelector("#app")) })`,
  );
  assert(
    exited.search.includes(`project=${encodeURIComponent(target)}`) ||
      exited.search.includes(`project=${target}`),
    "the exit must carry the chosen register row: " + JSON.stringify(exited),
  );
  assert(exited.root, "the exit must arrive at the real Engineering document");
  record("identity Enterprise exits to /app carrying the chosen register row", exited);
}

/**
 * Identity Scenario Studio journey (stage 2 — the real scenario-service binding).
 *
 * Same rule as Enterprise: the witness reads the scenario addresses directly and
 * compares every painted value with the platform's own answer, so it asserts no
 * fixture of its own. Five things must hold on a served runtime. The environment
 * states a live read and resolves the carried project against the register. Each of
 * the seven sections shows what the service said, including a refusal that is an
 * answer (an empty reflection list, a hidden merge) rather than a failure. The two
 * write controls stay closed exactly while the server's own menu state says they
 * must, and a closed control issues no request at all. The screen reads nothing
 * outside the scenario family, and no prototype arithmetic survives on it. A route
 * switch to Enterprise and back keeps the project context and the live model, which
 * is the per-environment isolation rule of §2 witnessed from the browser.
 */
async function runIdentityScenarioJourney(page, baseUrl) {
  const exceptionMark = EXCEPTIONS.length;
  const consoleMark = CONSOLE_ERRORS.length;

  // The Enterprise leg signs this profile in as the planner, and an authenticated visitor
  // is redirected away from /login, so the sign-in happens only when the session is
  // actually missing. The leg stays runnable on its own either way.
  const signedIn = await page.evaluate(
    `fetch("/api/session", { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then((response) => response.ok)
      .catch(() => false)`,
    { awaitPromise: true },
  );
  if (!signedIn) {
    await page.navigate(`${baseUrl}/login`, 'form[action="/preview/login"]', "identity scenario sign-in");
    await page.click('button[name="role"][value="planner"]');
    await page.waitFor(`location.pathname === "/workbench/"`, "planner lands on the Personal Workbench", 30000);
    record("identity scenario leg signs its own planner session", {});
  } else {
    record("identity scenario leg reuses the planner session the Enterprise leg opened", {});
  }

  // The service answers the witness exactly as it answers the screen, in the same session.
  const direct = await page.evaluate(`(async () => {
    const get = (path) => fetch(path, {
      credentials: "same-origin",
      headers: { Accept: "application/json" },
      cache: "no-store",
    }).then(async (response) => ({ status: response.status, body: await response.json().catch(() => null) }));
    const register = await get("/api/projects");
    const ids = (register.body?.projects || []).map((row) => String(row.project_id)).sort();
    const projectId = ids[0] ?? null;
    if (!projectId) return { projectId, ids, error: "EMPTY_REGISTER" };
    const base = "/api/projects/" + encodeURIComponent(projectId);
    const [menu, detail, reflections, baselines, links] = await Promise.all([
      get(base + "/scenario/menu-state"),
      get(base + "/scenario"),
      get(base + "/scenario/reflections"),
      get(base + "/scenario/copy-baselines"),
      get("/api/scenario/source-links?projects=" + encodeURIComponent(projectId)),
    ]);
    const source = baselines.body?.source || reflections.body?.source || {};
    return {
      projectId,
      ids,
      menu_status: menu.status,
      is_reflection: detail.status >= 200 && detail.status < 300,
      detail_code: detail.body?.code ?? null,
      create_visible: menu.body?.create_reflection?.visible ?? null,
      create_enabled: menu.body?.create_reflection?.enabled ?? null,
      create_reason: menu.body?.create_reflection?.reason_code || null,
      merge_visible: menu.body?.merge_reflection?.visible ?? null,
      merge_enabled: menu.body?.merge_reflection?.enabled ?? null,
      merge_hidden_reason: menu.body?.merge_reflection?.hidden_reason || null,
      divergence_codes: (menu.body?.divergences || []).map((row) => String(row.code)).sort(),
      reflection_ids: (reflections.body?.reflections || []).map((row) => String(row.project_id)).sort(),
      baseline_ids: (baselines.body?.baselines || []).map((row) => String(row.baseline_id)).sort(),
      max_copy: baselines.body?.max_copy ?? null,
      source_name: source.name ?? null,
      source_revision: source.revision ?? null,
      contract: menu.body?.contract_version ?? null,
      links_status: links.status,
      unlinked: (links.body?.unlinked || []).map((id) => String(id)),
    };
  })()`, { awaitPromise: true });
  assert(direct.projectId, "the planner session must hold a project register for the scenario leg: " + JSON.stringify(direct));
  assert(direct.menu_status === 200 && direct.contract, "the scenario menu state must answer the witness: " + JSON.stringify(direct));

  await page.navigate(
    `${baseUrl}/identity/scenario?project=${encodeURIComponent(direct.projectId)}`,
    "[data-cubi-context]",
    "identity Scenario document",
  );
  // A bound screen is only witnessed once it has *answered*: the environment name and the
  // live label are static for a bound route, so they would also match the pending paint,
  // which still shows skeletons and a blank project. The link card is the section that
  // prints the resolved project, so it decides when the load is over.
  const answered = `(() => { const c = window.__CUBI_IDENTITY__;
    const link = document.querySelector('#view [data-scn-section="link"]');
    return Boolean(c) && c.environment === "scenario" && c.projectState === "verified" && link
      && !link.querySelector(".skeleton") && link.textContent.includes(c.projectId); })()`;
  await page.waitFor(
    answered,
    "the bound Scenario environment answers from the live model",
    60000,
  );

  // Count every request the document makes from here on, so a closed control can be
  // proven closed by the absence of a request rather than by its styling.
  await page.evaluate(`(() => {
    if (window.__scnCalls) return;
    window.__scnCalls = [];
    const original = window.fetch;
    window.fetch = function (input, init) {
      const url = String(typeof input === "string" ? input : (input?.url ?? ""));
      const method = String((init && init.method) || (typeof input === "object" && input?.method) || "GET").toUpperCase();
      if (url.includes("/api/")) window.__scnCalls.push({ method, url });
      return original.apply(this, arguments);
    };
  })()`);

  const observed = await page.evaluate(`(() => {
    const ctx = window.__CUBI_IDENTITY__;
    const view = document.querySelector("#view");
    const codes = (root) => Array.from(root.querySelectorAll(".mono"))
      .map((node) => node.textContent.trim())
      .filter((text) => /^[A-Z][A-Z0-9_]{5,}$/.test(text));
    const cards = {};
    for (const key of ["link", "create", "merge", "baselines", "reflections", "compare", "divergences"]) {
      const node = view.querySelector('[data-scn-section="' + key + '"]');
      cards[key] = node ? {
        state_box: Boolean(node.querySelector(".state-box")),
        rows: Array.from(node.querySelectorAll("tbody tr")).map((row) => row.textContent.replace(/\\s+/g, " ").trim()),
        ids: Array.from(node.querySelectorAll("tbody tr td.mono")).map((cell) => cell.textContent.trim()),
        codes: codes(node),
        text: node.textContent.replace(/\\s+/g, " ").trim(),
        disabled_buttons: Array.from(node.querySelectorAll("button[disabled]")).map((b) => b.dataset.action),
        buttons: Array.from(node.querySelectorAll("button[data-action]")).map((b) => b.dataset.action),
      } : null;
    }
    const line = document.querySelector("[data-cubi-context]");
    return {
      environment: ctx.environment,
      dataMode: ctx.dataMode,
      environmentDataMode: ctx.environmentDataMode,
      dataCode: ctx.dataCode,
      projectState: ctx.projectState,
      projectId: ctx.projectId,
      line_text: line.textContent,
      line_mode: line.getAttribute("data-cubi-data-mode"),
      heading: view.querySelector("h1")?.textContent ?? "",
      banner: view.querySelector(".scn-banner")?.textContent ?? "",
      cards,
      name_line: view.querySelector(".page-head__sub")?.textContent ?? "",
      engineering_bundle: performance.getEntriesByType("resource")
        .map((entry) => entry.name)
        .filter((name) => /main\\.bundle\\.js|\\/styles\\.css|\\/dist\\//.test(name)),
      api_reads: performance.getEntriesByType("resource")
        .map((entry) => entry.name.replace(/^https?:\\/\\/[^/]+/, ""))
        .filter((name) => name.includes("/api/"))
        .sort(),
      assumption_controls: view.querySelectorAll('[data-action="assumption"]').length,
      demo_controls: view.querySelectorAll('[data-action="demo-toast"]').length,
      body_text: view.textContent.replace(/\\s+/g, " "),
      sample_codes: ["PRJ-2401", "PRJ-2388", "PRJ-2412", "PRJ-2395", "NWX-2"]
        .filter((code) => view.textContent.includes(code)),
    };
  })()`);

  assert(
    observed.environment === "scenario" && observed.projectId === direct.projectId,
    "the deep link must resolve the carried project on the scenario environment: " + JSON.stringify(observed),
  );
  assert(
    observed.dataMode === "live-cubi" && observed.environmentDataMode === "live-cubi" && observed.line_mode === "live-cubi",
    "the bound scenario environment must state a live read: " + JSON.stringify(observed),
  );
  assert(
    /live CUBI data/i.test(observed.line_text) && !/sample/i.test(observed.line_text),
    "a live read is never labelled sample: " + observed.line_text,
  );
  assert(observed.projectState === "verified", "the carried project is checked against the real register: " + observed.projectState);
  assert(observed.banner.includes("Live") || observed.banner.length > 20, "the bound screen must carry its live banner: " + observed.banner);
  record("identity Scenario renders from the scenario service", {
    project: observed.projectId,
    contract: direct.contract,
    context_line: observed.line_text,
    api_reads: observed.api_reads,
  });

  // Reads stay inside the scenario family plus the bridge's own session/register reads; the shell's
  // chip read of the people catalogue is split out above, not admitted, and the Enterprise leg
  // witnesses that chip itself.
  const outside = screenReadsOnly(observed.api_reads).filter((path) => !/^\/api\/(session|projects$|projects\/[^/]+\/scenario|scenario\/source-links)/.test(path));
  assert(
    outside.length === 0,
    "the bound scenario screen may read nothing outside the scenario service: " + JSON.stringify(outside),
  );
  assert(
    observed.engineering_bundle.length === 0,
    "the identity document must load no Engineering bundle or stylesheet: " + JSON.stringify(observed.engineering_bundle),
  );
  record("identity Scenario reads only the scenario family and no Engineering asset", {
    api_reads: observed.api_reads.length,
    outside,
  });

  // The painted identity of the project is the service's own, never the URL's echo.
  if (direct.source_name) {
    assert(
      observed.body_text.includes(direct.source_name),
      "the screen must print the project name the service returned: " +
        JSON.stringify({ painted: observed.name_line, service: direct.source_name }),
    );
  }
  if (direct.contract) {
    assert(observed.body_text.includes(direct.contract), "the contract version shown must be the served one: " + direct.contract);
  }

  // The empty reflection list is stated as an answer, not dressed up with a row.
  const reflectionsCard = observed.cards.reflections;
  assert(reflectionsCard, "the reflections section must render its own card");
  if (direct.reflection_ids.length === 0) {
    assert(
      reflectionsCard.state_box && reflectionsCard.rows.length === 0,
      "an empty reflection list must show an empty state, never a synthetic row: " +
        JSON.stringify(reflectionsCard),
    );
  } else {
    assert(
      JSON.stringify([...direct.reflection_ids].sort()) ===
        JSON.stringify(reflectionsCard.ids.map((cell) => cell.split(" · ")[0]).filter((id) => direct.reflection_ids.includes(id)).sort()),
      "every reflection row must be a reflection the service listed: " + JSON.stringify({ rows: reflectionsCard.rows, service: direct.reflection_ids }),
    );
  }

  // Baselines are the copy-baselines read, and the card states the server's own max_copy.
  const baselinesCard = observed.cards.baselines;
  assert(baselinesCard, "the baselines section must render its own card");
  for (const id of direct.baseline_ids) {
    assert(baselinesCard.text.includes(id), `the served baseline ${id} must be painted: ${baselinesCard.text.slice(0, 160)}`);
  }
  if (direct.max_copy != null) {
    assert(
      baselinesCard.text.includes(String(direct.max_copy)),
      "the copy limit on the card must be the server's max_copy: " + JSON.stringify({ painted: baselinesCard.text.slice(0, 160), max_copy: direct.max_copy }),
    );
  }

  // Divergences are the menu's own clauses: the same code set, neither wider nor invented.
  const divergenceCard = observed.cards.divergences;
  assert(divergenceCard, "the divergences section must render its own card");
  for (const code of direct.divergence_codes) {
    assert(divergenceCard.text.includes(code), `the served divergence ${code} must be painted: ${divergenceCard.text.slice(0, 160)}`);
  }
  assert(
    divergenceCard.rows.length === direct.divergence_codes.length,
      "the divergence table must carry exactly the served clauses: " +
      JSON.stringify({ painted: divergenceCard.rows.length, served: direct.divergence_codes.length }),
  );

  // A create the server disabled is displayed disabled and states the server's reason.
  const createCard = observed.cards.create;
  assert(createCard, "the create section must render its own card");
  assert(
    createCard.disabled_buttons.includes("scenario-create") === (direct.create_enabled === false),
    "the create button must follow the server's menu state, not a local guess: " +
      JSON.stringify({ served_enabled: direct.create_enabled, painted: createCard }),
  );
  if (direct.create_reason) {
    assert(
      createCard.text.includes(direct.create_reason),
      "a disabled control must carry the reason the platform gave: " +
        JSON.stringify({ reason: direct.create_reason, painted: createCard.text.slice(0, 200) }),
    );
  }

  // The merge gate follows the menu too, and states its hidden_reason verbatim.
  const mergeCard = observed.cards.merge;
  assert(mergeCard, "the merge section must render its own card");
  assert(
    mergeCard.disabled_buttons.includes("scenario-preview") === !(direct.merge_visible && direct.merge_enabled),
    "the dry-run control must follow the server's merge gate: " +
      JSON.stringify({ served: [direct.merge_visible, direct.merge_enabled], painted: mergeCard.disabled_buttons }),
  );
  if (direct.merge_hidden_reason) {
    assert(
      mergeCard.text.includes(direct.merge_hidden_reason),
      "a hidden merge must state the platform's own reason: " +
        JSON.stringify({ reason: direct.merge_hidden_reason, painted: mergeCard.text.slice(0, 200) }),
    );
  }
  if (!direct.is_reflection && direct.detail_code) {
    assert(
      observed.cards.compare.text.includes(direct.detail_code),
      "the comparison must name the code the detail read returned: " +
        JSON.stringify({ code: direct.detail_code, painted: observed.cards.compare.text.slice(0, 200) }),
    );
  }

  // No prototype arithmetic and no fake control survives on the bound screen.
  assert(
    observed.assumption_controls === 0 && observed.demo_controls === 0,
    "the bound screen must carry no prototype assumption toggle or demo toast: " +
      JSON.stringify(observed),
  );
  for (const invented of ["EUR", "riskScore", "Peak crew", "Assumption days"]) {
    assert(
      !observed.body_text.includes(invented),
      `the bound scenario screen must not print invented arithmetic (${invented}): ${observed.body_text.slice(0, 200)}`,
    );
  }
  assert(
    observed.sample_codes.length === 0,
    "no labelled-sample project code may survive on the bound screen: " + JSON.stringify(observed.sample_codes),
  );
  record("identity Scenario states refusals as answers and carries no invented arithmetic", {
    detail_code: direct.detail_code,
    create_enabled: direct.create_enabled,
    merge_gate: [direct.merge_visible, direct.merge_enabled],
    empty_sections: ["link", "create", "merge", "baselines", "reflections", "compare", "divergences"]
      .filter((key) => observed.cards[key]?.state_box),
  });

  // A closed write control must stay closed: clicking it issues no request at all.
  await page.click('[data-scn-section="create"] button[data-action="scenario-create"]').catch(() => null);
  await page.click('[data-scn-section="merge"] button[data-action="scenario-preview"]').catch(() => null);
  const afterClosedClicks = await page.evaluate(`window.__scnCalls.slice()`);
  const writes = afterClosedClicks.filter((call) => call.method !== "GET");
  assert(
    writes.length === 0,
    "a control the platform disabled may not issue a write: " + JSON.stringify(writes),
  );
  record("identity Scenario issues no request for a control the server disabled", {
    served_create_enabled: direct.create_enabled,
    served_merge_gate: [direct.merge_visible, direct.merge_enabled],
    calls: afterClosedClicks.length,
  });

  // Refresh is a real re-read: the same addresses are fetched again and the state holds.
  const readsBefore = afterClosedClicks.filter((call) => call.method === "GET").length;
  await page.click('[data-action="scenario-refresh"]');
  await page.waitFor(
    `window.__scnCalls.filter((call) => call.method === "GET").length > ${readsBefore}`,
    "the refresh control re-reads the scenario service",
    30000,
  );
  // A re-read repaints the cards as skeletons first, so the row count is only meaningful
  // once the screen has answered again.
  await page.waitFor(answered, "the refreshed scenario screen answers again", 60000);
  const refreshed = await page.evaluate(`(() => ({
    calls: window.__scnCalls.filter((call) => call.method === "GET").map((call) => call.url),
    writes: window.__scnCalls.filter((call) => call.method !== "GET").length,
    mode: window.__CUBI_IDENTITY__.environmentDataMode,
    rows: document.querySelectorAll('[data-scn-section="divergences"] tbody tr').length,
  }))()`);
  assert(
    refreshed.writes === 0 && refreshed.mode === "live-cubi",
    "a refresh must re-read without writing and stay live: " + JSON.stringify(refreshed),
  );
  assert(
    refreshed.calls.some((url) => url.includes("/scenario/menu-state")),
    "the refresh must re-read the menu state that gates the controls: " + JSON.stringify(refreshed.calls),
  );
  assert(
    refreshed.rows === direct.divergence_codes.length,
      "the refreshed screen must still carry the served clauses: " +
      JSON.stringify({ painted: refreshed.rows, served: direct.divergence_codes.length }),
  );
  record("identity Scenario refresh re-reads the service", { reads: refreshed.calls.length, writes: refreshed.writes });

  await page.screenshot("identity-scenario-live-en.png");

  // Project context survives a route switch into another bound environment and back,
  // and one environment's load must not disturb the other's (§2 independence).
  await page.click('[data-nav="enterprise"]');
  await page.waitFor(
    `(() => { const c = window.__CUBI_IDENTITY__; return c.environment === "enterprise" && document.querySelector('#view tr[data-action="open-live-project"], #view .state-box'); })()`,
    "the route switch opens the bound Enterprise environment",
    60000,
  );
  const across = await page.evaluate(`(() => ({
    project: window.__CUBI_IDENTITY__.projectId,
    state: window.__CUBI_IDENTITY__.projectState,
  }))()`);
  assert(
    across.project === direct.projectId && across.state === "verified",
    "the project context must survive the route switch: " + JSON.stringify(across),
  );
  await page.click('[data-nav="scenario"]');
  await page.waitFor(answered, "returning to Scenario keeps the live model and the same project", 60000);
  const back = await page.evaluate(`(() => ({
    project: window.__CUBI_IDENTITY__.projectId,
    mode: window.__CUBI_IDENTITY__.environmentDataMode,
    rows: document.querySelectorAll('[data-scn-section="divergences"] tbody tr').length,
  }))()`);
  assert(
    back.project === direct.projectId && back.mode === "live-cubi" && back.rows === direct.divergence_codes.length,
    "the scenario screen must come back intact after the Enterprise leg: " + JSON.stringify(back),
  );
  record("identity Scenario keeps its project and model across a route switch", back);

  // Persian keeps the server's own codes verbatim and translates only the UI copy.
  await page.navigate(
    `${baseUrl}/identity/scenario?project=${encodeURIComponent(direct.projectId)}&lang=fa`,
    "[data-cubi-context]",
    "identity Scenario in Persian",
  );
  await page.waitFor(
    `document.documentElement.dir === "rtl" && (${answered})`,
    "Persian RTL identity Scenario renders its bound sections",
    60000,
  );
  const persian = await page.evaluate(`(() => {
    const view = document.querySelector("#view");
    return {
      dir: document.documentElement.dir,
      lang: document.documentElement.lang,
      heading: view.querySelector("h1")?.textContent ?? "",
      text: view.textContent.replace(/\\s+/g, " "),
      mode: window.__CUBI_IDENTITY__.environmentDataMode,
      project: window.__CUBI_IDENTITY__.projectId,
    };
  })()`);
  assert(persian.dir === "rtl" && persian.lang === "fa", "the identity document must honour the locale: " + JSON.stringify(persian));
  assert(
    persian.mode === "live-cubi" && persian.project === direct.projectId,
    "the Persian leg must read the same live project: " + JSON.stringify(persian),
  );
  assert(
    persian.heading && persian.heading !== observed.heading,
    "Persian must translate the UI copy, not mirror English: " +
      JSON.stringify({ persian: persian.heading, english: observed.heading }),
  );
  for (const code of [...direct.divergence_codes, direct.create_reason, direct.merge_hidden_reason].filter(Boolean)) {
    assert(
      persian.text.includes(code),
      `a server code must survive untranslated in Persian: ${code}`,
    );
  }
  if (direct.source_name) {
    assert(persian.text.includes(direct.source_name), "the Persian view keeps the service's own project name: " + direct.source_name);
  }
  record("identity Scenario is real RTL Persian over the same live reads", {
    heading: persian.heading,
    codes_kept: direct.divergence_codes.length,
  });

  // Responsive: the bound cards and tables must fit a phone viewport.
  await page.cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 1,
    mobile: true,
  });
  await page.waitFor(
    `document.documentElement.scrollWidth <= window.innerWidth + 1`,
    "identity Scenario fits a 390px viewport",
    20000,
  );
  const phone = await page.evaluate(
    `({ scroll_width: document.documentElement.scrollWidth, inner_width: window.innerWidth,
       sections: document.querySelectorAll("#view [data-scn-section]").length })`,
  );
  assert(
    phone.sections === 7,
    "all seven scenario sections must exist on a phone viewport: " + JSON.stringify(phone),
  );
  record("identity Scenario is responsive at 390px", phone);
  await page.screenshot("identity-scenario-live-mobile.png");
  await page.cdp.send("Emulation.clearDeviceMetricsOverride");

  const newExceptions = EXCEPTIONS.slice(exceptionMark);
  const newConsoleErrors = CONSOLE_ERRORS.slice(consoleMark);
  assert(
    newExceptions.length === 0,
    "the scenario document must throw no page exception: " +
      JSON.stringify(newExceptions.map((entry) => entry.text.slice(0, 160))),
  );
  assert(
    newConsoleErrors.length === 0,
    "the scenario document must log no console error: " +
      JSON.stringify(newConsoleErrors.map((entry) => entry.text.slice(0, 160))),
  );
}

/* Stage 3 binds the identity Reports environment to the earned-value read model, its period
 * series and the report register. The rule is the one the two legs above carry, with the
 * addition a printed report needs: every figure must be the string the read model answered.
 * The cells and the KPI tiles therefore carry the served value, and this leg compares strings
 * instead of rounding its own way into a number that happens to agree. Nothing here computes
 * earned value: the leg re-issues the document's own requests and compares what it prints.
 */
async function runIdentityReportsJourney(page, baseUrl) {
  const exceptionMark = EXCEPTIONS.length;
  const consoleMark = CONSOLE_ERRORS.length;

  // Same session as the Enterprise and Scenario legs: the identity document is one product,
  // and a bound environment must not need its own sign-in to read the platform.
  const signedIn = await page.evaluate(
    `fetch("/api/session", { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then((response) => response.ok)
      .catch(() => false)`,
    { awaitPromise: true },
  );
  if (!signedIn) {
    await page.navigate(`${baseUrl}/login`, 'form[action="/preview/login"]', "identity reports sign-in");
    await page.click('button[name="role"][value="planner"]');
    await page.waitFor(`location.pathname === "/workbench/"`, "planner lands on the Personal Workbench", 30000);
    record("identity reports leg signs its own planner session", {});
  } else {
    record("identity reports leg reuses the planner session the identity legs opened", {});
  }

  const register = await page.evaluate(`(async () => {
    const response = await fetch("/api/projects", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
    const body = await response.json().catch(() => null);
    return ((body && body.projects) || []).map((row) => String(row.project_id)).sort();
  })()`, { awaitPromise: true });
  assert(register.length > 0, "the planner session must hold a project register for the reports leg: " + JSON.stringify(register));
  const projectId = register[0];

  /* The language arrives as a query parameter rather than being trusted from the profile: the
     Scenario leg above ends in its own Persian half, and the shared identity profile keeps that
     choice in its preference storage. `params.get("lang")` outranks the stored value in
     `app.js`, so this leg states which locale it is witnessing instead of inheriting one. */
  await page.navigate(
    `${baseUrl}/identity/reports?project=${encodeURIComponent(projectId)}&lang=en`,
    "[data-cubi-context]",
    "identity Reports document",
  );
  /* Count every request from here on, with its body: the leg re-issues the document's own POST
     bodies below, so the figures it compares are answers to the request the screen actually made. */
  await page.evaluate(`(() => {
    if (window.__repCalls) return;
    window.__repCalls = [];
    const original = window.fetch;
    window.fetch = function (input, init) {
      const url = String(typeof input === "string" ? input : (input && input.url) || "");
      const method = String((init && init.method) || (typeof input === "object" && input && input.method) || "GET").toUpperCase();
      const body = init && typeof init.body === "string" ? init.body : null;
      if (url.indexOf("/api/") !== -1) window.__repCalls.push({ method, url, body });
      return original.apply(this, arguments);
    };
  })()`);
  // A bound screen is witnessed only once it has answered: the meta block is the section that
  // prints the resolved project, so it decides when the load is over.
  const answered = `(() => { const c = window.__CUBI_IDENTITY__;
    const meta = document.querySelector('#view [data-rep-section="meta"]');
    return Boolean(c) && c.environment === "reports" && c.projectState === "verified"
      && c.dataMode === "live-cubi" && meta && !meta.querySelector(".skeleton")
      && meta.textContent.indexOf(c.projectId) !== -1; })()`;
  await page.waitFor(answered, "the bound Reports environment answers from the earned-value read model", 90000);

  await page.click('[data-action="rep-refresh"]');
  await page.waitFor(
    `window.__repCalls.filter((call) => call.method === "POST").length >= 2`,
    "the reports screen asks the two earned-value measures",
    30000,
  );
  await page.waitFor(answered, "the refreshed reports document answers again", 90000);

  const calls = await page.evaluate(`window.__repCalls.slice()`);
  const measures = calls
    .filter((call) => call.method === "POST")
    .map((call) => {
      let request = null;
      try {
        request = JSON.parse(call.body || "null");
      } catch {
        request = null;
      }
      return { url: call.url, request };
    })
    .filter((entry) => entry.request && entry.url.indexOf("/p6/earned-value") !== -1);
  const snapshotCall = measures.find((entry) => /\/p6\/earned-value$/.test(entry.url));
  const seriesCall = measures.find((entry) => /\/p6\/earned-value\/periods$/.test(entry.url));
  assert(
    snapshotCall && seriesCall,
    "the document must measure through the snapshot read and its period series: " +
      JSON.stringify(calls.map((call) => [call.method, call.url])),
  );

  // The platform answers the witness with the document's own request bodies.
  const direct = await page.evaluate(`(async () => {
    const get = (path) => fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
      .then(async (response) => ({ status: response.status, body: await response.json().catch(() => null) }));
    const csrf = () => {
      for (const part of (document.cookie || "").split(";")) {
        const pair = part.trim().split("=");
        if (pair[0] === "cubi_csrf") return pair.slice(1).join("=");
      }
      return "";
    };
    const post = (path, payload) => fetch(path, {
      method: "POST", credentials: "same-origin", cache: "no-store",
      headers: { Accept: "application/json", "Content-Type": "application/json", "X-CSRF-Token": csrf() },
      body: JSON.stringify(payload),
    }).then(async (response) => ({ status: response.status, body: await response.json().catch(() => null) }));
    const base = "/api/projects/" + encodeURIComponent(${JSON.stringify(projectId)});
    const [session, context, periods, baselines, wbs, catalogue, definitions, expenses, actuals] = await Promise.all([
      get("/api/session"), get(base + "/workbench/context"), get(base + "/p6/financial-periods"),
      get(base + "/p6/baselines"), get(base + "/p6/wbs"), get(base + "/reports/catalogue"),
      get(base + "/reports"), get(base + "/p6/expenses"), get(base + "/p6/activity-period-actuals"),
    ]);
    const snapshot = await post(${JSON.stringify(snapshotCall.url)}, ${JSON.stringify(snapshotCall.request)});
    const series = await post(${JSON.stringify(seriesCall.url)}, ${JSON.stringify(seriesCall.request)});
    const str = (value) => (value == null ? "" : String(value));
    const currencies = new Set();
    for (const row of (expenses.body && expenses.body.expenses) || []) {
      const code = row && row.expense && row.expense.currency;
      if (code) currencies.add(String(code).toUpperCase());
    }
    for (const row of (actuals.body && actuals.body.activity_period_actuals) || []) {
      const code = row && row.activity_period_actual && row.activity_period_actual.currency;
      if (code) currencies.add(String(code).toUpperCase());
    }
    const parameters = (catalogue.body && catalogue.body.parameters) || [];
    const wbsNames = {};
    let milestoneCount = 0;
    for (const entry of (wbs.body && wbs.body.wbs_nodes) || []) {
      const node = entry && entry.wbs;
      if (node && node.wbs_id) wbsNames[node.wbs_id] = node.name || null;
      milestoneCount += ((entry && entry.milestones) || []).length;
    }
    const project = (context.body && context.body.project) || {};
    const baselineRow = ((baselines.body && baselines.body.baselines) || [])[0];
    const earned = (snapshot.body && snapshot.body.earned_value) || null;
    const totals = (series.body && series.body.totals) || null;
    return {
      session_user: (session.body && (session.body.user_id || (session.body.session || {}).user_id)) || null,
      context_status: context.status,
      context_error: context.status < 400 ? null : (context.body && context.body.code) || ("HTTP_" + context.status),
      context_project_id: project.project_id || (context.body && context.body.project_id) || null,
      platform_data_date: (context.body && context.body.data_date) || null,
      project_name: project.name || null,
      project_revision: project.revision == null ? null : String(project.revision),
      project_status: project.status || null,
      date_system: project.date_system || null,
      baseline_id: baselineRow ? (((baselineRow.baseline || {}).baseline_id) || baselineRow.baseline_id || null) : null,
      periods: ((periods.body && periods.body.financial_periods) || []).map((entry) => {
        const row = (entry && entry.financial_period) || entry || {};
        return {
          period_id: row.period_id || null, name: row.name || row.period_id || null,
          start_date: row.start_date || null, end_date: row.end_date || null, status: row.status || null,
        };
      }),
      currencies: [...currencies].sort(),
      wbs_milestones: milestoneCount,
      wbs_names: wbsNames,
      catalogue_status: catalogue.status,
      catalogue_contract: (catalogue.body && catalogue.body.contract_version) || null,
      formats: (catalogue.body && catalogue.body.export_formats) || [],
      locales: (catalogue.body && catalogue.body.export_locales) || [],
      cadences: (catalogue.body && catalogue.body.schedule_cadences) || [],
      subjects: ((catalogue.body && catalogue.body.subjects) || []).map((subject) => ({
        subject: subject.subject || null,
        label: subject.label || subject.subject || null,
        fields: (subject.fields || []).length,
        parameters: (((parameters.find((entry) => entry && entry.subject === subject.subject) || {}).parameters) || []).length,
      })),
      definitions_status: definitions.status,
      definitions: ((definitions.body && definitions.body.reports) || []).length,
      snapshot_status: snapshot.status,
      snapshot_error: snapshot.status < 400 ? null : (snapshot.body && snapshot.body.code) || ("HTTP_" + snapshot.status),
      earned: earned ? {
        earned_value: str(earned.earned_value), actual_cost: str(earned.actual_cost),
        cost_performance_index: str(earned.cost_performance_index),
        schedule_performance_index: str(earned.schedule_performance_index),
        budget_at_completion: str(earned.budget_at_completion),
      } : null,
      ev_currency: (snapshot.body && snapshot.body.currency) || null,
      ev_contract: (snapshot.body && snapshot.body.contract_version) || null,
      rollups: ((snapshot.body && snapshot.body.wbs_rollups) || []).map((row) => ({
        wbs_id: row.wbs_id || null,
        activity_count: row.activity_count == null ? null : Number(row.activity_count),
        planned_value: str(row.planned_value), earned_value: str(row.earned_value),
        actual_cost: str(row.actual_cost), budget_at_completion: str(row.budget_at_completion),
      })),
      series_status: series.status,
      series_error: series.status < 400 ? null : (series.body && series.body.code) || ("HTTP_" + series.status),
      series_contract: (series.body && series.body.contract_version) || null,
      series_rows: ((series.body && series.body.periods) || []).map((row) => ({
        period_id: row.period_id || null, name: row.name || null,
        start_date: row.start_date || null, end_date: row.end_date || null, status: row.status || null,
        planned_value: str(row.planned_value), period_planned_value: str(row.period_planned_value),
        period_actual_cost: str(row.period_actual_cost), cumulative_actual_cost: str(row.cumulative_actual_cost),
      })),
      series_totals: totals ? {
        planned_value: str(totals.planned_value), earned_value: str(totals.earned_value),
        actual_cost: str(totals.actual_cost), budget_at_completion: str(totals.budget_at_completion),
      } : null,
      limitations: (series.body && series.body.limitations) || [],
      period_earned_available: series.body ? Boolean(series.body.period_earned_value_available) : null,
    };
  })()`, { awaitPromise: true });
  assert(
    direct.context_status >= 200 && direct.context_status < 300,
    "the workbench context must answer the witness for the reports leg: " + JSON.stringify(direct.context_error),
  );
  assert(direct.context_project_id === projectId, "the context must be the carried project: " + direct.context_project_id);

  const painted = await page.evaluate(`(() => {
    const view = document.querySelector("#view");
    const all = (selector) => Array.from(view.querySelectorAll(selector));
    const text = (node) => (node ? node.textContent.replace(/\\s+/g, " ").trim() : null);
    const cells = (row) => Array.from(row.querySelectorAll("td")).map((td) => ({
      text: text(td) || "", title: td.getAttribute("title") || "",
    }));
    const iso = (value) => (value
      ? new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" })
        .format(new Date(value + "T00:00:00Z"))
      : null);
    const c = window.__CUBI_IDENTITY__;
    const line = document.querySelector("[data-cubi-context]");
    const select = view.querySelector("#rep-period");
    const exportButton = view.querySelector('[data-action="rep-export"]');
    return {
      environment: c.environment,
      dataMode: c.dataMode,
      environmentDataMode: c.environmentDataMode,
      dataCode: c.dataCode,
      projectState: c.projectState,
      projectId: c.projectId,
      line_text: text(line),
      line_mode: line.getAttribute("data-cubi-data-mode"),
      heading: text(view.querySelector("h1")),
      banner: text(view.querySelector(".scn-banner")),
      meta: all('[data-rep-section="meta"] dl > div').map((pair) => [text(pair.querySelector("dt")), text(pair.querySelector("dd"))]),
      meta_frame: text(view.querySelector('[data-rep-section="meta"] .state-box')),
      kpis: all(".report-kpi").map((kpi) => ({
        label: text(kpi.querySelector(".l")), value: text(kpi.querySelector(".v")), served: kpi.getAttribute("data-served") || "",
      })),
      evm_frame: text(view.querySelector('[data-rep-section="evm"] .state-box')),
      rollups: all('[data-rep-section="rollups"] tbody tr').map(cells),
      rollups_frame: text(view.querySelector('[data-rep-section="rollups"] .state-box')),
      series_rows: all('[data-rep-section="series"] tbody tr').map(cells),
      series_frame: text(view.querySelector('[data-rep-section="series"] .state-box')),
      milestone_rows: all('[data-rep-section="milestones"] tbody tr').map(cells),
      milestone_frame: text(view.querySelector('[data-rep-section="milestones"] .state-box')),
      catalogue_rows: all('[data-rep-section="catalogue"] tbody tr').length,
      catalogue_text: text(view.querySelector('[data-rep-section="catalogue"]')),
      definitions_rows: all('[data-rep-section="definitions"] tbody tr').length,
      definitions_text: text(view.querySelector('[data-rep-section="definitions"]')),
      definitions_frame: text(view.querySelector('[data-rep-section="definitions"] .state-box')),
      footnotes: all(".footnotes p").map(text),
      signoff: text(view.querySelector(".report-signoff")),
      figures: all(".report-figure").map((figure) => ({
        kind: figure.getAttribute("data-rep-figure"),
        legend: figure.querySelectorAll(".legend-item").length,
        caption: text(figure.querySelector("figcaption")),
        text: text(figure),
      })),
      select_disabled: select ? select.disabled : null,
      select_value: select ? select.value : null,
      select_options: select ? Array.from(select.options).map((option) => ({
        value: option.value, text: (option.textContent || "").replace(/\\s+/g, " ").trim(),
      })) : [],
      export_disabled: exportButton ? exportButton.disabled : null,
      euro_signs: (view.textContent.match(/€/g) || []).length,
      body_text: view.textContent.replace(/\\s+/g, " "),
      expected_dates: {
        platform: iso(${JSON.stringify(direct.platform_data_date || "")}),
        measure: iso(${JSON.stringify(seriesCall.request.data_date || "")}),
      },
      engineering_bundle: performance.getEntriesByType("resource")
        .map((entry) => entry.name)
        .filter((name) => /main\\.bundle\\.js|\\/styles\\.css|\\/dist\\//.test(name)),
      api_reads: performance.getEntriesByType("resource")
        .map((entry) => entry.name.replace(/^https?:\\/\\/[^/]+/, ""))
        .filter((name) => name.includes("/api/"))
        .sort(),
    };
  })()`);

  const snapshotRequest = snapshotCall.request;
  const seriesRequest = seriesCall.request;

  assert(
    painted.environment === "reports" && painted.projectId === projectId && painted.projectState === "verified",
    "the deep link must resolve the carried project on the reports environment: " + JSON.stringify(painted),
  );
  assert(
    painted.dataMode === "live-cubi" && painted.environmentDataMode === "live-cubi" && painted.line_mode === "live-cubi",
    "the bound reports environment must state a live read: " + JSON.stringify(painted),
  );
  assert(
    /live CUBI data/i.test(painted.line_text) && !/sample/i.test(painted.line_text),
    "a live read is never labelled sample: " + painted.line_text,
  );
  assert(painted.dataCode === null, "an answered reports load publishes no block code: " + painted.dataCode);
  assert(painted.meta_frame === null, "the answered meta block must not be a state frame: " + painted.meta_frame);

  // Reads stay inside the reports family plus the bridge's own session and register reads. The
  // timeline above carries only `/api/` entries; the document's own stylesheets, fonts and modules
  // are the subject of the Engineering-bundle assertion below, not of an API allowlist.
  const readAllowed = [
    /^\/api\/session$/,
    /^\/api\/projects$/,
    /^\/api\/projects\/[^/]+\/workbench\/context$/,
    /^\/api\/projects\/[^/]+\/p6\/(baselines|financial-periods|wbs|expenses|activity-period-actuals|earned-value|earned-value\/periods)$/,
    /^\/api\/projects\/[^/]+\/reports(\/catalogue)?$/,
  ];
  const outside = screenReadsOnly(painted.api_reads).filter((path) => {
    const clean = path.split("?")[0];
    return !readAllowed.some((pattern) => pattern.test(clean));
  });
  assert(outside.length === 0, "the bound reports screen may read nothing outside the reports family: " + JSON.stringify(outside));
  assert(
    painted.api_reads.length >= 8,
    "the reports document must have read the platform it prints: " + JSON.stringify(painted.api_reads),
  );
  assert(
    painted.engineering_bundle.length === 0,
    "the identity document must load no Engineering bundle or stylesheet: " + JSON.stringify(painted.engineering_bundle),
  );
  record("identity Reports renders from the earned-value read model", {
    project: projectId,
    contract: direct.ev_contract,
    context_line: painted.line_text,
    api_reads: painted.api_reads.length,
  });

  // One request shape for both measures, at a stored period end, in the currency the platform
  // states — or with no currency at all when the cost records disagree.
  const shape = (payload) => Object.keys(payload).filter((key) => key !== "contract_version").sort();
  assert(
    JSON.stringify(shape(snapshotRequest)) === JSON.stringify(shape(seriesRequest)),
    "the period series must be measured with the snapshot's own request shape: " +
      JSON.stringify([snapshotRequest, seriesRequest]),
  );
  assert(
    snapshotRequest.contract_version === "p6-earned-value-read-model.v1"
      && seriesRequest.contract_version === "p6-earned-value-period-series.v1",
    "the two measures must name their own read contracts: " +
      JSON.stringify([snapshotRequest.contract_version, seriesRequest.contract_version]),
  );
  assert(snapshotRequest.etc_method === "PF_CPI", "the ETC method must be one the read model accepts: " + snapshotRequest.etc_method);
  /* The document measures at a stored period end, and falls back to the platform's own data
     date only when the register stores none. Both answers are witnessed, never assumed. */
  const measuredPeriod = direct.periods.find((row) => row.end_date === seriesRequest.data_date) || null;
  if (measuredPeriod) {
    assert(
      String(measuredPeriod.status).toUpperCase() === "CLOSED" || !direct.periods.some((row) => String(row.status).toUpperCase() === "CLOSED"),
      "the default reporting period must be a closed one: " + JSON.stringify(measuredPeriod),
    );
    assert(
      snapshotRequest.data_date === measuredPeriod.end_date && seriesRequest.data_date === measuredPeriod.end_date,
      "both measures run at the same stored period end: " + JSON.stringify([snapshotRequest.data_date, seriesRequest.data_date]),
    );
  } else {
    assert(
      seriesRequest.data_date === direct.platform_data_date,
      "with no stored period the document measures at the platform's own data date: " +
        JSON.stringify({ data_date: seriesRequest.data_date, stored: direct.periods.map((row) => row.end_date), platform: direct.platform_data_date }),
    );
  }
  if (direct.currencies.length === 1) {
    assert(
      snapshotRequest.currency === direct.currencies[0],
      "a single stored currency must be the one requested: " + JSON.stringify([snapshotRequest.currency, direct.currencies]),
    );
  } else {
    assert(
      snapshotRequest.currency === undefined,
      "a disputed currency is never resolved by the screen: " + JSON.stringify([snapshotRequest.currency, direct.currencies]),
    );
  }
  assert(
    seriesRequest.currency === snapshotRequest.currency,
    "the series must be measured in the snapshot's currency decision: " + JSON.stringify([seriesRequest.currency, snapshotRequest.currency]),
  );

  // The metadata block: the project's own identity, the two dates kept apart, the actor named
  // by the session, and an approval the reads do not state.
  assert(
    painted.meta.length === 11,
    "the bound report states eleven metadata rows: " + JSON.stringify(painted.meta),
  );
  const [projectRow, periodRow, dataDateRow, platformDateRow, baselineRow, revisionRow, statusRow, currencyRow, preparedRow, approvedRow, calendarRow] = painted.meta;
  assert(projectRow[1] === projectId, "the report must name the project it reads: " + JSON.stringify(projectRow));
  if (measuredPeriod) {
    assert(
      periodRow[1].includes(String(measuredPeriod.name || measuredPeriod.period_id)),
      "the printed period must be the stored row it was measured at: " + JSON.stringify([periodRow, measuredPeriod]),
    );
  }
  assert(
    painted.expected_dates.measure && dataDateRow[1].includes(painted.expected_dates.measure),
    "the printed data date must be the date the measure ran at: " +
      JSON.stringify({ painted: dataDateRow, expected: painted.expected_dates, data_date: seriesRequest.data_date }),
  );
  assert(
    platformDateRow[1] === painted.expected_dates.platform,
    "the workbench data date must be the platform's own: " +
      JSON.stringify({ painted: platformDateRow, expected: painted.expected_dates.platform, served: direct.platform_data_date }),
  );
  if (measuredPeriod && direct.platform_data_date !== measuredPeriod.end_date) {
    assert(
      dataDateRow[1] !== platformDateRow[1],
      "the two real dates must not collapse into one: " + JSON.stringify([dataDateRow, platformDateRow]),
    );
  }
  if (direct.baseline_id) assert(baselineRow[1] === direct.baseline_id, "the baseline row must be the stored baseline: " + JSON.stringify(baselineRow));
  if (direct.project_revision) assert(revisionRow[1] === direct.project_revision, "the revision must be the project's own: " + JSON.stringify(revisionRow));
  if (direct.project_status) assert(statusRow[1] === direct.project_status, "the status must be the platform's: " + JSON.stringify(statusRow));
  if (direct.ev_currency) assert(currencyRow[1] === direct.ev_currency, "the currency must be the read model's: " + JSON.stringify(currencyRow));
  if (direct.session_user) assert(preparedRow[1].includes(direct.session_user), "prepared by must be the session actor: " + JSON.stringify(preparedRow));
  assert(approvedRow[1] && !/Sara|Whitfield/i.test(approvedRow[1]), "an unstated approval is stated as unstated: " + JSON.stringify(approvedRow));
  if (direct.date_system) assert(calendarRow[1] === direct.date_system, "the calendar must be the project's own: " + JSON.stringify(calendarRow));
  if (direct.project_name) {
    assert(painted.body_text.includes(direct.project_name), "the screen must print the project name the platform gave: " + direct.project_name);
  }
  if (direct.ev_contract) {
    assert(painted.body_text.includes(direct.ev_contract), "the contract version shown must be the served one: " + direct.ev_contract);
  }

  if (!direct.earned) {
    // A refused measure is a refusal, not a zero: no KPI tile is painted and the code is printed.
    assert(
      painted.kpis.length === 0 && painted.evm_frame && painted.evm_frame.includes(String(direct.snapshot_error)),
      "a refused earned value must show the server's code instead of figures: " +
        JSON.stringify({ kpis: painted.kpis, frame: painted.evm_frame, code: direct.snapshot_error }),
    );
    record("identity Reports states a refused measure with the server's own code", {
      code: direct.snapshot_error,
    });
  } else {
    const served = [
      direct.earned.earned_value,
      direct.earned.actual_cost,
      direct.earned.cost_performance_index,
      direct.earned.schedule_performance_index,
    ];
    assert(
      painted.kpis.length === served.length,
      "the four tiles must be the four members the read model states: " + JSON.stringify(painted.kpis),
    );
    painted.kpis.forEach((kpi, index) => {
      assert(
        kpi.served === served[index],
        `the ${kpi.label} tile must carry the served string: ` +
          JSON.stringify({ painted: kpi, served: served[index] }),
      );
    });

    // Rollups: the read model's rows, in its order, named only where the WBS master names them.
    assert(
      painted.rollups_frame === null && painted.rollups.length > 0,
      "an answered rollup table must not be a state frame: " + JSON.stringify(painted.rollups_frame),
    );
    const rollupRows = painted.rollups.filter((row) => row.length === 7 && direct.rollups.some((entry) => entry.wbs_id === row[0].text));
    assert(
      rollupRows.length === direct.rollups.length,
      "the rollup table must carry exactly the rollups the read model returned: " +
        JSON.stringify({ painted: rollupRows.length, served: direct.rollups.length }),
    );
    const masterNames = new Set(Object.values(direct.wbs_names).filter(Boolean));
    let named = 0;
    for (const servedRow of direct.rollups) {
      const row = rollupRows.find((candidate) => candidate[0].text === servedRow.wbs_id);
      assert(row, `the served rollup ${servedRow.wbs_id} must be painted`);
      assert(
        JSON.stringify(row.slice(3).map((cell) => cell.title))
          === JSON.stringify([servedRow.planned_value, servedRow.earned_value, servedRow.actual_cost, servedRow.budget_at_completion]),
        `the ${servedRow.wbs_id} cells must be the served decimal strings: ` + JSON.stringify({ painted: row.slice(3), served: servedRow }),
      );
      const masterName = direct.wbs_names[servedRow.wbs_id] || null;
      if (masterName) {
        named += 1;
        assert(row[1].text === masterName, `the rollup name must come from the WBS master: ${servedRow.wbs_id}`);
      } else {
        assert(
          !masterNames.has(row[1].text),
          `an unnamed rollup may not borrow another node's name: ${JSON.stringify({ id: servedRow.wbs_id, painted: row[1].text })}`,
        );
      }
      if (servedRow.activity_count != null && servedRow.activity_count < 1000) {
        assert(
          row[2].text === String(servedRow.activity_count),
          `the activity count must be the read model's own: ${JSON.stringify({ painted: row[2].text, served: servedRow.activity_count })}`,
        );
      }
    }
    if (direct.series_totals) {
      const totalsRow = painted.rollups.find((row) => row.length === 6);
      assert(
        totalsRow && JSON.stringify(totalsRow.slice(2).map((cell) => cell.title))
          === JSON.stringify([direct.series_totals.planned_value, direct.series_totals.earned_value, direct.series_totals.actual_cost, direct.series_totals.budget_at_completion]),
        "the read-model totals row must be the series' own totals: " + JSON.stringify({ painted: totalsRow, served: direct.series_totals }),
      );
    }
    record("identity Reports prints the served rollup strings", {
      rollups: direct.rollups.length,
      named_by_wbs_master: named,
      totals_row: Boolean(direct.series_totals),
    });
  }

  // The period series: one row per stored period the series read answers, dates as served.
  if (direct.series_rows.length) {
    assert(
      painted.series_frame === null,
      "an answered period table must not be a state frame: " + JSON.stringify(painted.series_frame),
    );
    assert(
      painted.series_rows.length === direct.series_rows.length,
      "the period table must carry exactly the served periods: " +
        JSON.stringify({ painted: painted.series_rows.length, served: direct.series_rows.length }),
    );
    for (const servedRow of direct.series_rows) {
      const label = String(servedRow.name || servedRow.period_id || "");
      const row = painted.series_rows.find((candidate) => candidate[0].text === label);
      assert(row, `the served period ${label || "(blank)"} must be painted`);
      assert(row[1].text === String(servedRow.start_date || "—"), `the ${label} start must be the served date`);
      assert(row[2].text === String(servedRow.end_date || "—"), `the ${label} finish must be the served date`);
      assert(row[3].text === String(servedRow.status || "—"), `the ${label} status must be the served status`);
      assert(
        JSON.stringify(row.slice(4).map((cell) => cell.title))
          === JSON.stringify([servedRow.planned_value, servedRow.period_planned_value, servedRow.period_actual_cost, servedRow.cumulative_actual_cost]),
        `the ${label} columns must be the served decimal strings: ` + JSON.stringify({ painted: row.slice(4), served: servedRow }),
      );
    }
    record("identity Reports prints the served period series", { periods: direct.series_rows.length });
  } else {
    assert(
      painted.series_rows.length === 0 && Boolean(painted.series_frame),
      "an empty period series must be stated empty, never filled: " + JSON.stringify(painted.series_frame),
    );
  }

  // The two figures are drawn from the same served columns, on a declared basis, with no
  // forecast line while the series states no earned value per period.
  const curve = painted.figures.find((figure) => figure.kind === "curve");
  const cost = painted.figures.find((figure) => figure.kind === "cost");
  assert(curve && cost, "the document keeps its two labelled figures: " + JSON.stringify(painted.figures));
  assert(curve.legend === 2, "the S-curve draws the two cumulative columns and nothing else: " + JSON.stringify(curve.legend));
  if (direct.period_earned_available === false) {
    assert(
      !/forecast/i.test(curve.text || "") && painted.footnotes.length >= 3,
      "with no period earned value the figure draws no forecast line and the document states why: " +
        JSON.stringify({ figure: curve.text, footnotes: painted.footnotes.length }),
    );
  }
  assert(
    curve.caption.length > 20 && cost.caption.length > 20,
    "each figure must declare the basis it is drawn on: " + JSON.stringify([curve.caption, cost.caption]),
  );

  // Milestones and definitions are stated as the reads answered them, empty included.
  if (direct.wbs_milestones === 0) {
    assert(
      painted.milestone_rows.length === 0 && Boolean(painted.milestone_frame),
      "a register with no milestone entries must show an empty milestone table: " +
        JSON.stringify({ rows: painted.milestone_rows.length, frame: painted.milestone_frame }),
    );
  } else {
    assert(
      painted.milestone_rows.length === direct.wbs_milestones,
      "the milestone table must carry the WBS read's own entries: " +
        JSON.stringify({ painted: painted.milestone_rows.length, served: direct.wbs_milestones }),
    );
  }
  if (direct.catalogue_contract) {
    assert(painted.catalogue_text.includes(direct.catalogue_contract), "the catalogue card must state its contract: " + direct.catalogue_contract);
  }
  for (const format of direct.formats) {
    assert(painted.catalogue_text.includes(format), `the served export format ${format} must be painted`);
  }
  assert(
    painted.catalogue_rows === direct.subjects.length,
    "the catalogue must list exactly the served subjects: " + JSON.stringify({ painted: painted.catalogue_rows, served: direct.subjects.length }),
  );
  if (direct.definitions === 0) {
    assert(
      painted.definitions_rows === 0 && Boolean(painted.definitions_frame),
      "a register with no definitions must be stated empty: " + JSON.stringify(painted.definitions_frame),
    );
    assert(
      painted.export_disabled === true,
      "with no report definition the export control must be closed",
    );
  } else {
    assert(painted.export_disabled === false, "a definition the register states must open the export control");
  }

  // No prototype copy survives: the deleted document's figures, names and currency are absent.
  assert(painted.euro_signs === 0, "the bound report may print no currency the reads do not state: € x" + painted.euro_signs);
  for (const invented of [
    "Sara Ahmadi", "D. Whitfield", "R03", "PM-100", "ME-500", "October 2026",
    "Guideway foundations complete", "SC-03", "7.58", "7.72", "+5 wd",
    "PRJ-2401", "PRJ-2388", "PRJ-2412", "PRJ-2395",
  ]) {
    assert(
      !painted.body_text.includes(invented),
      `no prototype report literal may survive the binding (${invented}): ${painted.body_text.slice(0, 200)}`,
    );
  }
  assert(!/synthetic|demo data/i.test(painted.body_text), "a bound document never describes itself as demo data: " + painted.body_text.slice(0, 200));

  // Limitations are the read model's own clauses, printed as it served them.
  const footnoteText = painted.footnotes.join(" ");
  for (const code of direct.limitations) {
    assert(footnoteText.includes(String(code)), `the served limitation ${code} must be printed: ${footnoteText.slice(0, 240)}`);
  }
  for (const code of [direct.snapshot_error, direct.series_error, direct.context_error].filter(Boolean)) {
    assert(painted.body_text.includes(String(code)), `a refusal must print the server's code (${code})`);
  }

  // A closed control stays closed: a disabled button dispatches no click, so the counter proves
  // the absence of a request rather than the absence of styling.
  const exportClick = await page.evaluate(`(() => {
    const mark = window.__repCalls.length;
    const button = document.querySelector('[data-action="rep-export"]');
    if (!button) return { present: false };
    button.click();
    return { present: true, disabled: button.disabled, calls: window.__repCalls.slice(mark) };
  })()`);
  assert(exportClick.present, "the export control must exist on the report toolbar: " + JSON.stringify(exportClick));
  assert(
    exportClick.disabled === (direct.definitions === 0),
    "the export control must follow the register's own definitions: " +
      JSON.stringify({ disabled: exportClick.disabled, definitions: direct.definitions }),
  );
  assert(
    exportClick.calls.length === 0,
    "an export the register cannot serve may not reach the server: " + JSON.stringify(exportClick.calls),
  );
  record("identity Reports keeps a closed export from issuing any request", {
    disabled: exportClick.disabled,
    definitions: direct.definitions,
  });

  // Choosing another stored period is a new measurement, not a filter of the old one.
  const optionsForStored = direct.periods.filter((row) => row.period_id);
  if (direct.periods.length) {
    assert(
      painted.select_options.length === direct.periods.length && painted.select_disabled === false,
      "the period control may offer only the periods the platform stores: " +
        JSON.stringify({ painted: painted.select_options.map((option) => option.value), served: direct.periods.map((row) => row.period_id), disabled: painted.select_disabled }),
    );
    for (const row of optionsForStored) {
      const option = painted.select_options.find((candidate) => candidate.value === row.period_id);
      assert(
        option && option.text.includes(String(row.end_date || "")) && option.text.includes(String(row.status || "")),
        `the ${row.period_id} option must state the stored dates and status: ` + JSON.stringify(option),
      );
    }
  } else {
    assert(
      painted.select_disabled === true,
      "with no stored period the control must be closed rather than guess: " + JSON.stringify(painted.select_options),
    );
  }
  if (measuredPeriod && optionsForStored.length) {
    assert(
      painted.select_value === measuredPeriod.period_id,
      "the selected option must be the period that was measured: " +
        JSON.stringify({ painted: painted.select_value, measured: measuredPeriod.period_id }),
    );
  }
  const other = measuredPeriod
    ? optionsForStored.find((row) => row.period_id !== measuredPeriod.period_id && row.end_date !== measuredPeriod.end_date)
    : null;
  if (other) {
    const reMark = await page.evaluate(`window.__repCalls.length`);
    await page.setSelect("#rep-period", other.period_id);
    await page.waitFor(
      `window.__repCalls.slice(${reMark}).filter((call) => call.method === "POST").length >= 2`,
      "choosing another period re-measures both earned-value reads",
      30000,
    );
    await page.waitFor(answered, "the re-measured reports document answers", 90000);
    const reMeasured = await page.evaluate(`window.__repCalls.slice(${reMark})`);
    const bodies = reMeasured
      .filter((call) => call.method === "POST")
      .map((call) => {
        try {
          return JSON.parse(call.body || "null");
        } catch {
          return null;
        }
      })
      .filter(Boolean);
    assert(
      bodies.length >= 2 && bodies.every((body) => body.data_date === other.end_date),
      "the re-measure must run at the period that was chosen: " + JSON.stringify(bodies.map((body) => body.data_date)),
    );
    const afterSelect = await page.evaluate(`(() => {
      const view = document.querySelector("#view");
      const pair = Array.from(view.querySelectorAll('[data-rep-section="meta"] dl > div')).map((node) => [
        node.querySelector("dt").textContent.replace(/\\s+/g, " ").trim(),
        node.querySelector("dd").textContent.replace(/\\s+/g, " ").trim(),
      ]);
      return {
        period: pair[1] ? pair[1][1] : null,
        writes: window.__repCalls.filter((call) => ["PUT", "PATCH", "DELETE"].includes(call.method)).length,
      };
    })()`);
    assert(
      afterSelect.period && afterSelect.period.includes(String(other.name || other.period_id)),
      "the document must restate the period it now reports: " + JSON.stringify(afterSelect),
    );
    assert(afterSelect.writes === 0, "reading another period must write nothing: " + JSON.stringify(afterSelect));
    record("identity Reports re-measures at a stored period", {
      period: other.period_id,
      data_date: other.end_date,
      posts: bodies.length,
    });
  } else {
    record("identity Reports measures one stored period on this register", {
      periods: direct.periods.length,
      stored_period: measuredPeriod ? measuredPeriod.period_id : null,
      data_date: seriesRequest.data_date || null,
    });
  }

  // The document writes nothing at all, whatever the visitor did to reach this point.
  const writes = calls.filter((call) => ["PUT", "PATCH", "DELETE"].includes(call.method));
  assert(writes.length === 0, "the bound reports screen is read-only: " + JSON.stringify(writes));
  const strayPosts = calls.filter((call) => call.method === "POST" && !/\/p6\/earned-value(\/periods)?$/.test(call.url));
  assert(strayPosts.length === 0, "only the two measures may be POSTed: " + JSON.stringify(strayPosts));

  const allCalls = await page.evaluate(`window.__repCalls.slice()`);
  const nonReads = allCalls.filter((call) => call.method !== "GET" && !/\/p6\/earned-value(\/periods)?$/.test(call.url));
  assert(nonReads.length === 0, "every request outside the two measures must be a read: " + JSON.stringify(nonReads));
  record("identity Reports reads only and re-measures on request", {
    reads: allCalls.filter((call) => call.method === "GET").length,
    measures: allCalls.filter((call) => call.method === "POST").length,
  });

  await page.screenshot("identity-reports-live-en.png");

  // Persian: the UI copy translates, the platform's own strings do not.
  await page.navigate(
    `${baseUrl}/identity/reports?project=${encodeURIComponent(projectId)}&lang=fa`,
    "[data-cubi-context]",
    "identity Reports in Persian",
  );
  await page.waitFor(
    `document.documentElement.dir === "rtl" && (${answered})`,
    "Persian RTL identity Reports renders its bound sections",
    90000,
  );
  const persian = await page.evaluate(`(() => {
    const view = document.querySelector("#view");
    return {
      dir: document.documentElement.dir,
      lang: document.documentElement.lang,
      heading: (view.querySelector("h1") || {}).textContent ? view.querySelector("h1").textContent.replace(/\\s+/g, " ").trim() : "",
      text: view.textContent.replace(/\\s+/g, " "),
      mode: window.__CUBI_IDENTITY__.environmentDataMode,
      project: window.__CUBI_IDENTITY__.projectId,
    };
  })()`);
  assert(persian.dir === "rtl" && persian.lang === "fa", "the identity document must honour the locale: " + JSON.stringify(persian));
  assert(
    persian.mode === "live-cubi" && persian.project === projectId,
    "the Persian leg must read the same live project: " + JSON.stringify(persian),
  );
  assert(
    persian.heading && persian.heading !== painted.heading,
    "Persian must translate the UI copy, not mirror English: " +
      JSON.stringify({ persian: persian.heading, english: painted.heading }),
  );
  for (const served of [direct.ev_contract, ...direct.limitations].filter(Boolean)) {
    assert(persian.text.includes(String(served)), `a server string must survive untranslated in Persian: ${served}`);
  }
  if (direct.ev_currency) assert(persian.text.includes(direct.ev_currency), "the served currency code is not translated: " + direct.ev_currency);
  if (direct.project_name) assert(persian.text.includes(direct.project_name), "the Persian view keeps the platform's own project name");
  record("identity Reports is real RTL Persian over the same served strings", {
    heading: persian.heading,
    kept: [direct.ev_contract, ...direct.limitations].filter(Boolean).length,
  });

  // Responsive: the printed document must fit a phone viewport without sideways overflow.
  await page.cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 1,
    mobile: true,
  });
  await page.waitFor(
    `document.documentElement.scrollWidth <= window.innerWidth + 1`,
    "identity Reports fits a 390px viewport",
    20000,
  );
  const phone = await page.evaluate(
    `({ scroll_width: document.documentElement.scrollWidth, inner_width: window.innerWidth,
       sections: document.querySelectorAll("#view [data-rep-section]").length })`,
  );
  assert(
    phone.sections === 7,
    "all seven report sections must exist on a phone viewport: " + JSON.stringify(phone),
  );
  record("identity Reports is responsive at 390px", phone);
  await page.screenshot("identity-reports-live-mobile.png");
  await page.cdp.send("Emulation.clearDeviceMetricsOverride");

  const newExceptions = EXCEPTIONS.slice(exceptionMark);
  const newConsoleErrors = CONSOLE_ERRORS.slice(consoleMark);
  assert(
    newExceptions.length === 0,
    "the reports document must throw no page exception: " +
      JSON.stringify(newExceptions.map((entry) => entry.text.slice(0, 160))),
  );
  assert(
    newConsoleErrors.length === 0,
    "the reports document must log no console error: " +
      JSON.stringify(newConsoleErrors.map((entry) => entry.text.slice(0, 160))),
  );
}

/**
 * Identity AI Assistant journey (stage 4 — the workbench-route binding).
 *
 * Same rule as the three legs above: the witness asks the routes the document asks and
 * compares every painted value with the platform's answer, so it asserts no fixture of its
 * own. Six things must hold on a served runtime. The environment states a live read and
 * resolves the carried project. The surface block prints the context route's own members —
 * the actor, the two permissions, the three contract versions, the studio count — and no row
 * is a screen-side derivation. The studio table is the route's list, in its order, with the
 * blocked_reason the platform wrote for the studios that cannot execute. A sentence typed
 * into the composer is sent by the document to the two routes that answer sentences, and the
 * plan card prints the answer the screen received, including the correlation id the route
 * echoed rather than the token the page generated. The turn frame prints the refusal the
 * turn route gave, which is what the preview's own CUBI_AI_ENABLED state means for this
 * environment: the leg reads that state and records it instead of setting it. And the ledger
 * column states the runtime's answer, refusal included, with no approval control and no
 * proposal row that was never made.
 */
async function runIdentityAssistantJourney(page, baseUrl) {
  const exceptionMark = EXCEPTIONS.length;
  const consoleMark = CONSOLE_ERRORS.length;

  // One profile and one session for the whole identity family, as in the legs above.
  const signedIn = await page.evaluate(
    `fetch("/api/session", { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then((response) => response.ok)
      .catch(() => false)`,
    { awaitPromise: true },
  );
  if (!signedIn) {
    await page.navigate(`${baseUrl}/login`, 'form[action="/preview/login"]', "identity assistant sign-in");
    await page.click('button[name="role"][value="planner"]');
    await page.waitFor(`location.pathname === "/workbench/"`, "planner lands on the Personal Workbench", 30000);
    record("identity assistant leg signs its own planner session", {});
  } else {
    record("identity assistant leg reuses the planner session the identity legs opened", {});
  }

  const register = await page.evaluate(`(async () => {
    const response = await fetch("/api/projects", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
    const body = await response.json().catch(() => null);
    return ((body && body.projects) || []).map((row) => String(row.project_id)).sort();
  })()`, { awaitPromise: true });
  assert(register.length > 0, "the planner session must hold a project register for the assistant leg: " + JSON.stringify(register));
  const projectId = register[0];

  /* CUBI_AI_ENABLED is a deployment fact this leg may read and record but never set: flipping it
     would change the Engineering assistant other journeys depend on. The preview's own health
     answer states whether a turn surface is composed, and the turn route's answer is what the
     screen has to print — so the leg compares the painted frame with the route, not with a wish. */
  const health = await page.evaluate(`(async () => {
    const response = await fetch("/preview/health", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
    const body = await response.json().catch(() => null);
    const assistant = (body && body.assistant) || {};
    return {
      status: response.status,
      enabled: typeof assistant.enabled === "boolean" ? assistant.enabled : null,
      actions_enabled: typeof assistant.actions_enabled === "boolean" ? assistant.actions_enabled : null,
      turn_surface_composed: typeof assistant.turn_surface_composed === "boolean" ? assistant.turn_surface_composed : null,
      provider_environment_complete: typeof assistant.provider_environment_complete === "boolean"
        ? assistant.provider_environment_complete : null,
    };
  })()`, { awaitPromise: true });
  assert(
    health.status >= 200 && health.status < 300 && health.enabled !== null,
    "the preview must state its own AI configuration to the assistant leg: " + JSON.stringify(health),
  );
  record("identity assistant leg witnesses the preview's own CUBI_AI_ENABLED state", health);

  /* The language is a query parameter rather than an inherited preference, exactly as the
     reports leg states it: this profile ends its scenario half in Persian. */
  await page.navigate(
    `${baseUrl}/identity/ai?project=${encodeURIComponent(projectId)}&lang=en`,
    "[data-cubi-context]",
    "identity assistant document",
  );
  /* Every /api/ call from here on is recorded with its body and its answer, so the figures the
     leg compares are the ones the document itself received, not a re-ask of a different request. */
  await page.evaluate(`(() => {
    if (window.__aiCalls) return;
    window.__aiCalls = [];
    const original = window.fetch;
    window.fetch = function (input, init) {
      const url = String(typeof input === "string" ? input : (input && input.url) || "");
      const method = String((init && init.method) || (typeof input === "object" && input && input.method) || "GET").toUpperCase();
      const body = init && typeof init.body === "string" ? init.body : null;
      if (url.indexOf("/api/") === -1) return original.apply(this, arguments);
      const entry = { method, url, body, status: null, answer: null };
      window.__aiCalls.push(entry);
      return original.apply(this, arguments).then((response) => {
        entry.status = response.status;
        response.clone().json().then((json) => { entry.answer = json; }, () => {});
        return response;
      });
    };
  })()`);
  // A bound screen is witnessed once it has answered: the surface block names the resolved
  // project, so it decides when the load is over.
  const answered = `(() => { const c = window.__CUBI_IDENTITY__;
    const head = document.querySelector('#view [data-ai-section="head"]');
    return Boolean(c) && c.environment === "assistant" && c.projectState === "verified"
      && c.dataMode === "live-cubi" && head && !head.querySelector(".skeleton")
      && head.textContent.indexOf(c.projectId) !== -1; })()`;
  await page.waitFor(answered, "the bound assistant environment answers from the workbench context", 90000);

  /* The spy went up after the document had already read the screen's data, so what this wait
     proves is the reload half: the control re-asks the route whose rows are painted. The load-time
     read is witnessed separately, from the resource entries the document itself produced. */
  await page.click('[data-action="source-retry"]');
  await page.waitFor(
    `window.__aiCalls.filter((call) => call.url.indexOf("/workbench/context") !== -1).length >= 1`,
    "the assistant screen re-asks the workbench context when its reload control is clicked",
    30000,
  );

  /* The same three routes, asked outside the document, so a painted value has to survive being
     read twice: once by the screen and once by the witness. */
  const direct = await page.evaluate(`(async () => {
    const get = (path) => fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
      .then(async (response) => ({ status: response.status, body: await response.json().catch(() => null) }));
    const [session, context, ledger] = await Promise.all([
      get("/api/session"),
      get("/api/projects/" + encodeURIComponent(${JSON.stringify(projectId)}) + "/workbench/context"),
      get("/api/projects/" + encodeURIComponent(${JSON.stringify(projectId)}) + "/ai/actions/proposals"),
    ]);
    const str = (value) => (value == null ? "" : String(value));
    const project = (context.body && context.body.project) || {};
    const actor = (context.body && context.body.actor) || {};
    const permissions = (context.body && context.body.permissions) || {};
    return {
      session_user: (session.body && (session.body.user_id || (session.body.session || {}).user_id)) || null,
      context_status: context.status,
      context_error: context.status < 400 ? null : (context.body && context.body.code) || ("HTTP_" + context.status),
      contract: (context.body && context.body.contract_version) || null,
      environment_name: (context.body && context.body.environment) || null,
      data_date: (context.body && context.body.data_date) || null,
      project_id: project.project_id || null,
      project_name: project.name || null,
      project_status: project.status || null,
      date_system: project.date_system || null,
      revision: project.revision == null ? null : String(project.revision),
      actor_user_id: actor.user_id || null,
      actor_roles: ((actor.roles) || []).map(String),
      can_read: permissions.can_read == null ? null : Boolean(permissions.can_read),
      can_propose: permissions.can_propose == null ? null : Boolean(permissions.can_propose),
      studios: ((context.body && context.body.studios) || []).map((studio) => ({
        id: studio.id || null, intent: studio.intent || null, status: studio.status || null,
        service: studio.service || null, can_open: Boolean(studio.can_open),
        can_execute: Boolean(studio.can_execute), blocked_reason: studio.blocked_reason || null,
        help_topic: studio.help_topic || null,
      })),
      ledger_status: ledger.status,
      ledger_error: ledger.status < 400 ? null : (ledger.body && ledger.body.code) || ("HTTP_" + ledger.status),
      ledger_contract: (ledger.body && ledger.body.contract_version) || null,
      ledger_rows: ((ledger.body && ledger.body.proposals) || []).map((record) => ({
        proposal_id: str(record.proposal_id), tool_name: str(record.tool_name), action: str(record.action),
        status: str(record.status), requested_by: str(record.requested_by),
        decided_by: str(record.decided_by == null ? "" : record.decided_by),
        requires_human_approval: record.requires_human_approval == null ? null : Boolean(record.requires_human_approval),
      })),
    };
  })()`, { awaitPromise: true });
  assert(
    direct.context_status >= 200 && direct.context_status < 300,
    "the workbench context must answer the witness for the assistant leg: " + JSON.stringify(direct.context_error),
  );
  assert(direct.project_id === projectId, "the context must be the carried project: " + direct.project_id);
  assert(direct.studios.length > 0, "the workbench must mount at least one studio the screen can list");

  const painted = await page.evaluate(`(() => {
    const view = document.querySelector("#view");
    const all = (selector) => Array.from(view.querySelectorAll(selector));
    const text = (node) => (node ? node.textContent.replace(/\\s+/g, " ").trim() : null);
    const attr = (node, name) => (node ? node.getAttribute(name) || "" : "");
    const cells = (row) => Array.from(row.querySelectorAll("td")).map((td) => ({
      text: text(td) || "", title: td.getAttribute("title") || "",
    }));
    const c = window.__CUBI_IDENTITY__;
    const line = document.querySelector("[data-cubi-context]");
    const headRow = (pair) => [
      text(pair.querySelector("dt")), text(pair.querySelector("dd")),
      attr(pair.querySelector("dd"), "data-served"),
    ];
    return {
      environment: c.environment,
      dataMode: c.dataMode,
      environmentDataMode: c.environmentDataMode,
      dataCode: c.dataCode,
      projectState: c.projectState,
      projectId: c.projectId,
      line_text: text(line),
      line_mode: line.getAttribute("data-cubi-data-mode"),
      heading: text(view.querySelector("h1")),
      head_rows: all('[data-ai-section="head"] dl > div').map(headRow),
      head_frame: text(view.querySelector('[data-ai-section="head"] .state-box')),
      surface_code: text(view.querySelector('[data-ai-section="head"] .card__body p.mono')),
      studios_rows: all('[data-ai-section="studios"] tbody tr')
        .filter((row) => row.querySelectorAll("td").length === 7).map(cells),
      studios_notes: all('[data-ai-section="studios"] tbody tr')
        .filter((row) => row.querySelectorAll("td[colspan]").length).map(text),
      studios_frame: text(view.querySelector('[data-ai-section="studios"] .state-box')),
      studios_contract: text(view.querySelector('[data-ai-section="studios"] .caps-label')),
      ledger_rows: all('[data-ai-section="proposals"] tbody tr').map(cells),
      ledger_frame: text(view.querySelector('[data-ai-section="proposals"] .state-box')),
      /* A refusal frame and an emptiness frame are different shapes of the same box: the blocked one
         carries a title and the server's code line, the empty one carries neither. Reading the shape
         rather than the words lets this leg prove which of the two the route earned. */
      ledger_frame_title: text(view.querySelector('[data-ai-section="proposals"] .state-box h3')),
      ledger_frame_code: text(view.querySelector('[data-ai-section="proposals"] .state-box p.mono')),
      ledger_contract: text(view.querySelector('[data-ai-section="proposals"] .caps-label')),
      exchanges: all("#view .msg--user").length,
      plan_sections: all('#view [data-ai-section="plan"]').length,
      turn_sections: all('#view [data-ai-section="turn"]').length,
      sections: all("#view [data-ai-section]").length,
      approval_controls: all('#view [data-action*="approve"], #view [data-action*="reject"], #view button[name="decision"]').length,
      composer_input: Boolean(view.querySelector('[data-role="ai-input"]')),
      scope_line: text(view.querySelector(".composer .context-note")),
      body_text: view.textContent.replace(/\\s+/g, " "),
      engineering_bundle: performance.getEntriesByType("resource")
        .map((entry) => entry.name)
        .filter((name) => /main\\.bundle\\.js|\\/styles\\.css|\\/dist\\//.test(name)),
      api_reads: performance.getEntriesByType("resource")
        .map((entry) => entry.name.replace(/^https?:\\/\\/[^/]+/, ""))
        .filter((name) => name.includes("/api/"))
        .sort(),
    };
  })()`);

  assert(
    painted.environment === "assistant" && painted.projectId === projectId && painted.projectState === "verified",
    "the deep link must resolve the carried project on the assistant environment: " + JSON.stringify(painted),
  );
  assert(
    painted.dataMode === "live-cubi" && painted.environmentDataMode === "live-cubi" && painted.line_mode === "live-cubi",
    "the bound assistant environment must state a live read: " + JSON.stringify(painted),
  );
  assert(
    /live CUBI data/i.test(painted.line_text) && !/sample/i.test(painted.line_text),
    "a live read is never labelled sample: " + painted.line_text,
  );
  assert(painted.dataCode === null, "an answered assistant load publishes no block code: " + painted.dataCode);
  assert(painted.head_frame === null, "the answered surface block must not be a state frame: " + painted.head_frame);
  assert(painted.composer_input, "the bound assistant must still offer the composer the routes answer");

  /* Reads stay inside the workbench family plus the bridge's own session and register reads.
     Mission 63841 extended the assistant screen with the provider channel, so its two exact
     routes join the family by name; every other path still fails this gate. */
  const readAllowed = [
    /^\/api\/session$/,
    /^\/api\/projects$/,
    /^\/api\/projects\/[^/]+\/workbench\/(context|command)$/,
    /^\/api\/projects\/[^/]+\/ai\/assistant\/turn$/,
    /^\/api\/projects\/[^/]+\/ai\/actions\/proposals$/,
    /^\/api\/projects\/[^/]+\/ai\/provider\/status$/,
    /^\/api\/projects\/[^/]+\/ai\/provider\/chat$/,
  ];
  const outside = screenReadsOnly(painted.api_reads).filter((path) => {
    const clean = path.split("?")[0];
    return !readAllowed.some((pattern) => pattern.test(clean));
  });
  assert(outside.length === 0, "the bound assistant screen may read nothing outside the workbench family: " + JSON.stringify(outside));
  assert(
    painted.api_reads.length >= 3,
    "the assistant document must have read the platform it prints: " + JSON.stringify(painted.api_reads),
  );
  /* The load-time read is witnessed by what it made the screen say, not by counting entries: every
     row below — the served contract, the studio count, the two permissions, the actor's roles — is
     a member of the workbench context answer, and each is compared with the same route re-read by
     the leg. A screen painting from an authored cache could not match all of them at once. */
  assert(
    painted.api_reads.some((name) => /\/workbench\/context$/.test(name.split("?")[0])),
    "the context route must be among the reads the document made: " + JSON.stringify(painted.api_reads),
  );
  assert(
    painted.engineering_bundle.length === 0,
    "the identity document must load no Engineering bundle or stylesheet: " + JSON.stringify(painted.engineering_bundle),
  );

  /* The surface rows, against the context route the witness asked a second time. A row whose value
     the platform did not state prints as an em dash, so an empty cell is a claim of its own. */
  assert(painted.head_rows.length === 15, "the bound surface states fifteen served rows: " + JSON.stringify(painted.head_rows));
  const [
    projectIdRow, projectNameRow, projectStatusRow, calendarRow, revisionRow, dataDateRow,
    environmentRow, contractRow, turnContractRow, runtimeContractRow, rolesRow, readRow,
    proposeRow, studioCountRow, correlationRow,
  ] = painted.head_rows;
  assert(projectIdRow[2] === projectId, "the surface must name the carried project: " + JSON.stringify(projectIdRow));
  if (direct.project_name) assert(projectNameRow[2] === direct.project_name, "the project name must be the platform's: " + JSON.stringify(projectNameRow));
  if (direct.project_status) assert(projectStatusRow[2] === direct.project_status, "the status must be the platform's: " + JSON.stringify(projectStatusRow));
  if (direct.date_system) assert(calendarRow[2] === direct.date_system, "the calendar must be the project's own: " + JSON.stringify(calendarRow));
  if (direct.revision !== null) assert(revisionRow[2] === direct.revision, "the revision must be the project's own: " + JSON.stringify(revisionRow));
  if (direct.data_date) assert(dataDateRow[2] === direct.data_date, "the data date must be the platform's: " + JSON.stringify(dataDateRow));
  if (direct.environment_name) assert(environmentRow[2] === direct.environment_name, "the environment must be the served name: " + JSON.stringify(environmentRow));
  assert(contractRow[2] === direct.contract, "the workbench contract shown must be the served one: " + JSON.stringify(contractRow));
  assert(turnContractRow[2] === "", "no turn contract exists before a sentence is answered: " + JSON.stringify(turnContractRow));
  assert(
    runtimeContractRow[2] === (direct.ledger_status < 400 ? direct.ledger_contract : ""),
    "the runtime contract prints only when the ledger answered: " + JSON.stringify(runtimeContractRow),
  );
  if (direct.actor_roles.length) {
    assert(rolesRow[2] === direct.actor_roles.join(", "), "the roles must be the session's own: " + JSON.stringify(rolesRow));
  }
  const flag = (value) => (value === true ? "Yes" : value === false ? "No" : "—");
  assert(readRow[2] === flag(direct.can_read), "the read permission must be the platform's: " + JSON.stringify(readRow));
  assert(proposeRow[2] === flag(direct.can_propose), "the propose permission must be the platform's: " + JSON.stringify(proposeRow));
  assert(studioCountRow[2] === String(direct.studios.length), "the studio count must be the list the route sent: " + JSON.stringify(studioCountRow));
  assert(correlationRow[2] === "", "no correlation id exists before a sentence is sent: " + JSON.stringify(correlationRow));
  if (direct.session_user) {
    assert(painted.body_text.includes(direct.session_user), "the actor the session names must be printed: " + direct.session_user);
  }
  assert(painted.body_text.includes(direct.contract), "the served contract version must be printed verbatim: " + direct.contract);

  // The studio table: the route's rows, in its order, with the platform's own blocked reasons.
  assert(
    painted.studios_frame === null && painted.studios_rows.length === direct.studios.length,
    "the studio table must be the list the context route sent: " +
      JSON.stringify({ painted: painted.studios_rows.length, served: direct.studios.length }),
  );
  assert(painted.studios_contract.includes(direct.contract), "the table must name the contract that listed it: " + painted.studios_contract);
  direct.studios.forEach((studio, index) => {
    const row = painted.studios_rows[index];
    assert(
      JSON.stringify([row[0].text, row[1].text, row[2].text, row[3].text])
        === JSON.stringify([studio.id, studio.intent, studio.status, studio.service]),
      `the ${studio.id} row must be the served strings: ` + JSON.stringify({ painted: row, served: studio }),
    );
    assert(
      row[4].text === flag(studio.can_open) && row[5].text === flag(studio.can_execute),
      `the ${studio.id} capabilities must be the served booleans: ` + JSON.stringify({ painted: row.slice(4, 6), served: studio }),
    );
    assert(
      row[6].title.startsWith(String(studio.help_topic || "")),
      `the ${studio.id} help column must be the served topic: ` + JSON.stringify({ painted: row[6], served: studio }),
    );
    if (studio.blocked_reason) {
      assert(
        painted.studios_notes.some((note) => note.includes(studio.blocked_reason)),
        `the ${studio.id} blocked reason must be the platform's own words: ` + studio.blocked_reason.slice(0, 60),
      );
    }
  });
  const blockedServed = direct.studios.filter((studio) => studio.blocked_reason).length;
  assert(
    painted.studios_notes.length === blockedServed,
    "a blocked reason is printed once per studio the platform blocked: " +
      JSON.stringify({ painted: painted.studios_notes.length, served: blockedServed }),
  );

  // The ledger: the runtime's rows, or the runtime's refusal, never an authored proposal.
  if (direct.ledger_status < 400) {
    /* The platform answered with an empty list, which this screen renders as its own emptiness frame —
       no title, no code line, no row. A frame carrying a code here would be a refusal the route never
       issued; a row would be a proposal the runtime never made. */
    assert(
      direct.ledger_rows.length === 0
        ? (painted.ledger_rows.length === 0 && painted.ledger_frame !== null
            && painted.ledger_frame_title === null && painted.ledger_frame_code === null)
        : (painted.ledger_frame === null && painted.ledger_rows.length === direct.ledger_rows.length),
      "an answered ledger must print the served rows or the served emptiness: " +
        JSON.stringify({
          painted: painted.ledger_rows.length, served: direct.ledger_rows.length,
          frame: painted.ledger_frame, title: painted.ledger_frame_title, code: painted.ledger_frame_code,
        }),
    );
    assert(painted.ledger_contract === direct.ledger_contract, "the ledger must name its own contract: " + painted.ledger_contract);
  } else {
    assert(
      painted.ledger_rows.length === 0 && painted.ledger_frame_title
        && String(painted.ledger_frame || "").includes(String(direct.ledger_error)),
      "a refused ledger must show the server's code instead of rows: " +
        JSON.stringify({ frame: painted.ledger_frame, title: painted.ledger_frame_title, code: direct.ledger_error }),
    );
    assert(
      painted.surface_code === direct.ledger_error,
      "the surface block states the ledger's own error code: " + JSON.stringify([painted.surface_code, direct.ledger_error]),
    );
    record("identity assistant states the refused action ledger with the server's own code", {
      code: direct.ledger_error,
    });
  }
  assert(painted.approval_controls === 0, "this page must offer no approval control: " + painted.approval_controls);
  /* Before a sentence, the thread is honestly empty: an exchange painted without a request would
     be the authored transcript the prototype shipped. */
  assert(
    painted.exchanges === 0 && painted.plan_sections === 1 && painted.turn_sections === 1 && painted.sections === 5,
    "an unasked assistant offers two empty frames and no transcript: " + JSON.stringify(painted),
  );
  assert(
    painted.scope_line && painted.scope_line.includes(projectId),
    "the composer states which project its sentence reaches: " + painted.scope_line,
  );

  /* One sentence, asked through the composer the document renders. The leg never posts the
     routes itself: the two requests below are the screen's, with the screen's own body. */
  const commandRoute = "/workbench/command";
  const turnRoute = "/ai/assistant/turn";
  const sentence = "compare the scenarios";
  await page.evaluate(
    `(() => { const input = document.querySelector('[data-role="ai-input"]'); input.value = ${JSON.stringify(sentence)}; })()`,
  );
  await page.click('[data-action="ai-submit"] button[type="submit"]');
  await page.waitFor(
    `window.__aiCalls.filter((call) => call.method === "POST").length >= 2`,
    "a typed sentence reaches the two routes that answer sentences",
    60000,
  );
  await page.waitFor(
    `(() => { const plan = document.querySelector('#view [data-ai-section="plan"]');
      return Boolean(plan) && !plan.querySelector(".skeleton") && plan.textContent.indexOf(${JSON.stringify(sentence)}) === -1
        || Boolean(document.querySelector('#view [data-ai-section="plan"] .state-box')); })()`,
    "the plan frame answers or refuses",
    60000,
  );
  /* The recorded answers settle a microtask after the repaint. A value the leg cannot read is a
     reason to stop, not a reason to assume one. */
  await page.waitFor(
    `window.__aiCalls.every((call) => call.answer !== null)`,
    "every call the document made must have an answer the leg can read",
    30000,
  );

  const asked = await page.evaluate(`(() => {
    const view = document.querySelector("#view");
    const all = (selector) => Array.from(view.querySelectorAll(selector));
    const text = (node) => (node ? node.textContent.replace(/\\s+/g, " ").trim() : null);
    const planSection = all('[data-ai-section="plan"]').pop();
    const turnSection = all('[data-ai-section="turn"]').pop();
    const badges = Array.from((planSection || view).querySelectorAll(".badge[data-served]")).map((badge) =>
      badge.getAttribute("data-served"));
    const rows = all('[data-ai-section="head"] dl > div');
    return {
      exchanges: all("#view .msg--user").length,
      asked_text: text(all("#view .msg--user .msg__bubble").pop()),
      correlation_line: text(rows[rows.length - 1]),
      plan_badges: badges,
      plan_text: text(planSection),
      plan_frame: text(planSection ? planSection.querySelector(".state-box") : null),
      plan_question_buttons: all('[data-action="ai-question"]').map((button) => button.getAttribute("data-text") || ""),
      turn_text: text(turnSection),
      turn_frame: text(turnSection ? turnSection.querySelector(".state-box") : null),
      turn_bubble: text(turnSection ? turnSection.querySelector(".msg--ai") : null),
      calls: window.__aiCalls.filter((call) => call.method === "POST").map((call) => ({
        url: call.url, body: call.body, status: call.status, answer: call.answer,
      })),
    };
  })()`);

  const commandCall = asked.calls.find((call) => call.url.endsWith(commandRoute));
  const turnCall = asked.calls.find((call) => call.url.endsWith(turnRoute));
  assert(
    commandCall && turnCall,
    "one sentence must be answered by exactly the two routes that take sentences: " +
      JSON.stringify(asked.calls.map((call) => call.url)),
  );
  const commandBody = JSON.parse(commandCall.body || "null");
  const turnBody = JSON.parse(turnCall.body || "null");
  /* The request shapes the server validates, witnessed as the document's own rather than as the
     leg's: three keys for a plan, four for a turn, and an id the route's regex accepts. */
  assert(
    JSON.stringify(Object.keys(commandBody).sort()) === JSON.stringify(["command", "correlation_id", "locale"]),
    "the command request must carry only the members the route parses: " + JSON.stringify(commandBody),
  );
  assert(
    JSON.stringify(Object.keys(turnBody).sort()) === JSON.stringify(["expected_revision", "history", "language", "message"]),
    "the turn request must carry only the members the route parses: " + JSON.stringify(turnBody),
  );
  assert(commandBody.command === sentence, "the command route must be asked the sentence typed: " + commandBody.command);
  assert(turnBody.message === sentence, "the turn route must be asked the same sentence: " + turnBody.message);
  assert(
    /^[A-Za-z0-9][A-Za-z0-9._:-]{7,63}$/.test(String(commandBody.correlation_id || "")),
    "the sent correlation id must match the pattern the route validates: " + commandBody.correlation_id,
  );
  assert(commandBody.locale === "en" && turnBody.language === "en", "the locale must be a tag the route accepts: " + JSON.stringify([commandBody.locale, turnBody.language]));
  assert(
    Number.isInteger(turnBody.expected_revision) && turnBody.expected_revision === Number(direct.revision),
    "the turn must carry the project's own revision as an integer: " +
      JSON.stringify({ sent: turnBody.expected_revision, served: direct.revision }),
  );
  assert(
    Array.isArray(turnBody.history) && turnBody.history.length <= 12,
    "the history must stay inside the route's own cap: " + JSON.stringify(turnBody.history),
  );

  // The plan card is the command route's answer, printed as it answered.
  const planAnswer = commandCall.answer || {};
  assert(
    commandCall.status >= 200 && commandCall.status < 300,
    "the command route must answer the sentence the document sent: " + JSON.stringify(commandCall.status),
  );
  assert(
    String(planAnswer.correlation_id || "") === String(commandBody.correlation_id),
    "the route echoes the request token, and the card prints that echo: " + JSON.stringify([planAnswer.correlation_id, commandBody.correlation_id]),
  );
  assert(
    asked.plan_frame === null && Boolean(asked.plan_text),
    "an answered plan must paint a card, not a state frame: " + JSON.stringify(asked.plan_frame),
  );
  const planFields = [
    planAnswer.intent || "",
    planAnswer.studio || "",
    planAnswer.status || "",
    planAnswer.refusal || "",
  ];
  assert(
    JSON.stringify(asked.plan_badges) === JSON.stringify(planFields),
    "the four plan badges must be the command route's own four strings, in order: " +
      JSON.stringify({ painted: asked.plan_badges, served: planFields }),
  );
  if (planAnswer.reason) {
    assert(asked.plan_text.includes(planAnswer.reason), "the plan's own reason sentence must be printed: " + planAnswer.reason.slice(0, 70));
  }
  const servedOptions = (planAnswer.questions || []).flatMap((question) => (question.options || []).map((option) => String(option.label || "")));
  for (const question of planAnswer.questions || []) {
    if (question.prompt) assert(asked.plan_text.includes(question.prompt), "the route's question must be printed: " + String(question.prompt).slice(0, 60));
  }
  assert(
    JSON.stringify([...servedOptions].sort()) === JSON.stringify([...asked.plan_question_buttons].sort()),
    "the offered options must be exactly the ones the route sent: " +
      JSON.stringify({ painted: asked.plan_question_buttons, served: servedOptions }),
  );
  assert(
    asked.correlation_line && asked.correlation_line.includes(String(planAnswer.correlation_id)),
    "the surface must print the correlation id the route echoed: " + JSON.stringify(asked.correlation_line),
  );
  assert(asked.asked_text === sentence, "the thread must keep the sentence the visitor typed: " + asked.asked_text);
  assert(asked.exchanges === 1, "one sentence is one exchange: " + asked.exchanges);

  // The turn: whatever the route answered is what the frame states, refusal included.
  const turnAnswer = turnCall.answer || {};
  /* A refusal is a status the route answered with a code, not a status the leg guessed: the frame must
     carry the literal, because that is the only assistant answer this preview can give. */
  const turnCode =
    turnCall.status >= 400 || turnAnswer.code
      ? String(turnAnswer.code || "HTTP_" + turnCall.status)
      : null;
  if (turnCode) {
    assert(
      asked.turn_frame && asked.turn_frame.includes(turnCode),
      "a refused turn must show the route's own code rather than an answer: " +
        JSON.stringify({ frame: asked.turn_frame, code: turnCode, status: turnCall.status }),
    );
    assert(asked.turn_bubble === null, "a refused turn paints no assistant answer: " + asked.turn_bubble);
    assert(
      health.enabled === false || health.turn_surface_composed === false,
      "a refused turn on a live environment means the preview never composed the surface: " + JSON.stringify(health),
    );
    record("identity assistant prints the turn refusal instead of an invented answer", {
      code: turnCode,
      status: turnCall.status,
      ai_enabled: health.enabled,
      turn_surface_composed: health.turn_surface_composed,
      actions_enabled: health.actions_enabled,
      provider_environment_complete: health.provider_environment_complete,
    });
  } else {
    assert(
      asked.turn_bubble && asked.turn_text.includes(String(turnAnswer.message || "")),
      "an answered turn must print the route's own message: " +
        JSON.stringify({ painted: asked.turn_text, served: turnAnswer }),
    );
  }
  /* The command answer carries a refusal code of its own when no studio owns the intent; either
     way the screen states the platform's word rather than a fallback. */
  if (planAnswer.refusal) {
    assert(asked.plan_text.includes(String(planAnswer.refusal)), "a plan refusal is printed verbatim: " + planAnswer.refusal);
  }
  record("identity assistant prints the command route's own plan", {
    correlation_id: planAnswer.correlation_id,
    intent: planAnswer.intent || null,
    studio: planAnswer.studio || null,
    status: planAnswer.status || null,
    refusal: planAnswer.refusal || null,
    questions: (planAnswer.questions || []).length,
    turn_code: turnCode,
  });

  // Nothing the prototype authored survives on the bound document.
  for (const invented of (
    ["A240", "SC-03", "Guardrail", "Evidence for", "Verified against", "D. Whitfield", "Sara Ahmadi",
      "PM-100", "ME-500", "PRJ-2401", "Guideway", "October 2026", "\u20ac", "7.58"]
  )) {
    assert(!asked.turn_text.includes(invented) && !asked.plan_text.includes(invented), `the ${invented} prototype string must not be painted: ` + JSON.stringify([asked.plan_text, asked.turn_text]).slice(0, 200));
  }

  // Responsive: five sections must exist on a phone viewport without sideways overflow.
  await page.cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 1,
    mobile: true,
  });
  await page.waitFor(
    `document.documentElement.scrollWidth <= window.innerWidth + 1`,
    "identity Assistant fits a 390px viewport",
    20000,
  );
  const phone = await page.evaluate(
    `({ scroll_width: document.documentElement.scrollWidth, inner_width: window.innerWidth,
       sections: document.querySelectorAll("#view [data-ai-section]").length,
       exchanges: document.querySelectorAll("#view .msg--user").length })`,
  );
  assert(
    phone.sections === 5 && phone.exchanges === 1,
    "the head, the studio table, the ledger and one exchange must exist on a phone viewport: " + JSON.stringify(phone),
  );
  record("identity Assistant is responsive at 390px", phone);
  await page.screenshot("identity-assistant-live-mobile.png");
  await page.cdp.send("Emulation.clearDeviceMetricsOverride");

  // Persian keeps the served strings verbatim and translates only the UI copy.
  await page.navigate(
    `${baseUrl}/identity/ai?project=${encodeURIComponent(projectId)}&lang=fa`,
    "[data-cubi-context]",
    "identity Assistant in Persian",
  );
  await page.waitFor(
    `(() => { const c = window.__CUBI_IDENTITY__;
      const head = document.querySelector('#view [data-ai-section="head"]');
      return document.documentElement.dir === "rtl" && Boolean(c) && c.dataMode === "live-cubi"
        && head && !head.querySelector(".skeleton") && head.textContent.indexOf(c.projectId) !== -1; })()`,
    "the Persian assistant view answers over the same live read",
    90000,
  );
  const persian = await page.evaluate(`(() => {
    const c = window.__CUBI_IDENTITY__;
    const view = document.querySelector("#view");
    return {
      dir: document.documentElement.dir,
      lang: document.documentElement.lang,
      mode: c.dataMode,
      project: c.projectId,
      heading: view.querySelector("h1")?.textContent?.replace(/\\s+/g, " ").trim() ?? "",
      text: view.textContent.replace(/\\s+/g, " "),
      studios: view.querySelectorAll('[data-ai-section="studios"] tbody tr td:first-child').length,
    };
  })()`);
  assert(persian.dir === "rtl" && persian.lang === "fa", "the identity document must honour the locale: " + JSON.stringify(persian));
  assert(
    persian.mode === "live-cubi" && persian.project === projectId,
    "the Persian leg must read the same live project: " + JSON.stringify(persian),
  );
  assert(
    persian.heading && !persian.heading.includes("What the workbench itself answers"),
    "Persian must translate the UI copy, not mirror English: " + JSON.stringify(persian.heading),
  );
  for (const served of [direct.contract, ...direct.studios.map((studio) => studio.id)].filter(Boolean)) {
    assert(persian.text.includes(String(served)), `a server string must survive untranslated in Persian: ${served}`);
  }
  if (direct.project_name) assert(persian.text.includes(direct.project_name), "the Persian view keeps the platform's own project name");
  record("identity Assistant is real RTL Persian over the same served strings", {
    heading: persian.heading,
    studios: persian.studios,
  });

  const newExceptions = EXCEPTIONS.slice(exceptionMark);
  const newConsoleErrors = CONSOLE_ERRORS.slice(consoleMark);
  assert(
    newExceptions.length === 0,
    "the assistant document must throw no page exception: " +
      JSON.stringify(newExceptions.map((entry) => entry.text.slice(0, 160))),
  );
  assert(
    newConsoleErrors.length === 0,
    "the assistant document must log no console error: " +
      JSON.stringify(newConsoleErrors.map((entry) => entry.text.slice(0, 160))),
  );
}

/* Stage 5 binds the fifth and last identity environment: the landing screen. It reads exactly four
   routes — the project register, the session's portfolio selection, the workbench context and the
   project risk register — and prints no row, date, count or contract the platform did not answer. */
async function runIdentityWorkbenchJourney(page, baseUrl) {
  const exceptionMark = EXCEPTIONS.length;
  const consoleMark = CONSOLE_ERRORS.length;

  // One profile and one session for the whole identity family, as in the legs above.
  const signedIn = await page.evaluate(
    `fetch("/api/session", { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then((response) => response.ok)
      .catch(() => false)`,
    { awaitPromise: true },
  );
  if (!signedIn) {
    await page.navigate(`${baseUrl}/login`, 'form[action="/preview/login"]', "identity workbench sign-in");
    await page.click('button[name="role"][value="planner"]');
    await page.waitFor(`location.pathname === "/workbench/"`, "planner lands on the Personal Workbench", 30000);
    record("identity workbench leg signs its own planner session", {});
  } else {
    record("identity workbench leg reuses the planner session the identity legs opened", {});
  }

  /* The register is the screen's own first read, so the leg takes its target from that answer rather
     than naming a project the way a fixture would: the witnessed project is the one whose risk
     register the platform actually fills with dated responses. The census is also what the leg later
     compares the painted rows against, so it never asserts a number it has not read. */
  const candidates = await page.evaluate(`(async () => {
    const response = await fetch("/api/projects", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
    const body = await response.json().catch(() => null);
    const ids = ((body && body.projects) || []).map((row) => String(row.project_id)).sort();
    const census = [];
    for (const id of ids) {
      const read = await fetch("/api/projects/" + encodeURIComponent(id) + "/risks", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
      const payload = await read.json().catch(() => null);
      const rows = (payload && payload.risks) || [];
      const open = rows.filter((row) => row.status !== "closed");
      census.push({
        project_id: id,
        status: read.status,
        contract: (payload && payload.contract_version) || null,
        rows: rows.length,
        open: open.length,
        dated: open.filter((row) => row.response_due_date).length,
      });
    }
    return { ids, census };
  })()`, { awaitPromise: true });
  assert(candidates.ids.length > 0, "the planner session must hold a project register for the workbench leg: " + JSON.stringify(candidates));
  const chosenRow = candidates.census.find((row) => row.status < 400 && row.dated > 0);
  assert(chosenRow, "the register must hold a project whose risk responses the platform dates: " + JSON.stringify(candidates.census));
  const projectId = chosenRow.project_id;
  record("identity workbench leg takes its project from the register the screen reads", {
    register: candidates.ids,
    risk_register_census: candidates.census,
    chosen: projectId,
  });

  const workbenchUrl = (id, lang) => `${baseUrl}/identity/workbench?project=${encodeURIComponent(id)}&lang=${lang}`;

  /* The answer predicate is the hero itself: a bound landing screen is witnessed once the context
     route has named the carried project, exactly as the assistant leg waits on its head block. The
     wait budget is the identity family's own, not the Engineering Persian paint budget above. */
  const answered = `(() => { const c = window.__CUBI_IDENTITY__;
    const hero = document.querySelector('#view [data-wb-section="context"]');
    return Boolean(c) && c.environment === "workbench" && c.projectState === "verified"
      && c.dataMode === "live-cubi" && hero && !hero.querySelector(".skeleton")
      && hero.textContent.indexOf(c.projectId) !== -1; })()`;

  /* Reads stay inside the four bound routes plus the bridge's own session and register reads. The list is
     declared here, before the document loads, because two censuses read it: the resource-timing one below
     (paths) and the call-counter one below (paths and methods). One list, two views of the same load. */
  const readAllowed = [
    /^\/api\/session$/,
    /^\/api\/projects$/,
    /^\/api\/session\/portfolio$/,
    /^\/api\/projects\/[^/]+\/workbench\/context$/,
    /^\/api\/projects\/[^/]+\/risks$/,
  ];
  const isAllowedRead = (path) => readAllowed.some((pattern) => pattern.test(path));

  /* The workbench is a read: choosing a portfolio group is a write, and this screen has no control that
     could issue one. Resource timing cannot see a method, so the load is counted from a fetch wrapper
     installed before the document exists - the same new-document injection the assistant-transport and
     workspace-api legs use - read before the witness asks anything itself, so no entry is a witness call. */
  const wbCounter = await page.cdp.send("Page.addScriptToEvaluateOnNewDocument", {
    source: `
      window.__wbCalls = [];
      const wbOriginalFetch = window.fetch;
      window.fetch = function (input, init) {
        const url = String(typeof input === "string" ? input : (input && input.url) || "");
        const method = String((init && init.method) || (typeof input === "object" && input && input.method) || "GET").toUpperCase();
        if (url.indexOf("/api/") !== -1) window.__wbCalls.push({ method, url });
        return wbOriginalFetch.apply(this, arguments);
      };
    `,
  });
  await page.navigate(workbenchUrl(projectId, "en"), "[data-cubi-context]", "identity workbench document");
  await page.waitFor(answered, "the bound workbench answers from the routes it prints", 90000);
  /* The assistant leg witnessed its reload through a retry button, because its ledger refused. Here
     all four reads answer, so no refusal frame — and therefore no retry control — exists to click;
     the second read is witnessed by re-entering the document for another carried project, whose own
     resource entries are the census below. Nothing is simulated to make a button appear. */
  await page.waitFor(
    `Array.from(document.querySelectorAll('#view [data-wb-section]')).every((section) => !section.querySelector(".skeleton"))`,
    "no workbench section is left a skeleton",
    30000,
  );

  const loadCalls = await page.evaluate(`window.__wbCalls.slice()`);
  await page.cdp.send("Page.removeScriptToEvaluateOnNewDocument", { identifier: wbCounter.identifier });
  const loadWrites = loadCalls.filter((call) => call.method !== "GET");
  const loadPaths = [...new Set(loadCalls.map((call) => call.url.split("?")[0]))];
  const screenPaths = screenReadsOnly(loadPaths);
  assert(loadCalls.length > 0, "the call counter saw the workbench document read at all: " + JSON.stringify(loadCalls));
  assert(loadWrites.length === 0, "the bound landing screen issues no write: " + JSON.stringify(loadWrites));
  assert(
    screenPaths.every(isAllowedRead),
    "every request the landing document makes is an allowed read: " + JSON.stringify(screenPaths),
  );
  record("identity workbench load is counted by method and holds no write", {
    calls: loadCalls.length,
    paths: loadPaths,
    writes: loadWrites.length,
  });

  /* The same four routes plus the bridge's session read, asked outside the document, so a painted
     value has to survive being read twice: once by the screen and once by the witness. */
  const direct = await page.evaluate(`(async () => {
    const get = (path) => fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
      .then(async (response) => ({ status: response.status, body: await response.json().catch(() => null) }));
    const base = "/api/projects/" + encodeURIComponent(${JSON.stringify(projectId)});
    const [session, register, selection, context, risks] = await Promise.all([
      get("/api/session"),
      get("/api/projects"),
      get("/api/session/portfolio"),
      get(base + "/workbench/context"),
      get(base + "/risks"),
    ]);
    const str = (value) => (value == null ? "" : String(value));
    const project = (context.body && context.body.project) || {};
    const permissions = (context.body && context.body.permissions) || {};
    const riskRows = (risks.body && risks.body.risks) || [];
    const open = riskRows.filter((row) => row.status !== "closed");
    return {
      session_user: (session.body && (session.body.user_id || (session.body.session || {}).user_id)) || null,
      register_status: register.status,
      register_rows: ((register.body && register.body.projects) || []).map((row) => ({
        project_id: str(row.project_id), name: str(row.name), status: str(row.status),
        domain: str(row.business_domain), revision: str(row.revision),
        checkout: str(row.checkout_state), start_date: str(row.start_date),
      })),
      selection_status: selection.status,
      selection_error: selection.status < 400 ? null : (selection.body && selection.body.code) || ("HTTP_" + selection.status),
      selection_contract: (selection.body && selection.body.contract_version) || null,
      selection_current: (selection.body && selection.body.current) || null,
      selection_persisted: selection.body ? Boolean(selection.body.persisted) : null,
      selection_current_count: ((selection.body || {}).current_project_count) ?? null,
      selection_total_count: ((selection.body || {}).total_project_count) ?? null,
      selection_groups: ((selection.body && selection.body.portfolios) || []).map((group) => ({
        key: str(group.key), label: str(group.label), count: str(group.project_count), source: str(group.source),
      })),
      context_status: context.status,
      context_error: context.status < 400 ? null : (context.body && context.body.code) || ("HTTP_" + context.status),
      contract: (context.body && context.body.contract_version) || null,
      environment: (context.body && context.body.environment) || null,
      data_date: (context.body && context.body.data_date) || null,
      project_id: project.project_id || null,
      project_name: project.name || null,
      date_system: project.date_system || null,
      can_read: permissions.can_read == null ? null : Boolean(permissions.can_read),
      can_propose: permissions.can_propose == null ? null : Boolean(permissions.can_propose),
      studios: ((context.body && context.body.studios) || []).map((studio) => ({
        id: str(studio.id), intent: str(studio.intent), status: str(studio.status),
        service: str(studio.service), blocked_reason: str(studio.blocked_reason),
      })),
      risks_status: risks.status,
      risks_error: risks.status < 400 ? null : (risks.body && risks.body.code) || ("HTTP_" + risks.status),
      risks_contract: (risks.body && risks.body.contract_version) || null,
      open_rows: open.map((row) => ({
        risk_id: str(row.risk_id), title: str(row.title), exposure: str(row.exposure_level),
        owner: str(row.response_owner), strategy: str(row.response_strategy),
        due: str(row.response_due_date),
      })),
    };
  })()`, { awaitPromise: true });
  assert(direct.context_status < 400, "the workbench context must answer the witness: " + JSON.stringify(direct.context_error));
  assert(direct.project_id === projectId, "the context must be the carried project: " + direct.project_id);
  assert(direct.register_status < 400 && direct.register_rows.length > 0, "the register must answer the witness: " + direct.register_status);
  assert(direct.selection_status < 400, "the portfolio selection must answer the witness: " + JSON.stringify(direct.selection_error));
  assert(direct.risks_status < 400, "the risk register must answer the witnessed project: " + JSON.stringify(direct.risks_error));
  assert(direct.open_rows.length > 0, "the witnessed project must hold open risk responses: " + JSON.stringify(chosenRow));

  const painted = await page.evaluate(`(() => {
    const view = document.querySelector("#view");
    const all = (selector) => Array.from(view.querySelectorAll(selector));
    const text = (node) => (node ? node.textContent.replace(/\\s+/g, " ").trim() : null);
    const attr = (node, name) => (node ? node.getAttribute(name) || "" : "");
    const cardTitle = (selector) => {
      const section = view.querySelector(selector);
      const card = section ? section.closest("section") : null;
      return text(card ? card.querySelector(".card__title") : null);
    };
    const cardCaps = (selector) => {
      const section = view.querySelector(selector);
      const card = section ? section.closest("section") : null;
      const caps = card ? card.querySelector(".caps-label") : null;
      return { text: text(caps), title: attr(caps, "title") };
    };
    const c = window.__CUBI_IDENTITY__;
    const line = document.querySelector("[data-cubi-context]");
    return {
      environment: c.environment,
      dataMode: c.dataMode,
      environmentDataMode: c.environmentDataMode,
      dataCode: c.dataCode,
      projectState: c.projectState,
      projectId: c.projectId,
      line_text: text(line),
      line_mode: line.getAttribute("data-cubi-data-mode"),
      section_keys: all("#view [data-wb-section]").map((node) => node.getAttribute("data-wb-section")).sort(),
      skeletons: all("#view [data-wb-section] .skeleton").length,
      state_boxes: all("#view [data-wb-section] .state-box").length,
      retry_controls: all('#view [data-action="source-retry"]').length,
      open_controls: all('#view [data-action="open-live-project"]').length,
      demo_controls: all('#view [data-action="demo-toast"]').length,
      eyebrow: text(view.querySelector(".wb-hello__eyebrow")),
      hero_name: attr(view.querySelector('[data-wb-section="context"] h1'), "data-served"),
      hero_heading: text(view.querySelector('[data-wb-section="context"] h1')),
      hero_project: attr(view.querySelector(".wb-resume__text .t"), "data-served"),
      resume_line: attr(view.querySelector(".wb-resume__text .s"), "title"),
      brandline: text(view.querySelector(".wb-brandline")),
      env_cards: all(".wb-envs .env-card").map((card) =>
        Array.from(card.querySelectorAll("[data-served]")).map((node) => node.getAttribute("data-served") || "")),
      register_title: cardTitle('[data-wb-section="register"]'),
      register_cards: all('[data-wb-section="register"] .project-card').map((card) => ({
        code: card.getAttribute("data-code") || "",
        action: card.getAttribute("data-action") || "",
        id_text: text(card.querySelector(".project-card__code")),
        name_text: text(card.querySelector(".project-card__name")),
        badge: text(card.querySelector(".badge")),
        served: Array.from(card.querySelectorAll("[data-served]")).map((node) => node.getAttribute("data-served") || ""),
      })),
      register_note: text(view.querySelector('[data-wb-section="register"] .context-note')),
      risks_caps: cardCaps('[data-wb-section="risks"]'),
      agenda: all('[data-wb-section="risks"] .wb-agenda').map((row) => ({
        due: attr(row.querySelector(".wb-agenda__time"), "data-served"),
        due_text: text(row.querySelector(".wb-agenda__time")),
        title: attr(row.querySelector(".wb-agenda__title"), "title"),
        title_text: text(row.querySelector(".wb-agenda__title")),
        meta: attr(row.querySelector(".wb-agenda__meta"), "title"),
        level: attr(row.querySelector(".wb-agenda__tag"), "data-served"),
      })),
      risks_note: text(view.querySelector(".wb-today .context-note")),
      studios_caps: cardCaps('[data-wb-section="studios"]'),
      studios: all('[data-wb-section="studios"] .action-item').map((item) => ({
        id: text(item.querySelector(".action-item__text .t")),
        capability: text(item.querySelector(".action-item__text .s")),
        status: attr(item.querySelector(".badge"), "data-served"),
      })),
      studio_notes: all('[data-wb-section="studios"] .context-note').map(text),
      pulse_caps: cardCaps('[data-wb-section="portfolio"]'),
      pulse: all('[data-wb-section="portfolio"] .pulse__cell').map((cell) => ({
        value: attr(cell.querySelector(".pulse__value"), "data-served"),
        label: text(cell.querySelector(".pulse__label")),
        source: attr(cell, "title"),
      })),
      pulse_note: text(view.querySelector('[data-wb-section="portfolio"] .context-note')),
      body_text: view.textContent.replace(/\\s+/g, " "),
      engineering_bundle: performance.getEntriesByType("resource")
        .map((entry) => entry.name)
        .filter((name) => /main\\.bundle\\.js|\\/styles\\.css|\\/dist\\//.test(name)),
      api_reads: performance.getEntriesByType("resource")
        .map((entry) => entry.name.replace(/^https?:\\/\\/[^/]+/, ""))
        .filter((name) => name.includes("/api/"))
        .sort(),
    };
  })()`);

  assert(
    painted.environment === "workbench" && painted.projectId === projectId && painted.projectState === "verified",
    "the deep link must resolve the carried project on the workbench environment: " + JSON.stringify(painted),
  );
  assert(
    painted.dataMode === "live-cubi" && painted.environmentDataMode === "live-cubi" && painted.line_mode === "live-cubi",
    "the bound landing screen must state a live read: " + JSON.stringify(painted),
  );
  assert(
    /live CUBI data/i.test(painted.line_text) && !/sample/i.test(painted.line_text),
    "a live read is never labelled sample: " + painted.line_text,
  );
  assert(painted.line_text.includes(projectId), "the context line names the project the screen reads: " + painted.line_text);
  assert(
    !direct.data_date || painted.line_text.includes(String(direct.data_date)),
    "the context line states the data date the platform answered: " + JSON.stringify([painted.line_text, direct.data_date]),
  );
  assert(painted.dataCode === null, "an answered landing load publishes no block code: " + painted.dataCode);
  assert(
    JSON.stringify(painted.section_keys) === JSON.stringify(["context", "portfolio", "register", "risks", "studios"]),
    "the landing screen is five addressable sections: " + JSON.stringify(painted.section_keys),
  );
  assert(
    painted.skeletons === 0 && painted.state_boxes === 0 && painted.retry_controls === 0,
    "four answered reads leave no skeleton, no refusal frame and no retry control: " +
      JSON.stringify([painted.skeletons, painted.state_boxes, painted.retry_controls]),
  );

  /* Reads stay inside the four bound routes plus the bridge's own session and register reads, and
     every one of the four must actually be there: a screen that painted from a cache would pass the
     ban and fail this. */
  const reads = [...new Set(painted.api_reads)];
  const outside = screenReadsOnly(reads).filter((path) => !isAllowedRead(path.split("?")[0]));
  assert(outside.length === 0, "the bound landing screen may read nothing outside the four routes it prints: " + JSON.stringify(outside));
  for (const pattern of readAllowed) {
    assert(
      reads.some((name) => pattern.test(name.split("?")[0])),
      "the landing document must have made its own " + String(pattern) + " read: " + JSON.stringify(reads),
    );
  }
  const carried = encodeURIComponent(projectId);
  assert(
    reads.some((name) => name.split("?")[0] === `/api/projects/${carried}/workbench/context`)
      && reads.some((name) => name.split("?")[0] === `/api/projects/${carried}/risks`),
    "the project reads must carry the witnessed project: " + JSON.stringify(reads),
  );
  assert(
    painted.engineering_bundle.length === 0,
    "the identity document must load no Engineering bundle or stylesheet: " + JSON.stringify(painted.engineering_bundle),
  );
  assert(painted.demo_controls === 0, "no prototype control survives on the landing screen: " + painted.demo_controls);

  // The hero, against the context route the witness asked a second time.
  assert(painted.hero_name === direct.project_name, "the greeting must be the platform's own project name: " + JSON.stringify([painted.hero_name, direct.project_name]));
  assert(painted.hero_heading === direct.project_name, "the heading prints that name and nothing else: " + painted.hero_heading);
  assert(painted.hero_project === projectId, "the resume block names the carried project: " + painted.hero_project);
  const resumeServed = [direct.environment, direct.contract, direct.date_system].filter(Boolean).join(" · ");
  assert(painted.resume_line === resumeServed, "the resume line must be the served environment, contract and calendar: " + JSON.stringify([painted.resume_line, resumeServed]));
  assert(
    painted.eyebrow.includes("Personal workbench") && painted.eyebrow.includes(String(direct.data_date || "").slice(0, 4)),
    "the eyebrow is the screen's own layout copy over the served data date: " + JSON.stringify([painted.eyebrow, direct.data_date]),
  );
  assert(painted.brandline && !/\b(wb|common|ai|ent|scn|state)\.[A-Za-z]/.test(painted.brandline), "the brand line resolves its copy: " + painted.brandline);

  // The three environment cards state the served environment, selection and capability.
  assert(painted.env_cards.length === 3, "the landing screen offers the three environments: " + JSON.stringify(painted.env_cards));
  assert(painted.env_cards[0][0] === direct.environment, "the Engineering card states the served environment: " + JSON.stringify(painted.env_cards[0]));
  const currentGroup = direct.selection_groups.find((group) => group.key === direct.selection_current) || direct.selection_groups[0] || {};
  assert(
    painted.env_cards[1][0].startsWith(currentGroup.label || "")
      && painted.env_cards[1][0].endsWith(`${direct.selection_current_count}/${direct.selection_total_count}`),
    "the Enterprise card states the selection route's own label and counts: " + JSON.stringify([painted.env_cards[1], direct.selection_groups]),
  );
  const flag = (value) => (value === true ? "Yes" : value === false ? "No" : "—");
  assert(
    painted.env_cards[2][0] === String(direct.can_propose) && painted.env_cards[2][1] === String(direct.studios.length),
    "the assistant card states the served permission and the served studio count: " + JSON.stringify([painted.env_cards[2], direct.studios.length]),
  );
  assert(painted.body_text.includes(direct.contract), "the served workbench contract is printed verbatim: " + direct.contract);
  assert(painted.body_text.includes(direct.selection_contract), "the served selection contract is printed verbatim: " + direct.selection_contract);
  assert(painted.body_text.includes(direct.risks_contract), "the served risk contract is printed verbatim: " + direct.risks_contract);

  /* The register: the route's own rows, in the route's own order, capped by the screen's stated
     limit. Each card carries the three served fields it prints, so a painted value has to be one
     the platform stated for that project id. WB_ROW_CAP and WB_DUE_CAP are the resolver's own
     constants, pinned by name in the Python leg, and the truncation note that states them is proven
     in the resolver test, which can answer more rows than this register happens to hold. */
  const WB_ROW_CAP = 6;
  const WB_DUE_CAP = 4;
  assert(
    painted.register_cards.length === Math.min(direct.register_rows.length, WB_ROW_CAP) && painted.register_cards.length > 0,
    "the register paints the rows the route answered, up to its stated cap: " +
      JSON.stringify({ painted: painted.register_cards.length, served: direct.register_rows.length }),
  );
  assert(
    JSON.stringify(painted.register_cards.map((card) => card.code))
      === JSON.stringify(direct.register_rows.slice(0, painted.register_cards.length).map((row) => row.project_id)),
    "the painted register order must be the register's own: " +
      JSON.stringify({ painted: painted.register_cards.map((card) => card.code), served: direct.register_rows.map((row) => row.project_id) }),
  );
  direct.register_rows.slice(0, painted.register_cards.length).forEach((row, index) => {
    const card = painted.register_cards[index];
    assert(card.action === "open-live-project", "every register row is a real exit: " + JSON.stringify(card));
    assert(card.id_text === row.project_id && card.name_text === row.name, `the ${row.project_id} card must print the served code and name: ` + JSON.stringify([card, row]));
    assert(JSON.stringify(card.served) === JSON.stringify([row.domain, row.revision, row.checkout]), `the ${row.project_id} fields must be the served ones: ` + JSON.stringify([card.served, row]));
    assert(card.badge, `the ${row.project_id} card must state the served status as a badge: ` + JSON.stringify(card));
  });
  assert(painted.register_title.includes(String(direct.register_rows.length)), "the register heading states how many rows were answered: " + painted.register_title);
  assert(painted.register_note.includes(String(direct.register_rows.length)), "the register note carries the route's own total: " + painted.register_note);
  assert(painted.open_controls === painted.register_cards.length, "nothing outside the served register is clickable as a project: " + JSON.stringify([painted.open_controls, painted.register_cards.length]));

  /* The due list: the screen's documented reading of the served rows — open responses, oldest served
     date first, undated last, the register's own order between equals — printed up to its stated cap.
     The leg restates that rule only to compare; every value it checks is one the route sent. */
  const expected = direct.open_rows
    .slice()
    .sort((a, b) => {
      const left = a.due || "";
      const right = b.due || "";
      if (left === right) return 0;
      if (!left) return 1;
      if (!right) return -1;
      return left < right ? -1 : 1;
    })
    .slice(0, WB_DUE_CAP)
    .map((row) => [row.due, row.title, row.exposure, [row.risk_id, row.owner, row.strategy].filter(Boolean).join(" · ")]);
  assert(
    JSON.stringify(painted.agenda.map((row) => [row.due, row.title, row.level, row.meta])) === JSON.stringify(expected),
    "the due list must be the served rows in the served date order: " + JSON.stringify({ painted: painted.agenda, expected }),
  );
  assert(
    painted.agenda.every((row) => row.due_text && row.due_text !== "—"),
    "a served due date is printed, not dropped: " + JSON.stringify(painted.agenda.map((row) => row.due_text)),
  );
  assert(painted.risks_caps.text === direct.risks_contract, "the risk card names the contract it read: " + JSON.stringify(painted.risks_caps));
  assert(
    painted.risks_note.includes(`${painted.agenda.length} of ${direct.open_rows.length}`),
    "the cap is stated with the route's own total: " + JSON.stringify([painted.risks_note, direct.open_rows.length]),
  );

  // The studio list is the context route's rows, with the platform's own blocked reasons.
  assert(
    painted.studios.length === direct.studios.length,
    "the studio list must be the one the context route sent: " +
      JSON.stringify({ painted: painted.studios.length, served: direct.studios.length }),
  );
  direct.studios.forEach((studio, index) => {
    const row = painted.studios[index];
    assert(
      row.id === studio.id && row.status === studio.status
        && row.capability === [studio.intent, studio.service].filter(Boolean).join(" · "),
      `the ${studio.id} row must be the served strings: ` + JSON.stringify({ painted: row, served: studio }),
    );
  });
  const blockedServed = direct.studios.filter((studio) => studio.blocked_reason).length;
  assert(
    painted.studio_notes.length === blockedServed,
    "a blocked reason is printed once per studio the platform blocked: " +
      JSON.stringify({ painted: painted.studio_notes.length, served: blockedServed }),
  );
  for (const studio of direct.studios.filter((row) => row.blocked_reason)) {
    assert(
      painted.studio_notes.some((note) => String(note || "").includes(studio.blocked_reason)),
      `the ${studio.id} refusal must be the platform's own words: ` + studio.blocked_reason.slice(0, 60),
    );
  }
  assert(painted.studios_caps.text.includes(direct.contract), "the studio list names the contract that mounted it: " + JSON.stringify(painted.studios_caps));

  // The pulse is the selection route's groups, its counts and its stated provenance.
  assert(
    JSON.stringify(painted.pulse) === JSON.stringify(direct.selection_groups.map((group) => ({
      value: group.count, label: group.label || group.key, source: group.source,
    }))),
    "the pulse cells must be the selection route's numbers and provenance: " + JSON.stringify({ painted: painted.pulse, served: direct.selection_groups }),
  );
  assert(painted.pulse_caps.text === direct.selection_contract, "the pulse names its own contract: " + JSON.stringify(painted.pulse_caps));
  assert(
    painted.pulse_note.includes(String(direct.selection_current))
      && painted.pulse_note.includes(flag(direct.selection_persisted))
      && painted.pulse_note.includes(`${direct.selection_current_count} of ${direct.selection_total_count}`),
    "the pulse note carries the route's current group, persistence flag and counts: " + JSON.stringify(painted.pulse_note),
  );

  /* Nothing the prototype authored survives on the bound landing screen: the blocks it shipped for
     an agenda, a pinned list and a next-action queue had no route behind them, so they are gone. */
  for (const invented of (
    ["Northwind Rail", "Good morning", "Sara", "€ 412.8M", "€ 96.4M", "+2.1%", "09:30", "11:00", "14:00",
      "45m", "90m", "2 at risk", "Pinned projects", "Selected by you", "Next actions", "Sorted by impact",
      "On track", "Forecast overrun", "Reports due", "EMEA", "PRJ-24", "Harbour Water", "Metro Line",
      "Coastal Flood", "Airport Terminal", "Hydrogen Plant", "sample set"]
  )) {
    assert(!painted.body_text.includes(invented), `no invented literal may be printed (${invented}): ` + painted.body_text.slice(0, 200));
  }
  assert(
    !/\b(wb|common|ai|ent|scn|state|nav|status)\.[A-Za-z]/.test(painted.body_text),
    "no unresolved dictionary key reaches the page: " + painted.body_text.slice(0, 200),
  );
  record("identity workbench prints four reads as the platform answered them", {
    project: projectId,
    register: painted.register_cards.length,
    due: painted.agenda.length,
    open_risks: direct.open_rows.length,
    studios: painted.studios.length,
    portfolios: painted.pulse.length,
    contracts: [direct.contract, direct.selection_contract, direct.risks_contract],
    reads,
  });

  /* A second document, carried to another register project. The identity binding follows the carried
     project rather than one authored target: the same four routes are re-read under the other id and
     the hero prints that project's own name. */
  const other = candidates.ids.find((id) => id !== projectId);
  assert(other, "the register must offer a second project for the carried-project check: " + JSON.stringify(candidates.ids));
  await page.navigate(workbenchUrl(other, "en"), "[data-cubi-context]", "identity workbench on a second project");
  await page.waitFor(answered, "the second carried project answers over the same routes", 90000);
  const second = await page.evaluate(`(async () => {
    const c = window.__CUBI_IDENTITY__;
    const base = "/api/projects/" + encodeURIComponent(c.projectId);
    const [context, risks] = await Promise.all([
      fetch(base + "/workbench/context", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" }).then(async (r) => ({ status: r.status, body: await r.json().catch(() => null) })),
      fetch(base + "/risks", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" }).then(async (r) => ({ status: r.status, body: await r.json().catch(() => null) })),
    ]);
    const view = document.querySelector("#view");
    const text = (node) => (node ? node.textContent.replace(/\\s+/g, " ").trim() : null);
    const attr = (node, name) => (node ? node.getAttribute(name) || "" : "");
    const risksSection = view.querySelector('[data-wb-section="risks"]');
    const rows = ((risks.body && risks.body.risks) || []).filter((row) => row.status !== "closed");
    return {
      project: c.projectId,
      mode: c.dataMode,
      hero: attr(view.querySelector('[data-wb-section="context"] h1'), "data-served"),
      served_name: ((context.body || {}).project || {}).name || null,
      cards: view.querySelectorAll('[data-wb-section="register"] .project-card').length,
      codes: Array.from(view.querySelectorAll('[data-wb-section="register"] .project-card')).map((card) => card.getAttribute("data-code")),
      agenda: Array.from(view.querySelectorAll('[data-wb-section="risks"] .wb-agenda')).map((row) => [
        attr(row.querySelector(".wb-agenda__time"), "data-served"),
        attr(row.querySelector(".wb-agenda__title"), "title"),
      ]),
      frame: text(risksSection.querySelector(".state-box")),
      frame_code: text(risksSection.querySelector(".state-box p.mono")),
      served_risks: rows.map((row) => [String(row.response_due_date || ""), String(row.title || "")]),
      reads: [...new Set(performance.getEntriesByType("resource")
        .map((entry) => entry.name.replace(/^https?:\\/\\/[^/]+/, "")).filter((name) => name.includes("/api/")))],
      context_status: context.status,
      risks_status: risks.status,
      risks_error: risks.status < 400 ? null : (risks.body && risks.body.code) || ("HTTP_" + risks.status),
    };
  })()`, { awaitPromise: true });
  assert(second.project === other && second.mode === "live-cubi", "the second document must carry its own project live: " + JSON.stringify(second));
  assert(
    second.reads.some((name) => name.split("?")[0] === `/api/projects/${encodeURIComponent(other)}/workbench/context`)
      && second.reads.some((name) => name.split("?")[0] === `/api/projects/${encodeURIComponent(other)}/risks`),
    "the second document must re-read the bound routes under its own project id: " + JSON.stringify(second.reads),
  );
  assert(second.hero === second.served_name, "the greeting follows the carried project: " + JSON.stringify([second.hero, second.served_name]));
  assert(second.cards === painted.register_cards.length, "the register is the session's, not the project's: " + JSON.stringify([second.cards, painted.register_cards.length]));
  assert(JSON.stringify(second.codes) === JSON.stringify(painted.register_cards.map((card) => card.code)), "the same served rows, in the same order: " + JSON.stringify([second.codes, painted.register_cards.map((card) => card.code)]));
  if (second.risks_status < 400 && second.served_risks.length) {
    const sortedSecond = second.served_risks.slice().sort((a, b) => {
      const left = a[0] || "";
      const right = b[0] || "";
      if (left === right) return 0;
      if (!left) return 1;
      if (!right) return -1;
      return left < right ? -1 : 1;
    });
    assert(
      JSON.stringify(second.agenda) === JSON.stringify(sortedSecond.slice(0, WB_DUE_CAP)),
      "the second project's due list must be its own served rows in its own date order: " + JSON.stringify(second),
    );
    assert(second.frame === null, "an answered risk register paints no state frame: " + second.frame);
  } else if (second.served_risks.length === 0 && second.risks_status < 400) {
    /* No open response is the route's answer, and the screen says so with its emptiness frame: no
       title, no code line, and no risk row the leg would have had to invent. */
    assert(
      second.agenda.length === 0 && second.frame !== null && second.frame_code === null,
      "a project with no open risk response states its emptiness, not a row: " + JSON.stringify(second),
    );
  } else {
    assert(
      second.agenda.length === 0 && second.frame !== null && String(second.frame).includes(String(second.risks_error)),
      "a refused risk register shows the server's own code instead of rows: " + JSON.stringify(second),
    );
  }
  record("identity workbench follows the carried project to a second register row", {
    project: other,
    hero: second.hero,
    agenda: second.agenda.length,
    reads: second.reads,
  });

  // Responsive: the five sections and the served rows must survive a phone viewport.
  await page.navigate(workbenchUrl(projectId, "en"), "[data-cubi-context]", "identity workbench on a phone");
  await page.waitFor(answered, "the bound workbench answers at 390px", 90000);
  await page.cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 1,
    mobile: true,
  });
  await page.waitFor(
    `document.documentElement.scrollWidth <= window.innerWidth + 1`,
    "identity Workbench fits a 390px viewport",
    20000,
  );
  const phone = await page.evaluate(
    `({ scroll_width: document.documentElement.scrollWidth, inner_width: window.innerWidth,
       sections: document.querySelectorAll("#view [data-wb-section]").length,
       cards: document.querySelectorAll('#view [data-wb-section="register"] .project-card').length,
       agenda: document.querySelectorAll('#view [data-wb-section="risks"] .wb-agenda').length,
       pulse: document.querySelectorAll('#view [data-wb-section="portfolio"] .pulse__cell').length,
       boxes: document.querySelectorAll("#view [data-wb-section] .state-box").length })`,
  );
  assert(
    phone.sections === 5 && phone.cards > 0 && phone.pulse > 0,
    "the hero, register, risks, studios and pulse must exist on a phone viewport: " + JSON.stringify(phone),
  );
  assert(
    phone.agenda === painted.agenda.length && phone.boxes === 0,
    "a phone viewport neither drops served rows nor invents a refusal: " + JSON.stringify(phone),
  );
  record("identity Workbench is responsive at 390px", phone);
  await page.screenshot("identity-workbench-live-mobile.png");
  await page.cdp.send("Emulation.clearDeviceMetricsOverride");

  // Persian keeps the served strings verbatim and translates only the UI copy.
  await page.navigate(workbenchUrl(projectId, "fa"), "[data-cubi-context]", "identity Workbench in Persian");
  await page.waitFor(
    `(() => { const c = window.__CUBI_IDENTITY__;
      const hero = document.querySelector('#view [data-wb-section="context"]');
      return document.documentElement.dir === "rtl" && Boolean(c) && c.dataMode === "live-cubi"
        && hero && !hero.querySelector(".skeleton") && hero.textContent.indexOf(c.projectId) !== -1; })()`,
    "the Persian workbench answers over the same live read",
    90000,
  );
  const persian = await page.evaluate(`(() => {
    const c = window.__CUBI_IDENTITY__;
    const view = document.querySelector("#view");
    const text = (node) => (node ? node.textContent.replace(/\\s+/g, " ").trim() : null);
    const attr = (node, name) => (node ? node.getAttribute(name) || "" : "");
    const section = view.querySelector('[data-wb-section="register"]');
    return {
      dir: document.documentElement.dir,
      lang: document.documentElement.lang,
      mode: c.dataMode,
      project: c.projectId,
      hero: attr(view.querySelector('[data-wb-section="context"] h1'), "data-served"),
      heading: text(view.querySelector("h1")),
      register_title: text(section && section.closest("section") ? section.closest("section").querySelector(".card__title") : null),
      risk_ids: Array.from(view.querySelectorAll('[data-wb-section="risks"] .wb-agenda')).map((row) => attr(row.querySelector(".wb-agenda__meta"), "title").split(" · ")[0]),
      text: view.textContent.replace(/\\s+/g, " "),
    };
  })()`);
  assert(persian.dir === "rtl" && persian.lang === "fa", "the identity document must honour the locale: " + JSON.stringify(persian));
  assert(
    persian.mode === "live-cubi" && persian.project === projectId,
    "the Persian leg must read the same live project: " + JSON.stringify(persian),
  );
  assert(persian.hero === direct.project_name, "the served project name survives the locale: " + JSON.stringify([persian.hero, direct.project_name]));
  assert(
    persian.register_title && !persian.register_title.includes("Project register"),
    "Persian must translate the UI copy, not mirror English: " + JSON.stringify(persian.register_title),
  );
  for (const served of [
    direct.contract, direct.selection_contract, direct.risks_contract, projectId,
    ...persian.risk_ids, ...direct.studios.map((studio) => studio.id),
  ].filter(Boolean)) {
    assert(persian.text.includes(String(served)), `a server string must survive untranslated in Persian: ${served}`);
  }
  assert(
    !/\b(wb|common|ai|ent|scn|state|nav|status)\.[A-Za-z]/.test(persian.text),
    "no unresolved dictionary key reaches the Persian page: " + persian.text.slice(0, 200),
  );
  record("identity Workbench is real RTL Persian over the same served strings", {
    heading: persian.heading,
    risk_ids: persian.risk_ids.length,
  });

  /* The last claim of the binding: a painted register row is a real address. The bridge owns the
     shape, so the card's own control must arrive at the live workspace for exactly that project. */
  const exitCode = painted.register_cards.map((card) => card.code).find((code) => code !== projectId) || projectId;
  await page.waitFor(
    `Boolean(document.querySelector('#view [data-wb-section="register"] .project-card[data-code="${exitCode}"]'))`,
    "the exit row is rendered",
    30000,
  );
  await page.click(`#view [data-wb-section="register"] .project-card[data-code="${exitCode}"]`);
  await page.waitFor(
    `location.pathname === "/app" && location.search.includes("view=live") && location.search.includes("project=")`,
    "a served register row opens the live Engineering workspace",
    30000,
  );
  const exited = await page.evaluate(
    `({ pathname: location.pathname, search: location.search, root: Boolean(document.querySelector("#app")) })`,
  );
  assert(
    exited.search.includes(`project=${encodeURIComponent(exitCode)}`) || exited.search.includes(`project=${exitCode}`),
    "the exit must carry the chosen register row: " + JSON.stringify(exited),
  );
  assert(exited.root, "the exit must arrive at the real Engineering document");
  record("identity Workbench exits to /app carrying the chosen register row", exited);

  const newExceptions = EXCEPTIONS.slice(exceptionMark);
  const newConsoleErrors = CONSOLE_ERRORS.slice(consoleMark);
  assert(
    newExceptions.length === 0,
    "the workbench document must throw no page exception: " +
      JSON.stringify(newExceptions.map((entry) => entry.text.slice(0, 160))),
  );
  assert(
    newConsoleErrors.length === 0,
    "the workbench document must log no console error: " +
      JSON.stringify(newConsoleErrors.map((entry) => entry.text.slice(0, 160))),
  );
}

/* Stage 5b closes the gap the identity map left open on purpose
   (docs/design/CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md, item 17): the Workbench had proved it
   prints the session's platform group, and this leg proves it can change one. The write is the
   route's own verb — POST /api/session/portfolio, which
   src/construction_pm/http/project_lifecycle_routes.py:2096 dispatches to the same handler as the
   canonical PUT — so no endpoint, table or preference store is opened for this screen.

   Every comparison is against a string the platform answered: the group list read before the
   choice, the register read after it. The claim is not that a click happened but that the choice
   moved the session and the screen repaints from the answer, which is why each route is also read
   outside the document. And the map's other half — "a later unit that adds group switching has to
   bring the route's own refusal codes with it" — is witnessed here too: a refusal the screen cannot
   avoid is handed the route's literal code rather than a paraphrase. The session is left holding
   the group it was found on, so the register this profile shares with the legs above is the one it
   leaves behind. */
async function runIdentityPortfolioGroupJourney(page, baseUrl) {
  const exceptionMark = EXCEPTIONS.length;
  const consoleMark = CONSOLE_ERRORS.length;

  /* What the session chooses now, and the group that would narrow it. Both come from the route, so
     no portfolio key written in this file can be what the leg compares against. */
  const opened = await page.evaluate(`(async () => {
    const get = (path) => fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
      .then(async (response) => ({ status: response.status, body: await response.json().catch(() => null) }));
    const [selection, register] = await Promise.all([get("/api/session/portfolio"), get("/api/projects")]);
    const groups = ((selection.body || {}).portfolios) || [];
    const visible = ((register.body || {}).projects || []).map((row) => String(row.project_id));
    return {
      selection_status: selection.status,
      contract: (selection.body || {}).contract_version || null,
      current: (selection.body || {}).current || null,
      persisted: (selection.body || {}).persisted == null ? null : Boolean((selection.body || {}).persisted),
      current_count: ((selection.body || {}).current_project_count) ?? null,
      total_count: ((selection.body || {}).total_project_count) ?? null,
      groups: groups.map((group) => ({
        key: String(group.key || ""), label: String(group.label || ""),
        count: String(group.project_count), source: String(group.source || ""),
        ids: (group.project_ids || []).map(String),
      })),
      register_status: register.status,
      visible: visible,
    };
  })()`, { awaitPromise: true });
  assert(
    opened.selection_status < 400 && opened.contract === "cubi-portfolio-selection.v1",
    "the selection route must answer the bound contract before the leg writes to it: " + JSON.stringify(opened),
  );
  assert(opened.register_status < 400 && opened.visible.length > 0, "the leg needs the register the session can read now: " + JSON.stringify(opened));

  /* The screen prints at most WB_ROW_CAP register rows — MAX_WORKBENCH_ROWS, the same resolver
     constant the read-only leg above states — so the candidate is a group the leg can watch narrow on
     the page, not only in the route's answer. Its projects all have to be ones this session can
     already read, because the document is carried to one of them: a group that filtered the carried
     project out would be witnessed as the register gate refusing, not as a switch working. */
  const WB_ROW_CAP = 6;
  const target = opened.groups.find((group) => group.key !== opened.current
    && group.ids.length > 0
    && group.ids.length < opened.visible.length
    && group.ids.length <= WB_ROW_CAP
    && group.ids.every((id) => opened.visible.includes(id)));
  assert(target, "the session needs a group narrower than the register it can read: " + JSON.stringify({ groups: opened.groups, visible: opened.visible }));
  const projectId = opened.visible.find((id) => target.ids.includes(id));
  const expected = opened.visible.filter((id) => target.ids.includes(id));
  record("identity group switch starts from the answer the route gave", {
    project: projectId, current: opened.current, target: target.key,
    visible: opened.visible.length, group_count: target.count,
  });

  /* The counter is installed before the document exists, so what the choice cost is measured rather
     than described, and the body the resolver posted is seen as the browser sent it. */
  const groupCounter = await page.cdp.send("Page.addScriptToEvaluateOnNewDocument", {
    source: `
      window.__wbGroupCalls = [];
      const groupOriginalFetch = window.fetch;
      window.fetch = function (input, init) {
        const url = String(typeof input === "string" ? input : (input && input.url) || "");
        const method = String((init && init.method) || (typeof input === "object" && input && input.method) || "GET").toUpperCase();
        if (url.indexOf("/api/") !== -1) {
          window.__wbGroupCalls.push({ method, url, body: init && typeof init.body === "string" ? init.body : null });
        }
        return groupOriginalFetch.apply(this, arguments);
      };
    `,
  });

  const workbenchUrl = (id, lang) => `${baseUrl}/identity/workbench?project=${encodeURIComponent(id)}&lang=${lang}`;
  const answered = `(() => { const c = window.__CUBI_IDENTITY__;
    const hero = document.querySelector('#view [data-wb-section="context"]');
    return Boolean(c) && c.environment === "workbench" && c.projectState === "verified"
      && c.dataMode === "live-cubi" && hero && !hero.querySelector(".skeleton")
      && hero.textContent.indexOf(c.projectId) !== -1; })()`;
  const readAllowed = [
    /^\/api\/session$/,
    /^\/api\/projects$/,
    /^\/api\/session\/portfolio$/,
    /^\/api\/projects\/[^/]+\/workbench\/context$/,
    /^\/api\/projects\/[^/]+\/risks$/,
  ];
  const isAllowedPath = (path) => readAllowed.some((pattern) => pattern.test(path));

  await page.navigate(workbenchUrl(projectId, "en"), "[data-cubi-context]", "identity workbench for the group switch");
  await page.waitFor(answered, "the carried project answers before anything is chosen", 90000);
  await page.waitFor(
    `Array.from(document.querySelectorAll('#view [data-wb-section]')).every((section) => !section.querySelector(".skeleton"))`,
    "the switch is witnessed on an answered document, not a loading one",
    30000,
  );

  const paint = () => page.evaluate(`(() => {
    const view = document.querySelector("#view");
    const text = (node) => (node ? node.textContent.replace(/\\s+/g, " ").trim() : null);
    const attr = (node, name) => (node ? node.getAttribute(name) || "" : "");
    const section = (name) => view.querySelector('[data-wb-section="' + name + '"]');
    const group = section("portfolio");
    const register = section("register");
    const notes = group ? Array.from(group.querySelectorAll(".context-note")).map(text) : [];
    const select = view.querySelector('[data-action="wb-group"]');
    return {
      sections: Array.from(view.querySelectorAll("[data-wb-section]")).map((node) => node.getAttribute("data-wb-section")).sort(),
      skeletons: view.querySelectorAll(".skeleton").length,
      boxes: view.querySelectorAll("[data-wb-section] .state-box").length,
      select_present: Boolean(select),
      select_value: select ? select.value : null,
      select_disabled: select ? Boolean(select.disabled) : null,
      select_options: select ? Array.from(select.querySelectorAll("option")).map((option) => option.getAttribute("data-served") || "") : [],
      pulse: Array.from(group ? group.querySelectorAll(".pulse__cell") : []).map((cell) => ({
        value: attr(cell.querySelector(".pulse__value"), "data-served"),
        label: text(cell.querySelector(".pulse__label")),
        source: attr(cell, "title"),
      })),
      pulse_note: notes.length ? notes[0] : null,
      note_count: notes.length,
      group_action: notes.length ? notes[notes.length - 1] : null,
      action_served: (() => {
        const last = group ? Array.from(group.querySelectorAll(".context-note")).pop() : null;
        return last ? attr(last.querySelector("[data-served]"), "data-served") : "";
      })(),
      cards: Array.from(register ? register.querySelectorAll(".project-card") : []).map((node) => node.getAttribute("data-code") || ""),
      register_title: text(register ? register.closest("section").querySelector(".card__title") : null),
      register_note: text(register ? register.querySelector(".context-note") : null),
      body: view.textContent.replace(/\\s+/g, " "),
    };
  })()`);

  const before = await paint();
  /* A control that exists may not cost a request: this document's landing load is still reads only,
     counted from the wrapper installed before it existed. */
  const loadCalls = await page.evaluate(`window.__wbGroupCalls.slice()`);
  const loadWrites = loadCalls.filter((call) => call.method !== "GET");
  assert(loadWrites.length === 0, "painting a switch added no write to the load: " + JSON.stringify(loadWrites));
  /* The shell's actor chip is document chrome rather than this screen, so its one people read is split
     out the way every other identity census splits it (map item 16): a screen that reached the people
     catalogue for itself still trips the ban below, and a chip read that lands late stays harmless. */
  const loadScreenReads = screenReadsOnly(loadCalls.filter((call) => call.method === "GET").map((call) => call.url));
  assert(
    loadScreenReads.every((url) => isAllowedPath(url.split("?")[0])),
    "the landing load still reads nothing outside the bound routes: " + JSON.stringify([...new Set(loadScreenReads)]),
  );
  assert(
    before.select_present && before.select_value === opened.current,
    "the switch preselects the group the route says is current: " + JSON.stringify(before),
  );
  assert(
    JSON.stringify(before.select_options) === JSON.stringify(opened.groups.map((group) => group.key)),
    "the control offers exactly the served keys, in the served order: " + JSON.stringify([before.select_options, opened.groups.map((group) => group.key)]),
  );
  assert(
    JSON.stringify(before.pulse) === JSON.stringify(opened.groups.map((group) => ({
      value: group.count, label: group.label || group.key, source: group.source,
    }))),
    "the cells beside the switch are the route's own numbers and provenance: " + JSON.stringify([before.pulse, opened.groups]),
  );
  assert(
    before.note_count === 1,
    "a load that writes nothing states no write verdict: " + JSON.stringify([before.note_count, before.pulse_note]),
  );
  assert(
    JSON.stringify(before.cards) === JSON.stringify(opened.visible.slice(0, before.cards.length)),
    "the register this document paints is the one the session can read now: " + JSON.stringify([before.cards, opened.visible]),
  );
  record("identity group switch is mounted from the served answer", {
    current: before.select_value, options: before.select_options.length, cards: before.cards.length,
  });

  /* The select is driven by setting its value and dispatching the change the document listens for: a
     native popup is not something this harness can point at, and the claim under test is what the
     server answered and what the screen painted from it, not what a mouse did. */
  const choose = (key) => page.evaluate(`(() => {
    const select = document.querySelector('#view [data-action="wb-group"]');
    if (!select) return false;
    select.value = ${JSON.stringify(key)};
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  /* The tally is windowed rather than totalled, because the witness reads the same routes itself: a
     length taken before the choice and one taken after it describe the document's traffic only. */
  const calls = () => page.evaluate(`window.__wbGroupCalls.slice()`);
  const mark = (await calls()).length;
  assert(await choose(target.key), "the switch must still be on the page when the leg chooses with it");
  await page.waitFor(
    `(() => { const select = document.querySelector('#view [data-action="wb-group"]');
      const group = document.querySelector('#view [data-wb-section="portfolio"]');
      const note = group ? Array.from(group.querySelectorAll(".context-note")).pop() : null;
      return Boolean(select) && select.value === ${JSON.stringify(target.key)}
        && Boolean(note) && note.textContent.indexOf(${JSON.stringify(target.key)}) !== -1
        && document.querySelectorAll('#view [data-wb-section] .skeleton').length === 0; })()`,
    "the choice repaints the switch, the note and the register from the re-read",
    90000,
  );
  const after = await paint();
  const chosen = (await calls()).slice(mark);

  const writes = chosen.filter((call) => call.method !== "GET");
  assert(
    writes.length === 1 && writes[0].url.split("?")[0] === "/api/session/portfolio"
      && writes[0].body === JSON.stringify({ portfolio_key: target.key }),
    "one write, on the route the pulse already reads, carrying only the member it documents: " + JSON.stringify(writes),
  );
  const rereadPaths = screenReadsOnly(chosen.filter((call) => call.method === "GET").map((call) => call.url));
  const rereads = rereadPaths.map((url) => url.split("?")[0]);
  assert(chosen[0].method === "POST", "the change asks the route before anything is read again: " + JSON.stringify(chosen.map((call) => call.method)));
  assert(
    rereads.every(isAllowedPath),
    "a choice reads nothing outside the bound routes: " + JSON.stringify([...new Set(rereads)]),
  );
  assert(
    JSON.stringify([...new Set(rereads)].sort())
      === JSON.stringify([
        "/api/projects",
        "/api/session/portfolio",
        `/api/projects/${encodeURIComponent(projectId)}/workbench/context`,
        `/api/projects/${encodeURIComponent(projectId)}/risks`,
      ].sort()),
    "the whole screen is asked again rather than patched locally: " + JSON.stringify([...new Set(rereads)]),
  );

  const served = await page.evaluate(`(async () => {
    const get = (path) => fetch(path, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
      .then(async (response) => ({ status: response.status, body: await response.json().catch(() => null) }));
    const [selection, register] = await Promise.all([get("/api/session/portfolio"), get("/api/projects")]);
    return {
      selection_status: selection.status,
      contract: (selection.body || {}).contract_version || null,
      current: (selection.body || {}).current || null,
      persisted: (selection.body || {}).persisted == null ? null : Boolean((selection.body || {}).persisted),
      current_count: ((selection.body || {}).current_project_count) ?? null,
      total_count: ((selection.body || {}).total_project_count) ?? null,
      groups: (((selection.body || {}).portfolios) || []).map((group) => [String(group.key), String(group.project_count)]),
      visible: ((register.body || {}).projects || []).map((row) => String(row.project_id)),
    };
  })()`, { awaitPromise: true });

  /* The route is the only thing that moved: it now names the chosen group, states it as stored data,
     and answers the register with the same projects the picker listed for it. */
  assert(
    served.selection_status < 400 && served.contract === opened.contract
      && served.current === target.key && served.persisted === true,
    "the session holds the chosen group, as the route itself states it: " + JSON.stringify(served),
  );
  assert(
    JSON.stringify(served.visible) === JSON.stringify(expected),
    "the register route narrowed to the group's own projects: " + JSON.stringify([served.visible, expected]),
  );
  assert(
    Number(served.current_count) === served.visible.length && Number(served.total_count) === Number(opened.total_count),
    "the counts are the route's own: the group narrowed, the register denominator did not: " + JSON.stringify([served, opened.total_count]),
  );
  assert(
    JSON.stringify(served.groups) === JSON.stringify(opened.groups.map((group) => [group.key, group.count])),
    "the picker still derives every group from the whole readable register: " + JSON.stringify([served.groups, opened.groups]),
  );
  /* And the document paints that answer rather than its own arithmetic. */
  assert(
    after.cards.length === Math.min(served.visible.length, WB_ROW_CAP)
      && JSON.stringify(after.cards) === JSON.stringify(served.visible.slice(0, after.cards.length)),
    "the painted register is the narrowed one, up to the screen's stated cap: " + JSON.stringify([after.cards, served.visible]),
  );
  assert(
    after.cards.length < before.cards.length,
    "the narrowing shows in the rows, not only in the counts: " + JSON.stringify([before.cards, after.cards]),
  );
  assert(
    after.register_title.includes(String(served.visible.length))
      && after.register_note.includes(String(served.visible.length))
      && after.register_note.includes(String(after.cards.length)),
    "the register heading and note carry the re-read's own total beside what is printed: " + JSON.stringify([after.register_title, after.register_note]),
  );
  assert(after.select_value === target.key, "the control shows the group the re-read named: " + after.select_value);
  assert(
    after.pulse_note && after.pulse_note.includes(`current ${target.key}`)
      && after.pulse_note.includes(`${served.current_count} of ${served.total_count}`),
    "the pulse note is the re-read's answer, not the one the click left behind: " + JSON.stringify(after.pulse_note),
  );
  assert(
    JSON.stringify(after.pulse) === JSON.stringify(before.pulse),
    "every served group keeps its number and provenance, which is what makes the choice reversible: " + JSON.stringify([before.pulse, after.pulse]),
  );
  assert(
    after.group_action && after.group_action.includes(target.key) && after.note_count === before.note_count + 1,
    "the screen states the accepted write as the route's answer, in a note the load did not have: " + JSON.stringify([after.group_action, after.note_count]),
  );
  assert(
    after.skeletons === 0 && after.boxes === 0 && after.select_disabled === false,
    "an accepted choice leaves no skeleton, no refusal frame and no dead control: " + JSON.stringify(after),
  );
  assert(
    !/\b(wb|common|ai|ent|scn|state|nav|status)\.[A-Za-z]/.test(after.body),
    "no unresolved dictionary key reaches the page after the switch: " + after.body.slice(0, 200),
  );
  record("identity group switch moved the session and repainted the screen", {
    from: opened.current, to: target.key,
    register_before: before.cards.length, register_after: after.cards.length,
    writes: writes.length, rereads: [...new Set(rereads)].sort(),
  });

  /* The refusal half of the map's condition, witnessed on a served browser. A value the control never
     lists is handed to it directly — that is the shape a hand-made request arrives in, not one this
     select can produce — and the route's own PORTFOLIO_REQUEST_INVALID is what the screen states. The
     window shows a refusal spends no further read, because a refusal is an answer, not a measurement. */
  const refuseMark = (await calls()).length;
  assert(await choose(""), "the switch is still there to be refused through");
  await page.waitFor(
    `(() => { const group = document.querySelector('#view [data-wb-section="portfolio"]');
      const note = group ? Array.from(group.querySelectorAll(".context-note")).pop() : null;
      return Boolean(note) && note.textContent.indexOf("PORTFOLIO_REQUEST_INVALID") !== -1; })()`,
    "the refusal prints the literal code the route chose",
    60000,
  );
  const refusal = await paint();
  const refusedWindow = (await calls()).slice(refuseMark);
  assert(
    refusedWindow.length === 1 && refusedWindow[0].method === "POST"
      && refusedWindow[0].body === JSON.stringify({ portfolio_key: "" }),
    "an empty choice travels empty, and the refusal re-asks nothing: " + JSON.stringify(refusedWindow),
  );
  assert(
    refusal.action_served === "PORTFOLIO_REQUEST_INVALID" && refusal.group_action.includes("PORTFOLIO_REQUEST_INVALID"),
    "the code is carried word for word, as the served attribute and as the sentence: " + JSON.stringify([refusal.action_served, refusal.group_action]),
  );
  assert(
    refusal.select_value === target.key && JSON.stringify(refusal.cards) === JSON.stringify(after.cards),
    "a refused choice changes neither the group the screen holds nor the rows it prints: " + JSON.stringify([refusal.select_value, refusal.cards, after.cards]),
  );
  assert(
    refusal.pulse_note === after.pulse_note && refusal.note_count === after.note_count,
    "the refused write leaves the pulse stating the accepted answer: " + JSON.stringify([refusal.pulse_note, after.pulse_note]),
  );

  /* The session is handed back the group it was found on, through the same control and the same route. */
  const restoreMark = (await calls()).length;
  assert(await choose(opened.current), "the switch must restore what it changed");
  await page.waitFor(
    `(() => { const select = document.querySelector('#view [data-action="wb-group"]');
      const cards = document.querySelectorAll('#view [data-wb-section="register"] .project-card').length;
      return Boolean(select) && select.value === ${JSON.stringify(opened.current)} && cards === ${before.cards.length}; })()`,
    "the register answers the restored group again",
    90000,
  );
  const restoredPaint = await paint();
  const restoredWindow = (await calls()).slice(restoreMark);
  const legCalls = await calls();
  await page.cdp.send("Page.removeScriptToEvaluateOnNewDocument", { identifier: groupCounter.identifier });
  assert(
    restoredWindow.filter((call) => call.method !== "GET").length === 1
      && restoredWindow.some((call) => call.method !== "GET" && call.body === JSON.stringify({ portfolio_key: opened.current })),
    "the restore is one more write on the same route, carrying the key the route itself named: " + JSON.stringify(restoredWindow),
  );
  const legScreenReads = screenReadsOnly(legCalls.filter((call) => call.method === "GET").map((call) => call.url));
  assert(
    legCalls.filter((call) => call.method !== "GET").length === 3
      && legCalls.filter((call) => call.method !== "GET").every((call) => call.url.split("?")[0] === "/api/session/portfolio")
      && legScreenReads.every((url) => isAllowedPath(url.split("?")[0])),
    "the whole leg asks nothing but the bound reads and one write route, three times: " + JSON.stringify([...new Set(legCalls.map((call) => call.method + " " + call.url))]),
  );
  const restored = await page.evaluate(`(async () => {
    const response = await fetch("/api/session/portfolio", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
    const body = await response.json().catch(() => null);
    const register = await fetch("/api/projects", { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" });
    const rows = await register.json().catch(() => null);
    return {
      status: response.status,
      current: (body || {}).current || null,
      visible: ((rows && rows.projects) || []).map((row) => String(row.project_id)),
    };
  })()`, { awaitPromise: true });
  assert(
    restored.status < 400 && restored.current === opened.current && JSON.stringify(restored.visible) === JSON.stringify(opened.visible),
    "the leg leaves the session on the group and the register it found: " + JSON.stringify([restored, opened.current, opened.visible]),
  );
  assert(
    JSON.stringify(restoredPaint.cards) === JSON.stringify(before.cards),
    "the painted register is back to the rows it started with: " + JSON.stringify([restoredPaint.cards, before.cards]),
  );
  record("identity group switch refuses in the route's own code and restores the session", {
    refused_code: refusal.action_served,
    stored_after_refusal: refusal.select_value,
    restored: restored.current,
    register: restored.visible.length,
  });

  const newExceptions = EXCEPTIONS.slice(exceptionMark);
  const newConsoleErrors = CONSOLE_ERRORS.slice(consoleMark);
  assert(
    newExceptions.length === 0,
    "the group switch must throw no page exception: " +
      JSON.stringify(newExceptions.map((entry) => entry.text.slice(0, 160))),
  );
  assert(
    newConsoleErrors.length === 0,
    "the group switch must log no console error: " +
      JSON.stringify(newConsoleErrors.map((entry) => entry.text.slice(0, 160))),
  );
}

async function waitForHttp(url, timeoutMs = 60000) {  const deadline = Date.now() + timeoutMs;
  let lastError;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url);
      if (response.ok) return await response.json();
      lastError = new Error(`HTTP ${response.status}`);
    } catch (error) {
      lastError = error;
    }
    await sleep(250);
  }
  throw new Error(`PREVIEW_DID_NOT_START: ${lastError?.message ?? "timeout"}`);
}

function pythonCommand() {
  const configured = process.env.CUBI_PYTHON?.trim();
  if (configured) return { executable: configured, prefix: [] };
  if (process.platform === "win32") return { executable: "py", prefix: ["-3"] };
  return { executable: "python3", prefix: [] };
}

async function startManagedRuntime({ database: existingDatabase = null, reset = true } = {}) {
  const runtimeDir = existingDatabase
    ? dirname(existingDatabase)
    : mkdtempSync(join(tmpdir(), "cubi-preview-e2e-"));
  const database = existingDatabase ?? join(runtimeDir, "preview-e2e.sqlite3");
  const port = await freePort();
  const baseUrl = `http://127.0.0.1:${port}`;
  const logFile = join(artifactsDir, reset ? "preview-server.log" : "preview-server-restart.log");
  const logStream = createWriteStream(logFile, { flags: "w" });
  const command = pythonCommand();
  const pythonPath = [join(repoRoot, "src"), process.env.PYTHONPATH]
    .filter((value) => value && value.length > 0)
    .join(delimiter);
  const args = [
    ...command.prefix,
    "-m",
    "construction_pm.preview",
    "--web-root",
    webRoot,
    "--database",
    database,
    "--port",
    String(port),
  ];
  if (reset) args.push("--reset");
  const child = spawn(
    command.executable,
    args,
    {
      cwd: repoRoot,
      env: {
        ...process.env,
        PYTHONPATH: pythonPath,
        PYTHONIOENCODING: "utf-8",
        // The proposal/approve/execute surface is deterministic and needs no chat
        // provider. Enabling it here keeps the browser journey on the real HTTP
        // routes while the conversational assistant still fails closed. The identity
        // assistant leg witnesses that refusal as the platform states it: setting
        // CUBI_AI_ENABLED for a screenshot would change the Engineering journeys
        // other legs depend on, so the witness reads the flag instead of writing it.
        CUBI_AI_ACTIONS_ENABLED: "true",
      },
      stdio: ["ignore", "pipe", "pipe"],
      detached: process.platform !== "win32",
    },
  );
  child.stdout.pipe(logStream);
  child.stderr.pipe(logStream);
  let exited = null;
  child.on("exit", (code, signal) => {
    exited = { code, signal };
  });
  child.on("error", (error) => {
    exited = { error: String(error) };
  });
  const health = await waitForHttp(`${baseUrl}/preview/health`).catch((error) => {
    // A boot that never reaches health hands its caller nothing, so a scratch directory this call made is
    // unreachable by definition and is retired here. A restart boot is given a database path its caller
    // owns, so its directory is left exactly where that caller expects it.
    if (!existingDatabase) removeTempProfile(runtimeDir, { log });
    if (exited) {
      throw new Error(
        `PREVIEW_RUNTIME_EXITED: ${JSON.stringify(exited)} (see ${logFile})`,
      );
    }
    throw error;
  });
  return {
    baseUrl,
    health,
    logFile,
    runtimeDir,
    database,
    stop: () => stopProcessTree(child),
  };
}

async function waitForChildExit(child, timeoutMs = 5000) {
  if (child.exitCode !== null || child.signalCode !== null) return true;
  return Promise.race([
    new Promise((resolveExit) => child.once("exit", () => resolveExit(true))),
    sleep(timeoutMs).then(() => false),
  ]);
}

function signalProcessGroup(pid, signal) {
  if (!pid) return false;
  try {
    process.kill(-pid, signal);
    return true;
  } catch (error) {
    if (error && typeof error === "object" && "code" in error && error.code === "ESRCH") return false;
    throw error;
  }
}

async function waitForProcessGroupExit(pid, timeoutMs = 5000) {
  if (!pid) return true;
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      process.kill(-pid, 0);
    } catch (error) {
      if (error && typeof error === "object" && "code" in error && error.code === "ESRCH") return true;
      throw error;
    }
    await sleep(100);
  }
  try {
    process.kill(-pid, 0);
    return false;
  } catch (error) {
    if (error && typeof error === "object" && "code" in error && error.code === "ESRCH") return true;
    throw error;
  }
}

async function removeChromeProfile(path) {
  let lastError = null;
  for (let attempt = 0; attempt < 60; attempt += 1) {
    try {
      rmSync(path, { recursive: true, force: true });
      return true;
    } catch (error) {
      lastError = error;
      if (!error || typeof error !== "object" || !("code" in error) ||
          !["EBUSY", "ENOTEMPTY", "EPERM"].includes(String(error.code))) throw error;
      await sleep(150);
    }
  }
  // A Windows file handle can outlive the killed browser for a few seconds.
  // Removing an isolated OS temp profile is housekeeping, never a product
  // assertion, so report it and let the OS temp cleaner finish the job.
  log(`  warn isolated Chrome profile not removed yet: ${lastError?.message ?? path}`);
  return false;
}

async function stopProcessTree(child) {
  if (!child) return;
  if (process.platform === "win32") {
    if (child.pid && child.exitCode === null && child.signalCode === null) {
      spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
    }
    await waitForChildExit(child, 5000);
    return;
  }

  // Chrome creates renderer/GPU/utility children. Killing only the Browser
  // process leaves profile files open, so terminate the detached process group.
  if (child.pid) signalProcessGroup(child.pid, "SIGTERM");
  await Promise.all([
    waitForChildExit(child, 3000),
    waitForProcessGroupExit(child.pid, 3000),
  ]);
  if (child.pid) signalProcessGroup(child.pid, "SIGKILL");
  await Promise.all([
    waitForChildExit(child, 5000),
    waitForProcessGroupExit(child.pid, 5000),
  ]);
}

class Cdp {
  constructor(socket) {
    this.socket = socket;
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();
    this.closed = false;
    socket.addEventListener("message", (event) => {
      const text =
        typeof event.data === "string"
          ? event.data
          : Buffer.from(event.data).toString("utf8");
      let message;
      try {
        message = JSON.parse(text);
      } catch {
        return;
      }
      if (message.id !== undefined) {
        const pending = this.pending.get(message.id);
        if (!pending) return;
        this.pending.delete(message.id);
        if (message.error) {
          pending.reject(new Error(`${pending.method}: ${message.error.message}`));
        } else {
          pending.resolve(message.result);
        }
        return;
      }
      for (const listener of this.listeners.get(message.method) ?? []) {
        listener(message.params);
      }
    });
    socket.addEventListener("close", () => {
      this.closed = true;
      for (const pending of this.pending.values()) {
        pending.reject(new Error(`${pending.method}: DevTools socket closed`));
      }
      this.pending.clear();
    });
  }

  static async connect(url) {
    const socket = new WebSocket(url);
    await new Promise((resolveOpen, rejectOpen) => {
      socket.addEventListener("open", resolveOpen, { once: true });
      socket.addEventListener(
        "error",
        () => rejectOpen(new Error("DEVTOOLS_SOCKET_FAILED")),
        { once: true },
      );
    });
    return new Cdp(socket);
  }

  on(method, listener) {
    const listeners = this.listeners.get(method) ?? [];
    listeners.push(listener);
    this.listeners.set(method, listeners);
  }

  send(method, params = {}, timeoutMs = 30000) {
    if (this.closed) return Promise.reject(new Error("DEVTOOLS_CLOSED"));
    const id = this.nextId;
    this.nextId += 1;
    return new Promise((resolveSend, rejectSend) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        rejectSend(new Error(`${method}: timeout after ${timeoutMs}ms`));
      }, timeoutMs);
      this.pending.set(id, {
        method,
        resolve: (value) => {
          clearTimeout(timer);
          resolveSend(value);
        },
        reject: (error) => {
          clearTimeout(timer);
          rejectSend(error);
        },
      });
      this.socket.send(JSON.stringify({ id, method, params }));
    });
  }

  close() {
    try {
      this.socket.close();
    } catch {
      // already closed
    }
  }
}

class Page {
  constructor(cdp) {
    this.cdp = cdp;
  }

  async initialize() {
    await this.cdp.send("Page.enable");
    await this.cdp.send("Runtime.enable");
    await this.cdp.send("Network.enable");
    await this.cdp.send("Log.enable");
    this.cdp.on("Runtime.exceptionThrown", (params) => {
      const text =
        params.exceptionDetails?.exception?.description ??
        params.exceptionDetails?.text ??
        "unknown exception";
      EXCEPTIONS.push({ at: new Date().toISOString(), text });
    });
    this.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      CONSOLE_ERRORS.push({
        at: new Date().toISOString(),
        text: (params.args ?? [])
          .map((arg) => arg.value ?? arg.description ?? arg.type)
          .join(" "),
      });
    });
    this.cdp.on("Network.responseReceived", (params) => {
      const url = params.response?.url ?? "";
      if (url.includes("/api/") && params.response.status >= 500) {
        API_FAILURES.push({
          at: new Date().toISOString(),
          status: params.response.status,
          url,
          request_id: params.requestId,
        });
      }
    });
    // The response body tells an expected "no provider configured" 503 apart
    // from a real server fault on the same route.
    this.cdp.on("Network.loadingFinished", async (params) => {
      const entry = API_FAILURES.find(
        (item) => item.request_id === params.requestId && item.body === undefined,
      );
      if (!entry) return;
      try {
        const body = await this.cdp.send("Network.getResponseBody", {
          requestId: params.requestId,
        });
        entry.body = String(body.body ?? "").slice(0, 400);
      } catch {
        entry.body = "";
      }
    });
  }

  async evaluate(expression, options = {}) {
    const response = await this.cdp.send("Runtime.evaluate", {
      expression,
      awaitPromise: options.awaitPromise ?? false,
      returnByValue: true,
      userGesture: true,
    });
    if (response.exceptionDetails) {
      const text =
        response.exceptionDetails.exception?.description ??
        response.exceptionDetails.text ??
        "evaluation failed";
      throw new Error(`PAGE_EVALUATION_FAILED: ${text}\n${expression}`);
    }
    return response.result?.value;
  }

  async waitFor(expression, label, timeoutMs = 20000) {
    const deadline = Date.now() + timeoutMs;
    let lastError;
    while (Date.now() < deadline) {
      try {
        const value = await this.evaluate(expression);
        if (value) return value;
      } catch (error) {
        lastError = error;
      }
      await sleep(100);
    }
    throw new Error(
      `WAIT_TIMEOUT: ${label}${lastError ? ` (last error: ${lastError.message})` : ""}`,
    );
  }

  waitForSelector(selector, label = selector, timeoutMs = 20000) {
    return this.waitFor(
      `Boolean(document.querySelector(${JSON.stringify(selector)}))`,
      label,
      timeoutMs,
    );
  }

  async navigate(url, selector, label = url, expectedUrl = url) {
    await this.cdp.send("Page.navigate", { url });
    await this.waitFor(
      `document.readyState === "complete" && location.href.startsWith(${JSON.stringify(expectedUrl.split("?")[0])})`,
      `${label} document`,
    );
    if (selector) await this.waitForSelector(selector, label);
  }

  /**
   * A stored update re-renders its pane, so the round trip between the command that submitted it and
   * the next command can land in the moment the element is detached. Waiting a bounded time for the
   * target is a precondition, not a changed expectation: a control the product never renders still
   * fails with exactly the message the specs report today. Stage 53's in-page timeline of one progress
   * submit shows [data-progress-form] absent at ~260 ms and back at ~464 ms, which is the window
   * stage 43's progress-history-v26 scenario 03 died inside.
   */
  async settle(selector, timeoutMs = 2500) {
    return this.waitFor(
      `Boolean(document.querySelector(${JSON.stringify(selector)}))`,
      `settle ${selector}`,
      timeoutMs,
    )
      .then(() => true)
      .catch(() => false);
  }

  async click(selector) {
    await this.settle(selector);
    const clicked = await this.evaluate(`(() => {
      const element = document.querySelector(${JSON.stringify(selector)});
      if (!element) return false;
      element.click();
      return true;
    })()`);
    assert(clicked, `click target not found: ${selector}`);
  }

  /**
   * Native CDP pointer click. Fullscreen and Screen Orientation requests require
   * transient user activation, which programmatic element.click() does not grant.
   */
  async realClick(selector) {
    const point = await this.evaluate(`(() => {
      const element = document.querySelector(${JSON.stringify(selector)});
      if (!element) return null;
      const rect = element.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) return null;
      return { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 };
    })()`);
    assert(point, `click target not found or not visible: ${selector}`);
    await this.cdp.send("Input.dispatchMouseEvent", {
      type: "mousePressed",
      x: point.x,
      y: point.y,
      button: "left",
      clickCount: 1,
    });
    await this.cdp.send("Input.dispatchMouseEvent", {
      type: "mouseReleased",
      x: point.x,
      y: point.y,
      button: "left",
      clickCount: 1,
    });
  }

  /** Native CDP mouse drag, producing genuine browser pointer events. */
  async drag(selector, deltaX, deltaY) {
    const point = await this.evaluate(`(() => {
      const matches = Array.from(document.querySelectorAll(${JSON.stringify(selector)}));
      const isVisible = (element) => {
        const rect = element.getBoundingClientRect();
        const style = getComputedStyle(element);
        return rect.width > 0 && rect.height > 0 && style.display !== "none" &&
          style.visibility !== "hidden" && element.getClientRects().length > 0;
      };
      const element = matches.find(isVisible) ?? null;
      if (!element) {
        const first = matches[0] ?? null;
        const rect = first?.getBoundingClientRect();
        const parentRect = first?.parentElement?.getBoundingClientRect();
        return {
          found: Boolean(first),
          visible: false,
          selector: ${JSON.stringify(selector)},
          matches: matches.length,
          firstRect: rect ? { x: rect.x, y: rect.y, width: rect.width, height: rect.height } : null,
          firstParentRect: parentRect ? { width: parentRect.width, height: parentRect.height } : null,
        };
      }
      element.scrollIntoView({ block: "center", inline: "nearest" });
      const rect = element.getBoundingClientRect();
      const style = getComputedStyle(element);
      const parentRect = element.parentElement?.getBoundingClientRect();
      const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
      const ancestors = [];
      for (let current = element; current && ancestors.length < 10; current = current.parentElement) {
        const bounds = current.getBoundingClientRect();
        const css = getComputedStyle(current);
        ancestors.push({
          tag: current.tagName,
          id: current.id || null,
          className: typeof current.className === "string" ? current.className : "",
          hidden: current.hidden,
          ariaHidden: current.getAttribute("aria-hidden"),
          width: bounds.width,
          height: bounds.height,
          display: css.display,
          visibility: css.visibility,
          position: css.position,
          overflowX: css.overflowX,
          overflowY: css.overflowY,
        });
      }
      const grid = document.querySelector("#cp-activity-grid");
      const table = grid?.querySelector("table");
      const gridRect = grid?.getBoundingClientRect();
      const tableRect = table?.getBoundingClientRect();
      return {
        found: true,
        selector: ${JSON.stringify(selector)},
        x: rect.left + rect.width / 2,
        y: rect.top + rect.height / 2,
        hitTag: hit?.tagName ?? null,
        hitClass: hit && typeof hit.className === "string" ? hit.className : null,
        hitResizeKind: hit instanceof Element ? hit.getAttribute("data-resize-handle") ?? hit.closest("[data-resize-handle]")?.getAttribute("data-resize-handle") ?? null : null,
        hitIsTargetOrChild: Boolean(hit && (hit === element || element.contains(hit))),
        pointerEvents: style.pointerEvents,
        width: rect.width,
        height: rect.height,
        display: style.display,
        position: style.position,
        float: style.float,
        cssWidth: style.width,
        cssHeight: style.height,
        visibility: style.visibility,
        opacity: style.opacity,
        parentWidth: parentRect?.width ?? null,
        parentHeight: parentRect?.height ?? null,
        parentPosition: element.parentElement ? getComputedStyle(element.parentElement).position : null,
        gridHidden: grid?.hidden ?? null,
        gridRect: gridRect ? { width: gridRect.width, height: gridRect.height } : null,
        tableRect: tableRect ? { width: tableRect.width, height: tableRect.height } : null,
        tableStyleWidth: table?.getAttribute("style") ?? null,
        ancestors,
      };
    })()`);
    assert(
      point?.found && point.width > 0 && point.height > 0 &&
        point.visibility !== "hidden" && point.display !== "none",
      `drag target not found or not visible: ${selector}; metrics=${JSON.stringify(point)}`,
    );
    await this.cdp.send("Input.dispatchMouseEvent", {
      type: "mouseMoved",
      x: point.x,
      y: point.y,
      button: "none",
      buttons: 0,
    });
    await this.cdp.send("Input.dispatchMouseEvent", {
      type: "mousePressed",
      x: point.x,
      y: point.y,
      button: "left",
      buttons: 1,
      clickCount: 1,
    });
    // Give the pointer-capture handler a frame to install before the drag move,
    // the way a human drag would. Without this the move can be delivered in the
    // same task as the press and is dropped by some Chrome builds.
    await sleep(40);
    await this.cdp.send("Input.dispatchMouseEvent", {
      type: "mouseMoved",
      x: point.x + deltaX,
      y: point.y + deltaY,
      button: "left",
      buttons: 1,
    });
    await sleep(40);
    await this.cdp.send("Input.dispatchMouseEvent", {
      type: "mouseReleased",
      x: point.x + deltaX,
      y: point.y + deltaY,
      button: "left",
      buttons: 0,
      clickCount: 1,
    });
    return { start: { x: point.x, y: point.y }, end: { x: point.x + deltaX, y: point.y + deltaY }, metrics: point };
  }

  async setInput(selector, value) {
    await this.settle(selector);
    const changed = await this.evaluate(`(() => {
      const element = document.querySelector(${JSON.stringify(selector)});
      if (!element) return false;
      element.focus();
      element.value = ${JSON.stringify(value)};
      element.dispatchEvent(new Event("input", { bubbles: true }));
      element.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);
    assert(changed, `input target not found: ${selector}`);
  }

  async setSelect(selector, value) {
    await this.settle(selector);
    const changed = await this.evaluate(`(() => {
      const element = document.querySelector(${JSON.stringify(selector)});
      if (!element) return false;
      element.value = ${JSON.stringify(value)};
      element.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);
    assert(changed, `select target not found: ${selector}`);
  }

  async text(selector) {
    return this.evaluate(`(() => {
      const element = document.querySelector(${JSON.stringify(selector)});
      return element ? element.textContent.trim() : null;
    })()`);
  }

  async count(selector) {
    return this.evaluate(
      `document.querySelectorAll(${JSON.stringify(selector)}).length`,
    );
  }

  async reload(selector, label = "reload") {
    await this.cdp.send("Page.reload", { ignoreCache: true });
    await this.waitFor(
      `document.readyState === "complete"`,
      `${label} document`,
    );
    if (selector) await this.waitForSelector(selector, label);
  }

  async screenshot(name, clip = null) {
    const result = await this.cdp.send("Page.captureScreenshot", {
      format: "png",
      fromSurface: true,
      ...(clip ? { clip: { ...clip, scale: clip.scale ?? 1 } } : {}),
    });
    const file = join(artifactsDir, name);
    writeFileSync(file, Buffer.from(result.data, "base64"));
    SCREENSHOTS.push({ name, file: relativeArtifact(file) });
    log(`  captured ${relativeArtifact(file)}`);
    return file;
  }

  async scrollTo(selector) {
    await this.evaluate(`(() => {
      const element = document.querySelector(${JSON.stringify(selector)});
      if (element) element.scrollIntoView({ block: "start", inline: "nearest" });
      return true;
    })()`);
    await sleep(150);
  }
}

async function launchChrome() {
  const chromePath = findChrome();
  const userDataDir = mkdtempSync(join(tmpdir(), "cubi-preview-chrome-"));
  const child = spawn(
    chromePath,
    [
      "--headless=new",
      `--user-data-dir=${userDataDir}`,
      "--remote-debugging-port=0",
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-background-networking",
      "--disable-component-update",
      "--disable-sync",
      "--disable-extensions",
      "--disable-gpu",
      "--disable-features=Translate,MediaRouter",
      "--window-size=1440,900",
      "--hide-scrollbars",
      ...(process.env.CUBI_CHROME_NO_SANDBOX === "1" ? ["--no-sandbox", "--disable-setuid-sandbox"] : []),
      "about:blank",
    ],
    { stdio: ["ignore", "pipe", "pipe"], detached: process.platform !== "win32" },
  );
  let stderr = "";
  child.stderr.on("data", (chunk) => {
    stderr += chunk.toString();
  });
  let exited = null;
  child.on("exit", (code, signal) => {
    exited = { code, signal };
  });

  // Every failure below has to retire the browser it just started. On POSIX the
  // child is detached, so a throw that leaves it alive orphans a Chrome that
  // still holds the spawn pipes: the harness prints its failure, writes evidence
  // and then never exits (run 51102205299 burned the whole 30-minute timeout).
  // Returning the rejection keeps a single exit door for all of them.
  const bail = async (message) => {
    try {
      await stopProcessTree(child);
    } catch {
      // Teardown is best-effort; it must not replace the reported failure.
    }
    child.stdout?.destroy();
    child.stderr?.destroy();
    try {
      rmSync(userDataDir, { recursive: true, force: true });
    } catch {
      // Same reason as removeChromeProfile: the OS temp cleaner finishes the job.
    }
    throw new Error(message);
  };

  const activePortFile = join(userDataDir, "DevToolsActivePort");
  const deadline = Date.now() + 20000;
  while (!existsSync(activePortFile)) {
    if (exited) {
      return bail(`CHROME_EXITED: ${JSON.stringify(exited)} ${stderr.slice(-800)}`);
    }
    if (Date.now() > deadline) {
      return bail(`CHROME_DID_NOT_START ${stderr.slice(-800)}`);
    }
    await sleep(50);
  }
  // Windows Chrome keeps a handle on DevToolsActivePort while writing the
  // debug port; a plain read can fail with EBUSY/EACCES even after the file
  // exists. Retry until the first line contains a usable port.
  let debugPort = "";
  const portDeadline = Date.now() + 20000;
  while (!debugPort) {
    try {
      const firstLine = readFileSync(activePortFile, "utf8").split("\n")[0].trim();
      if (/^\d+$/.test(firstLine)) debugPort = firstLine;
    } catch {
      // Chrome is still writing the file; retry below.
    }
    if (debugPort) break;
    if (exited) {
      return bail(`CHROME_EXITED: ${JSON.stringify(exited)} ${stderr.slice(-800)}`);
    }
    if (Date.now() > portDeadline) {
      return bail(`CHROME_DEBUG_PORT_UNREADABLE ${stderr.slice(-800)}`);
    }
    await sleep(50);
  }
  let target = null;
  for (let attempt = 0; attempt < 50 && !target; attempt += 1) {
    try {
      const response = await fetch(`http://127.0.0.1:${debugPort}/json/list`);
      const targets = await response.json();
      target = targets.find((item) => item.type === "page");
    } catch {
      // Chrome HTTP endpoint not ready yet
    }
    if (!target) await sleep(100);
  }
  try {
    if (!target) {
      const response = await fetch(`http://127.0.0.1:${debugPort}/json/new?about:blank`, {
        method: "PUT",
      });
      target = await response.json();
    }
    assert(target?.webSocketDebuggerUrl, "Chrome page target websocket missing");
    return {
      child,
      userDataDir,
      cdp: await Cdp.connect(target.webSocketDebuggerUrl),
      stop: () => stopProcessTree(child),
    };
  } catch (error) {
    // The websocket assert and the CDP connect are failures too: nothing may
    // leave this function without either a returned handle or a dead browser.
    return bail(error instanceof Error ? error.message : String(error));
  }
}

async function main() {
  EVIDENCE.git_head = gitHead();
  const buildEntry = join(webRoot, "dist", "web", "src", "landing-entry.bundle.js");
  if (!existsSync(buildEntry)) {
    throw new Error(
      `WEB_BUILD_MISSING: ${buildEntry}; run "npm run build" first (npm run test:e2e:preview does this).`,
    );
  }

  let managed = null;
  let baseUrl = process.env.CUBI_PREVIEW_URL?.replace(/\/$/, "") ?? null;
  let health;
  if (baseUrl) {
    health = await waitForHttp(`${baseUrl}/preview/health`, 15000);
  } else {
    log("Starting an isolated preview runtime (temporary SQLite, random port)");
    managed = await startManagedRuntime();
    baseUrl = managed.baseUrl;
    health = managed.health;
    EVIDENCE.managed_runtime = true;
  }
  EVIDENCE.base_url = baseUrl;
  log(`Preview runtime: ${baseUrl}`);

  assert(health.status === "ok", "preview health status");
  assert(health.production === false, "preview must not present itself as production");
  assert(health.demo_data === true, "preview must declare demo data");
  assert(health.project_count >= 2, "two fixture projects expected");
  assert(health.activity_count >= 20, "twenty fixture activities expected");
  record("runtime health identifies local demo composition", {
    project_count: health.project_count,
    activity_count: health.activity_count,
    seed_version: health.seed_version,
  });

  const unauthenticatedApp = await fetch(`${baseUrl}/app`, { redirect: "manual" });
  assert(unauthenticatedApp.status === 302, "unauthenticated /app must redirect");
  assert(
    unauthenticatedApp.headers.get("location") === "/login?next=%2Fapp%3Fview%3Dlive",
    "unauthenticated /app redirect target",
  );
  const unauthenticatedSession = await fetchJson(`${baseUrl}/api/session`);
  assert(unauthenticatedSession.status === 401, "unauthenticated /api/session must be 401");
  record("unauthenticated workspace and session APIs are guarded", {
    app_status: unauthenticatedApp.status,
    session_status: unauthenticatedSession.status,
  });

  const landing = await fetch(`${baseUrl}/`);
  const landingText = await landing.text();
  assert(landing.status === 200, "landing page must load");
  assert(landingText.includes("CUBI"), "landing page must carry CUBI branding");
  record("landing page served by the same preview runtime", {
    status: landing.status,
    bytes: landingText.length,
  });

  // The two product environments are separate documents on the same origin.
  // The retired /enterprise address must resolve to Enterprise, never to the
  // Engineering shell, and /cubi/* must never lose its session gate.
  const legacyEnterprise = await fetch(`${baseUrl}/enterprise`, { redirect: "manual" });
  assert(legacyEnterprise.status === 308, "/enterprise must redirect");
  assert(
    (legacyEnterprise.headers.get("location") ?? "").startsWith("/cubi/"),
    "/enterprise must redirect to /cubi/",
  );
  const enterpriseHome = await fetch(`${baseUrl}/cubi/`);
  const enterpriseHomeText = await enterpriseHome.text();
  assert(enterpriseHome.status === 200, "/cubi/ must load without a session");
  assert(
    enterpriseHomeText.includes("CUBI Enterprise Workbench"),
    "/cubi/ must serve the Enterprise document",
  );
  assert(
    enterpriseHomeText.includes("/dist/enterprise-entry.bundle.js"),
    "/cubi/ must load the Enterprise bundle",
  );
  assert(
    !enterpriseHomeText.includes("/dist/main.bundle.js"),
    "/cubi/ must not serve the Engineering bundle",
  );
  const enterpriseGated = await fetch(`${baseUrl}/cubi/enterprise/dashboard`, {
    redirect: "manual",
  });
  assert(enterpriseGated.status === 302, "Enterprise data pages require a session");
  assert(
    (enterpriseGated.headers.get("location") ?? "").startsWith("/login?next=%2Fcubi%2F"),
    "Enterprise gate must preserve the deep link",
  );
  const workbenchGated = await fetch(`${baseUrl}/ai-workbench?project=p1`, {
    redirect: "manual",
  });
  assert(workbenchGated.status === 302, "the AI Workbench requires a session");
  assert(
    (workbenchGated.headers.get("location") ?? "").startsWith("/login?next=%2Fai-workbench"),
    "the AI Workbench gate must preserve its deep link",
  );
  record("environments are separate documents with independent session gates", {
    enterprise_redirect: legacyEnterprise.status,
    enterprise_home: enterpriseHome.status,
    enterprise_bundle: "enterprise-entry",
    enterprise_gate: enterpriseGated.status,
    workbench_gate: workbenchGated.status,
  });

  // Declared before the try and assigned inside it: this call used to sit in
  // front of the try, so a launchChrome failure skipped the finally below and
  // the booted preview runtime survived the run. Same shape as toolbar-rails.
  let chrome = null;
  let page;
  try {
    chrome = await launchChrome();
    page = new Page(chrome.cdp);
    await page.initialize();
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });

    await page.navigate(`${baseUrl}/`, ".cubi-reference-home", "public homepage for assistant avatar");
    const landingAvatarState = await page.evaluate(`(() => {
      const selectors = {
        dashboard: ".cubi-ai-bubble img",
        capability: ".cubi-feature-icon-assistant img",
        technology: ".cubi-tech-badges .ai img",
      };
      return Object.fromEntries(Object.entries(selectors).map(([name, selector]) => {
        const image = document.querySelector(selector);
        return [name, {
          found: Boolean(image),
          source: image?.getAttribute("src") ?? null,
          loaded: Boolean(image?.complete && image?.naturalWidth > 0),
        }];
      }));
    })()`);
    assert(
      Object.values(landingAvatarState).length === 3 &&
      Object.values(landingAvatarState).every((avatar) =>
        avatar.found && avatar.loaded && avatar.source?.endsWith("/cubi-assistant-avatar.svg")
      ),
      `homepage assistant avatars must all load from the shared asset: ${JSON.stringify(landingAvatarState)}`,
    );
    await page.screenshot("01-homepage-assistant-avatar.png");
    record("homepage assistant avatar is rendered and loaded in dashboard, capability card and technology badge", {
      avatars: landingAvatarState,
    });


    const launcherStateBeforeOpen = await page.evaluate(`(() => {
      const button = document.querySelector("#cubi-assistant-launcher");
      const avatar = button?.querySelector("img");
      const panel = document.querySelector("#cubi-assistant-popover");
      const action = panel?.querySelector("a.cubi-assistant-workspace-link");
      return {
        buttonFound: Boolean(button),
        avatarLoaded: Boolean(avatar?.complete && avatar.naturalWidth > 0),
        panelHidden: Boolean(panel?.hidden),
        expanded: button?.getAttribute("aria-expanded") ?? null,
        actionPath: action ? new URL(action.href).pathname : null,
      };
    })()`);
    assert(
      launcherStateBeforeOpen.buttonFound &&
      launcherStateBeforeOpen.avatarLoaded &&
      launcherStateBeforeOpen.panelHidden &&
      launcherStateBeforeOpen.expanded === "false" &&
      launcherStateBeforeOpen.actionPath?.endsWith("/app/"),
      "homepage assistant launcher initial state is invalid: " + JSON.stringify(launcherStateBeforeOpen),
    );
    await page.click("#cubi-assistant-launcher");
    const launcherStateAfterOpen = await page.evaluate(`(() => {
      const button = document.querySelector("#cubi-assistant-launcher");
      const panel = document.querySelector("#cubi-assistant-popover");
      return {
        visible: Boolean(panel && !panel.hidden),
        expanded: button?.getAttribute("aria-expanded") ?? null,
        title: panel?.querySelector("#cubi-assistant-title")?.textContent?.trim() ?? null,
        description: panel?.querySelector("#cubi-assistant-description")?.textContent?.trim() ?? null,
      };
    })()`);
    assert(
      launcherStateAfterOpen.visible &&
      launcherStateAfterOpen.expanded === "true" &&
      launcherStateAfterOpen.title &&
      launcherStateAfterOpen.description,
      "homepage assistant launcher did not open access panel: " + JSON.stringify(launcherStateAfterOpen),
    );
    // Guidance is resolved from the page the user is actually on, not from a
    // static script. A public page has no workspace control to jump to, so the
    // guide must offer real steps and no action button at all.
    const homepageGuide = await page.evaluate(`(() => {
      const guide = document.querySelector("#cubi-assistant-guide");
      const action = guide?.querySelector(".cubi-assistant-guide-action");
      return {
        found: Boolean(guide),
        page: guide?.dataset.page ?? null,
        state: guide?.dataset.state ?? null,
        heading: guide?.querySelector("#cubi-assistant-guide-heading")?.textContent?.trim() ?? "",
        purpose: guide?.querySelector(".cubi-assistant-guide-purpose")?.textContent?.trim() ?? "",
        steps: Array.from(guide?.querySelectorAll(".cubi-assistant-guide-steps li") ?? [])
          .map((item) => item.textContent.trim()),
        stepsLabel: guide?.querySelector("h3")?.textContent?.trim() ?? "",
        actionVisible: Boolean(action && !action.hidden),
        emptyList: Boolean(guide?.querySelector(".cubi-assistant-guide-steps")?.children.length === 0),
      };
    })()`);
    assert(
      homepageGuide.found &&
        homepageGuide.page === "home" &&
        homepageGuide.state === "visitor" &&
        /CUBI/.test(homepageGuide.purpose) &&
        /On this page|Next steps/.test(homepageGuide.heading + " " + homepageGuide.stepsLabel) &&
        homepageGuide.steps.length === 3 &&
        homepageGuide.steps.every((step) => step.length > 20) &&
        !homepageGuide.actionVisible &&
        !homepageGuide.emptyList,
      "homepage assistant guide must describe this page with real steps and no fake action: " +
        JSON.stringify(homepageGuide),
    );
    record("assistant guide resolves the public homepage without inventing an action", homepageGuide);
    await page.click("#cubi-assistant-close");
    const launcherStateAfterClose = await page.evaluate(`(() => {
      const button = document.querySelector("#cubi-assistant-launcher");
      const panel = document.querySelector("#cubi-assistant-popover");
      return { hidden: Boolean(panel?.hidden), expanded: button?.getAttribute("aria-expanded") ?? null };
    })()`);
    assert(
      launcherStateAfterClose.hidden && launcherStateAfterClose.expanded === "false",
      "homepage assistant launcher did not close access panel: " + JSON.stringify(launcherStateAfterClose),
    );
    record("homepage assistant launcher opens and closes its accessible workspace entry panel", {
      before: launcherStateBeforeOpen,
      open: launcherStateAfterOpen,
      closed: launcherStateAfterClose,
    });

    const homepageFixedState = await page.evaluate(`(async () => {
      const root = document.querySelector("#cubi-global-assistant");
      const button = document.querySelector("#cubi-assistant-launcher");
      if (!root || !button) return { found: false };
      document.body.style.minHeight = "180vh";
      window.scrollTo(0, 0);
      const before = root.getBoundingClientRect();
      window.scrollTo(0, document.documentElement.scrollHeight);
      await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      const after = root.getBoundingClientRect();
      window.scrollTo(0, 0);
      return {
        found: true,
        mountedOnBody: root.parentElement === document.body,
        position: getComputedStyle(root).position,
        avatarLoaded: Boolean(button.querySelector("img")?.complete && button.querySelector("img")?.naturalWidth > 0),
        staysVisible: after.bottom <= window.innerHeight && after.top >= 0,
        staysPinned: Math.abs(before.bottom - after.bottom) < 1 && Math.abs(before.right - after.right) < 1,
      };
    })()`, { awaitPromise: true });
    assert(
      homepageFixedState.found && homepageFixedState.mountedOnBody &&
      homepageFixedState.position === "fixed" && homepageFixedState.avatarLoaded &&
      homepageFixedState.staysVisible && homepageFixedState.staysPinned,
      "homepage assistant must remain visible while scrolling: " + JSON.stringify(homepageFixedState),
    );
    record("homepage assistant stays visible while scrolling", homepageFixedState);

    const publicAssistantRoutes = [
      { route: "/platform/", shell: ".cubi-public-page", lang: "en", dir: "ltr" },
      { route: "/solutions/", shell: ".cubi-public-page", lang: "en", dir: "ltr" },
      { route: "/resources/", shell: ".cubi-public-page", lang: "en", dir: "ltr" },
      { route: "/contact/", shell: ".cubi-public-page", lang: "en", dir: "ltr" },
      { route: "/fa/", shell: ".cubi-reference-home", lang: "fa", dir: "rtl" },
      { route: "/fa/platform/", shell: ".cubi-public-page", lang: "fa", dir: "rtl" },
      { route: "/fa/solutions/", shell: ".cubi-public-page", lang: "fa", dir: "rtl" },
      { route: "/fa/resources/", shell: ".cubi-public-page", lang: "fa", dir: "rtl" },
      { route: "/fa/contact/", shell: ".cubi-public-page", lang: "fa", dir: "rtl" },
    ];
    for (const publicRoute of publicAssistantRoutes) {
      const route = publicRoute.route;
      // A browser refresh of the direct URL must land on the same page, in the
      // same language, with the same floating assistant entry.
      await page.navigate(`${baseUrl}${route}`, publicRoute.shell, "public page " + route);
      await page.waitFor('Boolean(document.querySelector("#cubi-assistant-launcher"))', "assistant launcher on " + route);
      const routeState = await page.evaluate(`(() => {
        const root = document.querySelector("#cubi-global-assistant");
        const button = document.querySelector("#cubi-assistant-launcher");
        const image = button?.querySelector("img");
        const bounds = button?.getBoundingClientRect();
        return {
          rootFound: Boolean(root),
          mountedOnBody: root?.parentElement === document.body,
          visible: Boolean(bounds && bounds.width > 0 && bounds.height > 0 && bounds.bottom <= window.innerHeight),
          fixed: root ? getComputedStyle(root).position === "fixed" : false,
          avatarLoaded: Boolean(image?.complete && image.naturalWidth > 0),
          documentLang: document.documentElement.lang,
          documentDir: document.documentElement.dir,
          launcherDir: root?.dir ?? null,
          launcherLabel: button?.getAttribute("aria-label") ?? "",
          workspaceHref:
            document.querySelector("#cubi-assistant-popover .cubi-assistant-workspace-link")?.getAttribute("href") ?? "",
        };
      })()`);
      assert(routeState.rootFound && routeState.mountedOnBody && routeState.visible && routeState.fixed && routeState.avatarLoaded,
        "assistant not visible on " + route + ": " + JSON.stringify(routeState));
      assert(
        routeState.documentLang === publicRoute.lang && routeState.documentDir === publicRoute.dir,
        `${route} must render as ${publicRoute.lang}/${publicRoute.dir}: ` + JSON.stringify(routeState),
      );
      assert(
        routeState.launcherDir === publicRoute.dir,
        `${route} assistant entry must follow the document direction: ` + JSON.stringify(routeState),
      );
      assert(
        publicRoute.lang === "en"
          ? routeState.launcherLabel.includes("CUBI AI Assistant")
          : routeState.launcherLabel.includes("دستیار هوشمند کوبی"),
        `${route} assistant entry label is not in ${publicRoute.lang}: ` + JSON.stringify(routeState),
      );
      // The Persian landing is a language route, so its workspace link must climb
      // back to the single application shell instead of /fa/app/.
      assert(
        new URL(routeState.workspaceHref, `${baseUrl}${route}`).pathname.endsWith("/app/"),
        `${route} assistant workspace link must target the real app route: ` + JSON.stringify(routeState),
      );
      record("floating assistant visible on " + route, routeState);
    }

    // The assistant entry must stay a single, self-contained widget that works
    // without any backend call: one root, one panel, zero network requests.
    await page.navigate(`${baseUrl}/platform/`, ".cubi-public-page", "platform page for assistant isolation");
    await page.waitForSelector("#cubi-assistant-launcher", "assistant launcher on platform page");
    const assistantIsolation = await page.evaluate(`(() => {
      const networkEntries = performance.getEntriesByType("resource");
      return {
        roots: document.querySelectorAll("#cubi-global-assistant").length,
        panels: document.querySelectorAll("#cubi-assistant-popover").length,
        launcherButtons: document.querySelectorAll("#cubi-assistant-launcher").length,
        requestInitiators: networkEntries
          .filter((entry) => entry.initiatorType === "fetch" || entry.initiatorType === "xmlhttprequest")
          .map((entry) => entry.name),
      };
    })()`);
    assert(
      assistantIsolation.roots === 1 &&
        assistantIsolation.panels === 1 &&
        assistantIsolation.launcherButtons === 1 &&
        assistantIsolation.requestInitiators.length === 0,
      "assistant entry must be a single instance without network coupling: " +
        JSON.stringify(assistantIsolation),
    );
    record("floating assistant mounts once with one panel and zero API requests", assistantIsolation);

    const assistantEscapeAndOutside = await page.evaluate(`(async () => {
      const launcher = document.querySelector("#cubi-assistant-launcher");
      const panel = document.querySelector("#cubi-assistant-popover");
      const press = (key) => document.body.dispatchEvent(
        new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }),
      );
      const before = { openByClick: false, closedByEscape: false, closedByOutsideClick: false, focusAfterEscape: null };

      launcher.click();
      before.openByClick = !panel.hidden && launcher.getAttribute("aria-expanded") === "true";
      await new Promise((resolve) => requestAnimationFrame(resolve));
      before.focusAfterOpen = document.activeElement?.id ?? null;
      press("Escape");
      await new Promise((resolve) => requestAnimationFrame(resolve));
      before.closedByEscape = panel.hidden && launcher.getAttribute("aria-expanded") === "false";
      before.focusAfterEscape = document.activeElement?.id ?? null;

      launcher.click();
      await new Promise((resolve) => requestAnimationFrame(resolve));
      document.querySelector("main").dispatchEvent(
        new PointerEvent("pointerdown", { bubbles: true, cancelable: true }),
      );
      await new Promise((resolve) => requestAnimationFrame(resolve));
      before.closedByOutsideClick = panel.hidden && launcher.getAttribute("aria-expanded") === "false";
      before.stillMounted = Boolean(document.querySelector("#cubi-global-assistant"));
      before.pageStillInteractive = document.querySelector(".cubi-public-hero h1") !== null;
      return before;
    })()`, { awaitPromise: true });
    assert(
      assistantEscapeAndOutside.openByClick &&
        assistantEscapeAndOutside.closedByEscape &&
        assistantEscapeAndOutside.focusAfterEscape === "cubi-assistant-launcher" &&
        assistantEscapeAndOutside.closedByOutsideClick &&
        assistantEscapeAndOutside.stillMounted &&
        assistantEscapeAndOutside.pageStillInteractive,
      "assistant panel keyboard and dismissal contract failed: " +
        JSON.stringify(assistantEscapeAndOutside),
    );
    record("assistant panel closes on Escape anywhere and on outside pointer down", assistantEscapeAndOutside);

    const assistantArtworkFailure = await page.evaluate(`(async () => {
      const root = document.querySelector("#cubi-global-assistant");
      const launcher = document.querySelector("#cubi-assistant-launcher");
      const slots = Array.from(root.querySelectorAll(".cubi-assistant-avatar-slot"));
      slots.forEach((slot) => slot.querySelector("img")?.dispatchEvent(new Event("error")));
      await new Promise((resolve) => requestAnimationFrame(resolve));
      const rect = launcher.getBoundingClientRect();
      const badge = root.querySelector(".cubi-assistant-avatar-fallback");
      const before = {
        slotCount: slots.length,
        everySlotFlaggedFailed: slots.every((slot) => slot.dataset.avatarFailed === "true"),
        entryRemovedFromDom: !document.querySelector("#cubi-global-assistant"),
        entryStillVisible: rect.width > 0 && rect.height > 0,
        fallbackBadgeShown: getComputedStyle(badge).display !== "none",
        panelStillOpens: false,
      };
      launcher.click();
      before.panelStillOpens = !document.querySelector("#cubi-assistant-popover").hidden;
      launcher.click();
      return before;
    })()`, { awaitPromise: true });
    assert(
      assistantArtworkFailure.slotCount >= 1 &&
        assistantArtworkFailure.everySlotFlaggedFailed &&
        !assistantArtworkFailure.entryRemovedFromDom &&
        assistantArtworkFailure.entryStillVisible &&
        assistantArtworkFailure.fallbackBadgeShown &&
        assistantArtworkFailure.panelStillOpens,
      "assistant entry must survive a failed avatar artwork load: " +
        JSON.stringify(assistantArtworkFailure),
    );
    record("failed assistant artwork keeps a working labelled entry point", assistantArtworkFailure);

    // The entry point must not depend on any transport: give the document an
    // API layer that always fails and confirm the assistant still mounts.
    const failingTransport = await page.cdp.send("Page.addScriptToEvaluateOnNewDocument", {
      source: `
        window.__cubiAssistantTransportCalls = 0;
        window.fetch = () => {
          window.__cubiAssistantTransportCalls += 1;
          return Promise.reject(new Error("ASSISTANT_SERVICE_UNAVAILABLE"));
        };
        window.XMLHttpRequest = function CubiBlockedXHR() {
          window.__cubiAssistantTransportCalls += 1;
          throw new Error("ASSISTANT_SERVICE_UNAVAILABLE");
        };
      `,
    });
    await page.navigate(
      `${baseUrl}/platform/`,
      "#cubi-assistant-launcher",
      "public page with an unavailable assistant transport",
    );
    const assistantWithoutTransport = await page.evaluate(`(() => {
      const launcher = document.querySelector("#cubi-assistant-launcher");
      const panel = document.querySelector("#cubi-assistant-popover");
      const rect = launcher.getBoundingClientRect();
      launcher.click();
      const opened = !panel.hidden;
      const title = panel.querySelector("#cubi-assistant-title")?.textContent?.trim() ?? null;
      launcher.click();
      return {
        launcherFound: Boolean(launcher),
        singleRoot: document.querySelectorAll("#cubi-global-assistant").length,
        entryVisible: rect.width > 0 && rect.height > 0,
        openedWithoutSession: opened,
        title,
        transportCalls: window.__cubiAssistantTransportCalls,
        pageContentIntact: document.querySelector(".cubi-public-hero h1") !== null,
      };
    })()`);
    await page.cdp.send("Page.removeScriptToEvaluateOnNewDocument", {
      identifier: failingTransport.identifier,
    });
    assert(
      assistantWithoutTransport.launcherFound &&
        assistantWithoutTransport.singleRoot === 1 &&
        assistantWithoutTransport.entryVisible &&
        assistantWithoutTransport.openedWithoutSession &&
        assistantWithoutTransport.title &&
        assistantWithoutTransport.transportCalls === 0 &&
        assistantWithoutTransport.pageContentIntact,
      "assistant entry must stay usable when the workspace backend is unavailable: " +
        JSON.stringify(assistantWithoutTransport),
    );
    record("assistant entry mounts with a failing transport and issues zero transport calls", assistantWithoutTransport);

    // The route is authoritative for the document language, and visiting the
    // Persian routes above persists that preference, so the English landing would
    // legitimately redirect. Geometry evidence has to be language-deterministic:
    // drop the stored preference and prove the document under test is English.
    await page.evaluate(`(() => {
      try { localStorage.removeItem("cubi:landing-locale"); } catch { /* storage is optional */ }
      return true;
    })()`);
    await page.navigate(`${baseUrl}/`, ".cubi-reference-home", "homepage for assistant geometry checks");
    const assistantGeometryProbe = `(() => {
      const root = document.querySelector("#cubi-global-assistant");
      const launcher = document.querySelector("#cubi-assistant-launcher");
      // The button holds two spans: the avatar slot and the visible label. Only
      // the label may be hidden by the compact rules, so select by type, not by
      // ":last-child", which also matches the fallback badge inside the slot.
      const label = launcher.querySelector(":scope > span:last-of-type");
      const rect = launcher.getBoundingClientRect();
      const rootStyle = getComputedStyle(root);
      // "inline end" is a physical edge only once the direction is known: right
      // for LTR, left for RTL. The pin gap must equal the declared inset in both,
      // which is what proves the widget mirrors instead of being hardcoded. A
      // fixed element is positioned against the layout viewport, which excludes a
      // classic scrollbar, so the right edge is clientWidth and not innerWidth.
      const layoutWidth = document.documentElement.clientWidth;
      const inlineEndGap = rootStyle.direction === "rtl"
        ? rect.left
        : layoutWidth - rect.right;
      const coverTargets = [
        ["language", "#cubi-language"],
        ["primary CTA", ".cubi-exact-hero-actions .cubi-exact-primary"],
        ["sign in", ".cubi-exact-signin"],
        ["get started", ".cubi-exact-start"],
        ...Array.from(document.querySelectorAll(".cubi-exact-nav a")).map((_, index) => ["nav link " + index, ".cubi-exact-nav a:nth-of-type(" + (index + 1) + ")"]),
      ].map(([name, selector]) => {
        const element = document.querySelector(selector);
        if (!element) return { name, present: false, overlaps: false };
        const target = element.getBoundingClientRect();
        const overlaps =
          rect.left < target.right && rect.right > target.left &&
          rect.top < target.bottom && rect.bottom > target.top;
        return { name, present: true, overlaps };
      });
      return {
        documentLang: document.documentElement.lang,
        documentDir: document.documentElement.dir,
        compactMode: root.dataset.compact === "true",
        compactMediaMatches: window.matchMedia("(max-width: 520px)").matches,
        viewportWidth: window.innerWidth,
        layoutWidth,
        launcherWidth: Math.round(rect.width),
        insideViewport: rect.left >= -1 && rect.right <= layoutWidth + 1 &&
          rect.top >= -1 && rect.bottom <= window.innerHeight + 1,
        labelHidden: label.getBoundingClientRect().width <= 1,
        labelWidth: Math.round(label.getBoundingClientRect().width),
        rootDirection: rootStyle.direction,
        declaredInlineEndInset: Math.round(parseFloat(rootStyle.insetInlineEnd) || 0),
        inlineEndGap: Math.round(inlineEndGap),
        accessibleName: launcher.getAttribute("aria-label"),
        horizontalOverflow: document.documentElement.scrollWidth - layoutWidth,
        coverTargets,
      };
    })()`;
    for (const viewport of [
      { width: 390, height: 844, mobile: true, compact: true, screenshot: "02a-mobile-assistant-launcher.png", label: "mobile 390px" },
      { width: 820, height: 1180, mobile: true, compact: false, screenshot: "02a2-tablet-assistant-launcher.png", label: "tablet 820px" },
      { width: 1440, height: 900, mobile: false, compact: false, screenshot: "02a3-desktop-assistant-launcher.png", label: "desktop 1440px" },
    ]) {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", {
        width: viewport.width,
        height: viewport.height,
        deviceScaleFactor: viewport.mobile ? 2 : 1,
        mobile: viewport.mobile,
      });
      // The compact flag is driven by a matchMedia listener, so wait until the
      // emulated width, the media query and the widget state agree instead of
      // trusting a fixed delay that can measure a mid-resize layout.
      await page.waitFor(
        `(() => {
          const root = document.querySelector("#cubi-global-assistant");
          if (!root) return false;
          const matches = window.matchMedia("(max-width: 520px)").matches;
          return Math.abs(window.innerWidth - ${viewport.width}) <= 1 &&
            root.dataset.compact === String(${viewport.compact}) &&
            root.dataset.compact === String(matches);
        })()`,
        `${viewport.label} assistant entry settles its compact state`,
        4000,
      );
      const geometry = await page.evaluate(assistantGeometryProbe);
      assert(
        geometry.documentLang === "en" && geometry.documentDir === "ltr",
        `${viewport.label} geometry must be measured on the English landing route: ` +
          JSON.stringify(geometry),
      );
      assert(
        geometry.insideViewport &&
          geometry.horizontalOverflow <= 1 &&
          Boolean(geometry.accessibleName) &&
          geometry.compactMode === viewport.compact &&
          geometry.compactMediaMatches === viewport.compact &&
          geometry.labelHidden === viewport.compact &&
          geometry.launcherWidth <= (viewport.compact ? 64 : 340) &&
          geometry.rootDirection === "ltr" &&
          Math.abs(geometry.inlineEndGap - geometry.declaredInlineEndInset) <= 1 &&
          geometry.coverTargets.every((target) => !target.overlaps),
        `${viewport.label} assistant entry must stay pinned, correctly labelled and clear of page controls: ` +
          JSON.stringify(geometry),
      );
      await page.screenshot(viewport.screenshot);
      record(`${viewport.label} assistant entry is pinned and overlaps no control`, geometry);
    }

    // The panel itself is verified on the narrowest supported viewport. The
    // geometry loop ends on desktop, so re-apply the mobile metrics and wait for
    // them instead of measuring a desktop popover under a mobile label.
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 390,
      height: 844,
      deviceScaleFactor: 2,
      mobile: true,
    });
    await page.waitFor(
      `Math.abs(window.innerWidth - 390) <= 1 &&
        document.querySelector("#cubi-global-assistant")?.dataset.compact === "true"`,
      "mobile metrics before the assistant panel check",
      4000,
    );

    const mobileAssistantPanel = await page.evaluate(`(() => {
      const launcher = document.querySelector("#cubi-assistant-launcher");
      launcher.click();
      const panel = document.querySelector("#cubi-assistant-popover");
      const rect = panel.getBoundingClientRect();
      const close = document.querySelector("#cubi-assistant-close");
      const closeRect = close.getBoundingClientRect();
      return {
        opened: !panel.hidden,
        insideViewport: rect.left >= -1 && rect.right <= window.innerWidth + 1 &&
          rect.top >= -1 && rect.bottom <= window.innerHeight + 1,
        panelWidth: Math.round(rect.width),
        closeReachable: closeRect.width >= 24 && closeRect.height >= 24 &&
          closeRect.top >= 0 && closeRect.bottom <= window.innerHeight,
      };
    })()`);
    assert(
      mobileAssistantPanel.opened &&
        mobileAssistantPanel.insideViewport &&
        mobileAssistantPanel.closeReachable,
      "assistant panel must fit a 390px viewport with a reachable close control: " +
        JSON.stringify(mobileAssistantPanel),
    );
    await page.screenshot("02b-mobile-assistant-panel.png");
    record("assistant panel fits the mobile viewport with a reachable close control", mobileAssistantPanel);

    // Persian is a real route with its own document, not a client-only repaint of
    // the English page: load /fa/ directly and verify the mirrored assistant entry.
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await page.waitFor(
      `Math.abs(window.innerWidth - 1440) <= 1 &&
        document.querySelector("#cubi-global-assistant")?.dataset.compact === "false"`,
      "desktop metrics before the Persian route check",
      4000,
    );
    await page.navigate(`${baseUrl}/fa/`, ".cubi-reference-home", "Persian landing route");
    const rtlAssistant = await page.evaluate(`(() => {
      const root = document.querySelector("#cubi-global-assistant");
      const launcher = document.querySelector("#cubi-assistant-launcher");
      const rect = launcher.getBoundingClientRect();
      const rootStyle = getComputedStyle(root);
      // RTL pinning is proven by geometry, not by a pixel guess: the gap to the
      // physical left edge must equal the declared logical inset, and the entry
      // must sit further from the right edge than from the left one.
      const declaredInlineEndInset = parseFloat(rootStyle.insetInlineEnd) || 0;
      const layoutWidth = document.documentElement.clientWidth;
      const inlineEndGap = rootStyle.direction === "rtl" ? rect.left : layoutWidth - rect.right;
      const panel = document.querySelector("#cubi-assistant-popover");
      launcher.click();
      const panelRect = panel.getBoundingClientRect();
      const persianTitle = panel.querySelector("#cubi-assistant-title")?.textContent?.trim() ?? "";
      const persianAction = panel.querySelector("a.cubi-assistant-workspace-link")?.textContent?.trim() ?? "";
      const workspacePath = new URL(panel.querySelector("a.cubi-assistant-workspace-link").href).pathname;
      launcher.click();
      const result = {
        documentDir: document.documentElement.dir,
        documentLang: document.documentElement.lang,
        launcherDir: root.dir,
        rootDirection: rootStyle.direction,
        declaredInlineEndInset: Math.round(declaredInlineEndInset),
        inlineEndGap: Math.round(inlineEndGap),
        leftGap: Math.round(rect.left),
        rightGap: Math.round(layoutWidth - rect.right),
        pinnedToInlineEnd:
          rootStyle.direction === "rtl" &&
          Math.abs(inlineEndGap - declaredInlineEndInset) <= 1 &&
          rect.left < layoutWidth - rect.right,
        insideViewport: rect.left >= -1 && rect.right <= layoutWidth + 1,
        panelInsideViewport: panelRect.left >= -1 && panelRect.right <= layoutWidth + 1,
        persianTitle,
        persianAction,
        workspacePath,
        panelClosesOnEscape: (() => {
          launcher.click();
          document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
          const closed = panel.hidden;
          return closed;
        })(),
      };
      return result;
    })()`, { awaitPromise: true });
    assert(
      rtlAssistant.documentDir === "rtl" &&
        rtlAssistant.launcherDir === "rtl" &&
        rtlAssistant.pinnedToInlineEnd &&
        rtlAssistant.insideViewport &&
        rtlAssistant.panelInsideViewport &&
        rtlAssistant.persianTitle.includes("دستیار هوشمند کوبی") &&
        rtlAssistant.persianAction.includes("فضای کاری") &&
        rtlAssistant.workspacePath.endsWith("/app/") &&
        rtlAssistant.panelClosesOnEscape,
      "Persian RTL assistant entry must mirror to the inline end, stay labelled and remain operable: " +
        JSON.stringify(rtlAssistant),
    );
    await page.screenshot("02c-persian-rtl-assistant.png");
    record("Persian RTL assistant entry mirrors, translates and stays operable", rtlAssistant);

    // The locale dropdown must move between the two complete public route trees.
    await page.setSelect("#cubi-language", "en");
    await page.waitFor(
      `document.readyState === "complete" && document.documentElement.dir === "ltr" && Boolean(document.querySelector(".cubi-reference-home"))`,
      "English landing after the language switch",
    );
    const switchToEnglish = await page.evaluate(`(() => ({
      pathname: location.pathname,
      lang: document.documentElement.lang,
      dir: document.documentElement.dir,
      assistantLabel: document.querySelector("#cubi-assistant-launcher")?.getAttribute("aria-label") ?? "",
      savedLocale: (() => { try { return localStorage.getItem("cubi:landing-locale"); } catch { return null; } })(),
    }))()`);
    assert(
      switchToEnglish.lang === "en" &&
        switchToEnglish.dir === "ltr" &&
        switchToEnglish.assistantLabel.includes("CUBI AI Assistant") &&
        switchToEnglish.savedLocale === "en",
      "language switch must land on the English route with English assistant copy: " +
        JSON.stringify(switchToEnglish),
    );
    record("header language switch navigates from /fa/ to the English route", switchToEnglish);

    await page.evaluate(`(() => {
      try { localStorage.removeItem("cubi:landing-locale"); } catch { /* storage is optional */ }
      return true;
    })()`);
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await sleep(200);

    // Run this first-visit flow in a dedicated browser profile so its
    // remembered-project preference cannot leak into the independent legacy
    // project-selection journey below.
    const deepLinkChrome = await launchChrome();
    let deepLinkPage;
    try {
      deepLinkPage = new Page(deepLinkChrome.cdp);
      await deepLinkPage.initialize();
      await deepLinkPage.cdp.send("Emulation.setDeviceMetricsOverride", {
        width: 1440,
        height: 900,
        deviceScaleFactor: 1,
        mobile: false,
      });
      const requestedProjectUrl = `${baseUrl}/app?project=${encodeURIComponent(PROJECT_ID)}`;
      await deepLinkPage.navigate(
        requestedProjectUrl,
        'form[action="/preview/login"]',
        "first visit through project deep link",
        `${baseUrl}/login`,
      );
      const deepLinkLogin = await deepLinkPage.evaluate(`(() => ({
        pathname: location.pathname,
        next: document.querySelector('form[action="/preview/login"] input[name="next"]')?.value ?? null,
        project: new URLSearchParams(location.search).get("project"),
      }))()`);
      assert(
        deepLinkLogin.pathname === "/login" &&
          deepLinkLogin.next === `/app?project=${PROJECT_ID}&view=live` &&
          deepLinkLogin.project === null,
        "login must preserve the requested project and canonical live mode: " +
          JSON.stringify(deepLinkLogin),
      );
      await deepLinkPage.click('button[name="role"][value="planner"]');
      await deepLinkPage.waitFor(
        `location.pathname === "/app" &&
         new URLSearchParams(location.search).get("project") === ${JSON.stringify(PROJECT_ID)} &&
         new URLSearchParams(location.search).get("view") === "live"`,
        "login returns to the requested project in the canonical workspace",
      );
      await deepLinkPage.waitForSelector(".cp-workspace", "canonical authenticated workspace", 60000);
      await deepLinkPage.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "live activity grid", 60000);
      const deepLinkWorkspace = await deepLinkPage.evaluate(`(async () => {
        const sessionResponse = await fetch("/api/session");
        const projectsResponse = await fetch("/api/projects");
        const projects = await projectsResponse.json();
        const project = (projects.projects || []).find((item) => item.project_id === ${JSON.stringify(PROJECT_ID)});
        return {
          pathname: location.pathname,
          view: new URLSearchParams(location.search).get("view"),
          requested_project: new URLSearchParams(location.search).get("project"),
          project_found_in_session_list: Boolean(project),
          project_name: project?.name ?? null,
          visual_demo_visible: Boolean(document.querySelector("[data-visual-demo]")),
          live_grid_visible: Boolean(document.querySelector("#cp-activity-grid")),
          activity_rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
          gantt_rows: document.querySelectorAll("#cp-gantt [data-gantt-activity-id]").length,
          wbs_bands: document.querySelectorAll("#cp-gantt .cp-gantt-group-row").length,
          session_authenticated: sessionResponse.status === 200,
        };
      })()`, { awaitPromise: true });
      assert(
        deepLinkWorkspace.view === "live" &&
          deepLinkWorkspace.requested_project === PROJECT_ID &&
          deepLinkWorkspace.project_found_in_session_list &&
          !deepLinkWorkspace.visual_demo_visible &&
          deepLinkWorkspace.live_grid_visible &&
          deepLinkWorkspace.activity_rows === 14 &&
          deepLinkWorkspace.gantt_rows === 14 &&
          deepLinkWorkspace.session_authenticated,
        "the first post-login project link must open the one data-backed workspace: " +
          JSON.stringify(deepLinkWorkspace),
      );
      record("first-visit project deep link opens the canonical authenticated workspace", deepLinkWorkspace);

      // Legacy visual URLs must resolve to the same live shell; they may not
      // mount or expose a second workspace application.
      await deepLinkPage.navigate(
        `${baseUrl}/app?project=${PROJECT_ID}&view=visual`,
        ".cp-workspace",
        "legacy visual URL resolves to canonical workspace",
      );
      const legacyRoute = await deepLinkPage.evaluate(`(() => ({
        view: new URLSearchParams(location.search).get("view"),
        visualDemo: Boolean(document.querySelector("[data-visual-demo]")),
        liveGrid: Boolean(document.querySelector("#cp-activity-grid")),
      }))()`);
      assert(
        legacyRoute.view === "live" && !legacyRoute.visualDemo && legacyRoute.liveGrid,
        "legacy visual URLs must canonicalize to the single live workspace: " + JSON.stringify(legacyRoute),
      );
      record("legacy visual URL is canonicalized without mounting another shell", legacyRoute);

      await deepLinkPage.setSelect('select[data-workspace-language]', "fa");
      await deepLinkPage.waitFor(
        `document.documentElement.lang === "fa" && document.documentElement.dir === "rtl"`,
        "authenticated workspace language switches to Persian",
      );
      await deepLinkPage.navigate(
        `${baseUrl}/app?project=${PROJECT_ID}&view=live`,
        ".cp-workspace",
        "authenticated workspace reload with saved language",
      );
      const savedLanguage = await deepLinkPage.evaluate(`(() => ({
        lang: document.documentElement.lang,
        dir: document.documentElement.dir,
        selected: document.querySelector("select[data-workspace-language]")?.value ?? null,
      }))()`);
      assert(
        savedLanguage.lang === "fa" && savedLanguage.dir === "rtl" && savedLanguage.selected === "fa",
        "authenticated workspace language must persist across refresh: " + JSON.stringify(savedLanguage),
      );
      record("authenticated workspace language preference persists across refresh", savedLanguage);
      await deepLinkPage.setSelect('select[data-workspace-language]', "en");

      await deepLinkPage.click("#cubi-preview-banner button");
      await deepLinkPage.waitFor(`location.pathname === "/login"`, "sign out returns to sign-in");
      const liveSignOutSession = await deepLinkPage.evaluate(
        `fetch("/api/session").then((response) => response.status)`,
        { awaitPromise: true },
      );
      assert(
        liveSignOutSession === 401,
        `authenticated workspace sign-out must revoke the session and return Home, got HTTP ${liveSignOutSession}`,
      );
      record("authenticated workspace sign out revokes the session and returns home", {
        pathname: "/",
        session_status: liveSignOutSession,
      });
    } finally {
      if (deepLinkPage) deepLinkPage.cdp.close();
      await deepLinkChrome.stop();
      await removeChromeProfile(deepLinkChrome.userDataDir);
    }

    // Run the AI Workbench journey in its own browser profile so its locale
    // preference cannot leak into the Engineering workspace journey.
    const workbenchChrome = await launchChrome();
    let workbenchPage;
    try {
      workbenchPage = new Page(workbenchChrome.cdp);
      await workbenchPage.initialize();
      await workbenchPage.cdp.send("Emulation.setDeviceMetricsOverride", {
        width: 1440,
        height: 900,
        deviceScaleFactor: 1,
        mobile: false,
      });
      await runAiWorkbenchJourney(workbenchPage, baseUrl);
      await workbenchPage.screenshot("ai-workbench-en.png");
    } finally {
      if (workbenchPage) workbenchPage.cdp.close();
      await workbenchChrome.stop();
      await removeChromeProfile(workbenchChrome.userDataDir);
    }

    // The Enterprise environment has its own document, its own session gate and
    // its own stores; this profile must not share storage with Engineering.
    const enterpriseChrome = await launchChrome();
    let enterprisePage;
    try {
      enterprisePage = new Page(enterpriseChrome.cdp);
      await enterprisePage.initialize();
      await enterprisePage.cdp.send("Emulation.setDeviceMetricsOverride", {
        width: 1440,
        height: 900,
        deviceScaleFactor: 1,
        mobile: false,
      });
      await runEnterpriseJourney(enterprisePage, baseUrl);
    } finally {
      if (enterprisePage) enterprisePage.cdp.close();
      await enterpriseChrome.stop();
      await removeChromeProfile(enterpriseChrome.userDataDir);
    }

    // Stage 2: the identity Enterprise environment is witnessed in its own profile,
    // because its live model caches per document load and must not inherit any state
    // from the product Enterprise journey above.
    const identityChrome = await launchChrome();
    let identityPage;
    try {
      identityPage = new Page(identityChrome.cdp);
      await identityPage.initialize();
      await identityPage.cdp.send("Emulation.setDeviceMetricsOverride", {
        width: 1440,
        height: 900,
        deviceScaleFactor: 1,
        mobile: false,
      });
      await runIdentityEnterpriseJourney(identityPage, baseUrl);
      // The scenario leg runs in the same profile on purpose: it must not need a fresh
      // session, and the project register it compares against is the one this session holds.
      await runIdentityScenarioJourney(identityPage, baseUrl);
      // Stage 3 adds Reports to the same profile for the same reason: the bound document is
      // witnessed against the register and session this profile already has.
      await runIdentityReportsJourney(identityPage, baseUrl);
      // Stage 4 closes the family in that same profile: the assistant is witnessed against the
      // session, the register and the AI configuration this build already states.
      await runIdentityAssistantJourney(identityPage, baseUrl);
      // Stage 5 binds the landing screen itself in the same profile: the four reads it prints
      // are witnessed against the register, the selection and the session this profile already has.
      await runIdentityWorkbenchJourney(identityPage, baseUrl);
      // Stage 5b is last in the profile because it is the family's only write: the read-only legs
      // above must be witnessed against the selection they find, and this leg hands that selection
      // back before the profile closes.
      await runIdentityPortfolioGroupJourney(identityPage, baseUrl);
    } finally {
      if (identityPage) identityPage.cdp.close();
      await identityChrome.stop();
      await removeChromeProfile(identityChrome.userDataDir);
    }

    // CUBI-ARCH-ROLE-001 §8 removes the second (Enterprise) role model, so an
    // Engineering planner needs no separate Enterprise entitlement and does read
    // the Enterprise reporting area. What must survive is the real gate: a visitor
    // with no session never reaches it. Both halves are witnessed here.
    const denialChrome = await launchChrome();
    let denialPage;
    try {
      denialPage = new Page(denialChrome.cdp);
      await denialPage.initialize();
      await denialPage.navigate(`${baseUrl}/login`, 'form[action="/preview/login"]', "planner sign-in for the unified Enterprise read");
      await denialPage.click('button[name="role"][value="planner"]');
      await denialPage.waitFor(`location.pathname === "/workbench/"`, "planner lands on the Personal Workbench", 30000);
      await denialPage.waitForSelector(".cp-wb-card-enterprise", "Personal Workbench cards after planner sign-in");
      const plannerCard = await denialPage.evaluate(`(() => ({
        open: document.querySelector(".cp-wb-card-enterprise a.cp-wb-button")?.getAttribute("href") ?? null,
        restricted: Boolean(document.querySelector(".cp-wb-card-enterprise .cp-wb-restricted")),
      }))()`);
      assert(
        (plannerCard.open ?? "").startsWith("/cubi/enterprise/dashboard"),
        "an Engineering planner must receive the Enterprise reporting open control, not a hidden card: " +
          plannerCard.open,
      );
      assert(
        plannerCard.restricted === false,
        "a planner must not be shown a missing-entitlement note now that Enterprise has no role model of its own",
      );
      await denialPage.cdp.send("Page.navigate", { url: `${baseUrl}/cubi/enterprise/dashboard` });
      await denialPage.waitFor(
        `location.pathname.startsWith("/cubi/enterprise")`,
        "the Enterprise gate admits an Engineering role with no separate grant",
        30000,
      );
      record("Enterprise admission answers from the unified Engineering role model", {
        path: await denialPage.evaluate("location.pathname"),
      });
      await denialPage.cdp.send("Network.clearBrowserCookies");
      await denialPage.cdp.send("Page.navigate", { url: `${baseUrl}/cubi/enterprise/dashboard` });
      await denialPage.waitFor(`location.pathname === "/login"`, "an anonymous visitor is sent to sign-in", 30000);
      record("dropping the Enterprise role model does not drop the Enterprise gate", {
        path: await denialPage.evaluate("location.pathname"),
      });
    } finally {
      if (denialPage) denialPage.cdp.close();
      await denialChrome.stop();
      await removeChromeProfile(denialChrome.userDataDir);
    }

    await page.navigate(
      `${baseUrl}/preview/login`,
      'form[action="/preview/login"]',
      "login page",
    );
    const personaRoles = await page.evaluate(
      `Array.from(document.querySelectorAll('form[action="/preview/login"] button[name="role"]')).map((button) => button.value).sort()`,
    );
    const expectedPersonaRoles = [
      "admin",
      "enterprise",
      "free",
      "newcomer",
      "planner",
      "viewer",
    ];
    assert(
      JSON.stringify(personaRoles) === JSON.stringify(expectedPersonaRoles),
      "the login page must offer exactly the demo personas " +
        JSON.stringify(expectedPersonaRoles) +
        ", got " +
        JSON.stringify(personaRoles),
    );
    const personaCount = personaRoles.length;
    assert(
      (await page.text(".eyebrow"))?.includes("local full-stack preview"),
      "login page must declare local preview",
    );
    await page.screenshot("01-login.png");
    record("demo login exposes fixture-only personas including a real first-run account", {
      personas: personaCount,
    });

    await page.click('button[name="role"][value="planner"]');
    await page.waitFor(`location.pathname === "/workbench/"`, "planner redirect to /workbench");
    // The canonical /app route is now always the authenticated workspace.
    // The project picker is the first step when no project is in the URL.
    await page.navigate(
      `${baseUrl}/app?view=live`,
      ".cp-project-selection",
      "planner project selection in live workspace",
    );
    const projectButtons = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("button[data-project-id]")).map((button) => ({
        id: button.dataset.projectId,
        name: button.textContent.trim(),
      }))
    )()`);
    assert(
      projectButtons.length === SEEDED_PROJECT_IDS.length,
      `every seeded project must be selectable, got ${JSON.stringify(projectButtons.map((item) => item.id))}`,
    );
    const projectIds = projectButtons.map((item) => item.id).sort();
    assert(
      SEEDED_PROJECT_IDS.every((projectId) => projectIds.includes(projectId)),
      "every fixture and reference project must be listed",
    );
    assert(
      (await page.text("#cubi-preview-banner"))?.includes("LOCAL PREVIEW"),
      "preview banner must be visible on the workspace shell",
    );
    await page.screenshot("02-project-selection.png");
    record("planner session lists the two persisted fixture projects", {
      projects: projectButtons,
    });

    // The workspace language is a real preference and the root document must
    // declare it. A CI runner and a developer machine can have different OS
    // locales, so this run picks English explicitly and proves the switch
    // re-renders the same first step instead of dropping the selection.
    const languageBeforeSwitch = await page.evaluate(`(() => ({
      lang: document.documentElement.lang,
      dir: document.documentElement.dir,
      next: document.querySelector("[data-bootstrap-language]")?.dataset.bootstrapLanguage ?? null,
      options: document.querySelectorAll("button[data-project-id]").length,
    }))()`);
    assert(
      languageBeforeSwitch.options === projectButtons.length,
      "the selection step must still be rendered before the language switch",
    );
    const switchWorkspaceLanguage = async (target) => {
      await page.setSelect("[data-bootstrap-language]", target);
      await page.waitFor(
        `document.documentElement.lang === "${target}" &&
         document.documentElement.dir === "${target === "fa" ? "rtl" : "ltr"}"`,
        `${target} project-selection page`,
      );
      const probe = await page.evaluate(`(() => ({
        lang: document.documentElement.lang,
        dir: document.documentElement.dir,
        options: document.querySelectorAll("button[data-project-id]").length,
        stored: (() => { try { return localStorage.getItem("cubi:workspace-locale"); } catch { return null; } })(),
      }))()`);
      assert(
        probe.lang === target &&
          probe.dir === (target === "fa" ? "rtl" : "ltr") &&
          probe.options === projectButtons.length &&
          probe.stored === target,
        `switching to ${target} must keep the project-selection step and persist the choice: ` +
          JSON.stringify(probe),
      );
      return probe;
    };
    // Exercise both directions so the check does not depend on the runner locale,
    // and finish on English so the rest of the scenario is deterministic.
    if (languageBeforeSwitch.lang !== "en") await switchWorkspaceLanguage("en");
    const switchedToPersian = await switchWorkspaceLanguage("fa");
    const languageAfterSwitch = await switchWorkspaceLanguage("en");
    record("workspace language switch keeps the first step and persists the choice", {
      before: languageBeforeSwitch,
      persian: switchedToPersian,
      after: languageAfterSwitch,
    });

    // The authenticated workspace owns its assistant entry in the tool rail.
    // The public floating launcher deliberately does not mount on /app, so a
    // second panel must not appear over the project picker or the grid.
    const workspaceAssistantState = await page.evaluate(`(() => ({
      floatingLauncher: document.querySelectorAll("#cubi-global-assistant, #cubi-assistant-launcher").length,
      floatingPanel: document.querySelectorAll("#cubi-assistant-popover").length,
      chatPanelsBeforeProject: document.querySelectorAll("#cp-ai-assistant-chat").length,
    }))()`);
    assert(
      workspaceAssistantState.floatingLauncher === 0 &&
        workspaceAssistantState.floatingPanel === 0 &&
        workspaceAssistantState.chatPanelsBeforeProject === 0,
      "the workspace route must not mount the public floating assistant: " +
        JSON.stringify(workspaceAssistantState),
    );
    record("the workspace route keeps one assistant entry instead of mounting the public floating launcher", workspaceAssistantState);

    await page.click(`button[data-project-id="${PROJECT_ID}"]`);
    await page.waitForSelector(".cp-workspace", "workspace shell");
    await page.waitForSelector('[data-tool-rail="right"] [data-tool-command-id="action.assistant"]', "workspace assistant rail command");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 14`,
      "fourteen persisted activity rows",
    );
    await page.waitFor(
      `document.querySelectorAll("#cp-gantt [data-gantt-activity-id]").length === 14`,
      "fourteen Gantt activity rows",
    );
    await page.waitForSelector("#cp-ai-assistant-chat .cp-ai-chat-avatar", "assistant chat avatar");
    await page.waitForSelector("#cp-ai-action-panel .cp-ai-action-avatar", "assistant action panel avatar");
    await page.waitFor(
      `(() => {
        const images = [
          document.querySelector("#cp-ai-assistant-chat .cp-ai-chat-avatar"),
          document.querySelector("#cp-ai-action-panel .cp-ai-action-avatar"),
        ];
        return images.every((image) =>
          image && image.complete && image.naturalWidth > 0 &&
          image.getAttribute("src")?.endsWith("/cubi-assistant-avatar.svg")
        );
      })()`,
      "workspace assistant avatars load from the shared asset",
    );
    const workspaceAvatarState = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("#cp-ai-assistant-chat .cp-ai-chat-avatar, #cp-ai-action-panel .cp-ai-action-avatar"))
        .map((image) => ({
          src: image.getAttribute("src"),
          loaded: image.complete && image.naturalWidth > 0,
        }))
    )()`);
    assert(
      workspaceAvatarState.length === 2 && workspaceAvatarState.every((avatar) => avatar.loaded),
      `workspace chat and action avatars must both load: ${JSON.stringify(workspaceAvatarState)}`,
    );
    record("authenticated workspace renders loaded chat and action-panel assistant avatars", {
      avatars: workspaceAvatarState,
    });

    // Presentation, layout history and assistant proposals can each finish in a
    // background render after the first row paint. Let those settle before
    // stamping the routed chat node; otherwise the stamp can be lost to a render
    // that was already in flight, which is not what this assertion is about.
    await new Promise((resolve) => setTimeout(resolve, 800));

    // Inside the workspace the tool rail owns the assistant entry. It must
    // toggle the one real chat panel and never mount the public floating guide.
    const workspaceAssistantPanel = await page.evaluate(`(() => {
      const button = document.querySelector('[data-tool-rail="right"] [data-tool-command-id="action.assistant"]');
      const chat = document.querySelector("#cp-ai-assistant-chat");
      if (!button || !chat) return { found: false };
      const before = {
        found: true,
        floatingLauncher: document.querySelectorAll("#cubi-global-assistant, #cubi-assistant-launcher").length,
        floatingPanel: document.querySelectorAll("#cubi-assistant-popover").length,
        chatSingle: document.querySelectorAll("#cp-ai-assistant-chat").length,
        startedClosed: chat.open === false,
      };
      button.click();
      const opened = chat.open === true && button.getAttribute("aria-expanded") === "true";
      button.click();
      const closed = chat.open === false && button.getAttribute("aria-expanded") === "false";
      return { ...before, opened, closed, actionLabel: button.getAttribute("aria-label") };
    })()`);
    assert(
      workspaceAssistantPanel.found &&
        workspaceAssistantPanel.floatingLauncher === 0 &&
        workspaceAssistantPanel.floatingPanel === 0 &&
        workspaceAssistantPanel.chatSingle === 1 &&
        workspaceAssistantPanel.startedClosed &&
        workspaceAssistantPanel.opened &&
        workspaceAssistantPanel.closed,
      "workspace assistant entry must toggle the single in-workspace panel: " +
        JSON.stringify(workspaceAssistantPanel),
    );
    await page.screenshot("03-workspace-assistant-panel.png");
    record("workspace assistant rail command toggles the single real chat panel", workspaceAssistantPanel);

    const projectHeader = await page.evaluate(`(() => {
      const header = document.querySelector(".cp-project");
      return {
        label: header?.textContent?.trim() ?? "",
        project_id: header?.getAttribute("data-project-id") ?? null,
        title: header?.getAttribute("title") ?? null,
      };
    })()`);
    const projectHeaderRecord = await page.evaluate(
      `fetch("/api/projects/${PROJECT_ID}").then((response) => response.ok ? response.json() : Promise.reject(new Error("PROJECT_READ_" + response.status)))`,
      { awaitPromise: true },
    );
    assert(
      projectHeader.project_id === PROJECT_ID &&
        projectHeader.title === PROJECT_ID &&
        projectHeader.label === projectHeaderRecord?.project?.name,
      "workspace must identify the selected project by its authoritative name while keeping its id: " +
        JSON.stringify({ header: projectHeader, name: projectHeaderRecord?.project?.name ?? null }),
    );
    assert(
      (await page.text(".cp-revision"))?.includes(`R${PROJECT_REVISION}`),
      "workspace identifies the persisted project revision",
    );
    const menuCount = await page.count("[data-nav-flyout] button[data-menu]");
    assert(menuCount === 21, "all 21 workspace menus must render");
    const menuLabels = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("[data-nav-flyout] button[data-menu]")).map((button) => button.textContent.trim())
    )()`);
    assert(
      menuLabels.includes("Schedule") && menuLabels.includes("Resources"),
      "main menu labels must be bilingual-ready English defaults",
    );
    assert(
      (await page.text(".cp-navigation-surface strong")) === "Schedule",
      "schedule is the initial workspace surface",
    );
    assert(
      (await page.text(".cp-navigation-surface [data-surface-status]")) === "Implemented",
      "schedule surface status must be honest",
    );
    const scheduleSubmenus = await page.count(".cp-navigation-surface a.cp-submenu-item");
    assert(scheduleSubmenus === 13, "thirteen schedule submenu anchors expected");
    const chromeStructure = await page.evaluate(`(() => {
      const desktop = document.querySelector(".cp-desktop");
      const visible = (element) => Boolean(element && getComputedStyle(element).display !== "none");
      const order = Array.from(desktop?.children ?? []).map((element) =>
        element.classList.contains("cp-titlebar") ? "titlebar" :
        element.classList.contains("cp-menubar") ? "menu" :
        element.classList.contains("cp-toolbar") ? "toolbar" :
        element.classList.contains("cp-window-tabs") ? "tabs" : "other"
      );
      return {
        order,
        menuCount: Array.from(document.querySelectorAll(".cp-menubar")).filter(visible).length,
        toolbarCount: Array.from(document.querySelectorAll(".cp-toolbar")).filter(visible).length,
        tabsCount: Array.from(document.querySelectorAll(".cp-window-tabs")).filter(visible).length,
        groupedToolbarCount: document.querySelectorAll(".cubi-toolbar").length,
        layoutbarCount: document.querySelectorAll(".cp-layoutbar").length,
        barsButton: Boolean(document.querySelector('[data-toolbar-command="toolbar.bars"]')),
        fontRowButton: Boolean(document.querySelector('[data-toolbar-command="toolbar.font-row"]')),
        commandStripCount: document.querySelectorAll(".cp-context-command-bar, .cp-p6-activity-header").length,
      };
    })()`);
    const titleIndex = chromeStructure.order.indexOf("titlebar");
    const menuIndex = chromeStructure.order.indexOf("menu");
    const toolbarIndex = chromeStructure.order.indexOf("toolbar");
    const tabsIndex = chromeStructure.order.indexOf("tabs");
    assert(
      chromeStructure.menuCount === 1 && chromeStructure.toolbarCount === 1 && chromeStructure.tabsCount === 1 &&
        chromeStructure.groupedToolbarCount === 0 && chromeStructure.layoutbarCount === 0 &&
        titleIndex >= 0 && titleIndex < menuIndex && menuIndex < toolbarIndex && toolbarIndex < tabsIndex &&
        chromeStructure.barsButton && chromeStructure.fontRowButton && chromeStructure.commandStripCount === 0,
      "workspace chrome must render one title/menu/icon-toolbar/tab sequence with promoted layout commands: " +
        JSON.stringify(chromeStructure),
    );

    await page.evaluate(`(() => {
      const trigger = document.querySelector('.cp-menubar-trigger[data-desktop-menu="view"]');
      trigger?.click();
    })()`);
    await page.click('[data-desktop-command="dialog.timescale"]');
    await page.waitFor(
      'document.querySelector(\'dialog[data-desktop-dialog="timescale"]\')?.open === true',
      "View menu Timescale command opens the real dialog",
    );
    await page.click('dialog[data-desktop-dialog="timescale"] [data-dialog-cancel]');
    await page.click('[data-toolbar-command="toolbar.bars"]');
    await page.waitFor(
      'document.querySelector(\'dialog[data-desktop-dialog="bars"]\')?.open === true',
      "primary toolbar Bars command opens the real dialog",
    );
    await page.click('dialog[data-desktop-dialog="bars"] [data-dialog-cancel]');
    await page.click('[data-toolbar-command="toolbar.font-row"]');
    await page.waitFor(
      'document.querySelector(\'dialog[data-desktop-dialog="font-row"]\')?.open === true',
      "primary toolbar Font and Row command opens the real dialog",
    );
    await page.click('dialog[data-desktop-dialog="font-row"] [data-dialog-cancel]');
    record("single desktop chrome sequence and promoted layout commands work", chromeStructure);

    // Thresholds: the full create -> reload -> edit -> stale revision -> monitor
    // -> delete cycle against the real runtime, with no mocked transport.
    await page.click('[data-toolbar-command="toolbar.thresholds-window"]');
    await page.waitForSelector(
      '[data-thresholds-page] [data-threshold-action="new"]',
      "thresholds window with its register commands",
    );
    const thresholdId = "TH-E2E-UI-1";
    const thresholdUpper = "2000";
    await page.click('[data-threshold-action="new"]');
    await page.waitForSelector("form[data-threshold-form]", "threshold create form");
    await page.evaluate(`(() => {
      const form = document.querySelector("form[data-threshold-form]");
      const set = (name, value) => {
        const field = form.querySelector('[name="' + name + '"]');
        if (!field) throw new Error("missing field " + name);
        field.value = value;
        field.dispatchEvent(new Event("input", { bubbles: true }));
      };
      set("threshold-id", "${thresholdId}");
      set("threshold-name", "E2E expense ceiling");
      set("threshold-upper", "1000");
      set("threshold-warning", "10");
      set("threshold-issue", "50");
      set("threshold-manager", "E2E Planner");
      form.requestSubmit();
      return true;
    })()`);
    await page.waitForSelector(`[data-threshold-id="${thresholdId}"]`, "stored threshold row", 30000);
    const thresholdCreated = await page.evaluate(`(() => ({
      notice: document.querySelector("[data-threshold-notice]")?.textContent ?? "",
      row: document.querySelector('[data-threshold-id="${thresholdId}"]')?.textContent?.replace(/\\s+/g, " ").trim() ?? "",
      revision: Array.from(document.querySelectorAll(".cp-register-details input[readonly]")).at(-1)?.value ?? null,
    }))()`);
    assert(/saved/i.test(thresholdCreated.notice), "the create must confirm the stored threshold: " + thresholdCreated.notice);
    assert(thresholdCreated.row.includes("E2E expense ceiling"), "the register must read the stored threshold back: " + thresholdCreated.row);

    // A full document reload must read the same persisted row.
    await page.navigate(
      `${baseUrl}/app?project=${PROJECT_ID}&view=live`,
      ".cp-workspace",
      "reload the workspace before re-reading thresholds",
    );
    await page.click('[data-toolbar-command="toolbar.thresholds-window"]');
    await page.waitForSelector(`[data-threshold-id="${thresholdId}"]`, "threshold persisted across a full document reload", 30000);
    const thresholdReloaded = await page.evaluate(`(() => {
      const row = document.querySelector('[data-threshold-id="${thresholdId}"]');
      row?.click();
      return { row: row?.textContent?.replace(/\\s+/g, " ").trim() ?? "" };
    })()`);
    assert(thresholdReloaded.row.includes("E2E expense ceiling"), "the reloaded register must show the stored threshold");
    await page.waitFor(
      `Array.from(document.querySelectorAll(".cp-register-details input[readonly]")).at(-1)?.value === "1"`,
      "reloaded threshold revision 1",
      15000,
    );

    // Edit with expected_revision and verify the new revision is read back.
    await page.click(`[data-threshold-edit="${thresholdId}"]`);
    await page.waitForSelector("form[data-threshold-form]", "threshold edit form");
    await page.evaluate(`(() => {
      const form = document.querySelector("form[data-threshold-form]");
      const field = form.querySelector('[name="threshold-upper"]');
      field.value = "${thresholdUpper}";
      field.dispatchEvent(new Event("input", { bubbles: true }));
      form.requestSubmit();
      return true;
    })()`);
    await page.waitFor(
      `Array.from(document.querySelectorAll(".cp-register-details input[readonly]")).at(-1)?.value === "2"`,
      "threshold revision 2 after the guarded edit",
      30000,
    );
    const staleRevision = await page.evaluate(
      `(async () => {
        const response = await fetch("/api/projects/${PROJECT_ID}/thresholds/${thresholdId}", {
          method: "PATCH",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({
            threshold_id: "${thresholdId}",
            name: "Stale overwrite attempt",
            monitoring_subject: "cost",
            parameter: "expense_actual_total",
            currency: "USD",
            lower_threshold: null,
            upper_threshold: "1",
            warning_level: "1",
            issue_level: "2",
            responsible_manager: "E2E Planner",
            status: "active",
            expected_revision: 1,
          }),
        });
        const payload = await response.json();
        const read = await fetch("/api/projects/${PROJECT_ID}/thresholds/${thresholdId}").then((item) => item.json());
        return {
          status: response.status,
          code: payload.code ?? null,
          revision: read.revision,
          upper: read.upper_threshold,
          name: read.name,
        };
      })()`,
      { awaitPromise: true },
    );
    assert(
      staleRevision.status === 409 && staleRevision.code === "THRESHOLD_REVISION_CONFLICT",
      "a stale expected_revision must be rejected: " + JSON.stringify(staleRevision),
    );
    assert(
      staleRevision.revision === 2 && staleRevision.upper === thresholdUpper && staleRevision.name === "E2E expense ceiling",
      "the rejected edit must leave the stored definition untouched: " + JSON.stringify(staleRevision),
    );

    // Monitoring reads the authoritative expense total (zero expenses) and
    // appends one immutable run; the audit trail lists both transitions.
    await page.click('[data-threshold-monitor]');
    await page.waitForSelector("[data-threshold-notice]", "monitoring confirmation", 30000);
    await page.waitFor(
      `document.querySelector(".cp-threshold-runs")?.textContent?.includes("Normal") === true`,
      "monitoring run rendered from the server",
      30000,
    );
    const thresholdEvidence = await page.evaluate(`(() => ({
      notice: document.querySelector("[data-threshold-notice]")?.textContent ?? "",
      runs: document.querySelectorAll(".cp-threshold-runs tbody tr").length,
      history: document.querySelector(".cp-threshold-history")?.textContent ?? "",
      revision: Array.from(document.querySelectorAll(".cp-register-details input[readonly]")).at(-1)?.value ?? null,
    }))()`);
    assert(/Monitoring recorded/i.test(thresholdEvidence.notice), "monitoring must confirm the run: " + thresholdEvidence.notice);
    assert(thresholdEvidence.runs === 1, "one monitoring run must be listed: " + thresholdEvidence.runs);
    assert(/created/i.test(thresholdEvidence.history) && /updated/i.test(thresholdEvidence.history), "the audit history must list create and update: " + thresholdEvidence.history);
    assert(thresholdEvidence.revision === "2", "the detail panel must keep the current revision");
    await page.screenshot("04a-workspace-thresholds.png");
    record("threshold create, reload, guarded edit, stale rejection, monitoring and audit run end to end", {
      threshold_id: thresholdId,
      revision: thresholdEvidence.revision,
      runs: thresholdEvidence.runs,
      stale: staleRevision,
    });

    await page.click(`[data-threshold-delete="${thresholdId}"]`);
    await page.waitFor(
      `Boolean(document.querySelector('[data-threshold-id="${thresholdId}"]')) === false`,
      "threshold removed from the register after delete",
      30000,
    );
    await page.navigate(
      `${baseUrl}/app?project=${PROJECT_ID}&view=live`,
      ".cp-workspace",
      "reload after threshold delete",
    );
    await page.click('[data-toolbar-command="toolbar.thresholds-window"]');
    await page.waitForSelector('[data-thresholds-page] [data-threshold-action="new"]', "thresholds window after delete", 30000);
    await page.waitFor(
      `Boolean(document.querySelector('[data-threshold-id="${thresholdId}"]')) === false`,
      "deleted threshold stays deleted after a full reload",
      15000,
    );
    await page.waitFor(
      `document.querySelector("[data-thresholds-page]")?.textContent?.includes("No thresholds are stored") === true`,
      "empty threshold register after the reload",
      15000,
    );
    const thresholdAfterDelete = await page.evaluate(`(() => ({
      rows: document.querySelectorAll("[data-threshold-row]").length,
      text: document.querySelector(".cp-register-table")?.textContent ?? document.querySelector("[data-thresholds-page]")?.textContent ?? "",
    }))()`);
    assert(thresholdAfterDelete.rows === 0 && /No thresholds are stored/i.test(thresholdAfterDelete.text.replace(/\s+/g, " ")), "the register must report its honest empty state: " + JSON.stringify(thresholdAfterDelete));
    record("threshold delete survives a full reload and leaves the register empty", thresholdAfterDelete);

    // Return to Activities so later chrome assertions read the schedule window.
    await page.evaluate(`(() => {
      const rail = document.querySelector('[data-rail-action="activities"]');
      if (rail) { rail.click(); return "rail"; }
      const nav = document.querySelector('[data-nav-flyout] button[data-menu="schedule"]');
      if (nav) { nav.click(); return "nav"; }
      throw new Error("no route back to Activities");
    })()`);
    await page.waitForSelector("#cp-activity-grid", "Activities restored after the threshold journey", 30000);

    const headerLabels = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column")).map((th) => th.textContent.replace("ƒx", "").trim())
    )()`);
    assert(
      JSON.stringify(headerLabels) ===
        JSON.stringify([
          "Activity ID",
          "Activity Name",
          "Original Duration",
          "Remaining Duration",
          "Schedule % Complete",
          "Start",
          "Finish",
          "Total Float",
        ]),
      "the visible persisted columns must be the canonical reference set ending at Total Float: " +
        JSON.stringify(headerLabels),
    );
    const predecessorsHeader = await page.text("#cp-activity-grid thead th.cp-logic-column");
    assert(predecessorsHeader === "Predecessors", "the persisted logic column must be labelled: " + predecessorsHeader);
    assert(
      headerLabels[0] === "Activity ID" && headerLabels[1] === "Activity Name",
      "authoritative Activity ID/Name columns must lead the grid",
    );
    const criticalBars = await page.count(".cp-gantt-bar.is-critical");
    assert(criticalBars >= 1, "Shared Core critical path must reach the Gantt");
    const ganttAria = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll(".cp-gantt-row[data-gantt-activity-id]")).slice(0, 3).map((row) => ({
        id: row.dataset.ganttActivityId,
        label: row.getAttribute("aria-label"),
      }))
    )()`);
    assert(
      ganttAria.every((row) => row.id && row.label?.startsWith(row.id)),
      "Gantt rows must expose real activity identities",
    );
    await page.screenshot("03-workspace-desktop.png");
    record("real workspace renders persisted rows, columns and Gantt facts", {
      menu_count: menuCount,
      visible_columns: headerLabels,
      grid_rows: 14,
      gantt_rows: 14,
      critical_bars: criticalBars,
      schedule_submenus: scheduleSubmenus,
    });

    await page.click('#cp-activity-grid tbody tr[data-activity-id="A130"]');
    await page.waitFor(
      `document.querySelector("#cp-details .cp-detail-selected")?.textContent.trim() === "A130"`,
      "A130 selection details",
    );
    assert(
      (await page.evaluate(
        `document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A130"]').getAttribute("aria-selected")`,
      )) === "true",
      "grid row selection must be exposed",
    );
    await page.click('.cp-gantt-row[data-gantt-activity-id="A130"]');
    await page.waitFor(
      `document.querySelector('.cp-gantt-row[data-gantt-activity-id="A130"]').getAttribute("aria-pressed") === "true"`,
      "Gantt row selection",
    );
    assert(
      (await page.text("#cp-details .cp-detail-selected")) === "A130",
      "table and Gantt must share activity selection",
    );
    record("grid and Gantt share real activity selection", { activity: "A130" });

    const isoTooltip = await page.evaluate(
      `document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A130"] td[data-column-id="activity.early_start"]')?.textContent.trim()`,
    );
    assert(
      /^\d{4}-\d{2}-\d{2}$/.test(isoTooltip ?? ""),
      `Gregorian display must show the canonical ISO date, got ${isoTooltip}`,
    );
    await page.click('[data-calendar-mode="jalali"]');
    await page.waitFor(
      `document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A130"] td[data-column-id="activity.early_start"]')?.textContent.trim() === "۱۴۰۵/۰۷/۱۵"`,
      "Jalali display of the stored early start",
    );
    const jalaliText = await page.evaluate(
      `document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A130"] td[data-column-id="activity.early_start"]')?.textContent.trim()`,
    );
    assert(
      jalaliText === "۱۴۰۵/۰۷/۱۵",
      `Jalali display must convert 2026-10-07 without shifting it, got ${jalaliText}`,
    );
    await page.click('[data-calendar-mode="gregorian"]');
    await page.waitFor(
      `document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A130"] td[data-column-id="activity.early_start"]')?.textContent.trim() === ${JSON.stringify(isoTooltip)}`,
      "Gregorian restoration of the stored early start",
    );
    EVIDENCE.calendar_display = {
      stored_iso: isoTooltip,
      jalali: jalaliText,
      restored_iso: isoTooltip,
      source: "persisted workspace cells rendered in Jalali and Gregorian",
    };
    record("Jalali/Gregorian display toggles without changing stored schedule dates", {
      stored_iso: isoTooltip,
      jalali: jalaliText,
    });

    for (const surface of [
      { menu: "project", label: "Project", status: "Partial", submenus: 3 },
      { menu: "resources", label: "Resources", status: "Partial", submenus: 2 },
      { menu: "control", label: "Control", status: "Partial", submenus: 2 },
      { menu: "schedule", label: "Schedule", status: "Implemented", submenus: 13 },
    ]) {
      await page.click(`[data-menu="${surface.menu}"]`);
      await page.waitFor(
        `document.querySelector(".cp-navigation-surface strong")?.textContent.trim() === ${JSON.stringify(surface.label)}`,
        `${surface.label} navigation surface`,
      );
      const status = await page.text(".cp-navigation-surface [data-surface-status]");
      assert(
        status === surface.status,
        `${surface.label} status must be ${surface.status}, got ${status}`,
      );
      const submenus = await page.count(
        ".cp-navigation-surface a.cp-submenu-item, .cp-navigation-surface span.cp-submenu-item",
      );
      assert(
        submenus === surface.submenus,
        `${surface.label} must expose ${surface.submenus} submenus`,
      );
      const current = await page.evaluate(
        `document.querySelector('[data-menu="${surface.menu}"]').getAttribute("aria-current")`,
      );
      assert(current === "page", `${surface.label} menu must be current`);
    }
    record("menus and submenus expose their real implementation status", {
      surfaces: ["Project", "Resources", "Control", "Schedule"],
    });

    await page.click('[data-menu="resources"]');
    await page.waitFor(
      `document.querySelector(".cp-navigation-surface strong")?.textContent.trim() === "Resources"`,
      "resources surface after menu selection",
    );
    await page.scrollTo("#cp-resource-capacity");
    await page.waitForSelector(
      "[data-capacity-write-form]",
      "capacity write form",
    );
    await page.waitFor(
      `document.querySelectorAll("[data-capacity-profile] tbody tr").length === 2`,
      "seeded effective-dated capacity profile",
    );
    const initialCapacityRows = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("[data-capacity-profile] tbody tr")).map((row) => ({
        from: row.children[0]?.textContent.trim(),
        to: row.children[1]?.textContent.trim(),
        max_units: row.children[2]?.textContent.trim(),
        basis: row.children[3]?.textContent.trim(),
        hours: row.children[4]?.textContent.trim(),
        source: row.children[6]?.textContent.trim(),
        identity: row.children[7]?.textContent.trim(),
      }))
    )()`);
    assert(
      initialCapacityRows.length === 2 &&
        initialCapacityRows[0].max_units === "8" &&
        initialCapacityRows[0].from === "2026-09-21" &&
        initialCapacityRows[1].max_units === "12" &&
        initialCapacityRows[1].to === "Open-ended",
      `seeded capacity profile must be read from the server, got ${JSON.stringify(initialCapacityRows)}`,
    );
    assert(
      initialCapacityRows.every((row) => row.source.startsWith("preview-fixture:")),
      "capacity provenance must come from the server, not the browser",
    );

    await page.setInput("[data-capacity-resolve-resource]", "RPS-CIVIL-CREW");
    await page.setInput("[data-capacity-resolve-period]", "2026-10-16");
    await page.setSelect("[data-capacity-resolve-basis]", "week");
    await page.setInput("[data-capacity-resolve-hours]", "40");
    await page.click("[data-capacity-resolve]");
    await page.waitFor(
      `document.querySelector("[data-capacity-resolve-value]")?.getAttribute("data-capacity-resolve-value") === "60"`,
      "server-resolved weekly capacity before the change",
    );

    await page.setInput("[data-capacity-resource]", "RPS-CIVIL-CREW");
    await page.setInput("[data-capacity-max-units]", "10");
    await page.setSelect("[data-capacity-unit-basis]", "day");
    await page.setInput("[data-capacity-hours]", "8");
    await page.setInput("[data-capacity-from]", "2026-11-01");
    await page.setInput("[data-capacity-to]", "");
    const closeChecked = await page.evaluate(`(() => {
      const element = document.querySelector("[data-capacity-close]");
      if (!element) return false;
      element.checked = true;
      element.dispatchEvent(new Event("change", { bubbles: true }));
      return element.checked;
    })()`);
    assert(closeChecked, "the effective change must request closing the open segment");
    await page.click("[data-capacity-save]");
    await page.waitFor(
      `Boolean(document.querySelector("[data-capacity-write-result] [data-capacity-write-success]"))`,
      "capacity write accepted by the server",
    );
    await page.waitFor(
      `document.querySelectorAll("[data-capacity-profile] tbody tr").length === 3`,
      "three active capacity segments after the effective change",
    );
    const changedCapacityRows = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("[data-capacity-profile] tbody tr")).map((row) => ({
        from: row.children[0]?.textContent.trim(),
        to: row.children[1]?.textContent.trim(),
        max_units: row.children[2]?.textContent.trim(),
        source: row.children[6]?.textContent.trim(),
      }))
    )()`);
    assert(
      changedCapacityRows.length === 3 &&
        changedCapacityRows[0].max_units === "8" &&
        changedCapacityRows[1].max_units === "12" &&
        changedCapacityRows[1].to === "2026-10-31" &&
        changedCapacityRows[2].max_units === "10" &&
        changedCapacityRows[2].from === "2026-11-01" &&
        changedCapacityRows[2].to === "Open-ended" &&
        changedCapacityRows[2].source === "manual-entry:preview-planner",
      `append-only capacity change must close the prior open segment, got ${JSON.stringify(changedCapacityRows)}`,
    );
    const supersededNotice = await page.text("[data-capacity-superseded]");
    assert(
      (supersededNotice ?? "").includes("closed") &&
        (supersededNotice ?? "").includes("retained"),
      `the panel must report the supersession, got ${supersededNotice}`,
    );

    await page.setInput("[data-capacity-resolve-period]", "2026-11-02");
    await page.setSelect("[data-capacity-resolve-basis]", "week");
    await page.setInput("[data-capacity-resolve-hours]", "40");
    await page.click("[data-capacity-resolve]");
    await page.waitFor(
      `document.querySelector("[data-capacity-resolve-value]")?.getAttribute("data-capacity-resolve-value") === "50"`,
      "server-resolved weekly capacity after the change",
    );
    const resolvedCapacityText = await page.text(
      "[data-capacity-resolve-result]",
    );
    assert(
      (resolvedCapacityText ?? "").includes("50") &&
        (resolvedCapacityText ?? "").includes("Week") &&
        (resolvedCapacityText ?? "").includes("manual-entry:preview-planner"),
      `resolved capacity must come from the stored segment, got ${resolvedCapacityText}`,
    );

    await page.setInput("[data-capacity-resolve-period]", "2026-09-01");
    await page.click("[data-capacity-resolve]");
    await page.waitFor(
      `Boolean(document.querySelector("[data-capacity-resolve-result] .cp-capacity-error"))`,
      "out-of-range capacity resolution error",
    );
    const unresolvedCapacityText = await page.text(
      "[data-capacity-resolve-result]",
    );
    assert(
      (unresolvedCapacityText ?? "").includes("No capacity segment is effective") &&
        (unresolvedCapacityText ?? "").includes("CAPACITY_SEGMENT_NOT_EFFECTIVE"),
      `missing-capacity errors must be explicit, got ${unresolvedCapacityText}`,
    );
    assert(
      !/Oracle|Primavera|\bP6\b|https?:\/\//i.test(
        (await page.text("#cp-resource-capacity")) ?? "",
      ),
      "the capacity surface must not expose third-party branding or URLs",
    );
    await page.screenshot("08-capacity-effective-change.png");
    EVIDENCE.capacity = {
      initial_profile: initialCapacityRows,
      changed_profile: changedCapacityRows,
      resolved_before_change: "60",
      resolved_after_change: "50",
      out_of_range_error: "CAPACITY_SEGMENT_NOT_EFFECTIVE",
      supersession_reported: supersededNotice,
    };
    record(
      "effective-dated capacity is edited, closed append-only and resolved by the server",
      {
        initial_segments: initialCapacityRows.map((row) => row.max_units),
        changed_segments: changedCapacityRows.map((row) => row.max_units),
        resolved_week: "50",
      },
    );

    // Capacity is tested in the Resources window. Return to the Activities
    // surface before checking header geometry or dragging its column handles;
    // inactive workspace windows remain mounted but have zero layout bounds.
    await page.click('[data-menu="schedule"]');
    await page.waitFor(
      `document.querySelector(".cp-navigation-surface strong")?.textContent.trim() === "Schedule"`,
      "schedule surface before resize tests",
    );
    await page.waitFor(
      `(() => {
        const grid = document.querySelector("#cp-activity-grid");
        const rect = grid?.getBoundingClientRect();
        return Boolean(grid && !grid.hidden && rect && rect.width > 0 && rect.height > 0 &&
          getComputedStyle(grid).display !== "none");
      })()`,
      "visible Activities grid before resize tests",
    );
    await page.waitForSelector("[data-schedule-settings-form]", "schedule settings form");
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "grid after menu renders");
    const initialHeaders = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column")).map((th) => th.textContent.replace("ƒx", "").trim())
    )()`);
    assert(initialHeaders.length === 8, "initial visible column count before layout edits");
    const hiddenTarget = await page.evaluate(`(() => {
      const button = document.querySelector('[data-p6-field-visibility]:not([data-p6-field-visible])');
      return button ? button.dataset.p6FieldVisibility : null;
    })()`);
    const addTarget = await page.evaluate(`(() => {
      const button = document.querySelector('[data-p6-field-visibility][data-p6-field-visible="true"]');
      return button ? button.dataset.p6FieldVisibility : null;
    })()`);
    assert(hiddenTarget, "a visible column must be available for hiding");
    assert(addTarget, "a hidden layout field must be available for remove/add");
    const hiddenLabel = await page.evaluate(
      `document.querySelector('[data-p6-field-rename="${hiddenTarget}"]')?.value ?? null`,
    );
    const addedLabel = await page.evaluate(
      `document.querySelector('[data-p6-field-visibility="${addTarget}"][data-p6-field-visible="true"]')?.textContent.trim() ?? null`,
    );
    assert(hiddenLabel, "hidden target must expose its persisted label");
    assert(addedLabel, "add target must expose its persisted label");

    await page.click(`[data-p6-field-visibility="${hiddenTarget}"]:not([data-p6-field-visible])`);
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length - 1}`,
      "hide persisted column",
    );
    await page.click(`[data-p6-field-remove="${addTarget}"]`);
    await page.waitForSelector(
      `[data-p6-field-add="${addTarget}"]`,
      "removed registry field becomes addable",
    );
    await page.click(`[data-p6-field-add="${addTarget}"]`);
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length}`,
      "add persisted column",
    );

    const orderBeforeMove = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column")).map((th) => th.textContent.replace("ƒx", "").trim())
    )()`);
    await page.click(`[data-p6-field-move="${addTarget}"][data-p6-field-direction="up"]`);
    await page.waitFor(
      `JSON.stringify(Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column")).map((th) => th.textContent.replace("ƒx", "").trim())) !== ${JSON.stringify(JSON.stringify(orderBeforeMove))}`,
      "reorder persisted column",
    );
    const orderAfterMove = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column")).map((th) => th.textContent.replace("ƒx", "").trim())
    )()`);
    const addedIndex = orderAfterMove.indexOf(addedLabel);
    assert(
      addedIndex >= 0 && addedIndex !== orderBeforeMove.indexOf(addedLabel),
      "reordered column must move in the persisted order",
    );

    const widthBefore = await page.evaluate(`(() => {
      const ths = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"));
      const index = ths.findIndex((th) => th.textContent.replace("ƒx", "").trim() === ${JSON.stringify(addedLabel)});
      return index >= 0 ? Number.parseFloat(ths[index].style.width) : null;
    })()`);
    assert(widthBefore > 0, "added column width must be readable");
    await page.click(`[data-p6-field-width="${addTarget}"][data-p6-field-width-delta="increase"]`);
    await page.waitFor(
      `(() => {
        const ths = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"));
        const index = ths.findIndex((th) => th.textContent.replace("ƒx", "").trim() === ${JSON.stringify(addedLabel)});
        return index >= 0 && Number.parseFloat(ths[index].style.width) > ${Number(widthBefore)};
      })()`,
      "increase persisted column width",
    );
    const widthAfter = await page.evaluate(`(() => {
      const ths = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"));
      const index = ths.findIndex((th) => th.textContent.replace("ƒx", "").trim() === ${JSON.stringify(addedLabel)});
      return index >= 0 ? Number.parseFloat(ths[index].style.width) : null;
    })()`);

    // Drag a real header resize handle. The revision-checked layout callback
    // must persist the result through the same API used by the field chooser.
    const columnDragLayoutBefore = await readLayoutFromPage(page);
    const columnDragBefore = await page.evaluate(`(() => {
      const header = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"))
        .find((item) => item.dataset.columnId === ${JSON.stringify(addTarget)} && item.getBoundingClientRect().width > 0);
      return header ? Number.parseFloat(header.style.width) : null;
    })()`);
    const columnHandleSelector = `#cp-activity-grid th[data-column-id="${addTarget}"] [data-resize-handle="column"]`;
    await page.drag(columnHandleSelector, 30, 0);
    const columnDragAfterPointer = await page.evaluate(`(() => {
      const header = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"))
        .find((item) => item.dataset.columnId === ${JSON.stringify(addTarget)} && item.getBoundingClientRect().width > 0);
      return header ? Number.parseFloat(header.style.width) : null;
    })()`);
    const columnDragProbe = { missing: !Number.isFinite(columnDragAfterPointer), width: columnDragAfterPointer };
    assert(
      columnDragBefore > 0 && !columnDragProbe.missing && columnDragProbe.width > columnDragBefore,
      `native mouse drag must resize the live grid column: before=${columnDragBefore}, after=${columnDragProbe.width}`,
    );
    let columnDragLayoutAfter = await readLayoutFromPage(page);
    for (let attempt = 0; attempt < 30 && columnDragLayoutAfter.body.revision <= columnDragLayoutBefore.body.revision; attempt++) {
      await new Promise((resolve) => setTimeout(resolve, 100));
      columnDragLayoutAfter = await readLayoutFromPage(page);
    }
    const committedColumnWidth = columnDragLayoutAfter.body.columns.find((column) => column.field_id === addTarget)?.width;
    assert(
      columnDragLayoutAfter.body.revision > columnDragLayoutBefore.body.revision &&
        committedColumnWidth >= columnDragProbe.width,
      "dragging a column edge must append a revision with the new width",
    );
    // The API revision can become visible just before the save callback's
    // render completes. Wait for the actual DOM to reflect the committed width
    // rather than racing the independent API read against the UI re-render.
    await page.waitFor(
      `(() => {
        const header = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"))
          .find((item) => item.dataset.columnId === ${JSON.stringify(addTarget)} && item.getBoundingClientRect().width > 0);
        return Boolean(header && Number.parseFloat(header.style.width) >= ${Number(committedColumnWidth)});
      })()`,
      "committed layout width must be reflected in the visible activity grid",
    );
    const columnDragAfter = await page.evaluate(`(() => {
      const header = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"))
        .find((item) => item.dataset.columnId === ${JSON.stringify(addTarget)} && item.getBoundingClientRect().width > 0);
      return header ? Number.parseFloat(header.style.width) : null;
    })()`);
    assert(columnDragAfter >= committedColumnWidth, `the committed width must remain rendered: persisted=${committedColumnWidth}, rendered=${columnDragAfter}`);

    const detailsDragResult = await page.drag('[data-resize-handle="details"]', 0, 36);
    const tableDragResult = await page.drag('[data-resize-handle="table-gantt"]', 72, 0);
    const paneDrag = await page.evaluate(`(() => {
      const visible = (element) => {
        const rect = element.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0 && getComputedStyle(element).display !== "none";
      };
      const detailsHandle = Array.from(document.querySelectorAll('[data-resize-handle="details"]')).find(visible);
      const tableHandle = Array.from(document.querySelectorAll('[data-resize-handle="table-gantt"]')).find(visible);
      const main = detailsHandle?.closest(".cp-main");
      const split = tableHandle?.closest("[data-panel-split]");
      return {
        missing: !main || !split,
        details: main?.style.getPropertyValue("--cp-split-details") ?? "",
        table: split?.style.getPropertyValue("--cp-split-table") ?? "",
        keys: Object.keys(localStorage).filter((key) => key.startsWith("cubi:workspace:split:")),
        storage: Object.entries(localStorage).filter(([key]) => key.startsWith("cubi:workspace:split:")),
        activeWindow: document.querySelector(".cp-p6-workspace")?.getAttribute("data-active-menu") ?? null,
      };
    })()`);
    assert(
      !paneDrag.missing && paneDrag.details && paneDrag.table,
      "both live pane splitters must respond to native mouse drags: " + JSON.stringify({ paneDrag, detailsDragResult, tableDragResult }),
    );
    assert(
      paneDrag.keys.some((key) => key.endsWith(":details")) &&
        paneDrag.keys.some((key) => key.endsWith(":table-gantt")),
      "pane splitter preferences must be stored per project and workspace window: " + JSON.stringify({ paneDrag, detailsDragResult, tableDragResult }),
    );
    record("Details and table/Gantt panes respond to mouse resizing and persist local layout preferences", paneDrag);
    await page.screenshot("04f-resizable-pane-layout.png");
    const splitPreferencesBeforeReload = paneDrag;

    await page.click(`[data-p6-field-pin="${addTarget}"]`);
    await page.waitFor(
      `(() => {
        const ths = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"));
        const index = ths.findIndex((th) => th.textContent.replace("ƒx", "").trim() === ${JSON.stringify(addedLabel)});
        return index >= 0 && ths[index].getAttribute("data-column-pinned") === "true";
      })()`,
      "pin persisted column",
    );
    await page.click(`[data-p6-field-freeze="${addTarget}"]`);
    await page.waitFor(
      `(() => {
        const ths = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"));
        const index = ths.findIndex((th) => th.textContent.replace("ƒx", "").trim() === ${JSON.stringify(addedLabel)});
        return index >= 0 && ths[index].getAttribute("data-column-frozen") === "true";
      })()`,
      "freeze persisted column",
    );
    await page.scrollTo("#cp-activity-grid");
    await page.screenshot("04-column-operations.png");
    record("column hide/remove/add/reorder/width/pin/freeze are persisted by the layout API", {
      hidden_field: hiddenTarget,
      added_field: addTarget,
      order_after_move: orderAfterMove,
      width_before: widthBefore,
      width_after: widthAfter,
    });

    await page.reload(".cp-workspace", "reload reopens the same project");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length}`,
      "persisted column count after reload",
    );
    const splitPreferencesAfterReload = await page.evaluate(`(() => {
      const visible = (element) => {
        const rect = element.getBoundingClientRect();
        return rect.width > 0 && rect.height > 0 && getComputedStyle(element).display !== "none";
      };
      const detailsHandle = Array.from(document.querySelectorAll('[data-resize-handle="details"]')).find(visible);
      const tableHandle = Array.from(document.querySelectorAll('[data-resize-handle="table-gantt"]')).find(visible);
      const main = detailsHandle?.closest(".cp-main");
      const split = tableHandle?.closest("[data-panel-split]");
      return {
        details: main?.style.getPropertyValue("--cp-split-details") ?? "",
        table: split?.style.getPropertyValue("--cp-split-table") ?? "",
        keys: Object.keys(localStorage).filter((key) => key.startsWith("cubi:workspace:split:")),
      };
    })()`);
    assert(
      splitPreferencesAfterReload.details === splitPreferencesBeforeReload.details &&
        splitPreferencesAfterReload.table === splitPreferencesBeforeReload.table,
      "Details and table/Gantt pane ratios must survive a full reload",
    );
    const orderAfterReload = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column")).map((th) => th.textContent.replace("ƒx", "").trim())
    )()`);
    assert(
      JSON.stringify(orderAfterReload) === JSON.stringify(orderAfterMove),
      "column order must survive a full browser reload",
    );
    const addedHeader = addedLabel;
    assert(
      orderAfterReload.indexOf(addedHeader) === orderAfterMove.indexOf(addedHeader),
      "added column position must survive reload",
    );
    const addedPresentation = await page.evaluate(`(() => {
      const ths = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"));
      const th = ths.find((item) => item.textContent.replace("ƒx", "").trim() === ${JSON.stringify(addedHeader)});
      return th ? {
        width: Number.parseFloat(th.style.width),
        pinned: th.getAttribute("data-column-pinned"),
        frozen: th.getAttribute("data-column-frozen"),
      } : null;
    })()`);
    assert(addedPresentation?.pinned === "true", "pinned state must survive reload");
    assert(addedPresentation?.frozen === "true", "frozen state must survive reload");
    assert(addedPresentation.width === committedColumnWidth, `dragged column width must survive reload: expected=${committedColumnWidth}, restored=${addedPresentation.width}, preDragWidth=${widthAfter}`);
    assert(
      !orderAfterReload.includes(hiddenLabel),
      "hidden column must remain hidden after reload",
    );
    EVIDENCE.persistence.layout = {
      hidden_field: hiddenTarget,
      hidden_label: hiddenLabel,
      added_field: addTarget,
      added_label: addedLabel,
      order: orderAfterReload,
      width: addedPresentation.width,
      pinned: addedPresentation.pinned,
      frozen: addedPresentation.frozen,
      reload_verified: true,
    };
    record("layout survives a full reload through the real API and SQLite", {
      order: orderAfterReload,
      width: addedPresentation.width,
      pinned: addedPresentation.pinned,
      frozen: addedPresentation.frozen,
    });

    // Capture the canonical desktop workspace at the three customer reference
    // sizes. Verify splitter geometry stays inside the body and remains the
    // topmost pointer target at each viewport; restore the original viewport
    // before continuing the rest of the workflow.
    for (const viewport of [
      { width: 1280, height: 720 },
      { width: 1366, height: 768 },
      { width: 1920, height: 1080 },
    ]) {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", {
        width: viewport.width,
        height: viewport.height,
        deviceScaleFactor: 1,
        mobile: false,
      });
      await page.waitFor(
        `window.innerWidth === ${viewport.width} && window.innerHeight === ${viewport.height}`,
        `workspace viewport ${viewport.width}x${viewport.height}`,
        4000,
      );
      const geometry = await page.evaluate(`(() => {
        const body = document.querySelector(".cp-p6-body");
        const main = document.querySelector(".cp-main");
        const details = document.querySelector('[data-resize-handle="details"]');
        const table = document.querySelector('[data-resize-handle="table-gantt"]');
        const launcher = document.querySelector('[data-tool-rail="right"] [data-tool-command-id="action.assistant"]');
        const rail = document.querySelector(".cp-p6 .cp-comments-dock-rail");
        const scroller = rail?.querySelector(".cp-tool-rail-scroll");
        const initialScroll = scroller?.scrollTop ?? 0;
        if (launcher && scroller) launcher.scrollIntoView({ block: "nearest", inline: "nearest" });
        const rect = (element) => {
          const value = element?.getBoundingClientRect();
          return value ? { left: value.left, right: value.right, top: value.top, bottom: value.bottom, width: value.width, height: value.height } : null;
        };
        const bodyRect = body?.getBoundingClientRect();
        const mainRect = main?.getBoundingClientRect();
        const detailsRect = details?.getBoundingClientRect();
        const tableRect = table?.getBoundingClientRect();
        const launcherRect = launcher?.getBoundingClientRect();
        const railRect = rail?.getBoundingClientRect();
        const hit = (element, bounds) => {
          if (!element || !bounds) return false;
          const target = document.elementFromPoint(bounds.left + bounds.width / 2, bounds.top + bounds.height / 2);
          return Boolean(target && (target === element || element.contains(target)));
        };
        const result = {
          body: rect(body),
          main: rect(main),
          details: rect(details),
          table: rect(table),
          assistantLauncher: rect(launcher),
          assistantRail: rect(rail),
          assistantInsideRail: Boolean(launcherRect && railRect &&
            launcherRect.left >= railRect.left - 1 && launcherRect.right <= railRect.right + 1 &&
            launcherRect.top >= railRect.top - 1 && launcherRect.bottom <= railRect.bottom + 1),
          assistantOutsideWorkspace: Boolean(launcherRect && bodyRect &&
            (launcherRect.right <= bodyRect.left || launcherRect.left >= bodyRect.right ||
              launcherRect.bottom <= bodyRect.top || launcherRect.top >= bodyRect.bottom)),
          mainFits: Boolean(bodyRect && mainRect && mainRect.width <= bodyRect.width + 1),
          detailsFits: Boolean(bodyRect && detailsRect && detailsRect.left >= bodyRect.left - 1 && detailsRect.right <= bodyRect.right + 1),
          tableFits: Boolean(bodyRect && tableRect && tableRect.left >= bodyRect.left - 1 && tableRect.right <= bodyRect.right + 1),
          detailsReceivesPointer: hit(details, detailsRect),
          tableReceivesPointer: hit(table, tableRect),
        };
        if (scroller) scroller.scrollTop = initialScroll;
        return result;
      })()`);
      assert(
        geometry.mainFits && geometry.detailsFits && geometry.tableFits &&
          geometry.detailsReceivesPointer && geometry.tableReceivesPointer &&
          geometry.assistantInsideRail && geometry.assistantOutsideWorkspace,
        `workspace splitters must fit and receive pointer events at ${viewport.width}x${viewport.height}: ${JSON.stringify(geometry)}`,
      );
      await page.cdp.send("Input.dispatchMouseEvent", {
        type: "mouseMoved",
        x: viewport.width / 2,
        y: viewport.height / 2,
      });
      const navigationGeometry = await page.evaluate(`(() => {
        const navigation = document.querySelector(".cp-navigation-tree");
        const toggle = navigation?.querySelector("[data-nav-flyout-toggle]");
        const body = document.querySelector(".cp-p6-body");
        const rect = (element) => {
          const value = element?.getBoundingClientRect();
          return value ? { left: value.left, right: value.right, width: value.width, top: value.top, height: value.height } : null;
        };
        if (!navigation || !toggle || !body) return { available: false };
        document.activeElement?.blur?.();
        const initialNavigation = rect(navigation);
        const initialBody = rect(body);
        toggle.focus();
        const focusNavigation = rect(navigation);
        toggle.click();
        const flyout = document.querySelector("[data-nav-flyout]");
        const flyoutOpened = Boolean(flyout && !flyout.hidden);
        const flyoutMenus = flyout ? flyout.querySelectorAll("[data-menu]").length : 0;
        const expandedState = toggle.getAttribute("aria-expanded");
        const expandedBody = rect(body);
        toggle.click();
        const flyoutClosed = Boolean(!flyout || flyout.hidden);
        const finalNavigation = rect(navigation);
        const finalBody = rect(body);
        const bodyStable = Boolean(initialBody && expandedBody && finalBody &&
          Math.abs(initialBody.left - expandedBody.left) <= 1 &&
          Math.abs(initialBody.right - expandedBody.right) <= 1 &&
          Math.abs(initialBody.width - expandedBody.width) <= 1 &&
          Math.abs(initialBody.left - finalBody.left) <= 1 &&
          Math.abs(initialBody.right - finalBody.right) <= 1 &&
          Math.abs(initialBody.width - finalBody.width) <= 1);
        return {
          available: true,
          initialWidth: initialNavigation?.width ?? null,
          focusWidth: focusNavigation?.width ?? null,
          finalWidth: finalNavigation?.width ?? null,
          flyoutOpened,
          flyoutMenus,
          flyoutClosed,
          ariaExpandedAfterOpen: expandedState,
          ariaExpandedAfterClose: toggle.getAttribute("aria-expanded"),
          bodyStable,
        };
      })()`);
      assert(
        navigationGeometry.available &&
          navigationGeometry.initialWidth <= 50 &&
          navigationGeometry.focusWidth <= 50 &&
          navigationGeometry.finalWidth <= 50 &&
          navigationGeometry.flyoutOpened &&
          navigationGeometry.flyoutMenus >= 18 &&
          navigationGeometry.flyoutClosed &&
          navigationGeometry.ariaExpandedAfterOpen === "true" &&
          navigationGeometry.ariaExpandedAfterClose === "false" &&
          navigationGeometry.bodyStable,
        `compact icon directory must open the full menu flyout without changing workspace geometry at ${viewport.width}x${viewport.height}: ${JSON.stringify(navigationGeometry)}`,
      );
      geometry.navigation = navigationGeometry;
      await page.screenshot(`05-workspace-${viewport.width}x${viewport.height}.png`);
      record(`workspace and icon-directory geometry verified at ${viewport.width}x${viewport.height}`, geometry);
    }
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await page.waitFor(
      "window.innerWidth === 1440 && window.innerHeight === 900",
      "restore desktop viewport after reference captures",
      4000,
    );

    const layoutBeforeUndo = await readLayoutFromPage(page);
    assert(layoutBeforeUndo.status === 200, "layout must be readable before undo");
    const historyBeforeUndo = await readLayoutHistoryFromPage(page);
    assert(historyBeforeUndo.status === 200, "layout history endpoint must be readable");
    assert(
      historyBeforeUndo.body?.kind === "layout_definition_history",
      "layout history must use the versioned history envelope",
    );
    assert(
      historyBeforeUndo.body?.revisions?.[0]?.revision === layoutBeforeUndo.body.revision,
      "history must start with the current revision",
    );

    await page.click(`[data-p6-field-remove="${addTarget}"]`);
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length - 1}`,
      "remove column before undo",
    );

    await page.click("[data-p6-layout-undo]");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length}`,
      "undo restores removed column",
    );
    const undoNotice = await page.text(".cp-p6-history-notice");
    assert(
      typeof undoNotice === "string" && /undone|بازگردانی/.test(undoNotice),
      "undo must report its outcome in the active locale",
    );
    const layoutAfterUndo = await readLayoutFromPage(page);
    assert(layoutAfterUndo.status === 200, "layout must be readable after undo");
    assert(
      layoutAfterUndo.body.revision > layoutBeforeUndo.body.revision,
      "undo must append a new revision instead of rewriting history",
    );
    assert(
      layoutAfterUndo.body.columns.some((column) => column.field_id === addTarget),
      "undo must persist the restored column set",
    );

    await page.click("[data-p6-layout-redo]");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length - 1}`,
      "redo reapplies the removed column",
    );
    const layoutAfterRedo = await readLayoutFromPage(page);
    assert(
      layoutAfterRedo.body.revision > layoutAfterUndo.body.revision,
      "redo must append a newer revision",
    );
    assert(
      !layoutAfterRedo.body.columns.some((column) => column.field_id === addTarget),
      "redo must persist the reapplied column set",
    );
    const historyAfterRedo = await readLayoutHistoryFromPage(page);
    const historyRevisions = (historyAfterRedo.body?.revisions ?? []).map((revision) => revision.revision);
    assert(
      historyRevisions[0] === layoutAfterRedo.body.revision &&
        historyRevisions.every((revision, index) => index === 0 || revision < historyRevisions[index - 1]),
      "layout history must remain append-only and newest-first",
    );
    assert(
      historyRevisions.length >= 3,
      "undo/redo must preserve the prior revisions",
    );
    await page.screenshot("04b-layout-undo-redo.png");
    record("layout undo/redo appends revisions and preserves prior history", {
      revision_before_undo: layoutBeforeUndo.body.revision,
      revision_after_undo: layoutAfterUndo.body.revision,
      revision_after_redo: layoutAfterRedo.body.revision,
      history_revisions: historyRevisions.slice(0, 5),
      restored_field: addTarget,
    });

    const restoreRevision = layoutAfterUndo.body.revision;
    await page.waitFor(
      `(() => {
        const select = document.querySelector("[data-p6-layout-revision-select]");
        return Boolean(select) && Array.from(select.options).some(
          (option) => option.value === ${JSON.stringify(String(restoreRevision))},
        );
      })()`,
      "older layout revision is offered for restore",
    );
    const restoreSelectValues = await page.evaluate(`(() => {
      const select = document.querySelector("[data-p6-layout-revision-select]");
      return select ? Array.from(select.options).map((option) => option.value) : [];
    })()`);
    assert(
      Array.isArray(restoreSelectValues)
        && restoreSelectValues.includes(String(restoreRevision))
        && !restoreSelectValues.includes(String(layoutAfterRedo.body.revision)),
      "restore must offer only older revisions, never the current head",
    );
    await page.evaluate(`(() => {
      const select = document.querySelector("[data-p6-layout-revision-select]");
      if (!select) return false;
      select.value = ${JSON.stringify(String(restoreRevision))};
      return select.value === ${JSON.stringify(String(restoreRevision))};
    })()`);
    await page.click("[data-p6-layout-restore]");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length}`,
      "restore reapplies the selected older revision",
    );
    const restoreNotice = await page.text(".cp-p6-history-notice");
    assert(
      typeof restoreNotice === "string" && /restored|بازگردانی نسخه/.test(restoreNotice),
      "restore must report its outcome in the active locale",
    );
    const layoutAfterRestore = await readLayoutFromPage(page);
    assert(
      layoutAfterRestore.body.revision > layoutAfterRedo.body.revision,
      "restore must append a new revision instead of rewriting the old one",
    );
    assert(
      layoutAfterRestore.body.columns.some((column) => column.field_id === addTarget),
      "restore must persist the selected revision's column set",
    );
    const historyAfterRestore = await readLayoutHistoryFromPage(page);
    const restoreHistoryRevisions = (historyAfterRestore.body?.revisions ?? []).map((revision) => revision.revision);
    assert(
      restoreHistoryRevisions[0] === layoutAfterRestore.body.revision
        && restoreHistoryRevisions.includes(restoreRevision)
        && restoreHistoryRevisions.length >= 4
        && restoreHistoryRevisions.every((revision, index) => index === 0 || revision < restoreHistoryRevisions[index - 1]),
      "restore must keep the append-only history and preserve the selected revision",
    );
    await page.screenshot("04c-layout-restore.png");
    record("layout restore reapplies a selected older revision as a new revision", {
      restored_from_revision: restoreRevision,
      revision_after_restore: layoutAfterRestore.body.revision,
      history_revisions: restoreHistoryRevisions.slice(0, 6),
      restored_field: addTarget,
    });

    // A competing writer publishes the next revision while this page still
    // holds the previous head. The stale in-page edit must fail closed, the
    // page must reload the authoritative head, and the racing writer's data
    // must survive untouched.
    const conflictBase = await readLayoutFromPage(page);
    assert(conflictBase.status === 200, "layout must be readable before the conflict race");
    const externalColumns = conflictBase.body.columns.map((column) =>
      column.field_id === addTarget ? { ...column, width: 333 } : column);
    const externalWrite = await writeLayoutFromPage(
      page,
      conflictBase.body.revision + 1,
      externalColumns,
      conflictBase.body.metadata ?? {},
    );
    assert(
      externalWrite.status === 200,
      `competing writer must publish the next revision, got ${externalWrite.status}`,
    );

    await page.click(`[data-p6-field-remove="${addTarget}"]`);
    await page.waitFor(
      `(() => {
        const notice = document.querySelector(".cp-p6-history-notice");
        return Boolean(notice) && /Another session changed|نشست دیگری/.test(notice.textContent || "");
      })()`,
      "stale layout edit reports the conflict in the active locale",
    );
    const conflictNotice = await page.text(".cp-p6-history-notice");
    assert(
      typeof conflictNotice === "string"
        && /Another session changed this layout|نشست دیگری این چیدمان/.test(conflictNotice),
      "conflict must surface the localized stale-base message",
    );
    await page.waitFor(
      `(() => {
        const ths = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"));
        const target = ths.find((th) => th.dataset.columnId === ${JSON.stringify(addTarget)});
        return ths.length === ${initialHeaders.length}
          && Boolean(target) && Number.parseFloat(target.style.width) === 333;
      })()`,
      "conflict reloads the authoritative head through the layout API",
    );
    const serverHeadAfterConflict = await readLayoutFromPage(page);
    assert(
      serverHeadAfterConflict.body.revision === conflictBase.body.revision + 1,
      "the failed stale write must not append a revision",
    );
    assert(
      serverHeadAfterConflict.body.columns.some(
        (column) => column.field_id === addTarget && column.width === 333,
      ),
      "the competing writer's column presentation must survive",
    );
    const historyAfterConflict = await readLayoutHistoryFromPage(page);
    const conflictHistoryRevisions = (historyAfterConflict.body?.revisions ?? [])
      .map((revision) => revision.revision);
    assert(
      conflictHistoryRevisions.length === restoreHistoryRevisions.length + 1
        && conflictHistoryRevisions[0] === conflictBase.body.revision + 1,
      "a lost race must preserve history and append nothing",
    );
    await page.screenshot("04d-layout-conflict.png");
    record("stale layout write fails closed, reloads the head and keeps the competing revision", {
      stale_base_revision: conflictBase.body.revision,
      authoritative_head: serverHeadAfterConflict.body.revision,
      localized_conflict_shown: true,
      competing_width: 333,
    });

    // A second race advances the head twice, so the next stale edit is a
    // revision gap (REVISION_CONFLICT) rather than a same-revision clash
    // (IMMUTABLE_LAYOUT_REVISION). Both Web recovery branches must reload.
    await page.click(`[data-p6-field-width="${addTarget}"][data-p6-field-width-delta="decrease"]`);
    await page.waitFor(
      `!document.querySelector(".cp-p6-history-notice")`,
      "a successful layout save clears the previous conflict notice",
    );
    const gapBase = await readLayoutFromPage(page);
    assert(
      gapBase.body.revision > conflictBase.body.revision,
      "the successful recovery save must append a revision",
    );
    for (const offset of [1, 2]) {
      const append = await writeLayoutFromPage(
        page,
        gapBase.body.revision + offset,
        gapBase.body.columns,
        gapBase.body.metadata ?? {},
      );
      assert(
        append.status === 200,
        `competing writer must append gap revision ${offset}, got ${append.status}`,
      );
    }

    await page.click(`[data-p6-field-remove="${addTarget}"]`);
    await page.waitFor(
      `(() => {
        const notice = document.querySelector(".cp-p6-history-notice");
        return Boolean(notice) && /Another session changed|نشست دیگری/.test(notice.textContent || "");
      })()`,
      "stale edit behind a revision gap reports the conflict",
    );
    await page.waitFor(
      `(() => {
        const ths = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column"));
        const target = ths.find((th) => th.dataset.columnId === ${JSON.stringify(addTarget)});
        return ths.length === ${initialHeaders.length}
          && Boolean(target) && Number.parseFloat(target.style.width) === 313;
      })()`,
      "gap conflict reloads the newest authoritative head",
    );
    const headAfterGap = await readLayoutFromPage(page);
    assert(
      headAfterGap.body.revision === gapBase.body.revision + 2,
      "the stale gap write must not append a revision",
    );
    const historyAfterGap = await readLayoutHistoryFromPage(page);
    const gapHistoryRevisions = (historyAfterGap.body?.revisions ?? []).map((revision) => revision.revision);
    assert(
      gapHistoryRevisions.length === conflictHistoryRevisions.length + 3
        && gapHistoryRevisions[0] === headAfterGap.body.revision,
      "the recovery save and both competing revisions must be the only appends",
    );
    await page.screenshot("04e-layout-conflict-gap.png");
    record("stale layout write behind a revision gap reloads the newest head and appends nothing", {
      stale_base_revision: gapBase.body.revision,
      authoritative_head: headAfterGap.body.revision,
      localized_conflict_shown: true,
    });

    await page.click(`[data-p6-field-remove="${addTarget}"]`);
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length - 1}`,
      "remove restored column before durable undo",
    );

    await page.reload(".cp-workspace", "reload reopens the same project before durable undo");
    await page.waitFor(
      `(() => {
        const button = document.querySelector("[data-p6-layout-undo]");
        return Boolean(button) && !button.disabled;
      })()`,
      "undo remains available after reload",
    );
    const layoutBeforeDurableUndo = await readLayoutFromPage(page);
    await page.click("[data-p6-layout-undo]");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length}`,
      "undo after reload restores removed column",
    );
    const layoutAfterDurableUndo = await readLayoutFromPage(page);
    assert(
      layoutAfterDurableUndo.body.revision > layoutBeforeDurableUndo.body.revision,
      "durable undo must append a revision on the server",
    );
    assert(
      layoutAfterDurableUndo.body.columns.some((column) => column.field_id === addTarget),
      "durable undo must restore the prior column set after reload",
    );
    record("layout undo remains durable across a full reload", {
      revision_before: layoutBeforeDurableUndo.body.revision,
      revision_after: layoutAfterDurableUndo.body.revision,
      restored_field: addTarget,
    });

    await page.click(`[data-p6-field-remove="${addTarget}"]`);
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length - 1}`,
      "remove temporary column",
    );
    await page.click(`[data-p6-field-visibility="${hiddenTarget}"][data-p6-field-visible="true"]`);
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length === ${initialHeaders.length}`,
      "restore hidden column",
    );
    record("temporary visible column changes restored to the fixture baseline", {
      removed: addTarget,
      restored: hiddenTarget,
      note: "the removed field stays addable in the demo field registry",
    });

    await page.setInput("[data-activity-filter]", "civil");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 5`,
      "filter civil works",
    );
    const civilIds = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")).map((row) => row.dataset.activityId)
    )()`);
    assert(
      civilIds.join(",") === "A120,A130,A140,A145,A160",
      `civil filter must return the real WBS rows, got ${civilIds.join(",")}`,
    );
    await page.setInput("[data-activity-filter]", "civil completed");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 1`,
      "multi-token filter",
    );
    assert(
      (await page.evaluate(
        `document.querySelector("#cp-activity-grid tbody tr[data-activity-id]").dataset.activityId`,
      )) === "A120",
      "multi-token filter must match WBS and status",
    );
    await page.setInput("[data-activity-filter]", "zzzz-no-match");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 0`,
      "empty filter result",
    );
    assert(
      (await page.text("#cp-activity-grid tbody")).includes("No activities match"),
      "empty filter must have an explicit empty state",
    );
    await page.setInput("[data-activity-filter]", "civil");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 5`,
      "restore civil filter",
    );
    assert(
      (await page.count("#cp-gantt [data-gantt-activity-id]")) === 5,
      "Gantt must follow the filtered activity set",
    );
    await page.scrollTo("#cp-activity-grid");
    await page.screenshot("05-filter-sort.png");
    await page.setInput("[data-activity-filter]", "");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 14`,
      "clear activity filter",
    );

    const initialGroupSort = await page.evaluate(`(() => ({
      groupBy: document.querySelector("[data-activity-group]")?.value ?? null,
      sortBy: document.querySelector("[data-activity-sort]")?.value ?? null,
    }))()`);
    assert(
      initialGroupSort.groupBy === "wbs" && initialGroupSort.sortBy === "wbs",
      `Activity Group and Sort should default to WBS, got ${JSON.stringify(initialGroupSort)}`,
    );
    // This section verifies a global numeric sort independent of grouping.
    await page.setSelect("[data-activity-group]", "none");
    await page.setSelect("[data-activity-sort]", "activity.id");
    await page.waitFor(
      `document.querySelector('#cp-activity-grid tbody tr[data-activity-id]')?.dataset.activityId === "A100"`,
      "sort by activity id",
    );
    await page.click("[data-activity-sort-direction]");
    await page.waitFor(
      `document.querySelector('#cp-activity-grid tbody tr[data-activity-id]')?.dataset.activityId === "A210"`,
      "descending activity id sort",
    );
    await page.setSelect("[data-activity-sort]", "activity.total_float");
    await page.waitFor(
      `document.querySelector("[data-activity-sort]").value === "activity.total_float"`,
      "sort by total float",
    );
    const floatIndex = await page.evaluate(`(() => {
      const labels = Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column")).map((th) => th.textContent.replace("ƒx", "").trim());
      return labels.findIndex((label) => /float/i.test(label));
    })()`);
    assert(floatIndex >= 0, "Total Float column must be visible");
    const ascFloats = await page.evaluate(`(() => {
      const rows = Array.from(document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]"));
      return rows.map((row) => {
        const text = row.children[${floatIndex}]?.textContent.trim() ?? "";
        const value = Number.parseFloat(text);
        return { id: row.dataset.activityId, value: Number.isFinite(value) ? value : null };
      });
    })()`);
    const numericAsc = ascFloats.filter((item) => item.value !== null).map((item) => item.value);
    assert(
      numericAsc.every((value, index) => index === 0 || numericAsc[index - 1] <= value),
      `total float ascending order expected, got ${JSON.stringify(ascFloats)}`,
    );
    assert(
      ascFloats.slice(numericAsc.length).every((item) => item.value === null),
      "missing total float values must sort last",
    );
    await page.click("[data-activity-sort-direction]");
    await page.waitFor(
      `(() => {
        const rows = Array.from(document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]"));
        const values = rows.map((row) => Number.parseFloat(row.children[${floatIndex}]?.textContent.trim() ?? "")).filter(Number.isFinite);
        return values.length < 2 || values[0] >= values[1];
      })()`,
      "descending total float sort",
    );
    const descFloats = await page.evaluate(`(() => {
      const rows = Array.from(document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]"));
      return rows.map((row) => {
        const text = row.children[${floatIndex}]?.textContent.trim() ?? "";
        const value = Number.parseFloat(text);
        return Number.isFinite(value) ? value : null;
      });
    })()`);
    const numericDesc = descFloats.filter((value) => value !== null);
    assert(
      numericDesc.every((value, index) => index === 0 || numericDesc[index - 1] >= value),
      "total float descending order",
    );
    await page.setSelect("[data-activity-sort]", "");
    await page.waitFor(
      `document.querySelector('#cp-activity-grid tbody tr[data-activity-id]')?.dataset.activityId === "A100"`,
      "reset activity sort",
    );
    await page.setSelect("[data-activity-group]", "wbs");
    await page.setSelect("[data-activity-sort]", "wbs");
    await page.waitFor(
      `document.querySelector("[data-activity-group]").value === "wbs" && document.querySelector("[data-activity-sort]").value === "wbs"`,
      "restore default WBS Group and Sort",
    );
    record("filter and numeric sort operate on persisted activity facts", {
      civil_rows: civilIds,
      multi_token_row: "A120",
      no_match_empty_state: true,
      float_ascending: ascFloats,
      float_descending: descFloats,
    });

    await page.click('[data-menu="schedule"]');
    await page.waitForSelector("[data-schedule-settings-form]", "settings form after menu");
    const settings = await page.evaluate(`(() => {
      const form = document.querySelector("[data-schedule-settings-form]");
      const calendar = form?.querySelector('select[name="calendar_ref"]');
      const selected = calendar?.selectedOptions?.[0];
      return {
        revision: Number(form?.elements.namedItem("record_revision")?.value ?? -1),
        mode: form?.elements.namedItem("mode")?.value ?? null,
        project_start: form?.elements.namedItem("project_start")?.value ?? null,
        calendar_system: form?.elements.namedItem("calendar_system")?.value ?? null,
        priority: form?.elements.namedItem("project_leveling_priority")?.value ?? null,
        selected_calendar: selected?.textContent.trim() ?? null,
        calendar_options: calendar ? Array.from(calendar.options).map((option) => option.textContent.trim()) : [],
      };
    })()`);
    assert(settings.mode === "DATE_BASED", "fixture settings must be date based");
    assert(settings.project_start === "2026-09-21", "fixture project start must load");
    assert(settings.calendar_system === "gregorian", "fixture calendar system must load");
    assert(settings.priority === "10", "fixture leveling priority must load");
    assert(
      settings.calendar_options.some((option) => option.includes("CUBI-RPS-CAL")),
      "project calendar catalogue must include the persisted calendar",
    );
    await page.scrollTo("#cp-schedule-options");
    await page.screenshot("06-settings-calendar.png");

    await page.setSelect('select[name="calendar_system"]', "jalali");
    await page.waitFor(
      `(() => {
        const input = document.querySelector('[data-schedule-settings-form] input[name="project_start"]');
        return input?.type === "text" && input?.value === "1405/06/30";
      })()`,
      "typed Jalali project start control",
    );
    await page.setInput(
      '[data-schedule-settings-form] input[name="project_start"]',
      "1405/13/01",
    );
    await page.click('[data-schedule-settings-form] button[type="submit"]');
    await page.waitFor(
      `document.querySelector("[data-settings-status]")?.textContent.includes("INVALID_PROJECT_START")`,
      "explicit invalid Jalali date error",
    );
    const invalidJalaliSettings = await page.evaluate(
      `(async () => {
        const headers = {
          "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
          "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
          "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
        };
        const response = await fetch("/api/projects/${PROJECT_ID}/p6/schedule/settings", { headers });
        return { status: response.status, body: await response.json() };
      })()`,
      { awaitPromise: true },
    );
    assert(
      invalidJalaliSettings.status === 200 &&
        invalidJalaliSettings.body.project_start === "2026-09-21",
      "an impossible Jalali date must fail closed without changing the stored Gregorian date",
    );
    // The rejected entry must not leave the previous canonical date behind in
    // the control: switching calendars must show the unresolved empty state
    // rather than silently reusing the stored value.
    await page.setSelect('select[name="calendar_system"]', "gregorian");
    await page.waitFor(
      `(() => {
        const input = document.querySelector('[data-schedule-settings-form] input[name="project_start"]');
        return input?.type === "date" && input?.value === "";
      })()`,
      "invalid Jalali entry must not resurrect the previous Gregorian date",
    );
    await page.setSelect('select[name="calendar_system"]', "jalali");
    await page.waitFor(
      `(() => {
        const input = document.querySelector('[data-schedule-settings-form] input[name="project_start"]');
        return input?.type === "text" && input?.value === "";
      })()`,
      "Jalali control stays unresolved after the invalid entry",
    );
    await page.setInput(
      '[data-schedule-settings-form] input[name="project_start"]',
      "۱۴۰۵/۰۶/۳۰",
    );
    await page.click('[data-schedule-settings-form] button[type="submit"]');
    await page.waitFor(
      `document.querySelector("[data-settings-status]")?.textContent.trim() === "Settings saved."`,
      "Jalali settings save status",
    );
    const savedJalaliSettings = await page.evaluate(
      `(async () => {
        const headers = {
          "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
          "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
          "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
        };
        const response = await fetch("/api/projects/${PROJECT_ID}/p6/schedule/settings", { headers });
        return { status: response.status, body: await response.json() };
      })()`,
      { awaitPromise: true },
    );
    assert(
      savedJalaliSettings.body.project_start === "2026-09-21",
      "a typed Jalali date must persist as its canonical Gregorian date",
    );
    assert(
      savedJalaliSettings.body.project_calendar.system === "jalali",
      "the Jalali calendar system must persist with the settings",
    );
    const jalaliSavedRevision = Number(savedJalaliSettings.body.record_revision);
    await page.setSelect('select[name="calendar_system"]', "gregorian");
    await page.waitFor(
      `(() => {
        const input = document.querySelector('[data-schedule-settings-form] input[name="project_start"]');
        return input?.type === "date" && input?.value === "2026-09-21";
      })()`,
      "Gregorian date restored after the Jalali round-trip",
    );
    await page.click('[data-schedule-settings-form] button[type="submit"]');
    await page.waitFor(
      `Number(document.querySelector('[data-schedule-settings-form] input[name="record_revision"]')?.value ?? -1) > ${jalaliSavedRevision}`,
      "restored settings revision",
    );
    const restoredSystem = await page.evaluate(
      `document.querySelector('[data-schedule-settings-form] select[name="calendar_system"]')?.value`,
    );
    assert(restoredSystem === "gregorian", "the Gregorian calendar system must be restorable");
    EVIDENCE.jalali_entry = {
      rendered_from_iso: "2026-09-21 → 1405/06/30",
      invalid_input: "1405/13/01 rejected without persistence",
      persisted_iso: savedJalaliSettings.body.project_start,
      persisted_system: savedJalaliSettings.body.project_calendar.system,
      restored_system: restoredSystem,
      source: "schedule settings form over the authoritative settings API",
    };
    record("typed Jalali date entry converts to the canonical stored date and fails closed", {
      rendered_jalali: "1405/06/30",
      invalid_input_error: "INVALID_PROJECT_START",
      persisted_iso: savedJalaliSettings.body.project_start,
      restored_system: restoredSystem,
    });
    const savedRevision = await page.evaluate(
      `Number(document.querySelector('[data-schedule-settings-form] input[name="record_revision"]')?.value ?? -1)`,
    );
    assert(savedRevision > settings.revision, "settings save must persist a new revision");
    EVIDENCE.persistence.settings = {
      initial_revision: settings.revision,
      saved_revision: savedRevision,
      calendar: settings.selected_calendar,
      project_start: settings.project_start,
      calendar_system: settings.calendar_system,
    };
    record("project settings and calendar persist through the real settings API", {
      initial_revision: settings.revision,
      saved_revision: savedRevision,
      calendar: settings.selected_calendar,
    });

    // Typed calculation options are generated from the same ScheduleOptions
    // model used by persistence. Save them through the real form, read them
    // back from the settings API, and prove the next published snapshot hash
    // is bound to the changed options.
    const optionControls = await page.evaluate(`(() => {
      const form = document.querySelector("[data-schedule-settings-form]");
      const has = (name) => Boolean(form?.querySelector('[data-option="' + name + '"]'));
      return {
        maximum_multiple_float_paths: has("maximum_multiple_float_paths"),
        min_float_to_preserve: has("min_float_to_preserve"),
      };
    })()`);
    assert(
      optionControls.maximum_multiple_float_paths && optionControls.min_float_to_preserve,
      "typed schedule option controls must be rendered from the calculation schema",
    );
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length === 14`,
      "baseline snapshot rows before option change",
      60000,
    );
    const baselineOptionHash = await page.evaluate(
      `document.querySelector(".cp-schedule-result-meta code")?.textContent.trim() ?? ""`,
    );
    assert(baselineOptionHash.length >= 16, "baseline snapshot hash must be substantial");
    await page.setInput('[data-option="maximum_multiple_float_paths"]', "3");
    await page.setInput('[data-option="min_float_to_preserve"]', "2");
    await page.setInput('[data-option="data_date"]', "2026-09-28");
    await page.click('[data-schedule-settings-form] button[type="submit"]');
    await page.waitFor(
      `document.querySelector("[data-settings-status]")?.textContent.trim() === "Settings saved."`,
      "typed schedule option save status",
    );
    const optionsSavedRevision = await page.evaluate(
      `Number(document.querySelector('[data-schedule-settings-form] input[name="record_revision"]')?.value ?? -1)`,
    );
    assert(optionsSavedRevision > savedRevision, "typed option save must advance the settings revision");
    const persistedOptions = await page.evaluate(
      `(async () => {
        const headers = {
          "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
          "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
          "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
        };
        const response = await fetch("/api/projects/${PROJECT_ID}/p6/schedule/settings", { headers });
        return { status: response.status, body: await response.json() };
      })()`,
      { awaitPromise: true },
    );
    assert(persistedOptions.status === 200, `settings read after option save ${persistedOptions.status}`);
    assert(
      persistedOptions.body.schedule_options.maximum_multiple_float_paths === 3 &&
        persistedOptions.body.schedule_options.min_float_to_preserve === 2 &&
        persistedOptions.body.schedule_options.data_date === "2026-09-28",
      "typed schedule options must persist through the settings contract: " +
        JSON.stringify(persistedOptions.body.schedule_options),
    );
    await page.scrollTo("#cp-schedule-options");
    await page.screenshot("06b-schedule-options.png");
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length === 14`,
      "snapshot rows after typed option change",
      60000,
    );
    const optionChangedHash = await page.evaluate(
      `document.querySelector(".cp-schedule-result-meta code")?.textContent.trim() ?? ""`,
    );
    assert(
      optionChangedHash.length >= 16 && optionChangedHash !== baselineOptionHash,
      "a published snapshot must bind the edited schedule options into its hash",
    );
    // Multiple float paths are a real calculation output: enable them, run,
    // and assert the result table binds the nonzero path number and order.
    const enabledFloatPaths = await page.evaluate(`(() => {
      const box = document.querySelector('[data-option="multiple_float_paths_enabled"]');
      if (!box) return false;
      box.checked = true;
      box.dispatchEvent(new Event("input", { bubbles: true }));
      box.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);
    assert(enabledFloatPaths, "the multiple float paths option control is missing");
    await page.setInput('[data-option="maximum_multiple_float_paths"]', "2");
    await page.click('[data-schedule-settings-form] button[type="submit"]');
    await page.waitFor(
      `Number(document.querySelector('[data-schedule-settings-form] input[name="record_revision"]')?.value ?? -1) > ${optionsSavedRevision}`,
      "multiple float paths settings revision",
    );
    const floatPathSettingsRevision = await page.evaluate(
      `Number(document.querySelector('[data-schedule-settings-form] input[name="record_revision"]')?.value ?? -1)`,
    );
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length === 14`,
      "snapshot rows with multiple float paths",
      60000,
    );
    const floatPathTable = await page.evaluate(`(() => {
      const table = document.querySelector("[data-run-results] .cp-schedule-result-table");
      return {
        headers: [...table.querySelectorAll("thead th")].map((cell) => cell.textContent.trim()),
        rows: [...table.querySelectorAll("tbody tr")].map((row) => ({
          id: row.children[0]?.textContent.trim() ?? null,
          path: row.querySelector("[data-float-path]")?.textContent.trim() ?? null,
          order: row.querySelector("[data-float-path-order]")?.textContent.trim() ?? null,
        })),
      };
    })()`);
    assert(
      floatPathTable.headers.includes("Float path") && floatPathTable.headers.includes("Float path order"),
      "the result table must expose float path columns when paths are calculated: " +
        JSON.stringify(floatPathTable.headers),
    );
    const pathRows = floatPathTable.rows.filter((row) => row.path && row.path !== "—");
    assert(pathRows.length > 0, "no activity row carried a calculated float path");
    assert(
      pathRows.every((row) => Number(row.path) >= 1 && Number(row.order) >= 1),
      "float path and order must be positive integers: " + JSON.stringify(pathRows.slice(0, 3)),
    );
    await page.scrollTo("#cp-schedule-run");
    await page.screenshot("07g-multiple-float-paths.png");
    EVIDENCE.float_paths = {
      settings_revision: floatPathSettingsRevision,
      headers: floatPathTable.headers,
      rows: pathRows.slice(0, 5),
      source: "multiple float path options -> settings API -> published snapshot -> schedule query",
    };
    record("multiple float paths are calculated and rendered per activity", {
      headers: floatPathTable.headers,
      path_rows: pathRows.length,
    });
    // Restore the seed defaults so later checks keep the original calculations.
    const disabledFloatPaths = await page.evaluate(`(() => {
      const box = document.querySelector('[data-option="multiple_float_paths_enabled"]');
      if (!box) return false;
      box.checked = false;
      box.dispatchEvent(new Event("input", { bubbles: true }));
      box.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);
    assert(disabledFloatPaths, "the multiple float paths option control disappeared");
    await page.setInput('[data-option="maximum_multiple_float_paths"]', "0");
    await page.setInput('[data-option="min_float_to_preserve"]', "0");
    await page.setInput('[data-option="data_date"]', "");
    await page.click('[data-schedule-settings-form] button[type="submit"]');
    await page.waitFor(
      `Number(document.querySelector('[data-schedule-settings-form] input[name="record_revision"]')?.value ?? -1) > ${floatPathSettingsRevision}`,
      "restored schedule options revision",
    );
    EVIDENCE.schedule_options = {
      baseline_hash: baselineOptionHash,
      changed_hash: optionChangedHash,
      saved_revision: optionsSavedRevision,
      persisted: {
        maximum_multiple_float_paths: persistedOptions.body.schedule_options.maximum_multiple_float_paths,
        min_float_to_preserve: persistedOptions.body.schedule_options.min_float_to_preserve,
        data_date: persistedOptions.body.schedule_options.data_date,
      },
      source: "schedule options form -> POST /p6/schedule/settings -> GET -> snapshot publication hash",
    };
    record("typed schedule options persist and bind to the next snapshot hash", {
      baseline_hash: baselineOptionHash,
      changed_hash: optionChangedHash,
      saved_revision: optionsSavedRevision,
    });

    await page.click("[data-run-schedule]");
    await page.waitFor(
      `document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length === 14`,
      "authoritative schedule result rows",
      60000,
    );
    const runStatus = await page.text("[data-run-status]");
    assert(runStatus === "", `schedule run status should be clear, got ${runStatus}`);
    const calculation = await page.evaluate(`(() => {
      const meta = document.querySelector(".cp-schedule-result-meta")?.textContent ?? "";
      const hash = document.querySelector(".cp-schedule-result-meta code")?.textContent.trim() ?? "";
      const rows = Array.from(document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr")).map((row) =>
        Array.from(row.children).map((cell) => cell.textContent.trim())
      );
      const a130 = rows.find((row) => row[0] === "A130");
      const a100 = rows.find((row) => row[0] === "A100");
      return { meta, hash, row_count: rows.length, a130, a100 };
    })()`);
    assert(calculation.hash.length >= 16, "published snapshot hash must be substantial");
    assert(calculation.a130, "A130 must be present in authoritative schedule output");
    assert(
      calculation.a130.every((value) => value.length > 0),
      "A130 authoritative schedule row must be fully populated",
    );
    const gridA130 = await page.evaluate(`(() => {
      const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A130"]');
      return row ? Array.from(row.children).map((cell) => cell.textContent.trim()) : null;
    })()`);
    assert(gridA130, "A130 must remain in the activity grid after calculation");
    await page.scrollTo("#cp-schedule-run");
    await page.screenshot("07-schedule-results.png");
    EVIDENCE.calculation = {
      snapshot_meta: calculation.meta,
      snapshot_hash: calculation.hash,
      row_count: calculation.row_count,
      a130: calculation.a130,
      a100: calculation.a100,
      grid_a130: gridA130,
      source: "POST snapshot + /api/v1/schedule/query (Shared Domain/Calculation Core)",
    };
    record("snapshot publication and Shared Core schedule query return real results", {
      row_count: calculation.row_count,
      hash: calculation.hash,
      a130_start: calculation.a130?.[1],
      a130_finish: calculation.a130?.[2],
    });

    await page.scrollTo("#cp-formula-editor");
    await page.setSelect(
      "#cp-formula-editor [data-formula-field]",
      "activity.total_float",
    );
    await page.setInput(
      "#cp-formula-editor [data-formula-expression]",
      "[activity.duration_percent_complete] / 100",
    );
    await page.click("#cp-formula-editor [data-formula-validate]");
    await page.waitFor(
      `Boolean(document.querySelector("#cp-formula-editor [data-formula-result] .cp-formula-valid"))`,
      "authoritative valid formula result",
    );
    const validFormula = await page.text(
      "#cp-formula-editor [data-formula-result]",
    );
    assert(
      (validFormula ?? "").includes("activity.duration_percent_complete"),
      `valid formula result must list the Shared Core dependency, got ${validFormula}`,
    );
    assert(
      (validFormula ?? "").includes("double"),
      `valid formula result must expose the authoritative result type, got ${validFormula}`,
    );
    await page.screenshot("07b-formula-valid.png");

    await page.setSelect(
      "#cp-formula-editor [data-formula-field]",
      "activity.duration_percent_complete",
    );
    await page.setInput(
      "#cp-formula-editor [data-formula-expression]",
      "[activity.duration_percent_complete] + 1",
    );
    await page.click("#cp-formula-editor [data-formula-validate]");
    await page.waitFor(
      `Boolean(document.querySelector("#cp-formula-editor [data-formula-result] .cp-formula-invalid"))`,
      "authoritative invalid formula result",
    );
    const invalidFormula = await page.text(
      "#cp-formula-editor [data-formula-result]",
    );
    assert(
      (invalidFormula ?? "").includes("FORMULA_SELF_REFERENCE"),
      `invalid formula must report the Shared Core error code, got ${invalidFormula}`,
    );
    assert(
      !(invalidFormula ?? "").includes("Result type"),
      "an invalid formula must not present an invented result type",
    );
    await page.screenshot("07c-formula-invalid.png");

    await page.setSelect(
      "#cp-formula-editor [data-formula-field]",
      "activity.total_float",
    );
    await page.setInput(
      "#cp-formula-editor [data-formula-expression]",
      "[activity.planned_duration] * 2",
    );
    await page.click("#cp-formula-editor [data-formula-validate]");
    await page.waitFor(
      `document.querySelector("#cp-formula-editor [data-formula-result]")?.textContent.includes("UNSUPPORTED_P6_FORMULA_FIELD_TYPE:duration")`,
      "unsupported duration field diagnostic",
    );
    const unsupportedFormula = await page.text(
      "#cp-formula-editor [data-formula-result]",
    );
    assert(
      !(unsupportedFormula ?? "").includes("Result type"),
      "an unsupported field must not present an invented result type",
    );
    EVIDENCE.formula = {
      registry_version: "p6-field-registry.v1",
      valid_expression: "[activity.duration_percent_complete] / 100",
      valid_context_field: "activity.total_float",
      valid_result: validFormula,
      invalid_expression: "[activity.duration_percent_complete] + 1",
      invalid_context_field: "activity.duration_percent_complete",
      invalid_result: invalidFormula,
      unsupported_expression: "[activity.planned_duration] * 2",
      unsupported_error: "UNSUPPORTED_P6_FORMULA_FIELD_TYPE:duration",
      source: "POST /api/projects/{project}/p6/formulas/{registry_version}",
    };
    record("formula editor validates expressions through the Shared Core authority", {
      valid: (validFormula ?? "").includes("Valid expression"),
      error_code: "FORMULA_SELF_REFERENCE",
      invalid_shows_type: (invalidFormula ?? "").includes("Result type"),
      unsupported_code: "UNSUPPORTED_P6_FORMULA_FIELD_TYPE:duration",
      unsupported_shows_type: (unsupportedFormula ?? "").includes("Result type"),
    });

    const interchange = await page.evaluate(
      `(async () => {
        const headers = {
          "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
          "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
          "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
        };
        const exportResponse = await fetch("/api/projects/${PROJECT_ID}/p6/interchange/PRIMAVERA_XML/export", {
          method: "POST",
          headers: { "Content-Type": "application/json", ...headers },
          body: JSON.stringify({
            values: [{ "activity.id": "A130", "activity.name": "Earthworks" }],
            extensions: [{ "p6.primavera.xml.object": "Activity" }],
          }),
        });
        const exported = await exportResponse.json();
        const importResponse = await fetch("/api/projects/${PROJECT_ID}/p6/interchange/PRIMAVERA_XML/import", {
          method: "POST",
          headers: { "Content-Type": "application/xml", ...headers },
          body: exported.document?.data ?? "",
        });
        return {
          export_status: exportResponse.status,
          exported,
          import_status: importResponse.status,
          imported: await importResponse.json(),
        };
      })()`,
      { awaitPromise: true },
    );
    assert(interchange.export_status === 200, "interchange export must succeed");
    assert(
      interchange.exported.format === "PRIMAVERA_XML",
      "export must use the configured provider format",
    );
    assert(
      interchange.exported.document?.encoding === "utf-8",
      "exported document must be UTF-8 text",
    );
    const exportedXml = interchange.exported.document?.data ?? "";
    assert(
      exportedXml.includes("<Id>A130</Id>") &&
        exportedXml.includes("<Name>Earthworks</Name>"),
      "exported XML must carry the mapped activity values",
    );
    assert(interchange.import_status === 200, "interchange import must succeed");
    const importedRow = interchange.imported.rows?.[0];
    assert(importedRow, "import must return the mapped row");
    assert(
      importedRow.values["activity.id"] === "A130" &&
        importedRow.values["activity.name"] === "Earthworks",
      "import must map provider fields back to canonical activity fields",
    );
    assert(
      importedRow.extensions["p6.primavera.xml.object"] === "Activity",
      "provider object identity must be preserved",
    );
    assert(
      Array.isArray(importedRow.warnings) && importedRow.warnings.length === 0,
      "round-trip row must not need loss warnings",
    );
    EVIDENCE.interchange = {
      format: interchange.exported.format,
      export_status: interchange.export_status,
      import_status: interchange.import_status,
      exported_xml: exportedXml,
      imported_row: importedRow,
    };
    record("provider XML interchange round-trip uses persisted mappings and the real codec", {
      format: interchange.exported.format,
      export_status: interchange.export_status,
      import_status: interchange.import_status,
      canonical_values: importedRow.values,
    });

    await page.click('[data-menu="project"]');
    await page.waitFor(
      `document.querySelector("[data-menu='project']")?.getAttribute("aria-current") === "page"`,
      "project surface for interchange",
    );
    await page.scrollTo("#cp-interchange");
    await page.waitForSelector("[data-interchange-export]", "interchange export control");
    const interchangeActivityCount = await page.text(
      "[data-interchange-activity-count]",
    );
    assert(
      interchangeActivityCount === "14 loaded activities",
      `interchange panel must count the loaded activities, got ${interchangeActivityCount}`,
    );
    await page.click("[data-interchange-export]");
    await page.waitFor(
      `Boolean(document.querySelector("[data-interchange-export-result] .cp-interchange-success [data-interchange-download]"))`,
      "server-generated interchange export",
    );
    const interchangeExportStatus = await page.text(
      "[data-interchange-export-status]",
    );
    assert(
      (interchangeExportStatus ?? "").includes("server generated"),
      `export must report the server document, got ${interchangeExportStatus}`,
    );
    const exportedUiXml = await page.evaluate(
      `(async () => {
        const link = document.querySelector("[data-interchange-download]");
        if (!link) return null;
        const response = await fetch(link.href);
        return await response.text();
      })()`,
      { awaitPromise: true },
    );
    assert(exportedUiXml, "the download link must expose the exported document");
    assert(
      (exportedUiXml.match(/<Activity>/g) ?? []).length === 14,
      "the exported document must carry every loaded activity",
    );
    assert(
      exportedUiXml.includes("<Id>A100</Id>") &&
        exportedUiXml.includes("<Name>Project kickoff</Name>"),
      "the exported document must carry canonical activity values",
    );
    assert(
      !(await page.text("#cp-interchange")).includes("Oracle") &&
        !(await page.text("#cp-interchange")).includes("Primavera"),
      "the interchange surface must not expose third-party branding",
    );
    await page.screenshot("07d-interchange-export.png");

    await page.setInput("[data-interchange-input]", exportedUiXml);
    await page.click("[data-interchange-import]");
    await page.waitFor(
      `document.querySelectorAll("[data-interchange-import-result] tbody tr").length === 14`,
      "round-trip mapped import rows",
    );
    const interchangeImportStatus = await page.text(
      "[data-interchange-import-status]",
    );
    assert(
      (interchangeImportStatus ?? "").includes("14 rows mapped"),
      `import must report all mapped rows, got ${interchangeImportStatus}`,
    );
    const firstImportedRow = await page.text(
      "[data-interchange-import-result] tbody tr:first-child",
    );
    assert(
      (firstImportedRow ?? "").includes("A100") &&
        (firstImportedRow ?? "").includes("Project kickoff"),
      `the first mapped row must expose canonical values, got ${firstImportedRow}`,
    );
    await page.screenshot("07e-interchange-import.png");

    await page.setInput("[data-interchange-input]", "<not-a-provider-document>");
    await page.click("[data-interchange-import]");
    await page.waitFor(
      `Boolean(document.querySelector("[data-interchange-import-result] .cp-interchange-error"))`,
      "explicit invalid document error",
    );
    const invalidInterchange = await page.text(
      "[data-interchange-import-result]",
    );
    assert(
      (invalidInterchange ?? "").includes("INVALID_XML"),
      `invalid documents must surface the server code, got ${invalidInterchange}`,
    );
    assert(
      (await page.count("[data-interchange-import-result] tbody tr")) === 0,
      "an invalid document must not display fabricated rows",
    );
    await page.screenshot("07f-interchange-invalid.png");
    EVIDENCE.interchange_ui = {
      activity_count: interchangeActivityCount,
      export_status: interchangeExportStatus,
      download_rows: (exportedUiXml.match(/<Activity>/g) ?? []).length,
      import_status: interchangeImportStatus,
      first_imported_row: firstImportedRow,
      invalid_document: invalidInterchange,
      source: "project import/export panel over the authenticated API",
    };
    record("project panel exports and re-imports every activity through the server codec", {
      activity_count: interchangeActivityCount,
      export_status: interchangeExportStatus,
      import_status: interchangeImportStatus,
      invalid_document_row_count: await page.count(
        "[data-interchange-import-result] tbody tr",
      ),
    });

    await page.click('[data-menu="schedule"]');
    await page.waitFor(
      `document.querySelector("[data-menu='schedule']")?.getAttribute("aria-current") === "page"`,
      "schedule surface after interchange",
    );

    const capacity = await page.evaluate(
      `(async () => {
        const headers = {
          "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
          "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
          "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
        };
        const listResponse = await fetch("/api/projects/${PROJECT_ID}/p6/resource-capacities", {
          headers,
        });
        const listed = await listResponse.json();
        const profileResponse = await fetch(
          "/api/projects/${PROJECT_ID}/p6/resource-capacities/RPS-CIVIL-CREW",
          { headers },
        );
        const profile = await profileResponse.json();
        const missingResponse = await fetch(
          "/api/projects/${PROJECT_ID}/p6/resource-capacities/UNREGISTERED-RESOURCE",
          { headers },
        );
        const missing = await missingResponse.json();
        return {
          list_status: listResponse.status,
          listed,
          profile_status: profileResponse.status,
          profile,
          missing_status: missingResponse.status,
          missing,
        };
      })()`,
      { awaitPromise: true },
    );
    assert(capacity.list_status === 200, "capacity list must be readable");
    assert(
      capacity.listed.contract_version === "p6-resource-capacity-read-api.v1",
      "capacity list must use the typed read contract",
    );
    assert(
      capacity.listed.capacities?.length === 3,
      "RPS-CIVIL-CREW must expose the two fixture ceilings and the appended effective change",
    );
    const [earlyCeiling, lateCeiling, latestCeiling] = capacity.listed.capacities;
    assert(
      earlyCeiling.capacity.max_units === "8" &&
        earlyCeiling.capacity.unit_basis === "day" &&
        earlyCeiling.capacity.hours_per_time_period === "8" &&
        earlyCeiling.capacity.effective_to === "2026-10-14",
      "first ceiling must be an explicit 8/day segment with an end date",
    );
    assert(
      lateCeiling.capacity.max_units === "12" &&
        lateCeiling.capacity.effective_from === "2026-10-15" &&
        lateCeiling.capacity.effective_to === "2026-10-31",
      "the prior open ceiling must be closed the day before the new segment",
    );
    assert(
      latestCeiling.capacity.max_units === "10" &&
        latestCeiling.capacity.effective_from === "2026-11-01" &&
        latestCeiling.capacity.effective_to === null &&
        latestCeiling.capacity.source === "manual-entry:preview-planner",
      "the appended change must be an authenticated 10/day open-ended segment",
    );
    assert(
      new Set(
        capacity.listed.capacities.map((item) => item.capacity.identity),
      ).size === 3 &&
        latestCeiling.capacity.identity.length === 64,
      "each ceiling segment must carry a distinct content identity",
    );
    assert(
      capacity.profile_status === 200 &&
        capacity.profile.status === "REGISTERED" &&
        capacity.profile.segments?.length === 3,
      "capacity profile must resolve the registered effective-dated profile",
    );
    assert(
      capacity.missing_status === 404 &&
        capacity.missing.code === "RESOURCE_CAPACITY_NOT_REGISTERED",
      "an unregistered ceiling must fail closed instead of assuming a value",
    );
    EVIDENCE.resource_capacity = {
      contract_version: capacity.listed.contract_version,
      list_status: capacity.list_status,
      profile_status: capacity.profile_status,
      segments: capacity.profile.segments,
      missing_status: capacity.missing_status,
      missing_code: capacity.missing.code,
      source: "GET /p6/resource-capacities over persisted typed capacity segments",
    };
    record("typed resource Max Units/Time read resolves effective-dated registered ceilings", {
      list_status: capacity.list_status,
      profile_status: capacity.profile_status,
      segment_count: capacity.profile.segments?.length,
      first_max_units: earlyCeiling.capacity.max_units,
      second_max_units: lateCeiling.capacity.max_units,
      latest_max_units: latestCeiling.capacity.max_units,
      unregistered_status: capacity.missing_status,
    });

    const languageSelectorPresent = await page.evaluate(
      `Boolean(document.querySelector(".cp-titlebar [data-workspace-language]"))`,
    );
    assert(languageSelectorPresent, "workspace language selector must sit in the top bar");
    const selectionBeforeLanguage = await page.evaluate(`(() => ({
      activity: document.querySelector('#cp-activity-grid tbody tr[aria-selected="true"]')?.dataset.activityId ?? null,
      details: document.querySelector("#cp-details .cp-detail-selected")?.textContent.trim() ?? null,
      menu: document.querySelector('[data-nav-flyout] button[data-menu][aria-current="page"]')?.dataset.menu ?? null,
      project: document.querySelector(".cp-titlebar-context")?.textContent.trim() ?? null,
    }))()`);
    const selectWorkspaceLocale = async (locale) => {
      await page.evaluate(`(() => {
        const select = document.querySelector("[data-workspace-language]");
        if (!select) throw new Error("WORKSPACE_LANGUAGE_SELECTOR_MISSING");
        select.value = ${JSON.stringify(locale)};
        select.dispatchEvent(new Event("change", { bubbles: true }));
      })()`);
    };
    const languageDraftArmed = await page.evaluate(`(() => {
      const field = document.querySelector("[data-wbs-create-form] input[name='code']");
      if (!field) return false;
      field.value = "DRAFT-LANG";
      return field.value === "DRAFT-LANG";
    })()`);
    assert(languageDraftArmed, "an unsaved workspace draft must be available before the language switch");
    await selectWorkspaceLocale("fa");
    await page.waitFor(
      `document.querySelector(".cp-workspace")?.getAttribute("dir") === "rtl"`,
      "Persian RTL workspace",
    );
    const faMenu = await page.evaluate(
      `Array.from(document.querySelectorAll("[data-nav-flyout] button[data-menu]")).find((button) => button.dataset.menu === "schedule")?.textContent.trim()`,
    );
    assert(faMenu === "زمان‌بندی", "Persian menu label must render");
    const faFilter = await page.evaluate(
      `document.querySelector("[data-activity-filter]")?.getAttribute("placeholder")`,
    );
    assert(faFilter && /[\u0600-\u06FF]/.test(faFilter), "Persian filter placeholder must render");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 14`,
      "Persian workspace keeps activity rows",
    );
    await page.scrollTo("#cp-activity-grid");
    await page.screenshot("08-persian-rtl.png");
    record("Persian/RTL surface renders persisted project data", {
      schedule_label: faMenu,
      filter_placeholder: faFilter,
    });

    await selectWorkspaceLocale("de");
    await page.waitFor(
      `document.documentElement.lang === "de" && document.querySelector(".cp-workspace")?.getAttribute("dir") === "ltr"`,
      "German LTR workspace",
    );
    const deMenu = await page.evaluate(
      `Array.from(document.querySelectorAll("[data-nav-flyout] button[data-menu]")).find((button) => button.dataset.menu === "schedule")?.textContent.trim()`,
    );
    assert(deMenu === "Terminplan", "German menu label must render");
    const deGridHeader = await page.evaluate(
      `document.querySelector("#cp-activity-grid thead th[data-column-id='activity.id']")?.textContent.trim()`,
    );
    assert(deGridHeader === "Aktivitäts-ID", "German column header must render");
    await page.screenshot("08b-german-ltr.png");
    record("German workspace switches without leaving the workspace", {
      schedule_label: deMenu,
      column_header: deGridHeader,
    });

    await selectWorkspaceLocale("zh");
    await page.waitFor(
      `document.documentElement.lang === "zh" && document.querySelector(".cp-workspace")?.getAttribute("dir") === "ltr"`,
      "Chinese LTR workspace",
    );
    const zhMenu = await page.evaluate(
      `Array.from(document.querySelectorAll("[data-nav-flyout] button[data-menu]")).find((button) => button.dataset.menu === "schedule")?.textContent.trim()`,
    );
    assert(zhMenu === "进度计划", "Chinese menu label must render");
    await page.screenshot("08c-chinese-ltr.png");
    record("Chinese workspace switches without leaving the workspace", { schedule_label: zhMenu });

    await selectWorkspaceLocale("en");
    await page.waitFor(
      `document.documentElement.lang === "en" && document.querySelector(".cp-workspace")?.getAttribute("dir") === "ltr"`,
      "English LTR workspace",
    );

    const selectionAfterLanguage = await page.evaluate(`(() => ({
      activity: document.querySelector('#cp-activity-grid tbody tr[aria-selected="true"]')?.dataset.activityId ?? null,
      details: document.querySelector("#cp-details .cp-detail-selected")?.textContent.trim() ?? null,
      menu: document.querySelector('[data-nav-flyout] button[data-menu][aria-current="page"]')?.dataset.menu ?? null,
      project: document.querySelector(".cp-titlebar-context")?.textContent.trim() ?? null,
    }))()`);
    assert(
      selectionAfterLanguage.activity === selectionBeforeLanguage.activity &&
        selectionAfterLanguage.details === selectionBeforeLanguage.details &&
        selectionAfterLanguage.menu === selectionBeforeLanguage.menu &&
        selectionAfterLanguage.project === selectionBeforeLanguage.project,
      "language switching must preserve the project, active menu and activity selection: " +
        JSON.stringify({ before: selectionBeforeLanguage, after: selectionAfterLanguage }),
    );
    const languageDraftAfter = await page.evaluate(
      `document.querySelector("[data-wbs-create-form] input[name='code']")?.value ?? null`,
    );
    assert(
      languageDraftAfter === "DRAFT-LANG",
      "language switching must keep unsaved editor values: " + JSON.stringify({ languageDraftAfter }),
    );
    await page.evaluate(
      `document.querySelectorAll("[data-wbs-create-form] input").forEach((input) => { input.value = ""; })`,
    );
    record("language switching preserves project, menu, activity selection and unsaved drafts", {
      ...selectionAfterLanguage,
      unsaved_draft: languageDraftAfter,
    });

    // The full-screen key is workspace-only. While active its label and icon
    // return to the main view, and the work area keeps its reference geometry.
    await page.evaluate("window.scrollTo(0, 0)");
    await page.evaluate(`document.querySelector("[data-fullscreen-toggle]")?.scrollIntoView({ block: "nearest", inline: "nearest" })`);
    const mainBeforeFullscreen = await page.evaluate(
      `JSON.stringify(document.querySelector(".cp-main")?.getBoundingClientRect().toJSON() ?? null)`,
    );
    // Chrome denies a fullscreen request from an unfocused window with
    // "TypeError: not granted" even under a trusted click, and this machine can
    // keep other browser windows in front. Focus the test page first.
    await page.cdp.send("Page.bringToFront");
    await sleep(400);
    await page.realClick("[data-fullscreen-toggle]");
    await page.waitFor(`Boolean(document.fullscreenElement)`, "workspace enters full screen", 6000);
    // The fullscreen element appears before the toolbar reacts to the
    // fullscreenchange event on a loaded CI runner; wait for the UI state the
    // assertion below is about instead of racing the event loop.
    await page.waitFor(
      `document.querySelector("[data-fullscreen-toggle]")?.getAttribute("aria-pressed") === "true"`,
      "full-screen toggle reflects the active state",
      6000,
    );
    const fullscreenActive = await page.evaluate(`(() => {
      const toggle = document.querySelector("[data-fullscreen-toggle]");
      const button = document.querySelector('[data-tool-rail="right"] [data-tool-command-id="action.assistant"]');
      const scroller = button?.closest(".cp-tool-rail-scroll");
      const initialScroll = scroller?.scrollTop ?? 0;
      if (button && scroller) button.scrollIntoView({ block: "nearest", inline: "nearest" });
      const launcher = button?.getBoundingClientRect();
      const state = {
        label: toggle?.querySelector(".cp-toolbar-label")?.textContent.trim() ?? null,
        title: toggle?.getAttribute("title") ?? null,
        pressed: toggle?.getAttribute("aria-pressed") ?? null,
        main: JSON.stringify(document.querySelector(".cp-main")?.getBoundingClientRect().toJSON() ?? null),
        assistantVisible: Boolean(launcher && launcher.width > 0 && launcher.height > 0 && launcher.top >= 0 && launcher.bottom <= innerHeight),
        element: document.fullscreenElement?.tagName ?? null,
      };
      if (scroller) scroller.scrollTop = initialScroll;
      return state;
    })()`);
    assert(
      fullscreenActive.element === "HTML" &&
        fullscreenActive.label === "Return to Main View" &&
        /main workspace view/i.test(fullscreenActive.title ?? "") &&
        fullscreenActive.pressed === "true" &&
        fullscreenActive.main === mainBeforeFullscreen &&
        fullscreenActive.assistantVisible,
      "full screen must expose the return label, keep the work area and keep the assistant reachable: " +
        JSON.stringify(fullscreenActive),
    );
    await page.screenshot("09a-fullscreen-return-action.png");
    await page.realClick("[data-fullscreen-toggle]");
    await page.waitFor(`!document.fullscreenElement`, "workspace leaves full screen", 6000);
    await page.waitFor(
      `document.querySelector("[data-fullscreen-toggle] .cp-toolbar-label")?.textContent.trim() === "Full Screen"`,
      "full-screen label returns to its default",
    );
    const fullscreenExited = await page.evaluate(`(() => ({
      label: document.querySelector("[data-fullscreen-toggle] .cp-toolbar-label")?.textContent.trim() ?? null,
      pressed: document.querySelector("[data-fullscreen-toggle]")?.getAttribute("aria-pressed") ?? null,
      main: JSON.stringify(document.querySelector(".cp-main")?.getBoundingClientRect().toJSON() ?? null),
    }))()`);
    assert(
      fullscreenExited.label === "Full Screen" &&
        fullscreenExited.pressed === "false" &&
        fullscreenExited.main === mainBeforeFullscreen,
      "leaving full screen must restore the exact previous normal view: " + JSON.stringify(fullscreenExited),
    );
    record("full-screen activates and returns to the identical normal view", {
      active: fullscreenActive.label,
      returned: fullscreenExited.label,
      geometry_unchanged: fullscreenExited.main === mainBeforeFullscreen,
    });

    // The workspace assistant panel is an overlay: opening it must not resize
    // the table, Gantt or details pane, and closing it must only hide the chat.
    const assistantLayout = await page.evaluate(`(() => {
      const chat = document.querySelector("#cp-ai-assistant-chat");
      if (chat) chat.open = false;
      const main = document.querySelector(".cp-main")?.getBoundingClientRect();
      const grid = document.querySelector("#cp-activity-grid")?.getBoundingClientRect();
      const gantt = document.querySelector(".cp-gantt-chart")?.getBoundingClientRect();
      return { main: main?.toJSON(), grid: grid?.toJSON(), gantt: gantt?.toJSON() };
    })()`);
    await page.evaluate(`document.querySelector('[data-tool-rail="right"] [data-tool-command-id="action.assistant"]').click()`);
    const assistantOpened = await page.waitFor(`(() => {
      const chat = document.querySelector("#cp-ai-assistant-chat");
      if (!chat || !chat.open) return null;
      const rect = chat.getBoundingClientRect();
      const main = document.querySelector(".cp-main")?.getBoundingClientRect();
      const grid = document.querySelector("#cp-activity-grid")?.getBoundingClientRect();
      const gantt = document.querySelector(".cp-gantt-chart")?.getBoundingClientRect();
      return {
        main: main?.toJSON(), grid: grid?.toJSON(), gantt: gantt?.toJSON(),
        insideViewport: rect.left >= -1 && rect.right <= innerWidth + 1 && rect.top >= -1 && rect.bottom <= innerHeight + 1,
        panelIsOverlay: ["absolute", "fixed"].includes(getComputedStyle(chat).position),
      };
    })()`, "workspace assistant panel opens as an overlay", 6000);
    assert(
      JSON.stringify(assistantOpened.main) === JSON.stringify(assistantLayout.main) &&
        JSON.stringify(assistantOpened.grid) === JSON.stringify(assistantLayout.grid) &&
        JSON.stringify(assistantOpened.gantt) === JSON.stringify(assistantLayout.gantt) &&
        assistantOpened.insideViewport &&
        assistantOpened.panelIsOverlay,
      "the assistant must overlay the workspace without resizing it: " +
        JSON.stringify({ before: assistantLayout, after: assistantOpened }),
    );
    await page.screenshot("09b-assistant-overlay.png");
    await page.evaluate(`document.querySelector('[data-tool-rail="right"] [data-tool-command-id="action.assistant"]').click()`);
    await page.waitFor(
      `document.querySelector("#cp-ai-assistant-chat")?.open === false`,
      "assistant overlay closes without touching the workspace",
    );
    const assistantClosed = await page.evaluate(`(() => ({
      main: JSON.stringify(document.querySelector(".cp-main")?.getBoundingClientRect().toJSON() ?? null),
      grid: JSON.stringify(document.querySelector("#cp-activity-grid")?.getBoundingClientRect().toJSON() ?? null),
    }))()`);
    assert(
      assistantClosed.main === JSON.stringify(assistantLayout.main) &&
        assistantClosed.grid === JSON.stringify(assistantLayout.grid),
      "closing the assistant must leave the workspace geometry untouched",
    );
    record("assistant opens and closes as an overlay without resizing the workspace", {
      panel_inside_viewport: assistantOpened.insideViewport,
      geometry_unchanged: true,
    });

    // The tools drawer is a floating overlay too; the table and Gantt keep
    // their widths while it is open and its close control restores the view.
    // The command strip is gone, so the drawer opens from its real left-rail
    // Tools action.
    await page.evaluate("window.scrollTo(0, 0)");
    await page.evaluate(`(() => {
      const drawer = document.querySelector("[data-tools-drawer]");
      if (drawer && drawer.hidden) document.querySelector('[data-rail-action="tools"]')?.click();
    })()`);
    await page.waitFor(
      `!document.querySelector("[data-tools-drawer]")?.hidden`,
      "tools drawer opens",
    );
    const drawerState = await page.evaluate(`(() => {
      const drawer = document.querySelector("[data-tools-drawer]");
      const rect = drawer?.getBoundingClientRect();
      return {
        main: JSON.stringify(document.querySelector(".cp-main")?.getBoundingClientRect().toJSON() ?? null),
        grid: JSON.stringify(document.querySelector("#cp-activity-grid")?.getBoundingClientRect().toJSON() ?? null),
        insideViewport: Boolean(rect && rect.left >= -1 && rect.right <= innerWidth + 1 && rect.top >= -1 && rect.bottom <= innerHeight + 1),
        position: drawer ? getComputedStyle(drawer).position : null,
      };
    })()`);
    await page.screenshot("09c-tools-drawer.png");
    assert(
      drawerState.main === JSON.stringify(assistantLayout.main) &&
        drawerState.grid === JSON.stringify(assistantLayout.grid) &&
        drawerState.insideViewport &&
        ["absolute", "fixed"].includes(drawerState.position ?? ""),
      "the tools drawer must float over the unchanged work area: " + JSON.stringify(drawerState),
    );
    await page.click("[data-tools-close]");
    await page.waitFor(
      `document.querySelector("[data-tools-drawer]")?.hidden === true`,
      "tools drawer closes",
    );
    record("tools drawer floats over the table and Gantt without reflow", drawerState);

    // Activity details are bound to the real selected row, not to placeholder
    // text. Switching rows replaces every general field, and the status tab
    // reports the same authoritative cells as the grid.
    await page.evaluate("window.scrollTo(0, 0)");
    await page.evaluate(`(() => {
      if (document.querySelector("[data-nav-flyout]")?.hidden) document.querySelector("[data-nav-flyout-toggle]")?.click();
      return true;
    })()`);
    await page.waitFor(`document.querySelector("[data-nav-flyout]")?.hidden === false`, "navigation flyout opens");
    await page.click('[data-nav-flyout] button[data-menu="schedule"]');
    await page.waitFor(
      `document.querySelector('[data-nav-flyout] button[data-menu="schedule"]')?.getAttribute("aria-current") === "page"`,
      "schedule workspace for real activity details",
    );
    const activityIds = await page.evaluate(
      `Array.from(document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")).map((row) => row.dataset.activityId)`,
    );
    assert(activityIds.length >= 2, "activity details need at least two persisted rows");
    const readDetails = async () => page.evaluate(`(() => {
      const row = document.querySelector('#cp-activity-grid tbody tr[aria-selected="true"]');
      const cells = row ? Object.fromEntries(Array.from(row.querySelectorAll("td[data-column-id]")).map((td) => [td.dataset.columnId, td.textContent.trim()])) : {};
      const panel = document.querySelector("#cp-details [data-detail-panel]:not([hidden])");
      const fields = Object.fromEntries(Array.from(panel?.querySelectorAll(".cp-detail-field") ?? []).map((field) => [
        field.querySelector(".cp-detail-label")?.textContent.trim(),
        field.querySelector(".cp-detail-value")?.textContent.trim(),
      ]));
      // Version 26 carries the activity ID and name in the details identity
      // header, not inside the General tab body.
      const identity = Object.fromEntries(Array.from(document.querySelectorAll("#cp-details .cp-detail-identity-field")).map((field) => [
        field.querySelector(".cp-detail-label")?.textContent.trim(),
        field.querySelector(".cp-detail-value")?.textContent.trim(),
      ]));
      let band = row?.previousElementSibling ?? null;
      while (band && !band.matches("[data-wbs-row]")) band = band.previousElementSibling;
      const bandLabel = band ? band.getAttribute("aria-label") ?? "" : "";
      return { id: row?.dataset.activityId ?? null, cells, fields, identity, bandLabel, detailsId: document.querySelector("#cp-details .cp-detail-selected")?.textContent.trim() ?? null };
    })()`);
    await page.click(`#cp-activity-grid tbody tr[data-activity-id="${activityIds[0]}"]`);
    await page.waitFor(
      `document.querySelector("#cp-details .cp-detail-selected")?.textContent.trim() === ${JSON.stringify(activityIds[0])}`,
      "details follow the first selected activity",
    );
    await page.click('[data-detail-tab="general"]');
    const firstDetails = await readDetails();
    // Version 26 keeps status out of the General tab and in the Status tab,
    // and carries the activity identity in the details header. Each assertion
    // below therefore reads the authoritative Activity Master record or the
    // WBS band that produced the selected row.
    const readActivityApi = async (id) => page.evaluate(
      `(async () => {
        const response = await fetch("/api/projects/${PROJECT_ID}/p6/activities/" + encodeURIComponent(${JSON.stringify(id)}), {
          headers: {
            "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
            "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
            "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
          },
        });
        const body = await response.json().catch(() => null);
        return { status: response.status, activity: body?.activity ?? null };
      })()`,
      { awaitPromise: true },
    );
    const firstActivityApi = await readActivityApi(activityIds[0]);
    const bandName = firstDetails.bandLabel.replace(/^\S+\s+/, "").trim();
    assert(
      firstDetails.id === activityIds[0] &&
        firstDetails.detailsId === activityIds[0] &&
        firstDetails.identity.Activity === firstDetails.cells["activity.id"] &&
        firstDetails.identity["Activity Name"] === firstDetails.cells["activity.name"] &&
        firstActivityApi.status === 200 &&
        firstDetails.fields["Activity Type"] === firstActivityApi.activity?.activity_type &&
        firstDetails.fields.WBS !== "Not available" &&
        (bandName.length === 0 || (firstDetails.fields.WBS ?? "").includes(bandName)),
      "general details must show the selected activity's persisted facts: " + JSON.stringify({ firstDetails, firstActivityApi }),
    );
    await page.click(`#cp-activity-grid tbody tr[data-activity-id="${activityIds[1]}"]`);
    await page.waitFor(
      `document.querySelector("#cp-details .cp-detail-selected")?.textContent.trim() === ${JSON.stringify(activityIds[1])}`,
      "details follow the second selected activity",
    );
    const secondDetails = await readDetails();
    assert(
      secondDetails.id === activityIds[1] &&
        secondDetails.detailsId === activityIds[1] &&
        secondDetails.identity.Activity === secondDetails.cells["activity.id"] &&
        secondDetails.identity["Activity Name"] === secondDetails.cells["activity.name"] &&
        secondDetails.identity["Activity Name"] !== firstDetails.identity["Activity Name"],
      "activity details must not leak the previous activity: " + JSON.stringify({ first: firstDetails, second: secondDetails }),
    );
    const secondActivityApi = await readActivityApi(activityIds[1]);
    await page.click('[data-detail-tab="status"]');
    const statusDetails = await readDetails();
    assert(
      secondActivityApi.status === 200 &&
        statusDetails.fields["Percent Complete"] === secondDetails.cells["activity.duration_percent_complete"] &&
        statusDetails.fields["Actual Start"] === (secondActivityApi.activity?.actual_start ?? "Not available") &&
        statusDetails.fields["Actual Finish"] === (secondActivityApi.activity?.actual_finish ?? "Not available"),
      "status details must reflect the same authoritative cells as the grid: " + JSON.stringify({ statusDetails, secondActivityApi }),
    );
    await page.screenshot("09d-activity-details.png");
    record("activity details bind real selected facts without leaking between rows", {
      first: firstDetails.id,
      second: secondDetails.id,
      status_fields: {
        percent_complete: statusDetails.fields["Percent Complete"],
        actual_start: statusDetails.fields["Actual Start"],
        actual_finish: statusDetails.fields["Actual Finish"],
      },
    });
    await page.click('[data-detail-tab="general"]');

    // A constraint is a scheduling input. The Activity Details Status tab
    // persists it through the constraint API and the next published schedule
    // must move the constrained activity without any browser date math.
    await page.click('#cp-activity-grid tbody tr[data-activity-id="A140"]');
    await page.waitFor(
      `document.querySelector("#cp-details .cp-detail-selected")?.textContent.trim() === "A140"`,
      "A140 selected for the constraint editor",
    );
    await page.click('[data-detail-tab="status"]');
    await page.waitFor(
      `Boolean(document.querySelector('[data-details-form="constraints"]'))`,
      "constraint editor loads for A140",
    );
    const constraintsBefore = await page.evaluate(`(() => ({
      rows: Array.from(document.querySelectorAll("[data-constraint-row]")).map((row) => row.textContent.trim()),
      options: Array.from(document.querySelectorAll('#detail-form-constraints-type option')).map((option) => [option.value, option.textContent.trim()]),
    }))()`);
    assert(
      constraintsBefore.rows.length === 0 && constraintsBefore.options.length === 6,
      "A140 must start without a stored constraint and the editor must offer all six typed values: " + JSON.stringify(constraintsBefore),
    );
    await page.setSelect('#detail-form-constraints-type', "START_NO_EARLIER_THAN");
    await page.setInput('#detail-form-constraints-date', "2026-10-20");
    await page.click('[data-details-form="constraints"] button[type="submit"]');
    await page.waitFor(
      `(() => {
        const row = document.querySelector("[data-constraint-row]");
        const message = document.querySelector('[data-details-form="constraints"] [data-details-form-message]');
        return Boolean(row) && row.textContent.includes("2026-10-20") && /Saved/.test(message?.textContent ?? "");
      })()`,
      "constraint saved and reloaded from the constraint API",
    );
    const readConstraints = async () => page.evaluate(
      `(async () => {
        const response = await fetch("/api/projects/${PROJECT_ID}/p6/constraints", {
          headers: {
            "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
            "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
            "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
          },
        });
        const body = await response.json().catch(() => null);
        return { status: response.status, constraints: body?.constraints ?? [] };
      })()`,
      { awaitPromise: true },
    );
    const storedConstraints = await readConstraints();
    const storedConstraint = storedConstraints.constraints.find((item) => item.constraint?.activity_id === "A140");
    assert(
      storedConstraints.status === 200 &&
        storedConstraint?.constraint?.constraint_type === "START_NO_EARLIER_THAN" &&
        storedConstraint?.constraint?.constraint_date === "2026-10-20" &&
        storedConstraint?.constraint?.record_revision === 1,
      "the constraint API must return the exact stored semantic and date: " + JSON.stringify(storedConstraints),
    );
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `(() => {
        const rows = Array.from(document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr")).map((row) => Array.from(row.children).map((cell) => cell.textContent.trim()));
        const a140 = rows.find((row) => row[0] === "A140");
        return rows.length === 14 && Boolean(a140) && a140[1] >= "2026-10-20";
      })()`,
      "constrained authoritative schedule start",
      60000,
    );
    const constrainedRun = await page.evaluate(`(() => {
      const rows = Array.from(document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr")).map((row) => Array.from(row.children).map((cell) => cell.textContent.trim()));
      const a140 = rows.find((row) => row[0] === "A140") ?? null;
      return { rows: rows.length, a140 };
    })()`);
    await page.scrollTo('[data-details-form="constraints"]');
    await page.screenshot("07h-constraint-editor.png");
    assert(
      constrainedRun.rows === 14 && constrainedRun.a140?.[1] >= "2026-10-20",
      "the published schedule must honor START_NO_EARLIER_THAN in the shared core: " + JSON.stringify(constrainedRun),
    );
    await page.waitFor(
      `Boolean(document.querySelector("[data-schedule-check]"))`,
      "schedule check panel for the constrained run",
    );
    const checkWhileConstrained = await page.evaluate(`(() => {
      const section = document.querySelector("[data-schedule-check]");
      const rules = Array.from(section?.querySelectorAll("tr[data-check-rule]") ?? []).map((row) => ({
        rule: row.dataset.checkRule,
        severity: row.dataset.checkSeverity,
        count: Number(row.dataset.checkCount),
      }));
      // An analysis the engine declared but could not run leaves the rule table and appears
      // here instead, so it can never be mistaken for a zero-count clean condition.
      const notRun = Array.from(section?.querySelectorAll("li[data-check-not-run]") ?? []).map((item) => ({
        rule: item.dataset.checkNotRun,
        reason: item.textContent.trim(),
      }));
      const constraints = Array.from(section?.querySelectorAll('[data-check-finding][data-check-rule="ACTIVITY_CONSTRAINT"]') ?? []).map((item) => item.textContent.trim());
      return { rules, notRun, constraints, total: Number(section?.querySelector("[data-check-total]")?.dataset.checkTotal ?? -1) };
    })()`);
    assert(
      // Fifteen, not the thirteen this witness carried before: Help's Large Float and Large
      // Durations analyses (engineering-v26 pages.txt:30719-30733) are declared now and sit in
      // `not_run` on this run too, because the constraint scenario sends no threshold of its own.
      // Same accounting as the schedule-check assertion below, which the same unit moved.
      checkWhileConstrained.rules.length + checkWhileConstrained.notRun.length === 15 &&
        checkWhileConstrained.total === checkWhileConstrained.rules.reduce((sum, rule) => sum + rule.count, 0) &&
        checkWhileConstrained.constraints.some((text) => text.includes("A140")),
      "the schedule check must list every condition and reflect the stored constraint without rewriting the schedule: " + JSON.stringify(checkWhileConstrained),
    );
    await page.click("[data-constraint-delete]");
    await page.waitFor(
      `document.querySelectorAll("[data-constraint-row]").length === 0`,
      "constraint removed through the constraint API",
    );
    const afterDelete = await readConstraints();
    assert(
      afterDelete.status === 200 &&
        afterDelete.constraints.every((item) => item.constraint?.activity_id !== "A140"),
      "the removed constraint must no longer be stored: " + JSON.stringify(afterDelete),
    );
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `(() => {
        const rows = Array.from(document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr")).map((row) => Array.from(row.children).map((cell) => cell.textContent.trim()));
        const a140 = rows.find((row) => row[0] === "A140");
        return rows.length === 14 && Boolean(a140) && a140[1] < "2026-10-20";
      })()`,
      "schedule reverts after constraint removal",
      60000,
    );
    await page.waitFor(
      `Boolean(document.querySelector("[data-schedule-check]"))`,
      "schedule check panel after the final run",
    );
    const scheduleCheck = await page.evaluate(`(() => {
      const section = document.querySelector("[data-schedule-check]");
      const rules = Array.from(section?.querySelectorAll("tr[data-check-rule]") ?? []).map((row) => ({
        rule: row.dataset.checkRule,
        severity: row.dataset.checkSeverity,
        count: Number(row.dataset.checkCount),
      }));
      const notRun = Array.from(section?.querySelectorAll("li[data-check-not-run]") ?? []).map((item) => ({
        rule: item.dataset.checkNotRun,
        reason: item.textContent.trim(),
      }));
      const findings = Array.from(section?.querySelectorAll("[data-check-finding]") ?? []).map((item) => ({
        rule: item.dataset.checkRule,
        severity: item.dataset.checkSeverity,
        text: item.textContent.trim(),
      }));
      // Which activity each finding offers to jump to. Help's Logic analysis names the activity, so
      // the served claim about it is this target, not the row's prose.
      const focusTargets = Array.from(section?.querySelectorAll("[data-check-focus]") ?? []).map((button) => ({
        activity: button.dataset.checkFocus,
        rule: button.dataset.checkRule,
      }));
      return {
        rules,
        notRun,
        findings,
        total: Number(section?.querySelector("[data-check-total]")?.dataset.checkTotal ?? -1),
        openStart: focusTargets.filter((item) => item.rule === "OPEN_START").map((item) => item.activity),
        openFinish: focusTargets.filter((item) => item.rule === "OPEN_FINISH").map((item) => item.activity),
        constraintFindings: findings.filter((item) => item.rule === "ACTIVITY_CONSTRAINT").length,
      };
    })()`);
    assert(
      // Fifteen declared analyses: the thirteen this witness carried before, plus Help's Large Float
      // and Large Durations (engineering-v26 pages.txt:30719-30733), which sit in `not_run` here
      // because this panel never sends a threshold of its own.
      scheduleCheck.rules.length + scheduleCheck.notRun.length === 15 &&
        scheduleCheck.total === scheduleCheck.rules.reduce((sum, rule) => sum + rule.count, 0) &&
        scheduleCheck.rules.find((rule) => rule.rule === "NEGATIVE_LAG")?.count === 0 &&
        // Help's Logic analysis (engineering-v26 pages.txt:34419-34423, printed p. 124 of 187) leaves
        // completed activities out of the analysis and does not require a started activity to have a
        // predecessor, so the network's only predecessor-less activity - the completed kickoff A100 -
        // is no longer an open-start finding. That exemption has to be visible as an absence here, in
        // the same breath as the two open ends the analysis must still name and offer to jump to.
        scheduleCheck.rules.find((rule) => rule.rule === "OPEN_START")?.count === 0 &&
        scheduleCheck.openStart.length === 0 &&
        scheduleCheck.openFinish.includes("A170") &&
        scheduleCheck.openFinish.includes("A210") &&
        scheduleCheck.constraintFindings === 0,
      "the schedule check must list all conditions, exact counts and the affected open-ended activities: " + JSON.stringify(scheduleCheck),
    );
    await page.scrollTo("[data-schedule-check]");
    await page.screenshot("07i-schedule-check.png");
    await page.click('[data-schedule-check] [data-check-focus="A210"]');
    await page.waitFor(
      `document.querySelector('#cp-activity-grid tbody tr[data-activity-id="A210"]')?.getAttribute("aria-selected") === "true"`,
      "schedule check drill-through selects A210",
    );
    EVIDENCE.schedule_check = {
      rules: scheduleCheck.rules,
      not_run: scheduleCheck.notRun,
      total: scheduleCheck.total,
      // The open-start analysis runs and finds nothing because the project's only predecessor-less
      // activity is the completed kickoff, which Help's Logic analysis excludes.
      open_start: scheduleCheck.openStart,
      open_finish: scheduleCheck.openFinish,
      constraint_findings_after_delete: scheduleCheck.constraintFindings,
      drill_through: "A210",
      source: "authoritative schedule query -> p6-schedule-check.v1 -> run-results panel",
    };
    record("schedule check lists conditions, counts and drills through to an activity", {
      rules: scheduleCheck.rules.length,
      not_run: scheduleCheck.notRun.map((entry) => entry.rule),
      total: scheduleCheck.total,
      open_start: scheduleCheck.openStart.length,
      open_finish: scheduleCheck.openFinish.join(","),
      drilled_through: "A210",
    });
    EVIDENCE.constraints = {
      editor_options: constraintsBefore.options,
      stored: storedConstraint?.constraint ?? null,
      constrained_a140: constrainedRun.a140,
      after_delete: afterDelete.constraints,
      source: "Activity Details Status tab -> /p6/constraints -> snapshot publication -> Shared Core schedule query",
    };
    record("activity constraints persist and move the authoritative schedule", {
      stored_type: storedConstraint?.constraint?.constraint_type,
      stored_date: storedConstraint?.constraint?.constraint_date,
      constrained_a140_start: constrainedRun.a140?.[1],
    });
    await page.click('[data-detail-tab="general"]');
    await page.evaluate("window.scrollTo(0, 0)");
    const homeGuardArmed = await page.evaluate(`(() => {
      const input = document.querySelector("[data-wbs-create-form] input");
      if (!input) return false;
      input.value = "Unsaved workspace change";
      window.__homeConfirms = 0;
      window.confirm = () => { window.__homeConfirms += 1; return false; };
      return true;
    })()`);
    assert(homeGuardArmed, "the workspace WBS form must be available for the unsaved-change guard");
    await page.realClick("[data-workspace-home]");
    await sleep(500);
    const homeGuard = await page.evaluate(`(() => ({
      path: location.pathname,
      confirms: window.__homeConfirms ?? 0,
    }))()`);
    assert(
      homeGuard.path === "/app" && homeGuard.confirms === 1,
      "Home must ask before leaving unsaved workspace input: " + JSON.stringify(homeGuard),
    );
    await page.evaluate(`(() => {
      document.querySelectorAll("[data-wbs-create-form] input, [data-activity-create-form] input, [data-wbs-edit-form] input").forEach((input) => { input.value = ""; });
      window.confirm = () => true;
      return true;
    })()`);
    await page.evaluate("window.scrollTo(0, 0)");
    await page.realClick("[data-workspace-home]");
    await page.waitFor(`location.pathname === "/"`, "Home returns to the public Home page", 10000);
    // location.assign starts a real navigation; wait for the public page bundle
    // instead of reading the previous document while it is still unloading.
    await page.waitForSelector("#cubi-assistant-launcher", "Home page assistant launcher", 20000);
    await page.waitFor(
      `Boolean(document.querySelector('a[href*="login"], a[href*="/app"]'))`,
      "Home page workspace entry link",
      20000,
    );
    const homePage = await page.evaluate(`(() => ({
      path: location.pathname,
      assistant: Boolean(document.querySelector("#cubi-assistant-launcher")),
      signIn: Boolean(document.querySelector('a[href*="login"], a[href*="/app"]')),
    }))()`);
    assert(
      homePage.path === "/" && homePage.assistant && homePage.signIn,
      "Home must land on the public Home page with the session still usable: " + JSON.stringify(homePage),
    );
    record("Home asks about unsaved input and returns to the public Home page", homeGuard);
    await page.navigate(
      `${baseUrl}/app?project=${PROJECT_ID}&view=live`,
      ".cp-workspace",
      "return to the live workspace after Home",
    );

    // Mobile portrait shows rotate guidance instead of CSS-rotating the
    // reference layout; landscape keeps the table, Gantt and details usable.
    await page.cdp.send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 390,
      height: 844,
      deviceScaleFactor: 2,
      mobile: true,
    });
    await page.reload(".cp-workspace", "mobile workspace reload");
    await page.waitFor(
      `(() => { const panel = document.querySelector("[data-mobile-orientation]"); return Boolean(panel) && !panel.hidden; })()`,
      "mobile portrait rotate guidance",
    );
    const mobilePortrait = await page.evaluate(`(() => {
      const panel = document.querySelector("[data-mobile-orientation]");
      return {
        coarse: matchMedia("(pointer: coarse)").matches,
        portrait: matchMedia("(orientation: portrait)").matches,
        title: panel?.querySelector("[data-mobile-orientation-title]")?.textContent.trim() ?? null,
        retry: Boolean(panel?.querySelector("[data-mobile-orientation-retry]")),
        continue: Boolean(panel?.querySelector("[data-mobile-orientation-continue]")),
        scrollWidth: document.documentElement.scrollWidth,
        innerWidth,
        table: Boolean(document.querySelector("#cp-activity-grid")),
        gantt: Boolean(document.querySelector("#cp-gantt")),
        details: Boolean(document.querySelector("#cp-details")),
      };
    })()`);
    assert(
      mobilePortrait.coarse &&
        mobilePortrait.portrait &&
        mobilePortrait.title &&
        mobilePortrait.retry &&
        mobilePortrait.continue &&
        mobilePortrait.scrollWidth <= mobilePortrait.innerWidth + 1 &&
        mobilePortrait.table &&
        mobilePortrait.gantt &&
        mobilePortrait.details,
      "mobile portrait must show rotate guidance without breaking the workspace: " + JSON.stringify(mobilePortrait),
    );
    await page.screenshot("10-mobile-portrait-guidance.png");
    await page.click("[data-mobile-orientation-continue]");
    await page.waitFor(
      `document.querySelector("[data-mobile-orientation]")?.hidden === true`,
      "portrait fallback hides the guidance",
    );
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 844,
      height: 390,
      deviceScaleFactor: 2,
      mobile: true,
    });
    await page.waitFor(
      `(() => {
        const main = document.querySelector(".cp-main")?.getBoundingClientRect();
        return document.documentElement.scrollWidth <= innerWidth + 1 && Boolean(main) && main.width > 700 && main.left >= -1 && main.right <= innerWidth + 1;
      })()`,
      "mobile landscape keeps the workspace inside the viewport",
      10000,
    );
    const mobileLandscape = await page.evaluate(`(() => {
      const main = document.querySelector(".cp-main")?.getBoundingClientRect();
      const grid = document.querySelector("#cp-activity-grid")?.getBoundingClientRect();
      return {
        innerWidth,
        scrollWidth: document.documentElement.scrollWidth,
        overlayHidden: document.querySelector("[data-mobile-orientation]")?.hidden === true,
        main: main?.toJSON(),
        gridWidth: grid?.width ?? 0,
        gantt: Boolean(document.querySelector("#cp-gantt")),
        details: Boolean(document.querySelector("#cp-details")),
        assistant: Boolean(document.querySelector('[data-tool-rail="right"] [data-tool-command-id="action.assistant"]')),
      };
    })()`);
    assert(
      mobileLandscape.scrollWidth <= mobileLandscape.innerWidth + 1 &&
        mobileLandscape.overlayHidden &&
        mobileLandscape.main &&
        mobileLandscape.main.width > 700 &&
        mobileLandscape.gridWidth > 300 &&
        mobileLandscape.gantt &&
        mobileLandscape.details &&
        mobileLandscape.assistant,
      "mobile landscape must keep the full workspace usable: " + JSON.stringify(mobileLandscape),
    );
    await page.screenshot("10b-mobile-landscape.png");
    record("mobile portrait guidance and landscape workspace geometry verified", {
      portrait_title: mobilePortrait.title,
      landscape_main_width: Math.round(mobileLandscape.main?.width ?? 0),
      landscape_grid_width: Math.round(mobileLandscape.gridWidth),
    });
    await page.cdp.send("Emulation.setTouchEmulationEnabled", { enabled: false });
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await page.reload(".cp-workspace", "desktop workspace after mobile probes");

    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1024,
      height: 768,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await sleep(300);
    const compact = await page.evaluate(`(() => ({
      innerWidth: window.innerWidth,
      scrollWidth: document.documentElement.scrollWidth,
      menuWidth: document.querySelector(".cp-menu")?.getBoundingClientRect().width ?? 0,
      menuButtons: Array.from(document.querySelectorAll('[data-tool-rail="left"] [data-tool-rail-button]')).map((button) => {
        const rect = button.getBoundingClientRect();
        return { label: button.textContent.trim(), left: rect.left, right: rect.right, width: rect.width };
      }),
    }))()`);
    assert(compact.menuWidth > 0, "menu must be visible at 1024px");
    assert(
      compact.menuButtons.every((button) => button.width > 0 && button.left >= -1 && button.right <= compact.innerWidth + 1),
      `menu buttons must stay inside the 1024px viewport: ${JSON.stringify(compact.menuButtons)}`,
    );
    await page.evaluate("window.scrollTo(0, 0)");
    await page.screenshot("09-compact-1024.png");
    record("compact 1024px desktop layout keeps navigation usable", compact);
    await page.cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 1440,
      height: 900,
      deviceScaleFactor: 1,
      mobile: false,
    });

    await page.reload(".cp-workspace", "final reload reopens the same project");
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 14`,
      "persisted rows after final reload",
    );
    const finalHeaders = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column")).map((th) => th.textContent.replace("ƒx", "").trim())
    )()`);
    assert(
      finalHeaders.length === initialHeaders.length,
      "baseline column set must be restored after the layout round-trip",
    );
    assert(
      finalHeaders.includes(hiddenLabel) && !finalHeaders.includes(addedLabel),
      "final reload must show the restored baseline columns",
    );
    await page.waitForSelector("[data-schedule-settings-form]", "settings after final reload");
    const finalSettings = await page.evaluate(`(() => {
      const form = document.querySelector("[data-schedule-settings-form]");
      const calendar = form?.querySelector('select[name="calendar_ref"]');
      return {
        revision: Number(form?.elements.namedItem("record_revision")?.value ?? -1),
        calendar: calendar?.selectedOptions?.[0]?.textContent.trim() ?? null,
        project_start: form?.elements.namedItem("project_start")?.value ?? null,
      };
    })()`);
    assert(
      finalSettings.revision >= savedRevision,
      "saved settings revision must survive reload",
    );
    assert(
      finalSettings.calendar?.includes("CUBI-RPS-CAL"),
      "saved calendar must survive reload",
    );
    await page.click('[data-menu="resources"]');
    await page.waitFor(
      `document.querySelector(".cp-navigation-surface strong")?.textContent.trim() === "Resources"`,
      "resources surface after final reload",
    );
    await page.waitFor(
      `document.querySelectorAll("[data-capacity-profile] tbody tr").length === 3`,
      "persisted effective-dated capacity after final reload",
    );
    const finalCapacityRows = await page.evaluate(`(() =>
      Array.from(document.querySelectorAll("[data-capacity-profile] tbody tr")).map((row) => ({
        from: row.children[0]?.textContent.trim(),
        to: row.children[1]?.textContent.trim(),
        max_units: row.children[2]?.textContent.trim(),
        source: row.children[6]?.textContent.trim(),
      }))
    )()`);
    assert(
      finalCapacityRows.length === 3 &&
        finalCapacityRows[2].max_units === "10" &&
        finalCapacityRows[2].from === "2026-11-01" &&
        finalCapacityRows[2].to === "Open-ended" &&
        finalCapacityRows[2].source === "manual-entry:preview-planner",
      `effective-dated capacity must survive a full reload, got ${JSON.stringify(finalCapacityRows)}`,
    );
    await page.setInput("[data-capacity-resolve-period]", "2026-11-02");
    await page.setSelect("[data-capacity-resolve-basis]", "week");
    await page.setInput("[data-capacity-resolve-hours]", "40");
    await page.click("[data-capacity-resolve]");
    await page.waitFor(
      `document.querySelector("[data-capacity-resolve-value]")?.getAttribute("data-capacity-resolve-value") === "50"`,
      "persisted capacity resolution after final reload",
    );
    await page.screenshot("10a-capacity-persisted.png");
    EVIDENCE.persistence.capacity = {
      segments: finalCapacityRows.map((row) => row.max_units),
      resolved_week: "50",
      reload_verified: true,
    };
    record("effective-dated capacity survives a full reload and still resolves on the server", {
      segments: finalCapacityRows.map((row) => row.max_units),
    });
    await page.scrollTo("#cp-activity-grid");
    await page.screenshot("10-reload-persisted.png");
    record("saved settings, calendar and layout survive a full reload", finalSettings);

    // A failure page is a real workspace state. The guide must say that access
    // failed, repeat the code the page already shows, and never imply that
    // project data or a summary was loaded. This needs an authenticated session
    // because the preview server guards /app before it serves the shell.
    const failingWorkspaceApi = await page.cdp.send("Page.addScriptToEvaluateOnNewDocument", {
      source: `
        window.fetch = () => Promise.reject(new Error("PREVIEW_API_UNAVAILABLE"));
      `,
    });
    await page.navigate(`${baseUrl}/app?view=live`, ".cp-shell-error", "live workspace failure page");
    // The authenticated route owns a single assistant entry inside the loaded
    // workspace. A failed bootstrap has no rail and must not mount the public
    // floating launcher as a substitute, so the failure page is checked for the
    // real reference, a retry control and no duplicate assistant surface.
    const workspaceErrorState = await page.evaluate(`(() => {
      const errorPanel = document.querySelector(".cp-shell-error");
      const referenceCode = errorPanel?.querySelector(".cp-error-reference code")?.textContent?.trim() ?? null;
      return {
        referenceCode,
        pageText: errorPanel?.textContent ?? "",
        floatingLauncher: document.querySelectorAll("#cubi-global-assistant, #cubi-assistant-launcher").length,
        floatingPanel: document.querySelectorAll("#cubi-assistant-popover").length,
        guides: document.querySelectorAll("#cubi-assistant-guide").length,
        retryControl: Boolean(errorPanel?.querySelector(".cp-error-actions button")),
      };
    })()`);
    await page.cdp.send("Page.removeScriptToEvaluateOnNewDocument", {
      identifier: failingWorkspaceApi.identifier,
    });
    assert(
      workspaceErrorState.referenceCode &&
        workspaceErrorState.pageText.includes(workspaceErrorState.referenceCode) &&
        workspaceErrorState.floatingLauncher === 0 &&
        workspaceErrorState.floatingPanel === 0 &&
        workspaceErrorState.guides === 0 &&
        workspaceErrorState.retryControl,
      "a failed workspace must keep its real reference and retry control without a second assistant entry: " +
        JSON.stringify(workspaceErrorState),
    );
    await page.screenshot("10b-assistant-workspace-error.png");
    record("failed workspace keeps the real error reference and retry control without a duplicate assistant", workspaceErrorState);
    // Restore a working document before the session is signed out below.
    await page.navigate(
      `${baseUrl}/app?project=${PROJECT_ID}&view=live`,
      ".cp-workspace",
      "live workspace restored after the failure check",
    );

    await page.click("#cubi-preview-banner button");
    await page.waitFor(`location.pathname === "/login"`, "logout returns to sign-in");
    await page.navigate(
      `${baseUrl}/app?view=live`,
      'form[action="/preview/login"]',
      "guarded live /app after sign out",
      `${baseUrl}/login`,
    );
    assert(
      (await page.evaluate("location.pathname")) === "/login",
      "unauthenticated /app must land on the canonical login",
    );
    record("session logout and /app guard work in the browser", {
      path: await page.evaluate("location.pathname"),
    });

    await page.click('button[name="role"][value="viewer"]');
    // The guard above asked for `/app?view=live`, so signing in must return to
    // that exact deep link instead of silently replacing it with the workbench.
    await page.waitFor(
      `location.pathname === "/app" &&
       new URLSearchParams(location.search).get("view") === "live"`,
      "viewer returns to the requested live workspace",
    );
    await page.navigate(
      `${baseUrl}/app?view=live`,
      ".cp-project-selection",
      "viewer project selection in live workspace",
    );
    await page.click(`button[data-project-id="${PROJECT_ID}"]`);
    await page.waitForSelector(".cp-workspace", "viewer workspace");
    await page.waitFor(
      `document.querySelector("#cubi-preview-banner")?.textContent.includes("preview-viewer")`,
      "viewer banner identity",
    );
    await page.waitForSelector("[data-run-schedule]", "viewer run control");
    const sessionViewer = await page.evaluate(
      `fetch("/api/session").then((response) => response.json())`,
      { awaitPromise: true },
    );
    assert(
      Array.isArray(sessionViewer.roles) && sessionViewer.roles.includes("viewer"),
      "viewer session roles must come from the server",
    );

    const layoutGet = await page.evaluate(`(async () => {
      const response = await fetch("/api/projects/${PROJECT_ID}/p6/layouts/project/activity", {
        headers: {
          "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
          "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
          "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
        },
      });
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    })()`, { awaitPromise: true });
    assert(layoutGet.status === 200, "viewer must be able to read the layout");
    const viewerLayoutPost = await page.evaluate(`(async () => {
      const response = await fetch("/api/projects/${PROJECT_ID}/p6/layouts/project/activity", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
          "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
          "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
        },
        body: JSON.stringify({
          revision: ${Number(layoutGet.body.revision) + 1},
          columns: ${JSON.stringify(layoutGet.body.columns)},
          metadata: {},
        }),
      });
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    })()`, { awaitPromise: true });
    assert(viewerLayoutPost.status === 403, "viewer layout write must be denied with 403");
    const viewerSnapshotPost = await page.evaluate(`(async () => {
      const response = await fetch("/api/projects/${PROJECT_ID}/p6/schedule/snapshots", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
          "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
          "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
          "Idempotency-Key": "preview-e2e-viewer-denied",
        },
        body: JSON.stringify({ contract_version: "p6-schedule-snapshot-api.v1", timezone: "UTC" }),
      });
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    })()`, { awaitPromise: true });
    assert(viewerSnapshotPost.status === 403, "viewer snapshot publication must be denied with 403");
    const viewerWbsWrite = await page.evaluate(`(async () => {
      const response = await fetch("/api/projects/${PROJECT_ID}/p6/wbs", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
          "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
          "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
        },
        body: JSON.stringify({
          contract_version: "p6-wbs-master-api.v1",
          wbs_id: "VIEWER-DENIED-WBS",
          parent_kind: "wbs",
          parent_wbs_id: "WBS-RPS-ROOT",
          code: "99",
          name: "Viewer must not write",
          sequence_number: 99,
        }),
      });
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    })()`, { awaitPromise: true });
    const viewerActivityWrite = await page.evaluate(`(async () => {
      const response = await fetch("/api/projects/${PROJECT_ID}/p6/activities", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Tenant-Id": ${JSON.stringify(TENANT_ID)},
          "X-Project-Id": ${JSON.stringify(PROJECT_ID)},
          "X-Project-Revision": ${JSON.stringify(String(PROJECT_REVISION))},
        },
        body: JSON.stringify({
          contract_version: "p6-activity-master-api.v1",
          activity_id: "VIEWER-DENIED-ACT",
          name: "Viewer must not write",
          duration_value: "1",
          duration_unit: "working-day",
          wbs_id: "WBS-RPS-CIVIL",
        }),
      });
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    })()`, { awaitPromise: true });
    assert(
      viewerWbsWrite.status === 403 && viewerActivityWrite.status === 403,
      "viewer WBS and activity writes must be denied with 403: " +
        JSON.stringify({ wbs: viewerWbsWrite, activity: viewerActivityWrite }),
    );
    // The assistant action surface must inherit the same authorization: a viewer
    // cannot even create a proposal, let alone approve or execute one.
    const viewerAiProposal = health?.assistant?.actions_enabled === true
      ? await page.evaluate(`(async () => {
          const response = await fetch("/api/projects/${PROJECT_ID}/ai/actions/proposals", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              contract_version: "ai-action-runtime.v1",
              expected_revision: ${PROJECT_REVISION},
              tool_name: "activity.create",
              payload: {
                activity_id: "VIEWER-DENIED-AI",
                name: "Viewer must not propose",
                duration_value: "1",
                duration_unit: "working-day",
                wbs_id: "WBS-RPS-CIVIL",
              },
              evidence_refs: [],
            }),
          });
          const body = await response.json().catch(() => null);
          return { status: response.status, body };
        })()`, { awaitPromise: true })
      : null;
    if (viewerAiProposal) {
      assert(
        viewerAiProposal.status === 403,
        "viewer assistant proposal must be denied with 403: " +
          JSON.stringify(viewerAiProposal),
      );
    }

    await page.click('[data-menu="project"]');
    await page.scrollTo("#cp-interchange");
    await page.waitForSelector("[data-interchange-export]", "viewer interchange export");
    await page.click("[data-interchange-export]");
    await page.waitFor(
      `Boolean(document.querySelector("[data-interchange-export-result] .cp-interchange-success [data-interchange-download]"))`,
      "viewer interchange read export",
    );
    const viewerExportStatus = await page.text(
      "[data-interchange-export-status]",
    );
    assert(
      (viewerExportStatus ?? "").includes("server generated"),
      "viewer must be able to generate a read-only export",
    );
    await page.setInput(
      "[data-interchange-input]",
      "<APIBusinessObjects><Activity><Id>V1</Id><Name>Denied</Name></Activity></APIBusinessObjects>",
    );
    await page.click("[data-interchange-import]");
    await page.waitFor(
      `Boolean(document.querySelector("[data-interchange-import-result] .cp-interchange-error"))`,
      "viewer interchange write denial",
    );
    const viewerImportError = await page.text(
      "[data-interchange-import-result]",
    );
    assert(
      (viewerImportError ?? "").includes("denied this operation") &&
        (viewerImportError ?? "").includes("AUTHORIZATION_PERMISSION_DENIED"),
      `viewer import must surface the denied permission, got ${viewerImportError}`,
    );
    assert(
      (await page.count("[data-interchange-import-result] tbody tr")) === 0,
      "a denied import must not display mapped rows",
    );
    await page.screenshot("11a-viewer-interchange.png");

    await page.click('[data-menu="resources"]');
    await page.waitFor(
      `document.querySelector(".cp-navigation-surface strong")?.textContent.trim() === "Resources"`,
      "viewer resources surface",
    );
    await page.waitFor(
      `document.querySelectorAll("[data-capacity-profile] tbody tr").length === 3`,
      "viewer capacity read profile",
    );
    await page.setInput("[data-capacity-resource]", "RPS-CIVIL-CREW");
    await page.setInput("[data-capacity-max-units]", "9");
    await page.setSelect("[data-capacity-unit-basis]", "day");
    await page.setInput("[data-capacity-hours]", "8");
    await page.setInput("[data-capacity-from]", "2026-12-01");
    await page.click("[data-capacity-save]");
    await page.waitFor(
      `Boolean(document.querySelector("[data-capacity-write-result] .cp-capacity-error"))`,
      "viewer capacity write denial",
    );
    const viewerCapacityError = await page.text(
      "[data-capacity-write-result]",
    );
    assert(
      (viewerCapacityError ?? "").includes("denied this operation") &&
        (viewerCapacityError ?? "").includes("AUTHORIZATION_PERMISSION_DENIED"),
      `viewer capacity write must surface the denied permission, got ${viewerCapacityError}`,
    );
    await page.setInput("[data-capacity-resolve-period]", "2026-11-02");
    await page.setSelect("[data-capacity-resolve-basis]", "week");
    await page.setInput("[data-capacity-resolve-hours]", "40");
    await page.click("[data-capacity-resolve]");
    await page.waitFor(
      `document.querySelector("[data-capacity-resolve-value]")?.getAttribute("data-capacity-resolve-value") === "50"`,
      "viewer capacity read resolution",
    );
    await page.screenshot("11b-viewer-capacity.png");

    EVIDENCE.permissions = {
      session_roles: sessionViewer.roles,
      layout_read_status: layoutGet.status,
      layout_write: viewerLayoutPost,
      snapshot_write: viewerSnapshotPost,
      ai_action_proposal: viewerAiProposal,
      interchange_export: viewerExportStatus,
      interchange_import_denied: viewerImportError,
      capacity_read_resolved: "50",
      capacity_write_denied: viewerCapacityError,
    };
    record("viewer can read capacity but the effective change is explicitly denied", {
      capacity_error: viewerCapacityError,
    });
    record("viewer can read interchange but the import write is explicitly denied", {
      export_status: viewerExportStatus,
      import_error: viewerImportError,
      import_rows: await page.count(
        "[data-interchange-import-result] tbody tr",
      ),
    });
    await page.evaluate(`(() => {
      const button = document.querySelector("[data-run-schedule]");
      if (button) button.setAttribute("data-e2e-stale", "true");
      return true;
    })()`);
    await page.click('[data-menu="schedule"]');
    await page.waitFor(
      `Boolean(document.querySelector("[data-run-schedule]:not([data-e2e-stale])"))`,
      "viewer schedule run panel remounted",
    );
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `(document.querySelector("[data-run-status]")?.textContent ?? "").includes("did not complete") ||
       (document.querySelector("[data-run-status]")?.textContent ?? "").includes("کامل نشد")`,
      "viewer run failure is shown",
      30000,
    );
    const viewerRunStatus = await page.text("[data-run-status]");
    const viewerRunRows = await page.count(
      "[data-run-results] .cp-schedule-result-table tbody tr",
    );
    assert(viewerRunRows === 0, "denied calculation must not display fabricated results");
    await page.scrollTo("#cp-schedule-run");
    await page.screenshot("11-viewer-permission.png");
    record("viewer role is read-only and sees an explicit failed-calculation error", {
      run_status: viewerRunStatus,
      layout_write_status: viewerLayoutPost.status,
      snapshot_write_status: viewerSnapshotPost.status,
      result_rows: viewerRunRows,
    });
    await page.click("#cubi-preview-banner button");
    await page.waitFor(`location.pathname === "/login"`, "final logout returns to sign-in");
    await page.navigate(
      `${baseUrl}/app?view=live`,
      'form[action="/preview/login"]',
      "admin login after final sign out",
      `${baseUrl}/login`,
    );

    await page.click('button[name="role"][value="admin"]');
    // The previous `/app?view=live` guard is the requested destination; it must
    // survive the sign-in round trip unchanged.
    await page.waitFor(
      `location.pathname === "/app" &&
       new URLSearchParams(location.search).get("view") === "live"`,
      "admin returns to the requested live workspace",
    );
    await page.navigate(
      `${baseUrl}/app?view=live`,
      ".cp-project-selection",
      "admin project selection in live workspace",
    );
    const createdProjectName = `E2E project ${Date.now()}`;
    const createdProjectDescription = "CUBI E2E persisted scope";
    await page.evaluate(
      `(() => {
        const input = document.querySelector('.cp-project-create-form input[name="projectName"]');
        const description = document.querySelector('.cp-project-create-form textarea[name="projectDescription"]');
        const startDate = document.querySelector('.cp-project-create-form input[name="projectStartDate"]');
        const dateSystem = document.querySelector('.cp-project-create-form select[name="projectDateSystem"]');
        const form = document.querySelector('.cp-project-create-form');
        if (!input || !form || !description || !startDate || !dateSystem) throw new Error("PROJECT_CREATE_FORM_MISSING");
        input.value = ${JSON.stringify(createdProjectName)};
        input.dispatchEvent(new Event("input", { bubbles: true }));
        description.value = ${JSON.stringify(createdProjectDescription)};
        dateSystem.value = "jalali";
        dateSystem.dispatchEvent(new Event("change", { bubbles: true }));
        if (startDate.type !== "text") throw new Error("PROJECT_JALALI_DATE_INPUT_NOT_SWITCHED");
        startDate.value = "1404/12/30";
        form.requestSubmit();
        const dateError = form.querySelector('[id^="cp-project-start-date-error-"]');
        if (!dateError || dateError.hidden) throw new Error("PROJECT_JALALI_INVALID_DATE_NOT_REJECTED");
        if (input.hasAttribute("aria-invalid")) throw new Error("PROJECT_DATE_ERROR_WRONG_FIELD");
        startDate.value = "1405/07/15";
        startDate.dispatchEvent(new Event("input", { bubbles: true }));
        form.requestSubmit();
        return true;
      })()`,
    );
    await page.waitForSelector(".cp-workspace", "created project workspace");
    await page.waitFor(
      `document.querySelector("#cubi-preview-banner")?.textContent.includes("preview-admin")`,
      "admin banner identity",
    );
    const createdProject = await page.evaluate(`(() => ({
      name: document.querySelector(".cp-project")?.textContent.trim() ?? "",
      revision: document.querySelector(".cp-revision")?.textContent.trim() ?? "",
      rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
      columns: document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length,
      calendar_toggle: document.querySelector("[data-calendar-mode]")?.getAttribute("data-calendar-mode") ?? null,
    }))()`);
    const projectsAfterCreate = await page.evaluate(
      `fetch("/api/projects").then((response) => response.json())`,
      { awaitPromise: true },
    );
    assert(
      Array.isArray(projectsAfterCreate.projects) &&
        projectsAfterCreate.projects.some(
          (project) => project.name === createdProjectName,
        ),
      "the created project name must be returned by the persisted project list",
    );
    const createdMetadata = projectsAfterCreate.projects.find(
      (project) => project.name === createdProjectName,
    );
    assert(
      createdMetadata?.description === createdProjectDescription &&
        createdMetadata?.start_date === "2026-10-07" &&
        createdMetadata?.date_system === "jalali" &&
        createdMetadata?.revision === 0,
      "creation metadata must be persisted and returned by the project API: " +
        JSON.stringify(createdMetadata),
    );
    assert(
      createdProject.name.length > 0 && createdProject.revision.startsWith("R"),
      "the newly created project must be opened in the workspace",
    );
    assert(createdProject.rows === 0, "a new project must show an explicit empty activity grid");
    assert(createdProject.columns === 8, "a new project must receive the persisted curated layout");
    assert(
      createdProject.calendar_toggle === "jalali",
      "the created empty workspace must still expose the calendar display toggle",
    );
    await page.screenshot("12-admin-project-created.png");
    EVIDENCE.project_creation = {
      name: createdProjectName,
      description: createdMetadata?.description,
      start_date: createdMetadata?.start_date,
      date_system: createdMetadata?.date_system,
      revision: createdProject.revision,
      rows: createdProject.rows,
      columns: createdProject.columns,
      calendar_toggle: createdProject.calendar_toggle,
      source: "Web create-project form -> POST /api/projects (metadata) -> preview initializer -> GET /api/projects",
    };
    record("authorized project creation initializes an empty persisted workspace", {
      name: createdProjectName,
      rows: createdProject.rows,
      columns: createdProject.columns,
    });

    // Section F: the minimal persisted Project -> WBS -> Activity connection.
    // The project was created by the Web form; the hierarchy and the activity
    // are then written through the same authenticated HTTP routes the product
    // owns, and the browser must render the server's persisted answer.
    const wbsJourney = await runWbsActivityJourney(page, createdProjectName);
    for (const [label, response, expected] of [
      ["site", wbsJourney.site, 201],
      ["WBS edit", wbsJourney.updated_site, 200],
      ["design", wbsJourney.design, 201],
      ["no-activity node", wbsJourney.no_activity, 201],
      ["activity", wbsJourney.created_activity, 201],
    ]) {
      assert(
        response.status === expected,
        `${label} write must return ${expected}, got ${response.status}: ${JSON.stringify(response.body)}`,
      );
    }
    assert(
      wbsJourney.root.wbs_id && wbsJourney.root.local_code && wbsJourney.root.name,
      "the created project must expose its persisted WBS root",
    );
    assert(
      wbsJourney.site.body.wbs.parent_wbs_id === wbsJourney.root.wbs_id,
      "the parent WBS node must reference the project root",
    );
    assert(
      wbsJourney.updated_site.body.wbs.name === "Site works revised",
      "the WBS edit must return the updated persisted node",
    );
    assert(
      wbsJourney.stale_site_update.status === 409 &&
        wbsJourney.stale_site_update.body.code === "REVISION_CONFLICT",
      `a stale WBS edit must be rejected without overwriting the newer value: ${JSON.stringify(wbsJourney.stale_site_update)}`,
    );
    assert(
      wbsJourney.design.body.wbs.parent_wbs_id === "E2E-WBS-SITE",
      "the child WBS node must reference its persisted parent",
    );
    assert(
      wbsJourney.created_activity.body.activity.wbs_id === "E2E-WBS-DESIGN",
      "the activity must keep its canonical WBS assignment",
    );
    assert(
      wbsJourney.list_status === 200 &&
        wbsJourney.list_wbs_ids.length === 4 &&
        wbsJourney.list_wbs_ids.includes("E2E-WBS-NOACT"),
      `the WBS endpoint must return the persisted tree, got ${JSON.stringify(wbsJourney.list_wbs_ids)}`,
    );
    assert(
      wbsJourney.duplicate.status === 400 &&
        wbsJourney.duplicate.body.code === "WBS_SIBLING_CODE_CONFLICT",
      `a duplicate sibling code must be rejected: ${JSON.stringify(wbsJourney.duplicate)}`,
    );
    assert(
      wbsJourney.missing_wbs.status === 400 &&
        wbsJourney.missing_wbs.body.code === "WBS_REQUIRED",
      `an activity without WBS must be rejected: ${JSON.stringify(wbsJourney.missing_wbs)}`,
    );
    assert(
      wbsJourney.foreign_wbs.status === 400 &&
        wbsJourney.foreign_wbs.body.code === "WBS_NOT_FOUND_OR_SCOPE_MISMATCH",
      `an activity must not bind to a missing WBS: ${JSON.stringify(wbsJourney.foreign_wbs)}`,
    );
    assert(
      wbsJourney.other_store.wbs_ids.length > 0 &&
        !wbsJourney.other_store.wbs_ids.some((id) => id.startsWith("E2E-WBS")) &&
        !wbsJourney.other_store.activity_ids.includes("NEW-100"),
      `the second project must not expose this project's records: ${JSON.stringify(wbsJourney.other_store)}`,
    );
    assert(
      wbsJourney.cross_project_parent.status === 400 &&
        wbsJourney.cross_project_parent.body.code ===
          "WBS_PARENT_NOT_FOUND_OR_SCOPE_MISMATCH",
      `a WBS parent from another project must be rejected: ${JSON.stringify(wbsJourney.cross_project_parent)}`,
    );
    assert(
      wbsJourney.cross_tenant.status === 403 &&
        wbsJourney.cross_tenant.body.code === "CROSS_SCOPE_ACCESS",
      `a foreign tenant header must be rejected: ${JSON.stringify(wbsJourney.cross_tenant)}`,
    );
    assert(
      wbsJourney.stale.status === 409 &&
        wbsJourney.stale.body.code === "STALE_WORKSPACE_READ_SCOPE",
      `a stale revision must fail closed: ${JSON.stringify(wbsJourney.stale)}`,
    );
    assert(
      wbsJourney.missing_project.status === 403,
      `an unknown project id must not grant access: ${JSON.stringify(wbsJourney.missing_project)}`,
    );
    assert(
      wbsJourney.after_status === 200 &&
        wbsJourney.after_nodes.length === 4 &&
        wbsJourney.after_nodes.some(
          (node) => node.wbs_id === "E2E-WBS-SITE" && node.name === "Site works revised",
        ) &&
        wbsJourney.after_nodes.some(
          (node) => node.wbs_id === "E2E-WBS-NOACT" && node.parent_wbs_id === wbsJourney.root.wbs_id,
        ) &&
        wbsJourney.after_activities.length === 1 &&
        wbsJourney.after_activities[0].id === "NEW-100" &&
        wbsJourney.after_activities[0].wbs_id === "E2E-WBS-DESIGN" &&
        !wbsJourney.after_activities.some((activity) => activity.wbs_id === "E2E-WBS-NOACT"),
      "the v2 Workspace Read must return the persisted WBS tree and the linked activity: " +
        JSON.stringify({
          nodes: wbsJourney.after_nodes,
          activities: wbsJourney.after_activities,
        }),
    );
    assert(
      wbsJourney.after_columns.length >= 10 &&
        wbsJourney.after_columns.includes("activity.wbs") &&
        wbsJourney.after_columns.includes("activity.name"),
      `the created project must keep its typed field catalogue, got ${JSON.stringify(wbsJourney.after_columns)}`,
    );
    const persistedWbs = readPersistedWbsEvidence(managed, wbsJourney.project_id);
    if (persistedWbs) {
      assert(
        persistedWbs.wbs.length === 4 &&
          persistedWbs.wbs.some((node) => node.wbs_id === "E2E-WBS-SITE" && node.name === "Site works revised") &&
          persistedWbs.wbs.some(
            (node) => node.wbs_id === "E2E-WBS-DESIGN" && node.parent_wbs_id === "E2E-WBS-SITE",
          ) &&
          persistedWbs.activities.length === 1 &&
          persistedWbs.activities[0].activity_id === "NEW-100" &&
          persistedWbs.assignments.length === 1 &&
          persistedWbs.assignments[0].wbs_id === "E2E-WBS-DESIGN",
        "SQLite must hold the same WBS tree and activity assignment: " +
          JSON.stringify(persistedWbs),
      );
    }
    EVIDENCE.wbs_activity = {
      project_id: wbsJourney.project_id,
      tenant_id: wbsJourney.tenant_id,
      revision: wbsJourney.revision,
      root: wbsJourney.root,
      persisted_api_nodes: wbsJourney.after_nodes,
      persisted_api_activities: wbsJourney.after_activities,
      columns: wbsJourney.after_columns,
      sqlite: persistedWbs,
      rejections: {
        duplicate_code: wbsJourney.duplicate.body?.code ?? null,
        wbs_edit_status: wbsJourney.updated_site.status,
        stale_wbs_edit: wbsJourney.stale_site_update.body?.code ?? null,
        activity_without_wbs: wbsJourney.missing_wbs.body?.code ?? null,
        foreign_wbs: wbsJourney.foreign_wbs.body?.code ?? null,
        cross_project_parent: wbsJourney.cross_project_parent.body?.code ?? null,
        cross_tenant: wbsJourney.cross_tenant.body?.code ?? null,
        stale_revision: wbsJourney.stale.body?.code ?? null,
        unknown_project: wbsJourney.missing_project.status,
      },
      source:
        "Web create-project form -> POST /api/projects -> POST /p6/wbs -> POST /p6/activities -> GET /api/v2/workspace/control-room/read -> SQLite",
    };
    await page.screenshot("12b-admin-wbs-activity-database.png");
    record("WBS parent/child writes, activity link, zero-activity node and fail-closed rules are persisted", {
      project_id: wbsJourney.project_id,
      wbs_nodes: wbsJourney.after_nodes.length,
      activities: wbsJourney.after_activities.length,
      sqlite: Boolean(persistedWbs),
      rejections: EVIDENCE.wbs_activity.rejections,
    });

    await page.navigate(
      `${baseUrl}/app?project=${encodeURIComponent(wbsJourney.project_id)}&view=live`,
      ".cp-workspace",
      "reload created project after WBS/activity writes",
    );
    await page.waitForSelector(
      '.cp-wbs-node[data-wbs-id="E2E-WBS-DESIGN"]',
      "persisted child WBS node",
    );
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 1`,
      "one persisted activity row",
    );
    const renderedAfterWrites = await page.evaluate(`(() => ({
      wbsIds: Array.from(document.querySelectorAll(".cp-wbs-node")).map((node) => node.dataset.wbsId),
      wbsText: document.querySelector("#cp-project-wbs")?.textContent ?? "",
      rows: Array.from(
        document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]"),
      ).map((row) => ({
        id: row.dataset.activityId,
        text: row.textContent ?? "",
      })),
      columns: document.querySelectorAll("#cp-activity-grid thead th.cp-p6-column").length,
    }))()`);
    assert(
      renderedAfterWrites.wbsIds.length === 4 &&
        ["E2E-WBS-SITE", "E2E-WBS-DESIGN", "E2E-WBS-NOACT"].every((id) =>
          renderedAfterWrites.wbsIds.includes(id),
        ) &&
        renderedAfterWrites.wbsText.includes("2.1") &&
        renderedAfterWrites.wbsText.includes("Site works revised") &&
        renderedAfterWrites.wbsText.includes("Detailed design") &&
        renderedAfterWrites.wbsText.includes("No activity package") &&
        renderedAfterWrites.rows.length === 1 &&
        renderedAfterWrites.rows[0].id === "NEW-100" &&
        renderedAfterWrites.rows[0].text.includes("E2E linked activity") &&
        renderedAfterWrites.columns === 8,
      "the browser must render the server's persisted WBS tree and linked activity: " +
        JSON.stringify(renderedAfterWrites),
    );
    await page.screenshot("12c-admin-wbs-activity-reload.png");
    EVIDENCE.wbs_activity.browser = renderedAfterWrites;
    record("full browser reload renders the persisted WBS tree and linked activity from the v2 read", {
      wbs_nodes: renderedAfterWrites.wbsIds.length,
      activity_rows: renderedAfterWrites.rows.length,
      columns: renderedAfterWrites.columns,
    });

    await page.click('button[data-activity-edit="NEW-100"]');
    await page.waitForSelector('form[data-activity-update-form="NEW-100"]', "activity edit form");
    await page.evaluate(`(() => {
      const form = document.querySelector('form[data-activity-update-form="NEW-100"]');
      const input = form?.querySelector('input[name="name"]');
      if (!(input instanceof HTMLInputElement)) throw new Error("activity edit name input missing");
      input.value = "E2E linked activity revised";
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
    const editInputValue = await page.evaluate(`(() => document.querySelector('form[data-activity-update-form="NEW-100"] input[name="name"]')?.value ?? null)()`);
    assert(
      editInputValue === "E2E linked activity revised",
      "the browser must hold the revised activity name before submit: " + JSON.stringify(editInputValue),
    );
    await page.click('form[data-activity-update-form="NEW-100"] button[type="submit"]');
    let editReadBack = { rowText: "", editForm: true };
    for (let attempt = 0; attempt < 50; attempt++) {
      editReadBack = await page.evaluate(`(() => {
        const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="NEW-100"]');
        return { rowText: row?.textContent ?? "", editForm: Boolean(document.querySelector('form[data-activity-update-form="NEW-100"]')) };
      })()`);
      if (editReadBack.rowText.includes("E2E linked activity revised") && !editReadBack.editForm) break;
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    const activityApiPath = `/api/projects/${encodeURIComponent(wbsJourney.project_id)}/p6/activities/NEW-100`;
    const updatedActivityApi = await page.evaluate(
      `(async () => {
        const response = await fetch(${JSON.stringify(activityApiPath)}, {
          headers: {
            "X-Tenant-Id": ${JSON.stringify(wbsJourney.tenant_id)},
            "X-Project-Id": ${JSON.stringify(wbsJourney.project_id)},
            "X-Project-Revision": ${JSON.stringify(String(wbsJourney.revision))},
          },
        });
        return { status: response.status, body: await response.json().catch(() => null) };
      })()`,
      { awaitPromise: true },
    );
    assert(
      updatedActivityApi.status === 200 &&
        updatedActivityApi.body.activity?.name === "E2E linked activity revised",
      "the activity PATCH must persist the revised name in Activity Master: " + JSON.stringify(updatedActivityApi),
    );
    assert(
      editReadBack.rowText.includes("E2E linked activity revised") && !editReadBack.editForm,
      "editing an activity in the workspace must refresh the authoritative read model after persistence: " +
        JSON.stringify({ editReadBack, activityMaster: updatedActivityApi.body.activity }),
    );
    EVIDENCE.wbs_activity.activity_edit = editReadBack;
    record("workspace activity edit persists and refreshes the activity grid", editReadBack);

    // Section G: persisted FS/SS logic with a working-day lag, duplicate and
    // cycle rejection, the v2 read exposure and the browser logic surface.
    const relationshipJourney = await runRelationshipJourney(page, {
      project_id: wbsJourney.project_id,
      revision: wbsJourney.revision,
    });
    for (const creation of relationshipJourney.creation) {
      assert(
        creation.status === 201 && creation.activity_id,
        `the additional activities must be persisted: ${JSON.stringify(creation)}`,
      );
    }
    assert(
      relationshipJourney.fs.status === 200 &&
        relationshipJourney.fs.body.relationship?.relationship_id === "E2E-REL-FS" &&
        relationshipJourney.fs.body.relationship?.relationship_type === "FS",
      `the FS relationship must be saved through the persisted API: ${JSON.stringify(relationshipJourney.fs)}`,
    );
    assert(
      relationshipJourney.ss.status === 200 &&
        relationshipJourney.ss.body.relationship?.relationship_type === "SS" &&
        relationshipJourney.ss.body.relationship?.lag_value === "1" &&
        relationshipJourney.ss.body.relationship?.lag_unit === "working-day",
      `the SS relationship must keep its type and one working-day lag: ${JSON.stringify(relationshipJourney.ss)}`,
    );
    assert(
      relationshipJourney.cycle.status === 400,
      `a relationship that would create a cycle must be rejected: ${JSON.stringify(relationshipJourney.cycle)}`,
    );
    assert(
      relationshipJourney.duplicate.status === 400,
      `a duplicate logic link must be rejected: ${JSON.stringify(relationshipJourney.duplicate)}`,
    );
    assert(
      relationshipJourney.orphan.status === 400,
      `a relationship endpoint outside the project activities must be rejected: ${JSON.stringify(relationshipJourney.orphan)}`,
    );
    const updatedRelationship = relationshipJourney.update.body?.relationship ?? relationshipJourney.update.body ?? {};
    const restoredRelationship = relationshipJourney.updated_ss?.relationship ?? relationshipJourney.updated_ss ?? {};
    assert(
      relationshipJourney.update.status === 200 &&
        updatedRelationship.relationship_type === "FF" &&
        String(updatedRelationship.lag_value) === "2" &&
        updatedRelationship.lag_unit === "working-hour" &&
        Number(updatedRelationship.record_revision) > relationshipJourney.ss_revision,
      "editing a persisted relationship must change its type, lag and revision: " +
        JSON.stringify(relationshipJourney.update),
    );
    assert(
      relationshipJourney.revert.status === 200 &&
        restoredRelationship.relationship_type === "SS" &&
        String(restoredRelationship.lag_value) === "1" &&
        restoredRelationship.lag_unit === "working-day",
      "the relationship edit must be revertible through the same API without residue: " +
        JSON.stringify({ revert: relationshipJourney.revert, restored: restoredRelationship }),
    );
    assert(
      relationshipJourney.list_status === 200 &&
        relationshipJourney.list_ids.length === 2 &&
        relationshipJourney.list_ids.includes("E2E-REL-FS") &&
        relationshipJourney.list_ids.includes("E2E-REL-SS"),
      `the relationship endpoint must return exactly the accepted links: ${JSON.stringify(relationshipJourney.list_ids)}`,
    );
    assert(
      relationshipJourney.read_status === 200 &&
        relationshipJourney.read_activity_ids.length === 4 &&
        relationshipJourney.read_relationships.length === 2 &&
        relationshipJourney.read_relationships.some(
          (item) =>
            item.relationship_id === "E2E-REL-SS" &&
            item.predecessor_id === "NEW-200" &&
            item.successor_id === "NEW-300" &&
            item.relationship_type === "SS" &&
            item.lag_value === "1" &&
            item.lag_unit === "working-day",
        ) &&
        !relationshipJourney.read_relationships.some((item) =>
          ["E2E-REL-CYCLE", "E2E-REL-DUP", "E2E-REL-ORPHAN"].includes(item.relationship_id),
        ),
      "the v2 Workspace Read must expose only the accepted persisted relationships: " +
        JSON.stringify(relationshipJourney.read_relationships),
    );
    EVIDENCE.relationships = {
      api: {
        read_status: relationshipJourney.read_status,
        relationship_ids: relationshipJourney.list_ids,
        read_relationships: relationshipJourney.read_relationships,
      },
      rejections: {
        cycle: relationshipJourney.cycle.status,
        duplicate: relationshipJourney.duplicate.status,
        orphan_endpoint: relationshipJourney.orphan.status,
      },
      source:
        "POST /p6/relationships -> Relationship Master -> GET /api/v2/workspace/control-room/read",
    };
    record("FS and SS logic with a working-day lag persist and invalid networks are rejected", {
      relationships: relationshipJourney.list_ids,
      activities: relationshipJourney.read_activity_ids.length,
      rejected: EVIDENCE.relationships.rejections,
    });

    await page.navigate(
      `${baseUrl}/app?project=${encodeURIComponent(wbsJourney.project_id)}&view=live`,
      ".cp-workspace",
      "reload project after relationship writes",
    );
    await page.waitFor(
      `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 4`,
      "four persisted activity rows",
    );
    await page.waitFor(
      `document.querySelectorAll("#cp-logic [data-relationship-id]").length === 2`,
      "two persisted relationships in the logic panel",
    );
    const logicView = await page.evaluate(`(() => {
      const row = (id) =>
        document.querySelector("#cp-activity-grid tbody tr[data-activity-id=\\"" + id + "\\"]");
      const predecessorCell = (id) => row(id)?.querySelector(".cp-logic-column")?.textContent?.trim() ?? "";
      return {
        rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
        // Read only the relationship summary, never the hidden edit form whose
        // <select> options contain every activity name and would corrupt lookups.
        logicItems: Array.from(document.querySelectorAll("#cp-logic [data-relationship-id]")).map(
          (item) => [
            item.querySelector(".cp-logic-pair")?.textContent.trim() ?? "",
            item.querySelector(".cp-logic-type")?.textContent.trim() ?? "",
            item.querySelector(".cp-logic-lag")?.textContent.trim() ?? "",
          ].join(" "),
        ),
        gridNew200: predecessorCell("NEW-200"),
        gridNew300: predecessorCell("NEW-300"),
        gridNew400: predecessorCell("NEW-400"),
        editForms: Array.from(document.querySelectorAll("#cp-logic [data-relationship-edit-form]")).map((form) => ({
          id: form.dataset.relationshipEditForm ?? null,
          revision: Number(form.dataset.relationshipRevision ?? 0),
          predecessor: form.querySelector('[name="predecessor_id"]')?.value ?? null,
          successor: form.querySelector('[name="successor_id"]')?.value ?? null,
          type: form.querySelector('[name="relationship_type"]')?.value ?? null,
          lag: form.querySelector('[name="lag_value"]')?.value ?? null,
          unit: form.querySelector('[name="lag_unit"]')?.value ?? null,
        })),
      };
    })()`);
    assert(
      logicView.rows === 4 &&
        logicView.logicItems.length === 2 &&
        logicView.logicItems.some((text) => text.includes("NEW-100") && text.includes("NEW-200")) &&
        logicView.logicItems.some((text) => text.includes("NEW-200") && text.includes("NEW-300") && text.includes("SS")) &&
        logicView.editForms.length === 2 &&
        logicView.editForms.some(
          (form) =>
            form.id === "E2E-REL-SS" &&
            form.predecessor === "NEW-200" &&
            form.successor === "NEW-300" &&
            form.type === "SS" &&
            form.lag === "1" &&
            form.unit === "working-day" &&
            form.revision >= 1,
        ) &&
        logicView.gridNew200.includes("NEW-100 FS") &&
        logicView.gridNew300.includes("NEW-200 SS+1d") &&
        logicView.gridNew400 === "—",
      "the browser must render the persisted logic in the panel and the predecessors column: " +
        JSON.stringify(logicView),
    );

    await page.evaluate(`(() => {
      const form = document.querySelector("[data-relationship-create-form]");
      if (!form) throw new Error("RELATIONSHIP_FORM_MISSING");
      const set = (name, value) => {
        const field = form.querySelector('[name="' + name + '"]');
        if (!field) throw new Error("RELATIONSHIP_FIELD_MISSING_" + name);
        field.value = value;
        field.dispatchEvent(new Event("input", { bubbles: true }));
        field.dispatchEvent(new Event("change", { bubbles: true }));
      };
      set("predecessor_id", "NEW-300");
      set("successor_id", "NEW-400");
      set("relationship_type", "FS");
      set("lag_value", "0");
      set("lag_unit", "working-day");
      form.requestSubmit();
    })()`);
    await page.waitFor(
      `document.querySelectorAll("#cp-logic [data-relationship-id]").length === 3`,
      "third relationship created from the browser form",
    );
    const createdFromUi = await page.evaluate(`(() => {
      const items = Array.from(document.querySelectorAll("#cp-logic [data-relationship-id]"));
      const pair = (item) => item.querySelector(".cp-logic-pair")?.textContent ?? "";
      const target = items.find((item) => pair(item).includes("NEW-300") && pair(item).includes("NEW-400"));
      const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="NEW-400"]');
      return {
        count: items.length,
        target: target ? target.textContent.trim() : null,
        predecessorCell: row?.querySelector(".cp-logic-column")?.textContent?.trim() ?? "",
      };
    })()`);
    assert(
      createdFromUi.count === 3 &&
        createdFromUi.target &&
        createdFromUi.predecessorCell.includes("NEW-300 FS"),
      "the browser relationship form must persist and re-render the new link: " + JSON.stringify(createdFromUi),
    );
    const deleteTarget = await page.evaluate(`(() => {
      const items = Array.from(document.querySelectorAll("#cp-logic [data-relationship-id]"));
      const pair = (item) => item.querySelector(".cp-logic-pair")?.textContent ?? "";
      const target = items.find((item) => pair(item).includes("NEW-300") && pair(item).includes("NEW-400"));
      const button = target?.querySelector("[data-relationship-delete]");
      return button ? { id: button.dataset.relationshipDelete, revision: button.dataset.relationshipRevision } : null;
    })()`);
    assert(deleteTarget?.id, "the browser must expose a revision-aware delete control for persisted logic");
    // Deleting a dependency is confirmation-guarded in the Logic panel; answer
    // the dialog and count it instead of leaving the page blocked.
    await page.evaluate(`(() => {
      window.__relationshipConfirmCalls = 0;
      window.confirm = () => {
        window.__relationshipConfirmCalls += 1;
        return true;
      };
      return true;
    })()`);
    await page.click(`#cp-logic [data-relationship-id="${deleteTarget.id}"] [data-relationship-delete]`);
    await page.waitFor(
      `document.querySelectorAll("#cp-logic [data-relationship-id]").length === 2`,
      "relationship removed from the logic panel",
    );
    const relationshipConfirmCalls = await page.evaluate("window.__relationshipConfirmCalls ?? 0");
    assert(
      relationshipConfirmCalls === 1,
      `the Logic delete must ask once before removing the link, got ${relationshipConfirmCalls}`,
    );
    EVIDENCE.relationships.browser = {
      ...logicView,
      created_from_form: createdFromUi,
      deleted_relationship_id: deleteTarget.id,
      delete_confirm_calls: relationshipConfirmCalls,
    };
    record("browser logic panel and predecessors column match the persisted relationship model", {
      rows: logicView.rows,
      relationships: 2,
      created_from_form: Boolean(createdFromUi.target),
    });

    // Section H: the same persisted project runs through the shared scheduling
    // core. Settings are saved from the real form, then the snapshot + query
    // result must drive the result table and the Gantt bars.
    await page.waitForSelector("[data-schedule-settings-form]", "schedule settings form");
    await page.evaluate(`(() => {
      const select = document.querySelector('[data-schedule-settings-form] select[name="calendar_ref"]');
      if (!select) throw new Error("CALENDAR_SELECT_MISSING");
      const option = Array.from(select.options).find((item) => item.value);
      if (!option) throw new Error("CALENDAR_OPTION_MISSING");
      select.value = option.value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
    await page.click('[data-schedule-settings-form] button[type="submit"]');
    await page.waitFor(
      `Number(document.querySelector('[data-schedule-settings-form] input[name="record_revision"]')?.value ?? 0) > 0`,
      "persisted project schedule settings",
      30000,
    );
    // The Gantt toolbar (and its scale control) only renders once the run has
    // produced dated bars, and re-rendering it clears the result panel. So the
    // first run establishes the chart, the real Day control selects a tick per
    // dated boundary, and a second run repopulates the results on that axis.
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length === 4`,
      "authoritative rows for the persisted project",
      60000,
    );
    await page.click('[data-gantt-scale="day"]');
    await page.waitFor(
      `document.querySelector("#cp-gantt [data-gantt-scale-mode=\\"day\\"]") !== null`,
      "day timescale selected",
    );
    // The module stage remounts asynchronously after the re-render, so wait
    // for the run control before starting the results on the day axis.
    await page.waitForSelector("[data-run-schedule]", "run control after timescale change");
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length === 4 &&
        document.querySelectorAll("#cp-gantt [data-gantt-tick]").length >= 4`,
      "authoritative rows on the day timescale",
      60000,
    );
    const readRunFacts = () => page.evaluate(`(() => {
      const rows = Array.from(document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr")).map((row) =>
        Array.from(row.children).map((cell) => cell.textContent.trim())
      );
      const barLeft = (id) => {
        const bar = document.querySelector('[data-gantt-activity-id="' + id + '"] .cp-gantt-bar');
        return bar ? Number.parseFloat(bar.style.left) : null;
      };
      const ticks = Array.from(document.querySelectorAll("#cp-gantt [data-gantt-tick]")).map((tick) => ({
        date: tick.getAttribute("data-gantt-tick") ?? "",
        left: Number.parseFloat(tick.style.left),
      }));
      return {
        hash: document.querySelector("[data-run-results] .cp-schedule-result-meta code")?.textContent.trim() ?? "",
        rows,
        ticks,
        gantt: {
          rows: document.querySelectorAll("#cp-gantt [data-gantt-activity-id]").length,
          NEW_100: barLeft("NEW-100"),
          NEW_200: barLeft("NEW-200"),
          NEW_300: barLeft("NEW-300"),
          NEW_400: barLeft("NEW-400"),
        },
      };
    })()`);
    const loggedFirstRun = await readRunFacts();
    const runRow = (id) => loggedFirstRun.rows.find((row) => row[0] === id) ?? null;
    const new100First = runRow("NEW-100");
    const new200First = runRow("NEW-200");
    const new300First = runRow("NEW-300");
    const new400First = runRow("NEW-400");
    assert(
      loggedFirstRun.rows.length === 4 &&
        [new100First, new200First, new300First, new400First].every(
          (row) => row && row.every((value) => value.length > 0),
        ),
      "every persisted activity must receive a fully populated authoritative result: " +
        JSON.stringify(loggedFirstRun.rows),
    );
    const startOf = (row) => Date.parse(row?.[1] ?? "");
    assert(
      startOf(new200First) > startOf(new100First) &&
        startOf(new300First) > startOf(new200First) &&
        startOf(new400First) === startOf(new100First),
      "FS and SS+1 lag must produce the expected ordered start dates: " +
        JSON.stringify({ new100First, new200First, new300First, new400First }),
    );
    assert(
      loggedFirstRun.gantt.rows === 4 &&
        loggedFirstRun.gantt.NEW_100 !== null &&
        loggedFirstRun.gantt.NEW_400 === loggedFirstRun.gantt.NEW_100 &&
        loggedFirstRun.gantt.NEW_200 > loggedFirstRun.gantt.NEW_100 &&
        loggedFirstRun.gantt.NEW_300 > loggedFirstRun.gantt.NEW_200,
      "the Gantt bars must reflect the same authoritative dates as the result table: " +
        JSON.stringify(loggedFirstRun.gantt),
    );

    const new100Record = await page.evaluate(`(async () => {
      const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(wbsJourney.project_id)}) + "/p6/activities/NEW-100", {
        headers: {
          "X-Tenant-Id": ${JSON.stringify(wbsJourney.tenant_id)},
          "X-Project-Id": ${JSON.stringify(wbsJourney.project_id)},
          "X-Project-Revision": ${JSON.stringify(String(wbsJourney.revision))},
        },
      });
      const body = await response.json().catch(() => null);
      return { status: response.status, activity: body?.activity ?? null };
    })()`, { awaitPromise: true });
    assert(
      new100Record.status === 200 && new100Record.activity?.record_revision >= 1,
      `the activity must expose its revision for a safe update: ${JSON.stringify(new100Record)}`,
    );
    const durationUpdate = await page.evaluate(`(async () => {
      const response = await fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(wbsJourney.project_id)}) + "/p6/activities/NEW-100", {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          "X-Tenant-Id": ${JSON.stringify(wbsJourney.tenant_id)},
          "X-Project-Id": ${JSON.stringify(wbsJourney.project_id)},
          "X-Project-Revision": ${JSON.stringify(String(wbsJourney.revision))},
        },
        body: JSON.stringify({
          contract_version: "p6-activity-master-api.v1",
          expected_revision: ${Number(new100Record.activity.record_revision)},
          name: ${JSON.stringify(new100Record.activity.name)},
          duration_value: 4,
          duration_unit: "working-day",
          wbs_id: ${JSON.stringify(new100Record.activity.wbs_id)},
        }),
      });
      const body = await response.json().catch(() => null);
      return { status: response.status, body };
    })()`, { awaitPromise: true });
    assert(
      durationUpdate.status === 200,
      `the activity duration update must persist: ${JSON.stringify(durationUpdate)}`,
    );
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `(() => {
        const hash = document.querySelector("[data-run-results] .cp-schedule-result-meta code")?.textContent.trim() ?? "";
        return hash !== ${JSON.stringify(loggedFirstRun.hash)} &&
          document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length === 4;
      })()`,
      "recalculated authoritative snapshot after the duration change",
      60000,
    );
    const loggedSecondRun = await readRunFacts();
    const secondRow = (id) => loggedSecondRun.rows.find((row) => row[0] === id) ?? null;
    const dateFor = (snapshot, id) => String(snapshot.rows.find((row) => row[0] === id)?.[1] ?? "").slice(0, 10);
    const barMatchesStartTick = (snapshot, id, geometryKey) => {
      const date = dateFor(snapshot, id);
      const tick = snapshot.ticks.find((item) => item.date === date);
      const barLeft = snapshot.gantt[geometryKey];
      return Boolean(tick && Number.isFinite(tick.left) && barLeft !== null && Math.abs(barLeft - tick.left) < 0.01);
    };
    assert(
      loggedSecondRun.rows.length === 4 &&
        startOf(secondRow("NEW-100")) === startOf(loggedFirstRun.rows.find((row) => row[0] === "NEW-100")) &&
        startOf(secondRow("NEW-200")) > startOf(loggedFirstRun.rows.find((row) => row[0] === "NEW-200")) &&
        startOf(secondRow("NEW-300")) > startOf(loggedFirstRun.rows.find((row) => row[0] === "NEW-300")) &&
        dateFor(loggedSecondRun, "NEW-200") !== dateFor(loggedFirstRun, "NEW-200") &&
        dateFor(loggedSecondRun, "NEW-300") !== dateFor(loggedFirstRun, "NEW-300") &&
        barMatchesStartTick(loggedFirstRun, "NEW-200", "NEW_200") &&
        barMatchesStartTick(loggedFirstRun, "NEW-300", "NEW_300") &&
        barMatchesStartTick(loggedSecondRun, "NEW-200", "NEW_200") &&
        barMatchesStartTick(loggedSecondRun, "NEW-300", "NEW_300"),
      "changing duration must move the authoritative successor dates, and each Gantt bar must stay aligned with its own dated axis: " +
        JSON.stringify({
          firstRows: loggedFirstRun.rows,
          secondRows: loggedSecondRun.rows,
          firstGantt: loggedFirstRun.gantt,
          secondGantt: loggedSecondRun.gantt,
          firstTicks: loggedFirstRun.ticks,
          secondTicks: loggedSecondRun.ticks,
        }),
    );
    EVIDENCE.relationships.schedule = {
      first_run: { hash: loggedFirstRun.hash, rows: loggedFirstRun.rows, gantt: loggedFirstRun.gantt },
      second_run: { hash: loggedSecondRun.hash, rows: loggedSecondRun.rows, gantt: loggedSecondRun.gantt },
      duration_update_status: durationUpdate.status,
      source:
        "settings form -> POST /p6/schedule/snapshots -> POST /api/v1/schedule/query -> result table + Gantt",
    };
    record("authoritative CPM output drives the result table and Gantt for FS/SS logic", {
      rows: loggedFirstRun.rows.length,
      first_hash: loggedFirstRun.hash.slice(0, 12),
      second_hash: loggedSecondRun.hash.slice(0, 12),
    });

    // Section H2: the Gantt is a real presentation of the same persisted logic.
    // Dependency arrows must keep the stored FS/SS semantics, the axis must show
    // canonical schedule dates, and the day/week/month control must only change
    // the rendered tick density.
    const readGanttGraph = () => page.evaluate(`(() => {
      const links = Array.from(document.querySelectorAll("#cp-gantt path[data-gantt-link]")).map((path) => ({
        id: path.getAttribute("data-gantt-link"),
        type: path.getAttribute("data-link-type"),
        from: path.getAttribute("data-link-from"),
        to: path.getAttribute("data-link-to"),
        d: path.getAttribute("d"),
      }));
      const ticks = Array.from(document.querySelectorAll("#cp-gantt [data-gantt-tick]")).map((tick) => ({
        date: tick.getAttribute("data-gantt-tick"),
        label: tick.textContent.trim(),
        left: Number.parseFloat(tick.style.left),
      }));
      return {
        mode: document.querySelector("#cp-gantt [data-gantt-scale-mode]")?.getAttribute("data-gantt-scale-mode") ?? "",
        links,
        ticks,
        rows: document.querySelectorAll("#cp-gantt [data-gantt-activity-id]").length,
      };
    })()`);
    const validTicks = (ticks) =>
      ticks.length > 0 &&
      ticks.every((tick) => /^\d{4}-\d{2}-\d{2}$/.test(tick.date) && tick.label.length > 0 && Number.isFinite(tick.left) && tick.left >= 0 && tick.left <= 100) &&
      ticks.every((tick, index) => index === 0 || tick.left >= ticks[index - 1].left);
    const dayGraph = await readGanttGraph();
    assert(
      dayGraph.mode === "day" &&
        dayGraph.rows === 4 &&
        dayGraph.links.length === 2 &&
        dayGraph.links.some((link) => link.type === "FS" && link.from === "NEW-100" && link.to === "NEW-200" && /^M [\d.]+ [\d.]+ H /.test(link.d)) &&
        dayGraph.links.some((link) => link.type === "SS" && link.from === "NEW-200" && link.to === "NEW-300" && /^M [\d.]+ [\d.]+ H /.test(link.d)) &&
        validTicks(dayGraph.ticks),
      "the Gantt must draw persisted FS/SS arrows on a dated day axis: " + JSON.stringify(dayGraph),
    );
    await page.click('#cp-gantt [data-gantt-scale="week"]');
    await page.waitFor(
      `document.querySelector('#cp-gantt [data-gantt-scale-mode]')?.getAttribute('data-gantt-scale-mode') === "week"`,
      "weekly Gantt axis",
    );
    const weekGraph = await readGanttGraph();
    await page.click('#cp-gantt [data-gantt-scale="month"]');
    await page.waitFor(
      `document.querySelector('#cp-gantt [data-gantt-scale-mode]')?.getAttribute('data-gantt-scale-mode') === "month"`,
      "monthly Gantt axis",
    );
    const monthGraph = await readGanttGraph();
    const visibleStart = new Date(dayGraph.ticks[0].date + "T00:00:00Z");
    const visibleEnd = new Date(dayGraph.ticks[dayGraph.ticks.length - 1].date + "T00:00:00Z");
    const nextMonthStart = new Date(Date.UTC(
      visibleStart.getUTCFullYear(),
      visibleStart.getUTCMonth() + 1,
      1,
    ));
    const hasMonthBoundaryInsideRange = monthGraph.ticks.some((tick) =>
      tick.date.endsWith("-01") && new Date(tick.date + "T00:00:00Z") <= visibleEnd,
    );
    // A short visible range wholly inside one month has no month-boundary
    // tick to label. In that case the canonical range-start tick is correct;
    // do not require an out-of-range first-of-month label to be fabricated.
    const monthAxisMatchesVisibleRange = hasMonthBoundaryInsideRange
      || (
        nextMonthStart > visibleEnd &&
        monthGraph.ticks.length === 1 &&
        monthGraph.ticks[0].date === dayGraph.ticks[0].date
      );
    assert(
      weekGraph.mode === "week" &&
        monthGraph.mode === "month" &&
        validTicks(weekGraph.ticks) &&
        validTicks(monthGraph.ticks) &&
        dayGraph.ticks.length > weekGraph.ticks.length &&
        weekGraph.ticks[0].date === dayGraph.ticks[0].date &&
        weekGraph.ticks.length >= 2 &&
        // The weekly axis keeps the range-start label and then snaps to
        // Mondays, so only the snapped ticks are required to be 7 days apart.
        weekGraph.ticks.slice(1).every((tick) =>
          new Date(tick.date + "T00:00:00Z").getUTCDay() === 1
        ) &&
        weekGraph.ticks.slice(2).every((tick, index) =>
          Date.parse(tick.date) - Date.parse(weekGraph.ticks[index + 1].date) === 7 * 24 * 60 * 60 * 1000
        ) &&
        monthGraph.ticks[0].date === dayGraph.ticks[0].date &&
        monthAxisMatchesVisibleRange,
      "changing the Gantt scale must change only the rendered axis density: " +
        JSON.stringify({
          day: dayGraph.ticks,
          week: weekGraph.ticks,
          month: monthGraph.ticks,
          nextMonthStart: nextMonthStart.toISOString().slice(0, 10),
          visibleEnd: visibleEnd.toISOString().slice(0, 10),
        }),
    );
    await page.click('#cp-gantt [data-gantt-scale="day"]');
    await page.waitFor(
      `document.querySelector('#cp-gantt [data-gantt-scale-mode]')?.getAttribute('data-gantt-scale-mode') === "day"`,
      "restored daily Gantt axis",
    );
    const restoredGraph = await readGanttGraph();
    assert(
      restoredGraph.mode === "day" && restoredGraph.rows === 4 && restoredGraph.links.length === 2,
      "returning to the day scale must keep the same rows and arrows: " + JSON.stringify(restoredGraph),
    );
    EVIDENCE.relationships.gantt = {
      day: { ticks: dayGraph.ticks.length, links: dayGraph.links },
      week: { ticks: weekGraph.ticks.length, dates: weekGraph.ticks.map((tick) => tick.date) },
      month: { ticks: monthGraph.ticks.length, dates: monthGraph.ticks.map((tick) => tick.date) },
      source: "persisted relationships + authoritative schedule facts -> #cp-gantt axis, arrows and scale control",
    };
    record("Gantt draws persisted FS/SS arrows, a dated axis and day/week/month scales", {
      links: dayGraph.links.map((link) => link.type).join(","),
      day_ticks: dayGraph.ticks.length,
      week_ticks: weekGraph.ticks.length,
      month_ticks: monthGraph.ticks.length,
    });

    // Section H4: a persisted calendar holiday must be consumed by the shared
    // scheduling core. The browser only stores the canonical date through the
    // calendar API; the next authoritative calculation must move the affected
    // activity and its SS successor in both the table and the Gantt, and a
    // re-mounted panel must re-read the same exception from the server.
    await page.waitForSelector(
      "[data-calendar-holidays] form[data-calendar-holiday-form]",
      "calendar holiday form",
    );
    const holidayCalendar = await page.evaluate(`(() => {
      const raw = document.querySelector('[data-schedule-settings-form] select[name="calendar_ref"]')?.value ?? "";
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      return { id: parsed.id, version: parsed.version };
    })()`);
    assert(
      Boolean(holidayCalendar && holidayCalendar.id && holidayCalendar.version),
      "the saved settings must reference a real project calendar for holidays",
    );
    const secondRowOf = (id) => loggedSecondRun.rows.find((row) => row[0] === id) ?? null;
    const holidayDate = String(secondRowOf("NEW-200")?.[1] ?? "").slice(0, 10);
    assert(
      /^\d{4}-\d{2}-\d{2}$/.test(holidayDate),
      "the authoritative NEW-200 start must expose a canonical date: " +
        JSON.stringify(secondRowOf("NEW-200")),
    );
    await page.evaluate(`(() => {
      const input = document.querySelector('[data-calendar-holidays] input[data-holiday-date]');
      const form = document.querySelector('[data-calendar-holidays] form[data-calendar-holiday-form]');
      if (!input || !form) throw new Error("HOLIDAY_FORM_MISSING");
      input.value = ${JSON.stringify(holidayDate)};
      input.dispatchEvent(new Event("input", { bubbles: true }));
      form.requestSubmit();
      return true;
    })()`);
    await page.waitFor(
      `document.querySelector('[data-calendar-holidays] [data-holiday-status]')?.getAttribute('data-state') === "success"`,
      "saved calendar holiday",
      30000,
    );
    const holidayState = await page.evaluate(`(() => ({
      records: Array.from(document.querySelectorAll('[data-calendar-holidays] [data-holiday-record]')).map((item) => item.getAttribute('data-holiday-record')),
      status: document.querySelector('[data-calendar-holidays] [data-holiday-status]')?.textContent?.trim() ?? "",
      run_rows: document.querySelectorAll('[data-run-results] .cp-schedule-result-table tbody tr').length,
      run_status: document.querySelector('[data-run-status]')?.textContent?.trim() ?? "",
    }))()`);
    assert(
      holidayState.records.includes(holidayDate) && holidayState.run_rows === 0,
      "the saved holiday must be listed from the server and invalidate the cached calculation: " +
        JSON.stringify(holidayState),
    );
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length === 4`,
      "authoritative rows after the holiday",
      60000,
    );
    const holidayRun = await readRunFacts();
    const holidayRow = (id) => holidayRun.rows.find((row) => row[0] === id) ?? null;
    const holidayGraph = await readGanttGraph();
    // Bar positions are a percentage of the same authoritative date range the
    // day ticks use, so a moved start must sit exactly on its new date tick.
    const tickLeftOf = (graph, date) => graph.ticks.find((tick) => tick.date === date)?.left ?? null;
    const new200Tick = tickLeftOf(holidayGraph, String(holidayRow("NEW-200")?.[1] ?? "").slice(0, 10));
    const new300Tick = tickLeftOf(holidayGraph, String(holidayRow("NEW-300")?.[1] ?? "").slice(0, 10));
    assert(
      holidayRun.hash !== loggedSecondRun.hash &&
        startOf(holidayRow("NEW-100")) === startOf(secondRowOf("NEW-100")) &&
        startOf(holidayRow("NEW-400")) === startOf(secondRowOf("NEW-400")) &&
        startOf(holidayRow("NEW-200")) > startOf(secondRowOf("NEW-200")) &&
        startOf(holidayRow("NEW-300")) > startOf(secondRowOf("NEW-300")) &&
        holidayRun.gantt.NEW_100 === loggedSecondRun.gantt.NEW_100 &&
        holidayGraph.mode === "day" &&
        holidayGraph.rows === 4 &&
        new200Tick !== null &&
        Math.abs(holidayRun.gantt.NEW_200 - new200Tick) < 0.01 &&
        new300Tick !== null &&
        Math.abs(holidayRun.gantt.NEW_300 - new300Tick) < 0.01,
      "the persisted holiday must push NEW-200 and its SS successor while leaving the predecessor untouched: " +
        JSON.stringify({
          second: loggedSecondRun.rows,
          holiday: holidayRun.rows,
          gantt: { second: loggedSecondRun.gantt, holiday: holidayRun.gantt, new200Tick, new300Tick },
        }),
    );
    // Leave the schedule menu and return: the panels remount and re-read the
    // exception rows from the API instead of keeping browser state.
    await page.click('[data-menu="project"]');
    await page.click('[data-menu="schedule"]');
    await page.waitForSelector(
      `[data-calendar-holidays] [data-holiday-record="${holidayDate}"]`,
      "holiday re-read from the server after the panel remounts",
      30000,
    );
    await page.waitForSelector("[data-run-schedule]", "run control after remount");
    await page.click("[data-run-schedule]");
    await page.waitFor(
      `(() => {
        const hash = document.querySelector("[data-run-results] .cp-schedule-result-meta code")?.textContent.trim() ?? "";
        return hash !== ${JSON.stringify(holidayRun.hash)} &&
          document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length === 4;
      })()`,
      "fresh authoritative rows after the remount",
      60000,
    );
    const holidayRerun = await readRunFacts();
    assert(
      JSON.stringify(holidayRerun.rows) === JSON.stringify(holidayRun.rows) &&
        holidayRerun.gantt.NEW_200 === holidayRun.gantt.NEW_200 &&
        holidayRerun.gantt.NEW_300 === holidayRun.gantt.NEW_300,
      "re-reading the persisted holiday must reproduce the same authoritative dates: " +
        JSON.stringify({ first: holidayRun.rows, rerun: holidayRerun.rows }),
    );
    EVIDENCE.relationships.holiday = {
      calendar: holidayCalendar,
      date: holidayDate,
      list_after_save: holidayState.records,
      run_after_save: { hash: holidayRun.hash, rows: holidayRun.rows, gantt: holidayRun.gantt },
      run_after_remount: { hash: holidayRerun.hash, rows: holidayRerun.rows },
      source:
        "holiday form -> POST /p6/calendars/{id}/{version}/exceptions -> GET exceptions -> snapshot/query -> table + Gantt",
    };
    record("a persisted calendar holiday changes authoritative CPM dates and survives a panel remount", {
      date: holidayDate,
      new200_before: secondRowOf("NEW-200")?.[1],
      new200_after: holidayRow("NEW-200")?.[1],
    });

    // Section H3: project settings edit against the real API. The panel loads
    // the authoritative row, saves under its revision, refuses a stale save
    // after another writer bumped the project, and only then accepts a reloaded
    // save. Nothing is computed or stored in the browser.
    await page.click("[data-project-settings]");
    await page.waitFor(
      `(() => {
        const name = document.querySelector('[data-project-settings-panel] [data-project-settings-form] [name="name"]');
        const revision = document.querySelector('[data-project-settings-panel] [data-project-settings-revision]');
        return Boolean(name && name.value && revision && /R\\d+/.test(revision.textContent || ""));
      })()`,
      "project settings panel loaded from the API",
    );
    const settingsLoaded = await page.evaluate(`(() => ({
      name: document.querySelector('[data-project-settings-form] [name="name"]')?.value ?? "",
      description: document.querySelector('[data-project-settings-form] [name="description"]')?.value ?? "",
      start_date: document.querySelector('[data-project-settings-form] [name="start_date"]')?.value ?? "",
      date_system: document.querySelector('[data-project-settings-form] [name="date_system"]')?.value ?? "",
      revision: document.querySelector('[data-project-settings-revision]')?.textContent?.trim() ?? "",
    }))()`);
    assert(
      settingsLoaded.name === createdProjectName &&
        settingsLoaded.description === createdProjectDescription &&
        settingsLoaded.start_date === "2026-10-07" &&
        settingsLoaded.date_system === "jalali",
      "the settings panel must load the persisted project metadata: " +
        JSON.stringify(settingsLoaded),
    );

    // The lifecycle revision is driven by the server; assert relative to the
    // revision the panel actually loaded instead of assuming a fixed number.
    const revisionOf = (text) => {
      const match = /R(\d+)/.exec(text || "");
      return match ? Number(match[1]) : -1;
    };
    const baseRevision = revisionOf(settingsLoaded.revision);
    assert(baseRevision === 0, "the freshly created project must load at revision 0: " + JSON.stringify(settingsLoaded));

    const editedProjectName = `${createdProjectName} edited`;
    const submitSettings = async (name, description, startDate, dateSystem) => {
      await page.evaluate(
        `(() => {
          const form = document.querySelector('[data-project-settings-form]');
          const name = document.querySelector('[data-project-settings-form] [name="name"]');
          const description = document.querySelector('[data-project-settings-form] [name="description"]');
          const startDate = document.querySelector('[data-project-settings-form] [name="start_date"]');
          const dateSystem = document.querySelector('[data-project-settings-form] [name="date_system"]');
          if (!form || !name || !description || !startDate || !dateSystem) throw new Error("PROJECT_SETTINGS_FORM_MISSING");
          name.value = ${JSON.stringify(name)};
          description.value = ${JSON.stringify(description)};
          startDate.value = ${JSON.stringify(startDate)};
          dateSystem.value = ${JSON.stringify(dateSystem)};
          form.requestSubmit();
          return true;
        })()`,
      );
      await page.waitFor(
        `document.querySelector('[data-project-settings-status]')?.getAttribute('data-state') !== "info"`,
        "project settings save result",
      );
      return page.evaluate(`(() => ({
        state: document.querySelector('[data-project-settings-status]')?.getAttribute('data-state') ?? "",
        text: document.querySelector('[data-project-settings-status]')?.textContent?.trim() ?? "",
        revision: document.querySelector('.cp-revision')?.textContent?.trim() ?? "",
        panelRevision: document.querySelector('[data-project-settings-revision]')?.textContent?.trim() ?? "",
      }))()`);
    };

    const savedSettings = await submitSettings(
      editedProjectName, "Edited in the project settings panel", "2026-12-01", "jalali",
    );
    assert(
      savedSettings.state === "success" &&
        revisionOf(savedSettings.revision) === 0 &&
        revisionOf(savedSettings.panelRevision) === baseRevision + 1,
      "a successful save must advance only the configuration revision and leave the " +
        "workspace data revision untouched: " + JSON.stringify(savedSettings),
    );
    const projectAfterEdit = await page.evaluate(
      `(async () => {
        const projects = await fetch("/api/projects").then((response) => response.json());
        const project = projects.projects.find(
          (item) => item.name === ${JSON.stringify(editedProjectName)},
        );
        const response = await fetch("/api/projects/" + encodeURIComponent(project.project_id));
        return { project: (await response.json()).project, status: response.status };
      })()`,
      { awaitPromise: true },
    );
    assert(
      projectAfterEdit.status === 200 &&
        projectAfterEdit.project.description === "Edited in the project settings panel" &&
        projectAfterEdit.project.start_date === "2026-12-01" &&
        projectAfterEdit.project.date_system === "jalali" &&
        projectAfterEdit.project.settings_revision === baseRevision + 1 &&
        projectAfterEdit.project.revision === 0,
      "the saved metadata must be re-readable from the project API: " +
        JSON.stringify(projectAfterEdit),
    );

    // Another writer advances the project revision while this panel still holds
    // the previous one. The next save must be rejected as a conflict, never
    // silently overwrite the newer row.
    const concurrentEdit = await page.evaluate(
      `(async () => {
        const projects = await fetch("/api/projects").then((response) => response.json());
        const project = projects.projects.find(
          (item) => item.project_id === ${JSON.stringify(wbsJourney.project_id)},
        );
        const response = await fetch("/api/projects/" + encodeURIComponent(project.project_id), {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            name: project.name,
            description: "Concurrent editor value",
            start_date: project.start_date,
            date_system: project.date_system,
            primary_calendar_id: project.primary_calendar_id,
            expected_revision: project.settings_revision,
          }),
        });
        return { status: response.status, body: await response.json() };
      })()`,
      { awaitPromise: true },
    );
    assert(
      concurrentEdit.status === 200 &&
        concurrentEdit.body.project?.settings_revision === baseRevision + 2 &&
        concurrentEdit.body.project?.revision === 0,
      "the concurrent writer must advance the configuration revision: " +
        JSON.stringify(concurrentEdit),
    );
    const staleSave = await submitSettings(
      "Stale overwrite attempt", "must not persist", "2026-12-01", "jalali",
    );
    assert(
      staleSave.state === "conflict" &&
        staleSave.text.length > 0 &&
        (await page.evaluate(
          `Boolean(document.querySelector('[data-project-settings-reload]') && !document.querySelector('[data-project-settings-reload]').hidden)`,
        )),
      "a stale save must show a conflict and offer an explicit reload: " +
        JSON.stringify(staleSave),
    );
    const afterStale = await page.evaluate(
      `fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(wbsJourney.project_id)})).then((response) => response.json())`,
      { awaitPromise: true },
    );
    assert(
      afterStale.project.name === editedProjectName &&
        afterStale.project.description === "Concurrent editor value" &&
        afterStale.project.settings_revision === baseRevision + 2,
      "a rejected stale save must not overwrite the newer project row: " +
        JSON.stringify(afterStale),
    );

    await page.click("[data-project-settings-reload]");
    await page.waitFor(
      `document.querySelector('[data-project-settings-form] [name="description"]')?.value === "Concurrent editor value"`,
      "project settings reload latest values",
    );
    const finalProjectName = `${editedProjectName} final`;
    const reloadedSave = await submitSettings(
      finalProjectName, "Reloaded and saved", "2026-12-07", "gregorian",
    );
    assert(
      reloadedSave.state === "success" &&
        revisionOf(reloadedSave.panelRevision) === baseRevision + 3 &&
        revisionOf(reloadedSave.revision) === 0,
      "saving after reload must succeed against the latest revision: " +
        JSON.stringify(reloadedSave),
    );
    const finalProject = await page.evaluate(
      `fetch("/api/projects/" + encodeURIComponent(${JSON.stringify(wbsJourney.project_id)})).then((response) => response.json())`,
      { awaitPromise: true },
    );
    assert(
      finalProject.project?.name === finalProjectName &&
        finalProject.project?.description === "Reloaded and saved" &&
        finalProject.project?.start_date === "2026-12-07" &&
        finalProject.project?.date_system === "gregorian" &&
        finalProject.project?.settings_revision === baseRevision + 3 &&
        finalProject.project?.revision === 0,
      "the reloaded save must persist the full edited metadata: " +
        JSON.stringify(finalProject),
    );
    await page.click("[data-project-settings-close]");
    await page.waitFor(
      `!document.querySelector('[data-project-settings-panel]')`,
      "project settings panel closes",
    );
    EVIDENCE.project_settings = {
      loaded: settingsLoaded,
      saved: savedSettings,
      stale_conflict: staleSave,
      reloaded_save: reloadedSave,
      after_stale: afterStale.project,
      after_first_save: projectAfterEdit.project,
      final_project: finalProject.project,
      source: "settings button -> GET /api/projects/{id} -> PATCH with expected_revision -> 200/201 success, 409 conflict, reload, save",
    };
    record("project settings edit is revision-guarded and refuses stale overwrites", {
      saved_revision: savedSettings.revision,
      stale_state: staleSave.state,
      final_revision: reloadedSave.revision,
    });

    // Section H5: the assistant action surface is approval-gated end to end. A
    // proposal must leave the persisted workspace untouched, approval must still
    // not write, and only explicit execution may create the WBS-bound activity.
    // The grid, Gantt and read-back must then come from the server, not from an
    // optimistic local row.
    let aiCreatedActivityId = null;
    if (health?.assistant?.actions_enabled === true) {
      const rowsBeforeProposal = await page.count('#cp-activity-grid tbody tr[data-activity-id]');
      assert(
        rowsBeforeProposal === 4,
        "the assistant journey must start from the four persisted activities",
      );
      await page.evaluate(`(() => {
        const panel = document.querySelector("#cp-ai-action-panel");
        if (!panel) throw new Error("AI_ACTION_PANEL_MISSING");
        panel.open = true;
        const refresh = panel.querySelector(".cp-ai-action-list-header button");
        if (!refresh) throw new Error("AI_ACTION_REFRESH_MISSING");
        refresh.click();
        return true;
      })()`);
      await page.waitFor(
        `(() => {
          const select = document.querySelector('#cp-ai-action-panel select[name="wbs_id"]');
          return Boolean(select && !select.disabled &&
            Array.from(select.options).some((option) => option.value === "E2E-WBS-DESIGN"));
        })()`,
        "assistant WBS options loaded from the persisted tree",
      );
      await page.evaluate(`(() => {
        const panel = document.querySelector("#cp-ai-action-panel");
        const form = panel?.querySelector("form.cp-ai-action-form");
        if (!panel || !form) throw new Error("AI_ACTION_FORM_MISSING");
        const set = (name, value) => {
          const field = form.querySelector('[name="' + name + '"]');
          if (!field) throw new Error("AI_ACTION_FIELD_MISSING_" + name);
          field.value = value;
          field.dispatchEvent(new Event("input", { bubbles: true }));
          field.dispatchEvent(new Event("change", { bubbles: true }));
        };
        set("wbs_id", "E2E-WBS-DESIGN");
        set("activity_id", "AI-100");
        set("name", "Assistant proposed activity");
        set("duration_value", "2");
        set("duration_unit", "working-day");
        form.requestSubmit();
        return true;
      })()`);
      await page.waitFor(
        `(() => {
          const items = Array.from(document.querySelectorAll("#cp-ai-action-panel .cp-ai-action-proposal"));
          return items.some((item) => (item.textContent || "").includes("AI-100") &&
            Boolean(item.querySelector(".cp-ai-action-controls")));
        })()`,
        "assistant proposal awaiting explicit approval",
      );
      const proposedState = await page.evaluate(`(async () => {
        const proposals = await fetch(
          "/api/projects/" + encodeURIComponent(${JSON.stringify(wbsJourney.project_id)}) + "/ai/actions/proposals",
        ).then((response) => response.json());
        const workspace = await fetch("/api/v2/workspace/control-room/read", {
          headers: {
            "X-Tenant-Id": ${JSON.stringify(wbsJourney.tenant_id)},
            "X-Project-Id": ${JSON.stringify(wbsJourney.project_id)},
            "X-Project-Revision": ${JSON.stringify(String(wbsJourney.revision))},
          },
        }).then((response) => response.json());
        return {
          rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
          proposals: (proposals.proposals || []).map((proposal) => ({
            id: proposal.proposal_id,
            status: proposal.status,
            activity_id: proposal.payload?.activity_id ?? null,
            wbs_id: proposal.payload?.wbs_id ?? null,
          })),
          activityIds: (workspace.workspace?.activities || []).map((activity) => activity.id),
        };
      })()`, { awaitPromise: true });
      assert(
        proposedState.rows === 4 &&
          proposedState.proposals.length === 1 &&
          proposedState.proposals[0].status === "proposed" &&
          proposedState.proposals[0].activity_id === "AI-100" &&
          proposedState.proposals[0].wbs_id === "E2E-WBS-DESIGN" &&
          !proposedState.activityIds.includes("AI-100"),
        "a proposal must not create the activity or change the persisted workspace: " +
          JSON.stringify(proposedState),
      );
      const aiProposalId = proposedState.proposals[0].id;

      await page.evaluate(`(() => {
        const items = Array.from(document.querySelectorAll("#cp-ai-action-panel .cp-ai-action-proposal"));
        const item = items.find((candidate) => (candidate.textContent || "").includes("AI-100"));
        const approve = item?.querySelector(".cp-ai-action-controls button.cp-ai-action-primary");
        if (!approve) throw new Error("AI_ACTION_APPROVE_MISSING");
        approve.click();
        return true;
      })()`);
      await page.waitFor(
        `(() => {
          const items = Array.from(document.querySelectorAll("#cp-ai-action-panel .cp-ai-action-proposal"));
          const item = items.find((candidate) => (candidate.textContent || "").includes("AI-100"));
          return Boolean(item) && (item.textContent || "").includes("Proposal approved");
        })()`,
        "assistant proposal approved explicitly",
      );
      const afterApproval = await page.evaluate(`(async () => {
        const proposals = await fetch(
          "/api/projects/" + encodeURIComponent(${JSON.stringify(wbsJourney.project_id)}) + "/ai/actions/proposals",
        ).then((response) => response.json());
        return {
          rows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
          statuses: (proposals.proposals || []).map((proposal) => proposal.status),
        };
      })()`, { awaitPromise: true });
      assert(
        afterApproval.rows === 4 &&
          afterApproval.statuses.length === 1 &&
          afterApproval.statuses[0] === "approved",
        "approval alone must not create the activity: " + JSON.stringify(afterApproval),
      );

      await page.evaluate(`(() => {
        const items = Array.from(document.querySelectorAll("#cp-ai-action-panel .cp-ai-action-proposal"));
        const item = items.find((candidate) => (candidate.textContent || "").includes("AI-100"));
        const execute = item?.querySelector("button.cp-ai-action-primary");
        if (!execute) throw new Error("AI_ACTION_EXECUTE_MISSING");
        execute.click();
        return true;
      })()`);
      // Execution writes through the authoritative API and the panel asks the
      // workspace to reload. The new row must appear because the server now
      // returns it, not because the browser appended anything optimistically.
      await page.waitFor(
        `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === 5`,
        "assistant-created activity read back from the workspace",
        30000,
      );
      await page.waitFor(
        `(() => {
          const result = document.querySelector("#cp-ai-action-panel .cp-ai-action-result");
          const text = result?.textContent ?? "";
          return text.includes("AI-100") && text.includes("E2E-WBS-DESIGN");
        })()`,
        "executed proposal result read back from the server",
        30000,
      );
      const executedState = await page.evaluate(`(async () => {
        const proposals = await fetch(
          "/api/projects/" + encodeURIComponent(${JSON.stringify(wbsJourney.project_id)}) + "/ai/actions/proposals",
        ).then((response) => response.json());
        const workspace = await fetch("/api/v2/workspace/control-room/read", {
          headers: {
            "X-Tenant-Id": ${JSON.stringify(wbsJourney.tenant_id)},
            "X-Project-Id": ${JSON.stringify(wbsJourney.project_id)},
            "X-Project-Revision": ${JSON.stringify(String(wbsJourney.revision))},
          },
        }).then((response) => response.json());
        const row = document.querySelector('#cp-activity-grid tbody tr[data-activity-id="AI-100"]');
        return {
          rows: Array.from(
            document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]"),
          ).map((item) => item.dataset.activityId),
          rowText: row?.textContent ?? "",
          proposal: (proposals.proposals || [])[0] ?? null,
          activity: (workspace.workspace?.activities || []).find(
            (item) => item.id === "AI-100",
          ) ?? null,
        };
      })()`, { awaitPromise: true });
      assert(
        executedState.rows.length === 5 &&
          executedState.rows.includes("AI-100") &&
          executedState.rowText.includes("Assistant proposed activity") &&
          executedState.proposal?.status === "executed" &&
          executedState.proposal?.result?.activity?.activity_id === "AI-100" &&
          executedState.proposal?.result?.activity?.wbs_id === "E2E-WBS-DESIGN" &&
          executedState.activity?.wbs_id === "E2E-WBS-DESIGN",
        "execution must persist the WBS-bound activity and expose it through the workspace read: " +
          JSON.stringify(executedState),
      );
      aiCreatedActivityId = "AI-100";

      // The new activity must also enter the shared scheduling core; otherwise
      // the Gantt would be showing a different dataset than the grid.
      await page.click("[data-run-schedule]");
      await page.waitFor(
        `document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr").length === 5`,
        "assistant-created activity included in the authoritative schedule",
        60000,
      );
      const assistantSchedule = await page.evaluate(`(() => {
        const rows = Array.from(
          document.querySelectorAll("[data-run-results] .cp-schedule-result-table tbody tr"),
        ).map((row) => Array.from(row.children).map((cell) => cell.textContent.trim()));
        return {
          rows,
          aiRow: rows.find((row) => row[0] === "AI-100") ?? null,
          ganttRows: document.querySelectorAll("#cp-gantt [data-gantt-activity-id]").length,
          ganttAi: Boolean(document.querySelector('[data-gantt-activity-id="AI-100"] .cp-gantt-bar')),
        };
      })()`);
      assert(
        assistantSchedule.aiRow &&
          assistantSchedule.aiRow.every((value) => value.length > 0) &&
          assistantSchedule.ganttRows === 5 &&
          assistantSchedule.ganttAi,
        "the AI-created activity must receive authoritative dates and a Gantt bar: " +
          JSON.stringify(assistantSchedule),
      );
      await page.screenshot("12c-admin-assistant-action.png");
      EVIDENCE.assistant_action = {
        proposal_id: aiProposalId,
        before_proposal: proposedState,
        after_approval: afterApproval,
        executed: {
          rows: executedState.rows,
          proposal_status: executedState.proposal?.status ?? null,
          result: executedState.proposal?.result ?? null,
          activity: executedState.activity,
        },
        schedule: { rows: assistantSchedule.rows, gantt: assistantSchedule.ganttRows },
        viewer_denied: viewerAiProposal,
        source:
          "panel form -> POST /ai/actions/proposals (no write) -> POST .../decision -> POST .../execute -> GET proposals + v2 workspace read -> schedule query + Gantt",
      };
      record("assistant proposes without writing, then approval and execution persist a WBS-bound activity", {
        proposal_id: aiProposalId,
        rows_after_execution: executedState.rows.length,
        scheduled_rows: assistantSchedule.rows.length,
        wbs_id: executedState.activity?.wbs_id ?? null,
      });
    } else {
      EVIDENCE.assistant_action = {
        available: false,
        reason:
          "the preview runtime did not enable CUBI_AI_ACTIONS_ENABLED, so the proposal surface is honestly reported as unavailable",
      };
      record("assistant action surface is disabled on this runtime and not simulated", {
        actions_enabled: false,
      });
    }

    // First-run journey on a real account with no project membership. This is
    // not a mocked state: the newcomer session, the empty project list and the
    // created project all go through the same preview API and SQLite store.
    await page.click("#cubi-preview-banner button");
    await page.waitFor(`location.pathname === "/login"`, "logout before newcomer login returns sign-in");
    await page.navigate(
      `${baseUrl}/app?view=live`,
      'form[action="/preview/login"]',
      "newcomer login after sign out",
      `${baseUrl}/login`,
    );
    await page.click('button[name="role"][value="newcomer"]');
    await page.waitFor(
      `location.pathname === "/app" &&
       new URLSearchParams(location.search).get("view") === "live"`,
      "newcomer returns to the requested live workspace",
    );
    await page.navigate(
      `${baseUrl}/app?view=live`,
      ".cp-project-selection",
      "newcomer first-run page in live workspace",
    );
    // The stored workspace language is English from the earlier explicit
    // choice; select it again only if a different profile locale won.
    if ((await page.evaluate(`document.documentElement.lang`)) !== "en") {
      await page.setSelect("[data-bootstrap-language]", "en");
      await page.waitFor(
        `document.documentElement.lang === "en" && document.documentElement.dir === "ltr"`,
        "English first-run page",
      );
    }
    const firstRun = await page.evaluate(`(() => ({
      heading: document.querySelector(".cp-project-selection h1")?.textContent?.trim() ?? "",
      description: document.querySelector(".cp-project-selection > p")?.textContent?.trim() ?? "",
      projectOptions: Array.from(document.querySelectorAll(".cp-project-option")).map((option) => option.dataset.projectId),
      hasCreateForm: Boolean(document.querySelector('.cp-project-create-form input[name="projectName"]')),
      hasErrorPage: Boolean(document.querySelector(".cp-shell-error")),
      rawMessageKey: /error\\.[a-z0-9._-]+/i.test(document.body.textContent ?? ""),
      documentLang: document.documentElement.lang,
      documentDir: document.documentElement.dir,
    }))()`);
    // The three shared reference projects are visible to every authenticated
    // tenant user with no membership row; the newcomer's own fixtures must not
    // leak, and the create form must remain the real next step.
    assert(
      JSON.stringify(firstRun.projectOptions) === JSON.stringify(["CUBI-REF-003", "CUBI-REF-002", "CUBI-REF-001"]),
      "the first-run account must receive exactly the three shared reference projects: " + JSON.stringify(firstRun.projectOptions),
    );
    assert(firstRun.hasCreateForm, "the first-run page must offer the real create-project form");
    assert(!firstRun.hasErrorPage, "shared references must not render as a dead-end error page");
    assert(!firstRun.rawMessageKey, "no raw error message key may be shown to the user");
    assert(firstRun.heading === "Select project", "the first-run heading must offer the real next step");

    await page.setSelect("[data-bootstrap-language]", "fa");
    await page.waitFor(
      `document.documentElement.lang === "fa" && document.documentElement.dir === "rtl" &&
       (document.querySelector(".cp-project-selection h1")?.textContent ?? "").includes("انتخاب پروژه")`,
      "Persian first-run page",
    );

    await page.evaluate(`(() => {
      const form = document.querySelector(".cp-project-create-form");
      if (!form) throw new Error("FIRST_RUN_FORM_MISSING");
      form.requestSubmit();
      return true;
    })()`);
    await page.waitFor(
      `(() => {
        const error = document.querySelector('[id^="cp-project-name-error-"]');
        return Boolean(error) && !error.hidden && error.textContent.trim().length > 0;
      })()`,
      "empty project name is rejected inline",
    );
    const emptyNameError = await page.text('[id^="cp-project-name-error-"]');
    assert(/[\u0600-\u06FF]/.test(emptyNameError), "inline validation must be localized");

    const firstProjectName = `پروژه نخست ${Date.now()}`;
    await page.evaluate(
      `(() => {
        const input = document.querySelector('.cp-project-create-form input[name="projectName"]');
        const form = document.querySelector(".cp-project-create-form");
        if (!input || !form) throw new Error("FIRST_RUN_FORM_MISSING");
        input.value = ${JSON.stringify(firstProjectName)};
        input.dispatchEvent(new Event("input", { bubbles: true }));
        form.requestSubmit();
        return true;
      })()`,
    );
    await page.waitForSelector(".cp-workspace", "first project workspace");
    const firstProject = await page.evaluate(`(() => ({
      url: window.location.href,
      project: document.querySelector(".cp-project")?.textContent?.trim() ?? "",
      project_id: document.querySelector(".cp-project")?.getAttribute("data-project-id") ?? null,
      lang: document.documentElement.lang,
      dir: document.documentElement.dir,
      menu: document.querySelector('[data-nav-flyout] button[data-menu][aria-current="page"]')?.dataset.menu ?? "",
    }))()`);
    assert(firstProject.lang === "fa" && firstProject.dir === "rtl", "the chosen language must survive project creation");
    assert(firstProject.project.length > 0, "the created project must be opened");
    assert(/[?&]project=/.test(firstProject.url), "the confirmed project must be reflected in the address");

    // A brand-new project has no activities. The workspace assistant must open
    // in Persian without inventing transcript content or a guide action.
    // SC-35: the open sequence lives in the exported driver at the foot of this file, so the CI test
    // (`e2e/nav-flyout.test.mjs`) drives the same code the leg runs instead of a copy of it.
    const flyoutTelemetry = {};
    const toggleWorkspaceAssistant = async (open) => {
      const state = await page.evaluate(`(() => {
        const button = document.querySelector('[data-tool-rail="right"] [data-tool-command-id="action.assistant"]');
        const chat = document.querySelector("#cp-ai-assistant-chat");
        if (!button || !chat) return { found: false };
        if (chat.open !== ${open}) button.click();
        return {
          found: true,
          open: chat.open,
          direction: getComputedStyle(chat).direction,
          messages: chat.querySelectorAll(".cp-ai-chat-message").length,
          hasForm: Boolean(chat.querySelector(".cp-ai-chat-form")),
          description: chat.querySelector(".cp-ai-chat-description")?.textContent?.trim() ?? "",
        };
      })()`);
      assert(state.found, "workspace assistant panel is missing");
      assert(state.open === open, `workspace assistant panel did not ${open ? "open" : "close"}`);
      return state;
    };

    flyoutTelemetry.schedule = await openWorkspaceMenu(page, "schedule");
    const emptyProjectAssistant = await page.evaluate(`(() => ({
      lang: document.documentElement.lang,
      activityRows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
      gridPresent: Boolean(document.querySelector("#cp-activity-grid")),
    }))()`);
    const emptyPanel = await toggleWorkspaceAssistant(true);
    assert(
      emptyProjectAssistant.lang === "fa" &&
        emptyProjectAssistant.activityRows === 0 &&
        emptyProjectAssistant.gridPresent &&
        emptyPanel.direction === "rtl" &&
        emptyPanel.messages === 0 &&
        emptyPanel.hasForm &&
        /[\u0600-\u06FF]/.test(emptyPanel.description),
      "the assistant on a new Persian project must disclose the empty grid without fabricating content: " +
        JSON.stringify({ ...emptyProjectAssistant, ...emptyPanel }),
    );
    await toggleWorkspaceAssistant(false);
    await page.screenshot("12a-newcomer-empty-project-assistant.png");
    record("new project assistant opens in Persian with no fabricated activity content", {
      ...emptyProjectAssistant,
      ...emptyPanel,
      flyoutDispatches: flyoutTelemetry.schedule.dispatches,
    });

    flyoutTelemetry.control = await openWorkspaceMenu(page, "control");
    // Cost/control guidance is only allowed to offer a summary action when a
    // generated summary actually exists. This project has none, so no action is
    // fabricated and the transcript stays empty.
    const controlPanel = await toggleWorkspaceAssistant(true);
    const controlGuideWithoutSummary = await page.evaluate(`(() => ({
      summaryPresent: Boolean(document.querySelector(".cp-control-summary")),
      guideActionPresent: Boolean(document.querySelector(".cubi-assistant-guide-action")),
    }))()`);
    assert(
      controlPanel.open &&
        controlPanel.direction === "rtl" &&
        controlPanel.messages === 0 &&
        !controlGuideWithoutSummary.summaryPresent &&
        !controlGuideWithoutSummary.guideActionPresent,
      "control surface must not offer a summary action when the project has no summary: " +
        JSON.stringify({ ...controlPanel, ...controlGuideWithoutSummary }),
    );
    await toggleWorkspaceAssistant(false);
    record("control surface opens the assistant without a fabricated summary action", {
      ...controlPanel,
      ...controlGuideWithoutSummary,
      flyoutDispatches: flyoutTelemetry.control.dispatches,
    });

    const urlBeforeReload = firstProject.url;
    await page.reload(".cp-workspace", "first-run project reload");
    const afterFirstReload = await page.evaluate(`(() => ({
      url: window.location.href,
      lang: document.documentElement.lang,
      dir: document.documentElement.dir,
      project: document.querySelector(".cp-project")?.textContent?.trim() ?? "",
      project_id: document.querySelector(".cp-project")?.getAttribute("data-project-id") ?? null,
      menu: document.querySelector('[data-nav-flyout] button[data-menu][aria-current="page"]')?.dataset.menu ?? "",
      selectionVisible: Boolean(document.querySelector(".cp-project-selection")),
    }))()`);
    assert(!afterFirstReload.selectionVisible, "refresh must not drop the user back to project selection");
    assert(afterFirstReload.project === firstProject.project, "refresh must reopen the same project");
    assert(
      firstProject.project_id &&
        afterFirstReload.project_id === firstProject.project_id,
      "refresh must reopen the same project identity: " +
        JSON.stringify({ before: firstProject.project_id, after: afterFirstReload.project_id }),
    );
    assert(afterFirstReload.url === urlBeforeReload, "refresh must keep the project deep link");
    assert(afterFirstReload.lang === "fa" && afterFirstReload.dir === "rtl", "refresh must keep the selected language");
    assert(afterFirstReload.menu === "control", "refresh must keep the active workspace menu");

    // The assistant is the real workspace rail command after reload, not a
    // cached public launcher, and it must not fabricate transcript content.
    const assistantAfterReload = await toggleWorkspaceAssistant(true);
    assert(
      assistantAfterReload.direction === "rtl" &&
        assistantAfterReload.messages === 0 &&
        assistantAfterReload.hasForm &&
        /[\u0600-\u06FF]/.test(assistantAfterReload.description),
      "the assistant must remain the single workspace entry after reload: " +
        JSON.stringify(assistantAfterReload),
    );
    await toggleWorkspaceAssistant(false);
    record("assistant remains the single workspace entry after reload without fabricated content", assistantAfterReload);

    const projectsForNewcomer = await page.evaluate(
      `fetch("/api/projects").then((response) => response.json())`,
      { awaitPromise: true },
    );
    assert(
      projectsForNewcomer.projects?.some((project) => project.name === firstProjectName),
      "the first project must be persisted and returned by the real project API",
    );
    await page.screenshot("13-newcomer-first-project.png");
    EVIDENCE.first_run = {
      project_name: firstProjectName,
      project_id: firstProject.project,
      address: afterFirstReload.url,
      language: afterFirstReload.lang,
      menu: afterFirstReload.menu,
      source: "preview-newcomer session -> GET /api/projects (empty) -> POST /api/projects -> GET /api/projects",
    };
    record("a user without projects creates the first real project, and language, project and menu survive reload", {
      project_id: firstProject.project,
      language: afterFirstReload.lang,
      menu: afterFirstReload.menu,
      persisted_projects: projectsForNewcomer.projects?.length ?? 0,
    });

    // Restart proof: stop the real WSGI process and start a new one on the same
    // SQLite file without --reset. In-memory sessions disappear, so the test
    // signs in again, opens the project from the persisted list and re-reads the
    // same WBS tree and activity through the browser and the v2 API.
    if (managed && wbsJourney) {
      const database = managed.database;
      const previousBaseUrl = baseUrl;
      await managed.stop();
      await waitForRuntimeStop(previousBaseUrl);
      const restarted = await startManagedRuntime({ database, reset: false });
      managed = restarted;
      await page.navigate(
        `${restarted.baseUrl}/login`,
        'form[action="/preview/login"]',
        "login after service restart",
      );
      await page.click('button[name="role"][value="admin"]');
      await page.waitFor(`location.pathname === "/workbench/"`, "admin redirect after restart to /workbench");
      await page.navigate(
        `${restarted.baseUrl}/app?view=live`,
        ".cp-project-selection",
        "project list after restart in live workspace",
      );
      await page.waitForSelector(
        `button[data-project-id="${wbsJourney.project_id}"]`,
        "persisted project in the list after restart",
      );
      await page.click(`button[data-project-id="${wbsJourney.project_id}"]`);
      await page.waitForSelector(
        '.cp-wbs-node[data-wbs-id="E2E-WBS-DESIGN"]',
        "persisted WBS child after restart",
      );
      await page.waitFor(
        `document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length === ${aiCreatedActivityId ? 5 : 4}`,
        "persisted activity rows after restart",
      );
      const afterRestart = await page.evaluate(`(async () => {
        const session = await fetch("/api/session").then((response) => response.json());
        const projects = await fetch("/api/projects").then((response) => response.json());
        const project = (projects.projects || []).find(
          (item) => item.project_id === ${JSON.stringify(wbsJourney.project_id)},
        );
        const response = await fetch("/api/v2/workspace/control-room/read", {
          headers: {
            "X-Tenant-Id": session.tenant_id,
            "X-Project-Id": project.project_id,
            "X-Project-Revision": String(project.revision),
          },
        });
        const body = await response.json();
        const calendarResponse = await fetch(
          "/api/projects/" + encodeURIComponent(project.project_id) + "/p6/calendars/" +
            encodeURIComponent(${JSON.stringify(holidayCalendar?.id ?? "")}) + "/" +
            encodeURIComponent(${JSON.stringify(holidayCalendar?.version ?? "")}) + "/exceptions",
          {
            headers: {
              "X-Tenant-Id": session.tenant_id,
              "X-Project-Id": project.project_id,
              "X-Project-Revision": String(project.revision),
            },
          },
        );
        const calendarBody = await calendarResponse.json().catch(() => null);
        const proposalsResponse = await fetch(
          "/api/projects/" + encodeURIComponent(project.project_id) + "/ai/actions/proposals",
        );
        const proposalsBody = await proposalsResponse.json().catch(() => null);
        return {
          status: response.status,
          calendarStatus: calendarResponse.status,
          calendarExceptions: (calendarBody?.exceptions || []).map((item) => item.date),
          proposalStatus: proposalsResponse.status,
          proposals: (proposalsBody?.proposals || []).map((proposal) => ({
            id: proposal.proposal_id,
            status: proposal.status,
            activity_id: proposal.result?.activity?.activity_id ?? proposal.payload?.activity_id ?? null,
            wbs_id: proposal.result?.activity?.wbs_id ?? proposal.payload?.wbs_id ?? null,
          })),
          projectMeta: project
            ? {
                name: project.name,
                description: project.description,
                start_date: project.start_date,
                date_system: project.date_system,
                revision: project.revision,
                settings_revision: project.settings_revision,
              }
            : null,
          wbsIds: Array.from(document.querySelectorAll(".cp-wbs-node")).map(
            (node) => node.dataset.wbsId,
          ),
          wbsText: document.querySelector("#cp-project-wbs")?.textContent ?? "",
          rowIds: Array.from(
            document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]"),
          ).map((row) => row.dataset.activityId),
          apiNodes: (body.workspace?.wbs_nodes || []).map((node) => node.wbs_id),
          apiActivities: (body.workspace?.activities || []).map((activity) => ({
            id: activity.id,
            wbs_id: activity.wbs_id,
          })),
          apiRelationships: (body.workspace?.relationships || []).map((item) => ({
            id: item.relationship_id,
            type: item.relationship_type,
            lag: item.lag_value,
          })),
        };
      })()`, { awaitPromise: true });
      const expectedActivityIds = [
        "NEW-100", "NEW-200", "NEW-300", "NEW-400",
        ...(aiCreatedActivityId ? [aiCreatedActivityId] : []),
      ];
      assert(
        afterRestart.status === 200 &&
          afterRestart.wbsIds.length === 4 &&
          afterRestart.wbsIds.includes("E2E-WBS-DESIGN") &&
          afterRestart.wbsText.includes("No activity package") &&
          afterRestart.rowIds.length === expectedActivityIds.length &&
          expectedActivityIds.every((id) => afterRestart.rowIds.includes(id)) &&
          afterRestart.apiNodes.length === 4 &&
          afterRestart.apiActivities.length === expectedActivityIds.length &&
          expectedActivityIds.every((id) =>
            afterRestart.apiActivities.some((activity) => activity.id === id),
          ) &&
          afterRestart.apiActivities.every((activity) => activity.wbs_id === "E2E-WBS-DESIGN") &&
          afterRestart.apiRelationships.length === 2 &&
          afterRestart.apiRelationships.some(
            (item) => item.type === "SS" && item.lag === "1" && item.id === "E2E-REL-SS",
          ) &&
          afterRestart.calendarStatus === 200 &&
          afterRestart.calendarExceptions.includes(holidayDate),
        "the restarted runtime must re-read the same persisted WBS tree, activities, logic and calendar holiday: " +
          JSON.stringify(afterRestart),
      );
      if (aiCreatedActivityId) {
        assert(
          afterRestart.proposalStatus === 200 &&
            afterRestart.proposals.length === 1 &&
            afterRestart.proposals[0].status === "executed" &&
            afterRestart.proposals[0].activity_id === aiCreatedActivityId &&
            afterRestart.proposals[0].wbs_id === "E2E-WBS-DESIGN" &&
            afterRestart.apiActivities.some(
              (activity) => activity.id === aiCreatedActivityId &&
                activity.wbs_id === "E2E-WBS-DESIGN",
            ),
          "the assistant proposal state and its WBS-bound activity must survive the restart: " +
            JSON.stringify(afterRestart.proposals),
        );
      }
      assert(
        afterRestart.projectMeta?.name === finalProjectName &&
          afterRestart.projectMeta?.description === "Reloaded and saved" &&
          afterRestart.projectMeta?.start_date === "2026-12-07" &&
          afterRestart.projectMeta?.date_system === "gregorian" &&
          afterRestart.projectMeta?.settings_revision === baseRevision + 3 &&
          afterRestart.projectMeta?.revision === 0,
        "the restarted runtime must re-read the edited project metadata: " +
          JSON.stringify(afterRestart.projectMeta),
      );
      await page.screenshot("12d-admin-wbs-activity-restart.png");
      EVIDENCE.restart = {
        database,
        previous_base_url: previousBaseUrl,
        base_url: restarted.baseUrl,
        health: restarted.health,
        browser: afterRestart,
        source: "stop WSGI -> same SQLite without --reset -> login -> project list -> v2 read",
      };
      record("service restart keeps the WBS tree and activity readable from the same SQLite source", {
        database,
        base_url: restarted.baseUrl,
        wbs_nodes: afterRestart.wbsIds.length,
        activities: afterRestart.apiActivities.length,
      });
    } else {
      EVIDENCE.restart = {
        available: false,
        reason:
          "external CUBI_PREVIEW_URL cannot be restarted by this process; run the managed preview to prove restart persistence",
      };
    }

    if (EXCEPTIONS.length > 0) {
      throw new Error(
        `UNCAUGHT_PAGE_EXCEPTIONS: ${JSON.stringify(EXCEPTIONS.slice(0, 5))}`,
      );
    }
    // A 503 from the assistant route is only tolerated when the recorded body
    // proves the deployment has no provider. Any other 5xx fails the run.
    const allowedAssistant503 = (item) => {
      if (item.status !== 503) return false;
      let path = "";
      try {
        path = new URL(item.url).pathname;
      } catch {
        return false;
      }
      return /\/ai\/assistant\/turn$/.test(path) && /AI_ASSISTANT_NOT_CONFIGURED/.test(item.body ?? "");
    };
    // Mission 63841: the assistant screen reads /ai/provider/status on load. When the
    // deployment composes no provider service the route's contract answer is exactly 503
    // AI_PROVIDERS_NOT_CONFIGURED (retryable), and the card renders it as the disabled
    // channel note — proven by tests/test_ai_providers_http.py. That is the honest state,
    // not an unexpected server fault; any other 5xx on this route still fails the run.
    const allowedProviderStatus503 = (item) => {
      if (item.status !== 503) return false;
      let path = "";
      try {
        path = new URL(item.url).pathname;
      } catch {
        return false;
      }
      return /\/ai\/provider\/status$/.test(path) && /AI_PROVIDERS_NOT_CONFIGURED/.test(item.body ?? "");
    };
    // Enterprise portfolio portlets answer 503 with a named code while the
    // Engineering source is not connected. That is the product's honest state,
    // and the dashboard renders it; it is not an unexpected server fault.
    const allowedEngineeringSource503 = (item) => {
      if (item.status !== 503) return false;
      let path = "";
      try {
        path = new URL(item.url).pathname;
      } catch {
        return false;
      }
      return (
        /^\/api\/enterprise\/(portlets|portfolio|evm)(\/|$)/.test(path) &&
        /ENGINEERING_SOURCE_NOT_CONNECTED/.test(item.body ?? "")
      );
    };
    // CUBI-ARCH-ROLE-001 §8: this composition mounts no administration service,
    // so /api/admin/* answers 503 GLOBAL_ADMINISTRATION_NOT_MOUNTED and the workbench
    // renders the environment as unverified. The same run proves the exact code through
    // an in-page fetch; a navigation can cancel the probe before the watchdog captures
    // its body, so a 503 on this route is tolerated only when that witness exists. Any
    // other 5xx still fails the run.
    const allowedAdministrationNotMounted503 = (item) => {
      if (item.status !== 503) return false;
      let path = "";
      try {
        path = new URL(item.url).pathname;
      } catch {
        return false;
      }
      if (!/^\/api\/admin(\/|$)/.test(path)) return false;
      if (ADMIN_NOT_MOUNTED_OBSERVED === 0) return false;
      const body = item.body ?? "";
      return body === "" || /GLOBAL_ADMINISTRATION_NOT_MOUNTED/.test(body);
    };
    const allowed = (item) =>
      allowedAssistant503(item) ||
      allowedProviderStatus503(item) ||
      allowedEngineeringSource503(item) ||
      allowedAdministrationNotMounted503(item);
    const unexpectedFailures = API_FAILURES.filter((item) => !allowed(item));
    if (unexpectedFailures.length > 0) {
      throw new Error(`API_5XX_RESPONSES: ${JSON.stringify(unexpectedFailures.slice(0, 5))}`);
    }
    // Deliberate stale-write scenarios log "P6 layout save failed" by design;
    // only unexpected console errors are tolerated here.
    record("no uncaught browser exceptions or unexpected API 5xx responses", {
      console_error_count: CONSOLE_ERRORS.length,
      allowed_503: API_FAILURES.length,
      assistant_not_configured_503: API_FAILURES.filter(allowedAssistant503).length,
      engineering_source_not_connected_503: API_FAILURES.filter(allowedEngineeringSource503).length,
      administration_not_mounted_503: API_FAILURES.filter(allowedAdministrationNotMounted503).length,
      administration_not_mounted_witnesses: ADMIN_NOT_MOUNTED_OBSERVED,
    });
  } finally {
    page?.cdp.close();
    chrome?.cdp?.close();
    await chrome?.stop();
    try {
      if (chrome) await removeChromeProfile(chrome.userDataDir);
    } catch (error) {
      // A lingering Chrome file lock must not replace the real test result.
      // The OS temp cleaner will remove the isolated profile later.
      log(`  warn unable to remove the isolated Chrome profile: ${error.message}`);
    }
    if (managed) await managed.stop();
    // `stop` only stops the process, and its callers keep the sqlite path for their own post-run reads, so
    // the runtime directory used to outlive every run. main() is the only place that knows the run is over,
    // and the restart proof reboots over the same directory, so this retires the whole scratch of the run.
    if (managed?.runtimeDir) {
      const result = removeTempProfile(managed.runtimeDir, { log });
      if (!result.removed && result.reason !== "kept_by_env") {
        log(`  warn preview runtime scratch left behind (${result.reason}): ${managed.runtimeDir}`);
      }
    }
  }
}

const isDirectInvocation =
  Boolean(process.argv[1]) &&
  resolve(process.argv[1]) === fileURLToPath(import.meta.url);

if (isDirectInvocation) {
  let failure = null;
  try {
    // A leg killed from the agent side never reaches the finally above, so a direct run also clears the
    // scratch its interrupted predecessors left behind: only the two cubi-preview-* families, only after
    // six quiet hours, and only directories that no live process still holds open.
    reclaimStaleTempProfiles({ log });
    await main();
  } catch (error) {
    failure = error;
    EVIDENCE.failure = {
      message: error instanceof Error ? error.message : String(error),
      stack: error instanceof Error ? error.stack : null,
    };
    log(`\nE2E FAILED: ${EVIDENCE.failure.message}`);
  } finally {
    EVIDENCE.finished_at = new Date().toISOString();
    EVIDENCE.status = failure ? "failed" : "passed";
    const evidenceFile = join(artifactsDir, "evidence.json");
    writeFileSync(evidenceFile, JSON.stringify(EVIDENCE, null, 2));
    log(`\nEvidence: ${evidenceFile}`);
    log(`Screenshots: ${SCREENSHOTS.length}`);
    if (failure) {
      process.exitCode = 1;
    } else {
      log(`\nCUBI full-stack preview E2E passed (${CHECKS.length} recorded checks).`);
    }
  }
}

// The journey audit reuses this harness instead of duplicating CDP plumbing.
// Importing this module must never start the full E2E suite.
/* Locale pin shared by the v26 suites.
   The preview baseline renders Persian while most suites were written against the English catalog, so
   an assertion on visible copy measured whichever locale the previous scenario happened to leave in
   the profile - 15 rows of docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv carry that cause. This
   drives the same control a user drives (select[data-workspace-language], persisted under
   cubi:workspace-locale and proven to survive refresh by the harness's own deep-link checks) and it
   fails loudly when the product does not accept the locale, so a pinned run cannot pass by accident.
   Scenarios that test Persian call it with "fa" themselves; nothing here weakens an assertion. */
async function pinWorkspaceLanguage(page, locale) {
  const applied = await page.evaluate(`(() => {
    const select = document.querySelector("select[data-workspace-language]")
      ?? document.querySelector("[data-workspace-language]");
    if (!select) return { ok: false, reason: "the workspace language control is absent" };
    select.value = ${JSON.stringify(locale)};
    if (select.value !== ${JSON.stringify(locale)}) {
      return { ok: false, reason: "the control has no ${locale} option: " + [...select.options].map((o) => o.value).join(",") };
    }
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return { ok: true };
  })()`);
  if (!applied?.ok) throw new Error(`pinWorkspaceLanguage(${locale}): ${applied?.reason}`);
  let state = null;
  for (let attempt = 0; attempt < 30; attempt += 1) {
    state = await page.evaluate(`(() => ({
      lang: document.documentElement.getAttribute("lang"),
      dir: document.documentElement.getAttribute("dir") ?? getComputedStyle(document.body).direction,
      selected: document.querySelector("select[data-workspace-language]")?.value ?? null,
      stored: (() => { try { return localStorage.getItem("cubi:workspace-locale"); } catch { return null; } })(),
    }))()`);
    if (state.lang === locale && state.selected === locale) return state;
    await sleep(200);
  }
  throw new Error(`pinWorkspaceLanguage(${locale}): the document never settled on the locale: ${JSON.stringify(state)}`);
}

/* Flyout open shared by the first-run journeys (SC-35).
   [data-nav-flyout-toggle] is re-painted by the same render that follows project creation, so a click issued
   just before that render is lost with the node it landed on and the flyout stays hidden. The one-shot
   version of this step ended the CI "web" leg in WAIT_TIMEOUT: schedule flyout opens twice on PR #2534's
   heads — on `b0178a431`, where a rerun of the identical commit went green, and on `9269ecbea` — both times on
   the apps tree `a8d969a3e1f6ae03c8452362df52d6342ff42507`, over which that same leg had already gone green at
   eight other commits (the occurrences, their job ids and that list are in the SC-34 entry of
   docs/audit/fix-log-scenario.md and in web-red-attribution-b0178a431.txt). A leg that
   has to be rerun is a leg nobody can trust, and re-running it is not a repair.
   This driver re-dispatches the click a user makes, at most maxDispatches times, and records what each
   dispatch saw. It is a precondition on the harness, never a relaxed expectation: the authoritative wait
   after the loop keeps the shipped label and the shipped 20 s budget, so a flyout the product never renders
   still fails the leg with exactly the message it fails with today, and the aria-current assertion below is
   byte-identical to the one it replaces. The file already uses this shape for the locale pin above. */
async function openWorkspaceMenu(page, menu, { maxDispatches = 3, probeBudgetMs = 2000 } = {}) {
  const controlSelector = `[data-nav-flyout] button[data-menu="${menu}"]`;
  const flyoutVisible = `document.querySelector("[data-nav-flyout]")?.hidden === false`;
  const dispatches = [];
  let openedAtAttempt = null;
  for (let attempt = 1; attempt <= maxDispatches && openedAtAttempt === null; attempt += 1) {
    const seen = await page.evaluate(`(() => {
      const flyout = document.querySelector("[data-nav-flyout]");
      const toggle = document.querySelector("[data-nav-flyout-toggle]");
      if (!flyout) return { attempt: ${attempt}, flyoutPresent: false, togglePresent: Boolean(toggle), clicked: false };
      if (flyout.hidden === false) return { attempt: ${attempt}, flyoutPresent: true, alreadyOpen: true, clicked: false };
      if (!toggle) return { attempt: ${attempt}, flyoutPresent: true, togglePresent: false, clicked: false };
      toggle.click();
      return { attempt: ${attempt}, flyoutPresent: true, togglePresent: true, clicked: true };
    })()`);
    dispatches.push(seen);
    const opened = await page
      .waitFor(flyoutVisible, `${menu} flyout opens`, probeBudgetMs)
      .then(() => true)
      .catch(() => false);
    if (opened) openedAtAttempt = attempt;
  }
  if (openedAtAttempt === null) {
    // Every dispatch a user could make was swallowed. Name that in the log, then fail with the shipped
    // message on the shipped budget: the leg goes red the way it goes red today, never green by patience.
    log(`  flyout ${menu} stayed hidden across ${dispatches.length} dispatched toggle clicks: ${JSON.stringify(dispatches)}`);
    await page.waitFor(flyoutVisible, `${menu} flyout opens`);
  }
  await page
    .waitForSelector(controlSelector, `${menu} control painted`, probeBudgetMs)
    .catch(() => false);
  await page.evaluate(`(() => {
    const control = document.querySelector('${controlSelector}');
    if (!control) throw new Error("FLYOUT_CONTROL_MISSING: ${menu}");
    control.click();
    return true;
  })()`);
  await page.waitFor(
    `document.querySelector('${controlSelector}')?.getAttribute("aria-current") === "page"`,
    `${menu} surface on the empty project`,
  );
  return { dispatches, openedAtAttempt, controlSelector };
}
export {
  openWorkspaceMenu,
  Cdp,
  Page,
  launchChrome,
  CHECKS,
  runAiWorkbenchJourney,
  runIdentityEnterpriseJourney,
  runIdentityScenarioJourney,
  runIdentityReportsJourney,
  runIdentityAssistantJourney,
  runIdentityWorkbenchJourney,
  runIdentityPortfolioGroupJourney,
  waitForHttp,
  startManagedRuntime,
  gitHead,
  artifactsDir,
  pinWorkspaceLanguage,
};
