import {
  isWorkspaceMenuKey,
  readStoredValue,
  writeStoredValue,
  type PreferenceStorage,
} from "./workspace-preferences.js";
import { WORKSPACE_NAVIGATION } from "./workspace-navigation.js";
import type { WorkspaceMenuKey } from "./workspace-model.js";

/**
 * ADM-004o — Help v26 ch.3 "Setting User Preferences" is written as one dialog with tabs, and
 * three of its procedures were still unclaimed:
 *
 *   • `Enter email settings` (user-guide pages.txt:2223-2249): "Click the email tab. Select the
 *     mail protocol for your email system. In the Profile Name field, type the profile name, login,
 *     or username … Click Password, then type the password … In the Outgoing Mail Server (SMPT)
 *     field, type the SMTP server name or address … In the Security list, select the security
 *     protocol … Type the SMTP Port number … Optionally, in the User Name field … Optionally, in the
 *     User Email Address field, type the email address to which you want your return email sent."
 *     The E-mail tab's own reference page (engineering pages.txt:30933-30955) names the three groups
 *     this panel reproduces - E-mail Protocol, Mail Server Login, Mail Configuration - and says what
 *     the Security list holds: "P6 Professional supports the use of Secure Sockets Layer (SSL),
 *     Transport Layer Security (TLS), or no security protocol" (:30946-30947), and that "SMTP Port
 *     … is mandatory" (:30948).
 *   • `Set wizard options` (:2254-2260): "Click the Assistance tab. To use the New Resource wizard,
 *     mark the Use New Resource Wizard checkbox. To use the New Activity wizard, mark the Use New
 *     Activity Wizard checkbox." The Assistance reference page (engineering:29201-29214) adds that
 *     the same tab owns the Responsible Manager and Out of Sequence groups, which belong to the
 *     move/copy/paste and out-of-sequence rows and are deliberately not offered here.
 *   • `Set startup options` (:2330-2343): "Click the Application tab. In the Startup Window section,
 *     select the window to display each time you start the module. Mark the Show the Issue Navigator
 *     Dialog at Startup checkbox … Mark the Show the Welcome Dialog at Startup checkbox …". The
 *     Application reference page (engineering:28665-28690) gives the control its real name,
 *     "Application Startup Window: The name of the window displayed each time you open the module."
 *
 * What this module is, and what it refuses to be. It is the per-account register those three
 * procedures read and write, in the browser, under the user's own id: CUBI has no user-tier
 * preference store on the server (`project_administration_preferences` is keyed
 * `(tenant_id, project_id)` - src/construction_pm/administration_persistence.py:1916 - and the only
 * per-user table, `enterprise_dashboard_display_preferences`, carries dashboard tiles and has no
 * route), so a preference added there would be either an enterprise setting wearing a user's name or
 * a duplicate of the register this module is. Every field here therefore has a consumer in the
 * client: `resolveStartupMenu` runs at boot, `wizardEnabledFor` decides whether a new row opens the
 * plain form or the guided one, and the mail fields are read back and shown by the surfaces that
 * name an address at all (the Welcome dialog and the E-mail tab's own read-out).
 *
 * No secret is stored, logged or transported - which is a design rule here, not an oversight. Help's
 * steps 4 and 8 each say "Click Password, then type the password": a desktop module can hand that to
 * the operating system's mail profile, and a browser tab has nothing to hand it to. CUBI also ships
 * no mail transport at all (`record_consent_email_request`, administration_persistence.py:3406,
 * states that row 113 is the blocker), so a stored password would be a credential with no consumer,
 * written to a shared browser and readable by anything that runs in the page. The two Password
 * buttons are consequently absent rather than empty, the account credential keeps its own home (the
 * Password tab, `account-password.ts`, already MATCH on row 115), and `findSecretShapedKeys` refuses
 * any password-shaped key on both the read and the write path so a future field cannot smuggle one
 * into this record by name.
 *
 * The Calculations tab is offered with one box, not with Help's three groups. Its reference page
 * (engineering:29469-29503, reached from ch.3's step 10 at user-guide:2134-2136) describes Resource
 * Assignments, Assignment Staffing and Dissolving Activities, and only the last of the three has a
 * consumer in this build: `retain_lag` is a field of the dissolve contract the client already sends
 * (apps/web/src/activity-dissolve.ts:38) and the server already applies
 * (src/construction_pm/activity_dissolve_api.py:91), so marking that box changes what a dissolve
 * writes. The other two groups decide how remaining Units, Duration and Units/Time are recomputed when
 * assignments are added, removed or replaced, and nothing in this repository reads such a choice -
 * grepping the option names across apps/, src/ and tests/ returns no reader, only Help's own text and
 * the panes that say the option lives on this tab. Three controls whose value no command looks at are
 * the fake control this module refuses everywhere else, so the two groups are named on the surface with
 * that reason, exactly as the Assistance tab names the Responsible Manager and Out of Sequence groups it
 * does not offer.
 */

