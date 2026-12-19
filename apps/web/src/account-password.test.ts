/**
 * AUTH-001 — Edit > User Preferences > Password tab.
 *
 * Help v26 G57535-02 ch.2 "Setting User Preferences", printed page 83 of 93
 * ("Change my password", steps 1-7) and printed page 84 of 93 (the Admin
 * Preferences Password Policy sentence). Two surfaces offer the procedure - the
 * workspace's User Preferences > Password tab and the signed-in Personal
 * Workbench - so these units cover the markup the shared builder emits for both,
 * the contract of the two same-origin calls, the reveal/policy/post flow each host
 * runs, and the strings the panel shows. The click-through of the rendered dialog
 * belongs to the browser witness in apps/web/e2e/account-password-v26.mjs -
 * AUTH-001b convergence is proved here, the click path there.
 */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";

import {
  ACCOUNT_PASSWORD_MESSAGES,
  ACCOUNT_PASSWORD_PATH,
  accountPasswordConfirmMismatch,
  accountPasswordCopy,
  accountPasswordPanelEntries,
  accountPasswordPanelMarkup,
  bindAccountPasswordPanel,
  captureAccountPasswordPanel,
  fetchAccountPasswordPolicy,
  findAccountPasswordPanel,
  formatAccountPasswordRule,
  loadAccountPasswordRule,
  postAccountPasswordChange,
  readAccountPasswordEntry,
  restoreAccountPasswordPanel,
  revealAccountPasswordFields,
  setAccountPasswordMessage,
  setAccountPasswordRule,
  submitAccountPasswordPanel,
  type AccountPasswordPanelLabels,
  type AccountPasswordPanelMarkup,
  type AccountPasswordPanelSnapshot,
  type AccountPasswordPolicy,
} from "./account-password.js";
import { WORKBENCH_COPY, workbenchAccountPanelMarkup } from "./personal-workbench.js";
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

/** The Password fieldset exactly as the User Preferences dialog paints it. */
function passwordFieldset(locale: "en" | "fa"): string {
  const markup = renderLayoutDialogs(dialogOptions({ locale }));
  const start = markup.indexOf('<fieldset class="cp-dialog-group" data-preference-tab="password">');
  assert.notEqual(start, -1, `${locale}: the password tab is rendered`);
  const end = markup.indexOf("</fieldset>", start) + "</fieldset>".length;
  assert.ok(end > start, `${locale}: the fieldset closes`);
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
 * is the smallest shape that matches what the shared builder emits
 * (account-password.ts: accountPasswordPanelMarkup): a hidden wrapper holding the three
 * entries, the two readouts and OK, with the reveal button sitting beside the wrapper.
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
  private selfSelectors = new Set<string>();
  private listeners = new Map<string, Array<(event: FakeEvent) => void>>();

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

  /** For the few nodes the panel looks for on itself rather than below it. */
  markSelf(selector: string): void {
    this.selfSelectors.add(selector);
  }

  closest(selector: string): FakeNode | null {
    if (this.selfSelectors.has(selector)) return this;
    return this.parentElement?.closest(selector) ?? null;
  }

  addEventListener(type: string, listener: (event: FakeEvent) => void): void {
    (this.listeners.get(type) ?? this.listeners.set(type, []).get(type)!).push(listener);
  }

  removeEventListener(type: string, listener: (event: FakeEvent) => void): void {
    const held = this.listeners.get(type) ?? [];
    this.listeners.set(type, held.filter((other) => other !== listener));
  }

  fire(type: string, event: FakeEvent): void {
    for (const listener of this.listeners.get(type) ?? []) listener(event);
  }

  listenerCount(type: string): number {
    return (this.listeners.get(type) ?? []).length;
  }
}

/** Lets a fire-and-forget fetch chain finish before the test reads the panel. */
function settled(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 0));
}

type FakeEvent = { target?: FakeNode; preventDefault: () => void; defaultPrevented: boolean };

