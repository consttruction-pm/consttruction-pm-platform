/**
 * Line 1, ADM-004o — the three tabs of Edit > User Preferences that this build had never shown in a
 * browser: E-mail (GAP row 113), Assistance (row 114) and the Startup Window half of Application
 * (row 116). The walk paints the panels, saves a mail profile, refuses a credential-shaped entry, marks
 * the two wizard boxes and watches which form the next New Activity press opens, then boots the app
 * twice more to see whether the Application tab's choices are what a fresh load actually does.
 *
 * What Help says, and where the corpus proves it (docs/reference/help, footer-named pages):
 *   user-guide:2223-2249 is the E-mail tab procedure — "Email Protocol", the Profile Name the machine's
 *   mail profile answers, "Outgoing Mail Server (SMTP)", "Security", "SMTP Port", "User Name", "User
 *   Email Address" — with the Password button in steps 4 and 8, and engineering:30933-30955 is the same
 *   tab's reference page, which groups those fields as E-mail Protocol, Mail Server Login and Mail
 *   Configuration. engineering:30948 is the one mandatory mark on the tab: "SMTP Port … This field is
 *   mandatory" beside "Outgoing Mail Server", and :30946-30947 give Security its three values (SSL, TLS,
 *   or none).
 *   user-guide:2254-2260 is the Assistance procedure and it is two sentences long: "To use the New
 *   Resource wizard, mark the Use New Resource Wizard checkbox. To use the New Activity wizard, mark the
 *   Use New Activity Wizard checkbox." What the boxes are for is :2961-2963: "If the Use New Resource
 *   Wizard checkbox is marked in the User Preferences dialog box, the New Resource Wizard displays each
 *   time you add a resource to guide you through the process", and engineering:10940-10942 is the same
 *   sentence for activities.
 *   engineering:28665-28682 is the Application tab's "Application Startup Window" section: the window
 *   "displayed each time you open the module", plus "Show the Issue Navigator dialog at startup" and
 *   "Show the Welcome dialog at startup".
 *
 * The boundary this unit was given, and which decides most of what is asserted here: no secret ever
 * lands in a stored preference, a log, or an artifact. The panel therefore omits the Password button
 * rather than painting it empty (workspace-dialogs.ts:1179), and this walk proves the absence three
 * ways rather than once: the control is not in the DOM, its name is not in the payload the OK press
 * submits, and its name is not in the record the browser keeps. Scenario 03 then plants a credential
 * field the product does not ship and shows the same instrument reads it — an absence claim from a probe
 * that cannot see anything is worth nothing.
 *
 * What this harness measures, as opposed to what the unit's own tests measure:
 * `apps/web/src/workspace-user-preferences.test.ts` drives the parser against a hand-built FormData,
 * `apps/web/src/workspace-create-wizard.test.ts` drives the guide over a fake form, and
 * `tests/test_user_preference_register_v26.py` proves over the served preview's own routes and schema
 * that no user-tier preference route exists and no credential-shaped key or value survives anywhere in
 * the stored rows. None of them can show that the dialog this deployment ships paints the three printed
 * groups, that pressing OK with the boxes marked changes which form the *real* New Activity button
 * opens, or that a boot of the *real* page honours the Application tab. Those are the three claims here.
 *
 * Measured facts this harness depends on (read on the tree it runs on):
 *   - the register lives in `localStorage` under `cubi:workspace-user-preferences:v1:<user id>` and
 *     nowhere else: the prefix is `WORKSPACE_USER_PREFERENCES_STORAGE_KEY` (workspace-user-preferences.ts:60)
 *     and the per-account suffix is `preferencesStorageKey` (:399). `onUserPreferences` is
 *     `writeUserPreferences` plus a re-render (main.ts:6452-6456) and issues no request of its own.
 *   - an accepted OK is not request-free, and the second dispatch of this walk is what found that out. The
 *     preference route stores and does not return: it falls through to the layout patch, which the same
 *     dialog also owns (`onUserPreferences` at workspace-desktop-shell.ts:4571, `onLayoutOptions` at :4762).
 *     The dialog carries the Time Units tab, and a submitted `formats.*` key is enough to mark the
 *     presentation changed (workspace-dialogs.ts:4840-4842), so the save appends a layout revision and posts
 *     `LAYOUT_PATH` (main.ts:5060-5083). That is the pre-existing presentation contract, not a preference
 *     write: the two routes in `PREF_PATHS` stay untouched, and the register's vocabulary appears in no body,
 *     those publishes included - their captured preview is column layout alone. So what this walk claims is
 *     not "scenarios 01-04 issue no request", which the served tree falsifies, but the shape that is both
 *     true and breakable: one publish per accepted press and none per refusal, counted in the artifact as
 *     `layoutPublishes` against `acceptedPresses` rather than asserted empty.
 *   - the Resources window is opened rather than assumed, which is the third dispatch's failure: the walk
 *     clicked `[data-window-tab="resources"]` outright, and a strip paints a tab only for a window the
 *     persisted set already holds (workspace-desktop-shell.ts:2500), nothing at all while the workspace is
 *     tiled (:2495). `openResourcesWindow` drives the tab when it is painted and the Organization > Resources
 *     menu row when it is not, then waits for the shell's own active-window marker.
 *   - the OK press is parsed by the shell before the dialog is allowed to close
 *     (workspace-desktop-shell.ts:4531-4534), and that press refuses out loud: a refusal or an error writes
 *     the notice and returns without storing (:4557-4563), so a refusal is observable as "the dialog is
 *     still open and the record did not move". An accepted press is the opposite shape and has to be: the
 *     route closes the dialog at :4570 *before* it calls the store at :4571, because `onUserPreferences`
 *     re-renders the shell and `renderDesktopShell` re-opens whatever dialog was open when it started
 *     (:3041-3043). Closing after that hand-off releases a node the render had already replaced, which is
 *     how the second dispatch of this walk found an accepted save leaving a standing dialog behind.
 *   - `parseUserPreferencesForm` only judges names inside its own namespace (workspace-user-preferences.ts:335-338)
 *     — the Password tab's three `accountPassword.*` entries belong to another contract and are
 *     `disabled` until its own button is pressed (account-password.ts:455), so they are not in a plain
 *     payload at all. The planted mutant is named `userPrefs.mail.password`, which is the shape a future
 *     panel would actually use.
 *   - the port is mandatory *conditionally*: `syncUserPreferencePanels` clears and disables the server
 *     fields under a protocol that names none, and re-labels the port's placeholder from Security
 *     (workspace-user-preferences.ts MAIL_SECURITY_PORTS: none 25, ssl 465, tls 587). Both halves are read
 *     off the live controls, not off the module. That panel is reached only through `syncPreferenceSamples`
 *     (workspace-dialogs.ts:1526, which calls it at :1546), and the shell calls that for a control whose
 *     name is on its live list (workspace-desktop-shell.ts:4395 on change, :4489 on input) - the first
 *     dispatch of this walk found the list named `formats.*` alone, which made every rule above true at
 *     dialog open and false after one keystroke, so the legs below read the panel after typing rather than
 *     only after a reopen.
 *   - the guide belongs to the form the workspace renders, chosen at render time from the stored record:
 *     `useNewActivityWizard: wizardEnabledFor(currentUserPreferences(), "activity")` (main.ts:7231) and
 *     `useNewResourceWizard: wizardEnabledFor(currentUserPreferences(), "resource")` (:8287). The flat form
 *     keeps its `required` marks and its submit button; the guided form drops both and validates the page
 *     it is leaving instead (workspace-create-wizard.ts:52-61), which is what makes the boxes observable as
 *     two different pieces of markup rather than as one form with a class on it.
 *   - the Startup Window outranks the window this browser last used, and the two dialogs are raised once
 *     per page load, not once per render (`startupDialogsApplied`, main.ts:749-758; `resolveStartupMenu`
 *     through `applyRememberedMenu` at :1379-1395). A reload is therefore the only honest way to read row
 *     116, and the walk does exactly that twice.
 *   - what a rerun is free to change stays in the artifact and is read back from it: the head sha, the
 *     activity id the create lands under, the per-path request census and the noise attribution are printed
 *     into `witness.json` by the pass. Nothing run-dependent is quoted in this comment, and no head sha or
 *     tally belongs in a tracked comment that has to outlive the run that wrote it.
 *
 * Run: cd apps/web && CUBI_CHROME_NO_SANDBOX=1 PYTHONPATH=../../src node e2e/adm004o-user-prefs-email-wizard-startup-v26.mjs
 *      (or CUBI_PREVIEW_URL=http://127.0.0.1:4193 to attach to an already-served preview)
 *
 * Output: e2e/artifacts/adm004o-user-prefs-email-wizard-startup-v26/witness.json (gitignored) plus frames.
 * Nothing from the run is committed - the probe is the artifact, per the owner's 2026-12-18 directive.
 */

import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  pinWorkspaceLanguage,
  waitForHttp,
} from "./preview-e2e.mjs";
import {
  attributeWitnessNoise,
  ensurePreview,
  stampWitnessReport,
} from "./witness-boot.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const PROJECT = "preview-rps-01";
// The artifact directory is the harness stem: .github/workflows/line5-browser-witness.yml:291-305
// derives the verdict target as "apps/web/e2e/artifacts/$base" with base = the file name minus .mjs.
const STEM = "adm004o-user-prefs-email-wizard-startup-v26";
const outDir = join(artifactsDir, STEM);
const reportDir = join(tmpdir(), STEM);
mkdirSync(outDir, { recursive: true });
mkdirSync(reportDir, { recursive: true });

const DIALOG = 'dialog[data-desktop-dialog="user-preferences"]';

