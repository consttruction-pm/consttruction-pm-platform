#!/usr/bin/env node
/**
 * Browser E2E for the V26 Project Details fields implemented by PRJ-002.
 *
 * Covers OBS responsible manager, web-site, leveling priority and project
 * checkout against the real local full-stack preview. Values are read back from
 * the project lifecycle API and the canonical schedule-settings API on the same
 * session, so persistence is proven by the server rather than by the DOM.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/project-details-v26.mjs
 *
 *   Boots its own full-stack preview through e2e/witness-boot.mjs (construction_pm.preview on a free
 *   port, its own temp database) and stops it as the first thing the finally does, because the CI
 *   witness job builds and serves nothing itself by design. Set CUBI_PREVIEW_URL to attach to a
 *   preview you already serve; then nothing is booted and nothing is stopped.
 */

import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, launchChrome, waitForHttp, artifactsDir, gitHead } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-14";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "project-details-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `project-details-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];
const cells = [];
let knownSchedule = null;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

function record(id, name, status, details = {}) {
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

async function reveal(page, selector) {
  const visible = await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) return null;
    element.scrollIntoView({ block: "center", inline: "nearest" });
    const rect = element.getBoundingClientRect();
    return { top: rect.top, bottom: rect.bottom, left: rect.left, right: rect.right, width: innerWidth, height: innerHeight };
  })()`);
  assert(visible, `${selector} is missing`);
  assert(
    visible.bottom > 0 && visible.top < visible.height && visible.right > 0 && visible.left < visible.width,
    `${selector} is outside the viewport ${JSON.stringify(visible)}`,
  );
  await sleep(300);
  return visible;
}

async function capture(page, name) {
  const file = `project-details-v26/${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

async function setLanguage(page, locale) {
  const changed = await page.evaluate(`(() => {
    const select = document.querySelector("[data-workspace-language]");
    if (!select) return false;
    if (select.value === ${JSON.stringify(locale)}) return true;
    select.value = ${JSON.stringify(locale)};
    select.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `language selector did not accept ${locale}`);
  await sleep(900);
}

async function loginAs(page, label, locale = "en") {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!hasPersonas) {
    const logoutStatus = await page.evaluate(
      `fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)`,
      { awaitPromise: true },
    );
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
  await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
  await page.click('[data-project-id="preview-rps-01"]');
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1400);
  await setLanguage(page, locale);
}

