#!/usr/bin/env node
/**
 * Browser E2E for the Version 26 project administration window.
 *
 * It drives the real local full-stack preview on project preview-rps-01 with
 * headless Chrome through the DevTools protocol. Preferences, dictionary
 * entries, the permission matrix and financial periods are read from and
 * written to the real administration HTTP routes and the SQLite preview
 * repository; no page fixture is injected and no API response is mocked.
 *
 * Scenarios cover the default preference record and the derived matrix,
 * revision-guarded preference save with a stale 409, dictionary create with a
 * duplicate 409 and idempotent replay, revision-guarded edit with server-side
 * filters, delete with a 404 read, financial-period create against the shared
 * p6 register, viewer read-only authorization with direct 403 responses,
 * the immutable audit history, and the 1280x720 Persian right-to-left layout.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/administration-v26.mjs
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
/* The authorization matrix is rendered from Permission in
   src/construction_pm/application/authorization.py:12-35, which is the server's canonical grant
   list. The suite pinned 14 rows on 2026-11-13 (d6549e8); the form.*, knowledge.* and assistant
   grants that arrived since then made the count assertion measure the snapshot date instead of the
   product. Asserting the ids rather than only the count means a future grant fails here by name. */
const CANONICAL_PERMISSIONS = [
  "project.read", "project.write", "project.schedule", "project.admin",
  "form.read", "form.create", "form.design", "form.fill", "form.submit", "form.review",
  "form.approve", "form.publish", "form.export", "form.library.admin",
  "knowledge.read", "knowledge.contribute", "knowledge.review", "knowledge.publish",
  "assistant.action",
];
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-12";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "administration-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `administration-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const categoryEntry = `E2E-CAT-${stamp}`;
const idempotentEntry = `E2E-IDEM-${stamp}`;
const periodId = `E2E-PERIOD-${stamp}`;
const idempotencyKey = `e2e-admin-${stamp}`;

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];
const tabSettle = [];
const windowSettle = [];
const saveNotice = [];
let lastPersona = "none";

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

const pageState = `(() => {
  const page = document.querySelector("[data-administration-page]");
  const text = (node) => (node?.textContent ?? "").trim();
  const form = page?.querySelector("[data-admin-preferences-form]");
  const dictForm = page?.querySelector("[data-admin-dict-form]");
  const periodForm = page?.querySelector("[data-admin-period-form]");
  return {
    activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    direction: document.querySelector(".cp-workspace")?.getAttribute("dir") ?? null,
    heading: text(page?.querySelector(":scope > .cp-register-toolbar strong")),
    tabs: [...page?.querySelectorAll("[data-admin-tab]") ?? []].map((tab) => ({
      key: tab.dataset.adminTab,
      selected: tab.getAttribute("aria-selected"),
      label: text(tab),
    })),
    activeTab: page?.querySelector("[data-admin-body]")?.dataset.adminActiveTab ?? null,
    preferences: form ? {
      currency: form.querySelector('input[name="admin-currency"]')?.value ?? null,
      unit: form.querySelector('input[name="admin-unit"]')?.value ?? null,
      dateDisplay: form.querySelector('select[name="admin-date-display"]')?.value ?? null,
      decimals: form.querySelector('select[name="admin-decimals"]')?.value ?? null,
      fiscalMonth: form.querySelector('select[name="admin-fiscal-month"]')?.value ?? null,
      meta: text(form.querySelector("[data-admin-preferences-meta]")),
      disabled: Boolean(form.querySelector('input[name="admin-currency"]')?.disabled),
      save: Boolean(form.querySelector('button[type="submit"]')),
    } : null,
    dictionary: dictForm ? {
      code: dictForm.querySelector('select[name="admin-dict-code"]')?.value ?? null,
      entry: dictForm.querySelector('input[name="admin-dict-entry"]')?.value ?? null,
      label: dictForm.querySelector('input[name="admin-dict-label"]')?.value ?? null,
      sequence: dictForm.querySelector('input[name="admin-dict-sequence"]')?.value ?? null,
      entries: [...page.querySelectorAll("[data-admin-dict-row]")].map((row) => ({
        code: row.dataset.code,
        entry: row.dataset.entry,
        text: text(row),
      })),
      editable: [...page.querySelectorAll("[data-admin-dict-edit]")].map((button) => button.dataset.adminDictEdit),
      filter: page.querySelector('select[name="admin-dictionary-filter"]')?.value ?? null,
      search: page.querySelector('input[name="admin-dict-search"]')?.value ?? null,
    } : null,
    matrix: page?.querySelector("[data-admin-matrix]") ? {
      permissions: [...page.querySelectorAll("[data-admin-permission]")].map((row) => row.dataset.adminPermission),
      roles: [...page.querySelectorAll("[data-admin-matrix] thead th")].slice(1).map((cell) => text(cell)),
      adminProjectWrite: text(page.querySelector('[data-admin-permission="project.write"] [data-admin-grant="project_admin"]')),
      viewerProjectWrite: text(page.querySelector('[data-admin-permission="project.write"] [data-admin-grant="viewer"]')),
    } : null,
    periods: periodForm ? {
      rows: [...page.querySelectorAll("[data-admin-period-row]")].map((row) => ({
        id: row.dataset.periodId,
        text: text(row),
      })),
      save: Boolean(periodForm.querySelector('button[type="submit"]')),
      formDisabled: Boolean(periodForm.querySelector('input[name="admin-period-id"]')?.disabled),
    } : null,
    notice: page?.querySelector("[data-admin-notice]")
      ? { kind: page.querySelector("[data-admin-notice]").dataset.state, text: text(page.querySelector("[data-admin-notice]")) }
      : null,
    bodyText: text(page),
  };
})()`;

async function capture(page, name) {
  const file = `administration-v26/${name}.png`;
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

async function openAdministration(page) {
  await openMenu(page, "administration", "[data-administration-page] .cp-register-toolbar", "administration panel");
  // Measured, not assumed: a probe leg on the served Viewer found the panel node and its toolbar
  // present, `/preferences`, `/permission-matrix`, `/dictionaries` and `/history` all answering 200,
  // and still zero `[data-admin-tab]` children for eleven seconds before the nineteen buttons
  // appeared. The window paints its tab strip after its reads, so waiting for it on preview-e2e.mjs
  // :5291's default 20000 ms was a race, and that race is what this harness's red leg called
  // WAIT_TIMEOUT. The budget is stated here and every settle is timed into the artifact, so the next
  // slow leg produces a number to book rather than a timeout to argue about.
  const startedAt = Date.now();
  await page.waitFor(
    `(() => {
      const page = document.querySelector("[data-administration-page]");
      return Boolean(page) && Boolean(page.querySelector("[data-admin-tab]"));
    })()`,
    "administration tabs settled",
    60000,
  );
  tabSettle.push({ persona: lastPersona, ms: Date.now() - startedAt });
  log(`Tab strip settled for ${lastPersona} in ${Date.now() - startedAt} ms`);
  await sleep(400);
}

async function openTab(page, tab) {
  await page.click(`[data-admin-tab="${tab}"]`);
  await page.waitFor(
    `document.querySelector("[data-administration-page] [data-admin-body]")?.dataset.adminActiveTab === ${JSON.stringify(tab)}`,
    `administration ${tab} tab`,
  );
  await sleep(300);
}

/* Every DOM read of this window goes through the settle below, because the product itself says the
   window can be blank: the shell rebuilds the administration host on every workspace render, and
   workspace-administration.ts:7495-7499 records that "for the length of that read the document holds no
   [data-admin-body] at all", the loading branch at :7501-7503 painting a toolbar and a status line only.
   Saving the preferences row queues exactly such a render - main.ts:8399's onPreferencesSaved drops the
   shell's cached reads and re-issues them, and when they land the window remounts. That is how scenario 02
   came to read "saved facts null" two seconds after its own save notice on the leg that measured a 13667 ms
   first paint: the notice was real, the row was stored, and the form was simply not painted yet. So the
   read waits for the window's loaded state (strip plus body, which only the loaded branch paints), and every
   read that had to wait is timed into the artifact as windowSettle. */
async function readState(page, stage) {
  const startedAt = Date.now();
  await page.waitFor(
    `(() => {
      const page = document.querySelector("[data-administration-page]");
      return Boolean(page?.querySelector("[data-admin-tab]")) &&
        Boolean(page?.querySelector("[data-admin-body]"));
    })()`,
    `administration window painted for ${stage}`,
    60000,
  );
  const ms = Date.now() - startedAt;
  if (ms > 100) {
    windowSettle.push({ stage, ms });
    log(`Window repaint settled before ${stage} in ${ms} ms`);
  }
  return page.evaluate(pageState);
}

function adminUrl(suffix = "") {
  return `/api/projects/${PROJECT}/administration${suffix}`;
}

function periodsUrl() {
  return `/api/projects/${PROJECT}/p6/financial-periods`;
}

async function api(page, method, path, body, headers = {}) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json", ...${JSON.stringify(headers)} },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json() };
  })()`, { awaitPromise: true });
}

