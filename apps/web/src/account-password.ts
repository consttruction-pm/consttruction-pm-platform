/**
 * Edit > User Preferences > Password tab (Help v26 G57535-02 ch.2 "Setting User
 * Preferences", printed page 83 of 93: "Change my password" steps 1-7, and the
 * rule sentence on printed page 84 of 93).
 *
 * This module owns the account credential contract only: reading the three
 * entries off the dialog, the two same-origin calls against
 * /api/account/password, and the strings the panel shows. It never stores a
 * layout patch and never keeps a copy of a password; the identity store decides
 * what a credential is worth (src/construction_pm/identity_session.py).
 */
import { withCsrfHeader } from "./csrf.js";

/** The one route this panel talks to: GET for the rule, POST for the change. */
export const ACCOUNT_PASSWORD_PATH = "/api/account/password";

export type AccountPasswordLimits = {
  min_length: number;
  max_length: number;
  requires_letter: boolean;
  requires_digit: boolean;
};

/** What the server says it will enforce, so the dialog cannot promise another rule. */
export type AccountPasswordPolicy = {
  policy_enabled: boolean;
  source: string;
  case_sensitive: boolean;
  confirm_required: boolean;
  limits: AccountPasswordLimits;
};

export type AccountPasswordEntry = {
  current: string;
  next: string;
  confirm: string;
};

export type AccountPasswordOutcome =
  | { ok: true; policyEnabled: boolean }
  | { ok: false; code: string };

type FetchLike = (input: string, init: Record<string, unknown>) => Promise<{
  ok: boolean;
  status: number;
  json: () => Promise<Record<string, unknown> | null>;
}>;

/**
 * Every code the route can answer with, and the sentence the panel shows. The
 * policy codes are Help's printed page 84 rule split by which half failed; the
 * server is still the authority, this only names its answer in the user's
 * language instead of printing a code.
 */
export const ACCOUNT_PASSWORD_MESSAGES: Record<string, readonly [string, string]> = {
  PASSWORD_CONFIRM_MISMATCH: [
    "The two passwords you typed do not match.",
    "دو رمز عبوری که وارد کردید با هم برابر نیستند.",
  ],
  PASSWORD_POLICY_TOO_SHORT: [
    "With the password policy enabled, a password must be at least 8 characters long.",
    "با فعال بودن سیاست رمز عبور، رمز باید دست‌کم ۸ نویسه باشد.",
  ],
  PASSWORD_POLICY_TOO_LONG: [
    "With the password policy enabled, a password must be at most 20 characters long.",
    "با فعال بودن سیاست رمز عبور، رمز باید حداکثر ۲۰ نویسه باشد.",
  ],
  PASSWORD_POLICY_NEEDS_ALPHA: [
    "With the password policy enabled, a password must contain at least one letter.",
    "با فعال بودن سیاست رمز عبور، رمز باید دست‌کم یک حرف داشته باشد.",
  ],
  PASSWORD_POLICY_NEEDS_DIGIT: [
    "With the password policy enabled, a password must contain at least one number.",
    "با فعال بودن سیاست رمز عبور، رمز باید دست‌کم یک رقم داشته باشد.",
  ],
  PASSWORD_REQUIRED: ["A password is required.", "وارد کردن رمز عبور لازم است."],
  PASSWORD_TOO_LONG: [
    "A password must be at most 20 characters long.",
    "رمز عبور باید حداکثر ۲۰ نویسه باشد.",
  ],
  PASSWORD_UNCHANGED: [
    "The new password is the same as the current one.",
    "رمز جدید با رمز فعلی یکسان است.",
  ],
  CURRENT_PASSWORD_INVALID: [
    "The current password is not correct.",
    "رمز عبور فعلی درست نیست.",
  ],
  SESSION_REQUIRED: [
    "Sign in again to change your password.",
    "برای تغییر رمز عبور دوباره وارد شوید.",
  ],
  CSRF_TOKEN_INVALID: [
    "The change was refused because the page could not prove the request came from this session. Reload the workspace and try again.",
    "تغییر رد شد زیرا صفحه نتوانست اثبات کند درخواست از همین نشست آمده است. فضای کاری را نوسازی کنید و دوباره بیازمایید.",
  ],
  NETWORK_ERROR: [
    "The workspace could not reach the server; the password was not changed.",
    "فضای کاری به کارگاه نرسید؛ رمز عبور تغییر نکرد.",
  ],
  NETWORK_TIMEOUT: [
    "The server did not answer in time; the password may not have changed.",
    "کارگاه به‌موقع پاسخ نداد؛ ممکن است رمز عبور تغییر نکرده باشد.",
  ],
  API_ERROR: [
    "The password was not changed.",
    "رمز عبور تغییر نکرد.",
  ],
};

