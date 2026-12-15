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
 * instead of re-argued. CI runs no e2e/*.mjs file, and this one exits 0 whatever it finds.
 *
 * Usage (against an already-running preview):
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4216 node e2e/launcher-reference-project.mjs
 *   node e2e/launcher-reference-project.mjs CUBI-REF-002 preview-rps-01
 */
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, artifactsDir, gitHead, launchChrome, waitForHttp } from "./preview-e2e.mjs";

const baseUrl = process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4216";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const targets = process.argv.slice(2).length ? process.argv.slice(2) : ["CUBI-REF-001", "preview-rps-01"];
const mountBudgetMs = Number(process.env.CUBI_MOUNT_BUDGET_MS || 15000);
const outPath = join(artifactsDir, "launcher-reference-project.json");

/** What the page shows right now: launcher cards, a mounted shell, or neither. */
async function surface(page) {
  return page.evaluate(`(() => {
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
  const personas = await page.evaluate('Boolean(document.querySelector(".persona"))');
  if (!personas) {
    await page.evaluate('fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const adminClicked = await page.evaluate(`(() => {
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

await waitForHttp(`${baseUrl}/preview/health`, 200, "health", 20000);
const chrome = await launchChrome();
const page = new Page(chrome.cdp);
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

const report = { contract: "cubi-launcher-open-attempt.v1", baseUrl, gitHead: gitHead(), testedCodeSha, capturedAt: new Date().toISOString(), mountBudgetMs, attempts: [] };

try {
  for (const target of targets) {
    openCalls.length = 0;
    const before = await enterLauncher(page);
    const card = before.cards.find((item) => item.id === target);
    const attempt = { target, onLauncher: Boolean(card), cardShared: card?.shared ?? null, cardDisabledOnArrival: card?.disabled ?? null, bootedInMs: before.bootedInMs, bootCalls: before.bootCalls };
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
      console.log(`${target}: the launcher offered ${attempt.cards.join(", ")}`);
      continue;
    }
    await page.click(`.cp-project-option[data-project-id="${target}"]`);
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
    report.attempts.push(attempt);
    console.log(`${target}: ${attempt.result}${mountedMs === null ? ` (register still: ${JSON.stringify(attempt.after)})` : ` in ${mountedMs}ms`}`);
  }
} finally {
  writeFileSync(outPath, JSON.stringify(report, null, 2));
  console.log(`\nArtifacts: ${outPath}`);
  await chrome.stop().catch(() => {});
}

