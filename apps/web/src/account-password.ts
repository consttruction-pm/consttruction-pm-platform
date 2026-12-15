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