/** Panel strings that are not server answers. */
export const ACCOUNT_PASSWORD_TEXTS: Record<string, readonly [string, string]> = {
  rule_loading: ["Reading the rule from Admin Preferences…", "در حال خواندن قاعده از تنظیمات مدیریتی…"],
  rule_unavailable: [
    "The rule could not be read; the server still judges every password you submit.",
    "قاعده خوانده نشد؛ کارگاه همچنان هر رمز واردشده را می‌سنجد.",
  ],
  busy: ["Changing the password…", "در حال تغییر رمز عبور…"],
  changed: [
    "Password changed. Every other session for this account was signed out.",
    "رمز عبور تغییر کرد. همهٔ نشست‌های دیگر این حساب از سیستم خارج شدند.",
  ],
};

/**
 * The localized strings the panel needs, built once by the dialog markup so the
 * shell and the host can answer in the workspace language without owning a
 * table of their own. Keys are prefixed: "text." for panel states, "msg." for a
 * code the server answered with.
 */
export function accountPasswordCopy(
  translate: (en: string, fa: string) => string,
): Record<string, string> {
  const copy: Record<string, string> = {};
  for (const [key, pair] of Object.entries(ACCOUNT_PASSWORD_TEXTS)) {
    copy[`text.${key}`] = translate(pair[0], pair[1]);
  }
  for (const [key, pair] of Object.entries(ACCOUNT_PASSWORD_MESSAGES)) {
    copy[`msg.${key}`] = translate(pair[0], pair[1]);
  }
  return copy;
}

export function accountPasswordText(panel: AccountPasswordPanel, key: string): string {
  return panel.copy[`text.${key}`] ?? key;
}

export function accountPasswordMessageText(panel: AccountPasswordPanel, code: string): string {
  return panel.copy[`msg.${code}`] ?? code;
}

/** Reads the three entries from anything FormData-shaped. */
export function readAccountPasswordEntry(
  get: (name: string) => string | null | undefined,
): AccountPasswordEntry {
  return {
    current: get("accountPassword.current") ?? "",
    next: get("accountPassword.new") ?? "",
    confirm: get("accountPassword.confirm") ?? "",
  };
}

/**
 * Help step 6 ("Type the password again to verify it"). Only this agreement is
 * decided in the browser: the length and character mix belongs to Admin
 * Preferences, which is the server's answer, not a table typed here.
 */
export function accountPasswordConfirmMismatch(entry: AccountPasswordEntry): boolean {
  return entry.next !== entry.confirm;
}

/** The rule sentence of printed page 84, built from what the server reported. */
export function formatAccountPasswordRule(policy: AccountPasswordPolicy): string {
  const { limits } = policy;
  const band = `${limits.min_length}-${limits.max_length}`;
  const mix = limits.requires_letter && limits.requires_digit
    ? "alphanumeric characters containing at least one letter and one number"
    : "alphanumeric characters";
  const mark = policy.policy_enabled ? "enabled" : "disabled";
  return `Password policy ${mark} in Admin Preferences: ${band} ${mix}. Passwords are case-sensitive.`;
}

