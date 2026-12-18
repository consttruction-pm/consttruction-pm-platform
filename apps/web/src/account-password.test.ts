/**
 * AUTH-001 — Edit > User Preferences > Password tab.
 *
 * Help v26 G57535-02 ch.2 "Setting User Preferences", printed page 83 of 93
 * ("Change my password", steps 1-7) and printed page 84 of 93 (the Admin
 * Preferences Password Policy sentence). These tests cover the markup the
 * dialog builder emits, the contract of the two same-origin calls and the
 * strings the panel shows; the click-through of the rendered dialog belongs to
 * the browser witness in apps/web/e2e/account-password-v26.mjs.
 */
import assert from "node:assert/strict";
import test from "node:test";

import {
  ACCOUNT_PASSWORD_MESSAGES,
  ACCOUNT_PASSWORD_PATH,
  accountPasswordConfirmMismatch,
  accountPasswordCopy,
  captureAccountPasswordPanel,
  fetchAccountPasswordPolicy,
  findAccountPasswordPanel,
  formatAccountPasswordRule,
  postAccountPasswordChange,
  readAccountPasswordEntry,
  restoreAccountPasswordPanel,
  revealAccountPasswordFields,
  setAccountPasswordMessage,
  setAccountPasswordRule,
  type AccountPasswordPanelSnapshot,
  type AccountPasswordPolicy,
} from "./account-password.js";
import { readLayoutPatch, renderLayoutDialogs, type DialogOptions } from "./workspace-dialogs.js";
import { DEFAULT_PRESENTATION } from "./workspace-presentation.js";

function dialogOptions(patch: Partial<DialogOptions> = {}): DialogOptions {
  return {
    locale: "en",
    layout: { groupBy: "wbs", ganttScale: "day", showRelationships: true, density: "compact" },
    sortColumns: [{ id: "name", label: "Activity Name" }],
    sortColumnId: "name",
    sortDirection: "asc",
    sortLevels: [{ columnId: "name", direction: "asc" }],
    rowHeight: 26,
    fontSize: 12,
    barHeight: 16,
    barTone: "crimson",
    presentation: DEFAULT_PRESENTATION,
    dataAvailability: { actual: true, baseline: false },
    ...patch,
  };
}

/** The rendered User Preferences dialog, isolated from the other dialogs. */
function preferencesDialog(options: Partial<DialogOptions> = {}): string {
  const markup = renderLayoutDialogs(dialogOptions(options));
  const start = markup.indexOf('<dialog class="cp-desktop-dialog cp-option-dialog" data-desktop-dialog="user-preferences"');
  assert.notEqual(start, -1, "user-preferences dialog is rendered");
  const end = markup.indexOf("</dialog>", start);
  return markup.slice(start, end);
}

function policy(overrides: Partial<AccountPasswordPolicy> = {}): AccountPasswordPolicy {
  return {
    policy_enabled: true,
    source: "help_default_marked",
    case_sensitive: true,
    confirm_required: true,
    limits: { min_length: 8, max_length: 20, requires_letter: true, requires_digit: true },
    ...overrides,
  };
}

type Recorded = { input: string; init: Record<string, unknown> };

function fakeFetch(
  records: Recorded[],
  respond: (input: string, init: Record<string, unknown>) => { ok: boolean; status: number; payload: unknown },
) {
  return async (input: string, init: Record<string, unknown>) => {
    records.push({ input, init });
    const answer = respond(input, init);
    return {
      ok: answer.ok,
      status: answer.status,
      json: async () => answer.payload as Record<string, unknown> | null,
    };
  };
}

test("User Preferences carries Help's Password tab, closed until step 3", () => {
  const dialog = preferencesDialog();
  const tab = /data-preference-tab="password"/.test(dialog);
  assert.ok(tab, "the dialog declares the password tab the Help procedure names");
  assert.match(dialog, /data-account-password-reveal[^>]*aria-expanded="false"/);
  assert.match(dialog, /data-account-password-fields[\s\S]*?\bhidden\b/);
  // Steps 4 and 6 are two entries plus the current password, all unusable at open.
  const names = [...dialog.matchAll(/name="accountPassword\.(\w+)"[^>]*disabled/g)].map((m) => m[1]);
  assert.deepEqual(names, ["current", "new", "confirm"]);
  assert.match(dialog, /name="accountPassword\.current"[^>]*autocomplete="current-password"/);
  assert.match(dialog, /name="accountPassword\.new"[^>]*autocomplete="new-password"/);
  // Help step 7 is OK on this panel alone, and it cannot be pressed before step 3.
  assert.match(dialog, /<button type="submit" name="accountPasswordAction" value="change" data-account-password-submit disabled>/);
});

