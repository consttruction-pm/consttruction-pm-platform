#!/usr/bin/env node
/**
 * Browser E2E for the Version 26 project cost register (expenses and cost accounts).
 *
 * It drives the real local full-stack preview on project preview-rps-01 with
 * headless Chrome through the DevTools protocol. Every value is read from and
 * written to the real p6-cost-api.v1 HTTP routes and the SQLite preview
 * repository; no page fixture is injected and no API response is mocked.
 *
 * Scenarios cover the empty register, cost-account creation with parent links,
 * account copy and project default, expense creation and revision-guarded edit,
 * a stale write conflict, account delete guards, expense deletion, persistence
 * after a full page reload, viewer read-only authorization, the 1280x720
 * Persian right-to-left layout, and Help's "Cost Account in Use" dialog, where
 * "Select Replacement Account" moves the assignment off the account and carries
 * the register's Default marker, while the project record's own default account
 * is refused on both buttons because Help moves that pointer on the Defaults page.
 * The last scenario sets that pointer for real and follows it through the register: a new expense
 * takes it, an explicitly named account keeps its choice, stored expenses do not follow it when it moves
 * or when it names an account the P6 cost-account master holds but this register does not, and Help's
 * Clear leaves the next expense with no cost account at all.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<code commit> node e2e/expenses-v26.mjs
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
const outDir = join(artifactsDir, "expenses-v26");
const evidenceDir = join(
  artifactsDir,
  "..",
  "..",
  "..",
  "..",
  "docs",
  "workspace",
  "evidence",
  `expenses-v26-${evidenceDate}`,
);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const PROJECT = "preview-rps-01";
const stamp = Date.now().toString(36).toUpperCase();
const parentAccountId = `E2E-CA-${stamp}`;
const childAccountId = `E2E-CA-${stamp}-CONC`;
const expenseId = `E2E-EXP-${stamp}`;
const deletedExpenseId = `E2E-EXP-${stamp}-DEL`;
const defaultAccountId = `${parentAccountId}-DEF`;
const otherAccountId = `${parentAccountId}-OTH`;
const defaultExpenseId = `E2E-EXP-${stamp}-DEF`;
const explicitExpenseId = `E2E-EXP-${stamp}-EXPL`;
const clearedExpenseId = `E2E-EXP-${stamp}-CLR`;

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

const registerState = `(() => {
  const page = document.querySelector("[data-expenses-page]");
  const cells = (row) => [...row.querySelectorAll("td")].map((cell) => (cell.textContent || "").trim());
  const expenses = [...page?.querySelectorAll("[data-expense-row]") ?? []].map((row) => {
    const values = cells(row);
    return {
      id: row.dataset.expenseId,
      name: values[1],
      category: values[2],
      activity: values[3],
      account: values[4],
      date: values[5],
      planned: values[6],
      actual: values[7],
      remaining: values[8],
      currency: values[9],
      selected: row.classList.contains("is-selected"),
      edit: Boolean(page.querySelector('[data-expense-edit="' + row.dataset.expenseId + '"]')),
      remove: Boolean(page.querySelector('[data-expense-delete="' + row.dataset.expenseId + '"]')),
    };
  });
  const accounts = [...page?.querySelectorAll("[data-cost-account-row]") ?? []].map((row) => {
    const values = cells(row);
    return {
      id: row.dataset.costAccountId,
      default: Boolean(row.querySelector("[data-cost-account-default-badge]")),
      name: values[1],
      parent: values[2],
      description: values[3],
      revision: Number(values[4]),
      edit: Boolean(page.querySelector('[data-cost-account-edit="' + row.dataset.costAccountId + '"]')),
      copy: Boolean(page.querySelector('[data-cost-account-copy="' + row.dataset.costAccountId + '"]')),
      setDefault: Boolean(page.querySelector('button[data-cost-account-default="' + row.dataset.costAccountId + '"]')),
      remove: Boolean(page.querySelector('[data-cost-account-delete="' + row.dataset.costAccountId + '"]')),
    };
  });
  const form = page?.querySelector("[data-expense-form]");
  const accountForm = page?.querySelector("[data-cost-account-form]");
  return {
    activeMenu: document.querySelector(".cp-workspace")?.dataset.activeMenu ?? null,
    heading: page?.querySelector(":scope > .cp-register-toolbar strong")?.textContent?.trim() ?? null,
    accountsHeading: page?.querySelector("[data-cost-accounts-panel] > .cp-register-toolbar strong")?.textContent?.trim() ?? null,
    reading: (page?.textContent ?? "").includes("Reading project expenses"),
    empty: [...page?.querySelectorAll(".cp-calendar-empty") ?? []].map((item) => item.textContent.trim()),
    expenses,
    accounts,
    notice: page?.querySelector("[data-expense-notice]")
      ? { kind: page.querySelector("[data-expense-notice]").dataset.state, text: page.querySelector("[data-expense-notice]").textContent.trim() }
      : null,
    newExpense: Boolean(page?.querySelector('[data-expense-action="new"]')),
    newAccount: Boolean(page?.querySelector('[data-cost-account-action="new"]')),
    expenseForm: form ? {
      id: form.querySelector('input[name="expense-id"]')?.value ?? null,
      readonly: Boolean(form.querySelector('input[name="expense-id"]')?.hasAttribute("readonly")),
      name: form.querySelector('input[name="expense-name"]')?.value ?? null,
      category: form.querySelector('select[name="expense-category"]')?.value ?? null,
      account: form.querySelector('select[name="cost-account-id"]')?.value ?? null,
      planned: form.querySelector('input[name="planned-cost"]')?.value ?? null,
      actual: form.querySelector('input[name="actual-cost"]')?.value ?? null,
      currency: form.querySelector('input[name="currency"]')?.value ?? null,
    } : null,
    accountForm: accountForm ? {
      id: accountForm.querySelector('input[name="account-id"]')?.value ?? null,
      readonly: Boolean(accountForm.querySelector('input[name="account-id"]')?.hasAttribute("readonly")),
      name: accountForm.querySelector('input[name="account-name"]')?.value ?? null,
      parent: accountForm.querySelector('select[name="parent-account-id"]')?.value ?? null,
      isDefault: Boolean(accountForm.querySelector('input[name="account-default"]')?.checked),
    } : null,
    page: Boolean(page),
  };
})()`;

async function capture(page, name) {
  const file = `expenses-v26/${name}.png`;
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

async function setCheckbox(page, selector, checked) {
  const changed = await page.evaluate(`(() => {
    const element = document.querySelector(${JSON.stringify(selector)});
    if (!element) return false;
    element.checked = ${checked};
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
    return true;
  })()`);
  assert(changed, `checkbox target not found: ${selector}`);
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
  await sleep(600);
}

async function openExpenses(page) {
  await openMenu(page, "expenses", "[data-expenses-page] .cp-register-toolbar", "expenses panel");
  await page.waitFor(
    `(() => {
      const page = document.querySelector("[data-expenses-page]");
      return Boolean(page) && !page.textContent.includes("Reading project expenses") && !page.textContent.includes("Reading cost accounts");
    })()`,
    "expense register settled",
  );
  await sleep(400);
}

function costUrl(suffix) {
  return `/api/projects/${PROJECT}/cost${suffix}`;
}

// Moving the project's default cost account is a project-metadata write (Help's Defaults page, pages.txt
// :14018-14032): it carries the settings revision and the route reads name and description with
// payload.get (:11487-11491), so both are resent rather than blanked.
const projectPath = `/api/projects/${PROJECT}`;

async function readProject(page) {
  const answer = await api(page, "GET", projectPath);
  assert(answer.status === 200, `project read status ${answer.status}`);
  return answer.body.project;
}

async function setProjectDefault(page, accountId) {
  const before = await readProject(page);
  const answer = await api(page, "PATCH", projectPath, {
    name: before.name,
    description: before.description,
    expected_revision: before.settings_revision,
    default_cost_account_id: accountId,
  });
  assert(
    answer.status === 200,
    `project default ${JSON.stringify(accountId)} -> ${answer.status} ${JSON.stringify(answer.body)}`,
  );
  return answer.body.project;
}

// update_project validates default_cost_account_id against the P6 cost-account master
// (application/project_lifecycle.py:1275-1289 -> p6_cost_account_repository.py:144-158), keyed by tenant,
// project and project revision - not against the Expenses register. That guard belongs to another register
// and this harness does not relax it, so a witness that needs the pointer names the account in both lists.
async function mirrorInCostMaster(page, accountId, name) {
  const answer = await api(page, "POST", `/api/projects/${PROJECT}/p6/cost-accounts`, {
    account_id: accountId,
    name,
  });
  assert(answer.status === 200, `p6 cost-account mirror ${answer.status} ${JSON.stringify(answer.body)}`);
  return answer.body;
}

async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json", "Idempotency-Key": "e2e-cost-" + Math.random().toString(36).slice(2) },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    return { status: response.status, body: await response.json() };
  })()`, { awaitPromise: true });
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
  await sleep(1400);
  await setLanguage(page, "en");
}

async function createAccount(page, id, name, description, parent, isDefault) {
  await page.click('[data-cost-account-action="new"]');
  await page.waitForSelector("[data-cost-account-form]", "cost account form");
  await page.setInput('[data-cost-account-form] input[name="account-id"]', id);
  await page.setInput('[data-cost-account-form] input[name="account-name"]', name);
  await page.setInput('[data-cost-account-form] input[name="account-description"]', description);
  if (parent) await page.setSelect('[data-cost-account-form] select[name="parent-account-id"]', parent);
  if (isDefault) await setCheckbox(page, '[data-cost-account-form] input[name="account-default"]', true);
  await page.click('[data-cost-account-form] button[type="submit"]');
  await page.waitFor(
    `document.querySelector('[data-expense-notice][data-state="ok"]')?.textContent?.includes("Cost account saved.") ?? false`,
    `cost account saved notice for ${id}`,
  );
  await page.waitForSelector(`[data-cost-account-row][data-cost-account-id="${id}"]`, `cost account row ${id}`);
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
    contract: "cubi-expenses-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    evidenceCommitSha,
    capturedAt: new Date().toISOString(),
    parentAccountId,
    childAccountId,
    expenseId,
    deletedExpenseId,
    scenarios,
    screenshots,
    exceptions,
    consoleErrors,
    apiFailures,
  };

  try {
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await loginAs(page, "Planner");
    await openExpenses(page);

    await scenario("01", "فهرست هزینهٔ خالی، حساب‌های خالی و فرم‌های مجاز برای Planner نمایش داده می‌شود", async () => {
      const state = await page.evaluate(registerState);
      assert(state.page, "the expenses page is missing");
      assert(state.activeMenu === "expenses", `active menu is ${state.activeMenu}`);
      assert(state.heading === "Project Expenses", `expense heading is ${state.heading}`);
      assert(state.accountsHeading === "Cost Accounts", `account heading is ${state.accountsHeading}`);
      assert(state.expenses.length === 0, `register starts with ${state.expenses.length} expenses`);
      assert(state.accounts.length === 0, `register starts with ${state.accounts.length} accounts`);
      assert(state.empty.some((text) => /No project expenses are stored/.test(text)), `expense empty copy ${JSON.stringify(state.empty)}`);
      assert(state.empty.some((text) => /No cost accounts are stored/.test(text)), `account empty copy ${JSON.stringify(state.empty)}`);
      assert(state.newExpense && state.newAccount, "planner cannot open the register forms");
      const expenses = await api(page, "GET", costUrl("/expenses"));
      const accounts = await api(page, "GET", costUrl("/accounts"));
      assert(expenses.status === 200 && expenses.body.expenses.length === 0, `server expenses ${JSON.stringify(expenses.body)}`);
      assert(accounts.status === 200 && accounts.body.cost_accounts.length === 0, `server accounts ${JSON.stringify(accounts.body)}`);
      await capture(page, "01-empty-register");
      return { expenses: 0, accounts: 0 };
    });

    await scenario("02", "ایجاد حساب هزینهٔ والد به‌عنوان پیش‌فرض پروژه با نسخهٔ ۱", async () => {
      await createAccount(page, parentAccountId, "E2E civil works", "Parent cost account", null, true);
      const state = await page.evaluate(registerState);
      const row = state.accounts.find((item) => item.id === parentAccountId);
      assert(row, `created account missing: ${JSON.stringify(state.accounts)}`);
      assert(row.revision === 1 && row.default === true && row.parent === "—", `account row ${JSON.stringify(row)}`);
      const stored = await api(page, "GET", costUrl(`/accounts/${encodeURIComponent(parentAccountId)}`));
      assert(stored.status === 200 && stored.body.revision === 1 && stored.body.is_default === true, `stored account ${JSON.stringify(stored.body)}`);
      await capture(page, "02-parent-account");
      return { row, stored: stored.body };
    });

    await scenario("03", "حساب فرزند با ارجاع والد ساخته می‌شود و والد در ستون حساب والد نمایش داده می‌شود", async () => {
      await createAccount(page, childAccountId, "E2E concrete", "Child account", parentAccountId, false);
      const state = await page.evaluate(registerState);
      const row = state.accounts.find((item) => item.id === childAccountId);
      assert(row, `child account missing: ${JSON.stringify(state.accounts)}`);
      assert(row.parent === parentAccountId && row.default === false, `child row ${JSON.stringify(row)}`);
      const stored = await api(page, "GET", costUrl(`/accounts/${encodeURIComponent(childAccountId)}`));
      assert(stored.body.parent_account_id === parentAccountId, `stored child ${JSON.stringify(stored.body)}`);
      await capture(page, "03-child-account");
      return { row, stored: stored.body };
    });

    await scenario("04", "کپی حساب هزینه یک حساب مستقل بدون پیش‌فرض می‌سازد", async () => {
      await page.click(`[data-cost-account-copy="${childAccountId}"]`);
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="ok"]')?.textContent?.includes("Cost account copied.") ?? false`,
        "cost account copied notice",
      );
      await sleep(500);
      const state = await page.evaluate(registerState);
      assert(state.accounts.length === 3, `accounts after copy: ${JSON.stringify(state.accounts)}`);
      const server = await api(page, "GET", costUrl("/accounts"));
      const copies = server.body.cost_accounts.filter((item) => item.account_id.startsWith(`${childAccountId}-COPY-`));
      assert(copies.length === 1, `stored copies ${JSON.stringify(server.body.cost_accounts)}`);
      assert(copies[0].is_default === false && copies[0].parent_account_id === parentAccountId, `copied account ${JSON.stringify(copies[0])}`);
      assert(copies[0].name === "E2E concrete copy", `copied name ${copies[0].name}`);
      await capture(page, "04-copied-account");
      return { accounts: state.accounts.length, copy: copies[0] };
    });

    await scenario("05", "تعیین پیش‌فرض به حساب فرزند، پیش‌فرض والد را پاک می‌کند و نسخهٔ والد را افزایش می‌دهد", async () => {
      await page.click(`button[data-cost-account-default="${childAccountId}"]`);
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="ok"]')?.textContent?.includes("Default cost account updated.") ?? false`,
        "default account notice",
      );
      await sleep(500);
      const state = await page.evaluate(registerState);
      const child = state.accounts.find((item) => item.id === childAccountId);
      const parent = state.accounts.find((item) => item.id === parentAccountId);
      assert(child?.default === true, `child default ${JSON.stringify(child)}`);
      assert(parent?.default === false && parent?.revision === 2, `parent after default ${JSON.stringify(parent)}`);
      const stored = await api(page, "GET", costUrl(`/accounts/${encodeURIComponent(childAccountId)}`));
      assert(stored.body.is_default === true && stored.body.revision === 2, `stored child default ${JSON.stringify(stored.body)}`);
      await capture(page, "05-default-account");
      return { child, parent };
    });

    await scenario("06", "ایجاد هزینه از فرم با حساب هزینه، نوع تعهد و مبالغ دو رقم اعشار", async () => {
      await page.click('[data-expense-action="new"]');
      await page.waitForSelector("[data-expense-form]", "expense form");
      await page.setInput('[data-expense-form] input[name="expense-id"]', expenseId);
      await page.setInput('[data-expense-form] input[name="expense-name"]', "E2E concrete pump");
      await page.setInput('[data-expense-form] select[name="expense-category"]', "equipment");
      await page.setSelect('[data-expense-form] select[name="cost-account-id"]', childAccountId);
      await page.setInput('[data-expense-form] input[name="expense-date"]', "2026-10-05");
      await page.setSelect('[data-expense-form] select[name="accrual-type"]', "START");
      await page.setInput('[data-expense-form] input[name="planned-cost"]', "1250.50");
      await page.setInput('[data-expense-form] input[name="actual-cost"]', "500.00");
      await page.setInput('[data-expense-form] input[name="remaining-cost"]', "750.50");
      await page.click('[data-expense-form] button[type="submit"]');
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="ok"]')?.textContent?.includes("Expense saved.") ?? false`,
        "expense saved notice",
      );
      await page.waitForSelector(`[data-expense-row][data-expense-id="${expenseId}"]`, "expense row");
      await sleep(400);
      const state = await page.evaluate(registerState);
      const row = state.expenses.find((item) => item.id === expenseId);
      assert(row, `created expense missing: ${JSON.stringify(state.expenses)}`);
      assert(row.category === "equipment" && row.account === `${childAccountId} E2E concrete`, `expense row ${JSON.stringify(row)}`);
      assert(row.planned === "1250.50" && row.actual === "500.00" && row.remaining === "750.50" && row.currency === "USD", `expense amounts ${JSON.stringify(row)}`);
      const stored = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(expenseId)}`));
      assert(stored.status === 200 && stored.body.revision === 1, `stored expense ${JSON.stringify(stored.body)}`);
      assert(stored.body.cost_account_id === childAccountId && stored.body.accrual_type === "START", `stored expense refs ${JSON.stringify(stored.body)}`);
      await capture(page, "06-created-expense");
      return { row, stored: stored.body };
    });

    await scenario("07", "ویرایش هزینه نسخهٔ ۲ می‌سازد و نوشتن کهنه 409 می‌گیرد", async () => {
      await page.click(`[data-expense-edit="${expenseId}"]`);
      await page.waitForSelector("[data-expense-form] input[name=expense-id][readonly]", "expense edit form");
      await page.setInput('[data-expense-form] input[name="expense-name"]', "E2E concrete pump revised");
      await page.setInput('[data-expense-form] input[name="actual-cost"]', "600.00");
      await page.click('[data-expense-form] button[type="submit"]');
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="ok"]')?.textContent?.includes("Expense saved.") ?? false`,
        "expense edit notice",
      );
      await sleep(500);
      let state = await page.evaluate(registerState);
      let row = state.expenses.find((item) => item.id === expenseId);
      assert(row?.actual === "600.00", `edited expense row ${JSON.stringify(row)}`);
      const stored = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(expenseId)}`));
      assert(stored.body.revision === 2 && stored.body.name === "E2E concrete pump revised", `stored edited expense ${JSON.stringify(stored.body)}`);

      const stale = await api(page, "PATCH", costUrl(`/expenses/${encodeURIComponent(expenseId)}`), {
        expense_id: expenseId,
        name: "Stale overwrite",
        category: "equipment",
        currency: "USD",
        planned_amount: "1.00",
        expected_revision: 1,
      });
      assert(stale.status === 409, `stale expense update status ${stale.status}`);
      assert(stale.body.code === "COST_REVISION_CONFLICT", `stale expense code ${stale.body.code}`);
      state = await page.evaluate(registerState);
      row = state.expenses.find((item) => item.id === expenseId);
      assert(row?.name === "E2E concrete pump revised" && row?.actual === "600.00", `row after conflict ${JSON.stringify(row)}`);
      await capture(page, "07-expense-revision-conflict");
      return { row, conflict: stale.body.code, stored: stored.body };
    });

    await scenario("08", "حذف حساب در حال استفاده و حساب دارای فرزند با 409 مسدود می‌شود", async () => {
      await page.click(`[data-cost-account-delete="${childAccountId}"]`);
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="error"]')?.textContent?.includes("COST_ACCOUNT_IN_USE") ?? false`,
        "account in-use notice",
      );
      await sleep(400);
      let state = await page.evaluate(registerState);
      assert(state.accounts.some((item) => item.id === childAccountId), "in-use account disappeared from the register");

      await page.click(`[data-cost-account-delete="${parentAccountId}"]`);
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="error"]')?.textContent?.includes("COST_ACCOUNT_HAS_CHILDREN") ?? false`,
        "account has-children notice",
      );
      await sleep(400);
      state = await page.evaluate(registerState);
      assert(state.accounts.some((item) => item.id === parentAccountId), "parent account disappeared from the register");
      const denied = await api(page, "DELETE", costUrl(`/accounts/${encodeURIComponent(childAccountId)}`), { expected_revision: 2 });
      assert(denied.status === 409 && denied.body.code === "COST_ACCOUNT_IN_USE", `direct in-use delete ${JSON.stringify(denied)}`);
      await capture(page, "08-account-delete-guards");
      return { inUse: denied.body.code };
    });

    await scenario("09", "حذف هزینه با نسخهٔ جاری انجام می‌شود و ردیف از فهرست و سرور حذف می‌شود", async () => {
      await page.click('[data-expense-action="new"]');
      await page.waitForSelector("[data-expense-form]", "second expense form");
      await page.setInput('[data-expense-form] input[name="expense-id"]', deletedExpenseId);
      await page.setInput('[data-expense-form] input[name="expense-name"]', "E2E temporary expense");
      await page.setInput('[data-expense-form] input[name="planned-cost"]', "10.00");
      await page.click('[data-expense-form] button[type="submit"]');
      await page.waitForSelector(`[data-expense-row][data-expense-id="${deletedExpenseId}"]`, "temporary expense row");
      await sleep(400);

      await page.click(`[data-expense-delete="${deletedExpenseId}"]`);
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="ok"]')?.textContent?.includes("Expense deleted.") ?? false`,
        "expense deleted notice",
      );
      await sleep(500);
      const state = await page.evaluate(registerState);
      assert(!state.expenses.some((item) => item.id === deletedExpenseId), `deleted expense still listed: ${JSON.stringify(state.expenses)}`);
      assert(state.expenses.some((item) => item.id === expenseId), "the remaining expense disappeared");
      const gone = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(deletedExpenseId)}`));
      assert(gone.status === 404, `deleted expense read status ${gone.status}`);
      await capture(page, "09-deleted-expense");
      return { remaining: state.expenses.length, readStatus: gone.status };
    });

    await scenario("10", "پس از بارگذاری کامل صفحه، هزینه‌ها، حساب‌ها و پیش‌فرض حفظ می‌شوند", async () => {
      await page.navigate(`${baseUrl}/app?project=preview-rps-01&view=visual`, "#cp-activity-grid tbody tr[data-activity-id]", "workspace reload");
      await sleep(1200);
      await openExpenses(page);
      await sleep(500);
      const state = await page.evaluate(registerState);
      const row = state.expenses.find((item) => item.id === expenseId);
      assert(row?.name === "E2E concrete pump revised" && row?.actual === "600.00", `expense after reload ${JSON.stringify(row)}`);
      assert(state.accounts.length === 3, `accounts after reload ${JSON.stringify(state.accounts)}`);
      const child = state.accounts.find((item) => item.id === childAccountId);
      assert(child?.default === true && child?.revision === 2, `default after reload ${JSON.stringify(child)}`);
      await capture(page, "10-persisted-after-reload");
      return { row, accounts: state.accounts.length };
    });

    await scenario("11", "نقش Viewer فقط می‌خواند: بدون دکمهٔ نوشتن و پاسخ مستقیم 403", async () => {
      await loginAs(page, "Viewer");
      await openExpenses(page);
      await sleep(500);
      let state = await page.evaluate(registerState);
      assert(state.expenses.some((item) => item.id === expenseId), `viewer register ${JSON.stringify(state.expenses)}`);
      assert(!state.newExpense && !state.newAccount, "viewer received a register write button");
      assert(state.expenses.every((item) => !item.edit && !item.remove), "viewer received an expense write action");
      assert(state.accounts.every((item) => !item.edit && !item.copy && !item.setDefault && !item.remove), "viewer received a cost account write action");
      const denied = await api(page, "POST", costUrl("/expenses"), {
        expense_id: `${expenseId}-VIEWER`,
        name: "Viewer must not write",
        category: "other",
        currency: "USD",
        planned_amount: "1.00",
      });
      assert(denied.status === 403, `viewer expense create status ${denied.status}`);
      assert(denied.body.code === "COST_PERMISSION_DENIED", `viewer expense create code ${denied.body.code}`);
      const deniedAccount = await api(page, "POST", costUrl("/accounts"), {
        account_id: `${parentAccountId}-VIEWER`,
        name: "Viewer must not write",
      });
      assert(deniedAccount.status === 403, `viewer account create status ${deniedAccount.status}`);
      assert(deniedAccount.body.code === "COST_PERMISSION_DENIED", `viewer account create code ${deniedAccount.body.code}`);
      state = await page.evaluate(registerState);
      assert(state.expenses.length === 1 && state.accounts.length === 3, `viewer write leaked ${state.expenses.length}/${state.accounts.length}`);
      await capture(page, "11-viewer-denied");
      return { expenseStatus: denied.status, accountStatus: deniedAccount.status };
    });

    await scenario("12", "فهرست هزینه در 1280×720 فارسی، راست‌به‌چپ و بدون بریدگی رندر می‌شود", async () => {
      await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
      await setLanguage(page, "fa");
      await sleep(700);
      const layout = await page.evaluate(`(() => {
        const rect = (element) => {
          if (!element) return null;
          const bounds = element.getBoundingClientRect();
          return { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height };
        };
        const page = document.querySelector("[data-expenses-page]");
        const accountPanel = page?.querySelector("[data-cost-accounts-panel]");
        return {
          innerWidth,
          innerHeight,
          direction: getComputedStyle(document.querySelector(".cp-workspace") || document.body).direction,
          heading: page?.querySelector(":scope > .cp-register-toolbar strong")?.textContent?.trim() ?? null,
          toolbar: rect(page?.querySelector(":scope > .cp-register-toolbar")),
          panel: rect(page),
          accountPanel: rect(accountPanel),
          table: rect(page?.querySelector(".cp-register-table-wrap")),
          rows: page?.querySelectorAll("[data-expense-row]").length ?? 0,
          accountRows: page?.querySelectorAll("[data-cost-account-row]").length ?? 0,
        };
      })()`);
      assert(layout.direction === "rtl", `workspace direction ${layout.direction}`);
      assert(layout.heading === "هزینه‌های پروژه", `Persian expense heading ${layout.heading}`);
      assert(layout.toolbar && layout.toolbar.width > 0, "the expense toolbar has no layout box at 1280x720");
      assert(layout.accountPanel && layout.accountPanel.height > 0, "the cost account panel has no layout box at 1280x720");
      assert(layout.table && layout.table.width > 0, "the expense table has no layout box at 1280x720");
      assert(layout.rows === 1 && layout.accountRows === 3, `rows at 1280x720: ${layout.rows}/${layout.accountRows}`);
      assert(layout.toolbar.x >= 0 && layout.toolbar.x + layout.toolbar.width <= layout.innerWidth + 1, `toolbar overflows: ${JSON.stringify(layout.toolbar)}`);
      assert(layout.table.x >= 0 && layout.table.x + layout.table.width <= layout.innerWidth + 1, `table overflows: ${JSON.stringify(layout.table)}`);
      await capture(page, "12-expenses-1280x720-fa");
      return layout;
    });

    await scenario("13", "دیالوگ «حساب در حال استفاده»: نشان پیش‌فرض با ادغام منتقل می‌شود و اشارهٔ پروژه رد می‌شود", async () => {
      // Two different rows answer the word "default" here, and Help only knows one of them. The register
      // keeps its own Default marker on project_cost_account.is_default (:13959-13964 shows no per-account
      // default field, so this is CUBI's representation); the project record's default_cost_account_id is
      // the Defaults-page value Help really describes (:14018-14032, :35739-35749).
      await loginAs(page, "Project administrator");
      await openExpenses(page);
      await sleep(500);
      const listed = await api(page, "GET", costUrl("/accounts"));
      const copyAccount = listed.body.cost_accounts.find((item) => item.account_id.startsWith(`${childAccountId}-COPY-`));
      assert(copyAccount, `copied account missing from ${JSON.stringify(listed.body.cost_accounts)}`);

      // Moving the project pointer is a project-metadata write; see the shared helpers above costUrl.

      const dialogState = `(() => {
        const dialog = document.querySelector("[data-cost-usage-dialog]");
        const note = (selector) => Boolean(dialog?.querySelector(selector));
        const button = (selector) => {
          const element = dialog?.querySelector(selector);
          return element
            ? { present: true, disabled: element.hasAttribute("disabled") }
            : { present: false, disabled: true };
        };
        return {
          account: dialog?.querySelector("[data-cost-usage-account]")?.textContent?.trim() ?? null,
          counts: dialog?.querySelector("[data-cost-usage-counts]")?.textContent?.trim() ?? null,
          defaultNote: note("[data-cost-usage-default]"),
          markerNote: note("[data-cost-usage-marker]"),
          childrenNote: note("[data-cost-usage-children]"),
          replacements: [...(dialog?.querySelectorAll("[data-cost-merge-replacement] option") ?? [])]
            .map((option) => option.value)
            .filter(Boolean),
          merge: button("[data-cost-account-merge]"),
          deleteAnyway: button("[data-cost-account-delete-anyway]"),
          cancel: note("[data-cost-usage-cancel]"),
        };
      })()`;
      const openDialog = 'Boolean(document.querySelector("[data-cost-usage-dialog]"))';
      const closedDialog = 'document.querySelector("[data-cost-usage-dialog]") === null';
      const inUseCounts = "Activities: 0 · Expenses: 1 · Budget lines: 0 · Child accounts: 0";

      // Act 1 - the register's own marker rides along with the merge. The account still holds the only
      // expense, so Help's dialog is the way to the merge (:13975-13980), and the merged row is the one
      // the marker would otherwise have been deleted with.
      await page.click(`[data-cost-account-delete="${childAccountId}"]`);
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="error"]')?.textContent?.includes("COST_ACCOUNT_IN_USE") ?? false`,
        "child in-use notice",
      );
      await sleep(400);
      let dialog = await page.evaluate(dialogState);
      assert(dialog.account === childAccountId, `dialog account ${JSON.stringify(dialog)}`);
      assert(dialog.counts === inUseCounts, `dialog counts ${dialog.counts}`);
      assert(
        dialog.defaultNote === false && dialog.markerNote === true && dialog.childrenNote === false,
        `act 1 dialog notes ${JSON.stringify(dialog)}`,
      );
      assert(
        dialog.replacements.includes(parentAccountId) && dialog.replacements.includes(copyAccount.account_id),
        `replacement choices ${JSON.stringify(dialog.replacements)}`,
      );
      assert(
        dialog.merge.present && !dialog.merge.disabled && dialog.deleteAnyway.present && !dialog.deleteAnyway.disabled && dialog.cancel,
        `act 1 dialog buttons ${JSON.stringify(dialog)}`,
      );
      await capture(page, "13-in-use-dialog-marker");

      // P6's second button is still the one CUBI refuses, so the marker note is not an invitation to drop
      // the row that names the money.
      await page.click(`[data-cost-account-delete-anyway="${childAccountId}"]`);
      await sleep(700);
      let state = await page.evaluate(registerState);
      assert(
        state.accounts.some((item) => item.id === childAccountId),
        "delete anyway removed an account in use",
      );
      assert(await page.evaluate(openDialog), "the in-use dialog closed on the refusal");

      await page.setSelect("[data-cost-merge-replacement]", copyAccount.account_id);
      await page.click(`[data-cost-account-merge="${childAccountId}"]`);
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="ok"]')?.textContent?.includes("Default marker moved to: ${copyAccount.account_id}") ?? false`,
        "merged notice naming the moved Default marker",
      );
      await sleep(700);
      state = await page.evaluate(registerState);
      assert(await page.evaluate(closedDialog), "the in-use dialog survived the merge");
      assert(state.accounts.length === 2, `accounts after act 1 ${JSON.stringify(state.accounts)}`);
      const copyRow = state.accounts.find((item) => item.id === copyAccount.account_id);
      assert(copyRow?.default === true && copyRow?.revision === 2, `replacement row after merge ${JSON.stringify(copyRow)}`);
      const movedRow = state.expenses.find((item) => item.id === expenseId);
      assert(
        movedRow?.account === `${copyAccount.account_id} ${copyAccount.name}`,
        `expense account cell after merge ${JSON.stringify(movedRow)}`,
      );
      const movedExpense = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(expenseId)}`));
      // Only the pointer moved: cost_account_repoint leaves the moved row's own revision alone, so a
      // concurrent expense editor is neither desynced nor silently overwritten.
      assert(
        movedExpense.body.cost_account_id === copyAccount.account_id && movedExpense.body.revision === 2,
        `expense after merge ${JSON.stringify(movedExpense.body)}`,
      );

      // Act 2 - the project's own pointer. Help changes it on the Defaults page (:14021-14026), so neither
      // dialog button may answer for it: the merge would rewrite a project row the cost register does not
      // own, and the delete would leave the project naming an account no register has any more.
      //
      // Writing the pointer takes the id to exist in the P6 cost-account master, not merely in the Expenses
      // register (see mirrorInCostMaster above the scenarios), so the witness names the same account in both
      // registers and the split is recorded as a finding rather than worked around in the product.
      await mirrorInCostMaster(page, copyAccount.account_id, copyAccount.name);
      const pointed = await setProjectDefault(page, copyAccount.account_id);
      assert(pointed.default_cost_account_id === copyAccount.account_id, `project pointer ${JSON.stringify(pointed)}`);
      const usage = await api(page, "GET", costUrl(`/accounts/${encodeURIComponent(copyAccount.account_id)}/usage`));
      assert(usage.status === 200, `usage status ${usage.status}`);
      assert(
        usage.body.in_use === true && usage.body.expenses === 1 && usage.body.activities === 0,
        `usage before the pointer refusal ${JSON.stringify(usage.body)}`,
      );
      assert(
        usage.body.is_project_default === true && usage.body.is_register_default === true,
        `usage flags on the pointer ${JSON.stringify(usage.body)}`,
      );
      await page.click(`[data-cost-account-delete="${copyAccount.account_id}"]`);
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="error"]')?.textContent?.includes("COST_ACCOUNT_IS_PROJECT_DEFAULT") ?? false`,
        "project-default refusal notice",
      );
      await sleep(400);
      dialog = await page.evaluate(dialogState);
      assert(
        dialog.account === copyAccount.account_id && dialog.defaultNote === true && dialog.markerNote === true,
        `act 2 dialog notes ${JSON.stringify(dialog)}`,
      );
      assert(dialog.counts === inUseCounts, `act 2 dialog counts ${dialog.counts}`);
      assert(dialog.merge.present && dialog.merge.disabled, `project default still offered a merge ${JSON.stringify(dialog.merge)}`);
      assert(
        dialog.deleteAnyway.present && dialog.deleteAnyway.disabled,
        `project default still offered a delete ${JSON.stringify(dialog.deleteAnyway)}`,
      );
      await capture(page, "13-project-default-dialog");

      // The disabled buttons are not the only guard; both writes are refused on the route too.
      const refusedMerge = await api(page, "POST", costUrl(`/accounts/${encodeURIComponent(copyAccount.account_id)}/merge`), {
        replacement_account_id: parentAccountId,
        expected_revision: 2,
        reason: "must not move a project pointer",
      });
      assert(refusedMerge.status === 409, `pointer merge status ${refusedMerge.status}`);
      assert(
        refusedMerge.body.code === "COST_ACCOUNT_IS_PROJECT_DEFAULT",
        `pointer merge code ${JSON.stringify(refusedMerge.body)}`,
      );
      const refusedDelete = await api(page, "DELETE", costUrl(`/accounts/${encodeURIComponent(copyAccount.account_id)}`), {
        expected_revision: 2,
      });
      assert(refusedDelete.status === 409, `pointer delete status ${refusedDelete.status}`);
      assert(
        refusedDelete.body.code === "COST_ACCOUNT_IS_PROJECT_DEFAULT",
        `pointer delete code ${JSON.stringify(refusedDelete.body)}`,
      );
      const survivor = await api(page, "GET", costUrl(`/accounts/${encodeURIComponent(copyAccount.account_id)}`));
      assert(
        survivor.body.revision === 2 && survivor.body.is_default === true,
        `pointer account after refusals ${JSON.stringify(survivor.body)}`,
      );
      const stillAttributed = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(expenseId)}`));
      assert(
        stillAttributed.body.cost_account_id === copyAccount.account_id,
        `refusal left the expense unattributed ${JSON.stringify(stillAttributed.body)}`,
      );
      await page.click("[data-cost-usage-cancel]");
      await page.waitFor(`document.querySelector("[data-cost-usage-dialog]") === null`, "cancelled in-use dialog");

      // Act 3 - Help's "Clear: Removes the default cost account assignment from the project" (:35749) is
      // the way out of the blocked dialog, and a default only ever applies to rows added after it
      // (:14019-14020, :14030-14032), so the stored expense keeps its account.
      const cleared = await setProjectDefault(page, "");
      assert(cleared.default_cost_account_id === "", `cleared pointer ${JSON.stringify(cleared)}`);
      const untouched = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(expenseId)}`));
      assert(
        untouched.body.cost_account_id === copyAccount.account_id && untouched.body.revision === 2,
        `existing expense after the default moved ${JSON.stringify(untouched.body)}`,
      );
      await page.click(`[data-cost-account-delete="${copyAccount.account_id}"]`);
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="error"]')?.textContent?.includes("COST_ACCOUNT_IN_USE") ?? false`,
        "unblocked in-use notice",
      );
      await sleep(400);
      dialog = await page.evaluate(dialogState);
      assert(
        dialog.defaultNote === false && dialog.markerNote === true,
        `act 3 dialog notes ${JSON.stringify(dialog)}`,
      );
      assert(
        dialog.merge.present && !dialog.merge.disabled && dialog.deleteAnyway.present && !dialog.deleteAnyway.disabled,
        `cleared pointer left the dialog blocked ${JSON.stringify(dialog)}`,
      );
      await capture(page, "13-in-use-dialog-unblocked");
      await page.setSelect("[data-cost-merge-replacement]", parentAccountId);
      await page.click(`[data-cost-account-merge="${copyAccount.account_id}"]`);
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="ok"]')?.textContent?.includes("Default marker moved to: ${parentAccountId}") ?? false`,
        "second merged notice naming the moved Default marker",
      );
      await sleep(700);
      state = await page.evaluate(registerState);
      assert(
        state.accounts.length === 1
          && state.accounts[0].id === parentAccountId
          && state.accounts[0].default === true,
        `register after the second merge ${JSON.stringify(state.accounts)}`,
      );
      const finalRow = state.expenses.find((item) => item.id === expenseId);
      assert(finalRow?.account === `${parentAccountId} E2E civil works`, `final expense cell ${JSON.stringify(finalRow)}`);
      const parentAfter = await api(page, "GET", costUrl(`/accounts/${encodeURIComponent(parentAccountId)}`));
      assert(
        parentAfter.body.revision === 3 && parentAfter.body.is_default === true,
        `replacement account after the second merge ${JSON.stringify(parentAfter.body)}`,
      );
      const history = await api(page, "GET", costUrl(`/accounts/${encodeURIComponent(copyAccount.account_id)}/history`));
      assert(history.status === 200, `merged account history status ${history.status}`);
      const eventTypes = history.body.events.map((event) => event.event_type);
      assert(
        eventTypes.join(",") === "created,default_changed,merged",
        `merged account events ${JSON.stringify(history.body.events)}`,
      );
      assert(
        history.body.events.at(-1).reason?.includes(parentAccountId),
        `merged reason ${JSON.stringify(history.body.events.at(-1))}`,
      );
      const phantom = await api(page, "GET", costUrl("/accounts/CA-E2E-NEVER-EXISTED/usage"));
      assert(phantom.status === 404, `phantom usage status ${phantom.status}`);
      assert(
        phantom.body.code === "COST_ACCOUNT_NOT_FOUND",
        `phantom usage code ${JSON.stringify(phantom.body)}`,
      );
      const gone = await api(page, "DELETE", costUrl(`/accounts/${encodeURIComponent(copyAccount.account_id)}`), {
        expected_revision: 2,
      });
      assert(gone.body.code === "COST_ACCOUNT_NOT_FOUND", `delete of a merged account ${JSON.stringify(gone)}`);
      await capture(page, "13-cost-account-merged");
      return {
        usage: usage.body,
        refusal: refusedMerge.body.code,
        eventTypes,
        accounts: state.accounts.length,
        parentRevision: parentAfter.body.revision,
      };
    });

    await scenario("14", "حساب هزینهٔ پیش‌فرض پروژه فقط به هزینهٔ تازه اعمال می‌شود", async () => {
      // Help's Project Details / Defaults tab: "You can specify a project's default cost account. This cost
      // account will be used for resource assignments to activities and project expenses in the open project"
      // (pages.txt:14019-14020), and the note under it: "The default cost account is only used for new
      // resource assignments to activities and new project expenses. Changing this setting does not affect
      // existing resource assignments to activities or existing project expenses" (:14030-14032). "Clear"
      // (:35749) is the third state: no pointer, so nothing to apply.
      await loginAs(page, "Project administrator");
      await openExpenses(page);
      await sleep(500);
      await createAccount(page, defaultAccountId, "E2E default works", "Pointer target", null, false);
      await createAccount(page, otherAccountId, "E2E other works", "Pointer moved here", null, false);
      // Read-only snapshot of a row that predates this scenario (scenario 13 merged its account away), so
      // the "does not affect existing project expenses" half compares against what was really stored
      // instead of assuming a value from another scenario.
      const baseline = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(expenseId)}`));
      assert(baseline.status === 200, `baseline expense ${baseline.status}`);
      await mirrorInCostMaster(page, defaultAccountId, "E2E default works");
      const pointed = await setProjectDefault(page, defaultAccountId);
      assert(pointed.default_cost_account_id === defaultAccountId, `project pointer ${JSON.stringify(pointed)}`);

      const draftShape = `(() => {
        const form = document.querySelector("[data-expense-form]");
        return {
          account: form?.querySelector('select[name="cost-account-id"]')?.value ?? null,
          note: Boolean(form?.querySelector("[data-cost-default-source]")),
        };
      })()`;
      const blankExpense = (id, name, account) => ({
        expense_id: id,
        name,
        category: "material",
        currency: "USD",
        cost_account_id: account,
        expense_date: "2026-11-05",
        accrual_type: "START",
        planned_amount: "400.00",
        actual_amount: "100.00",
        remaining_amount: "300.00",
      });

      // Act 1 - the draft opens on the pointer, and the form says the value came from the project rather
      // than from the user. Help puts the setting on the Defaults page only (:14019-14020), so a prefill
      // that looked like an ordinary choice would read as a decision nobody made.
      await page.click('[data-expense-action="new"]');
      await page.waitForSelector("[data-expense-form]", "default-prefilled expense form");
      await sleep(600);
      let draft = await page.evaluate(draftShape);
      assert(draft.account === defaultAccountId && draft.note, `prefilled draft ${JSON.stringify(draft)}`);
      await page.setInput('[data-expense-form] input[name="expense-id"]', defaultExpenseId);
      await page.setInput('[data-expense-form] input[name="expense-name"]', "E2E prefilled expense");
      await page.setInput('[data-expense-form] input[name="planned-cost"]', "120.00");
      await page.setInput('[data-expense-form] input[name="actual-cost"]', "20.00");
      await page.setInput('[data-expense-form] input[name="remaining-cost"]', "100.00");
      await page.click('[data-expense-form] button[type="submit"]');
      await page.waitFor(
        `document.querySelector('[data-expense-notice][data-state="ok"]')?.textContent?.includes("Expense saved.") ?? false`,
        "prefilled expense saved",
      );
      await sleep(500);
      const prefilled = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(defaultExpenseId)}`));
      assert(prefilled.status === 200, `prefilled expense status ${prefilled.status}`);
      assert(
        prefilled.body.cost_account_id === defaultAccountId,
        `prefilled expense account ${JSON.stringify(prefilled.body)}`,
      );
      await capture(page, "14-default-prefilled-expense");

      // Act 2 - the server half, without the form's help: a row that names no account at all takes the
      // pointer, and a row that names one keeps it. The route is the only layer that can see both registers.
      const serverDefault = await api(page, "POST", costUrl("/expenses"), blankExpense(explicitExpenseId, "E2E server default", null));
      assert(serverDefault.status === 200, `server default status ${serverDefault.status} ${JSON.stringify(serverDefault.body)}`);
      assert(
        serverDefault.body.cost_account_id === defaultAccountId,
        `server applied no default ${JSON.stringify(serverDefault.body)}`,
      );
      const chosen = await api(page, "POST", costUrl("/expenses"), blankExpense(clearedExpenseId, "E2E explicit choice", otherAccountId));
      assert(chosen.status === 200, `explicit choice status ${chosen.status} ${JSON.stringify(chosen.body)}`);
      assert(
        chosen.body.cost_account_id === otherAccountId,
        `the default overrode an explicit choice ${JSON.stringify(chosen.body)}`,
      );

      // Act 3 - moving the pointer changes nothing that is already stored (:14031-14032).
      await mirrorInCostMaster(page, otherAccountId, "E2E other works");
      const moved = await setProjectDefault(page, otherAccountId);
      assert(moved.default_cost_account_id === otherAccountId, `moved pointer ${JSON.stringify(moved)}`);
      const stayed = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(defaultExpenseId)}`));
      assert(
        stayed.body.cost_account_id === defaultAccountId,
        `existing expense followed the pointer ${JSON.stringify(stayed.body)}`,
      );
      const alsoStayed = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(explicitExpenseId)}`));
      assert(
        alsoStayed.body.cost_account_id === defaultAccountId,
        `stored expense changed ${JSON.stringify(alsoStayed.body)}`,
      );

      // Act 4 - a pointer this register cannot name is no prefill and no attribution. The P6 master is
      // where the pointer is validated (see mirrorInCostMaster), so this state is reachable by design and
      // unit 15b left the two lists independent: inventing a register row to satisfy the pointer would add
      // an account nobody asked for.
      const ghostAccountId = `${parentAccountId}-GHOST`;
      await mirrorInCostMaster(page, ghostAccountId, "E2E master-only account");
      const ghosted = await setProjectDefault(page, ghostAccountId);
      assert(ghosted.default_cost_account_id === ghostAccountId, `ghost pointer ${JSON.stringify(ghosted)}`);
      await page.click('[data-expense-action="new"]');
      await page.waitForSelector("[data-expense-form]", "ghost-pointer expense form");
      await sleep(600);
      draft = await page.evaluate(draftShape);
      assert(
        draft.account !== ghostAccountId && draft.note === false,
        `a master-only pointer prefilled the draft ${JSON.stringify(draft)}`,
      );
      await page.click('[data-expense-form] [data-expense-action="cancel"]');
      await page.waitFor('document.querySelector("[data-expense-form]") === null', "cancelled ghost draft");
      const ghostPost = await api(
        page,
        "POST",
        costUrl("/expenses"),
        blankExpense(`${expenseId}-GHST`, "E2E ghost pointer", null),
      );
      assert(ghostPost.status === 200, `ghost pointer write ${ghostPost.status} ${JSON.stringify(ghostPost.body)}`);
      assert(
        ghostPost.body.cost_account_id === null,
        `the register gained an account from the pointer ${JSON.stringify(ghostPost.body)}`,
      );

      // Act 5 - Help's Clear (:35749): no pointer means no prefill and a blank stored account.
      const cleared = await setProjectDefault(page, "");
      assert(cleared.default_cost_account_id === "", `cleared pointer ${JSON.stringify(cleared)}`);
      await page.click('[data-expense-action="new"]');
      await page.waitForSelector("[data-expense-form]", "cleared-pointer expense form");
      await sleep(600);
      draft = await page.evaluate(draftShape);
      assert(draft.account === "" && !draft.note, `cleared draft ${JSON.stringify(draft)}`);
      await capture(page, "14-default-cleared-draft");
      const afterClear = await api(
        page,
        "POST",
        costUrl("/expenses"),
        blankExpense(`${expenseId}-CLR2`, "E2E after clear", null),
      );
      assert(afterClear.status === 200, `after-clear write ${afterClear.status}`);
      assert(
        afterClear.body.cost_account_id === null,
        `a cleared pointer still wrote an account ${JSON.stringify(afterClear.body)}`,
      );

      // The row that existed before this scenario never moved, wherever the pointer went (:14032).
      const untouched = await api(page, "GET", costUrl(`/expenses/${encodeURIComponent(expenseId)}`));
      assert(
        untouched.body.cost_account_id === baseline.body.cost_account_id,
        `pre-existing expense moved from ${baseline.body.cost_account_id} to ${JSON.stringify(untouched.body)}`,
      );
      return {
        pointer: pointed.default_cost_account_id,
        prefilled: prefilled.body.cost_account_id,
        serverDefault: serverDefault.body.cost_account_id,
        explicit: chosen.body.cost_account_id,
        afterMove: stayed.body.cost_account_id,
        ghostDraft: draft,
        afterClear: afterClear.body.cost_account_id,
        unchanged: untouched.body.cost_account_id,
      };
    });

    assert(exceptions.length === 0, `uncaught page exceptions: ${JSON.stringify(exceptions.slice(0, 3))}`);
    assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors.slice(0, 3))}`);
    assert(apiFailures.length === 0, `API 5xx responses: ${JSON.stringify(apiFailures.slice(0, 3))}`);
  } finally {
    if (witness) await witness.stop();
    report.finishedAt = new Date().toISOString();
    stampWitnessReport(report, scenarios);
    writeFileSync(join(outDir, "expenses-v26.json"), JSON.stringify(report, null, 2));
    writeFileSync(join(evidenceDir, "expenses-v26.json"), JSON.stringify(report, null, 2));
    page.cdp.close();
    chrome.cdp.close();
    await chrome.stop();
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
