import assert from "node:assert/strict";
import test from "node:test";

import type { ApiResult, ApiTransport, ProjectContext } from "./client.js";
import {
  COST_API_VERSION,
  buildCostAccountPayload,
  buildExpensePayload,
  copyCostAccount,
  deleteCostAccount,
  deleteExpense,
  fetchCostAccountUsage,
  fetchProjectDefaultCostAccount,
  loadCostAccounts,
  mergeCostAccount,
  parseCostAccountUsage,
  loadExpenses,
  mountWorkspaceExpensesPage,
  saveCostAccount,
  saveExpense,
  setDefaultCostAccount,
  type ExpenseInput,
} from "./workspace-expenses.js";

const CONTEXT: ProjectContext = { tenant_id: "t1", project_id: "project-1", revision: 4 };

const EXPENSE = {
  contract_version: COST_API_VERSION,
  expense_id: "EXP-100",
  name: "Concrete pump rental",
  category: "equipment",
  currency: "USD",
  activity_id: "A120",
  wbs_id: "WBS-2",
  cost_account_id: "CA-CIVIL",
  expense_date: "2026-10-01",
  accrual_type: "START",
  planned_amount: "1250.50",
  actual_amount: null,
  remaining_amount: "1250.50",
  at_completion_amount: null,
  vendor: null,
  auto_compute_actuals: false,
  note: null,
  revision: 3,
};

const ACCOUNT = {
  contract_version: COST_API_VERSION,
  account_id: "CA-CIVIL",
  name: "Civil works",
  parent_account_id: null,
  description: "Civil cost account",
  is_default: true,
  revision: 2,
};

type Calls = {
  gets: string[];
  posts: { path: string; request: unknown; idempotencyKey?: string }[];
  patches: { path: string; request: unknown }[];
  deletes: { path: string; request: unknown }[];
};

function calls(): Calls {
  return { gets: [], posts: [], patches: [], deletes: [] };
}

function transportWith(result: ApiResult<unknown>, log: Calls = calls()): ApiTransport {
  return {
    async get(path) {
      log.gets.push(path);
      return result as ApiResult<never>;
    },
    async post(path, request, _context, idempotencyKey) {
      log.posts.push({ path, request, idempotencyKey });
      return result as ApiResult<never>;
    },
    async patch(path, request) {
      log.patches.push({ path, request });
      return result as ApiResult<never>;
    },
    async delete(path, request) {
      log.deletes.push({ path, request });
      return result as ApiResult<never>;
    },
  };
}

function listEnvelope(key: "expenses" | "cost_accounts", items: readonly unknown[]) {
  return { contract_version: COST_API_VERSION, [key]: items };
}

function expenseInput(overrides: Partial<ExpenseInput> = {}): ExpenseInput {
  return {
    expenseId: "EXP-100",
    name: "Concrete pump rental",
    category: "equipment",
    activityId: "A120",
    wbsId: null,
    costAccountId: "CA-CIVIL",
    expenseDate: "2026-10-01",
    accrualType: "START",
    plannedCost: "1250.50",
    actualCost: null,
    remainingCost: "1250.50",
    vendor: null,
    autoComputeActuals: false,
    currency: "USD",
    note: null,
    ...overrides,
  };
}

function accountInput(overrides: Record<string, unknown> = {}) {
  return {
    accountId: "CA-CIVIL",
    name: "Civil works",
    parentAccountId: null,
    description: "Civil cost account",
    isDefault: true,
    ...overrides,
  };
}