async function loginAs(page, label) {
  lastPersona = label;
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
  await page.waitForSelector('[data-project-id="preview-rps-01"]', "project selection");
  await page.click('[data-project-id="preview-rps-01"]');
  await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
  await sleep(1200);
  await setLanguage(page, "en");
}

async function submitPreferences(page, values) {
  // Arming a MutationObserver before the submit is what makes this wait answerable at all. The shell's
  // onPreferencesSaved (apps/web/src/main.ts:8399-8433) remounts this window in the same frame the notice is
  // painted, and ADM-006's witness measured the consequence on the served build: main.ts:8405-8412 records that
  // "the notice is empty again before a 100 ms DOM sample can see it", across 200 live samples that all read
  // empty. A node poll therefore passed on the local leg that measured 5115 ms of repaint and timed out on the
  // CI leg that measured 2 ms - run 51913281749 failed scenario 02 as WAIT_TIMEOUT: preference save notice -
  // which is the same coin toss adm006-industry-tab-v26.mjs:245-247 names. The observer takes the text while the
  // node is still in hand, so what is asserted below is the client's own confirmation in its own words, not how
  // quickly this machine's preview answers.
  const armed = await page.evaluate(`(() => {
    const root = document.querySelector("[data-administration-page]");
    if (!root) return false;
    window.__adminNotices = [];
    const flat = (node) => (node?.textContent ?? "").replace(/\\s+/g, " ").trim();
    const push = (node) => {
      const text = flat(node);
      if (!text) return;
      const last = window.__adminNotices[window.__adminNotices.length - 1];
      if (!last || last.text !== text || last.state !== node.dataset.state) {
        window.__adminNotices.push({ state: node.dataset.state ?? "", text });
      }
    };
    const noticeIn = (node) =>
      node instanceof Element
        ? (node.matches("[data-admin-notice]") ? node : node.querySelector("[data-admin-notice]"))
        : null;
    const record = (mutations) => {
      for (const change of mutations) {
        const hit = noticeIn(change.target) ?? [...change.addedNodes].map(noticeIn).find(Boolean);
        if (hit) push(hit);
      }
      const live = root.querySelector("[data-admin-notice]");
      if (live) push(live);
    };
    record([]);
    window.__adminNoticeObserver = new MutationObserver(record);
    window.__adminNoticeObserver.observe(document.body, { childList: true, subtree: true, characterData: true });
    return true;
  })()`);
  assert(armed, "the administration window is missing before the preferences submit");
  await page.setInput('[data-admin-preferences-form] input[name="admin-currency"]', values.currency);
  await page.setInput('[data-admin-preferences-form] input[name="admin-unit"]', values.unit);
  await page.setSelect('[data-admin-preferences-form] select[name="admin-date-display"]', values.dateDisplay);
  await page.setSelect('[data-admin-preferences-form] select[name="admin-decimals"]', String(values.decimals));
  await page.setSelect('[data-admin-preferences-form] select[name="admin-fiscal-month"]', String(values.fiscalMonth));
  await page.click('[data-admin-preferences-form] button[type="submit"]');
  await page.waitFor(
    `(() => (window.__adminNotices ?? []).some((entry) => /saved|not saved/i.test(entry.text)))()`,
    "preference save notice",
    30000,
  );
  const reported = await page.evaluate(`(() => {
    const live = (document.querySelector("[data-administration-page] [data-admin-notice]")?.textContent ?? "")
      .replace(/\\s+/g, " ").trim();
    const texts = window.__adminNotices ?? [];
    window.__adminNoticeObserver?.disconnect();
    return { texts, live };
  })()`);
  saveNotice.push({
    persona: lastPersona,
    samples: reported.texts.length,
    texts: reported.texts.slice(0, 4),
    liveAfterPaint: reported.live.slice(0, 80),
  });
  log(`Save notice samples ${reported.texts.length}; live after repaint ${JSON.stringify(reported.live.slice(0, 60))}`);
  return reported.texts;
}

