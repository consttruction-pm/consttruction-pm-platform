import assert from "node:assert/strict";
import test from "node:test";
import { activityDissolveRequest, dissolvePlan } from "./activity-dissolve.js";
import type { WorkspaceRelationshipRow } from "./workspace-model.js";
import {
  DEFAULT_USER_PREFERENCES,
  MAIL_SECURITY_PORTS,
  USER_PREFERENCE_FIELD_NAMES,
  WORKSPACE_USER_PREFERENCES_STORAGE_KEY,
  clearUserPreferences,
  defaultUserPreferences,
  findSecretShapedKeys,
  mailReadout,
  parseUserPreferences,
  parseUserPreferencesForm,
  readUserPreferences,
  resolveStartupMenu,
  retainLagForDissolve,
  secretShapedName,
  serialiseUserPreferences,
  startupDialogsFor,
  startupWindowOptions,
  wizardEnabledFor,
  withWelcomeSuppressed,
  writeUserPreferences,
  type UserPreferences,
} from "./workspace-user-preferences.js";
import type { PreferenceStorage } from "./workspace-preferences.js";

function memoryStorage(initial: Record<string, string> = {}): PreferenceStorage & { values: Map<string, string> } {
  const values = new Map(Object.entries(initial));
  return {
    values,
    getItem: (key) => values.get(key) ?? null,
    setItem: (key, value) => { values.set(key, value); },
    removeItem: (key) => { values.delete(key); },
  };
}

const SMTP: UserPreferences = {
  mail: {
    protocol: "smtp",
    security: "tls",
    profileName: "Planning Mail",
    host: "mail.cubi.example",
    port: 587,
    userName: "planner",
    returnAddress: "returns@cubi.example",
  },
  assistance: { useNewResourceWizard: true, useNewActivityWizard: false },
  application: { startupWindow: "wbs", showIssueNavigatorAtStartup: true, showWelcomeAtStartup: false },
  calculations: { retainLag: true },
};

test("the three Help procedures round-trip through one per-user record", () => {
  const storage = memoryStorage();
  const written = writeUserPreferences("user-1", SMTP, storage);
  assert.equal(written.ok, true, written.reason ?? undefined);
  const back = readUserPreferences("user-1", storage);
  assert.deepEqual(back, SMTP, "every field of rows 113, 114 and 116 and the Calculations box reads back as it was stored");
  assert.deepEqual(
    readUserPreferences("user-2", storage),
    DEFAULT_USER_PREFERENCES,
    "a preference never crosses from one account to another",
  );
  assert.equal(storage.values.has(`${WORKSPACE_USER_PREFERENCES_STORAGE_KEY}:user-1`), true);
  clearUserPreferences("user-1", storage);
  assert.deepEqual(readUserPreferences("user-1", storage), DEFAULT_USER_PREFERENCES);
  assert.equal(storage.values.size, 0, "clearing removes the row instead of leaving an empty object");
});

test("nothing is stored until the user asks, so an untouched session boots as it did before", () => {
  const storage = memoryStorage();
  assert.deepEqual(readUserPreferences("user-1", storage), DEFAULT_USER_PREFERENCES);
  assert.equal(
    resolveStartupMenu({ preferences: DEFAULT_USER_PREFERENCES, pathMenu: null, rememberedMenu: "cost" }),
    "cost",
    "the remembered window still wins while no Startup Window was chosen",
  );
  assert.equal(wizardEnabledFor(DEFAULT_USER_PREFERENCES, "activity"), false);
  assert.equal(wizardEnabledFor(DEFAULT_USER_PREFERENCES, "resource"), false);
});

test("the Startup Window outranks the remembered menu, and an address still outranks both", () => {
  const input = { preferences: SMTP, pathMenu: null, rememberedMenu: "cost" as const };
  assert.equal(resolveStartupMenu(input), "wbs", "Application > Startup Window is the window the module opens with");
  assert.equal(
    resolveStartupMenu({ ...input, pathMenu: "issues" }),
    "issues",
    "a bookmarked /app/issues opens issues: the URL is asked for in this tab, the preference every tab",
  );
  assert.equal(
    resolveStartupMenu({ ...input, preferences: { ...SMTP, application: { ...SMTP.application, startupWindow: null } } }),
    "cost",
  );
});

