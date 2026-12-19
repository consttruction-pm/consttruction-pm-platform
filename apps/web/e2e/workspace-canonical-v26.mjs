#!/usr/bin/env node
/**
 * Browser E2E for the Version 26 canonical workspace integration (Stage G).
 *
 * The Reports, Administration, Import / Export and Backup / Recovery surfaces
 * already ship as real windows, but until Stage G the desktop menu bar still
 * advertised three of them as unavailable and had no entry at all for import /
 * export or backup. This script drives the real local full-stack preview through
 * headless Chrome and reaches every one of those windows exclusively through the
 * canonical menu bar (Tools and Administration), never through a direct URL or a
 * rail shortcut. No page fixture is injected and no API response is mocked.
 *
 * Scenarios cover the Tools entries, the Administration rewiring, independent
 * window tabs that keep each surface mounted, viewer capability gating, and the
 * 1280x720 Persian right-to-left menu bar.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/workspace-canonical-v26.mjs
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
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-11-12";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const evidenceCommitSha = process.env.CUBI_EVIDENCE_COMMIT_SHA || null;
const outDir = join(artifactsDir, "workspace-canonical-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `workspace-canonical-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const scenarios = [];
const screenshots = [];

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

/**
 * Same reporting as scenario(), but a failure is recorded and the run continues.
 * Used only for the two Administration content rows at the end, so one data defect
 * there cannot hide the other; the aggregate check before the report is written
 * still fails the run for any scenario that did not pass.
 */
async function reportOnly(id, name, body) {
  log(`\n[${id}] ${name}`);
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
  }
}

const pageState = `(() => {
  const text = (node) => (node?.textContent ?? "").trim();
  const workspace = document.querySelector(".cp-workspace");
  const popup = (id) => document.querySelector('[data-desktop-popup="' + id + '"]');
  const items = (id) => [...(popup(id)?.querySelectorAll("[data-desktop-item]") ?? [])].map((item) => ({
    id: item.dataset.desktopItem,
    label: text(item.querySelector(".cp-menubar-item-label")),
    window: item.dataset.desktopWindow ?? null,
    command: item.dataset.desktopCommand ?? null,
    access: item.dataset.desktopItemAccess ?? null,
    disabled: item.hasAttribute("disabled"),
    reason: text(item.querySelector(".cp-menubar-item-reason")) || null,
  }));
  // Help draws some rows as a flyout, so the trigger and its children are read
  // separately: the trigger carries no window, the child row does.
  const submenus = (id) => [...(popup(id)?.querySelectorAll("[data-desktop-submenu]") ?? [])].map((node) => {
    const trigger = node.querySelector(":scope > [data-desktop-submenu-trigger]");
    return {
      id: node.dataset.desktopSubmenu,
      label: text(trigger?.querySelector(".cp-menubar-item-label")),
      access: trigger?.dataset.desktopItemAccess ?? null,
      expanded: trigger?.getAttribute("aria-expanded") === "true",
      children: [...node.querySelectorAll("[data-desktop-item]")].map((item) => ({
        id: item.dataset.desktopItem,
        label: text(item.querySelector(".cp-menubar-item-label")),
        window: item.dataset.desktopWindow ?? null,
        command: item.dataset.desktopCommand ?? null,
        access: item.dataset.desktopItemAccess ?? null,
        disabled: item.hasAttribute("disabled"),
        reason: text(item.querySelector(".cp-menubar-item-reason")) || null,
      })),
    };
  });
  const pageOf = (selector) => {
    const page = document.querySelector(selector);
    if (!page) return null;
    return {
      heading: text(page.querySelector(":scope > .cp-register-toolbar strong")),
      tabs: [...page.querySelectorAll("[data-reports-tab], [data-administration-tab], [data-exchange-tab], [data-backup-tab]")].map((tab) => text(tab)),
      adminTab: page.querySelector("[data-admin-body]")?.dataset.adminActiveTab ?? null,
      // Security Profiles evidence: the rendered list rows and the size of the
      // privilege grid, both read from the DOM rather than from a client state copy.
      securityProfiles: [...page.querySelectorAll("[data-admin-security-profile]")].map((node) => text(node)),
      securityPrivileges: page.querySelectorAll("[data-admin-privilege]").length,
      // Users evidence (G57530-01 pp. 73-76): the directory rows, the Module
      // Access checkboxes and the count panel, all read from the rendered DOM.
      userRows: [...page.querySelectorAll("[data-admin-user]")].map((node) => text(node)),
      userModules: page.querySelectorAll("[data-admin-user-module]").length,
      userCounts: [...page.querySelectorAll("[data-admin-user-count]")].map((node) => text(node)),
      userProtectedNotice: Boolean(page.querySelector("[data-admin-user-protected]")),
      // Currencies evidence (G57530-01 §6 pp. 52-53): the table the Administration
      // page read from /currencies, row by row, plus which row is the base.
      currencyRows: [...(page.querySelectorAll("[data-admin-currency-row]") ?? [])].map((row) => ({
        id: row.dataset.currency ?? "",
        base: row.dataset.base === "1",
        cells: [...row.querySelectorAll("td")].map((cell) => text(cell)),
      })),
      currencyError: text(page.querySelector("[data-admin-currency-error]")),
      text: text(page).slice(0, 400),
    };
  };
  return {
    direction: workspace?.getAttribute("dir") ?? null,
    activeMenu: workspace?.dataset.activeMenu ?? null,
    menus: [...document.querySelectorAll("[data-desktop-menu]")].map((trigger) => ({
      id: trigger.dataset.desktopMenu,
      label: text(trigger),
      access: trigger.dataset.desktopAccess ?? null,
      expanded: trigger.getAttribute("aria-expanded") === "true",
    })),
    tools: items("tools"),
    toolsSubmenus: submenus("tools"),
    administration: items("administration"),
    tabs: [...document.querySelectorAll("[data-window-tab]")].map((tab) => ({
      key: tab.dataset.windowTab,
      selected: tab.getAttribute("aria-selected") === "true",
      label: text(tab.querySelector("[data-window-open]")),
      dirty: tab.dataset.windowDirty === "true",
    })),
    pages: {
      reports: pageOf("[data-reports-page]"),
      administration: pageOf("[data-administration-page]"),
      exchange: pageOf("[data-exchange-page]"),
      backup: pageOf("[data-backup-page]"),
    },
    backupCreateDisabled: Boolean(document.querySelector('[data-backup-page] [data-backup-action="create"]')?.disabled),
    workspaceText: text(workspace).slice(0, 2000),
  };
})()`;

