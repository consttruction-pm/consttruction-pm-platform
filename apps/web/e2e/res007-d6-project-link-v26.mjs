#!/usr/bin/env node
/**
 * RES-007 D6 — the Planned/Remaining mirror as a project option, witnessed on the shipped bundle.
 *
 * Help v26 puts the switch on Project Details, Calculations tab: "Link Planned or Budget and At
 * Completion for not started activities — when this option is checked, Budgeted or Planned,
 * Remaining, and At Completion values are set to equal for not started activities … unmark the
 * checkbox" (G57535-02 engineering-v26 pages.txt corpus 39727-39736, printed p.13 of 79). The page
 * that teaches future-period entry then calls the same switch "the project option … (Project
 * Details, Calculations tab)" and describes the mirror running while Planned or Remaining is typed
 * for a not started activity (pages.txt corpus 13515-13530, printed p.52 of 68). So the mark belongs
 * to the project and to one window, and a typed bucket cannot carry its own copy of it.
 *
 * Unit tests already pin the server and the read model
 * (tests/test_p6_future_bucket_planning.py, tests/test_project_schedule_settings_repository.py,
 * apps/web/src/future-buckets.test.ts, apps/web/src/workspace-assignments.test.ts): the route answers
 * LINK_PLANNED_AND_AT_COMPLETION_IS_A_PROJECT_SETTING, an absent key keeps the stored mark, and the
 * loader fails closed. What only a browser can show is what this harness witnesses: that Project
 * Details paints Help's own words and writes the mark, that the mark survives a reload, that the
 * future-periods box reflects it read-only instead of owning it, that a typed bucket mirrors into the
 * other field with no link key anywhere on the captured request, and that unmarking it in Project
 * Details is what makes the two fields independent again.
 *
 * It imports nothing but the line-5-owned boot helpers (preview-e2e.mjs, witness-boot.mjs) and does not
 * modify them.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/res007-d6-project-link-v26.mjs
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { attributeWitnessNoise, ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const PROJECT = "preview-rps-01";
const SETTINGS_PATH = `/api/projects/${PROJECT}/p6/schedule/settings`;
// Help's own wording for the option, verbatim from the Calculations tab entry quoted above.
const HELP_LABEL = "Link Planned or Budget and At Completion for not started activities";
const stamp = Date.now().toString(36).toUpperCase();
const ASSIGNMENT = `AS-R7D6-${stamp}-A`;
const RESOURCE = "RPS-CIVIL-CREW";
const ROLE = "RPS-ROLE-CIVIL";
const OUT_NAME = "res007-d6-project-link-v26";
const outDir = join(artifactsDir, OUT_NAME);
const evidenceDir = join(
  artifactsDir, "..", "..", "..", "..", "docs", "workspace", "evidence",
  `${OUT_NAME}-${new Date().toISOString().slice(0, 10)}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const writes = [];
const scenarios = [];
const screenshots = [];
let servedBundle = null;
let recoverPage = async () => {};

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
  // The spread goes first on purpose. Scenario 02 records the panel's own notice, and a detail
  // named `status` used to land after the verdict and replace "pass" with "Settings saved." — the
  // CI gate then counted a scenario whose every assertion passed as a failure
  // (run 51039480668, scenarios=7 pass=6 fail=1). An evidence field cannot outrank a verdict.
  scenarios.push({ id, name, ...details, status, at: new Date().toISOString() });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error?.message ?? error) });
    await recoverPage();
  }
}

async function capture(page, name) {
  const file = `${OUT_NAME}/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function api(page, method, path, body) {
  return page.evaluate(
    `(async () => {
      const response = await fetch(${JSON.stringify(path)}, {
        method: ${JSON.stringify(method)},
        headers: { "Content-Type": "application/json" },${body === undefined ? "" : ` body: ${JSON.stringify(JSON.stringify(body))},`}
      });
      return { status: response.status, body: await response.json().catch(() => null) };
    })()`,
    { awaitPromise: true },
  );
}

async function getSettings(page) {
  const response = await api(page, "GET", SETTINGS_PATH);
  assert(response.status === 200, `GET ${SETTINGS_PATH} returned ${response.status}`);
  return response.body;
}

/** Project Details' schedule panel: the checkbox, Help's words beside it, and the save status. */
const settingsState = `(() => {
  const form = document.querySelector("[data-schedule-settings-form]");
  const box = form ? form.querySelector("[data-schedule-link]") : null;
  return {
    form: Boolean(form),
    box: box ? {
      checked: box.checked,
      disabled: box.disabled,
      name: box.name,
      label: box.closest("label")?.querySelector("span")?.textContent?.trim() ?? null,
    } : null,
    headings: [...document.querySelectorAll("#cp-schedule-options .cp-schedule-options-subtitle")].map((item) => item.textContent.trim()),
    hint: document.querySelector("[data-schedule-link-hint]")?.textContent?.trim() ?? null,
    status: document.querySelector("[data-settings-status]")?.textContent?.trim() ?? null,
  };
})()`;