/**
 * The names the register's own module declares it writes, read out of that module's source at walk time.
 *
 * Scenario 03 began as `payload carries twelve register entries`, a figure remembered from the shipped markup.
 * It was the right count for the wrong subject: a payload is a `FormData`, and building that entry list takes a
 * checkbox only when it is checked (and never a disabled control), so a press at the shipped defaults submits
 * fewer names than the form holds while the record still answers for every one of them. Asserting the markup
 * count against the payload
 * therefore tested nothing about the product and lost the walk in CI (run 51694804060, scenario 03). The rule
 * worth witnessing is the derivation - the form holds every name the module declares, and the payload holds
 * exactly those of them the form is able to send. Both sides are measured here rather than quoted, so a name
 * added to one and not the other reddens instead of quietly changing a constant.
 */
const DECLARED_PREF_NAMES = (() => {
  const source = readFileSync(
    fileURLToPath(new URL("../src/workspace-user-preferences.ts", import.meta.url)), "utf8").replace(/\r\n?/g, "\n");
  const block = /USER_PREFERENCE_FIELD_NAMES: readonly string\[\] = \[([\s\S]*?)\n\]/.exec(source);
  if (!block) throw new Error("workspace-user-preferences.ts declares no USER_PREFERENCE_FIELD_NAMES list");
  const names = [...block[1].matchAll(/"(userPrefs\.[^"]+)"/g)].map((match) => match[1]);
  if (new Set(names).size !== names.length) throw new Error(`the declared name list repeats itself: ${names.join(", ")}`);
  return names;
})();

const PREF_FORM = `${DIALOG} form[data-dialog-form="user-preferences"]`;
const EMAIL_GROUP = `${PREF_FORM} [data-preference-tab="email"]`;
/** The two paths a user-tier register could have been hung on. Neither may be written by this walk. */
const PREF_PATHS = [
  `/api/projects/${PROJECT}/administration/preferences`,
  `/api/projects/${PROJECT}/administration/application-preferences`,
];
/**
 * The one write the guided create may issue, matched on its whole path. A substring is not enough: the
 * presentation publish below is `/p6/layouts/project/activity`, which also contains "activit", and the first
 * dispatch of scenario 05 counted it as a created activity and failed on `the guide created 6 times`.
 */
const CREATE_PATH = `/api/projects/${PROJECT}/p6/activities`;
/**
 * The route an accepted OK publishes the presentation through. It is a different contract from the register -
 * the dialog's own `formats.*` keys mark the presentation changed (workspace-dialogs.ts:4840-4842) and the
 * save appends a layout revision (main.ts:5060-5083) - so the walk counts it on every press instead of
 * wishing it away: an unlooked-at census is not a clean one.
 */
const LAYOUT_PATH = `/api/projects/${PROJECT}/p6/layouts/project/activity`;
/** Probe markers, not secrets: chosen so that a hit anywhere on the wire or in the artifact is a leak. */
const MAIL_HOST = "smtp.witness.invalid";
const MAIL_PROFILE = "Adm004o-Witness-Profile";
const MUTANT_FIELD = "userPrefs.mail.password";
const MUTANT_VALUE = "Adm004o-Mutant-Secret";
const ACTIVITY_ID = "ADM004O-GUIDED";
const SCENARIO_IDS = ["01", "02", "03", "04", "05", "06"];

/**
 * The credential-shaped pattern, written out here rather than imported from the product: a witness that
 * asks the guarded module what it guards would read back a loosened guard as a clean run. The leg that
 * plants a mutant field is what proves this copy still sees one.
 */
const SECRET_PATTERN = "(pass|pwd|passwd|secret|token|credential|apikey|api[-_]?key|private[-_]?key|session[-_]?id|cookie|auth[-_]?(header|code|key)|otp|salt|nonce)";

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiRequests = [];
const prefWrites = [];
const prefReads = [];
const otherWrites = [];
const sessionWrites = [];
const scenarios = [];
const screenshots = [];

/** Which scenario a captured line of noise belongs to, for the attribution pass at the end. */
let active = null;

/**
 * Presses this walk proved accepted, incremented at the assertion that proved it. The last scenario compares
 * the number against the layout publishes: that turns "no request" - which the served tree falsifies - into
 * the claim that is actually true and can break, namely one publish per accepted press and none per refusal.
 */
let acceptedPresses = 0;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

/**
 * Two name lists compared as sets, with the difference printed on the side it fell.
 *
 * Scenario 03 needs the mismatch to be legible in the artifact: `the payload is wrong` sends the next reader
 * back to the harness, while `only the payload has [...]` says which side moved.
 */
function nameDiff(left, right) {
  const l = [...new Set(left)], r = [...new Set(right)];
  const onlyLeft = l.filter((name) => !r.includes(name));
  const onlyRight = r.filter((name) => !l.includes(name));
  return onlyLeft.length || onlyRight.length ? { onlyLeft, onlyRight } : null;
}

function record(id, name, status, details = {}) {
  scenarios.push({ id, name, at: new Date().toISOString(), ...details, status });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  active = id;
  log(`\n[${id}] ${name}`);
  const details = (await body()) ?? {};
  active = null;
  record(id, name, "pass", details);
  return details;
}

async function capture(page, name) {
  const file = `${STEM}/${name}.png`;
  await page.screenshot(file);
  screenshots.push(file);
}

/** True when any part of a dotted or bracketed name reads as a credential, as the product's guard does. */
function secretShaped(name) {
  const pattern = new RegExp(SECRET_PATTERN, "i");
  return String(name).split(/[.[\]]+/).some((part) => part.length > 0 && pattern.test(part));
}

/**
 * A request body, described rather than copied. A credential-shaped key is named and its value replaced
 * by its length, so the artifact can show that a secret-shaped entry reached the wire without the walk
 * carrying the secret into the file it leaves behind.
 */
function describeBody(raw) {
  if (!raw) return null;
  const text = String(raw);
  let parsed = null;
  try {
    parsed = JSON.parse(text);
  } catch {
    parsed = null;
  }
  const secretKeys = [];
  const redact = (node, path) => {
    if (Array.isArray(node)) return node.map((entry) => redact(entry, path));
    if (node && typeof node === "object") {
      const out = {};
      for (const [key, value] of Object.entries(node)) {
        if (secretShaped(key)) secretKeys.push(`${path}${key}`);
        out[key] = secretShaped(key) && typeof value === "string"
          ? `<redacted:${value.length}>`
          : redact(value, `${path}${key}.`);
      }
      return out;
    }
    return node;
  };
  const shape = parsed === null ? text.slice(0, 240) : redact(parsed, "");
  const preview = parsed === null ? shape : JSON.stringify(shape).slice(0, 400);
  return { length: text.length, secretKeys, preview };
}

/** Every marker string the walk types, against every request line and body it captured. */
function wireMarkerHits() {
  const needles = [MAIL_HOST, MAIL_PROFILE, MUTANT_VALUE, "witness.user"];
  const hits = [];
  for (const entry of apiRequests) {
    const haystack = `${entry.url}\n${entry.body?.preview ?? ""}`;
    for (const needle of needles) {
      if (haystack.includes(needle)) hits.push(`${entry.method} ${entry.url} carries ${needle}`);
    }
  }
  return hits;
}

/**
 * The register's own vocabulary, searched in every request the walk made. This is the claim the unit
 * rests on - the per-account register is the browser's and never the server's - stated as what would
 * falsify it rather than as "no writes happened", which other contracts in the same page can satisfy
 * honestly (a layout publish is not a preference write).
 */
function registerCarryingWrites() {
  const tokens = ["userPrefs.", "startupWindow", "useNewActivityWizard", "showWelcomeAtStartup"];
  const hits = [];
  for (const entry of apiRequests) {
    if (!["POST", "PUT", "PATCH", "DELETE"].includes(entry.method)) continue;
    const haystack = `${entry.url}\n${entry.body?.preview ?? ""}`;
    for (const token of tokens) {
      if (haystack.includes(token)) hits.push(`${entry.method} ${entry.url} carries ${token}`);
    }
  }
  return hits;
}

/** The path a captured request was made on, without the origin whose port the preview picks per run. */
function pathOf(entry) {
  return String(entry.url).replace(/^https?:\/\/[^/]+/, "");
}

/** Captured POSTs whose path is exactly this one, so two routes that share a substring cannot be confused. */
function postsTo(path) {
  return otherWrites.filter((entry) => entry.method === "POST" && pathOf(entry) === path);
}

/** How many times the presentation has been published so far in this walk. */
function layoutPublishes() {
  return postsTo(LAYOUT_PATH).length;
}

/**
 * Wait out the publish an accepted press owes, then report how many arrived.
 *
 * The handler publishes after it returns, so a count read the moment OK is released is a race the walk would
 * lose at random. The refusal legs ask the same instrument for one more than they had and a short window, then
 * assert nothing came: "a refusal writes nothing" is only worth reading if the wait was real.
 */
async function awaitPublishes(wanted, ms = 12000) {
  const until = Date.now() + ms;
  while (layoutPublishes() < wanted && Date.now() < until) await sleep(200);
  return layoutPublishes();
}

/**
 * Let the publish an accepted press owes land, and report how many there are now.
 *
 * Scenario 06 reloads the page a moment after each press, and a navigation cancels the in-flight layout write.
 * Waiting before the reload keeps the walk from reading an interrupted press as a press that published nothing.
 */
async function settlePublish(ms = 8000) {
  const wanted = layoutPublishes() + 1;
  await awaitPublishes(wanted, ms);
  return layoutPublishes();
}

/**
 * The in-page instrument: the payload of every OK press, and the register's own record. Both come back
 * redacted on the same rule the artifact uses, so a leak would be reported as a key name rather than
 * stored as a value.
 */
