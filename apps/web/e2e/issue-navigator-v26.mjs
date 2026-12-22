#!/usr/bin/env node
/**
 * Browser witness for ISSUE-002: the Issue Navigator lists issues across projects and jumps to
 * the record.
 *
 * Help v26 Chapter 6 "Use the issue navigator" (pages.txt:16700-16701, the page footed
 * `Page 43 of 61`) opens the window from Tools, and the "Issue Navigator dialog box" reference
 * (pages.txt:32776-32789, footed `Page 92 of 187`) says its table "Lists open issues (and
 * associated details)" and that each button displays the selected issue's details in the window
 * that owns them. The acceptance row adds the plural: issues from more than one project list
 * together, and a row lands on that issue's record. The last entry of that same dialog box is
 * "Notify: Sends email about the selected issue.", whose own dialog (footed `Page 106 of 187`)
 * carries a recipient list of "email Address"/Name/Responsibility rows, a Subject that "Displays the
 * selected issue's name" and Contents that "Displays the selected issue's details".
 *
 * So this witness runs the real command against the served build: it creates a second project
 * through POST /api/projects, stores issues in both projects through the p6-issue-api.v1 routes,
 * then drives Tools > Issue Navigator in headless Chrome. No response is mocked and no fixture is
 * injected; every asserted value is read back from the DOM the served bundle rendered, and the
 * reads travel over GET /api/p6/issue-navigator.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4191 node e2e/issue-navigator-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "issue-navigator-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  "line3-issue002-issue-navigator-2026-12-12",
  "browser",
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const NAVIGATOR_PATH = "/api/p6/issue-navigator";
// Help, Issue Navigator dialog box (printed Page 92 of 187), top to bottom of its button column.
const FOOTER_ORDER = ["tracking", "activities", "wbs", "resources", "issues", "notify", "close"];
const stamp = Date.now().toString(36).toUpperCase();
const otherProject = `E2E-NAV-${stamp}`;
const linkedIssue = `NAV-LINKED-${stamp}`;
const resolvedIssue = `NAV-DONE-${stamp}`;
const foreignIssue = `NAV-OTHER-${stamp}`;
// The owner string and the note token exist so a filter can be proven against a value no seeded
// reference row can collide with.
const foreignOwner = "Navigator Owner C";
const noteToken = `NAVNOTE-${stamp}`;
// Scenario 01 stores the issue with these ids, and scenarios 06 to 08 require the same records to
// land in the windows that own them, so they travel as module state instead of being re-read. The
// two assignment ids stay null when this corpus has no resource master or layout register to name.
const seed = { activityId: null, wbsId: null, resourceId: null, layoutId: null };

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const navigatorRequests = [];
const dialogs = [];
const scenarios = [];
const screenshots = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  // The bookkeeping keys are written last on purpose: a scenario whose own payload carries a field
  // called `status` — scenario 09 reports the landed row's issue status — must not be able to
  // overwrite the run's pass/fail state and turn a passing witness into a reported failure.
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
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

/**
 * One read of the whole window. Attribute values are unquoted, which CSS allows for these
 * identifiers, because this expression is itself a template literal.
 */
const navState = `(() => {
  const dialog = document.querySelector("[data-issue-navigator-dialog]");
  if (!dialog) return { present: false };
  const rows = [...dialog.querySelectorAll("[data-issue-nav-row]")].map((row) => ({
    project: row.dataset.projectId,
    issue: row.dataset.issueId,
    key: row.dataset.navKey,
    projectCell: row.querySelector("td")?.textContent?.trim() ?? null,
    status: row.querySelector("[data-status]")?.getAttribute("data-status") ?? null,
    priority: row.querySelector("[data-priority]")?.getAttribute("data-priority") ?? null,
    selected: row.getAttribute("aria-selected") === "true" || row.classList.contains("is-selected"),
  }));
  const jump = (target) => {
    const button = dialog.querySelector("[data-nav-jump=" + target + "]");
    return button
      ? { present: true, disabled: Boolean(button.disabled), title: button.getAttribute("title") }
      : { present: false };
  };
  const box = (element) => {
    if (!element) return null;
    const bounds = element.getBoundingClientRect();
    return { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height };
  };
  return {
    present: true,
    open: Boolean(dialog.open),
    tagName: dialog.tagName.toLowerCase(),
    classes: dialog.className,
    ariaLabelledby: dialog.getAttribute("aria-labelledby"),
    heading: dialog.querySelector("#cp-issue-navigator-heading")?.textContent?.trim() ?? null,
    rows,
    summary: dialog.querySelector("[data-nav-role=summary]")?.textContent?.trim()
      ?? dialog.querySelector(".cp-issue-nav-summary")?.textContent?.trim() ?? null,
    empty: dialog.querySelector(".cp-calendar-empty")?.textContent?.trim() ?? null,
    displayAllChecked: Boolean(dialog.querySelector("[data-nav-action=toggle-all-state]")?.checked),
    scopeValue: dialog.querySelector("[data-nav-role=scope]")?.value ?? null,
    scopeOptions: [...(dialog.querySelectorAll("[data-nav-role=scope] option") ?? [])].map((option) => option.value),
    filters: {
      status: dialog.querySelector("[data-nav-filter=status]")?.value ?? null,
      priority: dialog.querySelector("[data-nav-filter=priority]")?.value ?? null,
      issueType: dialog.querySelector("[data-nav-filter=issueType]")?.value ?? null,
      owner: dialog.querySelector("[data-nav-filter=owner]")?.value ?? null,
      search: dialog.querySelector("[data-nav-filter=search]")?.value ?? null,
    },
    searchPlaceholder: dialog.querySelector("[data-nav-filter=search]")?.placeholder ?? null,
    jumps: {
      tracking: jump("tracking"),
      activities: jump("activities"),
      wbs: jump("wbs"),
      resources: jump("resources"),
      issues: jump("issues"),
    },
    // Help's Issue Navigator dialog box names six entries, in this order (printed Page 92 of 187):
    // Tracking, Activities, WBS, Resources, Issue Details, Notify. Notify is not a destination — it
    // records a request against the selected issue — so it carries its own attribute rather than a
    // jump target, and the footer list is the proof that no inert control was invented.
    footer: [...dialog.querySelectorAll(
      ".cp-dialog-buttons [data-nav-jump], .cp-dialog-buttons [data-nav-notify],"
      + " .cp-dialog-buttons [data-nav-action=close-dialog]"
    )].map((node) => node.getAttribute("data-nav-jump")
      ?? (node.hasAttribute("data-nav-notify") ? "notify" : "close")),
    notify: (() => {
      const button = dialog.querySelector("[data-nav-notify]");
      return button
        ? { present: true, disabled: Boolean(button.disabled), label: button.textContent.trim() }
        : { present: false };
    })(),
    notice: (() => {
      const node = dialog.querySelector("[data-nav-notice]");
      return node ? { kind: node.getAttribute("data-nav-notice"), text: node.textContent.trim() } : null;
    })(),
    dialogBox: box(dialog),
    tableBox: box(dialog.querySelector(".cp-issue-nav-table")),
    innerWidth,
    innerHeight,
    activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    activeTab: document.querySelector(".cp-project-tab.is-active")?.dataset.projectTab ?? null,
  };
})()`;

