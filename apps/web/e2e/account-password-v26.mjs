#!/usr/bin/env node
/**
 * AUTH-001 — Edit > User Preferences > Password tab, verified in a real browser
 * against the production WSGI stack.
 *
 * Help v26 G57535-02 ch.2 "Setting User Preferences" gives the procedure in seven steps
 * (docs/reference/help/engineering-v26/pages.txt:6265-6281, printed page 83 of 93):
 * "1. Choose Edit, User Preferences. 2. Click the Password tab. 3. Click Password.
 * 4. Type a new password. ... 6. Type the password again to verify it. 7. Click OK."
 * The tip on the next page (printed page 84 of 93, pages.txt:6283-6300) is the rule this
 * harness holds the product to: with Enable password policy marked in Admin Preferences a
 * password must be between 8 and 20 alphanumeric characters containing at least one number
 * and one letter, and passwords are case-sensitive.
 *
 * Nothing here asserts that a label exists. Every scenario ends at the effect Help
 * promises: the entries stay unusable until step 3 is clicked, the rule sentence shown is
 * the one the server says it will enforce, each half of that rule refuses with its own
 * code and writes nothing, a mismatched verification is named without a request leaving
 * the page, and a completed change makes the old credential dead and the new one live -
 * proven through the product's own login route from a clean cookie jar, while a session
 * minted before the change comes back signed out.
 *
 * The surface is `production-login-server.py`: the same `ProductionRuntime` callable
 * `api/index.py` exports, over PostgreSQL. The preview server cannot stand in for it - it
 * has no password route and no CSRF handshake, so a witness run there would measure a
 * fixture rather than the account path.
 *
 * Isolation is measured, not intended. The run works inside its own schema
 * (`CUBI_E2E_SCHEMA`), and `production-schema-probe.py` fingerprints the shared `public`
 * identity rows before and after: a rotation that re-hashed a row out there changes the
 * digest and fails the run.
 *
 * Reading the panel honestly: a submission's answer is taken only after this submission's
 * own request to the account route has been answered, and the reported state must agree
 * with that answer's status (2xx means ok, 4xx means error). A stale sentence left on
 * screen by an earlier scenario therefore cannot pass as a new one, and the table of
 * scenarios never expects the same code twice in a row, so a stale read fails loudly.
 *
 * Usage (from apps/web, after `npm run build`):
 *   CONSTRUCTION_PM_POSTGRES_DSN=postgresql://cubi_e2e_test@127.0.0.1:5432/cubi_e2e_test \
 *   CUBI_TESTED_CODE_SHA=<head> node e2e/account-password-v26.mjs
 */

import { spawn, execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { createServer } from "node:net";
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { fileURLToPath } from "node:url";
import { Page, launchChrome, artifactsDir, gitHead } from "./preview-e2e.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const webRoot = join(here, "..");
const repoRoot = join(webRoot, "..", "..");

const EMAIL = process.env.CUBI_E2E_EMAIL ?? "e2e-owner@example.test";
const ORIGINAL = process.env.CUBI_E2E_PASSWORD ?? "correct horse battery staple";
const PROJECT = process.env.CUBI_E2E_PROJECT ?? "cubi-e2e-project";
// A policy-shaped replacement (printed page 84): 16 characters, a letter and a number.
const ROTATED = "Rotated-2026-key";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "2026-12-15";
const dsn = process.env.CONSTRUCTION_PM_POSTGRES_DSN;
if (!dsn) throw new Error("CONSTRUCTION_PM_POSTGRES_DSN is required: this witness rotates a real credential");

// A probe-owned schema, so the rotation this run performs cannot reach a row another
// line's evidence depends on.
const probeSchema = `cubi_auth001_${Date.now().toString(36)}${Math.floor(Math.random() * 1e6).toString(36)}`;

// An abbreviated code commit cannot be compared with the 40-character head the report
// carries, and a witness whose provenance cannot be checked is not evidence.
function resolveCodeSha(value) {
  if (!/^[0-9a-f]{7,40}$/i.test(String(value || ""))) throw new Error(`CUBI_TESTED_CODE_SHA "${value}" is not a commit id`);
  let resolved = "";
  try {
    resolved = String(execFileSync("git", ["rev-parse", "--verify", `${value}^{commit}`], { encoding: "utf8" }).trim());
  } catch {
    throw new Error(`CUBI_TESTED_CODE_SHA "${value}" is not a commit in this checkout`);
  }
  if (!/^[0-9a-f]{40}$/.test(resolved)) throw new Error(`CUBI_TESTED_CODE_SHA "${value}" did not resolve to a commit in this checkout`);
  return resolved;
}

const testedCodeSha = resolveCodeSha(process.env.CUBI_TESTED_CODE_SHA || gitHead());
const head = gitHead();

const outDir = join(artifactsDir, "account-password-v26");
const evidenceDir = join(repoRoot, "docs", "workspace", "evidence", `account-password-v26-${evidenceDate}`);
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

const scenarios = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const servedBundles = [];
/** Every request the browser sent to the account route, with the status it was answered with. */
const passwordLedger = [];
const pendingRequests = new Map();
const carries = { feature: [], route: [] };
let bundleFingerprint = null;
let shotIndex = 0;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}

/**
 * Send page code to the browser, but parse it here first. A template that builds a broken
 * function is a harness bug this file's own syntax cannot reveal: `node --check` reads the
 * template as a string, and the page would report the damage as an exception far from the
 * line that caused it - or as a `null` read-out from a call that never ran.
 */
async function pageEval(page, source) {
  new Function(`return (${source})`);
  return page.evaluate(source);
}

/**
 * `Page.evaluate` serialises whatever the expression yields, and an un-invoked arrow
 * (`(() => x)`) is a function object: Chrome answers `{}`, which is truthy, so a wait
 * written that way reports success on the first poll while the page is still loading.
 * That is how this file's login step failed twice - `requestSubmit()` ran against a
 * document whose module had not attached its handler yet, and the form fell back to a
 * native GET that put the credential in the URL.
 *
 * Every wait here therefore wraps the caller's expression in a shape it controls and
 * reads only the named key back, so a vacuous `{}` cannot satisfy it: the loop keeps
 * polling and the label is reported on timeout instead.
 */
async function waitValue(page, expression, label, timeoutMs = 20000) {
  new Function(`return (${expression})`);
  const source = `(() => {
    try {
      return { v: (${expression}) };
    } catch (error) {
      return { err: String((error && error.message) || error) };
    }
  })()`;
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await page.evaluate(source);
    if (last && Object.prototype.hasOwnProperty.call(last, "v") && last.v) return last.v;
    await sleep(100);
  }
  throw new Error(`WAIT_TIMEOUT: ${label} (last read ${JSON.stringify(last)})`);
}

let observed = [];
function note(label, value) {
  observed.push({ [label]: value });
  log(`  note ${label}: ${JSON.stringify(value)}`);
}