/** The policy read, or null when the workspace cannot answer (a refused read is not a rule). */
export async function fetchAccountPasswordPolicy(
  fetchImpl: FetchLike = fetch as unknown as FetchLike,
): Promise<AccountPasswordPolicy | null> {
  try {
    const response = await fetchImpl(ACCOUNT_PASSWORD_PATH, {
      method: "GET",
      credentials: "same-origin",
      headers: withCsrfHeader("GET", {}),
    });
    if (!response.ok) return null;
    const payload = await response.json();
    if (!payload || typeof payload !== "object" || !payload.limits) return null;
    const limits = payload.limits as Record<string, unknown>;
    if (typeof limits.min_length !== "number" || typeof limits.max_length !== "number") {
      return null;
    }
    return {
      policy_enabled: Boolean(payload.policy_enabled),
      source: String(payload.source ?? ""),
      case_sensitive: Boolean(payload.case_sensitive),
      confirm_required: Boolean(payload.confirm_required),
      limits: {
        min_length: limits.min_length,
        max_length: limits.max_length,
        requires_letter: Boolean(limits.requires_letter),
        requires_digit: Boolean(limits.requires_digit),
      },
    };
  } catch {
    return null;
  }
}

/**
 * Help steps 4-7: send the new value with the verification entry. The server
 * re-hashes, revokes every other session and hands back a replacement cookie,
 * so nothing here reuses the pre-change token.
 */
export async function postAccountPasswordChange(
  entry: AccountPasswordEntry,
  fetchImpl: FetchLike = fetch as unknown as FetchLike,
): Promise<AccountPasswordOutcome> {
  try {
    const response = await fetchImpl(ACCOUNT_PASSWORD_PATH, {
      method: "POST",
      credentials: "same-origin",
      headers: withCsrfHeader("POST", { "Content-Type": "application/json" }),
      body: JSON.stringify({
        current_password: entry.current,
        new_password: entry.next,
        password_confirm: entry.confirm,
      }),
    });
    if (response.ok) {
      // A 200 whose body cannot be read is still a changed password; claiming a
      // network failure here would tell the user the opposite of what happened.
      const payload = await response.json().catch(() => null);
      return { ok: true, policyEnabled: Boolean(payload?.policy_enabled) };
    }
    const payload = await response.json().catch(() => null);
    return { ok: false, code: String(payload?.code ?? "API_ERROR") };
  } catch {
    return { ok: false, code: "NETWORK_ERROR" };
  }
}

/** The panel nodes, resolved from the dialog element the shell built. */
export type AccountPasswordPanel = {
  fields: HTMLElement;
  rule: HTMLElement | null;
  message: HTMLElement | null;
  submit: HTMLButtonElement | null;
  inputs: HTMLInputElement[];
  copy: Record<string, string>;
};

export function findAccountPasswordPanel(
  root: { querySelector: (selector: string) => Element | null },
): AccountPasswordPanel | null {
  const fields = root.querySelector("[data-account-password-fields]");
  if (!(fields instanceof HTMLElement)) return null;
  const inputs = Array.from(
    fields.querySelectorAll<HTMLInputElement>('input[type="password"]'),
  );
  let copy: Record<string, string> = {};
  try {
    const raw = fields.getAttribute("data-account-password-copy");
    copy = raw ? (JSON.parse(raw) as Record<string, string>) : {};
  } catch {
    copy = {};
  }
  return {
    fields,
    rule: fields.querySelector("[data-account-password-rule]"),
    message: fields.querySelector("[data-account-password-message]"),
    submit: fields.querySelector("[data-account-password-submit]"),
    inputs,
    copy,
  };
}

/**
 * Help step 3 is the gate: the entries exist but stay unusable until clicked.
 * Step 7 needs the panel's own OK, so the same click releases it; whether the
 * change is acceptable remains the server's judgement, not the button's.
 */