async function capture(page, name) {
  const file = `workspace-canonical-v26/${name}.png`;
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

async function loginAs(page, label) {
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

/** Opens a canonical menu bar popup by menu id and leaves it visible. */
async function openDesktopMenu(page, menuId) {
  const state = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu=' + ${JSON.stringify(JSON.stringify(menuId))} + ']');
    if (!trigger) return { found: false, expanded: false };
    const expanded = trigger.getAttribute("aria-expanded") === "true";
    if (!expanded) trigger.click();
    return { found: true, expanded: trigger.getAttribute("aria-expanded") === "true" };
  })()`);
  assert(state.found, `${menuId} menu trigger is missing from the canonical menu bar`);
  await page.waitFor(
    `document.querySelector('[data-desktop-popup=${JSON.stringify(menuId)}]')?.hidden === false`,
    `${menuId} popup open`,
  );
  await sleep(200);
}

/** Clicks a menu item in an already-open popup. */
async function clickDesktopItem(page, itemId) {
  const clicked = await page.evaluate(`(() => {
    const item = document.querySelector('[data-desktop-item=${JSON.stringify(itemId)}]');
    if (!item) return { found: false };
    const disabled = item.hasAttribute("disabled");
    item.click();
    return { found: true, disabled };
  })()`);
  assert(clicked.found, `${itemId} is missing from the canonical menu bar`);
  assert(clicked.disabled === false, `${itemId} must be enabled`);
}

/**
 * Opens a flyout row of an already-open menu and clicks one of its children,
 * the same two-step path Help's submenu implies. Nothing is clicked while the
 * flyout is hidden, so the probe cannot pass on a collapsed popup.
 */
async function clickDesktopSubmenuItem(page, submenuId, itemId) {
  const trigger = await page.evaluate(`(() => {
    const node = document.querySelector('[data-desktop-submenu=${JSON.stringify(submenuId)}]');
    const button = node?.querySelector(":scope > [data-desktop-submenu-trigger]");
    if (!button) return { found: false, expanded: false };
    if (button.getAttribute("aria-expanded") !== "true") button.click();
    return { found: true, expanded: button.getAttribute("aria-expanded") === "true" };
  })()`);
  assert(trigger.found, `${submenuId} is not a flyout row of the canonical menu bar`);
  await page.waitFor(
    `document.querySelector('[data-desktop-submenu-popup=${JSON.stringify(submenuId)}]')?.hidden === false`,
    `${submenuId} flyout open`,
  );
  await sleep(150);
  await clickDesktopItem(page, itemId);
}

/**
 * Sends a real key event through the debugger so the shell's own listeners
 * decide what happens; nothing here calls a command directly.
 */
async function pressShellKey(page, { key, alt = false, control = false, shift = false }) {
  const modifiers = (alt ? 1 : 0) | (control ? 2 : 0) | (shift ? 8 : 0);
  const code = key.length === 1 ? `Key${key.toUpperCase()}` : key;
  const virtualKeyCode = key.length === 1 ? key.toUpperCase().charCodeAt(0) : 0;
  await page.cdp.send("Input.dispatchKeyEvent", {
    type: "keyDown", key, code, modifiers, windowsVirtualKeyCode: virtualKeyCode, nativeVirtualKeyCode: virtualKeyCode,
  });
  await page.cdp.send("Input.dispatchKeyEvent", {
    type: "keyUp", key, code, modifiers, windowsVirtualKeyCode: virtualKeyCode, nativeVirtualKeyCode: virtualKeyCode,
  });
}

/**
 * Runs one `Alt+<menu>, <letter>` sequence as Help's "Using Hot Keys" register
 * spells it, and reports whether the row actually performed its command.
 */
async function runHotKey(page, menuId, menuLetter, itemLetter) {
  await pressShellKey(page, { key: menuLetter, alt: true });
  await page.waitFor(
    `document.querySelector('[data-desktop-popup=${JSON.stringify(menuId)}]')?.hidden === false`,
    `${menuId} menu opened by Alt+${menuLetter.toUpperCase()}`,
  );
  await pressShellKey(page, { key: itemLetter });
  await sleep(500);
}

/**
 * Runs one `Alt+A, <letter>` chord and waits for the Administration page to show
 * the tab that chord is documented to select. Waiting for the surface, rather than
 * sleeping a fixed number of milliseconds, is what makes the assertions below read
 * a settled page: a tab that loads its register from the server is not rendered in
 * the same task as the key press.
 */
async function adminChord(page, letter, tab) {
  await runHotKey(page, "administration", "a", letter);
  await page.waitFor(
    `document.querySelector("[data-admin-body]")?.dataset.adminActiveTab === ${JSON.stringify(tab)}`,
    `Alt+A, ${letter.toUpperCase()} selects the ${tab} tab`,
    20000,
  );
}

async function openViaMenu(page, menuId, itemId, selector, label, submenuId = null) {
  await openDesktopMenu(page, menuId);
  if (submenuId) {
    await clickDesktopSubmenuItem(page, submenuId, itemId);
  } else {
    await clickDesktopItem(page, itemId);
  }
  await page.waitForSelector(selector, label, 20000);
  await page.waitFor(
    `(() => {
      const page = document.querySelector(${JSON.stringify(selector)});
      return Boolean(page?.querySelector(".cp-register-toolbar strong"));
    })()`,
    `${label} settled`,
  );
  await sleep(500);
}

async function openWindowTab(page, key) {
  await page.click(`[data-window-open="${key}"]`);
  await page.waitFor(
    `document.querySelector(".cp-workspace")?.dataset.activeMenu === ${JSON.stringify(key)}`,
    `${key} window active`,
  );
  await sleep(400);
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
    contract: "cubi-workspace-canonical-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, "Project administrator");

    await scenario("01", "منوی Tools گزارش‌ها، ورود/خروجی و پشتیبان‌گیری را بدون دلیل غیرفعالی باز می‌کند", async () => {
      await openDesktopMenu(page, "tools");
      const state = await page.evaluate(pageState);
      const byId = new Map(state.tools.map((item) => [item.id, item]));
      const expected = {
        "tools.import-export": ["exchange", "Project CSV Import / Export…"],
        "tools.backup": ["backup", "Project Backup / Recovery…"],
      };
      for (const [id, [windowKey, label]] of Object.entries(expected)) {
        const item = byId.get(id);
        assert(item, `${id} is missing from the Tools menu`);
        assert(item.window === windowKey, `${id} opens ${item.window} instead of ${windowKey}`);
        assert(item.disabled === false && item.reason === null, `${id} must not claim to be unavailable`);
        assert(item.label === label, `${id} label ${item.label}`);
      }
      // Help p.45 puts Reports in a Tools flyout: the row itself carries no
      // window, and the window lives on the child that actually opens it.
      const reports = state.toolsSubmenus.find((entry) => entry.id === "tools.reports");
      assert(reports, "Tools > Reports is not a flyout row");
      const reportsChild = reports.children.find((child) => child.id === "tools.reports.window");
      assert(reportsChild, `Reports flyout has no window row: ${JSON.stringify(reports.children)}`);
      assert(reportsChild.window === "reports", `Reports row opens ${reportsChild.window} instead of reports`);
      assert(reportsChild.disabled === false && reportsChild.reason === null, "Reports window row must not claim to be unavailable");
      assert(reportsChild.label === "Reports", `Reports row label ${reportsChild.label}`);
      assert(!byId.has("tools.reports"), "Tools > Reports must not resolve to a direct window row");
      assert(state.menus.some((menu) => menu.id === "tools" && menu.expanded), "Tools popup is not expanded");
      await capture(page, "01-tools-menu");

      await clickDesktopSubmenuItem(page, "tools.reports", "tools.reports.window");
      await page.waitForSelector("[data-reports-page]", "reports window");
      await page.waitForSelector("[data-reports-page] .cp-register-toolbar strong", "reports heading");
      await sleep(700);
      const opened = await page.evaluate(pageState);
      assert(opened.activeMenu === "reports", `active window ${opened.activeMenu}`);
      assert(opened.pages.reports?.heading === "Project Reports", `reports heading ${opened.pages.reports?.heading}`);
      assert(opened.tabs.some((tab) => tab.key === "reports" && tab.selected && tab.label === "Reports"), `tabs ${JSON.stringify(opened.tabs)}`);
      await capture(page, "02-reports-window");
      return { tools: state.tools.length, heading: opened.pages.reports?.heading };
    });

    await scenario("02", "Tools / Project CSV Import / Export پنجرهٔ واقعی تبادل را باز می‌کند", async () => {
      await openViaMenu(page, "tools", "tools.import-export", "[data-exchange-page]", "exchange window");
      const state = await page.evaluate(pageState);
      assert(state.activeMenu === "exchange", `active window ${state.activeMenu}`);
      assert(state.pages.exchange?.heading === "Import / Export", `exchange heading ${state.pages.exchange?.heading}`);
      assert(state.pages.exchange.tabs.length >= 2, `exchange dataset tabs ${JSON.stringify(state.pages.exchange.tabs)}`);
      assert(state.tabs.some((tab) => tab.key === "exchange" && tab.selected), `tabs ${JSON.stringify(state.tabs)}`);
      await capture(page, "03-exchange-window");
      return { heading: state.pages.exchange.heading, tabs: state.pages.exchange.tabs };
    });

    await scenario("03", "Tools / Project Backup / Recovery پنجرهٔ پشتیبان‌گیری را باز می‌کند", async () => {
      await openViaMenu(page, "tools", "tools.backup", "[data-backup-page]", "backup window");
      const state = await page.evaluate(pageState);
      assert(state.activeMenu === "backup", `active window ${state.activeMenu}`);
      assert(state.pages.backup?.heading === "Backup / Recovery", `backup heading ${state.pages.backup?.heading}`);
      assert(state.pages.backup.tabs.length === 3, `backup tabs ${JSON.stringify(state.pages.backup.tabs)}`);
      assert(state.tabs.some((tab) => tab.key === "backup" && tab.selected), `tabs ${JSON.stringify(state.tabs)}`);
      await capture(page, "04-backup-window");
      return { heading: state.pages.backup.heading, tabs: state.pages.backup.tabs };
    });

    await scenario("04", "منوی Administration هر فرمان را به تب واقعی خودش می‌رساند و کلید دسترسی همان ردیف هم کار می‌کند", async () => {
      await openDesktopMenu(page, "administration");
      const menu = await page.evaluate(pageState);
      const byId = new Map(menu.administration.map((item) => [item.id, item]));
      assert(byId.size > 0, "Administration menu is empty for a project administrator");
      // Help's Admin menu names four separate windows. CUBI ships one canonical
      // Administration page with four tabs, so every row must dispatch its own
      // command and land on its own tab instead of reopening whatever tab the
      // user left behind. The menu row, the toolbar icon and the hot key all
      // carry the same command id.
      const expected = {
        "admin.preferences": { command: "admin.preferences", tab: "preferences", access: "p" },
        "admin.permissions": { command: "admin.permissions", tab: "matrix", access: "m" },
        "admin.categories": { command: "admin.categories", tab: "dictionaries", access: "c" },
        "admin.periods": { command: "admin.periods", tab: "periods", access: "f" },
        // G57530-01 pp. 73-76: Admin > Users is the account window (General, Contact,
        // Global Access, Module Access, Resource Access). It left the unavailable
        // list once the users tab shipped.
        "admin.users": { command: "admin.users", tab: "users", access: "u" },
        "admin.security": { command: "admin.security", tab: "security", access: "s" },
        // G57530-01 §6 pp. 52-53: Currencies is the currency table, shipped as the
        // currencies tab of the same Administration page. It left the unavailable
        // list when that tab started reading /currencies from the server.
        "admin.currencies": { command: "admin.currencies", tab: "currencies", access: "y" },
      };
      for (const [id, want] of Object.entries(expected)) {
        const item = byId.get(id);
        assert(item, `${id} is missing from the Administration menu`);
        assert(item.command === want.command, `${id} dispatches ${item.command ?? "nothing"} instead of ${want.command}`);
        assert(!item.window, `${id} must route through ${want.command} instead of opening ${item.window} directly`);
        assert(item.access === want.access, `${id} answers to ${item.access ?? "no key"} instead of Alt+A, ${want.access}`);
        assert(item.disabled === false && item.reason === null, `${id} must not claim to be unavailable`);
      }
      const recoveryRow = byId.get("admin.recovery");
      assert(recoveryRow?.window === "backup", `admin.recovery opens ${recoveryRow?.window ?? "nothing"} instead of the backup window`);
      // Every Administration row now has a shipped surface, so instead of naming a
      // stale id the invariant that kept the dead ones honest is checked over the
      // whole menu: a row is either enabled or it states why it is not.
      for (const item of menu.administration) {
        assert(item.disabled === false || item.reason, `${item.id} is disabled without saying why`);
      }
      await capture(page, "05-administration-menu");

      await clickDesktopItem(page, "admin.permissions");
      await page.waitForSelector("[data-administration-page] .cp-register-toolbar strong", "administration window");
      await sleep(700);
      const permissions = await page.evaluate(pageState);
      assert(permissions.activeMenu === "administration", `active window ${permissions.activeMenu}`);
      assert(permissions.pages.administration?.heading === "Administration", `admin heading ${permissions.pages.administration?.heading}`);
      assert(permissions.pages.administration?.adminTab === "matrix", `permissions landed on ${permissions.pages.administration?.adminTab} instead of the permission matrix`);
      assert(permissions.tabs.some((tab) => tab.key === "administration" && tab.selected), `tabs ${JSON.stringify(permissions.tabs)}`);
      await capture(page, "06-administration-window");

      await openDesktopMenu(page, "administration");
      await clickDesktopItem(page, "admin.categories");
      await page.waitForSelector("[data-administration-page] .cp-register-toolbar strong", "administration window again");
      await sleep(400);
      const categories = await page.evaluate(pageState);
      assert(categories.activeMenu === "administration" && categories.pages.administration, "categories must land on the administration window");
      assert(categories.pages.administration?.adminTab === "dictionaries", `categories landed on ${categories.pages.administration?.adminTab} instead of the category dictionaries`);
      assert(categories.tabs.filter((tab) => tab.key === "administration").length === 1, "administration must not be duplicated in the tab strip");

      // Security Profiles is the surface G57530-01 pp. 76-78 document. Here the row
      // is checked only for what this scenario is about - that it routes to its own
      // tab. The profile list and the privilege grid it has to show are asserted in
      // scenario 05, so a defect in that content cannot hide the tab-routing,
      // users and currencies evidence below.
      await openDesktopMenu(page, "administration");
      await clickDesktopItem(page, "admin.security");
      await page.waitForSelector("[data-administration-page] .cp-register-toolbar strong", "administration window on security profiles");
      await sleep(700);
      const securityTab = await page.evaluate(pageState);
      assert(securityTab.pages.administration?.adminTab === "security", `security profiles landed on ${securityTab.pages.administration?.adminTab} instead of the profile dialog`);
      await capture(page, "06a-administration-security");

      // Users is the surface G57530-01 pp. 73-76 document. Scenario 04 is about
      // routing, so it checks that the row reaches the account window; the account
      // list, the Module Access checkboxes of p. 60 and the Count panel are asserted
      // in scenario 04c so an empty seeded directory cannot hide this routing.
      await openDesktopMenu(page, "administration");
      await clickDesktopItem(page, "admin.users");
      await page.waitForSelector("[data-administration-page] .cp-register-toolbar strong", "administration window on users");
      await sleep(700);
      const usersTab = await page.evaluate(pageState);
      assert(usersTab.pages.administration?.adminTab === "users", `users landed on ${usersTab.pages.administration?.adminTab} instead of the account window`);
      await capture(page, "06b-administration-users");

      // Currencies is the surface G57530-01 §6 pp. 52-53 document, so the row has
      // to reach the table the Administration page read from /currencies. The ids
      // and the base flag are compared with the server response, not with a
      // remembered list, so a rendered table that is not the stored one fails here.
      await openDesktopMenu(page, "administration");
      await clickDesktopItem(page, "admin.currencies");
      await page.waitForSelector("[data-administration-page] .cp-register-toolbar strong", "administration window on currencies");
      await sleep(900);
      const currenciesTab = await page.evaluate(pageState);
      const currencyRows = currenciesTab.pages.administration?.currencyRows ?? [];
      assert(currenciesTab.pages.administration?.adminTab === "currencies", `currencies landed on ${currenciesTab.pages.administration?.adminTab} instead of the currency table`);
      assert(!currenciesTab.pages.administration?.currencyError, `currency table reported ${currenciesTab.pages.administration?.currencyError}`);
      assert(currencyRows.length >= 1, `currency table rows ${JSON.stringify(currencyRows)}`);
      assert(currencyRows.filter((row) => row.base).length === 1, `base currency flagged on ${JSON.stringify(currencyRows.map((row) => row.id))}`);
      const currencySource = await page.evaluate(`(async () => {
        const response = await fetch(${JSON.stringify(`/api/projects/${PROJECT}/administration/currencies`)}, { credentials: "same-origin" });
        const body = await response.json().catch(() => null);
        const rows = Array.isArray(body?.currencies) ? body.currencies : [];
        return {
          status: response.status,
          ids: rows.map((row) => row.currency_id),
          base: rows.filter((row) => row.is_base).map((row) => row.currency_id),
        };
      })()`, { awaitPromise: true });
      assert(currencySource.status === 200, `server currency list ${JSON.stringify(currencySource)}`);
      assert(currencySource.ids.length >= 1, `server currency list is empty: ${JSON.stringify(currencySource)}`);
      assert(
        JSON.stringify(currencyRows.map((row) => row.id)) === JSON.stringify(currencySource.ids),
        `rendered currencies ${JSON.stringify(currencyRows.map((row) => row.id))} vs server ${JSON.stringify(currencySource.ids)}`,
      );
      assert(
        currencyRows.filter((row) => row.base).map((row) => row.id).join() === currencySource.base.join(),
        `base row ${JSON.stringify(currencyRows.filter((row) => row.base).map((row) => row.id))} vs server ${JSON.stringify(currencySource.base)}`,
      );
      await capture(page, "06c-administration-currencies");

      // The same tab routing has to be reachable with the keyboard only, because
      // Help documents these rows as `Alt+A, <letter>` hot keys.
      await adminChord(page, "p", "preferences");
      const byPreferencesKey = await page.evaluate(pageState);
      assert(byPreferencesKey.pages.administration?.adminTab === "preferences", `Alt+A, P left the page on ${byPreferencesKey.pages.administration?.adminTab} instead of Admin Preferences`);
      await adminChord(page, "f", "periods");
      const byPeriodsKey = await page.evaluate(pageState);
      assert(byPeriodsKey.pages.administration?.adminTab === "periods", `Alt+A, F left the page on ${byPeriodsKey.pages.administration?.adminTab} instead of the financial period calendars`);
      assert(byPeriodsKey.tabs.filter((tab) => tab.key === "administration").length === 1, "the hot key opened a second administration tab");
      // Currencies carries the access key Help's row spells with a 'c' word, so the
      // chord has to reach the same table the menu row reached.
      await adminChord(page, "y", "currencies");
      const byCurrencyKey = await page.evaluate(pageState);
      assert(byCurrencyKey.pages.administration?.adminTab === "currencies", `Alt+A, Y left the page on ${byCurrencyKey.pages.administration?.adminTab} instead of the currency table`);
      assert((byCurrencyKey.pages.administration?.currencyRows ?? []).length >= 1, `Alt+A, Y reached an empty currency table ${JSON.stringify(byCurrencyKey.pages.administration?.currencyRows)}`);
      // Help p.45 binds Alt+A, S to Admin > Security Profiles.
      await adminChord(page, "s", "security");
      const bySecurityKey = await page.evaluate(pageState);
      assert(bySecurityKey.pages.administration?.adminTab === "security", `Alt+A, S left the page on ${bySecurityKey.pages.administration?.adminTab} instead of Security Profiles`);
      assert(bySecurityKey.tabs.filter((tab) => tab.key === "administration").length === 1, "the security hot key opened a second administration tab");
      // Help p.45 binds Alt+A, U to Admin > Users.
      await adminChord(page, "u", "users");
      const byUsersKey = await page.evaluate(pageState);
      assert(byUsersKey.pages.administration?.adminTab === "users", `Alt+A, U left the page on ${byUsersKey.pages.administration?.adminTab} instead of the account window`);
      assert(byUsersKey.tabs.filter((tab) => tab.key === "administration").length === 1, "the users hot key opened a second administration tab");
      await capture(page, "06c-administration-hotkeys");

      await openViaMenu(page, "administration", "admin.recovery", "[data-backup-page]", "backup window from administration");
      const recovery = await page.evaluate(pageState);
      assert(recovery.activeMenu === "backup", `active window ${recovery.activeMenu}`);
      assert(recovery.pages.backup?.heading === "Backup / Recovery", `recovery heading ${recovery.pages.backup?.heading}`);
      assert(recovery.tabs.some((tab) => tab.key === "backup" && tab.selected), `tabs ${JSON.stringify(recovery.tabs)}`);
      await capture(page, "07-administration-recovery");
      return { administrationTabs: recovery.tabs.length, active: recovery.activeMenu };
    });

    await scenario("05", "تمام چهار پنجره هم‌زمان در نوار زبانه‌ها می‌مانند و با زبانه جابه‌جا می‌شوند", async () => {
      const state = await page.evaluate(pageState);
      const keys = state.tabs.map((tab) => tab.key);
      for (const key of ["reports", "exchange", "backup", "administration"]) {
        assert(keys.includes(key), `${key} is missing from the tab strip: ${JSON.stringify(keys)}`);
      }
      assert(keys.filter((key) => key === "backup").length === 1, `backup opened twice: ${JSON.stringify(keys)}`);

      await openWindowTab(page, "reports");
      let current = await page.evaluate(pageState);
      assert(current.pages.reports?.heading === "Project Reports", "reports surface was lost when switching windows");
      await openWindowTab(page, "exchange");
      current = await page.evaluate(pageState);
      assert(current.pages.exchange?.heading === "Import / Export", "exchange surface was lost when switching windows");
      await openWindowTab(page, "administration");
      current = await page.evaluate(pageState);
      assert(current.pages.administration?.heading === "Administration", "administration surface was lost when switching windows");
      await openWindowTab(page, "backup");
      current = await page.evaluate(pageState);
      assert(current.pages.backup?.heading === "Backup / Recovery", "backup surface was lost when switching windows");
      await capture(page, "08-four-windows");
      return { tabs: current.tabs.map((tab) => tab.key) };
    });

    await scenario("06", "بازبین منوی مدیریت را نمی‌بیند اما پنجره‌های پروژه را فقط خواندنی باز می‌کند", async () => {
      await loginAs(page, "Viewer");
      const shell = await page.evaluate(pageState);
      assert(!shell.menus.some((menu) => menu.id === "administration"), `viewer sees administration: ${JSON.stringify(shell.menus)}`);

      await openViaMenu(page, "tools", "tools.backup", "[data-backup-page]", "viewer backup window");
      const backup = await page.evaluate(pageState);
      assert(backup.activeMenu === "backup", `viewer active window ${backup.activeMenu}`);
      assert(backup.backupCreateDisabled === true, "viewer backup capture must be disabled");

      await openViaMenu(page, "tools", "tools.reports.window", "[data-reports-page]", "viewer reports window", "tools.reports");
      const reports = await page.evaluate(pageState);
      assert(reports.activeMenu === "reports" && reports.pages.reports?.heading === "Project Reports", "viewer reports window did not open");
      await capture(page, "09-viewer-canonical");
      return { menus: shell.menus.map((menu) => menu.id), backupCreateDisabled: backup.backupCreateDisabled };
    });

    await scenario("07", "چیدمان فارسی راست‌به‌چپ در ۱۲۸۰×۷۲۰ از منوی کانونیک بدون نشان تجاری بیرونی", async () => {
      await loginAs(page, "Project administrator");
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await setLanguage(page, "fa");
      await openDesktopMenu(page, "tools");
      const tools = await page.evaluate(pageState);
      assert(tools.direction === "rtl", `direction ${tools.direction}`);
      const backupItem = tools.tools.find((item) => item.id === "tools.backup");
      assert(backupItem?.label === "پشتیبان‌گیری / بازیابی پروژه…", `Persian backup label ${backupItem?.label}`);
      await capture(page, "10-persian-tools");

      await clickDesktopItem(page, "tools.import-export");
      await page.waitForSelector("[data-exchange-page] .cp-register-toolbar strong", "Persian exchange window");
      await sleep(700);
      const exchange = await page.evaluate(pageState);
      assert(exchange.pages.exchange?.heading === "ورود / خروجی", `Persian exchange heading ${exchange.pages.exchange?.heading}`);

      await openDesktopMenu(page, "administration");
      const adminState = await page.evaluate(pageState);
      const permissions = adminState.administration.find((item) => item.id === "admin.permissions");
      assert(permissions?.label === "ماتریس دسترسی…", `Persian permission label ${permissions?.label}`);
      await clickDesktopItem(page, "admin.recovery");
      await page.waitForSelector("[data-backup-page] .cp-register-toolbar strong", "Persian backup window");
      await sleep(700);
      const backup = await page.evaluate(pageState);
      assert(backup.direction === "rtl", `direction after restore ${backup.direction}`);
      assert(backup.pages.backup?.heading === "پشتیبان‌گیری / بازیابی", `Persian backup heading ${backup.pages.backup?.heading}`);
      assert(!/oracle|primavera|\bp6\b/i.test(backup.workspaceText), "canonical menu bar leaks third-party branding");
      await capture(page, "11-persian-workspace");
      return { direction: backup.direction, heading: backup.pages.backup?.heading };
    });

    // The content of the two Administration tabs whose data comes from the security
    // service runs last, and each in its own scenario, because this probe stops at
    // the first failing scenario: a defect in profile data must not switch off the
    // menu, window, tab-routing or layout evidence above it.
    await reportOnly("08", "تب Security Profiles فهرست پروفایل و شبکهٔ ۵۵ امتیازی pp. 61-67 را نشان می‌دهد", async () => {
      await openDesktopMenu(page, "administration");
      await clickDesktopItem(page, "admin.security");
      await page.waitForSelector("[data-administration-page] .cp-register-toolbar strong", "administration window on security profiles");
      await page.waitFor(
        `Boolean(document.querySelector("[data-administration-page] [data-admin-security-profile]") || document.querySelector("[data-administration-page] [data-admin-privilege], [data-admin-security-error], .cp-register-notice"))`,
        "security profile surface or its failure notice",
        20000,
      );
      const state = await page.evaluate(pageState);
      assert(state.pages.administration?.adminTab === "security", `security profiles landed on ${state.pages.administration?.adminTab} instead of the profile dialog`);
      assert(state.pages.administration?.securityProfiles.length >= 3, `security profile list shows ${JSON.stringify(state.pages.administration?.securityProfiles)}`);
      assert(
        state.pages.administration?.securityProfiles.some((name) => name.includes("Admin Superuser")),
        `shipped superuser profile missing from ${JSON.stringify(state.pages.administration?.securityProfiles)}`,
      );
      assert(
        state.pages.administration?.securityPrivileges === 55,
        `global privilege grid shows ${state.pages.administration?.securityPrivileges} options instead of the 55 documented on pp. 61-67`,
      );
      await capture(page, "12-administration-security-content");
      return {
        profiles: state.pages.administration?.securityProfiles.length ?? 0,
        privileges: state.pages.administration?.securityPrivileges ?? 0,
      };
    });

    // Admin > Users content (G57530-01 pp. 73-76): the account list, the Module
    // Access checkboxes of p. 60 and the per-module Count panel. Read-only here;
    // the write cycle runs under a test account created through Sign up.
    await reportOnly("09", "تب Users فهرست حساب‌ها، تیک‌های دسترسی ماژول و پنل شمارش را نشان می‌دهد", async () => {
      await openDesktopMenu(page, "administration");
      await clickDesktopItem(page, "admin.users");
      await page.waitForSelector("[data-administration-page] .cp-register-toolbar strong", "administration window on users");
      await page.waitFor(
        `Boolean(document.querySelector("[data-administration-page] [data-admin-user]") || document.querySelector("[data-administration-page] .cp-register-notice"))`,
        "user directory rows or its notice",
        20000,
      );
      const state = await page.evaluate(pageState);
      assert(state.pages.administration?.adminTab === "users", `users landed on ${state.pages.administration?.adminTab} instead of the account window`);
      assert(state.pages.administration?.userRows.length >= 1, `user directory lists ${JSON.stringify(state.pages.administration?.userRows)}`);
      assert(
        state.pages.administration?.userRows.some((row) => /\b(you|owner)\b/.test(row)),
        `no account is badged as the signed-in owner in ${JSON.stringify(state.pages.administration?.userRows)}`,
      );
      assert(
        state.pages.administration?.userModules === 2,
        `module access grid shows ${state.pages.administration?.userModules} environments instead of the Engineering and Enterprise modules CUBI ships`,
      );
      assert(
        state.pages.administration?.userCounts.length === 2,
        `count panel shows ${JSON.stringify(state.pages.administration?.userCounts)}`,
      );
      assert(
        state.pages.administration?.userCounts.every((row) => /^(Engineering|Enterprise): \d+/.test(row)),
        `count panel rows are not per-module totals: ${JSON.stringify(state.pages.administration?.userCounts)}`,
      );
      await capture(page, "13-administration-users-content");
      return {
        rows: state.pages.administration?.userRows.length ?? 0,
        modules: state.pages.administration?.userModules ?? 0,
        counts: state.pages.administration?.userCounts ?? [],
      };
    });

    assert(exceptions.length === 0, `browser exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);

    // The two content rows above report without aborting the run, so the verdict is
    // taken from what was recorded: any scenario that did not pass fails this run.
    const unsuccessful = scenarios.filter((item) => item.status !== "pass");
    assert(unsuccessful.length === 0, `scenarios did not pass: ${JSON.stringify(unsuccessful.map((item) => [item.id, String(item.error ?? "").slice(0, 160)]))}`);

    report.status = "pass";
    report.scenarioCount = scenarios.length;
  } catch (error) {
    report.status = "fail";
    report.error = String(error && error.stack ? error.stack : error);
    // An abort is a scenario of its own. Without it the stamp below sees only the checks that did
    // run and reports a green artifact for a run that never finished.
    scenarios.push({ id: "workspace-canonical-aborted", name: "the run reaches its teardown without throwing",
      status: "fail", at: new Date().toISOString(), error: report.error });
    throw error;
  } finally {
    if (witness) await witness.stop();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(evidenceDir, "workspace-canonical-v26.json"), `${JSON.stringify(report, null, 2)}\n`);
    copyFileSync(join(evidenceDir, "workspace-canonical-v26.json"), join(outDir, "workspace-canonical-v26.json"));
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