test("expense list reads the p6-cost-api contract and preserves stored fields", async () => {
  const log = calls();
  const result = await loadExpenses(
    transportWith({ ok: true, data: listEnvelope("expenses", [EXPENSE]) }, log),
    CONTEXT,
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(result.data, [{
    expenseId: "EXP-100",
    name: "Concrete pump rental",
    category: "equipment",
    activityId: "A120",
    wbsId: "WBS-2",
    costAccountId: "CA-CIVIL",
    expenseDate: "2026-10-01",
    accrualType: "START",
    plannedCost: "1250.50",
    actualCost: null,
    remainingCost: "1250.50",
    atCompletionCost: null,
    vendor: null,
    autoComputeActuals: false,
    currency: "USD",
    note: null,
    revision: 3,
  }]);
  assert.deepEqual(log.gets, ["/api/projects/project-1/cost/expenses"]);
});

test("expense list carries register filters on the cost path", async () => {
  const log = calls();
  await loadExpenses(transportWith({ ok: true, data: listEnvelope("expenses", []) }, log), CONTEXT, {
    category: "labor",
    costAccountId: "CA-CIVIL",
    activityId: "A120",
    search: "pump",
  });
  assert.deepEqual(log.gets, [
    "/api/projects/project-1/cost/expenses?category=labor&cost_account_id=CA-CIVIL&activity_id=A120&search=pump",
  ]);
});

test("expense list fails closed on a foreign contract or malformed row", async () => {
  const wrongContract = await loadExpenses(
    transportWith({ ok: true, data: { contract_version: "p6-expense-api.v1", expenses: [EXPENSE] } }),
    CONTEXT,
  );
  assert.equal(wrongContract.ok, false);
  if (!wrongContract.ok) assert.equal(wrongContract.error.code, "INVALID_EXPENSE_LIST");

  const cases: [Record<string, unknown>, string][] = [
    [{ name: "" }, "INVALID_EXPENSE_RECORD"],
    [{ category: "Equipment" }, "INVALID_EXPENSE_RECORD"],
    [{ currency: "usd" }, "INVALID_EXPENSE_RECORD"],
    [{ planned_amount: "12,50" }, "INVALID_EXPENSE_RECORD"],
    [{ planned_amount: 12.5 }, "INVALID_EXPENSE_RECORD"],
    [{ revision: 0 }, "INVALID_EXPENSE_RECORD"],
    [{ revision: "3" }, "INVALID_EXPENSE_RECORD"],
    [{ accrual_type: "SOMETIMES" }, "INVALID_EXPENSE_RECORD"],
    [{ auto_compute_actuals: "yes" }, "INVALID_EXPENSE_RECORD"],
    [{ at_completion_amount: "1 250.50" }, "INVALID_EXPENSE_RECORD"],
  ];
  for (const [override, code] of cases) {
    const result = await loadExpenses(
      transportWith({ ok: true, data: listEnvelope("expenses", [{ ...EXPENSE, ...override }]) }),
      CONTEXT,
    );
    assert.equal(result.ok, false, `override ${JSON.stringify(override)} should fail`);
    if (!result.ok) assert.equal(result.error.code, code);
  }
});

test("expense create posts trimmed identity, references and decimal text", async () => {
  const log = calls();
  const result = await saveExpense(transportWith({ ok: true, data: EXPENSE }, log), CONTEXT, {
    expenseId: "  EXP-100 ",
    name: " Concrete pump rental ",
    category: " equipment ",
    activityId: " A120 ",
    wbsId: "  ",
    costAccountId: " CA-CIVIL ",
    expenseDate: "2026-10-01",
    accrualType: "START",
    plannedCost: " 1250.50 ",
    actualCost: null,
    remainingCost: "1250.50",
    vendor: null,
    autoComputeActuals: false,
    currency: " USD ",
    note: null,
  });
  assert.equal(result.ok, true);
  assert.equal(log.posts.length, 1);
  assert.equal(log.posts[0].path, "/api/projects/project-1/cost/expenses");
  assert.deepEqual(log.posts[0].request, {
    expense_id: "EXP-100",
    name: "Concrete pump rental",
    category: "equipment",
    currency: "USD",
    activity_id: "A120",
    wbs_id: null,
    cost_account_id: "CA-CIVIL",
    expense_date: "2026-10-01",
    accrual_type: "START",
    planned_amount: "1250.50",
    actual_amount: null,
    remaining_amount: "1250.50",
    vendor: null,
    auto_compute_actuals: false,
    note: null,
  });
  assert.equal(typeof log.posts[0].idempotencyKey, "string");
  assert.equal(log.patches.length, 0);
});

test("expense edit patches the record with the expected revision", async () => {
  const log = calls();
  const result = await saveExpense(
    transportWith({ ok: true, data: { ...EXPENSE, revision: 4 } }, log),
    CONTEXT,
    expenseInput({ name: "Pump rental" }),
    3,
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.equal(result.data.revision, 4);
  assert.equal(log.patches.length, 1);
  assert.equal(log.patches[0].path, "/api/projects/project-1/cost/expenses/EXP-100");
  assert.deepEqual(log.patches[0].request, {
    expense_id: "EXP-100",
    name: "Pump rental",
    category: "equipment",
    currency: "USD",
    activity_id: "A120",
    wbs_id: null,
    cost_account_id: "CA-CIVIL",
    expense_date: "2026-10-01",
    accrual_type: "START",
    planned_amount: "1250.50",
    actual_amount: null,
    remaining_amount: "1250.50",
    vendor: null,
    auto_compute_actuals: false,
    note: null,
    expected_revision: 3,
  });
});

test("expense create rejects invalid identity, category, currency and decimals without a write", async () => {
  const log = calls();
  const transport = transportWith({ ok: true, data: EXPENSE }, log);

  const missing = await saveExpense(transport, CONTEXT, expenseInput({ expenseId: " " }));
  assert.equal(missing.ok, false);
  if (!missing.ok) assert.equal(missing.error.code, "EXPENSE_FIELDS_REQUIRED");

  const category = await saveExpense(transport, CONTEXT, expenseInput({ category: "Equipment" }));
  assert.equal(category.ok, false);
  if (!category.ok) assert.equal(category.error.code, "INVALID_EXPENSE_CATEGORY");

  const currency = await saveExpense(transport, CONTEXT, expenseInput({ currency: "US" }));
  assert.equal(currency.ok, false);
  if (!currency.ok) assert.equal(currency.error.code, "INVALID_EXPENSE_CURRENCY");

  const badNumber = await saveExpense(transport, CONTEXT, expenseInput({ plannedCost: "1.2.3" }));
  assert.equal(badNumber.ok, false);
  if (!badNumber.ok) assert.equal(badNumber.error.code, "INVALID_EXPENSE_NUMBER");

  assert.throws(() => buildExpensePayload(expenseInput({ plannedCost: "not-a-number" })), /INVALID_EXPENSE_NUMBER/);
  assert.throws(
    () => buildExpensePayload(expenseInput({ accrualType: "MIDDLE" as never })),
    /INVALID_EXPENSE_ACCRUAL_TYPE/,
  );
  const accrual = await saveExpense(transport, CONTEXT, expenseInput({ accrualType: "MIDDLE" as never }));
  assert.equal(accrual.ok, false);
  if (!accrual.ok) assert.equal(accrual.error.code, "INVALID_EXPENSE_ACCRUAL_TYPE");
  assert.equal(log.posts.length, 0);
  assert.equal(log.patches.length, 0);
});

test("expense delete sends the expected revision", async () => {
  const log = calls();
  const result = await deleteExpense(
    transportWith({ ok: true, data: { deleted: true } }, log),
    CONTEXT,
    "EXP-100",
    3,
  );
  assert.equal(result.ok, true);
  assert.deepEqual(log.deletes, [{
    path: "/api/projects/project-1/cost/expenses/EXP-100",
    request: { expected_revision: 3 },
  }]);
});

test("cost account list reads the p6-cost-api contract", async () => {
  const log = calls();
  const result = await loadCostAccounts(
    transportWith({ ok: true, data: listEnvelope("cost_accounts", [ACCOUNT]) }, log),
    CONTEXT,
  );
  assert.equal(result.ok, true);
  if (!result.ok) return;
  assert.deepEqual(result.data, [{
    accountId: "CA-CIVIL",
    name: "Civil works",
    parentAccountId: null,
    description: "Civil cost account",
    isDefault: true,
    revision: 2,
  }]);
  assert.deepEqual(log.gets, ["/api/projects/project-1/cost/accounts"]);

  const foreign = await loadCostAccounts(
    transportWith({ ok: true, data: listEnvelope("cost_accounts", [{ ...ACCOUNT, contract_version: "p6-cost-account-api.v1" }]) }),
    CONTEXT,
  );
  assert.equal(foreign.ok, false);
  if (!foreign.ok) assert.equal(foreign.error.code, "INVALID_COST_ACCOUNT_RESPONSE");

  const missingDefault = await loadCostAccounts(
    transportWith({ ok: true, data: listEnvelope("cost_accounts", [{ ...ACCOUNT, is_default: undefined }]) }),
    CONTEXT,
  );
  assert.equal(missingDefault.ok, false);
  if (!missingDefault.ok) assert.equal(missingDefault.error.code, "INVALID_COST_ACCOUNT_RECORD");
});

test("cost account create trims identity and carries the default flag", async () => {
  const log = calls();
  const result = await saveCostAccount(transportWith({ ok: true, data: ACCOUNT }, log), CONTEXT, {
    accountId: " CA-CIVIL ",
    name: " Civil works ",
    parentAccountId: "  ",
    description: " Civil cost account ",
    isDefault: true,
  });
  assert.equal(result.ok, true);
  assert.equal(log.posts.length, 1);
  assert.equal(log.posts[0].path, "/api/projects/project-1/cost/accounts");
  assert.deepEqual(log.posts[0].request, {
    account_id: "CA-CIVIL",
    name: "Civil works",
    parent_account_id: null,
    description: "Civil cost account",
    is_default: true,
  });
});

test("cost account edit patches with the expected revision", async () => {
  const log = calls();
  const result = await saveCostAccount(
    transportWith({ ok: true, data: { ...ACCOUNT, revision: 3 } }, log),
    CONTEXT,
    accountInput({ name: "Civil and earthworks" }),
    2,
  );
  assert.equal(result.ok, true);
  assert.equal(log.patches.length, 1);
  assert.equal(log.patches[0].path, "/api/projects/project-1/cost/accounts/CA-CIVIL");
  assert.deepEqual(log.patches[0].request, {
    account_id: "CA-CIVIL",
    name: "Civil and earthworks",
    parent_account_id: null,
    description: "Civil cost account",
    is_default: true,
    expected_revision: 2,
  });
});

test("cost account create refuses a self-parent and missing identity without a write", async () => {
  assert.throws(
    () => buildCostAccountPayload(accountInput({ parentAccountId: "CA-CIVIL" })),
    /SELF_PARENT_ACCOUNT/,
  );
  const log = calls();
  const transport = transportWith({ ok: true, data: ACCOUNT }, log);
  const missing = await saveCostAccount(transport, CONTEXT, accountInput({ accountId: " " }));
  assert.equal(missing.ok, false);
  if (!missing.ok) assert.equal(missing.error.code, "COST_ACCOUNT_FIELDS_REQUIRED");
  assert.equal(log.posts.length, 0);
});

test("cost account copy and default route through their actions", async () => {
  const log = calls();
  const copy = await copyCostAccount(
    transportWith({ ok: true, data: { ...ACCOUNT, account_id: "CA-CIVIL-2", is_default: false, revision: 1 } }, log),
    CONTEXT,
    "CA-CIVIL",
    "CA-CIVIL-2",
    "Civil works copy",
  );
  assert.equal(copy.ok, true);
  if (!copy.ok) return;
  assert.equal(copy.data.accountId, "CA-CIVIL-2");
  assert.equal(copy.data.isDefault, false);
  assert.equal(log.posts[0].path, "/api/projects/project-1/cost/accounts/CA-CIVIL/copy");
  assert.deepEqual(log.posts[0].request, { account_id: "CA-CIVIL-2", name: "Civil works copy" });

  const defaulted = await setDefaultCostAccount(
    transportWith({ ok: true, data: listEnvelope("cost_accounts", [{ ...ACCOUNT, is_default: false }]) }, log),
    CONTEXT,
    "CA-CIVIL",
    2,
  );
  assert.equal(defaulted.ok, true);
  assert.equal(log.posts[1].path, "/api/projects/project-1/cost/accounts/CA-CIVIL/default");
  assert.deepEqual(log.posts[1].request, { expected_revision: 2 });
});

test("cost account delete sends the expected revision", async () => {
  const log = calls();
  const result = await deleteCostAccount(
    transportWith({ ok: true, data: { deleted: true } }, log),
    CONTEXT,
    "CA-CIVIL",
    2,
  );
  assert.equal(result.ok, true);
  assert.deepEqual(log.deletes, [{
    path: "/api/projects/project-1/cost/accounts/CA-CIVIL",
    request: { expected_revision: 2 },
  }]);
});

test("Help's vendor and auto-compute fields survive the round trip and at-completion cost is read", async () => {
  const log = calls();
  const withHelp = {
    ...EXPENSE,
    at_completion_amount: "2500.00",
    vendor: " Pars Concrete ",
    auto_compute_actuals: true,
  };
  const read = await loadExpenses(transportWith({ ok: true, data: listEnvelope("expenses", [withHelp]) }, log), CONTEXT);
  assert.equal(read.ok, true);
  if (!read.ok) return;
  assert.equal(read.data[0].atCompletionCost, "2500.00");
  assert.equal(read.data[0].vendor, "Pars Concrete");
  assert.equal(read.data[0].autoComputeActuals, true);
  const saved = await saveExpense(transportWith({ ok: true, data: withHelp }, log), CONTEXT, expenseInput({
    vendor: " Pars Concrete ",
    autoComputeActuals: true,
  }));
  assert.equal(saved.ok, true);
  assert.deepEqual(log.posts[log.posts.length - 1].request, {
    expense_id: "EXP-100",
    name: "Concrete pump rental",
    category: "equipment",
    currency: "USD",
    activity_id: "A120",
    wbs_id: null,
    cost_account_id: "CA-CIVIL",
    expense_date: "2026-10-01",
    accrual_type: "START",
    planned_amount: "1250.50",
    actual_amount: null,
    remaining_amount: "1250.50",
    vendor: "Pars Concrete",
    auto_compute_actuals: true,
    note: null,
  });
});

test("a blank vendor is stored as nothing rather than an empty string", () => {
  const payload = buildExpensePayload(expenseInput({ vendor: "   " }));
  assert.equal(payload.vendor, null);
  assert.equal(payload.auto_compute_actuals, false);
});

/** The register page rendered against a host that only keeps its markup. */
function mountHost(): { host: HTMLElement; settle: () => Promise<void> } {
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: () => undefined,
    querySelectorAll: () => [] as unknown[],
    querySelector: () => null,
  };
  const settle = async (): Promise<void> => {
    for (let pass = 0; pass < 40; pass += 1) await Promise.resolve();
  };
  return { host: host as unknown as HTMLElement, settle };
}

function routedTransport(record: Record<string, unknown>, log: Calls = calls()): ApiTransport {
  const answer = <T,>(data: T): ApiResult<T> => ({ ok: true, data });
  return {
    async get(path) {
      log.gets.push(path);
      const expenses = path.includes("/expenses");
      return answer({
        contract_version: COST_API_VERSION,
        ...(expenses ? { expenses: [record] } : { cost_accounts: [ACCOUNT] }),
      }) as ApiResult<never>;
    },
    async post(path, request, _context, idempotencyKey) {
      log.posts.push({ path, request, idempotencyKey });
      return answer({}) as ApiResult<never>;
    },
    async patch(path, request) {
      log.patches.push({ path, request });
      return answer({}) as ApiResult<never>;
    },
    async delete(path, request) {
      log.deletes.push({ path, request });
      return answer({}) as ApiResult<never>;
    },
  };
}

function rowCells(html: string): string[] {
  const row = html.match(/<tr data-expense-row[\s\S]*?<\/tr>/);
  assert.ok(row, "the register renders the expense row");
  return [...row[0].matchAll(/<td[^>]*>([\s\S]*?)<\/td>/g)].map((cell) => cell[1].trim());
}

test("the register prints Help's at-completion, vendor and auto-compute columns", async () => {
  const log = calls();
  const record = {
    ...EXPENSE,
    at_completion_amount: "2500.00",
    vendor: "Pars Concrete",
    auto_compute_actuals: true,
  };
  const { host, settle } = mountHost();
  mountWorkspaceExpensesPage(host, {
    transport: routedTransport(record, log),
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    activities: [],
    wbsNodes: [],
  });
  await settle();
  assert.match(host.innerHTML, /<th>At Completion Cost<\/th>/);
  assert.match(host.innerHTML, /<th>Vendor<\/th>/);
  assert.match(host.innerHTML, /<th>Auto Compute Actuals<\/th>/);
  const cells = rowCells(host.innerHTML);
  // Currency keeps index 9 so the browser witness's positional reads stay valid.
  assert.equal(cells[9], "USD");
  assert.deepEqual(cells.slice(10, 13), ["2500.00", "Pars Concrete", "Yes"]);

  const fa = mountHost();
  mountWorkspaceExpensesPage(fa.host, {
    transport: routedTransport(record),
    context: CONTEXT,
    locale: "fa",
    canWrite: true,
    activities: [],
    wbsNodes: [],
  });
  await fa.settle();
  assert.match(fa.host.innerHTML, /<th>فروشنده<\/th>/);
  assert.match(fa.host.innerHTML, /<th>محاسبهٔ خودکار واقعی<\/th>/);
  assert.deepEqual(rowCells(fa.host.innerHTML).slice(10, 13), ["2500.00", "Pars Concrete", "بله"]);
});


test("cost account usage reads Help's dialog counts and fails closed on a foreign shape", async () => {
  const log = calls();
  const usage = {
    contract_version: COST_API_VERSION,
    account_id: "CA-CIVIL",
    activities: 1,
    expenses: 3,
    budget_lines: 2,
    child_accounts: 0,
    in_use: true,
    is_project_default: false,
    is_register_default: true,
  };
  const answered = await fetchCostAccountUsage(
    transportWith({ ok: true, data: usage }, log),
    CONTEXT,
    "CA-CIVIL",
  );
  if (!answered.ok) throw new Error(`usage read failed: ${answered.error.code}`);
  assert.equal(log.gets[0], "/api/projects/project-1/cost/accounts/CA-CIVIL/usage");
  assert.deepEqual(answered.data, {
    accountId: "CA-CIVIL",
    activities: 1,
    expenses: 3,
    budgetLines: 2,
    childAccounts: 0,
    inUse: true,
    isProjectDefault: false,
    isRegisterDefault: true,
  });
  assert.throws(() => parseCostAccountUsage({ ...usage, contract_version: "other" }), /INVALID_COST_ACCOUNT_USAGE_RESPONSE/);
  assert.throws(() => parseCostAccountUsage({ ...usage, expenses: "3" }), /INVALID_COST_ACCOUNT_USAGE_RECORD/);
  assert.throws(() => parseCostAccountUsage({ ...usage, in_use: undefined }), /INVALID_COST_ACCOUNT_USAGE_RECORD/);
  // Two registers can call an account "the default": the project record's pointer is what the merge
  // refuses, the register's own marker is what it moves. A dialog that showed one flag for both would
  // tell the user to visit the Defaults page for a problem the merge already solves.
  assert.throws(() => parseCostAccountUsage({ ...usage, is_register_default: "yes" }), /INVALID_COST_ACCOUNT_USAGE_RECORD/);
});

test("cost account merge posts Help's replacement branch and returns the surviving register", async () => {
  const log = calls();
  const merged = {
    contract_version: COST_API_VERSION,
    merged_account_id: "CA-CIVIL",
    replacement_account_id: "CA-SUB",
    moved: { activities: 1, expenses: 3, budget_lines: 2, default_marker: 1 },
    cost_accounts: [{ ...ACCOUNT, account_id: "CA-SUB", name: "Subcontract", is_default: false }],
  };
  const result = await mergeCostAccount(
    transportWith({ ok: true, data: merged }, log),
    CONTEXT,
    "CA-CIVIL",
    "CA-SUB",
    2,
    "retiring Civil",
  );
  if (!result.ok) throw new Error(`merge failed: ${JSON.stringify(result.error)}`);
  assert.equal(log.posts.length, 1);
  assert.equal(log.posts[0].path, "/api/projects/project-1/cost/accounts/CA-CIVIL/merge");
  assert.deepEqual(log.posts[0].request, {
    replacement_account_id: "CA-SUB",
    expected_revision: 2,
    reason: "retiring Civil",
  });
  assert.ok(log.posts[0].idempotencyKey);
  assert.deepEqual(result.data.moved, { activities: 1, expenses: 3, budgetLines: 2, defaultMarker: 1 });
  assert.deepEqual(result.data.accounts.map((item) => item.accountId), ["CA-SUB"]);

  // No replacement named means no request at all: Help's dialog cannot be answered with a blank.
  const silent = calls();
  const refused = await mergeCostAccount(
    transportWith({ ok: true, data: merged }, silent),
    CONTEXT,
    "CA-CIVIL",
    "   ",
    2,
  );
  assert.equal(refused.ok, false, "a blank replacement is refused before the request");
  assert.equal(silent.posts.length, 0);
});

test("a refused account delete opens the in-use dialog and the merge closes it", async () => {
  const accounts = [
    { ...ACCOUNT, account_id: "CA-CIVIL", name: "Civil", revision: 2 },
    { ...ACCOUNT, account_id: "CA-SUB", name: "Subcontract", is_default: false, revision: 1 },
  ];
  const usage = {
    contract_version: COST_API_VERSION,
    account_id: "CA-CIVIL",
    activities: 0,
    expenses: 3,
    budget_lines: 0,
    child_accounts: 0,
    in_use: true,
    is_project_default: false,
    is_register_default: true,
  };
  const merged = {
    contract_version: COST_API_VERSION,
    merged_account_id: "CA-CIVIL",
    replacement_account_id: "CA-SUB",
    moved: { activities: 0, expenses: 3, budget_lines: 0, default_marker: 1 },
    cost_accounts: [accounts[1]],
  };
  const posts: { path: string; request: unknown }[] = [];
  const gets: string[] = [];
  const tracked = { ...EXPENSE, expense_id: "EXP-MERGE", cost_account_id: "CA-CIVIL" };
  let replacement = "";
  const listeners: Record<string, (event: unknown) => void> = {};
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, handler: (event: unknown) => void) => {
      listeners[type] = handler;
    },
    querySelectorAll: () => [] as unknown[],
    querySelector: (selector: string) =>
      selector.includes("cost-merge-replacement") ? { value: replacement } : null,
  };
  const transport = {
    async get(path: string) {
      gets.push(path);
      if (path.endsWith("/usage")) return { ok: true, data: usage } as never;
      if (path.includes("/expenses")) {
        return { ok: true, data: { contract_version: COST_API_VERSION, expenses: [tracked] } } as never;
      }
      return { ok: true, data: { contract_version: COST_API_VERSION, cost_accounts: accounts } } as never;
    },
    async post(path: string, request: unknown) {
      posts.push({ path, request });
      tracked.cost_account_id = "CA-SUB";
      return { ok: true, data: merged } as never;
    },
    async patch() {
      return { ok: true, data: {} } as never;
    },
    async delete() {
      return {
        ok: false,
        error: { code: "COST_ACCOUNT_IN_USE", retryable: false, message_key: "x", available_actions: [] },
      } as never;
    },
  } as unknown as ApiTransport;

  const settle = async (): Promise<void> => {
    for (let pass = 0; pass < 60; pass += 1) await Promise.resolve();
  };
  const click = (dataset: Record<string, string>): void => {
    const element = { dataset, closest: (selector: string) => {
      const name = selector.match(/\[data-([a-z-]+)\]/)?.[1];
      if (!name) return null;
      const key = name.replace(/-([a-z])/g, (_m, letter: string) => letter.toUpperCase());
      return key in dataset ? element : null;
    } };
    listeners.click?.({ target: element });
  };

  mountWorkspaceExpensesPage(host as unknown as HTMLElement, {
    transport,
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    activities: [],
    wbsNodes: [],
  });
  await settle();
  assert.ok(!host.innerHTML.includes("data-cost-usage-dialog"), "no dialog before the refusal");

  click({ costAccountDelete: "CA-CIVIL", costAccountRevision: "2" });
  await settle();
  assert.ok(gets.some((path) => path.endsWith("/cost/accounts/CA-CIVIL/usage")), gets.join(","));
  assert.match(host.innerHTML, /data-cost-usage-dialog/);
  assert.match(host.innerHTML, /Expenses: 3/);
  assert.match(host.innerHTML, /data-cost-usage-marker/);
  assert.ok(
    !host.innerHTML.includes("data-cost-usage-default"),
    "the Defaults-page note appeared for an account only the register marks as default",
  );
  assert.match(host.innerHTML, /data-cost-account-merge="CA-CIVIL"/);
  assert.match(host.innerHTML, /data-cost-account-delete-anyway="CA-CIVIL"/);
  assert.ok(
    !host.innerHTML.includes('<option value="CA-CIVIL"'),
    "the account being deleted is not offered as its own replacement",
  );

  replacement = "CA-SUB";
  click({ costAccountMerge: "CA-CIVIL", costAccountRevision: "2" });
  await settle();
  assert.deepEqual(posts, [
    {
      path: "/api/projects/project-1/cost/accounts/CA-CIVIL/merge",
      request: { replacement_account_id: "CA-SUB", expected_revision: 2, reason: "" },
    },
  ]);
  assert.match(
    host.innerHTML,
    /Cost account merged\. Activities: 0, Expenses: 3, Budget lines: 0, Default marker moved to: CA-SUB/,
  );
  assert.ok(!host.innerHTML.includes("data-cost-usage-dialog"), "the dialog closes on the merge");
  assert.match(host.innerHTML, /data-cost-account-id="CA-SUB"/);
  assert.ok(
    !host.innerHTML.includes('data-cost-account-id="CA-CIVIL"'),
    "the merged account leaves the register without another read",
  );
  const expenseReads = gets.filter((path) => path.includes("/expenses"));
  assert.equal(expenseReads.length, 2, `the merge re-reads the expense register: ${expenseReads.length}`);
  assert.match(host.innerHTML, /data-expense-id="EXP-MERGE"/);
  assert.match(host.innerHTML, /CA-SUB Subcontract/);
  assert.ok(
    !host.innerHTML.includes("CA-CIVIL Civil"),
    "the expense row still names the account the merge moved away from",
  );
});