/** The future-periods box, where the same project fact may only be reflected. */
const bucketState = `(() => {
  const panel = document.querySelector("[data-assignment-panel='spreadsheet']");
  const form = document.querySelector("[data-assignment-period-form]");
  const link = form ? form.querySelector('input[name="period-link"]') : null;
  const remaining = form ? form.querySelector('input[name="period-remaining-units"]') : null;
  return {
    panel: panel ? { projectLink: panel.dataset.projectLinkState ?? null, interval: panel.dataset.bucketInterval ?? null, timescale: panel.dataset.bucketTimescale ?? null } : null,
    link: link ? {
      checked: link.checked,
      disabled: link.disabled,
      state: link.closest("label")?.dataset.bucketLinkState ?? null,
      label: link.closest("label")?.textContent?.trim() ?? null,
    } : null,
    linkError: document.querySelector("[data-bucket-link-error]")?.textContent?.trim() ?? null,
    planned: form?.querySelector('input[name="period-units"]')?.value ?? null,
    remaining: remaining?.value ?? null,
    linked: remaining?.dataset.bucketLinked ?? null,
    notStarted: form?.querySelector('input[name="period-not-started"]')?.checked ?? null,
    submitDisabled: form?.querySelector('button[type="submit"]')?.disabled ?? null,
    rows: [...document.querySelectorAll("[data-assignment-period-row]")].map((row) => ({
      start: row.dataset.periodStart,
      units: row.children[1]?.textContent?.trim() ?? null,
      remaining: row.children[2]?.textContent?.trim() ?? null,
      origin: row.dataset.bucketOrigin ?? null,
    })),
    notice: document.querySelector("[data-assignment-period-notice]")?.textContent?.trim() ?? null,
  };
})()`;