export function revealAccountPasswordFields(panel: AccountPasswordPanel): void {
  panel.fields.hidden = false;
  panel.inputs.forEach((input) => {
    input.disabled = false;
  });
  if (panel.submit) panel.submit.disabled = false;
  const reveal = panel.fields.parentElement?.querySelector("[data-account-password-reveal]");
  if (reveal instanceof HTMLElement) reveal.setAttribute("aria-expanded", "true");
}

/**
 * What the panel shows at the moment a shell render is about to rebuild the dialog
 * it lives in.
 *
 * Every render writes the host's innerHTML, so a background refresh - the session
 * heartbeat, a stored revision coming back - replaces this panel with pristine
 * markup while the user is still between Help's steps 3 and 7. The reveal, the
 * sentence read from Admin Preferences, the last result line and the entries typed
 * into the form all belong to the node being thrown away; the rendered witness
 * measured each of them gone within one second of the reveal click.
 */
export type AccountPasswordPanelSnapshot = {
  revealed: boolean;
  rule: string;
  messageState: string;
  message: string;
  values: string[];
  submitDisabled: boolean;
};

/** Null while the dialog is absent or its entries are still closed, which is the pristine state anyway. */
export function captureAccountPasswordPanel(
  root: { querySelector: (selector: string) => Element | null } | null | undefined,
): AccountPasswordPanelSnapshot | null {
  if (!root) return null;
  const panel = findAccountPasswordPanel(root);
  if (!panel || panel.fields.hidden) return null;
  return {
    revealed: true,
    rule: panel.rule?.textContent?.trim() ?? "",
    messageState: panel.message?.dataset.state ?? "",
    message: panel.message?.textContent?.trim() ?? "",
    values: panel.inputs.map((input) => input.value),
    submitDisabled: panel.submit?.disabled ?? true,
  };
}

/**
 * Re-applies a captured panel to the node this render produced. The entries were
 * already held only in the DOM of this page; the snapshot lives in the render's own
 * scope and is dropped when it returns.
 */
export function restoreAccountPasswordPanel(
  root: { querySelector: (selector: string) => Element | null },
  snapshot: AccountPasswordPanelSnapshot,
): void {
  const panel = findAccountPasswordPanel(root);
  if (!panel || !snapshot.revealed) return;
  revealAccountPasswordFields(panel);
  panel.inputs.forEach((input, index) => {
    const value = snapshot.values[index];
    if (typeof value === "string") input.value = value;
  });
  if (panel.rule && snapshot.rule) panel.rule.textContent = snapshot.rule;
  if (panel.message) {
    panel.message.textContent = snapshot.message;
    if (snapshot.messageState) panel.message.dataset.state = snapshot.messageState;
  }
  if (panel.submit) panel.submit.disabled = snapshot.submitDisabled;
}

export function setAccountPasswordRule(panel: AccountPasswordPanel, text: string): void {
  if (panel.rule) panel.rule.textContent = text;
}

/** One visible state per answer, so the witness can read what the user reads. */
export function setAccountPasswordMessage(
  panel: AccountPasswordPanel,
  state: "idle" | "busy" | "ok" | "error",
  text: string,
): void {
  if (panel.message) {
    panel.message.textContent = text;
    panel.message.dataset.state = state;
  }
  if (panel.submit) panel.submit.disabled = state === "busy";
}

/** Clears the entries after a change; a left-behind credential is not needed. */
export function clearAccountPasswordEntries(panel: AccountPasswordPanel): void {
  panel.inputs.forEach((input) => {
    input.value = "";
  });
}

/**
 * Everything from here is shared by the two surfaces that offer Help's "Change my
 * password" (ch.2 printed page 83 steps 1-7): the User Preferences > Password tab
 * inside the workspace, and the account section of the signed-in Personal Workbench.
 * The markup, the reveal gate, the policy read and the post-then-answer sequence live
 * here once, so a second host cannot drift into promising its own rule, skipping
 * step 6, or printing a bare error code at the user. A host supplies classes and
 * wording; it never supplies the contract.
 */