function fakeEvent(target: FakeNode | null): FakeEvent {
  const event: FakeEvent = { target: target ?? undefined, preventDefault: () => {}, defaultPrevented: false };
  event.preventDefault = () => {
    event.defaultPrevented = true;
  };
  return event;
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
type BindingRoot = Parameters<typeof bindAccountPasswordPanel>[0];
const asBindingRoot = (node: FakeNode): BindingRoot => node as unknown as BindingRoot;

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

const TEST_LABELS: AccountPasswordPanelLabels = {
  heading: "Password",
  note: "Your current password is verified before the new one is stored.",
  reveal: "Password",
  current: "Current password",
  next: "New password",
  confirm: "Confirm password",
  rule: "Password policy",
  result: "Result",
  submit: "OK",
};

/** The shared builder's panel, dressed the way a host dresses it. Every unit below that
 * walks a panel uses the FakeNode fixture, so the fixture has to stay in step with this
 * markup - the test named below is what enforces that. */
function panelMarkup(overrides: Partial<AccountPasswordPanelMarkup> = {}): string {
  return accountPasswordPanelMarkup({
    id: "cp-test-password",
    copy: accountPasswordCopy((en) => en),
    labels: TEST_LABELS,
    skin: {},
    ...overrides,
  });
}

/** The contract the shells and the browser witness query; a host may not narrow it. */
function panelHooks(markup: string): string[] {
  return [...markup.matchAll(/data-account-password-[a-z-]+/g)].map((match) => match[0]).sort();
}

function panelEntryNames(markup: string): string[] {
  return [...markup.matchAll(/name="accountPassword\.(\w+)"/g)].map((match) => match[1]);
}

/** Reads the JSON copy blob back out of the escaped attribute. */
function decodeCopyBlob(markup: string): Record<string, string> {
  const raw = /data-account-password-copy="([^"]*)"/.exec(markup)?.[1];
  assert.ok(raw, "the builder writes the copy blob");
  const unescaped = raw
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&amp;/g, "&");
  return JSON.parse(unescaped) as Record<string, string>;
}

test("the shared builder emits Help's gate, not a form that starts already open", () => {
  const markup = panelMarkup();
  assert.match(markup, /<button type="button" data-account-password-reveal aria-expanded="false" aria-controls="cp-test-password">/);
  assert.match(markup, /<div\n?\s*id="cp-test-password"\n?\s*data-account-password-fields/);
  assert.match(markup, /data-account-password-fields[\s\S]*?\bhidden\b/);
  // Printed page 83 step 3 gates steps 4-6: the entries exist but cannot be typed into.
  assert.deepEqual([...markup.matchAll(/name="accountPassword\.(\w+)"[^>]*disabled/g)].map((m) => m[1]), ["current", "new", "confirm"]);
  assert.deepEqual([...markup.matchAll(/name="accountPassword\.(\w+)"[^>]*autocomplete="([a-z-]+)"/g)].map((m) => `${m[1]}:${m[2]}`), [
    "current:current-password",
    "new:new-password",
    "confirm:new-password",
  ]);
  assert.match(markup, /<button type="submit" name="accountPasswordAction" value="change" data-account-password-submit disabled>OK<\/button>/);
  // One result line and one rule line, both addressable, both empty of a verdict at open.
  assert.equal((markup.match(/<output[^>]*data-account-password-rule>/g) ?? []).length, 1);
  assert.equal((markup.match(/<output[^>]*role="status" data-account-password-message data-state="">/g) ?? []).length, 1);
  assert.deepEqual(panelEntryNames(markup), ["current", "new", "confirm"]);
});

test("a host dresses the same panel: classes, a group attribute, an optional footer", () => {
  const bare = panelMarkup();
  assert.ok(!/data-preference-tab/.test(bare), "no group attribute unless the host asks");
  assert.ok(!bare.includes("</fieldset>\n        <p"), "no footer unless the host asks");
  const dressed = panelMarkup({
    groupAttribute: 'data-preference-tab="password"',
    labels: { ...TEST_LABELS, footer: "The reference hides this tab in LDAP mode." },
    skin: { group: "cp-dialog-group", fields: "cp-dialog-subgroup", row: "cp-dialog-row", rule: "x-rule", message: "x-msg" },
  });
  assert.match(dressed, /^<fieldset class="cp-dialog-group" data-preference-tab="password">/);
  assert.match(dressed, /<div\s+class="cp-dialog-subgroup"/);
  assert.match(dressed, /<label class="cp-dialog-row">/);
  assert.match(dressed, /<output class="x-rule" data-account-password-rule>/);
  assert.match(dressed, /<output class="x-msg" role="status" data-account-password-message/);
  assert.match(dressed, /The reference hides this tab in LDAP mode\.<\/p>\s*<\/div>\s*<\/fieldset>$/);
});