function record(id, name, verdict, details = {}) {
  // `details` is stored as a field rather than spread onto the entry: a scenario that reports
  // the HTTP status it observed would otherwise overwrite the verdict this line prints, and the
  // report writer's `status.toUpperCase()` would be handed a number.
  scenarios.push({ id, name, status: verdict, at: new Date().toISOString(), observed: observed.slice(), details });
  log(`  ${verdict.toUpperCase()} ${id}. ${name}`);
}

async function scenario(id, name, body) {
  log(`\n[${id}] ${name}`);
  observed = [];
  try {
    const details = (await body()) ?? {};
    record(id, name, "pass", details);
  } catch (error) {
    record(id, name, "fail", { error: String(error && error.stack ? error.stack : error) });
    throw error;
  }
}

async function capture(page, name) {
  shotIndex += 1;
  const file = `account-password-v26/${String(shotIndex).padStart(2, "0")}-${name}.png`;
  await page.screenshot(file);
  copyFileSync(join(artifactsDir, file), join(evidenceDir, `${name}.png`));
  screenshots.push(`${name}.png`);
  return file;
}

/**
 * Put the Password section on screen before a screenshot is taken of it.
 *
 * The preferences dialog stacks Help's five sections, and Password is the last one, so it sits below
 * the fold. Run 7 measured the consequence: its five panel screenshots were byte-identical
 * (md5 616dc61e7583f47025be044815b50dde for A03, A04, A05, A08 and A11) because every one of them
 * showed the Time Units rows at the top of the dialog rather than the state being judged. The DOM and
 * HTTP verdicts were unaffected, but a screenshot that cannot show the difference is not evidence.
 *
 * So the section is scrolled into view and its painted rectangle is measured against the viewport,
 * and the measurement is what the report carries: a section that is present in the DOM but not
 * painted fails here instead of producing another set of identical pictures.
 */
/**
 * What the A10 frame actually contains, measured rather than assumed.
 *
 * The merged main commit (`d27fd5837`, CB-34 / PR #2470) deletes one administrator-rail row, and the
 * seven screenshots of run 10 came out byte-identical to run 9's. `renderFamily` drops a stored button
 * whose command definition is gone (`workspace-toolbar-view.ts:122` returns "" for `!command`), so a
 * frame that painted that row before the merge cannot paint it after, and identical pictures would be
 * impossible. Either the row was never in these frames, or the capture is stale - and a rule that says
 * "hash the screenshots" is worthless if the answer to that question is inferred from the identity
 * itself. So A10 records the painted rail: every rail button on screen, the administrator family's
 * share of them, its geometry, and whether the retired id exists in the DOM at all.
 */
const RAIL_PROBE = `(() => {
  const vh = window.innerHeight;
  const buttons = Array.from(document.querySelectorAll("[data-tool-rail-button]"));
  const painted = [];
  let retired = null;
  for (const button of buttons) {
    const rect = button.getBoundingClientRect();
    const id = button.getAttribute("data-tool-command-id");
    const family = button.getAttribute("data-tool-family-id");
    const onScreen = rect.height > 0 && rect.width > 0 && rect.top >= 0 && rect.bottom <= vh;
    if (onScreen) painted.push(family + "/" + id);
    if (id === "enterprise.currencies") {
      retired = { family, top: Math.round(rect.top), bottom: Math.round(rect.bottom), height: Math.round(rect.height), onScreen };
    }
  }
  const families = Array.from(document.querySelectorAll("[data-tool-family]")).map((node) => {
    const rect = node.getBoundingClientRect();
    return {
      id: node.getAttribute("data-tool-family"),
      rail: node.getAttribute("data-tool-family-rail"),
      top: Math.round(rect.top),
      bottom: Math.round(rect.bottom),
      buttons: node.querySelectorAll("[data-tool-rail-button]").length,
    };
  });
  return {
    rail_buttons: buttons.length,
    painted_in_viewport: painted.length,
    administrator_painted: painted.filter((p) => p.indexOf("administrator/") === 0),
    administrator_family: families.find((f) => f.id === "administrator") || null,
    retired_row_in_dom: retired,
    viewport: vh,
  };
})()`;

async function showPanel(page, where) {
  const rect = await pageEval(page, `(() => {
    const fields = document.querySelector("[data-account-password-fields]");
    const section = (fields && fields.closest("[data-preference-tab='password']")) || fields;
    if (!section) return { painted: false, reason: "absent" };
    section.scrollIntoView({ block: "center" });
    const box = section.getBoundingClientRect();
    const message = section.querySelector("[data-account-password-message]");
    const submit = section.querySelector("[data-account-password-submit]");
    const inView = (el) => {
      if (!el) return false;
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0 && r.top >= 0 && r.bottom <= window.innerHeight;
    };
    const mbox = message ? message.getBoundingClientRect() : null;
    const messageText = String((message && message.textContent) || "").trim();
    // An empty status line is a zero-height inline box, which is correct before the panel has
    // anything to report: run 8 measured {"message":{"top":659,"bottom":659}} at A03 and failed on
    // it. What must be painted for every shot is the entries and the panel's own OK; the status line
    // is additionally required to be painted whenever it carries the sentence a scenario judges.
    const painted = box.height > 0 && inView(fields) && inView(submit)
      && (messageText === "" || inView(message));
    return {
      painted,
      top: Math.round(box.top),
      bottom: Math.round(box.bottom),
      height: Math.round(box.height),
      viewport: Math.round(window.innerHeight),
      message: mbox
        ? { top: Math.round(mbox.top), bottom: Math.round(mbox.bottom), textChars: messageText.length }
        : null,
    };
  })()`);
  note(`panel painted for the screenshot (${where})`, rect);
  assert(rect.painted === true, `the Password section is not painted in the viewport: ${JSON.stringify(rect)}`);
  await sleep(150);
}

function pythonCommand() {
  const configured = process.env.CUBI_PYTHON?.trim();
  if (configured) return { executable: configured, prefix: [] };
  if (process.platform === "win32") return { executable: "py", prefix: ["-3"] };
  return { executable: "python3", prefix: [] };
}

async function freePort() {
  return new Promise((resolvePort, rejectPort) => {
    const probe = createServer();
    probe.once("error", rejectPort);
    probe.listen(0, "127.0.0.1", () => {
      const port = probe.address().port;
      probe.close(() => resolvePort(port));
    });
  });
}