async function submitDictionary(page, values) {
  await page.setSelect('[data-admin-dict-form] select[name="admin-dict-code"]', values.code);
  await page.setInput('[data-admin-dict-form] input[name="admin-dict-entry"]', values.entry);
  await page.setInput('[data-admin-dict-form] input[name="admin-dict-label"]', values.label);
  await page.setInput('[data-admin-dict-form] input[name="admin-dict-sequence"]', String(values.sequence));
  await page.click('[data-admin-dict-form] button[type="submit"]');
  await page.waitFor(
    `(() => {
      const page = document.querySelector("[data-administration-page]");
      const notice = page?.querySelector("[data-admin-notice]");
      return Boolean(page?.querySelector('[data-admin-dict-row][data-entry="${values.entry}"]')) &&
        notice?.dataset.state === "ok";
    })()`,
    `dictionary entry ${values.entry} saved`,
  );
  await sleep(300);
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
    contract: "cubi-administration-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    categoryEntry,
    idempotentEntry,
    periodId,
    scenarios,
    screenshots,
    tabSettle,
    windowSettle,
    saveNotice,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, "Project administrator");
    await openAdministration(page);

    await scenario("01", "ترجیحات پیش‌فرض، زبانه‌های پنجره مدیریت و ماتریس مشتق‌شده از سیاست مرجع خوانده می‌شود", async () => {
      const state = await readState(page, "01 defaults");
      assert(state.activeMenu === "administration", `active menu is ${state.activeMenu}`);
      assert(state.heading === "Administration", `heading is ${state.heading}`);
      /* The window paints the tab set main.ts keeps in ADMIN_TAB_KEYS
         (apps/web/src/main.ts:916-943): the four this harness walks, plus the organization row and the
         chapter-12 dialogs later units bound to the same window, in that file's order. Asserting four
         keys exactly was a snapshot of 2026-12-03 and it is the same count-drift shape row 101b booked:
         the row went red when application-preferences, industry, data-limits, id-lengths, time-periods,
         exception-sites, categories, currencies, udfs, users, security, calendars, consent and audit
         joined the window, not when anything broke. What the scenario actually depends on is that its
         own tabs are reachable in the window's own order, that the window opens on Preferences, and that
         the set is a labelled set - so those are asserted, with the measured nineteen kept as a floor so
         a truncated window cannot satisfy them. */
      const walkedTabs = ["preferences", "dictionaries", "matrix", "periods"];
      const servedKeys = state.tabs.map((tab) => tab.key);
      assert(state.tabs.length >= 19, `tab floor 19, measured ${state.tabs.length}`);
      assert(new Set(servedKeys).size === servedKeys.length, `duplicate tab keys ${JSON.stringify(servedKeys)}`);
      assert(state.tabs.every((tab) => typeof tab.label === "string" && tab.label.length > 0),
        `unlabelled tab ${JSON.stringify(state.tabs.map((tab) => [tab.key, tab.label]))}`);
      assert(walkedTabs.every((key) => servedKeys.includes(key)),
        `tabs missing ${walkedTabs.filter((key) => !servedKeys.includes(key)).join(",")}`);
      assert(servedKeys.filter((key) => walkedTabs.includes(key)).join(",") === walkedTabs.join(","),
        `walked tab order ${servedKeys.filter((key) => walkedTabs.includes(key)).join(",")}`);
      assert(servedKeys[0] === "preferences", `initial tab ${servedKeys[0]}`);
      assert(state.tabs[0].selected === "true", "preferences is not the initial tab");
      assert(state.preferences?.currency === "USD" && state.preferences?.unit === "day", `defaults ${JSON.stringify(state.preferences)}`);
      assert(state.preferences?.dateDisplay === "gregorian" && state.preferences?.decimals === "2" && state.preferences?.fiscalMonth === "1", `default facts ${JSON.stringify(state.preferences)}`);
      assert((state.preferences?.meta ?? "").includes("Revision 0"), `default revision ${state.preferences?.meta}`);
      assert(state.preferences?.save === true, "administrator has no preference save control");

      const matrix = await api(page, "GET", adminUrl("/permission-matrix"));
      assert(matrix.status === 200 && matrix.body.contract_version === "p6-administration-api.v1", `matrix ${JSON.stringify(matrix)}`);
      /* The permission list is the server's own enum read back: permission_matrix() sorts
         every Permission value (src/construction_pm/administration_api.py:360-362 over
         src/construction_pm/application/authorization.py:25-54), so the set grows whenever a
         grant ships. This file's hand-copied CANONICAL_PERMISSIONS lists nineteen and the
         window serves twenty-one - project.members.manage and project.settings.manage
         (authorization.py:34-35) arrived after the snapshot - which is the same count-drift
         shape as the tab pin above. What the scenario leans on is that every capability its
         role assertions read is offered, that the list is a sorted set, and that no role is
         granted something outside it; the three role names stay an equality because
         default_role_permissions() ships exactly viewer, planner and project_admin
         (authorization.py:524-534), which the architecture comment calls a closed set. */
      const servedPermissions = matrix.body.permissions;
      assert(servedPermissions.length >= CANONICAL_PERMISSIONS.length,
        `matrix floor ${CANONICAL_PERMISSIONS.length} permissions, measured ${servedPermissions.length}`);
      assert(new Set(servedPermissions).size === servedPermissions.length,
        `matrix repeats a permission: ${servedPermissions.join(",")}`);
      assert(servedPermissions.join(",") === [...servedPermissions].sort().join(","),
        `matrix is not the sorted set the route builds: ${servedPermissions.join(",")}`);
      assert(CANONICAL_PERMISSIONS.every((id) => servedPermissions.includes(id)),
        `permissions missing ${CANONICAL_PERMISSIONS.filter((id) => !servedPermissions.includes(id)).join(",")}`);
      assert(matrix.body.roles.every((role) => role.permissions.every((id) => servedPermissions.includes(id))),
        `role grants outside the matrix ${JSON.stringify(matrix.body.roles.map((role) => [role.role, role.permissions.filter((id) => !servedPermissions.includes(id))]))}`);
      assert(matrix.body.roles.map((role) => role.role).join(",") === "planner,project_admin,viewer", `roles ${JSON.stringify(matrix.body.roles)}`);
      const adminRole = matrix.body.roles.find((role) => role.role === "project_admin");
      const viewerRole = matrix.body.roles.find((role) => role.role === "viewer");
      assert(adminRole.permissions.includes("project.admin"), "administrator role lost project.admin");
      assert(!viewerRole.permissions.includes("project.write"), "viewer role unexpectedly writes projects");
      assert(!viewerRole.permissions.includes("form.create"), "viewer role unexpectedly creates forms");
      await capture(page, "01-preferences-and-matrix");
      return { tabs: state.tabs.map((tab) => tab.key), permissions: matrix.body.permissions.length };
    });

    await scenario("02", "ذخیرهٔ ترجیحات با نسخه محافظت می‌شود و درخواست کهنه ۴۰۹ می‌گیرد", async () => {
      const notices = await submitPreferences(page, { currency: "EUR", unit: "hour", dateDisplay: "jalali", decimals: 3, fiscalMonth: 4 });
      assert(notices.some((entry) => entry.state === "ok" && /Preferences saved/i.test(entry.text)),
        `the save reported ${JSON.stringify(notices.slice(0, 3))}`);
      const state = await readState(page, "02 saved row");
      assert(state.preferences?.currency === "EUR" && state.preferences?.unit === "hour", `saved facts ${JSON.stringify(state.preferences)}`);
      assert((state.preferences?.meta ?? "").includes("Revision 1"), `saved revision ${state.preferences?.meta}`);

      const stale = await api(page, "PUT", adminUrl("/preferences"), {
        currency: "USD",
        unit_of_measure: "day",
        date_display: "gregorian",
        decimal_places: 2,
        fiscal_year_start_month: 1,
        expected_revision: 0,
      });
      assert(stale.status === 409 && stale.body.code === "ADMIN_PREFERENCES_REVISION_CONFLICT", `stale write ${JSON.stringify(stale)}`);

      const stored = await api(page, "GET", adminUrl("/preferences"));
      assert(stored.status === 200 && stored.body.revision === 1, `stored revision ${JSON.stringify(stored.body)}`);
      assert(stored.body.currency === "EUR" && stored.body.date_display === "jalali", `stored facts ${JSON.stringify(stored.body)}`);
      await capture(page, "02-preferences-saved");
      return { revision: stored.body.revision, staleStatus: stale.status };
    });

    await scenario("03", "ورودی فهرست ساخته می‌شود و تکرار شناسه و استفادهٔ دوبارهٔ کلید ایدمپوتنسی کنترل می‌شود", async () => {
      await openTab(page, "dictionaries");
      await page.click('[data-admin-action="new-dict"]');
      await submitDictionary(page, { code: "cost_category", entry: categoryEntry, label: "E2E Civil Works", sequence: 25 });
      const state = await readState(page, "03 dictionary entry");
      const row = state.dictionary?.entries.find((entry) => entry.entry === categoryEntry);
      assert(row, `created entry is missing: ${JSON.stringify(state.dictionary?.entries)}`);
      assert(row.text.includes("E2E Civil Works") && row.text.includes("cost_category"), `created row ${row.text}`);

      const duplicate = await api(page, "POST", adminUrl("/dictionaries"), {
        dictionary_code: "cost_category",
        entry_id: categoryEntry,
        label: "Duplicate",
        sequence: 1,
        is_active: true,
      }, { "Idempotency-Key": `${idempotencyKey}-dup` });
      assert(duplicate.status === 409 && duplicate.body.code === "ADMIN_DICTIONARY_ID_ALREADY_EXISTS", `duplicate ${JSON.stringify(duplicate)}`);

      const payload = {
        dictionary_code: "risk_category",
        entry_id: idempotentEntry,
        label: "E2E Idempotent Risk",
        sequence: 5,
        is_active: true,
      };
      const first = await api(page, "POST", adminUrl("/dictionaries"), payload, { "Idempotency-Key": idempotencyKey });
      assert(first.status === 200 && first.body.revision === 1, `idempotent create ${JSON.stringify(first)}`);
      const replay = await api(page, "POST", adminUrl("/dictionaries"), payload, { "Idempotency-Key": idempotencyKey });
      assert(replay.status === 200 && replay.body.entry_id === idempotentEntry && replay.body.revision === 1, `idempotent replay ${JSON.stringify(replay)}`);
      const reuse = await api(page, "POST", adminUrl("/dictionaries"), { ...payload, label: "Changed" }, { "Idempotency-Key": idempotencyKey });
      assert(reuse.status === 409 && reuse.body.code === "ADMIN_IDEMPOTENCY_KEY_REUSE", `idempotency reuse ${JSON.stringify(reuse)}`);
      await capture(page, "03-dictionary-created");
      return { entry: categoryEntry, duplicateStatus: duplicate.status, reuseStatus: reuse.status };
    });

    await scenario("04", "ویرایش با نسخه و پالایهٔ سرور و رابط کاربری هم‌خوان است", async () => {
      await page.click(`[data-admin-dict-edit="${categoryEntry}"]`);
      await page.waitForSelector('[data-admin-dict-form] input[name="admin-dict-entry"][readonly]', "editing dictionary entry");
      await page.setInput('[data-admin-dict-form] input[name="admin-dict-label"]', "E2E Civil Works Updated");
      await page.setInput('[data-admin-dict-form] input[name="admin-dict-sequence"]', "30");
      await page.click('[data-admin-dict-form] button[type="submit"]');
      await page.waitFor(
        `(() => {
          const row = document.querySelector('[data-admin-dict-row][data-entry="${categoryEntry}"]');
          return Boolean(row) && row.textContent.includes("E2E Civil Works Updated");
        })()`,
        "dictionary entry updated",
      );
      await sleep(300);

      const filtered = await api(page, "GET", adminUrl("/dictionaries?dictionary_code=cost_category&search=E2E%20Civil"));
      assert(filtered.status === 200 && filtered.body.entries.length === 1, `server filter ${JSON.stringify(filtered.body.entries)}`);
      assert(filtered.body.entries[0].entry_id === categoryEntry && filtered.body.entries[0].sequence === 30, `filtered entry ${JSON.stringify(filtered.body.entries[0])}`);

      await page.setSelect('select[name="admin-dictionary-filter"]', "cost_category");
      await page.setInput('input[name="admin-dict-search"]', "E2E Civil");
      await page.evaluate(`(() => {
        const input = document.querySelector('input[name="admin-dict-search"]');
        input.dispatchEvent(new Event("change", { bubbles: true }));
      })()`);
      await page.waitFor(
        `(() => {
          const rows = [...document.querySelectorAll("[data-admin-dict-row]")];
          return rows.length === 1 && rows[0].dataset.entry === "${categoryEntry}";
        })()`,
        "ui dictionary filter",
      );
      await capture(page, "04-dictionary-filtered");
      return { filtered: 1, sequence: 30 };
    });

    await scenario("05", "حذف با نسخه انجام می‌شود و بازخوانی بعدی ۴۰۴ است", async () => {
      const before = await api(page, "GET", adminUrl(`/dictionaries/cost_category/${categoryEntry}`));
      assert(before.status === 200 && before.body.revision === 2, `entry before delete ${JSON.stringify(before)}`);
      await page.click(`[data-admin-dict-delete="${categoryEntry}"][data-admin-dict-code="cost_category"]`);
      await page.waitFor(
        `!document.querySelector('[data-admin-dict-row][data-entry="${categoryEntry}"]')`,
        "dictionary entry deleted from the register",
      );
      await sleep(300);
      const after = await api(page, "GET", adminUrl(`/dictionaries/cost_category/${categoryEntry}`));
      assert(after.status === 404 && after.body.code === "ADMIN_DICTIONARY_NOT_FOUND", `read after delete ${JSON.stringify(after)}`);
      await capture(page, "05-dictionary-deleted");
      return { deleteStatus: 200, readAfterDelete: after.status };
    });

    await scenario("06", "دورهٔ مالی در ثبت مشترک p6 ساخته و فهرست می‌شود", async () => {
      await openTab(page, "periods");
      await page.setInput('[data-admin-period-form] input[name="admin-period-id"]', periodId);
      await page.setInput('[data-admin-period-form] input[name="admin-period-name"]', "E2E March 2026");
      await page.setInput('[data-admin-period-form] input[name="admin-period-start"]', "2026-03-01");
      await page.setInput('[data-admin-period-form] input[name="admin-period-end"]', "2026-03-31");
      await page.click('[data-admin-period-form] button[type="submit"]');
      await page.waitFor(
        `Boolean(document.querySelector('[data-admin-period-row][data-period-id="${periodId}"]'))`,
        "financial period row",
      );
      await sleep(300);
      const listed = await api(page, "GET", periodsUrl());
      assert(listed.status === 200 && listed.body.contract_version === "p6-financial-period-api.v1", `period list ${JSON.stringify(listed)}`);
      const stored = listed.body.financial_periods.find((entry) => entry.financial_period.period_id === periodId);
      assert(stored && stored.financial_period.start_date === "2026-03-01", `stored period ${JSON.stringify(stored)}`);
      await capture(page, "06-financial-period");
      return { periodId, startDate: "2026-03-01" };
    });

    await scenario("07", "بازبین فقط می‌خواند و نوشتن مستقیم ۴۰۳ می‌گیرد", async () => {
      await loginAs(page, "Viewer");
      await openAdministration(page);
      const state = await readState(page, "07 viewer read-only");
      assert(state.preferences?.disabled === true, "viewer preference inputs are editable");
      assert(state.preferences?.save === false, "viewer receives a preference save control");

      const deniedPreferences = await api(page, "PUT", adminUrl("/preferences"), {
        currency: "USD",
        unit_of_measure: "day",
        date_display: "gregorian",
        decimal_places: 2,
        fiscal_year_start_month: 1,
        expected_revision: 1,
      });
      assert(deniedPreferences.status === 403 && deniedPreferences.body.code === "ADMIN_PERMISSION_DENIED", `viewer preference write ${JSON.stringify(deniedPreferences)}`);
      const deniedCreate = await api(page, "POST", adminUrl("/dictionaries"), {
        dictionary_code: "issue_type",
        entry_id: `E2E-DENIED-${stamp}`,
        label: "Denied",
        sequence: 1,
        is_active: true,
      }, { "Idempotency-Key": `${idempotencyKey}-denied` });
      assert(deniedCreate.status === 403 && deniedCreate.body.code === "ADMIN_PERMISSION_DENIED", `viewer create ${JSON.stringify(deniedCreate)}`);
      const deniedDelete = await api(page, "DELETE", adminUrl(`/dictionaries/risk_category/${idempotentEntry}`), { expected_revision: 1 });
      assert(deniedDelete.status === 403 && deniedDelete.body.code === "ADMIN_PERMISSION_DENIED", `viewer delete ${JSON.stringify(deniedDelete)}`);

      await openTab(page, "matrix");
      const matrix = await readState(page, "07 rendered matrix");
      /* The rendered grid is the same count-drift shape scenario 01's API reply carried: an equality
         against this file's typed nineteen cannot survive a Permission value shipping, and the route
         builds its list from the enum (administration_api.py:360-362). The viewer's matrix is
         asserted as what the scenario guards - every capability the refusal walk reads is a column,
         the columns are a set, and the grid is not truncated - rather than as a frozen count. */
      const renderedPermissions = matrix.matrix?.permissions ?? [];
      assert(renderedPermissions.length >= CANONICAL_PERMISSIONS.length,
        `viewer matrix rows ${renderedPermissions.length}, floor ${CANONICAL_PERMISSIONS.length}`);
      assert(new Set(renderedPermissions).size === renderedPermissions.length,
        `viewer matrix repeats a permission: ${renderedPermissions.join(",")}`);
      assert(CANONICAL_PERMISSIONS.every((id) => renderedPermissions.includes(id)),
        `viewer matrix missing ${CANONICAL_PERMISSIONS.filter((id) => !renderedPermissions.includes(id)).join(",")}`);
      assert(matrix.matrix?.viewerProjectWrite === "—", `viewer project.write grant ${matrix.matrix?.viewerProjectWrite}`);
      await capture(page, "07-viewer-read-only");
      return { preferenceStatus: deniedPreferences.status, createStatus: deniedCreate.status, deleteStatus: deniedDelete.status };
    });

    await scenario("08", "تاریخچهٔ ممیزی همهٔ نوشتن‌ها را با بازیگر ثبت می‌کند", async () => {
      await loginAs(page, "Project administrator");
      const history = await api(page, "GET", adminUrl("/history"));
      assert(history.status === 200 && history.body.contract_version === "p6-administration-api.v1", `history ${JSON.stringify(history)}`);
      const events = history.body.events;
      const kinds = new Set(events.map((event) => `${event.entity_kind}:${event.action}`));
      assert(kinds.has("preferences:updated"), `preference audit event missing: ${JSON.stringify([...kinds])}`);
      assert(kinds.has("dictionary:created") && kinds.has("dictionary:updated") && kinds.has("dictionary:deleted"), `dictionary audit events missing: ${JSON.stringify([...kinds])}`);
      assert(events.every((event) => event.actor_id === "preview-admin"), `unexpected actors ${JSON.stringify(events.map((event) => event.actor_id))}`);
      const created = events.find((event) => event.entity_kind === "dictionary" && event.entity_id === `cost_category/${categoryEntry}` && event.action === "created");
      assert(created && created.revision === 1, `create audit revision ${JSON.stringify(created)}`);
      await openAdministration(page);
      await openTab(page, "matrix");
      await capture(page, "08-audited-writes");
      return { events: events.length, kinds: [...kinds].sort() };
    });

    await scenario("09", "چیدمان فارسی راست‌به‌چپ در ۱۲۸۰×۷۲۰ بدون نشان تجاری بیرونی", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await setLanguage(page, "fa");
      await openAdministration(page);
      const state = await readState(page, "09 persian window");
      assert(state.direction === "rtl", `direction ${state.direction}`);
      assert(state.heading === "مدیریت", `Persian heading ${state.heading}`);
      /* Nineteen tabs render in Persian now, so this asserts what the scenario guards - the walked tabs
         carry their Persian labels and nothing renders untranslated - instead of an equality over the
         whole list, which is the same 2026-12-03 snapshot scenario 01 carried. */
      const walkedLabels = ["ترجیحات", "فهرست‌ها", "ماتریس دسترسی", "دوره‌های مالی"];
      const servedLabels = state.tabs.map((tab) => tab.label);
      assert(servedLabels.length >= 19, `Persian tab floor 19, measured ${servedLabels.length}`);
      assert(servedLabels.every((label) => typeof label === "string" && label.length > 0),
        `untranslated Persian tab ${JSON.stringify(servedLabels)}`);
      assert(!servedLabels.some((label) => /^[a-z-]+$/.test(label)),
        `Latin-only Persian label ${JSON.stringify(servedLabels.filter((label) => /^[a-z-]+$/.test(label)))}`);
      assert(walkedLabels.every((label) => servedLabels.includes(label)),
        `Persian labels missing ${JSON.stringify(walkedLabels.filter((label) => !servedLabels.includes(label)))}`);
      /* The shared rule is that the Persian surface prints no third-party mark in its own copy
         (backup-v26.mjs:612, exchange-v26.mjs:543, workspace-canonical-v26.mjs:692). Measured on this window's
         first run, the single mark the preferences tab carries is not copy at all: the note at
         workspace-administration.ts:6226-6227 interpolates the stored row into the sentence
         («نشانی ذخیره‌شده ${stored} است»), and the row ships with the address Help prints verbatim - ch. 14
         printed p. 108 says the field "is populated with the version hosted by Oracle,
         http://docs.oracle.com/cd/E63417_01_01/client_help/", which administration_persistence.py:50-54 keeps as
         ONLINE_HELP_DEFAULT_URL so the Python default, both DDLs and the SQLite converge pass cannot drift from
         the printed page. Showing an administrator the URL their own row holds is the window's documented job,
         so the URLs it reads back are masked before its wording is judged; the mask is the whole concession, and
         a mark in the product's own sentence still reddens this scenario - harness-selectors.test.mjs HS-028
         pins both halves. */
      const copy = state.bodyText.replace(/https?:\/\/\S+/g, " ");
      const leaked = /oracle|primavera|\bp6\b/i.exec(copy);
      assert(!leaked, `administration surface leaks third-party branding on ${state.activeTab}: ${
        JSON.stringify(copy.slice(Math.max(0, (leaked?.index ?? 0) - 70), (leaked?.index ?? 0) + 70))}`);
      await capture(page, "09-persian-rtl");
      return { direction: state.direction, heading: state.heading, activeTab: state.activeTab };
    });

    report.status = "pass";
    report.scenarioCount = scenarios.length;
  } catch (error) {
    report.status = "fail";
    report.error = String(error && error.stack ? error.stack : error);
    // An abort is a scenario of its own. Without it the stamp below sees only the checks that did
    // run and reports a green artifact for a run that never finished.
    scenarios.push({ id: "administration-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: report.error });
    throw error;
  } finally {
    if (witness) await witness.stop();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(evidenceDir, "administration-v26.json"), `${JSON.stringify(report, null, 2)}\n`);
    copyFileSync(join(evidenceDir, "administration-v26.json"), join(outDir, "administration-v26.json"));
    log(`\nEvidence: ${evidenceDir}`);
    log(`Scenarios: ${scenarios.filter((item) => item.status === "pass").length}/${scenarios.length} passed`);
    try {
      await chrome.stop();
    } catch {
      // The browser is already gone; the evidence file is what matters.
    }
  }
}

main().catch((error) => {
  process.stderr.write(`\nFAILED: ${error && error.stack ? error.stack : error}\n`);
  process.exitCode = 1;
});