test("host wording is escaped, so a translated sentence cannot open a tag", () => {
  const markup = panelMarkup({
    labels: { ...TEST_LABELS, current: `A & B <img src=x onerror=alert(1)> "q"` },
  });
  assert.ok(!markup.includes("<img"), "the label is not emitted as an element");
  assert.match(markup, /A &amp; B &lt;img src=x onerror=alert\(1\)&gt; &quot;q&quot;/);
  // The copy blob goes through the same escaper, so a Persian apostrophe survives JSON.parse.
  const copy = decodeCopyBlob(panelMarkup({ copy: { "text.changed": "رمز «تغییر» یافت & شد" } }));
  assert.equal(copy["text.changed"], "رمز «تغییر» یافت & شد");
});

test("the unit fixture still covers every hook the builder can emit", () => {
  const markup = panelMarkup({
    groupAttribute: 'data-preference-tab="password"',
    skin: { fields: "f", row: "r", readout: "o", submit: "s", rule: "ru", message: "me", reveal: "rv", note: "n", group: "g" },
  });
  const emitted = new Set(panelHooks(markup));
  const dom = passwordPanelDom();
  const walked = [
    "[data-account-password-fields]",
    "[data-account-password-reveal]",
    "[data-account-password-rule]",
    "[data-account-password-message]",
    "[data-account-password-submit]",
    "[data-account-password-copy]",
  ].map((selector) => selector.slice(1, -1).slice("data-account-password-".length));
  for (const hook of walked) assert.ok(emitted.has(`data-account-password-${hook}`), `fixture hook ${hook} exists in the markup`);
  assert.deepEqual([...emitted].sort(), walked.map((h) => `data-account-password-${h}`).sort(), "no hook is untested");
  // Negative control: a fixture missing one hook would be caught by the loop above.
  const missing = new FakeNode();
  missing.put("[data-account-password-fields]", dom.fields);
  assert.notEqual(findAccountPasswordPanel(asRoot(missing)), null);
});

test("the User Preferences tab and the Personal Workbench offer one panel, not two", () => {
  const dialog = preferencesDialog();
  const workbench = workbenchAccountPanelMarkup("en", WORKBENCH_COPY.en);
  // The convergence this unit exists for: the same hooks, the same entry names, the
  // same gate, whichever surface the user reached Help's printed page 83 from.
  assert.deepEqual(panelHooks(dialog), panelHooks(workbench));
  assert.deepEqual(panelEntryNames(dialog), panelEntryNames(workbench));
  for (const markup of [dialog, workbench]) {
    assert.match(markup, /data-account-password-reveal[^>]*aria-expanded="false"/);
    assert.match(markup, /data-account-password-fields[\s\S]*?\bhidden\b/);
    assert.equal([...markup.matchAll(/name="accountPassword\.(\w+)"[^>]*disabled/g)].length, 3, "all three entries start unusable");
    assert.match(markup, /<button type="submit"[^>]*data-account-password-submit disabled>/);
  }
  // And the panel's behaviour functions find a panel in either host's markup shape.
  assert.ok(panelHooks(workbench).includes("data-account-password-fields"));
});

test("step 3 through a bound panel opens the entries and asks the server for its rule", async () => {
  const dom = passwordPanelDom();
  dom.reveal.markSelf("[data-account-password-reveal]");
  const calls: Recorded[] = [];
  const teardown = bindAccountPasswordPanel(asBindingRoot(dom.root), {
    fetchImpl: fakeFetch(calls, () => ({
      ok: true,
      status: 200,
      payload: {
        policy_enabled: true,
        source: "admin_preferences",
        case_sensitive: false,
        confirm_required: true,
        limits: { min_length: 8, max_length: 20, requires_letter: true, requires_digit: true },
      },
    })),
  });
  try {
    assert.equal(dom.root.listenerCount("click"), 1);
    assert.equal(dom.root.listenerCount("submit"), 1);
    const click = fakeEvent(dom.reveal);
    dom.root.fire("click", click);
    assert.equal(click.defaultPrevented, true, "the gate button never submits the form");
    assert.equal(dom.fields.hidden, false);
    assert.deepEqual(dom.inputs.map((input) => input.disabled), [false, false, false]);
    await settled();
    assert.deepEqual(calls.map((call) => call.input), [ACCOUNT_PASSWORD_PATH]);
    assert.match(dom.rule.textContent ?? "", /Password policy enabled in Admin Preferences: 8-20/);
  } finally {
    teardown();
  }
  assert.equal(dom.root.listenerCount("click"), 0, "a host that re-renders does not stack handlers");
  assert.equal(dom.root.listenerCount("submit"), 0);
});