/** One `{ [userId]: record }` object, the shape every per-user browser register in CUBI uses. */
export const WORKSPACE_USER_PREFERENCES_STORAGE_KEY = "cubi:workspace-user-preferences:v1";

/**
 * The protocols a stored mail profile here can name. Help's step 3 says "Select the mail protocol
 * for your email system", which on a desktop means the mail program installed on that machine
 * (MAPI/Outlook, or a direct SMTP server). A browser speaks neither: there is no MAPI binding and no
 * SMTP client, so the two values that change what this deployment can honestly say are kept -
 * "none" (nothing is addressed, the server fields are cleared) and "smtp" (a server is named, and
 * naming it makes the host and the port mandatory, as engineering:30948 requires).
 */
export const MAIL_PROTOCOLS = ["none", "smtp"] as const;
export type MailProtocol = (typeof MAIL_PROTOCOLS)[number];

/** engineering:30946-30947 verbatim: SSL, TLS, or no security protocol. Nothing else is offered. */
export const MAIL_SECURITY_PROTOCOLS = ["none", "ssl", "tls"] as const;
export type MailSecurity = (typeof MAIL_SECURITY_PROTOCOLS)[number];

/**
 * The port each security mode connects to by convention (25 unsecured, 465 implicit TLS/SSL, 587
 * submission with STARTTLS). Held as a table so choosing a Security value can offer the port that
 * matches it, which is the one effect of the list this client can actually perform.
 */
export const MAIL_SECURITY_PORTS: Record<MailSecurity, number> = { none: 25, ssl: 465, tls: 587 };

/** "The TCP/IP port of the outgoing SMTP server" - any port, and nothing that is not a port. */
export const MAIL_PORT_MIN = 1;
export const MAIL_PORT_MAX = 65535;

/** Length caps: a hostname, an address or a profile name, never a runaway blob. */
export const MAIL_FIELD_LIMITS = {
  profileName: 200,
  host: 253,
  userName: 200,
  returnAddress: 320,
} as const;

/** The shape Help's User Preferences dialog is written as, in Help's own tab order. */
export const USER_PREFERENCE_TABS = [
  "time-units",
  "dates",
  "currency",
  "email",
  "assistance",
  "application",
  "resource-analysis",
  "calculations",
  "password",
] as const;
export type UserPreferenceTab = (typeof USER_PREFERENCE_TABS)[number];

export type UserMailPreferences = {
  protocol: MailProtocol;
  security: MailSecurity;
  profileName: string;
  host: string;
  port: number | null;
  userName: string;
  returnAddress: string;
};

export type UserAssistancePreferences = {
  useNewResourceWizard: boolean;
  useNewActivityWizard: boolean;
};

export type UserApplicationPreferences = {
  /** null keeps today's behaviour: the window this browser last used. */
  startupWindow: WorkspaceMenuKey | null;
  showIssueNavigatorAtStartup: boolean;
  showWelcomeAtStartup: boolean;
};

/**
 * The Calculations tab's one offered box. Help names it "Regain lag" on the reference page
 * (engineering:29500-29503) and "Retain lag" in the procedure that points at it (:11329), and both
 * sentences describe the same field of the dissolve request.
 */
export type UserCalculationsPreferences = {
  /**
   * False is Help's shipped behaviour and this deployment's until the box is marked: "By default, any
   * lag applied to relationships with the dissolved activity is removed and the new relationships
   * created have zero lag" (engineering:11328-11329).
   */
  retainLag: boolean;
};

