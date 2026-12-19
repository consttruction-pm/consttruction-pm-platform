/**
 * CB-50 — the shared witness boot and report stamp for line-5 harnesses.
 *
 * Why this file exists. `.github/workflows/line5-browser-witness.yml` builds the bundle, installs the
 * Python runtime, resolves a browser and then runs `node e2e/<harness>` with `CUBI_TESTED_CODE_SHA` set.
 * It deliberately never starts the preview server and never exports `CUBI_PREVIEW_URL`, because the owner's
 * rule for that workflow is that no shared CI setting, RAM threshold or job is altered for a harness's
 * convenience. So a harness that resolves its target as `process.env.CUBI_PREVIEW_URL || "http://127.0.0.1:4193"`
 * finds nothing listening in CI: it either dies on the health poll or, worse, reports a red that has
 * nothing to do with CUBI. CB-48 proved the fix on four harnesses by booting the runtime inside them; this
 * module is that fix written once, so the remaining register-cited harnesses can be converted by three
 * small edits each instead of by hand.
 *
 * What is deliberately not here: no port constant (preview-e2e's startManagedRuntime already takes a free
 * port), no shared database (each witness run gets its own temp sqlite, which is what makes two harnesses
 * in one runner unable to dirty each other), no threshold, retry or timeout tuning, and no product code.
 * Attaching to a developer's own preview remains possible: `CUBI_PREVIEW_URL` still wins, and then nothing
 * is booted and nothing is stopped.
 */

import { startManagedRuntime } from "./preview-e2e.mjs";

/**
 * Return the URL a harness should drive, booting a managed preview when the environment does not name one.
 *
 * `baseUrl` is whatever the harness resolved from `CUBI_PREVIEW_URL`. The returned object always carries
 * `stop()`, because a harness's `finally` must be one line and must not have to know which path it took: on
 * the attach path `stop()` does nothing and `runtime` is null, so a developer's own preview survives the run;
 * on the boot path it tears the booted server down. Call it as the first thing the `finally` does, before any
 * browser teardown, so a hung page cannot keep the preview alive.
 *
 * @param {string} baseUrl the harness's current target, possibly ""
 * @param {(line: string) => void} [log] the harness's own logger, so boot lines land in the harness log
 * @returns {Promise<{ baseUrl: string, runtime: { stop: () => Promise<unknown>, health: unknown, logFile: string } | null, stop: () => Promise<void> }>}
 */
export async function ensurePreview(baseUrl, log = (line) => console.log(line)) {
  if (baseUrl) {
    log(`witness: attaching to the preview at ${baseUrl} (CUBI_PREVIEW_URL is set)`);
    return { baseUrl, runtime: null, stop: async () => {} };
  }
  log("witness: no CUBI_PREVIEW_URL, booting a managed preview on a free port with its own temp database");
  const runtime = await startManagedRuntime();
  const status = runtime.health?.status ?? runtime.health;
  if (!(status === "ok" || status === 200)) {
    await runtime.stop();
    throw new Error(`WITNESS_BOOT_UNHEALTHY: ${JSON.stringify(runtime.health)} (server log ${runtime.logFile})`);
  }
  log(`witness: preview ready at ${runtime.baseUrl} (log ${runtime.logFile})`);
  return { baseUrl: runtime.baseUrl, runtime, stop: () => runtime.stop() };
}

/**
 * The outcome string the CI gate reads. `ci-witness-verdict.mjs` counts a scenario as failed when its
 * status is not exactly "pass", and refuses a report with no scenarios, so the same rules are used here
 * rather than a harness-local idea of "mostly green".
 *
 * @param {Array<{ status?: string }>} scenarios
 * @returns {"passed" | "failed" | "no_scenarios"}
 */
export function witnessGateStatus(scenarios) {
  if (!Array.isArray(scenarios) || scenarios.length === 0) return "no_scenarios";
  return scenarios.every((entry) => entry?.status === "pass") ? "passed" : "failed";
}

/**
 * Write the fields the gate requires, in the shape it requires them, into the report object a harness has
 * already filled. Call it before serialising on every exit path, green or not: a report that never says
 * what happened is indistinguishable from a run that never reached its report step.
 *
 * @param {Record<string, unknown>} report
 * @param {Array<{ status?: string }>} scenarios
 * @returns {Record<string, unknown>} the same report, stamped
 */
export function stampWitnessReport(report, scenarios) {
  const list = Array.isArray(scenarios) ? scenarios : [];
  const failed = list.filter((entry) => entry?.status !== "pass").length;
  report.scenarios = list;
  report.status = failed === 0 && list.length > 0 ? "passed" : list.length === 0 ? "no_scenarios" : "failed";
  report.passed = list.length - failed;
  report.failed = failed;
  return report;
}