test("a Startup Window this build no longer has is refused rather than opened", () => {
  const storage = memoryStorage({
    [`${WORKSPACE_USER_PREFERENCES_STORAGE_KEY}:u`]: JSON.stringify({
      ...SMTP,
      application: { ...SMTP.application, startupWindow: "no-such-window" },
    }),
  });
  assert.deepEqual(readUserPreferences("u", storage), DEFAULT_USER_PREFERENCES);
  const form = new FormData();
  form.set("userPrefs.application.startupWindow", "no-such-window");
  const parsed = parseUserPreferencesForm(form);
  assert.deepEqual(parsed.errors, ["STARTUP_WINDOW_INVALID"]);
  assert.equal(parsed.preferences.application.startupWindow, null);
});

test("the Startup Window list is the window list itself, not a table typed here", () => {
  const options = startupWindowOptions();
  assert.ok(options.includes("schedule") && options.includes("resources"));
  assert.equal(new Set(options).size, options.length, "no window is offered twice");
});

test("the wizard boxes decide how a row is added, and only that", () => {
  assert.equal(wizardEnabledFor(SMTP, "resource"), true);
  assert.equal(wizardEnabledFor(SMTP, "activity"), false);
  assert.equal(wizardEnabledFor({ ...SMTP, assistance: { useNewResourceWizard: false, useNewActivityWizard: true } }, "activity"), true);
});

/** A relationship row, the shape the shell's own relationship register holds. */
function link(
  predecessorId: string,
  successorId: string,
  type: WorkspaceRelationshipRow["type"],
  lagValue = "0",
): WorkspaceRelationshipRow {
  return {
    id: `${predecessorId}>${successorId}`,
    predecessorId,
    successorId,
    type,
    lagValue,
    lagUnit: "d",
    recordRevision: 1,
  };
}

test("the Calculations box decides the lag a dissolve carries, and nothing else", () => {
  // engineering:29500-29503 draws the line the box sits on: retained, "the lag from the predecessor
  // relationship is added to the lag from the successor relationship and applied to the newly created
  // relationship"; unmarked, "the newly created relationship has zero lag".
  assert.equal(retainLagForDissolve(DEFAULT_USER_PREFERENCES), false, "an account that never opened the dialog dissolves exactly as it did before the box existed");
  assert.equal(retainLagForDissolve(SMTP), true);
  const rows = [link("A1", "A2", "FS", "1"), link("A2", "A3", "FF", "2")];
  const retained = dissolvePlan("A2", rows, { retainLag: retainLagForDissolve(SMTP) });
  const plain = dissolvePlan("A2", rows, { retainLag: retainLagForDissolve(DEFAULT_USER_PREFERENCES) });
  assert.equal(retained.created.length, 1);
  assert.equal(retained.created[0].lagValue, "3", "1d + 2d, the sum the reference page states");
  assert.equal(retained.created[0].lagUnit, "d");
  assert.equal(plain.created[0].lagValue, "0", "the same row pair, unmarked, rejoins at zero");
  assert.equal(
    activityDissolveRequest({ expectedRevision: 4, idempotencyKey: "k-1", retainLag: retainLagForDissolve(SMTP) }).retain_lag,
    true,
    "the box reaches the field the server reads, not only the sentence the confirmation prints",
  );
  assert.equal(
    activityDissolveRequest({ expectedRevision: 4, idempotencyKey: "k-2", retainLag: retainLagForDissolve(DEFAULT_USER_PREFERENCES) }).retain_lag,
    false,
  );
  // One box, one effect: it is not a second switch for the wizard or the mail profile.
  assert.equal(wizardEnabledFor(SMTP, "resource"), true);
  assert.equal(mailReadout(SMTP).server, "mail.cubi.example:587 (tls)");
});

test("the Calculations group is absent-safe and corrupt-refusing like the others", () => {
  const legacy = { mail: SMTP.mail, assistance: SMTP.assistance, application: SMTP.application };
  const parsed = parseUserPreferences(legacy);
  assert.ok(parsed);
  assert.deepEqual(parsed.calculations, DEFAULT_USER_PREFERENCES.calculations, "a record written before the tab existed keeps the zero-lag default");
  assert.equal(parseUserPreferences({ ...legacy, calculations: "retain" }), null, "a group that is there and wrong is refused, not read as unchecked");
  assert.equal(parseUserPreferences({ ...legacy, calculations: [true] }), null);
  assert.deepEqual(findSecretShapedKeys({ ...legacy, calculations: { retainLag: true } }), []);
  assert.equal(secretShapedName("calculations.retainLag"), false);
});