/** Same escape the dialog builder uses, so a quoted string cannot break out of an attribute. */
function esc(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** Class names per role. The tab dresses them as preferences, the workbench as a page section. */
export type AccountPasswordPanelSkin = {
  group?: string;
  note?: string;
  reveal?: string;
  fields?: string;
  row?: string;
  readout?: string;
  submit?: string;
  /** Optional: the dialog leaves its readouts unclassed and styles them through the row. */
  rule?: string;
  message?: string;
};

/** The panel's own words. Server answers come from the copy table, not from here. */
export type AccountPasswordPanelLabels = {
  heading: string;
  note: string;
  reveal: string;
  current: string;
  next: string;
  confirm: string;
  rule: string;
  result: string;
  submit: string;
  footer?: string;
};

export type AccountPasswordPanelMarkup = {
  id: string;
  copy: Record<string, string>;
  labels: AccountPasswordPanelLabels;
  skin: AccountPasswordPanelSkin;
  /** Extra attribute on the group, e.g. `data-preference-tab="password"`. */
  groupAttribute?: string;
};

/**
 * The panel: a gate button (Help step 3), the three entries that stay unusable until
 * it is clicked, the rule read from the server, one result line, and the panel's own
 * submit (steps 4-7). The `data-account-password-*` hooks, the `accountPassword.*`
 * names, the hidden/disabled pairing and the JSON copy blob are what the shells and
 * the browser witness query; both hosts emit the identical set.
 */
export function accountPasswordPanelMarkup(options: AccountPasswordPanelMarkup): string {
  const { id, copy, labels, skin } = options;
  const cls = (name?: string): string => (name ? ` class="${name}"` : "");
  const footer = labels.footer ? `\n        <p${cls(skin.note)}>${esc(labels.footer)}</p>` : "";
  const field = (label: string, name: string, autocomplete: string): string =>
    `        <label${cls(skin.row)}><span>${esc(label)}</span>\n` +
    `          <input type="password" name="accountPassword.${name}" autocomplete="${autocomplete}" disabled>\n` +
    `        </label>`;
  return `<fieldset${cls(skin.group)}${options.groupAttribute ? ` ${options.groupAttribute}` : ""}>
      <legend>${esc(labels.heading)}</legend>
      <p${cls(skin.note)}>${esc(labels.note)}</p>
      <button type="button"${cls(skin.reveal)} data-account-password-reveal aria-expanded="false" aria-controls="${esc(id)}">${esc(labels.reveal)}</button>
      <div${skin.fields ? `\n        class="${skin.fields}"` : ""}
        id="${esc(id)}"
        data-account-password-fields
        data-account-password-copy="${esc(JSON.stringify(copy))}"
        hidden
      >
${field(labels.current, "current", "current-password")}
${field(labels.next, "new", "new-password")}
${field(labels.confirm, "confirm", "new-password")}
        <p${cls(skin.readout)}><span>${esc(labels.rule)}</span>
          <output${cls(skin.rule)} data-account-password-rule>${esc(copy["text.rule_loading"] ?? "")}</output>
        </p>
        <p${cls(skin.readout)}><span>${esc(labels.result)}</span>
          <output${cls(skin.message)} role="status" data-account-password-message data-state=""></output>
        </p>
        <button type="submit"${cls(skin.submit)} name="accountPasswordAction" value="change" data-account-password-submit disabled>${esc(labels.submit)}</button>${footer}
      </div>
    </fieldset>`;
}

/**
 * Resolves the panel to write to. A host passes a function rather than a panel
 * because a shell render can replace the node under a request that is still in
 * flight; a sentence applied to the discarded node is a 200 nobody sees.
 */
export type AccountPasswordPanelSource = () => AccountPasswordPanel | null;

/** The typed entries, read off the live panel instead of a FormData a host may not own. */
export function accountPasswordPanelEntries(panel: AccountPasswordPanel): AccountPasswordEntry {
  const [current = "", next = "", confirm = ""] = panel.inputs.map((input) => input.value);
  return { current, next, confirm };
}

/**
 * Printed page 84: the length and character mix of a self-service password belongs to
 * Admin Preferences > Password Policy, so a panel reads it from the server rather than
 * asserting one. A refused read says so instead of leaving the loading sentence up.
 */
export async function loadAccountPasswordRule(
  source: AccountPasswordPanelSource,
  fetchImpl: FetchLike = fetch as unknown as FetchLike,
): Promise<void> {
  if (!source()) return;
  const policy = await fetchAccountPasswordPolicy(fetchImpl);
  const panel = source();
  if (!panel) return;
  setAccountPasswordRule(
    panel,
    policy ? formatAccountPasswordRule(policy) : accountPasswordText(panel, "rule_unavailable"),
  );
}

/**
 * Help steps 4-7 in one place: only the step-6 agreement is judged here, the rule is
 * the server's; the busy line holds the submit while the request runs; a refusal keeps
 * the typed entries so the user can meet the sentence in the result line; success
 * clears them because a leftover credential is not needed. Both hosts post through
 * this, so neither can send the pair without the verification entry.
 */
export async function submitAccountPasswordPanel(
  source: AccountPasswordPanelSource,
  entry: AccountPasswordEntry,
  fetchImpl: FetchLike = fetch as unknown as FetchLike,
): Promise<AccountPasswordOutcome | null> {
  const typed = source();
  if (!typed) return null;
  if (accountPasswordConfirmMismatch(entry)) {
    setAccountPasswordMessage(
      typed,
      "error",
      accountPasswordMessageText(typed, "PASSWORD_CONFIRM_MISMATCH"),
    );
    return { ok: false, code: "PASSWORD_CONFIRM_MISMATCH" };
  }
  setAccountPasswordMessage(typed, "busy", accountPasswordText(typed, "busy"));
  const result = await postAccountPasswordChange(entry, fetchImpl);
  const panel = source();
  if (!panel) return result;
  if (result.ok) {
    clearAccountPasswordEntries(panel);
    setAccountPasswordMessage(panel, "ok", accountPasswordText(panel, "changed"));
    return result;
  }
  setAccountPasswordMessage(panel, "error", accountPasswordMessageText(panel, result.code));
  return result;
}

export type AccountPasswordPanelBinding = {
  fetchImpl?: FetchLike;
  /** Called after a change landed, for a host that wants to refresh what it shows. */
  onChanged?: () => void;
};

/**
 * Wires a rendered panel for a host that owns its own events - the workspace dialog
 * routes through its shell, the Personal Workbench through this. Returns the teardown,
 * because a host that re-renders the section must not stack a second pair of handlers.
 */
export function bindAccountPasswordPanel(
  root: {
    addEventListener: (type: string, listener: (event: Event) => void) => void;
    removeEventListener?: (type: string, listener: (event: Event) => void) => void;
    querySelector: (selector: string) => Element | null;
  },
  binding: AccountPasswordPanelBinding = {},
): () => void {
  const source: AccountPasswordPanelSource = () => findAccountPasswordPanel(root);
  const fetchImpl = binding.fetchImpl ?? (fetch as unknown as FetchLike);
  const onClick = (event: Event): void => {
    const target = event.target as Element | null;
    if (!target || !target.closest || !target.closest("[data-account-password-reveal]")) return;
    event.preventDefault();
    if (!source()) return;
    revealAccountPasswordFields(source() as AccountPasswordPanel);
    void loadAccountPasswordRule(source, fetchImpl);
  };
  const onSubmit = (event: Event): void => {
    event.preventDefault();
    const panel = source();
    if (!panel) return;
    void submitAccountPasswordPanel(source, accountPasswordPanelEntries(panel), fetchImpl).then(
      (outcome) => {
        if (outcome && outcome.ok) binding.onChanged?.();
      },
    );
  };
  root.addEventListener("click", onClick);
  root.addEventListener("submit", onSubmit);
  return () => {
    root.removeEventListener?.("click", onClick);
    root.removeEventListener?.("submit", onSubmit);
  };
}