test("a project default opens the same dialog and offers neither button", async () => {
  // Help :30165-30166 shows one dialog for both reasons an account cannot simply go. CUBI can answer the
  // in-use reason with either of the dialog's buttons and the project-pointer reason with neither, so the
  // dialog that opens on that refusal has to explain and wait rather than offer a write that must fail.
  const accounts = [
    { ...ACCOUNT, account_id: "CA-CIVIL", name: "Civil", revision: 2 },
    { ...ACCOUNT, account_id: "CA-SUB", name: "Subcontract", is_default: false, revision: 1 },
  ];
  const usage = {
    contract_version: COST_API_VERSION,
    account_id: "CA-CIVIL",
    activities: 0,
    expenses: 1,
    budget_lines: 0,
    child_accounts: 0,
    in_use: true,
    is_project_default: true,
    is_register_default: true,
  };
  const gets: string[] = [];
  const posts: { path: string; request: unknown }[] = [];
  const listeners: Record<string, (event: unknown) => void> = {};
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, handler: (event: unknown) => void) => {
      listeners[type] = handler;
    },
    querySelectorAll: () => [] as unknown[],
    querySelector: () => null,
  };
  const transport = {
    async get(path: string) {
      gets.push(path);
      if (path.endsWith("/usage")) return { ok: true, data: usage } as never;
      if (path.includes("/expenses")) {
        return { ok: true, data: { contract_version: COST_API_VERSION, expenses: [] } } as never;
      }
      return {
        ok: true,
        data: { contract_version: COST_API_VERSION, cost_accounts: accounts },
      } as never;
    },
    async post(path: string, request: unknown) {
      posts.push({ path, request });
      return { ok: true, data: {} } as never;
    },
    async patch() {
      return { ok: true, data: {} } as never;
    },
    async delete() {
      return {
        ok: false,
        error: {
          code: "COST_ACCOUNT_IS_PROJECT_DEFAULT",
          retryable: false,
          message_key: "x",
          available_actions: [],
        },
      } as never;
    },
  } as unknown as ApiTransport;
  const settle = async (): Promise<void> => {
    for (let pass = 0; pass < 60; pass += 1) await Promise.resolve();
  };
  const click = (dataset: Record<string, string>): void => {
    const element = { dataset, closest: (selector: string) => {
      const name = selector.match(/\[data-([a-z-]+)\]/)?.[1];
      if (!name) return null;
      const key = name.replace(/-([a-z])/g, (_m, letter: string) => letter.toUpperCase());
      return key in dataset ? element : null;
    } };
    listeners.click?.({ target: element });
  };

  mountWorkspaceExpensesPage(host as unknown as HTMLElement, {
    transport,
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    activities: [],
    wbsNodes: [],
  });
  await settle();
  click({ costAccountDelete: "CA-CIVIL", costAccountRevision: "2" });
  await settle();

  assert.ok(gets.some((path) => path.endsWith("/cost/accounts/CA-CIVIL/usage")), gets.join(","));
  assert.match(host.innerHTML, /data-cost-usage-dialog/);
  assert.match(host.innerHTML, /data-cost-usage-default/);
  assert.match(host.innerHTML, /data-cost-usage-marker/);
  assert.match(host.innerHTML, /data-cost-account-merge="CA-CIVIL"[^>]*disabled/);
  assert.match(host.innerHTML, /data-cost-account-delete-anyway="CA-CIVIL"[^>]*disabled/);
  assert.match(host.innerHTML, /data-cost-usage-cancel/);
  assert.equal(posts.length, 0, `the pointer case posted ${JSON.stringify(posts)}`);
});