export type UserPreferences = {
  mail: UserMailPreferences;
  assistance: UserAssistancePreferences;
  application: UserApplicationPreferences;
  calculations: UserCalculationsPreferences;
};

/**
 * Shipped defaults. The mail profile starts addressed to nothing, because a preference that named a
 * server the deployment cannot reach would be a claim; the Assistance boxes start unmarked, which is
 * the plain-form behaviour every row has had until now; `startupWindow` starts null so turning this
 * unit on changes no existing session's boot until the user asks it to; and `retainLag` starts
 * unmarked because that is the value Help states as the default for a dissolve (:11328-11329), so an
 * account that never opened the dialog keeps dissolving exactly as it dissolves today.
 */
export const DEFAULT_USER_PREFERENCES: UserPreferences = Object.freeze({
  mail: Object.freeze({
    protocol: "none" as MailProtocol,
    security: "tls" as MailSecurity,
    profileName: "",
    host: "",
    port: null,
    userName: "",
    returnAddress: "",
  }),
  assistance: Object.freeze({ useNewResourceWizard: false, useNewActivityWizard: false }),
  application: Object.freeze({
    startupWindow: null,
    showIssueNavigatorAtStartup: false,
    showWelcomeAtStartup: false,
  }),
  calculations: Object.freeze({ retainLag: false }),
});

/**
 * A key that names a credential. The pattern is deliberately wider than "password" (Help's own word)
 * so a field added later under another spelling is refused too, and it is checked against the stored
 * record, the form entries and the payload the dialog submits, never only against the values.
 */
const SECRET_SHAPED_KEY =
  /(pass|pwd|passwd|secret|token|credential|apikey|api[-_]?key|private[-_]?key|session[-_]?id|cookie|auth[-_]?(header|code|key)|otp|salt|nonce)/i;

/**
 * True when a field name - whole, or in any of its dotted parts - reads as a credential. Splitting
 * matters because the dialog submits flat dotted names (`userPrefs.mail.profileName`), and a guard
 * that only looked at the whole string would never see the segment a future panel adds.
 */
export function secretShapedName(name: string): boolean {
  return name.split(/[.[\]]+/).some((part) => part.length > 0 && SECRET_SHAPED_KEY.test(part));
}

/** Every key at any depth whose name looks like a credential. */
export function findSecretShapedKeys(value: unknown, path: readonly string[] = []): string[] {
  if (Array.isArray(value)) {
    return value.flatMap((item, index) => findSecretShapedKeys(item, [...path, String(index)]));
  }
  if (!value || typeof value !== "object") return [];
  const found: string[] = [];
  for (const [key, inner] of Object.entries(value as Record<string, unknown>)) {
    const at = [...path, key];
    if (secretShapedName(key)) found.push(at.join("."));
    found.push(...findSecretShapedKeys(inner, at));
  }
  return found;
}

/** The names this module writes, so a refusal can be proven to be about foreign keys only. */
export const USER_PREFERENCE_FIELD_NAMES: readonly string[] = [
  "userPrefs.mail.protocol",
  "userPrefs.mail.profileName",
  "userPrefs.mail.host",
  "userPrefs.mail.security",
  "userPrefs.mail.port",
  "userPrefs.mail.userName",
  "userPrefs.mail.returnAddress",
  "userPrefs.assistance.useNewResourceWizard",
  "userPrefs.assistance.useNewActivityWizard",
  "userPrefs.application.startupWindow",
  "userPrefs.application.showIssueNavigatorAtStartup",
  "userPrefs.application.showWelcomeAtStartup",
  "userPrefs.calculations.retainLag",
];

/** The names the dialog's preference panels carry, without the prefix it uses. */
export function userPreferenceFormNames(): string[] {
  return USER_PREFERENCE_FIELD_NAMES.map((name) => name.slice("userPrefs.".length));
}

const oneLine = (value: unknown, limit: number): string =>
  typeof value === "string"
    ? value
        .replace(/[\u0000-\u001f\u007f]+/g, " ")
        .trim()
        .slice(0, limit)
    : "";

/** A host is a name or an address: no scheme, no path, no port riding along behind a colon. */
function mailHostValue(value: unknown): string {
  const host = oneLine(value, MAIL_FIELD_LIMITS.host).toLowerCase();
  return /^[a-z0-9]([a-z0-9._-]*[a-z0-9])?$/.test(host) ? host : "";
}