async function loginAsPlanner(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await page.evaluate(`(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Planner"));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "Planner login button is missing");
  await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
  await page.click(`[data-project-id="${PROJECT}"]`);
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 60000);
  await sleep(900);
}

async function openMenu(page, key, selector, label) {
  const clicked = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="${key}"]')];
    const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, `${key} menu button is missing`);
  await page.waitForSelector(selector, label, 20000);
  await sleep(500);
}

const drawerVisibleExpr = `(() => {
  const drawer = document.querySelector("[data-tools-drawer]");
  if (!drawer || drawer.hasAttribute("hidden")) return false;
  const rect = drawer.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0;
})()`;

const visibleSettingsExpr = `(() => {
  const form = document.querySelector("[data-schedule-settings-form]");
  if (!form) return false;
  const rect = form.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0;
})()`;

/**
 * Project Details' Calculations fields live in the Tools drawer, which starts hidden, and activating the
 * schedule window re-renders the workspace and re-hides it — so the drawer is opened after the click.
 * That order is the one schedule-settings-v26.mjs established; this harness only reuses it.
 */
async function openProjectDetails(page) {
  await page.evaluate(`(() => { document.querySelector("[data-context-menu-portal]")?.remove(); })()`);
  if (await page.evaluate(visibleSettingsExpr)) {
    await sleep(200);
    return;
  }
  const activateAndOpen = async () => {
    const clicked = await page.evaluate(`(() => {
      let count = 0;
      for (const selector of ['[data-menu="schedule"]', '[data-desktop-window="schedule"]']) {
        for (const entry of document.querySelectorAll(selector)) {
          if (entry.getClientRects().length > 0) { entry.click(); count += 1; }
        }
      }
      return count;
    })()`);
    assert(clicked > 0, "Schedule navigation button is missing");
    await sleep(400);
    if (await page.evaluate(drawerVisibleExpr)) return;
    const clickedTools = await page.evaluate(`(() => {
      const buttons = [...document.querySelectorAll('[data-rail-action="tools"]')];
      const button = buttons.find((entry) => entry.getClientRects().length > 0) ?? buttons[0];
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(clickedTools, "Tools rail action is missing");
    await page.waitFor(drawerVisibleExpr, "visible Tools drawer", 10000);
  };
  await activateAndOpen();
  if (await page.evaluate(visibleSettingsExpr)) {
    await sleep(200);
    return;
  }
  await sleep(600);
  await activateAndOpen();
  await page.waitFor(visibleSettingsExpr, "visible Project Details schedule form after retry", 10000);
  await sleep(300);
}

/** Tick or clear the Calculations checkbox and save, so the panel's own draft path stores it. */
async function setProjectLink(page, value) {
  await openProjectDetails(page);
  const done = await page.evaluate(`(() => {
    const box = document.querySelector("[data-schedule-settings-form] [data-schedule-link]");
    if (!box || box.disabled) return false;
    box.checked = ${JSON.stringify(Boolean(value))};
    box.dispatchEvent(new Event("input", { bubbles: true }));
    box.dispatchEvent(new Event("change", { bubbles: true }));
    return box.checked === ${JSON.stringify(Boolean(value))};
  })()`);
  assert(done, `the Calculations checkbox would not take ${value}`);
  await sleep(250);
  await page.click('[data-schedule-settings-form] button[type="submit"]');
  await page.waitFor(
    `(() => {
       const text = (document.querySelector("[data-settings-status]")?.textContent ?? "").trim();
       return text.includes("saved") || text.includes("Settings saved") || text.includes("INVALID_") || text.includes("failed");
     })()`,
    "settings save status",
    20000,
  );
  await sleep(400);
}

async function waitForRegister(page) {
  await page.waitFor(`(() => {
    const host = document.querySelector("[data-assignments-page]");
    if (!host || !host.querySelector("[data-assignment-action='new']")) return false;
    if (host.querySelector(".cp-register-table-wrap")) return true;
    const empty = host.querySelector(":scope > .cp-calendar-empty");
    return Boolean(empty && !/Reading resource assignments/.test(empty.textContent || ""));
  })()`, "assignment register");
}

async function selectAssignment(page, assignmentId) {
  await page.click(`[data-assignment-row][data-assignment-id="${assignmentId}"]`);
  await page.waitFor(
    `document.querySelector('[data-assignment-row][data-assignment-id="${assignmentId}"][aria-selected="true"]') !== null`,
    `selected ${assignmentId}`,
  );
  await sleep(250);
}

async function selectTab(page, tab, selector) {
  await page.click(`[data-assignment-tab="${tab}"]`);
  if (selector) await page.waitForSelector(selector, `${tab} panel`);
  await sleep(250);
}

async function createAssignment(page) {
  await page.click('[data-assignment-action="new"]');
  await page.waitForSelector("[data-assignment-form]", "assignment create form");
  await sleep(200);
  const activities = await page.evaluate(`(() => {
    const select = document.querySelector('[data-assignment-form] select[name="activity-id"]');
    return select ? [...select.querySelectorAll("option")].map((option) => option.value).filter(Boolean) : [];
  })()`);
  assert(activities.length > 0, "the assignment form offers no real activity");
  await page.setInput('[data-assignment-form] input[name="assignment-id"]', ASSIGNMENT);
  await page.setSelect('[data-assignment-form] select[name="activity-id"]', activities[0]);
  await page.setSelect('[data-assignment-form] select[name="resource-id"]', RESOURCE);
  await page.setInput('[data-assignment-form] input[name="role-id"]', ROLE);
  await page.setInput('[data-assignment-form] input[name="units"]', "40");
  await page.setInput('[data-assignment-form] input[name="unit"]', "hour");
  await page.setInput('[data-assignment-form] input[name="planned-cost"]', "6000");
  await page.setInput('[data-assignment-form] input[name="currency"]', "USD");
  await page.click('[data-assignment-form] button[type="submit"]');
  await page.waitFor('document.querySelector(\'[data-assignment-notice][data-state="ok"]\') !== null', "assignment created");
  await page.waitForSelector(`[data-assignment-row][data-assignment-id="${ASSIGNMENT}"]`, "created assignment row");
  await sleep(400);
  return { assignmentId: ASSIGNMENT, activityId: activities[0] };
}

async function waitForPanelLink(page, expected) {
  await page.waitFor(
    `document.querySelector("[data-assignment-panel='spreadsheet']")?.dataset.projectLinkState === ${JSON.stringify(expected)}`,
    `the grid reads the project link option as ${expected}`,
    20000,
  );
  await sleep(250);
}

/**
 * Type one bucket the way the spreadsheet types it, and return both the request the page actually sent
 * and the grid after it repainted. The request is read from the captured POST body, not from the module's
 * own builder, so a key added to the payload in the browser would show up here.
 */
async function typeBucket(page, { periodStart, planned, remaining, notStarted }) {
  // The tab paints a box that re-reads the project option when it opens, so let that read land before
  // touching the form: typing into a cell a repaint is about to rebuild would witness nothing.
  await sleep(700);
  await page.setInput('[data-assignment-period-form] input[name="period-start"]', periodStart);
  // Declaring the activity not started first, because that is what lets the mirror run at all: Help
  // p.52 fills the other field "for not started activities", and the panel's preview reads the same
  // predicate the server does. The change repaints the form from the draft, so the cell is typed after it.
  const marked = await page.evaluate(`(() => {
    const box = document.querySelector('[data-assignment-period-form] input[name="period-not-started"]');
    if (!box) return false;
    box.checked = ${JSON.stringify(Boolean(notStarted))};
    box.dispatchEvent(new Event("change", { bubbles: true }));
    return box.checked === ${JSON.stringify(Boolean(notStarted))};
  })()`);
  assert(marked, "the not-started box is missing");
  await sleep(250);
  await page.setInput('[data-assignment-period-form] input[name="period-remaining-units"]', "");
  await page.setInput('[data-assignment-period-form] input[name="period-units"]', planned);
  // The client-side mirror is a preview written into the live input; capture it before the submit
  // repaints the form from the draft, so the preview and the request can be told apart.
  const preview = await page.evaluate(bucketState);
  if (remaining !== null) {
    await page.setInput('[data-assignment-period-form] input[name="period-remaining-units"]', remaining);
    await sleep(200);
  }
  const before = writes.length;
  await page.click('[data-assignment-period-form] button[type="submit"]');
  await page.waitFor(
    `document.querySelector('[data-assignment-period-row][data-period-start="${periodStart}"]') !== null`,
    `bucket ${periodStart} painted`,
    20000,
  );
  await sleep(500);
  const plan = writes.slice(before).filter((entry) => /\/resource-assignment-periods\/plan/.test(entry.url)).at(-1);
  assert(plan, `no plan write was recorded after ${before}: ${JSON.stringify(writes.slice(before).map((entry) => `${entry.method} ${entry.url.split("/p6/")[1] ?? entry.url}`))}`);
  return { request: JSON.parse(plan.post || "{}"), preview, state: await page.evaluate(bucketState) };
}

function writeReport() {
  const report = {
    contract: "cubi-res007-d6-project-link-v26.v1",
    help: "G57535-02 v26 engineering-v26 pages.txt corpus 39727-39736 (printed p.13 of 79) and corpus 13515-13530 (printed p.52 of 68)",
    clause: "The Planned/Budget and At Completion mirror for not started activities is the project's own option, edited on Project Details Calculations and never stated on a bucket request",
    baseUrl,
    project: PROJECT,
    assignment: ASSIGNMENT,
    settingsPath: SETTINGS_PATH,
    helpLabel: HELP_LABEL,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    servedBundle,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
    writes,
  };
  // Nothing on this walk is a probe the page expects to fail: the two settings saves, the one assignment
  // and the two bucket plans are all intended writes, and the unit suite is what pins the refusals
  // (LINK_PLANNED_AND_AT_COMPLETION_IS_A_PROJECT_SETTING and friends never fire on this path because the
  // client no longer sends that key). The claims list is therefore deliberately empty — an explained
  // silence rather than a blanket forgiveness — so any 4xx the walk does produce survives as
  // unclaimedApiFailures and is judged instead of hidden (witness-boot attributeWitnessNoise).
  const attribution = attributeWitnessNoise(report, "apiFailures", []);
  log(`api noise: attributed=${attribution.claimed} unclaimed=${attribution.unclaimed} unusedClaims=${attribution.unusedClaims}`);
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "report.json"), `${JSON.stringify(report, null, 2)}\n`);
  writeFileSync(join(evidenceDir, "res007-d6-project-link-report.json"), `${JSON.stringify(report, null, 2)}\n`);
  const failed = scenarios.filter((entry) => entry.status !== "pass").length;
  log(`\nreport: ${scenarios.length - failed}/${scenarios.length} scenarios passed -> ${join(outDir, "report.json")}`);
}