async function installProbe(page) {
  await page.evaluate(`(() => {
    const PATTERN = new RegExp(${JSON.stringify(SECRET_PATTERN)}, "i");
    const shaped = (name) => String(name).split(/[.[\\]]+/).some((part) => part.length > 0 && PATTERN.test(part));
    const redact = (node, path, sink) => {
      if (Array.isArray(node)) return node.map((entry) => redact(entry, path, sink));
      if (node && typeof node === "object") {
        const out = {};
        for (const [key, value] of Object.entries(node)) {
          if (shaped(key)) sink.push(\`\${path}\${key}\`);
          out[key] = shaped(key) && typeof value === "string" ? \`<redacted:\${value.length}>\` : redact(value, \`\${path}\${key}.\`, sink);
        }
        return out;
      }
      return node;
    };
    window.__adm004o = { submits: [] };
    document.addEventListener("submit", (event) => {
      const form = event.target;
      if (!(form instanceof HTMLFormElement)) return;
      if (form.dataset.dialogForm !== "user-preferences") return;
      const data = new FormData(form, event.submitter ?? undefined);
      const secretKeys = [];
      const entries = [];
      for (const [name, value] of data.entries()) {
        const text = typeof value === "string" ? value : \`<file:\${value.name ?? "?"}>\`;
        entries.push([name, shaped(name) ? \`<redacted:\${text.length}>\` : text]);
        if (shaped(name)) secretKeys.push(name);
      }
      window.__adm004o.submits.push({
        at: Date.now(),
        submitter: event.submitter?.hasAttribute("data-dialog-ok")
          ? "ok"
          : (event.submitter?.getAttribute("name") ?? "none"),
        names: [...data.keys()],
        secretKeys,
        register: entries.filter(([name]) => name.startsWith("userPrefs.")),
      });
    }, true);
    const PREFIX = "cubi:workspace-user-preferences:v1";
    window.__adm004oRegister = () => {
      const keys = Object.keys(localStorage).filter((key) => key.startsWith(PREFIX));
      return keys.map((key) => {
        const raw = localStorage.getItem(key) ?? "";
        let parsed = null;
        let error = null;
        try { parsed = JSON.parse(raw); } catch (cause) { error = String(cause); }
        const secretKeys = [];
        const record = parsed === null ? null : redact(parsed, "", secretKeys);
        return { key, length: raw.length, error, secretKeys, record };
      });
    };
    return { installed: true };
  })()`);
}

/** The browser's register, as the page holds it: every key that answers the preference prefix. */
async function register(page) {
  const entries = await page.evaluate("window.__adm004oRegister()");
  return {
    keys: entries.map((entry) => entry.key),
    entry: entries[0] ?? null,
    all: entries,
    secretKeys: entries.flatMap((entry) => entry.secretKeys),
    raw: JSON.stringify(entries),
  };
}

/** The payloads the dialog submitted so far, oldest first. */
async function submits(page) {
  return page.evaluate("window.__adm004o.submits.map((entry, index) => ({ ...entry, index }))");
}

/**
 * Every `userPrefs.*` control on the live form, with the two properties that decide whether it can be sent.
 *
 * This is the walk's own reading of the submission rule: a control contributes to `FormData` when it is named,
 * not disabled, and - for a checkbox or radio - checked. Scenario 03 compares the observed payload against this
 * list, so the comparison holds on a form whose boxes are marked as well as on one whose boxes are clear.
 */
async function formControls(page) {
  const controls = await page.evaluate(`(() => {
    const nodes = [...document.querySelectorAll(${JSON.stringify(`${PREF_FORM} [name^="userPrefs."]`)})];
    return nodes.map((el) => ({
      name: el.name,
      type: (el.type || "text").toLowerCase(),
      disabled: Boolean(el.disabled),
      checked: Boolean(el.checked),
    }));
  })()`);
  return controls.map((control) => ({
    ...control,
    submittable: !control.disabled && !(["checkbox", "radio"].includes(control.type) && !control.checked),
  }));
}

async function openUserPreferences(page) {
  const menu = await page.evaluate(`(() => {
    const trigger = document.querySelector('[data-desktop-menu="edit"]');
    if (!trigger) return false;
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return true;
  })()`);
  assert(menu, "the served shell offers no Edit menu");
  await sleep(250);
  let clicked = false;
  for (let attempt = 0; attempt < 12 && !clicked; attempt += 1) {
    // Every menu's items are in the document, hidden until its trigger is expanded, and the toolbar carries
    // a third element on the same command - so the walk clicks whichever one is actually on screen rather
    // than trusting DOM order to pick a visible one.
    clicked = await page.evaluate(`(() => {
      const items = [...document.querySelectorAll('[data-desktop-command="dialog.user-preferences"]')];
      const item = items.find((element) => !element.disabled && element.getClientRects().length);
      if (!item) return false;
      item.click();
      return true;
    })()`);
    if (!clicked) await sleep(200);
  }
  assert(clicked, "Edit > User Preferences is missing, hidden or disabled");
  await page.waitFor(`Boolean(document.querySelector(${JSON.stringify(PREF_FORM)}))`, "user preferences form", 60000);
  await sleep(350);
}

async function closeUserPreferences(page) {
  await page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (dialog && dialog.open) dialog.querySelector("[data-dialog-cancel]")?.click();
    return Boolean(dialog && !dialog.open);
  })()`);
  await sleep(250);
}

/**
 * Reach the Resources window the way the shell offers it, rather than reaching for a control the walk never
 * opened. A tab strip paints one tab per `state.openWindows` (workspace-desktop-shell.ts:2500) and paints
 * nothing at all while the workspace is tiled (:2495), so `[data-window-tab="resources"]` is a claim about the
 * persisted window set, not a handle every boot has: the third dispatch died exactly there, at scenario 05's
 * `click target not found` (CI run 51710082632). Both routes end at the shell's own marker, so the walk waits
 * for the product to say the window is active instead of for a moment to pass.
 */
async function openResourcesWindow(page) {
  const viaTab = await page.evaluate(`(() => {
    const tab = document.querySelector('[data-window-open="resources"]');
    if (!tab || !tab.getClientRects().length) return false;
    tab.click();
    return true;
  })()`);
  if (!viaTab) {
    const menu = await page.evaluate(`(() => {
      const trigger = document.querySelector('[data-desktop-menu="organization"]');
      if (!trigger) return false;
      if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
      return true;
    })()`);
    assert(menu, "the served shell offers no Organization menu");
    await sleep(250);
    let clicked = false;
    for (let attempt = 0; attempt < 12 && !clicked; attempt += 1) {
      clicked = await page.evaluate(`(() => {
        const items = [...document.querySelectorAll('[data-desktop-item="org.resources"]')];
        const item = items.find((element) => !element.disabled && element.getClientRects().length);
        if (!item) return false;
        item.click();
        return true;
      })()`);
      if (!clicked) await sleep(200);
    }
    assert(clicked, "Organization > Resources is missing, hidden or disabled");
  }
  await page.waitFor(
    `document.querySelector(".cp-workspace")?.dataset.activeMenu === "resources"`,
    "the resources window becoming active", 20000,
  );
  await sleep(600);
}

/** Read the E-mail panel as it is painted right now, including what it does not paint. */
async function readMailPanel(page) {
  return page.evaluate(`(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    const email = dialog?.querySelector('[data-preference-tab="email"]');
    const control = (name) => email?.querySelector(\`[name="\${name}"]\`);
    const note = email?.querySelector('[data-user-pref-note="no-password"]');
    const port = control("userPrefs.mail.port");
    return {
      open: dialog?.open === true,
      tabs: [...(dialog?.querySelectorAll("[data-preference-tab]") ?? [])]
        .map((element) => element.getAttribute("data-preference-tab")),
      groups: [...(email?.querySelectorAll("[data-user-pref-group]") ?? [])]
        .map((element) => element.getAttribute("data-user-pref-group")),
      legends: [...(email?.querySelectorAll("h4") ?? [])].map((element) => element.textContent.trim()),
      names: [...(dialog?.querySelectorAll('[name^="userPrefs."]') ?? [])]
        .map((element) => element.getAttribute("name")),
      emailPasswordFields: [...(email?.querySelectorAll('input[type="password"]') ?? [])]
        .map((element) => element.getAttribute("name") ?? "unnamed"),
      emailButtons: [...(email?.querySelectorAll("button") ?? [])].map((element) => element.textContent.trim()),
      dialogPasswordFields: [...(dialog?.querySelectorAll('input[type="password"]') ?? [])]
        .map((element) => ({ name: element.getAttribute("name") ?? "unnamed", disabled: element.disabled })),
      noPasswordNote: { text: note?.textContent?.trim() ?? "", hidden: note?.hidden !== false },
      notice: email?.querySelector("[data-user-pref-notice]")?.textContent?.trim() ?? "",
      portPlaceholder: port?.getAttribute("placeholder") ?? null,
      portMandatoryHint: port?.closest("label")?.textContent?.includes("Mandatory once a server is named") === true,
      fields: Object.fromEntries(["protocol", "security", "profileName", "host", "port", "userName", "returnAddress"]
        .map((key) => {
          const element = control(\`userPrefs.mail.\${key}\`);
          return [key, element
            ? { value: element.value, disabled: element.disabled === true, tag: element.tagName.toLowerCase() }
            : null];
        })),
      readouts: Object.fromEntries(["server", "returns"].map((key) => [
        key, email?.querySelector(\`[data-user-pref-readout="\${key}"]\`)?.textContent?.trim() ?? null,
      ])),
    };
  })()`);
}

/** Set a register control the way a person would, and let the panel's own live sync run. */
async function setField(page, name, value) {
  const selector = `${PREF_FORM} [name="${name}"]`;
  const tag = await page.evaluate(`document.querySelector(${JSON.stringify(selector)})?.tagName ?? null`);
  assert(tag, `the served dialog has no control named ${name}`);
  if (tag === "SELECT") await page.setSelect(selector, value);
  else await page.setInput(selector, value);
  await sleep(120);
}

async function setCheck(page, name, want) {
  const selector = `${PREF_FORM} [name="${name}"]`;
  const changed = await page.evaluate(`(() => {
    const box = document.querySelector(${JSON.stringify(selector)});
    if (!box || box.type !== "checkbox") return false;
    if (box.checked !== ${JSON.stringify(want)}) box.click();
    return box.checked === ${JSON.stringify(want)};
  })()`);
  assert(changed, `the checkbox ${name} did not take ${String(want)}`);
  await sleep(120);
}