test("an smtp profile without a server or a port is refused, not half-kept", () => {
  assert.equal(parseUserPreferences({ ...SMTP, mail: { ...SMTP.mail, host: "" } }), null);
  assert.equal(parseUserPreferences({ ...SMTP, mail: { ...SMTP.mail, port: null } }), null);
  assert.equal(parseUserPreferences({ ...SMTP, mail: { ...SMTP.mail, port: 70000 } }), null);
  assert.equal(parseUserPreferences({ ...SMTP, mail: { ...SMTP.mail, security: "quic" } }), null);
  assert.equal(parseUserPreferences({ ...SMTP, mail: { ...SMTP.mail, protocol: "mapi" } }), null);
  // "none" means nothing is addressed, so a record that names a server under it is a contradiction.
  assert.equal(parseUserPreferences({ ...SMTP, mail: { ...SMTP.mail, protocol: "none", host: "x.example", port: 25 } }), null);
});

test("a group written before this unit existed reads back as its defaults", () => {
  const parsed = parseUserPreferences({ mail: { protocol: "none", security: "tls", host: "", port: null, profileName: "", userName: "", returnAddress: "" } });
  assert.ok(parsed);
  assert.deepEqual(parsed.assistance, DEFAULT_USER_PREFERENCES.assistance);
  assert.deepEqual(parsed.application, DEFAULT_USER_PREFERENCES.application);
});

test("the form is read by the names the panels carry, and the server fields follow the protocol", () => {
  const form = new FormData();
  form.set("userPrefs.mail.protocol", "smtp");
  form.set("userPrefs.mail.security", "ssl");
  form.set("userPrefs.mail.profileName", " Planning Mail ");
  form.set("userPrefs.mail.host", "MAIL.CUBI.Example");
  form.set("userPrefs.mail.port", "465");
  form.set("userPrefs.mail.userName", "planner");
  form.set("userPrefs.mail.returnAddress", "Returns@CUBI.example");
  form.append("userPrefs.assistance.useNewResourceWizard", "on");
  form.set("userPrefs.application.startupWindow", "schedule");
  form.append("userPrefs.application.showWelcomeAtStartup", "on");
  form.append("userPrefs.calculations.retainLag", "on");
  form.set("formats.units", "hours");
  form.set("unrelated.field", "ignored");
  const parsed = parseUserPreferencesForm(form);
  assert.deepEqual(parsed.errors, []);
  assert.deepEqual(parsed.refusals, [], "the layout patch's own names are not preferences and are not refused");
  assert.deepEqual(parsed.preferences.mail, {
    protocol: "smtp",
    security: "ssl",
    profileName: "Planning Mail",
    host: "mail.cubi.example",
    port: 465,
    userName: "planner",
    returnAddress: "returns@cubi.example",
  });
  assert.equal(parsed.preferences.assistance.useNewResourceWizard, true);
  assert.equal(parsed.preferences.assistance.useNewActivityWizard, false, "an unchecked checkbox sends nothing");
  assert.equal(parsed.preferences.application.startupWindow, "schedule");
  assert.equal(parsed.preferences.application.showWelcomeAtStartup, true);
  assert.equal(parsed.preferences.application.showIssueNavigatorAtStartup, false);
  assert.equal(parsed.preferences.calculations.retainLag, true, "a marked box sends the one value the panel carries");

  const cleared = new FormData();
  cleared.set("userPrefs.mail.protocol", "none");
  cleared.set("userPrefs.mail.host", "mail.cubi.example");
  cleared.set("userPrefs.mail.port", "25");
  const off = parseUserPreferencesForm(cleared);
  assert.deepEqual(off.errors, [], "a protocol that names no server needs neither a host nor a port");
  assert.equal(off.preferences.mail.host, "");
  assert.equal(off.preferences.mail.port, null);
  assert.equal(off.preferences.calculations.retainLag, false, "an unchecked box sends nothing at all, which is the zero-lag default");
});

test("the mandatory port and the address shape report what they refuse", () => {
  const form = new FormData();
  form.set("userPrefs.mail.protocol", "smtp");
  form.set("userPrefs.mail.host", "smtp.example");
  const parsed = parseUserPreferencesForm(form);
  assert.deepEqual(parsed.errors, ["MAIL_PORT_REQUIRED"], "engineering:30948 makes SMTP Port mandatory");
  const bad = new FormData();
  bad.set("userPrefs.mail.protocol", "smtp");
  bad.set("userPrefs.mail.host", "https://smtp.example/send");
  bad.set("userPrefs.mail.port", "587");
  bad.set("userPrefs.mail.returnAddress", "not-an-address");
  const errors = parseUserPreferencesForm(bad).errors;
  assert.deepEqual(errors, ["MAIL_HOST_INVALID", "MAIL_RETURN_ADDRESS_INVALID"]);
});