async function main() {
  witness = await ensurePreview(baseUrl, log);
  baseUrl = witness.baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 40000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health).slice(0, 200)}`);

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
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const request = params.request ?? {};
    if (!["POST", "PUT", "PATCH"].includes(request.method)) return;
    if (!/\/api\//.test(request.url ?? "")) return;
    // The settings body carries the whole schedule-options payload, so a shorter cap truncates the JSON
    // the scenarios parse: run 51037722509 died on "Unterminated string in JSON at position 700".
    writes.push({ method: request.method, url: request.url, requestId: params.requestId, post: (request.postData ?? "").slice(0, 4000) });
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const response = params.response ?? {};
    if (response.status < 400 || !/\/api\//.test(response.url ?? "")) return;
    apiFailures.push({ url: response.url, status: response.status });
  });

  recoverPage = async () => {
    await page.evaluate(`(() => {
      document.querySelectorAll("dialog[open]").forEach((element) => { try { element.close(); } catch { element.removeAttribute("open"); } });
      return true;
    })()`);
    await sleep(300);
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAsPlanner(page);

    const bundleGrab = await page.evaluate(`(() => {
      window.__cpBundleDigest = null;
      const script = document.querySelector('script[src*="main.bundle"]');
      if (!script) return false;
      const requested = new URL(script.getAttribute("src"), location.href).href;
      fetch(requested).then((response) => response.arrayBuffer().then(async (buffer) => {
        const digest = await crypto.subtle.digest("SHA-256", buffer);
        window.__cpBundleDigest = {
          src: script.getAttribute("src"),
          bytes: buffer.byteLength,
          sha256: [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join(""),
        };
      })).catch((error) => { window.__cpBundleDigest = { error: String(error) }; });
      return true;
    })()`);
    assert(bundleGrab, "the page did not load a main bundle script tag");
    await page.waitFor("window.__cpBundleDigest !== null", "bundle digest", 30000);
    servedBundle = await page.evaluate("window.__cpBundleDigest");

    // The walk starts from whatever the project already stores and says so, instead of assuming the box
    // was clear: scenario 02 marks it and scenario 06 unmarks it, so the pair covers either opening.
    await openProjectDetails(page);
    const opening = await getSettings(page);
    const startedMarked = opening.link_planned_and_at_completion === true;
    log(`project ${PROJECT} opens with link_planned_and_at_completion=${startedMarked}`);

    await scenario("01", "Project Details paints the Calculations option in Help's own words", async () => {
      await openProjectDetails(page);
      const state = await page.evaluate(settingsState);
      assert(state.form, "the Project Details schedule form never mounted");
      assert(state.box, "the panel carries no Calculations link checkbox");
      assert(state.box.label === HELP_LABEL, `the checkbox reads "${state.box.label}"`);
      assert(state.box.disabled === false, "the panel that owns the option cannot edit it");
      assert(state.headings.includes("Calculations"), `no Calculations heading: ${JSON.stringify(state.headings)}`);
      assert(state.hint && /not started/i.test(state.hint), `the option says nothing about not started work: ${state.hint}`);
      assert(state.box.checked === startedMarked, `the box shows ${state.box.checked} while the project stores ${startedMarked}`);
      await capture(page, "01-project-details-calculations");
      return { label: state.box.label, checked: state.box.checked, stored: startedMarked, headings: state.headings, hint: state.hint };
    });

    await scenario("02", "marking it there is a project write the read model answers", async () => {
      await setProjectLink(page, true);
      const saved = writes.filter((entry) => entry.url.endsWith(SETTINGS_PATH)).at(-1);
      assert(saved, `no settings write was recorded: ${JSON.stringify(writes.map((entry) => entry.url.split("/api/")[1] ?? entry.url))}`);
      const body = JSON.parse(saved.post || "{}");
      assert(body.link_planned_and_at_completion === true, `the save sent ${JSON.stringify(body.link_planned_and_at_completion)}`);
      const stored = await getSettings(page);
      assert(stored.link_planned_and_at_completion === true, `the stored record reads ${stored.link_planned_and_at_completion}`);
      const state = await page.evaluate(settingsState);
      assert(/saved/i.test(state.status ?? ""), `the panel reported "${state.status}"`);
      await capture(page, "02-marked-and-saved");
      return {
        sent: body.link_planned_and_at_completion,
        stored: stored.link_planned_and_at_completion,
        panelStatus: state.status,
        startedMarked,
      };
    });

    await scenario("03", "the mark outlives the visit: a reload reads it back from the server", async () => {
      await page.reload("#cp-activity-grid tbody tr[data-activity-id]", "workspace after reload");
      await sleep(900);
      const stored = await getSettings(page);
      assert(stored.link_planned_and_at_completion === true, "the stored record lost the mark");
      await openProjectDetails(page);
      const state = await page.evaluate(settingsState);
      assert(state.box?.checked === true, `after a reload the checkbox shows ${JSON.stringify(state.box)}`);
      await capture(page, "03-after-reload");
      return { checked: state.box?.checked, stored: stored.link_planned_and_at_completion };
    });

    await scenario("04", "the future-periods box reflects the project option and cannot edit it", async () => {
      await openMenu(page, "assignments", "[data-assignments-page] [data-assignment-action='new']", "assignments window");
      await waitForRegister(page);
      const created = await createAssignment(page);
      await selectAssignment(page, ASSIGNMENT);
      await selectTab(page, "spreadsheet", "[data-assignment-panel='spreadsheet'] [data-assignment-period-form]");
      await waitForPanelLink(page, "on");
      const state = await page.evaluate(bucketState);
      assert(state.link?.disabled === true, "the spreadsheet still lets a bucket edit a project option");
      assert(state.link?.checked === true, `the reflected box shows ${state.link?.checked}`);
      assert(state.link?.state === "on", `the reflected state attribute is ${state.link?.state}`);
      assert(/Project Details, Calculations tab/.test(state.link?.label ?? ""), `the box does not say where the option lives: ${state.link?.label}`);
      assert(state.linkError === null, `the grid could not read the project option: ${state.linkError}`);
      await capture(page, "04-grid-reflects-project-option");
      return { created, link: state.link, panel: state.panel };
    });

    await scenario("05", "a typed bucket mirrors into the other field with no link key on the request", async () => {
      // Re-opening the spreadsheet tab is what re-reads the project option (the tab handler's own
      // loadProjectLink), so the cell below is typed against the panel's current view of the mark.
      // Help p.52's "as you type" is the preview; the stored pair is the server's answer to the single
      // planned value the request carries.
      await selectTab(page, "spreadsheet", "[data-assignment-panel='spreadsheet'] [data-assignment-period-form]");
      await waitForPanelLink(page, "on");
      const { request, preview, state } = await typeBucket(page, {
        periodStart: "2027-04-05",
        planned: "8",
        remaining: null,
        notStarted: true,
      });
      assert(preview.remaining === "8", `marked, the panel did not preview the mirror while typing: ${JSON.stringify({ remaining: preview.remaining, linked: preview.linked })}`);
      assert(preview.linked === "true", `the preview gave no link marker: ${preview.linked}`);
      assert(Object.hasOwn(request, "link_planned_and_at_completion") === false, `the request stated a project setting: ${JSON.stringify(request)}`);
      assert(request.not_started === true, `the request never declared the activity as not started: ${JSON.stringify(request)}`);
      assert(request.planned_units === "8", `the request sent planned_units ${JSON.stringify(request.planned_units)}`);
      assert(request.remaining_units === undefined, `the client sent the mirrored value instead of leaving it to the project option: ${JSON.stringify(request)}`);
      const typed = state.rows.find((row) => row.start === "2027-04-05");
      assert(typed, `the grid never painted the bucket: ${JSON.stringify(state.rows)}`);
      assert(Number(typed.units) === 8, `planned reads ${typed.units}`);
      assert(Number(typed.remaining) === Number(typed.units), `the project option did not mirror into the stored row: ${JSON.stringify(typed)}`);
      assert(/Bucket saved/i.test(state.notice ?? ""), `the grid reported "${state.notice}"`);
      await capture(page, "05-mirrored-bucket");
      return { request, preview: { remaining: preview.remaining, linked: preview.linked }, row: typed };
    });

    await scenario("06", "unmarking the project option makes the two fields independent", async () => {
      await setProjectLink(page, false);
      const stored = await getSettings(page);
      assert(stored.link_planned_and_at_completion === false, "the project never lost the mark");
      await openMenu(page, "assignments", "[data-assignments-page]", "assignments window");
      await waitForRegister(page);
      await selectAssignment(page, ASSIGNMENT);
      await selectTab(page, "spreadsheet", "[data-assignment-panel='spreadsheet'] [data-assignment-period-form]");
      await waitForPanelLink(page, "off");
      const reflected = await page.evaluate(bucketState);
      assert(reflected.link?.checked === false, `the reflected box still shows ${reflected.link?.checked}`);
      assert(reflected.link?.disabled === true, "unmarking the project option made the grid box editable");
      const { request, preview, state } = await typeBucket(page, {
        periodStart: "2027-04-12",
        planned: "8",
        remaining: "3",
        notStarted: true,
      });
      assert(preview.remaining === "" && preview.linked !== "true", `unmarked, the panel still linked the fields while typing: ${JSON.stringify({ remaining: preview.remaining, linked: preview.linked })}`);
      assert(Object.hasOwn(request, "link_planned_and_at_completion") === false, `the request stated a project setting: ${JSON.stringify(request)}`);
      assert(request.remaining_units === "3", `the typed second value never reached the request: ${JSON.stringify(request)}`);
      const typed = state.rows.find((row) => row.start === "2027-04-12");
      assert(typed, `the second bucket never appeared: ${JSON.stringify(state.rows)}`);
      assert(Number(typed.units) === 8, `planned reads ${typed.units}`);
      assert(Number(typed.remaining) === 3, `unmarked, the module still overwrote Remaining with ${typed.remaining}`);
      const mirroredRow = state.rows.find((row) => row.start === "2027-04-05");
      assert(mirroredRow && Number(mirroredRow.remaining) === Number(mirroredRow.units), "the earlier marked bucket was rewritten by the unmarking");
      await capture(page, "06-independent-when-unmarked");
      return { request, preview: { remaining: preview.remaining, linked: preview.linked }, row: typed, stored: stored.link_planned_and_at_completion };
    });

    await scenario("07", "the walk leaves no server fault, no exception and no unintended write", async () => {
      const faults = apiFailures.filter((entry) => entry.status >= 500);
      assert(faults.length === 0, `server faults: ${JSON.stringify(faults).slice(0, 300)}`);
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions).slice(0, 400)}`);
      const unexpected = consoleErrors.filter((entry) => !/40[0-9]|Failed to load resource/i.test(String(entry.text ?? entry ?? "")));
      assert(unexpected.length === 0, `console errors: ${JSON.stringify(unexpected).slice(0, 400)}`);
      const settingsWrites = writes.filter((entry) => entry.url.endsWith(SETTINGS_PATH)).length;
      const planWrites = writes.filter((entry) => /\/resource-assignment-periods\/plan/.test(entry.url)).length;
      const assignmentWrites = writes.filter((entry) => /\/p6\/resource-assignments/.test(entry.url)).length;
      const statedProjectOption = writes
        .filter((entry) => /\/resource-assignment-periods/.test(entry.url))
        .filter((entry) => Object.hasOwn(JSON.parse(entry.post || "{}"), "link_planned_and_at_completion"));
      const unintended = writes
        .map((entry) => entry.url)
        .filter((url) => !new RegExp(`^${baseUrl}/api/projects/[^/]+/(p6/schedule/settings|p6/resource-assignments|p6/resource-assignment-periods)|/open$`).test(url));
      assert(unintended.length === 0, `writes outside this walk's subjects: ${JSON.stringify(unintended)}`);
      assert(settingsWrites === 2, `expected one marking and one unmarking, saw ${settingsWrites}`);
      assert(planWrites === 2, `expected two typed buckets, saw ${planWrites}`);
      assert(assignmentWrites === 1, `expected the walk to create exactly one assignment, saw ${assignmentWrites}`);
      // The whole point of the row: not one bucket request on the walk carried the project's option,
      // including the two the panel submitted after the mark moved.
      assert(statedProjectOption.length === 0, `bucket requests that stated the project option: ${JSON.stringify(statedProjectOption.map((entry) => entry.post))}`);
      await capture(page, "07-clean-walk");
      return {
        settingsWrites,
        planWrites,
        assignmentWrites,
        bucketRequestsWithoutLinkKey: planWrites - statedProjectOption.length,
        writes: writes.length,
        apiFailures: apiFailures.map((entry) => `${entry.status} ${entry.url.split("/api/")[1] ?? entry.url}`),
      };
    });
  } catch (error) {
    exceptions.push(String(error?.stack ?? error));
    scenarios.push({
      id: "res007-d6-aborted",
      name: "the run reaches its teardown without throwing",
      status: "fail",
      at: new Date().toISOString(),
      error: String(error?.message ?? error),
    });
    process.exitCode = 1;
  } finally {
    if (witness) await witness.stop();
    writeReport();
    await chrome.stop();
  }

  const failed = scenarios.filter((entry) => entry.status !== "pass");
  if (failed.length) {
    log(`\n${scenarios.length - failed.length}/${scenarios.length} RES-007 D6 project-link scenarios passed, ${failed.length} failed: ${failed.map((entry) => `${entry.id}: ${entry.error ?? entry.status}`).join(" | ").slice(0, 900)}`);
  } else {
    log(`\nAll ${scenarios.length} RES-007 D6 project link scenarios passed`);
  }
}

await main();
