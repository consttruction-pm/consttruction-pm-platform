#!/usr/bin/env node
/**
 * CB-39 layer 1 — functional witness for Tools > Monitor Thresholds, run in a real browser against
 * the real preview server.
 *
 * Help v26 engineering-v26 gives this command a dialog box of its own at pages.txt:33364-33375
 * (printed p.103 of 187, footer at :33380): "Use the Monitor Thresholds dialog box to monitor all of
 * the open project's thresholds at once", then the five controls this file reads off the DOM - "Use
 * original threshold monitor windows", "Use new threshold monitor window", "From Date", "To Date" and
 * "Monitor: Monitors all thresholds according to the options you specify." The procedure "To monitor
 * all thresholds at once" is pages.txt:16862-16880 (printed pp.46-47 of 61, footers at :16872 and
 * :16927); step 3 is "Click Monitor." Every coordinate above was resolved against the corpus by the
 * unit's citation resolver, and the label strings below are matched verbatim by the unit's
 * label-parity gate, so this file and the shipped markup cannot drift apart silently.
 *
 * What is witnessed, in order:
 *   1-3  the window opens from its own command onto a register read of its own, paints Help's five
 *        controls, and defaults to Help's first choice with the date pair empty and disabled;
 *   4    an empty register is reported as "nothing monitored" rather than as a pass;
 *   5    three fixtures (two active, one inactive) reach the dialog through Reload only;
 *   6    clicking the new-window radio enables the pair where it is clicked - Help's page makes the
 *        dates belong to that choice, so a pair that waits for a button press is a dead control;
 *   7-8  a missing or reversed window is refused before any write leaves the page, and the register
 *        is byte-for-byte unchanged afterwards;
 *   9    a valid window posts one monitor per active threshold (counted from the CDP request stream,
 *        not from the readout), writes one run each, names the disabled row as refused rather than
 *        showing it, and echoes the window it was given;
 *   10   the original choice monitors again with no window claimed in the readout;
 *   11   the draft is the dialog's own state: it survives close/reopen, and switching back to the
 *        original windows clears what that choice cannot own;
 *   12   a row created outside the window appears only after Reload, and is never reported as
 *        monitored by a batch that did not run it;
 *   13   a failed read leaves nothing countable on screen and disables Monitor, while the outcome of
 *        a batch that really ran stays on screen;
 *   14   the same flow under Persian;
 *   15   the fixtures are removed and the census of writes is reported.
 *
 * Two ceilings are asserted rather than commented, because the register row quotes them for PARTIAL:
 *   window-not-carried — the shipped monitor endpoint takes no date arguments
 *   (src/construction_pm/http/project_lifecycle_routes.py:6183 -> threshold_application.py:230), so
 *   the POST bodies carry none (scenario 9 asserts the body is empty, not merely date-free) and the
 *   readout says the dates describe this batch. Lifting it is layers 2 and 3 of cb39-plan.md, which
 *   are backend work outside line 5's declared scope.
 *   disabled-threshold-refused — threshold_application.py:246-247 raises THRESHOLD_INACTIVE for any
 *   threshold that is not active, so the client keeps disabled rows out of the write set and counts
 *   them. DOCUMENTED DIVERGENCE from Help's "all thresholds", recorded at
 *   src/workspace-monitor-thresholds.ts splitMonitorTargets; scenario 9 proves the count, the absent
 *   POST and the absent run for the inactive row.
 *
 * Prerequisites, both measured before this file can be trusted: `npm run build` in apps/web
 * (startManagedRuntime serves apps/dist, and a stale bundle shows as scenario 1 failing with an
 * explicit message, never as a silent pass) and a free-RAM window, since this harness runs a browser
 * plus a server. It is deliberately not run while CB-37's single RAM gate is armed.
 *
 * Usage:
 *   CUBI_TESTED_CODE_SHA=<sha> CUBI_EVIDENCE_DATE=cb39 node e2e/monitor-thresholds-v26.mjs
 *   (set CUBI_PREVIEW_URL to attach to an already-running preview instead)
 */
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import {
  Page,
  artifactsDir,
  gitHead,
  launchChrome,
  pinWorkspaceLanguage,
  startManagedRuntime,
  waitForHttp,
} from "./preview-e2e.mjs";

const PROJECT = "preview-rps-01";
const DIALOG = "monitor-thresholds";
const COMMAND = "dialog.monitor-thresholds";
const repoRoot = join(import.meta.dirname, "..", "..", "..");
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const evidenceDate = process.env.CUBI_EVIDENCE_DATE || "cb39";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "monitor-thresholds-v26");
const evidenceDir = join(repoRoot, "docs", "workspace", "evidence", `monitor-thresholds-v26-${evidenceDate}`);
mkdirSync(outDir, { recursive: true });
mkdirSync(evidenceDir, { recursive: true });

// Field names and window choices are written out rather than imported from
// ../src/workspace-monitor-thresholds.ts, because this file runs under plain `node` and no harness
// in this directory imports TypeScript. The mirror is not left unguarded: the shipped markup's own
// names are read back off the DOM in typeDate() and asserted against these literals, and
// workspace-dialog-open-state.test.ts asserts the same literals against the module's exports, so a
// rename goes red in the static suite and an unsynchronised dialog goes red here.
const FIELDS = {
  windowChoice: "monitorThresholdWindow",
  fromDate: "monitorThresholdFromDate",
  toDate: "monitorThresholdToDate",
};
const CHOICES = ["original", "new"];
const HELP_LABELS = {
  original: "Use original threshold monitor windows",
  new: "Use new threshold monitor window",
  from: "From Date",
  to: "To Date",
  monitor: "Monitor",
};