async function openProjectSettings(page) {
  const opened = await page.evaluate(`(() => {
    const buttons = [...document.querySelectorAll('[data-menu="project"]')];
    const button = buttons.find((item) => item.getClientRects().length > 0) ?? buttons[0];
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(opened, "Project menu button is missing");
  await page.waitForSelector(".cp-project-table", "project table");
  await sleep(600);
  const clicked = await page.evaluate(`(() => {
    const button = document.querySelector('#cp-details [data-project-settings]');
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "project settings button is missing");
  await page.waitForSelector("[data-project-settings-panel]", "project settings panel");
  await page.waitFor(
    `document.querySelector('[data-project-settings-form] [name="name"]')?.value.length > 0`,
    "project settings values",
    15000,
  );
  await sleep(500);
}

const panelState = `(() => {
  const panel = document.querySelector("[data-project-settings-panel]");
  if (!panel) return null;
  const levelingInput = panel.querySelector("[data-project-leveling-input]");
  const levelingStatus = panel.querySelector("[data-project-leveling-status]");
  const checkout = panel.querySelector("[data-project-checkout]");
  const rect = panel.getBoundingClientRect();
  return {
    obs: panel.querySelector('[data-project-obs-responsible-manager]')?.value ?? null,
    obsNode: panel.querySelector("[data-project-obs-node]")?.value ?? null,
    obsNodeLabel: panel.querySelector("[data-project-obs-node]")
      ?.closest(".cp-project-settings-field")?.querySelector("label")?.firstChild?.textContent?.trim() ?? null,
    website: panel.querySelector('[data-project-website]')?.value ?? null,
    name: panel.querySelector('[data-project-settings-form] [name="name"]')?.value ?? null,
    revision: panel.querySelector("[data-project-settings-revision]")?.textContent?.trim() ?? null,
    message: panel.querySelector("[data-project-settings-status]")?.textContent?.trim() ?? null,
    messageState: panel.querySelector("[data-project-settings-status]")?.dataset?.state ?? null,
    checkoutState: checkout?.dataset?.checkoutState ?? null,
    checkoutText: checkout?.querySelector("[data-project-checkout-state]")?.textContent?.trim() ?? null,
    checkoutOwner: checkout?.querySelector("[data-project-checkout-owner]")?.textContent?.trim() ?? null,
    checkoutButton: checkout?.querySelector("[data-project-checkout-toggle]")?.textContent?.trim() ?? null,
    leveling: levelingInput?.value ?? null,
    levelingDisabled: Boolean(levelingInput?.disabled),
    levelingStatus: levelingStatus?.textContent?.trim() ?? null,
    levelingState: levelingStatus?.dataset?.state ?? null,
    levelingVisible: Boolean(levelingInput && levelingInput.getClientRects().length),
    checkoutVisible: Boolean(checkout && checkout.getClientRects().length),
    direction: getComputedStyle(panel).direction,
    rect: { left: rect.left, top: rect.top, right: rect.right, bottom: rect.bottom },
    viewport: { width: innerWidth, height: innerHeight },
    levelingLabel: panel.querySelector("[data-project-leveling-priority] h3")?.textContent?.trim() ?? null,
    checkoutLabel: checkout?.querySelector("h3")?.textContent?.trim() ?? null,
    defaultActivityType: panel.querySelector("[data-project-default-activity-type]")?.value ?? null,
    defaultPercentComplete: panel.querySelector("[data-project-default-percent-complete]")?.value ?? null,
    defaultDurationType: panel.querySelector("[data-project-default-duration-type]")?.value ?? null,
    defaultCostAccount: panel.querySelector("[data-project-default-cost-account]")?.value ?? null,
    activityIdPrefix: panel.querySelector("[data-project-activity-id-prefix]")?.value ?? null,
    activityIdSuffix: panel.querySelector("[data-project-activity-id-suffix]")?.value ?? null,
    activityIdIncrement: panel.querySelector("[data-project-activity-id-increment]")?.value ?? null,
    incrementActivityId: Boolean(panel.querySelector("[data-project-increment-activity-id]")?.checked),
    defaultsLabel: panel.querySelector("[data-project-defaults] h3")?.textContent?.trim() ?? null,
    defaultsVisible: Boolean(panel.querySelector("[data-project-defaults]")?.getClientRects().length),
  };
})()`;

async function readPanel(page) {
  return page.evaluate(panelState);
}

async function readProject(page) {
  return page.evaluate(
    `fetch("/api/projects/${PROJECT}").then((response) => response.json()).then((body) => body.project)`,
    { awaitPromise: true },
  );
}

async function readSchedule(page) {
  return page.evaluate(
    `fetch("/api/projects/${PROJECT}/p6/schedule/settings").then((response) => response.json())`,
    { awaitPromise: true },
  );
}

async function waitLevelingLoaded(page, timeoutMs = 15000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    const state = await page.evaluate(`(() => {
      const input = document.querySelector("[data-project-leveling-input]");
      return input && !input.disabled ? input.value : null;
    })()`);
    if (state) return state;
    await sleep(200);
  }
  throw new Error("leveling priority did not load");
}

async function saveMetadata(page) {
  await page.click("[data-project-settings-save]");
  await page.waitFor(
    `(() => {
      const panel = document.querySelector("[data-project-settings-panel]");
      if (!panel) return true;
      const message = panel.querySelector("[data-project-settings-status]");
      return message?.dataset?.state === "success";
    })()`,
    "metadata save confirmation",
    20000,
  );
  await sleep(400);
}

async function directPatch(page, overrides = {}) {
  return page.evaluate(`(async () => {
    const current = await fetch("/api/projects/${PROJECT}").then((response) => response.json()).then((body) => body.project);
    const payload = {
      name: current.name,
      description: current.description ?? "",
      start_date: current.start_date ?? null,
      date_system: current.date_system ?? "gregorian",
      primary_calendar_id: current.primary_calendar_id ?? null,
      business_domain: current.business_domain ?? "",
      obs_responsible_manager: current.obs_responsible_manager ?? "",
      website_url: current.website_url ?? "",
      expected_revision: current.settings_revision ?? 0,
      ...${JSON.stringify(overrides)},
    };
    const response = await fetch("/api/projects/${PROJECT}", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  })()`, { awaitPromise: true });
}

async function main() {
  // CI sets no CUBI_PREVIEW_URL on purpose, so the preview has to come up here or this harness
  // witnesses nothing at all. When the variable is set, this stays the attach path it always was.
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
  });

  const report = {
    contract: "cubi-project-details-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    cells,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    cells.push({ viewport: "1366x768", locale: "en", direction: "ltr", role: "project_admin" });
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1366, height: 768, deviceScaleFactor: 1, mobile: false });
    await sleep(300);
    await loginAs(page, "Project administrator");
    await openProjectSettings(page);
    await waitLevelingLoaded(page);

    await scenario("01", "Project Details reads the stored OBS, web-site, checkout and leveling values", async () => {
      const api = await readProject(page);
      const schedule = await readSchedule(page);
      const state = await readPanel(page);
      assert(state, "settings panel state is missing");
      assert(state.obs === (api.obs_responsible_manager ?? ""), `OBS ${state.obs} vs API ${api.obs_responsible_manager}`);
      assert(state.website === (api.website_url ?? ""), `website ${state.website} vs API ${api.website_url}`);
      assert(state.checkoutState === (api.checkout_state ?? "checked_in"), `checkout ${state.checkoutState}`);
      assert(state.leveling === String(schedule.project_leveling_priority), `leveling ${state.leveling} vs API ${schedule.project_leveling_priority}`);
      assert(state.levelingVisible, "leveling priority control is not visible");
      assert(state.checkoutVisible, "checkout control is not visible");
      assert(state.rect.left >= 0 && state.rect.top >= 0, `panel outside viewport ${JSON.stringify(state.rect)}`);
      await capture(page, "01-project-details-initial");
      return { obs: state.obs, website: state.website, leveling: state.leveling };
    });

    await scenario("02", "Responsibility structure, OBS manager and web-site persist through the lifecycle API", async () => {
      // The enterprise hierarchy is tenant-wide and must exist before a project
      // can reference it, so create the node through its own API first.
      const obsNode = await page.evaluate(
        `fetch("/api/projects/${PROJECT}/p6/obs-nodes", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ obs_id: "OBS-CIVIL", code: "CIVIL", name: "Civil works", sequence_number: 1 }),
        }).then(async (response) => ({ status: response.status, body: await response.json() }))`,
        { awaitPromise: true },
      );
      assert(obsNode.status === 200, `responsibility structure node create ${obsNode.status}`);
      // The hierarchy is read when Project Details opens; reopen the panel the
      // way a user does after creating a node in the enterprise window.
      await page.evaluate(`(() => {
        document.querySelector("[data-project-settings-close]")?.click();
        return true;
      })()`);
      await page.waitFor(
        `!document.querySelector("[data-project-settings-panel]")`,
        "settings panel closed before selecting the responsibility structure",
      );
      await openProjectSettings(page);
      await page.waitFor(
        `Array.from(document.querySelectorAll("[data-project-obs-node] option")).some((option) => option.value === "OBS-CIVIL")`,
        "responsibility structure option loads from the enterprise hierarchy",
      );
      await page.setSelect("[data-project-obs-node]", "OBS-CIVIL");
      await page.setInput('[data-project-settings-form] [name="obs_responsible_manager"]', "Dana Whitfield");
      await page.setInput('[data-project-settings-form] [name="website_url"]', "https://example.com/riverside");
      await saveMetadata(page);
      const api = await readProject(page);
      assert(api.obs_id === "OBS-CIVIL", `API responsibility structure ${api.obs_id}`);
      assert(api.obs_responsible_manager === "Dana Whitfield", `API OBS ${api.obs_responsible_manager}`);
      assert(api.website_url === "https://example.com/riverside", `API website ${api.website_url}`);
      assert(api.settings_revision >= 1, `metadata revision ${api.settings_revision}`);

      await page.navigate(`${baseUrl}/app?view=live`, "form", "workspace reload");
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after reload");
      await sleep(1200);
      await setLanguage(page, "en");
      await openProjectSettings(page);
      await waitLevelingLoaded(page);
      const state = await readPanel(page);
      assert(state.obsNode === "OBS-CIVIL", `reloaded responsibility structure ${state.obsNode}`);
      assert(state.obs === "Dana Whitfield", `reloaded OBS ${state.obs}`);
      assert(state.website === "https://example.com/riverside", `reloaded website ${state.website}`);
      await reveal(page, "[data-project-obs-node]");
      await capture(page, "02-project-details-persisted");
      return { revision: api.settings_revision, obsId: api.obs_id };
    });

    await scenario("02b", "Defaults tab values persist and prefill a new activity", async () => {
      // The default cost account must come from the project's stored
      // hierarchy, so create the account through its own API first.
      const costAccount = await page.evaluate(
        `fetch("/api/projects/${PROJECT}/p6/cost-accounts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ account_id: "CA-CIVIL", name: "Civil works" }),
        }).then(async (response) => ({ status: response.status, body: await response.json() }))`,
        { awaitPromise: true },
      );
      assert(costAccount.status === 200, `cost account create ${costAccount.status}`);
      // The hierarchy is read when Project Details opens; reopen the panel the
      // way a user does after creating an account elsewhere.
      await page.evaluate(`(() => {
        document.querySelector("[data-project-settings-close]")?.click();
        return true;
      })()`);
      await page.waitFor(
        `!document.querySelector("[data-project-settings-panel]")`,
        "settings panel closed before reopening",
      );
      await openProjectSettings(page);
      await page.waitFor(
        `Array.from(document.querySelectorAll("[data-project-default-cost-account] option")).some((option) => option.value === "CA-CIVIL")`,
        "default cost account option loads from the stored hierarchy",
      );
      await page.setSelect('[data-project-default-cost-account]', "CA-CIVIL");
      await page.setSelect('[data-project-default-activity-type]', "Level of Effort");
      await page.setSelect('[data-project-default-percent-complete]', "PHYSICAL");
      await page.setSelect('[data-project-default-duration-type]', "Fixed Units/Time");
      await page.setInput('[data-project-activity-id-prefix]', "AH-");
      await page.setInput('[data-project-activity-id-suffix]', "-B");
      await page.setInput('[data-project-activity-id-increment]', "20");
      await page.evaluate(`(() => {
        const input = document.querySelector("[data-project-increment-activity-id]");
        if (input && !input.checked) input.click();
      })()`);
      await saveMetadata(page);
      const api = await readProject(page);
      assert(api.default_activity_type === "Level of Effort", `API activity type ${api.default_activity_type}`);
      assert(api.default_percent_complete_type === "PHYSICAL", `API percent type ${api.default_percent_complete_type}`);
      assert(api.default_duration_type === "Fixed Units/Time", `API duration type ${api.default_duration_type}`);
      assert(api.default_cost_account_id === "CA-CIVIL", `API cost account ${api.default_cost_account_id}`);
      assert(api.activity_id_prefix === "AH-", `API prefix ${api.activity_id_prefix}`);
      assert(api.activity_id_suffix === "-B", `API suffix ${api.activity_id_suffix}`);
      assert(api.activity_id_increment === 20, `API increment ${api.activity_id_increment}`);
      assert(api.increment_activity_id === true, `API increment flag ${api.increment_activity_id}`);

      await page.navigate(`${baseUrl}/app?view=live`, "form", "workspace reload for defaults");
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after defaults reload");
      await sleep(1200);
      await setLanguage(page, "en");
      await openProjectSettings(page);
      await waitLevelingLoaded(page);
      const state = await readPanel(page);
      assert(state.defaultActivityType === "Level of Effort", `reloaded activity type ${state.defaultActivityType}`);
      assert(state.defaultPercentComplete === "PHYSICAL", `reloaded percent type ${state.defaultPercentComplete}`);
      assert(state.defaultDurationType === "Fixed Units/Time", `reloaded duration type ${state.defaultDurationType}`);
      assert(state.defaultCostAccount === "CA-CIVIL", `reloaded cost account ${state.defaultCostAccount}`);
      assert(state.activityIdPrefix === "AH-", `reloaded prefix ${state.activityIdPrefix}`);
      assert(state.activityIdSuffix === "-B", `reloaded suffix ${state.activityIdSuffix}`);
      assert(state.activityIdIncrement === "20", `reloaded increment ${state.activityIdIncrement}`);
      assert(state.incrementActivityId, "reloaded increment flag is off");
      const defaultsTab = await page.evaluate(`(() => {
        const panel = document.querySelector('[data-project-detail-panel="defaults"]');
        return { text: panel?.textContent?.replace(/\\s+/g, " ").trim() ?? "" };
      })()`);
      assert(/Level of Effort/.test(defaultsTab.text), `Defaults tab activity type ${defaultsTab.text}`);
      assert(/Physical/.test(defaultsTab.text), `Defaults tab percent type ${defaultsTab.text}`);
      assert(/Fixed Units\/Time/.test(defaultsTab.text), `Defaults tab duration type ${defaultsTab.text}`);
      assert(/CA-CIVIL/.test(defaultsTab.text), `Defaults tab cost account ${defaultsTab.text}`);
      assert(/AH-/.test(defaultsTab.text) && /-B/.test(defaultsTab.text), `Defaults tab affixes ${defaultsTab.text}`);
      assert(/ID increment20/.test(defaultsTab.text), `Defaults tab increment ${defaultsTab.text}`);
      await reveal(page, "[data-project-defaults]");
      await capture(page, "02b-project-defaults-persisted");

      // The real create form is the consumer of these defaults, not a copy.
      await page.evaluate(`(() => {
        const drawer = document.querySelector("[data-tools-drawer]");
        if (drawer && drawer.hidden) document.querySelector('[data-rail-action="tools"]')?.click();
      })()`);
      await page.waitFor(`!document.querySelector("[data-tools-drawer]")?.hidden`, "tools drawer opens");
      const form = await page.evaluate(`(() => {
        const form = document.querySelector("[data-tools-drawer] [data-activity-create-form]");
        if (!form) return null;
        return {
          activityId: form.querySelector('[name="activity_id"]')?.value ?? "",
          activityType: form.querySelector('[name="activity_type"]')?.value ?? "",
          percentCompleteType: form.querySelector('[name="percent_complete_type"]')?.value ?? "",
          durationType: form.querySelector('[name="duration_type"]')?.value ?? "",
          costAccountId: form.querySelector('[name="cost_account_id"]')?.value ?? "",
          costAccountName: form.querySelector('[name="cost_account_id"] option:checked')?.textContent ?? "",
          hint: form.querySelector("[data-activity-id-suggestion]")?.textContent?.trim() ?? "",
          wbsId: form.querySelector('[name="wbs_id"]')?.value ?? "",
        };
      })()`);
      assert(form, "activity create form is missing");
      assert(form.activityType === "Level of Effort", `form activity type ${form.activityType}`);
      assert(form.percentCompleteType === "PHYSICAL", `form percent type ${form.percentCompleteType}`);
      assert(form.durationType === "Fixed Units/Time", `form duration type ${form.durationType}`);
      assert(form.costAccountId === "CA-CIVIL", `form cost account ${form.costAccountId}`);
      assert(/Civil works/.test(form.costAccountName), `form cost account label ${form.costAccountName}`);
      assert(/^AH-.+-B$/.test(form.activityId), `suggested activity ID ${form.activityId}`);
      assert(form.hint.length > 0, "activity ID suggestion hint is missing");

      await page.setInput('[data-tools-drawer] [data-activity-create-form] [name="name"]', "Defaults applied activity");
      await page.click('[data-tools-drawer] [data-activity-create-form] button[type="submit"]');
      await page.waitFor(
        `document.querySelector('[data-tools-drawer] [data-activity-create-form] [name="name"]')?.value === ""`,
        "activity create form reset",
        20000,
      );
      // The authoritative check is the stored row, read back through the list.
      const activities = await page.evaluate(
        `fetch("/api/projects/${PROJECT}/p6/activities").then((response) => response.json()).then((body) => body.activities)`,
        { awaitPromise: true },
      );
      const stored = activities.find((item) => item.activity.activity_id === form.activityId);
      assert(stored, `created activity ${form.activityId} is missing`);
      assert(stored.activity.activity_type === "Level of Effort", `stored activity type ${stored.activity.activity_type}`);
      assert(stored.activity.percent_complete_type === "PHYSICAL", `stored percent type ${stored.activity.percent_complete_type}`);
      assert(stored.activity.duration_type === "Fixed Units/Time", `stored duration type ${stored.activity.duration_type}`);
      assert(stored.activity.cost_account_id === "CA-CIVIL", `stored cost account ${stored.activity.cost_account_id}`);
      await page.evaluate(`document.querySelector("[data-tools-close]")?.click()`);

      // The server-written application history lists exactly what the
      // defaults contributed to this new activity, and only after a read.
      await page.evaluate(`(() => {
        document.querySelector("[data-project-settings-close]")?.click();
        return true;
      })()`);
      await page.waitFor(
        `!document.querySelector("[data-project-settings-panel]")`,
        "settings panel closed before reading the defaults history",
      );
      await openProjectSettings(page);
      await page.waitFor(
        `Array.from(document.querySelectorAll("[data-project-defaults-history-row]")).some((row) => (row.textContent || "").includes(${JSON.stringify(form.activityId)}))`,
        "defaults application history lists the new activity",
      );
      const defaultsHistory = await page.evaluate(`(() => {
        const rows = Array.from(document.querySelectorAll("[data-project-defaults-history-row]"));
        const row = rows.find((item) => (item.textContent || "").includes(${JSON.stringify(form.activityId)}));
        return {
          rows: rows.length,
          emptyHidden: Boolean(document.querySelector("[data-project-defaults-history-empty]")?.hidden),
          row: row?.textContent?.trim() ?? "",
        };
      })()`);
      assert(defaultsHistory.emptyHidden, "defaults history empty message stays visible");
      assert(/Level of Effort/.test(defaultsHistory.row), `history activity type ${defaultsHistory.row}`);
      assert(/PHYSICAL/.test(defaultsHistory.row), `history percent type ${defaultsHistory.row}`);
      assert(/Fixed Units\/Time/.test(defaultsHistory.row), `history duration type ${defaultsHistory.row}`);
      assert(/CA-CIVIL/.test(defaultsHistory.row), `history cost account ${defaultsHistory.row}`);
      await capture(page, "02b-defaults-application-history");
      await capture(page, "02b-activity-created-from-defaults");
      return {
        activityId: form.activityId,
        activityType: stored.activity.activity_type,
        percentCompleteType: stored.activity.percent_complete_type,
        durationType: stored.activity.duration_type,
        costAccountId: stored.activity.cost_account_id,
      };
    });

    await scenario("03", "leveling priority saves through the canonical schedule-settings contract", async () => {
      const before = await readSchedule(page);
      await page.setInput("[data-project-leveling-input]", "42");
      await page.click("[data-project-leveling-save]");
      await page.waitFor(
        `document.querySelector("[data-project-leveling-status]")?.dataset.state === "success"`,
        "leveling save confirmation",
        15000,
      );
      const after = await readSchedule(page);
      knownSchedule = after;
      assert(after.project_leveling_priority === 42, `API leveling ${after.project_leveling_priority}`);
      assert(after.record_revision === before.record_revision + 1, `settings revision ${after.record_revision} from ${before.record_revision}`);
      const state = await readPanel(page);
      assert(state.leveling === "42", `panel leveling ${state.leveling}`);
      assert(/Leveling priority saved/.test(state.levelingStatus), `leveling status ${state.levelingStatus}`);

      await page.navigate(`${baseUrl}/app?view=live`, "form", "workspace reload for leveling");
      await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows after leveling reload");
      await sleep(1200);
      await setLanguage(page, "en");
      await openProjectSettings(page);
      await waitLevelingLoaded(page);
      const reloaded = await readPanel(page);
      assert(reloaded.leveling === "42", `reloaded leveling ${reloaded.leveling}`);
      await reveal(page, "[data-project-leveling-priority]");
      await capture(page, "03-leveling-priority-persisted");
      return { recordRevision: after.record_revision, priority: after.project_leveling_priority };
    });

    await scenario("04", "project checkout is an exclusive stored lease with check-in", async () => {
      await page.click("[data-project-checkout-toggle]");
      await page.waitFor(
        `document.querySelector("[data-project-checkout]")?.dataset?.checkoutState === "checked_out"`,
        "checkout state",
        15000,
      );
      let api = await readProject(page);
      assert(api.checkout_state === "checked_out", `API checkout ${api.checkout_state}`);
      assert(api.checked_out_by === "preview-admin", `API checkout owner ${api.checked_out_by}`);
      assert(Boolean(api.checked_out_at), "API checkout timestamp is missing");
      let state = await readPanel(page);
      assert(state.checkoutButton === "Check in", `checkout button ${state.checkoutButton}`);
      assert(/preview-admin/.test(state.checkoutOwner), `checkout owner text ${state.checkoutOwner}`);
      await reveal(page, "[data-project-checkout]");
      await capture(page, "04-project-checked-out");

      await page.click("[data-project-checkout-toggle]");
      await page.waitFor(
        `document.querySelector("[data-project-checkout]")?.dataset?.checkoutState === "checked_in"`,
        "check-in state",
        15000,
      );
      api = await readProject(page);
      state = await readPanel(page);
      assert(api.checkout_state === "checked_in", `API check-in ${api.checkout_state}`);
      assert(api.checked_out_by === "", `API owner after check-in ${api.checked_out_by}`);
      assert(state.checkoutButton === "Check out", `checkout button after check-in ${state.checkoutButton}`);
      await reveal(page, "[data-project-checkout]");
      await capture(page, "04-project-checked-in");
      return { owner: "preview-admin", revision: api.settings_revision };
    });

    await scenario("04b", "canonical schedule-settings writes honour the exclusive checkout lease", async () => {
      const project = await readProject(page);
      const checkedOut = await page.evaluate(`fetch("/api/projects/${PROJECT}/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ checked_out: true, expected_revision: ${project.settings_revision} }),
      }).then(async (response) => ({ status: response.status, body: await response.json().catch(() => null) }))`, { awaitPromise: true });
      assert(checkedOut.status === 200, `checkout ${checkedOut.status}`);
      assert(checkedOut.body?.project?.checkout_state === "checked_out", "checkout did not persist");

      const before = await readSchedule(page);
      const ownerWrite = await page.evaluate(`(async () => {
        const settings = ${JSON.stringify(before)};
        const response = await fetch("/api/projects/${PROJECT}/p6/schedule/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contract_version: "p6-project-schedule-settings-api.v1",
            expected_record_revision: settings.record_revision,
            mode: settings.mode,
            project_calendar_id: settings.project_calendar.calendar_id,
            project_calendar_version: settings.project_calendar.calendar_version,
            project_calendar_system: settings.project_calendar.system,
            project_start: settings.project_start,
            project_finish: settings.project_finish,
            schedule_options: settings.schedule_options,
            project_leveling_priority: 44,
          }),
        });
        return { status: response.status, body: await response.json().catch(() => null) };
      })()`, { awaitPromise: true });
      assert(ownerWrite.status === 200, `owner schedule write ${ownerWrite.status}`);
      const ownerRead = await readSchedule(page);
      assert(ownerRead.project_leveling_priority === 44, `owner priority ${ownerRead.project_leveling_priority}`);

      await loginAs(page, "Planner");
      const blocked = await page.evaluate(`(async () => {
        const settings = ${JSON.stringify(ownerRead)};
        const response = await fetch("/api/projects/${PROJECT}/p6/schedule/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contract_version: "p6-project-schedule-settings-api.v1",
            expected_record_revision: settings.record_revision,
            mode: settings.mode,
            project_calendar_id: settings.project_calendar.calendar_id,
            project_calendar_version: settings.project_calendar.calendar_version,
            project_calendar_system: settings.project_calendar.system,
            project_start: settings.project_start,
            project_finish: settings.project_finish,
            schedule_options: settings.schedule_options,
            project_leveling_priority: 45,
          }),
        });
        return { status: response.status, body: await response.json().catch(() => null) };
      })()`, { awaitPromise: true });
      assert(blocked.status === 409, `blocked schedule write ${blocked.status}`);
      assert(blocked.body?.code === "PROJECT_CHECKED_OUT_BY_OTHER", `blocked code ${JSON.stringify(blocked.body)}`);
      const afterBlocked = await readSchedule(page);
      assert(afterBlocked.project_leveling_priority === 44, `blocked write changed priority to ${afterBlocked.project_leveling_priority}`);
      assert(afterBlocked.record_revision === ownerRead.record_revision, "blocked write advanced the settings revision");

      await loginAs(page, "Project administrator");
      const latest = await readProject(page);
      const checkedIn = await page.evaluate(`fetch("/api/projects/${PROJECT}/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ checked_out: false, expected_revision: ${latest.settings_revision} }),
      }).then(async (response) => ({ status: response.status, body: await response.json().catch(() => null) }))`, { awaitPromise: true });
      assert(checkedIn.status === 200, `check-in ${checkedIn.status}`);
      assert(checkedIn.body?.project?.checkout_state === "checked_in", "check-in did not persist");
      knownSchedule = await readSchedule(page);
      await openProjectSettings(page);
      await waitLevelingLoaded(page);
      await reveal(page, "[data-project-leveling-priority]");
      await capture(page, "04b-schedule-settings-checkout-lease");
      return { priority: knownSchedule.project_leveling_priority, blockedStatus: blocked.status, blockedCode: blocked.body.code };
    });

    await scenario("05", "a stale Project Details save is rejected and reloads the latest values", async () => {
      const current = await readProject(page);
      const bumped = await directPatch(page, { website_url: "https://example.com/direct-write" });
      assert(bumped.status === 200, `direct patch status ${bumped.status}`);
      assert(bumped.body.project.settings_revision === current.settings_revision + 1, "direct patch did not bump the revision");

      await page.setInput('[data-project-settings-form] [name="website_url"]', "https://example.com/stale-write");
      await page.click("[data-project-settings-save]");
      await page.waitFor(
        `document.querySelector("[data-project-settings-status]")?.dataset.state === "conflict"`,
        "stale save conflict",
        15000,
      );
      let state = await readPanel(page);
      assert(/changed in another session/.test(state.message), `conflict message ${state.message}`);
      const stored = await readProject(page);
      assert(stored.website_url === "https://example.com/direct-write", `stored website ${stored.website_url}`);

      await page.click("[data-project-settings-reload]");
      await page.waitFor(
        `document.querySelector('[data-project-settings-form] [name="website_url"]')?.value === "https://example.com/direct-write"`,
        "reloaded latest values",
        15000,
      );
      state = await readPanel(page);
      assert(state.website === "https://example.com/direct-write", `reloaded website ${state.website}`);
      assert(state.messageState === "info" || !state.message, `message after reload ${state.messageState}`);
      await capture(page, "05-project-details-conflict");
      return { staleWebsite: "https://example.com/stale-write", stored: stored.website_url };
    });

    await scenario("06", "a viewer reads Project Details but the server rejects every write", async () => {
      cells.push({ viewport: "1366x768", locale: "en", direction: "ltr", role: "viewer" });
      await loginAs(page, "Viewer");
      await openProjectSettings(page);
      await sleep(1200);
      let state = await readPanel(page);
      assert(state.obs === "Dana Whitfield", `viewer OBS ${state.obs}`);
      assert(state.obsNode === "OBS-CIVIL", `viewer responsibility structure ${state.obsNode}`);
      /* #2303 lets every entitled profile READ the schedule settings (get_settings minimum PROJECT_READ), so
         the viewer sees the stored leveling priority instead of a disabled control; the write half must still
         be refused by the server and surfaced with the permission message. */
      assert(state.leveling === String(knownSchedule?.project_leveling_priority ?? 42), `viewer leveling priority reads ${state.leveling}`);
      await page.setInput("[data-project-leveling-input]", "55");
      await page.click("[data-project-leveling-save]");
      await page.waitFor(
        `document.querySelector("[data-project-leveling-status]")?.dataset.state === "error"`,
        "viewer leveling rejection",
        15000,
      );
      state = await readPanel(page);
      assert(/permission/.test(state.levelingStatus), `viewer leveling reason ${state.levelingStatus}`);

      await page.setInput('[data-project-settings-form] [name="obs_responsible_manager"]', "Viewer attempt");
      await page.click("[data-project-settings-save]");
      await page.waitFor(
        `document.querySelector("[data-project-settings-status]")?.dataset.state === "error"`,
        "viewer metadata rejection",
        15000,
      );
      state = await readPanel(page);
      assert(/permission/.test(state.message), `viewer metadata message ${state.message}`);
      const obsRetry = await readProject(page);
      assert(obsRetry.obs_responsible_manager === "Dana Whitfield", `viewer changed OBS to ${obsRetry.obs_responsible_manager}`);

      const deniedPatch = await directPatch(page, { obs_responsible_manager: "Direct viewer attempt" });
      assert(deniedPatch.status === 403, `direct viewer PATCH ${deniedPatch.status}`);
      const deniedCheckout = await page.evaluate(
        `fetch("/api/projects/${PROJECT}/checkout", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ checked_out: true, expected_revision: 0 }) }).then(async (response) => ({ status: response.status, body: await response.json().catch(() => null) }))`,
        { awaitPromise: true },
      );
      assert(deniedCheckout.status === 403, `direct viewer checkout ${deniedCheckout.status}`);

      assert(knownSchedule, "known schedule settings were not captured");
      const deniedLeveling = await page.evaluate(`(async () => {
        const settings = ${JSON.stringify(knownSchedule)};
        const response = await fetch("/api/projects/${PROJECT}/p6/schedule/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contract_version: "p6-project-schedule-settings-api.v1",
            expected_record_revision: settings.record_revision,
            mode: settings.mode,
            project_calendar_id: settings.project_calendar.calendar_id,
            project_calendar_version: settings.project_calendar.calendar_version,
            project_calendar_system: settings.project_calendar.system,
            project_start: settings.project_start,
            project_finish: settings.project_finish,
            schedule_options: settings.schedule_options,
            project_leveling_priority: 77,
          }),
        });
        return { status: response.status, body: await response.json().catch(() => null) };
      })()`, { awaitPromise: true });
      assert(deniedLeveling.status === 403, `direct viewer leveling ${deniedLeveling.status}`);
      const settings = await page.evaluate(
        `fetch("/api/projects/${PROJECT}").then((response) => response.json()).then((body) => body.project)`,
        { awaitPromise: true },
      );
      assert(settings.settings_revision === obsRetry.settings_revision, "viewer changed the project revision");
      await capture(page, "06-project-details-viewer");
      return { directPatch: deniedPatch.status, checkout: deniedCheckout.status, leveling: deniedLeveling.status };
    });

    await scenario("07", "the new fields fit the Persian 1280x720 layout in RTL", async () => {
      cells.push({ viewport: "1280x720", locale: "fa", direction: "rtl", role: "project_admin" });
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await sleep(300);
      await loginAs(page, "Project administrator", "fa");
      await openProjectSettings(page);
      await waitLevelingLoaded(page);
      const state = await readPanel(page);
      assert(state.direction === "rtl", `panel direction ${state.direction}`);
      assert(state.obs === "Dana Whitfield", `fa OBS ${state.obs}`);
      assert(state.obsNode === "OBS-CIVIL", `fa responsibility structure ${state.obsNode}`);
      assert(state.obsNodeLabel === "ساختار مسئولیت", `fa responsibility structure label ${state.obsNodeLabel}`);
      assert(state.website === "https://example.com/direct-write", `fa website ${state.website}`);
      assert(state.leveling === "44", `fa leveling ${state.leveling}`);
      assert(state.defaultsLabel === "پیش‌فرض‌ها", `fa defaults label ${state.defaultsLabel}`);
      assert(state.defaultActivityType === "Level of Effort", `fa default activity type ${state.defaultActivityType}`);
      assert(state.defaultsVisible, "defaults section is not visible in the Persian layout");
      assert(state.checkoutLabel === "قفل ویرایش پروژه", `fa checkout label ${state.checkoutLabel}`);
      assert(state.levelingLabel === "اولویت تسطیح", `fa leveling label ${state.levelingLabel}`);
      assert(state.levelingVisible && state.checkoutVisible, "new controls are not visible in the Persian layout");
      assert(state.rect.right <= state.viewport.width && state.rect.bottom <= state.viewport.height, `panel outside viewport ${JSON.stringify(state)}`);
      await reveal(page, "[data-project-leveling-priority]");
      await capture(page, "07-project-details-fa-1280");
      await reveal(page, "[data-project-checkout]");
      await capture(page, "07-project-details-fa-checkout");
      return { locale: "fa", obs: state.obs, leveling: state.leveling };
    });

    assert(exceptions.length === 0, `exceptions: ${exceptions.join(" | ")}`);
    assert(consoleErrors.length === 0, `console errors: ${consoleErrors.join(" | ")}`);
    assert(apiFailures.length === 0, `API failures: ${JSON.stringify(apiFailures)}`);
  } finally {
    if (witness) await witness.stop();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "report.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "report.json"), JSON.stringify(report, null, 2));
    chrome.stop();
  }

  log(`\nProject details E2E: ${scenarios.length}/${scenarios.length} scenarios passed`);
  log(`Screenshots: ${screenshots.join(", ")}`);
}

main().catch((error) => {
  process.stderr.write(`${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
