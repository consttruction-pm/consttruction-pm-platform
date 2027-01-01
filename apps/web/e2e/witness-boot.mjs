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
 * WT-002 (task #47): a walk that dies on the way to its teardown is a fact about the RUN, not a clause of the
 * contract being witnessed.
 *
 * Twenty-four harnesses, counted over `apps/web/e2e` at main `d882de7fb` and re-measured on every tree by the
 * census in `witness-boot.test.mjs`, record that death by pushing
 * `{ id: "<spec>-aborted", name: "the run reaches its teardown without throwing", status: "fail" }` into the same
 * array the verdict and the register are computed from. The run does go red, which is why the shape survived - but the artifact then publishes a scenario no
 * Help page or contract request names, and the ledger keeps it as a leg. Measured in the register's own history:
 * `administration-v26` booked "2 scenarios, 0 pass / 2 fail; ids 01,administration-aborted", `exchange-v26`
 * booked "ids 01,exchange-aborted", and `tools005-summary-periods-v26` booked
 * "ids S1,S2,tools005-summary-periods-aborted". A reader chasing those rows hunts a product scenario that does
 * not exist, and the `scenarios`/`first_failure` cells stop being a map of the walk.
 *
 * A record is an abort only when all three marks agree - an id ending `-aborted`, a name that speaks of the
 * teardown, and a status that is not a pass. The id namespace belongs to the harness, so a product leg is
 * allowed to be called something like "abort on confirm"; matching on one mark alone would file a real
 * behaviour under harness noise, which is the same defect pointed the other way. `phase: "teardown"` is what this
 * module writes on the way out, and deliberately not what it reads: a leg may describe the phase it measured, and
 * re-classifying one as harness noise would hide an observation the witness exists to make. Reading only the three
 * marks costs nothing on the corpus - all twenty-four pushes carry them (measured at `d882de7fb`).
 */
const ABORT_ID_SUFFIX = "-aborted";
const ABORT_NAME_MARK = "teardown";

/**
 * @param {{ id?: string, name?: string, status?: string }|null|undefined} entry
 * @returns {boolean} true when this entry is the harness's own death record
 */
export function isWitnessAbort(entry) {
  if (!entry || typeof entry !== "object") return false;
  if (entry.status === "pass") return false;
  return typeof entry.id === "string" && entry.id.endsWith(ABORT_ID_SUFFIX)
    && typeof entry.name === "string" && entry.name.includes(ABORT_NAME_MARK);
}

/**
 * Split a harness's scenario list into the product legs and the run's own deaths, without losing either.
 *
 * Nothing is dropped: the extracted records are re-published under `report.aborts` with `phase: "teardown"`
 * stamped on, and the count under `report.aborted`. An artifact that hides an abort behind an empty list would
 * be a worse book than the one this replaces.
 *
 * @param {Array<object>} scenarios
 * @param {Array<object>} carried aborts the harness already published itself, if any
 * @returns {{ product: Array<object>, aborts: Array<object> }}
 */
export function splitWitnessAborts(scenarios, carried = []) {
  const list = Array.isArray(scenarios) ? scenarios : [];
  const prior = Array.isArray(carried) ? carried : [];
  const product = [];
  const aborts = [];
  const booked = new Set();
  const take = (entry) => {
    if (!entry || typeof entry !== "object") {
      aborts.push(entry); // A harness that published a bare token as an abort still said the run died.
      return;
    }
    // An id is unique inside a harness's own scenario namespace, so one id reaching the stamp twice is a single
    // death seen twice — the shape of a harness that also pushed the record into `report.aborts` itself, or of a
    // report stamped on two exit paths — and not two aborts. A record with no id is kept: an unnamed death is
    // still a death, and dropping it is the error this unit is about.
    const key = typeof entry.id === "string" ? entry.id : "";
    if (key) {
      if (booked.has(key)) return;
      booked.add(key);
    }
    aborts.push({ ...entry, phase: "teardown" });
  };
  for (const entry of list) {
    if (isWitnessAbort(entry)) take(entry);
    else product.push(entry);
  }
  for (const entry of prior) take(entry);
  return { product, aborts };
}

/**
 * The outcome string the CI gate reads. `ci-witness-verdict.mjs` counts a scenario as failed when its
 * status is not exactly "pass", and refuses a report with no scenarios, so the same rules are used here
 * rather than a harness-local idea of "mostly green".
 *
 * Aborts are an argument, not a guess: a walk that never reached its teardown has no green reading, whatever
 * the legs that did run recorded.
 *
 * @param {Array<{ status?: string }>} scenarios
 * @param {Array<unknown>} [aborts]
 * @returns {"passed" | "failed" | "no_scenarios"}
 */
export function witnessGateStatus(scenarios, aborts = []) {
  if (Array.isArray(aborts) && aborts.length > 0) return "failed";
  if (!Array.isArray(scenarios) || scenarios.length === 0) return "no_scenarios";
  return scenarios.every((entry) => entry?.status === "pass") ? "passed" : "failed";
}

/**
 * Write the fields the gate requires, in the shape it requires them, into the report object a harness has
 * already filled. Call it before serialising on every exit path, green or not: a report that never says
 * what happened is indistinguishable from a run that never reached its report step.
 *
 * The stamp is also where an abort stops being a scenario (see `isWitnessAbort` above): every harness that
 * reaches a report comes through this function, so the separation holds for a harness that still pushes the
 * death record into its own list, and no per-harness edit is needed to keep a crashed run out of the ledger's
 * `ids` cells. The run stays red - `status` is "failed" whenever an abort exists.
 *
 * @param {Record<string, unknown>} report
 * @param {Array<{ status?: string }>} scenarios
 * @returns {Record<string, unknown>} the same report, stamped
 */
export function stampWitnessReport(report, scenarios) {
  const list = Array.isArray(scenarios) ? scenarios : [];
  const { product, aborts } = splitWitnessAborts(list, Array.isArray(report.aborts) ? report.aborts : []);
  const failed = product.filter((entry) => entry?.status !== "pass").length;
  // Counters are computed over the product legs, which is exactly what `ci-witness-verdict.mjs` recomputes from
  // `report.scenarios` and cross-checks against these two numbers. Publishing a counter that included the abort
  // would turn a reporting improvement into a `*_counter_mismatch` refusal, and a red that nobody can read.
  report.scenarios = product;
  report.aborts = aborts;
  report.aborted = aborts.length;
  report.passed = product.length - failed;
  report.failed = failed;
  report.status = aborts.length > 0
    ? "failed"
    : failed === 0 && product.length > 0 ? "passed" : product.length === 0 ? "no_scenarios" : "failed";
  return report;
}

/** What a captured noise entry looks like to a claim: a string for console messages, `url status` for a
 *  recorded response, so one token can name either without the harness rebuilding the entry. */
function noiseText(entry) {
  if (typeof entry === "string") return entry;
  if (entry && typeof entry === "object") return `${entry.url ?? ""} ${entry.status ?? ""} ${entry.text ?? ""}`.trim();
  return String(entry ?? "");
}

/**
 * The request path a captured response names, origin and query string removed.
 *
 * A claim matches this exactly rather than by substring, because the harnesses assert on collection members
 * whose ids nest: `/p6/activities/A13` is a substring of `/p6/activities/A130`, and `/p6/activities/A130/links`
 * is a different route that has nothing to do with the asserted refusal. Either would let one assertion excuse
 * a 4xx the walk never claimed, which is the failure mode this whole module exists to avoid.
 */
function noisePath(entry) {
  const raw = String(entry?.url ?? "");
  if (!raw) return "";
  let path = raw;
  try {
    path = new URL(raw, "http://witness.invalid").pathname;
  } catch {
    // Not a URL at all: compare what was recorded, minus any query the harness left attached.
  }
  return path.replace(/\/+$/, "");
}

/**
 * Split the noise a witness walk captured into the refusals its own assertions asked for, and everything else.
 *
 * Why this exists: a harness that proves a precondition — Help's suspend-date ordering, the WBS
 * hierarchy-cycle refusal, a stale revision — makes the product log an error and answer 4xx *on purpose*, and
 * `ci-witness-verdict.mjs` counts every entry in `consoleErrors` / `apiFailures` / `exceptions` as a reason to
 * refuse the artifact. Without attribution such a walk can never be witnessed green from CI. Clearing the array
 * would be the dishonest fix: it hides a genuine failure with the deliberate one.
 *
 * Attribution is therefore *consumption against a claim*, and a claim is only ever made at the point where the
 * harness asserts the refusal. A claim absorbs an entry when all of these hold:
 *   - the entry was captured while the claiming scenario was the active one (`entry.scenario`), so the same
 *     error surfacing during any other scenario stays unexplained;
 *   - the entry still matches the claim's `token` / `urlPath` / `status`, so an unrelated console error in
 *     that scenario stays unexplained and a 4xx on a neighbouring route cannot borrow the assertion;
 *   - the claim has capacity left (`count`, default 1), so a fourth refusal where three were asserted leaves one
 *     unexplained.
 *
 * The judged field keeps its name and shrinks to the unexplained set — that is what the gate reads. The
 * untouched capture and the pairing are published beside it (`raw<Field>`, `claimed<Field>`) so a reviewer can
 * see exactly what was absorbed and by which assertion. A field that is not an array throws: an attribute call
 * over a capture that never happened is a wiring bug, not a clean run.
 *
 * @param {Record<string, unknown>} report the artifact object, before it is stamped
 * @param {"consoleErrors" | "apiFailures" | "exceptions"} field the array the gate judges
 * @param {Array<{scenario?: string|null, reason?: string, count?: number, token?: string, urlPath?: string, status?: number|null}>} claims
 * @returns {{claimed: number, unclaimed: number, unusedClaims: number}}
 */
export function attributeWitnessNoise(report, field, claims) {
  if (!/^[a-z][A-Za-z]*$/.test(field)) throw new Error(`attributeWitnessNoise: "${field}" is not a report field name`);
  const raw = Array.isArray(report[field]) ? [...report[field]] : null;
  if (!raw) throw new Error(`attributeWitnessNoise: report.${field} is not an array, so there is nothing to attribute`);
  const pool = (Array.isArray(claims) ? claims : []).map((claim) => ({
    scenario: claim?.scenario ?? null,
    reason: claim?.reason ?? "unnamed claim",
    token: claim?.token ?? "",
    urlPath: claim?.urlPath ? String(claim.urlPath).replace(/\/+$/, "") : "",
    status: claim?.status ?? null,
    remaining: Number.isFinite(claim?.count) ? Math.max(0, Math.trunc(claim.count)) : 1,
  }));
  const absorbs = (claim, entry) => {
    if (claim.remaining <= 0) return false;
    if (claim.scenario !== null) {
      const scene = entry && typeof entry === "object" ? entry.scenario ?? null : null;
      if (scene !== claim.scenario) return false;
    }
    if (claim.token && !noiseText(entry).includes(claim.token)) return false;
    if (claim.urlPath && noisePath(entry) !== claim.urlPath) return false;
    if (claim.status !== null && entry?.status !== claim.status) return false;
    return true;
  };
  const claimed = [];
  const unclaimed = [];
  for (const entry of raw) {
    const claim = pool.find((candidate) => absorbs(candidate, entry));
    if (claim) {
      claim.remaining -= 1;
      const scene = entry && typeof entry === "object" ? entry.scenario ?? null : null;
      claimed.push({ entry, scenario: scene, claimedBy: claim.reason });
    } else {
      unclaimed.push(entry);
    }
  }
  const cap = field.charAt(0).toUpperCase() + field.slice(1);
  report[`raw${cap}`] = raw;
  report[`claimed${cap}`] = claimed;
  report[`unclaimed${cap}`] = unclaimed;
  report[field] = unclaimed;
  return {
    claimed: claimed.length,
    unclaimed: unclaimed.length,
    unusedClaims: pool.filter((claim) => claim.remaining > 0).length,
  };
}