const stamp = new Date().toISOString().replace(/[-:TZ.]/g, "").slice(0, 14);
const fixture = (suffix, overrides) => ({
  threshold_id: `E2E-MT-${stamp}-${suffix}`,
  name: `E2E monitor ${suffix.toLowerCase()}`,
  monitoring_subject: "cost",
  parameter: "expense_actual_total",
  currency: "USD",
  lower_threshold: "0",
  upper_threshold: "100",
  warning_level: "10",
  issue_level: "50",
  responsible_manager: "preview-planner",
  status: "active",
  ...overrides,
});
// Two active rows and one inactive: the inactive row is what the second ceiling is measured on, and
// a non-monetary parameter exercises the currency branch of the record the readout names.
const FIXTURES = [
  fixture("A", {}),
  fixture("B", {
    monitoring_subject: "schedule",
    parameter: "open_issue_count",
    currency: null,
    upper_threshold: "10",
    warning_level: "2",
    issue_level: "5",
  }),
  fixture("OFF", {
    monitoring_subject: "quality",
    parameter: "open_issue_count",
    currency: null,
    upper_threshold: "4",
    warning_level: "1",
    issue_level: "3",
    status: "inactive",
  }),
];
// Created after the dialog has landed a read, so scenario 12 can tell a stale listing from a refresh.
const LATE = fixture("C", {
  monitoring_subject: "safety",
  parameter: "open_issue_count",
  currency: null,
  upper_threshold: "8",
  warning_level: "2",
  issue_level: "6",
});

const exceptions = [];
const consoleErrors = [];
const apiFailures = [];
const apiWrites = [];
const scenarios = [];
const screenshots = [];
const screenshotDigests = {};
let appsWebStatusAtCapture = [];

const log = (message) => process.stdout.write(`${message}\n`);
function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION_FAILED: ${message}`);
}
function record(id, name, status, details = {}) {
  scenarios.push({ ...details, id, name, status, at: new Date().toISOString() });
  log(`  ${status.toUpperCase()} ${id}. ${name}`);
}
/** Fail fast: a red scenario stops the run so its cause is not buried under cascades. */
async function scenario(id, name, body) {
  log(`[${id}] ${name}`);
  try {
    const details = await body();
    record(id, name, "pass", details ?? {});
  } catch (error) {
    record(id, name, "fail", { error: error instanceof Error ? error.message : String(error) });
    throw error;
  }
}
function appsWebWorktreeStatus() {
  return execFileSync("git", ["status", "--porcelain", "--", "apps/web"], { cwd: repoRoot })
    .toString()
    .split(/\r?\n/)
    .filter(Boolean);
}
const selector = () => `dialog[data-desktop-dialog="${DIALOG}"]`;
const thresholdPath = (id, action) =>
  `/api/projects/${encodeURIComponent(PROJECT)}/thresholds${id ? `/${encodeURIComponent(id)}` : ""}${action ? `/${action}` : ""}`;

/** Runs in the page so the request carries the preview session, like every sibling harness. */
async function api(page, method, path, body) {
  return page.evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(path)}, {
      method: ${JSON.stringify(method)},
      headers: { "Content-Type": "application/json", "Idempotency-Key": "e2e-mt-" + Math.random().toString(36).slice(2) },
      ${body === undefined ? "" : `body: JSON.stringify(${JSON.stringify(body)}),`}
    });
    const text = await response.text();
    let parsed = null;
    try { parsed = JSON.parse(text); } catch { parsed = text.slice(0, 200); }
    return { status: response.status, body: parsed };
  })()`, { awaitPromise: true });
}

/** The store's own register, read straight from the contract the dialog's read uses. */
async function serverRegister(page) {
  const result = await api(page, "GET", thresholdPath());
  assert(result.status === 200 && Array.isArray(result.body?.thresholds),
    `register read -> ${JSON.stringify(result).slice(0, 200)}`);
  return result.body.thresholds;
}
async function serverRuns(page, thresholdId) {
  const result = await api(page, "GET", thresholdPath(thresholdId, "runs"));
  assert(result.status === 200 && Array.isArray(result.body?.runs),
    `runs read for ${thresholdId} -> ${JSON.stringify(result).slice(0, 200)}`);
  return result.body.runs.length;
}
async function runCensus(page, rows) {
  const census = {};
  for (const row of rows) census[row.threshold_id] = await serverRuns(page, row.threshold_id);
  return census;
}

/** Every monitor POST the page has issued, with the body it carried. */
const monitorPosts = () => apiWrites.filter((entry) => /\/thresholds\/[^/]+\/monitor$/.test(entry.url));

/**
 * Everything this witness asserts is read off the painted dialog: Help's control names, the enable
 * state of the pair, the buttons and each readout marker the markup renders. Nothing is recomputed
 * in Node from the API alone - the API is only ever the second opinion.
 */