const EMAIL_SHAPE = /^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$/;

function emailValue(value: unknown): string {
  const address = oneLine(value, MAIL_FIELD_LIMITS.returnAddress).toLowerCase();
  return EMAIL_SHAPE.test(address) ? address : "";
}

function portValue(value: unknown): number | null {
  const numeric =
    typeof value === "number" ? value : Number(oneLine(value, 12).replace(/[^\d.-]/g, ""));
  if (!Number.isFinite(numeric) || !Number.isInteger(numeric)) return null;
  return numeric >= MAIL_PORT_MIN && numeric <= MAIL_PORT_MAX ? numeric : null;
}

const yesNo = (value: unknown): boolean =>
  value === true || value === "on" || value === "1" || value === "true";

/**
 * The record, or null when a part of it is unusable. Two kinds of absent are kept apart: a group that
 * is not in the payload at all is a record written before that group existed, and reads back as the
 * shipped default for that group, while a group that is there and wrong (an array, a string, a mail
 * profile naming a protocol this build does not have, an `smtp` profile with no host or no port) is
 * refused outright, because a half-entered server is the shape that would make the read-out claim
 * something the user never finished typing.
 */
export function parseUserPreferences(value: unknown): UserPreferences | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  if (findSecretShapedKeys(value).length) return null;
  const raw = value as Record<string, unknown>;
  const mailRaw = groupOf(raw.mail);
  const assistRaw = groupOf(raw.assistance);
  const appRaw = groupOf(raw.application);
  const calcRaw = groupOf(raw.calculations);
  if (
    mailRaw === "corrupt" ||
    assistRaw === "corrupt" ||
    appRaw === "corrupt" ||
    calcRaw === "corrupt"
  ) {
    return null;
  }
  const mail = mailRaw ?? {};
  const assist = assistRaw ?? {};
  const app = appRaw ?? {};
  const calc = calcRaw ?? {};

  const protocol = typeof mail.protocol === "string" ? mail.protocol : "";
  if (mailRaw && !MAIL_PROTOCOLS.includes(protocol as MailProtocol)) return null;
  const security = typeof mail.security === "string" ? mail.security : "";
  if (mailRaw && !MAIL_SECURITY_PROTOCOLS.includes(security as MailSecurity)) return null;

  const host = mailHostValue(mail.host);
  const port = mail.port === null || mail.port === undefined ? null : portValue(mail.port);
  if (protocol === "smtp" && (!host || port === null)) return null;
  if (protocol === "none" && (host || port !== null)) return null;

  const startup = app.startupWindow;
  // "remember" is the select's own first option and means "no choice made"; any other value has to be
  // a window this build still has, or the record is refused rather than opening a blank screen.
  const startupChoice = startup === STARTUP_WINDOW_REMEMBER ? null : startup;
  if (startupChoice !== null && startupChoice !== undefined && startupWindowValue(startupChoice) === null) {
    return null;
  }

  const mailOut: UserMailPreferences = {
    protocol: (protocol || DEFAULT_USER_PREFERENCES.mail.protocol) as MailProtocol,
    security: (security || DEFAULT_USER_PREFERENCES.mail.security) as MailSecurity,
    profileName: oneLine(mail.profileName, MAIL_FIELD_LIMITS.profileName),
    host,
    port,
    userName: oneLine(mail.userName, MAIL_FIELD_LIMITS.userName),
    returnAddress: emailValue(mail.returnAddress),
  };
  return {
    mail: mailOut,
    assistance: {
      useNewResourceWizard: yesNo(assist.useNewResourceWizard),
      useNewActivityWizard: yesNo(assist.useNewActivityWizard),
    },
    application: {
      startupWindow: startupWindowValue(startup),
      showIssueNavigatorAtStartup: yesNo(app.showIssueNavigatorAtStartup),
      showWelcomeAtStartup: yesNo(app.showWelcomeAtStartup),
    },
    calculations: { retainLag: yesNo(calc.retainLag) },
  };
}

/** A group is absent (null), corrupt ("corrupt"), or a bag of fields. */
function groupOf(value: unknown): Record<string, unknown> | null | "corrupt" {
  if (value === undefined || value === null) return null;
  if (typeof value !== "object" || Array.isArray(value)) return "corrupt";
  return value as Record<string, unknown>;
}