test("a click on something that is not the gate leaves the panel closed", () => {
  const dom = passwordPanelDom();
  const teardown = bindAccountPasswordPanel(asBindingRoot(dom.root), { fetchImpl: fakeFetch([], () => ({ ok: true, status: 200, payload: {} })) });
  try {
    const other = new FakeNode();
    dom.root.fire("click", fakeEvent(other));
    assert.equal(dom.fields.hidden, true, "step 3 is still the only way in");
    dom.root.fire("click", fakeEvent(null));
    assert.equal(dom.fields.hidden, true);
  } finally {
    teardown();
  }
});

test("the bound submit posts the live entries and reports the server's own sentence", async () => {
  const dom = passwordPanelDom();
  const panel = findAccountPasswordPanel(asRoot(dom.root))!;
  revealAccountPasswordFields(panel);
  const seen: Array<{ current: string; next: string; confirm: string }> = [];
  const calls: Recorded[] = [];
  const previousDocument = (globalThis as Record<string, unknown>).document;
  (globalThis as Record<string, unknown>).document = { cookie: "cubi_csrf=tok-9" };
  const bindings: string[] = [];
  const teardown = bindAccountPasswordPanel(asBindingRoot(dom.root), {
    fetchImpl: async (input: string, init: Record<string, unknown>) => {
      calls.push({ input, init });
      seen.push(JSON.parse(String(init.body)) as { current: string; next: string; confirm: string });
      return { ok: true, status: 200, json: async () => ({ status: "changed", policy_enabled: true }) };
    },
    onChanged: () => bindings.push("changed"),
  });
  try {
    dom.inputs[0].value = "old-12345";
    dom.inputs[1].value = "abcd1234";
    dom.inputs[2].value = "abcd1234";
    const submit = fakeEvent(null);
    dom.root.fire("submit", submit);
    assert.equal(submit.defaultPrevented, true, "the panel never reloads the page");
    // The busy line holds OK while the request is in flight.
    assert.equal(dom.submit.disabled, true, "OK cannot be pressed twice");
    assert.equal(dom.message.dataset.state, "busy");
    await settled();
    assert.deepEqual(seen, [{ current_password: "old-12345", new_password: "abcd1234", password_confirm: "abcd1234" }]);
    assert.deepEqual(dom.inputs.map((input) => input.value), ["", "", ""], "a leftover credential is not needed");
    assert.equal(dom.message.dataset.state, "ok");
    assert.equal(dom.message.textContent, accountPasswordCopy((en) => en)["text.changed"]);
    assert.match(dom.message.textContent ?? "", /signed out/);
    assert.equal(dom.submit.disabled, false, "the panel is usable again");
    assert.deepEqual(bindings, ["changed"], "the host is told once, and only on success");
  } finally {
    teardown();
    (globalThis as Record<string, unknown>).document = previousDocument;
  }
});

test("the rule read writes the server's answer and never invents one", async () => {
  const dom = passwordPanelDom();
  const source = () => findAccountPasswordPanel(asRoot(dom.root));
  const calls: Recorded[] = [];
  await loadAccountPasswordRule(source, fakeFetch(calls, () => ({
    ok: true,
    status: 200,
    payload: {
      policy_enabled: false,
      source: "admin_preferences",
      case_sensitive: true,
      confirm_required: true,
      limits: { min_length: 1, max_length: 20, requires_letter: false, requires_digit: false },
    },
  })));
  assert.equal(calls.length, 1);
  assert.match(dom.rule.textContent ?? "", /Password policy disabled in Admin Preferences: 1-20 alphanumeric characters/);

  // A refused read says it could not read a rule; the loading sentence must not stay up.
  const refused = passwordPanelDom();
  await loadAccountPasswordRule(() => findAccountPasswordPanel(asRoot(refused.root)),
    fakeFetch([], () => ({ ok: false, status: 401, payload: { code: "SESSION_REQUIRED" } })));
  assert.equal(refused.rule.textContent, accountPasswordCopy((en) => en)["text.rule_unavailable"]);

  // No panel, no request: the workbench must not poll the account route for nothing.
  const idle: Recorded[] = [];
  await loadAccountPasswordRule(() => null, fakeFetch(idle, () => ({ ok: true, status: 200, payload: {} })));
  assert.deepEqual(idle, []);
});

