/**
 * Witness for the launcher defect found while building the CB-20 portfolio witness (2026-12-10).
 *
 * The launcher the shell falls back to (main.ts renderBootstrapState, cards built at
 * main.ts:7066-7090) offers every project the session can read. Clicking a reference project card -
 * the CUBI-REF-* rows - sends POST /api/projects/<id>/open, gets a 200, and then renders nothing: no
 * desktop shell, no project tab, no activity grid, the url stays /app?view=live, and every card is
 * left disabled because the handler disabled them before awaiting bootstrap.selectProject. A normal
 * project in the same register (preview-rps-01) mounts a couple of seconds after the same click, so
 * the difference is the card, not the machine.
 *
 * This script is evidence, not a gate: it records what each card does and never asserts that the
 * product is wrong, because the fix belongs to its own unit. It exists so the claim can be re-read
 * instead of re-argued. Since CB-51 the witness workflow does run it, and it still exits 0 whatever it finds:
 * what the gate reads is the stamped verdict in the artifact, not the exit code. The product claim above the
 * fold is a 2026-12-10 measurement, and the scenarios below deliberately do not re-assert it.
 *
 * Reads and the card click go through a bounded transport retry (see `read`): run 50454933538 died on
 * "Inspected target navigated or closed" before it could observe anything, which is the shape
 * launcher-open-recovery-v26.mjs already tolerates. `report.transport` records how often it fired.
 *
 * Usage:
 *   CUBI_PREVIEW_URL=http://host:port node e2e/launcher-reference-project.mjs   # attach to a running preview
 *   node e2e/launcher-reference-project.mjs CUBI-REF-002 preview-rps-01          # boot a managed preview
 *
 * With no CUBI_PREVIEW_URL the witness boot in e2e/witness-boot.mjs starts its own preview on a free port,
 * which is what CI does; the stamped verdict it writes lands in e2e/artifacts/launcher-reference-project/.
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, artifactsDir, gitHead, launchChrome, waitForHttp } from "./preview-e2e.mjs";
import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";

// CB-50's witness boot: the harness never names a port. Where the environment supplies a preview it attaches
// to that one and stops nothing; in CI, where nothing is listening, the shared helper starts a managed preview
// on a free port with its own temp database and hands back its address.
let baseUrl = process.env.CUBI_PREVIEW_URL || "";
let witness = null;
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const targets = process.argv.slice(2).length ? process.argv.slice(2) : ["CUBI-REF-001", "preview-rps-01"];
const mountBudgetMs = Number(process.env.CUBI_MOUNT_BUDGET_MS || 15000);
// The gate judges apps/web/e2e/artifacts/launcher-reference-project as a directory, so the evidence lives in
// one named after this harness, as it does for every harness CB-50 converted.
const outDir = join(artifactsDir, "launcher-reference-project");
mkdirSync(outDir, { recursive: true });

// CDP rejections that mean the document is moving rather than that CUBI failed. Same set as
// launcher-open-recovery-v26.mjs:43, which is the harness that proved this shape in CI.
const TRANSIENT = /navigated or closed|Cannot find context|not attached|target closed|Execution context was destroyed/i;
const transport = { retries: 0, last: null };

/**
 * An evaluate that survives a navigation committing underneath it. preview-e2e tolerates the rejection
 * inside its own waitFor; a harness that polls the page once a second has to tolerate it too, or the run
 * dies on transport instead of on an expectation. The retry is bounded, so a page that never settles still
 * fails the scenario it is inside - which is what round 50454933538 of this unit could not do, because the
 * throw landed outside every scenario and left `attempts` empty.
 */
async function read(page, expression, options = {}, budgetMs = 30000) {
  const deadline = Date.now() + budgetMs;
  for (;;) {
    try {
      return await page.evaluate(expression, options);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      if (!TRANSIENT.test(message) || Date.now() >= deadline) throw error;
      transport.retries += 1;
      transport.last = message;
      await sleep(500);
    }
  }
}

/** The same window for the click: the card is clickable, it is the document that is moving. */
async function clickLive(page, selector, budgetMs = 30000) {
  const deadline = Date.now() + budgetMs;
  for (;;) {
    try {
      return await page.click(selector);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      if (!TRANSIENT.test(message) || Date.now() >= deadline) throw error;
      transport.retries += 1;
      transport.last = message;
      await sleep(500);
    }
  }
}