test("the panel carries the localized states it will report, including every server code", () => {
  const copy = accountPasswordCopy((en) => en);
  for (const code of Object.keys(ACCOUNT_PASSWORD_MESSAGES)) {
    assert.equal(typeof copy[`msg.${code}`], "string", `message for ${code}`);
    assert.notEqual(copy[`msg.${code}`], "", `message for ${code} is not empty`);
  }
  for (const key of ["rule_loading", "rule_unavailable", "busy", "changed"]) {
    assert.ok(copy[`text.${key}`]?.length, `panel text ${key} is present`);
  }
  // Persian is offered too, and the JSON survives the attribute escaper.
  const fa = accountPasswordCopy((_en, persian) => persian);
  assert.match(fa["msg.PASSWORD_CONFIRM_MISMATCH"], /با هم برابر نیستند/);
  const dialog = preferencesDialog({ locale: "fa" });
  assert.match(dialog, /data-account-password-copy="\{&quot;text\.rule_loading&quot;:/);
});

test("an untouched Password tab cannot add a key to the layout patch", () => {
  const data = new FormData();
  data.append("rowHeight", "30");
  data.append("fontSize", "12");
  data.append("accountPasswordAction", "change");
  const patch = readLayoutPatch(data);
  assert.equal(patch.rowHeight, 30);
  const leaked = Object.keys(patch as Record<string, unknown>).filter((key) =>
    key.toLowerCase().includes("password"),
  );
  assert.deepEqual(leaked, []);
});

test("only the agreement of the two entries is decided in the browser", () => {
  assert.equal(accountPasswordConfirmMismatch({ current: "a", next: "abcd1234", confirm: "abcd1234" }), false);
  assert.equal(accountPasswordConfirmMismatch({ current: "a", next: "abcd1234", confirm: "abcd1235" }), true);
  // A short value is NOT refused here: printed page 84 makes the band a property
  // of Admin Preferences, which is the server's answer.
  assert.equal(accountPasswordConfirmMismatch({ current: "a", next: "abcd", confirm: "abcd" }), false);
  assert.deepEqual(readAccountPasswordEntry((name) => ({
    "accountPassword.current": "old-1234",
    "accountPassword.new": "abcd1234",
    "accountPassword.confirm": "abcd1234",
  }[name] ?? null)), { current: "old-1234", next: "abcd1234", confirm: "abcd1234" });
  assert.deepEqual(readAccountPasswordEntry(() => null), { current: "", next: "", confirm: "" });
});

test("the rule sentence is built from the server's answer", () => {
  const marked = formatAccountPasswordRule(policy());
  assert.match(marked, /Password policy enabled in Admin Preferences: 8-20 alphanumeric characters containing at least one letter and one number/);
  assert.match(marked, /case-sensitive/);
  const cleared = formatAccountPasswordRule(policy({
    policy_enabled: false,
    source: "admin_preferences",
    limits: { min_length: 1, max_length: 20, requires_letter: false, requires_digit: false },
  }));
  assert.match(cleared, /Password policy disabled in Admin Preferences: 1-20 alphanumeric characters/);
  assert.doesNotMatch(cleared, /at least one letter/);
});

test("the policy read is a session-scoped GET and refuses to invent a rule", async () => {
  const calls: Recorded[] = [];
  const found = await fetchAccountPasswordPolicy(fakeFetch(calls, () => ({
    ok: true,
    status: 200,
    payload: {
      policy_enabled: true,
      source: "help_default_marked",
      case_sensitive: true,
      confirm_required: true,
      limits: { min_length: 8, max_length: 20, requires_letter: true, requires_digit: true },
    },
  })));
  assert.deepEqual(calls[0]?.input, ACCOUNT_PASSWORD_PATH);
  assert.equal((calls[0]?.init as Record<string, unknown>).method, "GET");
  assert.equal((calls[0]?.init as Record<string, unknown>).credentials, "same-origin");
  assert.deepEqual(found, policy());

  // A 401 (signed out) is not a rule: the panel must say it could not read one.
  assert.equal(await fetchAccountPasswordPolicy(fakeFetch([], () => ({ ok: false, status: 401, payload: { code: "SESSION_REQUIRED" } }))), null);
  // A body without limits is not a rule either.
  assert.equal(await fetchAccountPasswordPolicy(fakeFetch([], () => ({ ok: true, status: 200, payload: {} }))), null);
  assert.equal(await fetchAccountPasswordPolicy(async () => { throw new Error("offline"); }), null);
});

test("the change posts the three entries to the account route with the CSRF header", async () => {
  const previousDocument = (globalThis as Record<string, unknown>).document;
  (globalThis as Record<string, unknown>).document = { cookie: "cp_session=opaque; cubi_csrf=tok-42" };
  const calls: Recorded[] = [];
  try {
    const result = await postAccountPasswordChange(
      { current: "old-12345", next: "abcd1234", confirm: "abcd1234" },
      fakeFetch(calls, () => ({ ok: true, status: 200, payload: { status: "changed", policy_enabled: true } })),
    );
    assert.deepEqual(result, { ok: true, policyEnabled: true });
    const init = calls[0]?.init as Record<string, unknown>;
    assert.equal(init.method, "POST");
    assert.equal(init.credentials, "same-origin");
    assert.deepEqual(init.headers, { "Content-Type": "application/json", "X-CSRF-Token": "tok-42" });
    assert.deepEqual(JSON.parse(String(init.body)), {
      current_password: "old-12345",
      new_password: "abcd1234",
      password_confirm: "abcd1234",
    });
  } finally {
    (globalThis as Record<string, unknown>).document = previousDocument;
  }
});

test("a refused change reports the server's own code and a 200 is never rewritten", async () => {
  const refusal = await postAccountPasswordChange(
    { current: "x", next: "abcd", confirm: "abcd" },
    fakeFetch([], () => ({ ok: false, status: 400, payload: { code: "PASSWORD_POLICY_TOO_SHORT" } })),
  );
  assert.deepEqual(refusal, { ok: false, code: "PASSWORD_POLICY_TOO_SHORT" });

  const mismatch = await postAccountPasswordChange(
    { current: "x", next: "abcd1234", confirm: "abcd1235" },
    fakeFetch([], () => ({ ok: false, status: 400, payload: { code: "PASSWORD_CONFIRM_MISMATCH" } })),
  );
  assert.deepEqual(mismatch, { ok: false, code: "PASSWORD_CONFIRM_MISMATCH" });

  // An unreadable body on a 200 still means the credential changed.
  assert.deepEqual(
    await postAccountPasswordChange(
      { current: "x", next: "abcd1234", confirm: "abcd1234" },
      async () => ({
        ok: true,
        status: 200,
        json: async () => { throw new Error("truncated"); },
      }),
    ),
    { ok: true, policyEnabled: false },
  );

  // A body that answers with something other than a code is named, not swallowed.
  assert.deepEqual(
    await postAccountPasswordChange(
      { current: "x", next: "abcd1234", confirm: "abcd1234" },
      fakeFetch([], () => ({ ok: false, status: 400, payload: {} })),
    ),
    { ok: false, code: "API_ERROR" },
  );
  assert.deepEqual(
    await postAccountPasswordChange(
      { current: "x", next: "abcd1234", confirm: "abcd1234" },
      async () => { throw new Error("offline"); },
    ),
    { ok: false, code: "NETWORK_ERROR" },
  );
});

/**
 * The panel's behaviour functions walk nodes, and the unit runner has no DOM, so this
 * is the smallest shape that matches what the dialog builder emits
 * (workspace-dialogs.ts:1198): a hidden wrapper holding the three entries, the two
 * readouts and OK, with the reveal button sitting beside the wrapper.
 */
class FakeNode {
  hidden = false;
  disabled = false;
  value = "";
  textContent = "";
  dataset: Record<string, string> = {};
  parentElement: FakeNode | null = null;
  private attrs = new Map<string, string>();
  private bySelector = new Map<string, FakeNode>();
  private listed = new Map<string, FakeNode[]>();

  setAttribute(name: string, value: string): void {
    this.attrs.set(name, value);
  }

  getAttribute(name: string): string | null {
    return this.attrs.get(name) ?? null;
  }

  put(selector: string, node: FakeNode): void {
    this.bySelector.set(selector, node);
    node.parentElement = this;
  }

  putAll(selector: string, nodes: FakeNode[]): void {
    this.listed.set(selector, nodes);
  }

  querySelector(selector: string): FakeNode | null {
    return this.bySelector.get(selector) ?? null;
  }

  querySelectorAll(selector: string): FakeNode[] {
    return this.listed.get(selector) ?? [];
  }
}

const fakeGlobals = globalThis as unknown as Record<string, unknown>;
fakeGlobals.Element = FakeNode;
fakeGlobals.HTMLElement = FakeNode;

type PanelDom = {
  root: FakeNode;
  fields: FakeNode;
  reveal: FakeNode;
  rule: FakeNode;
  message: FakeNode;
  submit: FakeNode;
  inputs: FakeNode[];
};

/** A freshly rendered Password panel: entries closed, unusable, OK unpressable. */
function passwordPanelDom(): PanelDom {
  const root = new FakeNode();
  const fields = new FakeNode();
  fields.hidden = true;
  fields.setAttribute("data-account-password-copy", JSON.stringify(accountPasswordCopy((en) => en)));
  const reveal = new FakeNode();
  reveal.setAttribute("aria-expanded", "false");
  const rule = new FakeNode();
  const message = new FakeNode();
  const submit = new FakeNode();
  submit.disabled = true;
  const inputs = ["current", "new", "confirm"].map(() => {
    const input = new FakeNode();
    input.disabled = true;
    return input;
  });
  fields.put("[data-account-password-rule]", rule);
  fields.put("[data-account-password-message]", message);
  fields.put("[data-account-password-submit]", submit);
  fields.putAll('input[type="password"]', inputs);
  root.put("[data-account-password-fields]", fields);
  fields.parentElement = root;
  root.put("[data-account-password-reveal]", reveal);
  return { root, fields, reveal, rule, message, submit, inputs };
}

type PanelRoot = Parameters<typeof findAccountPasswordPanel>[0];
const asRoot = (node: FakeNode): PanelRoot => node as unknown as PanelRoot;

test("step 3 releases the entries and the panel's own OK, which step 7 needs", () => {
  const dom = passwordPanelDom();
  const panel = findAccountPasswordPanel(asRoot(dom.root));
  assert.ok(panel, "the panel is found in the markup the builder emits");
  assert.equal(dom.submit.disabled, true, "OK is unpressable before step 3");
  revealAccountPasswordFields(panel!);
  assert.equal(dom.fields.hidden, false, "the wrapper opens");
  assert.deepEqual(dom.inputs.map((input) => input.disabled), [false, false, false]);
  assert.equal(dom.reveal.getAttribute("aria-expanded"), "true");
  // The button is only released here; the server still judges an empty or short change.
  assert.equal(dom.submit.disabled, false, "Help step 7 is reachable once the entries are open");
});

test("a shell render that replaces the dialog carries the panel's state across", () => {
  const before = passwordPanelDom();
  const panel = findAccountPasswordPanel(asRoot(before.root))!;
  revealAccountPasswordFields(panel);
  setAccountPasswordRule(panel, "Password policy in Admin Preferences: 8-20 characters.");
  setAccountPasswordMessage(panel, "error", "The current password is not correct.");
  before.inputs[0].value = "old-1234";
  before.inputs[1].value = "Draft-2026-key";
  before.inputs[2].value = "Draft-2026-key";

  const snapshot = captureAccountPasswordPanel(asRoot(before.root));
  assert.ok(snapshot, "a revealed panel has something to carry");

  // The render: brand new nodes, pristine markup, the old ones detached.
  const after = passwordPanelDom();
  assert.equal(after.fields.hidden, true, "the rebuilt panel starts closed again");
  restoreAccountPasswordPanel(asRoot(after.root), snapshot!);
  assert.equal(after.fields.hidden, false, "step 3 survives the render");
  assert.deepEqual(after.inputs.map((input) => input.value), ["old-1234", "Draft-2026-key", "Draft-2026-key"]);
  assert.equal(after.rule.textContent, "Password policy in Admin Preferences: 8-20 characters.");
  assert.equal(after.message.textContent, "The current password is not correct.");
  assert.equal(after.message.dataset.state, "error");
  assert.equal(after.submit.disabled, false, "OK is pressable again without a second click");
  assert.equal(after.reveal.getAttribute("aria-expanded"), "true");
});

test("nothing is carried from a panel the user never opened, and a carried closed panel opens nothing", () => {
  assert.equal(captureAccountPasswordPanel(asRoot(passwordPanelDom().root)), null);
  assert.equal(captureAccountPasswordPanel(null), null);
  assert.equal(captureAccountPasswordPanel(undefined), null);
  // Negative control: the guard is the snapshot's own flag, not a missing node.
  const dom = passwordPanelDom();
  const closed: AccountPasswordPanelSnapshot = {
    revealed: false,
    rule: "stale",
    messageState: "ok",
    message: "stale",
    values: ["x", "yy", "yy"],
    submitDisabled: false,
  };
  restoreAccountPasswordPanel(asRoot(dom.root), closed);
  assert.equal(dom.fields.hidden, true, "an unrevealed snapshot must not open the entries");
  assert.equal(dom.submit.disabled, true, "and must not release OK");
  assert.equal(dom.rule.textContent, "");
});