async function probe(page) {
  return page.evaluate(`(() => {
    const text = (node) => (node && (node.textContent || "").replace(/\\s+/g, " ").trim()) || null;
    const dialog = document.querySelector(${JSON.stringify(selector())});
    // Run 1 read every inDialog marker as null because the selector was concatenated without a combinator, which
    // asks one element to carry both the dialog attribute and the marker. Scenario 1's "the source line is not a
    // register count: null" was this line, not the product: a dialog with a loaded register does paint
    // "<n> active and <m> disabled thresholds in the open project." (workspace-dialogs.ts:3055-3061).
    const inDialog = (suffix) => document.querySelector(${JSON.stringify(selector())} + " " + suffix);
    const choiceLabels = [...document.querySelectorAll(${JSON.stringify(`${selector()} [data-mt-choice]`)})].map((label) => {
      const input = label.querySelector("input[type=radio]");
      return {
        value: input ? input.value : null,
        label: text(label.querySelector("span")),
        checked: input ? input.checked === true : false,
        disabled: input ? input.disabled === true : null,
      };
    });
    const dates = ["from", "to"].map((marker) => {
      const label = inDialog("[data-mt-" + marker + "]");
      const input = label ? label.querySelector("input") : null;
      return {
        marker,
        name: input ? input.name : null,
        label: text(label ? label.querySelector("span") : null),
        value: input ? input.value : null,
        disabled: input ? input.disabled === true : null,
      };
    });
    const buttons = [...document.querySelectorAll(${JSON.stringify(`${selector()} button[name="monitorThresholdsAction"]`)})].map((button) => ({
      value: button.value,
      label: text(button),
      disabled: button.disabled === true,
    }));
    return {
      open: Boolean(dialog && dialog.open),
      busyNotes: document.querySelectorAll(${JSON.stringify(`${selector()} [data-mt-busy], ${selector()} [data-mt-progress]`)}).length,
      choiceLabels,
      dates,
      buttons,
      source: text(inDialog("[data-mt-source]")),
      error: text(inDialog("[data-mt-error]")),
      hasResult: Boolean(inDialog("[data-mt-result]")),
      tally: text(inDialog("[data-mt-tally]")),
      windowNote: text(inDialog("[data-mt-window]")),
      ceiling: text(inDialog("[data-mt-window-ceiling]")),
      levels: text(inDialog("[data-mt-levels]")),
      outcomeRows: [...document.querySelectorAll(${JSON.stringify(`${selector()} [data-mt-outcome]`)})].map((row) => ({
        thresholdId: row.dataset.mtOutcome,
        cells: [...row.querySelectorAll("td")].map((cell) => text(cell)),
      })),
      outcomeEmpty: text(inDialog("[data-mt-outcome-empty]")),
      commandBound: [...document.querySelectorAll("[data-desktop-command]")].some((el) => el.dataset.desktopCommand === ${JSON.stringify(COMMAND)}),
    };
  })()`);
}

/**
 * A press is not finished when the click lands. The shell closes the dialog on submit and main.ts
 * reopens the freshly rendered one, so "settled" means open again with no busy marker and the
 * family's own condition met. The predicate runs in Node over the probe, so a slow read is waited
 * out instead of being asserted against a half-painted dialog.
 *
 * Run 3 added the loaded half of that contract. The renderer paints neither `data-mt-busy` nor
 * `data-mt-progress` while the *first* register read is in flight - it only swaps the caption to
 * "Loading the project's thresholds…" (workspace-dialogs.ts:3044, :3055-3061, :3102-3104) - so
 * `busyNotes === 0` was already true on the very first probe and settle() returned a dialog that had
 * not read anything yet. Waiting for the count, or for the error that replaces it, is what makes
 * scenario 1's claim ("opens onto a register read of its own") a measurement: a read that never lands
 * now reports SETTLE_TIMEOUT with the last paint, instead of a false "not a register count".
 */
const landed = (painted) => painted.error !== null || paintedCounts(painted.source) !== null;

async function settle(page, check = () => true, timeoutMs = 25000) {
  const deadline = Date.now() + timeoutMs;
  let last = null;
  while (Date.now() < deadline) {
    last = await probe(page);
    if (last.open && last.busyNotes === 0 && landed(last) && check(last)) return last;
    await sleep(120);
  }
  throw new Error(`SETTLE_TIMEOUT: ${JSON.stringify(last).slice(0, 600)}`);
}

/** Opens the window the way a click on its Tools entry does. */
async function openWindow(page) {
  const route = await page.evaluate(`(() => {
    const visible = (el) => el && el.getClientRects().length > 0;
    const bound = [...document.querySelectorAll("[data-desktop-command]")].filter((el) => el.dataset.desktopCommand === ${JSON.stringify(COMMAND)});
    const rail = bound.find((el) => el.matches("[data-tool-rail-button]") && visible(el));
    const shown = bound.find((el) => visible(el));
    const target = rail ?? shown ?? bound[0];
    if (!target) return "no element bound to the command";
    if (target.hasAttribute("disabled") || target.getAttribute("aria-disabled") === "true") return "bound element is disabled";
    target.click();
    return rail ? "rail" : shown ? "visible menu item" : "menu item";
  })()`);
  assert(!route.startsWith("no ") && !route.startsWith("bound"),
    `${COMMAND}: ${route} — a stale apps/dist bundle shows exactly this face; run npm run build in apps/web`);
  await page.waitForSelector(`${selector()}[open]`, "monitor-thresholds dialog open", 15000);
  return route;
}

async function closeWindow(page) {
  await page.evaluate(`(() => { document.querySelector(${JSON.stringify(selector())})?.close(); return true; })()`);
  await sleep(160);
}

/** A real mouse press, so the submit event carries its submitter the way a user's click does. */
async function press(page, action, check = () => true) {
  const before = monitorPosts().length;
  const button = `${selector()} button[name="monitorThresholdsAction"][value="${action}"]`;
  const live = await page.evaluate(`(() => {
    const b = document.querySelector(${JSON.stringify(button)});
    if (!b) return "missing";
    if (b.disabled) return "disabled";
    return "live";
  })()`);
  assert(live === "live", `the ${action} button is ${live}`);
  await page.realClick(button);
  const state = await settle(page, check);
  return { state, posts: monitorPosts().length - before };
}

/** Clicks the radio itself, which is what fires the change event the enable-state sync listens for. */
async function pickChoice(page, value) {
  assert(CHOICES.includes(value), `not one of Help's two window choices: ${value}`);
  const input = `${selector()} [data-mt-choice="${value}"] input[type=radio]`;
  const clicked = await page.evaluate(`(() => {
    const el = document.querySelector(${JSON.stringify(input)});
    if (!el) return "missing";
    if (el.disabled) return "disabled";
    el.click();
    return el.checked === true ? "checked" : "unchecked";
  })()`);
  assert(clicked === "checked", `choosing ${JSON.stringify(value)} left the radio ${clicked}`);
  await sleep(180);
}