/** What the page shows right now: launcher cards, a mounted shell, or neither. */
async function surface(page) {
  return read(page, `(() => {
    const cards = [...document.querySelectorAll(".cp-project-option[data-project-id]")];
    return {
      cards: cards.map((card) => ({
        id: card.getAttribute("data-project-id"),
        shared: card.classList.contains("is-shared"),
        disabled: card.hasAttribute("disabled"),
      })),
      shellTrigger: document.querySelectorAll('[data-desktop-menu="workspace"]').length,
      tabs: [...document.querySelectorAll("[data-project-tab]")].map((tab) => tab.getAttribute("data-project-tab")),
      gridRows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
      startupPanel: [...document.querySelectorAll("[data-workspace-startup]")]
        .map((panel) => panel.getAttribute("data-workspace-startup")).join(",") || null,
      errorPanel: /The workspace could not open/.test(document.body?.innerText || ""),
      url: location.pathname + location.search,
    };
  })()`);
}

/** Sign in and land on the launcher. Reused per target so each attempt starts from a clean boot. */
async function enterLauncher(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const personas = await read(page, 'Boolean(document.querySelector(".persona"))');
  if (!personas) {
    await read(page, 'fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const adminClicked = await read(page, `(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Project administrator"));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  if (!adminClicked) throw new Error("the login page offered no Project administrator persona");
  // A cold boot of /app?view=live answers its first API call 30s later on this host (measured
  // 2026-12-10, twice), and that is the app's own WORKSPACE_STARTUP_SLOW path, not a hung server.
  for (let waited = 0; waited <= 90000; waited += 1000) {
    const seen = await surface(page);
    if (seen.cards.length) return { ...seen, bootedInMs: waited, stalled: false, bootCalls: openCalls.slice() };
    await sleep(1000);
  }
  // Not throwing here is the point: a boot that never reaches the launcher is the second half of
  // this defect, and the requests it made on its own are the evidence of it.
  const stalled = await surface(page);
  return { ...stalled, bootedInMs: null, stalled: true, bootCalls: openCalls.slice() };
}

witness = await ensurePreview(baseUrl);
baseUrl = witness.baseUrl;
await waitForHttp(`${baseUrl}/preview/health`, 200, "health", 20000);
// Declared before the launch so the teardown is total: a failure between launchChrome and the loop still has
// to release both the browser and the witness runtime, and a `const` in its temporal dead zone would throw
// inside the finally before the report is written.
let chrome = null;
let page = null;
chrome = await launchChrome();
page = new Page(chrome.cdp);
const openCalls = [];
page.cdp.on("Network.responseReceived", (params) => {
  const url = params.response?.url ?? "";
  if (url.includes("/open") || url.includes("/api/session")) {
    openCalls.push({ status: params.response.status, url: url.replace(baseUrl, "") });
  }
});
page.cdp.on("Network.loadingFailed", (params) => {
  openCalls.push({ status: "FAILED", url: params.request?.url ?? `id ${params.requestId}` });
});

const scenarios = [];
/** A scenario is what this harness can honestly judge: its own path through the launcher, not the product's. */
function scenario(id, name, ok, details) {
  const at = new Date().toISOString();
  scenarios.push(ok
    ? { id, name, status: "pass", at, details }
    : { id, name, status: "fail", at, details, error: `not observed: ${JSON.stringify(details)}` });
}

const report = { contract: "cubi-launcher-open-attempt.v1", baseUrl, transport, gitHead: gitHead(), testedCodeSha, capturedAt: new Date().toISOString(), mountBudgetMs, attempts: [] };

try {
  for (const target of targets) {
    openCalls.length = 0;
    const before = await enterLauncher(page);
    const card = before.cards.find((item) => item.id === target);
    const attempt = { target, onLauncher: Boolean(card), cardShared: card?.shared ?? null, cardDisabledOnArrival: card?.disabled ?? null, bootedInMs: before.bootedInMs, bootCalls: before.bootCalls };
    // Reaching the launcher is the first thing this file can be believed about; a boot that never lands there
    // is recorded as a failed observation, not as a silent skip.
    scenario(`${target}-boot-reached-launcher`, `${target}: the boot after entering the launcher reaches the project cards`,
      !before.stalled, { url: before.url, cardsOffered: before.cards.length });
    if (before.stalled) {
      attempt.result = "the boot after this selection never reached the launcher";
      attempt.surface = { url: before.url, tabs: before.tabs, gridRows: before.gridRows, shellTrigger: before.shellTrigger, startupPanel: before.startupPanel, errorPanel: before.errorPanel };
      report.attempts.push(attempt);
      console.log(`${target}: ${attempt.result} (its own requests on boot: ${attempt.bootCalls.map((call) => `${call.status} ${call.url}`).join(", ") || "none"})`);
      continue;
    }
    if (!card) {
      attempt.result = "not-offered";
      attempt.cards = before.cards.map((item) => item.id);
      report.attempts.push(attempt);
      scenario(`${target}-card-offered`, `${target}: the launcher offers this project card`, false,
        { offered: attempt.cards });
      console.log(`${target}: the launcher offered ${attempt.cards.join(", ")}`);
      continue;
    }
    scenario(`${target}-card-offered`, `${target}: the launcher offers this project card`, true,
      { shared: card.shared, disabledOnArrival: card.disabled });
    await clickLive(page, `.cp-project-option[data-project-id="${target}"]`);
    let mountedMs = null;
    for (let waited = 0; waited <= mountBudgetMs; waited += 500) {
      const seen = await surface(page);
      if (seen.tabs.includes(target) || seen.gridRows > 0 || seen.shellTrigger > 0) {
        mountedMs = waited;
        attempt.mounted = { tabs: seen.tabs, gridRows: seen.gridRows, shellTrigger: seen.shellTrigger };
        break;
      }
      await sleep(500);
    }
    const after = await surface(page);
    attempt.mountedInMs = mountedMs;
    attempt.after = { url: after.url, tabs: after.tabs, gridRows: after.gridRows, shellTrigger: after.shellTrigger, cardsDisabled: after.cards.filter((item) => item.disabled).length, cardsOffered: after.cards.length, startupPanel: after.startupPanel, errorPanel: after.errorPanel };
    attempt.openCalls = openCalls.slice();
    attempt.result = mountedMs === null ? "click answered but nothing mounted" : "mounted";
    // Two observations, both about this harness's own contract. The click has to reach the server at all, and
    // since #2554 the register has to answer again afterwards: the cards are re-enabled in a finally, so a
    // refused or superseded open may no longer leave a dead picker behind. Mounting is NOT asserted here - it
    // is written into attempt.result and read out of the artifact, because that is the claim this file exists
    // to re-measure rather than to police.
    scenario(`${target}-click-reached-the-server`, `${target}: clicking the card produced an HTTP answer`,
      attempt.openCalls.length > 0, { calls: attempt.openCalls });
    scenario(`${target}-register-answers-again`, `${target}: the register is enabled again after the click`,
      attempt.after.cardsDisabled === 0,
      { disabled: attempt.after.cardsDisabled, offered: attempt.after.cardsOffered });
    report.attempts.push(attempt);
    console.log(`${target}: ${attempt.result}${mountedMs === null ? ` (register still: ${JSON.stringify(attempt.after)})` : ` in ${mountedMs}ms`}`);
  }
} catch (error) {
  // The verdict is computed from the scenario list and nothing else, so a run that threw has to say so there;
  // a report that only carries an error field would serialise as passed over a half-finished measurement.
  scenarios.push({ id: "launcher-reference-project-aborted", name: "the run reaches its teardown without throwing",
    status: "fail", at: new Date().toISOString(),
    error: String(error && error.message ? error.message : error) });
  throw error;
} finally {
  if (witness) await witness.stop();
  if (chrome) await chrome.stop().catch(() => {});
  // Clause 4: the gate attributes this artifact only to a code state the artifact itself names, and both heads
  // are already in `report` (gitHead, testedCodeSha).
  stampWitnessReport(report, scenarios);
  writeFileSync(join(outDir, "launcher-reference-project.json"), JSON.stringify(report, null, 2));
  console.log(`\nArtifacts: ${outDir}`);
}