async function startServer(baseUrl) {
  const command = pythonCommand();
  const child = spawn(command.executable, [...command.prefix, join(here, "production-login-server.py")], {
    cwd: repoRoot,
    env: {
      ...process.env,
      CONSTRUCTION_PM_POSTGRES_DSN: dsn,
      CUBI_E2E_PORT: String(new URL(baseUrl).port),
      CUBI_E2E_ORIGIN: baseUrl,
      CUBI_E2E_SCHEMA: probeSchema,
      CUBI_E2E_EMAIL: EMAIL,
      CUBI_E2E_PASSWORD: ORIGINAL,
      CUBI_E2E_PROJECT: PROJECT,
      // apps/web holds the shell and its built bundles; <repo>/public is the assembled
      // Pages artifact, which this checkout does not carry.
      CUBI_WEB_ROOT: webRoot,
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  let output = "";
  child.stdout.on("data", (chunk) => { output += chunk.toString(); });
  child.stderr.on("data", (chunk) => { output += chunk.toString(); });
  await new Promise((resolveReady, rejectReady) => {
    const timer = setTimeout(() => rejectReady(new Error(`SERVER_NOT_READY ${output.slice(-1500)}`)), 120000);
    const poll = setInterval(() => {
      if (output.includes("CUBI_E2E_READY")) {
        clearTimeout(timer);
        clearInterval(poll);
        resolveReady();
      }
    }, 100);
  });
  return { child, get output() { return output; } };
}

/** The Python side of the isolation claim, run against the DSN the server is using. */
function schemaProbe(mode) {
  const command = pythonCommand();
  const raw = execFileSync(
    command.executable,
    [...command.prefix, join(here, "production-schema-probe.py"), dsn, probeSchema, mode],
    { encoding: "utf8", cwd: repoRoot },
  );
  return JSON.parse(String(raw).trim().split("\n").pop());
}

/** A cookie jar outside the browser, so a credential is judged by the login route itself. */
class Jar {
  constructor(origin) {
    this.origin = origin;
    this.cookies = new Map();
    this.csrf = "";
    this.calls = [];
  }

  get cookieHeader() {
    return [...this.cookies].map(([name, value]) => `${name}=${value}`).join("; ");
  }

  async call(method, path, body = null, { csrf = true } = {}) {
    const headers = { Origin: this.origin, Cookie: this.cookieHeader };
    if (body !== null) headers["Content-Type"] = "application/json";
    if (csrf && this.csrf) headers["X-CSRF-Token"] = this.csrf;
    const response = await fetch(`${this.origin}${path}`, {
      method,
      headers,
      body: body === null ? undefined : JSON.stringify(body),
    });
    for (const line of response.headers.getSetCookie?.() ?? []) {
      const [pair] = line.split(";");
      const index = pair.indexOf("=");
      const name = pair.slice(0, index).trim();
      const value = pair.slice(index + 1).trim();
      if (value) this.cookies.set(name, value);
      else this.cookies.delete(name);
      if (name === "cubi_csrf") this.csrf = value;
    }
    let payload = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    const entry = { method, path, status: response.status, code: payload?.code ?? null };
    this.calls.push(entry);
    return { status: response.status, payload, headers: response.headers };
  }

  async login(email, password) {
    return this.call("POST", "/api/session", { email, password }, { csrf: false });
  }
}

const DIALOG = 'dialog[data-desktop-dialog="user-preferences"]';
const FIELDS = "[data-account-password-fields]";

const HELP = {
  procedure: "ch.2 Setting User Preferences > Change my password, printed page 83 of 93 (pages.txt:6265-6281)",
  rule: "the same chapter's tip, printed page 84 of 93 (pages.txt:6283-6300)",
  entryPoint: "ch.2 Edit menu table, printed page 14 of 93 (pages.txt:2093) and the row list at pages.txt:3050",
};

/** Everything the panel currently shows, read off the live nodes. */
async function panelState(page) {
  return pageEval(page, `(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (!dialog) return { present: false, tabs: [], inputs: [], hidden: null, reveal: null, submit: null, rule: null, message: null, copy: null };
    const tab = dialog.querySelector('[data-preference-tab="password"]');
    const fields = dialog.querySelector(${JSON.stringify(FIELDS)});
    const reveal = dialog.querySelector("[data-account-password-reveal]");
    const readout = (selector) => {
      const node = fields ? fields.querySelector(selector) : null;
      return node ? { text: (node.textContent || "").trim(), state: node.dataset.state || "" } : null;
    };
    let copy = null;
    try { copy = JSON.parse((fields && fields.getAttribute("data-account-password-copy")) || "null"); } catch { copy = "unparseable"; }
    return {
      present: true,
      open: Boolean(dialog.open),
      tabs: [...dialog.querySelectorAll("[data-preference-tab]")].map((node) => node.dataset.preferenceTab),
      legend: tab ? (tab.querySelector("legend")?.textContent || "").trim() : null,
      reveal: reveal ? { expanded: reveal.getAttribute("aria-expanded"), onScreen: reveal.getClientRects().length > 0 } : null,
      hidden: fields ? Boolean(fields.hidden) : null,
      inputs: fields ? [...fields.querySelectorAll('input[type="password"]')].map((input) => ({
        name: input.name,
        disabled: input.disabled,
        length: input.value.length,
        autocomplete: input.getAttribute("autocomplete"),
      })) : [],
      submit: (() => {
        const button = fields ? fields.querySelector("[data-account-password-submit]") : null;
        return button ? { text: (button.textContent || "").trim(), disabled: button.disabled } : null;
      })(),
      rule: readout("[data-account-password-rule]"),
      message: readout("[data-account-password-message]"),
      copy,
    };
  })()`);
}

/**
 * The sentence the panel declares for a code, read from the copy table the rendered page
 * carries. That table is flat - keys are "text.<state>" and "msg.<CODE>"
 * (account-password.ts:accountPasswordCopy) - so an expectation is taken by key, never
 * assembled from a nested path that would read as undefined and compare equal to nothing.
 */
async function declaredSentence(page, key) {
  return declaredInCopy((await panelState(page)).copy, key);
}

function declaredInCopy(copy, key) {
  const value = copy && typeof copy === "object" ? copy[key] : null;
  assert(typeof value === "string" && value.length > 0, `the rendered panel declares no sentence for ${key}`);
  return value;
}

/** Open the dialog through the menu row Help's step 1 names. */
async function openPreferences(page, via = "edit") {
  const item = `${via}.preferences`;
  const result = await pageEval(page, `(() => {
    const trigger = document.querySelector('[data-desktop-menu=${JSON.stringify(via)}]');
    if (!trigger) return "no ${via} menu trigger";
    if (trigger.getAttribute("aria-expanded") !== "true") trigger.click();
    return "opened";
  })()`);
  assert(result === "opened", `User Preferences ${via} entry: ${result}`);
  const readRow = () => pageEval(page, `(() => {
    const node = [...document.querySelectorAll('[data-desktop-item=${JSON.stringify(item)}]')]
      .find((element) => element.getClientRects().length > 0);
    if (!node) return { found: false, commands: [...document.querySelectorAll("[data-desktop-item]")].map((element) => element.dataset.desktopItem) };
    if (node.hasAttribute("disabled")) return { found: true, disabled: true };
    node.click();
    return { found: true, command: node.dataset.desktopCommand ?? null };
  })()`);
  // Run 11 failed here on a head where run 10 passed: the menu trigger was open and clickable, but the
  // row list it carried was the pre-settle one (edit.add.activity, edit.assign.* and no edit.preferences).
  // Poll for the row and record how long it took, so a menu that fills in a moment later is a measured
  // harness race, while a row that never arrives still fails with the list the menu really rendered.
  let settleMs = 0;
  let row = await readRow();
  while (!row.found && settleMs < 10000) {
    await sleep(250);
    settleMs += 250;
    row = await readRow();
  }
  if (settleMs > 0) note(`${item} needed the menu to settle`, { settle_ms: settleMs });
  assert(row.found, `${via} menu has no User Preferences row (${String((row.commands ?? []).slice(0, 40).join(","))})`);
  assert(!row.disabled, `${item} is disabled`);
  assert(row.command === "dialog.user-preferences", `${item} runs ${row.command}, not the preferences dialog`);
  await waitValue(page, `Boolean(document.querySelector(${JSON.stringify(DIALOG)})?.open)`, "preferences dialog open", 15000);
  await sleep(200);
}

async function closePreferences(page) {
  await pageEval(page, `(() => {
    const dialog = document.querySelector(${JSON.stringify(DIALOG)});
    if (dialog?.open) dialog.querySelector("[data-dialog-cancel], [data-dialog-close]")?.click();
    return Boolean(dialog);
  })()`);
  await sleep(250);
}

async function revealFields(page) {
  const result = await pageEval(page, `(() => {
    const button = document.querySelector("[data-account-password-reveal]");
    if (!button) return "no reveal button";
    button.click();
    return "clicked";
  })()`);
  assert(result === "clicked", `reveal: ${result}`);
  await waitValue(page, `(() => {
    const fields = document.querySelector(${JSON.stringify(FIELDS)});
    return Boolean(fields) && !fields.hidden && [...fields.querySelectorAll("input")].every((input) => !input.disabled);
  })()`, "entries usable", 8000);
}

async function fillEntries(page, entry) {
  return pageEval(page, `(() => {
    const set = (name, value) => {
      const input = document.querySelector(${JSON.stringify(FIELDS)} + ' input[name="' + name + '"]');
      if (!input || input.disabled) return false;
      input.value = value;
      return true;
    };
    return {
      current: set("accountPassword.current", ${JSON.stringify(entry.current)}),
      next: set("accountPassword.new", ${JSON.stringify(entry.next)}),
      confirm: set("accountPassword.confirm", ${JSON.stringify(entry.confirm)}),
    };
  })()`);
}

/**
 * Type the three entries and press the panel's own OK. The ledger index is taken before
 * the click, because the answer can be recorded before this function gets a turn.
 *
 * The submission's own request is the POST this press produced. The panel's policy read is a
 * GET on the very same route and can still be in flight when OK is pressed - run 4 measured a
 * policy GET landing inside the next submission's window, which made the first entry of the
 * slice a 200 read rather than the 400 change being judged. So the slice is filtered by method
 * instead of trusted positionally; otherwise a panel that agreed with the wrong request passes.
 */
async function submit(page, entry, { expectRequest = true } = {}) {
  const before = passwordLedger.length;
  const filled = await fillEntries(page, entry);
  assert(filled.current && filled.next && filled.confirm, `entries were not usable for typing: ${JSON.stringify(filled)}`);
  const pressed = await pageEval(page, `(() => {
    const button = document.querySelector("[data-account-password-submit]");
    if (!button) return "absent";
    if (button.disabled) return "disabled";
    button.click();
    return "pressed";
  })()`);
  assert(pressed === "pressed", `OK could not be pressed: ${pressed}`);
  const postsSeen = () => passwordLedger.slice(before).filter((seen) => seen.method === "POST");
  if (expectRequest) {
    const deadline = Date.now() + 25000;
    while (Date.now() < deadline && postsSeen().length === 0) await sleep(80);
    const seen = postsSeen();
    assert(seen.length > 0, "no POST reached /api/account/password while the panel was working");
    assert(seen.length === 1, `the submission answered with ${seen.length} POSTs: ${JSON.stringify(seen)}`);
  } else {
    await sleep(700);
  }
  const requests = passwordLedger.slice(before);
  const posts = requests.filter((seen) => seen.method === "POST");
  const state = await waitValue(page, `(() => {
    const message = document.querySelector("[data-account-password-message]");
    if (!message) return null;
    if (message.dataset.state === "busy") return null;
    const text = (message.textContent || "").trim();
    return text ? { text, state: message.dataset.state } : null;
  })()`, "panel answer", 20000);
  await sleep(120);
  const settled = await panelState(page);
  const answer = settled.message ?? { text: "", state: "absent" };
  const status = posts[0]?.status ?? null;
  if (expectRequest && status !== null) {
    const agrees = status >= 200 && status < 300 ? answer.state === "ok" : answer.state === "error";
    assert(agrees, `the panel shows state "${answer.state}" for HTTP ${status}; a stale read is not an answer`);
  }
  return { ...answer, requests, posts, post: posts[0] ?? null };
}

async function waitForHealth(origin) {
  const deadline = Date.now() + 40000;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${origin}/api/health/live`);
      if (response.ok) return;
    } catch {
      // the server is still creating its schema
    }
    await sleep(150);
  }
  throw new Error(`HEALTH_NOT_READY ${origin}`);
}

async function main() {
  const port = await freePort();
  const baseUrl = `http://127.0.0.1:${port}`;
  if (!existsSync(join(webRoot, "dist", "web", "src"))) {
    throw new Error(`BUILD_MISSING: ${join(webRoot, "dist", "web", "src")} - run npm run build before this witness`);
  }
  const beforeRun = schemaProbe("fingerprint");
  assert(beforeRun.public?.rows?.identity_users > 0, "the shared schema holds no identity rows to compare against");

  const server = await startServer(baseUrl);
  let chrome = null;
  let isolationAfter = null;
  let isolationDropped = null;
  let fatal = null;
  let preChangeJar = null;
  try {
    await waitForHealth(baseUrl);

    // Which bytes the browser was served is a fact the artifact carries.
    const bundleDir = join(webRoot, "dist", "web", "src");
    const bundleFiles = readdirSync(bundleDir)
      .filter((name) => name.endsWith(".bundle.js"))
      .sort()
      .map((name) => {
        const bytes = readFileSync(join(bundleDir, name));
        return { name, bytes: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex"), text: bytes.toString("utf8") };
      });
    bundleFingerprint = createHash("sha256")
      .update(bundleFiles.map((entry) => `${entry.name}:${entry.sha256}`).join("\n"))
      .digest("hex")
      .slice(0, 16);
    for (const entry of bundleFiles) {
      const response = await fetch(`${baseUrl}/dist/web/src/${entry.name}`);
      const served = response.ok
        ? createHash("sha256").update(new Uint8Array(await response.arrayBuffer())).digest("hex")
        : null;
      servedBundles.push({ name: entry.name, bytes: entry.bytes, diskSha256: entry.sha256, servedSha256: served, matchesDisk: served === entry.sha256 });
    }
    const drifted = servedBundles.filter((entry) => !entry.matchesDisk);
    if (drifted.length) throw new Error(`SERVED_BUNDLE_NOT_CHECKOUT: ${drifted.map((entry) => entry.name).join(", ")}`);
    // A green run against a bundle that predates AUTH-001 would be a false claim, so the
    // code under test is looked for by name inside the bytes the browser is about to load.
    carries.feature = bundleFiles.filter((entry) => entry.text.includes("data-account-password-submit")).map((entry) => entry.name);
    carries.route = bundleFiles.filter((entry) => entry.text.includes("/api/account/password")).map((entry) => entry.name);
    assert(carries.feature.length > 0, "no served bundle carries data-account-password-submit: the build predates AUTH-001");
    assert(carries.route.length > 0, "no served bundle carries the /api/account/password path");

    chrome = await launchChrome();
    const page = new Page(chrome.cdp);
    await page.initialize();
    await page.cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    page.cdp.on("Runtime.exceptionThrown", (params) => {
      exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
    });
    page.cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type !== "error") return;
      consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
    });
    page.cdp.on("Network.requestWillBeSent", (params) => {
      if ((params.request?.url ?? "").includes("/api/account/password")) {
        pendingRequests.set(params.requestId, params.request.method);
      }
    });
    page.cdp.on("Network.responseReceived", (params) => {
      const url = params.response?.url ?? "";
      if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
      if (!url.includes("/api/account/password")) return;
      passwordLedger.push({ method: pendingRequests.get(params.requestId) ?? "?", status: params.response.status, at: new Date().toISOString() });
      pendingRequests.delete(params.requestId);
    });

    // The account starts with the credential the harness seeded, and the login page proves it.
    await page.cdp.send("Page.navigate", { url: `${baseUrl}/app?project=${encodeURIComponent(PROJECT)}&view=live` });
    await waitValue(page, `location.pathname === "/login"`, "anonymous gate redirect", 30000);
    // login.html names the identifier field cp-login-username, and the route takes either
    // "username" or "email"; the witness resolves the field instead of assuming a spelling.
    await waitValue(page, `(() => Boolean(document.querySelector("#cp-login-form, form")) && document.readyState === "complete")()`, "login document ready", 30000);
    // "complete" is not enough to type into the form. The page's script is a
    // `type="module"` (login.html:152), so its submit handler exists only once the module
    // has run; until then requestSubmit() falls back to the form's native GET action and
    // the credential lands in the URL. This probe dispatches a cancelable submit and reads
    // whether the page's own listener prevented the default action - no field value, no
    // request, no navigation - so the run never depends on that fallback.
    const handlerLive = await waitValue(page, `(() => {
      const form = document.querySelector("#cp-login-form, form");
      const event = new SubmitEvent("submit", { bubbles: true, cancelable: true });
      form.dispatchEvent(event);
      return event.defaultPrevented;
    })()`, "login page submit handler attached", 30000);
    assert(handlerLive === true, "the login form accepted a submission without a handler");
    note("login handler liveness", { prevented_default: true, path: await page.evaluate("location.pathname") });
    const signIn = (password) => `(() => {
      const email = document.querySelector("#cp-login-username, #cp-login-email, [name=username]");
      const secret = document.querySelector("#cp-login-password, [name=password]");
      const form = document.querySelector("#cp-login-form, form");
      if (!email || !secret || !form) return "login form fields missing";
      email.value = ${JSON.stringify(EMAIL)};
      secret.value = ${JSON.stringify(password)};
      form.requestSubmit();
      return { state: "submitted", search: location.search, disabled: document.querySelector("#cp-login-submit")?.disabled ?? null };
    })()`;
    const firstAttempt = await pageEval(page, signIn("definitely-not-the-password"));
    assert(firstAttempt?.state === "submitted", `login: ${JSON.stringify(firstAttempt)}`);
    // The handler runs synchronously up to its first await, so the button is already
    // disabled in the same task. If it is not, the submission went out natively.
    assert(firstAttempt.disabled === true, "the submit button stayed enabled, so the page's own handler did not run");
    assert(!String(firstAttempt.search).includes("password="), `credential leaked into the URL: ${firstAttempt.search}`);
    const wrongPassword = await waitValue(page, `(() => {
      if (location.pathname !== "/login") return "navigated away: " + location.pathname;
      const node = document.querySelector("#cp-login-error");
      return node && !node.hidden && (node.textContent || "").trim() ? (node.textContent || "").trim() : null;
    })()`, "wrong password refused on the login page", 20000);
    note("login page refusal", wrongPassword);
    const secondAttempt = await pageEval(page, signIn(ORIGINAL));
    assert(secondAttempt?.state === "submitted", `login: ${JSON.stringify(secondAttempt)}`);
    assert(!String(secondAttempt.search).includes("password="), `credential leaked into the URL: ${secondAttempt.search}`);
    // Sign-in lands on the Personal Workbench first (the product's own rule), so the run
    // states the destination rather than assuming the form redirects straight to /app.
    await waitValue(page, `location.pathname !== "/login"`, "signed in", 30000);
    note("landed after sign-in", await page.evaluate("location.pathname"));
    await page.cdp.send("Page.navigate", { url: `${baseUrl}/app?project=${encodeURIComponent(PROJECT)}&view=live` });
    await waitValue(page, `location.pathname === "/app" && Boolean(document.querySelector(".cp-workspace"))`, "workspace open", 30000);

    await scenario("A01", "Help step 1 - Edit carries a real User Preferences row and it opens the dialog", async () => {
      const rows = await pageEval(page, `(() => {
        document.querySelector('[data-desktop-menu="edit"]')?.click();
        return [...document.querySelectorAll('[data-desktop-item^="edit."]')]
          .filter((node) => node.getClientRects().length > 0)
          .map((node) => ({ id: node.dataset.desktopItem, command: node.dataset.desktopCommand ?? null, label: (node.textContent || "").trim() }));
      })()`);
      note("edit menu rows", rows.map((row) => row.id).join(","));
      const row = rows.find((item) => item.id === "edit.preferences");
      assert(row, `Edit has no User Preferences row: ${rows.map((item) => item.id).join(",")}`);
      assert(row.command === "dialog.user-preferences", `edit.preferences runs ${row.command}`);
      // This host's browser announces fa-IR, so the workspace renders in Persian; every
      // string this unit adds is bilingual by design (workspace-dialogs.ts:1201,
      // account-password.ts:55). The checks below therefore accept the documented spelling
      // in either language, and only those two - a string this unit did not write still
      // fails. Sentences that come from the panel's own copy table are compared exactly,
      // in whichever language the page rendered them.
      assert(/(User Preferences|ترجیحات کاربر)/.test(row.label), `the row is labelled "${row.label}"`);
      await sleep(150);
      await pageEval(page, `(() => { document.querySelector('[data-desktop-item="edit.preferences"]').click(); return true; })()`);
      await waitValue(page, `Boolean(document.querySelector(${JSON.stringify(DIALOG)})?.open)`, "dialog opened from Edit", 15000);
      await capture(page, "A01-edit-user-preferences-open");
      return { edit_rows: rows.length, row_command: row.command, row_label: row.label };
    });

    await scenario("A02", "Help steps 2-3 - the Password tab exists and its entries are unusable until step 3", async () => {
      const state = await panelState(page);
      assert(state.tabs.includes("password"), `no password tab among ${state.tabs.join(",")}`);
      assert(/^(Password|رمز عبور)$/.test(state.legend ?? ""), `the tab's legend reads "${state.legend}"`);
      assert(state.hidden === true, "the entries are visible before step 3 is clicked");
      assert(state.reveal?.expanded === "false", `the reveal control reports aria-expanded=${state.reveal?.expanded}`);
      assert(state.inputs.length === 3, `the panel carries ${state.inputs.length} entries, not current/new/confirm`);
      assert(state.inputs.every((input) => input.disabled), "an entry is usable before step 3");
      assert(state.submit?.disabled === true, "OK is pressable before the entries exist");
      assert(passwordLedger.length === 0, `the panel asked the server ${passwordLedger.length} time(s) before step 3`);
      return { preference_tabs: state.tabs, entries: state.inputs.map((input) => input.name), requests_before_step_3: 0 };
    });

    await scenario("A03", "Help step 3 - clicking Password opens the entries and reads the rule the server will enforce", async () => {
      await revealFields(page);
      // The two sentences that mean "no answer yet" are read from the panel's own copy
      // table rather than matched as English, so the wait cannot pass on the loading
      // state in Persian and cannot pass on a stale answer from a previous read either.
      await waitValue(page, `(() => {
        const rule = document.querySelector("[data-account-password-rule]");
        const text = (rule?.textContent || "").trim();
        if (!text) return null;
        let copy = {};
        try { copy = JSON.parse(document.querySelector(${JSON.stringify(FIELDS)})?.getAttribute("data-account-password-copy") || "{}"); } catch { copy = {}; }
        if (text === copy["text.rule_loading"] || text === copy["text.rule_unavailable"]) return null;
        return text;
      })()`, "rule sentence from the server", 15000);
      const state = await panelState(page);
      assert(state.hidden === false, "the entries stayed hidden after the click");
      assert(state.inputs.every((input) => !input.disabled), "an entry stayed disabled after the click");
      assert(state.reveal?.expanded === "true", `aria-expanded reads ${state.reveal?.expanded}`);
      const gets = passwordLedger.filter((entry) => entry.method === "GET");
      assert(gets.length === 1, `the reveal sent ${gets.length} GETs to the account route`);
      assert(gets[0].status === 200, `the rule read answered ${gets[0].status}`);
      // Printed page 84, quoted through the server's own numbers rather than a typed sentence.
      assert(/^Password policy enabled in Admin Preferences: 8-20 /.test(state.rule.text), `rule reads "${state.rule.text}"`);
      assert(/at least one letter and one number/.test(state.rule.text), `rule reads "${state.rule.text}"`);
      assert(/case-sensitive/.test(state.rule.text), `rule reads "${state.rule.text}"`);
      // The same read from outside the browser, so the sentence can be compared with the
      // payload that produced it.
      const jar = new Jar(baseUrl);
      const login = await jar.login(EMAIL, ORIGINAL);
      assert(login.status === 200, `a clean session could not be opened with the original credential: ${login.status}`);
      const read = await jar.call("GET", "/api/account/password");
      assert(read.status === 200, `the rule read answers ${read.status}`);
      assert(read.headers.get("cache-control") === "no-store", `the rule read is cacheable: ${read.headers.get("cache-control")}`);
      assert(read.payload?.policy_enabled === true, `the server reports policy_enabled=${read.payload?.policy_enabled}`);
      assert(read.payload?.limits?.min_length === 8 && read.payload?.limits?.max_length === 20, `limits ${JSON.stringify(read.payload?.limits)}`);
      assert(read.payload?.case_sensitive === true && read.payload?.confirm_required === true, `flags ${JSON.stringify(read.payload)}`);
      await showPanel(page, "A03");
      await capture(page, "A03-password-entries-open");
      return { rule: state.rule.text, server_read: read.payload, ledger: passwordLedger.slice() };
    });

    await scenario("A04", "each half of the rule refuses with its own code and writes nothing", async () => {
      const cases = [
        { label: "shorter than 8", next: "ab1c", code: "PASSWORD_POLICY_TOO_SHORT" },
        { label: "no number", next: "abcdefghij", code: "PASSWORD_POLICY_NEEDS_DIGIT" },
        { label: "no letter", next: "12345678", code: "PASSWORD_POLICY_NEEDS_ALPHA" },
        { label: "longer than 20", next: "x".repeat(21), code: "PASSWORD_POLICY_TOO_LONG" },
      ];
      const refusals = [];
      for (const item of cases) {
        const answer = await submit(page, { current: ORIGINAL, next: item.next, confirm: item.next });
        const expected = await declaredSentence(page, `msg.${item.code}`);
        note(`${item.label}`, { state: answer.state, status: answer.post?.status });
        assert(answer.state === "error", `${item.label}: the panel reports state "${answer.state}"`);
        assert(answer.requests.length === 1 && answer.post, `${item.label}: ${JSON.stringify(answer.requests)}`);
        assert(answer.post.status === 400, `${item.label}: HTTP ${answer.post.status}, not the refusal the code names`);
        assert(answer.text === expected, `${item.label}: shows "${answer.text}" instead of "${expected}"`);
        refusals.push({ case: item.label, code: item.code, status: answer.post.status, sentence: expected });
      }
      // Each sentence must name the half it refuses, otherwise four codes print one message.
      // The quantity is required in the digit set the page actually rendered (the Persian
      // sentences carry ۸ and ۲۰, not ASCII), so the check names the bound rather than the
      // language it was written in.
      const sentences = refusals.map((refusal) => refusal.sentence);
      assert(new Set(sentences).size === sentences.length, "the four refusals share a sentence");
      assert(/(at least 8 characters|دست‌کم ۸ نویسه)/.test(sentences[0]), `too-short sentence: ${sentences[0]}`);
      assert(/(one number|یک رقم)/.test(sentences[1]), `no-number sentence: ${sentences[1]}`);
      assert(/(one letter|یک حرف)/.test(sentences[2]), `no-letter sentence: ${sentences[2]}`);
      assert(/(at most 20 characters|حداکثر ۲۰ نویسه)/.test(sentences[3]), `too-long sentence: ${sentences[3]}`);
      await showPanel(page, "A04");
      await capture(page, "A04-policy-refusals");
      const survived = await new Jar(baseUrl).login(EMAIL, ORIGINAL);
      assert(survived.status === 200, `the refusals changed the credential: login now answers ${survived.status}`);
      return { refusals, original_still_authenticates: true };
    });

    await scenario("A05", "Help step 6 - a mismatched verification names itself without a request leaving the page", async () => {
      const before = passwordLedger.length;
      const answer = await submit(page, { current: ORIGINAL, next: "Valid-2026-key", confirm: "Valid-2026-keys" }, { expectRequest: false });
      const expected = await declaredSentence(page, "msg.PASSWORD_CONFIRM_MISMATCH");
      note("mismatch answer", { state: answer.state, text: answer.text });
      assert(answer.state === "error", `state reads "${answer.state}"`);
      assert(answer.text === expected, `shows "${answer.text}" instead of "${expected}"`);
      assert(passwordLedger.length === before, `the mismatch sent ${passwordLedger.length - before} extra request(s)`);
      assert(answer.requests.length === 0, `the mismatch produced ${JSON.stringify(answer.requests)}`);
      const posts = passwordLedger.filter((entry) => entry.method === "POST");
      assert(posts.every((entry) => entry.status === 400), "a POST answered success while the entries disagreed");
      await showPanel(page, "A05");
      await capture(page, "A05-verify-mismatch");
      return { sentence: answer.text, requests_sent: 0, posts_so_far: posts.length };
    });

    await scenario("A06", "the current password is verified case-sensitively, as printed page 84 states", async () => {
      const answer = await submit(page, { current: ORIGINAL.toUpperCase(), next: "Valid-2026-key", confirm: "Valid-2026-key" });
      const expected = await declaredSentence(page, "msg.CURRENT_PASSWORD_INVALID");
      note("wrong-case answer", { state: answer.state, status: answer.post?.status });
      assert(answer.post?.status === 403, `HTTP ${answer.post?.status}, not the 403 a bad credential gets`);
      assert(answer.text === expected, `shows "${answer.text}" instead of "${expected}"`);
      const survived = await new Jar(baseUrl).login(EMAIL, ORIGINAL);
      assert(survived.status === 200, `an upper-cased attempt altered the credential: ${survived.status}`);
      return { status: answer.post.status, sentence: expected };
    });

    // A second, independent session, minted with the credential that is about to be
    // replaced. Help's own note is that a change signs the account's other sessions out,
    // and the only honest way to see that is a token that predates the change.
    preChangeJar = new Jar(baseUrl);
    await scenario("A07", "a second real session signed in with the original credential is alive before the change", async () => {
      const login = await preChangeJar.login(EMAIL, ORIGINAL);
      assert(login.status === 200, `the original credential no longer signs in: ${login.status}`);
      assert(login.payload?.user_id, "the login answer carries no user id");
      const read = await preChangeJar.call("GET", "/api/account/password");
      assert(read.status === 200, `the pre-change session cannot read its own rule: ${read.status}`);
      note("pre-change session", preChangeJar.calls);
      return { pre_change_session: preChangeJar.calls.map((call) => `${call.method} ${call.path} -> ${call.status}`) };
    });

    await scenario("A08", "Help steps 4-7 - the change goes through, the panel says so, and the entries clear", async () => {
      const answer = await submit(page, { current: ORIGINAL, next: ROTATED, confirm: ROTATED });
      const state = await panelState(page);
      note("change answer", { state: answer.state, status: answer.post?.status });
      assert(answer.requests.length === 1 && answer.post?.status === 200, `HTTP ${answer.post?.status ?? "no request"}`);
      assert(answer.state === "ok", `the panel reports state "${answer.state}"`);
      const expected = declaredInCopy(state.copy, "text.changed");
      assert(answer.text === expected, `shows "${answer.text}" instead of "${expected}"`);
      assert(state.inputs.every((input) => input.length === 0), "the panel kept a typed password after the change");
      await showPanel(page, "A08");
      await capture(page, "A08-password-changed");
      return { status: 200, sentence: answer.text, entries_cleared: true };
    });

    await scenario("A09", "the old credential is dead and the new one works on the product's own login route", async () => {
      const oldLogin = await new Jar(baseUrl).login(EMAIL, ORIGINAL);
      note("old credential", oldLogin.status);
      assert(oldLogin.status === 401, `the old credential still signs in (HTTP ${oldLogin.status})`);
      assert(oldLogin.payload?.code === "AUTHENTICATION_FAILED", `the refusal names ${oldLogin.payload?.code}`);
      const newLogin = await new Jar(baseUrl).login(EMAIL, ROTATED);
      assert(newLogin.status === 200, `the new credential does not sign in (HTTP ${newLogin.status})`);
      const nearMiss = await new Jar(baseUrl).login(EMAIL, ROTATED.toLowerCase());
      assert(nearMiss.status === 401, `a case-flipped credential signed in (HTTP ${nearMiss.status})`);
      return {
        old: { status: oldLogin.status, code: oldLogin.payload?.code },
        new_status: newLogin.status,
        case_flipped_status: nearMiss.status,
      };
    });

    await scenario("A10", "the session minted before the change is signed out while the browser keeps working", async () => {
      const stale = await preChangeJar.call("GET", "/api/account/password");
      note("pre-change token", stale.status);
      assert(stale.status === 401, `the pre-change session still answers ${stale.status}`);
      assert(stale.payload?.code === "SESSION_REQUIRED", `it answers ${stale.payload?.code}, not SESSION_REQUIRED`);
      await page.cdp.send("Page.navigate", { url: `${baseUrl}/app?project=${encodeURIComponent(PROJECT)}&view=live` });
      await waitValue(page, `location.pathname === "/app" && Boolean(document.querySelector(".cp-workspace"))`, "workspace after the change", 30000);
      const rails = await pageEval(page, RAIL_PROBE);
      note("rails painted in the A10 frame", rails);
      await capture(page, "A10-workspace-after-rotation");
      return {
        pre_change_token: { status: stale.status, code: stale.payload?.code },
        browser_session_survives_reload: true,
        rails_in_frame: {
          rail_buttons: rails.rail_buttons,
          painted_in_viewport: rails.painted_in_viewport,
          administrator_painted: rails.administrator_painted,
          retired_row_in_dom: rails.retired_row_in_dom,
        },
      };
    });

    await scenario("A11", "the new credential cannot be submitted as its own change", async () => {
      await waitValue(page, `Boolean(document.querySelector('[data-desktop-menu="edit"]'))`, "shell after the reload", 20000);
      await openPreferences(page, "edit");
      await revealFields(page);
      const answer = await submit(page, { current: ROTATED, next: ROTATED, confirm: ROTATED });
      const expected = await declaredSentence(page, "msg.PASSWORD_UNCHANGED");
      note("unchanged answer", { state: answer.state, status: answer.post?.status });
      assert(answer.post?.status === 400, `HTTP ${answer.post?.status}`);
      assert(answer.text === expected, `shows "${answer.text}" instead of "${expected}"`);
      await showPanel(page, "A11");
      await capture(page, "A11-unchanged-refused");
      await closePreferences(page);
      return { status: answer.post.status, sentence: expected };
    });

    await scenario("A11b", "the server judges the verification entry too, so the browser gate is not the only defence", async () => {
      const jar = new Jar(baseUrl);
      const login = await jar.login(EMAIL, ROTATED);
      assert(login.status === 200, "a clean session could not be opened with the new credential");
      const mismatch = await jar.call("POST", "/api/account/password", {
        current_password: ROTATED,
        new_password: "Other-2026-key",
        password_confirm: "Another-2026-key",
      });
      assert(mismatch.status === 400, `HTTP ${mismatch.status}`);
      assert(mismatch.payload?.code === "PASSWORD_CONFIRM_MISMATCH", `the server answers ${mismatch.payload?.code}`);
      const survived = await new Jar(baseUrl).login(EMAIL, ROTATED);
      assert(survived.status === 200, "the refused change altered the credential");
      return {
        server_mismatch: { status: mismatch.status, code: mismatch.payload?.code },
        new_credential_still_works: true,
      };
    });

    await scenario("NC1", "negative control - with the tab removed the probe reports it absent, so A02 is not vacuous", async () => {
      const withTab = await panelState(page);
      assert(withTab.present && withTab.tabs.includes("password"), "the probe cannot see the tab it claims to have found");
      await openPreferences(page, "edit");
      const removed = await pageEval(page, `(() => {
        const tab = document.querySelector(${JSON.stringify(DIALOG)} + ' [data-preference-tab="password"]');
        if (!tab) return false;
        // Remembered so the control can be undone where it was made: closing and reopening a
        // dialog does not re-render it, so a removed tab stays removed and the run would go on
        // reporting an absence it planted itself.
        window.__nc1 = { tab, parent: tab.parentNode, next: tab.nextSibling };
        tab.remove();
        return true;
      })()`);
      assert(removed, "the control found no tab to remove, which would make it meaningless");
      const after = await panelState(page);
      note("planted absence", { present: after.present, tabs: after.tabs, inputs: after.inputs.length });
      assert(after.present, "the dialog itself vanished, which would make the control meaningless");
      assert(!after.tabs.includes("password"), "the probe still found a password tab after it was removed");
      assert(after.inputs.length === 0 && after.hidden === null, "the panel probe answered from a node that is no longer there");
      await closePreferences(page);
      const undone = await pageEval(page, `(() => {
        const planted = window.__nc1;
        if (!planted) return "not planted";
        // A render during the control already rebuilt the dialog with its tab in place; putting
        // the node back into a detached parent would be the wrong repair, so it is undone only
        // while the parent it came from is still the live one.
        if (planted.parent.isConnected) planted.parent.insertBefore(planted.tab, planted.next);
        return planted.parent.isConnected ? "reinserted" : "rebuilt by a render";
      })()`);
      // The same read that reported the planted absence has to report the tab again, which is
      // what turns A02's presence claim into a measurement rather than a constant.
      await waitValue(page, `(() => {
        const tabs = [...document.querySelectorAll(${JSON.stringify(DIALOG)} + ' [data-preference-tab]')].map((node) => node.dataset.preferenceTab);
        return tabs.includes("password");
      })()`, "tab back after the control", 10000);
      const restored = await panelState(page);
      assert(restored.tabs.includes("password"), `the tab did not come back after the control (${undone})`);
      await closePreferences(page);
      return { planted_absence_reported: true, restored_after_control: true, undo: undone };
    });

    assert(exceptions.length === 0, `the page threw ${exceptions.length} exception(s): ${exceptions[0] ?? ""}`);
    assert(consoleErrors.length === 0, `the page logged ${consoleErrors.length} console error(s): ${consoleErrors[0] ?? ""}`);
    assert(apiFailures.length === 0, `API 5xx during the run: ${apiFailures.map((entry) => `${entry.status} ${entry.url}`).join(", ")}`);
  } catch (error) {
    fatal = String(error && error.stack ? error.stack : error);
  } finally {
    try { server.child.kill(); } catch { /* already gone */ }
    if (chrome) {
      try { await chrome.stop(); } catch { /* already gone */ }
    }
    // Isolation, measured: the shared schema must hold the same identity rows it held
    // before the first request, and everything this run wrote must disappear with its own
    // schema.
    try {
      isolationAfter = schemaProbe("fingerprint");
      isolationDropped = schemaProbe("drop");
    } catch (error) {
      fatal = fatal ?? `ISOLATION_PROBE_FAILED: ${error}`;
      isolationAfter = { error: String(error) };
    }
  }

  const failed = scenarios.filter((entry) => entry.status === "fail").length;
  const sharedBefore = beforeRun?.public ?? null;
  const sharedAfter = isolationAfter?.public ?? null;
  const sharedUntouched = Boolean(
    sharedBefore && sharedAfter &&
    JSON.stringify(sharedBefore) === JSON.stringify(sharedAfter),
  );
  const wroteInsideProbe = Number(isolationAfter?.probe?.rows?.identity_users ?? 0) > 0;
  const report = {
    unit: "AUTH-001",
    title: "Edit > User Preferences > Password tab (self-service credential rotation)",
    runAt: new Date().toISOString(),
    evidenceDate,
    head,
    testedCodeSha,
    server: "apps/web/e2e/production-login-server.py (ProductionRuntime over PostgreSQL)",
    origin: baseUrl,
    probeSchema,
    help: HELP,
    bundles: {
      bundleFingerprint,
      count: servedBundles.length,
      served: servedBundles,
      carries,
    },
    scenarios,
    counts: { total: scenarios.length, passed: scenarios.length - failed, failed },
    passwordLedger,
    console: { exceptions: exceptions.length, errors: consoleErrors.length, api5xx: apiFailures.length },
    isolation: {
      shared_schema_before: sharedBefore,
      shared_schema_after: sharedAfter,
      shared_schema_untouched: sharedUntouched,
      rows_written_inside_probe_schema: isolationAfter?.probe?.rows ?? null,
      writes_reached_the_probe_schema: wroteInsideProbe,
      after_drop: isolationDropped,
    },
    screenshots,
    fatal,
  };
  const json = `${JSON.stringify(report, null, 2)}\n`;
  writeFileSync(join(outDir, "account-password-v26.json"), json);
  writeFileSync(join(evidenceDir, "account-password-v26.json"), json);
  writeFileSync(join(evidenceDir, "account-password-v26.txt"), [
    ...scenarios.map((entry) => `${entry.status.toUpperCase().padEnd(4)} ${entry.id}. ${entry.name}`),
    "",
    fatal ? `FATAL ${fatal}` : "no fatal error",
    `shared schema untouched: ${sharedUntouched}`,
    `writes inside ${probeSchema}: ${JSON.stringify(report.isolation.rows_written_inside_probe_schema)}`,
    `bundle fingerprint: ${report.bundles.bundleFingerprint}`,
    `head: ${head} (tested code ${testedCodeSha})`,
  ].join("\n"));

  log(`\n${scenarios.length - failed}/${scenarios.length} scenarios passed`);
  log(`evidence: ${evidenceDir}`);
  if (fatal) log(`FATAL: ${fatal}`);
  if (!sharedUntouched) log(`ISOLATION: the shared schema's identity rows moved during the run: ${JSON.stringify({ sharedBefore, sharedAfter })}`);
  if (!wroteInsideProbe) log(`ISOLATION: no rows were written inside ${probeSchema}`);
  if (failed || fatal || !sharedUntouched || !wroteInsideProbe) process.exitCode = 1;
}

await main();
