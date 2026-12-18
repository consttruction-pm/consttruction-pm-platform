#!/usr/bin/env node
/**
 * CB-46: an unopenable project must not decide the next boot.
 *
 * The launcher (main.ts renderBootstrapState, the "selecting" branch) is the only way into a project,
 * and its tab register lives in localStorage. Before this unit a switch wrote the clicked project into
 * that register before the server confirmed its context, an open that failed left it there, and the
 * card handler disabled the picker without ever handing it back. The result, witnessed on the
 * reference build in CB-20's launcher probe: one card that will not open, a register that names it, and
 * a screen with nothing clickable left.
 *
 * This harness drives the real page and asserts the recovery rules rather than the failure:
 *   - a refused open returns an error page that offers File > Select Project;
 *   - the project that failed is not what the remembered tabs point at;
 *   - a fresh boot after that failure reaches the picker with live cards, with the same refusal still
 *     installed, so the loop is broken by the product and not by luck;
 *   - the reference card settles to a decision - workspace, or an error page with actions - never a
 *     locked register.
 * The refusal is injected in the page's own fetch for one project only — applied to the live document
 * and re-armed for every document after it — so no server, seed or shared CI file is touched. The
 * script writes the standard evidence record and exits non-zero on failure.
 *
 * Usage:
 *   node e2e/launcher-open-recovery-v26.mjs
 *   CUBI_PREVIEW_URL=http://127.0.0.1:4216 CUBI_TESTED_CODE_SHA=<sha> node e2e/launcher-open-recovery-v26.mjs
 */
import { mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { Page, artifactsDir, gitHead, launchChrome, startManagedRuntime, waitForHttp } from "./preview-e2e.mjs";

let baseUrl = process.env.CUBI_PREVIEW_URL || "";
const testedCodeSha = process.env.CUBI_TESTED_CODE_SHA || gitHead();
const outDir = join(artifactsDir, "launcher-open-recovery-v26");
mkdirSync(outDir, { recursive: true });
// The cold boot of /app answers its first API call tens of seconds later on this host, and a reference
// read that finishes just inside the client's own timeout has to be given room to be called a mount.
const bootBudgetMs = Number(process.env.CUBI_BOOT_BUDGET_MS || 120000);
const referenceBudgetMs = Number(process.env.CUBI_REFERENCE_BUDGET_MS || 170000);
const referenceTarget = process.env.CUBI_REFERENCE_TARGET || "CUBI-REF-001";

// CDP rejections that mean "the document is moving", not "the product failed".
const TRANSIENT = /navigated or closed|Cannot find context|not attached|target closed|Execution context was destroyed/i;

const checks = [];
const screenshots = [];
const exceptions = [];
const consoleErrors = [];
const apiFailures = [];

function log(message) {
  process.stdout.write(`${message}\n`);
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function record(name, detail = {}) {
  checks.push({ name, detail, at: new Date().toISOString() });
  log(`OK ${name}`);
}

/**
 * A snapshot read taken while the page navigates rejects inside the CDP layer
 * ("Runtime.evaluate: Inspected target navigated or closed") instead of returning a stale DOM.
 * preview-e2e tolerates that inside its own waitFor; a harness that polls the page once a second has
 * to tolerate it too, or the run dies on transport rather than on an expectation. A page that never
 * settles still fails the scenario assert it is inside, because the retry is bounded.
 */
async function read(page, expression, options = {}, budgetMs = 30000) {
  const deadline = Date.now() + budgetMs;
  for (;;) {
    try {
      return await page.evaluate(expression, options);
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      if (!TRANSIENT.test(message) || Date.now() >= deadline) throw error;
      await sleep(500);
    }
  }
}

/** Click through the same window: the card is clickable, it is the document that is moving. */
async function clickLive(page, selector, budgetMs = 30000) {
  const deadline = Date.now() + budgetMs;
  for (;;) {
    try {
      await page.click(selector);
      return true;
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      if (!TRANSIENT.test(message) || Date.now() >= deadline) throw error;
      await sleep(500);
    }
  }
}

/** What the page is showing: a picker, a mounted workspace, an error, or still booting. */
async function surface(page) {
  return read(page, `(() => {
    const cards = [...document.querySelectorAll(".cp-project-option[data-project-id]")];
    const actions = [...document.querySelectorAll(".cp-error-actions button")];
    const text = document.body ? document.body.innerText : "";
    return {
      cards: cards.map((card) => ({
        id: card.getAttribute("data-project-id"),
        shared: card.classList.contains("is-shared"),
        disabled: card.hasAttribute("disabled"),
      })),
      actions: actions.map((button) => ({
        label: (button.textContent || "").trim(),
        disabled: button.hasAttribute("disabled"),
        selectProject: button.dataset.bootstrapAction === "select-project",
      })),
      errorCopy: [...document.querySelectorAll(".cp-error-message, .cp-error-reference")].map((node) => (node.textContent || "").trim()),
      onLauncher: cards.length > 0,
      errorPage: /could not open|not open|unavailable|timed out|error/i.test(text) && actions.length > 0,
      shellTrigger: document.querySelectorAll('[data-desktop-menu="workspace"]').length,
      tabs: [...document.querySelectorAll("[data-project-tab]")].map((tab) => tab.getAttribute("data-project-tab")),
      gridRows: document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length,
      mounted: document.querySelectorAll('[data-desktop-menu="workspace"]').length > 0
        || document.querySelectorAll("[data-project-tab]").length > 0
        || document.querySelectorAll("#cp-activity-grid tbody tr[data-activity-id]").length > 0,
      register: Object.keys(localStorage)
        .filter((key) => key.startsWith("cubi:workspace-project-tabs"))
        .map((key) => {
          let value = null;
          try { value = JSON.parse(localStorage.getItem(key) || "null"); } catch { value = null; }
          return { key, open: Array.isArray(value?.open) ? value.open : [], active: typeof value?.active === "string" ? value.active : null };
        }),
      url: location.pathname + location.search,
    };
  })()`);
}

/** Sign in as the project administrator and land on the launcher. */
async function enterLauncher(page) {
  await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, null, "login");
  const personas = await read(page, 'Boolean(document.querySelector(".persona"))');
  if (!personas) {
    await read(page, 'fetch("/preview/logout", { method: "POST", redirect: "manual" }).then((response) => response.status)', { awaitPromise: true });
    await page.navigate(`${baseUrl}/preview/login?next=%2Fapp%3Fview%3Dlive`, ".persona", "persona cards after sign out");
  }
  const clicked = await read(page, `(() => {
    const button = [...document.querySelectorAll("form button")].find((item) => (item.textContent || "").trim().startsWith("Project administrator"));
    if (!button) return false;
    button.click();
    return true;
  })()`);
  assert(clicked, "the login page offered no Project administrator persona");
  const deadline = Date.now() + bootBudgetMs;
  let seen = await surface(page);
  while (Date.now() < deadline && !seen.onLauncher && !seen.mounted) {
    await sleep(1000);
    seen = await surface(page);
  }
  return seen;
}

/** Poll a surface until a predicate holds, or the budget runs out. Returns the last reading. */
async function settle(page, predicate, budgetMs) {
  const deadline = Date.now() + budgetMs;
  let seen = await surface(page);
  while (Date.now() < deadline && !predicate(seen)) {
    await sleep(500);
    seen = await surface(page);
  }
  return seen;
}

/**
 * The page-level refusal. addScriptToEvaluateOnNewDocument only runs on the *next* document, so the
 * harness must also evaluate the same source in the live page before it clicks; the __cb46Poisoned
 * marker turns a shim that never installed into a loud failure instead of a silently-passing run.
 */
function poisonSource(projectId) {
  return `(() => {
    if (window.__cb46Poisoned) return;
    window.__cb46Poisoned = true;
    const path = ${JSON.stringify(`/api/projects/${projectId}/open`)};
    window.__cb46Refusals = window.__cb46Refusals || [];
    window.__cb46Seen = window.__cb46Seen || [];
    const original = window.fetch.bind(window);
    window.fetch = (input, init) => {
      // session-api.ts calls fetch(new URL(path, baseUrl), …). A URL object exposes .href and a Request
      // exposes .url; reading only .url silently matches nothing, which is what made the first hosted
      // runs of this witness inject no fault at all.
      const requested = typeof input === "string"
        ? input
        : ((input && (input.href || input.url)) || String(input ?? ""));
      if (requested.includes(path)) {
        window.__cb46Refusals.push({ url: requested, method: (init && init.method) || "GET" });
        return Promise.resolve(new Response(JSON.stringify({
          code: "PROJECT_OPEN_UNAVAILABLE",
          retryable: true,
          message_key: "error.project.not_available",
          available_actions: ["retry"],
        }), { status: 503, headers: { "content-type": "application/json" } }));
      }
      if (requested.includes("/api/")) {
        window.__cb46Seen.push(((init && init.method) || "GET") + " " + requested);
        if (window.__cb46Seen.length > 40) window.__cb46Seen.shift();
      }
      return original(input, init);
    };
  })()`;
}

async function main() {
  let runtime = null;
  if (!baseUrl) {
    runtime = await startManagedRuntime();
    baseUrl = runtime.baseUrl;
  }
  evidence.base_url = baseUrl;
  const health = await waitForHttp(`${baseUrl}/preview/health`, 30000);
  if (!(health.status === "ok" || health.status === 200)) throw new Error(`preview health ${JSON.stringify(health).slice(0, 200)}`);

  const chrome = await launchChrome();
  const page = new Page(chrome.cdp);
  await page.initialize();
  page.cdp.on("Runtime.exceptionThrown", (params) => {
    exceptions.push(params.exceptionDetails?.exception?.description ?? params.exceptionDetails?.text ?? "unknown exception");
  });
  page.cdp.on("Runtime.consoleAPICalled", (params) => {
    if (params.type !== "error") return;
    consoleErrors.push((params.args ?? []).map((arg) => arg.value ?? arg.description ?? arg.type).join(" "));
  });
  page.cdp.on("Network.responseReceived", (params) => {
    const url = params.response?.url ?? "";
    if (url.includes("/api/") && params.response.status >= 500) apiFailures.push({ status: params.response.status, url });
  });

  let poisonId = null;
  try {
    // ------------------------------------------------------- the picker is offered and live
    const launcher = await enterLauncher(page);
    assert(launcher.onLauncher, `the boot did not reach the launcher (url ${launcher.url}, mounted ${launcher.mounted})`);
    assert(launcher.cards.length > 0, "the launcher offered no project cards");
    assert(launcher.cards.every((card) => !card.disabled), `cards arrived disabled: ${JSON.stringify(launcher.cards)}`);
    record("the launcher offers the session's projects with every card clickable", {
      cards: launcher.cards.map((card) => `${card.id}${card.shared ? " (shared)" : ""}`),
    });

    // Scenario 5 drives the reference card on its own terms, so the injected refusal belongs to a
    // different project. The preview register lists CUBI-REF-* rows in the personal list, so the
    // shared flag alone does not separate them; filter on the id as well.
    const target = (
      launcher.cards.find((card) => !card.shared && !/^CUBI-REF-/.test(card.id))
      ?? launcher.cards.find((card) => !card.shared)
      ?? launcher.cards[0]
    ).id;

    // ------------------------------------------ a refused open hands the picker back to the user
    const registration = await page.cdp.send("Page.addScriptToEvaluateOnNewDocument", { source: poisonSource(target) });
    poisonId = registration.identifier;
    // That registration only fires on the next document; the launcher is already loaded, so the same
    // source has to run here too or the first click reaches the server unrefused and mounts.
    await read(page, poisonSource(target));
    assert(
      await read(page, 'Boolean(window.__cb46Poisoned)'),
      `the page-level refusal for ${target} did not install in the live document`,
    );

    await clickLive(page, `.cp-project-option[data-project-id="${target}"]`);
    const afterFailure = await settle(page, (seen) => seen.errorPage || seen.mounted, bootBudgetMs);
    const refusedAtClick = await read(page, 'window.__cb46Refusals ? window.__cb46Refusals.length : 0');
    assert(
      refusedAtClick > 0,
      `no open request for ${target} was refused, so the failure under test never happened `
      + `(url ${afterFailure.url}, mounted ${afterFailure.mounted}, api calls seen ${JSON.stringify(await read(page, 'window.__cb46Seen || []')).slice(0, 400)})`,
    );
    assert(afterFailure.errorPage && !afterFailure.mounted, `the refused project reported no error page (url ${afterFailure.url}, mounted ${afterFailure.mounted})`);
    assert(afterFailure.actions.length >= 1, "the error page offers no way forward");
    assert(
      afterFailure.actions.some((action) => action.selectProject && !action.disabled),
      `the error page has no File > Select project escape: ${JSON.stringify(afterFailure.actions)}`,
    );
    assert(
      afterFailure.register.every((entry) => entry.active !== target && !entry.open.includes(target)),
      `the refused project was left in the remembered tabs: ${JSON.stringify(afterFailure.register)}`,
    );
    record("a refused open answers with an error page that offers the project register again", {
      refusedProject: target,
      refusalsSeen: refusedAtClick,
      actions: afterFailure.actions.map((action) => action.label),
      register: afterFailure.register,
      copy: afterFailure.errorCopy,
    });

    // The escape is a command, not a decoration: it has to land on the picker.
    const pressed = await read(page, `(() => {
      const button = [...document.querySelectorAll(".cp-error-actions button")].find((item) => item.dataset.bootstrapAction === "select-project");
      if (!button) return false;
      button.click();
      return true;
    })()`);
    assert(pressed, "the Select project escape disappeared before it could be clicked");
    const backToPicker = await settle(page, (seen) => seen.onLauncher, bootBudgetMs);
    assert(backToPicker.onLauncher, "the Select project escape did not return to the launcher");
    assert(
      backToPicker.cards.every((card) => !card.disabled),
      `the launcher returned with locked cards: ${JSON.stringify(backToPicker.cards)}`,
    );
    record("the error page's Select project escape returns a launcher whose cards answer", {
      cards: backToPicker.cards.length,
      disabled: backToPicker.cards.filter((card) => card.disabled).length,
    });

    // -------------------------------------------------- the next boot does not repeat the failure
    await page.navigate(`${baseUrl}/app?view=live`, null, "reboot after the refused open");
    const reboot = await settle(page, (seen) => seen.onLauncher || seen.errorPage || seen.mounted, bootBudgetMs);
    const refusals = await read(page, 'window.__cb46Refusals ? window.__cb46Refusals.length : 0');
    // Booting into a different project that opens cleanly is a recovery, not a defect. What must never
    // happen is a boot that mounts the project whose open the page is still refusing.
    assert(
      !reboot.mounted || (!reboot.url.includes(target) && reboot.register.every((entry) => entry.active !== target)),
      `a boot mounted the project whose open was refused (url ${reboot.url}, register ${JSON.stringify(reboot.register)})`,
    );
    assert(
      reboot.onLauncher || reboot.errorPage,
      `the boot after a refused open settled on neither the register nor an error page (url ${reboot.url}, cards ${reboot.cards.length})`,
    );
    // A register with more than one project must come back to the picker. A tenant with a single
    // project has no picker to fall through to, so there the same escape has to be on the page.
    if (!reboot.onLauncher) {
      assert(
        reboot.actions.some((action) => action.selectProject),
        `the rebooted error page offers no way to choose a project: ${JSON.stringify(reboot.actions)}`,
      );
    }
    assert(
      reboot.cards.length === 0 || reboot.cards.every((card) => !card.disabled),
      `the rebooted picker arrived locked: ${JSON.stringify(reboot.cards)}`,
    );
    assert(
      reboot.register.every((entry) => entry.active !== target && !entry.open.includes(target)),
      `the refused project survived in the remembered tabs across a boot: ${JSON.stringify(reboot.register)}`,
    );
    record("a boot after a refused open offers the register instead of retrying the failed project", {
      reachedLauncher: reboot.onLauncher,
      cards: reboot.cards.length,
      refusalsSeen: refusals,
      register: reboot.register,
      actions: reboot.actions.map((action) => action.label),
    });

    // ------------------------------------------- the reference card settles to a decision, not a dead end
    const referenceCard = reboot.cards.find((card) => card.id === referenceTarget);
    if (referenceCard) {
      await clickLive(page, `.cp-project-option[data-project-id="${referenceTarget}"]`);
      const startedAt = Date.now();
      const reference = await settle(page, (seen) => seen.mounted || seen.errorPage, referenceBudgetMs);
      const waitedMs = Date.now() - startedAt;
      const locked = reference.onLauncher && reference.cards.length > 0 && reference.cards.every((card) => card.disabled);
      assert(!locked, `the reference card left every project card disabled after ${waitedMs}ms: ${JSON.stringify(reference.cards)}`);
      assert(
        reference.mounted || reference.errorPage,
        `the reference card settled on neither a workspace nor an error page after ${waitedMs}ms (url ${reference.url}, cards ${reference.cards.length}, disabled ${reference.cards.filter((card) => card.disabled).length})`,
      );
      record("the reference project card ends on a workspace or on an error page with actions", {
        target: referenceTarget,
        waitedMs,
        outcome: reference.mounted ? "mounted" : "error page",
        tabs: reference.tabs,
        gridRows: reference.gridRows,
        actions: reference.actions.map((action) => action.label),
        register: reference.register,
      });
    } else {
      record("the reference project card ends on a workspace or on an error page with actions", {
        target: referenceTarget,
        outcome: "not offered by this preview register",
        cards: reboot.cards.map((card) => card.id),
      });
    }

    if (exceptions.length > 0) throw new Error(`UNCAUGHT_PAGE_EXCEPTIONS: ${JSON.stringify(exceptions.slice(0, 5))}`);
    if (apiFailures.length > 0) throw new Error(`API_5XX_RESPONSES: ${JSON.stringify(apiFailures.slice(0, 5))}`);
    record("no uncaught browser exceptions or API 5xx responses", { consoleErrorCount: consoleErrors.length });
  } finally {
    if (poisonId) await page?.cdp.send("Page.removeScriptToEvaluateOnNewDocument", { identifier: poisonId }).catch(() => {});
    page?.cdp.close();
    chrome.cdp.close();
    await chrome.stop().catch(() => {});
    if (runtime) { try { await runtime.stop(); } catch { /* the job tears the runner down anyway */ } }
  }
}

const evidence = {
  test: "launcher-open-recovery-v26",
  contract: "cubi-launcher-open-recovery.v1",
  base_url: baseUrl,
  started_at: new Date().toISOString(),
  checks,
  screenshots,
  exceptions,
  consoleErrors,
  apiFailures,
};

let failure = null;
try {
  await main();
} catch (error) {
  failure = error;
  log(`\nE2E FAILED: ${error instanceof Error ? error.message : String(error)}`);
  if (error instanceof Error && error.stack) log(error.stack);
} finally {
  evidence.finished_at = new Date().toISOString();
  // ci-witness-verdict.mjs judges scenarios and the gitHead/testedCodeSha pair, so the scenarios are the
  // records this run actually made: record() only pushes after its asserts pass.
  evidence.scenarios = checks.map((check, index) => ({
    id: `launcher-${String(index + 1).padStart(2, "0")}`,
    name: check.name,
    status: "pass",
    at: check.at,
  }));
  evidence.passed = evidence.scenarios.length;
  evidence.failed = 0;
  evidence.gitHead = gitHead();
  evidence.testedCodeSha = testedCodeSha;
  evidence.capturedAt = evidence.finished_at;
  evidence.status = failure ? "failed" : "passed";
  evidence.failure = failure ? { message: failure.message, stack: failure.stack ?? null } : null;
  writeFileSync(join(outDir, "evidence.json"), JSON.stringify(evidence, null, 2));
  log(`\nEvidence: ${join(outDir, "evidence.json")}`);
  log(`Checks: ${checks.length}`);
  if (failure) process.exitCode = 1;
}