test("the submit judges only step 6 and keeps the typed entries when the server refuses", async () => {
  const dom = passwordPanelDom();
  const source = () => findAccountPasswordPanel(asRoot(dom.root));
  const calls: Recorded[] = [];
  const mismatch = await submitAccountPasswordPanel(
    source,
    { current: "old-12345", next: "abcd1234", confirm: "abcd1235" },
    fakeFetch(calls, () => ({ ok: true, status: 200, payload: {} })),
  );
  assert.deepEqual(mismatch, { ok: false, code: "PASSWORD_CONFIRM_MISMATCH" });
  assert.deepEqual(calls, [], "a pair the user has not agreed on never reaches the server");
  assert.equal(dom.message.dataset.state, "error");
  assert.equal(dom.message.textContent, accountPasswordCopy((en) => en)["msg.PASSWORD_CONFIRM_MISMATCH"]);

  const refusal = passwordPanelDom();
  const refusalCalls: Recorded[] = [];
  const outcome = await submitAccountPasswordPanel(
    () => findAccountPasswordPanel(asRoot(refusal.root)),
    { current: "wrong-1234", next: "abcd1234", confirm: "abcd1234" },
    fakeFetch(refusalCalls, () => ({ ok: false, status: 400, payload: { code: "CURRENT_PASSWORD_INVALID" } })),
  );
  assert.deepEqual(outcome, { ok: false, code: "CURRENT_PASSWORD_INVALID" });
  assert.equal(refusal.message.dataset.state, "error");
  assert.equal(refusal.message.textContent, accountPasswordCopy((en) => en)["msg.CURRENT_PASSWORD_INVALID"]);
  assert.notEqual(refusal.message.textContent, "CURRENT_PASSWORD_INVALID", "a bare server code is not what the user reads");
  assert.equal(refusal.submit.disabled, false, "the panel can be used again without a second reveal");
});

test("an answer that lands on a panel the render already replaced is dropped", async () => {
  const stale = passwordPanelDom();
  const fresh = passwordPanelDom();
  let first = true;
  const calls: Recorded[] = [];
  const outcome = await submitAccountPasswordPanel(
    () => {
      const panel = findAccountPasswordPanel(asRoot(first ? stale.root : fresh.root));
      first = false;
      return panel;
    },
    { current: "old-12345", next: "abcd1234", confirm: "abcd1234" },
    fakeFetch(calls, () => ({ ok: true, status: 200, payload: { status: "changed", policy_enabled: true } })),
  );
  assert.deepEqual(outcome, { ok: true, policyEnabled: true });
  assert.equal(
    stale.message.textContent,
    accountPasswordCopy((en) => en)["text.busy"],
    "the discarded node keeps only the line it wrote for itself",
  );
  assert.equal(fresh.message.textContent, accountPasswordCopy((en) => en)["text.changed"], "the node the user sees gets the answer");
  // And with no panel left at all the flow still resolves instead of throwing.
  assert.equal(await submitAccountPasswordPanel(() => null, { current: "a", next: "b", confirm: "b" },
    fakeFetch([], () => ({ ok: true, status: 200, payload: {} }))), null);
});

test("the entries are read off the live panel, so a host cannot post a partial pair", () => {
  const dom = passwordPanelDom();
  const panel = findAccountPasswordPanel(asRoot(dom.root))!;
  dom.inputs[0].value = "old-1234";
  dom.inputs[1].value = "";
  dom.inputs[2].value = "";
  assert.deepEqual(accountPasswordPanelEntries(panel), { current: "old-1234", next: "", confirm: "" });
  // A panel with fewer nodes than the contract is not a panel.
  const hollow = new FakeNode();
  assert.equal(findAccountPasswordPanel(asRoot(hollow)), null);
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
test("the dialog paints the shared fieldset byte-for-byte, so the witness still describes it", () => {
  // AUTH-001b moved this markup into accountPasswordPanelMarkup. The browser witness
  // (apps/web/e2e/account-password-v26.mjs) reads these nodes, so the equivalence claim
  // carried by matrix row 128 is pinned here rather than in a scratch diff: if what the
  // User Preferences dialog paints for the Password tab changes, one of these digests moves.
  const pinned = {
    en: { bytes: 3989, sha256: "a4b173071735b7d07f7f54188cd8d77a855c98d3a82d29879d4ec0155190c874" },
    fa: { bytes: 4932, sha256: "26543e9d912a9572a299e2c5c6609a34c4fe973111f4ff5fb3bffab553ead52d" },
  };
  for (const locale of ["en", "fa"] as const) {
    const fieldset = passwordFieldset(locale);
    const bytes = Buffer.byteLength(fieldset, "utf8");
    const digest = createHash("sha256").update(fieldset, "utf8").digest("hex");
    assert.equal(bytes, pinned[locale].bytes, `${locale} fieldset byte length`);
    assert.equal(digest, pinned[locale].sha256, `${locale} fieldset digest`);
  }
});