/** A mount that records its click handler, so the draft-opening path is witnessable without a browser. */
function interactiveHost(pointer: string | null): {
  host: { innerHTML: string };
  click: (dataset: Record<string, string>) => void;
  gets: string[];
  settle: () => Promise<void>;
} {
  const accounts = [
    { ...ACCOUNT, account_id: "CA-CIVIL", name: "Civil", is_default: false, revision: 1 },
    { ...ACCOUNT, account_id: "CA-SUB", name: "Subcontract", is_default: false, revision: 1 },
  ];
  const gets: string[] = [];
  const listeners: Record<string, (event: unknown) => void> = {};
  const host = {
    dataset: {} as Record<string, string>,
    innerHTML: "",
    addEventListener: (type: string, handler: (event: unknown) => void) => {
      listeners[type] = handler;
    },
    querySelectorAll: () => [] as unknown[],
    querySelector: () => null,
  };
  const transport = {
    async get(path: string) {
      gets.push(path);
      if (path.startsWith("/api/projects/") && !path.includes("/cost")) {
        return pointer === null
          ? { ok: false, error: { code: "PROJECT_UNREADABLE", retryable: false, message_key: "x", available_actions: [] } }
          : { ok: true, data: { project: { default_cost_account_id: pointer } } };
      }
      if (path.includes("/expenses")) {
        return { ok: true, data: { contract_version: COST_API_VERSION, expenses: [] } };
      }
      return { ok: true, data: { contract_version: COST_API_VERSION, cost_accounts: accounts } };
    },
    async post() {
      return { ok: true, data: {} };
    },
    async patch() {
      return { ok: true, data: {} };
    },
    async delete() {
      return { ok: true, data: {} };
    },
  } as unknown as ApiTransport;

  mountWorkspaceExpensesPage(host as unknown as HTMLElement, {
    transport,
    context: CONTEXT,
    locale: "en",
    canWrite: true,
    activities: [],
    wbsNodes: [],
  });

  const click = (dataset: Record<string, string>): void => {
    const element = { dataset, closest: (selector: string) => {
      const name = selector.match(/\[data-([a-z-]+)\]/)?.[1];
      if (!name) return null;
      const key = name.replace(/-([a-z])/g, (_m, letter: string) => letter.toUpperCase());
      return key in dataset ? element : null;
    } };
    listeners.click?.({ target: element });
  };
  const settle = async (): Promise<void> => {
    for (let pass = 0; pass < 60; pass += 1) await Promise.resolve();
  };
  return { host, click, gets, settle };
}