/** The select's first value: "the window I last used", which is what a null startupWindow means. */
export const STARTUP_WINDOW_REMEMBER = "remember";

/** The window a submitted form names, or null for "remember" and for anything this build lacks. */
export function startupWindowValue(raw: unknown): WorkspaceMenuKey | null {
  const value = typeof raw === "string" ? raw.trim() : "";
  if (!value || value === STARTUP_WINDOW_REMEMBER) return null;
  return isWorkspaceMenuKey(value) ? (value as WorkspaceMenuKey) : null;
}

/**
 * The form the dialog submits, read the same way the layout patch is read: by the names the panels
 * carry. Entries whose name is not one this module owns are ignored, and an entry whose name is
 * secret-shaped is refused rather than dropped in silence - the caller reports the refusal count, so
 * a panel that grows a Password field fails loudly instead of storing nothing and looking fine.
 */
export function parseUserPreferencesForm(data: FormData): {
  preferences: UserPreferences;
  refusals: string[];
  errors: string[];
} {
  const refusals: string[] = [];
  for (const name of data.keys()) {
    if (!name.startsWith("userPrefs.")) continue;
    if (secretShapedName(name.slice("userPrefs.".length))) refusals.push(name);
  }
  const owned = new Set(userPreferenceFormNames());
  const mail: Record<string, unknown> = {};
  const assistance: Record<string, unknown> = {};
  const application: Record<string, unknown> = {};
  const calculations: Record<string, unknown> = {};
  // Keyed by the group each owned name starts with, so a fifth panel is read by the same walk rather
  // than by a third arm of a chain that silently files an unknown group under `application`.
  const buckets: Record<string, Record<string, unknown>> = { mail, assistance, application, calculations };
  for (const [name, value] of data.entries()) {
    if (!name.startsWith("userPrefs.")) continue;
    const field = name.slice("userPrefs.".length);
    if (!owned.has(field)) continue;
    const [group, key] = field.split(".") as [string, string];
    const bucket = buckets[group];
    if (!bucket) continue;
    if (bucket[key] === undefined) bucket[key] = value;
  }
  const errors: string[] = [];
  const protocol = String(mail.protocol ?? "none");
  if (!MAIL_PROTOCOLS.includes(protocol as MailProtocol)) errors.push("MAIL_PROTOCOL_INVALID");
  const security = String(mail.security ?? "tls");
  if (!MAIL_SECURITY_PROTOCOLS.includes(security as MailSecurity)) errors.push("MAIL_SECURITY_INVALID");
  const host = mailHostValue(mail.host);
  const returnAddress = emailValue(mail.returnAddress);
  const port = mail.port === undefined || String(mail.port).trim() === "" ? null : portValue(mail.port);
  if (protocol === "smtp") {
    // One message per field: a host that was typed but is not a host is invalid, and only an empty one
    // is missing. Saying both would read as two problems where the user made one.
    if (mail.host && !host) errors.push("MAIL_HOST_INVALID");
    else if (!host) errors.push("MAIL_HOST_REQUIRED");
    if (port === null) errors.push(mail.port ? "MAIL_PORT_INVALID" : "MAIL_PORT_REQUIRED");
  }
  // The optional return address is reported last, in the order the panel lists its fields.
  if (mail.returnAddress && !returnAddress) errors.push("MAIL_RETURN_ADDRESS_INVALID");
  const startupRaw = String(application.startupWindow ?? "");
  if (startupRaw && startupRaw !== "remember" && !isWorkspaceMenuKey(startupRaw)) {
    errors.push("STARTUP_WINDOW_INVALID");
  }
  const preferences: UserPreferences = {
    mail: {
      protocol: (MAIL_PROTOCOLS.includes(protocol as MailProtocol) ? protocol : "none") as MailProtocol,
      security: (MAIL_SECURITY_PROTOCOLS.includes(security as MailSecurity)
        ? security
        : "tls") as MailSecurity,
      profileName: oneLine(mail.profileName, MAIL_FIELD_LIMITS.profileName),
      host: protocol === "smtp" ? host : "",
      port: protocol === "smtp" ? port : null,
      userName: oneLine(mail.userName, MAIL_FIELD_LIMITS.userName),
      returnAddress,
    },
    assistance: {
      // An unchecked HTML checkbox sends nothing at all, so presence is the answer; yesNo keeps a
      // hand-built FormData with an explicit "off" reading as unchecked too.
      useNewResourceWizard: yesNo(assistance.useNewResourceWizard),
      useNewActivityWizard: yesNo(assistance.useNewActivityWizard),
    },
    application: {
      startupWindow: startupWindowValue(startupRaw),
      showIssueNavigatorAtStartup: yesNo(application.showIssueNavigatorAtStartup),
      showWelcomeAtStartup: yesNo(application.showWelcomeAtStartup),
    },
    calculations: { retainLag: yesNo(calculations.retainLag) },
  };
  return { preferences, refusals, errors };
}