async function capture(page, name) {
  const file = `issue-navigator-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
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

/** The table is replaced on every read, so "settled" means the loading text is gone. */
async function waitNavigatorIdle(page) {
  await page.waitFor(
    `(() => {
      const table = document.querySelector("[data-issue-navigator-dialog] [data-nav-role=table]");
      return Boolean(table) && !table.textContent.includes("Reading issues");
    })()`,
    "navigator read finished",
  );
  await sleep(300);
}

async function openNavigator(page) {
  await page.evaluate(`(() => {
    const menu = document.querySelector('[data-desktop-menu="tools"]');
    if (menu && menu.getAttribute("aria-expanded") !== "true") menu.click();
    return Boolean(menu);
  })()`);
  await page.waitFor('document.querySelector(\'[data-desktop-popup="tools"]\')?.hidden === false', "Tools popup open");
  await page.click('[data-desktop-item="tools.issue-navigation"]');
  await page.waitForSelector("[data-issue-navigator-dialog]", "issue navigator dialog", 25000);
  await waitNavigatorIdle(page);
}

async function closeNavigator(page) {
  await page.click('[data-issue-navigator-dialog] [data-nav-action="close-dialog"]');
  await page.waitFor('!document.querySelector("[data-issue-navigator-dialog]")', "navigator closed");
  await sleep(250);
}

async function armRow(page, issueId) {
  const clicked = await page.evaluate(`(() => {
    const row = document.querySelector('[data-issue-navigator-dialog] [data-issue-nav-row][data-issue-id=${JSON.stringify(issueId)}]');
    if (!row) return false;
    // Deliberately not scrolled first: a row below the fold is the case that shows whether the window
    // keeps the selection visible, and scenario 06 asserts that band.
    row.click();
    return true;
  })()`);
  assert(clicked, `navigator row ${issueId} is not on screen`);
  await sleep(300);
}

async function api(page, path, init = null) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, ${JSON.stringify(init)});
    let body = null;
    try { body = await response.json(); } catch { body = null; }
    return { status: response.status, body };
  })()`, { awaitPromise: true });
}

async function loginAs(page, label, projectId) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    const logoutStatus = await page.evaluate(`(async () => {
      const response = await fetch("/preview/logout", { method: "POST", redirect: "manual" });
      return response.status;
    })()`, { awaitPromise: true });
    assert([0, 200, 302, 303].includes(logoutStatus), `unexpected logout status ${logoutStatus}`);
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith(${JSON.stringify(label)}));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${label} login button is missing`);
  await page.waitForSelector(`[data-project-id="${projectId}"]`, "project selection");
  await page.click(`[data-project-id="${projectId}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1400);
  await setLanguage(page, "en");
}

/**
 * Activity and WBS ids taken from the register's own reference selects, so the jump scenarios point
 * at records the served read model really has rather than at invented ones.
 */
async function readReferenceIds(page) {
  await page.evaluate(`(() => {
    const menu = document.querySelector('[data-menu="issues"]');
    if (menu) menu.click();
    return Boolean(menu);
  })()`);
  await page.waitFor(
    `(() => {
      const issues = document.querySelector("[data-issues-page]");
      return Boolean(issues) && !issues.textContent.includes("Reading project issues");
    })()`,
    "issue register settled",
  );
  await page.click('[data-issue-action="new"]');
  await page.waitForSelector("[data-issue-form] select[name=issue-wbs]", "issue reference selects");
  const ids = await page.evaluate(`(() => {
    const values = (name) => [...document.querySelectorAll("select[name=" + name + "] option")]
      .map((option) => option.value)
      .filter((value) => value);
    return {
      wbs: values("issue-wbs"),
      activities: values("issue-activity"),
      // The two assignment picklists the register reads from the resource master and the tracking
      // layout register (Help, printed Page 44 of 79). They can legitimately be empty here, which is
      // why the scenarios below assert the disarmed case as well as the armed one.
      resources: values("issue-resource"),
      layouts: values("issue-tracking-layout"),
    };
  })()`);
  await page.click('[data-issue-action="cancel"]');
  await page.waitFor('!document.querySelector("[data-issue-form]")', "issue form closed");
  await sleep(250);
  return ids;
}