test("the new-expense draft opens on the project's default cost account", async () => {
  // Help: "This cost account will be used for resource assignments to activities and project expenses in the
  // open project" (pages.txt:14019-14020). The form shows the account a new row would get, read when the
  // draft opens rather than carried from the last save, because the same Help note makes the setting
  // forward-only (:14030-14032).
  const page = interactiveHost("CA-SUB");
  await page.settle();
  page.click({ expenseAction: "new" });
  await page.settle();
  assert.ok(
    page.gets.includes(`/api/projects/${CONTEXT.project_id}`),
    `the draft never read the project record: ${page.gets.join(",")}`,
  );
  assert.match(page.host.innerHTML, /<option value="CA-SUB" selected>/);
  assert.match(page.host.innerHTML, /data-cost-default-source/);
});

test("a default this register cannot name leaves the new-expense draft empty", async () => {
  // The project pointer is validated against the P6 cost-account master
  // (application/project_lifecycle.py:1275-1289 -> p6_cost_account_repository.py:144-158), so it can hold an
  // id the Expenses list has never had. A phantom suggestion would be worse than none: the server applies the
  // same rule and stores the expense with no cost account.
  const unknown = interactiveHost("CA-GONE");
  await unknown.settle();
  unknown.click({ expenseAction: "new" });
  await unknown.settle();
  assert.ok(!unknown.host.innerHTML.includes("data-cost-default-source"), "the note named an unknown account");
  assert.match(unknown.host.innerHTML, /<option value="">No cost account<\/option>/);

  // Help's Clear on the Defaults page (:35749) is the same shape: no pointer, no prefill.
  const cleared = interactiveHost("");
  await cleared.settle();
  cleared.click({ expenseAction: "new" });
  await cleared.settle();
  assert.match(cleared.host.innerHTML, /<option value="">No cost account<\/option>/);
  assert.ok(!cleared.host.innerHTML.includes("data-cost-default-source"), "the note survived the clear");

  // A project record that cannot be read is not an invitation to guess either.
  const unreadable = interactiveHost(null);
  await unreadable.settle();
  unreadable.click({ expenseAction: "new" });
  await unreadable.settle();
  assert.ok(!unreadable.host.innerHTML.includes("data-cost-default-source"), "the note appeared on a failed read");
});

test("fetchProjectDefaultCostAccount reads only the project record's own field", async () => {
  const answer = (data: unknown, ok = true): ApiTransport =>
    ({
      async get() {
        return ok ? { ok: true, data } : { ok: false, error: { code: "X", retryable: false, message_key: "x", available_actions: [] } };
      },
    } as unknown as ApiTransport);
  assert.equal(await fetchProjectDefaultCostAccount(answer({ project: { default_cost_account_id: " CA-1 " } }), CONTEXT), "CA-1");
  assert.equal(await fetchProjectDefaultCostAccount(answer({ project: {} }), CONTEXT), "");
  assert.equal(await fetchProjectDefaultCostAccount(answer({}), CONTEXT), "");
  assert.equal(await fetchProjectDefaultCostAccount(answer(null, false), CONTEXT), "");
});