function preferencesStorageKey(userId: string): string {
  return `${WORKSPACE_USER_PREFERENCES_STORAGE_KEY}:${userId}`;
}

/**
 * The exact string a write stores. Separated from `writeUserPreferences` so the no-secret claim can be
 * measured on the payload itself - the same object the browser would receive - rather than on the
 * fields the panel happens to render, and so a caller can refuse a record before touching storage.
 */
export function serialiseUserPreferences(preferences: UserPreferences): string {
  const secret = findSecretShapedKeys(preferences);
  if (secret.length) throw new Error(`SECRET_FIELD_REFUSED:${secret.join(",")}`);
  const revalidated = parseUserPreferences(preferences);
  if (!revalidated) throw new Error("PREFERENCES_INVALID");
  return JSON.stringify(revalidated);
}

/** A fresh copy of the shipped defaults, so no caller can edit the frozen table by accident. */
export function defaultUserPreferences(): UserPreferences {
  return structuredCloneOf(DEFAULT_USER_PREFERENCES);
}

/** An empty user id addresses no row, so a signed-out shell cannot read or write one. */
const MAX_USER_ID_LENGTH = 200;

export function readUserPreferences(
  userId: string,
  storage?: PreferenceStorage | null,
): UserPreferences {
  const user = userId.trim();
  if (!user || user.length > MAX_USER_ID_LENGTH) return structuredCloneOf(DEFAULT_USER_PREFERENCES);
  const raw = readStoredValue(preferencesStorageKey(user), storage);
  if (!raw) return structuredCloneOf(DEFAULT_USER_PREFERENCES);
  try {
    return parseUserPreferences(JSON.parse(raw)) ?? structuredCloneOf(DEFAULT_USER_PREFERENCES);
  } catch {
    // Corrupted storage reads as the shipped defaults, never as a crash and never as a guess.
    return structuredCloneOf(DEFAULT_USER_PREFERENCES);
  }
}

export function writeUserPreferences(
  userId: string,
  preferences: UserPreferences,
  storage?: PreferenceStorage | null,
): { ok: boolean; reason: string | null } {
  const user = userId.trim();
  if (!user || user.length > MAX_USER_ID_LENGTH) return { ok: false, reason: "USER_ID_INVALID" };
  // Refuse before anything is stored: a record carrying a credential-shaped key is not written, not
  // stripped, and not logged - the caller gets the reason and the payload stays in the page. The
  // serialiser is the one the read path is measured against, so no second rule can drift from it.
  let payload: string;
  try {
    payload = serialiseUserPreferences(preferences);
  } catch (error) {
    return { ok: false, reason: error instanceof Error ? error.message : "PREFERENCES_INVALID" };
  }
  writeStoredValue(preferencesStorageKey(user), payload, storage);
  return { ok: true, reason: null };
}

/** The record is gone, so the next boot forgets the choice too. Used by the tests and by Forget. */
export function clearUserPreferences(userId: string, storage?: PreferenceStorage | null): void {
  const user = userId.trim();
  if (!user) return;
  writeStoredValue(preferencesStorageKey(user), null, storage);
}

/**
 * The windows the Startup Window list can name: the module's own window list, read from
 * WORKSPACE_NAVIGATION rather than retyped here, so a window added to the navigation appears in the
 * dialog on the same commit and a window removed from it cannot survive in a stored preference.
 */
export function startupWindowOptions(): readonly WorkspaceMenuKey[] {
  return WORKSPACE_NAVIGATION.map((item) => item.key);
}