function issuePayload(issueId, overrides) {
  return {
    contract_version: "p6-issue-api.v1",
    issue_id: issueId,
    title: `Navigator issue ${issueId}`,
    description: "Stored by the ISSUE-002 browser witness through the authoritative issue routes.",
    issue_type: "schedule",
    status: "open",
    priority: "high",
    owner: "Navigator Owner A",
    responsible_manager: null,
    date_identified: "2026-11-01",
    due_date: "2026-11-20",
    wbs_id: null,
    activity_id: null,
    resource_id: null,
    tracking_layout_id: null,
    document_refs: [],
    resolution_note: null,
    ...overrides,
  };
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
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) {
      apiFailures.push({ status: params.response.status, url });
    }
    if (url.includes(NAVIGATOR_PATH)) {
      navigatorRequests.push({ url, status: params.response.status });
    }
  });
  page.cdp.on("Page.javascriptDialogOpening", async (params) => {
    // A confirm() during a project switch would mean the witness left unsaved edits behind; the
    // report records it so the scenario cannot pass on a silently accepted dialog.
    dialogs.push({ type: params.type, message: params.message });
    await page.cdp.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => {});
  });

  const report = {
    contract: "cubi-issue-navigator-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    projects: [PROJECT, otherProject],
    issues: { linkedIssue, resolvedIssue, foreignIssue },
    seed,
    scenarios,
    screenshots,
    navigatorRequests,
    dialogs,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  function writeReport() {
    report.finishedAt = new Date().toISOString();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "issue-navigator-v26.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "issue-navigator-v26.json"), JSON.stringify(report, null, 2));
  }

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, "Project administrator", PROJECT);

    await scenario("01", "شاهد پروژهٔ دوم را از مسیر رسمی می‌سازد و در هر دو پروژه مسئله ذخیره می‌کند", async () => {
      const created = await api(page, "/api/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_id: otherProject,
          name: "Navigator Second Project",
          description: "Created by the ISSUE-002 browser witness so one window has two projects to scan.",
          start_date: "2026-11-01",
          date_system: "gregorian",
        }),
      });
      assert(created.status === 201, `project create status ${created.status}: ${JSON.stringify(created.body)}`);
      const refs = await readReferenceIds(page);
      assert(refs.activities.length > 0 && refs.wbs.length > 0, `read model has no references: ${JSON.stringify(refs)}`);
      seed.activityId = refs.activities[0];
      seed.wbsId = refs.wbs[0];
      // Help's two assignment destinations only exist when the record carries the reference, so the
      // witness stores them when this corpus has a resource master and a layout register to name.
      // Nothing is invented: an empty dictionary leaves the id null and scenario 06 asserts the
      // disarmed button instead of pretending the link exists.
      seed.resourceId = refs.resources[0] ?? null;
      seed.layoutId = refs.layouts[0] ?? null;
      const writes = [
        [`/api/projects/${PROJECT}/p6/issues`, issuePayload(linkedIssue, {
          title: "Crack in level 3 slab",
          issue_type: "quality",
          owner: "Navigator Owner A",
          // A directory account as well as a free-text owner, so the Notify receipt below shows one
          // recipient whose address the Users window really supplied and one it could not.
          responsible_manager: "preview-planner",
          activity_id: seed.activityId,
          wbs_id: seed.wbsId,
          resource_id: seed.resourceId,
          tracking_layout_id: seed.layoutId,
        })],
        [`/api/projects/${PROJECT}/p6/issues`, issuePayload(resolvedIssue, {
          title: "Late structural drawings",
          issue_type: "cost",
          status: "resolved",
          priority: "low",
          owner: "Navigator Owner B",
          resolution_note: `Issued drawing revision C on site. ${noteToken}`,
        })],
        [`/api/projects/${otherProject}/p6/issues`, issuePayload(foreignIssue, {
          title: "Long-lead pump late",
          issue_type: "scope",
          status: "in_progress",
          priority: "critical",
          owner: foreignOwner,
          due_date: null,
        })],
      ];
      for (const [path, payload] of writes) {
        const stored = await api(page, path, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        assert(stored.status === 200, `issue create ${payload.issue_id} status ${stored.status}: ${JSON.stringify(stored.body)}`);
      }
      // Help's two assignment destinations only mean something if the ids survive the authoritative
      // write, so the record is read back from its own route before the window is opened on it.
      const back = await api(page, `/api/projects/${PROJECT}/p6/issues/${linkedIssue}`);
      assert(back.status === 200, `linked issue read-back status ${back.status}`);
      assert(back.body?.issue?.resource_id === seed.resourceId
        && back.body?.issue?.tracking_layout_id === seed.layoutId,
      `assignment links did not round-trip: ${JSON.stringify(back.body?.issue)}`);
      assert(back.body?.issue?.responsible_manager === "preview-planner",
        `the record did not keep its responsible manager: ${JSON.stringify(back.body?.issue)}`);
      // The shell lists its projects when the session boots, so the new tab exists only after a reload.
      await page.reload(`[data-project-tab="${PROJECT}"]`, "workspace with the second project");
      await sleep(1400);
      const listed = await api(page, "/api/projects");
      const ids = (listed.body?.projects ?? []).map((project) => project.project_id);
      assert(ids.includes(otherProject), `reload did not list ${otherProject}: ${JSON.stringify(ids)}`);
      await capture(page, "01-two-projects-open");
      return { created: created.status, seed, listed: ids };
    });

    await scenario("02", "Tools, Issue Navigator یک پنجره باز می‌کند که مسئله‌های هر دو پروژه را فهرست می‌کند", async () => {
      await openNavigator(page);
      const state = await page.evaluate(navState);
      assert(state.present && state.open, `dialog is ${JSON.stringify({ present: state.present, open: state.open })}`);
      assert(state.tagName === "dialog", `the window is a <${state.tagName}>`);
      assert(state.classes.includes("cp-modal-register") && state.classes.includes("cp-desktop-dialog"),
        `frame classes are ${state.classes}`);
      assert(state.ariaLabelledby === "cp-issue-navigator-heading", `aria-labelledby is ${state.ariaLabelledby}`);
      assert(state.heading === "Issue Navigator", `heading is ${state.heading}`);
      const keys = state.rows.map((row) => `${row.project}/${row.issue}`);
      // The preview runtime seeds its own reference projects, so the cross-project read is proven by
      // containment plus order: both witness rows are listed, the resolved one is not, and the whole
      // list keeps the store's ordering rather than the order the reads happened to arrive in.
      for (const expected of [`${otherProject}/${foreignIssue}`, `${PROJECT}/${linkedIssue}`]) {
        assert(keys.includes(expected), `the window lost ${expected}: ${JSON.stringify(keys)}`);
      }
      assert(!keys.includes(`${PROJECT}/${resolvedIssue}`),
        `a resolved issue is listed by default: ${JSON.stringify(keys)}`);
      // The read orders by project then issue id, so the window's order cannot drift between reloads.
      assert(JSON.stringify(keys) === JSON.stringify([...keys].sort()), `rows are not in store order: ${JSON.stringify(keys)}`);
      assert(new Set(state.rows.map((row) => row.project)).size > 1,
        `one project only: ${JSON.stringify(keys)}`);
      // A row shows the project that owns it by name, since an issue id is only unique inside a project.
      assert(state.rows.every((row) => row.projectCell), `project column is empty: ${JSON.stringify(state.rows)}`);
      const calls = navigatorRequests.filter((entry) => entry.url.includes(NAVIGATOR_PATH));
      assert(calls.length === 1, `the window made ${calls.length} navigator reads`);
      // An open-only read omits the state parameter rather than sending a blank filter value.
      assert(!calls[0].url.includes("state="), `open read carries a state parameter: ${calls[0].url}`);
      assert(calls[0].status === 200, `navigator read status ${calls[0].status}`);
      // The footer states the same numbers the served read carries, whatever the seeded corpus holds.
      const served = await api(page, NAVIGATOR_PATH);
      assert(served.status === 200, `served open read answered ${served.status}`);
      assert(state.rows.length === served.body.issues.length,
        `window lists ${state.rows.length} rows, the read returned ${served.body.issues.length}`);
      assert(state.summary === `${served.body.issues.length} open issues · ${served.body.scanned_projects} projects scanned`,
        `summary is ${JSON.stringify(state.summary)} against ${served.body.issues.length} rows in ${served.body.scanned_projects} projects`);
      // The window paints every entry Help names, in Help's order, and nothing else; with no row
      // selected each one is disarmed rather than hidden, so the shape of the dialog is stable.
      assert(JSON.stringify(state.footer) === JSON.stringify(FOOTER_ORDER),
        `footer is ${JSON.stringify(state.footer)}, Help's order is ${JSON.stringify(FOOTER_ORDER)}`);
      assert(Object.values(state.jumps).every((entry) => entry.present),
        `a destination button is missing: ${JSON.stringify(state.jumps)}`);
      assert(state.notify.present, "Help's Notify entry is not on the window at all");
      assert(state.notify.disabled, "Notify runs with no row selected");
      assert(Object.values(state.jumps).every((entry) => entry.disabled),
        `a destination runs with no row selected: ${JSON.stringify(state.jumps)}`);
      assert(state.notice === null, `the window opens on a receipt it did not ask for: ${JSON.stringify(state.notice)}`);
      await capture(page, "02-navigator-two-projects");
      return { rows: keys, projectCells: state.rows.map((row) => row.projectCell), summary: state.summary, read: calls[0].url };
    });

    await scenario("03", "فهرست پیش‌فرض مسئلهٔ حل‌شده را نشان نمی‌دهد و Display Options آن را ظاهر می‌کند", async () => {
      let state = await page.evaluate(navState);
      const ids = state.rows.map((row) => row.issue);
      assert(ids.includes(linkedIssue) && ids.includes(foreignIssue), `open rows are ${JSON.stringify(ids)}`);
      assert(!ids.includes(resolvedIssue), `a resolved issue is listed by default: ${JSON.stringify(ids)}`);
      assert(state.displayAllChecked === false, "the Display Options override starts checked");
      await page.evaluate(`(() => {
        const box = document.querySelector('[data-issue-navigator-dialog] [data-nav-action="toggle-all-state"]');
        box.checked = true;
        box.dispatchEvent(new Event("change", { bubbles: true }));
        return true;
      })()`);
      await waitNavigatorIdle(page);
      state = await page.evaluate(navState);
      const allIds = state.rows.map((row) => row.issue);
      assert(allIds.includes(resolvedIssue), `the override did not reveal ${resolvedIssue}: ${JSON.stringify(allIds)}`);
      assert(state.displayAllChecked === true, "the override did not stay checked after the read");
      const last = navigatorRequests[navigatorRequests.length - 1];
      assert(/[?&]state=all/.test(last.url), `override read sent ${last.url}`);
      // Once every status is listed, the summary stops calling the rows "open issues".
      assert(!/open issues/.test(state.summary ?? ""), `summary still says open: ${state.summary}`);
      await capture(page, "03-display-resolved-and-closed");
      return { defaultRows: ids, allRows: allIds, read: last.url, summary: state.summary };
    });

    await scenario("04", "پالایه‌های پنجره همان واژه‌نامهٔ دفترچه را کار می‌کنند و پیوسته‌اند", async () => {
      await page.setSelect('[data-issue-navigator-dialog] [data-nav-filter="status"]', "resolved");
      await waitNavigatorIdle(page);
      let state = await page.evaluate(navState);
      const statusRead = navigatorRequests[navigatorRequests.length - 1];
      assert(/[?&]state=all/.test(statusRead.url) && /[?&]status=resolved/.test(statusRead.url), `status read ${statusRead.url}`);
      // The seeded reference projects hold resolved records of their own, so the filter is proven by
      // consistency: every row it returns carries the filtered value, and the witness record is among them.
      assert(state.rows.length > 0 && state.rows.every((row) => row.status === "resolved"),
        `status filter rows ${JSON.stringify(state.rows.map((row) => [row.issue, row.status]))}`);
      assert(state.rows.some((row) => row.issue === resolvedIssue),
        `the witness record dropped out of its own status filter: ${JSON.stringify(state.rows.map((row) => row.issue))}`);
      await page.setSelect('[data-issue-navigator-dialog] [data-nav-filter="status"]', "");
      await waitNavigatorIdle(page);
      await page.setInput('[data-issue-navigator-dialog] [data-nav-filter="search"]', foreignIssue);
      await waitNavigatorIdle(page);
      state = await page.evaluate(navState);
      assert(state.rows.map((row) => row.issue).join(",") === foreignIssue,
        `search rows ${JSON.stringify(state.rows.map((row) => row.issue))}`);
      const searchRead = navigatorRequests[navigatorRequests.length - 1];
      assert(new URL(searchRead.url, baseUrl).searchParams.get("search") === foreignIssue, `search read ${searchRead.url}`);
      // The placeholder names the columns the read really searches; a resolution note is not one of them.
      assert(state.searchPlaceholder === "ID, title, description or owner", `placeholder is ${state.searchPlaceholder}`);
      await page.setInput('[data-issue-navigator-dialog] [data-nav-filter="search"]', noteToken);
      await waitNavigatorIdle(page);
      state = await page.evaluate(navState);
      assert(state.rows.length === 0, `a resolution note matched the search: ${JSON.stringify(state.rows)}`);
      assert(/No issue matches the current filters/.test(state.empty ?? ""), `empty text is ${state.empty}`);
      await page.setInput('[data-issue-navigator-dialog] [data-nav-filter="search"]', "");
      await waitNavigatorIdle(page);
      await page.setInput('[data-issue-navigator-dialog] [data-nav-filter="owner"]', foreignOwner);
      await waitNavigatorIdle(page);
      state = await page.evaluate(navState);
      assert(state.rows.map((row) => row.issue).join(",") === foreignIssue,
        `owner filter rows ${JSON.stringify(state.rows.map((row) => row.issue))}`);
      const ownerRead = navigatorRequests[navigatorRequests.length - 1];
      assert(new URL(ownerRead.url, baseUrl).searchParams.get("owner") === foreignOwner,
        `owner read ${ownerRead.url}`);
      await page.setInput('[data-issue-navigator-dialog] [data-nav-filter="owner"]', "");
      await waitNavigatorIdle(page);
      await page.setSelect('[data-issue-navigator-dialog] [data-nav-filter="priority"]', "critical");
      await waitNavigatorIdle(page);
      state = await page.evaluate(navState);
      assert(state.rows.length > 0 && state.rows.every((row) => row.priority === "critical"),
        `priority filter rows ${JSON.stringify(state.rows.map((row) => [row.issue, row.priority]))}`);
      assert(state.rows.some((row) => row.issue === foreignIssue),
        "the critical witness row dropped out of its own priority filter");
      // Captured while the filter is still applied: after the clear the table is the same list
      // scenario 03 already frames, so the PNG would document nothing about this clause.
      await capture(page, "04-navigator-filters");
      await page.setSelect('[data-issue-navigator-dialog] [data-nav-filter="priority"]', "");
      await waitNavigatorIdle(page);
      return { statusRead: statusRead.url, searchRead: searchRead.url, ownerRead: ownerRead.url, placeholder: state.searchPlaceholder };
    });

    await scenario("05", "سوییچ «فقط همین پروژه» دامنهٔ خواندن را به یک پروژه کم می‌کند", async () => {
      let state = await page.evaluate(navState);
      assert(state.scopeValue === "all", `scope starts at ${state.scopeValue}`);
      assert(state.scopeOptions.join(",") === "all,current", `scope options are ${JSON.stringify(state.scopeOptions)}`);
      await page.setSelect('[data-issue-navigator-dialog] [data-nav-role="scope"]', "current");
      await waitNavigatorIdle(page);
      state = await page.evaluate(navState);
      assert(state.rows.length > 0, "the scoped read lost the current project's issues");
      assert(state.rows.every((row) => row.project === PROJECT),
        `scoped rows left the project: ${JSON.stringify(state.rows.map((row) => row.project))}`);
      assert(/one project/.test(state.summary ?? ""), `scoped summary is ${state.summary}`);
      const scopedRead = navigatorRequests[navigatorRequests.length - 1];
      assert(new URL(scopedRead.url, baseUrl).searchParams.getAll("project").join(",") === PROJECT,
        `scoped read did not name the project: ${scopedRead.url}`);
      await capture(page, "05-current-project-only");
      await page.setSelect('[data-issue-navigator-dialog] [data-nav-role="scope"]', "all");
      await waitNavigatorIdle(page);
      state = await page.evaluate(navState);
      assert(state.rows.some((row) => row.project === otherProject), "the window did not return to both projects");
      return { scopedSummary: state.rows.map((row) => row.project), read: scopedRead.url };
    });

    await scenario("06", "دکمه‌های مقصد فقط برای ردیفی فعال‌اند که پیوندش را خودِ مسئله دارد", async () => {
      await armRow(page, linkedIssue);
      let state = await page.evaluate(navState);
      assert(state.rows.find((row) => row.issue === linkedIssue)?.selected, "the clicked row is not armed");
      assert(state.jumps.issues.present && !state.jumps.issues.disabled, `Issue Details is ${JSON.stringify(state.jumps.issues)}`);
      assert(!state.jumps.activities.disabled, `Activities is ${JSON.stringify(state.jumps.activities)}`);
      assert(!state.jumps.wbs.disabled, `WBS is ${JSON.stringify(state.jumps.wbs)}`);
      assert(/Open this issue/.test(state.jumps.activities.title ?? ""), `armed title is ${state.jumps.activities.title}`);
      // Help's other two destinations are the assignments (printed Page 92 of 187: Resources,
      // Tracking). Each one arms on its own field, so each is expected against its own id: run
      // 51091846854 measured a preview corpus that has a resource master (`RPS-CIVIL-CREW`) and an
      // empty tracking-layout picklist, and a single compound flag read that honest half-seed as
      // the product arming Resources it should not have. Split this way the scenario states which
      // half it proved, and the report's `seed` carries the ids it keyed on.
      const armedResource = Boolean(seed.resourceId);
      const armedLayout = Boolean(seed.layoutId);
      assert(Boolean(state.jumps.resources.disabled) === !armedResource,
        `Resources on a row that ${armedResource ? "carries" : "carries no"} resource id: ${JSON.stringify(state.jumps.resources)}`);
      assert(Boolean(state.jumps.tracking.disabled) === !armedLayout,
        `Tracking on a row that ${armedLayout ? "carries" : "carries no"} layout id: ${JSON.stringify(state.jumps.tracking)}`);
      assert(!state.notify.disabled, "Notify is disarmed on a selected row");
      await armRow(page, foreignIssue);
      state = await page.evaluate(navState);
      assert(state.jumps.issues.present && !state.jumps.issues.disabled,
        "Issue Details asked for a link the record does not need");
      assert(state.jumps.activities.disabled && state.jumps.wbs.disabled,
        `unlinked row left the buttons runnable: ${JSON.stringify(state.jumps)}`);
      assert(state.jumps.resources.disabled && state.jumps.tracking.disabled,
        `a row with no assignment armed an assignment button: ${JSON.stringify(state.jumps)}`);
      assert(!state.notify.disabled, "Notify is disarmed on a selected row with no links");
      assert(/no link for this view/.test(state.jumps.activities.title ?? ""),
        `disabled title does not explain itself: ${state.jumps.activities.title}`);
      // Help's step is "Select the issue you want to review", so the armed row has to be visible as
      // armed: the class alone can be applied to a row the stylesheet never paints differently.
      const painted = await page.evaluate(`(() => {
        const sel = document.querySelector("[data-issue-nav-row].is-selected");
        const other = document.querySelector("[data-issue-nav-row]:not(.is-selected)");
        const read = (el) => (el ? getComputedStyle(el).backgroundColor : null);
        return {
          selected: read(sel), unselected: read(other),
          marked: Boolean(sel), inset: sel ? getComputedStyle(sel).boxShadow !== "none" : false,
        };
      })()`);
      assert(painted.marked, "no row carries the selection class after arming");
      assert(painted.inset, `the armed row has no selection marker: ${JSON.stringify(painted)}`);
      assert(painted.selected && painted.selected !== painted.unselected,
        `the armed row is not visibly distinguishable: ${JSON.stringify(painted)}`);
      // Being styled is not being seen: the table is a scroll region, and a repaint that returns it to
      // its first row leaves a below-the-fold selection invisible even though it is armed correctly.
      const visible = await page.evaluate(`(() => {
        const table = document.querySelector("[data-issue-navigator-dialog] [data-nav-role='table']");
        const sel = table ? table.querySelector("[data-issue-nav-row].is-selected") : null;
        if (!table || !sel) return { ok: false, reason: "table or selection node missing" };
        const band = table.getBoundingClientRect(), hit = sel.getBoundingClientRect();
        return {
          ok: hit.top >= band.top - 1 && hit.bottom <= band.bottom + 1,
          scrollTop: Math.round(table.scrollTop),
          listed: table.querySelectorAll("[data-issue-nav-row]").length,
          band: [Math.round(band.top), Math.round(band.bottom)],
          row: [Math.round(hit.top), Math.round(hit.bottom)],
        };
      })()`);
      assert(visible.ok, `the armed row is outside the visible band: ${JSON.stringify(visible)}`);
      await capture(page, "06-armed-row-commands");
      return { armed: state.jumps };
    });

    await scenario("07", "پرش به Activities همان فعالیت را در پنجرهٔ فعالیت‌ها انتخاب و متمرکز می‌کند", async () => {
      await armRow(page, linkedIssue);
      await page.click('[data-issue-navigator-dialog] [data-nav-jump="activities"]');
      await page.waitFor('!document.querySelector("[data-issue-navigator-dialog]")', "navigator closed after the jump");
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id].is-selected", "selected activity row");
      await sleep(900);
      const landed = await page.evaluate(`(() => {
        const row = document.querySelector("#cp-activity-grid tbody tr[data-activity-id].is-selected");
        return {
          activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
          selected: row?.dataset.activityId ?? null,
          focused: document.activeElement === row,
          count: document.querySelectorAll("#cp-activity-grid tbody tr.is-selected").length,
        };
      })()`);
      assert(landed.activeMenu === "schedule", `jump left the active window at ${landed.activeMenu}`);
      assert(landed.selected === seed.activityId, `selected activity is ${landed.selected}, the issue points at ${seed.activityId}`);
      assert(landed.count === 1, `${landed.count} activity rows claim the selection`);
      assert(landed.focused, "the jumped row is selected but not focused");
      assert(dialogs.length === 0, `a confirmation interrupted the jump: ${JSON.stringify(dialogs)}`);
      await capture(page, "07-jump-to-activities");
      return landed;
    });

    await scenario("08", "پرش به WBS گرهٔ متصل همان مسئله را در پنجرهٔ ساختار شکست انتخاب می‌کند", async () => {
      await openNavigator(page);
      await armRow(page, linkedIssue);
      await page.click('[data-issue-navigator-dialog] [data-nav-jump="wbs"]');
      await page.waitFor('!document.querySelector("[data-issue-navigator-dialog]")', "navigator closed after the WBS jump");
      await page.waitForSelector('[data-wbs-id].is-selected', "selected wbs node");
      await sleep(700);
      const landed = await page.evaluate(`(() => {
        const node = document.querySelector('[data-wbs-id].is-selected');
        return {
          activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
          selected: node?.dataset.wbsId ?? null,
          count: document.querySelectorAll("[data-wbs-id].is-selected").length,
        };
      })()`);
      assert(landed.activeMenu === "wbs", `WBS jump left the active window at ${landed.activeMenu}`);
      assert(landed.selected === seed.wbsId, `selected wbs is ${landed.selected}, the issue points at ${seed.wbsId}`);
      await capture(page, "08-jump-to-wbs");
      return landed;
    });

    await scenario("09", "پرش از پروژه‌ای دیگر همان پروژه را باز می‌کند و روی خودِ مسئله می‌نشیند", async () => {
      await openNavigator(page);
      await armRow(page, foreignIssue);
      let state = await page.evaluate(navState);
      assert(state.rows.find((row) => row.issue === foreignIssue)?.project === otherProject,
        "the foreign row does not belong to the second project");
      await page.click('[data-issue-navigator-dialog] [data-nav-jump="issues"]');
      await page.waitFor('!document.querySelector("[data-issue-navigator-dialog]")', "navigator closed after the details jump");
      await page.waitFor(
        `document.querySelector(".cp-project-tab.is-active")?.dataset.projectTab === ${JSON.stringify(otherProject)}`,
        "the second project tab became active",
      );
      // Sampled before the selection wait so a refused jump says what the destination looks like:
      // whether the row is listed at all, and how many register hosts the switch left mounted.
      const afterSwitch = await page.evaluate(`(() => {
        const rows = [...document.querySelectorAll("[data-issue-row]")];
        return {
          activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
          hosts: document.querySelectorAll("[data-issues-page]").length,
          mounted: document.querySelectorAll("[data-issues-page][data-issues-mounted]").length,
          rows: rows.map((row) => row.dataset.issueId + ":" + (row.classList.contains("is-selected") ? "sel" : "off")),
          status: rows[0]?.querySelector("[data-status]")?.getAttribute("data-status") ?? null,
        };
      })()`);
      log(`  after the switch: ${JSON.stringify(afterSwitch)}`);
      await sleep(2500);
      const afterSettle = await page.evaluate(`(() => {
        const rows = [...document.querySelectorAll("[data-issue-row]")];
        return {
          hosts: document.querySelectorAll("[data-issues-page]").length,
          mounted: document.querySelectorAll("[data-issues-page][data-issues-mounted]").length,
          rows: rows.map((row) => row.dataset.issueId + ":" + (row.classList.contains("is-selected") ? "sel" : "off")),
        };
      })()`);
      log(`  2.5s later: ${JSON.stringify(afterSettle)}`);
      await page.waitFor(
        `(() => {
          const row = document.querySelector('[data-issue-row][data-issue-id="${foreignIssue}"]');
          return Boolean(row) && (row.classList.contains("is-selected") || row.getAttribute("aria-selected") === "true");
        })()`,
        "the jumped issue became selected",
        25000,
      );
      await sleep(800);
      const landed = await page.evaluate(`(() => {
        const row = document.querySelector('[data-issue-row][data-issue-id="${foreignIssue}"]');
        return {
          activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
          activeTab: document.querySelector(".cp-project-tab.is-active")?.dataset.projectTab ?? null,
          selected: row.getAttribute("aria-selected") === "true" || row.classList.contains("is-selected"),
          caption: document.querySelector("[data-issues-page] .cp-register-details > header span")?.textContent?.trim() ?? null,
          rowCount: document.querySelectorAll("[data-issue-row]").length,
          status: row.querySelector("[data-status]")?.getAttribute("data-status") ?? null,
        };
      })()`);
      assert(landed.activeMenu === "issues", `details jump left the active window at ${landed.activeMenu}`);
      assert(landed.activeTab === otherProject, `active tab is ${landed.activeTab}`);
      assert(landed.selected, "the register did not land on the requested issue");
      assert(landed.rowCount === 1, `the second project lists ${landed.rowCount} issues`);
      assert(landed.status === "in_progress", `the landed row's status is ${landed.status}`);
      assert(landed.caption && landed.caption !== "No selection", `details caption is ${landed.caption}`);
      assert(dialogs.length === 0, `a confirmation interrupted the switch: ${JSON.stringify(dialogs)}`);
      await capture(page, "09-cross-project-jump-lands");
      return landed;
    });

    await scenario("10", "میان‌بر Alt+T سپس I همان پنجره را باز می‌کند و بستن هیچ قابی باقی نمی‌گذارد", async () => {
      await page.evaluate('document.querySelector(".cp-workspace")?.focus?.()');
      await sleep(250);
      const ALT = 1;
      const send = async (key, code, keyCode) => {
        await page.cdp.send("Input.dispatchKeyEvent", {
          type: "keyDown", key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers: ALT,
        });
        await page.cdp.send("Input.dispatchKeyEvent", {
          type: "keyUp", key, code, windowsVirtualKeyCode: keyCode, nativeVirtualKeyCode: keyCode, modifiers: ALT,
        });
        await sleep(350);
      };
      await send("t", "KeyT", 84);
      await send("i", "KeyI", 73);
      await page.waitForSelector("[data-issue-navigator-dialog]", "navigator opened by the accelerator", 20000);
      await waitNavigatorIdle(page);
      const state = await page.evaluate(navState);
      assert(state.heading === "Issue Navigator", `accelerator opened ${state.heading}`);
      const accelerated = state.rows.map((row) => `${row.project}/${row.issue}`);
      for (const expected of [`${otherProject}/${foreignIssue}`, `${PROJECT}/${linkedIssue}`]) {
        assert(accelerated.includes(expected), `the accelerated window lost ${expected}: ${JSON.stringify(accelerated)}`);
      }
      await capture(page, "10-accelerator-open");
      await closeNavigator(page);
      const frames = await page.evaluate('document.querySelectorAll("[data-issue-navigator-dialog]").length');
      assert(frames === 0, `closing left ${frames} navigator frames mounted`);
      return { rows: state.rows.length, heading: state.heading, projects: [...new Set(state.rows.map((row) => row.project))] };
    });

    await scenario("11", "پنجره در 1280×720 بدون سرریز از قاب مرورگر چیدمان می‌شود", async () => {
      await openNavigator(page);
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await sleep(700);
      const layout = await page.evaluate(navState);
      assert(layout.dialogBox && layout.dialogBox.width > 0 && layout.dialogBox.height > 0,
        `dialog has no layout box: ${JSON.stringify(layout.dialogBox)}`);
      assert(layout.tableBox && layout.tableBox.height > 0, `table has no layout box: ${JSON.stringify(layout.tableBox)}`);
      assert(layout.rows.length > 0, "the window lost its rows at 1280x720");
      assert(layout.dialogBox.x >= -1 && layout.dialogBox.x + layout.dialogBox.width <= layout.innerWidth + 1,
        `dialog overflows the viewport: ${JSON.stringify(layout.dialogBox)}`);
      assert(layout.jumps.issues.present, "the destination buttons are not rendered at 1280x720");
      await capture(page, "11-navigator-1280x720");
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
      await sleep(400);
      await closeNavigator(page);
      return layout.dialogBox;
    });

    await scenario("12", "خواندن تجمیعی دقیقاً همان پروژه‌های فهرستِ خودِ نشست را اسکن می‌کند", async () => {
      const listed = await api(page, "/api/projects");
      const ids = (listed.body?.projects ?? []).map((project) => project.project_id);
      const read = await api(page, `${NAVIGATOR_PATH}?state=all`);
      assert(read.status === 200, `navigator read status ${read.status}`);
      assert(read.body.contract_version === "p6-issue-navigator.v1", `contract is ${read.body.contract_version}`);
      assert(read.body.kind === "p6_issue_navigator", `kind is ${read.body.kind}`);
      assert(read.body.scanned_projects === ids.length,
        `scanned ${read.body.scanned_projects} of ${ids.length} listed projects`);
      assert(read.body.skipped.length === 0, `the scan skipped projects: ${JSON.stringify(read.body.skipped)}`);
      for (const entry of read.body.issues) {
        assert(ids.includes(entry.scope.project_id), `a row came from ${entry.scope.project_id}, which the session does not list`);
        // Rows carry their own project and no revision binding: issues outlive project revisions.
        assert(Number.isInteger(entry.scope.project_revision), `row scope is ${JSON.stringify(entry.scope)}`);
      }
      const foreign = read.body.issues.find((entry) => entry.scope.project_id === otherProject);
      assert(foreign?.issue.issue_id === foreignIssue, `second project rows are ${JSON.stringify(read.body.issues)}`);
      assert(foreign.issue.record_revision === 1, `stored revision is ${foreign.issue.record_revision}`);
      // A project outside the session's own list is refused as its own skipped row, not as a failed read.
      const refused = await api(page, `${NAVIGATOR_PATH}?project=NAVIGATOR-NOT-A-PROJECT`);
      assert(refused.status === 200, `unknown project read status ${refused.status}`);
      assert(refused.body.scanned_projects === 0, `unknown project was scanned: ${JSON.stringify(refused.body.skipped)}`);
      assert(refused.body.skipped.some((entry) => entry.project_id === "NAVIGATOR-NOT-A-PROJECT"
        && entry.error === "PROJECT_NOT_VISIBLE"), `skip row is ${JSON.stringify(refused.body.skipped)}`);
      assert(refused.body.issues.length === 0, "a refused scan still returned rows");
      // An out-of-vocabulary filter answers with the store's own code rather than an empty window.
      const bad = await api(page, `${NAVIGATOR_PATH}?status=done`);
      assert(bad.status === 400 && bad.body?.code === "INVALID_STATUS_FILTER",
        `bad filter answer ${bad.status} ${JSON.stringify(bad.body)}`);
      const truncated = await api(page, `${NAVIGATOR_PATH}?state=all&limit=1`);
      assert(truncated.status === 200, `limit read status ${truncated.status}`);
      assert(truncated.body.issues.length === 1 && truncated.body.truncated === true,
        `limit read is ${JSON.stringify(truncated.body.issues.length)} rows, truncated ${truncated.body.truncated}`);
      return {
        listed: ids,
        scanned: read.body.scanned_projects,
        rows: read.body.issues.length,
        skipped: refused.body.skipped,
        badCode: bad.body?.code,
        truncated: { count: truncated.body.issues.length, flag: truncated.body.truncated, limit: truncated.body.limit },
      };
    });

    await scenario("13", "یک بازبین هم پنجره را باز می‌کند؛ مسیر خواندن فقط‌خواندنی است", async () => {
      await loginAs(page, "Viewer", PROJECT);
      const listed = await api(page, "/api/projects");
      const ids = (listed.body?.projects ?? []).map((project) => project.project_id);
      const allRead = await api(page, `${NAVIGATOR_PATH}?state=all`);
      assert(allRead.status === 200, `viewer navigator read ${allRead.status}: ${JSON.stringify(allRead.body)}`);
      assert(allRead.body.scanned_projects === ids.length,
        `viewer scanned ${allRead.body.scanned_projects} of ${ids.length} visible projects`);
      for (const entry of allRead.body.issues) {
        assert(ids.includes(entry.scope.project_id), `viewer saw a row from ${entry.scope.project_id}`);
      }
      const openRead = await api(page, NAVIGATOR_PATH);
      await openNavigator(page);
      const state = await page.evaluate(navState);
      assert(state.present && state.open, "the navigator did not open for a reader");
      assert(state.rows.length === openRead.body.issues.length,
        `window shows ${state.rows.length} rows, the read returned ${openRead.body.issues.length}`);
      // The window offers no write control, so a reader cannot be shown one that the server refuses.
      const controls = await page.evaluate(`(() => {
        const dialog = document.querySelector("[data-issue-navigator-dialog]");
        return [...dialog.querySelectorAll("button, input, select")].map((element) => (
          element.tagName.toLowerCase() + (element.dataset.navAction ? ":" + element.dataset.navAction : "")
        ));
      })()`);
      assert(controls.every((entry) => !/submit/.test(entry)), `the window renders a submit control: ${JSON.stringify(controls)}`);
      await capture(page, "13-viewer-navigator");
      await closeNavigator(page);
      return { visible: ids, scanned: allRead.body.scanned_projects, rows: state.rows.length, controls };
    });

    await scenario("14", "Notify درخواست را ثبت می‌کند و هیچ نامه‌ای ارسال‌شدهٔ جعلی نشان نمی‌دهد", async () => {
      // Help, Issue Navigator dialog box: "Notify: Sends email about the selected issue." (printed
      // Page 92 of 187). The Notify Issue dialog box then defines what the request holds: an
      // "email Address"/Name/Responsibility list, a Subject that "Displays the selected issue's name"
      // and Contents that "Displays the selected issue's details" (printed Page 106 of 187). This
      // build has no mail transport, so the honest witness is a recorded event, delivered=false, and
      // a record the notification did not edit.
      const notifyPath = `/api/projects/${PROJECT}/p6/issues/${linkedIssue}/notify`;
      const denied = await api(page, notifyPath, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      assert(denied.status === 403, `a reader's notify answered ${denied.status}: ${JSON.stringify(denied.body)}`);
      assert(String(denied.body?.code ?? "").includes("AUTHORIZATION_PERMISSION_DENIED"),
        `reader refusal is ${JSON.stringify(denied.body)}`);

      await loginAs(page, "Planner", PROJECT);
      const before = await api(page, `/api/projects/${PROJECT}/p6/issues/${linkedIssue}`);
      assert(before.status === 200, `linked issue read status ${before.status}`);

      await openNavigator(page);
      await armRow(page, linkedIssue);
      let state = await page.evaluate(navState);
      assert(state.notify.present && !state.notify.disabled, `Notify is ${JSON.stringify(state.notify)}`);
      const clicked = await page.evaluate(`(() => {
        const button = document.querySelector("[data-issue-navigator-dialog] [data-nav-notify]");
        if (!button) return false;
        button.click();
        return true;
      })()`);
      assert(clicked, "the Notify control vanished between arming and clicking");
      await page.waitFor(
        `(() => {
          const node = document.querySelector("[data-issue-navigator-dialog] [data-nav-notice]");
          return Boolean(node);
        })()`,
        "notify receipt rendered",
      );
      await sleep(250);
      state = await page.evaluate(navState);
      assert(state.notice?.kind === "ok", `receipt is ${JSON.stringify(state.notice)}`);
      const text = state.notice.text;
      assert(/No mail was sent \(NO_MAIL_TRANSPORT\)/.test(text), `receipt does not say nothing went out: ${text}`);
      assert(/Recorded a notification request/.test(text), `receipt is not a recorded request: ${text}`);
      // Help's dialog shows the people, so the receipt names them with the responsibility the record
      // carries rather than a count.
      assert(/Navigator Owner A \(Owner\)/.test(text) && /\(Responsible Manager\)/.test(text),
        `receipt does not name the record's own audience: ${text}`);
      assert(!/\bmail sent\b|\bemail sent\b|\bmessage sent\b/i.test(text), `receipt claims a send: ${text}`);
      assert(state.notify.label === "Notify", `control stayed on ${JSON.stringify(state.notify.label)}`);
      await capture(page, "14-notify-recorded-receipt");
      await closeNavigator(page);

      const read = await api(page, `/api/projects/${PROJECT}/p6/issues/${linkedIssue}`);
      assert(read.status === 200 && read.body.issue.record_revision === before.body.issue.record_revision,
        `notify moved the record revision: ${JSON.stringify(read.body.issue)}`);
      const history = await api(page, `/api/projects/${PROJECT}/p6/issues/${linkedIssue}/history`);
      assert(history.status === 200, `history read status ${history.status}`);
      const events = history.body.events.map((entry) => entry.event.event_type);
      assert(events[events.length - 1] === "notified", `history ends on ${JSON.stringify(events)}`);
      const stored = history.body.events[history.body.events.length - 1].event.detail;
      assert(stored.delivered === false, `the stored event claims delivery: ${JSON.stringify(stored)}`);
      assert(stored.subject === before.body.issue.title, `stored subject is ${JSON.stringify(stored.subject)}`);
      assert(stored.contents.startsWith(`Issue: ${linkedIssue} - `), `stored contents are ${JSON.stringify(stored.contents).slice(0, 120)}`);
      assert(stored.recipients.length === 2
        && stored.recipients.every((row) => typeof row.user_id === "string" && row.user_id),
      `audience is ${JSON.stringify(stored.recipients)}`);
      assert(stored.record_revision === before.body.issue.record_revision,
        `the event recorded a different revision: ${JSON.stringify(stored.record_revision)}`);

      // Help's dialog lets the operator Add people and type their own note (printed Page 106 of 187),
      // so the same route is asked a second time with a named audience. This is the only place the
      // boundary's own receipt is read, and it is where the address gap has to be reported.
      const named = await api(page, notifyPath, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          recipients: ["preview-planner", "NAV-GHOST-ACCOUNT"],
          addition: "Please attend the weekly review.",
          subject: "typed by a client",
        }),
      });
      assert(named.status === 200, `named-audience notify answered ${named.status}: ${JSON.stringify(named.body)}`);
      assert(named.body.audience_source === "operator", `source is ${named.body.audience_source}`);
      assert(named.body.delivered === false && named.body.reason === "NO_MAIL_TRANSPORT",
        `named receipt is ${JSON.stringify(named.body).slice(0, 160)}`);
      assert(named.body.recipients.length === 2
        && named.body.recipients[0]?.user_id === "preview-planner"
        && named.body.recipients[1]?.user_id === "NAV-GHOST-ACCOUNT",
      `named audience is ${JSON.stringify(named.body.recipients)}`);
      // The account the Users window does not hold is named as a gap, not dropped.
      assert(named.body.unresolved.includes("NAV-GHOST-ACCOUNT"),
        `unresolved is ${JSON.stringify(named.body.unresolved)}`);
      assert(named.body.contents.endsWith("\nPlease attend the weekly review."),
        "the typed addition did not reach the contents");
      // A client may not choose the subject: Help reads it from the issue's name.
      assert(named.body.subject === before.body.issue.title, `subject became ${JSON.stringify(named.body.subject)}`);
      return {
        readerStatus: denied.status,
        receipt: text,
        events,
        revision: read.body.issue.record_revision,
        recipients: stored.recipients.map((row) => `${row.name}:${row.email || "no address"}`),
        unresolved: named.body.unresolved,
        namedRecipients: named.body.recipients.map((row) => `${row.user_id}:${row.email || "no address"}`),
      };
    });

    assert(exceptions.length === 0, `uncaught page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
    assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
  } finally {
    writeReport();
    page.cdp.close();
    chrome.cdp.close();
    await chrome.stop();
    if (witness) await witness.stop();
  }

  const failed = scenarios.filter((item) => item.status !== "pass");
  log(`\nScenarios: ${scenarios.length - failed.length} passed, ${failed.length} failed`);
  if (failed.length) {
    process.exitCode = 1;
  }
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exit(1);
});