test("choosing a Security value brings the port that matches it", () => {
  assert.deepEqual(MAIL_SECURITY_PORTS, { none: 25, ssl: 465, tls: 587 });
});

test("the read-out says what is addressed and what returns, and never more", () => {
  assert.deepEqual(mailReadout(SMTP), {
    protocol: "smtp",
    server: "mail.cubi.example:587 (tls)",
    sender: "planner",
    returns: "returns@cubi.example",
  });
  const bare = mailReadout(defaultUserPreferences());
  assert.equal(bare.server, "none");
  assert.equal(bare.returns, "", "with no profile typed, nothing is claimed about where mail goes");
});

test("no secret is stored, on any path, under any spelling", () => {
  const withPassword = { ...SMTP, mail: { ...SMTP.mail, password: "hunter2" } } as unknown as UserPreferences;
  const written = writeUserPreferences("u", withPassword, memoryStorage());
  assert.equal(written.ok, false);
  assert.match(written.reason ?? "", /^SECRET_FIELD_REFUSED/);
  assert.throws(() => serialiseUserPreferences({ ...SMTP, mailPassword: "x" } as unknown as UserPreferences), /SECRET_FIELD_REFUSED/);
  assert.throws(() => serialiseUserPreferences({ ...SMTP, mail: { ...SMTP.mail, smtpPassword: "x" } } as unknown as UserPreferences));
  assert.equal(
    parseUserPreferences({ ...SMTP, application: { ...SMTP.application, token: "abc" } }),
    null,
    "a credential-shaped key at any depth fails the whole record",
  );
  const form = new FormData();
  form.set("userPrefs.mail.protocol", "none");
  form.set("userPrefs.mail.password", "hunter2");
  form.set("userPrefs.assistance.useNewResourceWizard", "on");
  const parsed = parseUserPreferencesForm(form);
  assert.deepEqual(parsed.refusals, ["userPrefs.mail.password"]);
  assert.equal(serialiseUserPreferences(parsed.preferences).includes("hunter2"), false);
});

test("the fields this module owns are never themselves secret-shaped", () => {
  for (const name of USER_PREFERENCE_FIELD_NAMES) {
    assert.equal(secretShapedName(name.slice("userPrefs.".length)), false, `${name} would be refused by this unit's own guard`);
  }
  assert.deepEqual(findSecretShapedKeys(SMTP), []);
  assert.match(serialiseUserPreferences(SMTP), /"profileName"/);
  assert.equal(/pass/i.test(serialiseUserPreferences(SMTP)), false, "the payload carries no password-shaped text at all");
});

test("the Welcome box 'Do not show this window again' rewrites one field and no more", () => {
  const suppressed = withWelcomeSuppressed(SMTP);
  assert.equal(suppressed.application.showWelcomeAtStartup, false);
  assert.deepEqual(suppressed.mail, SMTP.mail, "a dialog that never asked about mail cannot clear the mail profile");
  assert.deepEqual(suppressed.assistance, SMTP.assistance);
  assert.equal(suppressed.application.showIssueNavigatorAtStartup, true);
  assert.equal(suppressed.application.startupWindow, "wbs");
  assert.deepEqual(suppressed.calculations, SMTP.calculations, "and it cannot turn Retain lag off behind the user's back");
  const storage = memoryStorage();
  assert.equal(writeUserPreferences("u", suppressed, storage).ok, true);
  assert.deepEqual(readUserPreferences("u", storage), suppressed);
});

test("the two at-startup dialogs are the record's own two boxes", () => {
  assert.deepEqual(startupDialogsFor(SMTP), { welcome: false, issueNavigator: true });
  assert.deepEqual(startupDialogsFor(defaultUserPreferences()), { welcome: false, issueNavigator: false });
  assert.deepEqual(
    startupDialogsFor({ ...SMTP, application: { ...SMTP.application, showWelcomeAtStartup: true } }),
    { welcome: true, issueNavigator: true },
  );
});

test("corrupted storage reads as the shipped defaults, never as a crash", () => {
  const key = `${WORKSPACE_USER_PREFERENCES_STORAGE_KEY}:u`;
  for (const raw of ["{", "[]", "null", "\"smtp\"", JSON.stringify({ mail: "x" })]) {
    assert.deepEqual(readUserPreferences("u", memoryStorage({ [key]: raw })), DEFAULT_USER_PREFERENCES, raw);
  }
  assert.equal(writeUserPreferences("   ", SMTP, memoryStorage()).ok, false, "an empty user id addresses no row");
});