/** The label a window carries in the dialog, in the language the workspace is showing. */
export function startupWindowLabel(key: WorkspaceMenuKey): { en: string; fa: string } {
  const item = WORKSPACE_NAVIGATION.find((entry) => entry.key === key);
  return item ? { en: item.label.en, fa: item.label.fa } : { en: key, fa: key };
}

/**
 * Which window a boot opens. Help's Application tab makes the stored choice the window "displayed
 * each time you open the module" (engineering:28667-28669), and ch.12 printed p.9 gives each industry
 * a default startup window; an address in the URL still wins over both, because a bookmark is the
 * user asking for that module in this tab. A preference that names a window this build no longer has
 * is dropped by `parseUserPreferences`, so the fallback is reached rather than a blank screen.
 */
export function resolveStartupMenu(input: {
  preferences: UserPreferences;
  pathMenu: WorkspaceMenuKey | null | undefined;
  rememberedMenu: WorkspaceMenuKey | null | undefined;
}): WorkspaceMenuKey | null {
  return input.pathMenu ?? input.preferences.application.startupWindow ?? input.rememberedMenu ?? null;
}

/** Whether adding one kind of row is guided. `Set wizard options` is the whole of row 114's claim. */
export function wizardEnabledFor(preferences: UserPreferences, kind: "activity" | "resource"): boolean {
  return kind === "activity"
    ? preferences.assistance.useNewActivityWizard
    : preferences.assistance.useNewResourceWizard;
}

/**
 * Whether Edit > Dissolve keeps the lag it found. This is Help's "Regain lag" box (the reference page
 * names it at engineering:29500-29503, the procedure that points here calls it "Retain lag" at
 * :11329), and the dissolve request is the one place in this build where it can act: unmarked,
 * `activityDissolveRequest` sends `retain_lag: false` and the server applies the zero-lag rejoin it
 * documents as the default (src/construction_pm/activity_dissolve_api.py:91, and the same rule the
 * client's own preview uses in apps/web/src/activity-dissolve.ts:38). Marked, the predecessor's lag is
 * added to the successor's and carried onto the link the dissolve creates.
 */
export function retainLagForDissolve(preferences: UserPreferences): boolean {
  return preferences.calculations.retainLag === true;
}

/**
 * Help's Welcome dialog carries "Do not show this window again" (engineering:37575-37578), and that
 * one box decides one field. The record is rewritten from itself rather than from a form parse
 * because the Welcome dialog submits none of the E-mail, Assistance, Startup Window or Calculations
 * fields: a parse of its partial form would read those absent groups as the shipped defaults and
 * silently clear the account's mail profile or turn Retain lag back off.
 */
export function withWelcomeSuppressed(preferences: UserPreferences): UserPreferences {
  return {
    mail: { ...preferences.mail },
    assistance: { ...preferences.assistance },
    application: { ...preferences.application, showWelcomeAtStartup: false },
    calculations: { ...preferences.calculations },
  };
}

/**
 * The two dialogs `Set startup options` offers at startup (pages.txt:2336-2343). The order is the
 * order Help's own module starts them in: the Welcome dialog chooses which project the session is
 * about to work in, and the Issue Navigator then reports on what is open.
 */
export function startupDialogsFor(preferences: UserPreferences): { welcome: boolean; issueNavigator: boolean } {
  return {
    welcome: preferences.application.showWelcomeAtStartup,
    issueNavigator: preferences.application.showIssueNavigatorAtStartup,
  };
}

/**
 * The lines the E-mail tab shows back. A browser cannot reach an SMTP server, so what the stored
 * profile can legitimately do is state, in the user's own words, what mail this account is
 * addressed to and where replies return - and say plainly when nothing is addressed at all.
 */
export function mailReadout(preferences: UserPreferences): {
  protocol: string;
  server: string;
  sender: string;
  returns: string;
} {
  const { mail } = preferences;
  return {
    protocol: mail.protocol,
    server: mail.protocol === "smtp" ? `${mail.host}:${mail.port ?? ""} (${mail.security})` : "none",
    sender: mail.userName || mail.profileName || "",
    returns: mail.returnAddress || mail.userName || mail.profileName || "",
  };
}

/** A structural clone that works in every runtime this module is loaded in, including node:test. */
function structuredCloneOf<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}