async function pressOk(page) {
  await page.click(`${PREF_FORM} [data-dialog-ok]`);
  await sleep(700);
}

/** Press Escape as a key, which is what closes a modal dialog for a person. */
async function pressEscape(page) {
  await page.cdp.send("Input.dispatchKeyEvent", {
    type: "keyDown", key: "Escape", code: "Escape", windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27,
  });
  await page.cdp.send("Input.dispatchKeyEvent", { type: "keyUp", key: "Escape", code: "Escape" });
  await sleep(350);
}

/** Press Escape while any modal is up, which is how a person leaves one; bounded, so a stuck dialog shows up. */
async function dismissDialogs(page) {
  for (let attempt = 0; attempt < 4; attempt += 1) {
    const open = await page.evaluate("[...document.querySelectorAll('dialog[open]')].map((d) => d.dataset.desktopDialog ?? 'unnamed')");
    if (!open.length) return open;
    await pressEscape(page);
  }
  return page.evaluate("[...document.querySelectorAll('dialog[open]')].map((d) => d.dataset.desktopDialog ?? 'unnamed')");
}

async function main() {
  let witness = null;
  let chrome = null;
  let threw = null;
  let report = null;
  const root = baseUrl?.replace(/\/$/, "") ?? null;

  try {
    witness = await ensurePreview(root, log);
    const origin = witness.baseUrl;
    await waitForHttp(`${origin}/preview/health`, 20000);

    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push({
        text: params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception",
        scenario: active,
      });
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push({
        text: (params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "),
        scenario: active,
      });
    });
    page.cdp.on("Network.requestWillBeSent", (params) => {
      const target = params.request?.url ?? "";
      const method = params.request?.method ?? "";
      if (!target.includes("/api/")) return;
      const mutating = ["POST", "PUT", "PATCH", "DELETE"].includes(method);
      const body = describeBody(params.request?.postData ?? "");
      const entry = { method, url: target, scenario: active, body };
      apiRequests.push(entry);
      if (PREF_PATHS.some((path) => target.includes(path))) {
        if (mutating) prefWrites.push(entry);
        else prefReads.push({ method, url: target, scenario: active });
      } else if (mutating && /\/api\/projects\/[^/]+\/(open|close)$/.test(target)) {
        sessionWrites.push({ method, url: target, scenario: active });
      } else if (mutating) {
        otherWrites.push(entry);
      }
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const target = params.response?.url ?? "";
      if (!target.includes("/api/")) return;
      if (params.response.status >= 400) {
        apiFailures.push({ url: target, status: params.response.status, scenario: active });
      }
    });

    report = {
      contract: "cubi-adm004o-user-prefs-email-wizard-startup-v26.v1",
      baseUrl: origin,
      gitHead: gitHead(),
      testedCodeSha,
      capturedAt: new Date().toISOString(),
      row: "parity ledger rows 113, 114 and 116 - the three tabs of Edit > User Preferences that had client code and tests but no served-browser witness, and no proof that a credential could not ride the OK press to the server",
      clauses: [
        "the dialog paints Help's E-mail, Assistance and Application groups, and the E-mail panel carries no credential control at all - not an empty one",
        "an SMTP profile saves into this browser's register and reads back into the panel on the next open, and no request of the walk - the presentation publish included - carries any part of it",
        "the payload an OK press submits holds no credential-shaped entry, and when one is planted the whole write is refused and the record does not move",
        "the SMTP port is mandatory once a server is named, Security moves the port it suggests, and a protocol that names no server clears and disables the server fields",
        "marked, the two Assistance boxes make New Activity and New Resource open the guided form; unmarked they open the plain one; Finish creates through the one write path",
        "the Application tab's Startup Window and its two dialog boxes are what the next three boots actually do, and clearing one box changes exactly that one outcome",
      ],
      project: PROJECT,
      preferencePaths: PREF_PATHS,
      markers: { mailHost: MAIL_HOST, mailProfile: MAIL_PROFILE, mutantField: MUTANT_FIELD, activityId: ACTIVITY_ID },
      scenarios,
      screenshots,
      exceptions,
      consoleErrors,
      apiFailures,
      apiRequests: apiRequests.map((entry) => ({ method: entry.method, url: entry.url, scenario: entry.scenario, body: entry.body })),
      prefWrites,
      prefReads,
      otherWrites: otherWrites.map((entry) => ({ method: entry.method, url: entry.url, scenario: entry.scenario, body: entry.body })),
      sessionWrites,
    };

    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await page.navigate(`${origin}/preview/login?next=%2Fapp%3Fview%3Dlive`, "form", "login");
    const adminClicked = await page.evaluate(`(() => {
      const button = document.querySelector('form.persona button[value="admin"]');
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "the admin persona login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project chooser", 90000);
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows", 90000);
    await sleep(1200);
    // Every label asserted below is the client's English half; the workspace starts in Persian.
    await pinWorkspaceLanguage(page, "en");
    await page.waitFor(`Boolean(document.querySelector("#cp-activity-grid tbody tr[data-activity-id]"))`, "repainted grid", 60000);
    await installProbe(page);
    await sleep(800);

    const emptyRegister = await register(page);
    assert(emptyRegister.keys.length === 0,
      `an account that never opened the dialog already holds a register: ${JSON.stringify(emptyRegister.keys)}`);

    await scenario("01", "the dialog paints Help's three groups, and the E-mail panel carries no credential control", async () => {
      await openUserPreferences(page);
      const painted = await readMailPanel(page);
      assert(painted.open, "the dialog did not open");
      for (const tab of ["email", "assistance", "application"]) {
        assert(painted.tabs.includes(tab), `the dialog paints no ${tab} group: ${JSON.stringify(painted.tabs)}`);
      }
      assert(JSON.stringify(painted.groups) === JSON.stringify(["protocol", "login", "config"]),
        `the E-mail panel is not grouped as the reference page groups it: ${JSON.stringify(painted.groups)}`);
      assert(JSON.stringify(painted.legends) === JSON.stringify(["E-mail Protocol", "Mail Server Login", "Mail Configuration"]),
        `group captions: ${JSON.stringify(painted.legends)}`);
      const twelve = [
        "userPrefs.mail.protocol", "userPrefs.mail.security", "userPrefs.mail.profileName", "userPrefs.mail.host",
        "userPrefs.mail.port", "userPrefs.mail.userName", "userPrefs.mail.returnAddress",
        "userPrefs.assistance.useNewResourceWizard", "userPrefs.assistance.useNewActivityWizard",
        "userPrefs.application.startupWindow", "userPrefs.application.showIssueNavigatorAtStartup",
        "userPrefs.application.showWelcomeAtStartup",
      ];
      const missing = twelve.filter((name) => !painted.names.includes(name));
      assert(missing.length === 0, `the served dialog is missing register controls: ${JSON.stringify(missing)}`);
      // The unit's boundary, first half: the Password button is not on the surface, and neither is a field.
      assert(painted.emailPasswordFields.length === 0,
        `the E-mail panel paints credential controls: ${JSON.stringify(painted.emailPasswordFields)}`);
      assert(painted.emailButtons.every((label) => !/password/i.test(label)),
        `the E-mail panel offers a Password button: ${JSON.stringify(painted.emailButtons)}`);
      assert(/No Password button is offered here/.test(painted.noPasswordNote.text),
        `the panel does not say why: ${painted.noPasswordNote.text.slice(0, 160)}`);
      assert(painted.noPasswordNote.hidden === false, "the reason is hidden from the screen it explains");
      // And the account credential the reference does ask for keeps its own home, inert until opened.
      assert(painted.tabs.includes("password"), `no Password tab in the served dialog: ${JSON.stringify(painted.tabs)}`);
      assert(painted.dialogPasswordFields.length === 3,
        `the Password tab does not paint its three entries: ${JSON.stringify(painted.dialogPasswordFields)}`);
      assert(painted.dialogPasswordFields.every((entry) => entry.disabled),
        `a credential entry is live without the Password button: ${JSON.stringify(painted.dialogPasswordFields)}`);
      assert(painted.dialogPasswordFields.every((entry) => !entry.name.startsWith("userPrefs.")),
        "the Password tab's entries are in the register's own namespace");
      assert(painted.portMandatoryHint, "the port does not say it is mandatory once a server is named");
      assert(painted.fields.protocol?.value === "none" && painted.fields.host?.disabled === true,
        `the shipped default is not the plain one: ${JSON.stringify(painted.fields)}`);
      assert(otherWrites.filter((entry) => entry.scenario === "01").length === 0,
        `reading the dialog wrote to the server: ${JSON.stringify(otherWrites.filter((e) => e.scenario === "01").map((e) => e.url))}`);
      await capture(page, "01-email-panel-no-credential-control");
      await closeUserPreferences(page);
      return {
        groups: painted.groups,
        legends: painted.legends,
        registerControls: painted.names.length,
        emailCredentialControls: painted.emailPasswordFields.length,
        passwordTabControls: painted.dialogPasswordFields.length,
        passwordTabAllDisabled: painted.dialogPasswordFields.every((entry) => entry.disabled),
        writesDuringRead: otherWrites.filter((entry) => entry.scenario === "01").length,
        registerKeysBeforeAnySave: emptyRegister.keys.length,
      };
    });


    await scenario("02", "an SMTP profile saves into this browser's register, reads back, and reaches no preference route", async () => {
      await openUserPreferences(page);
      await setField(page, "userPrefs.mail.protocol", "smtp");
      await page.waitFor(
        `document.querySelector(${JSON.stringify(`${EMAIL_GROUP} [name="userPrefs.mail.host"]`)})?.disabled === false`,
        "the server fields opening under an SMTP protocol", 20000,
      );
      await setField(page, "userPrefs.mail.profileName", MAIL_PROFILE);
      await setField(page, "userPrefs.mail.host", MAIL_HOST);
      await setField(page, "userPrefs.mail.security", "tls");
      await setField(page, "userPrefs.mail.port", "587");
      await setField(page, "userPrefs.mail.userName", "witness.user");
      await setField(page, "userPrefs.mail.returnAddress", "returns@example.com");
      await sleep(200);
      const publishesBefore = layoutPublishes();
      await pressOk(page);
      const closed = await page.evaluate(`document.querySelector(${JSON.stringify(DIALOG)})?.open === false`);
      assert(closed, "the dialog did not close on an accepted save");
      acceptedPresses += 1;

      const stored = await register(page);
      assert(stored.keys.length === 1, `the save kept ${stored.keys.length} registers: ${JSON.stringify(stored.keys)}`);
      // The register is keyed per account, so the prefix alone is not the claim: a bare prefix would be one
      // browser-wide row, which is what Help's per-user dialog is not.
      assert(/^cubi:workspace-user-preferences:v1:.+$/.test(stored.keys[0] ?? ""),
        `the register is not keyed to an account: ${stored.keys[0]}`);
      const mail = stored.entry?.record?.mail ?? {};
      assert(mail.host === MAIL_HOST && mail.port === 587 && mail.security === "tls",
        `the stored mail profile is not what was typed: ${JSON.stringify(mail)}`);
      assert(mail.profileName === MAIL_PROFILE, `stored profile name: ${mail.profileName}`);
      assert(stored.secretKeys.length === 0, `the record holds credential-shaped keys: ${JSON.stringify(stored.secretKeys)}`);
      assert(prefWrites.length === 0, `the register wrote a preference route: ${JSON.stringify(prefWrites.map((e) => e.url))}`);
      assert(registerCarryingWrites().length === 0,
        `a write carried the register: ${JSON.stringify(registerCarryingWrites())}`);
      assert(wireMarkerHits().length === 0, `the wire carries the profile: ${JSON.stringify(wireMarkerHits())}`);
      const publishedAfterSave = await awaitPublishes(publishesBefore + 1);
      assert(publishedAfterSave === publishesBefore + 1,
        `the accepted press published the presentation ${publishedAfterSave - publishesBefore} times, not once: `
        + JSON.stringify(postsTo(LAYOUT_PATH).map((entry) => `${entry.method} ${pathOf(entry)} @${entry.scenario}`)));

      await openUserPreferences(page);
      const repainted = await readMailPanel(page);
      assert(repainted.fields.host?.value === MAIL_HOST && String(repainted.fields.port?.value) === "587",
        `a reopen does not paint the stored profile: ${JSON.stringify(repainted.fields)}`);
      assert(repainted.readouts.server?.includes(MAIL_HOST) === true,
        `the readout does not name the stored server: ${JSON.stringify(repainted.readouts)}`);
      await capture(page, "02-smtp-profile-stored-and-read-back");
      await closeUserPreferences(page);
      return {
        registerKey: stored.keys[0],
        storedMail: `protocol=${mail.protocol} security=${mail.security} host=${mail.host} port=${mail.port}`,
        credentialKeysInRecord: stored.secretKeys.length,
        writesOnPreferenceRoutes: prefWrites.length,
        layoutPublishesForAcceptedPress: publishedAfterSave - publishesBefore,
        writesDuringSave: otherWrites.filter((entry) => entry.scenario === "02").map((entry) => `${entry.method} ${entry.url.replace(/^https?:\/\/[^/]+/, "")}`),
        reopenHost: repainted.fields.host?.value,
        reopenReadout: repainted.readouts.server,
        wireMarkerHits: wireMarkerHits().length,
      };
    });

    await scenario("03", "the submitted payload holds no credential entry, and a planted one refuses the whole write", async () => {
      await openUserPreferences(page);
      const before = await register(page);
      const controls = await formControls(page);
      const declared = [...DECLARED_PREF_NAMES].sort();
      const onForm = [...new Set(controls.map((control) => control.name))].sort();
      // The form and the module have to agree about which names exist. This is the claim the remembered count
      // was standing in for, stated on both sides so it cannot drift into a constant.
      assert(!nameDiff(onForm, declared),
        `the served form and the register's declared list disagree: ${JSON.stringify(nameDiff(onForm, declared))}`);
      const publishesAtOpen = layoutPublishes();
      await pressOk(page);
      const presses = await submits(page);
      const last = presses.at(-1);
      assert(last && last.submitter === "ok", `the OK press was not observed: ${JSON.stringify(presses.map((p) => p.submitter))}`);
      const sent = last.names.filter((name) => name.startsWith("userPrefs.")).sort();
      const canSend = controls.filter((control) => control.submittable).map((control) => control.name).sort();
      // A name on the payload twice would be deduped away by the set comparison below, and it is exactly the
      // shape a duplicated control or a shadowed field would produce, so it is refused on its own terms first.
      assert(new Set(sent).size === sent.length,
        `the payload repeated a register name: ${JSON.stringify(sent.filter((n, i) => sent.indexOf(n) !== i))}`);
      assert(!nameDiff(sent, canSend),
        `the payload did not carry what the form can send: ${JSON.stringify(nameDiff(sent, canSend))}`);
      // A box that is not on the payload is still a preference the record answers for, and it answers "off".
      const unchecked = controls.filter((control) => control.type === "checkbox" && !control.checked);
      assert(unchecked.length > 0, `the form offered no unchecked box, so this leg proves nothing about one: `
        + JSON.stringify(controls.map((control) => [control.name, control.type, control.checked])));
      const stored = (await register(page)).entry?.record ?? {};
      for (const box of unchecked) {
        const [group, key] = box.name.slice("userPrefs.".length).split(".");
        assert(stored?.[group]?.[key] === false,
          `an unchecked box absent from the payload was not stored as off: ${box.name} -> ${JSON.stringify(stored?.[group]?.[key])}`);
      }
      assert(last.secretKeys.length === 0,
        `the payload carried a credential-shaped entry: ${JSON.stringify(last.secretKeys)}`);
      const closedOnce = await page.evaluate(`document.querySelector(${JSON.stringify(DIALOG)})?.open === false`);
      assert(closedOnce, "an accepted payload left the dialog open");
      acceptedPresses += 1;
      const publishedAfterClean = await awaitPublishes(publishesAtOpen + 1);
      assert(publishedAfterClean === publishesAtOpen + 1,
        `the accepted press published the presentation ${publishedAfterClean - publishesAtOpen} times, not once`);

      // The mutant: a field this product does not ship, in the namespace the register owns. If the guard
      // ever reads names only from its own panel list, this press stores the rename and the secret.
      await openUserPreferences(page);
      const planted = await page.evaluate(`(() => {
        const group = document.querySelector(${JSON.stringify(`${EMAIL_GROUP} [data-user-pref-group="login"]`)});
        if (!group) return false;
        const input = document.createElement("input");
        input.type = "password";
        input.name = ${JSON.stringify(MUTANT_FIELD)};
        input.value = ${JSON.stringify(MUTANT_VALUE)};
        group.appendChild(input);
        return Boolean(group.querySelector(\`[name="\${${JSON.stringify(MUTANT_FIELD)}}"]\`));
      })()`);
      assert(planted, "the mutant field could not be placed on the served panel");
      await setField(page, "userPrefs.mail.profileName", `${MAIL_PROFILE}-2`);
      const beforeMutant = await register(page);
      const publishesBeforeRefusal = layoutPublishes();
      await pressOk(page);
      const presses2 = await submits(page);
      const mutantPress = presses2.at(-1);
      assert(mutantPress.secretKeys.includes(MUTANT_FIELD),
        `the instrument did not see the planted field it was built to see: ${JSON.stringify(mutantPress.secretKeys)}`);
      const smuggled = mutantPress.register.find(([name]) => name === MUTANT_FIELD);
      assert(smuggled && smuggled[1].startsWith("<redacted:"),
        `the walk copied a credential value into its own capture: ${JSON.stringify(smuggled)}`);
      const state = await readMailPanel(page);
      assert(/Nothing was stored: a mail password is not a preference this product keeps/.test(state.notice),
        `the refusal does not say what it refused: ${state.notice.slice(0, 200)}`);
      const stillOpen = await page.evaluate(`document.querySelector(${JSON.stringify(DIALOG)})?.open === true`);
      assert(stillOpen, "a refused write closed the dialog as though it had been accepted");
      const afterMutant = await register(page);
      assert(afterMutant.raw === beforeMutant.raw,
        "the refused write moved the record: the rename landed beside the refusal");
      assert(prefWrites.length === 0, "a refused register write still reached the server");
      // The refusal returns at workspace-desktop-shell.ts:4563, above the fall-through that publishes, so it
      // moves the presentation nothing. The short window is a real wait, not a glance: the accepted press's
      // publish is asynchronous, and a count read the instant the notice appears could miss either one.
      const publishedAfterRefusal = await awaitPublishes(publishesBeforeRefusal + 1, 1500);
      assert(publishedAfterRefusal === publishesBeforeRefusal,
        `a refused press published the presentation ${publishedAfterRefusal - publishesBeforeRefusal} times`);
      assert(registerCarryingWrites().length === 0,
        `the planted field reached the server: ${JSON.stringify(registerCarryingWrites())}`);
      const cleanRegister = await register(page);
      assert(!JSON.stringify(apiRequests).includes(MUTANT_VALUE)
        && !cleanRegister.raw.includes(MUTANT_VALUE),
        "the walk copied its own planted value into a capture");

      await page.evaluate(`document.querySelector(${JSON.stringify(`${PREF_FORM} [name="${MUTANT_FIELD}"]`)})?.remove()`);
      const pressesBeforeRepress = layoutPublishes();
      await pressOk(page);
      const accepted = await register(page);
      assert(accepted.entry?.record?.mail?.profileName === `${MAIL_PROFILE}-2`,
        `the same press works once the field is gone: ${JSON.stringify(accepted.entry?.record?.mail)}`);
      acceptedPresses += 1;
      const publishedAfterRepress = await awaitPublishes(pressesBeforeRepress + 1);
      assert(publishedAfterRepress === pressesBeforeRepress + 1,
        `the press that only differed by the planted field published ${publishedAfterRepress - pressesBeforeRepress} times`);
      assert(accepted.secretKeys.length === 0,
        `the record kept a credential-shaped key: ${JSON.stringify(accepted.secretKeys)}`);
      assert(wireMarkerHits().length === 0, `the wire carries a typed string: ${JSON.stringify(wireMarkerHits())}`);
      await capture(page, "03-payload-carries-no-credential-entry");
      await closeUserPreferences(page);
      return {
        payloadRegisterEntries: sent.length,
        formControlCount: onForm.length,
        declaredNameCount: declared.length,
        boxesAbsentFromPayloadStoredOff: unchecked.length,
        payloadCredentialEntries: last.secretKeys.length,
        plantedFieldName: mutantPress.secretKeys[0],
        plantedValueCapturedByWalk: "redacted",
        refusalNotice: state.notice.slice(0, 120),
        recordMovedByRefusedWrite: afterMutant.raw !== beforeMutant.raw,
        layoutPublishesForAcceptedPress: publishedAfterClean - publishesAtOpen,
        layoutPublishesForRefusedPress: publishedAfterRefusal - publishesBeforeRefusal,
        layoutPublishesForClearedPress: publishedAfterRepress - pressesBeforeRepress,
        profileAfterCleanPress: accepted.entry?.record?.mail?.profileName,
        credentialKeysInRecord: accepted.secretKeys.length,
        registerKeysBefore: before.keys.length,
      };
    });

    await scenario("04", "the port is mandatory once a server is named, and Security moves the port it suggests", async () => {
      const before = await register(page);
      await openUserPreferences(page);
      await setField(page, "userPrefs.mail.port", "");
      await setField(page, "userPrefs.mail.host", "second.witness.invalid");
      await sleep(200);
      const publishesBeforePortRefusal = layoutPublishes();
      await pressOk(page);
      const refused = await readMailPanel(page);
      assert(/The SMTP Port field is mandatory once a server is named\./.test(refused.notice),
        `the port refusal is not on the panel: ${refused.notice.slice(0, 200)}`);
      assert(await page.evaluate(`document.querySelector(${JSON.stringify(DIALOG)})?.open === true`),
        "an incomplete SMTP profile closed the dialog");
      const afterRefusal = await register(page);
      assert(afterRefusal.raw === before.raw, "a refused SMTP profile still stored a host");
      const publishedAfterPortRefusal = await awaitPublishes(publishesBeforePortRefusal + 1, 1500);
      assert(publishedAfterPortRefusal === publishesBeforePortRefusal,
        `the port refusal published the presentation ${publishedAfterPortRefusal - publishesBeforePortRefusal} times`);

      const placeholders = {};
      for (const [security, expected] of [["none", "25"], ["ssl", "465"], ["tls", "587"]]) {
        await setField(page, "userPrefs.mail.security", security);
        const painted = await readMailPanel(page);
        placeholders[security] = painted.portPlaceholder;
        assert(painted.portPlaceholder === expected,
          `Security ${security} suggests port ${painted.portPlaceholder}, not ${expected}`);
      }

      await setField(page, "userPrefs.mail.protocol", "none");
      await page.waitFor(
        `document.querySelector(${JSON.stringify(`${EMAIL_GROUP} [name="userPrefs.mail.host"]`)})?.disabled === true`,
        "the server fields closing under a protocol that names none", 20000,
      );
      const plain = await readMailPanel(page);
      assert(plain.fields.host?.disabled === true && plain.fields.port?.disabled === true,
        `a protocol that names no server still leaves the fields open: ${JSON.stringify(plain.fields)}`);
      await setField(page, "userPrefs.mail.protocol", "smtp");
      await page.waitFor(
        `document.querySelector(${JSON.stringify(`${EMAIL_GROUP} [name="userPrefs.mail.host"]`)})?.disabled === false`,
        "the server fields reopening", 20000,
      );
      await setField(page, "userPrefs.mail.host", MAIL_HOST);
      await setField(page, "userPrefs.mail.security", "ssl");
      await setField(page, "userPrefs.mail.port", "465");
      await pressOk(page);
      const stored = await register(page);
      assert(stored.entry?.record?.mail?.host === MAIL_HOST && stored.entry?.record?.mail?.port === 465,
        `the corrected profile did not store: ${JSON.stringify(stored.entry?.record?.mail)}`);
      acceptedPresses += 1;
      const publishedAfterCorrection = await awaitPublishes(publishesBeforePortRefusal + 1);
      assert(publishedAfterCorrection === publishesBeforePortRefusal + 1,
        `the corrected press published the presentation ${publishedAfterCorrection - publishesBeforePortRefusal} times`);
      assert(registerCarryingWrites().length === 0,
        `the register reached the server while its panels were being filled: ${JSON.stringify(registerCarryingWrites())}`);
      await capture(page, "04-port-mandatory-and-security-suggests");
      await closeUserPreferences(page);
      return {
        portRefusal: refused.notice.slice(0, 120),
        recordMovedByRefusal: afterRefusal.raw !== before.raw,
        suggestedPorts: placeholders,
        hostDisabledUnderNone: plain.fields.host?.disabled,
        storedAfterCorrection: `host=${stored.entry?.record?.mail.host} port=${stored.entry?.record?.mail.port} security=${stored.entry?.record?.mail.security}`,
        layoutPublishesForRefusal: publishedAfterPortRefusal - publishesBeforePortRefusal,
        layoutPublishesForAcceptedPress: publishedAfterCorrection - publishesBeforePortRefusal,
        writesCarryingRegisterFields: registerCarryingWrites().length,
      };
    });

    await scenario("05", "the Assistance boxes choose which form a new row opens, and Finish still creates once", async () => {
      const readCreateForm = () => page.evaluate(`(() => {
        const form = document.querySelector("[data-activity-create-form]");
        if (!form) return null;
        const panels = [...form.querySelectorAll("[data-wizard-contract]")];
        return {
          wizardAttr: form.getAttribute("data-activity-wizard") ?? null,
          step: form.dataset.wizardCurrent ?? null,
          panels: panels.length,
          panelSteps: panels.map((panel) => panel.getAttribute("data-wizard-step")),
          hiddenPanels: panels.filter((panel) => panel.hidden).map((panel) => panel.getAttribute("data-wizard-step")),
          requiredMarks: [...form.querySelectorAll("[required]")].map((element) => element.getAttribute("name")),
          submitButtons: [...form.querySelectorAll('button[type="submit"]')].length,
          actions: [...form.querySelectorAll("[data-wizard-action]")].map((element) => element.dataset.wizardAction),
          progress: form.querySelector("[data-wizard-progress]")?.textContent?.trim() ?? "",
          note: form.querySelector("[data-activity-wizard-note]")?.textContent?.trim() ?? "",
          noteHidden: form.querySelector("[data-activity-wizard-note]")?.hidden !== false,
        };
      })()`);
      const formVisible = () => page.evaluate(
        `(() => { const form = document.querySelector("[data-activity-create-form]"); return Boolean(form && form.getClientRects().length); })()`,
      );
      const openCreateForm = async () => {
        if (await formVisible()) return;
        await page.click("[data-activity-create-open]");
        await page.waitFor("Boolean(document.querySelector('[data-activity-create-form]')?.getClientRects().length)", "the activity create form on screen", 30000);
        await sleep(400);
      };

      await openCreateForm();
      const flat = await readCreateForm();
      assert(flat && flat.wizardAttr === null, `the unmarked boxes still guided the form: ${JSON.stringify(flat)}`);
      assert(flat.submitButtons === 1, "the plain form has no submit button to press");
      assert(flat.requiredMarks.length >= 3, `the plain form marks nothing mandatory: ${JSON.stringify(flat.requiredMarks)}`);
      assert(flat.panels === 0 && flat.actions.length === 0, "the plain form carries guide markup");

      await openUserPreferences(page);
      await setCheck(page, "userPrefs.assistance.useNewActivityWizard", true);
      await setCheck(page, "userPrefs.assistance.useNewResourceWizard", true);
      const publishesBeforeAssist = layoutPublishes();
      await pressOk(page);
      const assisted = await register(page);
      assert(assisted.entry?.record?.assistance?.useNewActivityWizard === true
        && assisted.entry?.record?.assistance?.useNewResourceWizard === true,
        `the boxes did not store: ${JSON.stringify(assisted.entry?.record?.assistance)}`);
      acceptedPresses += 1;
      const publishedAfterAssist = await awaitPublishes(publishesBeforeAssist + 1);
      assert(publishedAfterAssist === publishesBeforeAssist + 1,
        `the assistance press published the presentation ${publishedAfterAssist - publishesBeforeAssist} times`);

      await openCreateForm();
      const guided = await readCreateForm();
      assert(guided?.wizardAttr === "cubi-create-wizard.v1",
        `a marked box did not change the form the served button opens: ${JSON.stringify(guided)}`);
      assert(guided.panels === 4 && JSON.stringify(guided.panelSteps) === JSON.stringify(["1", "2", "3", "4"]),
        `the activity guide does not page four panels: ${JSON.stringify(guided.panelSteps)}`);
      assert(JSON.stringify(guided.hiddenPanels) === JSON.stringify(["2", "3", "4"]),
        `more than one page is showing: ${JSON.stringify(guided.hiddenPanels)}`);
      assert(/^Step 1 of 4: Identity$/.test(guided.progress), `progress line: ${guided.progress}`);
      assert(guided.submitButtons === 0, "the guided form kept a submit button beside Finish");
      assert(guided.requiredMarks.length === 0, "the guided form leaves mandatory marks on hidden controls");
      assert(JSON.stringify(guided.actions) === JSON.stringify(["activity:prev", "activity:next", "activity:finish", "activity:cancel"]),
        `the guide's own controls: ${JSON.stringify(guided.actions)}`);

      const writesBeforeRefusal = otherWrites.length;
      await page.click('[data-wizard-action="activity:next"]');
      await sleep(400);
      const held = await readCreateForm();
      assert(held.step === "1", "Next left an empty Identity page");
      assert(held.noteHidden === false && /must be filled before the next step/.test(held.note),
        `the refusal is not said on the surface: ${held.note.slice(0, 160)}`);
      assert(otherWrites.length === writesBeforeRefusal,
        `a refused Next wrote: ${JSON.stringify(otherWrites.slice(writesBeforeRefusal).map((e) => `${e.method} ${e.url}`))}`);
      await capture(page, "05a-activity-guide-refuses-an-empty-page");

      const wbsValue = await page.evaluate(`(() => {
        const select = document.querySelector('[data-activity-create-form] [name="wbs_id"]');
        if (!select) return null;
        const option = [...select.options].find((entry) => entry.value);
        return option ? option.value : null;
      })()`);
      assert(wbsValue, "the served project offers no WBS element for a new activity");
      await page.setInput('[data-activity-create-form] [name="activity_id"]', ACTIVITY_ID);
      await page.setInput('[data-activity-create-form] [name="name"]', "Guided start");
      await page.setSelect('[data-activity-create-form] [name="wbs_id"]', wbsValue);
      await page.click('[data-wizard-action="activity:next"]');
      await page.waitFor(`document.querySelector("[data-activity-create-form]")?.dataset.wizardCurrent === "2"`, "the Duration page", 20000);
      await page.setInput('[data-activity-create-form] [name="duration_value"]', "3");
      await page.click('[data-wizard-action="activity:next"]');
      await page.waitFor(`document.querySelector("[data-activity-create-form]")?.dataset.wizardCurrent === "3"`, "the Type and status page", 20000);
      await page.click('[data-wizard-action="activity:next"]');
      await page.waitFor(`document.querySelector("[data-activity-create-form]")?.dataset.wizardCurrent === "4"`, "the Cost and leveling page", 20000);
      const lastPage = await readCreateForm();
      assert(/Step 4 of 4/.test(lastPage.progress), `progress on the last page: ${lastPage.progress}`);
      const rowsBefore = await page.evaluate(
        '[...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")].map((row) => row.dataset.activityId)',
      );
      const writesBeforeCreate = otherWrites.length;
      await page.click('[data-wizard-action="activity:finish"]');
      // Identified by the name that was typed rather than by the id, because the id a create lands under is
      // the product's answer, not the walk's assumption; the artifact records both and the leg below says
      // whether they agree.
      // One literal, not a concatenation: e2e/harness-selectors.test.mjs reads the script text handed to
      // page.waitFor, and a piecewise expression reads back as an IIFE that is never called.
      await page.waitFor(
        `(() => { const seen = new Set(${JSON.stringify(rowsBefore)}); return [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")].some((row) => !seen.has(row.dataset.activityId) && /Guided start/.test(row.textContent)); })()`,
        "the guided create landing in the register", 90000,
      );
      const landed = await page.evaluate(`(() => {
        const seen = new Set(${JSON.stringify(rowsBefore)});
        const row = [...document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]")]
          .find((entry) => !seen.has(entry.dataset.activityId) && /Guided start/.test(entry.textContent));
        return row ? { id: row.dataset.activityId, cells: row.textContent.replace(/\\s+/g, " ").trim().slice(0, 160) } : null;
      })()`);
      assert(landed, "the guided Finish produced no new row in the register");
      // The create is the activities collection, matched whole. A substring test on "activit" also matches the
      // presentation publish `/p6/layouts/project/activity`, which is what made the second dispatch report
      // `the guide created 6 times` for a walk that had created exactly one row and published the layout once
      // per accepted press. Two contracts that share a word in their path get two names here.
      const creates = postsTo(CREATE_PATH);
      assert(creates.length === 1,
        `the guide created ${creates.length} times: ${JSON.stringify(creates.map((entry) => `${entry.method} ${pathOf(entry)}`))}`);
      const duringCreate = otherWrites.slice(writesBeforeCreate);
      const strays = duringCreate.filter((entry) => pathOf(entry) !== CREATE_PATH && pathOf(entry) !== LAYOUT_PATH);
      assert(duringCreate.some((entry) => pathOf(entry) === CREATE_PATH),
        `the new row appeared without a write to the activities collection: ${JSON.stringify(duringCreate.map((entry) => `${entry.method} ${pathOf(entry)}`))}`);
      assert(strays.length === 0,
        `the guided create wrote something besides the row and the publish its own press owes: `
        + JSON.stringify(strays.map((entry) => `${entry.method} ${pathOf(entry)}`)));
      assert(wireMarkerHits().length === 0, `the create carried a mail field: ${JSON.stringify(wireMarkerHits())}`);
      assert(registerCarryingWrites().length === 0,
        `the create carried the register: ${JSON.stringify(registerCarryingWrites())}`);
      await capture(page, "05b-guided-activity-created-through-one-write");

      await openResourcesWindow(page);
      await page.waitFor('Boolean(document.querySelector("[data-resource-action=\\"new\\"]"))', "the resources window", 60000);
      await sleep(600);
      await page.click("[data-resource-action=\"new\"]");
      await page.waitFor(
        'Boolean(document.querySelector(\'form[data-resource-wizard="cubi-create-wizard.v1"]\'))',
        "the guided resource form", 30000,
      );
      const resourceForm = await page.evaluate(`(() => {
        const form = document.querySelector('form[data-resource-wizard="cubi-create-wizard.v1"]');
        if (!form) return null;
        const panels = [...form.querySelectorAll("[data-wizard-contract]")];
        return {
          panels: panels.map((panel) => panel.getAttribute("data-wizard-step")),
          visible: panels.filter((panel) => !panel.hidden).map((panel) => panel.getAttribute("data-wizard-step")),
          progress: form.querySelector('[data-wizard-progress="resource"]')?.textContent?.trim() ?? "",
          actions: [...form.querySelectorAll("[data-wizard-action]")].map((element) => element.dataset.wizardAction),
        };
      })()`);
      assert(resourceForm && JSON.stringify(resourceForm.panels) === JSON.stringify(["1", "2", "3"]),
        `the resource guide does not page three panels: ${JSON.stringify(resourceForm)}`);
      assert(/^Step 1 of 3: Identity$/.test(resourceForm.progress), `resource progress: ${resourceForm.progress}`);
      assert(JSON.stringify(resourceForm.visible) === JSON.stringify(["1"]),
        `the resource guide shows more than its first page: ${JSON.stringify(resourceForm.visible)}`);
      assert(JSON.stringify(resourceForm.actions) === JSON.stringify(["resource:prev", "resource:next", "resource:finish", "resource:cancel"]),
        `the resource guide's controls: ${JSON.stringify(resourceForm.actions)}`);
      const resourceWrites = otherWrites.length;
      await page.click('[data-wizard-action="resource:cancel"]');
      await sleep(600);
      const afterCancel = await page.evaluate(`(() => {
        const form = document.querySelector('form[data-resource-wizard="cubi-create-wizard.v1"]');
        if (!form) return { gone: true };
        const panels = [...form.querySelectorAll("[data-wizard-contract]")];
        return { gone: false, step: panels.findIndex((panel) => !panel.hidden) + 1 };
      })()`);
      assert(otherWrites.length === resourceWrites, "Cancel on the resource guide wrote a row");
      assert(afterCancel.gone === true || afterCancel.step === 1,
        `Cancel left the resource guide mid-walk: ${JSON.stringify(afterCancel)}`);
      await capture(page, "05c-resource-guide-pages-three-and-cancel-clears");
      return {
        unmarkedForm: { wizardAttr: flat.wizardAttr, submitButtons: flat.submitButtons, requiredMarks: flat.requiredMarks.length },
        markedForm: { panels: guided.panels, progress: guided.progress, submitButtons: guided.submitButtons },
        emptyPageRefusal: held.note.slice(0, 120),
        activityCreates: creates.length,
        createPath: creates[0] ? pathOf(creates[0]) : null,
        landedInRegister: Boolean(landed),
        typedActivityId: ACTIVITY_ID,
        landedActivityId: landed.id,
        landedRow: landed.cells.slice(0, 120),
        resourcePanels: resourceForm.panels.length,
        resourceCancelWrote: otherWrites.length - resourceWrites,
        writesDuringCreate: otherWrites.length - writesBeforeCreate,
        layoutPublishesDuringCreate: duringCreate.filter((entry) => pathOf(entry) === LAYOUT_PATH).length,
        layoutPublishesAfterAssistPress: publishedAfterAssist - publishesBeforeAssist,
        writesWalked: otherWrites.length,
      };
    });

    await scenario("06", "the Application tab decides the next boots: one window, then one dialog fewer", async () => {
      await openUserPreferences(page);
      await setField(page, "userPrefs.application.startupWindow", "resources");
      await setCheck(page, "userPrefs.application.showIssueNavigatorAtStartup", true);
      await setCheck(page, "userPrefs.application.showWelcomeAtStartup", true);
      const publishesAtBootPress = layoutPublishes();
      await pressOk(page);
      const settledBootPress = await settlePublish();
      const stored = await register(page);
      assert(stored.entry?.record?.application?.startupWindow === "resources",
        `the startup window did not store: ${JSON.stringify(stored.entry?.record?.application)}`);
      acceptedPresses += 1;
      assert(settledBootPress === publishesAtBootPress + 1,
        `the startup press published the presentation ${settledBootPress - publishesAtBootPress} times`);

      const bootRead = () => page.evaluate(`(() => {
        const tab = document.querySelector('[data-window-tab="resources"]');
        const welcome = document.querySelector('dialog[data-desktop-dialog="welcome"]');
        return {
          activeTabs: [...document.querySelectorAll("[data-window-tab].is-active")].map((element) => element.dataset.windowTab),
          resourcesSelected: tab?.classList.contains("is-active") === true,
          resourcesAria: tab?.getAttribute("aria-selected") ?? null,
          issueNavigator: Boolean(document.querySelector("[data-issue-navigator-dialog]")),
          welcomeOpen: welcome?.open === true,
          dialogsOpen: [...document.querySelectorAll("dialog[open]")].map((element) => element.dataset.desktopDialog ?? "unnamed"),
        };
      })()`);

      // No selector here on purpose: the boot this leg is testing lands on the Resources window, so the
      // activity grid is not the thing that proves the page came back. The window strip is.
      await page.reload(undefined, "boot with both boxes marked");
      await installProbe(page);
      await page.waitFor(
        'Boolean(document.querySelector("[data-window-tab].is-active"))', "the window strip after boot", 90000,
      );
      await sleep(2500);
      const first = await bootRead();
      assert(first.resourcesSelected && JSON.stringify(first.activeTabs) === JSON.stringify(["resources"]),
        `the stored startup window did not decide the boot: ${JSON.stringify(first)}`);
      assert(first.issueNavigator, "the Issue Navigator box raised no dialog on boot");
      assert(first.welcomeOpen, "the Welcome box raised no dialog on boot");
      await capture(page, "06a-boot-opens-the-chosen-window-and-both-dialogs");

      const dismissed = await dismissDialogs(page);
      const closed = await bootRead();
      assert(!closed.welcomeOpen, "Escape left the Welcome dialog up");

      await openUserPreferences(page);
      await setCheck(page, "userPrefs.application.showWelcomeAtStartup", false);
      const publishesBeforeWelcomePress = layoutPublishes();
      await pressOk(page);
      const settledWelcomePress = await settlePublish();
      await page.reload(undefined, "boot with the Welcome box cleared");
      await installProbe(page);
      await page.waitFor('Boolean(document.querySelector("[data-window-tab].is-active"))', "the window strip after the second boot", 90000);
      await sleep(2500);
      const second = await bootRead();
      assert(second.welcomeOpen === false, "the cleared Welcome box still raised the dialog");
      assert(second.issueNavigator, "clearing one box took the other dialog away");
      assert(second.resourcesSelected, "the second boot no longer honours the stored startup window");
      acceptedPresses += 1;
      assert(settledWelcomePress === publishesBeforeWelcomePress + 1,
        `the Welcome-box press published the presentation ${settledWelcomePress - publishesBeforeWelcomePress} times`);
      await dismissDialogs(page);

      await openUserPreferences(page);
      await setCheck(page, "userPrefs.application.showIssueNavigatorAtStartup", false);
      const publishesBeforeIssuePress = layoutPublishes();
      await pressOk(page);
      const settledIssuePress = await settlePublish();
      await page.reload(undefined, "boot with both boxes cleared");
      await installProbe(page);
      await page.waitFor('Boolean(document.querySelector("[data-window-tab].is-active"))', "the window strip after the third boot", 90000);
      await sleep(2200);
      const third = await bootRead();
      assert(third.issueNavigator === false && third.welcomeOpen === false,
        `cleared boxes still raised a dialog: ${JSON.stringify(third)}`);
      assert(third.resourcesSelected, "with no dialog marked, the stored startup window stopped deciding");
      acceptedPresses += 1;
      assert(settledIssuePress === publishesBeforeIssuePress + 1,
        `the Issue-Navigator press published the presentation ${settledIssuePress - publishesBeforeIssuePress} times`);

      const finalRegister = await register(page);
      assert(finalRegister.keys.length === 1 && finalRegister.secretKeys.length === 0,
        `the register ended wrong: ${JSON.stringify(finalRegister.keys)} / ${JSON.stringify(finalRegister.secretKeys)}`);
      assert(prefWrites.length === 0, `a preference route was written in ${prefWrites.length} places`);
      assert(postsTo(CREATE_PATH).length === 1,
        `the walk created more than one activity: ${JSON.stringify(otherWrites.map((entry) => `${entry.method} ${pathOf(entry)}`))}`);
      // The census the first dispatch only assumed. Every press this walk proved accepted published the
      // presentation exactly once, and the whole set of writes the walk caused is that publish plus the one
      // guided create: nothing else reached the server, and the claim is now a count rather than an expectation.
      const publishedWalked = await awaitPublishes(acceptedPresses, 2000);
      assert(publishedWalked === acceptedPresses,
        `the walk proved ${acceptedPresses} accepted presses and the presentation moved ${publishedWalked} times`);
      const unaccounted = otherWrites.filter((entry) => pathOf(entry) !== CREATE_PATH && pathOf(entry) !== LAYOUT_PATH);
      assert(unaccounted.length === 0,
        `writes this walk cannot name: ${JSON.stringify(unaccounted.map((entry) => `${entry.method} ${pathOf(entry)} @${entry.scenario}`))}`);
      assert(sessionWrites.every((entry) => /\/(open|close)$/.test(entry.url)),
        `unexpected session writes: ${JSON.stringify(sessionWrites)}`);
      assert(wireMarkerHits().length === 0, `the wire carries a typed string: ${JSON.stringify(wireMarkerHits())}`);
      assert(registerCarryingWrites().length === 0,
        `the register reached the server somewhere in the walk: ${JSON.stringify(registerCarryingWrites())}`);
      const stringExceptions = exceptions.map((entry) => entry.text ?? String(entry));
      assert(stringExceptions.length === 0, `page exceptions: ${JSON.stringify(stringExceptions).slice(0, 400)}`);
      assert(consoleErrors.length === 0, `console errors: ${JSON.stringify(consoleErrors).slice(0, 400)}`);
      await capture(page, "06b-boot-with-no-dialog-marked");
      return {
        firstBoot: first,
        secondBoot: second,
        thirdBoot: third,
        dialogsDismissedByEscape: dismissed,
        storedApplication: JSON.stringify(finalRegister.entry?.record?.application),
        preferenceRouteWrites: prefWrites.length,
        preferenceRouteReads: prefReads.length,
        acceptedPresses,
        layoutPublishes: layoutPublishes(),
        unaccountedWrites: unaccounted.length,
        activityWrites: postsTo(CREATE_PATH).length,
        totalApiWrites: apiRequests.filter((entry) => ["POST", "PUT", "PATCH", "DELETE"].includes(entry.method)).length,
        allWrites: otherWrites.map((entry) => `${entry.method} ${entry.url.replace(/^https?:\/\/[^/]+/, "")} @${entry.scenario ?? "setup"}`),
        sessionWrites: sessionWrites.map((entry) => entry.url.replace(/^https?:\/\/[^/]+/, "")),
        exceptions: stringExceptions.length,
        consoleErrors: consoleErrors.length,
      };
    });
  } catch (error) {
    threw = error;
  } finally {
    // Release before the write, the way CB-58 pins it: a preview stopped after the artifact is
    // serialised can keep the runner's port while the stamp certifies only the survivors.
    let releaseFailure = null;
    try {
      if (chrome?.stop) await chrome.stop();
      if (witness?.stop) await witness.stop();
    } catch (error) {
      releaseFailure = error;
    }
    if (report) {
      // A leg that threw never records itself, and stampWitnessReport would certify the surviving
      // legs as passed. The CI verdict step reads that as GREEN, so an aborted run is recorded as
      // its missing legs failing instead - the contract is six named scenarios.
      for (const id of SCENARIO_IDS) {
        if (scenarios.some((entry) => entry.id === id)) continue;
        scenarios.push({
          id,
          name: `${id} did not complete`,
          at: new Date().toISOString(),
          status: "failed",
          reason: String(threw?.message ?? threw ?? "the run stopped before this scenario").slice(0, 300),
        });
      }
      // This walk asserts no refusal at all, so there is nothing to claim: attribution exists to prove
      // that, and to shrink the judged field to whatever the product threw that the specs never asked for.
      if (threw) log(`first failure: ${String(threw?.stack ?? threw).slice(0, 1500)}`);
      const attribution = attributeWitnessNoise(report, "apiFailures", []);
      report.noiseAttribution = attribution;
      assert(attribution.unclaimed === 0 && attribution.unusedClaims === 0,
        `noise the walk cannot account for: ${JSON.stringify(attribution)}`);
      assert(report.apiFailures.length === 0,
        `the judged apiFailures field must shrink to the unexplained set, it holds ${report.apiFailures.length}`);
      report.scenarios = scenarios;
      report.screenshots = screenshots;
      report.exceptions = exceptions;
      report.consoleErrors = consoleErrors;
      report.prefWrites = prefWrites.map((entry) => ({ method: entry.method, url: entry.url, scenario: entry.scenario }));
      report.prefReads = prefReads;
      report.otherWrites = otherWrites.map((entry) => ({ method: entry.method, url: entry.url, scenario: entry.scenario, body: entry.body }));
      report.sessionWrites = sessionWrites;
      stampWitnessReport(report, scenarios);
      report.finishedAt = new Date().toISOString();
      writeFileSync(join(outDir, "witness.json"), JSON.stringify(report, null, 2));
      log(`\nreport: ${join(outDir, "witness.json")}`);
      log(`noise: ${JSON.stringify(attribution)}`);
      log(`/api/ requests: ${apiRequests.length}, writes: ${apiRequests.filter((e) => ["POST", "PUT", "PATCH", "DELETE"].includes(e.method)).length}`);
    }
    if (releaseFailure) log(`release: ${String(releaseFailure?.message ?? releaseFailure)}`);
  }
  if (threw) {
    log(`FAILED: ${threw?.stack ?? threw}`);
    process.exit(1);
  }
  log(`${report.passed}/${scenarios.length} scenarios passed`);
  process.exit(0);
}

await main();