async function typeDate(page, marker, value) {
  const expectedName = marker === "from" ? FIELDS.fromDate : FIELDS.toDate;
  const typed = await page.evaluate(`(() => {
    const input = document.querySelector(${JSON.stringify(`${selector()} [data-mt-${marker}] input`)});
    if (!input) return "missing";
    if (input.disabled) return "disabled";
    // The name comes off the DOM rather than out of thin air, so a renamed input cannot fold to nothing.
    const name = input.name;
    input.focus();
    input.value = ${JSON.stringify(value)};
    input.dispatchEvent(new Event("input", { bubbles: true }));
    input.dispatchEvent(new Event("change", { bubbles: true }));
    return [name, input.value].join("=");
  })()`);
  assert(typed === `${expectedName}=${value}`, `typing ${marker} produced ${typed}`);
  await sleep(150);
}

async function capture(page, name) {
  // Two different states must not yield one byte-identical frame: Page.captureScreenshot can hand
  // back a composited frame older than the DOM, so wait for committed animation frames, then record
  // a digest so a duplicated frame is visible in the artefact instead of passing as visual evidence.
  await Promise.race([
    page.evaluate("new Promise((resolve) => { let left = 3; const tick = () => { if (--left <= 0) return resolve(\"frames\"); requestAnimationFrame(tick); }; requestAnimationFrame(tick); })", { awaitPromise: true }),
    sleep(1500),
  ]);
  const file = `monitor-thresholds-v26/${name}.png`;
  await page.screenshot(file);
  const written = join(artifactsDir, file);
  const digest = createHash("sha256").update(readFileSync(written)).digest("hex").slice(0, 16);
  copyFileSync(written, join(evidenceDir, `${name}.png`));
  screenshots.push({ name, file: written, digest });
  screenshotDigests[name] = digest;
}

/**
 * "N active and M disabled thresholds in the open project." as painted - in both locales the renderer
 * offers (workspace-dialogs.ts:3055-3061), because scenario 14 settles the dialog under Persian and a
 * reader that only knows the English caption would report an unlanded read there. The digits are ASCII
 * in both: the caption interpolates JS numbers, and `esc()` does not rewrite them.
 */
const COUNT_PATTERNS = [/(\d+) active and (\d+) disabled/, /(\d+) آستانهٔ فعال و (\d+) غیرفعال/];
function paintedCounts(source) {
  for (const pattern of COUNT_PATTERNS) {
    const match = pattern.exec(source ?? "");
    if (match) return { active: Number(match[1]), disabled: Number(match[2]) };
  }
  return null;
}

async function main() {
  let runtime = null;
  if (!baseUrl) {
    runtime = await startManagedRuntime();
    baseUrl = runtime.baseUrl;
  }
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health)}`);
  appsWebStatusAtCapture = appsWebWorktreeStatus();

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url: url.replace(baseUrl, "") });
  });
  page.cdp.on("Network.requestWillBeSent", (params) => {
    const method = params.request?.method ?? "";
    if (!["POST", "PUT", "PATCH", "DELETE"].includes(method)) return;
    apiWrites.push({ method, url: (params.request.url ?? "").replace(baseUrl, ""), postData: params.request.postData ?? null });
  });

  const report = {
    contract: "cubi-monitor-thresholds-v26.v1",
    baseUrl,
    gitHead: gitHead(),
    testedCodeSha,
    capturedAt: new Date().toISOString(),
    help: {
      dialogBox: "docs/reference/help/engineering-v26/pages.txt:33364-33375 (printed p.103 of 187)",
      procedure: "docs/reference/help/engineering-v26/pages.txt:16862-16880 (printed pp.46-47 of 61)",
      disabledNote: "docs/reference/help/engineering-v26/pages.txt:16889-16890",
    },
    ceilings: [
      { id: "window-not-carried", reason: "the monitor contract takes no date arguments, so the dates describe this batch rather than a server-side range" },
      { id: "disabled-threshold-refused", reason: "threshold_application.py:246-247 raises THRESHOLD_INACTIVE, so disabled rows are counted and not posted - DOCUMENTED DIVERGENCE from Help's \"all thresholds\"" },
    ],
    fixtures: [...FIXTURES, LATE].map((row) => ({ id: row.threshold_id, status: row.status })),
  };
  function writeReport() {
    report.scenarios = scenarios;
    report.screenshots = screenshots;
    report.screenshotDigests = screenshotDigests;
    report.duplicateFrames = screenshots.length - new Set(Object.values(screenshotDigests)).size;
    report.exceptions = exceptions;
    report.consoleErrors = consoleErrors;
    report.apiFailures = apiFailures;
    report.monitorPosts = monitorPosts().map((entry) => ({ url: entry.url, postData: entry.postData }));
    report.appsWebStatusAtCapture = appsWebStatusAtCapture;
    report.passed = scenarios.filter((entry) => entry.status === "pass").length;
    report.failed = scenarios.filter((entry) => entry.status === "fail").length;
    const json = JSON.stringify(report, null, 2);
    writeFileSync(join(outDir, "monitor-thresholds-v26.json"), json);
    writeFileSync(join(evidenceDir, "monitor-thresholds-v26.json"), json);
  }

  // Carried between scenarios so a later readout is compared against the value it is supposed to
  // have kept, instead of against a literal that could go stale with the locale.
  let settled = null;
  let emptyTally = null;

  try {
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
    const hasPersonas = await page.evaluate('Boolean(document.querySelector(".persona"))');
    if (!hasPersonas) {
      await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
      await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
    }
    const adminClicked = await page.evaluate(`(() => {
      const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Project administrator"));
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(adminClicked, "Project administrator login button is missing");
    await page.waitForSelector(`[data-project-id="${PROJECT}"]`, "project selection");
    await page.click(`[data-project-id="${PROJECT}"]`);
    await page.waitForSelector("#cp-activity-grid tbody tr[data-activity-id]", "activity rows");
    await pinWorkspaceLanguage(page, "en");

    await scenario("1", "the served bundle carries the command and the window opens onto a register read of its own", async () => {
      const route = await openWindow(page);
      settled = await settle(page);
      assert(settled.commandBound, "nothing in the served bundle is bound to dialog.monitor-thresholds — run npm run build in apps/web");
      assert(settled.error === null, `the first read reported ${JSON.stringify(settled.error)}`);
      assert(paintedCounts(settled.source), `the source line is not a register count: ${JSON.stringify(settled.source)}`);
      const monitor = settled.buttons.find((button) => button.value === "monitor");
      const reload = settled.buttons.find((button) => button.value === "reload");
      assert(monitor && !monitor.disabled, "Help's step 3 is unreachable: Monitor is not live once the read landed");
      assert(reload && !reload.disabled, "Reload is not live");
      await capture(page, "01-opened");
      return { route, source: settled.source, buttons: settled.buttons };
    });

    await scenario("2", "Help's five control names are painted, with exactly the two window choices", async () => {
      const byValue = Object.fromEntries(settled.choiceLabels.map((entry) => [entry.value, entry.label]));
      assert(settled.choiceLabels.length === 2, `Help offers two choices, the window paints ${settled.choiceLabels.length}`);
      assert(byValue.original === HELP_LABELS.original, `the original choice reads ${JSON.stringify(byValue.original)}`);
      assert(byValue.new === HELP_LABELS.new, `the new choice reads ${JSON.stringify(byValue.new)}`);
      const labels = settled.dates.map((entry) => entry.label);
      assert(labels[0] === HELP_LABELS.from && labels[1] === HELP_LABELS.to, `the date labels are ${JSON.stringify(labels)}`);
      const monitor = settled.buttons.find((button) => button.value === "monitor");
      assert(monitor.label === HELP_LABELS.monitor, `the primary button reads ${JSON.stringify(monitor.label)}`);
      assert(settled.dates[0].name === FIELDS.fromDate && settled.dates[1].name === FIELDS.toDate,
        `the date inputs are named ${JSON.stringify(settled.dates.map((entry) => entry.name))}`);
      assert(settled.choiceLabels.every((entry) => CHOICES.includes(entry.value)),
        `the radios carry ${JSON.stringify(settled.choiceLabels.map((entry) => entry.value))}`);
      return { choices: settled.choiceLabels, dates: settled.dates, monitorLabel: monitor.label };
    });

    await scenario("3", "Help's first choice is the default, and its date pair is empty and disabled", async () => {
      const original = settled.choiceLabels.find((entry) => entry.value === "original");
      assert(original.checked, "the window opened on the other choice");
      assert(settled.dates.every((entry) => entry.disabled === true && entry.value === ""),
        `the unchosen pair is ${JSON.stringify(settled.dates)}`);
      assert(settled.hasResult === false, "a fresh window already shows a result block");
      assert(settled.ceiling === null, "the ceiling note is painted before anything was monitored");
      return { dates: settled.dates };
    });

    await scenario("4", "an empty register is reported as nothing monitored, not as a pass", async () => {
      const server = await serverRegister(page);
      assert(server.length === 0, `the preview project is not empty at boot (${server.length} rows), so this scenario's counts need re-deriving`);
      const postsBefore = monitorPosts().length;
      const batch = await press(page, "monitor");
      settled = batch.state;
      assert(batch.posts === 0, `${batch.posts} monitor POSTs left the page for an empty register`);
      assert(settled.hasResult, "an empty batch has to be reported rather than dropped");
      assert(/^0 monitored, 0 refused, 0 disabled and not monitored\.$/.test(settled.tally ?? ""),
        `the tally reads ${JSON.stringify(settled.tally)}`);
      assert(/Nothing was monitored/.test(settled.outcomeEmpty ?? ""), `the empty readout reads ${JSON.stringify(settled.outcomeEmpty)}`);
      assert(settled.windowNote === "Original threshold monitor windows.", `the window note is ${JSON.stringify(settled.windowNote)}`);
      assert(settled.ceiling !== null, "the ceiling note is missing on the batch that has no server-side range");
      emptyTally = settled.tally;
      await capture(page, "04-empty-register");
      return { tally: settled.tally, outcomeEmpty: settled.outcomeEmpty };
    });

    await scenario("5", "three fixtures reach the register, and Reload counts them the way the store does", async () => {
      const created = [];
      for (const row of FIXTURES) {
        const result = await api(page, "POST", thresholdPath(), row);
        created.push({ id: row.threshold_id, status: result.status });
        assert(result.status === 200, `create ${row.threshold_id} -> ${JSON.stringify(result).slice(0, 220)}`);
      }
      const server = await serverRegister(page);
      const active = server.filter((row) => row.status === "active").length;
      const inactive = server.filter((row) => row.status !== "active").length;
      assert(active === 2 && inactive === 1, `the store says ${active} active / ${inactive} inactive, expected 2 / 1`);
      settled = (await press(page, "reload")).state;
      const painted = paintedCounts(settled.source);
      assert(painted && painted.active === active && painted.disabled === inactive,
        `the dialog says ${JSON.stringify(painted)}, the store says ${active}/${inactive}`);
      assert(settled.tally === emptyTally, "a register reload restated an outcome the reload did not produce");
      await capture(page, "05-fixtures-loaded");
      return { created, active, inactive, source: settled.source };
    });

    await scenario("6", "clicking the new-window radio enables the pair where it is clicked, with no submit", async () => {
      await pickChoice(page, "new");
      const now = await probe(page);
      assert(now.dates.every((entry) => entry.disabled === false),
        `the pair stayed locked behind a button press: ${JSON.stringify(now.dates)}`);
      assert(now.dates.every((entry) => entry.value === ""), "enabling the pair invented a date");
      assert(now.tally === emptyTally, "a radio click restated the previous batch's readout");
      return { dates: now.dates };
    });

    await scenario("7", "a new window with no dates is refused before any write leaves the page", async () => {
      const postsBefore = monitorPosts().length;
      const batch = await press(page, "monitor");
      settled = batch.state;
      assert(settled.error === "MT_FROM_REQUIRED", `the refusal code is ${JSON.stringify(settled.error)}`);
      assert(batch.posts === 0, "a refused window still posted a monitor run");
      assert(settled.tally === emptyTally, `a refusal replaced the outcome of the batch that ran: ${JSON.stringify(settled.tally)}`);
      assert(settled.dates.every((entry) => entry.disabled === false), "the pair locked again after a refusal");
      await capture(page, "07-refused-missing-date");
      return { error: settled.error, posts: batch.posts };
    });

    await scenario("8", "a reversed window is refused and the register is untouched", async () => {
      const before = await runCensus(page, FIXTURES);
      const postsBefore = monitorPosts().length;
      await typeDate(page, "from", "2026-03-10");
      await typeDate(page, "to", "2026-03-02");
      const batch = await press(page, "monitor");
      settled = batch.state;
      assert(settled.error === "MT_WINDOW_ORDER", `the refusal code is ${JSON.stringify(settled.error)}`);
      assert(batch.posts === 0, "a reversed window still posted a monitor run");
      const after = await runCensus(page, FIXTURES);
      assert(JSON.stringify(after) === JSON.stringify(before), `runs moved on a refused batch: ${JSON.stringify({ before, after })}`);
      // The typed values survive so the operator fixes the pair instead of retyping it.
      assert(settled.dates[0].value === "2026-03-10" && settled.dates[1].value === "2026-03-02",
        `the refusal dropped what was typed: ${JSON.stringify(settled.dates)}`);
      await capture(page, "08-refused-reversed");
      return { error: settled.error, runsBefore: before };
    });

    await scenario("9", "a valid window posts one monitor per active threshold and names the disabled row", async () => {
      const server = await serverRegister(page);
      const activeIds = server.filter((row) => row.status === "active").map((row) => row.threshold_id);
      const inactiveIds = server.filter((row) => row.status !== "active").map((row) => row.threshold_id);
      const before = await runCensus(page, FIXTURES);
      const postsBefore = monitorPosts().length;
      await typeDate(page, "from", "2026-03-02");
      await typeDate(page, "to", "2026-03-10");
      const batch = await press(page, "monitor");
      settled = batch.state;
      const posts = monitorPosts().slice(postsBefore);
      assert(settled.error === null, `the batch reported ${JSON.stringify(settled.error)}`);
      assert(posts.length === activeIds.length,
        `${posts.length} monitor POSTs for ${activeIds.length} active thresholds: ${JSON.stringify(posts.map((p) => p.url))}`);
      for (const id of activeIds) {
        assert(posts.some((entry) => entry.url.endsWith(`/thresholds/${id}/monitor`)), `no POST for active ${id}`);
      }
      for (const id of inactiveIds) {
        assert(!posts.some((entry) => entry.url.includes(`/${id}/`)), `a disabled threshold was posted: ${id}`);
      }
      // The ceiling, as a machine-visible fact rather than a comment: the body is the empty object
      // the client module builds, so no date could have reached the server even by accident.
      for (const entry of posts) {
        const body = (entry.postData ?? "").trim();
        assert(body === "" || body === "{}", `the monitor POST carried something: ${JSON.stringify(body.slice(0, 120))}`);
      }
      assert(settled.outcomeRows.length === activeIds.length,
        `the outcome table lists ${settled.outcomeRows.length} rows for ${activeIds.length} active thresholds`);
      for (const id of activeIds) {
        const row = settled.outcomeRows.find((entry) => entry.thresholdId === id);
        assert(row && /Monitored/.test(row.cells[1] ?? ""), `the outcome row for ${id} is ${JSON.stringify(row)}`);
      }
      for (const id of inactiveIds) {
        assert(!settled.outcomeRows.some((entry) => entry.thresholdId === id),
          `a disabled threshold was listed as if it had run: ${id}`);
      }
      assert(settled.windowNote === "Window run: 2026-03-02 to 2026-03-10.", `the readout echoes ${JSON.stringify(settled.windowNote)}`);
      assert(/takes no window argument/.test(settled.ceiling ?? ""), `the ceiling note reads ${JSON.stringify(settled.ceiling)}`);
      assert(/Levels: \d+ normal/.test(settled.levels ?? ""), `the level census reads ${JSON.stringify(settled.levels)}`);
      const counted = /(\d+) monitored, (\d+) refused, (\d+) disabled and not monitored/.exec(settled.tally ?? "");
      assert(counted, `the tally reads ${JSON.stringify(settled.tally)}`);
      assert(Number(counted[1]) === activeIds.length && Number(counted[2]) === 0 && Number(counted[3]) === inactiveIds.length,
        `the tally ${JSON.stringify(settled.tally)} disagrees with the store (${activeIds.length} active, ${inactiveIds.length} disabled)`);
      const after = await runCensus(page, FIXTURES);
      for (const row of FIXTURES) {
        const delta = after[row.threshold_id] - before[row.threshold_id];
        const wanted = row.status === "active" ? 1 : 0;
        assert(delta === wanted, `runs for ${row.threshold_id} moved by ${delta}, expected ${wanted}: ${JSON.stringify({ before, after })}`);
      }
      await capture(page, "09-new-window-batch");
      return { tally: settled.tally, windowNote: settled.windowNote, posts: posts.map((p) => p.url), before, after };
    });

    await scenario("10", "the original choice monitors again and stops claiming a window", async () => {
      const before = await runCensus(page, FIXTURES);
      await pickChoice(page, "original");
      const now = await probe(page);
      assert(now.dates.every((entry) => entry.disabled === true && entry.value === ""),
        `switching back left the pair ${JSON.stringify(now.dates)}`);
      const batch = await press(page, "monitor");
      settled = batch.state;
      assert(settled.error === null, `the original-window batch reported ${JSON.stringify(settled.error)}`);
      assert(batch.posts === 2, `${batch.posts} POSTs for the two active thresholds`);
      assert(settled.windowNote === "Original threshold monitor windows.", `the readout is ${JSON.stringify(settled.windowNote)}`);
      assert(settled.ceiling !== null, "the ceiling note disappeared on a batch that took no window either");
      const after = await runCensus(page, FIXTURES);
      for (const row of FIXTURES) {
        const delta = after[row.threshold_id] - before[row.threshold_id];
        assert(delta === (row.status === "active" ? 1 : 0),
          `runs for ${row.threshold_id} moved by ${delta} on an original-window batch`);
      }
      await capture(page, "10-original-window-batch");
      return { windowNote: settled.windowNote, tally: settled.tally, after };
    });

    const survivors = { tally: settled.tally, windowNote: settled.windowNote, levels: settled.levels };
    await scenario("11", "the draft is the dialog's own state: close/reopen keeps it, switching clears it", async () => {
      await pickChoice(page, "new");
      await typeDate(page, "from", "2026-04-01");
      await typeDate(page, "to", "2026-04-30");
      // Fold it in with a read rather than a write, so nothing is monitored just to test the fold.
      settled = (await press(page, "reload")).state;
      assert(settled.dates[0].value === "2026-04-01" && settled.dates[1].value === "2026-04-30",
        `the submit did not take the typed pair: ${JSON.stringify(settled.dates)}`);
      await closeWindow(page);
      await openWindow(page);
      const reopened = await settle(page);
      const checked = reopened.choiceLabels.find((entry) => entry.checked);
      assert(checked && checked.value === "new", `the reopened window came back on ${JSON.stringify(checked && checked.value)}`);
      assert(reopened.dates[0].value === "2026-04-01" && reopened.dates[1].value === "2026-04-30",
        `the reopened window restored ${JSON.stringify(reopened.dates)}, so the draft lives only in the form`);
      assert(reopened.tally === survivors.tally && reopened.windowNote === survivors.windowNote
        && reopened.levels === survivors.levels,
        `the reopened window restated the outcome readout: ${JSON.stringify({ survivors, reopened: { tally: reopened.tally, windowNote: reopened.windowNote, levels: reopened.levels } })}`);
      await capture(page, "11-draft-survives-reopen");
      // The other direction: the choice that cannot own a range must not keep one painted either.
      await pickChoice(page, "original");
      const cleared = await probe(page);
      assert(cleared.dates.every((entry) => entry.value === "" && entry.disabled === true),
        `the original choice kept the typed range: ${JSON.stringify(cleared.dates)}`);
      settled = (await press(page, "reload")).state;
      assert(settled.dates.every((entry) => entry.value === ""), "the fold restored a range the choice discards");
      return { reopenedChoice: checked && checked.value, reopenedDates: reopened.dates };
    });

    await scenario("12", "a row created outside the window appears only after Reload", async () => {
      const holding = paintedCounts(settled.source);
      const server = await serverRegister(page);
      const paintedActive = server.filter((row) => row.status === "active").length;
      assert(holding && holding.active === paintedActive,
        `the window is not holding the read it landed: ${JSON.stringify(settled.source)} vs ${paintedActive} active`);
      const extra = await api(page, "POST", thresholdPath(), LATE);
      assert(extra.status === 200, `late create -> ${JSON.stringify(extra).slice(0, 200)}`);
      const untouched = await probe(page);
      assert(untouched.source === settled.source, "the window repainted a register it was never told to re-read");
      settled = (await press(page, "reload")).state;
      const grown = paintedCounts(settled.source);
      assert(grown && grown.active === paintedActive + 1,
        `after Reload the count reads ${JSON.stringify(settled.source)}, expected ${paintedActive + 1} active`);
      assert(!settled.outcomeRows.some((row) => row.thresholdId === LATE.threshold_id),
        "a row that was never posted is reported as monitored by the batch before it existed");
      await capture(page, "12-late-row-after-reload");
      return { before: holding, after: grown };
    });

    await scenario("13", "a failed read leaves nothing countable and disables Monitor, while the batch that ran survives", async () => {
      const before = { tally: settled.tally, windowNote: settled.windowNote, levels: settled.levels };
      const consoleBefore = consoleErrors.length;
      await page.cdp.send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
      let failure = null;
      try {
        settled = (await press(page, "reload", (state) => state.error !== null)).state;
      } catch (error) {
        failure = error;
      } finally {
        await page.cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
      }
      const noise = consoleErrors.slice(consoleBefore);
      assert(noise.every((line) => /ERR_|Failed to fetch|NetworkError|net::/i.test(line)),
        `the offline window produced console errors that are not the transport's own: ${JSON.stringify(noise.slice(0, 3))}`);
      if (failure) throw failure;
      assert(settled.error !== null, "a failed read painted no error at all");
      assert(/Loading the project's thresholds/.test(settled.source ?? ""),
        `the source line still restates a register the read refused: ${JSON.stringify(settled.source)}`);
      const monitor = settled.buttons.find((button) => button.value === "monitor");
      assert(monitor.disabled, "Monitor stayed clickable with no register behind it");
      // The stored result reports runs that happened, not what the register holds now, so a later
      // failed read must leave it alone. This is the strict half of the rule, not a presence check.
      assert(settled.tally === before.tally && settled.windowNote === before.windowNote
        && settled.levels === before.levels,
        `the outcome readout changed under a failed read: ${JSON.stringify({ before, settled })}`);
      await capture(page, "13-failed-read");
      settled = (await press(page, "reload")).state;
      assert(settled.error === null, `the window did not recover: ${JSON.stringify(settled.error)}`);
      const recovered = settled.buttons.find((button) => button.value === "monitor");
      assert(!recovered.disabled, "Monitor stayed disabled after a read that landed");
      assert(paintedCounts(settled.source).active === 3, `the recovered register reads ${JSON.stringify(settled.source)}`);
      await capture(page, "13-recovered");
      return { errorCleared: settled.error === null, offlineConsoleLines: noise.length, tallyHeld: settled.tally };
    });

    await scenario("14", "the same flow under Persian runs the same batch", async () => {
      await closeWindow(page);
      await pinWorkspaceLanguage(page, "fa");
      await openWindow(page);
      const fa = await settle(page);
      assert(fa.error === null, `the Persian read reported ${JSON.stringify(fa.error)}`);
      const labels = fa.choiceLabels.map((entry) => entry.label ?? "");
      assert(labels.length === 2 && labels.every((label) => /[؀-ۿ]/.test(label)),
        `the two choices are not both localised: ${JSON.stringify(labels)}`);
      const monitor = fa.buttons.find((button) => button.value === "monitor");
      assert(/[؀-ۿ]/.test(monitor.label ?? ""), `the Monitor button reads ${JSON.stringify(monitor.label)}`);
      assert(fa.dates.every((entry) => /[؀-ۿ]/.test(entry.label ?? "")), `the date labels read ${JSON.stringify(fa.dates.map((entry) => entry.label))}`);
      await pickChoice(page, "new");
      const enabled = await probe(page);
      assert(enabled.dates.every((entry) => entry.disabled === false), "the pair did not enable under rtl");
      await typeDate(page, "from", "2026-05-01");
      await typeDate(page, "to", "2026-05-31");
      const batch = await press(page, "monitor");
      assert(batch.posts === 3, `${batch.posts} POSTs for the three active thresholds under fa`);
      const echoed = (await probe(page)).windowNote ?? "";
      assert(/2026-05-01/.test(echoed) && /2026-05-31/.test(echoed),
        `the window echo does not carry the run's dates under fa: ${JSON.stringify(echoed)}`);
      await capture(page, "14-persian-batch");
      await closeWindow(page);
      await pinWorkspaceLanguage(page, "en");
      return { labels, posts: batch.posts, echoed };
    });

    await scenario("15", "the fixtures are removed, and the run wrote only what a monitor batch writes", async () => {
      const server = await serverRegister(page);
      const revisions = Object.fromEntries(server.map((row) => [row.threshold_id, row.revision ?? 1]));
      const removed = [];
      for (const row of [...FIXTURES, LATE]) {
        const gone = await api(page, "DELETE", thresholdPath(row.threshold_id), { expected_revision: revisions[row.threshold_id] ?? 1 });
        removed.push({ id: row.threshold_id, status: gone.status });
        assert(gone.status === 200, `delete ${row.threshold_id} -> ${JSON.stringify(gone).slice(0, 200)}`);
      }
      const after = await serverRegister(page);
      const leftovers = after.filter((row) => String(row.threshold_id).startsWith(`E2E-MT-${stamp}`));
      assert(leftovers.length === 0, `fixtures survived cleanup: ${JSON.stringify(leftovers.map((row) => row.threshold_id))}`);
      assert(exceptions.length === 0, `page exceptions: ${JSON.stringify(exceptions.slice(0, 4))}`);
      assert(apiFailures.length === 0, `5xx responses: ${JSON.stringify(apiFailures.slice(0, 4))}`);
      const unexpected = consoleErrors.filter((line) => !/ERR_|Failed to fetch|NetworkError|net::/i.test(line));
      assert(unexpected.length === 0, `console errors outside the deliberate offline window: ${JSON.stringify(unexpected.slice(0, 4))}`);
      const mutating = apiWrites.filter((entry) => !/\/preview\/login|\/preview\/logout|language|\/api\/session/.test(entry.url));
      assert(mutating.length > 0, "the harness wrote nothing, so no fan-out was executed");
      const nonMonitor = mutating.filter((entry) => !/\/monitor$/.test(entry.url));
      return {
        removed,
        remaining: after.length,
        mutating: mutating.length,
        monitorPosts: monitorPosts().length,
        otherWrites: nonMonitor.map((entry) => `${entry.method} ${entry.url}`),
      };
    });

    report.status = "passed";
  } finally {
    report.finishedAt = new Date().toISOString();
    report.status = scenarios.some((entry) => entry.status === "fail") ? "failed" : report.status ?? "failed";
    writeReport();
    log(`\nEvidence: ${join(evidenceDir, "monitor-thresholds-v26.json")}`);
    log(`status ${report.status} passed ${report.passed} failed ${report.failed} monitorPosts ${monitorPosts().length} writes ${apiWrites.length} exceptions ${exceptions.length} consoleErrors ${consoleErrors.length} 5xx ${apiFailures.length} dirty ${appsWebStatusAtCapture.length} duplicateFrames ${screenshots.length - new Set(Object.values(screenshotDigests)).size}`);
    await page.cdp.close?.();
    chrome.child?.kill?.();
    if (runtime) await runtime.stop();
  }

  return report;
}

main()
  .then((result) => {
    if (result && result.status !== "passed") process.exitCode = 1;
  })
  .catch((error) => {
    log(`HARNESS ERROR: ${error instanceof Error ? error.stack ?? error.message : String(error)}`);
    const json = JSON.stringify({
      contract: "cubi-monitor-thresholds-v26.v1",
      status: "harness-error",
      error: error instanceof Error ? error.message : String(error),
      baseUrl,
      gitHead: gitHead(),
      testedCodeSha,
      appsWebStatusAtCapture,
      scenarios,
      exceptions,
      consoleErrors,
      apiFailures,
      apiWrites,
    }, null, 2);
    writeFileSync(join(outDir, "monitor-thresholds-v26.json"), json);
    writeFileSync(join(evidenceDir, "monitor-thresholds-v26.json"), json);
    process.exitCode = 1;
  });
